"""Template explanations only describe recorded features and constraint state."""


def explain(item, policy, rank):
    candidate, features = item["candidate"], item["features"]
    weights = {dimension["id"]: dimension["weight"] for dimension in policy["dimensions"]}
    supported = sorted((key for key in features if features[key]["state"] != "unknown" and features[key]["confidence"] > 0),
                       key=lambda key: (-weights[key] * features[key]["effective_score"], key))
    details = "; ".join(f"{key}={features[key]['effective_score']:.3f} ({features[key]['evaluator']})" for key in supported[:3])
    unknown = [key for key in features if features[key]["state"] == "unknown"]
    reason = "Passes all explicit hard constraints. " + (f"Recorded scoring signals: {details}." if details else "No supported scoring signals; ranking uses priors.")
    if unknown:
        reason += " Unknown dimensions use priors: " + ", ".join(unknown) + "."
    return {
        "rank": rank, "id": candidate["id"], "title": candidate["title"], "url": candidate.get("url"),
        "canonical_url": candidate["_canonical_url"], "source_type": candidate["source_type"],
        "final_score": item["final_score"], "weighted_score": item["weighted_score"],
        "rrf_score": item["rrf_score"], "rrf_normalized": item["rrf_normalized"],
        "mmr_score": item["mmr_score"], "confidence": item["confidence"], "score_breakdown": features,
        "constraint_status": "pass", "recommendation_reason": reason,
        "limitations": sorted({feature["limitation"] for feature in features.values() if feature["limitation"]}),
        "merged_candidate_ids": sorted(identity for identity in candidate["_input_ids"] if identity != candidate["id"]),
        "source_ranks": sorted(candidate.get("source_ranks", []), key=lambda source: source["list_id"]),
    }
