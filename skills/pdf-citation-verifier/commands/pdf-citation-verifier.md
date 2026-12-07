---
description: Verify whether the references in a paper PDF are real, using AMiner pdf-citation-verifier
argument-hint: "[pdf: <pdf-path> | job-id: <verify_...> max-refs: <1-100> strict: yes|no no-wait: yes|no output: <json-path> | 自然语言]"
allowed-tools: Read, Write, Bash, Glob
---

# /pdf-citation-verifier — PDF Citation Verifier

User invoked the PDF Citation Verifier skill with:

```text
$ARGUMENTS
```

## Language Routing / 语言路由

- If `$ARGUMENTS` or the conversation is mainly Chinese, follow **中文命令流程** and read `${CLAUDE_PLUGIN_ROOT}/SKILL.zh.md`.
- Otherwise follow **English Command Flow** and read `${CLAUDE_PLUGIN_ROOT}/SKILL.md`.
- Parameter names stay English: `pdf`, `job-id`, `max-refs`, `strict`, `no-wait`, `output`.
- JSON keys, status labels (`REAL` / `LIKELY_REAL` / `NEEDS_REVIEW` / `LIKELY_FAKE` / `FAKE`), and reason codes stay English.
- 如果 `$ARGUMENTS` 或对话主要是中文，使用 **中文命令流程**。
- 否则使用 **English Command Flow**。

## English Command Flow

### 1. Pre-flight

Run the checks below in order. **Any failed check stops the flow — do not run the script.**

1. Check `AMINER_API_KEY` is set:

   ```bash
   [ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing" || echo "AMINER_API_KEY exists"
   ```

   If missing, tell the user to get a token from https://www.aminer.cn/open/board?tab=control and `export AMINER_API_KEY=<token>`. Never echo the token value.

2. Check Python dependency:

   ```bash
   python3 - <<'PY'
   import importlib.util
   missing = [name for name in ("requests",) if importlib.util.find_spec(name) is None]
   print("Missing: " + ", ".join(missing) if missing else "Python dependencies exist")
   PY
   ```

   If missing, instruct: `pip install -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"`.

3. Confirm the user supplied a local `.pdf` file path, or alternatively a `job-id` to fetch results for a previously submitted job. If neither, ask for one. **Never fabricate or download a PDF.**

### 2. Parse `$ARGUMENTS`

Accept structured fields and natural language together:

| Field | Values | Default | Meaning |
| --- | --- | --- | --- |
| `pdf` | absolute PDF path | required unless `job-id` is given | Local file to verify |
| `job-id` | `verify_YYYYMMDDTHHMMSSZ_<8hex>` | – | Fetch result for an existing job instead of uploading |
| `max-refs` | 1-100 | 50 | Max references to verify (upload only) |
| `strict` | yes / no | no | Stricter FAKE judgement (upload only) |
| `no-wait` | yes / no | no | With `pdf`: submit and return `job_id` without polling. With `job-id`: single fetch, no polling loop. |
| `timeout` | seconds | 600 | Overall polling timeout |
| `output` | path | – | Optional JSON output path |

If both `pdf` and `job-id` are missing, or the PDF path does not exist, stop and ask the user.

### 3. Run

Build the command from parsed args. For a fresh upload:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/verify_pdf.py" \
  --pdf "<pdf-path>"
```

For fetching an existing job:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/verify_pdf.py" \
  --job-id "<verify_...>"
```

Add flags only for values the user explicitly provided:

- `--max-refs N` when `max-refs` is set
- `--strict` when `strict: yes`
- `--no-wait` when `no-wait: yes`
- `--timeout N` when `timeout` is set
- `--output <path>` when `output` is set

### 4. Cross-index re-check

AMiner under-covers Chinese-language journals, monographs, standards and very recent preprints, and reports them as `LIKELY_FAKE` / `FAKE`. When `--output` was used, re-check the suspect records before presenting anything. Feed it the output of the previous pass, not the raw `result.json`:

| Input | Use when |
|---|---|
| `<dir>/report.website_verified.json` | the URL pass ran (step 2/3) — preferred |
| `<dir>/report.filtered.json` | the local non-reference filter ran but the URL pass did not |
| `<dir>/result.json` | neither pass produced a file (no `--output`, or nothing to filter) |

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/crosscheck.py" \
  --input "<dir>/report.website_verified.json" \
  --output "<dir>/report.refined.json" --lang en
