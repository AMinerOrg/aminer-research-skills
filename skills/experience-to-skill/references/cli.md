# CLI

Use Python 3.10+. Resolve S to SKILL_ROOT/scripts/experience.py and STORE to the project's persistent .experience-to-skill directory. Pass --store before the subcommand. Paths below are placeholders. Commands print JSON; errors go to stderr and exit 2. No command executes recorded actions, contacts a service, or runs shell text from a rule.

```text
python S --store STORE init
python S --store STORE record --file episode.json
python S --store STORE put --file rule.json
python S --store STORE query --environment project/service --text "export timeout"
python S --store STORE query --environment project/service --version v2 --permission export --text "导出超时" --include-candidates
python S --store STORE show recover-export-timeout
python S --store STORE show recover-export-timeout --history
python S --store STORE put --file revised-rule.json --expected-revision 1 --reason "Add a recovery branch"
python S --store STORE status recover-export-timeout --status needs-review --contradiction episode-018 --expected-revision 2 --reason "Observed duplicate task"
python S --store STORE audit
```

Init is idempotent. Other commands require an existing store. Record rejects duplicate episode IDs. Put validates rule structure, links, scope, verification, and preserved evidence; existing rules require the exact current revision and a reason. Scope is fixed per rule ID. Status revises lifecycle only, optionally recording one contradiction; promotion to verified still passes evidence checks. Use put to add a resolution or successful validation evidence before promotion.

Query defaults to verified rules, top 3, limit range 1–20. Include-candidates adds candidates for learning/diagnosis; needs-review and retired remain excluded. It filters scope first, then ranks lexical relevance (including Chinese bigrams). It does not evaluate natural-language preconditions or prove semantic applicability. Results include the full rule with its revision. Show --history returns all revisions. Query/show do not record applications or silently change evidence.

Audit checks every stored revision, evidence reference, and revision sequence. Duplicate JSON keys, nonfinite numbers, corrupt events, and stale revisions fail clearly. Text is never interpreted as executable code.

Query also returns usage_policy: rules are conditional advice and uncovered conditions fall back to general-solving. The Agent must apply this policy even for older rules that say stop at an untested branch. New verified writes require explicit coverage; replaying old revisions does not rewrite history. Structure checks cannot prove that natural-language coverage claims are justified, so inspect source evidence during learning.

Use query --compact to load decision-relevant fields without raw observations/history. Action-map rules retain operation names, argument sources, coverage and failure guidance. Use next RULE_ID --state-file state.json --task-file task.json to resolve one action against current scope, object ID and phase. Task includes environment, version, object_id and parameter fields; state includes matching environment/version/object_id, phase and live bindings. References are data paths, never code. Unknown phases return applicable=false/fallback=general-solving; stale-object/scope/missing bindings fail explicitly. Next never performs the suggested operation.
