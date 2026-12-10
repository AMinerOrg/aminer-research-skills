"""Radar mode: incremental new works + opportunity signals -> graded digest."""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import (baseline_keys, classify_opportunity, compute_new, html_to_text, http_get,
                  is_proceedings_entry, load_json, now_iso, page_hash, role_labels, save_json,
                  work_key)

ATOM = "{http://www.w3.org/2005/Atom}"


OPENALEX_PER_PAGE = 200
OPENALEX_MAX_PAGES = 10


def _oa_paginate(fetch_page, max_pages: int = OPENALEX_MAX_PAGES):
    """Follow `meta.next_cursor` until it comes back empty.

    A single request at per-page=200 silently truncates a prolific author: 200 is
    the API maximum, not "all of them". Returns (works, hit_cap) so the caller can
    say the count is a floor rather than a total. Split out from the HTTP call so
    the paging loop itself is testable offline.
    """
    works: list[dict] = []
    cursor = "*"
    for _ in range(max_pages):
        payload = fetch_page(cursor)
        works += [_oa_work(x) for x in (payload.get("results") or [])]
        cursor = (payload.get("meta") or {}).get("next_cursor")
        if not cursor:
            return works, False
    return works, True


def fetch_openalex(author_id: str, mailto: str = "", days: int = 400,
                   max_pages: int = OPENALEX_MAX_PAGES,
                   truncated: list | None = None) -> list[dict]:
    flt = (f"authorships.author.id:{author_id},"
           f"from_publication_date:{_date_days_ago(days)}")

    def _page(cursor: str) -> dict:
        params = {"filter": flt, "sort": "publication_date:desc",
                  "per-page": OPENALEX_PER_PAGE, "cursor": cursor}
        if mailto:
            params["mailto"] = mailto
        return json.loads(http_get("https://api.openalex.org/works", params,
                                   headers={"Accept": "application/json"}))

    works, hit_cap = _oa_paginate(_page, max_pages)
    if hit_cap and truncated is not None:
        truncated.append(f"paged to the cap of {max_pages * OPENALEX_PER_PAGE} works")
    return works


def _date_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()


def _oa_work(x: dict) -> dict:
    doi = (x.get("doi") or "").replace("https://doi.org/", "")
    return {
        "openalex": x.get("id", "").rsplit("/", 1)[-1],
        "doi": doi,
        "title": x.get("display_name") or x.get("title") or "",
        "abstract": x.get("abstract_inverted_index") and _invert(x["abstract_inverted_index"]) or "",
        "year": x.get("publication_year"),
        "publication_date": x.get("publication_date") or "",
        "venue": ((x.get("primary_location") or {}).get("source") or {}).get("display_name", ""),
        "url": x.get("id", ""),
        "source": "openalex",
    }


def _invert(idx: dict) -> str:
    pos = {}
    for word, indices in idx.items():
        for i in indices:
            pos[i] = word
    return " ".join(pos[k] for k in sorted(pos))


def fetch_arxiv(author_name: str, max_results: int = 100) -> list[dict]:
    q = 'au:"' + author_name.replace('"', "") + '"'
    xml = http_get("https://export.arxiv.org/api/query", {
        "search_query": q, "start": 0, "max_results": max_results,
        "sortBy": "submittedDate", "sortOrder": "descending",
    }, polite_seconds=3.0)
    root = ET.fromstring(xml)
    out = []
    for e in root.findall(ATOM + "entry"):
        aid = (e.findtext(ATOM + "id") or "").rsplit("/", 1)[-1]
        out.append({
            "arxiv_id": aid,
            "title": re.sub(r"\s+", " ", e.findtext(ATOM + "title") or ""),
            "abstract": re.sub(r"\s+", " ", e.findtext(ATOM + "summary") or ""),
            "year": (e.findtext(ATOM + "published") or "")[:4] or None,
            "publication_date": (e.findtext(ATOM + "published") or "")[:10],
            "url": e.findtext(ATOM + "id") or "",
            "source": "arxiv",
        })
    return out


