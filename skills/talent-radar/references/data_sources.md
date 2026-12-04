# Data sources: what each one actually gives you

The radar is source-agnostic on purpose — it consumes normalized work records, so a
source can be added by writing one fetcher or by pointing `works_file` at a JSON
export. This table is the map of what the built-in fetchers can and cannot see.

| Source | Used for | Key | Rate limit / caveat | Incremental support |
|---|---|---|---|---|
| OpenAlex `/works` | Primary feed of new works | Free; `mailto` joins the polite pool | Free tier has no `from_created_date` filter, so a 429 or exhausted daily quota is realistic on shared IPs | None — the radar diffs against its own state |
| ORCID `/record` v3.0 | Identity anchor + deposited works | Anonymous OK | ~12 req/s; only a minority of profiles deposit works; some entries are whole proceedings volumes, not personal papers | No change feed |
| arXiv Atom API | Preprints | None | 3 s between requests, one connection; 8 broad categories only | `submittedDate` window |
| Crossref `/works` | DOI metadata | None (send `mailto`) | Public list endpoints ~1 req/s | `from-index-date` is free |
| Lab / positions pages | The recruiting signal | None | JS-rendered sites need a browser; a redesign breaks selectors | Content hash + keyword classification |
| Pre-fetched JSON (`works_file`) | Anything else: an AMiner-backed search, a lab publication page, a hand-built list | Depends on the producer | You own the field mapping | Radar diffs it like any other source |

## Engineering rules

- **Identity first.** ORCID is the strongest anchor; an OpenAlex author id is a good
  second but must be checked by hand against the person's own page. A wrong id is
  worse than no id: it silently attributes someone else's papers.
- **Dedup order.** DOI → arXiv id (version stripped) → source id → title+year hash.
  Preprint and published versions collapse into one work, keeping every alias.
- **Google Scholar is not scraped.** No API, no RSS, no export. Use a manual
  alert instead.
- **Chinese-language venues** (CNKI / Wanfang) have no stable public API. They need
  a connector or a manual export; the radar will not see them on its own.
- **Never treat a shared mailbox domain as an institution.** gmail / qq / 163 /
  outlook carry no affiliation signal.

## Why `works_file` exists

Coverage, not convenience. Two situations the built-in fetchers cannot serve:

1. You already have a keyed academic database (AMiner, Scopus, Web of Science) and
   want its records to drive the diff, rather than a second, weaker index.
2. The scholar's field is not well covered by OpenAlex/arXiv — Chinese-language
   venues, humanities, or a lab that publishes only on its own site.

Any producer can write the JSON: `source` is optional metadata, and the radar only
needs the fields it dedups on (`doi` / `arxiv_id` / `openalex` / `s2` / `title` +
`year` / `publication_date`).
