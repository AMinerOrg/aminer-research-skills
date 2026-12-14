"""Confidence-shrunk evidence features and clearly labelled offline fallbacks."""
import math

from .util import candidate_text, parse_time, pointer, tokens


def evaluate_dimension(candidate, dimension_id, definition, request, profile):
    observed, confidence, evidence = None, 0.0, []
    state, evaluator, limitation = "unknown", "missing", "No usable evidence; configured prior used."
    supplied = candidate.get("assessments", {}).get(dimension_id)
    metadata = candidate.get("metadata", {})
    date_key = "updated_at" if metadata.get("updated_at") else "published_at"
    date = metadata.get(date_key)
    future_date = (definition["scorer"] == "freshness" and date and
                   parse_time(date) > parse_time(request["context"]["as_of"]))
    if future_date:
        limitation = "Future timestamp relative to as_of; freshness unknown and prior used."
    elif supplied:
        observed, confidence = supplied["score"], supplied["confidence"]
        evidence = [{"path": item["path"], "value": pointer(candidate, item["path"]),
                     "source_candidate_id": candidate["id"]} for item in supplied["evidence"]]
        state, evaluator = "observed", supplied["evaluator"]
        limitation = "Supplied assessment and evidence have not been independently verified."
    elif definition["scorer"] == "lexical":
        query = tokens(request["query"])
        if query:
            observed = len(query & tokens(candidate_text(candidate))) / len(query)
            confidence, state, evaluator = .35, "inferred", "lexical_coverage_v1"
            paths = ["/title"] + ["/" + key for key in ("snippet", "content") if candidate.get(key)]
            evidence = [{"path": path, "value": pointer(candidate, path), "source_candidate_id": candidate["id"]}
                        for path in paths]
            limitation = "Lexical coverage fallback does not establish semantic relevance."
        else:
            limitation = "Query has no usable lexical tokens; configured prior used."
    elif definition["scorer"] == "freshness":
        key = date_key
        date = metadata.get(key)
        if date:
            age = (parse_time(request["context"]["as_of"]) - parse_time(date)).total_seconds() / 86400
            if age >= 0:
                observed = math.exp(-math.log(2) * age / profile["freshness_half_life_days"])
                confidence, state, evaluator = .7, "inferred", "date_half_life_v1"
                evidence = [{"path": f"/metadata/{key}", "value": date, "source_candidate_id": candidate["id"]}]
                limitation = "Provided date is unverified; recency does not imply correctness."
            else:
                limitation = "Future timestamp relative to as_of; freshness unknown and prior used."
    effective = definition["prior"] if observed is None else confidence * observed + (1 - confidence) * definition["prior"]
    return {"raw_score": observed, "effective_score": effective, "confidence": confidence, "state": state,
            "evaluator": evaluator, "evidence": evidence, "limitation": limitation}


def score_features(candidate, policy, config, request):
    profile = config["profiles"][policy["profile"]]
    features = {item["id"]: evaluate_dimension(candidate, item["id"], config["dimensions"][item["id"]], request, profile)
                for item in policy["dimensions"]}
    weighted = sum(item["weight"] * features[item["id"]]["effective_score"] for item in policy["dimensions"])
    confidence = sum(item["weight"] * features[item["id"]]["confidence"] for item in policy["dimensions"])
    # Absorb harmless floating-point epsilon at the schema's [0,1] boundary.
    return features, min(1.0, max(0.0, weighted)), min(1.0, max(0.0, confidence))