def _orcid_work(w: dict, orcid: str) -> dict | None:
    """One ORCID work-summary -> one work record, or None if it is not a personal work.

    Kept separate from the HTTP call so the null-shaped fields ORCID actually returns
    can be exercised offline. Every nested field here can be present-as-object,
    present-as-list, or explicit null.
    """
    title = (((w.get("title") or {}).get("title") or {}).get("value") or "")
    if is_proceedings_entry(title):
        return None  # ORCID 里登记的整本论文集，不是个人成果
    doi = ""
    for ext in ((w.get("external-ids") or {}).get("external-id") or []):
        if str(ext.get("external-id-type", "")).lower() == "doi":
            doi = ext.get("external-id-value", "")
    return {
        "doi": doi, "orcid": orcid, "title": title,
        "year": ((w.get("publication-date") or {}).get("year") or {}).get("value"),
        # `url` is an object when present and null when absent; a bare
        # `w.get("url", {})` returns None for the null case and then raises.
        "url": (w.get("url") or {}).get("value", ""), "source": "orcid",
    }


def fetch_orcid(orcid: str) -> list[dict]:
    data = http_get(f"https://pub.orcid.org/v3.0/{orcid}/record",
                    headers={"Accept": "application/json"})
    rec = json.loads(data)
    out = []
    for group in (((rec.get("activities-summary") or {}).get("works") or {}).get("group") or []):
        for w in group.get("work-summary", []):
            rec_w = _orcid_work(w, orcid)
            if rec_w is not None:
                out.append(rec_w)
    return out


def fetch_opportunities(url: str) -> dict:
    """Fetch one monitored page and classify it. The full text is kept only as a
    4000-char excerpt for the digest; hashing uses the whole normalized text."""
    html = http_get(url, polite_seconds=1.0)
    text = html_to_text(html)
    return {"url": url, "hash": page_hash(text), "text": text[:4000],
            "text_len": len(text), "signal": classify_opportunity(text)}


def _with_display(op: dict, lang: str) -> dict:
    """Copy of a page record with role labels rendered, for humans reading the JSON.

    The signal keeps the canonical role keys; the rendered labels are added
    alongside so a reader does not have to know the key vocabulary.
    """
    out = dict(op)
    sig = dict(out.get("signal") or {})
    sig["roles_display"] = role_labels(sig.get("roles"), lang)
    out["signal"] = sig
    return out


def _page_entry(v) -> dict:
    """Back-compat: an older state file stored a bare hash string, not a dict."""
    if isinstance(v, dict):
        return v
    return {"hash": v} if v else {}


