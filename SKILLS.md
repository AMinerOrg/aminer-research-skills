# 技能目录

[← 返回 README](README.md) · [English](SKILLS.en.md)

当前 `skills/` 下包含以下 32 个可触发技能。点击技能名查看完整技能定义。前 8 个为科研工作流技能，在 AMiner 网页版在线可用；其余面向本地 Agent，按科研阶段分组。

**目录**：

- [科研工作流（网页版在线可用）](#科研工作流网页版在线可用)
- [检索与发现](#检索与发现)
- [阅读与整理](#阅读与整理)
- [调研报告](#调研报告)
- [稿件覆盖核查](#稿件覆盖核查)
- [AI 率可解释性检测](#ai-率可解释性检测)
- [引用核查](#引用核查)
- [工作流辅助](#工作流辅助)
- [易混技能如何选择](#易混技能如何选择)
- [设计原则](#设计原则)

## 科研工作流（网页版在线可用）

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`aminer-paper-writing`](skills/aminer-paper-writing/SKILL.zh.md) | 论文写作与返修：从零成稿并配真实引用，投稿前模拟审稿，逐条回复审稿意见并撰写回复信 | 「帮我撰写 Related Work 并配上引用」「逐条回复审稿意见」 | 必须配置；免费优先 | Stable |
| [`aminer-paper-deep-reading`](skills/aminer-paper-deep-reading/SKILL.zh.md) | 论文精读：总结方法与实验、逐句翻译解析、审计复现级实验细节；也可跨文献汇总某参数的取值，或根据模糊描述反查论文 | 「精读这篇论文」「XX 参数的典型取值是多少」 | 必须配置；免费优先 | Stable |
| [`aminer-experiment-to-paper`](skills/aminer-experiment-to-paper/SKILL.zh.md) | 实验分析与结果撰写：代码报错排查、实验设计评估、将实验结果写成论文表述，并核实方法出处与先例 | 「我的实验复现不出论文基线，帮我排查」 | 必须配置；免费优先 | Stable |
| [`aminer-grant-application`](skills/aminer-grant-application/SKILL.zh.md) | 项目申报：从申报指南提取要求、凝练科学问题、分节撰写申报书、查新以避免选题重复，最后模拟评审专家评审 | 「提取这份申报指南的申报要件」「以评审专家身份评审我的申报书」 | 必须配置；免费优先 | Stable |
| [`aminer-topic-selection`](skills/aminer-topic-selection/SKILL.zh.md) | 科研选题：评估方向竞争程度、开展选题查新，对比候选题目并确定选题，给出首轮文献清单与开题骨架 | 「该方向是否仍有研究价值」「帮我生成几个候选题目」 | 必须配置；免费优先 | Stable |
| [`aminer-advisor-selection`](skills/aminer-advisor-selection/SKILL.zh.md) | 导师选择：梳理院系导师名单、逐一建立档案并对比、适配评估，撰写联系导师邮件并跟进回复 | 「帮我梳理该院系的导师名单」「导师 A 还是 B」 | 必须配置；逐师档案 person_detail ¥1.00/次，先免费收敛再拉详情 | Stable |
| [`aminer-thesis-writing`](skills/aminer-thesis-writing/SKILL.zh.md) | 学位论文全流程：开题文献调研与查新、按学校模板逐节起草、逐条落实导师与评审意见、格式合规、答辩材料 | 「帮我做开题报告的文献调研」「逐条处理导师的批注」 | 必须配置；免费优先 | Stable |
| [`aminer-patent-tech-intelligence`](skills/aminer-patent-tech-intelligence/SKILL.zh.md) | 专利与技术情报：撰写产业技术调研报告、指标对标、URS/SOP 文书；检索现有技术（对比文件）、起草交底书与权利要求、答复审查意见 | 「撰写一份XX产业技术调研报告」「检索X之前公开的现有技术」 | 必须配置；免费优先，批量排查注意 person_detail 单价 | Stable |

**示例提示词**：

- 论文写作与返修（`aminer-paper-writing`）：帮我撰写这篇论文的 Related Work，每个论断配上真实检索到的引用，并模拟审稿人给出一轮评审意见。
- 论文精读（`aminer-paper-deep-reading`）：精读《Attention Is All You Need》：总结问题、方法、实验设计与关键数字，并给出可继续深入的方向。
- 实验分析与结果撰写（`aminer-experiment-to-paper`）：我的实验复现不出论文报告的指标，帮我排查；并核实该指标的文献依据。
- 项目申报（`aminer-grant-application`）：提取这份申报指南中的申报要件，帮我凝练科学问题并按节撰写，最后以评审专家身份评审一遍。
- 科研选题（`aminer-topic-selection`）：评估「检索增强生成用于工业缺陷检测」这一方向的竞争程度，并对该选题进行查新。
- 导师选择（`aminer-advisor-selection`）：帮我梳理 X 大学计算机系的博导名单，为每位导师建立档案，再对比其中前三位。
- 学位论文全流程（`aminer-thesis-writing`）：帮我完成开题文献调研与题目查新，再逐条处理导师对第二章的批注。
- 专利与技术情报（`aminer-patent-tech-intelligence`）：撰写一份固态电解质产业技术调研报告，并检索该申请日之前公开的最接近现有技术。

## 检索与发现

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`aminer-free-academic`](skills/aminer-free-academic/SKILL.md) | 用 7 个免费接口检索论文、机构、期刊、专利的基本信息，零费用（查人用 `aminer-academic-search`） | 「按标题检索这篇论文」「这个机构的标准名称是什么」 | 接口免费，仍需 Token | Stable |
| [`aminer-academic-search`](skills/aminer-academic-search/SKILL.md) | 完整学术数据查询：论文、学者、机构、期刊、专利的深度检索，论文实验数据的结构化查询，以及查人（同名先出候选卡、逐字段挂证据的人物卡、批量建档并导出表格、按条件找专家、论文作者反查）（30 个 API） | 「构建学者完整画像」「帮我查一下这个人」「返回 Experiment JSON」 | 必须配置；部分 API 计费；查人约 ¥0.05/人，深度字段按模块另计；实验检索 ¥0.10/次 | Stable |
| [`aminer-daily-paper`](skills/aminer-daily-paper/SKILL.md) | 按主题、学者画像或作者信息推荐论文，输出 Markdown 或飞书卡片 | 「推荐 8 篇 XX 方向近期高引论文」 | 必须配置 | Stable |
| [`aminer-deep-search`](skills/aminer-deep-search/SKILL.zh.md) | 为综述收集数百篇候选论文：多轮检索、去重、沿参考文献雪球式扩展 | 「收集 200 篇综述候选论文」 | 必须配置 | Stable |
| [`sota-finder`](skills/sota-finder/SKILL.zh.md) | 检索某任务当前或历史上的最优结果（SOTA），按可比口径拆分榜单，每条标注来源 | 「当前 XX 任务的 SOTA 是多少」 | 可选；仅 AMiner 增强时需要 | Stable |
| [`aminer-panel-matcher`](skills/aminer-panel-matcher/SKILL.zh.md) | 评审人匹配：为稿件/申报书出评审人五件套（适合评审的具体部分/对应成果/潜在回避项/待本人申报/可替代人选），硬软回避分级，组专家组附两两回避矩阵 | 「帮这篇稿子找 5 个审稿人」「组一个回避到位的专家组」 | 需要模型 API Key（GLM_API_KEY）和 AMiner Token；AMiner 约 ¥0.4/次（20 人池） | Preview |
| [`search-result-ranker`](skills/search-result-ranker/SKILL.zh.md) | 对已有候选进行相关性排序、条件筛选和去重，输出前 K 项推荐 | 「把这些检索结果筛成前 5 项」「按许可证和预算筛选候选」 | 无需 API Key | Beta |
| [`talent-radar`](skills/talent-radar/SKILL.zh.md) | 学者动态雷达：以某位学者/课题组为锚点做增量追踪（新增成果、跨源去重、首见与发表日区分），并识别课题组是否在招人（招人/征稿/仅截止日期三分，带岗位与置信度） | 「这位老师最近有什么新文章」「这个组现在招人吗」「和上次比有什么变化」 | 可选；不配 Token 也能跑（OpenAlex / ORCID / arXiv 直连） | Preview |

**示例提示词**：

- 快速查论文（`aminer-free-academic`）：查找 10 篇近期关于长上下文语言模型的论文，返回标题、年份、期刊或会议、引用量和链接。
- 调研学者或研究方向（`aminer-academic-search`）：整理 Andrew Ng 的研究画像，包括研究兴趣、代表论文、主要合作者和近期工作。
- 检索结构化实验（`aminer-academic-search`）：返回这篇论文的原始 Experiment JSON，并按方法和数据集名称精确过滤。
- 获取聚焦阅读清单（`aminer-daily-paper`）：推荐 8 篇关于工具调用型多模态智能体的论文，优先选择近期且高引用的工作。
- 为综述收集文献（`aminer-deep-search`）：收集 200 篇检索增强生成方向的候选论文，从高质量种子论文继续扩展，去重后导出文献清单。
- 查找 SOTA 并建立榜单（`sota-finder`）：查找当前 DocVQA SOTA，拆分不可比的评测范围，并生成带来源的榜单和标准产物。
- 找人并建档（`aminer-academic-search`）：帮我查一下做计算机视觉的李明，先把重名候选列出来再建人物卡；再把这个名单里的 10 个人都建档并导出表格。
- 追踪某位学者（`talent-radar`）：盯一下这位老师，告诉我自上次之后有什么新文章，以及他的课题组现在是否在招博士生。
- 给稿件找审稿人（`aminer-panel-matcher`）：为这篇钙钛矿太阳能电池的稿件找 5 位审稿人，列出每位适合审的方法点、对应成果和与作者的利益冲突，并给替补。
- 检索结果排序（`search-result-ranker`）：对这批论文候选按与研究问题的相关程度排序，去重后推荐前 5 项，并说明推荐理由。

## 阅读与整理

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`aminer-pdf-ocr`](skills/aminer-pdf-ocr/SKILL.zh.md) | 将论文 PDF 转换为 Markdown 全文，并提取实验方法、数据集、指标 | 「将这篇 PDF 转换为 Markdown」 | 必须配置 | Stable |
| [`aminer-exp-extraction`](skills/aminer-exp-extraction/SKILL.md) | 从论文 Markdown 抽取实验方法、数据集、指标和结果，输出 JSON | 「从论文 Markdown 抽取方法/数据集/指标」 | 需 BIGMODEL_API_KEY，不用 AMiner Token | Stable |
| [`scientific-taxonomy`](skills/scientific-taxonomy/SKILL.md) | 将一批论文按标题和摘要整理为层次清晰的分类树（Markdown） | 「将这些论文组织成分类树」 | 可选；仅补全元数据时需要 | Stable |
| [`paper-source-trace`](skills/paper-source-trace/SKILL.zh.md) | 将论文中的论点追踪到引用来源，解释引用意图，生成引用关系图 | 「将关键论点追踪到引用来源」 | 可选；仅 AMiner 增强时需要 | Stable |
| [`paper-reference-extraction`](skills/paper-reference-extraction/SKILL.zh.md) | 将论文参考文献整理为有原文依据的结构化记录（标题、作者、年份、出处、DOI/arXiv），定位正文每处引用，标出列而未引与重复条目，导出 JSON / BibTeX / Markdown | 「提取这篇论文的参考文献」「把参考文献转成 BibTeX」 | 不需要；本地运行 | Beta |
| [`paper-insight-classification`](skills/paper-insight-classification/SKILL.zh.md) | 按 InsightEval 方法评估论文相对被引文献的洞察增量：句子分为背景/引用/观点，观点句做深度/广度/高度三维评分，生成论文级 insight 报告 | 「评估这篇论文的 insight」「抽取观点句并分类」 | 不需要；证据检索走免费学术接口（可选，需联网） | Beta |

**示例提示词**：

- 解析 PDF 并抽取实验（`aminer-pdf-ocr`）：将这篇论文 PDF 转换为 Markdown，并抽取实验方法、数据集和指标的 JSON。
- 从 Markdown 抽取实验（`aminer-exp-extraction`）：读取这篇论文的 Markdown 文件，抽取实验方法、数据集、指标和关键结果，输出为一个 JSON 文件。
- 整理论文集合（`scientific-taxonomy`）：将这些论文的标题和摘要组织成层次清晰的 Taxonomy，并保存为 taxonomy.md。
- 追踪论文来源（`paper-source-trace`）：分析这篇 PDF，将每个关键论点追踪到引用上下文和来源，解释引用意图，并生成 Markdown、JSON、SVG 和 HTML 产物。
- 结构化参考文献（`paper-reference-extraction`）：提取这篇论文的全部参考文献，输出结构化记录，标出列而未引和重复的条目，并导出 BibTeX。
- 评估论文洞察（`paper-insight-classification`）：给这篇综述的句子分类，把观点句对照它引用的文献从深度、广度、高度打分，并生成 insight 报告。

## 调研报告

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`deep-research`](skills/deep-research/SKILL.zh.md) | 撰写带引用的调研报告：分层结构，每个论断均可追溯到证据台账 | 「调研 XX 行业，撰写一份带引用的报告」 | 必须配置；免费优先，计费上限 ¥20 | Stable |
| [`aminer-contribution-dossier`](skills/aminer-contribution-dossier/SKILL.zh.md) | 科研贡献证据档案：五维证据链（研究内容/个人贡献/成果可靠性与复用/合作与培养/任务适配）、证据四级分级、数字双口径，产出可评审的学者贡献档案；不做匹配打分 | 「帮我调研一下这位学者」「给 XX 生成科研贡献证据档案」「评估这位学者的个人贡献」 | 需要 AMINER_API_KEY；实测 ≈¥12/份，缺分区/正向被引两统计块（B2/B3/B4） | Beta |
| [`surveying-paper-benchmarks`](skills/surveying-paper-benchmarks/SKILL.zh.md) | 调研研究论文涉及的数据集与 benchmark，区分实验与其他使用或提及，按家族和版本统计论文频次，支持增量续跑 | 「这些论文涉及哪些 benchmark」「统计某方向的数据集使用频次」 | 可选；仅 AMiner 检索时需要，无需额外模型 Key | Beta |

**示例提示词**：

- 撰写带引用的研究报告（`deep-research`）：调研中国大模型行业，撰写一份带引用的报告，每个论断都有证据台账支撑。
- 生成科研贡献证据档案（`aminer-contribution-dossier`）：给清华大学的李涓子生成一份科研贡献证据档案，用于人才评审材料，推断结论都要标注依据。
- 盘点涉及的数据集（`surveying-paper-benchmarks`）：调研 2024—2025 年 ACL Main 和 Findings 中 RAG 研究论文涉及的数据集／benchmark，区分实验与其他使用或提及，按家族和具体版本统计论文数，并说明覆盖缺口。

## 稿件覆盖核查

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`baseline-finder`](skills/baseline-finder/SKILL.md) | 对照实验与引用证据，核查论文是否遗漏了应当比较的实验基线 | 「还应比较哪些实验基线」 | 需要模型 API Key 和 AMiner Token；部分 API 计费；PDF 模式需 GROBID | Preview |
| [`related-work-audit`](skills/related-work-audit/SKILL.md) | 结合 AMiner 检索和稿件书目，核查可能遗漏的相关工作 | 「这篇论文还漏了哪些重要 Related Work」 | 需要模型 API Key 和 AMiner Token；部分 API 计费；PDF 模式需 GROBID | Preview |

**示例提示词**：

- 检查实验基线覆盖（`baseline-finder`）：检查这篇论文的实验部分是否可能遗漏直接实验基线，并区分有证据支持的比较项与待作者核实的候选。
- 核查相关工作覆盖（`related-work-audit`）：检查这篇论文可能遗漏的方法、任务、数据集或评测先例，并说明与稿件的具体关系。

## AI 率可解释性检测

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`explainable-ai-detection`](skills/explainable-ai-detection/SKILL.zh.md) | 在本机用 CPU 检测英文稿件的 AI 率，在双语页面查看哪些特征影响了分数及其在原文中的位置 | 「检测英文摘要的 AI 率并解释原因」「本机部署 DetectorScope」 | 无需 API Key；首次安装需联网 | Beta |

**示例提示词**：

- AI 率可解释性检测（`explainable-ai-detection`）：帮我在本机启动检测页，我想粘贴一段英文摘要，看看哪些特征提高或降低了 AI 率。

「AI 率」是模型对整段文本的检测分数，不代表 AI 撰写的字数占比，也不能证明作者身份。

## 引用核查

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`pdf-citation-verifier`](skills/pdf-citation-verifier/SKILL.zh.md) | 逐条核验论文 PDF 的参考文献是否真实存在，找出编造的引用 | 「检查这篇 PDF 的参考文献是否真实存在」 | 必须配置 | Stable |
| [`structured-reference-audit`](skills/structured-reference-audit/SKILL.zh.md) | 保守核验参考文献：先解析 PDF 建立台账，再逐条查询；查不到不等于伪造 | 「保守核验参考文献」 | AMiner 解析需 Token；需 GROBID 或已有 TEI | Stable |
| [`citation-faithfulness`](skills/citation-faithfulness/SKILL.zh.md) | 逐条检查正文引用是否真正支持论断、是否曲解被引文献 | 「引用是否忠于原文」「该引用是否支撑这一论断」 | 不需要 AMiner Token，需联网 | Stable |

**示例提示词**：

- 识别虚假参考文献（`pdf-citation-verifier`）：核验这篇论文 PDF 中的所有参考文献，标出不存在、可疑或需要人工复核的条目。
- 保守核验结构化参考文献（`structured-reference-audit`）：将这篇 PDF 拆成参考文献台账，再逐条通过 AMiner 解析；未命中不能直接判定为伪造。
- 核查引用忠实性（`citation-faithfulness`）：逐条检查这篇论文的正文引用，获取被引来源，并判断上下文中的论断是否得到原文支持。

## 工作流辅助

| 技能 | 用途 | 触发词 | Token | 状态 |
| --- | --- | --- | --- | --- |
| [`experience-to-skill`](skills/experience-to-skill/SKILL.zh.md) | 将执行证据提炼为带适用条件的工作流、状态变化和恢复规则，并在后续任务中复用和修订 | 「沉淀这次执行经验」「使用已有经验继续任务」 | 无需 API Key | Beta |

**示例提示词**：

- 经验提炼与复用（`experience-to-skill`）：把这次数据上传的成功操作和恢复过程整理成规则，保存到当前项目的经验库，下次上传时复用。

## 易混技能如何选择

| 你的需求 | 选用 | 而非 |
|---|---|---|
| 单步检索论文、机构、期刊、专利，零费用 | `aminer-free-academic` | `aminer-academic-search`（需要完整摘要、引用关系、查人或组合工作流时才用） |
| 数百篇候选文献清单，不撰写报告 | `aminer-deep-search` | `deep-research` |
| 盘点研究论文涉及哪些数据集／benchmark，分别统计实验与其他使用或提及 | `surveying-paper-benchmarks` | `sota-finder`（比较分数和排名）、`baseline-finder`（检查稿件遗漏基线）、`aminer-deep-search`（只收集文献） |
| 一份带引用、有证据台账的研究报告 | `deep-research` | `aminer-deep-search` |
| 几篇个性化推荐阅读 | `aminer-daily-paper` | `aminer-deep-search` |
| 判断参考文献是否真实存在，直接给出判定 | `pdf-citation-verifier` | `structured-reference-audit` |
| 保守核验参考文献，未命中不等于伪造 | `structured-reference-audit` | `pdf-citation-verifier` |
| 判断引用内容是否忠于被引原文 | `citation-faithfulness` | `pdf-citation-verifier` |
| 追溯论点来源、引用意图，生成引用图 | `paper-source-trace` | `citation-faithfulness` |
| 把参考文献列表整理成结构化数据或 BibTeX，不判断真伪 | `paper-reference-extraction` | `pdf-citation-verifier`（它判断参考文献是否存在） |
| 评估论文相对被引文献多讲了什么（洞察增量） | `paper-insight-classification` | `citation-faithfulness`（它判断引用是否被原文支持） |
| 核查论文是否可能遗漏直接实验基线 | `baseline-finder` | `aminer-deep-search`（它收集候选论文，不评估基线覆盖） |
| 核查特定稿件可能遗漏的相关工作 | `related-work-audit` | `aminer-deep-search`（它收集候选论文，不核查稿件书目） |
| 在本机分析英文段落的 AI 检测分数和特征 | `explainable-ai-detection` | `aminer-pdf-ocr`（仅用于从 PDF 提取文字，扫描件需先做 OCR） |
| 对已经取得的候选排序、筛选和去重 | `search-result-ranker` | `aminer-deep-search`（用于先收集候选论文） |
| 保存和复用项目中的执行经验 | `experience-to-skill` | `search-result-ranker`（用于整理检索结果） |
| 将 PDF 转换为全文 Markdown | `aminer-pdf-ocr` | `aminer-exp-extraction`（输入已是 Markdown 时才用） |
| 系统性调研或正式评价一位学者（学者调研、五维证据档案、尽调/背书材料） | `aminer-contribution-dossier` | `aminer-advisor-selection`（求学选导师的应用场景）、`aminer-academic-search`（通用画像查询，无证据分级与合规剔除） |
| 求学场景选导师、写套磁信并跟进回复 | `aminer-advisor-selection` | `aminer-contribution-dossier`（人才评审用的正式档案形态） |
| 查某个人或一批人的资料并建档 | `aminer-academic-search` | `aminer-advisor-selection`（决定报考哪位导师、走申请流程时才用）、`aminer-contribution-dossier`（系统性调研、正式的五维证据档案） |
| 给稿件找审稿人、查与作者的利益冲突 | `aminer-panel-matcher` | `aminer-academic-search`（它只建人物档案，不做回避核查） |
| 持续追踪某位学者、判断课题组是否在招人 | `talent-radar` | `aminer-academic-search`（一次性检索，不做增量、不读招聘页）、`aminer-advisor-selection`（申请视角的一次性导师建档） |

## 设计原则

所有技能都遵守以下原则：

1. **引文真实性红线**：检索到才写入，宁可说「未检索到」也绝不编造充数；每条结果三态标注（已核实 / 存疑 / 查无）。
2. **学术数据优先**：论文、学者、机构、期刊、专利等学术查询优先走 AMiner 开放平台；免费接口先行，计费调用先估算成本再执行。
3. **先分诊再执行**：看似相同的请求实为多种任务类型，先判别类型，再按对应的输出契约执行。
4. **首答即全部**：首答按请求类型给出完整产物，不依赖反问澄清。
5. **失败显式报错**：零产出的静默失败绝不发生；失败时保留已输入材料，重发同一句即可断点续传。
6. **交付自带下一步**：每次交付末尾给出可继续的维度、待办或下一节提示。
7. **约束解析并回显**：字数、条数、年份窗、模板等写入指令即为验收标准，动笔前解析回显；配额未满时明确说明缺口。
8. **跨会话状态**：同一稿件、课题或名单跨周迭代是常态，续作继承增量而非从头重写。
9. **载体优先**：引导用户提供真实材料（稿件、数据、意见、模板）——以实际提供的材料为准，不依赖口头描述。
