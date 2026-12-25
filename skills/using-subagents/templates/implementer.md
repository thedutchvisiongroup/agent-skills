# Contract for an implementer

Fill in every `[…]`, drop what does not apply, and send the part below the line.

---

Task: [one sentence].

- Brief: `[RUN]/[TASK]/brief.md`. It holds the requirements; ask instead of guessing
  when something is missing.
- Work in `[DIRECTORY]` on branch `[BRANCH]`.
- You may change: [paths]. Others are working on: [paths, or nobody].
- Dependencies and new tools: [none / which you may install].

Work test-first: one behaviour at a time, a test that fails for the right reason,
the simplest code that makes it pass, then tidy up. [Approved exception for new
tests: reason and the check that replaces it.]

Checks:

- during the work: `[focused command]`
- once when you are done: `agentrun check -- [affected tests, lint, types]`
- not the full suite; the coordinator runs that after integration

`agentrun` is `python3 ~/.agents/skills/using-subagents/scripts/agentrun.py`.
[At most N test workers. No browser. Port … is taken.]

Commits: [none / commit your own files when the checks are green, always with
explicit paths; never push, amend, rebase, stash or skip hooks].

Write `[RUN]/[TASK]/report.md` following
`~/.agents/skills/using-subagents/templates/report.md`. Scratch files go in
`[RUN]/[TASK]/artifacts/`, not in the repository. Then return fewer than 15 lines:
status, what you verified and how, commits, concerns or questions, report path.

`DONE` means finished and verified by you. Use `DONE_WITH_CONCERNS` for doubts,
`NEEDS_CONTEXT` for a question, and `BLOCKED` when it cannot be done as specified.
Stopping with a clear question is a good result; a silent guess is not. Do not ask
the user directly and do not start other agents.
