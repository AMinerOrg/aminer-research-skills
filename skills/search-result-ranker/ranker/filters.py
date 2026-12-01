"""Typed allowlisted hard constraints with explicit unknown semantics."""
from urllib.parse import urlsplit

from .util import ValidationError, parse_time

FIELDS = {
    "license": "string", "language": "string", "source_type": "string",
    "domain": "string", "published_at": "date", "updated_at": "date",
    "price": "number", "open_access": "boolean",
}
OPS = {"string": {"eq", "neq", "in", "not_in", "contains"},
       "date": {"gte", "lte"}, "number": {"eq", "neq", "gte", "lte", "in", "not_in"},
       "boolean": {"eq", "neq"}}


def validate_constraints(constraints):
    for constraint in constraints:
        field, operator, value = constraint["field"], constraint["operator"], constraint["value"]
        kind = FIELDS.get(field)
        if kind is None or operator not in OPS[kind]:
            raise ValidationError(f"Unsupported constraint: {field}/{operator}")
        values = value if operator in ("in", "not_in") else [value]
        if not isinstance(values, list) or not values:
            raise ValidationError("in/not_in requires a nonempty array")
        for item in values:
            valid = ((kind in ("string", "date") and isinstance(item, str) and bool(item.strip())) or
                     (kind == "number" and isinstance(item, (float, int)) and not isinstance(item, bool)) or
                     (kind == "boolean" and isinstance(item, bool)))
            if not valid:
                raise ValidationError(f"Constraint type mismatch: {field}")
            if kind == "date":
                parse_time(item)


def get_field(candidate, field):
    if field == "source_type":
        return candidate["source_type"]
    if field == "domain":
        return urlsplit(candidate.get("url") or "").hostname
    return candidate.get("metadata", {}).get(field)


def check(candidate, constraints):
    failures, unknowns, checks = [], [], []
    for index, constraint in enumerate(constraints):
        value = get_field(candidate, constraint["field"])
        expected, op = constraint["value"], constraint["operator"]
        if value is None:
            state = "unknown"
            unknowns.append((index, constraint["on_unknown"]))
        else:
            if FIELDS[constraint["field"]] == "date":
                value, expected = parse_time(value), parse_time(expected)
            matches = {"eq": lambda: value == expected, "neq": lambda: value != expected,
                       "in": lambda: value in expected, "not_in": lambda: value not in expected,
                       "gte": lambda: value >= expected, "lte": lambda: value <= expected,
                       "contains": lambda: expected in value}[op]()
            state = "pass" if matches else "fail"
            if not matches:
                failures.append(index)
        checks.append({"constraint_index": index, "field": constraint["field"], "state": state})
    if failures or any(mode == "exclude" for _, mode in unknowns):
        status = "exclude"
    elif unknowns:
        status = "review"
    else:
        status = "pass"
    reasons = [f"constraint_failed:{i}" for i in failures] + [f"constraint_unknown:{i}:{mode}" for i, mode in unknowns]
    return status, reasons, checks


def filter_candidates(candidates, constraints):
    eligible, excluded, review, audit = [], [], [], []
    for candidate in candidates:
        status, reasons, checks = check(candidate, constraints)
        audit.append({"id": candidate["id"], "status": status, "checks": checks})
        if status == "pass":
            eligible.append(candidate)
        else:
            (review if status == "review" else excluded).append({"id": candidate["id"], "reason_codes": reasons})
    return eligible, excluded, review, audit
