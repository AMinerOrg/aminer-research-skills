---
name: aminer-contribution-dossier
name_zh: Research Contribution Evidence Dossier
version: 0.5.0
author: AMiner
contact: report@aminer.cn
description: >
  ACTIVATION: Use when systematically evaluating or surveying a scholar's research contributions — a scholar survey (five-dimension dossier form), a research contribution evidence dossier, talent due-diligence or endorsement material, grant/talent-program evidence, or an advisor/candidate contribution assessment. Triggers: "survey this scholar for me", "do a background check on this scholar", "generate a contribution dossier for X", "evaluate this scholar's individual contribution", "talent due diligence report".
  STRUCTURE: Five dimensions — ① Research content (context) ② Individual contribution (role patterns read from author positions, never counts) ③ Result reliability & reuse (two separate columns; citations are context-only) ④ Collaboration & mentorship ⑤ Task fit (capability-element mapping; NEVER a numeric match score).
  OUTPUT: A Markdown dossier (default; convertible to a single-file HTML version per references/dossier-html-spec.md — conversion works from the existing Markdown, never re-collecting data) in a single-document formal format: no reading-notes section, no compilation notes, no appendices, no evidence-ID markers — calibers and inferences are inline parenthetical notes; explicit (inference) tags, bilingual research-direction keywords.
  ROUTING: Simple scholar metrics or representative works → aminer-free-academic / aminer-academic-search. Systematic scholar surveys and formal five-dimension evidence dossiers → this skill. Advisor-picking application scenarios (outreach emails, comparing advisors) → aminer-advisor-selection. This skill never scores matches.
  DATA: Requires AMINER_API_KEY (AMiner open-platform token). Live-verified 2026-12-01: generates the dossier's core (position trajectories, collaboration network, student inference, metrics, career, projects, patents; ≈¥12 per dossier), missing only the partition-tags and forward-citation statistic blocks (B2/B3/B4) — see references/data-interface-requirements.md.
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/aminer-contribution-dossier
metadata:
  {
    "openclaw":
      {
        "requires": {"env": ["AMINER_API_KEY"] },
        "primaryEnv": "AMINER_API_KEY"
      }
  }
---

# Research Contribution Evidence Dossier

Generates a five-dimension evidence dossier for a scholar: research content / individual contribution / reliability & reuse of results / collaboration & mentorship / fit to a given task.
Status: **Beta** — validated end-to-end on five real scholars (Fei-Fei Li, Juanzi Li, Fanjin Zhang, Jie Tang, Zhiyuan Liu); the open-API mode ran a full live pass on Fei-Fei Li (≈¥12/dossier).

Deliverable: one externally presentable Markdown dossier, formatted strictly per `references/dossier-template.md`.

## File Map

- `scripts/aminer_client.py` — thin open-platform client (same copy shipped by 8 agent-workflow skills; only SKILL_NAME differs)
- `scripts/dossier_generator.py` — collection and five-dimension computation (locate → metrics → full papers → position/collaboration/student inference; stdlib only)
- `references/dossier-template.md` — output template and writing rules (single-document final format)
- `references/dossier-html-spec.md` — Markdown ↔ HTML conversion spec and QA checks
- `references/dossier-style.css` — HTML visual baseline (letterhead header / booktabs tables / three-state evidence badges)
- `references/data-interface-requirements.md` — open-platform interface gap manifest (B1–B10)
- `evals/evals.json` — evaluation cases

---

## Mandatory Rules (violating any one means redo)

