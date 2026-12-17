---
name: explainable-ai-detection
name_zh: AI 率可解释性检测
version: 1.0.0
description: >
  [激活条件] 用户希望检测英文稿件的 AI 率并了解评分原因，或检查本机兼容性、部署、启动或停止 DetectorScope。
  [适用场景] 在隔离的 venv 中用 CPU 运行 DetectorScope。双语检测页展示哪些特征提高或降低了分数，并在英文原文中标出激活位置。
  [路由规则] 扫描版 PDF 先用 OCR 提取文字。本技能不训练模型，也不鉴定作者身份。
compatibility: "Apple Silicon、Linux x86-64 或 Windows x64，64 位 Python 3.10 至 3.12。首次安装需联网，预留约 17 GiB 磁盘空间，建议 24 GiB 内存。保留完整目录，包括 assets/zh.json.gz。"
metadata:
  openclaw:
    requires:
      bins: [python3]
      env: []
---

# AI 率可解释性检测

在用户要打开检测页的电脑上执行。云端工作区的回环地址无法指向用户的电脑。用用户的语言回复。

## 执行前检查

无需 API Key 或环境变量。在本文件所在目录执行，或使用脚本的绝对路径。Windows 可将 `python3` 换成 `py -3.11` 或其他支持的版本。指定安装位置时，每条命令均追加相同的 `--root "路径"`。

```bash
[ -z "${HF_ENDPOINT+x}" ] && echo "HF_ENDPOINT missing" || echo "HF_ENDPOINT exists"
python3 -I scripts/deploy.py check
```

`HF_ENDPOINT` 可选，用于指定 Hugging Face 下载镜像。未设置时使用默认地址；若已设置，下载前提示用户将使用自定义地址，不要输出变量值。本机检测器使用 `assets/manifest.json` 指定的模型版本，以确保特征 ID 与随附的中文词表一致。

仅询问兼容性时，报告检查结果，不安装。修改系统 Python 或系统配置前先征得同意。首次安装前告知用户：需要从 GitHub、PyPI、PyTorch 和 Hugging Face 下载依赖及约 11.76 GB 模型文件，适用 [Gemma 使用条款](https://ai.google.dev/gemma/terms)。

## 运行

用户要求部署或启动且检查通过时，执行：

```bash
python3 -I -u scripts/deploy.py start
```

脚本优先复用桌面上可识别的安装目录，否则使用 `~/DetectorScope-CPU`。脚本在 `.venv` 中安装依赖、校验模型文件，并用公开短句实测三档打分后提供服务。中断后再次运行同一命令即可复用已完成的文件。端口 7861 被其他程序占用时保留该程序。启动失败时检查安装目录中的 `logs/bilingual.log`。

看到 `CPU inference ready` 或 `Already running` 后，给出安装路径、停止命令和脚本输出的地址，说明要在部署电脑的浏览器中打开。粘贴原文后点击**开始检测**。只有“复制文本”的预览页无法推理，不要用静态 HTML 代替服务，也无需导入 JSON。服务仅监听本机，提醒用户导出的结果包含原文。

用户要求停止或需要更新时，执行：

```bash
python3 -I scripts/deploy.py stop
```

关闭浏览器不会释放模型内存。更新前提醒用户保存结果，用同一安装目录停止并重新启动服务，再刷新页面。只替换 HTML 可能沿用旧的词元映射。用公开英文片段测试悬停、锁定特征和切换语言，确认激活位置和分数保持不变。仅在用户明确要求清理且检查过已存结果和共用目录的服务（包括 7860）后才删除安装目录。

## 解释边界

「AI 率」指模型对整段文本的检测分数，不代表 AI 撰写的字数占比。通用英文 FT-SAE 模型一次最多处理 1,024 个词元。三档筛选只改变打分规则。切换语言会翻译说明，不会翻译输入，也不代表模型在中文上经过验证。高亮表示模型读到该处时特征激活，可能只覆盖单词的一部分。仅一处激活时相对颜色最深。“去掉特征贡献”只重新计算分数，不删除原文。分数不能证明作者身份。

## 文件说明

- `commands/detectorscope.md`：Claude Code 插件命令。
- `scripts/deploy.py` 和 `requirements.txt`：环境检查、隔离安装和服务启停。
- `scripts/server.py` 和 `assets/page.html`：离线 CPU 推理与双语输入页。
- `assets/manifest.json`：固定[模型版本](https://huggingface.co/liamdugan/detector-scope/tree/9baaff9e2d1cdb79cafa90cdb27811b847e69dae)。`assets/zh.json.gz` 按特征 ID 收录该版本的 65,471 条特征简述及关键词译文，不适用于其他模型。Liam Dugan 等人发布的原说明与简体中文译文均采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
