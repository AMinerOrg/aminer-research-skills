#!/usr/bin/env python3
"""aminer-panel-matcher one-shot engine.

Pipeline (per SKILL.md section 3). Every AMiner call goes through the bundled
scripts/aminer_client.py, i.e. the open-platform APIs behind AMINER_API_KEY:

  1. candidates: the authors of the papers a free search returns for the
     manuscript's key phrases (ranked by how many pool papers they signed), or
     a user-supplied list; manuscript authors are removed and reported
  2. per candidate: their own papers fetched whole (by name and institution,
     most-cited first, one cheap call), then filtered here on the key
     phrases; the pool papers the candidate signed always count as on-topic
  3. multilingual embedding (GLM open embedding API) -> per-reviewer max
     aggregation + in-pool min-max
  4. recusal checks: self / co-authorship (AMiner co-author statistics) /
     same institution by institution id (soft). Every rule that could not be
     run is reported under "unchecked" - never as "no conflict". A candidate
     whose best paper is judged unrelated to the manuscript is not recommended
  5. five-piece sets + excluded list + off-topic list + pairwise matrix as
     JSON on stdout; a summary table and the [Cost] footer go to stderr

Env:
  AMINER_API_KEY  AMiner open-platform token
  GLM_API_KEY     embedding + section-fit judge model key
                  (base url overridable via GLM_BASE_URL)

Usage:
  python3 scripts/panel_match.py --title "..." --keywords "a, b" \
      [--abstract "..."] [--authors "A;B"] [--orgs "OrgA;OrgB"] \
      [--candidates "Name@Institution;Name"] \
      [--top 5] [--pool-size 20] [--papers-per-candidate 15]

--candidates replaces the keyword pool with the user's own reviewer list.
Author list strongly recommended: without it every ③ reports
"conflict NOT checked" instead of implying "no conflict".
"""

import argparse
import concurrent.futures
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the bundled aminer_client.py sits next to this script

import aminer_client  # noqa: E402

GLM_BASE_DEFAULT = "https://open.bigmodel.cn/api/paas/v4"
EMBED_MODEL_DEFAULT = "embedding-3"
CHAT_MODEL_DEFAULT = "glm-4-flash"
# Lifetime co-author statistics. Not part of the open-platform catalog; it
# accepts the same AMINER_API_KEY.
COAUTHOR_URL = "https://datacenter.aminer.cn/venue/magic?a=__venuePro.StatPersonDetail__"
PROFILE_URL = "https://www.aminer.cn/profile/{}"
PAPER_URL = "https://www.aminer.cn/pub/{}"

POOL_PAPERS = 20  # one page of the free paper search
QA_WORKERS = 4  # parallel per-candidate searches
TIMEOUT = 60
MAX_RETRIES = 3
RETRYABLE_HTTP_STATUS = {408, 429, 500, 502, 503, 504}


def _post_json(url: str, headers: dict[str, str], body: Any) -> Any:
    data = json.dumps(body).encode("utf-8")
    for attempt in range(1, MAX_RETRIES + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:300]
            print(f"[HTTP {e.code}] {detail}", file=sys.stderr)
            if e.code not in RETRYABLE_HTTP_STATUS:
                raise
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"[Request failed] {e}", file=sys.stderr)
        if attempt < MAX_RETRIES:
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"request failed after {MAX_RETRIES} attempts: {url.split('?')[0]}")


def _glm_field(response: Any, *path: Any) -> Any:
    """One field of a GLM response. A response without it becomes a RuntimeError
    that names the missing part, so main() reports one line instead of a traceback."""
    node = response
    for key in path:
        try:
            node = node[key]
        except (KeyError, IndexError, TypeError) as e:
            shape = list(response) if isinstance(response, dict) else type(response).__name__
            raise RuntimeError(f"unexpected GLM response (has {shape}, lacks {key!r})") from e
    return node


def _chunks(items: list, size: int) -> list[list]:
    return [items[i:i + size] for i in range(0, len(items), size)]


# ---------------------------------------------------------------------------
# AMiner open platform (via the bundled thin client)
# ---------------------------------------------------------------------------


class OpenPlatform:
    """Calls the open-platform APIs through the bundled client.

    Raises RuntimeError on an error envelope (bad token, wrong parameter, no
    balance) so that a failed call is never mistaken for an empty result.
    """

    def __init__(self, token: str):
        self.token = token
        self.cost: dict[str, list[float]] = {}  # action -> [calls, CNY]
        self._cost_lock = threading.Lock()  # candidates are queried in parallel

    def call(self, action: str, *, params: Optional[dict] = None, body: Optional[dict] = None,
             per_item: bool = False) -> list[dict]:
        method, path, price = aminer_client.ACTIONS[action]
        resp = aminer_client._request(self.token, method, path, params=params, body=body)
        if not isinstance(resp, dict) or resp.get("success") is not True:
            code = resp.get("code") if isinstance(resp, dict) else "?"
            msg = resp.get("msg") if isinstance(resp, dict) else repr(resp)[:120]
            raise RuntimeError(f"{action} failed: code={code} msg={msg}")
        data = resp.get("data")
        data = data if isinstance(data, list) else []
        with self._cost_lock:
            calls, cny = self.cost.get(action, [0, 0.0])
            self.cost[action] = [calls + 1, cny + price * (len(data) if per_item else 1)]
        return data


