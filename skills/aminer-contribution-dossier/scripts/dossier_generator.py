#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""科研贡献证据档案 · 数据采集与五维计算（aminer-contribution-dossier）

输出证据 JSON（含 provenance 与 capabilities），档案正文的渲染由 agent 按
references/dossier-template.md 完成。

采集链路（纯 AMiner 开放平台接口，2026-12-01 实测 ≈¥12/份）：
  person_search(name+org) 定位 → person/stat 指标 → person/paper/relation
  全量论文 → paper_detail/batch（含作者消歧 id）→ 位次/合作/学生推断；
  另采 person/figure 履历、project（国基金 NSFC 与境外基金均覆盖，按学者覆盖有限）、patent。
  缺分区标签与正向被引两统计块（B2/B3/B4），
  清单见 references/data-interface-requirements.md。

用法：
  python3 dossier_generator.py --person "姓名" --org "机构" \
      --token "$AMINER_API_KEY" --out /tmp/dossier_data.json

纪律（与 SKILL.zh.md 硬性规则一致）：
  - 论文级"不展示"机制 refuse_pubs 已由平台废弃（2026-11-17 确认），不再执行过滤；
  - 被引总数双口径（平台计数器 vs 逐篇累加，重复记录致累加偏高，对外用计数器）；
  - 敏感字段（contact.email 等）不进入输出。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