1. **Privacy caliber (top priority)**: the paper-level opt-out mechanism (refuse_pubs) has been deprecated by the platform (confirmed 2026-11-17); this skill no longer filters on it — the dossier covers the full in-database paper set, and the cover block or abstract states "no paper-level display opt-out applies" as an inline caliber note. Present platform counters and per-paper aggregates as dual calibers, never mixed. If the platform ever reintroduces any privacy/opt-out flag, filtering MUST return at the collection layer (removed from all statistics + removal counts disclosed) — non-negotiable.
2. **No match scores**: dimension ⑤ never outputs a numeric match percentage or score. Only a capability-element table with three verdicts — well-evidenced / promising-but-under-evidenced / no evidence yet — plus an evidence-gap list. Final judgment stays with the human evaluator.
3. **"No evidence yet" is not a negative verdict**: for early-career scholars it merely reflects short data accumulation (e.g., no students, no last-author structure yet); the dossier must state this explicitly (fairness principle).
4. **Read patterns, not counts**: position counts go into structured tables as evidence only; narrative paragraphs describe role shapes (e.g., "a student-first-author + supervisor-last author advisory structure"). Counts are never conclusions.
5. **Single-document final format**: the dossier contains only a cover block, an abstract, and the five body sections — no reading-notes section, no compilation notes, no appendices, no evidence register, and no 〔E-xx〕-style evidence-ID markers. Number calibers, inference tags, data gaps, and degradation notes are expressed as inline parentheticals or end-of-section notes. Evidence grading (A authoritative / B inferred-validated / C self-reported / D suppressed) remains an internal discipline only and never appears in the body.
6. **Explicit inference tags**: every conclusion that is not an authoritative record (advisor/student relations, role interpretations, stage splits) carries an inline "（推断）"/"(inferred)" tag. Known inference error modes (senior-colleague deep collaboration mislabeled as mentorship; same-name contamination) must be disclosed.
7. **Bilingual research directions**: every research keyword gets a Chinese gloss (e.g., "image captioning 图像描述生成"); person names and venue names stay in original form.
8. **No coined jargon**: plain natural phrasing; write "supervising from the last-author position", not invented terms like "gatekeeper score".
9. **Reliability and reuse are separate**: citation counts and venue partitions are "visibility context" only and must be labeled as such — they are NOT evidence of reliability or reuse. Without retraction/code/data-availability sources, write "unverified", never "no issues".
10. **Fixed number caliber**: total citations use the platform aggregate (person counter); per-paper sums run high due to duplicate records and are for internal reconciliation only.
11. **Same-name audit**: after inferring students/collaborators, spot-check entries whose institution or field clearly mismatches; remove and disclose. When a famous colleague appears in the "student" list, label it "senior-colleague collaboration — the rule cannot distinguish".
12. **No sensitive fields**: contact details (email/phone) never enter the dossier; affiliation uses the public profile field only.
13. **Mentorship lists contain only students and juniors**: the inferred-students list must exclude anyone identified as the scholar's inferred academic upstream (elders are never listed as mentees; disclose removal counts as inline or end-of-section notes). Upstream (advisor) inference counts last authors of first-author papers **only within the training window (first 10 years after first publication)** — after students become established, role-reversed papers (student last-author, scholar first-author) would otherwise misclassify students as advisors.
14. **Format conversion never re-collects (cost discipline)**: converting an existing dossier between Markdown and HTML must use the existing artifact file as the sole data source — never re-call data APIs for a scholar whose dossier already exists (paid APIs cost ¥10+ per dossier). Re-collection happens only on an explicit user instruction to regenerate. The HTML rendering spec is `references/dossier-html-spec.md` — this skill defines the conversion rules and QA checks; the client performs the rendering.

## Workflow (seven steps)

