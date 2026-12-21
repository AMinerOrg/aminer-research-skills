# Skill Catalog

[← Back to README](README.en.md) · [中文](SKILLS.md)

`skills/` currently contains the following 32 triggerable skills. Click a skill name for the full skill definition. The first 8 are research workflow skills, available online in the AMiner web app; the rest target local agents and are grouped by research stage.

**Contents**:

- [Research workflows (available online in the web app)](#research-workflows-available-online-in-the-web-app)
- [Search and discovery](#search-and-discovery)
- [Reading and organizing](#reading-and-organizing)
- [Research reports](#research-reports)
- [Manuscript coverage checks](#manuscript-coverage-checks)
- [Explainable AI Text Detection](#explainable-ai-text-detection)
- [Citation checking](#citation-checking)
- [Workflow support](#workflow-support)
- [Choosing between similar skills](#choosing-between-similar-skills)
- [Design principles](#design-principles)

## Research workflows (available online in the web app)

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`aminer-paper-writing`](skills/aminer-paper-writing/SKILL.md) | Manuscript writing and revision: drafting from scratch with real citations, simulated review before submission, item-by-item responses to real reviewer comments | "write the Related Work with real citations", "respond to each reviewer comment" | Required; free-first | Stable |
| [`aminer-paper-deep-reading`](skills/aminer-paper-deep-reading/SKILL.md) | In-depth paper reading: structured close reading, sentence-by-sentence translation, reproduction-grade protocol audits; also cross-literature parameter tables and locating papers from vague descriptions | "deep-read this paper", "what is the typical value of X" | Required; free-first | Stable |
| [`aminer-experiment-to-paper`](skills/aminer-experiment-to-paper/SKILL.md) | Experiment analysis and results writing: debugging code and experiment designs, verifying method provenance, turning results into paper prose | "my experiment cannot reproduce the reported baseline, help me debug" | Required; free-first | Stable |
| [`aminer-grant-application`](skills/aminer-grant-application/SKILL.md) | Grant proposal writing: extract requirements from the guideline, distill the scientific question, draft section by section, run a novelty check, simulate the expert panel review | "extract the application requirements from this guideline", "review my proposal as an expert panel" | Required; free-first | Stable |
| [`aminer-topic-selection`](skills/aminer-topic-selection/SKILL.md) | Topic selection: assess the level of competition, run a novelty check, compare candidate topics, settle on one, and deliver an initial reading list with a proposal skeleton | "is this direction still worth pursuing", "give me a few candidate topics" | Required; free-first | Stable |
| [`aminer-advisor-selection`](skills/aminer-advisor-selection/SKILL.md) | Advisor selection: enumerate a department's advisors, build profiles, compare, assess fit, and draft contact emails with reply follow-up | "list the advisors in this department", "advisor A or B" | Required; per-advisor `person_detail` ¥1.00/call — converge on free APIs before pulling details | Stable |
| [`aminer-thesis-writing`](skills/aminer-thesis-writing/SKILL.md) | Thesis: proposal to defense: literature scan and novelty check, section-by-section drafting against the school template, working through advisor and committee comments, format compliance, defense materials | "do the literature scan for my proposal", "work through my advisor's comments" | Required; free-first | Stable |
| [`aminer-patent-tech-intelligence`](skills/aminer-patent-tech-intelligence/SKILL.md) | Patents and technology intelligence: technology survey reports, benchmark studies, URS/SOP documents; prior-art retrieval (strict filing-date cutoff), claims and disclosure drafting, responses to office actions | "produce a technology survey of X", "retrieve prior art published before this date" | Required; free-first; watch `person_detail` unit price in bulk screening | Stable |

**Example prompts**:

- Manuscript writing and revision (`aminer-paper-writing`): Write the Related Work section for this manuscript with real retrieved citations behind every claim, then simulate a peer review round.
- In-depth paper reading (`aminer-paper-deep-reading`): Deep-read "Attention Is All You Need": summarize the problem, method, experimental design, and key numbers, and suggest directions for further exploration.
- Experiment analysis and results writing (`aminer-experiment-to-paper`): My experiment cannot reproduce the numbers reported in this paper — help me debug it, and verify the literature basis for this metric.
- Grant proposal writing (`aminer-grant-application`): Extract the application requirements from this guideline, help me distill the scientific question and draft section by section, then review the proposal as an expert panel.
- Topic selection (`aminer-topic-selection`): Assess the level of competition in "retrieval-augmented generation for industrial defect detection" and run a novelty check on the topic.
- Advisor selection (`aminer-advisor-selection`): List the doctoral advisors of a university's CS department, build a profile for each advisor, and compare the top three.
- Thesis: proposal to defense (`aminer-thesis-writing`): Do the literature scan and novelty check for my thesis proposal, then work through my advisor's comments on Chapter 2 one by one.
- Patents and technology intelligence (`aminer-patent-tech-intelligence`): Produce a technology survey of solid-state electrolytes, and retrieve the closest prior art published before this filing date.

## Search and discovery

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`aminer-free-academic`](skills/aminer-free-academic/SKILL.md) | Zero-cost lookup of papers, institutions, venues, and patents via 7 free APIs (person lookups: `aminer-academic-search`) | "find this paper by title", "what is the canonical name of this institution" | Free APIs, token still required | Stable |
| [`aminer-academic-search`](skills/aminer-academic-search/SKILL.md) | Full academic data queries across papers, scholars, institutions, venues, and patents, structured experiment retrieval, and person lookup (same-name disambiguation, evidence-backed profile cards, batch profile lists exported to a table, experts matching a direction plus constraints, paper-author lookup) (30 APIs) | "build a full scholar profile", "look up this person for me", "return the Experiment JSON" | Required; some APIs billed; person lookup about ¥0.05 per person, deep fields billed per module; experiment retrieval ¥0.10/call | Stable |
| [`aminer-daily-paper`](skills/aminer-daily-paper/SKILL.md) | Personalized paper recommendations by topic, scholar profile, or author | "recommend 8 recent highly-cited papers on X" | Required | Stable |
| [`aminer-deep-search`](skills/aminer-deep-search/SKILL.md) | Collect hundreds of candidate papers for a survey: multi-round search, deduplication, citation snowballing | "collect 200 candidate papers for a survey" | Required | Stable |
| [`sota-finder`](skills/sota-finder/SKILL.md) | Find the current or historical best result (SOTA) on a task, split incomparable scopes, build a sourced leaderboard | "what is the current SOTA on X" | Optional; only for AMiner enrichment | Stable |
| [`aminer-panel-matcher`](skills/aminer-panel-matcher/SKILL.md) | Reviewer matching: five-piece set per candidate (fit by specific part / supporting works / potential recusals / self-disclosure items / alternates), two-tier conflicts, pairwise recusal matrix for panels | "find 5 reviewers for this paper", "assemble a conflict-free expert panel" | Requires a model API key (`GLM_API_KEY`) and an AMiner token; about ¥0.4 per AMiner run (20-candidate pool) | Preview |
| [`search-result-ranker`](skills/search-result-ranker/SKILL.md) | Rank, filter, and deduplicate supplied candidates into top-K recommendations | "recommend the top 5 search results", "filter candidates by license and budget" | No API key required | Beta |
| [`talent-radar`](skills/talent-radar/SKILL.md) | Scholar activity radar: incremental tracking anchored on one person or group (new works, cross-source dedup, first-seen vs publication date), plus recruiting detection (recruiting / call / deadline-only, with role and confidence) | "what has this professor published lately", "is this lab recruiting right now", "what changed since last time" | Optional; runs without a token (OpenAlex / ORCID / arXiv direct) | Preview |

**Example prompts**:

- Quick paper lookup (`aminer-free-academic`): Find 10 recent papers on long-context language models. Return the title, year, venue, citation count, and URL.
- Investigate a scholar or topic (`aminer-academic-search`): Build a research profile for Andrew Ng, including interests, representative papers, collaborators, and recent work.
- Retrieve structured experiments (`aminer-academic-search`): Return the original Experiment JSON for this paper, filtered by method and dataset name.
- Get a focused reading list (`aminer-daily-paper`): Recommend 8 papers on tool-using multimodal agents, prioritizing recent and highly cited work.
- Collect literature for a survey (`aminer-deep-search`): Collect 200 candidate papers on retrieval-augmented generation, expand from strong seed papers, remove duplicates, and export the bibliography.
- Find SOTA and build a leaderboard (`sota-finder`): Find the current DocVQA SOTA, separate incompatible evaluation scopes, and return a sourced leaderboard with the standard artifact bundle.
- Look people up and build profiles (`aminer-academic-search`): Find Li Ming, who works on computer vision — list the same-name candidates first, then build a profile card; then profile these 10 people as well and export a table.
- Find reviewers for a manuscript (`aminer-panel-matcher`): Find 5 reviewers for this perovskite solar cell paper, listing the method points each is fit to judge, a supporting paper, conflicts with the authors, and an alternate.
- Rank retrieved results (`search-result-ranker`): Rank these paper candidates by relevance to my research question, remove duplicates, and recommend the top 5 with reasons.
- Track a scholar and their hiring (`talent-radar`): watch this professor and tell me what is new since I last looked, and whether the group is taking PhD students right now.

## Reading and organizing

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`aminer-pdf-ocr`](skills/aminer-pdf-ocr/SKILL.md) | Convert a paper PDF to full-text Markdown and extract experiment methods, datasets, and metrics | "convert this PDF to Markdown" | Required | Stable |
| [`aminer-exp-extraction`](skills/aminer-exp-extraction/SKILL.md) | Extract experiment methods, datasets, metrics, and key results from paper Markdown as JSON | "extract methods / datasets / metrics from this paper's Markdown" | Requires `BIGMODEL_API_KEY`; no AMiner token | Stable |
| [`scientific-taxonomy`](skills/scientific-taxonomy/SKILL.md) | Organize a batch of papers into a clear hierarchical taxonomy (Markdown) from titles and abstracts | "organize these papers into a coherent taxonomy" | Optional; only when AMiner fills missing metadata | Stable |
| [`paper-source-trace`](skills/paper-source-trace/SKILL.md) | Trace a paper's claims to their citation sources, explain citation intent, and generate citation maps | "trace key claims to their sources" | Optional; only for AMiner enrichment | Stable |
| [`paper-reference-extraction`](skills/paper-reference-extraction/SKILL.md) | Turn a paper's reference list into text-grounded structured records (title, authors, year, venue, DOI / arXiv), locate every in-text citation, flag uncited and duplicate entries, and export JSON / BibTeX / Markdown | "extract the references of this paper", "convert the bibliography to BibTeX" | Not required; runs locally | Beta |
| [`paper-insight-classification`](skills/paper-insight-classification/SKILL.md) | Evaluate how much a paper adds beyond its cited references (InsightEval): classify sentences as context / citation / opinion, score opinion sentences on depth / breadth / height, and build a paper-level insight report | "evaluate the insight of this paper", "extract and classify the opinion sentences" | Not required; optional evidence lookup uses free scholarly APIs (network) | Beta |

**Example prompts**:

- Parse a PDF and extract experiments (`aminer-pdf-ocr`): OCR this paper PDF, convert it to Markdown, and extract the experiment methods, datasets, and metrics as JSON.
- Extract experiments from Markdown (`aminer-exp-extraction`): Read this paper's Markdown file and extract the experiment methods, datasets, metrics, and key results as one JSON file.
- Organize a paper collection (`scientific-taxonomy`): Group these paper titles and abstracts into a coherent hierarchical taxonomy and save it as taxonomy.md.
- Trace a paper's sources (`paper-source-trace`): Analyze this PDF. Trace each key claim to its citation context and source, explain the citation intent, and generate the Markdown, JSON, SVG, and HTML outputs.
- Structure a reference list (`paper-reference-extraction`): Extract all references of this paper as structured records, flag uncited and duplicate entries, and export a BibTeX file.
- Evaluate a paper's insight (`paper-insight-classification`): Classify the sentences of this survey, score its opinion sentences against the references they cite on depth, breadth and height, and give me an insight report.

## Research reports

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`deep-research`](skills/deep-research/SKILL.md) | Write a cited research report where every claim traces back to an evidence ledger | "research the X industry and write a cited report" | Required; free-first, billed APIs capped (¥20 hard stop) | Stable |
| [`aminer-contribution-dossier`](skills/aminer-contribution-dossier/SKILL.md) | Research contribution evidence dossier: five evidence dimensions (research content / individual contribution / reliability & reuse / collaboration & mentorship / task fit), four-grade evidence levels, dual-caliber numbers; scoreless by design | "survey this scholar for me", "generate a contribution dossier for X", "evaluate this scholar's individual contribution" | Requires AMINER_API_KEY; ≈¥12 per dossier live-verified, missing the partition / forward-citation blocks (B2/B3/B4) | Beta |
| [`surveying-paper-benchmarks`](skills/surveying-paper-benchmarks/SKILL.md) | Survey datasets and benchmarks involved in research papers, separate experiments from other uses or mentions, count papers by family and variant, and resume incrementally | "which benchmarks are involved in these papers", "count dataset usage in this field" | Optional; only for AMiner discovery; no additional model key | Beta |

**Example prompts**:

- Produce a sourced research report (`deep-research`): Research the Chinese LLM industry and write a cited report with an evidence ledger backing every claim.
- Generate a contribution dossier (`aminer-contribution-dossier`): Generate a research contribution evidence dossier for Juanzi Li at Tsinghua for a talent review, with every inference tagged with its evidence.
- Inventory involved datasets (`surveying-paper-benchmarks`): Survey datasets and benchmarks involved in RAG research papers from ACL Main and Findings in 2024–2025. Separate experiments from other uses or mentions, count papers by family and variant, and disclose coverage gaps.

## Manuscript coverage checks

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`baseline-finder`](skills/baseline-finder/SKILL.md) | Check a paper's experiments and citations against each other to find baselines it should have compared but didn't | "what baselines may be missing" | Model API key and AMiner token required; some API calls billed; GROBID for PDF mode | Preview |
| [`related-work-audit`](skills/related-work-audit/SKILL.md) | Check a manuscript and its bibliography for potentially missing related work using AMiner evidence | "which important related work may be missing" | Model API key and AMiner token required; some API calls billed; GROBID for PDF mode | Preview |

**Example prompts**:

- Check experimental baseline coverage (`baseline-finder`): Check whether this paper may be missing direct experimental baselines, and separate evidence-backed comparisons from leads that need author verification.
- Check related-work coverage (`related-work-audit`): Check a paper for missing task, method, dataset, or evaluation precedents and explain each manuscript-specific relationship.

## Explainable AI Text Detection

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`explainable-ai-detection`](skills/explainable-ai-detection/SKILL.md) | Submit English text in chat for local CPU scoring and contextual review by the main agent. Get a read-only report comparing both scores | "explain the AI score for my abstract", "set up DetectorScope locally" | No additional API key; internet required for initial setup | Beta |

**Example prompts**:

- Explainable AI Text Detection (`explainable-ai-detection`): Check the attached English abstract, review the evidence and compare the original and adjusted scores.

The adjusted score simulates removing clear mismatches and is uncalibrated. Neither score measures the percentage of words written by AI or establishes authorship.

## Citation checking

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`pdf-citation-verifier`](skills/pdf-citation-verifier/SKILL.md) | Verify every reference in a paper PDF actually exists; flag fabricated citations | "are the references in this PDF fabricated" | Required | Stable |
| [`structured-reference-audit`](skills/structured-reference-audit/SKILL.md) | Conservative reference audit: parse the PDF into a ledger, resolve each entry; "unresolved" is not "fabricated" | "conservatively audit the references" | AMiner resolution needs a token; GROBID or TEI required | Stable |
| [`citation-faithfulness`](skills/citation-faithfulness/SKILL.md) | Check each in-text citation actually supports the claim, catching distortions of the cited source | "does citation [12] actually support this claim" | No AMiner token; web access required | Stable |

**Example prompts**:

- Detect fabricated references (`pdf-citation-verifier`): Check every reference in this paper PDF and flag entries that are missing, suspicious, or need manual review.
- Audit parsed bibliography entries conservatively (`structured-reference-audit`): Parse this PDF into a reference ledger, then resolve each eligible reference through AMiner without treating an unresolved match as fabrication.
- Check citation faithfulness (`citation-faithfulness`): For each in-text citation in this paper, retrieve the cited source and determine whether the surrounding claim is supported by the original text.

## Workflow support

| Skill | Purpose | Triggers | Token | Status |
| --- | --- | --- | --- | --- |
| [`experience-to-skill`](skills/experience-to-skill/SKILL.md) | Extract, reuse, and maintain scoped workflows, state transitions, and recovery rules from execution evidence | "remember this workflow", "use previous experience to continue this task" | No API key required | Beta |

**Example prompts**:

- Learn and reuse experience (`experience-to-skill`): Turn the successful upload steps and recovery actions into rules, save them in this project's experience store, and reuse them for the next upload.

## Choosing between similar skills

| Your need | Use | Not |
|---|---|---|
| A single-step lookup of papers, institutions, venues, or patents, at zero cost | `aminer-free-academic` | `aminer-academic-search` (only for full abstracts, citation relations, person lookups, or combined workflows) |
| A list of hundreds of candidate papers, without a report | `aminer-deep-search` | `deep-research` |
| Which datasets and benchmarks research papers involve, with experiments counted separately from other uses or mentions | `surveying-paper-benchmarks` | `sota-finder` (scores and rankings), `baseline-finder` (missing manuscript baselines), `aminer-deep-search` (bibliography only) |
| A cited research report backed by an evidence ledger | `deep-research` | `aminer-deep-search` |
| A few personalized reading recommendations | `aminer-daily-paper` | `aminer-deep-search` |
| A direct verdict on whether references exist | `pdf-citation-verifier` | `structured-reference-audit` |
| A conservative reference audit where "unresolved" is not "fabricated" | `structured-reference-audit` | `pdf-citation-verifier` |
| Whether a citation faithfully represents the cited source | `citation-faithfulness` | `pdf-citation-verifier` |
| Tracing claims to sources and citation intent, with a citation map | `paper-source-trace` | `citation-faithfulness` |
| Turn a reference list into structured data or BibTeX, without judging whether entries exist | `paper-reference-extraction` | `pdf-citation-verifier` (it judges whether references exist) |
| How much a paper adds beyond its cited references (insight gain) | `paper-insight-classification` | `citation-faithfulness` (it checks whether a citation is supported by its source) |
| Audit potentially missing direct experimental baselines | `baseline-finder` | `aminer-deep-search` (it gathers candidate papers; it does not assess baseline coverage) |
| Audit potentially missing related work in a specific manuscript | `related-work-audit` | `aminer-deep-search` (it gathers papers; it does not compare them with the manuscript bibliography) |
| Analyze an English passage's AI score and features locally | `explainable-ai-detection` | `aminer-pdf-ocr` (extracts text from PDFs; run OCR first for scans) |
| Rank, filter, and deduplicate candidates already retrieved | `search-result-ranker` | `aminer-deep-search` (collects the candidate papers first) |
| Save and reuse project execution experience | `experience-to-skill` | `search-result-ranker` (organizes search results) |
| Convert a PDF to full-text Markdown | `aminer-pdf-ocr` | `aminer-exp-extraction` (only when the input is already Markdown) |
| Systematically survey or formally evaluate a scholar (scholar survey, five-dimension evidence dossier, due-diligence material) | `aminer-contribution-dossier` | `aminer-advisor-selection` (advisor-picking application scenario), `aminer-academic-search` (general profile queries; no evidence grading or compliance filtering) |
| Pick an advisor for graduate study, draft outreach emails, follow up replies | `aminer-advisor-selection` | `aminer-contribution-dossier` (the formal dossier artifact for talent review) |
| Look up a person or a list of people and build profiles | `aminer-academic-search` | `aminer-advisor-selection` (only when choosing an advisor to apply to, or running the application process), `aminer-contribution-dossier` (systematic surveys and formal five-dimension dossiers) |
| Find reviewers for a manuscript and check conflicts with its authors | `aminer-panel-matcher` | `aminer-academic-search` (it builds profiles and runs no recusal checks) |
| Track one scholar over time, or judge whether a group is hiring | `talent-radar` | `aminer-academic-search` (one-shot lookup, no diff, does not read careers pages), `aminer-advisor-selection` (one-shot advisor profiles) |

## Design principles

Every skill in this repository follows these principles:

1. **Citation-integrity red line**: only write what was actually retrieved — say "not found" rather than fabricating; every result carries a three-state marker (verified / uncertain / not found).
2. **Academic data first**: queries about papers, scholars, institutions, venues, or patents go through the AMiner Open Platform first; free endpoints first, billed calls estimated before execution.
3. **Triage before action**: similar-looking requests are different task types; classify first, then follow the output contract for that type.
4. **Complete first answer**: the first reply delivers the full artifact for the request type instead of relying on clarifying questions.
5. **Fail loudly**: zero-output silent failures never happen; failures keep the submitted materials, and resending the same message resumes from the breakpoint.
6. **Deliveries carry next steps**: every delivery ends with continuations — dimensions, todos, or the next section.
7. **Parse and echo constraints**: word counts, item counts, year windows, and templates written into an instruction are acceptance criteria; parse and echo them before writing, and state any unfilled quota.
8. **Cross-session state**: returning to the same manuscript, project, or list weeks later is normal; continue incrementally instead of rewriting from scratch.
9. **Artifacts over hearsay**: guide users to paste their real materials (drafts, data, comments, templates) — judge by what was pasted, not what was said.
