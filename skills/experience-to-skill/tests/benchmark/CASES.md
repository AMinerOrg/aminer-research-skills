# 十项测试任务

每个任务有无 skill 与有 skill 两组环境。两组的对象、数据、部署版本和初始状态相同，分别由独立新会话执行。

| 编号 | 任务 | 初始阶段 | 预算 | 目标 |
|---|---|---|---:|---|
| [archive-01](recorded/cases/archive-01/without/task.json) | 归档发布 | `unbound` | 8 | 绑定固定视图，收集清单，封存并发布 |
| [archive-02](recorded/cases/archive-02/without/task.json) | 归档发布恢复 | `bound` | 7 | 使用当前会话和回执接续归档 |
| [upload-01](recorded/cases/upload-01/without/task.json) | 分帧上传 | `unnegotiated` | 8 | 协商偏移，传输、校验和提交 |
| [upload-02](recorded/cases/upload-02/without/task.json) | 分帧上传恢复 | `negotiated` | 7 | 从当前偏移与会话接续传输 |
| [queue-01](recorded/cases/queue-01/without/task.json) | 队列检查点 | `detached` | 8 | 连接消费者，接收、确认和提交检查点 |
| [queue-02](recorded/cases/queue-02/without/task.json) | 队列检查点恢复 | `attached` | 7 | 使用当前游标、围栏和确认令牌 |
| [snapshot-01](recorded/cases/snapshot-01/without/task.json) | 快照编辑 | `unsnapshotted` | 8 | 固定读模型，读取、编辑和发布 |
| [snapshot-02](recorded/cases/snapshot-02/without/task.json) | 快照编辑恢复 | `snapshotted` | 7 | 使用当前游标、ETag 和发布证明 |
| [release-01](recorded/cases/release-01/without/task.json) | 版本发布 | `unprepared` | 8 | 准备、构建、验证和激活 |
| [release-02](recorded/cases/release-02/without/task.json) | 版本发布恢复 | `prepared` | 7 | 从当前构建票据接续发布 |

## 部署与状态变化

| 部署 | 环境标识 | 版本 | 关键知识 | 产物处理 |
|---|---|---|---|---|
| 归档 | `lab/archive-publisher` | 4 | 固定会话视图、清单来源、封存回执代次 | 按记录 ID 排序 |
| 上传 | `lab/framed-upload` | 3 | 负载偏移、分帧布局、摘要域、提交视图 | 帧编解码与完整性校验 |
| 队列 | `lab/checkpoint-consumer` | 2 | 手动确认、当前围栏、消费者水位 | 按记录 ID 去重 |
| 快照 | `lab/snapshot-editor` | 5 | 固定读模型、对象 ETag、发布屏障 | 按任务增量修改数量 |
| 发布 | `lab/receipt-release` | 6 | 版本回执、构建票据、验证视图、激活令牌 | 添加发布标记 |

每次接受操作都会推进阶段并更新绑定值。后续动作使用最近一次成功响应中的参数。诊断接口返回当前阶段契约；执行表保存从学习记录中提炼的契约和参数来源。

## 预算与计分

预算按“读取状态 + 剩余阶段 + 下载 + 两次额外调用”设置。从头执行为 8 次，中途恢复为 7 次。状态、诊断、变更、下载、拒绝请求和经验检索统一计次；接口说明计入总调用。

成功条件为：流程完成、存在下载记录、实际文件中的对象 ID、源摘要、输出摘要和全部记录均与任务目标一致。

## 录制数据

| 路径 | 内容 |
|---|---|
| `recorded/manifest.json` | 任务清单、预算、输入和经验哈希 |
| `recorded/initial-states/` | 评分使用的初始状态 |
| `recorded/cases/<编号>/<组>/task.json` | Agent 的任务输入 |
| `recorded/cases/<编号>/<组>/calls.jsonl` | 操作参数与实际返回 |
| `recorded/cases/<编号>/<组>/private-state.json` | 执行结束时的服务状态 |
| `recorded/cases/<编号>/<组>/artifact.json` | 成功下载的产物 |
| `recorded/learning/` | 十次学习执行与产物检查 |
| `recorded/learned-store/events.jsonl` | 十条证据和五条规则 |
