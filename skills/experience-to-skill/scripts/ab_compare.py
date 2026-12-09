#!/usr/bin/env python3
"""Summarize paired real Agent runs; does not execute tasks or establish efficacy."""

import argparse
import json
import math
import sys
from pathlib import Path

from experience import decode, fields, require, text


def summarize(path):
    runs = {}
    allowed = {"elapsed_seconds", "tokens"}
    for number, line in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        require(bool(line.strip()), f"line {number}: blank record")
        row = decode(line)
        fields(row, {"task_id", "arm", "success", "tool_calls"}, f"line {number}", allowed)
        text(row["task_id"], "task_id")
        require(row["arm"] in ("without", "with"), "arm must be without or with")
        require(type(row["success"]) is bool, "success must be a boolean")
        require(type(row["tool_calls"]) is int and row["tool_calls"] >= 0, "tool_calls must be a nonnegative integer")
        for name in allowed & row.keys():
            value = row[name]
            require(type(value) in (int, float) and math.isfinite(value) and value >= 0, f"invalid {name}")
            if name == "tokens":
                require(type(value) is int, "tokens must be an integer")
        pair = runs.setdefault(row["task_id"], {})
        require(row["arm"] not in pair, f"duplicate task/arm: {row['task_id']}/{row['arm']}")
        pair[row["arm"]] = row
    require(bool(runs), "no results")
    for task, pair in runs.items():
        require(set(pair) == {"without", "with"}, f"missing pair for {task}")
    rows = [row for pair in runs.values() for row in pair.values()]
    for metric in allowed:
        require(sum(metric in row for row in rows) in (0, len(rows)), f"{metric}: supply for every run or none")
    result = {"task_pairs": len(runs), "arms": {}, "note": "Preliminary paired task results only; verify success using the environment."}
    for arm in ("without", "with"):
        subset = [pair[arm] for pair in runs.values()]
        result["arms"][arm] = {
            "completed": sum(row["success"] for row in subset),
            "total": len(subset),
            "success_rate": sum(row["success"] for row in subset) / len(subset),
            "mean_tool_calls": sum(row["tool_calls"] for row in subset) / len(subset),
        }
        for metric in sorted(allowed):
            if metric in subset[0]:
                result["arms"][arm]["mean_" + metric] = sum(row[metric] for row in subset) / len(subset)
    result["paired_outcomes"] = dict(zip(("both_succeeded", "only_with_succeeded", "only_without_succeeded", "both_failed"), (
        sum(pair["with"]["success"] and pair["without"]["success"] for pair in runs.values()),
        sum(pair["with"]["success"] and not pair["without"]["success"] for pair in runs.values()),
        sum(not pair["with"]["success"] and pair["without"]["success"] for pair in runs.values()),
        sum(not pair["with"]["success"] and not pair["without"]["success"] for pair in runs.values()),
    )))
    result["completed_difference_with_minus_without"] = result["arms"]["with"]["completed"] - result["arms"]["without"]["completed"]
    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--file", required=True, help="JSONL with paired without/with runs")
    args = cli.parse_args()
    try:
        print(json.dumps(summarize(args.file), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
