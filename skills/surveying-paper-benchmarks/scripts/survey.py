#!/usr/bin/env python3
"""Bounded material preparation and two-view benchmark reporting; no LLM calls."""

import argparse
from collections import Counter, defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.request import Request, urlopen


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def issue(stage, reason, next_action):
    return {"stage": stage, "reason": reason, "next_action": next_action}


def resolve(base, value):
    return (base / value).resolve() if value else None


def valid_pdf(path):
    if not path or not path.is_file():
        return False
    try:
        with path.open("rb") as stream:
            return stream.read(5) == b"%PDF-"
    except OSError:
        return False


def download(url, path):
    if not url.startswith(("https://", "http://")):
        raise ValueError("only HTTP(S) PDF URLs are supported")
    partial = path.with_suffix(".part")
    started = time.monotonic()
    try:
        request = Request(url, headers={"User-Agent": "PaperBenchmarkSurvey/2.0"})
        with urlopen(request, timeout=20) as response, partial.open("wb") as stream:
            size = 0
            while chunk := response.read(65536):
                size += len(chunk)
                if size > 64 * 1024 * 1024 or time.monotonic() - started > 30:
                    raise ValueError("download exceeded 64 MiB or 30-second read budget")
                stream.write(chunk)
        if not valid_pdf(partial):
            raise ValueError("response is not a PDF (possibly a landing/login page)")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def extract_pdf(pdf, target, deadline):
    """Keep third-party parsers outside the supervisor process, with hard timeouts."""
    failures = []
    if importlib.util.find_spec("fitz"):
        command = [sys.executable, str(Path(__file__).resolve()), "_parse", "--pdf", str(pdf), "--text", str(target)]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True, timeout=max(0.1, min(30, deadline - time.monotonic())))
            return failures
        except (subprocess.SubprocessError, OSError) as exc:
            detail = exc.stderr if isinstance(exc, subprocess.CalledProcessError) else None
            failures.append(f"PyMuPDF: {(detail or str(exc)).strip().splitlines()[-1][:240]}")
    else:
        failures.append("PyMuPDF not installed")
    if shutil.which("pdftotext") and time.monotonic() < deadline:
        try:
            result = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True, timeout=min(30, deadline - time.monotonic()))
            pages = result.stdout.decode("utf-8", errors="replace").split("\f")
            target.write_text("\n".join(f"--- PDF page {i} ---\n{p}" for i, p in enumerate(pages, 1)), encoding="utf-8")
            return failures
        except (subprocess.SubprocessError, OSError) as exc:
            detail = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc, subprocess.CalledProcessError) else None
            failures.append(f"pdftotext: {(detail or str(exc)).strip().splitlines()[-1][:240]}")
    else:
        failures.append("pdftotext not installed")
    raise ValueError("; ".join(failures))


def excerpt(text):
    parts = []
    pattern = re.compile(r"experiment|evaluat|benchmark|dataset|data set|result|table|实验|数据集", re.I)
    pages = re.split(r"(?=--- PDF page \d+ ---)", text)
    for page in pages:
        lines = page.splitlines()
        selected = set()
        for i, line in enumerate(lines):
            if pattern.search(line):
                selected.update(range(max(0, i - 4), min(len(lines), i + 5)))
        if selected:
            parts.append((lines[0] if lines else "") + "\n" + "\n".join(lines[i] for i in sorted(selected)))
    return "--- TITLE / INTRO (navigation only) ---\n" + text[:1200] + "\n\n" + "\n[...]\n".join(parts)


def canonicalize(papers):
    parents = {p["id"]: p["id"] for p in papers}

    def root(key):
        while parents[key] != key:
            key = parents[key]
        return key

    seen = {}
    for p in papers:
        keys = [("pdf", p["pdf_hash"])] if p.get("pdf_hash") else []
        if p["identity"] == "verified" and p.get("work_id"):
            keys.append(("work", p["work_id"]))
        for key in keys:
            if key in seen:
                parents[root(p["id"])] = root(seen[key])
            seen[key] = p["id"]
    groups = defaultdict(list)
    for p in papers:
        groups[root(p["id"])].append(p)
    for group in groups.values():
        representative = min(group, key=lambda p: (p["identity"] != "verified", p["id"]))
        for p in group:
            p["canonical_id"] = representative["id"]


