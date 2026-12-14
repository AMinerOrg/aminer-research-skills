"""Shared primitives: work identity, cross-source dedup, opportunity detection, polite HTTP.

Standard library only -- no third-party dependency, so the whole skill runs on a
bare `python3` with no install step.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "talent-radar/1.0 (aminer-research-skills; polite-pool)"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": state and result JSON are diffed across runs, so the writer must
    # not turn into CRLF on Windows and make every commit look like a full rewrite.
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"[^\w\u4e00-\u9fff]+", " ", s).strip()


def norm_doi(s: str) -> str:
    s = str(s or "").strip().lower()
    s = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", s)
    return s.strip()


def norm_arxiv(s: str) -> str:
    s = str(s or "").strip().lower()
    s = re.sub(r"^(arxiv:|https?://arxiv\.org/abs/)", "", s)
    return re.sub(r"v\d+$", "", s).strip()


def title_key(w: dict) -> str:
    title = norm_text(w.get("title", ""))
    year = str(w.get("year") or w.get("publication_year") or "")
    return "title:" + hashlib.sha1((title + "|" + year).encode("utf-8")).hexdigest()[:16]


def work_aliases(w: dict) -> list[str]:
    """Every strong identity key a record exposes (DOI / arXiv / source ids).

    A DOI of the arXiv form (10.48550/arxiv.XXXX) also yields an arXiv alias, so
    a record carrying only that DOI can bridge to a record carrying only the
    arXiv id.
    """
    keys = []
    for field, fn in (("doi", norm_doi), ("arxiv_id", norm_arxiv),
                      ("openalex", norm_text), ("s2", norm_text)):
        v = fn(str(w.get(field) or ""))
        if v:
            keys.append(f"{field}:{v}")
    m = re.match(r"^10\.48550/arxiv\.(.+)$", norm_doi(str(w.get("doi") or "")))
    if m:
        v = norm_arxiv(m.group(1))
        if v:
            keys.append(f"arxiv_id:{v}")
    return list(dict.fromkeys(keys))


def work_key(w: dict) -> str:
    """Primary key: first strong alias, else title+year hash."""
    al = work_aliases(w)
    return al[0] if al else title_key(w)


def dedup_works(works: list[dict]) -> list[dict]:
    """Merge the same work across sources via alias connected components.

    Two records are the same work if any strong identifier coincides; the
    relation is transitive. So a DOI-only record and an arXiv-only record merge
    when a third record carries both (comparing only the primary key left them
    separate). Records with no strong identifier fall
    back to title+year, but that weak key only links to other identifier-less
    records, to avoid merging two different same-titled papers.
    """
    if not works:
        return []

    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    rec_keys: list[list[str]] = []
    for w in works:
        strong = work_aliases(w)
        if strong:
            for k in strong[1:]:
                union(strong[0], k)
            rec_keys.append(strong)
        else:
            rec_keys.append([title_key(w)])

    groups: dict[str, list[int]] = {}
    for i, keys in enumerate(rec_keys):
        groups.setdefault(find(keys[0]), []).append(i)

    merged: list[dict] = []
    for idxs in groups.values():
        base = dict(works[idxs[0]])
        all_keys: list[str] = []
        for i in idxs:
            all_keys += rec_keys[i]
        for i in idxs[1:]:
            w = works[i]
            for field in ("doi", "arxiv_id", "openalex", "s2", "title", "abstract",
                          "venue", "year", "publication_date", "url"):
                if not base.get(field) and w.get(field):
                    base[field] = w[field]
            if w.get("version") and str(w["version"]) > str(base.get("version") or ""):
                base["version"] = w["version"]
        base["_keys"] = list(dict.fromkeys(all_keys))
        base["_sources"] = sorted({str(works[i].get("source") or "") for i in idxs} - {""})
        merged.append(base)
    return merged


def baseline_keys(state: dict) -> set[str]:
    """All alias keys known from previous runs (keys + stored alias lists)."""
    seen = state.get("seen") or {}
    keys = set(seen.keys())
    for entry in seen.values():
        if isinstance(entry, dict):
            keys |= set(entry.get("aliases") or [])
    return keys


def compute_new(baseline: set[str], fetched: list[dict]) -> list[dict]:
    """New = no alias of the merged record appears in the baseline alias set."""
    out = []
    for w in dedup_works(fetched):
        aliases = set(w.get("_keys") or []) | {work_key(w)}
        if not (aliases & baseline):
            out.append(w)
    return out


# Opportunity (recruiting / admission / call) detection.
#
# Two separate pattern families on purpose:
#   * English terms are wrapped in \b -- without it "open" fires inside
#     "open source" and "recruit" inside "recruitment agency".
#   * CJK terms must NOT use \b. Python's \b needs a \w/non-\w transition and
#     two adjacent CJK chars are both \w, so \b招生\b silently misses
#     "实验室招生简章". A real bug: Chinese recruiting pages
#     without surrounding punctuation were skipped entirely.
#
# Text is normalized by norm_text() first, which lowercases and turns
# punctuation into spaces, so "Ph.D." arrives as "ph d" and "post-doc" as
# "post doc" -- the patterns below tolerate those forms.

_ENG_HIGH = re.compile(
    r"\b(?:"
    # A bare "postdoc" also appears in CVs ("was a postdoc at CMU"), so it must be
    # followed by a vacancy noun. "We are hiring postdocs" is still caught by
    # "hiring", and the role label is extracted separately.
    r"post\s?doc(?:toral)?\s(?:positions?|openings?|fellows?|opportunit\w*|applicat\w*|vacanc\w*|researchers?)"
    r"|research\sassistantships?"
    r"|faculty\sposition|tenure\strack|lecturer\sposition"
    # Only vacancy nouns follow the degree word. "ph d student" / "graduate
    # program" are roster or program text, not offers; they moved to _ENG_ROLE
    # where they need an action context nearby to count.
    r"|ph\s?d\s(?:position|opening|scholarship)s?"
    r"|doctoral\s(?:position|opening)s?"
    r"|graduate\s(?:position|opening|admission)s?"
    r"|masters?\s?(?:position|opening)s?"
    r"|m\ssc\s(?:position)s?"
    r"|openings?(?!\s(?:remarks?|ceremony|address|speech|session|talk|keynote|hours?))"
    r"|hiring|vacanc(?:y|ies)"
    # "recruitment agency" is a job board, not a lab vacancy: the old recruit\w*
    # matched it whole despite the comment above claiming \b prevented it.
    # "Associate Dean (Recruits)" is RUC-speak for the admissions dean -- a
    # title, not a vacancy; a bare noun "recruits" right after "dean" is that
    # title, while "the group recruits PhD students" still matches.
    r"|recruit(?:ing|ed|ment(?!\s+agenc\w*))|(?<!dean\s)recruits"
    r"|seeking\s(?:a\s)?(?:postdocs?|ph\s?d\sstudents?|phd\sstudents?|graduate\sstudents?|research\sassistants?)"
    r")\b", re.I)

# A bare 博士后 / 博士研究生 / 硕士研究生 must not trigger on its own: a CV line
# "2007-2008 美国卡内基梅隆大学 博士后" was read as "recruiting a postdoc".
# Recruiting has to be carried by an action verb (招收/招聘/报考/诚聘...); role
# words only label what is being recruited, inside the match window.
_CJK_HIGH = re.compile(
    r"(招收|招生|招聘|招募|招新|招录|推免|人才引进|报考|诚聘|诚招|虚位以待|加盟|加入我们|欢迎加入|有意者)")

_DEADLINE = re.compile(
    r"\b(?:application\sdeadline|closing\sdate|deadline|apply\sby)\b"
    r"|(截止日期|申请截止|报名截止)", re.I)

# Bare role / roster nouns. "PhD Students: Alice, Bob" (a lab roster) and
# "Research Assistant, HKUST, 2014-2016" (a CV line) are everyday homepage
# text, so on their own they prove nothing. They only count as recruiting when
# an action context sits within ROLE_NEEDS_ACTION chars of the hit -- checked
# in classify_opportunity(), because a regex alone cannot express "nearby".
_ENG_ROLE = re.compile(
    r"\b(?:visit(?:ing)?\sscholar|internships?|summer\s(?:research|school)"
    r"|research\s(?:fellow|assistant)"
    r"|ph\s?d\s(?:students?|programs?)"
    r"|doctoral\s(?:students?|programs?)"
    r"|graduate\s(?:students?|programs?|school)"
    r"|masters?\s(?:students?|programs?)"
    r"|m\ssc\s(?:students?|programs?)"
    r")\b", re.I)

_CJK_ROLE = re.compile(r"(访问学者|实习|夏令营|暑期研究|博士研究生|硕士研究生)")

# The only soft phrase allowed to stand alone: a nav-level "Join us" is a real,
# if thin, recruiting pointer and lands in the weak tier.
_ENG_JOIN = re.compile(r"\bjoin\s(?:us|our\s(?:group|lab|team))\b", re.I)

# Action context that rescues a bare role noun: "We welcome applications for
# internships" has no vacancy noun, so the internship hit only counts because
# "welcome applications" is nearby. None of these fire on a roster or a CV line.
_ENG_ACTION_CTX = re.compile(
    r"\b(?:hir(?:e|ing)|recruit\w+|seek(?:s|ing)?|welcom\w+|invit\w+|funded|available"
    r"|offer(?:s|ing)?|join(?:s|ing)?\s(?:us|our|my)|vacanc\w+|position\w*|opportunit\w+|openings?"
    r"|appl(?:y|ies|ications?|icants?)|admissions?|admits?\s(?:new|ph\s?d|graduate|students))\b", re.I)

_CJK_ACTION_CTX = re.compile(
    r"(招收|招生|招聘|招募|招新|招录|推免|人才引进|报考|诚聘|诚招|虚位以待|加盟|加入(?:我们|课题组|实验室|团队|项目组)|欢迎|申请|录用|聘用|录取|名额|空缺)")

ROLE_NEEDS_ACTION = 120

_CALL = re.compile(
    r"\b(?:call\sfor\spapers|submission\sopens)\b|(征稿|项目申报|招标)", re.I)

# Three categories, because they are not interchangeable:
#   recruiting = the group/advisor is hiring (postdoc, PhD, Master's, RA, visiting, faculty)
#                -- the only actionable item for a reader
#   call       = conference call for papers / grant call / tender
#   deadline   = a closing date with nothing else; supporting evidence only, it can
#                never establish recruiting on its own
# Lumping all hits into one "opportunities" list buried lab vacancies under call
# for papers, which carries almost no signal for "should I contact this professor".
OPPORTUNITY_PATTERNS = [
    (_ENG_HIGH, "high", "recruiting"),
    (_CJK_HIGH, "high", "recruiting"),
    (_ENG_JOIN, "medium", "recruiting"),
    (_CALL, "medium", "call"),
    (_DEADLINE, "high", "deadline"),
]

# Gated role nouns: deliberately NOT in OPPORTUNITY_PATTERNS. Listed there, a
# student roster read as "recruiting, confirmed"; they only enter the signal
# through classify_opportunity()'s action-context gate.
ROLE_TRIGGER_PATTERNS = (_ENG_ROLE, _CJK_ROLE)

# Role / degree words -> display label. Answers "recruiting *for what*" instead of
# just "there might be hiring". Matching happens after norm_text() (lowercased,
# punctuation turned into spaces), so no re.I is needed.
# Bare "ra" is deliberately excluded: in English prose it is ambiguous and noisy.
ROLE_PATTERNS = [
    ("postdoc", re.compile(r"\bpost\s?doc(?:toral)?s?\b|博士后")),
    ("phd",
     re.compile(r"\bph\s?d\b|\bdoctorals?\b|\bdoctorate\b|博士研究生|博士生|博士招生|博士申请")),
    ("masters",
     re.compile(r"\bmasters?\b|\bm\s?sc\b|\bm\s?eng\b|硕士研究生|硕士生|硕士招生|硕士申请")),
    ("ra", re.compile(r"\bresearch\sassistants?(?:hips?)?\b|科研助理|研究助理")),
    ("intern",
     re.compile(r"\binterns?(?:hip)?s?\b|\bsummer\s(?:research|school|program)\b|实习|夏令营|暑期")),
    ("visiting",
     re.compile(r"\bvisiting\s(?:scholar|student|professor)s?\b|访问学者|交流学者|访问学生")),
    ("faculty",
     re.compile(r"\bfaculty\b|\btenure\s?track\b|\blecturer\b|\bassistant\sprofessor\b|教职|人才引进|教师招聘")),
]

ROLE_LABELS = {
    "zh": {"postdoc": "博士后", "phd": "博士研究生", "masters": "硕士研究生",
           "ra": "研究助理", "intern": "实习/夏令营", "visiting": "访问学者", "faculty": "教职"},
    "en": {"postdoc": "postdoc", "phd": "PhD", "masters": "Master's",
           "ra": "research assistant", "intern": "internship / summer program",
           "visiting": "visiting scholar", "faculty": "faculty"},
}


def classify_opportunity(text: str) -> dict:
    t = norm_text(text)
    hits = [{"pattern": p.pattern, "priority": pr, "category": cat}
            for p, pr, cat in OPPORTUNITY_PATTERNS if p.search(t)]
    strong_spans = [(m.start(), m.end())
                    for p, pr, cat in OPPORTUNITY_PATTERNS
                    if cat == "recruiting" and pr == "high" for m in p.finditer(t)]
    # Gate: a bare role noun only counts when an action / vacancy term sits
    # within ROLE_NEEDS_ACTION chars. "PhD Students: Alice, Bob" and "was a
    # visiting scholar at MIT" have none nearby, so they stop here.
    kept = [(p, m) for p in ROLE_TRIGGER_PATTERNS for m in p.finditer(t)
            if _action_near(t, (m.start(), m.end()))]
    kept_spans = [m.span() for _p, m in kept]
    hits += [{"pattern": p.pattern, "priority": "medium", "category": "recruiting"}
             for p, _m in kept]
    cats = {h["category"] for h in hits}
    # Recruiting wins over a co-occurring call-for-papers / deadline: a page can
    # advertise both, and only the recruiting half is actionable for a reader.
    if "recruiting" in cats:
        category = "recruiting"
    elif "call" in cats:
        category = "call"
    elif "deadline" in cats:
        category = "deadline_only"
    else:
        category = "none"
    priority = "high" if any(h["priority"] == "high" for h in hits) else ("medium" if hits else "low")
    spans = strong_spans + kept_spans
    roles = _roles(t, spans)
    # confirmed = an action/vacancy term AND a named role; probable = a strong
    # word with no role nearby, or a rescued role noun with no vacancy word;
    # weak = only a soft phrase such as a nav "Join us". n/a when not recruiting.
    if category != "recruiting":
        confidence = "n/a"
    elif strong_spans and roles:
        confidence = "confirmed"
    elif strong_spans or kept:
        confidence = "probable"
    else:
        confidence = "weak"
    snippets = _snippets(t)
    for p, m in kept[:2]:
        snippets.append({"keyword": m.group(0), "priority": "medium", "category": "recruiting",
                         "context": t[max(0, m.start() - 38):m.end() + 38].strip()})
    return {"is_opportunity": bool(hits), "category": category, "priority": priority,
            "recruiting": category == "recruiting", "confidence": confidence,
            "roles": roles, "hits": hits[:5], "snippets": snippets[:3]}


def _action_near(t: str, span: tuple[int, int], window: int = ROLE_NEEDS_ACTION) -> bool:
    s, e = span
    seg = t[max(0, s - window):e + window]
    return bool(_ENG_ACTION_CTX.search(seg) or _CJK_ACTION_CTX.search(seg))


ROLE_WINDOW = 160


def _roles(t: str, spans: list[tuple[int, int]] | None = None) -> list[str]:
    """Role keys in a fixed order, deduped: postdoc / phd / masters / ra / intern / visiting / faculty.

    Keys, not labels: the same record is rendered in zh or en, and a label frozen
    at fetch time would go stale the moment the digest language changes. Use
    role_labels() to render.

    Role words are read only inside the context window of a recruiting match.
    Scanning the whole page pulls in a lab roster's "postdoc" entries and a
    footer's "careers" link, which once labelled a faculty homepage as
    "recruiting postdocs + faculty". Pages of <=600 chars use the whole text.
    """
    scope = t
    if spans and len(t) > 600:
        scope = " ".join(t[max(0, s - ROLE_WINDOW):e + ROLE_WINDOW] for s, e in spans)
    return [key for key, p in ROLE_PATTERNS if p.search(scope)]


def role_labels(keys, lang: str = "zh") -> list[str]:
    """Render role keys in the requested language; unknown keys pass through."""
    labels = ROLE_LABELS.get(lang) or ROLE_LABELS["zh"]
    return [labels.get(str(k), str(k)) for k in (keys or [])]


def _snippets(t: str, limit: int = 3, width: int = 38) -> list[dict]:
    """Matched keyword + surrounding context.

    Keyword rules cannot tell a lab's "招生简章" from a university footer's
    "人才招聘" nav link. Returning the context lets a human reject a false
    positive in one glance instead of opening every URL.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for p, pr, cat in OPPORTUNITY_PATTERNS:
        for m in p.finditer(t):
            kw = m.group(0)
            if kw in seen:
                continue
            seen.add(kw)
            out.append({"keyword": kw, "priority": pr, "category": cat,
                        "context": t[max(0, m.start() - width):m.end() + width].strip()})
            if len(out) >= limit:
                return out
    return out


def http_get(url: str, params: dict | None = None, headers: dict | None = None,
             timeout: int = 30, retries: int = 2, polite_seconds: float = 0.5) -> str:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    h = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    h.update(headers or {})
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read().decode("utf-8", errors="replace")
            time.sleep(polite_seconds)
            return data
        except Exception as exc:  # noqa: BLE001 - network retry
            last = exc
            if i < retries:
                time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def page_hash(text: str) -> str:
    return hashlib.sha256(norm_text(text).encode("utf-8")).hexdigest()[:16]


_PROCEEDINGS_RE = re.compile(r"(?i)^\s*proceedings\s+of\b")


def is_proceedings_entry(title: str) -> bool:
    """ORCID 里有人把整本会议论文集登记成一条 work（type=other），标题形如
    "Proceedings of the 34th ACM International Conference on Multimedia"。
    它不是个人成果，拉进来会让报告多出一条假论文。论文集条目一律跳过。
    """
    return bool(_PROCEEDINGS_RE.match(title or ""))


def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", html).strip()