def run(config_path: str, state_path: str, out_dir: str, offline_fixture: str = "",
        lang: str = "") -> dict:
    cfg = load_json(config_path)
    lang = resolve_lang(cfg, lang)
    state = load_json(state_path) if Path(state_path).exists() else {"seen": {}, "pages": {}, "runs": []}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    works: list[dict] = []
    opportunities = []
    warnings: list[dict] = []

    def _try(source: str, target: str, fn):
        """One dead source must not kill the run.

        The radar fans out over ORCID / OpenAlex / arXiv / a list of pages; any of
        them can 404, rate-limit, or time out while the others are fine. Failures are
        collected and surfaced in the digest instead of aborting the whole pass.
        """
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - per-source isolation is the point
            warnings.append({"source": source, "target": target,
                             "error": f"{type(exc).__name__}: {exc}"[:300]})
            return None

    if offline_fixture:
        fx = load_json(offline_fixture)
        works = fx.get("works", [])
        opportunities = fx.get("opportunities", [])
    else:
        for p in cfg.get("persons", []):
            # works_file: a pre-fetched JSON list of works. Any source can produce it
            # (an AMiner-backed search skill, a lab publication page scraper, an export
            # from another tool); the radar only needs the fields it dedups on.
            if p.get("works_file"):
                wf = Path(p["works_file"])
                if not wf.exists():
                    # The path is resolved against the current working directory, not
                    # against the config file, which is the usual surprise here.
                    sys.exit(f"works_file not found: {wf.resolve()}\n"
                             f"  person: {p.get('id') or p.get('name')}\n"
                             f"  paths are resolved from the current directory "
                             f"({Path.cwd()}), not from the config file's directory")
                works += [dict(w, source=w.get("source") or "works_file")
                          for w in load_json(str(wf))]
            if p.get("openalex"):
                trunc: list[str] = []
                got = _try("openalex", p["openalex"], lambda: fetch_openalex(
                    p["openalex"], cfg.get("mailto", ""), cfg.get("lookback_days", 400),
                    truncated=trunc))
                works += got or []
                for note in trunc:
                    # Not a failure, but still a coverage gap: say so where the
                    # reader looks for health, instead of reporting a total that
                    # is really a floor.
                    warnings.append({"source": "openalex", "target": p["openalex"],
                                     "error": note})
            if p.get("orcid"):
                works += _try("orcid", p["orcid"], lambda: fetch_orcid(p["orcid"])) or []
            if p.get("arxiv_author"):
                works += _try("arxiv", p["arxiv_author"],
                              lambda: fetch_arxiv(p["arxiv_author"])) or []
            for url in p.get("positions_urls") or []:
                op = _try("page", url, lambda u=url: fetch_opportunities(u))
                if op:
                    opportunities.append(op)

    seen = baseline_keys(state)
    new_works = compute_new(seen, works)
    new_pages = []
    for op in opportunities:
        old = _page_entry((state.get("pages") or {}).get(op["url"]))
        op["_changed"] = old.get("hash") != op["hash"]
        if op["_changed"] and (op.get("signal") or {}).get("is_opportunity"):
            new_pages.append(op)

    # 招人状态是「持续状态」而非「变更事件」：只要页面当前仍在招人，每次都要列出来，
    # 不能因为本次哈希没变就消失。否则问「他/她/该组现在招人吗」会得到空报告。
    recruiting_now = [op for op in opportunities
                      if (op.get("signal") or {}).get("category") == "recruiting"]

    report = _digest(new_works, new_pages, offline_fixture=bool(offline_fixture),
                     recruiting_pages=recruiting_now, lang=lang, warnings=warnings)
    (out / "radar_digest.md").write_text(report, encoding="utf-8", newline="\n")

    state.setdefault("schema", 2)
    seen_map = state.setdefault("seen", {})
    for w in new_works:
        k = work_key(w)
        entry = seen_map.setdefault(k, {"first_seen": now_iso()})
        entry["title"] = w.get("title")
        entry["published"] = w.get("publication_date") or (
            str(w.get("year")) if w.get("year") else "")
        entry["aliases"] = sorted(set(entry.get("aliases") or []) | set(w.get("_keys") or []) | {k})
    pages_map = state.setdefault("pages", {})
    for op in opportunities:
        sig = op.get("signal") or {}
        pages_map[op["url"]] = {"hash": op["hash"], "algo": "sha256:16:norm_text",
                                "text_len": op.get("text_len", len(op.get("text") or "")),
                                "category": sig.get("category", "none"),
                                "recruiting": sig.get("category") == "recruiting",
                                "recruiting_confidence": sig.get("confidence", "n/a"),
                                "roles": sig.get("roles") or [],
                                "last_seen": now_iso()}
    state.setdefault("runs", []).append({
        "at": now_iso(), "new_works": len(new_works), "new_opportunities": len(new_pages),
        "recruiting_opportunities": len(recruiting_now),
        "failed_sources": len(warnings),
        "published_since": _date_days_ago(cfg.get("lookback_days", 400)),
        "state_schema": 2,
    })
    save_json(state_path, state)
    save_json(out / "radar_result.json", {
        "generated": now_iso(), "new_works": new_works, "new_opportunities": new_pages,
        "opportunities_recruiting": [_with_display(op, lang) for op in recruiting_now],
        "opportunities_other": [_with_display(op, lang) for op in new_pages
                                if id(op) not in {id(x) for x in recruiting_now}],
        "warnings": warnings,
        "counts": {"new_works": len(new_works), "new_opportunities": len(new_pages),
                   "recruiting_opportunities": len(recruiting_now),
                   "failed_sources": len(warnings)},
        "lang": lang,
    })
    return {"new_works": len(new_works), "new_opportunities": len(new_pages),
            "recruiting_opportunities": len(recruiting_now),
            "failed_sources": len(warnings),
            "digest": str(out / "radar_digest.md")}


