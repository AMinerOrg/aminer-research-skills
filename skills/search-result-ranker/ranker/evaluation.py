"""Label-grounded evaluation, ablations and deterministic repeat checks."""
import copy
import math
import statistics
import time
from urllib.parse import urlsplit

from .pipeline import rank_request
from .util import ValidationError, digest
from .validation import validate_request, validate_schema


def ndcg(grades, ideal_grades, k):
    def dcg(values):
        return sum((2 ** grade - 1) / math.log2(index + 2) for index, grade in enumerate(values[:k]))
    ideal = dcg(sorted(ideal_grades, reverse=True))
    return dcg(grades) / ideal if ideal else 0.0


def metrics(ids, case, k):
    """Duplicate ground-truth units gain credit only on their first appearance."""
    qrels, eligible = case["qrels"], set(case["eligible_ids"])
    unit = {identity: identity for identity in qrels}
    for group in case.get("duplicate_groups", []):
        for identity in group:
            unit[identity] = min(group)
    ideal = {}
    for identity in eligible:
        ideal[unit[identity]] = max(ideal.get(unit[identity], 0), qrels[identity])
    seen, grades, violations, duplicates = set(), [], 0, 0
    for identity in ids[:k]:
        violations += identity not in eligible
        duplicates += unit[identity] in seen
        grades.append(qrels[identity] if identity in eligible and unit[identity] not in seen else 0)
        seen.add(unit[identity])
    relevant = sum(grade > 0 for grade in ideal.values())
    hits = sum(grade > 0 for grade in grades)
    reciprocal = next((1 / (index + 1) for index, grade in enumerate(grades) if grade > 0), 0.0)
    domains = [urlsplit(candidate.get("url") or "").hostname for candidate in case["request"]["candidates"] if candidate["id"] in ids[:k]]
    known_domains = [domain for domain in domains if domain]
    return {
        "ndcg_at_k": ndcg(grades, list(ideal.values()), k), "precision_at_k": hits / k,
        "recall_at_k": hits / relevant if relevant else 0.0, "mrr_at_k": reciprocal,
        "constraint_violation_rate": violations / len(ids[:k]) if ids[:k] else 0.0,
        "duplicate_rate": duplicates / len(ids[:k]) if ids[:k] else 0.0,
        "domain_diversity": len(set(known_domains)) / len(known_domains) if known_domains else None,
        "returned_count": len(ids[:k]), "eligible_relevant_units": relevant,
    }


def _validate_case(case, config):
    validate_request(case["request"], config)
    identities = {candidate["id"] for candidate in case["request"]["candidates"]}
    if set(case["qrels"]) != identities or not set(case["eligible_ids"]) <= identities:
        raise ValidationError("Evaluation needs qrels for every candidate and valid eligible_ids")
    if len(set(case["eligible_ids"])) != len(case["eligible_ids"]):
        raise ValidationError("Repeated eligible_ids")
    used = set()
    for group in case.get("duplicate_groups", []):
        if len(set(group)) < 2 or len(group) != len(set(group)) or not set(group) <= identities or used & set(group):
            raise ValidationError("Invalid/overlapping evaluation duplicate groups")
        if len({case["qrels"][identity] for identity in group}) != 1:
            raise ValidationError("Duplicate groups need consistent qrel labels")
        used.update(group)


def _variant(request, variant, config):
    request, config = copy.deepcopy(request), copy.deepcopy(config)
    if variant == "fixed_balanced":
        request.pop("policy_proposal", None)
        request.update(mode="fast", profile="balanced")
    elif variant == "scenario_profile":
        request.pop("policy_proposal", None)
        request["mode"] = "fast"
    elif variant == "selected_dimensions":
        request["mode"] = "adaptive"
        if "policy_proposal" in request:
            for dimension in request["policy_proposal"]["dimensions"]:
                dimension["delta"] = 0
    elif variant == "adaptive":
        request["mode"] = "adaptive"
    elif variant == "no_rrf":
        config["ranking"]["rrf_blend"] = 0
    elif variant == "no_mmr":
        config["ranking"]["mmr_lambda"] = 0
    return request, config