def is_oid(s: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{24}", s or ""))


def auto_periods(span_years: int) -> list[tuple]:
    """按职业跨度自适应分期：>15 年五段，8~15 年三段，更短两段。"""
    if span_years > 15:
        return [(None, 2005), (2006, 2012), (2013, 2017), (2018, 2021), (2022, None)]
    if span_years > 7:
        return [(None, 2020), (2021, 2023), (2024, None)]
    return [(None, 2022), (2023, None)]


def period_label(bounds: tuple) -> str:
    lo, hi = bounds
    return f"{'≤' if lo is None else lo}{'~' if hi else '+'}{'' if hi is None else hi}"


def which_period(year, periods) -> int:
    for i, (lo, hi) in enumerate(periods):
        if (lo is None or (year or 0) >= lo) and (hi is None or (year or 9999) <= hi):
            return i
    return 0


# --------------------------------------------------------------------------- #
# 开放 API 模式（2026-12-01 起支持完整采集）
# HTTP 层复用本技能自带的 aminer_client.py——仓库 8 个 agent-workflow skill
# 同款精简客户端（副本间仅 SKILL_NAME 一行不同）：运行时探测 X-Platform、
# X-Skill-Version 动态读 SKILL.md、408/429/5xx 指数退避重试、
# 错误以 {code, success:False, ...} dict 返回而非抛异常。
# --------------------------------------------------------------------------- #
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aminer_client import _request as _api_request  # noqa: E402


def openapi_request(token: str, method: str, path: str, params=None, body=None):
    """经 aminer_client 发送请求。错误不抛异常，返回 {code, success:False, msg, error, retryable}。"""
    return _api_request(token, method, path, params=params, body=body)


def openapi_optional(call, api_name: str, cost_cny: float, cost: list, errors: list):
    """增量块容错：单个接口失败（权限/配额等）跳过降级，不阻断主流程。"""
    resp = call()
    ok = isinstance(resp, dict) and (resp.get("code") == 200 or resp.get("success") is True)
    if ok:
        cost.append((api_name, cost_cny))
        return resp.get("data") if resp.get("data") is not None else {}
    msg = ""
    if isinstance(resp, dict):
        msg = f"{resp.get('msg')}: {str(resp.get('error'))[:120]}"
    errors.append({"api": api_name, "error": msg[:200] or "empty response"})
    return None


def openapi_core(call, api_name: str):
    """主链路调用：失败即中止（无论文数据则档案无法生成）。"""
    resp = call()
    ok = isinstance(resp, dict) and (resp.get("code") == 200 or resp.get("success") is True)
    if not ok:
        msg = f"{resp.get('msg')}: {str(resp.get('error'))[:150]}" if isinstance(resp, dict) else str(resp)
        raise SystemExit(f"[dossier][openapi] 主链路接口 {api_name} 失败，中止：{msg}")
    return resp.get("data") or []


def openapi_locate(token: str, args) -> tuple:
    """学者定位：优先 24 位 id；姓名输入须配 --org（实测仅姓名同名干扰大）。"""
    if is_oid(args.person):
        return args.person, None, args.org
    if not args.org:
        raise SystemExit("姓名定位需要 --org（同名干扰大）；或直接传 24 位学者 id")
    r = openapi_request(token, "POST", "/api/person/search",
                        body={"name": args.person, "org": args.org, "size": 10})
    if not (isinstance(r, dict) and (r.get("code") == 200 or r.get("success") is True)):
        raise SystemExit(f"person_search 失败：{r.get('msg') if isinstance(r, dict) else r}")
    hits = r.get("data") or []
    if len(hits) == 1:
        print(f"[locate] 唯一命中: {hits[0].get('name')} / {hits[0].get('org')}")
        return hits[0]["id"], hits[0].get("name"), hits[0].get("org")
    if not hits:
        raise SystemExit(f"person_search 无命中：{args.person} @ {args.org}")
    for h in hits:
        print(f"  候选 {h.get('id')}  {h.get('name')}  {h.get('org')}  "
              f"被引 {h.get('n_citation')}")
    raise SystemExit("多候选：请核对后用 24 位 id 重跑")


def run_openapi(args) -> dict:
    token = args.token or os.environ.get("AMINER_API_KEY", "")
    if not token:
        raise SystemExit("openapi 模式需要 --token 或 AMINER_API_KEY")
    pid = openapi_locate(token, args)
    pid, p_name, p_org = pid if isinstance(pid, tuple) else (pid, None, None)
    cost = []  # (接口, 金额)

    # ---- 指标（¥0.5）与全量论文 id（¥1.5）：指标为增量块，失败降级 ----
    api_errors = []
    stat = openapi_optional(
        lambda: openapi_request(token, "POST", "/api/person/stat", body={"id": pid}),
        "person/stat", 0.5, cost, api_errors) or {}
    r = openapi_core(
        lambda: openapi_request(token, "GET", "/api/person/paper/relation", params={"id": pid}),
        "person/paper/relation")
    ids = [p.get("id") for p in r if p.get("id")]
    cost.append(("person/paper/relation", 1.5))
    if args.limit:
        ids = ids[: args.limit]

    # ---- 论文详情批量（¥0.01/返回篇，100/批；未返回的 id 不计费） ----
    papers = []
    for i in range(0, len(ids), 100):
        got = openapi_core(
            lambda b=ids[i:i + 100]: openapi_request(
                token, "POST", "/api/paper/detail/batch", body={"ids": b}),
            "paper_detail/batch")
        papers.extend(got)
        cost.append((f"paper_detail/batch×{len(got)}", 0.01 * len(got)))
    n = len(papers)

    # ---- 增量块（可跳过，单个失败自动降级） ----
    figure = projects = patents = None
    if not args.no_figure:
        figure = openapi_optional(
            lambda: openapi_request(token, "GET", "/api/person/figure", params={"id": pid}),
            "person/figure", 0.5, cost, api_errors)
    if not args.no_project:
        projects = openapi_optional(
            lambda: openapi_request(token, "GET", "/api/project/person/v3/open", params={"id": pid}),
            "project/person/v3/open", 1.5, cost, api_errors)
    if not args.no_patent:
        patents = openapi_optional(
            lambda: openapi_request(token, "GET", "/api/person/patent/relation", params={"id": pid}),
            "person/patent/relation", 1.5, cost, api_errors)

    # ---- 五维计算（年份缺失/脏值不进分期、保留总量） ----
    def clean_year(y):
        return y if isinstance(y, int) and 1950 < y < 2100 else None

    years = [clean_year(d.get("year")) for d in papers]
    years = [y for y in years if y]
    span = (max(years) - min(years)) if years else 0
    periods = auto_periods(span)
    first_year = min(years) if years else None

    fp = [Counter() for _ in periods]
    kw = [Counter() for _ in periods]
    per_year: Counter = Counter()
    coauth: Counter = Counter()
    coauth_info: dict = {}
    orgstat = defaultdict(lambda: [set(), set()])
    orgname: dict = {}
    students: Counter = Counter()
    student_years: defaultdict = defaultdict(list)
    advisors: Counter = Counter()
    n_dirty = n_yearless = n_author_noid = n_author_entries = 0

    for d in papers:
        y, i = clean_year(d.get("year")), None
        if d.get("year") is None:
            n_yearless += 1
        elif y is None:
            n_dirty += 1
        else:
            per_year[y] += 1
            i = which_period(y, periods)
        if i is not None:
            for k in (d.get("keywords") or [])[:8]:
                if isinstance(k, str) and len(k) > 2:
                    kw[i][k.lower()] += 1
        aus = d.get("authors") or []
        me = next((j for j, a in enumerate(aus) if a.get("id") == pid), None)
        seen = set()
        for a in aus:
            n_author_entries += 1
            aid = a.get("id")
            if not aid:
                n_author_noid += 1
                continue
            if aid == pid or aid in seen:
                continue
            seen.add(aid)
            coauth[aid] += 1
            orgs = (a.get("org") or "").strip()
            oid = a.get("orgid")
            if oid:
                orgname.setdefault(oid, orgs)
                orgstat[oid][0].add(aid)
                orgstat[oid][1].add(d.get("id"))
            prev = coauth_info.get(aid)
            if prev is None or not prev.get("org"):
                coauth_info[aid] = {"name": a.get("name"), "org": orgs, "orgid": oid}
        if me is None or i is None:
            continue
        na = len(aus)
        if na == 1:
            fp[i]["solo"] += 1
        elif me == 0:
            fp[i]["first"] += 1
            la = aus[-1]
            if la.get("id") and la["id"] != pid and \
                    first_year and first_year <= y <= first_year + 10:
                advisors[la["id"]] += 1
        elif me == na - 1:
            fp[i]["last"] += 1
            f = aus[0]
            if f.get("id") and f["id"] != pid:
                students[f["id"]] += 1
                student_years[f["id"]].append(y)
        else:
            fp[i]["mid"] += 1

    advisor_ids = {a for a, c in advisors.items() if c >= 2}
    students_out = []
    for sid, cnt in sorted(students.items(), key=lambda kv: -kv[1]):
        if cnt < 2 or sid in advisor_ids:
            continue
        yy = [y for y in student_years[sid] if y]
        inf = coauth_info.get(sid, {})
        students_out.append({
            "id": sid, "name": inf.get("name"), "joint_papers": cnt,
            "years": [min(yy), max(yy)] if yy else None, "org": inf.get("org"),
        })

    ncs = sorted((d.get("n_citation") or 0) for d in papers)
    top_works = sorted(papers, key=lambda d: -(d.get("n_citation") or 0))[:10]
    venue_raw: Counter = Counter()
    for d in papers:
        v = d.get("venue")
        nm = (v.get("raw") or v.get("sid")) if isinstance(v, dict) else v
        if nm:
            venue_raw[re.sub(r"\s+", " ", str(nm)).strip().upper()[:52]] += 1

    return {
        "mode": "openapi",
        "provenance": "www.aminer.cn/open open platform (live calls, 2026-12-01 pipeline)",
        "limited_run": bool(args.limit),
        "cost_log": [{"api": a, "cny": c} for a, c in cost],
        "cost_cny_total": round(sum(c for _, c in cost), 2),
        "api_errors": api_errors,   # 降级的增量块（权限/配额等），不阻断主流程
        "person": {
            "id": pid, "name": p_name, "org": p_org,
            "radar": {k: stat.get(k) for k in
                      ("pub_num", "citation_num", "h_index", "g_index",
                       "activity", "diversity", "sociability")},
        },
        "capabilities": {
            "research_content": True,
            "individual_contribution": "position_yes__corresponding_no",
            "reliability_reuse": "citations_exact__partitions_missing(B2)__cited_by_missing(B3/B4)",
            "collaboration_mentorship": "inference_validated__no_student_h_index(B4)",
            "task_fit_mapping": True,
            "extras": ["figure_career", "projects", "patents"],
            "missing_interfaces_doc": "references/data-interface-requirements.md",
        },
        "papers": {
            "display_count": n, "year_range": [min(years), max(years)] if years else None,
            "per_year": {str(k): v for k, v in sorted(per_year.items())},
            "doi_coverage_pct": round(sum(1 for d in papers if d.get("doi")) * 100 / max(n, 1), 1),
            "display_set_total_citation": sum(ncs),
            "citation_median": ncs[len(ncs) // 2] if ncs else 0,
            "citation_max": max(ncs) if ncs else 0,
        },
        "periods": [period_label(b) for b in periods],
        "position_fingerprint": [
            {"period": period_label(periods[i]),
             "first": fp[i]["first"], "last": fp[i]["last"],
             "middle": fp[i]["mid"], "solo": fp[i]["solo"],
             "last_pct": round(fp[i]["last"] * 100 / max(sum(fp[i].values()), 1))}
            for i in range(len(periods))
        ],
        "keywords_by_period": [
            {"period": period_label(periods[i]), "top": kw[i].most_common(10)}
            for i in range(len(periods))
        ],
        "top_venues": venue_raw.most_common(12),
        "collaborators": {
            "unique": len(coauth),
            "top": [{"id": aid, **coauth_info.get(aid, {}), "joint": c}
                    for (aid, c) in coauth.most_common(20)],
        },
        "org_stats": [
            {"orgid": oid, "org": orgname.get(oid, ""), "scholars": len(sc), "papers": len(pp)}
            for oid, (sc, pp) in sorted(orgstat.items(),
                                        key=lambda kv: (-len(kv[1][1]), -len(kv[1][0])))[:20]
        ],
        "inferred_students": {
            "rule": "本人末位 ∧ 对方第一作者 ≥2 篇，剔除训练期窗口（首发年后10年）上游命中者；"
                    "机构为论文署名地址（发表时点），无 h 指数（缺批量指标接口 B4）",
            "count": len(students_out), "list": students_out[:40],
        },
        "inferred_advisors": [
            {"id": aid, "name": coauth_info.get(aid, {}).get("name"), "joint_first_author_papers": c}
            for aid, c in advisors.most_common(5) if c >= 2
        ],
        "top_works": [{"id": d.get("id"), "title": d.get("title"), "year": d.get("year"),
                       "n_citation": d.get("n_citation") or 0,
                       "venue": (d.get("venue") or {}).get("raw")
                       if isinstance(d.get("venue"), dict) else d.get("venue")}
                      for d in top_works],
        "figure_career": figure and {"edus": figure.get("edus"), "works": figure.get("works")},
        "projects": [{"title": (x.get("titles") or [{}])[0].get("contents", [""])[0]
                      if x.get("titles") else None,
                      "source": x.get("project_source"), "amount": x.get("fund_amount"),
                      "currency": x.get("fund_currency")} for x in (projects or [])[:15]],
        "patents": [{"id": x.get("patent_id"),
                     "title": (x.get("title") or {}).get("en", [None])[0]}
                    for x in (patents or [])[:15]],
        "quality_notes": {
            "location": "仅姓名检索同名干扰大，定位须 name+org 或直接传 id",
            "author_id_coverage": f"作者条目 {n_author_noid}/{n_author_entries} 无消歧 id，未计入合作统计",
            "years": f"年份缺失 {n_yearless} 篇、脏年份 {n_dirty} 篇（未入分期，保留总量与合作统计）",
            "org_caliber": "机构=论文署名地址 orgid（发表时点），与档案当前机构口径不可直接比较；orgid 粒度不均需归并",
            "dup_records": "论文库存在重复记录，代表作排序前需标题级去重",
        },
    }


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="科研贡献证据档案数据采集")
    ap.add_argument("--person", required=True,
                    help="学者姓名（须配 --org）或 24 位 hex 学者 id")
    ap.add_argument("--org", help="姓名定位时的机构过滤（强烈建议，同名干扰大）")
    ap.add_argument("--token", help="开放平台 token，或环境变量 AMINER_API_KEY")
    ap.add_argument("--limit", type=int, default=0,
                    help="调试用：只取前 N 篇论文详情（0=全量）")
    ap.add_argument("--no-figure", action="store_true", help="跳过 person/figure（省 ¥0.5）")
    ap.add_argument("--no-project", action="store_true", help="跳过 project（省 ¥1.5）")
    ap.add_argument("--no-patent", action="store_true", help="跳过 patent（省 ¥1.5）")
    ap.add_argument("--out", default="-", help="证据 JSON 输出路径，- 为 stdout")
    args = ap.parse_args()

    data = run_openapi(args)
    text = json.dumps(data, ensure_ascii=False, indent=1, default=str)

    if args.out == "-":
        print(text)
    else:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        p = data.get("person") or {}
        pp = data["papers"]
        radar = p.get("radar") or {}
        print(f"[dossier] {p.get('name') or p.get('id')} "
              f"论文 {pp['display_count']} 篇 {pp['year_range']} | "
              f"h={radar.get('h_index')} 被引={radar.get('citation_num')}")
        print(f"[dossier] 推断学生 {data['inferred_students']['count']} 人 | "
              f"合作者 {data['collaborators']['unique']} 人 | "
              f"成本 ≈¥{data['cost_cny_total']}"
              f"{'（limited 调试跑）' if data.get('limited_run') else ''}")
        if data.get("api_errors"):
            for e in data["api_errors"]:
                print(f"[dossier] 降级: {e['api']} —— {e['error'][:80]}")
        print(f"[dossier] 缺口：分区标签(B2)/正向被引(B3)/批量指标(B4)，"
              f"见 references/data-interface-requirements.md")
        print(f"[dossier] JSON -> {args.out}")


if __name__ == "__main__":
    sys.exit(main())