def coauthor_stats(token: str, person_ids: list[str]) -> dict[str, Optional[dict]]:
    """Lifetime co-author statistics keyed by person id; None for a person the
    endpoint has no record of. Raises when a batch cannot be read.

    The response holds an entry whose `items` lists the persons in no
    guaranteed order, each carrying its own `id`: records are matched by id,
    never by position. Metric fields on those records come back as 0 and are
    not used.
    """
    headers = {"Authorization": token, "Content-Type": "application/json"}
    out: dict[str, Optional[dict]] = {}
    for batch in _chunks(person_ids, 20):
        resp = _post_json(COAUTHOR_URL, headers, [
            {"action": "venuePro.StatPersonDetail",
             "parameters": {"person_ids": batch, "projection": ["cooperate_person"]}}])
        data = resp.get("data") if isinstance(resp, dict) else None
        if not isinstance(data, list) or not data or any(entry.get("succeed") is False for entry in data):
            raise RuntimeError("co-author statistics returned an unexpected response shape")
        records = {str(item["id"]): item for entry in data for item in entry.get("items") or [] if item.get("id")}
        for pid in batch:
            item = records.get(pid)
            out[pid] = None if item is None else {
                "cooperators": [(c.get("person_name") or "", str(c.get("person_id") or ""),
                                 int(c.get("count") or 0)) for c in item.get("cooperate_person") or []]}
    return out


# ---------------------------------------------------------------------------
# embedding / judge plane (GLM open API, same convention as related-work-audit)
# ---------------------------------------------------------------------------


class GLM:
    def __init__(self, api_key: str, base_url: str, embed_model: str, chat_model: str):
        self.headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self.base = base_url.rstrip("/")
        self.embed_model = embed_model
        self.chat_model = chat_model

    def embed(self, texts: list[str], *, batch: int = 32) -> list[list[float]]:
        out: list[list[float]] = []
        for chunk in _chunks(texts, batch):
            body = {"model": self.embed_model, "input": chunk}
            data = _glm_field(_post_json(self.base + "/embeddings", self.headers, body), "data")
            out.extend(d["embedding"] for d in sorted(data, key=lambda d: int(d["index"])))
        return out

    def chat_json(self, system: str, prompt: str) -> Any:
        body = {
            "model": self.chat_model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        content = _glm_field(_post_json(self.base + "/chat/completions", self.headers, body),
                             "choices", 0, "message", "content")
        try:
            return json.loads(content)
        except (TypeError, ValueError) as e:  # the judge was asked for JSON and did not keep to it
            raise RuntimeError(f"GLM judge returned non-JSON text: {str(content)[:80]!r}") from e


# ---------------------------------------------------------------------------
# similarity & recusal (conventions per SKILL.md sections 0/2)
# ---------------------------------------------------------------------------


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


def _norm_name(name: str) -> str:
    """Case-folded name without spaces, punctuation or accents, so that the
    byline variants 'Alex K-Y Jen' / 'Alex K. -Y. Jen' / 'Alex K. Y. Jen' compare equal."""
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).casefold()
    return re.sub(r"\W", "", s)


def _short_org(org: Optional[str]) -> str:
    """First piece of a raw byline ('Waseda Univ, Dept Appl Chem, ...' -> 'Waseda Univ')."""
    return (org or "").split(",")[0].strip()


AFFILIATION_SEPARATORS = re.compile(r"[,;，；]")
# A first word that only names a kind of institution says nothing about which one, so it is
# never used for the approximate lookup below ("University of Toronto" must not become "University").
GENERIC_ORG_WORDS = {"university", "universitat", "universidade", "universita", "universidad", "universite",
                     "universiteit", "institute", "institution", "college", "school", "department", "dept",
                     "faculty", "laboratory", "lab", "centre", "center", "academy", "hochschule", "ecole",
                     "the", "of", "de", "del", "della", "der", "und", "y", "大学", "学院", "研究所", "研究院", "实验室"}


def _lookup_institutions(am: OpenPlatform, words: list[str]) -> list[dict[str, Any]]:
    try:
        return [o for o in am.call("org_search", body={"orgs": words}) if o.get("org_id")]
    except RuntimeError as e:  # an odd affiliation string must not abort the match
        print(f"[org_search failed] {words!r}: {e}", file=sys.stderr)
        return []


