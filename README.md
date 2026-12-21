<div align="center">
  <h1>AMiner Research Skills</h1>
  <p>
    <a href="LICENSE"><img alt="License" src="https://img.shields.io/badge/license-MIT-2ea44f"></a>
    <a href=".claude-plugin/marketplace.json"><img alt="Version" src="https://img.shields.io/badge/version-1.16.0-0969da"></a>
    <a href="SKILLS.md"><img alt="Skills" src="https://img.shields.io/badge/skills-32-0ea5e9"></a>
    <a href="INSTALL.md"><img alt="Install" src="https://img.shields.io/badge/install-Claude%20Code%20%7C%20Codex%20%7C%20OpenClaw-111827"></a>
    <a href="README.en.md"><img alt="Language" src="https://img.shields.io/badge/language-中文%20%7C%20English-1f6feb"></a>
  </p>
  <p>
    <a href="https://x.com/AMiner_Research"><img alt="X" src="https://img.shields.io/badge/X-%40AMiner__Research-000000?logo=x&logoColor=white"></a>
    <a href="https://bsky.app/profile/aminerzp.bsky.social"><img alt="Bluesky" src="https://img.shields.io/badge/Bluesky-%40aminerzp.bsky.social-0285FF?logo=bluesky&logoColor=white"></a>
    <a href="https://huggingface.co/AMinerOrg"><img alt="Hugging Face" src="https://img.shields.io/badge/Hugging%20Face-AMinerOrg-FFD21E?logo=huggingface&amp;logoColor=FFD21E"></a>
    <a href="assets/wechat-official-account-qrcode.png"><img alt="微信公众号" src="https://img.shields.io/badge/微信-公众号-07C160?logo=wechat&logoColor=white"></a>
    <a href="assets/wechat-service-account-qrcode.png"><img alt="微信服务号" src="https://img.shields.io/badge/微信-服务号-07C160?logo=wechat&logoColor=white"></a>
    <a href="https://www.xiaohongshu.com/user/profile/62947ab80000000021029ebf"><img alt="小红书" src="https://img.shields.io/badge/小红书-AMiner--科研搭子-FF2442?logo=xiaohongshu&logoColor=white"></a>
    <a href="https://www.weibo.com/u/1870858943"><img alt="微博" src="https://img.shields.io/badge/微博-AMiner学术头条-E6162D?logo=sinaweibo&logoColor=white"></a>
  </p>
  <p>
    <a href="https://www.aminer.cn/open/docs">AMiner数据API</a>
    · <a href="https://www.aminer.cn/">官方网站</a>
    · <a href="#在线使用科研工作流技能">在线使用</a>
    · <a href="SKILLS.md">技能目录</a>
    · <a href="INSTALL.md">安装指南</a>
    · <a href="README.en.md">English</a>
  </p>
  <p>
    <img src="assets/readme-banner-zh-v5.png" alt="AMiner Research Skills：真实学术数据驱动的科研 Skill 库" width="100%">
  </p>
  <p>
    <b>AMiner 网页版：内置智能搜索、AI 阅读、Res Labs、AI2000 等核心功能，访问地址 <a href="https://www.aminer.cn">https://www.aminer.cn</a></b>
  </p>
</div>

---

`aminer-research-skills` 面向科研全流程收录基于 AMiner 学术数据的可复用技能，强调真实学术数据、可验证证据链与可直接使用的科研产物。

## 数据查询：AMiner 学术数据技能

