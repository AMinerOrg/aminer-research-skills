---
name: explainable-ai-detection
name_zh: AI 率可解释性检测
version: 1.0.0
description: >
  [Activation] Handles requests for explainable AI text detection (AI 率可解释性检测) and local DetectorScope setup, compatibility checks, startup or shutdown.
  [Scope] Runs DetectorScope on CPU in an isolated venv. The bilingual editor highlights where features that raise or lower the AI score activate in English text.
  [Routing] For scanned PDFs, extract text with OCR first. This skill does not train models or verify authorship.
compatibility: "64-bit Python 3.10–3.12 on Apple Silicon, Linux x86-64 or Windows x64. Initial setup needs internet, about 17 GiB free disk and preferably 24 GiB RAM. Keep the full skill folder including assets/zh.json.gz."
metadata:
  openclaw:
    requires:
      bins: [python3]
      env: []
---

# Explainable AI Text Detection

Run on the computer that will open the editor. A cloud runner's loopback address does not point to the user's computer. Reply in the user's language. For Chinese instructions, see [SKILL.zh.md](SKILL.zh.md).

## Pre-flight

No API key or environment variable is required. Run from this file's directory, or use the absolute script path. On Windows use `py -3.11` (or another supported version) in place of `python3`. Append the same `--root "path"` to every command for a custom installation.

```bash
[ -z "${HF_ENDPOINT+x}" ] && echo "HF_ENDPOINT missing" || echo "HF_ENDPOINT exists"
python3 -I scripts/deploy.py check
```

`HF_ENDPOINT` optionally selects a Hugging Face download mirror. If unset, the default endpoint works. If set, mention the override before downloading without printing its value. The local detector uses the revision in `assets/manifest.json` because its feature IDs must match the bundled translations.

For compatibility questions, report the result without installing. Ask before changing system Python or system settings. For a first install, disclose the download of dependencies and about 11.76 GB of model files from GitHub, PyPI, PyTorch and Hugging Face, subject to the [Gemma terms](https://ai.google.dev/gemma/terms).

## Run

For deployment or launch, after a successful check:

```bash
python3 -I -u scripts/deploy.py start
```

The script reuses a recognized desktop installation or defaults to `~/DetectorScope-CPU`. It installs in `.venv`, verifies model files and tests all three scores on a public example before serving. Retry the same command after interruption to reuse completed files. Leave unrelated processes on port 7861 alone. Check `logs/bilingual.log` under the installation directory if launch fails.

After `CPU inference ready` or `Already running`, give the installation path, stop command and the printed URL for the host browser. The live editor accepts pasted text via **Analyze** (开始检测). A preview with **Copy text** cannot run the model. Do not return a static HTML file or request a JSON import. Keep inference on loopback and tell users that exported results contain the input.

To stop on request, including before an upgrade:

```bash
python3 -I scripts/deploy.py stop
```

Closing the browser leaves the model in memory. Before upgrading, have the user save results, stop and restart from the same installation root, then refresh. Updating HTML alone can leave old token mappings. Test a public passage: hover and pin a feature and switch languages. Its activation positions and score should remain unchanged. Only remove the installation on explicit request, after checking for saved results and other services sharing it, including port 7860.

## Interpretation limits

The AI score is a model estimate for the passage, not the percentage of words written by AI. One general English FT-SAE model scores up to 1,024 tokens. The three filters change the scoring rules. Changing UI language translates explanations, not input, and does not establish accuracy for Chinese. A highlight marks where the feature fired in context, even on part of a word. A single activation gets the strongest relative color. Removing a feature's contribution changes the score without deleting text. Scores cannot establish authorship.

## File map

- `commands/detectorscope.md`: Claude Code plugin command.
- `scripts/deploy.py` and `requirements.txt`: environment checks, isolated installation and service lifecycle.
- `scripts/server.py` and `assets/page.html`: offline CPU inference and the bilingual editor.
- `assets/manifest.json`: pinned [model revision](https://huggingface.co/liamdugan/detector-scope/tree/9baaff9e2d1cdb79cafa90cdb27811b847e69dae). `assets/zh.json.gz` translates 65,471 feature descriptions and keywords by ID for this revision only. Original descriptions by Liam Dugan et al. and the Simplified Chinese translation are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