def evaluate(dataset, config, k=5, repeats=2):
    validate_schema(dataset, "evaluation")
    if not 1 <= k <= 100 or not 1 <= repeats <= 20:
        raise ValidationError("Evaluation k must be 1..100 and repeats 1..20")
    if len({case["id"] for case in dataset["cases"]}) != len(dataset["cases"]):
        raise ValidationError("Evaluation case ids must be unique")
    for case in dataset["cases"]:
        _validate_case(case, config)
    variants = ["raw_order", "fixed_balanced", "scenario_profile", "selected_dimensions", "adaptive", "no_rrf", "no_mmr"]
    rows = []
    for variant in variants:
        for case in dataset["cases"]:
            request, run_config = _variant(case["request"], variant, config)
            output = None
            elapsed, hashes, policies = [], [], []
            for _ in range(repeats):
                start = time.perf_counter()
                if variant == "raw_order":
                    ids = [candidate["id"] for candidate in request["candidates"]][:k]
                    value = ids
                else:
                    request["top_k"] = k
                    output = rank_request(request, run_config)
                    ids = [item["id"] for item in output["ranked_results"]]
                    value = output
                    policies.append(output["policy"]["policy_hash"])
                elapsed.append((time.perf_counter() - start) * 1000)
                hashes.append(digest(value))
            row = {"case_id": case["id"], "variant": variant, **metrics(ids, case, k),
                   "latency_ms_mean": statistics.mean(elapsed),
                   "repeat_output_agreement": sum(value == hashes[0] for value in hashes) / repeats,
                   "repeat_policy_agreement": sum(value == policies[0] for value in policies) / repeats if policies else None,
                   "model_calls_in_engine": 0, "external_assessment_cost": case.get("external_assessment_cost"),
                   "used_agent_proposal": bool(output and output["policy"]["source"] == "agent_proposal")}
            if output:
                feature_values = [feature for item in output["ranked_results"] for feature in item["score_breakdown"].values()]
                row["evidence_reference_coverage"] = sum(bool(item["evidence"]) for item in feature_values) / len(feature_values) if feature_values else 0.0
                row["mean_feature_confidence"] = statistics.mean(item["confidence"] for item in feature_values) if feature_values else 0.0
                row["unknown_feature_rate"] = sum(item["state"] == "unknown" for item in feature_values) / len(feature_values) if feature_values else 0.0
                row["status"] = output["status"]
            else:
                row.update(evidence_reference_coverage=None, mean_feature_confidence=None, unknown_feature_rate=None, status="baseline")
            rows.append(row)
    aggregate_keys = ["ndcg_at_k", "precision_at_k", "recall_at_k", "mrr_at_k", "constraint_violation_rate", "duplicate_rate",
                      "domain_diversity", "latency_ms_mean", "repeat_output_agreement", "repeat_policy_agreement",
                      "evidence_reference_coverage", "mean_feature_confidence", "unknown_feature_rate"]
    summary = {}
    for variant in variants:
        subset = [row for row in rows if row["variant"] == variant]
        summary[variant] = {key: statistics.mean(row[key] for row in subset if row[key] is not None)
                            if any(row[key] is not None for row in subset) else None for key in aggregate_keys}
    return {"dataset": dataset["name"], "dataset_hash": digest(dataset), "config_hash": digest(config),
            "k": k, "repeats": repeats, "case_count": len(dataset["cases"]), "summary": summary, "per_case": rows,
            "limitations": ["Synthetic fixtures are smoke checks, not evidence of ranking gains.",
                            "Evidence reference coverage checks traceability, not factual truth or entailment.",
                            "Repeat agreement measures frozen inputs, not new LLM generations or query paraphrases.",
                            "Latency includes validation; upstream search/LLM latency and unknown costs are excluded."]}
