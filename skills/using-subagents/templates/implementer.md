# Contract for an implementer

Fill in every `[…]`, drop what does not apply (an empty tag too), and send the part
below the line, tags included.

---

<task>
[One sentence.]
The requirements are in `[RUN]/[TASK]/brief.md`. Ask instead of guessing when something
is missing there.
</task>

<scope>
- Work in `[DIRECTORY]` on branch `[BRANCH]`.
- You may change: [paths].
- Others are working on: [paths, or nobody].
- Dependencies and new tools: [none / which you may install].
- [Approved exception for new tests: reason and the check that replaces it.]
</scope>

<checks>
- During the work: `[focused command]`
- Once when you are done: `agentrun check -- sh -c '[lint && types && affected tests]'`
- Not the full suite; that runs after integration [unless the change reaches everything,
  such as a dependency upgrade: then `agentrun check --mem [need] -- [everything]`].

`agentrun` is `python3 ~/.agents/skills/using-subagents/scripts/agentrun.py`. Waiting for
a turn plus running can take an hour: run it in the background or with a long timeout.
[At most N test workers. No browser. Port … is taken.]
</checks>

<commits>
[None. / Commit your own files when the checks are green, always with explicit paths.
Never push, amend, rebase, stash or skip hooks.]
</commits>

<output_format>
Write `[RUN]/[TASK]/report.md` following
`~/.agents/skills/using-subagents/templates/report.md`, with the `record:` path that
`agentrun check` printed. Scratch files go in `[RUN]/[TASK]/artifacts/`, not in the
repository.

Return fewer than 15 lines: status, what you verified and how, commits, concerns or
questions, report path. Stopping with a clear question is a good result; a silent guess
is not.
</output_format>
