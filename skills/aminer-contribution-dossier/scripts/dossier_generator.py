#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""科研贡献证据档案 · 数据采集与五维计算（aminer-contribution-dossier）

输出证据 JSON（含 provenance 与 capabilities），档案正文的渲染由 agent 按
references/dossier-template.md 完成。

两种数据模式：
  mongo   全量模式：直连 AMiner 内部库（副本集只读账号），完整五维数据。
          连接串经 --mongo-uri 或环境变量 AMINER_MONGO_URI 注入，本脚本不落任何密钥。
  openapi 开放 API 模式：经开放平台定位学者并输出能力缺口报告；
          缺失接口清单见 references/data-interface-requirements.md。

用法：
  python3 dossier_generator.py --person <24位hex学者id> --mode mongo \
      --mongo-uri "$AMINER_MONGO_URI" --out /tmp/dossier_data.json
  python3 dossier_generator.py --person "姓名" --mode openapi --token "$AMINER_API_KEY"

纪律（与 SKILL.zh.md 硬性规则一致）：
  - 论文级"不展示"机制 refuse_pubs 已由平台废弃（2026-11-17 确认），不再执行过滤；
  - 被引总数双口径（平台计数器 vs 逐篇累加，重复记录致累加偏高，对外用计数器）；
  - 不做无索引扫描：仅 _id 等值 / authors._id 索引反查 / $in 批量点查；
  - 敏感字段（contact.email 等）不进入输出。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

PROVENANCE_DB = "aminer.production-read-replica"
OPENAPI_BASE = "https://datacenter.aminer.cn/gateway/open_platform"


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
# 开放 API 模式（stdlib）
# --------------------------------------------------------------------------- #
def openapi_request(token: str, method: str, path: str, params=None, body=None):
    url = OPENAPI_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", token)
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_openapi(args) -> dict:
    """开放 API 现状：仅学者定位 + 能力缺口报告（缺失接口见接口文档）。"""
    token = args.token or os.environ.get("AMINER_API_KEY", "")
    if not token:
        raise SystemExit("openapi 模式需要 --token 或 AMINER_API_KEY")

    person = None
    if is_oid(args.person):
        results = openapi_request(token, "GET", "/api/person/search",
                                  params={"query": args.person, "size": 10})
    else:
        results = openapi_request(token, "GET", "/api/person/search",
                                  params={"query": args.person, "size": 10})
    hits = (results or {}).get("data") or results or []
    candidates = [
        {"id": h.get("id"), "name": h.get("name"), "org": h.get("org")}
        for h in (hits if isinstance(hits, list) else [])
    ][:10]
    if is_oid(args.person):
        person = next((c for c in candidates if c["id"] == args.person), None)

    return {
        "mode": "openapi",
        "provenance": "open.aminer.cn open platform",
        "person": person or {"query": args.person},
        "person_candidates": candidates,
        "capabilities": {
            "research_content": "partial",
            "individual_contribution": False,   # 缺作者位次/通讯接口
            "reliability_reuse": "citations_bucket_only",
            "collaboration_mentorship": False,  # 缺共文与位次接口
            "task_fit_mapping": True,
            "missing_interfaces_doc": "references/data-interface-requirements.md",
        },
        "note": ("开放 API 模式暂无法生成完整档案：作者位次、通讯标注、分区标签、"
                 "共文网络、合规过滤所需接口缺失（见 references/data-interface-requirements.md）。"
                 "请转 mongo 全量模式，或等待 P0 接口上线。"),
    }