以下 2 个技能直接查询 AMiner 学术数据，安装到本地 Agent 使用，安装见下方[快速安装](#快速安装)。使用前点击右侧按钮进入 API 控制台，用「一键生成 Token」生成密钥，并设置为环境变量 `AMINER_API_KEY`；接口说明见[开放平台文档](https://www.aminer.cn/open/docs)。

| 技能 | 能做什么 | API&nbsp;控&#8288;制&#8288;台 |
|---|---|:---:|
| [`aminer-free-academic`](skills/aminer-free-academic/SKILL.md) | 免费检索论文、机构、期刊、专利的基本信息 | [![获取 API Key](https://img.shields.io/badge/%E8%8E%B7%E5%8F%96_API_Key_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/open/board?tab=control) |
| [`aminer-academic-search`](skills/aminer-academic-search/SKILL.md) | 完整学术数据查询（30 个 API），含查人与论文实验数据的结构化查询 | [![获取 API Key](https://img.shields.io/badge/%E8%8E%B7%E5%8F%96_API_Key_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/open/board?tab=control) |

## 在线使用：科研工作流技能

以下 8 个技能可在 AMiner 网页版直接使用，点击右侧按钮即可打开，无需安装；也可以按 [安装指南](INSTALL.md) 装到本地 Agent。

| 技能 | 能做什么 | 在&#8288;线&#8288;使&#8288;用 |
|---|---|:---:|
| **论文写作与返修** | 从零成稿并配真实引用，投稿前模拟审稿，逐条回复审稿意见 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-paper-writing) |
| **论文精读** | 结构化精读、逐句翻译、复现细节审计，按模糊描述定位论文 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-paper-deep-reading) |
| **实验分析与结果撰写** | 排查代码与实验问题，把实验结果写成论文，核实方法出处 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-experiment-to-paper) |
| **项目申报** | 提取申报要件，凝练科学问题，分节撰写，模拟专家评审 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-grant-application) |
| **科研选题** | 评估方向竞争程度与选题查新，对比候选题目并确定选题 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-topic-selection) |
| **导师选择** | 梳理院系导师名单，逐一建立档案并对比，撰写联系导师邮件并跟进回复 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-advisor-selection) |
| **学位论文全流程** | 开题调研与查新，逐节起草，落实导师与盲审意见，答辩材料 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-thesis-writing) |
| **专利与技术情报** | 产业技术调研，现有技术检索，交底书与权利要求起草，审查意见答复 | [![在线使用](https://img.shields.io/badge/%E5%9C%A8%E7%BA%BF%E4%BD%BF%E7%94%A8_%E2%86%97-1f6feb?style=for-the-badge)](https://www.aminer.cn/?skill=aminer-patent-tech-intelligence) |

## 本地技能

其余 22 个技能安装到本地 Agent（Claude Code、Codex、OpenClaw 等）使用，安装见下方[快速安装](#快速安装)。点击类别后的链接查看完整说明与示例提示词。

**检索与发现** · [示例与详情 →](SKILLS.md#检索与发现)

- [`aminer-daily-paper`](skills/aminer-daily-paper/SKILL.md)：按主题或学者画像推荐论文
- [`aminer-deep-search`](skills/aminer-deep-search/SKILL.zh.md)：为综述收集数百篇候选论文
- [`sota-finder`](skills/sota-finder/SKILL.zh.md)：查找任务的 SOTA 结果，生成带来源的榜单
- [`aminer-panel-matcher`](skills/aminer-panel-matcher/SKILL.zh.md)：为稿件找审稿人，列出适配点、对应成果与利益冲突
- [`search-result-ranker`](skills/search-result-ranker/SKILL.zh.md)：对已有检索结果进行相关性排序、条件筛选和去重，生成推荐清单
- [`talent-radar`](skills/talent-radar/SKILL.zh.md)：追踪某位学者的新增成果，并识别课题组是否在招人

**阅读与整理** · [示例与详情 →](SKILLS.md#阅读与整理)

- [`aminer-pdf-ocr`](skills/aminer-pdf-ocr/SKILL.zh.md)：将论文 PDF 转换为 Markdown 全文
- [`aminer-exp-extraction`](skills/aminer-exp-extraction/SKILL.md)：从论文 Markdown 抽取实验信息，输出 JSON
- [`scientific-taxonomy`](skills/scientific-taxonomy/SKILL.md)：将一批论文整理为层次分类树
- [`paper-source-trace`](skills/paper-source-trace/SKILL.zh.md)：将论点追踪到引用来源，生成引用关系图
- [`paper-reference-extraction`](skills/paper-reference-extraction/SKILL.zh.md)：将论文参考文献整理为有原文依据的结构化记录，导出 JSON / BibTeX
- [`paper-insight-classification`](skills/paper-insight-classification/SKILL.zh.md)：按 InsightEval 方法评估论文相对被引文献的洞察增量

**调研报告** · [示例与详情 →](SKILLS.md#调研报告)

- [`deep-research`](skills/deep-research/SKILL.zh.md)：撰写带引用、证据可追溯的调研报告
- [`aminer-contribution-dossier`](skills/aminer-contribution-dossier/SKILL.zh.md)：系统性学者调研与五维科研贡献证据档案
- [`surveying-paper-benchmarks`](skills/surveying-paper-benchmarks/SKILL.zh.md)：盘点研究论文涉及的数据集与 benchmark，区分实验与其他使用或提及，按家族和具体版本统计论文频次

**稿件覆盖核查** · [示例与详情 →](SKILLS.md#稿件覆盖核查)

- [`baseline-finder`](skills/baseline-finder/SKILL.md)：核查论文是否遗漏应当比较的实验基线
- [`related-work-audit`](skills/related-work-audit/SKILL.md)：核查论文可能遗漏的重要相关工作

**AI 率可解释性检测** · [示例与详情 →](SKILLS.md#ai-率可解释性检测)

- [`explainable-ai-detection`](skills/explainable-ai-detection/SKILL.zh.md)：在主会话提交英文稿件。本机 CPU 检测后，主模型逐条复核特征，返回对照原始分数与修正参考分的只读报告，无需额外 API Key

**引用核查** · [示例与详情 →](SKILLS.md#引用核查)

- [`pdf-citation-verifier`](skills/pdf-citation-verifier/SKILL.zh.md)：核验论文 PDF 的参考文献是否真实存在
- [`structured-reference-audit`](skills/structured-reference-audit/SKILL.zh.md)：保守核验参考文献，查不到不等于伪造
- [`citation-faithfulness`](skills/citation-faithfulness/SKILL.zh.md)：检查引用是否忠于被引原文

**工作流辅助** · [示例与详情 →](SKILLS.md#工作流辅助)

- [`experience-to-skill`](skills/experience-to-skill/SKILL.zh.md)：将执行经验整理为可复用规则，支持经验提炼、流程复用和规则维护

这两个本地辅助技能均无需 API Key；`search-result-ranker` 需安装 Python 依赖，见[安装指南](INSTALL.md#4-python-依赖)。

## 快速安装

**1. 安装技能**（需要 Node.js 18+，`--skill` 换成需要的技能名，`'*'` 表示全部）：

```bash
npx skills add AMinerOrg/aminer-research-skills --agent claude-code --skill aminer-free-academic --yes
```

Claude Code 用户也可以用插件方式安装，会同时注册技能自带的 slash command：

```text
/plugin marketplace add AMinerOrg/aminer-research-skills
/plugin install aminer-free-academic@aminer-research-skills
```

**2. 按需配置 Token**：如果[技能目录](SKILLS.md)标明需要 AMiner Token，请在 [AMiner 控制台](https://www.aminer.cn/open/board?tab=control)生成并在 Agent 的运行环境中配置：

```bash
export AMINER_API_KEY="<YOUR_TOKEN>"
```

**3. 开始使用**：直接用自然语言描述任务，Agent 会自动选择合适的技能。

手动安装、Python 依赖、OpenClaw 配置与计费说明见 [安装指南](INSTALL.md)。

## 反馈与联系

- 使用问题与 Bug：[GitHub Issues](https://github.com/AMinerOrg/aminer-research-skills/issues)
- 邮件：[report@aminer.cn](mailto:report@aminer.cn)
- API 接入与计费：[AMiner 开放平台](https://www.aminer.cn/open/docs)
- 参与贡献：[贡献指南](CONTRIBUTING.md)


## Star 历史

[![Star History Chart](https://api.star-history.com/svg?repos=AMinerOrg/aminer-research-skills&type=Date)](https://star-history.com/#AMinerOrg/aminer-research-skills&Date)
