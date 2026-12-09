"""Pure ranking entry point, deterministic for a fixed request/config snapshot."""
import copy

from . import __version__
from .deduplicate import deduplicate
from .explain import explain
from .features import score_features
from .filters import filter_candidates
from .fusion import mmr, rrf
from .normalize import normalize
from .policy import plan_policy
from .util import digest
from .validation import load_config, validate_config, validate_request, validate_schema


def rank_request(request, config=None):
    config = copy.deepcopy(config) if config is not None else load_config()
    validate_config(config)
    request = validate_request(request, config)
    policy = plan_policy(request, config)
    candidates = normalize(request["candidates"])
    passed, excluded, review, filter_audit = filter_candidates(candidates, request.get("constraints", []))
    eligible, dedup_audit = deduplicate(passed, config["ranking"])
    fused, active, source_count = rrf(eligible, config["ranking"]["rrf_k"])
    scored, scoring_audit = [], []
    degraded_features = False
    for candidate in eligible:
        features, weighted, confidence = score_features(candidate, policy, config, request)
        raw, normalized = fused[candidate["id"]]
        alpha = config["ranking"]["rrf_blend"] if active else 0
        final = (1 - alpha) * weighted + alpha * normalized
        degraded_features |= any(feature["state"] != "observed" or feature["confidence"] == 0 for feature in features.values())
        item = {"candidate": candidate, "features": features, "weighted_score": weighted, "confidence": confidence,
                "rrf_score": raw, "rrf_normalized": normalized, "final_score": final}
        scored.append(item)
        scoring_audit.append({"id": candidate["id"], **{key: item[key] for key in
            ("features", "weighted_score", "confidence", "rrf_score", "rrf_normalized", "final_score")}})
    selected = mmr(scored, request.get("top_k", 5), config["ranking"]["mmr_lambda"])
    results = [explain(item, policy, index + 1) for index, item in enumerate(selected)]
    selected_ids = {item["id"] for item in results}
    warnings = list(policy["warnings"])
    if degraded_features:
        warnings.append("Some dimensions use inferred signals or missing-evidence priors; see per-feature limitations.")
    if any(item["conflicting_fields"] for item in dedup_audit):
        warnings.append("Duplicate metadata/assessment conflicts recorded; representative evidence retained without feature merging.")
    if review:
        warnings.append("Unknown hard constraints require review; those candidates are absent from Top-K.")
    output = {
        "schema_version": "1.1.0", "request_id": request["request_id"],
        "status": "no_eligible_results" if not eligible else "degraded" if warnings else "success",
        "policy": policy, "ranked_results": results, "review_required": review, "excluded_results": excluded,
        "warnings": warnings,
        "diagnostics": {"input_count": len(candidates), "passed_filter_count": len(passed), "eligible_count": len(eligible),
                        "duplicate_count": len(dedup_audit), "excluded_count": len(excluded), "review_count": len(review),
                        "returned_count": len(results), "source_list_count": source_count,
                        "fallback_used": policy["source"] == "rule_fallback" or degraded_features,
                        "rrf_active": active, "scoring_mode": "deterministic_with_optional_supplied_assessments"},
        "audit": {"request_hash": digest(request), "config_hash": digest(config), "engine_version": __version__,
                  "as_of": request["context"]["as_of"], "filters": filter_audit, "deduplication": dedup_audit,
                  "scoring": scoring_audit, "unselected_ids": sorted(item["id"] for item in eligible if item["id"] not in selected_ids)},
    }
    validate_schema(output, "output")
    assert_output_invariants(output, request)
    return output


def assert_output_invariants(output, request):
    """Also available to integrators validating stored responses."""
    from .util import ValidationError
    results = output["ranked_results"]
    all_ids = {candidate["id"] for candidate in request["candidates"]}
    ranked = [item["id"] for item in results]
    excluded = [item["id"] for item in output["excluded_results"]]
    review = [item["id"] for item in output["review_required"]]
    merged = [item["merged_id"] for item in output["audit"]["deduplication"]]
    unselected = output["audit"]["unselected_ids"]
    partition = ranked + excluded + review + merged + unselected
    if len(results) > request.get("top_k", 5) or [item["rank"] for item in results] != list(range(1, len(results) + 1)):
        raise ValidationError("Output top-k/rank invariant failed")
    if set(partition) != all_ids or len(partition) != len(set(partition)):
        raise ValidationError("Output candidate disposition partition failed")
    weights = output["policy"]["dimensions"]
    if abs(sum(item["weight"] for item in weights) - 1) > 1e-9 or any(not item["lower_bound"] - 1e-9 <= item["weight"] <= item["upper_bound"] + 1e-9 for item in weights):
        raise ValidationError("Output policy weight invariant failed")
