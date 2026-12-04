---
name: paper-reference-extraction
name_zh: 论文参考文献结构化提取
version: 0.2.0
author: Community contribution
description: >
  [Activation] Use this skill when the user gives a paper (PDF / Word / text) and wants its reference list turned into structured data — e.g. "extract the references of this paper", "convert the bibliography to BibTeX / JSON", "which papers does this PDF cite", "find uncited or duplicate references", "提取/解析/结构化这篇论文的参考文献", "把参考文献转成 BibTeX".
  [Capability] A rule-based script parses the PDF layout, splits the reference section (numbered, author-year, IJCAI-style [Name et al., 2023] and GB/T 7714 lists), extracts DOI / arXiv / URL / year, and links every in-text citation to its entry. The agent then fills title / authors / venue / kind from each entry's raw text, and a second script verifies that every field is grounded in that raw text (anything the raw text does not contain is dropped) and exports references.json, references.bib and references.md. Runs locally; no API key, no network.
  [Routing] Do NOT use this skill to decide whether a reference EXISTS or is fabricated (`pdf-citation-verifier`, `structured-reference-audit`), or whether a citation is faithful to its source (`citation-faithfulness`). It only extracts and structures what the paper itself prints. Its output (`references.json`) is a good input for those skills and for `paper-insight-classification`.
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/paper-reference-extraction
metadata:
  {
    "openclaw":
      {
        "emoji": "📚",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# Paper Reference Extraction

Turn the reference list of a paper into **grounded, structured records**. Scripts do the deterministic work (layout parsing, splitting, DOI / arXiv / URL / year extraction, in-text citation statistics); **you** read each entry's raw text and fill in title, authors, venue and type; a validator then drops every field that the raw text does not support.

What it does not do: no web lookups, no existence checks (use `pdf-citation-verifier` / `structured-reference-audit`), no faithfulness judgments (use `citation-faithfulness`).

## Environment check

No API key and no network access are needed. Check the one dependency before running anything (script paths are relative to this skill directory):

```bash
python3 -c "import pymupdf; print('PyMuPDF', pymupdf.__version__)" || python3 -m pip install -r requirements.txt
```

- Python ≥ 3.10. `scripts/pdfparse/` is a bundled layout-aware paper parser (PyMuPDF only).
- Input: `.pdf`, `.docx`, `.txt`, `.md`. Scanned PDFs have no text layer and need OCR first (e.g. `aminer-pdf-ocr`).
- Citation styles: numeric `[3]` / `[1-4]`, superscript, author-year `(Yao et al., 2023)` / `Yao et al. (2023a)`, bracketed author-year `[Yao et al., 2023]` (IJCAI), Chinese `（张三等，2020）`.

## Workflow

`<work>` is a working directory of your choice (e.g. `work/<paper-name>/`).

### 1. Extract the raw entries

```bash
python3 scripts/extract_references.py <paper.pdf> -o <work>/references.raw.json
```

This writes `references.raw.json` and `<work>/entries.txt` (each entry's id and raw text, grouped in batches of 15). Read the printed summary: number of references, DOI / arXiv / URL / year hits, citing sentences, listed-but-uncited ids, entries cited only in tables / footnotes / figures, dangling markers, warnings.

| Situation | What to do |
| --- | --- |
| Far fewer references than expected, or the warning "could not be split by rules" | Read `references_text` in the JSON, split it by hand, and write the entries back into the `references` array as `{"id": n, "label": "[n]", "raw": "…", "doi": "", "arxiv": "", "url": "", "year": null}`; then continue |
| No extractable text | Scanned PDF. Tell the user it needs OCR. Never reconstruct a bibliography from memory |
| Listed but uncited | No citation marker for the entry anywhere: body, captions, tables, footnotes, figure text. Entries cited only in tables or footnotes are listed separately (`cited_outside_body`), not as uncited. Markers inside images cannot be seen |
| Author-year citation style | `cite_count` / `uncited` are matched by surname + year (+ `2023a/b` suffix); reliable but not exact |

### 2. Structure the entries (your job)

Read `<work>/entries.txt` (smaller than the JSON) and, **one batch of at most 15 entries at a time**, fill the fields below from each entry's raw text. Save a JSON array as `<work>/enriched.json` (or several files in `<work>/enriched/`):

```json
[{"id": 1, "title": "", "authors": ["", ""], "year": 2020, "venue": "", "doi": "", "arxiv": "", "url": "", "kind": "conference",
  "volume": "", "issue": "", "pages": "", "publisher": ""}]
```

Field rules:

- `title` — the work's own title in its original language, without quotes, authors, venue or year. Leave it empty if unsure; do not guess.
- `authors` — full names in the printed order. If the raw text says `et al.` / `others` / `等`, stop there; **never complete the list from memory**. Keep GB/T 7714 style `Vaswani A` as printed.
- `year` — an integer that appears in the raw text (`2020a` → 2020).
- `venue` — journal / conference / publisher / preprint server, copied **verbatim**; do not expand abbreviations.
- `doi` / `arxiv` / `url` — only if printed in the raw text. **Never fill a DOI from memory.** Entries already carry rule-extracted values (links broken by line wraps are already re-joined); copy them or leave blank.
- `kind` — `journal | conference | preprint | book | thesis | report | web | software | dataset | other`. Cues: GB/T 7714 markers `[J] [C] [M] [D] [R] [EB/OL]`, "In Proceedings…", "arXiv preprint", "Ph.D. thesis", URL-only web pages or repositories.
- `volume` / `issue` / `pages` / `publisher` — optional, again only if printed.
- Entries marked `[hint: link may be truncated]` have a DOI/URL that was probably cut at the end of the entry; check the original page text before trusting its tail.

### 3. Validate, merge, export

```bash
python3 scripts/finalize_references.py <work>/references.raw.json --enriched <work>/enriched.json --outdir <work>/out
```

This writes `references.json` (full result), `references.bib` and `references.md`, and prints every dropped field, every entry whose quality is not `complete`, and possible duplicates. Use `--lang zh|en` to force the language of `references.md` (default: the paper's language).

- Do not re-insert a dropped field in another form. If the validator rejected something that really is in the raw text (for example a title broken by hyphenation), check the raw text, fix `enriched.json`, and re-run.
- Entries without a grounded title get a rule-based placeholder title flagged `title_fallback`; say so when you report.

### 4. Report to the user

Give a short summary: paper title, number of references, quality distribution (complete / partial / poor), DOI and arXiv coverage, listed-but-uncited / dangling / duplicate entries, dropped fields, and the paths of the three outputs. Show the first 3–5 structured records so the user can spot-check. If the user asked for a different file name or format (for example a plain JSON array), convert `out/references.json` rather than re-typing the records.

## Run constraints

- Every field must come from the entry's own raw text. No web lookups, no completion from memory (DOI, arXiv id, full author list, venue expansion); the validator drops such fields, and re-adding them in another form defeats it.
- Structure every entry, in batches of at most 15. Do not stop early on long lists; entries you skip end up with placeholder titles and `quality=poor`.
- Do not fix the parser's split by guessing: when the count looks wrong, read `references_text` and split by hand, as in step 1.
- Report the validator's numbers (dropped fields, `title_fallback`, needs-review ids) as they are; do not present a partial result as complete.

## Output

See [references/schema.md](references/schema.md). Each record in `references.json` is a superset of a plain reference (`id, label, title, authors, year, venue, doi, arxiv, url, kind, raw`) with `volume / issue / pages / publisher / cite_count / cited_in / quality / issues` added, so it can feed other skills directly — for example `paper-insight-classification`, whose `scripts/prepare_sentences.py` takes it with `--references`.

## File Map

| File | Role |
| --- | --- |
| `scripts/extract_references.py` | Step 1: paper → `references.raw.json` + `entries.txt` (split entries, rule-extracted identifiers, citation statistics) |
| `scripts/finalize_references.py` | Step 3: merge the agent's fields, check grounding, export JSON / BibTeX / Markdown |
| `scripts/_common.py` | UTF-8 console output and JSON IO shared by the scripts; identical to the copy in `paper-insight-classification` (keep both in sync) |
| `scripts/pdfparse/` | Bundled parser, identical to the copy in `paper-insight-classification` (keep both in sync): `parser.py` (layout → sections, paragraphs, reference region), `references.py` (splitting, identifiers, in-text citation linking), `text_utils.py`, `inputs.py` (PDF / DOCX / text), `models.py` |
| `references/schema.md` | Field-by-field description of every output file |
| `tests/` | Offline tests (`python3 -m pytest tests -q`) |

## Known Limitations

- Two-column layouts, page breaks and footnote-style citations depend on the vendored parser; unusual layouts can be mis-split. If the count does not match the largest number cited in the text, suspect the split before the paper.
- Pure-number lines inside the reference section are treated as page numbers and filtered, so a DOI/URL whose tail wrapped onto its own line (e.g. `…emnlp.` followed by a line holding only `259`) can lose that tail.
- `cite_count` counts citing sentences in the body text; citations inside tables and footnotes only mark an entry as cited (`cited_outside_body`).
- Nothing is looked up online: whether a record is a real publication is a job for the verification skills.

## Development

The tests need pytest, which the skill itself does not use (`pip install pytest`).

```bash
python3 -m pytest tests -q
```
