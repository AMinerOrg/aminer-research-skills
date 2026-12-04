---
name: talent-radar
name_zh: 学者动态雷达
version: 1.0.0
author: AMiner
contact: report@aminer.cn
description: >
  [Activation] Ongoing tracking of one named scholar or research group over time:
  "what has this professor published recently", "is this lab recruiting right now",
  "has anything changed since last month", "keep watching this group for me",
  "did they take new students this year". Requires a person or group as the anchor,
  plus at least two runs to be meaningful.
  [Scope] Identity anchoring (ORCID → author id → arXiv name, with same-name
  candidates surfaced rather than force-picked) → normalized work records from
  OpenAlex / ORCID / arXiv, or a pre-fetched JSON from any other source → cross-source
  dedup by alias → incremental diff against saved state → recruiting detection on
  the monitored pages, split into recruiting / call / deadline-only with role and
  confidence → a graded digest whose first section is "the group is recruiting".
  [Routing] Tracking a specific person's output over time, judging whether a group
  is hiring, or answering "what changed since last time" belongs here; one-shot
  lookup of a paper's metadata → aminer-academic-search or aminer-free-academic;
  reading one paper in depth → aminer-paper-deep-reading; building an advisor
  profile to apply to (comparison, fit, outreach email) → aminer-advisor-selection;
  discovering a field's SOTA or literature → sota-finder / deep-research. This skill
  does not rank people, score them, or predict acceptance.
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/talent-radar
metadata:
  {
    "openclaw":
      {
        "emoji": "📡",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# talent-radar — Scholar Activity Radar (incremental output, and whether the group is hiring)

## 0 Essence of the scenario

1. **The unit is a change, not a list.** A search engine answers "what has X published";
   this skill answers "what is new since I last looked". The saved state file *is* the
   skill: without it every run is a first run, and a first run reports a decade of
   backlog as activity that never happened.
2. **The second question is the valuable one.** Anyone can list papers. "Is this group
   recruiting, and for what" is the question that decides whether to send an email, and
   it is not answerable from bibliographic databases at all — only from the group's own
   pages, read as a *state* that persists across runs.
3. **A wrong identity is worse than a missing one.** Common names collide: `Qin Jin`
   has 565 author records, `Fei-Fei Li` more than 800 same-name ORCID entries. Anchor on
   ORCID, then an author id verified against the person's own page, then a name search
   whose candidates are shown, never silently picked. Show the identity card before the
   first real run.
4. **Recruiting is a state, not an event.** A page that is still advertising a position
   must appear every run, marked unchanged, or the reader asking "is he recruiting
   today" gets an empty report because nothing changed since yesterday.
5. **Keyword rules are evidence, not judgement.** Every recruiting entry carries its
   matched context, so a human can reject a false positive in one glance. The skill never
   decides that a group is *not* recruiting — only that no signal was detected.
6. **Two cadences.** Monthly incremental runs (default) and a full baseline run when the
   monitoring list changes. The digest states which one produced it.

## 1 Triage rows

| Task type | Recognition signals | Output contract |
|---|---|---|
| **First run / baseline** | "track this professor", "watch this group", a name plus an institution | Identity card (anchored id, evidence, same-name candidates rejected) → full digest in which everything is `first seen` → a state file. Say plainly that a baseline is not a burst of activity. |
| **Incremental run** | "anything new", "since last month", "run the radar again" | Digest over the diff: recruiting pages (always listed while live) → new work in the last 180 days → other signals → first-seen backfill → health line. Zero new items is a valid, expected result and must be stated as such. |
| **Recruiting question** | "is this lab hiring", "can I apply", "does he take PhD students" | The recruiting section alone, with role, confidence and matched context. `weak` (nav-only "Join Us") is reported as "not counted as recruiting" rather than dropped. Answer "not detected ≠ not recruiting" explicitly. |
| **Change monitoring** | "had changed since last time", a diff request | Per-page comparison against stored hashes: changed / unchanged, plus the roles currently advertised. |
| **Adding or re-anchoring a person** | a new name, a corrected id, "that was the wrong person" | Re-anchor, re-run the baseline for that person only, and keep other persons' state intact. |

## 2 Workflow

1. **Anchor the identity.** Collect: full name, institution, homepage, ORCID, known paper
   titles. Resolve to a single author id. If two or more candidates survive, present the
   candidate list with the evidence that separates them and ask — do not pick.
2. **Choose the page set.** The person's own homepage and the group's `Join us` /
   `positions` page. These are the only sources of the recruiting signal.
3. **Choose the work source.** Built-in fetchers (OpenAlex / ORCID / arXiv) or
   `works_file` with a pre-fetched JSON list — for example output from
   `aminer-academic-search` when an AMiner key is available, which is the better index
   for Chinese-language venues. The radar dedups and diffs identically either way.
4. **Run.** First run writes the baseline; later runs diff against it. The same command
   both times.
5. **Read the digest, then verify the recruiting entries by hand.** Open every
   `confirmed` / `probable` link. The rule layer cannot tell a lab vacancy from a
   university-wide hiring portal.

## 3 Output contract

`radar_digest.md` — five sections in fixed order:

1. **The group is recruiting** — role, priority, changed/unchanged, link, matched
   context, page excerpt. Weak matches collapse into one line.
2. **Recent publications (last 180 days)**
3. **Other opportunity signals** — calls for papers, grants, deadlines. Explicitly *not*
   recruiting.
4. **First-seen only** — historical backfill, labelled as such.
5. **Monitoring health** — counts, the `first_seen` vs `published` distinction, coverage
   caveats.

`radar_result.json` — machine-readable: `new_works`, `opportunities_recruiting`,
`opportunities_other`, `counts`, `lang`. Role values are canonical keys
(`postdoc` / `phd` / `masters` / `ra` / `intern` / `visiting` / `faculty`) with rendered
`roles_display` alongside.

`state.json` — the baseline: per-work aliases with `first_seen`, and per-page hash,
category, roles and `last_seen`. Never hand-edit; never commit.

## 4 Running it

```bash
# No key is required. The skill is standard library only.
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing (optional: enables AMiner-backed works_file)" || echo "AMINER_API_KEY exists"
```

```bash
cd skills/talent-radar/scripts

# 1) verify the skill itself (offline, 76 assertions)
python3 selfcheck.py --out /tmp/selfcheck_report.json

# 2) first run — establishes the baseline
python3 radar.py \
  --config ../assets/radar_config.example.json \
  --state  ./state.json \
  --out    ./out

# 3) later runs — same command, now incremental
python3 radar.py --config ../assets/radar_config.example.json \
  --state ./state.json --out ./out

# English digest instead of Chinese
python3 radar.py --config ../assets/radar_config.example.json \
  --state ./state.json --out ./out --lang en

# Or generate a digest from a fixture, with no network at all
python3 radar.py --config ../assets/radar_config.example.json \
  --state ./state_fixture.json --out ./out_fixture \
  --offline-fixture ../assets/offline_fixture.example.json
```

By default `selfcheck.py` writes its report back to `assets/selfcheck_report.json` (refreshing the versioned snapshot); pass `--out <path>` to verify without touching the repo.

Config fields per person: `orcid`, `openalex`, `arxiv_author`, `works_file`,
`positions_urls`. Top level: `mailto` (polite pool), `lookback_days`, `lang`.

Three things about the example config:

- `positions_urls` is empty there on purpose. It is the only source of the recruiting
  signal, so fill in the person's homepage and the group's `Join us` / positions page.
- `works_file` takes a JSON list of works (shape:
  `assets/works_from_aminer.example.json`) and is resolved from the **current working
  directory**, not from the config file's directory. Running from `scripts/`, the path
  is `../assets/works_from_aminer.example.json`. A missing file stops the run and prints
  the resolved path — silently skipping it would understate coverage.
- Sources are fetched independently. One that 404s, rate-limits, or times out is listed
  under "Monitoring health" as a failed source and the rest of the run continues.

## 5 Run constraints

- **Never present a name search as an anchored identity.** If only a name is available,
  say so and list the candidates.
- **`first_seen` is not `published`.** A baseline run lists the backlog; phrase it as
  "first recorded", never "newly published".
- **Recruiting entries are leads, not verdicts.** Always point the user at the link, and
  state that a keyword match cannot establish who is hiring.
- **Respect the rate limits** in `references/data_sources.md`. arXiv is 3 s per request;
  OpenAlex's free tier can be exhausted on a shared IP — when it 429s, say so instead of
  returning a thin digest as if it were complete.
- **Never fabricate a work, a date or a venue.** If a field is missing, leave it empty.
- **Do not rank or score people.** No h-index leagues, no "top scholar" claims.

## 6 File map

```
skills/talent-radar/
├── SKILL.md / SKILL.zh.md      this file, two languages
├── scripts/
│   ├── core.py                 identity keys, alias union-find dedup, opportunity rules, polite HTTP
│   ├── radar.py                fetchers, state diff, bilingual digest
│   └── selfcheck.py            offline suite, 76 assertions, writes assets/selfcheck_report.json
├── references/
│   ├── data_sources.md         each source's real coverage, limits, and why works_file exists
│   ├── opportunity_rules.md    the recruiting rules, the failures behind them, and their limits
│   └── verification.md         what is asserted, what is not, and why
└── assets/
    ├── radar_config.example.json        config skeleton; positions_urls empty on purpose
    ├── offline_fixture.example.json     full fixture for a no-network digest
    ├── works_from_aminer.example.json   shape of a prefetched works_file
    └── selfcheck_report.json            versioned evidence snapshot, not a run artifact
```

## 7 Known limits

- Recruiting detection is keyword rules, not classification: it cannot attribute a page
  to a person, read a JS-rendered site, or extract position counts.
- `not detected ≠ not recruiting`. Stated in the digest and here.
- OpenAlex / ORCID / arXiv do not cover Chinese-language venues; use `works_file` with
  an AMiner-backed export.
- The digest is a monitoring artifact, not an evaluation. It deliberately carries no
  citation counts, h-index or ranking.
