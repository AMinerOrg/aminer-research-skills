"""Draft 2020-12 schemas plus invariants JSON Schema cannot express."""
import copy
import json
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

from .util import ValidationError, assert_finite, parse_time, pointer

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT if (ROOT / "schemas" / "input.schema.json").exists() else Path(__file__).parent / "data"


def read_json(path):
    def reject_constant(value):
        raise ValidationError(f"Invalid JSON number: {value}")
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValidationError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result
    with Path(path).open(encoding="utf-8-sig") as handle:
        return json.load(handle, parse_constant=reject_constant, object_pairs_hook=unique_keys)


def validate_schema(value, name):
    assert_finite(value)
    schema = read_json(DATA / "schemas" / f"{name}.schema.json")
    errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value),
                    key=lambda error: str(list(error.absolute_path)))
    if errors:
        error = errors[0]
        raise ValidationError(f"{name} at {list(error.absolute_path)}: {error.message}")


def load_config(path=None):
    result = read_json(path or DATA / "config" / "default.json")
    validate_config(result)
    return result


def validate_config(config):
    validate_schema(config, "config")
    registry = config["dimensions"]
    if "relevance" not in registry:
        raise ValidationError("Registry must contain relevance")
    for name, profile in config["profiles"].items():
        weights = profile["weights"]
        if not 3 <= len(weights) <= 7 or "relevance" not in weights:
            raise ValidationError(f"Profile {name} needs 3..7 dimensions including relevance")
        if set(weights) - set(registry):
            raise ValidationError(f"Unregistered profile dimension in {name}")
        if abs(sum(weights.values()) - 1) > 1e-9 or weights["relevance"] < config["planning"]["relevance_floor"]:
            raise ValidationError(f"Invalid normalized weights for profile {name}")
        if any(weight > config["planning"]["weight_ceiling"] for weight in weights.values()):
            raise ValidationError(f"Profile weight exceeds ceiling: {name}")
    if "balanced" not in config["profiles"]:
        raise ValidationError("balanced fallback profile is required")


def validate_request(request, config):
    validate_schema(request, "input")
    if any(not request[key].strip() for key in ("request_id", "query")):
        raise ValidationError("request_id and query must not be whitespace-only")
    parse_time(request["context"]["as_of"])
    seen, ranks = set(), set()
    dimensions = config["dimensions"]
    for candidate in request["candidates"]:
        identity = candidate["id"]
        if not identity.strip():
            raise ValidationError("Candidate id must not be whitespace-only")
        if identity in seen:
            raise ValidationError(f"Duplicate candidate id: {identity}")
        seen.add(identity)
        if not candidate["title"].strip() or not any((candidate.get(k) or "").strip() for k in ("snippet", "content")):
            raise ValidationError(f"Candidate {identity} needs a title and substantive snippet/content")
        if candidate.get("url"):
            try:
                parsed = urlsplit(candidate["url"])
                parsed.port
            except ValueError as exc:
                raise ValidationError("Invalid URL or port") from exc
            if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
                raise ValidationError("Candidate URLs must be HTTP(S), with no credentials")
        for field in ("published_at", "updated_at"):
            value = candidate.get("metadata", {}).get(field)
            if value is not None:
                parse_time(value)
        lists = set()
        for source in candidate.get("source_ranks", []):
            key = (source["list_id"], source["rank"])
            if key in ranks or source["list_id"] in lists:
                raise ValidationError(f"Repeated source-list rank or list membership: {key}")
            lists.add(source["list_id"])
            ranks.add(key)
        for dimension, assessment in candidate.get("assessments", {}).items():
            if dimension not in dimensions:
                raise ValidationError(f"Unknown assessment dimension: {dimension}")
            for evidence in assessment["evidence"]:
                path = evidence["path"]
                if path.split("/")[1] not in ("title", "snippet", "content", "metadata", "url"):
                    raise ValidationError("Evidence must refer to candidate content or metadata, not other assessments")
                value = pointer(candidate, path)
                if value is None or isinstance(value, (dict, list)):
                    raise ValidationError(f"Evidence must resolve to a non-null scalar: {path}")
                if "quote" in evidence and (not isinstance(value, str) or evidence["quote"] not in value):
                    raise ValidationError(f"Evidence quote not found at {path}")
    from .filters import validate_constraints
    validate_constraints(request.get("constraints", []))
    profile = request.get("profile")
    if profile and profile not in config["profiles"]:
        raise ValidationError(f"Unknown profile: {profile}")
    return copy.deepcopy(request)
