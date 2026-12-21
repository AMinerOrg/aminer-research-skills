<div align="center">
  <h1>AMiner Research Skills</h1>
  <p>
    <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-2ea44f"></a>
    <a href=".claude-plugin/marketplace.json"><img alt="Version" src="https://img.shields.io/badge/version-1.16.0-0969da"></a>
    <a href="SKILLS.en.md"><img alt="Skills" src="https://img.shields.io/badge/skills-32-0ea5e9"></a>
    <a href="INSTALL.en.md"><img alt="Install" src="https://img.shields.io/badge/install-Claude%20Code%20%7C%20Codex%20%7C%20OpenClaw-111827"></a>
    <a href="README.md"><img alt="Language" src="https://img.shields.io/badge/language-English%20%7C%20中文-1f6feb"></a>
  </p>
  <p>
    <a href="https://x.com/AMiner_Research"><img alt="X" src="https://img.shields.io/badge/X-%40AMiner__Research-000000?logo=x&logoColor=white"></a>
    <a href="https://bsky.app/profile/aminerzp.bsky.social"><img alt="Bluesky" src="https://img.shields.io/badge/Bluesky-%40aminerzp.bsky.social-0285FF?logo=bluesky&logoColor=white"></a>
    <a href="https://huggingface.co/AMinerOrg"><img alt="Hugging Face" src="https://img.shields.io/badge/Hugging%20Face-AMinerOrg-FFD21E?logo=huggingface&amp;logoColor=FFD21E"></a>
    <a href="assets/wechat-official-account-qrcode.png"><img alt="WeChat Official Account" src="https://img.shields.io/badge/WeChat-Official%20Account-07C160?logo=wechat&logoColor=white"></a>
    <a href="assets/wechat-service-account-qrcode.png"><img alt="WeChat Service Account" src="https://img.shields.io/badge/WeChat-Service%20Account-07C160?logo=wechat&logoColor=white"></a>
    <a href="https://www.xiaohongshu.com/user/profile/62947ab80000000021029ebf"><img alt="Xiaohongshu" src="https://img.shields.io/badge/Xiaohongshu-AMiner--科研搭子-FF2442?logo=xiaohongshu&logoColor=white"></a>
    <a href="https://www.weibo.com/u/1870858943"><img alt="Weibo" src="https://img.shields.io/badge/Weibo-AMiner学术头条-E6162D?logo=sinaweibo&logoColor=white"></a>
  </p>
  <p>
    <a href="https://www.aminer.cn/open/docs">AMiner Data API</a>
    · <a href="https://www.aminer.cn/">Official Website</a>
    · <a href="#use-online-research-workflow-skills">Use online</a>
    · <a href="SKILLS.en.md">Skill Catalog</a>
    · <a href="INSTALL.en.md">Installation</a>
    · <a href="README.md">中文</a>
  </p>
  <p>
    <img src="assets/readme-banner-en-v5.png" alt="AMiner Research Skills: research skills powered by real academic data" width="100%">
  </p>
  <p>
    <b>AMiner web app: Smart Search, AI Reading, Res Labs, AI2000 and more built in — visit <a href="https://www.aminer.cn">https://www.aminer.cn</a></b>
  </p>
</div>

---

`aminer-research-skills` collects reusable research skills built on AMiner academic data for the full research lifecycle, emphasizing real academic data, verifiable evidence chains, and directly usable research artifacts.

## Data queries: AMiner academic data skills