def resolve_institutions(am: OpenPlatform, orgs: list[str]) -> list[Optional[dict]]:
    """Institution entity ids behind each manuscript author's affiliation.

    An affiliation is split on commas/semicolons and every piece is looked up
    with the free institution search, so a raw byline such as
    'Waseda Univ, Dept Appl Chem, Tokyo 1698555, Japan' resolves through its
    first piece. A piece that resolves to nothing and has more than one word
    is retried through its first word when that word is a name in its own
    right ("Google Brain" through "Google"); the result is then marked
    `approximate` so the same-institution note can say so. None = not
    provided; an empty `ids` list = provided but nothing in it resolved (the
    same-institution rule is then reported as not covered and the run goes on)."""
    out: list[Optional[dict]] = []
    for org in orgs:
        if not org:
            out.append(None)
            continue
        pieces = [p.strip() for p in AFFILIATION_SEPARATORS.split(org) if p.strip()]
        found = _lookup_institutions(am, pieces)
        approximate = ""
        if not found:
            heads = [p.split()[0] for p in pieces
                     if len(p.split()) >= 2 and p.split()[0].lower() not in GENERIC_ORG_WORDS
                     and len(p.split()[0]) >= 3]
            if heads:
                found = _lookup_institutions(am, heads)
                approximate = "、".join(heads) if found else ""
        out.append({"given": org,
                    "ids": sorted({o["org_id"] for o in found}),
                    "names": {o["org_id"]: o.get("org_name", "") for o in found},
                    "approximate": approximate})
    return out


def _org_key(s: Optional[str]) -> str:
    return re.sub(r"\s+", "", s or "").casefold()


def resolve_candidates(am: OpenPlatform, spec: str) -> tuple[list[dict], list[dict]]:
    """User-supplied candidates written as 'Name@Institution;Name' - the part
    after '@' narrows same-name hits (give it down to the department when a
    name is ambiguous) and is compared by institution entity id, so an English
    name matches a scholar whose affiliation is stored in Chinese. A name is
    pinned down only when exactly one scholar is left; everything else is
    returned separately, never picked on the user's behalf."""
    cands: list[dict] = []
    unresolved: list[dict] = []
    for order, entry in enumerate(e.strip() for e in spec.split(";") if e.strip()):
        name, _, org = entry.partition("@")
        hits = am.call("person_search", body={"name": name.strip(), "size": 10})
        if org.strip():
            wanted = {o["org_id"] for o in am.call("org_search", body={"orgs": [org.strip()]}) if o.get("org_id")}
            hits = [h for h in hits if str(h.get("org_id") or "") in wanted
                    or _org_key(org) in _org_key(f"{h.get('org') or ''} {h.get('org_zh') or ''}")]
        if len(hits) != 1:
            unresolved.append({"query": entry, "hits": [
                {"id": h.get("id"), "name": h.get("name") or h.get("name_zh"),
                 "org": h.get("org_zh") or h.get("org"), "n_citation": h.get("n_citation")} for h in hits]})
            continue
        h = hits[0]
        cands.append({"person_id": str(h["id"]), "name": h.get("name") or h.get("name_zh") or name.strip(),
                      "org": _short_org(h.get("org_zh") or h.get("org")),
                      "orgids": {str(h["org_id"])} if h.get("org_id") else set(),
                      "pool_papers": 0, "order": order, "papers": []})
    if not cands:  # spell out the options so the user can be asked, instead of picking one
        raise RuntimeError("none of the supplied candidates could be pinned down to one scholar "
                           "(give the institution after @, down to the department if several share it): " + " | ".join(
            f"{u['query']!r}: " + ("; ".join(f"{h['org']} (citations {h['n_citation']})" for h in u["hits"])
                                   if u["hits"] else "no scholar under that name") for u in unresolved))
    return cands, unresolved


