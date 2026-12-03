# 数据源

四个源全部免 API key，全部走 HTTPS，响应写本地缓存（默认 30 天）。

## 1. 端点与特点

| 源 | 端点 | 覆盖强项 | 弱项 |
|---|---|---|---|
| Crossref | `api.crossref.org/works` | DOI 权威、期刊论文、元数据规范 | 重复登记多、年份偶有错标 |
| OpenAlex | `api.openalex.org/works` | 覆盖面最广、机构与引用关系 | 新论文入库有延迟 |
| DBLP | `dblp.org/search/publ/api` | 计算机会议/期刊极准 | 非 CS 领域几乎不覆盖 |
| arXiv | `export.arxiv.org/api/query` | 预印本、最新工作 | 无正式出版信息、无 DOI |

实测注意：

- Crossref 对同一标题可能返回多条重复记录，年份取的是登记日期而非发表年份
  （实测 "Attention Is All You Need" 返回的三条全是 2025 年登记）。
  判定时已把年份接近度纳入候选选择，但这类噪声仍会让结果停在 `LIKELY_REAL`。
- DBLP 有反爬策略，频繁请求可能返回 HTML 而非 JSON，表现为 `error`。
- arXiv 只覆盖预印本，且同一论文的 v1/v2 会有不同提交日期。

## 2. 限流与礼貌

| 源 | 建议间隔 | 说明 |
|---|---|---|
| Crossref | 0.25 s | 无 key 也可用，建议带 mailto |
| OpenAlex | 0.25 s | 带上 `--mailto` 进入礼貌池，额度更高 |
| DBLP | 1 s | 较敏感，百条以上建议只查 CS 相关 |
| arXiv | 3 s | 官方要求，过快会被临时封禁 |

代码内建全局 0.25 s 间隔（`sources.MIN_INTERVAL`），arXiv 建议单独放慢。
批量任务请务必用缓存，重复运行会直接读缓存不发请求。

## 3. 缓存

- 位置：`--cache`，默认 `.citation-cache/`
- 键：URL 的 SHA-1 前 20 位
- 有效期：30 天
- 离线：`--offline` 只读缓存，未命中直接视为查询失败

缓存的是**原始 HTTP 响应**，不是判定结果。改规则后重跑，会用同一批原始数据重新判定，
便于对比规则改动的影响。

## 4. 如何加新源

在 `scripts/sources.py` 里实现一个函数，返回 `list[Candidate]`：

```python
def query_semantic_scholar(query: str, rows: int = 3, cache_dir: str | None = None):
    url = f'https://api.semanticscholar.org/graph/v1/paper/search?query={...}&limit={rows}'
    data = _http_json(url, cache_dir)
    ...
    return [Candidate(source='s2', title=..., authors=[...], year=..., doi=..., url=...)]
```

然后注册：

```python
SOURCES['s2'] = query_semantic_scholar
```

注意：

1. 作者只保留**姓氏小写**，与 `normalize.split_authors` 的输出保持一致。
2. 单源失败必须抛 `SourceError`，不要吞掉——判定引擎要靠它区分"没查到"与"查失败"。
3. 请求前调用 `_throttle()`，响应交给 `_http_json` 自动缓存。

## 5. 不用 LLM 的理由

- 判定必须可复现：同一个输入、同一批缓存，任何人跑都应得到同一结果。
- 判定必须可解释：报告要能指出"因为标题匹配但作者不重合"这类具体理由。
- 成本：一份 200 条参考文献的综述，用 LLM 逐条核验成本高且不稳定。
- 更重要的是：让 LLM 判断"这条引用是否被 LLM 编造"，存在同源偏差。

## 6. 可选依赖

| 依赖 | 用途 | 是否必需 |
|---|---|---|
| `pypdf` | 解析 PDF 输入 | 否 |
| 其他 | —— | 全部不需要 |

标准库即可完成全部核心功能，这是刻意的设计：装到任何 agent 环境里都不该因为依赖失败而跑不起来。
