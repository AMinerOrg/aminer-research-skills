---
name: paper-insight-classification
name_zh: 论文洞察（Insight）分类
version: 0.2.0
author: Community contribution
description: >
  [激活条件] 用户给出一篇论文（PDF / Word / 文本），想知道它相对于所引文献有多少洞察时使用，例如“评估这篇论文的 insight / 洞察 / 见解”“这篇论文比它引用的文献多讲了什么”“抽取观点句并分类”“比较人写综述和 AI 生成综述的深度”，或提到 InsightEval。
  [适用场景] 实现 InsightEval 方法（SIGIR'26 demo）：脚本把论文解析成带章节和引用标记的句子并切批；Agent 把每句判为 context / citation / opinion，再对照观点句所引文献的证据，从 Depth / Breadth / Height（1–5）打分，并把章节判为 descriptive / comparative / analytical；最后由脚本生成论文级 insight 报告（JSON / Markdown / CSV），含综合分、高/中/低等级、分布、高/低洞察句与限定说明。可选的证据检索走免费学术接口，无需 API Key。
  [路由规则] 判断引用是否忠于来源用 `citation-faithfulness`；判断参考文献是否存在用 `pdf-citation-verifier` / `structured-reference-audit`；只想抽取参考文献列表用 `paper-reference-extraction`（其 `references.json` 是本技能推荐的输入）。本技能评价的是正文相对被引文献的理解增量，不评价实验是否可靠、结论是否正确。
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/paper-insight-classification
metadata:
  {
    "openclaw":
      {
        "emoji": "💡",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# 论文 Insight 分类（InsightEval 方法）

insight 不等于新颖：它是论文相对于**被引文献**带来的**理解增量**。流程对应 InsightEval 的四个 Stage：

1. **句子** —— 每句 → `context`（背景）/ `citation`（只概述前人）/ `opinion`（作者的解读、批评、综合）。
2. **证据** —— 为每个观点句收集它所引用文献的标题与摘要。
3. **评分** —— 把观点句与证据比较，给 **Depth 深度 / Breadth 广度 / Height 高度**（1–5）打分，合成综合分和 `low / medium / high` 等级。
4. **报告** —— 论文级统计、章节类型与等级、高/低洞察句、总体评价。

脚本负责解析、切批、证据检索和汇总；**分类与评分需要判断力，由你完成**。开始标注前先读 [references/rubric.md](references/rubric.md)（英文）：里面有定义、边界情形、评分锚点和示例。

## 环境检查

不需要 API Key。运行前先检查唯一的依赖（脚本路径相对本技能目录）：

```bash
python3 -c "import pymupdf; print('PyMuPDF', pymupdf.__version__)" || python3 -m pip install -r requirements.txt
```

- Python ≥ 3.10。输入：`.pdf`、`.docx`、`.txt`、`.md`。扫描件需先 OCR（例如 `aminer-pdf-ocr`）。
- 只有可选的证据检索（`fetch_evidence.py`：arXiv、OpenAlex、Semantic Scholar，均免费）需要联网。可选环境变量：`SCHOLAR_MAILTO`（OpenAlex 礼貌池）、`SEMANTIC_SCHOLAR_API_KEY`（提高 Semantic Scholar 限额）；检查方式：`[ -z "${SCHOLAR_MAILTO+x}" ] && echo "SCHOLAR_MAILTO missing" || echo "SCHOLAR_MAILTO exists"`。

## 工作流

`<work>` 是工作目录（如 `work/<论文名>/`）；脚本路径相对本 skill 目录。

### 0.（推荐）先得到结构化参考文献

用 `paper-reference-extraction` 产出 `<work>/out/references.json`。有了它，证据检索用的是校验过的标题，而不是规则猜测。

### 1. 解析并切批

```bash
python3 scripts/prepare_sentences.py <paper.pdf> --references <work>/out/references.json -o <work>/sentences.json
```

输出 `sentences.json` 和 `<work>/stage1/batch_NNN.txt`（每批 40 句，按阅读顺序）。看摘要：句子数、带引用句数、规则先验分布、跳过的附录段落、告警。句子数为 0 多半是扫描件，如实告知用户。

参考文献列表之后的附录内容（提示词、示例、轨迹、补充实验、checklist）默认跳过；但标题是相关工作 / 背景 / 讨论 / 局限 / 未来工作 / 更广泛影响的附录章节属于论文论证，会保留。只有用户明确要分析整个附录时才加 `--include-appendix`。

### 2. Stage 1 · 句子类型（你来做）

逐批读 `stage1/batch_NNN.txt`，每批写一个 `<work>/labels/stage1_NNN.json`：

```json
{"range": [1, 40], "opinion": [3, 14, 16], "citation": [22, 23, 25]}
```

`range` 内没列出的句子 = `context`；`range` 声明该文件覆盖的句子，漏标的批次会在报告里告警。`rule=` 只是先验：重点复核每个 `rule=opinion`，并留意它漏掉的解释、对比、批评类句子。

### 3.（可选，联网）抓被引文献摘要

```bash
python3 scripts/fetch_evidence.py <work>/sentences.json --stage1 <work>/labels -o <work>/evidence.json
```

只检索观点句用到的文献（arXiv 编号 → OpenAlex → Semantic Scholar）。只有标题相似度 ≥ 0.9（按明确的 arXiv 编号检索时放宽到 ≥ 0.8 或标题互相包含，较短的标题至少 3 个词）且年份/第一作者不矛盾的记录才会被接受，否则标 `matched=false`，**不会拿相近的另一篇顶替**。没有网络、或手头有被引文献全文时，可按 [references/output-schema.md](references/output-schema.md) 的格式自己写 `evidence.json`（支持 `passages` 正文段落）。跳过这一步也能评分，但置信度会偏低，报告会据实提示。

### 4. 生成评分批次

```bash
python3 scripts/prepare_scoring.py <work>/sentences.json --stage1 <work>/labels --evidence <work>/evidence.json
```

跳过了第 3 步时去掉 `--evidence`（文件不存在只会打印警告，批次里只有文献标题）。输出 `<work>/stage2/batch_NNN.txt`（每批 8 个观点句，附上一句和证据摘录）、`stage2/plan.json`、`<work>/sections.txt`。观点句很多（> 60）时加 `--max-opinions 60` 均匀抽样，并在最终汇报里说明“抽样评分”。

### 5. Stage 2 · 三维评分（你来做）

逐批读 `stage2/batch_NNN.txt`。对每个观点句：和证据比较、写 rationale，再给整数 `depth` / `breadth` / `height`（1–5）和 `confidence`。每批一个文件 `<work>/scores/stage2_NNN.json`：

```json
[{"id": 18, "depth": 2, "breadth": 3, "height": 4, "confidence": "medium",
  "rationale": "对照 R10、R18：把两篇‘新颖性评估’上升为‘相对理解增量’的概括，摘要里没有该提法；但无法确认综合了几篇。"}]
```

纪律（详见 rubric）：只和证据比较；奖励新增内容，不奖励肯定的语气；证据已明确写出的内容 Depth ≤ 2；无证据时 `confidence: low` 且不给 5；rationale 点名对比的 `R#`。

### 6. 章节类型（你来做）

读 `<work>/sections.txt`，把列出的每个章节判为 `descriptive` / `comparative` / `analytical`，写 `<work>/labels/sections.json`：

```json
{"2": "analytical", "4": "descriptive"}
```

键是章节 `idx`。只有列出的章节（含引用、≥ 3 句）才参与章节类型统计。

### 7. 汇总、补写总体评价、重跑

```bash
python3 scripts/aggregate_insight.py <work>/sentences.json --stage1 <work>/labels --scores <work>/scores \
  --sections <work>/labels/sections.json --summary <work>/summary.md --outdir <work>/out
```

第一次运行时 `summary.md` 还不存在，报告里“总体评价”处是占位提示。读统计、章节表和高/低洞察句，写 3–5 句总体评价（哪一维领先、强弱章节、证据是否扎实、必须随数字一起交代的限定），存为 `<work>/summary.md`，再运行同一条命令。产出：`insight_report.json`、`insight_report.md`（语言跟随论文，可用 `--lang zh|en` 指定）、`insight_sentences.csv`。可选：`--weights 1,1,1`、`--thresholds 2.5,3.5`、`--top-k 5`。

### 8. 汇报

给用户：论文标题、句子类型分布、已评分观点句数（是否抽样）、综合分与等级、三维均值与画像、章节类型/等级分布、2–3 个最高与最低洞察句（含理由）、**所有告警与限定**（证据覆盖、`confidence=low` 占比、默认阈值），以及输出文件路径。口径是“相对被引文献的洞察信号”，不是对论文价值的判决。用户要求别的文件名或格式时，转换 `<work>/out` 里的文件，不要重新打分。

## 运行约束

- 每个 Stage 1 批次都要标注、每个 Stage 2 批次都要评分；报告会标出未覆盖的句子，只做了一部分的论文级数字不可比较。
- 只拿给出的证据评分（没有证据时，按领域常识判断并设 `confidence: low`），绝不编造被引论文的内容。
- 遵守 rubric 的纪律：奖励新增内容而不是语气；证据已写明的内容 Depth ≤ 2；无证据不给 5；每条 rationale 点名 `R#`。
- 抽样（`--max-opinions`）、证据覆盖率和默认阈值要和数字一起汇报。分数是 LLM 的相对判断，不是对论文的定论。

## 约定

- 综合分 = 三维得分的加权平均（默认等权，保持 1–5 刻度）。等级：`< 2.5` 低、`< 3.5` 中、其余高。论文只给出等级占比而未公布阈值，所以这是本 skill 的默认设定，汇报时要说明。
- 参照：论文 Table 1（综述论文，Qwen3-32B）的均值大致为 Depth 2.9–3.0、Breadth 2.5、Height 2.8–3.0。
- 绝对分数取决于打分模型。我们的测试中，按本 rubric 打分的 Claude 给出的均值明显更低（LLM Agent 方向论文与综述的综合分约 1.7–2.1，6 篇），默认阈值下多数句子落在“低”档。请在同一模型打分的论文之间比较，把等级当作相对信号。

## 文件说明（File Map）

| 文件 | 作用 |
| --- | --- |
| `scripts/prepare_sentences.py` | 第 1 步：论文 → `sentences.json`（章节、引用、规则先验）+ Stage 1 批次 |
| `scripts/fetch_evidence.py` | 第 3 步（可选，联网）：观点句所引文献的摘要 |
| `scripts/prepare_scoring.py` | 第 4 步：带证据的 Stage 2 评分批次、`plan.json`、章节摘要 |
| `scripts/aggregate_insight.py` | 第 7 步：论文级报告（JSON / Markdown / CSV） |
| `scripts/insight_lib.py` | 各脚本共用的标注文件读取与评分公式 |
| `scripts/_common.py` | UTF-8 输出与 JSON 读写；与 `paper-reference-extraction` 中的拷贝完全相同（修改时两份需同步） |
| `scripts/pdfparse/` | 内置解析器，与 `paper-reference-extraction` 中的拷贝完全相同（修改时两份需同步）：章节、段落、附录识别、引用定位 |
| `references/rubric.md` | 定义、边界情形、评分锚点与示例 |
| `references/output-schema.md` | 标注文件与生成文件的格式 |
| `tests/` | 离线测试（`python3 -m pytest tests -q`） |

## 相关技能

- `paper-reference-extraction` —— 产出第 1 步用的 `references.json`。
- `citation-faithfulness` —— 问的是引用是否被来源**支持**；本 skill 问的是作者在来源之外**增加了什么**。两者互补，结论不要混用。

## 开发

脚本只依赖标准库和 PyMuPDF（通过内置解析器 `scripts/pdfparse/`）。测试另需 pytest（`pip install pytest`）。

```bash
python3 -m pytest tests -q
```
