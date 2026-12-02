# aminer-daily-paper 架构与接口梳理

> 命令 `/aminer-dp` ｜ 版本 1.1.2 ｜ 最近整理：2026-07-16
>
> 本文档梳理 `aminer-daily-paper` skill 的内部逻辑、对外接口调用，以及后端
> `datacenter-service-py` 的真实路由落点与内部上游依赖。skill 自身不实现推荐算法，
> 只负责「解析输入 → 调一次后端接口 → 渲染 Markdown」。

---

## 1. Skill 定位

面向 OpenClaw / Claude Plugin 类宿主的个性化论文推荐技能。

- 依赖：仅 `PyYAML`（见 `requirements.txt`）
- 不做：飞书卡片构建、多接口编排、发送逻辑（只产出 JSON 给宿主渲染）
- 入口：唯一脚本 `scripts/handle_trigger.py`

---

## 2. 目录结构

```
skills/aminer-daily-paper/
├── SKILL.md              # 触发与字段规则（模型阅读）
├── README.md             # 简要使用说明
├── requirements.txt      # PyYAML>=6.0
├── commands/
│   └── aminer-dp.md      # /aminer-dp 斜杠命令模板
├── prompts/
│   └── enrich.md         # 中文富化参考 prompt（可选，非主流程）
└── scripts/
    ├── handle_trigger.py # 唯一入口：解析 → 校验 → 调度
    ├── run_pipeline.py   # 取 token → 构造请求 → 调 API → 渲染 Markdown
    ├── rec5_api.py       # rec5 HTTP 调用 + 字段归一化
    ├── constants.py      # 默认 URL / TOP_K / 模板
    └── common.py         # JSON 读写工具
```

---

## 3. 执行链路

```
用户输入 (/aminer-dp ... 或 自然语言)
        │
        ▼
handle_trigger.py                    ← 宿主 / 模型调用的入口
  ├─ parse_trigger_text()            正则解析 topics/scholar/org/papers/size/language_sort 等
  ├─ _normalize_interface_payload()  字段校验与裁剪（aminer_author_id 必须 24 位 hex）
  └─ _run_pipeline()                 以 subprocess 启动 run_pipeline.py
        │
        ▼
run_pipeline.py
  ├─ resolve_token()                 从 AMINER_API_KEY 读 token
  ├─ build_api_request()             组装 rec5 请求 body
  ├─ call_rec5_api()          ★      唯一一次出站 HTTP（urllib + 重试）
  ├─ normalize_rec5_paper()          返回字段归一化
  ├─ _format_papers_as_markdown()    生成 reply_text (Markdown)
  └─ 写 outputs/papers_summarized.json、request_context.json
        │
        ▼
返回 JSON: { final_response: "TEXT", reply_text: <Markdown>, mode, paper_count }
```

---

## 4. 关键设计点

| 环节 | 说明 |
|------|------|
| 输入解析 | 支持结构化字段（`topics:`/`scholar:`/`org:`/`papers:`/`size:`/`language_sort:`）和自然语言兜底（`_infer_topics_from_free_text`、`_infer_scholar_from_free_text`） |
| `topics` 语义 | **保留用户原词**（中/英/混排直传），SKILL.md 明确禁止把中文主题私自翻译成不相关英文 |
| `language_sort` | 仅在用户明确要求「优先中文/英文」时才传 `zh`/`en`，否则字段不进请求 |
| `size` | 1–20；不传则跑默认 `DEFAULT_TOP_K=10`（可被 `config.yaml` 的 `search.top_k` 覆盖） |
| 多主题 | 由模型层决策：每个 topic group 调一次 `handle_trigger.py`，顺序执行后合并展示 |
| `aminer_author_id` | 强校验 24 位 hex；不合法直接返回提示，不调用接口 |
| 重试策略 | `call_rec5_api` 对 429/500/502/503/504 最多重试 2 次，间隔 `0.5×attempt` 秒 |
| 输出契约 | 只产出 JSON；`final_response="TEXT"` 时由宿主渲染 `reply_text` |

