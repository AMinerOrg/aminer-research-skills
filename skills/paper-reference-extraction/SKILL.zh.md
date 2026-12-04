---
name: paper-reference-extraction
name_zh: 论文参考文献结构化提取
version: 0.2.0
author: Community contribution
description: >
  [激活条件] 用户给出一篇论文（PDF / Word / 文本），希望把其中的参考文献变成结构化数据时使用，例如“提取/解析/结构化这篇论文的参考文献”“把参考文献转成 BibTeX / JSON”“这篇 PDF 引用了哪些论文”“找出列而未引或重复的参考文献”。
  [适用场景] 规则脚本解析 PDF 版面、切分参考文献区（数字编号、作者-年份、IJCAI 式 [Name et al., 2023]、GB/T 7714），抽取 DOI / arXiv / URL / 年份，并把正文每处引用对应到条目；Agent 依据每条原文填写标题、作者、出处、类型；校验脚本逐字段检查原文依据（原文没有的字段一律丢弃），导出 references.json、references.bib、references.md。本地运行，无需 API Key、无需联网。
  [路由规则] 判断参考文献是否真实存在、是否编造，用 `pdf-citation-verifier` / `structured-reference-audit`；判断引用是否忠于原文，用 `citation-faithfulness`。本技能只抽取和整理论文本身印出的内容；输出的 `references.json` 可直接作为上述技能和 `paper-insight-classification` 的输入。
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/paper-reference-extraction
metadata:
  {
    "openclaw":
      {
        "emoji": "📚",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# 论文参考文献结构化提取（Paper Reference Extraction）

把一篇论文的参考文献变成**有原文依据的结构化记录**。脚本负责确定性的部分（版面解析、切分、DOI / arXiv / URL / 年份抽取、正文被引统计）；**你**读每条的原文，填写标题、作者、出处、类型；再由校验脚本丢弃所有原文里找不到依据的字段。

不做的事：不联网检索、不判断文献是否真实存在（用 `pdf-citation-verifier` / `structured-reference-audit`）、不判断引用是否忠实（用 `citation-faithfulness`）。

## 环境检查

不需要 API Key，也不需要联网。运行前先检查唯一的依赖（脚本路径相对本技能目录）：

```bash
python3 -c "import pymupdf; print('PyMuPDF', pymupdf.__version__)" || python3 -m pip install -r requirements.txt
```

- Python ≥ 3.10。`scripts/pdfparse/` 是内置的版面感知论文解析器（只依赖 PyMuPDF）。
- 输入：`.pdf`、`.docx`、`.txt`、`.md`。扫描件没有文字层，需先 OCR（例如 `aminer-pdf-ocr`）。
- 引用格式：数字 `[3]` / `[1-4]`、上标、作者-年份 `(Yao et al., 2023)` / `Yao et al. (2023a)`、方括号作者-年份 `[Yao et al., 2023]`（IJCAI）、中文 `（张三等，2020）`。

## 工作流

`<work>` 是你选的工作目录（例如 `work/<论文名>/`）。

### 1. 抽取原始条目

```bash
python3 scripts/extract_references.py <paper.pdf> -o <work>/references.raw.json
```

生成 `references.raw.json` 和 `<work>/entries.txt`（每条的编号与原文，按 15 条一批分组）。看终端摘要：参考文献条数、DOI / arXiv / URL / 年份命中数、正文引用句数、列而未引的编号、只在表格 / 脚注 / 图中被引的条目数、悬空编号、告警。

| 情况 | 处理 |
| --- | --- |
| 条数明显偏少，或告警“无法按规则切分” | 读 JSON 里的 `references_text`，自己切分，按 `{"id": n, "label": "[n]", "raw": "…", "doi": "", "arxiv": "", "url": "", "year": null}` 写回 `references` 数组，再继续 |
| 没有可提取的文字 | 扫描件。告诉用户需要 OCR；绝不凭记忆重建参考文献 |
| 列而未引 | 正文、图表标题、表格、脚注、图中文字里都找不到该条的引用标记。只在表格或脚注中被引的条目单独列出（`cited_outside_body`），不算未引；图片里的标记无法识别 |
| 作者-年份制 | `cite_count` / `uncited` 按“姓氏 + 年份（+ 2023a/b 后缀）”匹配，可靠但并非绝对精确 |

### 2. 结构化（你来做）

读 `<work>/entries.txt`（比 JSON 小得多），**每次一批、每批 ≤ 15 条**，依据每条原文填写下列字段，保存为 JSON 数组 `<work>/enriched.json`（也可分批存成 `<work>/enriched/` 下的多个文件）：

```json
[{"id": 1, "title": "", "authors": ["", ""], "year": 2020, "venue": "", "doi": "", "arxiv": "", "url": "", "kind": "conference",
  "volume": "", "issue": "", "pages": "", "publisher": ""}]
```

字段规则：

- `title` —— 文献本身的标题，保持原文语言；不含引号、作者、出处、年份。拿不准就留空，不要猜。
- `authors` —— 按原文顺序的全名。原文写 `et al.` / `others` / `等` 就停在那里，**不要凭记忆补全**；GB/T 7714 的 `Vaswani A` 保持原样。
- `year` —— 原文出现过的整数（`2020a` 取 2020）。
- `venue` —— 期刊 / 会议 / 出版社 / 预印本库，**逐字抄自原文**，缩写不要擅自展开。
- `doi` / `arxiv` / `url` —— 原文印了才填，**绝不凭记忆补 DOI**。条目里已有规则抽取的值（被换行断开的链接已拼回），照抄或留空。
- `kind` —— `journal | conference | preprint | book | thesis | report | web | software | dataset | other`。线索：GB/T 7714 标记 `[J] [C] [M] [D] [R] [EB/OL]`、“In Proceedings…”、“arXiv preprint”、“Ph.D. thesis”、只有 URL 的网页或仓库。
- `volume` / `issue` / `pages` / `publisher` —— 可选，同样必须是原文印出来的。
- 标有 `[hint: link may be truncated]` 的条目，DOI/URL 可能在条目末尾被截断；采信其尾部之前先核对原 PDF 页面文本。

### 3. 校验、合并、导出

```bash
python3 scripts/finalize_references.py <work>/references.raw.json --enriched <work>/enriched.json --outdir <work>/out
```

生成 `references.json`（完整结果）、`references.bib`、`references.md`，并打印每个被丢弃的字段、质量不是 `complete` 的条目、疑似重复条目。`--lang zh|en` 可指定 `references.md` 的语言（默认跟随论文语言）。

- 被丢弃的字段不要换个写法再塞回去。如果校验误杀了原文里确实有的内容（例如被断词破坏的标题），回到原文核对、修改 `enriched.json` 后重跑。
- 没有可靠标题的条目会得到规则兜底的占位标题，并标记 `title_fallback`，汇报时要说明。

### 4. 汇报

给用户一段简短总结：论文标题、参考文献条数、质量分布（complete / partial / poor）、DOI 与 arXiv 覆盖率、列而未引 / 悬空 / 重复条目、被丢弃字段，以及三个输出文件的路径。贴出前 3–5 条结构化记录供抽查。用户要求别的文件名或格式（例如纯 JSON 数组）时，转换 `out/references.json`，不要重新手打记录。

## 运行约束

- 每个字段都必须来自该条目自己的原文：不联网查、不凭记忆补全（DOI、arXiv 号、完整作者列表、出处全称）；校验脚本会丢弃这类字段，换个写法塞回去等于绕过校验。
- 每一条都要结构化，每批 ≤ 15 条；条目多时不要中途停下，跳过的条目只会得到占位标题和 `quality=poor`。
- 不要靠猜去修正切分：条数不对时，按第 1 步读 `references_text` 手工切分。
- 如实汇报校验结果（被丢弃字段、`title_fallback`、需复核编号），不要把部分结果说成完整结果。

## 输出

见 [references/schema.md](references/schema.md)（英文）。`references.json` 里的每条记录是普通参考文献（`id, label, title, authors, year, venue, doi, arxiv, url, kind, raw`）的超集，另有 `volume / issue / pages / publisher / cite_count / cited_in / quality / issues`，可直接喂给其他技能，例如 `paper-insight-classification` 的 `scripts/prepare_sentences.py --references`。

## 文件说明（File Map）

| 文件 | 作用 |
| --- | --- |
| `scripts/extract_references.py` | 第 1 步：论文 → `references.raw.json` + `entries.txt`（切分条目、规则抽取标识符、正文被引统计） |
| `scripts/finalize_references.py` | 第 3 步：合并 Agent 填写的字段、逐字段校验原文依据、导出 JSON / BibTeX / Markdown |
| `scripts/_common.py` | 各脚本共用的 UTF-8 输出与 JSON 读写；与 `paper-insight-classification` 中的拷贝完全相同（修改时两份需同步） |
| `scripts/pdfparse/` | 内置解析器，与 `paper-insight-classification` 中的拷贝完全相同（修改时两份需同步）：`parser.py`（版面 → 章节、段落、参考文献区）、`references.py`（切分、标识符、正文引用定位）、`text_utils.py`、`inputs.py`（PDF / DOCX / 文本）、`models.py` |
| `references/schema.md` | 各输出文件的字段说明 |
| `tests/` | 离线测试（`python3 -m pytest tests -q`） |

## 已知局限

- 双栏、跨页、脚注式引用依赖内置解析器；特殊排版可能切错。条数与正文引用的最大编号对不上时，先怀疑切分，而不是论文。
- 参考文献区里的纯数字行会被当作页码过滤，因此尾部单独折行的 DOI/URL（如 `…emnlp.` 后面单独一行的 `259`）可能丢失尾部。
- `cite_count` 统计的是正文中的引用句；表格、脚注里的引用只用来标记“已被引用”（`cited_outside_body`）。
- 不联网：某条记录是否真实存在，交给核验类技能。

## 开发

测试需要 pytest，技能运行本身不需要（`pip install pytest`）。

```bash
python3 -m pytest tests -q
```
