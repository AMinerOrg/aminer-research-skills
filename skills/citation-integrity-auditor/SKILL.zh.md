---
name: citation-integrity-auditor
name_zh: 引用完整性审计
version: 1.0.0
author: Community contribution
contact: report@aminer.cn
description: >
  [激活条件] 当用户给出一份参考文献列表——`.bib`、`.ris`、粘贴的文献清单、DOI 列表或论文 PDF——并问"这些引用是真的吗"时使用，例如"检查这些参考文献"、"有没有编造的文献"、"AI 生成的引用能信吗"、"投稿前帮我审一遍参考文献"。
  [能力范围] 本地解析文献列表，逐条对 Crossref / OpenAlex / DBLP / arXiv 四个开放学术索引做交叉核验，给出五级判定（VERIFIED / LIKELY_REAL / NEEDS_REVIEW / LIKELY_FAKE / FABRICATED），附分数、逐字段信号、检索到的候选记录，以及 Markdown + JSON 报告。不需要 API key、不调用大模型、不依赖 PDF 流程：纯标准库，且"索引未命中"绝不等同于"伪造"。
  [路由规则] 用户只有 PDF 且想要 AMiner 服务端的 PDF 判假结论时，用 `pdf-citation-verifier`；需要 GROBID 解析出的、带页码锚点的台账并经 AMiner 解析时，用 `structured-reference-audit`；要判断的是"这条引用是否真的支撑了文中的论断"时，用 `citation-faithfulness`。查重、抄袭检测、论文质量评价也不属于本技能范围。本技能只回答一个问题：被引文献是否存在，以及它的元数据是否与条目所写的相符。
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/citation-integrity-auditor
metadata:
  {
    "openclaw":
      {
        "emoji": "🧾",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# 引用完整性审计

检查一份参考文献列表里哪些条目是编造的、哪些是作者调包、哪些只是元数据有误，并产出人能复核的报告。

整个设计由一条约束决定：**索引里查不到，不是伪造的证据。** 人文社科专著、地方出版物、标准文件、数据集、刚上线的预印本，本来就不在 Crossref 和 OpenAlex 里。把它们判成假，比不做检查更糟——它会连带毁掉所有真阳性结论的可信度。所以本技能严格区分**"无法确认"**与**"找到了伪造证据"**，只有后者才允许输出判假结论。

**无需任何 key。** 不用 `AMINER_API_KEY`、不调用大模型、不依赖 GROBID。纯标准库。同样的输入加同样的缓存，跑出同样的报告——这才使得这份审计能写进审稿回复。

## 与其他引用类技能的分工

| | 本技能（`citation-integrity-auditor`） | `structured-reference-audit` | `pdf-citation-verifier` |
| --- | --- | --- | --- |
| 输入 | `.bib`、`.ris`、粘贴清单、DOI 列表、PDF | PDF 或 GROBID TEI | PDF 上传 |
| 解析来源 | 四个开放索引并行 | AMiner | AMiner 服务端 |
| 需要 Token | 不需要 | 需要（解析阶段） | 需要 |
| 需要 GROBID | 不需要 | 需要（或已有 TEI） | 不需要 |
| 输出 | Markdown + JSON，逐条附证据 | 参考文献台账 JSON | PDF 级判定 |
| 适用 | 参考文献表、AI 生成的引用、投稿前自查 | 带页码锚点的 PDF 审计 | 一次性 PDF 判假 |

用户只有 PDF、想要 AMiner 自家结论时，转 `pdf-citation-verifier`；需要页码锚点和 AMiner 解析时，转 `structured-reference-audit`。

## 判定口径（最重要的一节）

每条恰好一个状态。JSON 和表格里保留英文标签，向用户解释时用中文。

| 状态 | 含义 | 算判假？ |
| --- | --- | --- |
| `FABRICATED` 结构性编造 | 结构性矛盾：占位符标题、不可能的未来年份、格式上不可能解析的 DOI | 是 |
| `LIKELY_FAKE` 疑似伪造 | 有正向伪造证据，典型是标题高度匹配但作者姓氏完全不重合（作者调包） | 是 |
| `NEEDS_REVIEW` 待复核 | 证据不足：未命中、编码损坏、字段冲突，或所有数据源都失败 | **否** |
| `LIKELY_REAL` 可能真实 | 核心字段与真实记录一致，仅有局部出入（年份偏移、会议改名、预印本与正式版并存） | 否 |
| `VERIFIED` 已核实 | 标题、作者、年份在至少两个独立数据源上一致 | 否 |

三条硬规则（阈值见 `references/rules.md`）：

1. **查不到 ≠ 不存在。** 未命中最只降级为 `NEEDS_REVIEW`，绝不直接判假。
2. **判假需要正向证据。** 典型是"标题几乎一字不差地命中一篇已发表论文，但作者姓氏一个都不重合"——作者调包。只有占位符、未来年份这类结构性矛盾，才允许不经检索直接判假。
3. **覆盖边界优先。** 条目指向 Zenodo、GitHub、Figshare、Hugging Face、ISO、NIST、RFC Editor 或机构页面时，索引未命中毫无意义——这些资源按定义就不在论文索引内，一律不判假。

所有数据源都失败（限流、断网）时，结论是 `NEEDS_REVIEW`，报告写明"本次无法判定"，绝不把故障包装成结论。

## 预检

动手前先跑这一段。API key 是**可选的**，没有它本技能功能完整。

```bash
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing（可选，审计不需要它）" || echo "AMINER_API_KEY exists"
```

任何输出中都不得打印、回显或记录 `AMINER_API_KEY` 的值。本技能自带的脚本根本不读取它；该变量只在调用方自行接了 AMiner 增强时才有意义。

然后确认三件事：

1. **Python 3.9+** 可用（`python3`，Windows 上是 `python`）。
2. **输入存在**——用户给出的真实路径。绝不为审计凭空编造一份文献表。
3. **网络可达**——需要能访问 Crossref / OpenAlex / DBLP / arXiv。环境离线时改用 `--no-network` 只做结构性检查，并明确告诉用户"存在性核验已跳过"。

## 执行

```bash
# 0. 先跑规则自检，不联网
python3 scripts/cli.py selftest

# 1. 先确认解析对不对，再谈任何判定
python3 scripts/cli.py parse --input examples/sample.bib   # .ris / .txt / .json 用法相同

# 2. 完整审计：Markdown 给人看，JSON 给流水线
python3 scripts/cli.py check --input examples/sample.bib \
  --out report.md --json-out result.json

# 3. 清单很长时先小样本试跑
python3 scripts/cli.py check --input refs.bib --limit 20 --out probe.md
```

| 参数 | 作用 |
| --- | --- |
| `--limit N` | 只处理前 N 条 |
| `--sources crossref,openalex` | 限定数据源，默认四源全开 |
| `--offline` | 只用缓存，不联网，复现历史结果 |
| `--no-network` | 完全不查询，只做结构性检查（占位符 / 年份 / DOI 形态） |
| `--cache DIR` | 缓存目录，默认 `.citation-cache` |
| `--fail-on-fake` | 发现判假时退出码 1，可接入 CI |

斜杠命令：`/citation-integrity-auditor <路径>`。

## 工作流

1. **解析**——先跑 `parse` 并读输出。标题或作者一乱，后面每条判定都是错的；先修输入或修编码，再往下走。
2. **查询**——各源取前若干候选，带礼貌间隔与退避，结果写缓存，重跑便宜且可复现。
3. **判定**——标题相似度、作者重叠率、年份接近度、会议名称与多源一致性加权成分数，同时产出可读的理由。挑候选时纳入年份接近度，避免同一标题的重复登记记录把比较带偏。
4. **报告**——Markdown 给人看、JSON 给程序用，按风险排序，每条被标记的条目都附上检索到的候选。

## 运行约束

- **绝不编造判定或证据记录。** 什么都没检索到，结论就是 `NEEDS_REVIEW`，报告如实写明。
- **绝不把 `NEEDS_REVIEW` 说成指控。** 一律表述为"无法确认"，并点明原因：未命中、编码损坏、字段冲突、数据源失败。
- **每条判假结论都必须可复核。** 报告附上检索到的候选，用户能手工再查一遍。
- **不得静默跳过条目。** 因 `--limit` 或筛选被丢掉的条目，要说清丢了多少。
- **遵守索引限流。** 保持默认缓存开启，清单很长时不要为了"跑快点"关掉间隔。
- **不得打印或写入 `AMINER_API_KEY`。**
- 编码损坏（`â€™`、`Ã©`、成串的 `?`）绝大多数是解析缺陷而不是造假，要明说，不要顺势给条目定罪。

## 输出怎么呈现

先给汇总表，再列被标记的条目。

**汇总**：总条数、各状态计数、有多少数据源可达、有多少条无法核验。

**然后，每一条 `FABRICATED` / `LIKELY_FAKE` 都要给完整区块**，不能只给一行表格：条目原文、状态与分数、理由列表、检索到的候选（标题 / 作者 / 年份 / 会议 / 来源）。用户必须能不开 JSON 就验证每一条指控。

**最后**按原因分组列 `NEEDS_REVIEW`（未命中 / 编码 / 字段冲突 / 数据源失败）——这些条目要人来处理，重跑没有用。

**始终**同时写出 JSON，并把两个路径都告诉用户。

## 诚实的边界

- **覆盖偏英文与 STEM。** 中文文献、人文社科专著、政府报告命中率低，会成批落在 `NEEDS_REVIEW`——这是覆盖率的陈述，不是造假信号。
- **姓名转写、缩写、`et al.` 截断**会造成双向匹配噪声。
- **预印本与正式版并存**会带来年份/会议不一致，通常仍判 `LIKELY_REAL`。
- **精细伪造能穿过去。** 一条条目若照抄真实论文的标题、作者、年份，只在索引未记录的细节上造假，本工具会放行——它查的是存在性与元数据，不是内容。
- **这是决策支持，不是判决。** 任何判假结论在用于审稿意见、撤稿或指控之前，都应人工复核。

## 文件地图

- `SKILL.md` / `SKILL.zh.md` — 英文 / 中文技能定义。
- `commands/citation-integrity-auditor.md` — 斜杠命令入口。
- `scripts/cli.py` — 命令行入口（`check` / `parse` / `selftest`）。
- `scripts/extract.py` — BibTeX、RIS、纯文本、JSON 解析，PDF 为可选项。
- `scripts/normalize.py` — 编码修复、标题归一化、相似度、覆盖边界识别。
- `scripts/sources.py` — Crossref / OpenAlex / DBLP / arXiv 查询、限流与缓存。
- `scripts/judge.py` — 判定引擎（五级状态、打分、理由、信号）。
- `scripts/report.py` — Markdown 与 JSON 渲染。
- `references/taxonomy.md` — 虚假引用的八种类型。
- `references/rules.md` — 打分表、阈值与调参方法。
- `references/evaluation.md` — 实测表现，含不利结果。
- `references/sources.md` — 数据源端点、限流、扩展方法。
- `examples/` — 七条示例 `sample.bib`、四条示例 `sample.ris`，以及 `.bib` 跑出来的报告与 JSON。该次运行为 `--sources crossref,arxiv`（OpenAlex 与 DBLP 当时对本机限流）；报告里的数据源状态如实记录了哪几个源可用。
- `tests/test_judge.py` — 33 项离线单测（`python3 -m unittest discover -s tests`）。
- 无 `requirements.txt`：纯标准库。`pypdf` 只是可选的 PDF 输入支持。
