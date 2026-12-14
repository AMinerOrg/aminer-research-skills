"""Self-verification suite. Runs offline, asserts invariants, emits evidence report."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from core import (baseline_keys, classify_opportunity, compute_new, dedup_works,  # noqa: E402
                  is_proceedings_entry, role_labels, work_key)
import radar  # noqa: E402
from radar import _digest, _page_entry, resolve_lang  # noqa: E402

RESULTS = []


def check(name: str, cond: bool, detail: str = "") -> None:
    RESULTS.append({"test": name, "pass": bool(cond), "detail": detail})
    print(("PASS " if cond else "FAIL ") + name + (" | " + detail if detail else ""))


def main():
    # --- core identity / dedup ---
    w1 = {"doi": "https://doi.org/10.1/ABC", "title": "Alpha", "year": 2024}
    w2 = {"doi": "10.1/abc", "arxiv_id": "2401.001v2", "title": "Alpha", "year": 2024}
    merged = dedup_works([w1, w2])
    check("doi normalization dedup", len(merged) == 1, f"keys={merged[0].get('_keys')}")
    check("work_key stable", work_key(w1) == work_key({"doi": "10.1/abc"}))
    check("arxiv version stripped", work_key({"arxiv_id": "2401.001v3"}) == work_key({"arxiv_id": "2401.001"}))
    new = compute_new({work_key(w1)}, [w1, {"doi": "10.2/xyz", "title": "Beta"}])
    check("incremental only-new", len(new) == 1 and new[0]["title"] == "Beta")

    # --- cross-source alias join: DOI-only and arXiv-only records must merge ---
    r1 = {"doi": "10.1/abc", "title": "Same", "year": 2024, "source": "openalex"}
    r2 = {"doi": "10.1/abc", "arxiv_id": "2401.001v2", "title": "Same", "year": 2024, "source": "orcid"}
    r3 = {"arxiv_id": "2401.001v3", "title": "Same", "year": 2024, "source": "arxiv"}
    m3 = dedup_works([r1, r2, r3])
    check("alias union-find merges three sources into one", len(m3) == 1,
          f"n={len(m3)} keys={m3[0]['_keys'] if m3 else None}")
    check("merged record keeps both alias families", m3 and {"doi:10.1/abc", "arxiv_id:2401.001"}
          <= set(m3[0].get("_keys") or []))
    check("merged record records its sources", m3 and m3[0].get("_sources") == ["arxiv", "openalex", "orcid"])
    m_bridge = dedup_works([{"doi": "10.48550/arxiv.2401.001", "title": "X"},
                            {"arxiv_id": "2401.001", "title": "X"}])
    check("arxiv-form DOI bridges to arxiv id", len(m_bridge) == 1)
    m_distinct = dedup_works([{"doi": "10.1/a", "title": "Same", "year": 2024},
                              {"doi": "10.1/b", "title": "Same", "year": 2024}])
    check("different DOIs stay distinct", len(m_distinct) == 2)
    check("incremental matches on any alias", compute_new({"doi:10.1/abc"}, [r2, r3]) == [])

    # --- state semantics: first_seen must not be reported as published ---
    st = {"seen": {"doi:10.1/abc": {"first_seen": "2026-11-30T00:00:00+00:00",
                                    "published": "2019-05-01",
                                    "aliases": ["doi:10.1/abc", "arxiv_id:2401.001"]}}}
    check("baseline_keys unions stored aliases", "arxiv_id:2401.001" in baseline_keys(st))
    check("baseline_keys keeps legacy keys", "doi:10.1/abc" in baseline_keys(st))
    check("page entry back-compat with a bare hash string", _page_entry("abc123")["hash"] == "abc123")
    check("page entry dict carries algo", _page_entry({"hash": "h", "algo": "sha256:16"})["algo"] == "sha256:16")
    # an ORCID entry for a whole proceedings volume is not a personal paper
    check("proceedings entry filtered", is_proceedings_entry(
        "Proceedings of the 34th ACM International Conference on Multimedia"))
    check("proceedings filter keeps real papers", not is_proceedings_entry(
        "ComedyQA: Revealing Visual, Cultural, and Reasoning Challenges in Video Humor Understanding"))
    dg = _digest([
        {"title": "Recent", "publication_date": "2026-11-01", "year": 2026, "_sources": ["openalex"]},
        {"title": "Backfill", "publication_date": "2019-05-01", "year": 2019, "_sources": ["orcid"]},
    ], [])
    check("digest separates recent vs backfill", "近期发表" in dg and "历史回填" in dg)
    check("digest states first_seen != published", "first_seen" in dg and "published" in dg)
    check("digest reports both counts", "历史回填 1 篇" in dg or "回填 1 篇" in dg)

    # --- opportunity classifier ---
    check("opportunity classification", classify_opportunity("Postdoc position, deadline Jan 1")["is_opportunity"])
    check("opportunity negative", not classify_opportunity("We study graph learning.")["is_opportunity"])
    # plural forms used to fail because \b sat right after "opening"
    check("opportunity plural openings",
          classify_opportunity("We have graduate openings for Fall 2026")["is_opportunity"])
    # \b never fires between two CJK chars -> inline Chinese was missed
    check("opportunity CJK inline", classify_opportunity("实验室招生简章")["is_opportunity"])
    check("opportunity CJK postdoc",
          classify_opportunity("招收博士后两名")["priority"] == "high")
    check("opportunity CJK graduate admission",
          classify_opportunity("课题组招收博士研究生 2 名")["is_opportunity"])
    check("opportunity opening-remarks negative",
          not classify_opportunity("Opening remarks by the dean")["is_opportunity"])
    check("opportunity join-us lab page",
          classify_opportunity("Join us: we are recruiting MSc students")["is_opportunity"])
    check("opportunity open-source negative",
          not classify_opportunity("Open source tools for NLP research")["is_opportunity"])
    sig = classify_opportunity("课题组招收博士研究生 2 名")
    check("opportunity snippet context",
          bool(sig["snippets"]) and sig["snippets"][0]["keyword"] in sig["snippets"][0]["context"],
          str(sig["snippets"][:1]))
    check("opportunity empty text no snippet",
          classify_opportunity("")["snippets"] == [] and not classify_opportunity("")["is_opportunity"])

    # --- recruiting must be its own category, not mixed into "opportunities" ---
    rj = classify_opportunity("欢迎报考我的博士研究生和硕士研究生")
    check("admissions page is recruiting", rj["category"] == "recruiting", rj["category"])
    check("roles identify both degrees",
          {"phd", "masters"} <= set(rj["roles"]), str(rj["roles"]))
    eng_rec = classify_opportunity("We are hiring postdocs and PhD students. Join our group.")
    check("English lab page roles",
          eng_rec["category"] == "recruiting" and {"postdoc", "phd"} <= set(eng_rec["roles"]),
          str(eng_rec["roles"]))
    cfp = classify_opportunity("Call for papers: submission deadline 2026-03-01")
    check("call-for-papers is not recruiting",
          cfp["category"] == "call" and not cfp["recruiting"], cfp["category"])
    dl = classify_opportunity("Application deadline: Jan 15")
    check("bare deadline never claims recruiting",
          dl["category"] == "deadline_only" and not dl["recruiting"], dl["category"])
    check("non-opportunity category none",
          classify_opportunity("We study graph learning.")["category"] == "none")
    check("recruiting beats co-occurring deadline",
          classify_opportunity("招收博士后，申请截止 2026-03-01")["category"] == "recruiting")
    check("research assistant role",
          classify_opportunity("Openings for research assistants")["roles"] == ["ra"])
    # snippets now carry their category so the digest can route them
    check("snippet carries category",
          all(s["category"] in {"recruiting", "call", "deadline"} for s in rj["snippets"]))
    # confidence: confirmed / probable / weak
    check("confidence confirmed when roles found", rj["confidence"] == "confirmed", rj["confidence"])
    check("confidence probable when no role named",
          classify_opportunity("实验室招生简章")["confidence"] == "probable")
    check("confidence weak for nav-only join us",
          classify_opportunity("Home Research People Join Us Contact")["confidence"] == "weak",
          classify_opportunity("Home Research People Join Us Contact")["confidence"])
    # roles are read near the match, not from the whole page: a roster far below must not count
    # (use a role word that is NOT itself a recruiting keyword, or it would match on its own)
    pad = "研究方向包括语音识别与合成 " * 42
    long_text = "欢迎报考我的博士研究生。" + pad + "本系有十二位教授。"
    check("roles scoped to match window",
          classify_opportunity(long_text)["roles"] == ["phd"],
          str(classify_opportunity(long_text)["roles"]) + f" len={len(long_text)}")
    # regression: a CV line "2007-2008 postdoc at CMU" used to read as "recruiting postdocs"
    bio_cn = classify_opportunity("2007 02 2008 05 美国卡内基梅隆大学 博士后 研究方向 多媒体计算")
    check("CV postdoc tenure is not a vacancy", bio_cn["category"] == "none", bio_cn["category"])
    check("English CV postdoc is not a vacancy",
          classify_opportunity("He was a postdoc at CMU from 2007 to 2008")["category"] == "none")
    check("explicit postdoc opening still caught",
          classify_opportunity("Postdoc position available in my lab")["category"] == "recruiting")
    # regression (maintainer report): bare role nouns used to read as
    # "recruiting, confirmed" -- a lab roster, a CV line, a job-board link.
    check("student roster is not a vacancy",
          classify_opportunity("PhD Students: Alice, Bob")["category"] == "none")
    check("CV internship is not a vacancy",
          classify_opportunity("2015 年在微软亚洲研究院实习")["category"] == "none")
    check("CV visiting scholar is not a vacancy",
          classify_opportunity("was a visiting scholar at MIT")["category"] == "none")
    check("CV research assistant line is not a vacancy",
          classify_opportunity("Research Assistant, HKUST, 2014-2016")["category"] == "none")
    check("recruitment agency link is not a vacancy",
          classify_opportunity("Recruitment agency partner link")["category"] == "none")
    # "joining industry" / "毕业后加入公司" are career moves, not hiring actions:
    # a bare "join" in the action context must carry us/our/my or the CJK
    # narrowing, or every CV's last line rescues its own role nouns.
    check("CV line ending 'before joining industry' is not a vacancy",
          classify_opportunity("He was a research assistant at the lab from 2018 to 2021 before joining industry.")["category"] == "none")
    check("zh CV line ending '毕业后加入腾讯' is not a vacancy",
          classify_opportunity("2018 年至 2020 年在清华大学读博士研究生，毕业后加入腾讯")["category"] == "none")
    # more real-page regressions (14-scholar live batch, 2026-12-13):
    # plural "Postdoctoral Positions" was not a strong hit, so a page that
    # advertises them fell back to probable with no role.
    r_pl = classify_opportunity("Hiring: I am looking for highly-motivated students. I also have open Postdoctoral Positions in my group.")
    check("plural Postdoctoral Positions is a vacancy",
          r_pl["category"] == "recruiting" and r_pl["confidence"] == "confirmed" and "postdoc" in r_pl["roles"],
          r_pl["confidence"])
    # Some Chinese university pages: "Associate Dean (Recruits)" is the admissions dean's title.
    check("'Associate Dean (Recruits)' is a title, not a vacancy",
          classify_opportunity("Jane Doe, Professor, Associate Dean (Recruits) Email: dean@example.edu")["category"] == "none")
    # "750 students enrolled" is a course statistic, not a hiring action.
    check("'enrolled' statistics do not rescue a CV's internships",
          classify_opportunity("The course grew from 150 enrolled in 2015 to 750 students in 2017; along the way he squeezed in 3 internships at Google Brain.")["category"] == "none")
    # but a role noun with an action context nearby still counts
    r_int = classify_opportunity("We welcome applications for internships")
    check("role noun with action context survives the gate",
          r_int["category"] == "recruiting" and r_int["roles"] == ["intern"]
          and r_int["confidence"] == "probable", r_int["confidence"])

    rec_page = {"url": "http://lab/join", "text": rj["snippets"][0]["context"], "signal": rj,
                "_changed": True}
    cfp_page = {"url": "http://conf/cfp", "text": "Call for papers", "signal": cfp}
    dg_rec = _digest([], [cfp_page], recruiting_pages=[rec_page])
    check("digest has dedicated recruiting section",
          "课题组在招人" in dg_rec and dg_rec.index("课题组在招人") < dg_rec.index("其它机会信号"))
    check("recruiting section names the roles", "在招：博士研究生、硕士研究生" in dg_rec, "")
    check("recruiting page not mixed into other signals",
          dg_rec.index("http://lab/join") < dg_rec.index("其它机会信号"))
    check("call page not listed as recruiting",
          dg_rec.index("http://conf/cfp") > dg_rec.index("其它机会信号"))
    dg_auto = _digest([], [rec_page, cfp_page])  # no explicit recruiting_pages -> auto-detect
    check("auto-detects recruiting without explicit list",
          "在招：博士研究生" in dg_auto and "http://conf/cfp" not in dg_auto.split("课题组在招人")[1]
          .split("其它机会信号")[0])
    dg_unchanged = _digest([], [dict(rec_page, _changed=False)], recruiting_pages=[dict(rec_page, _changed=False)])
    check("unchanged recruiting page still listed",
          "状态未变（持续有效）" in dg_unchanged and "在招：" in dg_unchanged)
    dg_none = _digest([], [])
    check("empty recruiting section says not-detected",
          "本期未检出招人信号" in dg_none and "未检出 ≠ 不招" in dg_none)
    weak_page = {"url": "http://lab/home", "text": "Home Research People Join Us Contact",
                 "signal": classify_opportunity("Home Research People Join Us Contact")}
    dg_weak = _digest([], [], recruiting_pages=[weak_page, rec_page])
    rec_section = dg_weak.split("课题组在招人")[1].split("近期发表")[0]
    check("nav-only page demoted out of the main list",
          "在招：博士研究生" in rec_section and "http://lab/home" in rec_section
          and rec_section.index("在招：博士研究生") < rec_section.index("http://lab/home"),
          "")
    check("weak signals summarised as one line",
          "仅命中弱信号" in rec_section and "未计入在招" in rec_section)
    dg_prob = _digest([], [], recruiting_pages=[
        {"url": "http://lab/zhaosheng", "text": "实验室招生简章",
         "signal": classify_opportunity("实验室招生简章")}])
    check("probable page kept but flagged for human check",
          "未标明具体岗位" in dg_prob and "请点开链接确认在招什么" in dg_prob)

    # --- bilingual output: the digest and the role labels must not be zh-only ---
    dg_en = _digest([{"title": "P", "publication_date": "2026-11-01", "year": 2026}], [],
                    lang="en")
    check("en digest renders English headings",
          "Talent Radar Digest" in dg_en and "recruiting" in dg_en
          and "人才动态雷达简报" not in dg_en, dg_en.split("\n")[0])
    check("en digest keeps section order",
          dg_en.index("The group is recruiting") < dg_en.index("Recent publications")
          < dg_en.index("Other opportunity signals"))
    check("en role labels are translated",
          role_labels(classify_opportunity("课题组招收博士研究生")["roles"], "en") == ["PhD"],
          str(role_labels(classify_opportunity("课题组招收博士研究生")["roles"], "en")))
    check("role keys stay language-neutral in state",
          classify_opportunity("课题组招收博士后两名，另招硕士研究生 3 名")["roles"]
          == ["postdoc", "masters"])
    check("unknown lang falls back to zh",
          resolve_lang({"lang": "fr"}) == "zh" and resolve_lang({"lang": "en"}) == "en")

    # --- ORCID field shapes: null is normal, and it must not abort the run ---
    # Real ORCID records return "url": null for works with no external link. The old
    # `w.get("url", {})` returned that None and then raised AttributeError mid-run.
    w_null_url = {"title": {"title": {"value": "Null URL Work"}}, "url": None,
                  "publication-date": {"year": {"value": "2026"}}}
    rec_null = radar._orcid_work(w_null_url, "0000-0000-0000-0000")
    check("ORCID work with url:null does not raise",
          rec_null is not None and rec_null["url"] == "",
          str(rec_null))
    w_with_url = dict(w_null_url, url={"value": "https://doi.org/10.1/x"})
    check("ORCID work with url object keeps the value",
          radar._orcid_work(w_with_url, "x")["url"] == "https://doi.org/10.1/x")
    check("ORCID proceedings entry is filtered before it reaches the work list",
          radar._orcid_work({"title": {"title": {"value":
                             "Proceedings of the 34th ACM International Conference on Multimedia"}}},
                            "x") is None)

    # --- a failed source must be reported as a coverage gap, not a clean zero ---
    warn = [{"source": "page", "target": "https://example.edu/x", "error": "RuntimeError: 404"}]
    dg_warn = _digest([], [], warnings=warn)
    check("zh digest surfaces a failed source under monitoring health",
          "未能完整返回" in dg_warn and "https://example.edu/x" in dg_warn,
          dg_warn.strip().split("\n")[-1][:60])
    dg_warn_en = _digest([], [], lang="en", warnings=warn)
    check("en digest surfaces a failed source too",
          "did not return completely" in dg_warn_en and "https://example.edu/x" in dg_warn_en)
    check("no warning line when every source succeeded",
          "未能完整返回" not in _digest([], [])
          and "did not return completely" not in _digest([], [], lang="en"))
    check("a truncated source is reported the same way a failed one is",
          "paged to the cap" in _digest([], [], warnings=[
              {"source": "openalex", "target": "A1", "error": "paged to the cap of 2000 works"}]))

    # --- OpenAlex cursor paging: 200 is the API max, not "all of them" ---
    pages = [{"results": [{"id": "W1"}], "meta": {"next_cursor": "c2"}},
             {"results": [{"id": "W2"}], "meta": {"next_cursor": None}}]
    seen_cursors = []
    got, hit_cap = radar._oa_paginate(
        lambda cur: (seen_cursors.append(cur), pages[len(seen_cursors) - 1])[1])
    check("paging follows next_cursor and stops when it empties",
          len(got) == 2 and hit_cap is False and seen_cursors == ["*", "c2"])
    endless = {"results": [{"id": "W"}], "meta": {"next_cursor": "always"}}
    got_cap, hit_cap2 = radar._oa_paginate(lambda cur: endless, max_pages=3)
    check("paging stops at the page cap and admits it was truncated",
          len(got_cap) == 3 and hit_cap2 is True)
    trunc_note = []
    _orig_get = radar.http_get
    radar.http_get = lambda *a, **k: json.dumps(endless)
    try:
        radar.fetch_openalex("A1", max_pages=2, truncated=trunc_note)
    finally:
        radar.http_get = _orig_get
    check("fetch_openalex reports the cap to its caller",
          trunc_note == ["paged to the cap of 400 works"], str(trunc_note))

    # --- digest signature: no dead parameters ---
    import inspect
    check("_digest takes no unused cfg argument",
          "cfg" not in inspect.signature(_digest).parameters)
    check("zh section 4 is called 首次收录, a term the rules actually define",
          "## 四、首次收录（含历史回填）" in _digest([], [])
          and "中优先级" not in _digest([], []))
    # offline smoke of the live fetch path: monkeypatch the HTTP layer so the
    # classifier is exercised without touching the network
    real_get = radar.http_get
    try:
        radar.http_get = lambda *a, **k: "<html><body>课题组招收博士研究生 2 名</body></html>"
        page = radar.fetch_opportunities("http://example.invalid/join")
        check("fetch path classifies a page offline",
              page["signal"]["category"] == "recruiting" and page["signal"]["roles"] == ["phd"],
              str(page["signal"].get("roles")))
        check("fetch path keeps a hash and a text excerpt",
              len(page["hash"]) == 16 and page["text_len"] > 0)
    finally:
        radar.http_get = real_get

    # --- CLI smoke ---
    with tempfile.TemporaryDirectory() as td:
        fx = {"works": [{"doi": "10.1/n", "title": "New paper", "year": 2025}],
              "opportunities": []}
        f = Path(td) / "fx.json"
        f.write_text(json.dumps(fx), encoding="utf-8", newline="\n")
        cfgp = Path(td) / "radar.json"
        cfgp.write_text(json.dumps({"persons": []}), encoding="utf-8", newline="\n")
        p = subprocess.run([sys.executable, str(HERE / "radar.py"), "--config", str(cfgp),
                            "--state", str(Path(td) / "state.json"), "--out", str(Path(td) / "out"),
                            "--offline-fixture", str(f)], capture_output=True, text=True)
        check("radar CLI offline", p.returncode == 0 and "new_works" in p.stdout, p.stderr[-300:])

        # CLI: a recruiting page lands in its own section and its own result field
        opp_text = "课题组招收博士研究生 2 名"
        fx2 = {"works": [{"doi": "10.1/n2", "title": "Another paper", "year": 2025}],
               "opportunities": [{"url": "http://lab/join", "hash": "h-join", "text": opp_text,
                                  "text_len": len(opp_text),
                                  "signal": classify_opportunity(opp_text)}]}
        f2 = Path(td) / "fx2.json"
        f2.write_text(json.dumps(fx2, ensure_ascii=False), encoding="utf-8", newline="\n")
        p3 = subprocess.run([sys.executable, str(HERE / "radar.py"), "--config", str(cfgp),
                             "--state", str(Path(td) / "state2.json"), "--out", str(Path(td) / "out2"),
                             "--offline-fixture", str(f2)], capture_output=True, text=True)
        check("radar CLI reports recruiting count",
              p3.returncode == 0 and "recruiting_opportunities" in p3.stdout, p3.stderr[-300:])
        dg_file = (Path(td) / "out2" / "radar_digest.md").read_text(encoding="utf-8")
        check("radar CLI digest lists recruiting first",
              "课题组在招人" in dg_file and "在招：博士研究生" in dg_file)
        res2 = json.loads((Path(td) / "out2" / "radar_result.json").read_text(encoding="utf-8"))
        check("radar result splits recruiting vs other",
              len(res2["opportunities_recruiting"]) == 1 and res2["opportunities_other"] == []
              and res2["counts"]["recruiting_opportunities"] == 1)
        st2 = json.loads((Path(td) / "state2.json").read_text(encoding="utf-8"))
        check("state records recruiting flag and roles",
              st2["pages"]["http://lab/join"]["recruiting"] is True
              and st2["pages"]["http://lab/join"]["roles"] == ["phd"]
              and st2["runs"][-1]["recruiting_opportunities"] == 1)
        # second run: hash unchanged -> recruiting still surfaced (state, not event)
        p4 = subprocess.run([sys.executable, str(HERE / "radar.py"), "--config", str(cfgp),
                             "--state", str(Path(td) / "state2.json"), "--out", str(Path(td) / "out2b"),
                             "--offline-fixture", str(f2)], capture_output=True, text=True)
        dg_b = (Path(td) / "out2b" / "radar_digest.md").read_text(encoding="utf-8")
        check("recruiting persists across unchanged rerun",
              p4.returncode == 0 and "在招：博士研究生" in dg_b and "状态未变" in dg_b)

        # works_file entry: a pre-fetched list from any source (e.g. an AMiner-backed
        # search skill) feeds the same dedup/state pipeline with no network access
        wf = Path(td) / "works.json"
        wf.write_text(json.dumps([{"doi": "10.1/fromfile", "title": "From a file",
                                   "publication_date": "2026-10-01", "year": 2026}]), encoding="utf-8", newline="\n")
        cf = Path(td) / "cfg_file.json"
        cf.write_text(json.dumps({"persons": [{"name": "X", "works_file": str(wf)}], "lang": "en"}),
                      encoding="utf-8", newline="\n")
        p5 = subprocess.run([sys.executable, str(HERE / "radar.py"), "--config", str(cf),
                             "--state", str(Path(td) / "state3.json"), "--out", str(Path(td) / "out3")],
                            capture_output=True, text=True)
        dg3 = (Path(td) / "out3" / "radar_digest.md").read_text(encoding="utf-8")
        check("works_file feeds the pipeline without network",
              p5.returncode == 0 and "From a file" in dg3 and "Talent Radar Digest" in dg3,
              p5.stderr[-200:])
    passed = sum(1 for r in RESULTS if r["pass"])
    report = {
        "generated": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "summary": {"total": len(RESULTS), "passed": passed, "failed": len(RESULTS) - passed},
        "results": RESULTS,
        "claim_boundary": (
            "Verified offline, no network and no API key: cross-source alias dedup "
            "(DOI / arXiv / source ids, transitive union-find), incremental matching on any alias, "
            "state semantics (first_seen separated from published), page-hash provenance, "
            "ORCID whole-proceedings entry filtering, "
            "opportunity classification (recruiting / call / deadline-only split, role extraction, "
            "three-level confidence, CV-postdoc regression, persistence across unchanged reruns), "
            "and the digest section order. "
            "NOT verified here: live API responses (OpenAlex / ORCID / arXiv are exercised by "
            "running the CLI against a real scholar), and semantic judgement of who is recruiting. "
            "Opportunity detection is keyword rules, not classification: it cannot tell a lab "
            "opening from a university-wide hiring portal, and 'not detected' does not mean "
            "'not recruiting'."
        ),
    }
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv \
        else HERE.parent / "assets" / "selfcheck_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": this file is versioned as an evidence snapshot. Letting the writer
    # emit CRLF on Windows made every run look like a 700-line rewrite.
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
