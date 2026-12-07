"""Pin the report contract: the per-record table must agree with the headline ratio.

The regression this guards is subtle but user-visible: when crosscheck audited a
filtered payload, `details.records` keeps the pre-audit `FAKE` statuses while
`refined_summary` carries the relaxed numbers. Rendering from `details.records`
then shows a 50% headline above a table where every row still says "Fake".
"""

from __future__ import annotations

import render_report


def _record(idx: int, status: str, title: str) -> dict:
    return {"id": idx, "status": status, "title": title, "first_author": "Doe", "year": 2020}


def _payload(original_status: str, refined_status: str) -> dict:
    return {
        "job_id": "job-test",
        "summary": {
            "total": 2,
            "overall": {
                "counts_by_status": {original_status: 2},
                "hallucination_ratio": 1.0,
            },
        },
        "details": {"records": [_record(1, original_status, "Alpha"), _record(2, original_status, "Beta")]},
        "refined_records": [_record(1, refined_status, "Alpha"), _record(2, refined_status, "Beta")],
        "refined_summary": {
            "total": 2,
            "counts_by_status": {refined_status: 2},
            "hallucination_ratio": 0.0,
            "original": {"hallucination_ratio": 1.0, "counts_by_status": {original_status: 2}, "total": 2},
            "downgraded": 2,
        },
    }


def test_per_record_rows_follow_refined_records() -> None:
    html = render_report.build_html(_payload("FAKE", "NEEDS_REVIEW"), "en")
    assert "50.0%" not in html and ">0.0%<" in html
    assert html.count('class="badge"') == 2
    assert ">Fake<" not in html
    assert ">Unsure<" in html


def test_details_records_still_render_when_no_audit_ran() -> None:
    payload = {
        "job_id": "job-plain",
        "summary": {
            "total": 1,
            "overall": {"counts_by_status": {"FAKE": 1}, "hallucination_ratio": 1.0},
        },
        "details": {"records": [_record(1, "FAKE", "Alpha")]},
    }
    html = render_report.build_html(payload, "en")
    assert ">Fake<" in html
