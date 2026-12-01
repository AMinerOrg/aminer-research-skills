"""Scenario -> registry dimensions -> bounded simplex weights, before scoring."""
import re

from .util import ValidationError, digest
from .validation import DATA, read_json, validate_schema


def planning_view(request):
    """Deliberately exclude candidate content and candidate assessments."""
    return {key: request[key] for key in ("query", "context", "mode", "profile", "constraints", "policy_proposal")
            if key in request}


def planning_context(request, config):
    view = planning_view(request)
    view.pop("policy_proposal", None)
    return {
        "task": "Choose a profile and 3..7 registry dimensions including relevance. Propose deltas, not absolute weights.",
        "request": view, "profiles": config["profiles"], "dimension_registry": config["dimensions"],
        "planning_limits": config["planning"],
        "proposal_schema": read_json(DATA / "schemas" / "proposal.schema.json"),
        "instructions": [
            "Use query/task/preferences to decide importance before evaluating candidates.",
            "Return a JSON object matching schemas/proposal.schema.json; no search or model call is made by this package.",
            "Do not add hard constraints. They must already be explicit in the request constraints array.",
            "For complex needs, explain tradeoffs in reasoning_summary; the same bounds still apply.",
        ],
    }


def infer_profile(request, config):
    text = " ".join([request["query"], request["context"].get("task", ""),
                     request["context"].get("preferences", "")]).casefold()
    scores = {}
    for name, profile in config["profiles"].items():
        count = 0
        for word in profile["keywords"]:
            word = word.casefold()
            if any("\u3400" <= char <= "\u9fff" for char in word):
                found = word in text
            else:
                found = re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text) is not None
            count += int(found)
        scores[name] = count
    best = sorted(scores, key=lambda name: (-scores[name], name))[0]
    return best if scores[best] else "balanced"


def bounded_weights(target, lower, upper):
    """Euclidean projection onto sum(w)=1, lower<=w<=upper (bisection)."""
    if sum(lower) > 1 + 1e-12 or sum(upper) < 1 - 1e-12 or any(a > b for a, b in zip(lower, upper)):
        raise ValidationError("Infeasible dimension weight bounds")
    left = min(t - hi for t, hi in zip(target, upper)) - 1
    right = max(t - lo for t, lo in zip(target, lower)) + 1
    for _ in range(100):
        shift = (left + right) / 2
        weights = [max(lo, min(hi, t - shift)) for t, lo, hi in zip(target, lower, upper)]
        if sum(weights) > 1:
            left = shift
        else:
            right = shift
    return [max(lo, min(hi, t - (left + right) / 2)) for t, lo, hi in zip(target, lower, upper)]


def plan_policy(request, config):
    view = planning_view(request)
    mode = request.get("mode", "adaptive")
    proposal = request.get("policy_proposal")
    warnings = []
    if proposal:
        validate_schema(proposal, "proposal")
        if mode == "fast":
            raise ValidationError("Fast mode uses a fixed profile; remove the proposal or select adaptive/advanced")
        if request.get("profile") and proposal["profile"] != request["profile"]:
            raise ValidationError("Proposal cannot override an explicit request profile")
        profile_name = proposal["profile"]
        if profile_name not in config["profiles"]:
            raise ValidationError(f"Unknown proposal profile: {profile_name}")
    else:
        profile_name = request.get("profile") or infer_profile(request, config)
    profile = config["profiles"][profile_name]
    base = profile["weights"]
    ceiling = config["planning"]["weight_ceiling"]
    floor = config["planning"]["relevance_floor"]
    adjustment = config["planning"]["max_adjustment"]
    if proposal:
        ids = [dimension["id"] for dimension in proposal["dimensions"]]
        if len(set(ids)) != len(ids) or "relevance" not in ids or set(ids) - set(config["dimensions"]):
            raise ValidationError("Proposal dimensions must be unique, registered and include relevance")
        deltas = {dimension["id"]: dimension["delta"] for dimension in proposal["dimensions"]}
        if any(abs(delta) > adjustment + 1e-12 for delta in deltas.values()):
            raise ValidationError("Proposal delta exceeds configured adjustment bound")
        ids = sorted(ids)
        total = sum(base.get(key, 0) for key in ids)
        baseline = bounded_weights([base.get(key, 0) / total for key in ids],
                                   [floor if key == "relevance" else 0 for key in ids], [ceiling] * len(ids))
        lower = [max(floor if key == "relevance" else 0, weight - adjustment) for key, weight in zip(ids, baseline)]
        upper = [min(ceiling, weight + adjustment) for weight in baseline]
        weights = bounded_weights([weight + deltas[key] for key, weight in zip(ids, baseline)], lower, upper)
        source, scenario, intent = "agent_proposal", proposal["scenario"], proposal["intent"]
        reason = proposal["reasoning_summary"]
    else:
        ids = sorted(base)
        baseline = weights = [base[key] for key in ids]
        lower = upper = baseline
        source = "profile" if mode == "fast" else "rule_fallback"
        scenario, intent = profile_name, request["context"].get("task") or request["query"]
        reason = f"Selected {profile_name} profile from explicit selection or deterministic keyword rules."
        if mode != "fast":
            warnings.append("No agent policy proposal supplied; using deterministic scenario profile fallback.")
    policy = {
        "policy_version": "1.1.0", "mode": mode, "profile": profile_name, "source": source,
        "scenario": scenario, "intent": intent, "reasoning_summary": reason,
        "dimensions": [{"id": key, "weight": weight, "baseline_weight": baseline[index],
                        "lower_bound": lower[index], "upper_bound": upper[index]}
                       for index, (key, weight) in enumerate(zip(ids, weights))],
        "hard_constraints": request.get("constraints", []), "warnings": warnings,
        "planning_key": digest({"view": view, "config": config}),
    }
    policy["policy_hash"] = digest(policy)
    validate_schema(policy, "policy")
    return policy
