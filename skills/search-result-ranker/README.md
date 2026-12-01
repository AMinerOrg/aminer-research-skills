# Search Result Ranker

把已有搜索结果整理成符合需求的 Top-K 推荐清单。适用于开源项目选型、教程推荐、论文筛选和内部知识库结果整理。搜索与网页抓取由上游工具完成。

## 功能与流程

```text
需求 + 候选结果 + 筛选条件
          ↓
Codex 比较语义相关性、给出排序
          ↓
程序检查硬约束、去重、截取 Top-K
          ↓
推荐清单 + 理由 + 待复核项 + 处理记录
```

- **语义排序**：比较候选对实际需求的帮助，优先直接证据，兼顾互补信息。
- **条件筛选**：检查许可证、价格、日期、语言、域名等输入条件；缺失信息按配置进入复核或排除。
- **去重**：合并规范化 URL 或文本相同的结果，保留 Codex 的排序顺序。
- **结果输出**：返回排名、推荐说明、排除原因和审计记录。

## 安装与使用

Python 3.10+。将整个文件夹放入 `~/.codex/skills/search-result-ranker`，安装依赖：

```bash
python -m pip install -r requirements.txt
```

向 Codex 提供需求与已有候选：

> 使用 $search-result-ranker 筛选以下候选，推荐前 5 项，要求许可证为 MIT 或 Apache-2.0。

候选包含 `id`、`source_type`、`title` 和 `snippet`/`content`；可附 URL、许可证、价格、日期等元数据。请求使用带时区的 `context.as_of` 指定参考时间，`top_k` 指定返回数量。

Codex 将排序保存为 `agent-ranking.json`：

```json
{
  "ranked_ids": ["guide", "overview"],
  "reason": "教程直接回答需求，概览提供补充信息。"
}
```

执行后处理：

```bash
python scripts/apply_order.py --input request.json --ranking agent-ranking.json --output ranked.json
```

现成示例：

```bash
python scripts/apply_order.py --input evaluation/benchmark-10/inputs/s07-chinese.json --ranking evaluation/benchmark-10/codex-plus-skill/s07-chinese.json --output ranked.json
```

Python 接口：`ranker.semantic.apply_semantic_order(request, ranking)`。协议位于 [schemas](schemas/)，支持最多 1,000 个候选和 Top-K 100。

## 测试

[测试报告与 10 组输入输出](evaluation/benchmark-10/REPORT.md)包含完整示例及裸 Codex 对照。

```bash
python scripts/compare_semantic_skill.py
python -m unittest discover -s tests -v
```

## 高级选项

动态维度、权重规划、RRF 和 MMR 通过 `scripts/rank.py` 调用，配置位于 `config/default.json`。见[算法与配置参考](references/ALGORITHMS.md)。