DIGEST_LABELS = {
    "zh": {
        "title": "# 人才动态雷达简报",
        "generated": "生成时间：{ts}",
        "offline": "> 数据源：离线夹具（自证模式），非实时抓取。",
        "h1": "## 一、课题组在招人（Lab recruiting）",
        "h1_note": "> 单独置顶的原因：招人是本简报里唯一可以立刻行动的条目（报考 / 投简历 / 发邮件），"
                   "而征稿、会议通知对「要不要联系这位老师」几乎没有信息量。"
                   "只要页面当前仍在招人，即便本次内容没有变化也会持续列出（标「状态未变」）。",
        "none1": "- 本期未检出招人信号。**未检出 ≠ 不招**：个人主页未必上网、英文站可能用其他措辞，"
                 "建议直接看 homepage / Join us 页。",
        "role_none": "未标明具体岗位（页面有招人/截止日期词，但未识别出岗位名）",
        "changed": "本页有更新",
        "unchanged": "状态未变（持续有效）",
        "recruit": "- **在招：{roles}**｜优先级 {pri}｜{note}",
        "link": "  - 链接：{url}",
        "hit": "  - 命中：「{kw}」…{ctx}",
        "raw": "  - 原文：{head}…",
        "weak": "- 另有 {n} 个页面仅命中弱信号（如导航栏 “Join Us”），未计入在招，供人工抽查：{links}",
        "norole": "> ⚠️ 有招人页未识别出具体岗位：关键词命中了招人/截止日期词，但附近没有学位/岗位名，"
                  "请点开链接确认在招什么（规则层不做语义判断）。",
        "h2": "## 二、近期发表（近 180 天）",
        "none2": "- 本期无近 180 天新发表。",
        "recent": "- {title} | {venue} | {date} | {url} | 源:{src}",
        "h3": "## 三、其它机会信号（征稿 / 申报 / 截止日期）",
        "none3": "- 本期无新增。",
        "call": "征稿/申报", "deadline": "仅截止日期", "other": "其它",
        "opp": "- **{cat}**（{pri}）| {url} | 命中：{snips}",
        "h4": "## 四、首次收录（含历史回填）",
        "none4": "- 无。",
        "backfill": "- 首次收录 | {title} | {date} | 源:{src}",
        "h5": "## 五、监测健康度",
        "health": "- 本次首次收录：{n} 篇（其中近 180 天发表 {recent} 篇、历史回填 {backfill} 篇）；"
                  "在招页：{rec} 个；其它机会信号：{other}",
        "caliber": "- **口径**：`first_seen` = 雷达首次收录时间；`published` = 作品发表日期。"
                   "二者不等价，首次运行会把历史存量列为「首次收录」，不代表新发表。",
        "reminder": "- 提醒：OpenAlex / ORCID 覆盖不全；中文期刊库需另接数据源；"
                    "机会页依赖关键词，需人工复核并定期核验。",
        "warn_head": "- ⚠️ 本次有 {n} 个数据源未能完整返回（失败或截断），**其余源照常**；缺口不等于没有，"
                     "不要把「本条线没查到」当成「没有」：",
        "warn_line": "  - {src}｜{tgt}｜{err}",
    },
    "en": {
        "title": "# Talent Radar Digest",
        "generated": "Generated: {ts}",
        "offline": "> Source: offline fixture (self-check mode), not a live fetch.",
        "h1": "## 1. The group is recruiting",
        "h1_note": "> Why this comes first: a vacancy is the only item here a reader can act on "
                   "today (apply, email, send a CV). Calls for papers carry almost no signal for "
                   "'should I contact this professor'. A page that is still recruiting stays "
                   "listed even when its content did not change (marked unchanged).",
        "none1": "- No recruiting signal detected this run. **Not detected is not the same as not "
                 "recruiting**: a homepage may be missing, or the English site may word it "
                 "differently. Check the homepage / Join us page directly.",
        "role_none": "no specific role named (the page has a hiring or deadline term, but no role word near it)",
        "changed": "this page changed",
        "unchanged": "unchanged (still open)",
        "recruit": "- **Recruiting: {roles}** | priority {pri} | {note}",
        "link": "  - Link: {url}",
        "hit": "  - Matched \"{kw}\" ... {ctx}",
        "raw": "  - Original: {head}...",
        "weak": "- {n} further page(s) matched only a weak phrase (e.g. a nav item \"Join Us\") and are "
                "not counted as recruiting; listed for a human spot-check: {links}",
        "norole": "> Warning: a recruiting page names no role. A hiring or deadline term matched, but no "
                  "degree or position word appears near it. Open the link to see what is actually open "
                  "(the rule layer does not judge semantics).",
        "h2": "## 2. Recent publications (last 180 days)",
        "none2": "- No publications in the last 180 days this run.",
        "recent": "- {title} | {venue} | {date} | {url} | src:{src}",
        "h3": "## 3. Other opportunity signals (calls for papers / grants / deadlines)",
        "none3": "- Nothing new this run.",
        "call": "call/for-papers", "deadline": "deadline only", "other": "other",
        "opp": "- **{cat}** ({pri}) | {url} | matched: {snips}",
        "h4": "## 4. First-seen only (includes historical backfill)",
        "none4": "- None.",
        "backfill": "- first seen | {title} | {date} | src:{src}",
        "h5": "## 5. Monitoring health",
        "health": "- First seen this run: {n} work(s) (recent {recent}, historical backfill {backfill}); "
                  "recruiting pages: {rec}; other opportunity signals: {other}",
        "caliber": "- **Definitions**: `first_seen` is when the radar first recorded the work; "
                   "`published` is its publication date. They are not the same -- a first run lists "
                   "the existing backlog as 'first seen', which does not mean newly published.",
        "reminder": "- Reminder: OpenAlex / ORCID coverage is incomplete; Chinese-language venues need "
                    "another source; opportunity pages rest on keyword rules and need human review.",
        "warn_head": "- Warning: {n} source(s) did not return completely this run (failure or truncation) "
                     "while **the rest ran normally**. A gap is not a clean zero -- do not read "
                     "\"not found here\" as \"none\":",
        "warn_line": "  - {src} | {tgt} | {err}",
    },
}


