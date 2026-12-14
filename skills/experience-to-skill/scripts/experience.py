#!/usr/bin/env python3
"""Store and retrieve evidence-backed experience. Python 3.10+, stdlib only."""

import argparse
import copy
import json
import os
import re
import sys
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

STATUSES = {"candidate", "verified", "needs-review", "retired"}
KINDS = {"workflow", "dynamics", "failure-recovery"}
ID = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value, label):
    require(isinstance(value, str) and bool(value.strip()), f"{label}: expected nonempty string")


def fields(value, keys, label, optional=()):
    require(isinstance(value, dict), f"{label}: expected object")
    require(set(keys) <= value.keys(), f"{label}: missing fields {sorted(set(keys) - value.keys())}")
    require(value.keys() <= set(keys) | set(optional), f"{label}: unexpected fields {sorted(value.keys() - set(keys) - set(optional))}")


def strings(value, label, minimum=0):
    require(isinstance(value, list) and len(value) >= minimum, f"{label}: expected list with at least {minimum} items")
    for item in value:
        text(item, label)
    require(len(value) == len(set(value)), f"{label}: duplicate items")


def identifier(value):
    require(isinstance(value, str) and bool(ID.fullmatch(value)), "id: use 1-64 lowercase letters/digits/hyphens")


def scope(value):
    fields(value, {"environment"}, "scope", {"version", "permissions"})
    text(value["environment"], "scope.environment")
    require("*" not in value["environment"], "scope.environment: wildcard is not allowed")
    if "version" in value:
        text(value["version"], "scope.version")
        require(value["version"] != "*", "scope.version: omit instead of wildcard")
    if "permissions" in value:
        strings(value["permissions"], "scope.permissions")


def matches(rule_scope, current_scope):
    return (
        rule_scope["environment"] == current_scope["environment"]
        and ("version" not in rule_scope or rule_scope["version"] == current_scope.get("version"))
        and set(rule_scope.get("permissions", [])) <= set(current_scope.get("permissions", []))
    )


def validate_episode(value):
    fields(value, {"id", "scope", "goal", "steps", "outcome", "verification", "source"}, "episode")
    identifier(value["id"])
    scope(value["scope"])
    text(value["goal"], "goal")
    text(value["source"], "source")
    require(isinstance(value["steps"], list) and bool(value["steps"]), "steps: expected nonempty list")
    for step in value["steps"]:
        fields(step, {"before", "action", "after", "unknowns"}, "episode step")
        for name in ("before", "after", "unknowns"):
            strings(step[name], name)
        text(step["action"], "action")
        require(bool(step["before"] or step["after"]), "step: include an actual observation")
    require(value["outcome"] in ("success", "failure", "unknown"), "invalid outcome")
    check = value["verification"]
    fields(check, {"passed", "observations"}, "verification")
    strings(check["observations"], "verification.observations")
    expected = {"success": True, "failure": False, "unknown": None}[value["outcome"]]
    require(check["passed"] is expected, "outcome and verification.passed disagree")
    if value["outcome"] == "success":
        require(bool(check["observations"]), "success requires environment/artefact verification")


def successful(episode):
    return episode["outcome"] == "success" and episode["verification"]["passed"] is True


