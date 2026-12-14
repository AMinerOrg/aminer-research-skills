"""Conservative URL canonicalization; no URL is ever fetched."""
import copy
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from .util import clean


def canonical_url(url):
    if not url:
        return None
    parts = urlsplit(url)
    host = parts.hostname.lower().encode("idna").decode("ascii")
    if ":" in host:
        host = f"[{host}]"
    if parts.port and (parts.scheme, parts.port) not in (("https", 443), ("http", 80)):
        host += f":{parts.port}"
    # Preserve retained query bytes/order; repeated parameters can be meaningful.
    query = "&".join(piece for piece in parts.query.split("&") if piece and not _tracking(piece))
    return urlunsplit((parts.scheme.lower(), host, parts.path or "/", query, ""))


def _tracking(piece):
    key = parse_qsl(piece, keep_blank_values=True)[0][0].casefold() if parse_qsl(piece, keep_blank_values=True) else ""
    return key.startswith("utm_") or key in ("gclid", "fbclid", "msclkid")


def normalize(candidates):
    result = []
    for raw in candidates:
        candidate = copy.deepcopy(raw)
        # Keep raw evidence-bearing fields intact so JSON pointers remain valid.
        candidate["_canonical_url"] = canonical_url(candidate.get("url"))
        candidate["_text"] = clean(" ".join(candidate.get(key) or "" for key in ("title", "snippet", "content")))
        candidate["_input_ids"] = [candidate["id"]]
        result.append(candidate)
    return result
