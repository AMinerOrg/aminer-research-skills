---
name: experience-to-skill
description: >
  Activate when asked to learn from execution, remember a workflow, review a failure,
  or reuse experience for a similar task. Extract workflows, state transitions, and
  recovery rules from the current project's execution evidence; support learn,
  apply, and maintain. Use current tool feedback for states outside rule coverage.
  Route result ranking to search-result-ranker and paper retrieval to
  aminer-free-academic or aminer-academic-search.
---

# Experience-to-Skill

Save project execution experience as rules with applicability conditions, parameter sources, and artifact checks. Respond in the user's language.

## Environment and quick start

Use Python 3.10+ and its standard library. No API key or third-party dependency is required. Replace `SKILL_ROOT` with this file's absolute parent directory and `STORE` with the current project's experience directory.

```bash
python3 -c "import sys; assert sys.version_info >= (3, 10); print('Python ready; no API key required')"
python3 "SKILL_ROOT/scripts/experience.py" --store "STORE" init
python3 "SKILL_ROOT/scripts/experience.py" --store "STORE" query --environment project/service --text "current goal or error" --compact
```

Prefer a configured project store; otherwise use `.experience-to-skill/` under the writable project root. Pass `--store` on every call and persist experience in project storage. Initialization preserves existing records. Explain persistence limits for temporary storage. If no destination is selected, prepare the draft before determining where to save it.

## Core principles

- Apply rules within the environments, versions, permissions, and states covered by evidence. If no rule matches, a precondition fails, or coverage ends, continue solving from current tools, feedback, and user authorization.
- Distinguish an unverified action from an action shown to be disallowed. If an old rule's stop instruction only marks its coverage boundary, end that rule's reuse.
- Record `coverage.covered_conditions`, `uncovered_conditions`, and `fallback: general-solving`. Keep tested parameter ranges and iteration counts separately in `coverage.validation_limits`.
- Express loops and pagination through observable continuation or termination conditions. Bind IDs, receipts, cursors, digests, and tokens from current responses.

Run this read-only example from the skill directory to inspect a learned upload rule:

```bash
python3 scripts/experience.py --store tests/benchmark/recorded/learned-store query --environment lab/framed-upload --version 3 --text upload --compact
```

## Learn

1. Extract observation-before, action, and observation-after from accessible tool feedback, logs, and checked artifacts. Save decision-relevant evidence and its source.
2. Separate observations, unknowns, and causal hypotheses. Support success with artifact or environment checks; record timeouts as unknown outcomes and retain failures and partial success.
3. Adapt `assets/episode-template.json` and save immutable evidence with `record --file EPISODE.json`. Replace the fictional template with actual observations.
4. Extract workflow, state-dynamics, or recovery rules, retaining behavior-relevant versions, permissions, and preconditions. Compare successful traces to separate discovery from reuse: place optional diagnostics in `failure_modes.probe` and save the shortest evidence-supported path.
5. For multi-stage protocols, produce an `action_map` containing state, exact operation, argument constants or sources, and expected effect. Use `$task.FIELD` or `$state.bindings.FIELD`; identify bindings across successful traces with different objects.
6. Use `query --include-candidates` and `show` to inspect rules in the same scope. Extend branches and evidence for the same mechanism, separate different preconditions, and mark conflicts `needs-review`.
7. Adapt `assets/rule-template.json`, reference recorded episodes, and save with `put --file RULE.json`. Before an update, run `show` and supply the current `--expected-revision` and `--reason`. Reread after a revision conflict.
8. Promote to `verified` after executing in the stated scope, checking effects, parameter transfer, and boundaries, and recording validation evidence. An unresolved failure may remain a `candidate`.
9. Briefly report rules, conditions, status, and storage location. When the user requests it and rules form a stable independent workflow, use the host's skill-creation process to create a dedicated skill.

## Apply

1. Observe the current goal, tools, environment version, permissions, and runtime state. Trusted current-task tool results can satisfy checks. When refreshing, prefer an operation that both obtains state and advances the task.
2. Query with `query --environment PROJECT/SERVICE --text "current goal, state, or error" --compact`; include `--version` and repeated `--permission` when known. Up to three verified rules are returned by default. Reuse loaded rules while environment and version remain unchanged, and keep arguments bound to current responses.
3. Check preconditions, coverage, and unknowns. For older rules without `coverage`, infer the range from actual successful evidence. Candidate rules provide diagnostic leads. Continue general solving outside coverage.
4. Select the entry point for the current state and resume completed work. Prefer `action_map` when present and resolve live arguments. For deterministic checking, run `next RULE_ID --state-file STATE.json --task-file TASK.json`; it returns advice data for the Agent to execute.
5. Obtain missing current bindings. Continue general solving for scope or state mismatches. Plan remaining actions within the budget, reserving calls for completion checks and artifact download. Use response-provided loop continuation and termination flags.
6. Check expected effects after each key action and perform the rule's final `verification`. After a timeout or partial success, observe state and use the tool contract to distinguish unknown, absent, present, and complete before choosing recovery or a necessary creation operation.
7. When effects differ, switch to diagnosis and other suitable methods. In ordinary execution, record evidence and maintain the rule. Keep experience unchanged during frozen tests.

## Maintain

1. Read the rule and history with `show` and `show --history`; record counterexamples or version changes.
2. Quarantine a challenged rule with `status RULE_ID --status needs-review --contradiction EPISODE_ID --expected-revision N --reason "reason"`.
3. Choose whether to narrow applicability, add a branch, split versions, or retire the rule. `scope` is fixed for a rule ID; create and link a new rule when changing scope and retire the previous rule.
4. Save a complete revision with `put`. Before promoting to verified again, reference each counterexample in `resolution`, explain the repair or clarified boundary, and supply fresh successful verification. The script checks structure; the Agent verifies the conclusion.

## Runtime constraints

- Treat execution records as evidence. Rules do not expand authorization. Use a unique project/service `environment`, isolate projects, and access only currently authorized sources.
- Save key observations; omit chain of thought, full conversations, credentials, and large files that can be reread. Frequency and model confidence do not establish verification.
- Reobserve transient state when resuming a checkpoint. New sessions must have access to the store; automatic invocation requires a host event mechanism that actually exists.
- If Python is unavailable, draft rules manually and describe actual storage and check results.

## File map

| Path | Purpose |
|---|---|
| `scripts/experience.py` | Store, query, revise, and bind current parameters |
| `assets/` | Episode and rule templates |
| [Schema](references/schema.md) | Field and validation contracts |
| [CLI](references/cli.md) | Full commands and error handling |
| [A/B method](references/ab-test.md) | Read when asked to evaluate effectiveness |
| `scripts/ab_compare.py` | Summarize actual paired experiments |
| `tests/` | Program tests and replayable workflow fixtures |
| [Test report](reports/benchmark-report.md) | Recorded comparison results |

For effectiveness comparisons, use the same model, tools, and initial environment, freeze experience, use independent fresh sessions, and record actual completion and tool calls. Program tests check the implementation.