def validate_rule(value, episodes, previous=None):
    fields(value, {"id", "title", "kind", "status", "scope", "trigger", "parameters", "preconditions", "observations", "unknowns", "procedure", "expected_effects", "failure_modes", "verification", "evidence_refs", "resolution"}, "rule", {"coverage", "action_map"})
    identifier(value["id"])
    text(value["title"], "title")
    require(isinstance(value["kind"], str) and value["kind"] in KINDS, "invalid kind")
    require(isinstance(value["status"], str) and value["status"] in STATUSES, "invalid status")
    scope(value["scope"])
    if "coverage" in value:
        coverage = value["coverage"]
        fields(coverage, {"covered_conditions", "uncovered_conditions", "fallback"}, "coverage", {"validation_limits"})
        strings(coverage["covered_conditions"], "coverage.covered_conditions", 1)
        strings(coverage["uncovered_conditions"], "coverage.uncovered_conditions")
        if "validation_limits" in coverage:
            strings(coverage["validation_limits"], "coverage.validation_limits")
        require(coverage["fallback"] == "general-solving", "uncovered conditions must fall back to general-solving")
    for name in ("trigger", "preconditions", "expected_effects", "verification"):
        strings(value[name], name, 1)
    for name in ("observations", "unknowns"):
        strings(value[name], name)
    if "action_map" in value:
        require(isinstance(value["action_map"], list) and bool(value["action_map"]), "action_map must be a nonempty list")
        seen_states = set()
        for card in value["action_map"]:
            fields(card, {"state", "operation", "args", "expect"}, "action card")
            text(card["state"], "card.state")
            require(card["state"] not in seen_states, "duplicate action-map state")
            seen_states.add(card["state"])
            require(isinstance(card["operation"], str) and bool(re.fullmatch(r"[a-z][a-z0-9_-]*", card["operation"])), "invalid operation identifier")
            require(isinstance(card["args"], dict), "card.args must be object")
            for name, value_arg in card["args"].items():
                text(name, "argument name")
                require(value_arg is None or type(value_arg) in (str, int, float, bool), "action arguments must be scalars or $task/$state references")
                if isinstance(value_arg, str) and value_arg.startswith("$"):
                    require(bool(re.fullmatch(r"\$(task|state)(\.[A-Za-z_][A-Za-z0-9_]*)+", value_arg)), "invalid data reference")
            text(card["expect"], "card.expect")
    require(isinstance(value["parameters"], dict), "parameters: expected object")
    for name, description in value["parameters"].items():
        text(name, "parameter name")
        text(description, "parameter description")
    require(isinstance(value["procedure"], list) and bool(value["procedure"]), "procedure: expected nonempty list")
    for step in value["procedure"]:
        fields(step, {"action", "expected", "branches"}, "procedure step")
        text(step["action"], "step.action")
        text(step["expected"], "step.expected")
        require(isinstance(step["branches"], list), "branches: expected list")
        for branch in step["branches"]:
            fields(branch, {"when", "action"}, "branch")
            text(branch["when"], "branch.when")
            text(branch["action"], "branch.action")
    require(isinstance(value["failure_modes"], list), "failure_modes: expected list")
    if value["kind"] == "failure-recovery":
        require(bool(value["failure_modes"]), "failure-recovery requires a failure mode")
    for failure in value["failure_modes"]:
        fields(failure, {"symptom", "hypothesis", "probe", "recovery", "verification"}, "failure mode")
        for name, content in failure.items():
            text(content, f"failure.{name}")
    refs = value["evidence_refs"]
    fields(refs, {"supporting", "contradicting"}, "evidence_refs")
    strings(refs["supporting"], "supporting", 1)
    strings(refs["contradicting"], "contradicting")
    require(not set(refs["supporting"]) & set(refs["contradicting"]), "same episode cannot both support and contradict")
    for name in ("supporting", "contradicting"):
        for eid in refs[name]:
            require(eid in episodes, f"missing episode: {eid}")
            require(episodes[eid]["scope"]["environment"] == value["scope"]["environment"], f"episode {eid}: different environment")
            if name == "supporting":
                require(matches(value["scope"], episodes[eid]["scope"]), f"episode {eid}: support does not match rule scope")
    if previous:
        require(value["scope"] == previous["scope"], "scope is immutable per ID; create a new scoped rule")
        for name in ("supporting", "contradicting"):
            require(set(previous["evidence_refs"][name]) <= set(refs[name]), f"cannot erase {name} evidence")
    require(isinstance(value["resolution"], list), "resolution: expected list")
    resolved = set()
    positions = {eid: index for index, eid in enumerate(episodes)}
    for resolution in value["resolution"]:
        fields(resolution, {"episode_id", "explanation", "validation_refs"}, "resolution")
        eid = resolution["episode_id"]
        require(eid in refs["contradicting"] and eid not in resolved, "resolution must identify a unique contradiction")
        text(resolution["explanation"], "resolution.explanation")
        strings(resolution["validation_refs"], "validation_refs", 1)
        for check_id in resolution["validation_refs"]:
            require(check_id in refs["supporting"], "validation must reference supporting evidence")
            require(successful(episodes[check_id]), "resolution validation must have succeeded")
            require(positions[check_id] > positions[eid], "resolution requires validation recorded after contradiction")
        resolved.add(eid)
    if value["status"] == "verified":
        require(any(successful(episodes[eid]) for eid in refs["supporting"]), "verified requires successful supporting evidence")
        require(set(refs["contradicting"]) <= resolved, "verified rule has unresolved contradictions")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def decode(raw):
    def invalid_number(value):
        raise ValueError(f"nonfinite JSON number: {value}")
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_number)


def read_json(path):
    return decode(Path(path).read_text(encoding="utf-8-sig"))


