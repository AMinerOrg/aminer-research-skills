---
name: talent-radar
name_zh: 学者动态雷达
version: 1.0.0
author: AMiner
contact: report@aminer.cn
description: "[激活条件] 对某位学者或某个课题组做持续追踪。「这位老师最近发了什么」「这个实验室现在招人吗」「和上个月比有什么变化」「帮我盯着这个组」「今年招没招学生」。需要一个人或课题组作锚点，且至少跑两次才有意义。 [适用场景] 身份锚定（ORCID → 作者 ID → arXiv 姓名，同名候选列出而不强选）→ 归一化作品记录（OpenAlex / ORCID / arXiv，或任意来源预取的 JSON）→ 按别名跨源去重 → 与已存状态做增量 diff → 监测页面上的招人识别，分招人／征稿／仅截止日期三类，带岗位与置信度 → 生成分级简报，首节即「课题组在招人」。 [路由规则] 追踪特定个人的产出变化、判断课题组是否在招人、「上次到现在有什么变化」归本技能；单次查一篇论文的元数据 → aminer-academic-search 或 aminer-free-academic；精读一篇论文 → aminer-paper-deep-reading；为申请建立导师档案（对比、适配、套磁）→ aminer-advisor-selection；看某方向 SOTA 或做文献综述 → sota-finder / deep-research。本技能不对人排名、不打分、不预测录取。"
homepage: https://github.com/AMinerOrg/aminer-research-skills/tree/main/skills/talent-radar
metadata:
  {
    "openclaw":
      {
        "emoji": "📡",
        "requires": {
          "bins": ["python3"],
          "env": []
        }
      }
  }
---

# talent-radar — 学者动态雷达（增量产出，以及这个组在不在招人）

## 0 场景本质

1. **单位是「变化」，不是「清单」。** 搜索引擎回答「X 发过什么」；本技能回答「上次看过之后新增了什么」。状态文件就是技能本体——没有它每次都是首跑，而首跑会把十年的存量报成一段从未发生的活跃期。
2. **第二个问题才值钱。** 列论文谁都会。「这个组在不在招人、招什么」决定了要不要发那封邮件，而这个问题文献库根本回答不了——只能来自课题组自己的页面，且必须当作**跨轮持续的状态**来读。
3. **错的身份比没有身份更糟。** 常见名撞车严重：`Qin Jin` 有 565 个作者记录，`Fei-Fei Li` 同名 ORCID 超过 800 条。锚定顺序是 ORCID → 与本人页面核对过的作者 ID → 姓名检索（候选列出来，绝不悄悄挑一个）。首次正式跑之前先给身份卡。
4. **招人是状态，不是事件。** 仍挂着招聘的页面必须每轮都出现并标「状态未变」，否则问「他今天招人吗」会得到空报告——因为昨天到今天确实没变。
5. **关键词规则是证据，不是判断。** 每条招人记录都带命中上下文，让人一眼否掉误报。技能从不下结论说某组**不**招人，只报「未检出信号」。
6. **两种节奏。** 月度增量（默认）与监测名单变更后的一次全量基线。简报会说明本次属于哪种。

## 1 分流表

| 任务类型 | 识别信号 | 产出契约 |
|---|---|---|
| **首跑 / 建基线** | 「追踪这位老师」「盯着这个组」、姓名 + 单位 | 身份卡（锚定 ID、证据、被排除的同名候选）→ 全部标 `首次收录` 的完整简报 → 状态文件。必须讲清：基线不是活跃爆发。 |
| **增量运行** | 「有什么新的」「和上个月比」「再跑一次雷达」 | 基于 diff 的简报：在招页（只要还挂着就列）→ 近 180 天新发表 → 其它信号 → 首次收录回填 → 健康度。零新增是合法且常见的结果，要如实说。 |
| **招人询问** | 「这个实验室招人吗」「我能申吗」「他招博士生吗」 | 只给招人节：岗位、置信度、命中上下文。`weak`（只有导航栏 "Join Us"）报成「未计入在招」而不是丢掉。明确说「未检出 ≠ 不招」。 |
| **变化核查** | 「和上次比变了吗」、要 diff | 逐页与存储哈希比对：有更新 / 状态未变，外加当前挂的岗位。 |
| **新增或重新锚定** | 新名字、更正 ID、「之前那个人搞错了」 | 重新锚定，只对该人重跑基线，其他人的状态原地保留。 |

## 2 工作流

1. **锚定身份。** 收集：全名、单位、主页、ORCID、已知论文标题。收敛到唯一作者 ID。若仍有两个以上候选，列出候选与区分证据去问——不要替用户挑。
2. **选页面集。** 本人主页 + 课题组的 `Join us` / `positions` 页。这是招人信号的唯一来源。
3. **选作品源。** 内置抓取（OpenAlex / ORCID / arXiv），或 `works_file` 指向预取的 JSON——例如有 AMiner key 时用 `aminer-academic-search` 导出的结果，对中文期刊覆盖更好。两条路径的去重与 diff 完全一致。
4. **运行。** 首跑写基线，之后跑 diff。命令是同一条。
5. **读简报，然后人工核验招人条目。** 逐条点开 `confirmed` / `probable` 的链接。规则层分不清课题组招聘与学校统一招聘入口。

