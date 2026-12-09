# 算法与配置参考

## 默认流程

`ranker.semantic.apply_semantic_order` 校验输入、检查硬约束、合并重复项，再按 Agent 的语义顺序输出 Top-K。处理记录保存在 `audit`。

| 约束字段 | 操作符 |
| --- | --- |
| `license`、`language`、`source_type`、`domain` | `eq`、`neq`、`in`、`not_in`、`contains` |
| `price` | `eq`、`neq`、`gte`、`lte`、`in`、`not_in` |
| `open_access` | `eq`、`neq` |
| `published_at`、`updated_at` | `gte`、`lte`，按 UTC 时刻比较 |

字符串区分大小写。空值或缺失值按 `on_unknown` 进入 `review` 或 `exclude`；0 和 false 按已知值处理。URL 规范化包含主机名小写、默认端口及跟踪参数清理。重复项由稳定 ID 选取代表，语义顺序映射到代表项。

## 可选评分流程

```bash
python scripts/rank.py rank --input examples/production-input.json --output ranked.json
python scripts/rank.py planning-context --input examples/production-input.json --output planning-packet.json
python scripts/rank.py plan --input examples/production-input.json --output policy.json
```

规划按“场景 → 维度 → 权重”进行，选择 3–7 个维度并包含 `relevance`。默认相关性下限 0.20、单维上限 0.65、相对所选基准的调整范围 ±0.10，经过有界投影使权重和为 1。

模式：`fast` 使用固定模板；`adaptive` 接收 Agent 提案；`advanced` 支持更详细的任务取舍说明。模板包含 balanced、production、research、news、learning、market、open_source。

配置在 [default.json](../config/default.json)。`dimensions` 包含维度定义、所需证据、0–4 级量表、评分器和缺失先验；证据型评分按等级除以 4 归一化。新维度加入注册表后，可由模板或策略提案选择。

| 维度 ID | 含义 |
| --- | --- |
| `relevance` | 需求相关性 |
| `credibility` | 来源及主张的证据支持 |
| `quality` | 内容完整性与实用性 |
| `freshness` | 相对参考时间的时效性 |
| `user_fit` | 明确用户偏好的适配度 |
| `production_readiness` | 生产使用成熟度 |
| `maintenance_activity` | 持续维护情况 |
| `documentation_quality` | 文档覆盖和可用性 |
| `community_health` | 社区参与和治理 |
| `methodological_rigor` | 方法严谨性 |
| `evidence_quality` | 证据强度与可复现性 |
| `clarity` | 讲解清晰度 |
| `example_completeness` | 示例完整度 |
| `representativeness` | 样本及信息覆盖 |
| `value_for_money` | 相对预算的收益 |

评分、融合与多样性公式：

```text
effective_i = confidence_i * raw_i + (1-confidence_i) * prior_i
weighted_score = sum(weight_i * effective_i)
freshness = exp(-ln(2) * age_days / half_life_days)
RRF(d) = sum(1 / (60 + source_rank(d)))
final_score = (1-alpha) * weighted_score + alpha * normalized_RRF
MMR(d) = (1-lambda) * final_score - lambda * max_selected_similarity
```

默认 RRF 融合比例为 0.10，至少两个来源列表时启用；归一化分母为来源列表数除以 61。MMR 多样性惩罚为 0.20，相似度采用词元集合 Jaccard。

外部评分放入 `candidate.assessments[dimension_id]`，包含 `score`、`confidence`、`evaluator` 和 `evidence`。证据路径使用 JSON Pointer，如 `/content`；`quote` 可填写原文片段。完整输入和输出协议见 [schemas](../schemas/)。

自定义配置通过 `--config path.json` 传入。默认语义流程与可选评分流程使用独立入口。
