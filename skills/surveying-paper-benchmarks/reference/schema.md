# Data contract and minimal outputs

## Manifest

The top level contains `scope` and `papers`. Material paths resolve relative to the manifest; output paths come from CLI arguments. The bundled example is synthetic, not completed research.

Scope fields:

- Required: `topic,date_range,venue_policy,venues`. Dates contain `start,end,inclusive` and apply to surveyed research papers, not dataset/benchmark release dates. Venue policy records `edition,source_url`; for CCF, add `lookup_url,accessed_at,verification,gaps,year_policy`. `source_url` identifies the official directory actually checked, `lookup_url` the third-party lookup, `verification=verified|provisional`, and `year_policy` states whether one edition applies to all surveyed years or historical editions apply by year. Use `unknown` for unverified facts; keep user-requested extensions distinct from verified CCF eligibility.
- `topic_analysis`: `{summary,sources,status,gaps}`. `summary` is the short user-facing definition and inclusion boundary specified in SKILL.md section 0; `sources` is a list of URLs actually read, `status=complete|partial|skipped`, and `gaps` lists missing evidence or unresolved definitions. Missing sources are disclosed, not invented. Historical/background sources do not automatically enter `papers`.
- `topic_boundary`: the operative definitions of `core`, `related`, and `exclude`, consistent with the topic analysis. These describe research-paper relevance, not whether a paper introduces a benchmark or uses a field-specific one. Include method/system papers under the same topic criteria. Every worker uses the same boundary; substantive changes require revisiting earlier decisions.
- `venues`: one record per conference × year × track, with `conference,year,track,sources,queries,status,gaps`. Sources are actual URLs; query records include text, time, and a short outcome. Status is `not_started|partial|covered|blocked`. Retain unsearched slices. `covered` does not mean exhaustive.
- `discovery`: records with `method=topic|proceedings|citation`, status, actual sources/queries, times, and gaps. Status is `not_started|partial|complete|blocked|skipped`. Explain unavailable methods; do not invent independent searches.
- `discovery_file`: path to the full candidate ledger, relative to the manifest. Required for a final processing check, including fixed-input runs. `prepare` stores its absolute path in prepared scope; `summarize` rereads the current ledger so later candidates cannot disappear behind an old extraction queue. Legacy prepared data without this path remains readable, but screening is untracked and cannot pass `--final`.
- `coverage_review`: the final bounded check's status, sources, queries, times, and remaining gaps. Fixed-input runs may use `skipped` with a reason. Keep these global records out of individual paper entries.
- `assumptions,exclusions`: reversible assumptions and explicit exclusions. Paper exclusions retain the candidate ID, brief reason, and supporting source, rather than removing all traces of the candidate. Optional `counting_policy` records substantive granularity/counting changes that must invalidate results.

Each paper requires `id,title,conference,year,track,identity`:

- IDs contain only letters, digits, hyphens, and underscores and remain stable across reruns. Identity is `verified|unverified|mismatch`; document verification in `identity_note`. `work_id` is a confirmed DOI/arXiv/publication identifier, not a title approximation.
- New candidates use `relevance=core|related|unclear`, with a brief semantic `relevance_note` grounded in the abstract/method. Missing relevance in an imported list is scheduled as unclear, not automatically verified. Candidate decisions belong in the discovery ledger below; all included candidates enter the manifest. Missing keywords are not an exclusion reason, and missing evidence leaves a pending decision. The script reconciles recorded IDs and states but never makes semantic eligibility decisions.
- Supply any available `pdf_path,pdf_urls,text_path,source_url`. Paper identity and material matching are separate: exclude conflicting manuscripts from usable material fields, retaining the verified candidate and its missing-text issue.
- New runs retain a paper-specific `source_url` (null plus an issue when unavailable) and known `authors` for presentation. Summary paper records preserve these fields and `relevance`; legacy summaries may lack them and must disclose missing links rather than reconstruct addresses from titles.
- Save web/text fallbacks in the run directory. Identify abstract-only sources instead of presenting them as full text.
- `issues` is an array of objects with string fields `stage,reason,next_action`. Explain spent budget and attempted sources; mark recovered history as resolved in the reason.