### 输入归一化中的边界

- `aminer_author_id` 非 24 位 hex → 返回 `mode: invalid_input`，不调接口
- `papers_file` 必须在 skill 目录内、且后缀为 `.json`（防目录穿越）
- 既不是 `/aminer-dp` 触发、也无任何 profile 输入 → 返回 `mode: help` 引导
- 上游返回 `profile_unavailable/missing_topics/no_bind_papers_or_experts_topic` 时，给出引导用户补方向的 onboarding 文案

---

## 5. Skill 调用的后端接口（唯一一个）

Skill 端**只调一个**外部接口，定义在 `scripts/constants.py` 与 `scripts/rec5_api.py`。

### `POST https://datacenter.aminer.cn/gateway/open_platform/api/v3/paper/rec5`

| 项 | 内容 |
|----|------|
| 鉴权 | Header `Authorization: <AMINER_API_KEY>`（开放平台 token，**非** Bearer） |
| Content-Type | `application/json;charset=utf-8` |
| 其它 Header | `User-Agent: aminer-rec/1.0`、`X-Platform: openclaw` |
| 代理 | `ProxyHandler({})` —— **强制不走系统代理**，避免本地代理干扰 |
| 超时 | 30s，可重试码 429/500/502/503/504 |

#### 请求体（`build_api_request` 只塞非空字段）

```json
{
  "aminer_author_id": "...",                  // 可选，24 hex
  "author_name": "Jie Tang",                  // 可选，英文常用名
  "author_org": "Tsinghua University",        // 可选，消歧用
  "topics": ["multimodal agents", "tool-use"],// 可选，保留原词
  "size": 5,                                  // 1–20
  "offset": 0,                                // 0–100
  "start_year": 2023,                         // 可选（skill 当前未透传）
  "end_year": 2026,                           // 可选（skill 当前未透传）
  "language_sort": "zh"                       // 可选，仅 zh/en
}
```

> 注：`build_api_request` 支持 `start_year/end_year/offset`，但 `run_pipeline.py`
> 实际只传 `aminer_author_id/author_name/author_org/topics/size/language_sort`，
> 所以 skill 生效字段子集更小。

#### 响应解析

`call_rec5_api` 兼容两种返回形态：

- `data` 为 list → 取 `data[0].papers` 与 `data[0].analyzed_topics`
- `data` 为 dict → 取 `data.papers` 与 `data.analyzed_topics`

每篇 paper 经 `normalize_rec5_paper` 归一为：

```
paper_id / arxiv_id / aminer_paper_id / aminer_paper_url / abs_url / pdf_url
title / year / authors / keywords / summary / structured_summary
famous_authors / aminer_author_profiles / author_entries / source / recommendation_reason
```

---

## 6. 后端真实路由落点（重要）

`datacenter-service-py` 里**没有**注册 `rec5` 路由。Skill 调用的
`.../open_platform/api/v3/paper/rec5` 是**网关 (gateway) 别名**，最终转发到后端统一推荐入口：

### 后端实际路由

网关将 `rec5` 别名转发到后端统一推荐入口（`AminerRecommendPapers` 处理器）；路由注册、控制器/实现分层与 Schema 定义均为后端服务内部结构，详见内部代码与合约文档。

**字段对齐性**：请求 Schema 的字段
（`aminer_author_id/author_name/author_org/topics/size/offset/start_year/end_year/language_sort/is_chinese`，
`size: 1–20`、`offset: 0–100`）与 skill 端完全一致。

即调用链为：

```
skill → 网关 rec5 → 后端 /search/paper/AminerRecommendPapers
```

skill 没有调用任何额外后端接口。

---

## 7. 后端内部上游接口（skill 不直接感知）

仅供了解全链路。后端推荐主入口按输入分两条链路，并触发若干上游调用：

