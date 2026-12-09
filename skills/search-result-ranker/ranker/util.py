"""Small deterministic text, date, evidence and serialization helpers."""
import hashlib
import json
import math
import re
import unicodedata
from datetime import datetime, timezone


class ValidationError(ValueError):
    """Invalid request, configuration or policy (never a ranking fallback)."""


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def parse_time(value):
    if not isinstance(value, str):
        raise ValidationError("Timestamp must be an RFC3339 string with a timezone")
    # datetime.fromisoformat alone accepts non-RFC3339 variants.
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value):
        raise ValidationError(f"Invalid RFC3339 timestamp: {value!r}")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return result.astimezone(timezone.utc)
    except ValueError as exc:
        raise ValidationError(f"Invalid timestamp: {value!r}") from exc


def clean(text):
    return " ".join(unicodedata.normalize("NFKC", text or "").split())


def tokens(text):
    text = clean(text).casefold()
    words = re.findall(r"[^\W_]+", text, flags=re.UNICODE)
    result = set()
    for word in words:
        # CJK character/bigram fallback; this is deliberately not a language model.
        for piece in re.findall(r"[\u3400-\u9fff]+|[^\u3400-\u9fff]+", word):
            if re.fullmatch(r"[\u3400-\u9fff]+", piece):
                result.update(piece)
                result.update(piece[i:i + 2] for i in range(len(piece) - 1))
            else:
                result.add(piece)
    return result


def similarity(a, b):
    left, right = tokens(a), tokens(b)
    return len(left & right) / len(left | right) if left and right else 0.0


def candidate_text(candidate):
    return " ".join(candidate.get(key) or "" for key in ("title", "snippet", "content"))


def pointer(document, path):
    if not path.startswith("/"):
        raise ValidationError("Evidence paths must be JSON pointers")
    current = document
    try:
        for part in path[1:].split("/"):
            if re.search(r"~(?![01])", part):
                raise ValidationError(f"Invalid JSON pointer escape: {path}")
            part = part.replace("~1", "/").replace("~0", "~")
            if isinstance(current, list):
                if not re.fullmatch(r"0|[1-9]\d*", part):
                    raise ValidationError(f"Invalid JSON pointer array index: {path}")
                current = current[int(part)]
            else:
                current = current[part]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValidationError(f"Evidence path does not exist: {path}") from exc
    return current


def assert_finite(value, path="$"):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValidationError(f"Non-finite number at {path}")
    if isinstance(value, dict):
        for key, item in value.items():
            assert_finite(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            assert_finite(item, f"{path}[{i}]")