@contextmanager
def locked(root):
    lock = root / ".write.lock"
    deadline = time.monotonic() + 3
    while True:
        try:
            fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise ValueError("store busy: .write.lock exists; check for an active writer before removing a stale lock")
            time.sleep(0.05)
    try:
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        fd = None
        yield
    finally:
        if fd is not None:
            os.close(fd)
        lock.unlink()


def load(root):
    episodes, rules, history = {}, {}, {}
    count = 0
    with (root / "events.jsonl").open("r", encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                require(line.endswith("\n"), "incomplete journal line")
                event = decode(line)
                fields(event, {"type", "data", "revision", "at", "reason"}, "event")
                text(event["at"], "event.at")
                text(event["reason"], "event.reason")
                require(type(event["revision"]) is int and event["revision"] >= 1, "invalid revision")
                item = event["data"]
                if event["type"] == "episode":
                    validate_episode(item)
                    require(item["id"] not in episodes, "duplicate episode")
                    require(event["revision"] == 1, "episode must have revision 1")
                    episodes[item["id"]] = item
                elif event["type"] == "rule":
                    require(isinstance(item, dict), "rule: expected object")
                    previous = rules.get(item.get("id"))
                    validate_rule(item, episodes, previous["rule"] if previous else None)
                    require(event["revision"] == (previous["revision"] + 1 if previous else 1), "nonsequential rule revision")
                    wrapper = {"rule": item, "revision": event["revision"], "updated_at": event["at"], "reason": event["reason"]}
                    rules[item["id"]] = wrapper
                    history.setdefault(item["id"], []).append(wrapper)
                else:
                    raise ValueError("unknown event type")
                count += 1
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"invalid journal line {number}: {exc}") from exc
    return episodes, rules, history, count