The following 2 skills query AMiner academic data directly and run in a local agent; see [Quick install](#quick-install) below. Before use, click the button on the right to open the API console, create a key with "一键生成 Token" (Generate Token), and set it as the `AMINER_API_KEY` environment variable; see the [Open Platform docs](https://www.aminer.cn/open/docs) for API details.

| Skill | What it does | API&nbsp;Console |
|---|---|:---:|
| [`aminer-free-academic`](skills/aminer-free-academic/SKILL.md) | Free lookups of papers, institutions, venues, and patents | [![Get API key](https://img.shields.io/badge/Get_API_key_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/open/board?tab=control) |
| [`aminer-academic-search`](skills/aminer-academic-search/SKILL.md) | Full academic data queries (30 APIs), including person lookup and structured experiment data | [![Get API key](https://img.shields.io/badge/Get_API_key_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/open/board?tab=control) |

## Use online: research workflow skills

The following 8 skills can be used directly in the AMiner web app: click the button on the right to open one, no installation needed. They can also be installed to a local agent, see [Installation Guide](INSTALL.en.md).

| Skill | What it does | Try&nbsp;online |
|---|---|:---:|
| **Manuscript writing and revision** | Draft with real citations, mock review, reply to reviewers | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-paper-writing) |
| **In-depth paper reading** | Close reading, line-by-line translation, reproduction audits | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-paper-deep-reading) |
| **Experiment analysis and results writing** | Debug experiments, write up results, verify methods | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-experiment-to-paper) |
| **Grant proposal writing** | Parse the call, frame the question, draft, mock review | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-grant-application) |
| **Topic selection** | Assess competition and novelty; compare topics and settle on one | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-topic-selection) |
| **Advisor selection** | Enumerate a department's advisors, build profiles, compare, draft contact emails | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-advisor-selection) |
| **Thesis: proposal to defense** | Proposal novelty check, chapter drafting, defense prep | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-thesis-writing) |
| **Patents and technology intelligence** | Tech surveys, prior-art search, claims, OA replies | [![Try online](https://img.shields.io/badge/Try_online_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-patent-tech-intelligence) |

## Local skills

The other 22 skills run in a local agent (Claude Code, Codex, OpenClaw, and others); see [Quick install](#quick-install) below. Follow the link after each category for full details and example prompts.

**Search and discovery** · [Examples and details →](SKILLS.en.md#search-and-discovery)

- [`aminer-daily-paper`](skills/aminer-daily-paper/SKILL.md): Paper recommendations by topic or scholar profile
- [`aminer-deep-search`](skills/aminer-deep-search/SKILL.md): Collect hundreds of candidate papers for a survey
- [`sota-finder`](skills/sota-finder/SKILL.md): Find SOTA results and build sourced leaderboards
- [`aminer-panel-matcher`](skills/aminer-panel-matcher/SKILL.md): Find reviewers for a manuscript with fit, supporting works, and conflicts
- [`search-result-ranker`](skills/search-result-ranker/SKILL.md): Rank, filter, and deduplicate supplied search results into a recommendation list
- [`talent-radar`](skills/talent-radar/SKILL.md): Track a scholar's new work over time, and tell whether the group is recruiting

**Reading and organizing** · [Examples and details →](SKILLS.en.md#reading-and-organizing)

- [`aminer-pdf-ocr`](skills/aminer-pdf-ocr/SKILL.md): Convert paper PDFs to full-text Markdown
- [`aminer-exp-extraction`](skills/aminer-exp-extraction/SKILL.md): Extract experiment details from paper Markdown as JSON
- [`scientific-taxonomy`](skills/scientific-taxonomy/SKILL.md): Organize a set of papers into a hierarchical taxonomy
- [`paper-source-trace`](skills/paper-source-trace/SKILL.md): Trace claims to cited sources and draw citation maps
- [`paper-reference-extraction`](skills/paper-reference-extraction/SKILL.md): Turn a paper's references into text-grounded structured records; export JSON / BibTeX
- [`paper-insight-classification`](skills/paper-insight-classification/SKILL.md): Evaluate how much a paper adds beyond its cited references (InsightEval)

**Research reports** · [Examples and details →](SKILLS.en.md#research-reports)

- [`deep-research`](skills/deep-research/SKILL.md): Write cited research reports with a traceable evidence ledger
- [`aminer-contribution-dossier`](skills/aminer-contribution-dossier/SKILL.md): Systematic scholar surveys and five-dimension research contribution evidence dossiers
- [`surveying-paper-benchmarks`](skills/surveying-paper-benchmarks/SKILL.md): Survey datasets and benchmarks involved in research papers, separate experiments from other uses or mentions, and count papers by family and variant

**Manuscript coverage checks** · [Examples and details →](SKILLS.en.md#manuscript-coverage-checks)

- [`baseline-finder`](skills/baseline-finder/SKILL.md): Check whether a paper misses baselines it should compare against
- [`related-work-audit`](skills/related-work-audit/SKILL.md): Check a paper for potentially missing related work

**Explainable AI Text Detection** · [Examples and details →](SKILLS.en.md#explainable-ai-text-detection)

- [`explainable-ai-detection`](skills/explainable-ai-detection/SKILL.md): Submit English text in chat. After local CPU inference, the main agent reviews the evidence and returns a read-only report comparing the original and adjusted scores. No additional API key required.

**Citation checking** · [Examples and details →](SKILLS.en.md#citation-checking)

- [`pdf-citation-verifier`](skills/pdf-citation-verifier/SKILL.md): Verify that the references in a paper PDF actually exist
- [`structured-reference-audit`](skills/structured-reference-audit/SKILL.md): Conservative reference audit: unresolved does not mean fabricated
- [`citation-faithfulness`](skills/citation-faithfulness/SKILL.md): Check whether citations faithfully represent their sources

**Workflow support** · [Examples and details →](SKILLS.en.md#workflow-support)

- [`experience-to-skill`](skills/experience-to-skill/SKILL.md): Extract, reuse, and maintain workflow rules from execution evidence

Both local support skills work without an API key. Install the Python dependency for `search-result-ranker` as described in the [Installation Guide](INSTALL.en.md#4-python-dependencies).

## Quick install

**1. Install skills** (requires Node.js 18+; replace `--skill` with the skills you need, or `'*'` for all):

```bash
npx skills add AMinerOrg/aminer-research-skills --agent claude-code --skill aminer-free-academic --yes
```

Claude Code users can also install as plugins, which also registers each skill's slash commands:

```text
/plugin marketplace add AMinerOrg/aminer-research-skills
/plugin install aminer-free-academic@aminer-research-skills
```

**2. Configure the token when required**: if the [Skill Catalog](SKILLS.en.md) lists an AMiner token as a requirement, generate one in the [AMiner Console](https://www.aminer.cn/open/board?tab=control) and set it in the agent's environment:

```bash
export AMINER_API_KEY="<YOUR_TOKEN>"
```

**3. Start using**: describe your task in plain language and the agent picks the right skill.

Manual install, Python dependencies, OpenClaw setup, and billing notes are in the [Installation Guide](INSTALL.en.md).

## Feedback and contact

- Usage questions and bugs: [GitHub Issues](https://github.com/AMinerOrg/aminer-research-skills/issues)
- Email: [report@aminer.cn](mailto:report@aminer.cn)
- API access and billing: [AMiner Open Platform](https://www.aminer.cn/open/docs)
- Contributing: [Contributing guide](CONTRIBUTING.en.md)




## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=AMinerOrg/aminer-research-skills&type=Date)](https://star-history.com/#AMinerOrg/aminer-research-skills&Date)
