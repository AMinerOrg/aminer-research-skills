# Experience-to-Skill

将 Agent 的执行经验沉淀为可复用的工作流、状态转移规则和失败恢复方法。

每条经验记录适用环境、当前状态、下一步操作、参数来源和完成检查。Agent 在后续任务中读取经验，用当前返回的回执、游标和摘要继续执行；遇到新情况时继续求解，并把新结果写回经验库。

## 使用方式

让 Agent 读取 [SKILL.md](SKILL.md)，并指定当前项目的经验目录。

| 模式 | 示例请求 | 产物 |
|---|---|---|
| learn | “把刚才成功的上传流程和排障过程沉淀下来。” | 执行证据、可复用规则 |
| apply | “使用已有经验完成这次上传。” | 按当前状态选择的操作与参数 |
| maintain | “接口行为变化了，更新这条经验。” | 保留证据历史的规则修订 |

经验库保存为 UTF-8 JSONL，配套脚本使用 Python 3.10+ 标准库。

## 立即体验

在本目录执行，检索测试中学到的上传工作流：

```powershell
python scripts/experience.py --store tests/benchmark/recorded/learned-store query --environment lab/framed-upload --version 3 --text upload --compact
```

返回的 `action_map` 包含状态、操作、参数来源和预期效果。`$state.bindings.receipt` 等引用在使用时绑定当前响应。

在项目中创建经验库后，使用 `record` 保存执行证据，使用 `put` 保存规则，使用 `query` 检索。完整命令见 [CLI](references/cli.md)，字段说明见 [经验结构](references/schema.md)。

## 测试结果

十项测试覆盖归档发布、分帧上传、队列检查点、快照编辑和版本发布。每项分别由两个独立新会话执行。

| 指标 | 无 skill | 有 skill |
|---|---:|---:|
| 完成任务 | 5/10 | 10/10 |
| 服务调用 | 75 | 57 |
| 经验检索 | 0 | 10 |
| 总接口调用 | 85 | 77 |
| 被拒绝的调用 | 10 | 0 |

测试使用固定调用预算，经验检索与服务诊断统一计次。学习阶段共执行十次工作流，使用 140 次服务调用。

详细设置与逐项结果见 [测试报告](reports/benchmark-report.md)。

## 运行检查

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
python tests/benchmark/score.py
```

第一条运行九项程序检查；第二条重放二十次已录制执行，校验输入哈希、状态变化、调用计数和实际产物。重放结果写入 `reports/replay/`。

准备新一轮 Agent 对照实验见 [测试说明](tests/README.md)。

## 目录导航

| 路径 | 内容 |
|---|---|
| [SKILL.md](SKILL.md) | Agent 运行入口 |
| [references/design.md](references/design.md) | 学习、复用和维护的实现设计 |
| `scripts/` | 经验存储、动作绑定和结果汇总 |
| `assets/` | 执行证据与规则模板 |
| `references/` | 字段契约、CLI 和对照方法 |
| `tests/test_experience.py` | 九项程序检查 |
| [tests/benchmark/CASES.md](tests/benchmark/CASES.md) | 十项任务定义 |
| `tests/benchmark/recorded/` | 学习证据、冻结规则、初始状态、日志和产物 |
| [reports/benchmark-report.md](reports/benchmark-report.md) | 测试报告 |
| `reports/summary.json`、`reports/results.jsonl` | 原始汇总和配对指标 |
