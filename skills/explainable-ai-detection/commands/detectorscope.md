---
description: Explainable AI Text Detection (AI 率可解释性检测) · Check, start or stop DetectorScope locally
argument-hint: "[check|start|stop] [--root <directory>]"
allowed-tools: Read, Bash
---

# /detectorscope

### 1. Pre-flight

Read `${CLAUDE_PLUGIN_ROOT}/SKILL.zh.md` for Chinese requests or `${CLAUDE_PLUGIN_ROOT}/SKILL.md` otherwise. Confirm this is the target computer. The launcher uses standard Python only. It checks dependencies inside the isolated environment on startup. No API key is required.

### 2. Parse `$ARGUMENTS`

Interpret the following request as one action: `check` (检查), `start` (部署或启动), or `stop` (停止). Default to `check` if empty. Accept an optional installation directory after `--root`. Ask for clarification on other actions. Never execute the raw argument string.

```text
$ARGUMENTS
```

### 3. Run

For `check` or `start`, run the check first. For `start` only, disclose any first-time download and run the second command after the check succeeds. If supplied, append `--root` with the directory as one safely quoted argument to each selected command.

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" check
```

```bash
python3 -I -u "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" start
```

For `stop`, skip both commands above and run only:

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/deploy.py" stop
```

### 4. Present the result

Reply in the user's language. Report the actual check or shutdown outcome. On successful start, give the host browser address, installation path and stop command from the skill. Explain how to paste text and click **开始检测 / Analyze**. On failure, report the blocking check and next step instead of linking to a preview.