```

- The script only relaxes verdicts (`FAKE` / `LIKELY_FAKE` → `NEEDS_REVIEW`). It never escalates, and it leaves records alone when they carry a URL or point at a dataset / software / standard registration.
- Audited records land in `refined_records`; the arrays you fed in keep their original values, so the "before" numbers are still there to compare against. Pass `--lang en` so `reason` strings and the terminal summary match the rest of this flow.
- Present both ratios — `refined_summary.original.hallucination_ratio` and `refined_summary.hallucination_ratio` — plus every `downgraded` / `coverage_boundary` record with its evidence (index, matched title, DOI).
- If `refined_summary.sources_failed > 0`, say those records were not re-checked this run and keep their original verdict. Never present them as confirmed fakes.
- Skip this step when no `--output` file exists. Never re-implement the matching by hand.

### 5. Present the Result

Stdout is JSON (the unwrapped record from `data[0]`, plus an auto-inlined `details` field when `is_finish=true`). Show the user:

- `job_id`
- `total`, `has_hallucination`, `hallucination_ratio`
- A short table built from `counts_by_status` (or top-level `REAL` / `LIKELY_REAL` / `NEEDS_REVIEW` / `LIKELY_FAKE` / `FAKE` counts)
- If `details.records[]` is present, list each FAKE / LIKELY_FAKE / NEEDS_REVIEW record's `title`, `first_author`, `year`, `key_reasons` — auto-fetched from `urls.result`, so the user does not have to follow the 5-minute OSS link
- If the payload contains `website_records[]` (from the URL / Website Citation Re-verification pass in SKILL.md), also list each website-type entry with its reachable URL and original `status`, and show `website_summary` (`total_website_citations`, `adjusted_hallucination_ratio`)
- If `refined_summary` is present, show the before/after hallucination ratio and every downgraded record with its evidence; a downgrade means "needs a human look", not "verified real"
- `urls.report` / `urls.result` if present, noting they may expire after `url_expire_seconds`
- The path written when `--output` was used

If the gateway returned a non-200 `code`, the script exited with an error, or the payload contains `details_fetch_error`, surface the error verbatim. Do not invent verdicts.

### 6. Render the HTML report card

When a result JSON file exists (via `--output`), generate a visual report with the standard renderer — never hand-write ad hoc HTML:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_report.py" \
  --input "<result-json>" --output "<same-dir>/report.html" --lang en
```

Prefer the `.refined.json`, then `.filtered.json`, when either exists. Tell the user the report path and offer to open it in the browser.

## 中文命令流程

### 1. Pre-flight

依次执行下列检查，**任何一项失败立即停止，不要运行脚本。**

1. 检查 `AMINER_API_KEY` 是否已设置：

   ```bash
   [ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing" || echo "AMINER_API_KEY exists"
   ```

   缺失则提示用户到 https://www.aminer.cn/open/board?tab=control 申请 token，然后 `export AMINER_API_KEY=<token>`。**禁止回显 token 值。**

2. 检查 Python 依赖：

   ```bash
   python3 - <<'PY'
   import importlib.util
   missing = [name for name in ("requests",) if importlib.util.find_spec(name) is None]
   print("Missing: " + ", ".join(missing) if missing else "Python dependencies exist")
   PY
   ```

   缺失则提示：`pip install -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"`。

3. 确认用户给了存在的本地 `.pdf` 路径，或者给了一个 `job-id` 用于查询已提交作业。两者都没有就主动追问，**不要自行编造或下载 PDF。**

### 2. 解析 `$ARGUMENTS`

同时支持结构化字段和自然语言：

| 字段 | 取值 | 默认 | 含义 |
| --- | --- | --- | --- |
| `pdf` | PDF 绝对路径 | 没给 `job-id` 时必填 | 要核验的本地文件 |
| `job-id` | `verify_YYYYMMDDTHHMMSSZ_<8hex>` | – | 不重新上传，只查已提交作业 |
| `max-refs` | 1-100 | 50 | 最多核验多少条参考文献（仅上传时有效） |
| `strict` | yes / no | no | 是否启用更严格的 FAKE 判定（仅上传时有效） |
| `no-wait` | yes / no | no | 与 `pdf` 连用：仅提交不轮询；与 `job-id` 连用：单次查询不循环。 |
| `timeout` | 秒 | 600 | 轮询总超时 |
| `output` | 路径 | – | 可选的 JSON 落地路径 |

