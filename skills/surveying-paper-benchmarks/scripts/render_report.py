#!/usr/bin/env python3
"""Render the survey's offline HTML and paper CSV; no search or model calls."""

import argparse
import csv
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def web_url(value):
    parsed = urlsplit(value or "")
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def validate(report, metadata):
    """Check joins and required presentation fields, not research authenticity."""
    for key in ("scope", "summary", "papers", "observations", "merged", "detailed", "issues"):
        if key not in report:
            raise ValueError(f"summary.json missing {key}; rerun survey.py summarize")
    for key in ("title", "generated_at", "notice", "category_note", "categories", "resources", "mention_collection", "insights", "limitations"):
        if key not in metadata:
            raise ValueError(f"report-metadata.json missing {key}; see reference/reporting.md")
    for key in ("title", "generated_at", "notice", "category_note"):
        if not isinstance(metadata[key], str) or not metadata[key].strip():
            raise ValueError(f"metadata.{key} must be nonempty text")
    for key in ("categories", "resources"):
        if not isinstance(metadata[key], dict):
            raise ValueError(f"metadata.{key} must be an object")
    for key in ("insights", "limitations"):
        if not isinstance(metadata[key], list):
            raise ValueError(f"metadata.{key} must be an array")
    if not metadata["insights"]:
        raise ValueError("insights is empty; summarize all overall findings, or add a sourced limitation for insufficient evidence")
    collection = metadata["mention_collection"]
    if collection.get("status") not in ("complete", "partial", "not_collected", "unknown") or not collection.get("note"):
        raise ValueError("mention_collection needs status and note; missing collection is not zero mentions")

    papers = {p["id"]: p for p in report["papers"]}
    if len(papers) != len(report["papers"]):
        raise ValueError("duplicate paper IDs in summary.json")
    canonical = {p["canonical_id"] for p in papers.values()}
    if not canonical <= papers.keys():
        raise ValueError("canonical paper IDs must resolve to papers in summary.json")
    families = {o["family"] for o in report["observations"]}
    names = families | {o["name"] for o in report["observations"]}
    for o in report["observations"]:
        if o["paper_id"] not in papers or o["canonical_id"] != papers[o["paper_id"]]["canonical_id"]:
            raise ValueError("observation refers to an unknown or mismatched paper")
    for view, key in (("merged", "family"), ("detailed", "name")):
        groups = {}
        for o in report["observations"]:
            if o["counted"]:
                groups.setdefault(o[key], set()).add(o["canonical_id"])
        if groups != {row["name"]: set(row["papers"]) for row in report[view]} or any(row["paper_count"] != len(set(row["papers"])) for row in report[view]):
            raise ValueError(f"{view} disagrees with counted observations; regenerate a consistent summary")
    for label, members in metadata["categories"].items():
        if not label or label == "其他/待分类" or not isinstance(members, list) or not set(members) <= families:
            raise ValueError(f"category {label!r} must list exact family names from observations")
    warnings = []
    tagged = {f for members in metadata["categories"].values() for f in members}
    if families - tagged:
        warnings.append(f"{len(families - tagged)} 个家族未分类，保留在其他/待分类。")
    for name, resource in metadata["resources"].items():
        if name not in names:
            raise ValueError(f"resource key {name!r} does not match a family or variant")
        if resource.get("status") not in ("verified", "unavailable", "not_checked") or not resource.get("note") or not isinstance(resource.get("links"), list):
            raise ValueError(f"resource {name!r} needs status, note and links")
        if resource["status"] == "verified" and not resource["links"]:
            raise ValueError(f"verified resource {name!r} needs at least one link")
        for link in resource["links"]:
            if link.get("kind") not in ("paper", "github", "huggingface", "homepage") or link.get("provenance") not in ("author", "official", "community"):
                raise ValueError(f"resource {name!r}: specify link kind and provenance")
            if any(not link.get(k) for k in ("label", "applies_to", "checked_at")) or not web_url(link.get("url")) or not web_url(link.get("source_url")):
                raise ValueError(f"resource {name!r}: label, version applicability, check date, HTTP(S) URL and verification source are required")
    for row in report["merged"][:10]:
        if row["name"] not in metadata["resources"]:
            raise ValueError(f"top family {row['name']!r} needs a resource entry; record not_checked/unavailable with its gap instead of inventing links")
    sections = set()
    years = {str(p["year"]) for p in papers.values()}
    for insight in metadata["insights"]:
        if any(not isinstance(insight.get(k), str) or not insight[k].strip() for k in ("section", "title", "text")):
            raise ValueError("each insight needs section, title and text")
        if insight["section"] in sections:
            raise ValueError("each narrative section must have one concise insight card")
        sections.add(insight["section"])
        if insight.get("kind") not in ("observation", "interpretation", "gap") or str(insight.get("period")) not in years | {"all"}:
            raise ValueError("insight kind or period is invalid; use all or an actual survey year")
        if not isinstance(insight.get("paper_ids"), list) or not set(insight["paper_ids"]) <= papers.keys():
            raise ValueError("insight paper_ids must resolve to the current paper list")
        if not isinstance(insight.get("source_urls"), list) or any(not web_url(u) for u in insight["source_urls"]):
            raise ValueError("insight source_urls must be HTTP(S) URLs actually checked")
        if not insight["paper_ids"] and not insight["source_urls"] and not insight.get("basis"):
            raise ValueError("each insight needs sources or an explicit statistical basis / evidence gap")
    missing_urls = sum(not web_url(p.get("source_url")) for p in papers.values())
    if missing_urls:
        warnings.append(f"{missing_urls} 条论文记录缺少公开来源链接；不猜测地址。")
    if collection["status"] != "complete":
        warnings.append("仅提及记录未完整收集，空表不表示没有提及。")
    return warnings


def render(args):
    report, metadata = load(args.summary), load(args.metadata)
    warnings = validate(report, metadata)
    template = args.template.read_text(encoding="utf-8")
    if template.count("__SURVEY_DATA__") != 1:
        raise ValueError("template must contain exactly one __SURVEY_DATA__ placeholder")
    output = args.out.resolve()
    csv_path = output.with_name("papers.csv")
    if output == csv_path or {output, csv_path} & {args.summary.resolve(), args.metadata.resolve(), args.template.resolve()}:
        raise ValueError("HTML and papers.csv outputs must be separate from all inputs")
    data = json.dumps({"report": report, "metadata": metadata, "warnings": warnings}, ensure_ascii=False, separators=(",", ":"))
    # Data remains inert even when a quote/title contains </script> or HTML.
    for char, escaped in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        data = data.replace(char, escaped)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__SURVEY_DATA__", data), encoding="utf-8")
    fields = ["id", "canonical_id", "title", "conference", "year", "track", "source_url", "relevance", "identity", "preparation", "extraction"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        for paper in report["papers"]:
            values = [str(paper.get(key) or "") for key in fields]
            writer.writerow(["'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v for v in values])
    print(json.dumps({"html": str(output), "papers_csv": str(csv_path), "warnings": warnings}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, required=True, help="current survey.py summarize output")
    parser.add_argument("--metadata", type=Path, required=True, help="report-metadata.json under reference/reporting.md")
    parser.add_argument("--out", type=Path, required=True, help="HTML output; papers.csv is written beside it")
    parser.add_argument("--template", type=Path, default=Path(__file__).resolve().parents[1] / "templates" / "report.html", help="optional run-local copy for small data-dependent layout adjustments")
    render(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Report not rendered: {exc}", file=sys.stderr)
        sys.exit(2)
