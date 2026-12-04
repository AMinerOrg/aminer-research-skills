"""Offline tests: grounding checks, quality assessment, BibTeX export, and an end-to-end run on generated files.

Run: python -m pytest skills/paper-reference-extraction/tests -q
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

import extract_references as ex  # noqa: E402
import finalize_references as fr  # noqa: E402

RAW1 = ("Lin Ai, Ziwei Gong, Harshsaiprasad Deshpande, Alexander Johnson, Emmy Phung, Ahmad Emami, and Julia "
        "Hirschberg. 2025. NovAScore: A New Automated Metric for Evaluating Document Level Novelty. In Proceedings "
        "of the 31st International Conference on Computational Linguistics. Association for Computational "
        "Linguistics, 3479–3494. https://aclanthology.org/2025.coling-main.234/")
RAW2 = ("Chris Lu, Cong Lu, Robert Tjarko Lange, Jakob Foerster, Jeff Clune, and David Ha. 2024. The AI Scientist: "
        "Towards Fully Automated Open-Ended Scientific Discovery. arXiv:2408.06292 [cs.AI] https://arxiv.org/abs/2408.06292")
RAW3 = "Vaswani A, Shazeer N, et al. Attention is all you need[C]. NeurIPS, 2017: 5998-6008."

PAPER_TXT = """Retrieval Notes

Abstract

We study how retrieval systems use evidence.

1 Introduction

Retrieval-augmented generation is widely used in question answering systems today [1].
Smith et al. [2] propose a reranker that improves recall on long documents considerably [1, 2].

References

