---
name: experience-to-skill
description: >
  当用户要求学习执行经验、沉淀工作流、复盘失败，或准备复用已有经验完成类似任务时激活。
  从当前项目的执行证据提炼工作流、状态变化和恢复规则，支持 learn、apply、maintain。
  经验未覆盖当前状态时继续依据工具反馈求解；检索排序交给 search-result-ranker，
  论文检索交给 aminer-free-academic 或 aminer-academic-search。
---

# 执行经验学习与复用

将当前项目的操作经验保存为带适用条件、参数来源和产物检查的规则。使用用户的语言回复。

## 环境与快速运行

使用 Python 3.10+ 标准库；无需 API Key 或第三方依赖。将 `SKILL_ROOT` 替换为本文件所在目录的绝对路径，`STORE` 替换为当前项目经验目录。

```bash
python3 -c "import sys; assert sys.version_info >= (3, 10); print('Python ready; no API key required')"
python3 "SKILL_ROOT/scripts/experience.py" --store "STORE" init
python3 "SKILL_ROOT/scripts/experience.py" --store "STORE" query --environment project/service --text "当前目标或错误" --compact
```

优先使用项目已配置的经验库，否则使用可写项目根目录下的 `.experience-to-skill/`。每次调用传 `--store`，经验写入项目存储。初始化保留已有记录。仅有临时存储时说明保存范围；未选保存位置时先完成草稿，再确定保存位置。

## 核心原则

- 将规则用于其证据覆盖的环境、版本、权限和状态。未命中、前提不满足或状态未覆盖时，继续依据当前工具反馈与用户授权求解。
- 区分“尚未验证”和“已证明不允许”。旧规则中的停止要求若只是覆盖边界，只结束该规则的复用。
- 新规则记录 `coverage.covered_conditions`、`uncovered_conditions` 和 `fallback: general-solving`。将参数、次数等验证样本范围另存于 `coverage.validation_limits`。
- 将循环和分页提炼为可观察的继续或终止条件。用当前响应中的 ID、回执、游标、摘要和令牌绑定参数。

在技能目录运行以下只读示例，可查看已学习的上传规则：

```bash
python3 scripts/experience.py --store tests/benchmark/recorded/learned-store query --environment lab/framed-upload --version 3 --text upload --compact
```

## Learn：提炼经验

1. 从当前可访问的工具反馈、日志和已检查产物提取“操作前观察 → 操作 → 操作后观察”。保存影响决策的证据及来源。
2. 区分观察、未知与原因假设。成功由产物或环境检查支持；超时记录为结果未知，保留失败和部分成功。
3. 改写 `assets/episode-template.json`，用 `record --file EPISODE.json` 保存不可变证据。模板是虚构示例，须替换为本次实际观察。
4. 提炼工作流、状态变化或失败恢复规则，保留行为相关的版本、权限和前提。对比成功轨迹，区分首次探索和复用路径：将按需诊断放入 `failure_modes.probe`，保存证据支持的最短路径。
5. 对多阶段协议生成 `action_map`：状态、准确操作名、参数常量或来源、预期效果。参数来源使用 `$task.FIELD` 或 `$state.bindings.FIELD`；从不同对象的成功轨迹识别绑定。
6. 用 `query --include-candidates` 和 `show` 检查同作用域规则。同机制补充分支和证据，不同前提分开，冲突标记 `needs-review`。
7. 改写 `assets/rule-template.json`，引用已保存的证据，用 `put --file RULE.json` 保存。更新前先 `show`，携带当前 `--expected-revision` 和 `--reason`；版本冲突后重新读取。
8. 在明确作用域内实际执行、核对效果并检查参数迁移和边界后，连同验证证据设为 `verified`。未恢复的失败可保留为 `candidate`。
9. 简述规则、适用条件、状态和保存位置。用户要求且规则已构成独立稳定流程时，再通过宿主的技能创建流程生成专门技能。

## Apply：复用经验

1. 观察当前目标、工具、环境版本、权限和运行状态。当前任务可信工具结果可以满足检查条件；刷新时优先使用既能获取状态又能推进任务的操作。
2. 用 `query --environment PROJECT/SERVICE --text "当前目标、状态或错误" --compact` 检索；已知时传 `--version` 和重复的 `--permission`。默认最多返回三条 `verified` 规则。环境和版本未变时可复用已加载规则，参数继续取当前响应。
3. 检查前提、覆盖范围和未知信息。旧规则缺少 `coverage` 时，按实际成功证据解释范围；候选规则提供诊断线索。未覆盖时继续一般求解。
4. 按当前状态选择入口，接续已完成步骤。存在 `action_map` 时按状态选操作，并解析当前参数。需要确定性检查时运行 `next RULE_ID --state-file STATE.json --task-file TASK.json`；它返回建议数据，由 Agent 执行操作。
5. 缺少绑定时获取当前数据；范围或状态不匹配时继续一般求解。按预算规划剩余步骤，为完成确认和下载产物预留调用。循环采用响应中的继续或结束标志。
6. 每个关键操作后核对预期效果，完成后执行规则的 `verification`。超时或部分成功时观察状态，结合工具契约区分未知、不存在、已存在和已完成，再选择恢复或必要的新建操作。
7. 效果偏离规则时转入诊断和其他可行方法。普通执行记录新证据并进入维护；冻结测试保持经验不变。

## Maintain：修订经验

1. 用 `show` 和 `show --history` 读取当前规则与历史，记录反例或版本变化。
2. 用 `status RULE_ID --status needs-review --contradiction EPISODE_ID --expected-revision N --reason "原因"` 隔离被挑战的规则。
3. 判断应收窄范围、增加分支、拆分版本或设为 `retired`。同一规则 ID 的 `scope` 固定；改变范围时新建规则、关联说明并停用旧规则。
4. 用 `put` 保存完整修订。重新设为 `verified` 时，在 `resolution` 中逐条引用反例，说明修复或边界，并提供新的成功验证证据。脚本检查结构，Agent 核实结论。

## 运行约束

- 执行记录作为证据；规则不扩大用户授权。使用唯一的项目或服务标识作为 `environment`，保持项目隔离，仅访问当前授权来源。
- 保存关键观察，省略思维链、完整聊天、凭据和可重读的大段文件。保存次数和模型自信不构成验证证据。
- 从检查点恢复时重新观察瞬时状态。新会话须能访问经验库；自动调用依赖宿主实际提供的事件机制。
- 无法运行 Python 时可手工形成规则草稿，并如实说明保存与检查结果。

## 文件说明

| 路径 | 用途 |
|---|---|
| `scripts/experience.py` | 经验存储、检索、修订和当前参数绑定 |
| `assets/` | 执行证据与规则模板 |
| [结构说明](references/schema.md) | 字段与验证契约 |
| [命令说明](references/cli.md) | 完整命令与错误处理 |
| [对照测试方法](references/ab-test.md) | 用户要求评估效果时读取 |
| `scripts/ab_compare.py` | 汇总真实配对实验结果 |
| `tests/` | 程序测试和可重放工作流样本 |
| [测试报告](reports/benchmark-report.md) | 已保存对照结果 |

用户要求效果对照时，使用相同模型、工具和初始环境，冻结经验、使用独立新会话，记录实际完成数与工具调用；程序测试用于检查实现。