def detect_conflicts(cand: dict[str, Any], authors: list[str], author_orgs: list[Optional[dict]],
                     stats: dict[str, Optional[dict]], stats_error: Optional[str]) -> dict[str, Any]:
    """Recusal verdict for one candidate. `unchecked` names every rule that could
    not be run, so a missing input is never reported as "no conflict"."""
    hard: list[str] = []
    soft: list[str] = []
    unchecked: list[str] = []
    if not authors:
        unchecked.append("缺作者名单：本人、合作记录、同机构三条规则均未运行")
    else:
        author_norms = {_norm_name(a) for a in authors}
        if _norm_name(cand["name"]) in author_norms:
            hard.append(f"评审人 {cand['name']} 是本文作者本人")
        if stats_error:
            unchecked.append(f"合作者统计接口未取到，合作记录未核（{stats_error}）")
        elif stats.get(cand["person_id"]) is None:
            unchecked.append("合作者统计无此人记录，合作记录未核")
        else:
            for name, pid, count in stats[cand["person_id"]]["cooperators"]:
                match = next((a for a in authors if _norm_name(a) == _norm_name(name)), None)
                if match is None:
                    continue
                link = f"；合作者主页 {PROFILE_URL.format(pid)}" if pid else ""
                hard.append(f"与本文作者 {match} 存在全期合作记录（共同发表 {count} 次{link}）")
        for author, org in zip(authors, author_orgs):
            if org is None:
                unchecked.append(f"作者 {author} 未提供机构（--orgs），同机构规则未覆盖该作者")
            elif not org["ids"]:
                unchecked.append(f"作者 {author} 的机构「{org['given']}」未能解析，"
                                 f"同机构规则未覆盖该作者")
        if not cand["orgids"]:
            unchecked.append("评审人署名未带机构 ID，同机构规则未覆盖")
        else:
            for author, org in zip(authors, author_orgs):
                shared = cand["orgids"] & set(org["ids"]) if org else set()
                if shared:
                    names = "、".join(org["names"][i] for i in sorted(shared))
                    how = (f"作者填写的「{org['given']}」按「{org['approximate']}」近似解析" if org.get("approximate")
                           else f"作者填写的机构：{org['given']}")
                    soft.append(f"与本文作者 {author} 同属 {names}（{how}）；是否回避由主办方政策裁量")
    status = "冲突未核" if not authors else ("已核" if not unchecked else "部分未核")
    return {"status": status, "hard": hard, "soft": soft, "unchecked": unchecked}


def section_fit(glm: GLM, title: str, cand: dict[str, Any], best: dict[str, Any]) -> dict[str, Any]:
    """① for one candidate, judged from the two titles only. The judge must say
    whether the two are related at all: an unrelated best paper means the
    candidate has no on-topic evidence and is never dressed up as a fit."""
    prompt = (
        f"投稿论文标题：{title}\n"
        f"评审人定分论文标题：{best['title']}（{best.get('year') or '年份未知'}）\n"
        f"评审人机构：{cand.get('org') or '未知'}\n\n"
        "第一步判断两篇是否相关：研究对象、方法或所解决的问题有共同之处就算相关"
        "（例如都是钙钛矿太阳能电池的界面钝化，或都用图神经网络做欺诈检测）；"
        "只有研究领域完全不同（例如一篇是钙钛矿电池、一篇是临床病例报告）才算不相干。\n"
        "第二步，相关时从投稿标题里拆出这位评审人能审的 1–3 个方法点或研究对象"
        "（每个不超过 15 个字，术语拿不准中文译名就保留英文，不要照抄标题，不要编造）；"
        "不相干时 fit 给空数组。\n"
        '只输出 JSON：{"related": true, "fit": ["方法点"], "reason": "一句话依据"}'
    )
    try:
        fit = glm.chat_json("你是学术评审匹配助手。只输出 JSON，全部使用中文。", prompt)
        if not isinstance(fit, dict):
            raise ValueError(f"judge returned {type(fit).__name__}")
    except Exception as e:  # a degraded judge is reported, never guessed
        return {"fit": [], "reason": f"判定服务本次未取到（{type(e).__name__}），列为待补",
                "_degraded": True}
    if fit.get("related") is False:
        return {"fit": [], "reason": f"定分论文与稿件主题不相干：{fit.get('reason', '')}",
                "_unrelated": True}
    fit["fit"] = [x.strip() for x in fit.get("fit") or [] if isinstance(x, str) and x.strip()]
    return fit



OWN_PAPERS = 50  # most-cited own papers fetched per candidate (one page)
ABSTRACT_CHARS = 800  # what goes into an embedding; the platform abstracts can be long
STOP_WORDS = {"the", "and", "for", "with", "from", "into", "using", "via", "based", "towards", "toward",
              "study", "analysis", "new", "approach", "method", "methods", "model", "models", "learning", "deep"}


def _topic_terms(query: str) -> tuple[list[str], list[str]]:
    """The key phrases as given, and their content words (stop words dropped)."""
    phrases = [p.strip().lower() for p in re.split(r"[,，;；]", query) if len(p.strip()) >= 3]
    words = [w for w in re.findall(r"[a-z][a-z0-9\-]{2,}|[\u4e00-\u9fff]{2,}", " ".join(phrases))
             if w not in STOP_WORDS]
    return phrases, words


def _on_topic(paper: dict[str, Any], topic: tuple[list[str], list[str]]) -> bool:
    """A paper is on-topic when a key phrase appears in it verbatim, or at least
    two of its content words do."""
    text = f"{paper.get('title', '')} {paper.get('abstract', '')}".lower()
    phrases, words = topic
    if any(phrase in text for phrase in phrases):
        return True
    return len({word for word in words if word in text}) >= 2