def resolve_lang(cfg: dict, override: str = "") -> str:
    """Language for the digest. Explicit override > config > zh."""
    lang = (override or cfg.get("lang") or "zh").lower()
    return lang if lang in DIGEST_LABELS else "zh"


def _digest(new_works, opportunities, offline_fixture=False, recruiting_pages=None,
            lang: str = "zh", warnings=None) -> str:
    """Render the graded digest.

    Section order is a contract, not a preference: recruiting first (the only
    actionable item), then recent work, then non-recruiting signals, then
    backfill, then health. Tests assert this order.
    """
    L = DIGEST_LABELS.get(lang) or DIGEST_LABELS["zh"]
    lines = [L["title"], "", L["generated"].format(ts=now_iso())]
    if offline_fixture:
        lines.append(L["offline"])
    if recruiting_pages is None:  # compatible with callers that pass only the incremental list
        recruiting_pages = [op for op in opportunities
                            if (op.get("signal") or {}).get("category") == "recruiting"]
    rid = {id(x) for x in recruiting_pages}
    other_ops = [op for op in opportunities if id(op) not in rid]
    recent_cut = _date_days_ago(180)
    recent = [w for w in new_works if str(w.get("publication_date") or "") >= recent_cut]
    backfill = [w for w in new_works if w not in recent]

    lines += ["", L["h1"], "", L["h1_note"], ""]
    if not recruiting_pages:
        lines.append(L["none1"])
    # weak = only a soft phrase such as a "Join us" nav item; demoted to one summary line
    weak = [op for op in recruiting_pages
            if (op.get("signal") or {}).get("confidence") == "weak"]
    strong = [op for op in recruiting_pages if id(op) not in {id(x) for x in weak}]
    # Group only by confidence, keeping fetch order inside each group: explainable,
    # and a noisy page cannot push a real vacancy down the list.
    strong.sort(key=lambda op: 0 if (op.get("signal") or {}).get("confidence") == "confirmed" else 1)
    no_role = False
    for op in strong:
        sig = op.get("signal") or {}
        labels = role_labels(sig.get("roles"), lang)
        roles = ("、" if lang == "zh" else ", ").join(labels)
        if not roles:
            no_role = True
            roles = L["role_none"]
        note = L["changed"] if op.get("_changed", True) else L["unchanged"]
        lines.append(L["recruit"].format(roles=roles, pri=sig.get("priority", ""), note=note))
        lines.append(L["link"].format(url=op.get("url")))
        for s in (sig.get("snippets") or [])[:2]:
            lines.append(L["hit"].format(kw=s["keyword"], ctx=s["context"][:56]))
        head = re.sub(r"\s+", " ", op.get("text") or "")[:80]
        if head:
            lines.append(L["raw"].format(head=head))
    if weak:
        links = ", ".join(op.get("url", "") for op in weak)
        lines.append(L["weak"].format(n=len(weak), links=links))
    if no_role:
        lines += ["", L["norole"]]

    lines += ["", L["h2"], ""]
    if not recent:
        lines.append(L["none2"])
    for w in recent:
        src = "+".join(w.get("_sources") or []) or w.get("source", "")
        lines.append(L["recent"].format(title=w.get("title", ""), venue=w.get("venue") or src,
                                        date=w.get("publication_date") or w.get("year", ""),
                                        url=w.get("url", ""), src=src))

    lines += ["", L["h3"], ""]
    if not other_ops:
        lines.append(L["none3"])
    for op in other_ops:
        sig = op.get("signal") or {}
        cat = {"call": L["call"], "deadline_only": L["deadline"]}.get(sig.get("category"), L["other"])
        sep = "；" if lang == "zh" else "; "
        snips = sep.join(f"\"{s['keyword']}\" ... {s['context'][:56]}" for s in (sig.get("snippets") or [])[:2])
        lines.append(L["opp"].format(cat=cat, pri=sig.get("priority", ""), url=op.get("url"),
                                     snips=snips or "-"))

    lines += ["", L["h4"], ""]
    for w in backfill:
        src = "+".join(w.get("_sources") or []) or w.get("source", "")
        lines.append(L["backfill"].format(title=w.get("title", ""),
                                          date=w.get("publication_date") or w.get("year", ""), src=src))
    if not backfill:
        lines.append(L["none4"])

    lines += ["", L["h5"], "",
              L["health"].format(n=len(new_works), recent=len(recent), backfill=len(backfill),
                                 rec=len(recruiting_pages), other=len(other_ops)),
              L["caliber"], L["reminder"]]
    if warnings:
        # A failed source is a gap in coverage, not a clean zero. State it where the
        # reader looks for monitoring health, so "nothing found" is never overstated.
        lines.append(L["warn_head"].format(n=len(warnings)))
        for w in warnings:
            lines.append(L["warn_line"].format(src=w.get("source", "?"),
                                               tgt=w.get("target", "?"),
                                               err=w.get("error", "")))
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--offline-fixture", default="")
    ap.add_argument("--lang", default="", choices=["", "zh", "en"],
                    help="digest language; overrides config 'lang', defaults to zh")
    a = ap.parse_args()
    r = run(a.config, a.state, a.out, a.offline_fixture, a.lang)
    print(r)


if __name__ == "__main__":
    main()
