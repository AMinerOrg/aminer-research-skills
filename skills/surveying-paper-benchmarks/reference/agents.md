# Bounded collaboration through paths

## When to delegate

The coordinator owns topic boundaries, deduplication, priorities, the shared manifest, and aggregation. Read small lists directly. Delegate independent discovery routes or bulk full-text reading, not individual pages or fields.

Use the host's actual tools and permissions, at most three concurrent tasks, and at most three papers per extraction batch (one long paper). Screening batches instead contain up to 20 candidates with abstracts; split further if needed. These are context limits, not total paper quotas. Workers do not delegate again or select a different model/workspace. Preparation prioritizes core, then unclear, then related extraction candidates, with recent years first within each group.

Pass paths and short receipts instead of full texts. Scripts handle fingerprints, queues, deduplication, and counts. Inspect disputes and representative evidence without repeating every worker's reading.

## Topic analysis

Use one subtask with the discovery budget below when this research benefits from isolation. Give it the user's topic, date/venue constraints, permitted sources, and a separate writable analysis file. Its output proposes `topic_analysis` and `topic_boundary` under the schema, not a bibliography or extraction results. Ask for a review when available, highly relevant original papers, and citation-based background, with short source-supported definitions and unresolved distinctions. The coordinator adopts or revises the boundary before distributing it; only the coordinator writes the manifest. A provisional definition is a useful result when a review or foundational attribution cannot be verified. Follow SKILL.md section 0 for length and scope limits.

## Discovery and verification

Assign a discovery method or a group of venue slices rather than one task per slice. Retain cross-venue topic candidates until formal eligibility is checked; do not permanently discard them simply because they were found outside the current slice.

Include the adopted topic analysis and exact topic boundary, date/venue and counting policy, known candidate IDs, allowed tools and sources, output ownership, and any actual user budget. Discover field research papers, including methods and systems, then their involved datasets/benchmarks; do not substitute benchmark-introduction papers for that population. The date window applies to research papers, not resource releases. Discovery workers read the manifest scope; screening and extraction batches carry `scope_path`. Keep each discovery dispatch small: up to three queries, six pages, or ten minutes, then return saved candidates and the remaining source slices/cursor. The coordinator resumes those slices and screens returned candidates; this per-dispatch boundary does not end discovery or screening. Core candidates take priority over peripheral hits.

Write candidates to a separate discovery file, not extraction `results`. Include actual URLs, queries/access times, method, status, coverage, and gaps. Each candidate carries its stable ID, title, conference/year/track, available abstract and source. Use the screening decisions defined in the schema. Regex/keyword matches are discovery aids, not topic eligibility decisions. Return all assigned candidate IDs, including exclusions and unresolved cases; flag boundary disputes for the coordinator instead of silently dropping papers.

Verify the paper separately from its manuscript version. Do not attach conflicting text to a verified paper or discard the candidate because one manuscript was wrong. Only the coordinator updates the shared manifest.

## Semantic screening and continuation

Assign disjoint `prepared/screening-batches/*.json` before spending all workers on a hand-selected extraction set. Each worker reads `scope_path`, then every assigned abstract and any necessary method passage. It writes one run-local decision shard outside `results/`, containing every assigned ID, decision, semantic reason, source, and any `duplicate_of` or unresolved blocker. It does not select only the most interesting candidates or silently discard the remainder. Missing abstracts trigger bounded source recovery; available abstracts have no recovery-time cap.

The coordinator checks shard IDs against assigned IDs, resolves boundary disputes, merges decisions into `scope.discovery_file`, and adds included papers to the manifest. Rebuild queues only after workers using existing batches have finished. Dispatch the next screening batch while processing eligible papers; continue until both queues are settled or a recorded real constraint prevents work. A pending candidate with a failed source remains a disclosed blocker; an unexamined candidate with available material remains ordinary work, not a blocker. Final `summarize --final` checks the full ledger, not just workers' extraction receipts.

## Extraction and handoff

- Accept only pending inputs in `prepared/batches/*.json` and read their `scope_path` before extraction. Give each result file one writer; prefer one file per paper.
- Preserve `paper_id,input_fingerprint`; fill `status,benchmarks,issues` from the schema. Do not stamp old evidence with a new fingerprint or process unassigned papers.
- Follow SKILL.md section 3: navigate with excerpts, inspect the full text's structure, then read dataset, method/training/discussion, experimental and relevant appendix passages in chunks. Keep inspected ranges and remaining relevant sections in a checkpoint; truncated tool output is not a finished reading. One clear quote per benchmark is enough; do not chase full protocols or unrelated appendices.
- Retain both experiment and mention records. Training-only use, framework support, and background mentions belong under mention, not confirmed evaluation. Lack of an experiment is not a reason to drop an involved resource. Abstract experiment claims remain uncertain pending full text.
- Retain meaningful versions and confirmed families. Do not sum component counts into family counts.
- Use complete for finished planned reading, partial for limited material or unread relevant sections, and blocked for no usable material. Empty benchmarks do not mean unreadable material; explain what was read.
- In the checkpoint, retain short sourced notes on task categories, original dataset resources and overall findings already encountered, plus whether planned mention reading was performed. The coordinator consolidates these into report metadata; workers do not edit the shared metadata or render reports.
- Save after each paper. Checkpoints retain remaining IDs and spent recovery budget. Return result paths, complete/partial/blocked counts, and decisions the coordinator must make.

## Resume and recovery

Inspect queue, results, and checkpoint first. Same-fingerprint valid results, including partial/blocked, are not requeued. New material permits rereading but does not erase spent recovery budget.

Preparation records downloads/parsing in `recovery.json`; the coordinator accounts for web and semantic recovery in the checkpoint before further attempts. Use the limits in SKILL.md. Never clear the ledger or create a new run just to bypass exhausted budget. After rereading changed inputs, replace only affected records and move superseded shards outside `results`.

Finish workers using old batches before rebuilding them. Workers must not run `prepare`, write the shared recovery ledger, or overwrite other workers' files.

## Extraction brief

```text
Extract datasets/benchmarks involved in the assigned papers, distinguishing actual evaluation from other uses and mentions; do not collect full metrics or protocols.
Workspace boundary: <current workspace and applicable guidance>.
Read-only inputs: <batch>, its scope_path, <schema>, referenced excerpts/full texts, and <checkpoint>.
Apply the supplied topic boundary and counting policy; report disputes without changing the scope or dropping assigned papers.
Writable files: <one result path per assigned paper> and <worker checkpoint>; do not change shared files or delegate again.
Preserve each paper_id and input_fingerprint. Read the evidence and save results paper by paper under the schema.
Use excerpts as navigation; read relevant dataset, method/training/discussion, experimental and appendix passages in chunks, recording inspected ranges and unread gaps in the checkpoint.
Available tools and permitted sources: <tools, URLs/domains, or offline-only>.
Remaining budget: <queries/sources/time after prior recovery spending>.
Acceptance: one valid result for each assigned ID, partial if relevant sections remain unread, honest blocked states, abstract-only experiment claims uncertain.
Return paths, complete/partial/blocked counts, and unresolved decisions; do not return full texts or the complete evidence table.
```
