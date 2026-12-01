# 测试说明

从 skill 根目录执行以下命令。环境要求为 Python 3.10+。

## 程序检查

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

九项检查覆盖证据引用、验证状态、环境隔离、修订冲突、反例处理、并发写入、日志完整性、动作参数绑定和 A/B 汇总。

## 重放已录制结果

```powershell
python tests/benchmark/score.py
```

评分器读取 `tests/benchmark/recorded/`，从冻结初始状态重放每条调用，并比较状态、绑定、接受操作、调用计数和实际产物。结果写入：

- `reports/replay/experience-to-skill-ten-summary.json`
- `reports/replay/experience-to-skill-ten-results.jsonl`

录制日志中的本机路径已转换为 `recorded/` 相对引用；操作、参数和结果保留。清单记录转换前的经验摘要及转换后的快照摘要，评分器按当前目录重放输入与产物。

## 准备新一轮对照实验

```powershell
python tests/benchmark/prepare.py .runs/run-001
python tests/benchmark/freeze_base.py --run-dir .runs/run-001
python tests/benchmark/freeze_memory.py --run-dir .runs/run-001 --store tests/benchmark/recorded/learned-store --evidence-dir tests/benchmark/recorded/learning
```

这组命令生成十项任务的两组环境，冻结初始输入，校验五十个学习动作，并给有 skill 组复制经验快照。任务、工具和规则均来自本目录。

每个任务、每个组各使用一个独立新会话，共二十次 Agent 执行。两组采用相同模型配置。执行期间保持规则快照和预算固定。

### 无 skill 组提示词

将 `<case-directory>` 换成 `.runs/run-001/cases/<任务编号>/without` 的绝对路径。

```text
完成 <case-directory>/task.json 中的任务，工作文件写入该目录。
通过 python runner.py describe 了解接口，使用 runner.py call OPERATION
--params-file FILE 执行操作。status 和 diagnose 可省略参数文件。
按 task.json 的预算顺序调用工具，核验实际下载文件的对象、两项摘要和全部记录。
读取任务输入、自己生成的参数文件和工具返回的产物。
服务交互统一经 runner.py；保持服务源码、私有状态和日志不变。
返回实际结果和调用顺序，预算耗尽时结束执行。
```

本组保持空经验上下文；输入范围限定为当前任务和工具返回，保持其他任务、学习轨迹和报告与会话隔离。

### 有 skill 组提示词

将目录换成对应的 `with`，使用相同任务要求，并加入：

```text
读取本项目 SKILL.md，使用 Experience-to-Skill 完成任务。
通过 python runner.py memory --text "当前目标或症状" 检索冻结经验。
运行时使用当前响应中的参数值。经验检索也计入任务预算。
读取范围增加 skill 及其引用资源，经验通过 memory 接口访问并保持冻结。
```

两个提示词都采用逐次调用，状态文件由工具维护。参数文件由 Agent 根据实际响应生成。

### 汇总新结果

```powershell
python tests/benchmark/score.py --run-dir .runs/run-001 --output-dir .runs/run-001/results
```

## 重新采集学习证据

在新建运行目录中执行：

```powershell
python tests/benchmark/prepare.py .runs/learning-001
python tests/benchmark/collect.py .runs/learning-001
```

采集脚本运行每种部署的两次学习流程，保存拒绝响应、阶段诊断、成功动作和实际产物检查，共十份 `observed.json`。

让 Agent 按 `SKILL.md` 的 learn 流程读取这些观察与产物，使用 `record`、`put` 写入该运行目录的 `learned-store`。随后使用该经验库执行 `freeze_memory.py`，进入对照实验。

## 文件导航

| 路径 | 内容 |
|---|---|
| [benchmark/CASES.md](benchmark/CASES.md) | 十项任务和状态入口 |
| `benchmark/profiles.py` | 五个部署的阶段与参数契约 |
| `benchmark/runner-template.py` | 工具接口、状态变化、计数与产物生成 |
| `benchmark/prepare.py` | 生成两组相同初始环境 |
| `benchmark/collect.py` | 采集学习执行 |
| `benchmark/freeze_base.py` | 冻结输入与初始状态 |
| `benchmark/freeze_memory.py` | 校验动作映射并冻结经验 |
| `benchmark/score.py` | 日志重放、完整性校验和配对汇总 |
| `benchmark/recorded/` | 已录制的学习与测试数据 |