## 3 产出契约

`radar_digest.md` —— 五节，顺序固定：

1. **课题组在招人** —— 岗位、优先级、有更新/状态未变、链接、命中上下文、原文摘录。弱信号压成一行。
2. **近期发表（近 180 天）**
3. **其它机会信号** —— 征稿、申报、截止日期。明确**不是**招人。
4. **首次收录** —— 历史回填，如实标注。
5. **监测健康度** —— 计数、`first_seen` 与 `published` 的区别、覆盖度提醒。

`radar_result.json` —— 机器可读：`new_works`、`opportunities_recruiting`、`opportunities_other`、`counts`、`lang`。岗位值是语言中立的 key（`postdoc` / `phd` / `masters` / `ra` / `intern` / `visiting` / `faculty`），另附渲染好的 `roles_display`。

`state.json` —— 基线：每篇作品的别名与 `first_seen`，每页的哈希、类别、岗位与 `last_seen`。不要手改，不要提交。

## 4 运行

```bash
# 不需要 key。本技能只用标准库。
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing（可选：用于 AMiner 取数生成 works_file）" || echo "AMINER_API_KEY exists"
```

```bash
cd skills/talent-radar/scripts

# 1) 先自证（离线，82 条断言）
python3 selfcheck.py --out /tmp/selfcheck_report.json

# 2) 首跑——建立基线
python3 radar.py \
  --config ../assets/radar_config.example.json \
  --state  ./state.json \
  --out    ./out

# 3) 之后同一条命令，自动变成增量
python3 radar.py --config ../assets/radar_config.example.json \
  --state ./state.json --out ./out

# 输出英文简报（默认中文）
python3 radar.py --config ../assets/radar_config.example.json \
  --state ./state.json --out ./out --lang en

# 或完全无网，用夹具生成简报
python3 radar.py --config ../assets/radar_config.example.json \
  --state ./state_fixture.json --out ./out_fixture \
  --offline-fixture ../assets/offline_fixture.example.json
```

`selfcheck.py` 默认把报告写回 `assets/selfcheck_report.json`（刷新版本管理的证据快照）；只想自检、不污染仓库时加 `--out <路径>`。

每人配置字段：`orcid`、`openalex`、`arxiv_author`、`works_file`、`positions_urls`。顶层：`mailto`（礼貌池）、`lookback_days`、`lang`。

示例配置有三点需要注意：

- `positions_urls` 在示例里是空的，这是故意的。它是招人信号的**唯一**来源，需要填入本人主页和课题组的 `Join us` / 招聘页。
- `works_file` 接收一个 works 的 JSON 列表（结构见 `assets/works_from_aminer.example.json`），路径按**运行目录**解析，不是按配置文件所在目录。在 `scripts/` 下运行时写 `../assets/works_from_aminer.example.json`。文件不存在会直接停止并打印解析后的绝对路径——静默跳过会低估覆盖度。
- 各数据源独立抓取：某个源 404、限流或超时，会在「监测健康度」里记为失败源，其余源照常跑完。

## 5 运行约束

- **绝不把姓名检索当成已锚定身份。** 只有一个名字时，说明这一点并列出候选。
- **`first_seen` 不是 `published`。** 基线跑出来的是存量，措辞用「首次收录」，绝不说「新发表」。
- **招人条目是线索，不是结论。** 始终把链接给用户，并说明关键词命中无法确定招聘主体。
- **遵守 `references/data_sources.md` 里的限速。** arXiv 每请求 3 秒；OpenAlex 免费档在共享 IP 上可能耗尽——被 429 时要说明，而不是把残缺简报当完整结果交付。
- **绝不编造成果、日期或出处。** 字段缺失就留空。
- **不对人排名或打分。** 不搞 h-index 排行榜，不做「顶尖学者」判断。

## 6 文件地图

```
skills/talent-radar/
├── SKILL.md / SKILL.zh.md      本文件，双语
├── scripts/
│   ├── core.py                 身份键、别名并查集去重、机会规则、礼貌 HTTP
│   ├── radar.py                抓取、状态 diff、双语简报
│   └── selfcheck.py            离线套件，82 条断言，输出 assets/selfcheck_report.json
├── references/
│   ├── data_sources.md         各数据源真实覆盖、限制，以及为什么需要 works_file
│   ├── opportunity_rules.md    招人规则、规则背后的失败案例、以及它的边界
│   └── verification.md         断言了什么、没断言什么、为什么
└── assets/
    ├── radar_config.example.json        配置骨架；positions_urls 故意留空
    ├── offline_fixture.example.json     无网生成简报用的完整夹具
    ├── works_from_aminer.example.json   预取 works_file 的数据结构
    └── selfcheck_report.json            受版本管理的证据快照，非运行产物
```

## 7 已知边界

- 招人识别是关键词规则而非语义分类：无法判断页面归属到某个人、读不了 JS 渲染的站、也不抽取名额。
- `未检出 ≠ 不招`。这句话写在简报里，也写在这里。
- OpenAlex / ORCID / arXiv 不覆盖中文期刊；用 `works_file` 接 AMiner 侧的导出。
- 简报是监测产物，不是评价。刻意不带引用数、h-index 或排名。
