# 实现设计

## 经验闭环

Experience-to-Skill 将工具执行记录转成操作知识，再通过后续执行更新这些知识。

1. 收集动作前观察、实际动作、工具返回和产物检查。
2. 提取阶段顺序、状态条件、参数绑定和恢复分支。
3. 保存证据与规则，标注适用环境和验证范围。
4. 在新任务中检索规则，读取当前状态并选择操作。
5. 根据执行结果补充证据、修订规则或更新适用范围。

## 数据结构

| 对象 | 关键内容 | 存储方式 |
|---|---|---|
| Episode | 目标、环境、操作、观察、结果、来源 | 不可变记录 |
| Rule | 触发条件、前提、流程、状态效果、失败恢复 | 带修订号的记录 |
| Action map | 状态、操作名、参数来源、预期效果 | 规则中的执行表 |
| Coverage | 适用条件、未覆盖条件、验证样本范围 | 规则中的覆盖说明 |

证据和规则共同写入 `events.jsonl`。写锁串行化访问；规则更新使用 `expected-revision` 检查当前版本。旧修订保留在日志中。

## 学习规则

`learn` 从可访问的工具返回和实际产物中提炼规则。不同对象的成功执行用于识别参数：固定的部署选项保留为常量，随任务或响应变化的值改成引用。

首次排障中的探路步骤记录到诊断分支。复用流程保留已被执行证据支持的路径。循环使用响应中的继续、结束标志，样本次数记录在 `validation_limits`。

## 选择动作

```json
{
  "state": "sealed",
  "operation": "publish_archive",
  "args": {
    "receipt": "$state.bindings.receipt",
    "selector": "receipt_generation"
  },
  "expect": "当前回执对应的版本发布完成"
}
```

`query --compact` 返回适合执行的规则字段。`next` 根据当前任务和状态匹配执行表，并解析 `$task.FIELD`、`$state.bindings.FIELD`。

动作解析会检查规则状态、环境、版本和对象 ID。匹配成功后返回操作数据，由 Agent 使用当前任务的工具执行。未覆盖的状态返回 `general-solving`，Agent 继续基于环境反馈求解。

## 验证与维护

规则有 `candidate`、`verified`、`needs-review`、`retired` 四种状态。成功执行和实际产物检查支持验证；反例进入复核流程。修订保留已有证据，解决反例时补充对应说明和新的验证记录。

字段和生命周期检查由 [experience.py](../scripts/experience.py) 实现，动作选择也在该脚本中。配对结果汇总由 [ab_compare.py](../scripts/ab_compare.py) 实现。

## 保存位置

运行中的经验库放在使用该 skill 的项目目录。`tests/benchmark/recorded/learned-store` 保存本项目测试时学到的五条工作流，作为演示和重放数据。新一轮测试写入 `.runs/` 下的独立目录。
