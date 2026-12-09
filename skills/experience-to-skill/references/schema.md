# Experience contract

## Storage

Use UTF-8 JSON inputs and an append-only events.jsonl in an explicitly selected store. The Python standard library is sufficient. The journal holds immutable episodes and revisioned rules; do not edit it manually. Audit validates the whole history. A write lock protects journal reads and writes. A truncated or malformed journal fails closed; recover from a known intact copy rather than dropping an invalid tail silently. A stale .write.lock requires confirming that no writer is running before manually removing it. Keep real stores outside the skill package; persist them through the authorized host/project mechanism.

## Scope

Use scope.environment as an exact, nonempty project/service identifier, never *. Optionally include a specific version string and permissions list. A rule's version and required permissions must be demonstrated by its supporting episodes. Query excludes version-scoped rules without an exact supplied version, and permission-scoped rules without all required permissions. Do not assume version independence.

## Episode

Required fields:
- id: lowercase letters/digits/hyphens, 1–64 characters, beginning and ending with a letter/digit.
- scope: environment plus optional version/permissions.
- goal: task or subgoal.
- steps: one or more objects containing before (list of observations), action (string), after (list of observations), and unknowns (list of strings).
- outcome: success, failure, or unknown.
- verification: passed (true/false/null) and observations (list of actual checks/results). Success requires passed=true and nonempty observations; failure requires passed=false; unknown requires passed=null.
- source: concise provenance such as a current tool result, accessible log, or environment assertion. Do not invent unavailable file or message references.

Preserve observation/interpretation boundaries. Do not put a speculative cause into before/after as an observed fact. Episodes are immutable; record a new episode for new evidence. Sanitize secrets before saving; the script cannot determine whether every free-text field is sensitive.

## Rule

Required fields:
- id, title, scope, trigger (list of symptoms/goals/observable conditions).
- kind: workflow, dynamics, or failure-recovery.
- status: candidate, verified, needs-review, or retired.
- parameters: object mapping parameter names to descriptions; use {} when none.
- preconditions, observations, unknowns: string lists. Preconditions must include at least one check; observations/unknowns may be empty.
- procedure: nonempty list of steps with action, expected (observable result or decision), and branches (list of {when, action} objects).
- expected_effects, verification: nonempty lists of observable outcomes/checks.
- failure_modes: list of {symptom, hypothesis, probe, recovery, verification} objects. Use [] only when no failure rule is supported; failure-recovery requires at least one item.
- evidence_refs: supporting and contradicting lists of existing episode IDs. At least one support is required. Support must match rule scope; contradiction can concern a changed version/permission within the same environment.
- resolution: list of {episode_id, explanation, validation_refs}. Empty initially. Every contradiction of a verified rule needs a resolution with successful validation episode IDs matching rule scope. Explain the corrected mechanism or boundary; a written explanation alone does not establish correctness.
- coverage: object with nonempty covered_conditions, uncovered_conditions, and fallback=general-solving. Declare observed and unobserved branches separately. Missing evidence identifies a coverage boundary, not a global prohibition. All new verified revisions require this field; old journal entries remain readable and queries treat them as conditional advice limited to their observed success states.
- Optional coverage.validation_limits lists tested sample counts/parameter values separately from applicability. A parameterized loop may apply under the same observed guards and API contract without pretending all counts were tested. Put diagnostics into an optional probe when another successful trace resumes without them; do not make exploratory steps mandatory on every reuse.
- Optional action_map is a nonempty list of unique state cards: {state, operation, args, expect}. Args contain JSON scalars; use $task.FIELD or $state.bindings.FIELD for live identifiers/receipts/digests, never historical literals. Each card needs observed execution support. The next command resolves a verified card against task scope, current state scope and object identity. It does not execute code or services. Unknown state falls back to general-solving.

The storage wrapper adds revision, updated_at, and reason; do not add these to input rules. Preserve previous support/contradiction references on update. When scope changes, create a new scoped rule and retain/retire the old rule instead of rewriting its provenance.

Verified requires at least one supporting episode with outcome=success and passed=true, plus resolved contradictions when present. These are structural gates only: the Agent must actually establish applicability, parameter transfer, and correct recovery. Neither a confidence number nor valid JSON proves behavior.