| 上游接口 / 依赖 | URL | 用途 | 触发条件 |
|---|---|---|---|
| **recommend_v3 推荐服务**（内网） | 内网服务，地址经 `RECOMMEND_V3_URL` 环境变量注入（拓扑见内部文档） | 按用户 ID 走线上推荐系统取个性化论文 | 有 `user_id` 且**没有** topics 时优先走；失败则降级到 local_rec5 |
| **AMiner 人物搜索** | 内部 v3 网关（服务侧常量） | 把 `author_name` 解析成 scholar 实体 | 传入 scholar 身份时构建 profile |
| **学者论文列表** | 内部 v3 网关（服务侧常量） | 拉取学者历史论文做画像/代表作 | 构建 scholar profile |
| **论文详情批量** | 内部 v3 网关（服务侧常量） | 批量补全论文详情 | 召回后 enrichment |
| **学者详情批量** | 内部 v3 网关（服务侧常量） | 补全作者信息、`famous_authors` | 组装交付论文时 |
| **arXiv 检索**（local_rec5 召回源之一） | `https://export.arxiv.org/api/query`（`DEFAULT_ARXIV_API_URL`） | 按 query plan 并发召回近期 arXiv 论文 | local_rec5 链路（topics / scholar 或 recommend_v3 降级） |
| **ES 论文检索**（local_rec5 召回源之二） | 经内部 ES 检索服务（SearchPro）召回 | 关键词 + 标题混合召回 | local_rec5 链路 |

### 后端链路判定逻辑（概述）

```
推荐主入口(payload, user_id)
  │
  ├─ 判定走 recommend_v3：(有 user_id) 且 (没有 topics)
  │     ├─ 成功且非空 → source="recommend_v3"，直接返回
  │     └─ 失败/空 → 重建画像（纳入本地信号），落入 ↓
  │
  └─ local_rec5 链路：
        ├─ 召回：arXiv API + 内部 ES 检索并发（信号量 4）
        ├─ 合并去重 → 规则排序
        ├─ （可选）semantic rerank
        └─ 切片 → source="local_rec5"
```

最终统一封装为推荐数据结构，`source` 标记 `recommend_v3` 或 `local_rec5`，与 skill 端归一化输出的 `source` 字段对应。

---

## 8. 配置与依赖

### Skill 端

| 配置项 | 来源 | 默认 |
|--------|------|------|
| `AMINER_API_KEY` | 环境变量 / `config.yaml` 的 `aminer.token` | 必填 |
| `rec5_url` | `config.yaml` 的 `aminer.rec5_url` / `AMINER_REC5_URL` 环境变量 | `https://datacenter.aminer.cn/gateway/open_platform/api/v3/paper/rec5` |
| `search.top_k` | `config.yaml` | `DEFAULT_TOP_K = 10`（`constants.py`） |

运行时：`handle_trigger.py` 会把加载后的 config 写到 `outputs/runtime_config.yaml`，再由 `run_pipeline.py` 读取。

### 后端

- `RECOMMEND_V3_URL`、`RECOMMEND_V3_TIMEOUT_SEC`：后端服务内定义，环境变量可覆盖
- 其余上游 URL 均为后端服务侧常量

---

## 9. 速查结论

1. **Skill 逻辑**：5 个脚本，`handle_trigger.py`（解析+校验+调度）→ `run_pipeline.py`（取 token、构造请求、调 API、归一化、生成 Markdown）→ 返回 JSON。依赖仅 PyYAML。
2. **Skill 对外只调 1 个接口**：`POST https://datacenter.aminer.cn/gateway/open_platform/api/v3/paper/rec5`，`AMINER_API_KEY` 鉴权。
3. **该接口是网关别名**：后端真实路由为内部搜索服务的 AminerRecommendPapers 处理器，字段与 skill 完全对齐。
4. **后端内部上游接口**（skill 不直接调用）：recommend_v3 内网服务、AMiner 人物搜索/学者论文列表/论文详情批量/学者详情批量、arXiv API、内部 ES SearchPro —— 共 6 类上游依赖。
