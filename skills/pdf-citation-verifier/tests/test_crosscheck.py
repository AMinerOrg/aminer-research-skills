"""Offline unit tests for crosscheck.py.

No network access: every index query is stubbed. The point is to pin the
verdict policy, because that is what decides whether a genuine reference keeps
a `FAKE` label.
"""

from __future__ import annotations

import copy

import pytest

import crosscheck
from crosscheck import Candidate, SourceError


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _cand(title: str, authors: list[str], **kw) -> Candidate:
    return Candidate(source=kw.pop("source", "crossref"), title=title,
                     authors=authors, doi=kw.pop("doi", "10.1000/x"), **kw)


def _fake_source(*candidates: Candidate):
    def query(text: str, rows: int = 3):
        return list(candidates)

    return query


def _rec(**kw) -> dict:
    base = {
        "id": 1,
        "status": "FAKE",
        "title": "Attention Is All You Need",
        "first_author": "Vaswani",
        "year": 2017,
        "raw": "Vaswani, A. et al. Attention is all you need. NeurIPS, 2017.",
        "confidence": 0.2,
    }
    base.update(kw)
    return base


def _payload(records: list[dict]) -> dict:
    return {
        "job_id": "job-test",
        "summary": {
            "total": len(records),
            "counts_by_status": {"FAKE": len(records)},
            "has_hallucination": True,
            "hallucination_ratio": 1.0,
        },
        "details": {"records": records},
    }


# --------------------------------------------------------------------------
# title similarity
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "left,right,expected_hit",
    [
        ("Attention Is All You Need", "Attention is all you need", True),
        ("Deep learning", "Deep Learning", True),
        # Word order scrambled: a different paper, must not count as a hit.
        ("Attention Is All You Need", "Is Attention All You Need?", False),
        # Subtitle dropped from the PDF side: same paper.
        (
            "BERT: Pre-training of Deep Bidirectional Transformers",
            "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
            True,
        ),
        # Main/subtitle swapped by the index: same paper.
        (
            "BERT: Pre-training of Deep Bidirectional Transformers",
            "Pre-training of Deep Bidirectional Transformers: BERT",
            True,
        ),
        (
            "Generative agents: Interactive simulacra of human behavior",
            "Generative Agents: Interactive Simulacra of Human Behavior",
            True,
        ),
        (
            "Quantum Blockchain Holographic Consensus for Decentralized Metaverse Governance",
            "Blockchain Consensus Mechanisms, AI, and Context-Sensitive Design",
            False,
        ),
        ("ResNet strikes back: An improved training procedure",
         "Deep Residual Learning for Image Recognition", False),
    ],
)
def test_title_similarity_hits_and_misses(left: str, right: str, expected_hit: bool) -> None:
    score = crosscheck.title_similarity(left, right)
    assert (score >= crosscheck.TITLE_MATCH) is expected_hit, score


def test_word_order_guard_beats_token_jaccard() -> None:
    """Scrambled word order must score below the hit threshold despite shared tokens."""
    assert crosscheck.title_similarity(
        "Attention Is All You Need", "Is Attention All You Need?"
    ) < crosscheck.TITLE_MATCH


def test_title_similarity_is_symmetric() -> None:
    a, b = "Attention Is All You Need", "Attention is all you need for NLP"
    assert crosscheck.title_similarity(a, b) == crosscheck.title_similarity(b, a)


def test_empty_titles_score_zero() -> None:
    assert crosscheck.title_similarity("", "Deep learning") == 0.0
    assert crosscheck.title_similarity("   ", "Deep learning") == 0.0


# --------------------------------------------------------------------------
# identifier extraction
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw,doi",
    [
        ("Deep learning. Nature 521. doi:10.1038/nature14539", "10.1038/nature14539"),
        ("Nature 521, 436-444. DOI 10.1038/nature14539.", "10.1038/nature14539"),
        ("no identifier here", None),
    ],
)
def test_extract_doi(raw: str, doi: str | None) -> None:
    assert crosscheck.extract_doi(raw) == doi


def test_find_urls_deduplicates_and_trims() -> None:
    urls = crosscheck.find_urls("see https://github.com/a/b, and https://github.com/a/b")
    assert urls == ["https://github.com/a/b"]


