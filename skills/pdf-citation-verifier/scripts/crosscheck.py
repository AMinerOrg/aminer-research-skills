#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-index re-verification for pdf-citation-verifier results.

AMiner SearchPro is paper-centric: it under-covers Chinese-language journals,
monographs, freshly posted preprints, standards, and local publications. Those
land as `FAKE` / `LIKELY_FAKE` even when the reference is perfectly real. This
script takes the JSON already written by `verify_pdf.py --output`, re-queries
Crossref and OpenAlex for every suspicious record, and downgrades the ones that
turn out to exist.

Design contract:

- Only ever relaxes a verdict. A record can move `FAKE`/`LIKELY_FAKE` ->
  `NEEDS_REVIEW`; nothing is ever escalated, so this pass cannot introduce a new
  false accusation.
- Never invents a verdict from a failed lookup. If both sources are unreachable,
  the record keeps its original status and the run reports `sources_failed`.
- Never touches records that carry a URL. Those belong to the website-citation
  pass in SKILL.md, which has better evidence than any index.
- Only title similarity >= 0.85 counts as a hit. A title match with a completely
  disjoint author set is reported as `author_swap` and keeps its original
  verdict -- copying a real title while swapping authors is the one pattern that
  must stay flagged.
- Never mutates the input payload. Audited records (with the relaxed `status`)
  are written to `refined_records`, and every one of them keeps its pre-audit
  verdict in `cross_index.original_status`, so the "before" side of the
  comparison is always available.

Usage::

    python3 scripts/crosscheck.py --input result.json
    python3 scripts/crosscheck.py --input result.json --output result.refined.json
    python3 scripts/crosscheck.py --input result.json --sources crossref
    python3 scripts/crosscheck.py --input result.json --lang en

No third-party dependencies: standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher

VERSION = "1.0.0"

USER_AGENT = (
    "pdf-citation-verifier/1.0 "
    "(+https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/pdf-citation-verifier)"
)

REQUEST_TIMEOUT = 20
RETRY_BACKOFF = 2.0
ROWS = 3

# `reason` strings and the terminal summary end up in user-facing output, so they
# follow the same language routing as `render_report.py --lang`.
LANG = "zh"

REASONS = {
    "has_url": (
        "carries a URL; left to the website-citation pass",
        "有 URL，交给 website-citation pass",
    ),
    "coverage_boundary": (
        "points to a non-paper resource (%s); missing from a paper index proves nothing",
        "指向非论文型资源（%s）；索引未收录不代表不存在",
    ),
    "no_identifier": (
        "no usable title, nothing to query",
        "缺标题，无法检索",
    ),
    "sources_failed": (
        "every index was unreachable; not re-checked in this run",
        "数据源全部不可达，本次无法复核",
    ),
    "no_hit": (
        "neither Crossref nor OpenAlex returned a hit",
        "Crossref / OpenAlex 均未命中",
    ),
    "no_similar": (
        "no candidate title is similar enough; verdict kept",
        "候选记录与标题均不相似，维持原判",
    ),
    "below_threshold": (
        "best title similarity %.2f < %.2f; verdict kept",
        "最高标题相似度 %.2f < %.2f，维持原判",
    ),
    "no_authors": (
        "title matches (%.2f) but the candidate has no author field, so an author "
        "swap cannot be ruled out",
        "标题高度一致（%.2f），但候选缺作者字段，无法排除作者调包",
    ),
    "author_swap": (
        "title matches but the author sets are disjoint - author swap, verdict kept",
        "标题一致但作者集合完全不重合——作者调包，维持判假",
    ),
    "downgraded": (
        "indexed by %s (title %.2f, authors overlap); missing from AMiner does not "
        "mean missing",
        "已被 %s 收录（标题 %.2f、作者重合），AMiner 未收录不等于不存在",
    ),
}


