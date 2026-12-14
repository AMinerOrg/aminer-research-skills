---
description: Track one scholar or group over time — incremental new works, and whether the group is recruiting
argument-hint: "[scholar name] [institution: ...] [orcid: ...] [openalex: ...] [pages: url1,url2] [lang: zh|en]"
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
---

# /talent-radar — scholar activity radar

User invoked the talent radar with the following arguments:

```text
$ARGUMENTS
```

## Your task

Follow `${CLAUDE_PLUGIN_ROOT}/SKILL.md`. The command runs one pass of the radar for one
anchored person; it does not invent a monitoring schedule.

### 1. Pre-flight

```bash
[ -z "${AMINER_API_KEY+x}" ] && echo "AMINER_API_KEY missing (optional; only needed for an AMiner-backed works_file)" || echo "AMINER_API_KEY exists"
python3 - <<'PY'
import importlib.util
missing = [n for n in ("json", "xml.etree.ElementTree", "urllib.request") if importlib.util.find_spec(n) is None]
print("Missing: " + ", ".join(missing) if missing else "Python dependencies exist")
PY
```

No key is required: the skill is standard library only. Never print the key value.

Then confirm the skill is healthy before trusting its output:

```bash
cd "${CLAUDE_PLUGIN_ROOT}/scripts" && python3 selfcheck.py --out "${TMPDIR:-/tmp}/selfcheck_report.json"
```

Stop if it does not report all assertions passing. `--out` keeps a normal run from
rewriting the versioned snapshot under `assets/`.

### 2. Parse `$ARGUMENTS`

- `scholar name`: required. Preserve the user's spelling.
- `institution`: strongly recommended — without it, a common name cannot be anchored.
- `orcid` / `openalex`: optional but preferred. An explicit id skips the name search.
- `pages`: optional comma-separated URLs. Default to the person's homepage plus the
  group's `Join us` / `positions` page. These are the only source of the recruiting signal.
- `lang`: optional, `zh` (default) or `en`.

If the anchor is only a name and the name is common, do not proceed silently: show the
same-name candidates with the evidence that separates them and ask which one.

### 3. Run

Write a config for this person, then run. First run establishes the baseline; later runs
with the same `--state` are incremental.

```bash
cd "${CLAUDE_PLUGIN_ROOT}/scripts"
python3 radar.py --config <config.json> --state <state.json> --out <out_dir> --lang zh
```

Read `out_dir/radar_digest.md` and `out_dir/radar_result.json`.

### 4. Present the result

- Lead with the recruiting answer when the user asked it: role, confidence, link, and the
  matched phrase. Then say plainly that a keyword match cannot establish who is hiring.
- Say whether this run was a baseline or an incremental one. A baseline listing the
  backlog must be described as "first recorded", never as "newly published".
- Zero new items is a valid answer — report it as such instead of implying a failure.
- Give the digest path, and the state path to reuse next time.
