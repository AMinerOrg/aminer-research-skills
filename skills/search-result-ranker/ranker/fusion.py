"""RRF and greedy MMR. All ties resolve by stable candidate id."""
from .util import similarity


def rrf(candidates, k):
    lists = {source["list_id"] for candidate in candidates for source in candidate.get("source_ranks", [])}
    active = len(lists) >= 2
    result = {}
    for candidate in candidates:
        # One (best) rank per source list, even after duplicate merging.
        ranks = {}
        for source in candidate.get("source_ranks", []):
            ranks[source["list_id"]] = min(ranks.get(source["list_id"], source["rank"]), source["rank"])
        raw = sum(1 / (k + rank) for rank in ranks.values()) if active else 0.0
        # Theoretical maximum, not candidate-batch-dependent min/max normalization.
        normalized = raw / (len(lists) / (k + 1)) if active else 0.0
        result[candidate["id"]] = (raw, min(1.0, normalized))
    return result, active, len(lists)


def mmr(scored, top_k, diversity_penalty):
    selected, remaining = [], list(scored)
    while remaining and len(selected) < top_k:
        def objective(item):
            redundancy = max((similarity(item["candidate"]["_text"], chosen["candidate"]["_text"]) for chosen in selected), default=0)
            return (1 - diversity_penalty) * item["final_score"] - diversity_penalty * redundancy
        evaluated = [(objective(item), item) for item in remaining]
        value, chosen = min(evaluated, key=lambda pair: (-pair[0], pair[1]["candidate"]["id"]))
        selected.append({**chosen, "mmr_score": value})
        remaining.remove(chosen)
    return selected