如果 `pdf` 和 `job-id` 都缺失，或者 PDF 路径不存在，停下并向用户追问。

### 3. 运行

按用户实际给的参数拼命令。新上传：

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/verify_pdf.py" \
  --pdf "<pdf-path>"
```

只查已有作业：

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/verify_pdf.py" \
  --job-id "<verify_...>"
```

仅当用户显式提供时才加这些 flag：

- 给了 `max-refs` → `--max-refs N`
- `strict: yes` → `--strict`
- `no-wait: yes` → `--no-wait`
- 给了 `timeout` → `--timeout N`
- 给了 `output` → `--output <path>`

### 4. 跨库复核

AMiner 对中文期刊、专著、标准与刚上线的预印本覆盖不足，这些会落成 `LIKELY_FAKE` / `FAKE`。只要用了 `--output`，就在展示之前先复核一遍。输入要取**上一轮 pass 的产物**，不要直接把原始 `result.json` 喂进来：

| 输入 | 使用时机 |
|---|---|
| `<目录>/report.website_verified.json` | URL pass 跑过（第 2/3 步）——优先 |
| `<目录>/report.filtered.json` | 跑了本地非引用筛查、但没跑 URL pass |
| `<目录>/result.json` | 前两轮都没落文件（没给 `--output`，或没有可筛的记录） |

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/crosscheck.py" \
  --input "<目录>/report.website_verified.json" \
  --output "<同目录>/report.refined.json"
```

- 脚本只降不升（`FAKE` / `LIKELY_FAKE` → `NEEDS_REVIEW`）；带 URL 的记录、以及指向数据集 / 软件 / 标准登记的记录，一律不动。
- 复核结果写在 `refined_records`，你传进去的数组保持原值，降级前的数字随时可比。中文流程用默认 `--lang zh`；英文流程加 `--lang en`，`reason` 与终端摘要会跟着切换。
- 两个比例都要展示——`refined_summary.original.hallucination_ratio` 与 `refined_summary.hallucination_ratio`——并把每条 `downgraded` / `coverage_boundary` 记录连证据（索引源、匹配标题、DOI）一起列出。
- 若 `refined_summary.sources_failed > 0`，说明这些记录本次没有复核、维持原判，**不能**当成已确认伪造。
- 没有 `--output` 文件时跳过这一步；不要自己手写匹配逻辑。

### 5. 展示结果

脚本的 stdout 是 JSON（已拆掉网关信封，即 `data[0]` 这个记录；`is_finish=true` 时还会自动注入 `details` 字段）。向用户展示：

- `job_id`
- `total`、`has_hallucination`、`hallucination_ratio`
- 基于 `counts_by_status`（或顶层 `REAL` / `LIKELY_REAL` / `NEEDS_REVIEW` / `LIKELY_FAKE` / `FAKE` 计数）的状态小表
- 如果 `details.records[]` 存在，逐条列出 FAKE / LIKELY_FAKE / NEEDS_REVIEW 的 `title`、`first_author`、`year`、`key_reasons`（来自自动拉取的 `urls.result`），用户就不必去点 5 分钟过期的 OSS 链接
- 如果 payload 里有 `website_records[]`（来自 SKILL.md 中"URL / 网站型引用二次核验"步骤），逐条列出网站型引用及其可达 URL 与原始 `status`，并展示 `website_summary`（`total_website_citations`、`adjusted_hallucination_ratio`）
- 如果存在 `refined_summary`，展示复核前后的假引用比例，以及每条降级记录及其证据；降级意味着「需要人工看一眼」，不是「已核实为真」
- 响应里的 `urls.report` / `urls.result`，需要附注会在 `url_expire_seconds` 后过期
- 如果用了 `--output`，告诉用户落盘路径

如果网关 `code` 非 200、脚本以错误退出，或 payload 里出现 `details_fetch_error`，**原样汇报错误**，禁止伪造核验结论。

### 6. 渲染 HTML 报告卡

只要存在结果 JSON 文件（用了 `--output`），就用标准渲染器生成可视化报告——**不要临场手写 HTML**：

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render_report.py" \
  --input "<result-json>" --output "<同目录>/report.html" --lang zh
```

如果本地筛查生成了 `.filtered.json`，优先用它。有 `.refined.json` 时则优先用 `.refined.json`。告诉用户报告路径，并主动提出可以在浏览器里打开。
