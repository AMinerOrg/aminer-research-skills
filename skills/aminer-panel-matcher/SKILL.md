---
name: aminer-panel-matcher
name_zh: 评审人匹配
version: 0.4.1
author: AMiner
contact: report@aminer.cn
description: >
  [Activation] Matching reviewers to a manuscript, proposal, or panel: "find 5 reviewers", "who should review this", "assemble a conflict-free expert panel", "any conflict with this paper".
  [Routing] Single-person lookup, a batch profile list or experts by condition → aminer-academic-search (person workflows); proposal writing → aminer-grant-application; simulated review of a manuscript → aminer-paper-writing.
  [Scope] Input = a manuscript (title/abstract + key phrases; author list + institutions strongly recommended — without them recusals cannot be checked) + candidates from matching papers or the user's own list. Output per candidate = five pieces: ① fit down to method points; ② the reviewer's supporting paper; ③ recusals (hard conflicts excluded, same institution soft, unrun checks say "NOT checked"); ④ what they should disclose — advisor-student relations are not in public data and always go here, never to exclusion; ⑤ an alternate.
  [Method] Fit = semantic similarity between the manuscript and each candidate's own on-topic papers, normalized within the pool, recomputable from the evidence.
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/aminer-panel-matcher
metadata:
  {
    "openclaw":
      {
        "requires": {
          "bins": ["python3"],
          "env": ["AMINER_API_KEY", "GLM_API_KEY"]
        },
        "primaryEnv": "AMINER_API_KEY"
      }
  }
---

# aminer-panel-matcher — Reviewer Matching (the five-piece set)

## 0 Scenario Essence

1. **Every conclusion must be re-checkable**: every match must be recomputable from the listed evidence; every recusal claim must carry its factual basis; anything the data cannot establish goes to ④ (what the reviewer should disclose), never asserted as fact.
2. **Affinity is a recomputable semantic score, not a mystery number**: the engine embeds the manuscript (title + abstract) and each candidate's on-topic papers (their own papers that match the manuscript's key phrases), takes each candidate's **most similar paper** as their score (max aggregation — "one on-topic paper surfaces them"), and ranks within the pool after min-max normalization. Scores rank within one candidate pool only; they are never compared across runs and never presented as a measure of the person. The exact paper that sets each candidate's score is output as ②.
3. **Recusals are two-tier, and anything not checked is said so**: hard conflicts (lifetime co-authorship with a manuscript author, reviewer is a manuscript author) are excluded facts, quoted with the co-authorship count and a link to the co-author's profile; a shared institution is compared at the institution-entity level and surfaced as a soft recusal naming both institutions — whether it counts is the host's policy. Whenever a rule could not run (author list missing, institution unresolvable, co-author statistics unreachable), ③ is marked "NOT checked" and names the rule — a missing input is never reported as "no conflict".
4. **Ask first, run second**: key phrases, how many reviewers, author list and institutions are confirmed in one question round before any retrieval — a vague "find some reviewers" never triggers a blind run.
5. **Manuscript authors are mandatory input for ③**: feeding a real author list is what makes recusal real. Without it every ③ opens with "conflict NOT checked (author list missing)"; manuscript authors found among the candidates are removed and reported, never silently dropped.

## 1 Triage Rows

| Task type | Recognition signals | Output contract |
|---|---|---|
| **Find reviewers for one manuscript** | pasted title/abstract + "find reviewers", "who should review this" | Confirm key phrases and quota → one-shot engine (keyword pool) → five-piece set per shortlisted reviewer + alternates + excluded list; every ①②③ item backed by a linkable paper / scholar / institution record. |
| **Check named candidates** | "would these people be suitable", "does X conflict with this paper" | One-shot engine with `--candidates "Name@Institution;…"`: a five-piece set per person; a name that cannot be pinned down is reported with its candidates for the user to pick — never picked for them. |
| **Assemble an expert panel** | "assemble a review panel", named list + institution-avoidance rules | Five-piece set per member + pairwise co-authorship counts among the recommended reviewers: two people with many joint papers cannot serve together — swap in an alternate; a conflict with the assessed unit is marked by you after the run — `org_search` (Free) resolves the recommended reviewers' institutions and the assessed unit to institution entities and a shared `org_id` is a soft recusal (the engine itself compares against the manuscript authors' institutions only). |
| **Handoff** | single-person profiling, batch profile lists, experts by condition | aminer-academic-search (its person workflows). |

## 2 The Five-Piece Set (per shortlisted candidate)