[1] Alice Brown. Retrieval augmented generation for question answering. Journal of Retrieval, 2021. doi:10.1000/jr.2021.1
[2] John Smith, Wei Chen. Reranking long documents with sparse signals. Proceedings of IR Conference, 2022.
[3] Kim Lee. A benchmark for citation recommendation in science. Scientometrics Letters, 2020.
"""


def raw_doc(*raws: str, uncited=()) -> dict:
    refs = [{"id": i, "label": f"[{i}]", "raw": r, "doi": "", "arxiv": "", "url": "", "year": None,
             "cite_count": 0 if i in uncited else 2, "cited_in": []} for i, r in enumerate(raws, 1)]
    return {"source": {"file": "x.pdf", "type": "pdf", "pages": 1, "title": "T", "lang": "en"},
            "citation_style": "numeric",
            "stats": {"references": len(refs), "citing_sentences": 3, "uncited_ref_ids": list(uncited),
                      "dangling_markers": []},
            "warnings": [], "references": refs}


def test_grounded_fields_are_kept():
    base = raw_doc(RAW1)["references"][0]
    out, dropped = fr.apply_grounded(base, {
        "title": "NovAScore: A New Automated Metric for Evaluating Document Level Novelty",
        "authors": ["Lin Ai", "Ziwei Gong", "Julia Hirschberg"], "year": 2025,
        "venue": "Proceedings of the 31st International Conference on Computational Linguistics",
        "pages": "3479–3494", "url": "https://aclanthology.org/2025.coling-main.234/", "kind": "conference"})
    assert dropped == []
    assert out["authors"] == ["Lin Ai", "Ziwei Gong", "Julia Hirschberg"]
    assert out["year"] == 2025 and out["kind"] == "conference" and out["pages"] == "3479–3494"


def test_hallucinated_fields_are_dropped():
    base = raw_doc(RAW2)["references"][0]
    out, dropped = fr.apply_grounded(base, {
        "title": "The AI Scientist: Towards Fully Automated Open-Ended Scientific Discovery",
        "authors": ["Chris Lu", "Sakana Researcher", "David Ha"],   # the 2nd author is not in the raw text
        "year": 2023,                                               # the raw text says 2024
        "doi": "10.48550/arXiv.2408.06292",                         # no DOI in the raw text
        "venue": "Nature",                                          # not in the raw text
        "arxiv": "2408.06292", "kind": "preprint"})
    assert out["authors"] == ["Chris Lu", "David Ha"]
    assert out.get("year") != 2023 and not out.get("doi") and not out.get("venue")
    assert out["arxiv"] == "2408.06292"
    assert {"year", "doi", "venue"} <= set(dropped) and any(d.startswith("authors") for d in dropped)


def test_title_not_in_raw_is_dropped_and_falls_back():
    doc = fr.finalize(raw_doc(RAW3), {1: {"id": 1, "title": "Completely Different Paper Title Here"}})
    ref = doc["references"][0]
    assert ref["title_source"] == "fallback"
    assert "fields_dropped:title" in ref["issues"] and "title_fallback" in ref["issues"]
    assert ref["quality"] != "complete"


def test_quality_duplicates_and_uncited():
    doc = fr.finalize(
        raw_doc(RAW1, RAW1, RAW2, uncited=(3,)),
        {1: {"id": 1, "title": "NovAScore: A New Automated Metric for Evaluating Document Level Novelty",
             "authors": ["Lin Ai"], "year": 2025, "venue": "Association for Computational Linguistics"},
         2: {"id": 2, "title": "NovAScore: A New Automated Metric for Evaluating Document Level Novelty",
             "authors": ["Lin Ai"], "year": 2025, "venue": "Association for Computational Linguistics"}})
    refs = {r["id"]: r for r in doc["references"]}
    assert refs[1]["quality"] == "complete"
    assert "duplicate_of:1" in refs[2]["issues"]
    assert "uncited" in refs[3]["issues"] and doc["stats"]["duplicates"] == [2]
    assert doc["stats"]["quality"]["complete"] == 2


def test_gbt_kind_inference_and_bibtex():
    doc = fr.finalize(raw_doc(RAW3), {1: {"id": 1, "title": "Attention is all you need",
                                          "authors": ["Vaswani A", "Shazeer N"], "year": 2017, "venue": "NeurIPS"}})
    ref = doc["references"][0]
    assert ref["kind"] == "conference"
    bib = fr.to_bibtex(doc["references"])
    assert bib.startswith("@inproceedings{vaswani2017attention,")
    assert "booktitle = {NeurIPS}" in bib and "author = {Vaswani A and Shazeer N and others}" in bib


def test_bibtex_keys_are_unique_and_escaped():
    refs = [{"id": 1, "authors": ["A B"], "year": 2020, "title": "Cats & Dogs_100%", "kind": "journal", "venue": "J",
             "quality": "complete"},
            {"id": 2, "authors": ["A B"], "year": 2020, "title": "Cats & Dogs_100%", "kind": "other",
             "quality": "complete"}]
    bib = fr.to_bibtex(refs)
    assert "cats" in bib and bib.count("@") == 2
    assert r"Cats \& Dogs\_100\%" in bib
    keys = [line[line.index("{") + 1:-1] for line in bib.splitlines() if line.startswith("@")]
    assert len(set(keys)) == 2


def test_fallback_title_styles():
    acl = "Hiba Arnaout, Noy Sternlicht, and Iryna Gurevych. 2025. In-depth Research Impact Summarization through Citation Analysis. ArXiv abs/2505.14838 (2025). https://x.org/a"
    assert fr.fallback_title(acl) == "In-depth Research Impact Summarization through Citation Analysis"
    ieee = 'A. Vaswani, N. Shazeer, "Attention is all you need," in NeurIPS, 2017.'
    assert fr.fallback_title(ieee) == "Attention is all you need"
    gbt = "张三, 李四. 大语言模型在学术写作中的应用研究[J]. 计算机学报, 2023, 46(3): 1-15."
    assert fr.fallback_title(gbt) == "大语言模型在学术写作中的应用研究"


def test_repair_wrapped_links():
    d = {"raw": "A. B. 2025. T. https://api.semanticscholar.org/CorpusID: 278782245", "url": "https://api.semanticscholar.org/CorpusID:", "doi": ""}
    assert ex.repair_links(d) == []
    assert d["url"] == "https://api.semanticscholar.org/CorpusID:278782245"
    d = {"raw": "A. B. 2025. T. doi:10.1000/abc-", "url": "", "doi": "10.1000/abc"}
    assert ex.repair_links(d) == ["link_may_be_truncated"]


def run(*args) -> subprocess.CompletedProcess:
    r = subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def test_end_to_end_txt(tmp_path):
    paper = tmp_path / "paper.txt"
    paper.write_text(PAPER_TXT, encoding="utf-8")
    raw = tmp_path / "raw.json"
    run(SKILL / "scripts" / "extract_references.py", paper, "-o", raw)
    data = fr.load_json(raw)
    assert data["stats"]["references"] == 3 and data["stats"]["uncited_ref_ids"] == [3]
    assert data["references"][0]["doi"] == "10.1000/jr.2021.1" and data["references"][0]["cite_count"] == 2

    enriched = tmp_path / "enriched.json"
    fr.dump_json([{"id": 1, "title": "Retrieval augmented generation for question answering", "authors": ["Alice Brown"],
                   "year": 2021, "venue": "Journal of Retrieval", "kind": "journal"}], enriched)
    out = tmp_path / "out"
    run(SKILL / "scripts" / "finalize_references.py", raw, "--enriched", enriched, "--outdir", out)
    final = fr.load_json(out / "references.json")
    assert final["references"][0]["quality"] == "complete" and final["stats"]["quality"]["complete"] == 1
    assert "@article{brown2021retrieval," in (out / "references.bib").read_text(encoding="utf-8")
    assert (out / "references.md").read_text(encoding="utf-8").startswith("# Structured references")


def test_end_to_end_pdf(tmp_path):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Retrieval Notes", fontsize=18, fontname="hebo")
    y = 130
    body = ["Retrieval-augmented generation is widely used in question answering systems today [1].",
            "Smith et al. [2] propose a reranker that improves recall on long documents considerably."]
    page.insert_text((72, y), "1 Introduction", fontsize=12, fontname="hebo")
    for line in body:
        y += 22
        page.insert_text((72, y), line, fontsize=10, fontname="helv")
    y += 40
    page.insert_text((72, y), "References", fontsize=12, fontname="hebo")
    for ref in ["[1] Alice Brown. Retrieval augmented generation for question answering. Journal of Retrieval, 2021.",
                "[2] John Smith, Wei Chen. Reranking long documents with sparse signals. IR Conference, 2022."]:
        y += 20
        page.insert_text((72, y), ref, fontsize=10, fontname="helv")
    pdf = tmp_path / "paper.pdf"
    doc.save(str(pdf))
    doc.close()

    raw = tmp_path / "raw.json"
    run(SKILL / "scripts" / "extract_references.py", pdf, "-o", raw)
    data = fr.load_json(raw)
    assert data["stats"]["references"] == 2
    assert data["references"][1]["raw"].startswith("John Smith")


# ----------------------------------------------------------------------------- parser regressions (arXiv evaluation)
from pdfparse.models import Paragraph, Reference  # noqa: E402
from pdfparse.references import (  # noqa: E402
    YEAR_RE, _split_bracket, extract_citations, quick_fields, split_references_from_text,
)
from pdfparse.text_utils import normalize_text  # noqa: E402


def _cited(text: str, raws: list[str]) -> list[list[int]]:
    refs = [Reference(id=i, raw=r) for i, r in enumerate(raws, 1)]
    cits, _ = extract_citations([Paragraph(1, 1, "Intro", text)], refs, "en")
    return [c.ref_ids for c in cits]


def test_dangling_markers_ignore_intervals():
    paras = [Paragraph(1, 1, "Intro", "Scores lie in [0, 1] and prior work [3] differs from [1].")]
    assert ex.dangling_numeric_markers(paras, {1, 2}) == [3]


def test_author_year_whole_word_surname_and_suffix():
    raws = ["Weize Chen, Yusheng Su, and Chen Qian. 2023b. AgentVerse: facilitating multi-agent collaboration.",
            "Jason Wei, Xuezhi Wang, and Dale Schuurmans. 2022. Chain-of-thought prompting elicits reasoning.",
            "Dake Chen, Hanbin Wang, and Haoyang Zhang. 2023a. GameGPT: multi-agent collaborative framework."]
    # "Wei" must not hit "Weize"; "2023b" must pick the entry printed with 2023b
    assert _cited("CoT helps (Wei et al., 2022). AgentVerse (Chen et al., 2023b) scales it.", raws) == [[2], [1]]


def test_et_al_and_ampersand_pick_different_entries():
    raws = ["Antonia Creswell and Murray Shanahan. Faithful reasoning using large language models. 2022.",
            "Antonia Creswell, Murray Shanahan, and Irina Higgins. Selection-inference: exploiting LLMs. 2022."]
    assert _cited("Selection-Inference (Creswell et al., 2022) splits reasoning.", raws) == [[2]]
    assert _cited("Faithful reasoning (Creswell & Shanahan, 2022) decomposes it.", raws) == [[1]]


def test_bare_year_after_semicolon_reuses_surname():
    raws = ["J. Schmidhuber. Evolutionary principles in self-referential learning. 1987.",
            "J. Schmidhuber. A self-referential weight matrix. 1993a."]
    assert _cited("Meta learning (Schmidhuber, 1987; 1993a) is old.", raws) == [[1, 2]]


def test_bracket_author_year_labels_and_citations():
    refs = split_references_from_text(
        "[Agashe et al., 2023] Saaket Agashe, Yue Fan, and Xin Eric Wang. Evaluating multi-agent coordination, 2023.\n"
        "[Chen et al., 2023a] Guangyao Chen, Siwei Dong, and Yu Shu. AutoAgents: a framework, 2023.\n"
        "[Chen et al., 2023b] Weize Chen, Yusheng Su, and Jingwei Zuo. AgentVerse: multi-agent collaboration, 2023.\n")
    assert [r.label for r in refs] == ["[Agashe et al., 2023]", "[Chen et al., 2023a]", "[Chen et al., 2023b]"]
    assert refs[0].raw.startswith("Saaket Agashe")
    cits, style = extract_citations(
        [Paragraph(1, 1, "Intro", "Coordination is hard [Agashe et al., 2023; Chen et al., 2023b].")], refs, "en")
    assert cits[0].ref_ids == [1, 3] and style == "author-year"


def test_label_split_must_start_at_the_top():
    entries = [f"Author {i}, Other Person. A title about agents number {i}. In Proceedings, 2023." for i in range(30)]
    appendix = ["[1] textbox 'Search' focused: True", "[2] link 'Find directions'", "[3] heading 'Results'"]
    assert _split_bracket(entries + appendix) is None


def test_year_is_not_taken_from_arxiv_ids():
    ref = quick_fields(Reference(id=1, raw="T. Brown. Language models are few-shot learners. arXiv:2005.14165, 2020."))
    assert ref.year == 2020 and ref.arxiv == "2005.14165"
    assert "2005" not in YEAR_RE.findall("arXiv preprint arXiv:2005.14165")


def test_backtick_grave_accent_is_repaired():
    assert normalize_text("Baptiste Rozi`ere and Gr`egoire") == "Baptiste Rozière and Grègoire"
    assert normalize_text("run `ls` now") == "run `ls` now"


def test_pdf_appendix_after_references_is_not_swallowed(tmp_path):
    """ICLR-style appendix heading (all caps, not bold, slightly smaller) after the reference list, followed by
    "[1] textbox ..." lines: the references must stop there and the [n] lines must not hijack the split."""
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    y = 72.0

    def put(text: str, size: float = 10, font: str = "helv", gap: float = 14) -> None:
        nonlocal y
        page.insert_text((72, y), text, fontsize=size, fontname=font)
        y += gap

    put("Agents That Reflect", 18, "hebo", 40)
    put("1 INTRODUCTION", 9.5, "helv", 18)
    for s in ["Language agents act in interactive environments (Yao et al., 2023) and improve over time.",
              "They can reflect on their failures in words (Shinn et al., 2023) instead of updating weights.",
              "Earlier models learned to call tools on their own (Schick et al., 2023) during pretraining."]:
        put(s, gap=13)
    y += 20
    put("REFERENCES", 9.5, "helv", 18)
    for first, second in [
            ("Timo Schick, Jane Dwivedi-Yu, and Roberto Dessi. Toolformer: language models can teach", "themselves to use tools. In NeurIPS, 2023."),
            ("Noah Shinn, Federico Cassano, and Beck Labash. Reflexion: language agents with verbal", "reinforcement learning. In NeurIPS, 2023."),
            ("Shunyu Yao, Jeffrey Zhao, and Dian Yu. ReAct: synergizing reasoning and acting in language", "models. In ICLR, 2023.")]:
        put(first, gap=12)
        put(second, gap=20)
    y += 10
    put("A ADDITIONAL RESULTS", 9.5, "helv", 18)
    for s in ["[1] textbox 'Search' focused: True required: False", "[2] link 'Find directions between two points'",
              "[3] heading 'Search Results'"]:
        put(s, gap=13)
    pdf = tmp_path / "paper.pdf"
    doc.save(str(pdf))
    doc.close()

    raw = tmp_path / "raw.json"
    run(SKILL / "scripts" / "extract_references.py", pdf, "-o", raw)
    data = fr.load_json(raw)
    assert [r["raw"].split(",")[0] for r in data["references"]] == ["Timo Schick", "Noah Shinn", "Shunyu Yao"]
    assert data["citation_style"] == "author-year"
    assert all(r["cite_count"] == 1 for r in data["references"]) and data["stats"]["uncited_ref_ids"] == []


@pytest.mark.parametrize("raw, doi, url", [
    ("A. B. ELI5. In ACL, 2019. doi: 10.18653/v1/P19-1346. URL https://aclanthology.org/P19-1346.",
     "10.18653/v1/P19-1346", "https://aclanthology.org/P19-1346"),
    ("X. Y. IQA. In CVPR, 2018. doi: 10.1109/CVPR. 2018.00430. URL http://openaccess.thecvf.com/x.html",
     "10.1109/CVPR.2018.00430", "http://openaccess.thecvf.com/x.html"),
    ("J. K. Comm ACM, 1981. doi:10.1145/358886.358895 arXiv:https://doi.org/10.1145/358886.358895",
     "10.1145/358886.358895", "https://doi.org/10.1145/358886.358895"),
    ("Q. ICSE, 2024. doi: 10.1145/3597503.3623342. URL https://doi. org/10.1145/3597503.3623342.",
     "10.1145/3597503.3623342", "https://doi.org/10.1145/3597503.3623342"),
    ("OpenAI. Introducing ChatGPT. https://openai.com/blog/chatgpt. 2022.", "", "https://openai.com/blog/chatgpt"),
])
def test_wrapped_doi_and_url_are_glued_only_when_they_continue(raw, doi, url):
    ref = quick_fields(Reference(id=1, raw=raw))
    assert (ref.doi, ref.url) == (doi, url)


@pytest.mark.parametrize("raw, arxiv, doi", [
    ("Webgpt: browser-assisted question-answering, 2021. URL https://arxiv. org/abs/2112.09332.", "2112.09332", ""),
    ("Evaluating code. ArXiv preprint, abs/2107.03374, 2021. URL https://arxiv.org/abs/2107. 03374.", "2107.03374", ""),
    ("Ai2-thor: an interactive 3d environment. arXiv preprint arXiv: Arxiv-1712.05474, 2017.", "1712.05474", ""),
    ("AI Magazine 22, 2 (2001), 15. https://doi.org/10. 1609/aimag.v22i2.1558", "", "10.1609/aimag.v22i2.1558"),
])
def test_identifiers_inside_wrapped_links(raw, arxiv, doi):
    ref = quick_fields(Reference(id=1, raw=raw))
    assert (ref.arxiv, ref.doi) == (arxiv, doi)


def test_year_inside_an_identifier_is_not_grounding():
    raw = ("Tom Brown, Benjamin Mann, and Nick Ryder. Language models are few-shot learners. "
           "arXiv preprint arXiv:2005.14165, 2020. doi:10.1145/2019.3290605")
    base = raw_doc(raw)["references"][0]
    out, dropped = fr.apply_grounded(base, {"year": 2005})  # only the digits of the arXiv id
    assert out.get("year") != 2005 and "year" in dropped
    out, dropped = fr.apply_grounded(base, {"year": 2019})  # only inside the DOI
    assert out.get("year") != 2019 and "year" in dropped
    out, dropped = fr.apply_grounded(base, {"year": 2020})
    assert out["year"] == 2020 and dropped == []
    assert fr._year_ok(2023, "Kaiya et al. Lyfe agents. arXiv preprint arXiv:2310.02172, 2023a.")


def test_rule_year_ignores_urls_and_dois():
    from pdfparse.models import Reference
    from pdfparse.references import quick_fields
    ref = quick_fields(Reference(id=1, raw="L. Z. and T. N., \u201cAn application of agent based simulation,\u201d 2024. "
                                             "[Online]. Available: http://example.org/papers/2019jan/p4.pdf"))
    assert ref.year == 2024
    ref = quick_fields(Reference(id=2, raw="A. B. Some paper. Proc. CHI, 2021. doi:10.1145/2019.3290605"))
    assert ref.year == 2021


def test_bundled_code_matches_the_other_skill():
    """pdfparse/ and _common.py ship in both paper-reference-extraction and paper-insight-classification;
    the copies must not drift."""
    other = SKILL.parent / "paper-insight-classification" / "scripts"
    if not other.is_dir():
        pytest.skip("paper-insight-classification is not installed next to this skill")
    mine = SKILL / "scripts"
    names = sorted(p.name for p in (mine / "pdfparse").glob("*.py"))
    assert names == sorted(p.name for p in (other / "pdfparse").glob("*.py"))
    for rel in [f"pdfparse/{n}" for n in names] + ["_common.py"]:
        assert (mine / rel).read_bytes() == (other / rel).read_bytes(), f"{rel} differs between the two skills"


def test_bibtex_omits_an_empty_title():
    bib = fr.to_bibtex([{"id": 7, "title": "", "authors": ["Kim Lee"], "year": 2020, "kind": "other", "quality": "poor"}])
    assert "title =" not in bib and "needs manual review" in bib