def _reason(key: str, lang: str, *args: object) -> str:
    template = REASONS[key][0 if lang == "en" else 1]
    return template % args if args else template

# 标题相似度门槛。低于此值不算命中，宁可保留原判也不放宽。
TITLE_MATCH = 0.85

# 词序守卫：最长连续公共词串占标题词数的比例。低于此值即视为「同词不同篇」。
# 同一批词换个顺序往往就是另一篇论文（`Is Attention All You Need?` vs
# `Attention Is All You Need`），但主副标题互换（`BERT: ...`）仍是同一篇，
# 所以用连续词串而不是 bigram，后者会把副标题互换误判为不同论文。
ORDER_GUARD = 0.75

SUSPECT_STATUSES = {"FAKE", "LIKELY_FAKE"}
ALL_STATUSES = ["REAL", "LIKELY_REAL", "NEEDS_REVIEW", "LIKELY_FAKE", "FAKE"]

URL_RE = re.compile(r"https?://[^\s<>\"'()]+")

# Windows-1252 被误当 Latin-1 解码时的典型产物
MOJIBAKE_MAP = {
    "\u00e2\u20ac\u2122": "'",
    "\u00e2\u20ac\u02dc": "'",
    "\u00e2\u20ac\u0153": '"',
    "\u00e2\u20ac\u009d": '"',
    "\u00e2\u20ac\u201c": "\u2013",
    "\u00e2\u20ac\u201d": "\u2014",
    "\u00e2\u20ac\u00a6": "\u2026",
    "\u00c3\u00a9": "\u00e9",
    "\u00c3\u00a8": "\u00e8",
    "\u00c3\u00b6": "\u00f6",
    "\u00c3\u00bc": "\u00fc",
    "\u00c3\u00a4": "\u00e4",
    "\u00c3\u00a1": "\u00e1",
    "\u00c3\u00ad": "\u00ed",
    "\u00c3\u00b3": "\u00f3",
    "\u00c3\u00ba": "\u00fa",
    "\u00c3\u00b1": "\u00f1",
    "\u00c3\u00a7": "\u00e7",
    "\u00c2\u00a0": " ",
}

# 非论文型学术资源：索引未命中毫无意义，交由 website-citation pass 处理。
COVERAGE_DOMAINS = (
    "zenodo.org", "figshare.com", "datadryad.org", "osf.io", "huggingface.co",
    "kaggle.com", "openml.org", "paperswithcode.com",
    "github.com", "gitlab.com", "bitbucket.org", "pypi.org", "cran.r-project.org",
    "npmjs.com", "sourceforge.net", "readthedocs.io",
    "iso.org", "iec.ch", "ieee.org", "w3.org", "rfc-editor.org", "ietf.org",
    "niso.org", "ansi.org", "itu.int", "unicode.org",
    "europa.eu", "who.int", "worldbank.org", "oecd.org", "un.org",
    "nist.gov", "nih.gov", "nsf.gov",
)

# 数据集/软件常以 DOI 而非 URL 出现在参考文献里，查 Crossref 必然落空
# （它们登记在 DataCite），所以按注册前缀识别，避免白跑一遍索引。
COVERAGE_DOI_PREFIXES = {
    "10.5281/zenodo": "zenodo.org",
    "10.6084/m9.figshare": "figshare.com",
    "10.5061/dryad": "datadryad.org",
    "10.17605/osf.io": "osf.io",
}


