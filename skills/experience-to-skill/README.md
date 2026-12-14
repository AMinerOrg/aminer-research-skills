# Experience-to-Skill

将 AI 助手完成任务时的执行证据整理成可复用规则，下次遇到类似任务时，按当前状态选择步骤和参数。支持经验学习（learn）、流程复用（apply）和规则维护（maintain），适用于上传、导出、发布等多阶段操作。

本文件统一说明功能、使用方法、数据结构、实现和测试结果。Agent 入口为 [SKILL.md](SKILL.md)，中文入口为 [SKILL.zh.md](SKILL.zh.md)。

## 使用方法

需要 Python 3.10+，使用标准库，无需 API Key。向 Agent 提供当前项目的日志、工具反馈和产物，并说明要学习或复用的流程：

> 把这次上传的成功步骤和恢复过程整理成规则，保存到当前项目的经验库，下次上传时复用。

从用户项目目录执行，`SKILL_ROOT` 替换为本技能的真实目录：

```bash
python3 "SKILL_ROOT/scripts/experience.py" --store .experience-to-skill init
```

Agent 先将实际观察填入[证据模板](assets/episode-template.json)，保存为 `episode.json`；再改写[规则模板](assets/rule-template.json)，保存为 `rule.json`。模板内容是虚构示例，须以本次执行证据替换。

```bash
python3 "SKILL_ROOT/scripts/experience.py" --store .experience-to-skill record --file episode.json
python3 "SKILL_ROOT/scripts/experience.py" --store .experience-to-skill put --file rule.json
python3 "SKILL_ROOT/scripts/experience.py" --store .experience-to-skill query --environment project/service --text "上传超时" --compact
```

规则初始可为 `candidate`；实际执行成功且通过产物检查后，附验证证据设为 `verified`。查询默认只返回已验证规则，学习或诊断时增加 `--include-candidates`。需要特定版本或权限时，查询应传对应的 `--version` 和 `--permission`。

## 数据结构与实现

脚本将不可变执行证据和带修订号的规则追加到项目经验库的 `events.jsonl`。写锁保护读写，修订号检查并发更新，历史修订保留。

| 对象 | 主要字段与用途 |
|---|---|
| 作用域 `scope` | `environment` 为精确项目/服务标识，可附 `version`、`permissions`；同一规则 ID 的作用域固定 |
| 执行证据 Episode | `id`、`scope`、`goal`、`steps`、`outcome`、`verification`、`source` |
| 观察步骤 `steps` | 每步含观察列表 `before`、操作 `action`、反馈列表 `after` 和未知项 `unknowns` |
| 规则 Rule | `id`、`title`、`scope`、`trigger`、`kind`、`status`，以及参数、前提、流程、效果和验证方法 |
| 规则流程 | `parameters`、`preconditions`、`observations`、`unknowns`、`procedure`、`expected_effects`、`verification`、`failure_modes` |
| 执行表 `action_map` | 按 `state` 指定 `operation`、参数 `args` 和预期效果 `expect` |
| 证据与修复 | `evidence_refs.supporting` / `contradicting` 引用证据；`resolution` 解释反例并引用新的成功验证 |
| 覆盖范围 `coverage` | `covered_conditions`、`uncovered_conditions`、`fallback: general-solving`；样本次数放入可选 `validation_limits` |

`outcome` 为 `success`、`failure` 或 `unknown`；对应 `verification.passed` 为 `true`、`false` 或 `null`，并保存实际检查结果。`kind` 为 `workflow`、`dynamics` 或 `failure-recovery`。`procedure` 每步包含 `action`、`expected`、`branches`，无分支时使用 `[]`。完整可填写结构见两个 JSON 模板。

规则状态为 `candidate`（待验证）、`verified`（已验证）、`needs-review`（被反例挑战）或 `retired`（停用）。作用域改变时创建新规则；解决反例后用新的验证证据支持修订。

复用分三步：检索同作用域规则、核对当前前提、绑定当前参数。查询先过滤环境/版本/权限，再按文字相关程度排序；自然语言前提由 Agent 判断。执行表中的参数来源使用：

