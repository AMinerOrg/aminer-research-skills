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

A bare degree or role word is not a vacancy. The failure that forced this rule:

> 2007-02 – 2008-05 美国卡内基梅隆大学 博士后

That is a CV line, and it was read as "recruiting a postdoc". So recruiting now
requires an action verb — 招收 / 招生 / 招聘 / 招募 / 推免 / 报考 / 诚聘 / 加入我们 /
有意者 on the Chinese side, `hiring` / `recruiting` / `opening` / `position` /
`vacancy` on the English side. Role words then only *label* what is being
recruited, inside a ±160-character window around the match.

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
| `confirmed` | A specific role or degree was named | Main list, first |
| `probable` | A strong hiring verb, no role nearby | Main list, flagged 「未标明具体岗位」 |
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
