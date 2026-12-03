# Report metadata and final HTML

Read this contract when starting a run, not only when rendering. The coordinator maintains `<run>/report/report-metadata.json`; workers supply source-backed notes in their checkpoints. The final renderer combines this file with the current `summary.json`. Do not copy a past survey's data, categories, conclusions, or dates into a fresh run.

## Collect at the stage that owns the evidence

- Discovery: retain each paper's `source_url`, title, authors when available, year, conference/journal, track, identity and relevance. Prefer a paper-specific publication page, not a proceedings homepage. An unavailable URL is `null` with an issue. Retain excluded candidates' `id,title,conference,year,track,source_url,reason` in `scope.exclusions`; unknown fields remain explicit. Scope preserves the topic definition, date limits, adopted venue edition, sources/access times, searched and unsearched slices, and gaps.
- Extraction: retain experiment/mention, uncertainty, exact name, confirmed family, quote, location and source under the existing schema. When the text already explains a dataset's task category, original resource, or an overall finding, save a short sourced note in the worker checkpoint. Do not turn this into full protocol/metric extraction or infer a new dataset from a singleton frequency.
- Aggregation: consolidate semantic category labels and resource notes, then check high-frequency families' resource entries. Write the overall findings in `report.md` and matching concise `insights` cards. Update mention-collection status from the actual reading coverage, not from whether a mention row exists.
- Presentation: only after the coverage review and final aggregation, render the checked metadata. Statistics, paper IDs, years and evidence come from `summary.json`; do not type those counts into the template.

## Metadata fields

Required top-level fields are `title,generated_at,notice,category_note,categories,resources,mention_collection,insights,limitations`. See [../examples/report-metadata.json](../examples/report-metadata.json) for a minimal **synthetic** input. Unknown facts use explicit statuses and notes; “complete metadata” means every required slot is accounted for, not every resource has been found.

- `title`: short topic/report title. `generated_at`: actual generation time in ISO 8601. Dates in the survey window come from `summary.scope.date_range`, not this timestamp.
- `notice`: concise sample/scope statement and consequential coverage limits; identify demos or inherited historical data. Do not claim exhaustive coverage without evidence.
- `category_note`: what the task labels mean, whether multi-label assignment is allowed, and what remains unclassified. Categories are navigation metadata, not new topic-inclusion rules.
- `categories`: object mapping user-facing labels to exact family names in `summary.observations`. Assign labels semantically from documented task descriptions; multiple labels are allowed. Unmapped families remain visible as `其他/待分类`. Do not force ambiguous families into a category or infer actual paper modalities from family labels alone. Do not use the reserved label `其他/待分类` as a custom category.
- `mention_collection`: `{status,note}`, with `status=complete|partial|not_collected|unknown`. Complete means planned mention reading was performed for the analyzed sample; zero records still only means none recorded under that procedure. Partial/not-collected/unknown empty tables must not say that no paper mentioned another dataset.
- `limitations`: array of concise current limitations. The page also shows scope coverage gaps and metadata warnings; the expandable log preserves all recorded issues.

### Resource entries

`resources` maps an exact family or variant name to `{status,note,links}`. Every top-ten family in `summary.merged` needs an entry, even if it only records a gap. Add other families/variants when links are already available. Do not require all three resource types for every dataset.

- `status=verified|unavailable|not_checked`; verified requires at least one checked link. `note` states the version scope, mirrors, access conditions or missing information. `links=[]` is valid for a missing resource with its honest status and reason.
- Each link has `kind=paper|github|huggingface|homepage`, a short `label`, `url`, `provenance=author|official|community`, `applies_to`, `checked_at`, and `source_url`.
- `applies_to` names the actual family/variant/year supported by the destination. `source_url` is the paper, author project page, README or dataset card used to verify the association; it may equal the link URL when the destination itself establishes it. `checked_at` is the actual check date, not the report date substituted after the fact.
- Give community mirrors/community competition collections explicit labels. A family resource is not automatically a variant resource. A dataset need not have a separate paper or an official GitHub repository; retain missing types rather than inventing them.
- Reuse verified sources from extraction. For missing high-frequency resources, try one authoritative source and at most one public alternative per family, within the remaining run budget. Stop failed routes, preserve unavailable/not_checked with reasons, and continue rendering. Resource enrichment must not displace core paper reading or coverage checks.

