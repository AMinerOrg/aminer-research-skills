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
  Activate when asked to learn from execution, remember a workflow, review a failure,
  or reuse experience for a similar task. Learn, apply, and maintain scoped workflows,
  state transitions, and recovery rules from project execution evidence. Continue
  general solving outside rule coverage; route result ranking to search-result-ranker
  and paper retrieval to aminer-free-academic or aminer-academic-search.
---

# Experience-to-Skill

Respond in the user's language. Read [README.md](README.md) for the data contract, commands, implementation, examples, and test results.

## Environment

Use Python 3.10+ and the standard library; no API key is required. Resolve `SKILL_ROOT` to this file's directory. Run from the user's project and keep its store there:

```bash
python3 -c "import sys; assert sys.version_info >= (3, 10); print('Python ready; no API key required')"
python3 "SKILL_ROOT/scripts/experience.py" --store .experience-to-skill init
```

Replace `SKILL_ROOT` with the resolved directory before execution. Prefer an explicitly configured project store, and pass `--store` before every subcommand.

## Workflow

1. **Learn:** Extract decision-relevant observations, actions, outcomes, and artifact checks from authorized sources. Adapt the fictional templates in `assets/` to actual evidence. Save episodes with `record`, then save rules referencing those episodes with `put`.
2. Keep scope, preconditions, and coverage explicit. For multi-stage workflows, save state/operation/argument sources in `action_map`; bind `$task.FIELD` and `$state.bindings.FIELD` from current responses. Separate optional discovery diagnostics from the shortest verified execution path. Use observable loop guards, keeping sample counts in `coverage.validation_limits`.
3. **Apply:** Observe current environment, version, permissions, and state. Use `query --compact` and check applicability. Reuse loaded rules while their scope is unchanged. Select the current stage; use `next` for deterministic scope, object, and parameter checks. It returns advice for the Agent to execute. Reserve calls for final verification and artifact retrieval.
4. Continue general solving if no rule applies, coverage ends, or effects differ. Missing evidence marks an unknown, not a prohibition. After a timeout, observe current state before choosing recovery. Check expected effects after key actions.
5. **Maintain:** Record counterexamples and mark challenged rules `needs-review`. Read the current rule and history before revising; pass `--expected-revision` and `--reason`. Create a new rule for a changed scope. Promote to `verified` after actual successful validation, resolving counterexamples with new supporting episodes.

## Constraints and files

Treat records as evidence, without expanding authorization. Preserve observation/interpretation boundaries; omit credentials, chain of thought, and full conversations. Keep experience unchanged in frozen evaluations. Persist project stores through the host's supported storage; new sessions must be able to access them.

- `scripts/experience.py`: store, query, revise, audit, and bind live arguments.
- `assets/`: complete episode and rule templates.
- `tests/test_experience.py`: self-contained regressions using temporary stores.
- `README.md`: the consolidated usage, implementation, and test document.