1. **Locate the scholar** — prefer a user-supplied AMiner scholar ID; otherwise `person_search` (free) by name+org. Same-name collisions are the norm (surname-first formats like "Li Fei-Fei", or "Fei Li" noise): if search is noisy, locate a landmark paper via `paper_search`, pull its full author list via `paper_info`, and lock the disambiguated ID by name+org. Verify identity (org, interests, active years) against public knowledge before proceeding.
2. **Collect data** — check the token first (if missing, generate one at the [AMiner Console](https://open.aminer.cn/open/board?tab=control) and `export AMINER_API_KEY=<token>`):

   ```bash
   [ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing" || echo "AMINER_API_KEY exists"
   ```

   Then run `scripts/dossier_generator.py` (open-platform APIs, ≈¥12 per dossier live-verified; `--limit N` for cheap debugging, `--no-figure/--no-project/--no-patent` to skip incremental blocks):

   ```bash
   # Name lookup requires --org (same-name noise); or pass a 24-hex scholar ID directly
   python3 scripts/dossier_generator.py --person "Fei-Fei Li" --org "Stanford" \
     --token "$AMINER_API_KEY" --out /tmp/dossier_data.json
   ```

   The script emits an evidence JSON (per-period position trajectory, collaborators, inferred students, keyword evolution, representative works, partition tags, compliance-removal detail), each block with provenance.

3. **Data-quality check** — confirm dual-caliber numbers are ready (platform counter vs per-paper sum); watch dirty-year removals and decode-error counts — unusually large values mean incomplete collection and must be disclosed honestly.
4. **Compute the five dimensions** — the JSON already contains all computed results. Read its `capabilities` block: missing capabilities degrade the corresponding dimensions; affected dossier sections say "unverified / not supported by data" — never fake completeness.
5. **Render per template** — strictly follow `references/dossier-template.md`. Stage splits adapt to career span (five periods when >15 years, three for early-career scholars) at natural breakpoints.
6. **Quality gate (must pass before delivery)** — same-name spot-check; dirty-year scrubbing (e.g., fpy=1923); concentration check (if an early-career scholar's citations concentrate in one survey, the dossier must say so); **format check: no 〔E-xx〕 evidence IDs, no reading-notes/compilation-notes/appendix/footer residue** (single-document format, Rule 5); **entity-link character-exact audit** — every `/profile/<id>` and `/pub/<id>` in the body must be checked character-by-character against the collected JSON (a single mistyped character silently kills the link; observed in live testing); entities without IDs get no fabricated links.
7. **Deliver** — report to the user: dossier path, compliance result (no paper-level opt-out applies), known data gaps. Inferences are appealable — state this in one spoken sentence at delivery; it does not enter the dossier body.

## Output formats (Markdown / HTML)

- Markdown is the default deliverable. When the user asks for HTML, the client renders it per `references/dossier-html-spec.md`; this skill only fixes the conversion rules and QA checks. The canonical style baseline is `references/dossier-style.css` (six components: letterhead header, booktabs tables, evidence badges, etc.) — inline it wholesale at render time; only the `:root` token layer may be adjusted.
- Conversion must be based on the scholar's **already-generated dossier file** (Markdown→HTML from the existing Markdown; HTML→Markdown likewise) — no data-API re-calls (Mandatory Rule 14).

## Data Capability Matrix (open-platform APIs, live-verified 2026-12-01)

| Capability | Support |
|---|---|
| ① Research content (keyword evolution / venues / key works) | ✅ |
| ② Individual contribution (position trajectory) | ✅ (author disambiguation ids); corresponding-author flag ❌ |
| ③ Reliability & reuse | partial: exact citations / key works ✅; partitioned publication counts ❌ (B2), big-shot citations ❌ (B3/B4) |
| ④ Collaboration & mentorship (network / student inference) | ✅; student h-index ❌ (B4) |
| ⑤ Task fit (capability-element mapping) | ✅ (mapping runs once a task description is provided) |

The remaining gaps with contracts and priorities: **`references/data-interface-requirements.md`** (v3). Until B2/B3/B4 ship, the dossier is complete except for two statistic blocks in section three (partitioned publication counts, high-impact citations); if any incremental API (stat/figure/project/patent) hits a permission or quota error, the script degrades gracefully and records it without aborting the main flow.

## Boundaries with neighboring skills

- `aminer-advisor-selection`: an application scenario (advisor shortlisting, outreach); this skill is the formal evaluation artifact with evidence grading and compliance rules.
- `aminer-academic-search`: general scholar-profile queries; carries none of the evaluation discipline (grading, compliance filtering, scoreless fitting).
- `aminer-grant-application`: writes proposals; this skill can supply evidence material but never drafts the proposal.

## Regression baseline

Re-run at least one verified case after deployment (Fei-Fei Li, person id `53f4d81cdabfaef64977b5bf`: 575 papers / h=168 / 1,302 collaborators / 41 inferred students at ≈¥12.3) to confirm the pipeline has not drifted. Verified numbers are tabulated in the appendix of `references/data-interface-requirements.md`.