def _citation_count(row: dict[str, Any]) -> int:
    """The citation count. The advanced search gives only a bucket ("51-200"),
    so its lower bound stands in: enough to put the more cited papers first."""
    for key in ("n_citation", "citations"):
        if isinstance(row.get(key), (int, float)):
            return int(row[key])
    found = re.match(r"\d+", str(row.get("n_citation_bucket") or ""))
    return int(found.group()) if found else 0


def fetch_own_papers(am: "OpenPlatform", cand: dict[str, Any]) -> list[dict[str, Any]]:
    """The candidate's own papers, most-cited first, by name plus institution.

    The institution is what keeps same-name scholars out. When the platform
    returns nothing for name plus institution, the call is repeated by name
    alone and the candidate is flagged `by_name_only`, so the reader knows the
    evidence was not separated from namesakes. A byline that carries no name
    cannot be searched for: nothing is fetched, and the candidate stays
    unverifiable instead of inheriting whatever a name-less search returns."""
    if not str(cand["name"] or "").strip():
        return []
    params: dict[str, Any] = {"author": cand["name"], "order": "n_citation", "page": 0, "size": OWN_PAPERS}
    short_org = _short_org(cand.get("org"))
    params["org"] = short_org
    rows = am.call("paper_search_pro", params=params) if short_org else []
    if not rows:
        params.pop("org", None)
        rows = am.call("paper_search_pro", params=params)
        cand["by_name_only"] = True
    papers = []
    for row in rows:
        if not row.get("id") or not (row.get("title") or row.get("title_zh")):
            continue
        papers.append({"id": str(row["id"]), "title": row.get("title") or row.get("title_zh") or "",
                       "year": row.get("year"), "abstract": (row.get("abstract") or "")[:ABSTRACT_CHARS],
                       "citations": _citation_count(row)})
    return papers


def load_own_papers(cand: dict[str, Any], am: "OpenPlatform", args: argparse.Namespace,
                    topic: tuple[list[str], list[str]]) -> None:
    """`cand["papers"]` = the on-topic papers among the candidate's own, most-cited
    first, capped at `--papers-per-candidate`. The filter reads title and
    abstract, so the abstract slices (free) are fetched first. The pool papers
    the candidate signed matched the key phrases by construction and are
    always kept; a candidate left with nothing is unverifiable and never
    scored."""
    own = fetch_own_papers(am, cand)
    slices = {d.get("id"): d.get("abstract_slice") or ""
              for chunk in _chunks([p["id"] for p in own], 100)
              for d in am.call("paper_info", body={"ids": chunk})}
    for paper in own:
        paper["abstract"] = paper["abstract"] or slices.get(paper["id"], "")[:ABSTRACT_CHARS]
    on_topic = [p for p in own if _on_topic(p, topic)]
    on_topic.sort(key=lambda p: -(p.get("citations") or 0))
    seen = set()
    merged = []
    for paper in cand.get("signed", []) + on_topic:
        if paper["id"] in seen:
            continue
        seen.add(paper["id"])
        merged.append(paper)
    cand["papers"] = [dict(p) for p in merged[: args.papers_per_candidate]]


# ---------------------------------------------------------------------------
# main pipeline
# ---------------------------------------------------------------------------