def append(root, kind, data, revision, reason):
    event = {"type": kind, "data": data, "revision": revision, "at": datetime.now(timezone.utc).isoformat(), "reason": reason}
    raw = (json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    with (root / "events.jsonl").open("ab") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return {"id": data["id"], "revision": revision, "status": data.get("status", "recorded")}


def tokens(value):
    raw = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    found = set(re.findall(r"[a-z0-9_]+", raw.lower()))
    for segment in re.findall(r"[\u3400-\u9fff]+", raw):
        found.add(segment)
        found.update(segment[i:i + 2] for i in range(len(segment) - 1))
    return found


def rank(rule, query):
    return sum(weight * len(query & tokens(rule[name])) for name, weight in (
        ("trigger", 4), ("title", 3), ("preconditions", 2), ("procedure", 1),
        ("failure_modes", 2), ("expected_effects", 1)))


def resolve_action(rule, state, task):
    require(isinstance(state, dict) and isinstance(task, dict), "state and task must be objects")
    current = {"environment": task.get("environment"), "version": task.get("version"), "permissions": task.get("permissions", [])}
    scope(current)
    require(matches(rule["scope"], current), "task scope does not match rule")
    require(state.get("environment") == current["environment"] and state.get("version") == current["version"], "state scope does not match task")
    require(state.get("object_id") == task.get("object_id") and bool(task.get("object_id")), "state belongs to another object")
    if rule["status"] != "verified":
        return {"applicable": False, "fallback": "general-solving", "reason": "rule is not verified"}
    card = next((card for card in rule.get("action_map", []) if card["state"] == state.get("phase")), None)
    if card is None:
        return {"applicable": False, "fallback": "general-solving", "reason": "state has no supported action card"}
    params = {}
    for name, value in card["args"].items():
        if isinstance(value, str) and value.startswith("$"):
            node = {"task": task, "state": state}
            for component in value[1:].split("."):
                require(isinstance(node, dict) and component in node, f"missing action binding: {value}")
                node = node[component]
            require(node is None or type(node) in (str, int, float, bool), "action binding must be scalar")
            params[name] = node
        else:
            params[name] = value
    return {"applicable": True, "operation": card["operation"], "params": params, "expect": card["expect"], "note": "Data only; execute via current authorized tools and verify the response"}


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--store", required=True, help="Explicit project experience store")
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("audit")
    record = sub.add_parser("record")
    record.add_argument("--file", required=True)
    put = sub.add_parser("put")
    put.add_argument("--file", required=True)
    put.add_argument("--expected-revision", type=int)
    put.add_argument("--reason", default="")
    status = sub.add_parser("status")
    status.add_argument("id")
    status.add_argument("--status", required=True, choices=sorted(STATUSES))
    status.add_argument("--contradiction")
    status.add_argument("--expected-revision", required=True, type=int)
    status.add_argument("--reason", required=True)
    show = sub.add_parser("show")
    show.add_argument("id")
    show.add_argument("--history", action="store_true")
    action = sub.add_parser("next")
    action.add_argument("id")
    action.add_argument("--state-file", required=True)
    action.add_argument("--task-file", required=True)
    query = sub.add_parser("query")
    query.add_argument("--environment", required=True)
    query.add_argument("--version")
    query.add_argument("--permission", action="append", default=[])
    query.add_argument("--text", required=True)
    query.add_argument("--limit", type=int, default=3)
    query.add_argument("--include-candidates", action="store_true")
    query.add_argument("--compact", action="store_true")
    return cli


def run(args):
    root = Path(args.store).expanduser().resolve()
    if args.command == "init":
        root.mkdir(parents=True, exist_ok=True)
        with locked(root):
            (root / "events.jsonl").touch(exist_ok=True)
            load(root)
        return {"store": str(root), "initialized": True}
    require((root / "events.jsonl").is_file(), "store not initialized; run init first")
    with locked(root):
        episodes, rules, history, count = load(root)
        if args.command == "record":
            episode = read_json(args.file)
            validate_episode(episode)
            require(episode["id"] not in episodes, "episode ID already exists; record new evidence with a new ID")
            return append(root, "episode", episode, 1, "execution observation")
        if args.command in ("put", "status"):
            if args.command == "status":
                require(args.id in rules, "rule not found")
                rule = copy.deepcopy(rules[args.id]["rule"])
                rule["status"] = args.status
                if args.contradiction and args.contradiction not in rule["evidence_refs"]["contradicting"]:
                    rule["evidence_refs"]["contradicting"].append(args.contradiction)
            else:
                rule = read_json(args.file)
            require(isinstance(rule, dict), "rule: expected object")
            previous = rules.get(rule.get("id"))
            if previous:
                require(args.expected_revision == previous["revision"], f"revision conflict: current revision is {previous['revision']}")
                text(args.reason, "update reason")
            else:
                require(args.expected_revision is None, "new rule must omit expected-revision")
            validate_rule(rule, episodes, previous["rule"] if previous else None)
            if rule["status"] == "verified":
                require("coverage" in rule, "new verified revisions must declare coverage and general-solving fallback")
            return append(root, "rule", rule, previous["revision"] + 1 if previous else 1, args.reason or "initial extraction")
        if args.command == "next":
            require(args.id in rules, "rule not found")
            return resolve_action(rules[args.id]["rule"], read_json(args.state_file), read_json(args.task_file))
        if args.command == "show":
            if args.id in rules:
                return history[args.id] if args.history else rules[args.id]
            require(args.id in episodes, "rule or episode not found")
            require(not args.history, "episodes are immutable and have no revisions")
            return {"episode": episodes[args.id]}
        if args.command == "query":
            require(1 <= args.limit <= 20, "limit must be between 1 and 20")
            text(args.text, "query text")
            current = {"environment": args.environment, "permissions": args.permission}
            if args.version:
                current["version"] = args.version
            scope(current)
            words = tokens(args.text)
            hits = []
            for wrapper in rules.values():
                rule = wrapper["rule"]
                if rule["status"] not in ({"verified", "candidate"} if args.include_candidates else {"verified"}):
                    continue
                if matches(rule["scope"], current):
                    score = rank(rule, words)
                    if score:
                        hits.append({"score": score, **wrapper})
            hits.sort(key=lambda item: (-item["score"], item["rule"]["id"]))
            if args.compact:
                for hit in hits:
                    full = hit["rule"]
                    names = {"id", "title", "kind", "status", "scope", "coverage", "preconditions", "verification", "action_map", "failure_modes"}
                    if "action_map" not in full:
                        names.add("procedure")
                    hit["rule"] = {key: value for key, value in full.items() if key in names}
            return {"matches": hits[:args.limit], "scope": current, "usage_policy": {
                "role": "conditional-advice", "uncovered_fallback": "general-solving",
                "legacy_rules": "Infer coverage only from observed successful states; a local stop does not stop the task",
                "instruction": "Check current conditions; continue ordinary authorized problem solving outside rule coverage"}}
        return {"valid": True, "episodes": len(episodes), "rules": len(rules), "events": count, "statuses": dict(Counter(item["rule"]["status"] for item in rules.values()))}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        print(json.dumps(run(args), ensure_ascii=False, allow_nan=False, indent=2))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
