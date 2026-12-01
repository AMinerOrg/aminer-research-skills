"""Local JSON CLI; no search, HTTP clients, model downloads or hidden calls."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from .evaluation import evaluate
from .pipeline import rank_request
from .policy import plan_policy, planning_context
from .util import ValidationError
from .validation import load_config, read_json, validate_request


def write_json(value, output):
    payload = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if output == "-":
        sys.stdout.write(payload)
        return
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as handle:
            temporary = handle.name
            handle.write(payload)
        os.replace(temporary, target)
    finally:
        if temporary and Path(temporary).exists():
            Path(temporary).unlink()


def main(argv=None):
    # JSON is UTF-8 even when Windows redirects through a legacy code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Offline search-result post-processing. See README.md.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("rank", "plan", "planning-context", "validate", "evaluate"):
        child = subparsers.add_parser(name)
        child.add_argument("--input", required=True, help="Request JSON (evaluation dataset for evaluate)")
        child.add_argument("--output", default="-", help="Output JSON path, or - for stdout")
        child.add_argument("--config", help="Full custom configuration JSON; default config/default.json")
        if name == "evaluate":
            child.add_argument("--k", type=int, default=5)
            child.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args(argv)
    try:
        if args.output != "-" and Path(args.output).resolve() in {Path(args.input).resolve(), Path(args.config).resolve() if args.config else None}:
            raise ValidationError("Output must not overwrite input or configuration")
        config, request = load_config(args.config), read_json(args.input)
        if args.command == "evaluate":
            output = evaluate(request, config, args.k, args.repeats)
        else:
            request = validate_request(request, config)
            if args.command == "rank":
                output = rank_request(request, config)
            elif args.command == "plan":
                output = plan_policy(request, config)
            elif args.command == "planning-context":
                output = planning_context(request, config)
            else:
                plan_policy(request, config)
                output = {"valid": True, "request_id": request["request_id"]}
        write_json(output, args.output)
        return 0
    except (ValidationError, OSError, json.JSONDecodeError, UnicodeError) as exc:
        sys.stderr.write(json.dumps({"error": "invalid_input_or_io", "message": str(exc)}, ensure_ascii=False) + "\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