## Candidate ledger and screening queue

The discovery file is a JSON array or `{ "candidates": [...] }`. Each record has a unique stable `id`, `title`, available `abstract`, and `source_url` (or `source` for a local supporting text). Decisions are:

- `pending`: not yet judged, or genuinely unresolved. Record the reason and, for unavailable material, attempted sources, blocker and next action. Pending is unfinished work even when extraction has no remaining tasks.
- `included`: semantically eligible under the adopted scope, with a nonempty `reason` and supporting `source_url`/`source`; the same ID must appear in the manifest.
- `excluded`: a sourced scope/date/type decision with a nonempty reason; this ID must not remain in the manifest. An irrelevant keyword hit can be excluded after semantic reading; a missing keyword cannot exclude a paper.
- `duplicate`: verified same work, with reason, source, and `duplicate_of` pointing directly to an included manifest ID. Do not use duplicate chains or title similarity as proof. When both IDs occur in prepared papers, their canonical identities must agree.

`screening-queue.json` reports `candidate_records,decisions,pending_ids,discrepancies,status`. Status is `settled` only when no pending candidates or structural discrepancies remain; `incomplete` means remaining decisions or mismatches, and `untracked` means the ledger is missing/unreadable. It does not certify search recall or semantic accuracy. `screening-batches/*.json` contain `scope_path` and up to 20 pending candidate records. They are separate from the three-paper full-text extraction batches, and are rebuilt only after active workers finish. Workers save screening shards outside `results`; the coordinator reconciles all assigned IDs and merges them into the ledger.

## Prepared records, fingerprints, and queue

`prepare` preserves the scope and paper metadata and adds `canonical_id,pdf_hash,text_hash,input_fingerprint,text_path,excerpt_path,status,issues`. Preparation status `ready|partial|blocked` describes material availability. Supplied text is partial; it may still contain usable full-text evidence.

Navigation excerpts have no total character cap; `--excerpt-chars` is removed. They still select keyword neighborhoods and are not complete paper text. `text_path` retains the full available text. Read long material in consecutive section/page/line ranges and record inspected ranges plus unread relevant sections in the checkpoint; a tool's output limit is not a reading boundary.

The input fingerprint binds material content, paper identity, and topic/counting scope. Copy it from the assigned batch. Changes to coverage logs or the explanatory topic summary alone do not invalidate results; changes to content, identity, `topic_boundary`, or `counting_policy` do. Update `topic_boundary` whenever a changed analysis alters eligibility.

The script caches PDF text by hash and merges counting identities only for identical PDF hashes or matching verified `work_id` values. It does not merge similar titles.

`prepare --results` defaults to the `results` directory beside the prepared output directory. `queue.json` records pending IDs, settled canonical groups, and stale/conflicting result issues. Batches remain arrays of paper records, containing paths and metadata rather than full text. Each entry adds `scope_path`, an absolute path to the shared `scope.json` containing `topic,topic_analysis,topic_boundary,date_range,venue_policy,counting_policy` when supplied, without bulky discovery logs. Workers read it before judgments. Valid same-fingerprint `complete|partial|blocked` results are not automatically reassigned. Identity mismatches or papers without material are not sent to ordinary extraction.

When an input changes, reread the paper and replace its old result. Move superseded shards outside `results`. Missing/mismatching fingerprints are excluded from new summaries and do not settle new inputs. Legacy prepared files without fingerprints can still be summarized with legacy results for read-only compatibility.

Only `prepare` writes `recovery.json`: attempted URLs, the downloaded source, failed parse hashes, and spent seconds. Each paper has at most two URLs and approximately 120 seconds for preparation. Failed URLs and unchanged failed PDFs are not retried. A cached download must match the recorded source; replacing URLs cannot silently reuse unrelated old bytes. Track web/semantic recovery separately in the checkpoint and account for it before further attempts; this script is not a global agent-budget enforcer.

## Extraction results