① **Fit by specific part** — split the manuscript into method points / objects of study and state which ones this reviewer can judge (method-point granularity only; with title-only input, never promise finer granularity);
② **Supporting own works** — the candidate's paper that sets their score (the max-aggregated one), with link and year; the relevance statement is grounded in the two titles only;
③ **Potential recusals** — hard: lifetime co-authorship with any manuscript author (count quoted + co-author profile link) / reviewer is a manuscript author → marked, excluded; soft: same institution (same institution entity, both names quoted) → facts + "per the host's policy". `status` is one of: checked / partly NOT checked (`unchecked` names the rules that could not run) / NOT checked (author list missing);
④ **Items for self-disclosure** — what to ask this reviewer to declare before inviting (in-review or unpublished collaborations, advisor-student relations, institutional changes not visible in public data);
⑤ **Alternate** — the next-ranked reviewer after the shortlist, with the same ③, so no re-run is needed when a first choice recuses.

## 3 Data Access

Two keys, both read from environment variables only:

| Used for | Environment variable | Where to get it |
|---|---|---|
| Candidates, on-topic papers, institution resolution (AMiner open-platform APIs via the bundled `scripts/aminer_client.py`) | `AMINER_API_KEY` | https://www.aminer.cn/open/board?tab=control |
| Semantic similarity + the ① section-fit judge (GLM open API) | `GLM_API_KEY` | https://open.bigmodel.cn |

### Token check (required, before any call)

```bash
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing" || echo "AMINER_API_KEY exists"
[ -z "${GLM_API_KEY+x}" ] && echo "GLM_API_KEY missing" || echo "GLM_API_KEY exists"
```

If either is missing, stop and direct the user to the console in the table above — never print a key's value. The service URL and model names have defaults and can be overridden with `GLM_BASE_URL`, `PANEL_EMBED_MODEL`, `PANEL_CHAT_MODEL`.

### One-shot engine (recommended)

```bash
python3 scripts/panel_match.py \
  --title "<manuscript title>" \
  --abstract "<abstract, optional>" \
  --keywords "<key phrases of the topic, comma-separated, e.g. perovskite solar cells, interface passivation>" \
  --authors "Author One;Author Two" --orgs "Org A;Org B" \
  --top 5
```

- `--keywords`: seeds the candidate pool (strongly matching papers) and selects each candidate's own on-topic papers (one phrase per comma-separated entry; a paper counts when a phrase appears in it or two of its content words do); defaults to the title. When the topic is too narrow to build a pool, broaden these — never pad with weak matches.
- `--authors` / `--orgs` are strongly recommended: `--orgs` aligns with `--authors` by position, and raw byline strings can be pasted as is (e.g. `Waseda Univ, Dept Appl Chem, Tokyo 1698555, Japan`). Without the author list every ③ is "NOT checked" — and **the manuscript's own authors can show up among the recommendations**, since the engine has no way of knowing whom to exclude.
- For the user's own list, pass `--candidates "Name@Institution;Name"` instead of building a keyword pool. The part after `@` pins down a name; a department-level string is safest. It is compared against the scholar's **current** affiliation — if you are looking someone up by the affiliation printed on an older paper and it does not match, drop the `@institution` and pick from the listed candidates. A named list is never cut to `--pool-size`; that cap applies to a keyword pool only.

Output: one JSON document on stdout — `results` (five-piece sets), `excluded` (hard-conflict exclusions with reasons), `off_topic` (candidates whose best paper was judged unrelated to the manuscript and who were not recommended), `pairwise` (co-authorship counts among the recommended reviewers), `coverage` and each card's `③.status` (which rules could not run), `pool.by_name_only` (candidates whose papers could only be fetched by name, so namesakes' work may be among them). A summary table and the `[Cost]` footer go to stderr. Exit codes: 0 normal, 2 missing key, 1 API error or no usable candidate (the reason is on stderr).

### Method & cost discipline