def check_screening(scope, papers):
    """Reconcile the live candidate ledger, without making semantic decisions."""
    state = {"status": "untracked", "candidate_records": None, "decisions": {}, "pending_ids": [], "discrepancies": []}
    path = scope.get("discovery_file")
    if not path:
        state["discrepancies"].append("scope.discovery_file missing; an empty extraction queue does not establish completed screening")
        return [], state
    try:
        data = load(path)
        candidates = data.get("candidates") if isinstance(data, dict) else data
        if not isinstance(candidates, list):
            raise ValueError("discovery file must be an array or an object with a candidates array")
    except (OSError, ValueError) as exc:
        state["discrepancies"].append(f"cannot read discovery file {path}: {exc}")
        return [], state
    by_id = {}
    for candidate in candidates:
        if not isinstance(candidate, dict) or not isinstance(candidate.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9_-]+", candidate["id"]):
            state["discrepancies"].append("candidate missing a valid stable id")
            continue
        pid = candidate["id"]
        if pid in by_id:
            state["discrepancies"].append(f"duplicate candidate id {pid}; reconcile records instead of dropping one")
        by_id[pid] = candidate
        if candidate.get("decision") not in ("included", "excluded", "pending", "duplicate"):
            state["discrepancies"].append(f"{pid}: invalid or missing screening decision")
        elif candidate["decision"] != "pending":
            if not candidate.get("reason") or not (candidate.get("source_url") or candidate.get("source")):
                state["discrepancies"].append(f"{pid}: screening decision needs a reason and supporting source")
        if candidate.get("decision") == "included" and pid not in papers:
            state["discrepancies"].append(f"{pid}: included candidate missing from manifest")
    for pid, candidate in by_id.items():
        if candidate.get("decision") == "duplicate":
            target = candidate.get("duplicate_of")
            if not isinstance(target, str) or target == pid or by_id.get(target, {}).get("decision") != "included" or target not in papers:
                state["discrepancies"].append(f"{pid}: duplicate_of must resolve directly to an included manifest paper")
            elif pid in papers and papers[pid]["canonical_id"] != papers[target]["canonical_id"]:
                state["discrepancies"].append(f"{pid}: claimed duplicate disagrees with prepared paper identity")
    for pid in papers:
        if by_id.get(pid, {}).get("decision") not in ("included", "duplicate"):
            state["discrepancies"].append(f"{pid}: manifest paper has no matching included/duplicate candidate decision")
    pending = [c for c in by_id.values() if c.get("decision") == "pending"]
    state.update(candidate_records=len(candidates), decisions=dict(Counter(str(c.get("decision", "unknown")) for c in by_id.values())), pending_ids=[c["id"] for c in pending])
    state["status"] = "incomplete" if pending or state["discrepancies"] else "settled"
    return pending, state