Only current extraction records belong in direct-child `results/*.json` files. A file may contain one object or an array. Store receipts, checkpoints, and old copies elsewhere.

```json
{
  "paper_id": "p001",
  "input_fingerprint": "copy from the current batch",
  "status": "complete",
  "benchmarks": [
    {
      "name": "benchmark name as used in the paper",
      "family": "confirmed family, otherwise the same as name",
      "usage": "experiment",
      "evidence": {
        "quote": "one short quote actually read",
        "location": "section/table/page or unknown",
        "source": "actual material path or URL"
      },
      "uncertain": false
    }
  ],
  "issues": []
}
```

- `status`: `complete|partial|blocked`. Complete means the planned reading for the requested scope finished, including other uses and mentions for broad inventories, not exhaustive extraction. Unread relevant sections or limited material require partial, with an issue naming the gap. Partial preserves clear observations; blocked results do not count. For empty benchmarks, explain the reading scope.
- `usage`: `experiment|mention`. Record the paper's own evaluation as experiment and other explicit uses or mentions, including training-only sources, related work and framework support, as mention. Both belong in a broad inventory; the experiment-only frequency rule is not an extraction filter. If both usages occur, retain the evidenced experiment.
- An abstract explicitly claiming an experiment can yield `experiment` with `uncertain=true`; abstract-only reading is partial and cannot enter confirmed frequencies before full-text verification.
- `name`: preserve meaningful versions. Use `family=name` when no family relation is confirmed. Do not enumerate sites/languages/components merely to increase rows. Family frequencies use paper-set unions, not sums of variant counts.
- Confirmed observations need nonempty `evidence.quote` and `evidence.source`; `location` may be unknown. Structural validation does not verify the quote's meaning or authenticity.
- `uncertain` must be a boolean, with reasons in issues. Full metrics, sample sizes, model settings, and confidence scores are not required.

Multiple valid results for the same `paper_id` are all excluded as a conflict; no last-file-wins behavior. Stale fingerprints never enter new summaries. Spot-check disputes and representative evidence rather than treating valid JSON as verified research.

## Two views and delivery

Optional `--names` accepts `{"known alias":{"name":"canonical name","family":"family"}}`. There is no fuzzy matching; the bundled aliases are examples, not exhaustive domain knowledge.

`summary.json` contains `scope,summary,merged,detailed,mentions,observations,issues,papers`. Each observation retains its counting decision and exclusion reasons. Only verified papers with non-blocked material/results, nonempty evidence, `uncertain=false`, and `usage=experiment` enter frequencies. Clear observations in partial results can count.

`analyzed_unique_papers` counts verified unique papers with usable extraction results. `papers_with_confirmed_experiments` counts those with at least one confirmed benchmark experiment. Neither denominator is the total candidate count. For compatibility, `candidate_records` still counts manifest records; `discovered_candidates` counts the full ledger (null if untracked). `screening_status`, `screening_pending` and `processing_status=complete|partial` expose the handoff. Processing is complete only when screening is settled and every included canonical paper has a verified complete extraction; it does not establish exhaustive discovery.

`coverage-check.json` includes processing status, the full screening reconciliation (including pending IDs), unfinished paper IDs, and venue/discovery/reading gaps. `summarize --final` writes useful outputs but exits nonzero for unfinished processing; omit `--final` for checkpoints. An actual blocker or user limit can justify delivering an explicitly partial checkpoint, not changing statuses merely to pass. Venue/discovery warnings remain visible even when processing is complete; neither a successful check nor valid JSON proves recall, semantic accuracy or log authenticity. `report.md` presents separate discovered/pending/manifest counts and processing status, topic analysis, the top 20 families, all variants, mentions, scope and issues; JSON preserves full rankings and evidence.

The coordinator adds the overall narrative after the last summary run. Presentation metadata stays in `report-metadata.json`, outside extraction shards, under the reporting contract linked from SKILL.md. `render_report.py` consumes that metadata and `summary.json` to produce `report.html` and `papers.csv`; it does not alter research decisions or extraction fingerprints.