# --------------------------------------------------------------------------
# Text normalisation
# --------------------------------------------------------------------------
def fix_mojibake(text: str) -> str:
    """Repair the UTF-8 / Windows-1252 double-decode seen in harvested PDFs."""
    if not text:
        return ""
    out = text
    for bad, good in MOJIBAKE_MAP.items():
        out = out.replace(bad, good)
    return out


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def norm_title(text: str) -> str:
    """Lowercase, strip accents and punctuation, collapse whitespace."""
    t = fix_mojibake(text or "")
    t = strip_accents(t).lower()
    t = re.sub(r"\{|\}|\\[a-z]+", " ", t)                    # BibTeX leftovers
    t = re.sub(r"[^a-z0-9\u4e00-\u9fff ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _longest_run(a: list[str], b: list[str]) -> int:
    """Length of the longest contiguous run of identical tokens."""
    best = 0
    for i in range(len(a)):
        for j in range(len(b)):
            k = 0
            while i + k < len(a) and j + k < len(b) and a[i + k] == b[j + k]:
                k += 1
            if k > best:
                best = k
    return best


def title_similarity(a: str, b: str) -> float:
    """Token Jaccard against character-sequence ratio, whichever is higher.

    Short titles lean on the character ratio, longer ones on the token set, so
    word-order differences and minor typos do not cause a miss.

    Word order is guarded separately. `Is Attention All You Need?` is a different
    paper from `Attention Is All You Need` yet shares every token, and a set-based
    score alone rates the pair as identical. When the bigram overlap is poor the
    pair is treated as a different work, no matter how high the unigram score is.
    """
    na, nb = norm_title(a), norm_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = na.split(), nb.split()
    # 词级前缀：索引标题常比 PDF 里多出副标题或刊名（BERT 的
    # "for Language Understanding"），短的是长的前缀即为同一篇。
    if len(ta) >= 2 and len(tb) >= 2:
        short, longer = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
        if longer[: len(short)] == short:
            return 0.95
    sa, sb = set(ta), set(tb)
    jac = len(sa & sb) / len(sa | sb) if (sa | sb) else 0.0
    seq = SequenceMatcher(None, na, nb).ratio()
    score = max(jac, seq) if (len(sa) < 4 or len(sb) < 4) else max(jac, seq * 0.95)
    if len(ta) >= 2 and len(tb) >= 2:
        # 以较短标题为基准：索引里的标题常比 PDF 里的多出副标题或刊名，
        # 那属于同一篇；只有连续词串在短标题里都断掉，才是换了一篇。
        run = _longest_run(ta, tb) / min(len(ta), len(tb))
        if run < ORDER_GUARD:
            score = min(score, run)
    return score


def split_authors(raw: str) -> list[str]:
    """Split an author string into family names (BibTeX `and`, `;`, commas)."""
    if not raw:
        return []
    s = re.sub(r"[{}]", "", fix_mojibake(raw))
    out = []
    for part in re.split(r"\s+and\s+|;|\n", s, flags=re.I):
        part = part.strip().strip(",").strip()
        if not part:
            continue
        fam = part.split(",")[0].strip() if "," in part else (part.split() or [part])[-1]
        fam = re.sub(r"[^a-z\u4e00-\u9fff\- ]", "", strip_accents(fam).lower()).strip()
        if fam and fam not in ("et", "al", "others"):
            out.append(fam)
    return out


def author_overlap(a: list[str], b: list[str]) -> float:
    """Overlap of family-name sets, relative to the smaller set (tolerates et al.)."""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    inter = sa & sb
    if not inter:
        return 0.0
    return len(inter) / min(len(sa), len(sb))


def extract_doi(text: str) -> str | None:
    m = re.search(r"10\.\d{4,9}/[^\s,;}\"']+", text or "")
    if not m:
        return None
    return m.group(0).rstrip(".").rstrip(")")


def find_urls(text: str) -> list[str]:
    seen, out = set(), []
    for u in URL_RE.findall(text or ""):
        u = u.rstrip(".,;)")
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out


def coverage_kind(text: str) -> str | None:
    """Return the covered resource kind when `text` points outside paper indexes."""
    low = (text or "").lower()
    for dom in COVERAGE_DOMAINS:
        if dom in low:
            return dom
    for prefix, dom in COVERAGE_DOI_PREFIXES.items():
        if prefix in low:
            return dom
    return None


# --------------------------------------------------------------------------
# Index queries
# --------------------------------------------------------------------------
@dataclass
class Candidate:
    source: str
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    doi: str = ""
    url: str = ""
    type: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class SourceError(Exception):
    pass


_CACHE: dict[str, dict] = {}


def _http_json(url: str) -> dict:
    """GET JSON with one retry on 429/503. Cache is per-process only."""
    if url in _CACHE:
        return _CACHE[url]
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    data = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt == 0:
                time.sleep(RETRY_BACKOFF)
                continue
            raise SourceError("HTTP %s" % e.code) from e
        except Exception as e:                                # noqa: BLE001
            raise SourceError("%s: %s" % (type(e).__name__, e)) from e
    if data is None:
        raise SourceError("empty response")
    _CACHE[url] = data
    return data


def _crossref_candidate(it: dict) -> Candidate:
    authors = [
        re.sub(r"[^a-z\u4e00-\u9fff\- ]", "", (a.get("family") or "").strip().lower())
        for a in it.get("author") or []
    ]
    parts = (it.get("issued") or {}).get("date-parts") or [[None]]
    year = parts[0][0] if parts and parts[0] else None
    return Candidate(
        source="crossref",
        title=fix_mojibake(" ".join(it.get("title") or [])),
        authors=[a for a in authors if a],
        year=int(year) if year else None,
        venue=" ".join(it.get("container-title") or []),
        doi=it.get("DOI") or "",
        url=it.get("URL") or "",
        type=it.get("type") or "",
    )


def query_crossref(query: str, rows: int = ROWS) -> list[Candidate]:
    url = (
        "https://api.crossref.org/works?query.bibliographic="
        + urllib.parse.quote(query)
        + "&rows=%d&select=title,author,issued,container-title,DOI,URL,type" % rows
    )
    items = (_http_json(url).get("message") or {}).get("items") or []
    return [_crossref_candidate(it) for it in items]


def query_crossref_doi(doi: str) -> list[Candidate]:
    """Direct DOI lookup. A DOI is authoritative, so it beats title search."""
    d = (doi or "").strip().lower()
    if not d:
        return []
    url = "https://api.crossref.org/works/" + urllib.parse.quote(d)
    try:
        data = _http_json(url)
    except SourceError as e:
        # 404 means "this DOI is not in Crossref", which is a miss, not an outage.
        if "404" in str(e):
            return []
        raise
    msg = data.get("message") or {}
    if not msg or not (msg.get("title") or msg.get("DOI")):
        return []
    return [_crossref_candidate(msg)]


def query_openalex(query: str, rows: int = ROWS) -> list[Candidate]:
    url = (
        "https://api.openalex.org/works?search="
        + urllib.parse.quote(query)
        + "&per-page=%d" % rows
    )
    out = []
    for it in _http_json(url).get("results") or []:
        authors = []
        for a in it.get("authorships") or []:
            name = ((a.get("author") or {}).get("display_name") or "").strip()
            fam = name.split()[-1].lower() if name else ""
            fam = re.sub(r"[^a-z\u4e00-\u9fff\- ]", "", fam)
            if fam:
                authors.append(fam)
        loc = it.get("primary_location") or {}
        src = (loc.get("source") or {}) if isinstance(loc, dict) else {}
        out.append(
            Candidate(
                source="openalex",
                title=fix_mojibake(it.get("title") or it.get("display_name") or ""),
                authors=authors,
                year=it.get("publication_year"),
                venue=src.get("display_name") or "",
                doi=(it.get("doi") or "").replace("https://doi.org/", ""),
                url=it.get("id") or "",
                type=it.get("type") or "",
            )
        )
    return out


SOURCES = {
    "crossref": query_crossref,
    "openalex": query_openalex,
}


# --------------------------------------------------------------------------
# Re-verification
# --------------------------------------------------------------------------
def record_list(payload: dict) -> tuple[list[dict], str]:
    """Find the record array, preferring the post-filter one.

    Returns the array and a descriptive label used as `refined_summary.audited_array`,
    so a reader can tell which array was audited without opening the file.
    """
    details = payload.get("details") or {}
    for value, label in (
        (payload.get("filtered_records"), "filtered_records"),
        (details.get("records"), "details.records"),
        (payload.get("records"), "records"),
    ):
        if isinstance(value, list):
            return value, label
    return [], ""


def _declared_authors(rec: dict) -> list[str]:
    raw = rec.get("raw") or ""
    found = split_authors(raw)
    if found:
        return found
    first = rec.get("first_author") or ""
    return [a for a in split_authors(first) if a]


def _query_text(rec: dict) -> str:
    title = (rec.get("title") or "").strip()
    if not title:
        return ""
    authors = _declared_authors(rec)[:1]
    year = rec.get("year")
    bits = [title] + authors
    if year:
        bits.append(str(year))
    return " ".join(bits)


def crosscheck_record(rec: dict, sources: list[str], lang: str = LANG) -> dict:
    """Return the `cross_index` block for one record (never mutates `rec`)."""
    raw = rec.get("raw") or ""
    block: dict = {"checked": False, "original_status": rec.get("status")}

    urls = find_urls(raw)
    if urls:
        block.update(skipped="has_url", reason=_reason("has_url", lang))
        return block
    cov = coverage_kind(raw)
    if cov:
        # 数据集、软件、标准、机构页面本就不在论文索引里，未命中毫无意义。
        # 这类记录不能维持 FAKE，降到人工复核才符合「判假需正向证据」。
        block.update(
            checked=False,
            outcome="coverage_boundary",
            refined_status="NEEDS_REVIEW",
            reason=_reason("coverage_boundary", lang, cov),
        )
        return block

    doi = extract_doi(raw)
    query = _query_text(rec)
    if not doi and not query:
        block.update(skipped="no_identifier", reason=_reason("no_identifier", lang))
        return block

    candidates: list[Candidate] = []
    errors: list[str] = []
    if doi:
        for name in sources:
            try:
                if name == "crossref":
                    candidates.extend(query_crossref_doi(doi))
            except SourceError as e:
                errors.append("%s: %s" % (name, e))
    if not candidates and query:
        for name in sources:
            fn = SOURCES.get(name)
            if not fn:
                continue
            try:
                candidates.extend(fn(query))
            except SourceError as e:
                errors.append("%s: %s" % (name, e))

    if not candidates:
        if len(errors) >= len(sources):
            block.update(
                checked=False,
                skipped="sources_failed",
                reason=_reason("sources_failed", lang),
                errors=errors,
            )
        else:
            block.update(checked=True, outcome="no_match", reason=_reason("no_hit", lang))
        return block

    declared = _declared_authors(rec)
    best, best_score = None, 0.0
    for cand in candidates:
        score = title_similarity(rec.get("title") or raw, cand.title)
        if score > best_score:
            best, best_score = cand, score

    if best is None:
        block.update(checked=True, outcome="no_match",
                     refined_status=rec.get("status"),
                     reason=_reason("no_similar", lang))
        return block

    block.update(
        checked=True,
        score=round(best_score, 4),
        evidence=best.to_dict(),
        sources=errors or [],
    )

    if best_score < TITLE_MATCH:
        block.update(outcome="no_match", refined_status=rec.get("status"),
                     reason=_reason("below_threshold", lang, best_score, TITLE_MATCH))
        return block

    if not best.authors:
        block.update(outcome="downgraded", refined_status="NEEDS_REVIEW", author_overlap=None,
                     reason=_reason("no_authors", lang, best_score))
        return block

    overlap = author_overlap(declared, best.authors)
    block["author_overlap"] = round(overlap, 4)
    if overlap <= 0:
        block.update(outcome="author_swap", refined_status=rec.get("status"),
                     reason=_reason("author_swap", lang))
        return block

    block.update(
        outcome="downgraded",
        refined_status="NEEDS_REVIEW",
        reason=_reason("downgraded", lang, best.source, best_score),
    )
    return block


def recount(records: list[dict]) -> dict:
    counts = {s: 0 for s in ALL_STATUSES}
    for rec in records:
        status = (rec.get("status") or "").upper()
        counts[status] = counts.get(status, 0) + 1
    total = len(records)
    fake = counts.get("FAKE", 0) + counts.get("LIKELY_FAKE", 0)
    return {
        "total": total,
        "counts_by_status": counts,
        "has_hallucination": fake > 0,
        "hallucination_ratio": round(fake / total, 4) if total else 0.0,
    }


def refine(payload: dict, sources: list[str], max_records: int = 0, lang: str = LANG) -> dict:
    """Return a copy of `payload` with `cross_index` / `refined_records` added."""
    records, source_key = record_list(payload)
    refined: list[dict] = []
    stats = {"downgraded": 0, "coverage_boundary": 0, "author_swap": 0,
             "no_match": 0, "skipped": 0, "sources_failed": 0, "checked": 0}
    source_errors: dict[str, str] = {}

    budget = max_records if max_records > 0 else len(records)
    for rec in records:
        item = json.loads(json.dumps(rec))                 # keep the payload immutable
        status = (rec.get("status") or "").upper()
        if status not in SUSPECT_STATUSES or budget <= 0:
            refined.append(item)
            continue
        budget -= 1
        block = crosscheck_record(rec, sources, lang)
        item["cross_index"] = block
        outcome, skipped = block.get("outcome"), block.get("skipped")
        if block.get("checked"):
            stats["checked"] += 1
        if outcome == "downgraded":
            stats["downgraded"] += 1
        elif outcome == "coverage_boundary":
            stats["downgraded"] += 1
            stats["coverage_boundary"] += 1
        elif outcome == "author_swap":
            stats["author_swap"] += 1
        elif outcome == "no_match":
            stats["no_match"] += 1
        elif skipped == "sources_failed":
            stats["sources_failed"] += 1
        elif skipped:
            stats["skipped"] += 1
        if block.get("refined_status"):
            item["status"] = block["refined_status"]
        for err in block.get("errors") or []:
            name = err.split(":", 1)[0]
            source_errors[name] = err
        refined.append(item)

    # The original payload stays comparable field by field: the audited records
    # live in `refined_records` only, and each of them keeps its pre-audit verdict
    # in `cross_index.original_status`. Overwriting `details.records` or
    # `filtered_records` here would silently destroy the "before" side of the
    # comparison the report builds on, so it is deliberately never done.
    out = json.loads(json.dumps(payload))
    out["refined_records"] = refined
    out["refined_summary"] = recount(refined)
    out["refined_summary"].update(
        {
            "original": recount(records),
            "audited_array": source_key,
            "downgraded": stats["downgraded"],
            "coverage_boundary": stats["coverage_boundary"],
            "author_swap_flagged": stats["author_swap"],
            "no_match": stats["no_match"],
            "skipped": stats["skipped"],
            "sources_failed": stats["sources_failed"],
            "checked": stats["checked"],
            "sources": sources,
            "source_errors": source_errors,
            "crosscheck_version": VERSION,
        }
    )
    if stats["sources_failed"]:
        out["refined_summary"]["note"] = (
            "Some records could not be re-checked because every index was "
            "unreachable. They keep their original verdict - do not read that as "
            "confirmed fake."
            if lang == "en" else
            "有记录因数据源不可达未能复核，保持原判；不要把这种情况当作「已确认为假」。"
        )
    return out


def main() -> int:
    global REQUEST_TIMEOUT, LANG
    parser = argparse.ArgumentParser(
        description="Re-verify FAKE / LIKELY_FAKE references against Crossref and OpenAlex, "
                    "downgrading the ones that exist but are missing from AMiner."
    )
    parser.add_argument("--input", required=True, help="JSON written by verify_pdf.py --output.")
    parser.add_argument("--output", help="Output path. Defaults to <input>.refined.json.")
    parser.add_argument("--sources", default="crossref,openalex",
                        help="Comma separated: crossref,openalex (default both).")
    parser.add_argument("--max-records", type=int, default=0,
                        help="Cap how many suspect records to re-check (0 = all).")
    parser.add_argument("--timeout", type=int, default=REQUEST_TIMEOUT,
                        help="Per-request timeout in seconds (default 20).")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh",
                        help="Language for `reason` strings and the terminal summary (default zh).")
    parser.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    args = parser.parse_args()

    REQUEST_TIMEOUT = max(1, args.timeout)
    LANG = args.lang

    try:
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except FileNotFoundError:
        print("ERROR: input not found: %s" % args.input, file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print("ERROR: input is not valid JSON: %s" % e, file=sys.stderr)
        return 2

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = [s for s in sources if s not in SOURCES]
    if unknown:
        print("ERROR: unknown source(s): %s (available: %s)"
              % (", ".join(unknown), ", ".join(SOURCES)), file=sys.stderr)
        return 2

    out = refine(payload, sources, args.max_records, args.lang)

    out_path = args.output
    if not out_path:
        base, ext = os.path.splitext(args.input)
        out_path = (base + ".refined" + (ext or ".json"))

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    summary = out["refined_summary"]
    original = summary["original"]
    print("crosscheck v%s  %s" % (VERSION, os.path.basename(out_path)))
    if args.lang == "en":
        print("  re-checked %d suspect record(s): %d downgraded (%d coverage boundary), "
              "%d author swap, %d no match, %d skipped, %d source failure(s)"
              % (summary["checked"], summary["downgraded"], summary["coverage_boundary"],
                 summary["author_swap_flagged"], summary["no_match"], summary["skipped"],
                 summary["sources_failed"]))
        print("  fake ratio %.2f%% -> %.2f%% (%d/%d -> %d/%d)"
              % (original["hallucination_ratio"] * 100,
                 summary["hallucination_ratio"] * 100,
                 original["counts_by_status"].get("FAKE", 0) + original["counts_by_status"].get("LIKELY_FAKE", 0),
                 original["total"],
                 summary["counts_by_status"].get("FAKE", 0) + summary["counts_by_status"].get("LIKELY_FAKE", 0),
                 summary["total"]))
        if summary["source_errors"]:
            print("  source errors: %s" % "; ".join(sorted(summary["source_errors"].values())))
        print("  records audited: %s -> refined_records (original payload untouched)"
              % summary["audited_array"])
    else:
        print("  可疑记录复核 %d 条：降级 %d（其中覆盖边界 %d），作者调包 %d，未命中 %d，跳过 %d，源失败 %d"
              % (summary["checked"], summary["downgraded"], summary["coverage_boundary"],
                 summary["author_swap_flagged"], summary["no_match"], summary["skipped"],
                 summary["sources_failed"]))
        print("  假引用比例 %.2f%% → %.2f%%（%d/%d → %d/%d）"
              % (original["hallucination_ratio"] * 100,
                 summary["hallucination_ratio"] * 100,
                 original["counts_by_status"].get("FAKE", 0) + original["counts_by_status"].get("LIKELY_FAKE", 0),
                 original["total"],
                 summary["counts_by_status"].get("FAKE", 0) + summary["counts_by_status"].get("LIKELY_FAKE", 0),
                 summary["total"]))
        if summary["source_errors"]:
            print("  数据源异常：%s" % "; ".join(sorted(summary["source_errors"].values())))
        print("  复核后的记录写在 refined_records（%s），原始 payload 未改动"
              % summary["audited_array"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