def prepare(args):
    manifest_path = args.manifest.resolve()
    manifest = load(manifest_path)
    scope = dict(manifest["scope"])
    if scope.get("discovery_file"):
        scope["discovery_file"] = str(resolve(manifest_path.parent, scope["discovery_file"]))
    for key in ("topic", "date_range", "venue_policy", "venues"):
        if key not in scope:
            raise ValueError(f"scope.{key} is required; record unknown values explicitly")
    for venue in scope["venues"]:
        for key in ("conference", "year", "track", "sources", "queries", "status", "gaps"):
            if key not in venue:
                raise ValueError(f"venue slice missing {key}")
    ids = set()
    for p in manifest["papers"]:
        for key in ("id", "title", "conference", "year", "track", "identity"):
            if key not in p:
                raise ValueError(f"paper missing {key}")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", p["id"]) or p["id"] in ids:
            raise ValueError(f"invalid or duplicate paper id: {p['id']}")
        if p["identity"] not in ("verified", "unverified", "mismatch"):
            raise ValueError(f"invalid identity: {p['id']}")
        if p.get("relevance", "unclear") not in ("core", "related", "unclear"):
            raise ValueError(f"invalid relevance: {p['id']}; use core, related or unclear")
        ids.add(p["id"])
    out = args.out.resolve()
    if manifest_path == out / "prepared.json":
        raise ValueError("output would overwrite the input manifest; choose a separate --out directory")
    for directory in ("pdfs", "texts", "excerpts", "batches"):
        (out / directory).mkdir(parents=True, exist_ok=True)
    recovery_path = out / "recovery.json"
    recovery = load(recovery_path) if recovery_path.is_file() else {}
    papers = []
    for source in manifest["papers"]:
        p = dict(source)
        p.update(status="blocked", text_path=None, excerpt_path=None, pdf_hash=None)
        p["issues"] = list(source.get("issues", []))
        budget = recovery.setdefault(p["id"], {"seconds": 0, "urls": [], "parse_failures": {}})
        deadline = time.monotonic() + max(0, 120 - budget["seconds"])
        pdf = resolve(manifest_path.parent, source.get("pdf_path"))
        if not valid_pdf(pdf):
            if pdf:
                p["issues"].append(issue("download", f"local PDF missing or invalid: {pdf}", "provide a valid PDF or text_path"))
            target = out / "pdfs" / f"{p['id']}.pdf"
            urls = source.get("pdf_urls", [])[:2]
            pdf = target if valid_pdf(target) and budget.get("download_url") in urls else None
            if pdf is None and args.allow_network:
                for url in urls:
                    if url in [entry["url"] for entry in budget["urls"]]:
                        continue
                    if len(budget["urls"]) >= 2 or time.monotonic() >= deadline:
                        break
                    attempt = {"url": url, "status": "started", "error": "interrupted or unfinished download"}
                    budget["urls"].append(attempt)
                    save(recovery_path, recovery)
                    started = time.monotonic()
                    try:
                        download(url, target)
                        pdf = target
                        budget["download_url"] = url
                        attempt.update(status="success", error="")
                        break
                    except (OSError, ValueError) as exc:
                        attempt.update(status="failed", error=str(exc)[:240])
                    finally:
                        budget["seconds"] += time.monotonic() - started
                        save(recovery_path, recovery)
            if pdf is not None:
                p["download_url"] = budget["download_url"]
            for attempt in budget["urls"]:
                if attempt["status"] != "success":
                    p["issues"].append(issue("download", f"{attempt['url']}: {attempt['error']}; not retried", "supply a new public source or local text; the cumulative budget is not reset"))
        text_path = None
        if valid_pdf(pdf):
            p["pdf_path"] = str(pdf)
            p["pdf_hash"] = hashlib.sha256(pdf.read_bytes()).hexdigest()
            text_path = out / "texts" / f"{p['pdf_hash']}.txt"
            try:
                if not text_path.is_file():
                    if p["pdf_hash"] in budget["parse_failures"]:
                        raise ValueError(budget["parse_failures"][p["pdf_hash"]] + "; unchanged failed PDF not reparsed")
                    if time.monotonic() >= deadline:
                        raise ValueError("cumulative 120-second preparation budget exhausted")
                    temporary = text_path.with_suffix(".part")
                    budget["parse_failures"][p["pdf_hash"]] = "interrupted or unfinished parse"
                    save(recovery_path, recovery)
                    started = time.monotonic()
                    try:
                        failures = extract_pdf(pdf, temporary, deadline)
                        if len(re.sub(r"--- PDF page \d+ ---|\s", "", temporary.read_text(encoding="utf-8"))) < 80:
                            raise ValueError("too little extracted text; scanned or unreadable PDF")
                        temporary.replace(text_path)
                        budget["parse_failures"].pop(p["pdf_hash"], None)
                    except (OSError, ValueError) as exc:
                        budget["parse_failures"][p["pdf_hash"]] = str(exc)[:500]
                        raise
                    finally:
                        temporary.unlink(missing_ok=True)
                        budget["seconds"] += time.monotonic() - started
                        save(recovery_path, recovery)
                    if failures:
                        p["issues"].append(issue("parse", "; ".join(failures) + "; resolved using pdftotext", "none; inspect layout if evidence is unclear"))
                if len(re.sub(r"--- PDF page \d+ ---|\s", "", text_path.read_text(encoding="utf-8"))) < 80:
                    raise ValueError("too little extracted text; scanned or unreadable PDF")
            except (OSError, ValueError) as exc:
                p["issues"].append(issue("parse", str(exc), "inspect a relevant PDF page, use official HTML or provide text_path"))
                text_path = None
        fallback_used = False
        if text_path is None:
            fallback = resolve(manifest_path.parent, source.get("text_path"))
            if fallback and fallback.is_file():
                text_path = fallback
                fallback_used = True
                p["issues"].append(issue("parse", "using supplied text fallback; completeness and pagination need checking", "verify evidence against its recorded source"))
        if text_path:
            try:
                text = text_path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                text = ""
                p["issues"].append(issue("parse", str(exc), "provide a readable text file"))
            if len(text.strip()) >= 80:
                p["text_path"] = str(text_path)
                excerpt_path = out / "excerpts" / f"{p['id']}.txt"
                excerpt_path.write_text(excerpt(text), encoding="utf-8")
                p["excerpt_path"] = str(excerpt_path)
                p["status"] = "partial" if fallback_used else "ready"
                p["text_hash"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if p["status"] == "blocked":
            p["issues"].append(issue("prepare", "no usable text; no further automatic attempts", "supply a readable PDF/HTML/text; network requires --allow-network"))
        if p["identity"] != "verified":
            p["issues"].append(issue("identity", f"identity is {p['identity']}", "check the title/authors/publication page before confirming"))
        fingerprint = {key: p.get(key) for key in ("title", "conference", "year", "track", "identity", "work_id", "source_url", "pdf_hash", "text_hash")}
        fingerprint["scope"] = {key: scope.get(key) for key in ("topic", "date_range", "venue_policy", "topic_boundary", "counting_policy")}
        p["input_fingerprint"] = hashlib.sha256(json.dumps(fingerprint, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        papers.append(p)
    canonicalize(papers)
    save(out / "prepared.json", {"scope": scope, "papers": papers})
    result_issues = []
    results = read_results(args.results or out.parent / "results", {p["id"]: p for p in papers}, result_issues)
    eligible = {}
    for p in sorted(papers, key=lambda p: (p["identity"] != "verified", p["id"])):
        if p["status"] != "blocked" and p["identity"] != "mismatch":
            eligible.setdefault(p["canonical_id"], p)
    # A conflicting alias must not suppress reading the selected, verified input.
    # Partial/blocked extraction results settle an unchanged input without a retry loop.
    settled = {cid for cid, p in eligible.items() if p["id"] in results}
    for old in (out / "batches").glob("batch-*.json"):
        old.unlink()
    scope_path = out / "scope.json"
    save(scope_path, {key: scope[key] for key in ("topic", "topic_analysis", "topic_boundary", "date_range", "venue_policy", "counting_policy") if key in scope})
    tasks = sorted((p for cid, p in eligible.items() if cid not in settled), key=lambda p: ({"core": 0, "unclear": 1, "related": 2}.get(p.get("relevance"), 1), -int(p["year"]) if str(p["year"]).isdigit() else 0, p["id"]))
    for i in range(0, len(tasks), args.batch_size):
        save(out / "batches" / f"batch-{i // args.batch_size + 1:03d}.json", [dict(p, scope_path=str(scope_path)) for p in tasks[i:i + args.batch_size]])
    save(out / "queue.json", {"pending": [p["id"] for p in tasks], "settled_groups": sorted(settled), "issues": result_issues})
    pending, screening = check_screening(scope, {p["id"]: p for p in papers})
    screening_dir = out / "screening-batches"
    screening_dir.mkdir(exist_ok=True)
    for old in screening_dir.glob("batch-*.json"):
        old.unlink()
    for i in range(0, len(pending), 20):
        save(screening_dir / f"batch-{i // 20 + 1:03d}.json", {"scope_path": str(scope_path), "candidates": pending[i:i + 20]})
    save(out / "screening-queue.json", screening)
    print(json.dumps({"prepared": str(out / "prepared.json"), "queue": str(out / "queue.json"), "screening_queue": str(out / "screening-queue.json"), "screening_status": screening["status"], "screening_pending": len(pending) if screening["candidate_records"] is not None else None, "states": dict(Counter(p["status"] for p in papers)), "unique_groups": len({p["canonical_id"] for p in papers}), "assigned_papers": len(tasks), "settled_groups": len(settled)}, ensure_ascii=False))


def read_results(directory, papers, issues):
    results, conflicts = {}, set()
    for path in sorted(directory.glob("*.json")):
        try:
            data = load(path)
        except (OSError, ValueError) as exc:
            issues.append(issue("result", f"{path.name}: {exc}", "repair this JSON file; other valid files are retained"))
            continue
        rows = data if isinstance(data, list) else [data]
        for index, row in enumerate(rows, 1):
            try:
                if not isinstance(row, dict):
                    raise ValueError("each paper result must be an object")
                pid = row["paper_id"]
                if pid not in papers:
                    raise ValueError(f"unknown paper_id {pid}")
                if papers[pid].get("input_fingerprint") and row.get("input_fingerprint") != papers[pid]["input_fingerprint"]:
                    issues.append(issue("result", f"{path.name}: missing or stale input_fingerprint for {pid}; excluded", "re-read the changed input and replace only this paper's result; do not just copy the new fingerprint"))
                    continue
                if row["status"] not in ("complete", "partial", "blocked") or not isinstance(row["benchmarks"], list):
                    raise ValueError(f"invalid status/benchmarks for {pid}")
                if not isinstance(row.get("issues", []), list) or any(not isinstance(entry, dict) or any(not isinstance(entry.get(k), str) for k in ("stage", "reason", "next_action")) for entry in row.get("issues", [])):
                    raise ValueError(f"invalid issues for {pid}")
                for b in row["benchmarks"]:
                    if not isinstance(b, dict) or not isinstance(b.get("name"), str) or not b["name"].strip() or b.get("usage") not in ("experiment", "mention") or type(b.get("uncertain")) is not bool:
                        raise ValueError(f"invalid benchmark for {pid}: name, usage and boolean uncertain required")
                    evidence = b.get("evidence", {})
                    if not isinstance(evidence, dict) or any(not isinstance(evidence.get(k, ""), str) for k in ("quote", "source", "location")) or not isinstance(b.get("family", ""), str):
                        raise ValueError(f"evidence fields and family must be strings for {pid}")
                if pid in results:
                    conflicts.add(pid)
                results[pid] = row
            except (ValueError, KeyError, TypeError) as exc:
                issues.append(issue("result", f"{path.name}, record {index}: {exc}", "repair this record; other valid papers are retained"))
    for pid in conflicts:
        results.pop(pid, None)
        issues.append(issue("result", f"duplicate result submissions for {pid}; all excluded", "leave one valid result per paper_id and rerun"))
    return results


def check_coverage(scope, papers, results):
    """Flag recorded gaps; this cannot establish search recall or truthful logging."""
    gaps = []
    if not scope.get("topic_boundary"):
        gaps.append(issue("coverage", "topic boundary not recorded", "define core versus related before expanding candidates"))
    methods = {entry.get("method") for entry in scope.get("discovery", []) if entry.get("status") == "complete" and entry.get("sources")}
    if len(methods & {"topic", "proceedings", "citation"}) < 2:
        gaps.append(issue("coverage", "fewer than two completed discovery methods with sources", "cross-check topic discovery against proceedings or citation discovery; record unavailable routes honestly"))
    if not scope.get("venues"):
        gaps.append(issue("coverage", "no conference-year-track slices recorded", "list the intended conference scope, including unsearched slices"))
    for venue in scope.get("venues", []):
        if venue.get("status") != "covered" or not venue.get("sources"):
            label = f"{venue['conference']} {venue['year']} {venue['track']}"
            gaps.append(issue("coverage", f"{label}: {venue.get('status')}; " + "; ".join(venue.get("gaps", [])), "prioritize recent/core-relevant gaps within remaining search budget, otherwise disclose them"))
    review = scope.get("coverage_review", {})
    if review.get("status") != "complete" or not review.get("sources"):
        gaps.append(issue("coverage", "final bounded coverage cross-check not completed with sources", "run one alternative discovery pass for recent/core candidates or report why it is blocked"))
    complete_groups = {papers[pid]["canonical_id"] for pid, row in results.items() if row["status"] == "complete" and papers[pid]["identity"] == "verified" and papers[pid]["status"] != "blocked"}
    for p in papers.values():
        if p.get("relevance") == "core" and p["canonical_id"] not in complete_groups:
            gaps.append(dict(issue("coverage", f"core candidate {p['id']} still unverified, partial or unprocessed", "resolve this candidate before adding peripheral papers, or give a specific limitation"), paper_id=p["id"]))
    return gaps


def summarize(args):
    prepared = load(args.prepared)
    papers = {p["id"]: p for p in prepared["papers"]}
    issues = [dict(entry, paper_id=p["id"]) for p in papers.values() for entry in p.get("issues", [])]
    results = read_results(args.results, papers, issues)
    coverage_gaps = check_coverage(prepared["scope"], papers, results)
    _, screening = check_screening(prepared["scope"], papers)
    if screening["pending_ids"]:
        coverage_gaps.append(issue("screening", f"{len(screening['pending_ids'])} discovered candidates still pending semantic screening", "process the screening queue; a batch or discovery-pass limit is not a reason to skip available candidates"))
    coverage_gaps.extend(issue("screening", reason, "reconcile the discovery ledger and manifest, then prepare remaining work") for reason in screening["discrepancies"])
    complete_groups = {papers[pid]["canonical_id"] for pid, row in results.items() if row["status"] == "complete" and papers[pid]["identity"] == "verified" and papers[pid]["status"] != "blocked"}
    unfinished = [pid for pid, p in papers.items() if p["canonical_id"] not in complete_groups]
    processing_status = "complete" if screening["status"] == "settled" and not unfinished else "partial"
    issues.extend(coverage_gaps)
    names = {k.casefold(): v for k, v in load(args.names).items()} if args.names else {}
    detailed, merged, mentions, variants = (defaultdict(set) for _ in range(4))
    observations, analyzed, experiment_papers = [], set(), set()
    group_results = {papers[pid]["canonical_id"] for pid, row in results.items() if row["status"] != "blocked" and papers[pid]["identity"] == "verified" and papers[pid]["status"] != "blocked"}
    for pid, p in papers.items():
        if pid not in results:
            if p["canonical_id"] not in group_results and p["status"] != "blocked" and p["identity"] != "mismatch":
                issues.append(issue("extraction", f"no result for {pid}", "resume the missing paper; this is not evidence of no benchmark"))
            continue
        row = results[pid]
        issues.extend(dict(entry, paper_id=pid) for entry in row.get("issues", []))
        usable = p["identity"] == "verified" and p["status"] != "blocked" and row["status"] != "blocked"
        if usable:
            analyzed.add(p["canonical_id"])
        for b in row["benchmarks"]:
            normalized = names.get(b["name"].strip().casefold(), {})
            name = normalized.get("name", b["name"].strip())
            family = normalized.get("family") or b.get("family") or name
            evidence = b.get("evidence", {})
            reasons = []
            if not usable:
                reasons.append("identity unverified/mismatched or paper blocked")
            if b["uncertain"]:
                reasons.append("uncertain")
            if not evidence.get("quote", "").strip() or not evidence.get("source", "").strip():
                reasons.append("missing short evidence or source")
            confirmed = not reasons
            observations.append(dict(b, paper_id=pid, canonical_id=p["canonical_id"], name=name, family=family, confirmed=confirmed, counted=confirmed and b["usage"] == "experiment", exclusion_reasons=reasons))
            if confirmed and b["usage"] == "experiment":
                detailed[name].add(p["canonical_id"])
                merged[family].add(p["canonical_id"])
                variants[family].add(name)
                experiment_papers.add(p["canonical_id"])
            elif confirmed:
                mentions[name].add(p["canonical_id"])

    # If a paper both introduces and uses a dataset, it is not "mention only".
    mentions = {name: ids - detailed.get(name, set()) for name, ids in mentions.items() if ids - detailed.get(name, set())}

    def ranking(groups, families=False):
        return [dict(name=name, paper_count=len(ids), papers=sorted(ids), **({"variants": sorted(variants[name])} if families else {})) for name, ids in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))]

    summary = {
        "candidate_records": len(papers),
        "discovered_candidates": screening["candidate_records"],
        "screening_status": screening["status"],
        "screening_pending": len(screening["pending_ids"]) if screening["candidate_records"] is not None else None,
        "processing_status": processing_status,
        "unique_groups": len({p["canonical_id"] for p in papers.values()}),
        "analyzed_unique_papers": len(analyzed),
        "papers_with_confirmed_experiments": len(experiment_papers),
        "result_states": dict(Counter(row["status"] for row in results.values())),
        "unconfirmed_observations": sum(not b["confirmed"] for b in observations),
        "coverage_gaps": len(coverage_gaps),
        "issues": len(issues),
    }
    coverage = [dict(id=p["id"], canonical_id=p["canonical_id"], title=p["title"], conference=p["conference"], year=p["year"], track=p["track"], identity=p["identity"], source_url=p.get("source_url"), authors=p.get("authors", []), relevance=p.get("relevance", "unclear"), preparation=p["status"], extraction=results[p["id"]]["status"] if p["id"] in results else ("shared_result" if p["canonical_id"] in group_results else "missing")) for p in papers.values()]
    report = dict(scope=prepared["scope"], summary=summary, merged=ranking(merged, True), detailed=ranking(detailed), mentions=ranking(mentions), observations=observations, issues=issues, papers=coverage)
    out = args.out.resolve()
    if args.prepared.resolve() == out / "summary.json" or args.results.resolve() == out:
        raise ValueError("choose a report directory separate from prepared/results inputs")
    save(out / "summary.json", report)
    save(out / "coverage-check.json", {"processing_status": processing_status, "screening": screening, "unfinished_paper_ids": unfinished, "gaps": coverage_gaps, "limitation": "Processing completion covers the recorded candidate pool, not search recall or semantic correctness."})
    discovered = screening["candidate_records"] if screening["candidate_records"] is not None else "未知（候选池未接入）"
    pending_count = summary["screening_pending"] if summary["screening_pending"] is not None else "未知"
    lines = ["# Benchmark 调研报告" + ("（阶段性，处理未完成）" if processing_status != "complete" else ""), "", f"已发现候选 {discovered}；待语义筛选 {pending_count}；候选对账状态 {screening['status']}；纳入材料清单 {len(papers)}；去重组 {summary['unique_groups']}（不是全部已核验论文）；已核验且有提取结果的独立论文 {len(analyzed)}；至少一个已确认实验 benchmark 的论文 {len(experiment_papers)}。", "", f"未确认条目 {summary['unconfirmed_observations']}；问题/降级记录 {len(issues)}。处理状态 {processing_status} 只描述已记录候选，不承诺找全；完整数据见 summary.json。", ""]
    analysis = prepared["scope"].get("topic_analysis", {})
    if analysis:
        lines.extend(["## 主题与纳入边界", "", analysis.get("summary", ""), "", f"主题分析状态：{analysis.get('status', 'unknown')}。", ""])
        lines.extend(f"- {source}" for source in analysis.get("sources", []))
        lines.extend(f"- 主题分析限制：{gap}" for gap in analysis.get("gaps", []))
        lines.append("")
    for title, key, limit in (("总体视图（family，TOP 20）", "merged", 20), ("具体 benchmark 视图", "detailed", None), ("仅提及记录（不计实验频次）", "mentions", None)):
        lines.extend([f"## {title}", "", "| 名称 | 论文数 | 论文 ID |", "|---|---:|---|"])
        for item in report[key][:limit]:
            lines.append(f"| {item['name'].replace('|', '/')} | {item['paper_count']} | {', '.join(item['papers'])} |")
        lines.append("")
    lines.extend(["## 会议范围与实际覆盖", "", "```json", json.dumps(prepared["scope"], ensure_ascii=False, indent=2), "```", "", "## 逐篇状态", "", "| ID | 规范 ID | 身份 | 材料 | 提取 |", "|---|---|---|---|---|"])
    lines.extend(f"| {p['id']} | {p['canonical_id']} | {p['identity']} | {p['preparation']} | {p['extraction']} |" for p in coverage)
    lines.extend(["", "## 未确认条目", ""])
    lines.extend(f"- {b['paper_id']} / {b['name']}: {', '.join(b['exclusion_reasons'])}" for b in observations if not b["confirmed"])
    lines.extend(["", "## 问题与恢复入口", ""])
    lines.extend(f"- [{entry['stage']}] {entry.get('paper_id', '')} {entry['reason']} → {entry['next_action']}" for entry in issues)
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(dict(summary, report=str(out / "report.md")), ensure_ascii=False))
    if args.final and processing_status != "complete":
        raise ValueError("final check failed: screening or extraction remains unfinished; checkpoint report saved. Continue the queues, or report an actual blocker/user limit as partial, not a completed survey")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="prepare full text, untruncated navigation excerpts and scoped semantic tasks")
    prep.add_argument("--manifest", type=Path, required=True)
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--results", type=Path, help="existing result shards; default: <out>/../results; unchanged valid inputs are not reassigned")
    prep.add_argument("--allow-network", action="store_true", help="try at most two explicitly supplied PDF URLs per paper")
    prep.add_argument("--batch-size", type=int, choices=range(1, 4), default=3)
    report = commands.add_parser("summarize", help="validate result shards and produce family/detail views")
    report.add_argument("--prepared", type=Path, required=True)
    report.add_argument("--results", type=Path, required=True)
    report.add_argument("--names", type=Path)
    report.add_argument("--out", type=Path, required=True)
    report.add_argument("--final", action="store_true", help="require reconciled screening and completed extraction; save partial outputs but exit nonzero when unfinished")
    worker = commands.add_parser("_parse", help="internal, time-limited PyMuPDF worker")
    worker.add_argument("--pdf", type=Path, required=True)
    worker.add_argument("--text", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "_parse":
        import fitz
        with fitz.open(args.pdf) as document:
            text = "\n".join(f"--- PDF page {i} ---\n{page.get_text()}" for i, page in enumerate(document, 1))
        args.text.write_text(text, encoding="utf-8")
    elif args.command == "prepare":
        prepare(args)
    else:
        summarize(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {exc}. Check the input contract in reference/schema.md.", file=sys.stderr)
        sys.exit(2)