# --------------------------------------------------------------------------
# skip rules
# --------------------------------------------------------------------------
def test_record_with_url_is_left_to_the_website_pass() -> None:
    block = crosscheck.crosscheck_record(
        _rec(raw="Implementation: https://github.com/foo/bar", title="foo"), ["crossref"]
    )
    assert block["skipped"] == "has_url"
    assert block["checked"] is False


def test_coverage_boundary_downgrades_instead_of_accusing() -> None:
    """A Zenodo dataset is not in Crossref by design; that is not evidence of fabrication."""
    block = crosscheck.crosscheck_record(
        _rec(raw="Zenodo dataset, 10.5281/zenodo.123456", title="Some dataset", first_author=""), []
    )
    assert block["outcome"] == "coverage_boundary"
    assert block["refined_status"] == "NEEDS_REVIEW"


def test_coverage_boundary_recognises_domain_in_raw() -> None:
    block = crosscheck.crosscheck_record(
        _rec(raw="Source code: github.com/foo/bar release 1.2", title="foo"), []
    )
    assert block["outcome"] == "coverage_boundary"


def test_record_without_title_is_skipped() -> None:
    block = crosscheck.crosscheck_record(
        _rec(title="", first_author="", raw="??? 2020"), ["crossref"]
    )
    assert block["skipped"] == "no_identifier"


# --------------------------------------------------------------------------
# verdict policy
# --------------------------------------------------------------------------
def test_title_and_author_match_downgrades_to_needs_review(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention is all you need", ["vaswani"], year=2017)),
    )
    block = crosscheck.crosscheck_record(_rec(), ["crossref"])
    assert block["outcome"] == "downgraded"
    assert block["refined_status"] == "NEEDS_REVIEW"
    assert block["author_overlap"] == 1.0


