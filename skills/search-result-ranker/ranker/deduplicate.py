"""Stable representatives; do not cherry-pick features across duplicates."""
import copy

from .util import similarity, tokens


def deduplicate(candidates, options):
    groups, audit = [], []
    for candidate in sorted(candidates, key=lambda item: item["id"]):
        match = None
        for representative in groups:
            same_url = (candidate["_canonical_url"] and candidate["_canonical_url"] == representative["_canonical_url"])
            exact = len(candidate["_text"]) >= 40 and candidate["_text"].casefold() == representative["_text"].casefold()
            sim = similarity(candidate["_text"], representative["_text"])
            near = (options["near_duplicate_enabled"] and
                    min(len(tokens(candidate["_text"])), len(tokens(representative["_text"]))) >= options["near_duplicate_min_tokens"] and
                    sim >= options["near_duplicate_threshold"])
            if same_url or exact or near:
                match = representative
                method = "canonical_url" if same_url else "exact_text" if exact else "near_text"
                break
        if match is None:
            groups.append(copy.deepcopy(candidate))
            continue
        conflicts = sorted(key for key in set(candidate.get("metadata", {})) | set(match.get("metadata", {}))
                           if candidate.get("metadata", {}).get(key) != match.get("metadata", {}).get(key))
        if candidate.get("assessments", {}) != match.get("assessments", {}):
            conflicts.append("assessments")
        audit.append({"representative_id": match["id"], "merged_id": candidate["id"], "method": method,
                      "similarity": sim, "conflicting_fields": conflicts})
        match["_input_ids"].append(candidate["id"])
        by_list = {source["list_id"]: source["rank"] for source in match.get("source_ranks", [])}
        for source in candidate.get("source_ranks", []):
            by_list[source["list_id"]] = min(source["rank"], by_list.get(source["list_id"], source["rank"]))
        match["source_ranks"] = [{"list_id": key, "rank": value} for key, value in sorted(by_list.items())]
    return groups, audit