def match(args: argparse.Namespace, am: OpenPlatform, glm: GLM,
          authors: list[str], orgs: list[str], query: str) -> dict[str, Any]:
    t0 = time.time()

    author_norms = {_norm_name(a) for a in authors}

    def is_manuscript_author(c: dict[str, Any]) -> bool:
        return bool(authors) and _norm_name(c["name"]) in author_norms

    # 1) candidates: a user-supplied list, or the authors of the papers a free
    #    search returns for the manuscript's key phrases
    unresolved: list[dict] = []
    no_id = 0
    if args.candidates:
        pool, unresolved = resolve_candidates(am, args.candidates)
        papers = []
    else:
        hits = am.call("paper_search", params={"query": query, "size": POOL_PAPERS, "page": 1})
        if not hits:
            raise RuntimeError(f"pool is empty for {query!r}: broaden --keywords instead of padding with weak matches")
        papers = am.call("paper_detail", body={"ids": [h["id"] for h in hits if h.get("id")]}, per_item=True)
        bylines: dict[str, dict[str, Any]] = {}
        for paper in papers:
            for a in paper.get("authors") or []:
                if not a.get("id"):  # no person id -> cannot be identity-checked later
                    no_id += 1
                    continue
                pid = str(a["id"])
                cand = bylines.setdefault(pid, {
                    "person_id": pid, "name": a.get("name") or "", "org": _short_org(a.get("org")),
                    "orgids": set(), "pool_papers": 0, "order": len(bylines), "papers": [], "signed": [],
                    "by_name_only": False})
                cand["pool_papers"] += 1
                if a.get("orgid"):
                    cand["orgids"].add(str(a["orgid"]))
        detail_by_id = {str(p.get("id")): p for p in papers}
        for hit in hits:  # a pool paper matched the key phrases, so it is on-topic evidence for everyone who signed it
            detail = detail_by_id.get(str(hit.get("id")), {})
            signed = {"id": str(hit.get("id")), "title": hit.get("title") or detail.get("title") or "",
                      "year": hit.get("year") or detail.get("year"), "abstract": "", "citations": 0, "pool": True}
            for a in detail.get("authors") or []:
                if a.get("id") and str(a["id"]) in bylines:
                    bylines[str(a["id"])]["signed"].append(dict(signed))
        pool = sorted(bylines.values(), key=lambda c: (-c["pool_papers"], c["order"]))
    removed = [c["name"] for c in pool if is_manuscript_author(c)]
    pool = [c for c in pool if not is_manuscript_author(c)]
    if not args.candidates:  # the cap bounds a keyword pool; a list the user named is never cut
        pool = pool[: args.pool_size]
    if not pool:
        raise RuntimeError("no candidate is left once the manuscript authors are removed")

    # 2) each candidate's own papers, fetched whole and filtered on the key
    #    phrases here. The platform answers a topic query combined with a
    #    per-person filter sparsely and not repeatably, so the topic is not
    #    sent along: the candidate's most-cited own papers come back in one
    #    cheap call and the matching happens locally. The key phrases are taken
    #    from --keywords as written, one phrase per comma-separated entry; the
    #    search string `query` has them joined by spaces and would be one
    #    unusable phrase.
    topic = _topic_terms(args.keywords or args.title)
    with concurrent.futures.ThreadPoolExecutor(max_workers=QA_WORKERS) as workers:  # one or two cheap calls per candidate
        list(workers.map(lambda c: load_own_papers(c, am, args, topic), pool))
    slices = {d.get("id"): d.get("abstract_slice") or ""
              for chunk in _chunks([p["id"] for c in pool for p in c["papers"] if not p.get("abstract")], 100)
              for d in am.call("paper_info", body={"ids": chunk})}
    for c in pool:
        for p in c["papers"]:
            if not p.get("abstract"):
                p["abstract"] = slices.get(p["id"], "")

    # 3) embed the submission and every candidate paper (title + abstract slice)
    texts = [f"{args.title} {args.abstract}".strip() if args.abstract else args.title]
    spans = []
    for c in pool:
        start = len(texts)
        texts.extend(f"{p['title']} {p['abstract']}".strip() for p in c["papers"])
        spans.append((start, len(texts)))
    embs = glm.embed(texts)
    for c, (start, end) in zip(pool, spans):
        for p, e in zip(c["papers"], embs[start:end]):
            p["_score"] = _cosine(embs[0], e)

    # 4) max aggregation + in-pool min-max; a candidate without a retrievable
    #    on-topic paper is unverifiable and never force-scored
    scored = []
    for c in pool:
        if not c["papers"]:
            continue
        best = max(c["papers"], key=lambda p: p["_score"])
        scored.append({"cand": c, "raw": best["_score"], "best": best})
    if not scored:
        raise RuntimeError(f"none of the {len(pool)} candidates has a paper matching {query!r}: broaden --keywords")
    lo = min(s["raw"] for s in scored)
    hi = max(s["raw"] for s in scored)
    for s in scored:
        s["score"] = (s["raw"] - lo) / (hi - lo) if hi > lo else 1.0
    scored.sort(key=lambda s: (-s["score"], s["cand"]["order"]))

    # 5) recusal checks
    try:
        stats = coauthor_stats(am.token, [c["person_id"] for c in pool])
        coauthor_error = None
    except (RuntimeError, urllib.error.HTTPError) as e:
        stats, coauthor_error = {}, f"{type(e).__name__}: {e}"
    author_orgs = resolve_institutions(am, (orgs + [""] * len(authors))[: len(authors)])  # aligned with authors
    for s in scored:
        s["conflicts"] = detect_conflicts(s["cand"], authors, author_orgs, stats, coauthor_error)

    # 6) five-piece sets: walk the clean candidates by rank and judge ① for
    #    each. A candidate whose best paper is judged unrelated to the
    #    manuscript is set aside, never recommended; alternates are the next
    #    clean candidates after the ones that passed.
    clean = [s for s in scored if not s["conflicts"]["hard"]]
    chosen: list[tuple[dict[str, Any], dict[str, Any]]] = []  # (candidate, judge result)
    off_topic: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for s in clean:
        if len(chosen) == args.top:
            break
        fit = section_fit(glm, args.title, s["cand"], s["best"])
        (off_topic if fit.get("_unrelated") else chosen).append((s, fit))
    judged = {id(s) for s, _ in chosen + off_topic}
    alternates = [s for s in clean if id(s) not in judged][: args.top]
    disclose = [
        "近五年是否与本文任一作者有在审/未公开合作",
        "是否与本文作者存在师生关系（公开数据查不到，只能由本人申报）",
        "现职机构与署名机构是否一致（近一年是否有未公开变动）",
    ]
    results = []
    for rank, (s, fit) in enumerate(chosen, 1):
        c, conflicts = s["cand"], s["conflicts"]
        alt = alternates[rank - 1] if rank - 1 < len(alternates) else None
        if fit.get("_degraded"):
            points = ["待补（判定降级）"]
        else:
            points = fit.get("fit") or ["待补（判定未给出方法点）"]
        results.append({
            "rank": rank,
            "name": c["name"],
            "profile": PROFILE_URL.format(c["person_id"]),
            "org": c["org"],
            "score": round(s["score"], 4),
            "①适合评审的具体部分": points,
            "适配理由": fit.get("reason", ""),
            "②对应成果": {"title": s["best"]["title"], "year": s["best"]["year"],
                          "url": PAPER_URL.format(s["best"]["id"]) if s["best"]["id"] else ""},
            "③潜在回避项": conflicts,
            "④待本人申报": disclose,
            "⑤可替代人选": None if alt is None else {
                "name": alt["cand"]["name"], "profile": PROFILE_URL.format(alt["cand"]["person_id"]),
                "org": alt["cand"]["org"], "score": round(alt["score"], 4),
                "③潜在回避项": alt["conflicts"], "note": "首选回避时顺位递补"},
        })
    pairwise = []
    mains = [s for s, _ in chosen]
    recommended = mains + alternates
    for i, a in enumerate(recommended):
        a_stat = stats.get(a["cand"]["person_id"]) or {}
        coauthors = {_norm_name(n): cnt for n, _, cnt in a_stat.get("cooperators") or []}
        for b in recommended[i + 1:]:
            count = coauthors.get(_norm_name(b["cand"]["name"]))
            if count:
                pairwise.append({"a": a["cand"]["name"], "b": b["cand"]["name"], "count": count})

    def card(s: dict[str, Any], **extra: Any) -> dict[str, Any]:
        return {"name": s["cand"]["name"], "profile": PROFILE_URL.format(s["cand"]["person_id"]),
                "org": s["cand"]["org"], "score": round(s["score"], 4), **extra}

    # Both flags are about the recommended reviewers, not about the endpoints
    # having answered: a rule counts as checked only if it ran for each of them.
    has_record = all(stats.get(s["cand"]["person_id"]) is not None for s in recommended)
    coauthor_checked = not coauthor_error and has_record
    conflict_checked = all(not s["conflicts"]["unchecked"] for s in recommended)
    if coauthor_error:
        coauthor_note = f"合作者统计接口未取到，合作记录未核（{coauthor_error}）"
    elif not coauthor_checked:
        coauthor_note = "部分候选人无合作者统计记录，见各卡③"
    else:
        coauthor_note = "全期合作记录（按姓名匹配，同名者请打开合作者主页确认）"
    return {
        "submission": {"title": args.title, "authors": authors},
        "conflict_checked": conflict_checked,
        "coauthor_checked": coauthor_checked,
        "coverage": {
            "publications": f"每位候选人的本人论文（按姓名加机构取回被引最多的 {OWN_PAPERS} 篇，再按「{query}」在本地筛选），"
                            f"每人至多 {args.papers_per_candidate} 篇；仅按姓名取回的候选人在 pool.by_name_only 里，"
                            "其证据未与同名者区分",
            "coauthor_records": coauthor_note,
            "same_institution": "按机构实体 ID 比对（软回避）；解析不出的机构按其首个词近似解析一次并注明",
            "advisor_student": "公开数据查不到师生关系，一律列入④",
        },
        "pool": {"source": "user list" if args.candidates else "keyword search",
                 "query": query,
                 "pool_papers": len(papers), "candidates": len(pool),
                 "bylines_without_id": no_id,
                 "unresolved": unresolved,
                 "unverifiable": [c["name"] or f"person {c['person_id']}" for c in pool if not c["papers"]],
                 "by_name_only": [c["name"] for c in pool if c.get("by_name_only")],
                 "removed_as_submission_authors": removed},
        "excluded": [card(s, reasons=s["conflicts"]["hard"]) for s in scored if s["conflicts"]["hard"]],
        "off_topic": [card(s, reason=fit["reason"]) for s, fit in off_topic],
        "results": results,
        "pairwise": pairwise,
        "data_snapshot": time.strftime("%Y-%m-%d"),
        "elapsed_s": round(time.time() - t0, 1),
        "cost": {"aminer_cny": round(sum(c for _, c in am.cost.values()), 2),
                 "aminer_calls": {a: int(n) for a, (n, _) in am.cost.items()},
                 "embedding_texts": len(texts), "judge_calls": len(chosen) + len(off_topic)},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="aminer-panel-matcher one-shot engine")
    ap.add_argument("--title", required=True, help="manuscript title")
    ap.add_argument("--abstract", default="", help="manuscript abstract (optional)")
    ap.add_argument("--keywords", default="", help="key phrases of the topic, comma-separated with one phrase "
                    "per entry (default: the title); seeds the pool and selects each reviewer's own on-topic papers")
    ap.add_argument("--candidates", default="", help="use this reviewer list instead of a keyword pool: "
                    "'Name@Institution;Name' (give the institution down to the department to pin down a name)")
    ap.add_argument("--authors", default="", help="';'-separated manuscript authors (strongly recommended)")
    ap.add_argument("--orgs", default="", help="';'-separated author institutions, aligned with --authors")
    ap.add_argument("--top", type=int, default=5, help="number of reviewers to recommend")
    ap.add_argument("--pool-size", type=int, default=20,
                    help="max candidates from the keyword pool (a --candidates list is never cut)")
    ap.add_argument("--papers-per-candidate", type=int, default=15)
    args = ap.parse_args()

    aminer_token = os.environ.get("AMINER_API_KEY")
    if not aminer_token:
        print("AMINER_API_KEY missing. Generate one at "
              "https://www.aminer.cn/open/board?tab=control", file=sys.stderr)
        return 2
    glm_key = os.environ.get("GLM_API_KEY")
    if not glm_key:
        print("GLM_API_KEY missing (embedding/judge plane). Generate one at "
              "https://open.bigmodel.cn", file=sys.stderr)
        return 2

    authors = [a.strip() for a in args.authors.split(";") if a.strip()] if args.authors else []
    orgs = [o.strip() for o in args.orgs.split(";")] if args.orgs else []
    query = " ".join(k.strip() for k in re.split(r"[,，;；]", args.keywords) if k.strip()) or args.title

    am = OpenPlatform(aminer_token)
    glm = GLM(glm_key,
              os.environ.get("GLM_BASE_URL", GLM_BASE_DEFAULT),
              os.environ.get("PANEL_EMBED_MODEL", EMBED_MODEL_DEFAULT),
              os.environ.get("PANEL_CHAT_MODEL", CHAT_MODEL_DEFAULT))
    try:
        output = match(args, am, glm, authors, orgs, query)
    except (RuntimeError, urllib.error.HTTPError) as e:
        print(f"[Error] {e}", file=sys.stderr)
        return 1

    print(json.dumps(output, ensure_ascii=False, indent=2))

    print("\n #  score    reviewer                    institution                 ③", file=sys.stderr)
    for card in output["results"]:
        print(f"{card['rank']:>2}  {card['score']:<8.3f}  {card['name'][:26]:<26} {card['org'][:26]:<26} "
              f"{card['③潜在回避项']['status']}", file=sys.stderr)
        if card["⑤可替代人选"]:
            alt = card["⑤可替代人选"]
            print(f"    └ alt     {alt['name'][:26]:<26} {alt['org'][:26]:<26} {alt['③潜在回避项']['status']}",
                  file=sys.stderr)
    for e in output["excluded"]:
        print(f"[Excluded] {e['name']}: {e['reasons'][0]}", file=sys.stderr)
    for e in output["off_topic"]:
        print(f"[Off topic] {e['name']}: best paper judged unrelated to the manuscript", file=sys.stderr)
    if output["pool"]["removed_as_submission_authors"]:
        print(f"[Note] manuscript authors removed from the pool: "
              f"{', '.join(output['pool']['removed_as_submission_authors'])}", file=sys.stderr)
    for u in output["pool"]["unresolved"]:
        print(f"[Note] could not pin down {u['query']!r}: {len(u['hits'])} scholar(s) under that name"
              + (" - give the institution after @" if u["hits"] else ""), file=sys.stderr)
    if output["pool"]["unverifiable"]:
        print(f"[Note] no on-topic paper could be retrieved for: "
              f"{', '.join(output['pool']['unverifiable'])}", file=sys.stderr)
    if not output["coauthor_checked"]:
        print(f"[Warn] {output['coverage']['coauthor_records']}", file=sys.stderr)
    if not authors:
        print("[Note] author list missing - every ③ reads 'conflict NOT checked'", file=sys.stderr)
    cost = output["cost"]
    calls = ", ".join(f"{a} x{n}" for a, n in cost["aminer_calls"].items())
    print(f"[Cost] AMiner ¥{cost['aminer_cny']:.2f} ({calls}) + embedding x{cost['embedding_texts']} texts "
          f"+ judge x{cost['judge_calls']} calls | elapsed {output['elapsed_s']}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