def test_doi_is_queried_directly_before_title_search(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {"doi": 0, "title": 0}

    def direct(doi: str):
        called["doi"] += 1
        return [_cand("Deep learning", ["lecun"], doi=doi)]

    def title_search(text: str, rows: int = 3):
        called["title"] += 1
        return []

    monkeypatch.setattr(crosscheck, "query_crossref_doi", direct)
    monkeypatch.setitem(crosscheck.SOURCES, "crossref", title_search)
    block = crosscheck.crosscheck_record(
        _rec(title="Deep learning", first_author="LeCun",
             raw="LeCun, Y. Deep learning. Nature. doi:10.1038/nature14539"), ["crossref"]
    )
    assert called["doi"] == 1
    assert called["title"] == 0
    assert block["outcome"] == "downgraded"


def test_author_swap_keeps_the_fake_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real title, different authors == author swap; never downgrade that."""
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention Is All You Need", ["zhang", "li"])),
    )
    block = crosscheck.crosscheck_record(_rec(), ["crossref"])
    assert block["outcome"] == "author_swap"
    assert block["refined_status"] == "FAKE"
    assert block["author_overlap"] == 0.0


def test_unrelated_candidates_keep_the_fake_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Blockchain Consensus Mechanisms", ["doe"])),
    )
    block = crosscheck.crosscheck_record(_rec(), ["crossref"])
    assert block["outcome"] == "no_match"
    assert block["refined_status"] == "FAKE"


def test_total_source_failure_never_becomes_a_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(text: str, rows: int = 3):
        raise SourceError("HTTP 503")

    monkeypatch.setitem(crosscheck.SOURCES, "crossref", boom)
    block = crosscheck.crosscheck_record(_rec(), ["crossref"])
    assert block["skipped"] == "sources_failed"
    assert block["checked"] is False
    assert "refined_status" not in block


def test_verdict_is_never_escalated(monkeypatch: pytest.MonkeyPatch) -> None:
    """A NEEDS_REVIEW record must not be touched, even with a perfect match."""
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention Is All You Need", ["vaswani"])),
    )
    payload = _payload([_rec(status="NEEDS_REVIEW")])
    out = crosscheck.refine(payload, ["crossref"])
    assert out["refined_records"][0]["status"] == "NEEDS_REVIEW"
    assert "cross_index" not in out["refined_records"][0]


# --------------------------------------------------------------------------
# payload handling
# --------------------------------------------------------------------------
def test_refine_preserves_the_original_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention is all you need", ["vaswani"])),
    )
    payload = _payload([_rec()])
    before = copy.deepcopy(payload)
    crosscheck.refine(payload, ["crossref"])
    assert payload == before


def test_refine_recomputes_the_hallucination_ratio(monkeypatch: pytest.MonkeyPatch) -> None:
    def router(text: str, rows: int = 3):
        if "deep learning" in text.lower():
            return [_cand("Deep learning", ["lecun"], doi="10.1038/nature14539")]
        return [_cand("Attention is all you need", ["vaswani"])]

    monkeypatch.setitem(crosscheck.SOURCES, "crossref", router)
    records = [_rec(id=1), _rec(id=2, title="Deep learning", first_author="LeCun",
                                raw="LeCun, Y. Deep learning. Nature 2015.")]
    out = crosscheck.refine(_payload(records), ["crossref"])
    assert out["refined_summary"]["original"]["hallucination_ratio"] == 1.0
    assert out["refined_summary"]["hallucination_ratio"] == 0.0
    assert out["refined_summary"]["downgraded"] == 2


def test_refine_never_overwrites_the_filtered_arrays(monkeypatch: pytest.MonkeyPatch) -> None:
    """The audited copy lives in `refined_records`; the input arrays stay intact."""
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention is all you need", ["vaswani"])),
    )
    payload = _payload([_rec(id=9)])
    payload["filtered_records"] = [_rec()]
    payload["filtered_summary"] = {"total": 1, "hallucination_ratio": 1.0}
    out = crosscheck.refine(payload, ["crossref"])
    assert out["refined_summary"]["audited_array"] == "filtered_records"
    assert out["refined_records"][0]["status"] == "NEEDS_REVIEW"
    assert out["refined_summary"]["hallucination_ratio"] == 0.0
    # before side of the comparison
    assert out["filtered_records"][0]["status"] == "FAKE"
    assert out["filtered_summary"]["hallucination_ratio"] == 1.0
    assert out["details"]["records"][0]["status"] == "FAKE"


def test_refine_never_overwrites_details_records(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention is all you need", ["vaswani"])),
    )
    out = crosscheck.refine(_payload([_rec()]), ["crossref"])
    assert out["refined_summary"]["audited_array"] == "details.records"
    assert out["refined_records"][0]["status"] == "NEEDS_REVIEW"
    assert out["details"]["records"][0]["status"] == "FAKE"
    assert out["refined_records"][0]["cross_index"]["original_status"] == "FAKE"


def test_reason_follows_the_language_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        crosscheck.SOURCES, "crossref",
        _fake_source(_cand("Attention is all you need", ["vaswani"])),
    )
    zh = crosscheck.refine(_payload([_rec()]), ["crossref"], 0, "zh")
    en = crosscheck.refine(_payload([_rec()]), ["crossref"], 0, "en")
    zh_reason = zh["refined_records"][0]["cross_index"]["reason"]
    en_reason = en["refined_records"][0]["cross_index"]["reason"]
    assert "AMiner" in zh_reason and "收录" in zh_reason
    assert en_reason.isascii() and "indexed by" in en_reason


def test_record_list_labels_the_source_array() -> None:
    records, key = crosscheck.record_list({"details": {"records": [_rec()]}})
    assert key == "details.records" and len(records) == 1


def test_record_list_prefers_filtered_records() -> None:
    payload = {"details": {"records": [_rec(id=1)]}, "filtered_records": [_rec(id=2)]}
    records, key = crosscheck.record_list(payload)
    assert key == "filtered_records"
    assert records[0]["id"] == 2


def test_record_list_handles_empty_payload() -> None:
    records, key = crosscheck.record_list({"job_id": "x"})
    assert records == []
    assert key == ""


def test_recount_only_counts_fake_and_likely_fake() -> None:
    summary = crosscheck.recount([
        {"status": "FAKE"}, {"status": "LIKELY_FAKE"}, {"status": "NEEDS_REVIEW"},
        {"status": "LIKELY_REAL"}, {"status": "REAL"},
    ])
    assert summary["total"] == 5
    assert summary["hallucination_ratio"] == 0.4
    assert summary["has_hallucination"] is True