```json
{
  "state": "sealed",
  "operation": "publish",
  "args": {"receipt": "$state.bindings.receipt", "label": "$task.label"},
  "expect": "发布完成"
}
```

`next` 检查规则、作用域和对象，解析当前任务与状态中的参数，返回操作建议，由 Agent 调用实际工具。未覆盖状态交回一般求解；循环依据当前响应中的继续/结束条件。

## 命令速查

所有命令均以 `python3 "SKILL_ROOT/scripts/experience.py" --store STORE` 开头。

| 子命令 | 用途 |
|---|---|
| `init` | 创建经验库，保留已有记录 |
| `record --file episode.json` | 保存执行证据；证据 ID 唯一 |
| `put --file rule.json` | 保存规则；更新时增加 `--expected-revision N --reason "说明"` |
| `query --environment project/service --text "目标或错误" --compact` | 默认返回最多三条已验证规则；可加版本、权限或候选开关 |
| `show RULE_ID` / `show RULE_ID --history` | 读取当前规则或修订历史 |
| `next RULE_ID --state-file state.json --task-file task.json` | 解析当前阶段的操作与参数 |
| `status RULE_ID --status needs-review --contradiction EPISODE_ID --expected-revision N --reason "说明"` | 记录反例并调整生命周期 |
| `audit` | 检查日志、证据引用与修订序列 |

`task.json` 包含当前 `environment`、`version`、`permissions`、`object_id` 及任务参数；`state.json` 包含对应作用域、`object_id`、`phase` 和 `bindings`。JSON 引用作为数据路径解析。

例如，前述执行表可以使用以下两个文件。环境、版本和对象一致，回执取自当前状态：

```json
{"environment":"project/service","version":"v1","permissions":[],"object_id":"new-object","label":"result.json"}
```

```json
{"environment":"project/service","version":"v1","object_id":"new-object","phase":"sealed","bindings":{"receipt":"current-receipt"}}
```

命令输出 JSON；参数、证据或文件错误输出到 stderr 并返回退出码 2。默认只读查询不改变证据，`next` 不执行服务请求。真实经验库保存在用户项目中。

## 测试样例与结果

在本技能目录运行：

```bash
python3 -m unittest discover -s tests -v
```

保留的 8 项回归测试全部通过，使用临时经验库，覆盖证据约束、作用域隔离、规则验证与修订、反例处理、日志完整性、并发写入和当前参数绑定。另从独立项目实际完成 JSON 去重排序、证据记录、规则验证、检索和新对象参数绑定，审计通过。本次精简复核日期为 2026-12-14。

历史对照使用五种模拟工作流的十项任务，两组在相同模型配置、初始状态和预算下各执行一次。完成以实际流程和下载产物检查为准，经验检索计入调用。

| 指标 | 无 Skill | 有 Skill |
|---|---:|---:|
| 完成任务 | 5/10 | 10/10 |
| 总接口调用 | 85 | 77 |
| 被服务拒绝的调用 | 10 | 0 |

完成率提高 50 个百分点，总调用减少 9.4%。提前学习使用 140 次服务调用，单独计算。历史数据记录日期为 2026-12-01；原始经验日志首条时间戳为 `2026-12-01T07:52:09.625692+00:00`，日期沿用采集端记录。

完整录制环境属于历史评测资料，当前包保留运行代码、模板和独立回归测试。原 `private-state.json` 等录制文件已移除，测试每次在临时目录生成状态，以脚本所在文件位置解析资源；不再读取 `memory.script` 或依赖采集机器目录。

## 文件说明

| 路径 | 内容 |
|---|---|
| `SKILL.md` / `SKILL.zh.md` | 中英文 Agent 入口 |
| `README.md` | 功能、使用、实现与测试的统一说明 |
| `scripts/experience.py` | 完整运行实现 |
| `assets/` | 两份完整 JSON 模板 |
| `tests/test_experience.py` | 自包含回归测试 |
| `agents/openai.yaml` | Agent 列表显示信息 |
