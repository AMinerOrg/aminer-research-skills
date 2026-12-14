# Recruiting detection: the rules, and where they break

The digest's first section is "the group is recruiting", not "opportunities". That
split is the whole point of the skill, so this file records what the rules do, why
they are shaped this way, and what they still cannot tell you.

## Three categories, not one

| Category | Meaning | Can a reader act on it? |
|---|---|---|
| `recruiting` | The group or advisor is hiring: postdoc, PhD, Master's, RA, visiting scholar, faculty | Yes — apply, email, send a CV |
| `call` | Call for papers, grant call, tender | No, not for this purpose |
| `deadline_only` | A closing date with nothing else attached | No — supporting evidence only |

Lumping all three into one list buries the single actionable item under conference
announcements. A page that matches recruiting *and* a deadline stays `recruiting`:
a page can advertise both, and the recruiting half is the half that matters.

## Recruiting needs an action verb

A bare degree or role word is not a vacancy. Two failures forced this rule:

> 2007-02 – 2008-05 美国卡内基梅隆大学 博士后

That is a CV line, and it was read as "recruiting a postdoc". And later, four
more pages of everyday homepage text all read as "recruiting, confirmed":

> `PhD Students: Alice, Bob` — a lab roster
> `2015 年在微软亚洲研究院实习` — one CV line
> `was a visiting scholar at MIT` — another CV line
> `Research Assistant, HKUST, 2014-2016` — a third
> `was a research assistant ... before joining industry` — a CV line whose own
> last word ("joining") used to rescue it; a bare `join` now needs `us/our/my`
> (中文：`加入` 需接 我们/课题组/实验室/团队)， so "毕业后加入腾讯" no longer counts
> `Associate Dean (Recruits)` — RUC-speak for the admissions dean; a bare
> `recruits` right after `dean` is a title, while "the group recruits PhD
> students" still matches
> `750 students enrolled` — a course statistic; `enroll*` is gone from the
> action context, so it can no longer rescue a CV's `internships`
> `open Postdoctoral Positions` — the plural was NOT a vacancy noun before;
> "PhD position" matched but "Postdoctoral Positions" fell to probable with no
> role, so all position/opening nouns now accept a plural
> a faculty-directory template whose nav menu contains `人才招聘` and
> `博士研究生` links — still reads as recruiting today: keyword rules cannot
> attribute a page-level nav menu to the professor whose profile shares it.
> The digest prints the matched text for exactly this reason: a human glance
> tells template nav from the professor's own statement.

So the patterns split into three tiers:

1. **Trigger patterns** (action verbs, vacancy nouns) carry the recruiting
   claim on their own — 招收 / 招生 / 招聘 / 招募 / 推免 / 报考 / 诚聘 / 加入我们 /
   有意者 on the Chinese side; `hiring` / `recruiting` (but not `recruitment
   agency`) / `openings` / `position` / `vacancy` on the English side. Degree
   words appear here only as vacancy nouns: `PhD position` triggers, `PhD
   student` and `PhD program` do not — they live in the next tier.
2. **Gated role nouns** (student / program / intern / visiting scholar /
   实习 / 夏令营 / 博士研究生…) never trigger alone. They count only when an
   action or vacancy term sits within 120 characters of the hit, so
   "We welcome applications for internships" is still caught while a bare
   roster line is not.
3. **Soft phrases** (`Join us`) stand alone but land in the `weak` tier.

Role words then only *label* what is being recruited, inside a ±160-character
window around the match.

## Why the English and Chinese patterns are different objects

English terms are wrapped in `\b`. Chinese terms must not be. Python's `\b` needs a
word/non-word transition, and two adjacent CJK characters are both word characters,
so `\b招生\b` silently never fires inside "实验室招生简章". A real bug: Chinese
recruiting pages without surrounding punctuation were skipped entirely.

The mirror-image bug is on the English side: `openings?` followed by a trailing `\b`
missed the plural. Fixed to `openings?` with a negative lookahead for
`opening remarks` / `ceremony` / `session` / `keynote`, so a conference programme
does not read as hiring.

## Confidence: three levels, because keyword rules are not judgement

| Level | Condition | How the digest treats it |
|---|---|---|
| `confirmed` | An action/vacancy term AND a specific role named near it | Main list, first |
| `probable` | An action/vacancy term with no role nearby, or a rescued role noun (gate passed, no vacancy word) | Main list, flagged 「未标明具体岗位」 |
| `weak` | Only a soft phrase such as a nav item "Join Us" | Demoted to one summary line, not counted as recruiting |

`weak` exists because almost every lab homepage has a "Join Us" link in its
navigation. Counting those as vacancies would make the first section useless.
Confidence is `n/a` for anything that is not `recruiting`.

## Recruiting is a state, not an event

The digest lists a page every time it is still recruiting, not only when its hash
changed. Without this, the second run reports `new_opportunities=0` and a reader
asking "is this group recruiting right now?" gets an empty report — the page is
still live, it just did not change since yesterday.

Pages that are still open are marked 「状态未变（持续有效）」 so a reader can tell
"new this week" from "still open since we started watching".

## What the rules cannot do

1. **Who is recruiting.** A department-wide hiring portal and a single lab's
   vacancy page look the same to a keyword rule. Every entry carries its matched
   context so a human can reject a false positive in one glance.
2. **Semantic reading.** 「实验室招生简章」 and 「学院人才招聘」 both match; only the
   first is about the person you are tracking.
3. **Not detected ≠ not recruiting.** A homepage that is not online, an English
   site using other wording, a JS-rendered page — all invisible. The digest says
   so explicitly rather than implying the group is closed.
4. **Position counts.** "2 PhD students" is not extracted. The signal is
   presence/absence, not quota.
