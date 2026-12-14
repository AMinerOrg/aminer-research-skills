# Search Result Ranker

将已有搜索候选整理为符合需求的推荐清单。Agent 比较内容含义、给出语义顺序，程序检查条件、合并重复结果并截取前 K 项。适用于论文筛选、教程推荐和项目选型；候选检索与网页抓取由上游完成。

本文件统一说明功能、输入输出、实现、样例和测试结果。Agent 入口为 [SKILL.md](SKILL.md)，中文入口为 [SKILL.zh.md](SKILL.zh.md)。

## 安装与立即运行

使用 Python 3.10+，无需 API Key。在技能目录安装依赖并运行样例：

```bash
python3 -m pip install -r requirements.txt
python3 scripts/apply_order.py --input examples/minimal-input.json --ranking examples/minimal-ranking.json --output ranked.json
```

样例包含一份向量检索教程和一份园艺资料。Agent 的排序文件只选择教程；结果首项为 `guide`，推荐理由来自排序文件，未选但通过条件检查的候选记入 `audit.unranked_eligible_ids`。

依赖为 `jsonschema>=4.18,<5`，与仓库安装说明一致。实现使用其 `Draft202012Validator`、`FormatChecker` 接口，本次回归使用 4.25.1；`>=4.18` 指定最低版本，`<5` 将尚未验证的下一主版本排除。

## 输入与输出

向 Agent 提供需求、全部候选、筛选条件和返回数量，例如：

> 对这些论文候选按与我的研究问题的相关程度排序，去重后推荐前 5 项，并说明理由。

请求 JSON 的主要字段：

| 字段 | 含义 |
|---|---|
| `schema_version`、`request_id`、`query` | 协议版本（`1.1.0`）、请求标识和用户需求 |
| `context.as_of` | 带时区的参考时刻，用于日期比较 |
| `candidates` | 候选列表，最多 1,000 项；每项含唯一 `id`、`source_type`、`title` 及 `snippet` 或 `content` |
| 候选可选字段 | `url`、`metadata`；可选评分模式还可使用 `assessments` 和 `source_ranks` |
| `constraints` | 条件列表；每项含 `field`、`operator`、`value`、`on_unknown` |
| `top_k` | 返回数量，默认 5，最大 100 |

完整请求见 [minimal-input.json](examples/minimal-input.json)。Agent 将所有应保留候选按优先级写入 `agent-ranking.json`，程序再截取数量：

```json
{
  "ranked_ids": ["guide"],
  "reason": "教程直接回答需求，园艺资料与问题无关。"
}
```

```bash
python3 scripts/apply_order.py --input request.json --ranking agent-ranking.json --output ranked.json
```

如果排序文件外层是 `{"cases": [...]}`，`apply_order.py` 会自动取出其中唯一的一项；`cases` 中多于一项时报错退出。

`ranked_results` 保存推荐名单，`recommendation_reason` 保存理由，`review_required` 与 `excluded_results` 保存复核和排除项；`audit` 记录筛选、去重及语义顺序映射。Python 接口为 `ranker.semantic.apply_semantic_order(request, ranking)`。

## 实现与条件规则

默认流程依次校验输入、规范化候选、检查条件、精确去重、映射 Agent 排序和截取 Top-K。程序保持语义顺序，候选未被 Agent 选中时不使用启发式分数补位。

| 条件字段 | 操作符 |
|---|---|
| `license`、`language`、`source_type`、`domain` | `eq`、`neq`、`in`、`not_in`、`contains` |
| `price` | `eq`、`neq`、`gte`、`lte`、`in`、`not_in` |
| `open_access` | `eq`、`neq` |
| `published_at`、`updated_at` | `gte`、`lte`，统一为 UTC 时刻比较 |

缺失或空值按 `on_unknown` 进入 `review` 或 `exclude`；0 和 false 是已知值。字符串区分大小写。URL 规范化清理跟踪参数和片段，合并主机名大小写、默认端口等差异；规范化 URL 相同，或文本相同（忽略大小写，且不少于 40 个字符）的结果合并，保留语义顺序对应的代表项；短于 40 个字符的相同文本只有在 URL 也相同时才会合并。

候选 ID 必须来自输入。程序拒绝重复 ID、无效 JSON 数值、缺失正文、无时区日期及不符合协议的字段；输出路径不能覆盖输入文件。所有处理均在本地完成。

## 可选评分与融合

用户明确要求按评分、来源排名或多样性选择时，可使用独立入口：

```bash
python3 scripts/rank.py rank --input examples/production-input.json --output ranked.json
python3 scripts/rank.py planning-context --input examples/production-input.json --output planning-packet.json
python3 scripts/rank.py plan --input examples/production-input.json --output policy.json
```

配置集中于 `config/default.json`。模式为 `fast`、`adaptive`、`advanced`，模板包含 balanced、production、research、news、learning、market、open_source。规划选择 3—7 个维度，包含相关性；默认相关性权重下限 0.20、单维上限 0.65，相对基准调整范围为 ±0.10，归一化后总和为 1。

评分按置信度与缺失先验加权；日期按半衰期衰减。多来源排名可用 RRF 融合，短清单可用 MMR 平衡分数与内容重复。默认融合比例 0.10、多样性惩罚 0.20。该入口独立于默认语义顺序后处理。自定义配置使用 `--config path.json`。

## 测试样例与结果

在本技能目录运行：

```bash
python3 -m unittest discover -s tests -v
```

保留的 69 项回归测试全部通过，覆盖输入和 JSON Schema、条件筛选、时区、零价格与 false、去重、语义顺序、可选权重/融合、命令行和两个小型输入的固定排序结果。另从独立目录实际运行五候选推荐任务，许可证复核、URL 去重和互补材料推荐均完成；候选中的指令作为文本处理。本次精简复核日期为 2026-12-14。

历史对照使用十个人工编写并标注相关程度的场景，两组各生成一次，共二十份输出。模型为 `gpt-6.2-sol`，推理配置 `none`，CLI 0.166.0；两组候选输入和评分方法相同。

| 指标 | 无 Skill | 有 Skill |
|---|---:|---:|
| NDCG@5（越相关越靠前，满分 1） | 0.9440 | 0.9606 |
| Recall@5（合格相关材料覆盖率） | 81.67% | 91.67% |
| 条件违规率 / 重复率 | 0 / 0 | 0 / 0 |
| 平均返回条数 | 1.4 | 1.7 |
| 平均耗时 | 11.59 秒 | 14.46 秒 |

覆盖率提高 10 个百分点，排序质量相对提高 1.75%，代价为平均多用 2.87 秒。收益来自多保留有用的背景材料。对照数据采集日期沿用保存记录的 2026-11-30；本表为历史结果，本次精简通过上述回归测试和样例命令验证。当前包不附整套模型响应、重复生成输出及评测采集工具。

## 文件说明

| 路径 | 内容 |
|---|---|
| `SKILL.md` / `SKILL.zh.md` | 中英文 Agent 入口 |
| `README.md` | 功能、协议、实现与测试的统一说明 |
| `scripts/apply_order.py` | 默认语义顺序后处理 |
| `scripts/rank.py`、`ranker/` | 可选评分 CLI 及共用运行模块 |
| `config/default.json`、`schemas/` | 运行所需配置与协议 |
| `examples/` | 两份小型请求和一份语义顺序样例 |
| `tests/` | 三个自包含回归测试文件 |
| `requirements.txt` | Python 依赖约束 |