Shape example, with placeholder values to replace rather than treat as evidence:

```json
{
  "Dataset family": {
    "status": "verified",
    "note": "This link describes the base release, not every later variant.",
    "links": [{
      "kind": "homepage",
      "label": "Author project",
      "url": "https://example.org/dataset",
      "provenance": "author",
      "applies_to": "Dataset base release",
      "checked_at": "YYYY-MM-DD",
      "source_url": "https://example.org/dataset"
    }]
  }
}
```

### Overall findings, not just the leading category

After final aggregation, write an overall-analysis section in `report.md`. Cover every substantive finding: the main task areas, how their benchmarks differ, reuse versus long-tail/custom tasks, evaluation-evidence gaps, and year-to-year changes where the data supports them. Select themes from the actual topic rather than carrying one subject's task taxonomy into another. Limited evidence warrants a limitation, not a forced trend or causal story.

Create one `insights` entry per subsection of that overall analysis, preserving its order. If the narrative has seven subsections, the HTML must account for all seven, rather than selecting two. Each entry has:

- `section`: the narrative subsection identifier; unique within the report, enabling the coordinator to check that no subsection was lost.
- `title,text`: a short heading and concise prose, normally 50–100 Chinese characters or at most 60 words. Preserve the conclusion and its important qualification, not every example.
- `kind=observation|interpretation|gap`: observed statistics, a proposed explanation, or an evidence limitation. Do not present explanations as established causes or equate popularity with quality.
- `period="all"` for full-window or cross-year findings, or a surveyed year for year-specific findings. Whole-window cards remain explicitly labeled when the reader filters a chart; they are not silently relabeled as year-specific conclusions.
- `paper_ids`: supporting IDs in the current summary, possibly empty. `source_urls`: actual public supporting URLs, possibly empty. `basis`: the aggregate calculation, source location and/or evidence limitation in plain text. At least one source or an explicit statistical basis/gap is required.

Derive numerical claims from unique-paper sets and name the denominator. A category count is not the sum of its benchmark frequencies. A singleton is not proof that a dataset was newly introduced. Usage metadata cannot establish equal-compute comparisons, saturation or collapse behavior: if protocols were not systematically collected, say so instead of claiming that most papers fail to report them. Background sources outside the survey can support an interpretation through `source_urls` but do not enter paper counts.

## Render and deliver last

Run `scripts/render_report.py` as in SKILL.md section 6. It writes the offline HTML and `papers.csv`, checks required metadata fields and joins, and surfaces unclassified families and missing paper links. Validation cannot prove that links, quotes, labels or narrative conclusions are correct. Resolve structural mistakes; retain genuine research gaps as explicit statuses.

Keep the template's typography, colors, spacing and four sections: overview, benchmarks, papers, evidence/boundaries. Use a run-local copy via `--template` only for small adjustments such as long labels, card length, extra data-supported categories, the user's language or fewer available years. Preserve all overall-analysis topics, family/variant views, experiment/mention separation, filtering, CSV export and limitations. Do not change counting logic or invent data to fit the layout.

Before delivery, compare all overall-analysis subsection identifiers against `insights`, check counts and supporting sources, open the generated HTML in an available browser, and exercise category/year filters, a resource detail, paper presets, an empty-data state and export. Inspect the default view and a narrow viewport. If browser access fails, report that limitation and still deliver HTML plus readable Markdown/JSON/CSV. Keep temporary checks outside the skill and remove them afterwards; no retained test suite is required. Do not launch new research/evaluation runs just to validate presentation.

Deliver `report.html`, the full `papers.csv`, the narrative `report.md`, `summary.json`, `report-metadata.json`, and `coverage-check.json`. The HTML works without an external web server or libraries; it contains evidence and logs, so review those contents before sharing beyond the authorized audience.