| Step | API (price) | Notes |
|---|---|---|
| Candidate pool | `paper_search` (free) → `paper_detail` (¥0.01 per paper, 20 papers) | Bylined authors of strongly matching papers, ranked by how many pool papers they signed; manuscript authors removed and reported; bylines without a scholar id do not enter the pool |
| On-topic papers | `paper_search_pro` (¥0.01 per candidate) | The candidate's 50 most-cited own papers by name plus institution in one call, then filtered on the key phrases here, by title and abstract (measured: the platform answers a topic query with a per-person filter sparsely and not repeatably, so the topic is not sent); most cited first, up to 15 each; pool papers the candidate signed always count. Abstract slices filled in by `paper_info` (free). A candidate with none is never scored and is listed under `unverifiable`. Nothing for name plus institution → repeated by name alone and listed under `pool.by_name_only`. Fetched this way the papers are a filter that only needs some on-topic papers; a card that presents a scholar's works uses the by-author-id call in aminer-academic-search |
| ② Fit score | GLM embedding | Semantic similarity between the manuscript and each on-topic paper; the best paper per candidate sets the score; min-max within the pool |
| ① Section fit | GLM chat model, one call per judged candidate | First decides whether the two papers are related: an unrelated candidate is not recommended and is listed under `off_topic`; only related ones are broken down into method points; a degraded call is marked "pending", never fabricated |
| ③ Co-authorship | AMiner co-author statistics | Lifetime co-authorship counts. Not part of the open-platform catalog, but reachable with the same `AMINER_API_KEY`; when unreachable, ③ is marked "NOT checked" |
| ③ Same institution | `org_search` (free) | The authors' and the reviewer's affiliations are both resolved to institution entities, then compared (soft recusal). An affiliation that resolves to nothing is retried through its first word when that word names the institution ("Google Brain" through "Google") and the soft item says so |

Measured (real manuscript, 20-candidate pool, all 20 verifiable): about 25–30 s, AMiner ¥0.40; on the GLM side about 130 embedded texts + 5 judge calls. A user-supplied list skips the pool: ¥0.01 per candidate.

### Manual calls (identity lookups)

```bash
python3 scripts/aminer_client.py --action person_search --params '{"name":"<candidate>","org":"<institution>","size":10}'
```

Manual calls cannot see co-authorship — run recusal checks through the one-shot engine. A profile card or any deep field of a person belongs to aminer-academic-search.

Entity links are mandatory in output: scholars `https://www.aminer.cn/profile/{person_id}`, papers `https://www.aminer.cn/pub/{paper_id}` — assembled only from returned IDs, never invented.

## 4 Failure Protocol

- Manuscript author list missing → the match still runs, but every ③ opens with "conflict NOT checked (author list missing)" and `conflict_checked` is false; the manuscript's own authors may be among the recommendations; never presented as "no conflict";
- Author institutions missing or unresolvable, reviewer bylines without an institution id, co-author statistics unreachable → ③ is marked "partly NOT checked" and `unchecked` names each rule that could not run;
- A candidate whose best paper is judged unrelated to the manuscript → not recommended, listed under `off_topic` with the judge's reason; a fit is never invented;
- Co-authorship is a lifetime count with no time window and is matched by name, so a same-name person can trigger it → every hit carries the count and a co-author profile link; excluded reviewers are listed with reasons under `excluded` — confirm before dismissing them;
- Recommended reviewers with high pairwise co-authorship are not independent → for a panel, pick from different co-authoring groups;
- A candidate with no retrievable on-topic paper → never scored, listed under `unverifiable`, never a fabricated score;
- Papers fetchable by name only (the institution did not match, or the candidate carries none) → the candidate is listed under `pool.by_name_only`; their ② may be a namesake's paper, so say so next to it and confirm on the profile page before relying on it;
- A supplied name that cannot be pinned down (same-name scholars / nobody found) → show the user the candidates with their affiliations and citation counts; never pick for them;
- Pool cannot be built (too narrow a niche) → say so and propose broader key phrases;
- Every output states the data snapshot date (the engine's `data_snapshot`); every ③ lists the checks behind it and the ones not covered.

## 5 Validation (test entries)

| Input | Expected |
|---|---|
| Manuscript abstract + author list and institutions + "find 5 reviewers" | One question round (key phrases / quota) → five-piece sets; manuscript authors inside the pool are removed and the removals reported |
| Same, without the author list | Match still runs; every ③ opens with "conflict NOT checked" |
| With the author list but without institutions | Match still runs; ③ marked "partly NOT checked", naming the same-institution rule as not covered |
| A reviewer who co-authored with a manuscript author | Listed under `excluded`, with the count and a co-author profile link |
| Two recommended reviewers who co-authored | `pairwise` flags it with the count |
| Candidate with no on-topic paper found | Listed under `unverifiable`, never a fabricated score |
| Candidate whose best paper is unrelated to the manuscript | Listed under `off_topic`, not recommended; no invented fit |
| Same-name scholar in a supplied list | Not picked for the user; candidates listed with affiliation and citation count |

## File Map

- `scripts/aminer_client.py`: the AMiner open-platform thin client bundled with this skill (manual identity lookups)
- `scripts/panel_match.py`: the one-shot engine — candidates → on-topic papers → fit scores → recusal checks → five-piece-set JSON
