# Report structure

Only the first three lines are required. Leave out sections that do not apply, and
keep the rest short: facts and paths, no retelling of the brief.

```markdown
---
status: DONE
---

# [Task]

## Result
What works now, per requirement of the brief.

## Changes
Files, or commit hashes with BASE. Mention anything that differs from the brief.

## Evidence
- New behaviour: the test, how it failed before, and that it passes now.
- Final check: the `record:` path that `agentrun check` printed.
- Not verified: what, and why.

## Tests that changed meaning
Expectations, mocks or snapshots you corrected, with the requirement that proves it.

## Concerns and questions

## Handoff
Things outside this task, one line each with `path:line`.

## Round 2
Per finding: what you changed and which test covers it. The new check record.
```