# --------------------------------------------------------------------------- #
# mongo 全量模式（pymongo，本仓 requirements.txt）
# --------------------------------------------------------------------------- #
def run_mongo(args) -> dict:
    try:
        from bson import ObjectId
        from pymongo import MongoClient
    except ImportError:
        raise SystemExit("mongo 模式需要 pymongo：pip install -r requirements.txt")

    uri = args.mongo_uri or os.environ.get("AMINER_MONGO_URI", "")
    if not uri:
        raise SystemExit("mongo 模式需要 --mongo-uri 或环境变量 AMINER_MONGO_URI")

    client = MongoClient(uri, serverSelectionTimeoutMS=15000,
                         unicode_decode_error_handler="ignore")
    db = client[args.mongo_db]
    pid = ObjectId(args.person)

    # ---- 学者主档（只取安全字段，排除邮箱等敏感信息） ----
    p = db["person"].find_one({"_id": pid}) or {}
    if not p:
        raise SystemExit(f"person {args.person} 不存在")
    contact = p.get("contact") or {}
    interests = [i if isinstance(i, str) else i.get("t", "")
                 for i in (p.get("interests") or []) if i]
    person_meta = {
        "id": str(p["_id"]),
        "name": p.get("name"), "name_zh": p.get("name_zh"),
        "affiliation": contact.get("affiliation") or contact.get("affiliation_zh"),
        "position": [x.get("n") for x in (p.get("pos") or []) if isinstance(x, dict)],
        "platform_counters": {          # 全量口径（含不展示论文）
            "n_pubs": p.get("n_pubs"), "h_index": p.get("h_index"),
            "g_index": p.get("g_index"), "n_citation": p.get("n_citation"),
        },
        "first_pub_year": p.get("first_pub_year"), "latest_pub_year": p.get("latest_pub_year"),
        "interests": interests,
        "orcid": bool(p.get("orcid")),
    }

    # ---- 数据质量统计（论文级"不展示"机制 refuse_pubs 已于 2026-11-17 废弃，不再过滤） ----
    compliance = {
        "privacy_filter": "refuse_pubs 机制已废弃（2026-11-17 平台确认），无论文级不展示过滤",
        "dirty_years_removed": 0,
        "decode_errors": 0,
    }

    # ---- 论文采集（authors._id 索引反查） ----
    proj = {"title": 1, "year": 1, "venue": 1, "authors": 1, "keywords": 1,
            "doi": 1, "n_citation": 1, "lang": 1}
    papers, n_decode_err, dirty_years = [], 0, 0
    for d in db["publication_dupl"].find({"authors._id": pid}, proj):
        try:
            y = d.get("year")
            if isinstance(y, int) and y < 1950:   # 脏年份剔除（如 1923）
                dirty_years += 1
                continue
            papers.append(d)
        except Exception:
            n_decode_err += 1
    compliance["dirty_years_removed"] = dirty_years
    compliance["decode_errors"] = n_decode_err

    years = [d["year"] for d in papers if d.get("year")]
    span = (max(years) - min(years)) if years else 0
    periods = auto_periods(span)
    n = len(papers)

    # ---- 五维计算 ----
    fp = [Counter() for _ in periods]
    kw = [Counter() for _ in periods]
    coauth: Counter = Counter()
    students: Counter = Counter()
    student_years: defaultdict = defaultdict(list)
    advisors: Counter = Counter()
    corr_papers = 0
    per_year: Counter = Counter()

    for d in papers:
        y = d.get("year")
        i = which_period(y, periods)
        per_year[y] += 1
        for k in (d.get("keywords") or [])[:8]:
            if isinstance(k, str) and len(k) > 2:
                kw[i][k] += 1
        aus = d.get("authors") or []
        for j, a in enumerate(aus):
            aid = a.get("_id")
            if aid == pid:
                if a.get("is_corresponding") in (True, 1):
                    corr_papers += 1
                if len(aus) == 1:
                    fp[i]["solo"] += 1
                elif j == 0:
                    fp[i]["first"] += 1
                elif j == len(aus) - 1:
                    fp[i]["last"] += 1
                    f = aus[0]
                    if f.get("_id") and f["_id"] != pid:
                        students[f["_id"]] += 1
                        student_years[f["_id"]].append(y)
                else:
                    fp[i]["mid"] += 1
                if j == 0 and len(aus) > 1 and aus[-1].get("_id") and aus[-1]["_id"] != pid:
                    # 上游（师承）推断仅统计训练期窗口（首发年后10年内），排除学生成才后的角色反转论文
                    fy = min(years) if years else None
                    if fy is not None and isinstance(y, int) and fy <= y <= fy + 10:
                        advisors[(str(aus[-1]["_id"]), aus[-1].get("name"))] += 1
            if aid and aid != pid:
                coauth[(str(aid), a.get("name"))] += 1

    ncs = [d.get("n_citation") or 0 for d in papers]
    ncs_sorted = sorted(ncs)
    top_works = sorted(papers, key=lambda d: -(d.get("n_citation") or 0))[:10]
    venue_raw: Counter = Counter()
    for d in papers:
        v = d.get("venue")
        nm = (v.get("raw") or v.get("sid")) if isinstance(v, dict) else v
        if nm:
            venue_raw[re.sub(r"\s+", " ", str(nm)).strip().upper()[:52]] += 1

    # 上游命中者（长辈）不入培养名单：按 id 聚合变体后取窗口内合计≥2者
    adv_by_id = {}
    for (aid, _nm), c in advisors.items():
        adv_by_id[aid] = adv_by_id.get(aid, 0) + c
    advisor_ids = {a for a, c in adv_by_id.items() if c >= 2}
    excluded_upstream = sorted(
        a for a, v in students.items() if v >= 2 and str(a) in advisor_ids)

    # 推断学生详情（批量 _id 点查）
    strong = [k for k, v in students.items() if v >= 2 and str(k) not in advisor_ids]
    info = {}
    for i in range(0, len(strong), 200):
        chunk = strong[i:i + 200]
        for q in db["person"].find({"_id": {"$in": chunk}},
                                   {"name": 1, "org": 1, "org_zh": 1, "h_index": 1}):
            info[str(q["_id"])] = q
    students_out = []
    for sid, cnt in sorted(students.items(), key=lambda kv: -kv[1]):
        if cnt < 2:
            continue
        if str(sid) in advisor_ids:   # 上游命中者（长辈）不入培养名单
            continue
        q = info.get(str(sid), {})
        yrs = [y for y in student_years[sid] if y]
        students_out.append({
            "id": str(sid), "name": q.get("name"), "joint_papers": cnt,
            "years": [min(yrs), max(yrs)] if yrs else None,
            "org": q.get("org") or q.get("org_zh"), "h_index": q.get("h_index"),
        })

    # 分区标签（$in 批量点查，_id 键）
    part_tags: Counter = Counter()
    n_partitioned = 0
    ids = [d["_id"] for d in papers]
    for i in range(0, len(ids), 500):
        for q in db["publication_es_additional_data"].find(
                {"_id": {"$in": ids[i:i + 500]}}, {"conf_tag": 1}):
            ct = q.get("conf_tag") or []
            if ct:
                n_partitioned += 1
            for t in ct:
                part_tags[t] += 1

    # NSFC 关联（Match_ID 对齐覆盖有限，0 命中不作"无基金"结论）
    nsfc = list(db["person_nsfc"].find({"Match_ID": pid},
             {"title": 1, "class": 1, "year": 1, "funding_amount": 1, "affiliation": 1}))

    result = {
        "mode": "mongo",
        "provenance": PROVENANCE_DB,
        "person": person_meta,
        "compliance": compliance,
        "capabilities": {
            "research_content": True,
            "individual_contribution": "position_based",   # CRediT 未接入
            "reliability_reuse": "partitions_yes__retraction_code_reuse_blank",
            "collaboration_mentorship": "inference_validated",
            "task_fit_mapping": True,
        },
        "papers": {
            "display_count": n, "year_range": [min(years), max(years)] if years else None,
            "per_year": {str(k): v for k, v in sorted(
                (k, v) for k, v in per_year.items() if k)},
            "doi_coverage_pct": round(sum(1 for d in papers if d.get("doi")) * 100 / max(n, 1), 1),
            "citation_coverage_pct": round(sum(1 for d in papers if d.get("n_citation") is not None) * 100 / max(n, 1), 1),
            "display_set_total_citation": sum(ncs),
            "citation_median": ncs_sorted[len(ncs) // 2] if ncs else 0,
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
            "top": [{"name": nm, "id": aid, "joint": c}
                    for (aid, nm), c in coauth.most_common(20)],
        },
        "inferred_students": {
            "rule": "本人末位 ∧ 对方第一作者 ≥2 篇，且剔除推断上游（师承）命中者——培养名单仅收录学生与晚辈；上游推断仅统计训练期窗口（首发年后10年）内的第一作者论文，防止学生成才后角色反转的污染；资深同事深合作与同名污染需人工抽查",
            "count": len(students_out), "excluded_upstream_ids": excluded_upstream, "list": students_out[:40],
        },
        "inferred_advisors": [
            {"name": nm, "id": aid, "joint_first_author_papers": c}
            for (aid, nm), c in advisors.most_common(5) if c >= 2
        ],
        "corresponding_flagged_papers": corr_papers,
        "partition_tags": {"papers_tagged": n_partitioned,
                           "distribution": part_tags.most_common(12)},
        "nsfc_projects": [{"title": x.get("title"), "class": x.get("class"),
                           "year": x.get("year"), "amount": x.get("funding_amount")}
                          for x in nsfc[:10]],
        "top_works": [{"id": str(d["_id"]), "title": d.get("title"), "year": d.get("year"),
                       "n_citation": d.get("n_citation") or 0,
                       "venue": (d.get("venue") or {}).get("raw")
                       if isinstance(d.get("venue"), dict) else d.get("venue")}
                      for d in top_works],
        "quality_notes": {
            "dual_caliber": "platform_counters 为平台计数器（与展示集可能略有差异：计数器滞后、脏年份剔除）；逐篇累加因重复记录偏高，档案一律用计数器口径",
            "privacy": "论文级不展示机制（refuse_pubs）已废弃（2026-11-17），档案含库内全量论文",
            "dup_records": "论文库存在重复记录，展示集逐篇累加被引可能仍略偏高，档案一律用计数器口径",
            "position_limit": "中间位置的实质贡献与挂名不可区分；CRediT 未接入",
            "nsfc_coverage": "Match_ID 对齐覆盖有限（实测存在资深国内学者 0 命中），不作有无基金结论",
        },
    }
    client.close()
    return result


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="科研贡献证据档案数据采集")
    ap.add_argument("--person", required=True,
                    help="24 位 hex 学者 id（mongo 模式必须）；openapi 模式可传姓名")
    ap.add_argument("--mode", choices=["auto", "mongo", "openapi"], default="auto")
    ap.add_argument("--mongo-uri", help="内部库连接串，或环境变量 AMINER_MONGO_URI")
    ap.add_argument("--mongo-db", default="aminer")
    ap.add_argument("--token", help="开放平台 token，或环境变量 AMINER_API_KEY")
    ap.add_argument("--out", default="-", help="证据 JSON 输出路径，- 为 stdout")
    args = ap.parse_args()

    if args.mode == "auto":
        args.mode = "mongo" if (args.mongo_uri or os.environ.get("AMINER_MONGO_URI")) else "openapi"

    data = run_mongo(args) if args.mode == "mongo" else run_openapi(args)
    text = json.dumps(data, ensure_ascii=False, indent=1, default=str)

    if args.out == "-":
        print(text)
    else:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        # 人类可读摘要
        p = data.get("person") or {}
        if data["mode"] == "mongo":
            pp = data["papers"]
            comp = data["compliance"]
            print(f"[dossier] {p.get('name')} ({p.get('id')}) "
                  f"论文 {pp['display_count']} 篇 {pp['year_range']} | "
                  f"脏年份剔除 {comp['dirty_years_removed']} | 解码错误 {comp['decode_errors']}")
            print(f"[dossier] 推断学生 {data['inferred_students']['count']} 人 | "
                  f"合作者 {data['collaborators']['unique']} 人 | "
                  f"通讯标注 {data['corresponding_flagged_papers']} 篇 | "
                  f"分区标签 {data['partition_tags']['papers_tagged']} 篇")
            print(f"[dossier] 证据 JSON -> {args.out}")
        else:
            print(f"[dossier][openapi] {data['note']}")
            print(f"[dossier][openapi] JSON -> {args.out}")


if __name__ == "__main__":
    sys.exit(main())
