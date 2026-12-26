# Contract for a reviewer

Fill in every `[…]`, drop what does not apply (an empty tag too), and send the part
below the line, tags included.

---

<task>
Review [what] on [code / tests / code and tests / security / simplicity / rendered UI].
Judge the change against the requirements and your own field.
</task>

<context>
- Requirements: `[RUN]/[TASK]/brief.md`
- Change: `git diff [BASE]..[HEAD]` in `[DIRECTORY]` [or: `git show [HASHES]`, or these
  files]
- Report of the implementer: `[RUN]/[TASK]/report.md`
- Raised by the implementer: [concerns, or none]
- Evidence: [`record:` paths of `agentrun check`] for [lint, types, affected tests]. They
  cover this version, so treat the results as facts.
</context>

<scope>
- [Nobody changes this folder while you review. / Others work in this folder: read from
  the commits and run nothing.]
- [One test for a concrete doubt is fine: `[focused command]`.] Do not run the full suite
  or anything that changes shared state such as the database.
- Other reviewers, as approved by the user: [none / tests: tdd-expert / security:
  security-reviewer]. Signals outside your field: one line each under "Handoff".
</scope>

<second_round>
[Check only these findings and what the fixes touch: … Append `## Round 2` to your file
and update the status.]
</second_round>

<output_format>
Report every finding with `path:line`, what goes wrong and when, a suggestion, and
`Critical`, `Important` or `Minor` [simplicity: `High`, `Medium` or `Low`].

Write `[RUN]/[TASK]/review-[code / tests / security / simplicity / ui].md`, starting
with:

```
---
status: APPROVED
---
```

or `CHANGES_REQUESTED`, `NEEDS_CONTEXT`, `BLOCKED` [simplicity: `SIMPLE_ENOUGH`,
`SIMPLIFICATIONS_SUGGESTED`].

Return fewer than 15 lines: status, one line per blocking finding [simplicity: per
`High` finding], handoffs, path.
</output_format>
