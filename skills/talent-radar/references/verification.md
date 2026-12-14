# Verification

## Running it

```bash
cd skills/talent-radar/scripts && python3 selfcheck.py --out /tmp/selfcheck_report.json
```

Offline. No network, no API key, no third-party package — standard library only.
Exits non-zero on any failure. Current state: **93 / 93 pass**.

Drop `--out` to write the report back to `../assets/selfcheck_report.json` instead. That
path is versioned as an evidence snapshot, so a normal verification run should keep it
out of the diff; only refresh it when the snapshot is meant to move with the commit.

## What is covered

| Group | Assertions | What is actually checked |
|---|---|---|
| Identity / dedup | 16 | DOI and arXiv normalization; `arXiv:2401.001v2` and `2401.001` are the same work; three sources with overlapping aliases collapse to one record that keeps both alias families; an arXiv-form DOI (`10.48550/arxiv.X`) bridges to a bare arXiv id; two different DOIs with the same title stay separate; a whole-proceedings ORCID entry is filtered out while a real paper with "Proceedings" in the title is kept |
| Incremental state | 6 | A record is "new" only when none of its aliases is in the baseline; baseline keys include previously stored alias lists; the old bare-hash page format still loads |
| Digest contract | 7 | Recent and historical backfill are separated; `first_seen` is stated to differ from `published`; section order is stable; section 4 is titled 首次收录, the term the rules actually define, with no 中优先级 left over; `_digest` carries no unused `cfg` parameter |
| Opportunity classifier | 37 | Recruiting / call / deadline-only are separate; a co-occurring deadline does not override recruiting; `openings` plural; inline Chinese 「实验室招生简章」; `openings?` does not fire on "opening remarks"; "open source" is negative; role words are scoped to the match window, not the whole page; bare role nouns (a `PhD Students:` roster, a CV 实习/visiting-scholar/research-assistant line, a `recruitment agency` link, CV lines ending in "joining industry" or 中文「毕业后加入腾讯」) are gated off; a role noun with an action context nearby still counts |
| Regression guards | 4 | The CV line 「2007-2008 美国卡内基梅隆大学 博士后」 is not a vacancy; "was a postdoc at CMU" is not a vacancy; "Postdoc position available" still is one |
| Bilingual | 5 | English digest headings and order; role keys are language-neutral in state; labels translate at render time; an unknown language falls back to zh |
| CLI / pipeline | 8 | Offline-fixture run; recruiting count in stdout; recruiting section first; `radar_result.json` splits recruiting from other signals; state records the recruiting flag and role keys; a second run over an unchanged page still lists it as recruiting; `works_file` feeds the pipeline with no network |
| ORCID record shape | 3 | A work-summary with `"url": null` yields an empty string instead of raising `AttributeError`; a `url` object still yields its value; a whole-proceedings entry is dropped at the conversion layer, before it can reach the work list |
| Failed-source reporting | 4 | A failed source is listed under monitoring health in the zh digest with its URL; the same in the en digest; no warning line appears when every source succeeded; a truncated source is reported the same way a failed one is |
| OpenAlex paging | 3 | The loop follows `meta.next_cursor` and stops when it empties; it stops at the page cap and reports `hit_cap=True`; `fetch_openalex` passes a "paged to the cap of N works" note to its caller instead of silently returning a partial list |

## What is NOT covered, and why

- **Live API responses.** OpenAlex, ORCID and arXiv are exercised only by running
  the CLI against a real scholar. They are external services; asserting on them
  here would make the suite flaky and non-deterministic. The fetch path itself is
  covered with a monkeypatched HTTP layer, so parsing and classification are
  tested without a network. The paging *loop* is asserted offline; whether a real
  author actually exceeds the 2000-work cap is not, and cannot be, checked here.
- **Semantic judgement of who is recruiting.** Keyword rules cannot tell a lab
  vacancy from a department hiring portal. This is stated in the digest itself,
  not papered over.
- **Position counts.** "2 PhD students" is not extracted; the signal is
  presence/absence only.
- **JS-rendered pages.** `http_get` fetches HTML; a page that builds its content in
  the browser yields nothing.

## Design decisions that came from a failure

Each of these exists because the naive version was wrong, not because it looked
principled:

1. **Union-find dedup.** Comparing only the primary key left a DOI-only record and
   an arXiv-only record as two papers. Transitive alias merging fixed it.
2. **`first_seen` separated from `published`.** The first run listed a decade of
   backfill as "new", which reads as a burst of activity that never happened.
3. **Recruiting as state, not event.** Hashing-only diffs made the second run
   report zero opportunities while the vacancy page was still live.
4. **Recruiting requires an action verb.** A CV line 「2007-2008 … 博士后」 was
   classified as an open postdoc position.
5. **Role keys, not labels, in state.** Labels frozen at fetch time went stale as
   soon as the digest language changed.
