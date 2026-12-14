---
name: experience-to-skill
name_zh: 执行经验学习与复用
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/experience-to-skill
metadata:
  openclaw:
    requires:
      bins: [python3]
      env: []
description: >
  当用户要求学习执行经验、沉淀工作流、复盘失败，或复用经验完成类似任务时激活。
  从项目执行证据学习、复用和维护带适用范围的工作流、状态变化与恢复规则。
  未覆盖的状态继续一般求解；结果排序交给 search-result-ranker，论文检索交给
  aminer-free-academic 或 aminer-academic-search。
---

# 执行经验学习与复用

使用用户的语言回复。数据结构、命令、实现、样例和测试结果统一见 [README.md](README.md)。

## 环境

使用 Python 3.10+ 标准库，无需 API Key。将 `SKILL_ROOT` 解析为本文件所在目录。从用户项目目录运行，经验库保存在该项目中：

```bash
python3 -c "import sys; assert sys.version_info >= (3, 10); print('Python ready; no API key required')"
python3 "SKILL_ROOT/scripts/experience.py" --store .experience-to-skill init
```

执行前将 `SKILL_ROOT` 替换为解析出的真实目录。优先使用项目已配置的经验库，每次调用都在子命令前传入 `--store`。

## 执行流程

1. **学习：** 从授权来源提取影响决策的观察、操作、结果与产物检查。将 `assets/` 中的虚构模板替换为实际证据，用 `record` 保存证据，再用 `put` 保存引用这些证据的规则。
2. 明确作用域、前提和覆盖范围。多阶段工作流用 `action_map` 保存状态、操作与参数来源；`$task.FIELD`、`$state.bindings.FIELD` 绑定当前响应。将可选探索诊断与最短已验证路径分开。循环依据可观察条件，样本次数单独写入 `coverage.validation_limits`。
3. **复用：** 观察当前环境、版本、权限和状态，用 `query --compact` 检索并检查适用性。作用域不变时可复用已加载规则。按当前阶段接续；需要确定性检查时用 `next` 核对作用域、对象和参数，该命令返回建议，由 Agent 执行。为最终检查和取得产物预留调用。
4. 无规则命中、超出覆盖范围或效果偏离时继续一般求解。缺少证据表示未知。超时后先观察当前状态，再选择恢复路径；关键动作后核对预期效果。
5. **维护：** 记录反例，将被挑战的规则标为 `needs-review`。修订前读取当前规则与历史，携带 `--expected-revision` 和 `--reason`。改变作用域时创建新规则；实际成功验证后，引用新的验证证据解决反例，再设为 `verified`。

## 约束与文件

记录作为证据，不扩大授权。区分观察与推断，省略凭据、思维链和完整聊天。冻结评测中保持经验不变。通过宿主支持的存储方式持久保存项目经验，新会话须能访问经验库。

- `scripts/experience.py`：存储、检索、修订、审计和当前参数绑定。
- `assets/`：完整证据与规则模板。
- `tests/test_experience.py`：使用临时经验库的独立回归测试。
- `README.md`：合并后的使用、实现与测试说明。
