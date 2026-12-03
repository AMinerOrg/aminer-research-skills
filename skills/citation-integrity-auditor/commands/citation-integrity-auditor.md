---
description: 审计一份参考文献列表，逐条核验是否真实存在，标出编造、作者调包与元数据错误
argument-hint: <refs.bib | refs.ris | refs.txt | paper.pdf> [--limit N] [--no-network]
allowed-tools: Read, Bash, Glob, Grep
---

# /citation-integrity-auditor — 引用完整性审计

User invoked `/citation-integrity-auditor` with the following arguments:

$ARGUMENTS

## Your task

### 1. Pre-flight

先跑环境检查，任何一项失败立即停止，不执行脚本：

```bash
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing（可选，审计不需要它）" || echo "AMINER_API_KEY exists"
python3 -c "import sys; print('python', sys.version.split()[0])"
cd "${CLAUDE_SKILL_DIR:-.}" && python3 scripts/cli.py selftest | tail -3
```

- `AMINER_API_KEY` **可选**，缺失不影响本技能；任何输出中都不得打印它的值。
- 需要 Python 3.9+。Windows 上把 `python3` 换成 `python`。
- `selftest` 必须全通过；不通过说明规则被改坏了，停下来报告，不要继续跑审计。
- 无需第三方依赖。仅当输入是 PDF 且未安装 `pypdf` 时，提示 `pip install pypdf` 并停下。

### 2. Parse `$ARGUMENTS`

从参数中提取：

| 字段 | 规则 | 默认值 |
| --- | --- | --- |
| `input` | 第一个非选项参数，必须是用户实际提供的路径 | 无，缺失则询问 |
| `--limit N` | 只处理前 N 条 | 全部 |
| `--no-network` | 只做结构性检查 | 关闭 |
| `--sources` | 限定数据源 | `crossref,openalex,dblp,arxiv` |
| `--out` / `--json-out` | 报告输出路径 | `<输入名>-audit.md` / `.json` |

路径不存在时不要猜、不要新建文件，直接向用户要路径。

**先确认解析结果再判定**，解析错会让后面每条结论都错：

```bash
python3 scripts/cli.py parse --input "<input>"
```

若标题、作者明显错乱或含 `â€™` 一类编码损坏，先修输入或加 `--limit` 定位问题条目，并告知用户"解析质量会影响判定，已先修正"。

### 3. Run

```bash
python3 scripts/cli.py check --input "<input>" \
  --out "<输入名>-audit.md" --json-out "<输入名>-audit.json"
```

条目超过 50 条时，先用 `--limit 20` 试跑一次确认数据源可达，再全量跑。

### 4. Present the result

按以下顺序呈现，并**始终**写出 JSON（默认与输入同目录）：

1. **汇总**：总条数、五级状态各计数、可达数据源数量、无法核验条数。
2. **每一条 `FABRICATED` / `LIKELY_FAKE` 的完整区块**（不能只给表格行）：条目原文、状态与分数、理由逐条列出、检索到的候选（标题 / 作者 / 年份 / 会议 / 来源）。用户要能不开 JSON 就验证每一条指控。
3. **`NEEDS_REVIEW` 按原因分组**：未命中 / 编码损坏 / 字段冲突 / 数据源失败。明确说明这些条目需要人工处理，重跑无用。
4. **方法与局限**一句话：索引覆盖偏英文 STEM；查不到不等于伪造；判假结论应人工复核后再用于审稿或指控。

最后给出两个文件路径，并提示可复现命令（`--offline` 重放缓存）。
