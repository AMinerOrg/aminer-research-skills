---
name: citation-integrity-auditor
name_zh: 引用完整性审计
version: 1.0.0
author: Community contribution
contact: report@aminer.cn
description: >
  [Activation] Use this skill when the user hands over a bibliography — `.bib`, `.ris`, a pasted reference list, a list of DOIs, or a paper PDF — and asks whether the cited works are real, e.g. "check these references", "are any of these citations fabricated", "did an LLM invent these references", "audit the bibliography before I submit", "核对参考文献", "有没有编造的引用".
  [Capability] Parses the list locally, cross-checks every entry against four open scholarly indexes (Crossref / OpenAlex / DBLP / arXiv), and assigns one of five evidence-backed verdicts (VERIFIED / LIKELY_REAL / NEEDS_REVIEW / LIKELY_FAKE / FABRICATED) with a score, per-field signals, the retrieval candidates behind the decision, and a Markdown + JSON report. No API key, no LLM, no PDF pipeline: standard library only, and a miss in the indexes is never treated as proof of fabrication.
  [Routing] Do NOT use this skill when the user only has a PDF and wants AMiner's server-side PDF verifier (`pdf-citation-verifier`), when they need a GROBID-derived page-anchored ledger resolved through AMiner (`structured-reference-audit`), or when the question is whether an existing citation actually SUPPORTS the claim it is attached to (`citation-faithfulness`). Do NOT use it for plagiarism checks, duplicate detection, or judging paper quality — this skill answers one question only: does the cited work exist, and are its metadata fields what the entry claims.
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/citation-integrity-auditor
metadata:
  {
    "openclaw":
      {
        "emoji": "🧾",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# Citation Integrity Auditor

Audit a reference list for **fabricated citations, author swaps, metadata errors and encoding damage**, and produce a report a human can actually check.

The design constraint that shapes everything: *a miss in an index is not evidence of fabrication.* Humanities monographs, local publications, standards documents, datasets and brand-new preprints are routinely absent from Crossref and OpenAlex. A tool that flags them as fake is worse than no tool at all — it destroys trust in every true positive it finds. This skill therefore separates **"we could not confirm it"** from **"we found evidence it is fake"**, and only the second one is allowed to produce a fake verdict.

**Key-free by design.** No `AMINER_API_KEY`, no LLM call, no GROBID service. Standard library only. The same input plus the same cache reproduces the same report, which is what makes the audit defensible in a review response.

## What This Skill Does vs. Does Not

| | This skill (`citation-integrity-auditor`) | `structured-reference-audit` | `pdf-citation-verifier` |
| --- | --- | --- | --- |
| Input | `.bib`, `.ris`, pasted list, DOI list, PDF | PDF or GROBID TEI | PDF upload |
| Resolution | Four open indexes, in parallel | AMiner | AMiner server-side |
| Needs a token | No | Yes, for resolution | Yes |
| Needs GROBID | No | Yes (or existing TEI) | No |
| Output | Markdown + JSON with per-entry evidence | Reference ledger JSON | PDF-level verdicts |
| Best for | Bibliographies, LLM-generated reference lists, pre-submission self-check | Page-anchored PDF audit | One-shot PDF verdict |

If the user has only a PDF and wants AMiner's own verdict, route to `pdf-citation-verifier`. If they need page anchors and AMiner resolution, route to `structured-reference-audit`.

## Verdict Labels

Exactly one verdict per entry. Keep the English label in JSON and tables; explain it in the user's language.

| Verdict | Meaning | Counts as fake? |
| --- | --- | --- |
| `FABRICATED` | Structural impossibility: placeholder title, impossible future year, malformed DOI in a way that cannot resolve | Yes |
| `LIKELY_FAKE` | Positive evidence of fabrication, typically a title match with a completely disjoint author set (author swap) | Yes |
| `NEEDS_REVIEW` | Insufficient evidence: no index hit, corrupted encoding, conflicting fields, or every source failed | **No** |
| `LIKELY_REAL` | Core fields match a real record, minor discrepancies only (year shift, venue rename, preprint vs. proceedings) | No |
| `VERIFIED` | Title, authors and year agree across at least two independent sources | No |

**Three hard rules** (see `references/rules.md` for thresholds):

1. **Not found ≠ does not exist.** No hit downgrades to `NEEDS_REVIEW`. Never a fake verdict.
2. **Fabrication needs positive evidence.** The canonical case is "title matches a published paper almost exactly, but no author surname overlaps" — an author swap. Only structural contradictions (placeholder text, a year in the future) may be convicted without retrieval.
3. **Coverage boundary wins.** If the entry points at Zenodo, GitHub, Figshare, Hugging Face, ISO, NIST, the RFC Editor, or an institutional page, an index miss means nothing: those resources are outside the paper indexes by construction. Never a fake verdict on those links.

When every configured source fails (rate limit, network down), the verdict is `NEEDS_REVIEW` and the report says "could not be determined in this run" — it never disguises an outage as a finding.

## Pre-flight

Run this before anything else. The API key is **optional**; the audit is fully functional without it.

```bash
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing (optional, the audit runs without it)" || echo "AMINER_API_KEY exists"
```

Never print, echo or log the value of `AMINER_API_KEY`. The variable is used only if a caller has already wired AMiner enrichment around this skill; the bundled scripts do not read it.

Then confirm:

1. **Python 3.9+** is available as `python3` (Windows: `python`).
2. **Input exists** — a real path the user supplied. Never invent a bibliography to audit.
3. **Network** — Crossref / OpenAlex / DBLP / arXiv must be reachable. If the environment is offline, use `--no-network` (structural checks only) and tell the user that existence checking was skipped.

## Run

```bash
# 0. Sanity check the rules without touching the network
python3 scripts/cli.py selftest

# 1. Check that parsing is right BEFORE trusting any verdict
python3 scripts/cli.py parse --input examples/sample.bib   # .ris / .txt / .json work the same way

# 2. Full audit: Markdown for humans, JSON for pipelines
python3 scripts/cli.py check --input examples/sample.bib \
  --out report.md --json-out result.json

# 3. Small sample first when the list is long
python3 scripts/cli.py check --input refs.bib --limit 20 --out probe.md
```

| Flag | Effect |
| --- | --- |
| `--limit N` | Process only the first N entries |
| `--sources crossref,openalex` | Restrict the index set (default: all four) |
| `--offline` | Replay from cache only, no network — reproduces a previous run |
| `--no-network` | Structural checks only (placeholder, year, DOI shape) |
| `--cache DIR` | Cache directory, default `.citation-cache` |
| `--fail-on-fake` | Exit code 1 when a fake verdict is found, for CI |

Slash command: `/citation-integrity-auditor <path>`.

## Procedure

1. **Parse** — run `parse` first and read the output. If titles or authors are mangled, every downstream verdict is wrong; fix the input (or the encoding) before continuing.
2. **Query** — each source returns its top candidates with a polite delay and backoff; responses are cached so a rerun is cheap and reproducible.
3. **Judge** — title similarity, author overlap, year proximity, venue and cross-source agreement are weighted into a score plus human-readable reasons. Candidate selection includes year proximity so a duplicate registration of the same title cannot hijack the comparison.
4. **Report** — Markdown for humans, JSON for pipelines, sorted by risk, with the retrieved candidates attached to every flagged entry.

## Runtime Constraints

- **Never fabricate a verdict or an evidence record.** If nothing was retrieved, the verdict is `NEEDS_REVIEW` and the report says so.
- **Never present `NEEDS_REVIEW` as an accusation.** Always phrase it as "could not confirm", and name the reason: no hit, encoding damage, field conflict, source failure.
- **Every fake verdict must be checkable.** The report attaches the candidates that were retrieved, so the user can re-run the query by hand.
- **Do not silently skip entries.** If `--limit` or a date filter dropped references, say how many were skipped.
- **Respect index rate limits.** Keep the default cache on; do not disable the delay to "go faster" on a large list.
- **Do not print or write `AMINER_API_KEY`.**
- Encoding damage (`â€™`, `Ã©`, runs of `?`) is a parsing defect far more often than it is fraud — say so explicitly instead of convicting the entry.

## Output Presentation

Lead with a summary table, then the flagged entries.

**Summary**: total entries, counts per verdict, how many sources were reachable, and the number of entries that could not be checked.

**Then, for every `FABRICATED` / `LIKELY_FAKE` entry**, a full block — not just a table row: the reference as written, the verdict and score, the reason list, and the retrieved candidates (title / authors / year / venue / source). The user must be able to verify each accusation without opening the JSON.

**Then** the `NEEDS_REVIEW` list grouped by cause (no hit / encoding / field conflict / source failure), because these are the entries that need a human, not a re-run.

**Always** write the JSON alongside the Markdown and tell the user both paths.

## Honest Limits

- **Coverage skews English and STEM.** Chinese-language references, humanities monographs and government reports hit the open indexes far less often, so they land in `NEEDS_REVIEW` in bulk — that is a coverage statement, not a fraud signal.
- **Name transliteration, initials and `et al.` truncation** cause matching noise in both directions.
- **Preprint and published version coexisting** produces year/venue mismatches that are normally still `LIKELY_REAL`.
- **Fine-grained forgery survives.** A fabricated entry that reuses a real paper's title, authors and year but invents a detail the indexes do not record will pass — this tool checks existence and metadata, not content.
- **This is decision support, not a verdict.** Every fake verdict should be re-checked by a human before it is used in a review, a retraction or an allegation.

## File Map

- `SKILL.md` / `SKILL.zh.md` — English / Chinese skill definitions.
- `commands/citation-integrity-auditor.md` — slash command entry.
- `scripts/cli.py` — CLI: `check` / `parse` / `selftest`.
- `scripts/extract.py` — BibTeX, RIS, plain-text, JSON and optional PDF parsing.
- `scripts/normalize.py` — encoding repair, title normalization, similarity, coverage-boundary detection.
- `scripts/sources.py` — Crossref / OpenAlex / DBLP / arXiv queries, throttling and cache.
- `scripts/judge.py` — verdict engine (five states, scoring, reasons, signals).
- `scripts/report.py` — Markdown and JSON rendering.
- `references/taxonomy.md` — the eight failure types found in fabricated bibliographies.
- `references/rules.md` — scoring table, thresholds, and how to retune them.
- `references/evaluation.md` — measured performance, including the unfavourable results.
- `references/sources.md` — endpoints, rate limits, and how to add a source.
- `examples/` — a seven-entry `sample.bib`, a four-entry `sample.ris`, and the report plus JSON the `.bib` run produces. That run used `--sources crossref,arxiv` (OpenAlex and DBLP were rate-limited on the authoring machine); the report's source status records exactly what was reachable.
- `tests/test_judge.py` — 33 offline unit tests (`python3 -m unittest discover -s tests`).
- No `requirements.txt`: the skill is standard-library only. `pypdf` is an optional extra used solely for PDF input.
