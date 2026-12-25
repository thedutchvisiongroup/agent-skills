# Contract for a reviewer

Fill in every `[…]`, drop what does not apply, and send the part below the line.

---

Review [what] on [code / tests / code and tests / security / simplicity / rendered UI].

- Requirements: `[RUN]/[TASK]/brief.md`
- Change: `git diff [BASE]..[HEAD]` in `[DIRECTORY]` [or: these files]. Nobody
  changes this version while you review.
- Report of the implementer: `[RUN]/[TASK]/report.md`
- Evidence: [paths of the `agentrun check` records]. They cover this version, so
  treat the results as facts.
- Other reviewers: [none / tests: tdd-expert / security: security-reviewer].
- Raised by the implementer: [concerns, or none]

Judge the change against the requirements and your own field. For a concrete doubt,
run the single test that settles it. Do not run the full suite, stress tests or
anything that changes shared state such as the database.

Report every finding with `path:line`, what goes wrong and when, a suggestion, and
`Critical`, `Important` or `Minor`. Signals outside your field: one line each under
"Handoff". Do not change reviewed files, do not ask the user, do not start agents.

Write `[RUN]/[TASK]/review-[code / tests / security / simplicity / ui].md`, starting
with:

```
---
status: APPROVED
---
```

or `CHANGES_REQUESTED`, `NEEDS_CONTEXT`, `BLOCKED` [simplicity: `SIMPLE_ENOUGH`,
`SIMPLIFICATIONS_SUGGESTED`]. Return fewer than 15 lines: status, one line per
`Critical` or `Important` finding, handoffs, path.

[Second round: check only these findings and what the fixes touch: … Append
`## Round 2` to your file and update the status.]
