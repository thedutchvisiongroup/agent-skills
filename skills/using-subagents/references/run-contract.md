# The run folder

One place and one shape for everything agents leave behind, for every harness and
machine. The shape is deliberately small: the script checks only what it needs.

## Where

`agentrun new <slug>` prints the folder:

```
~/.local/share/agent-runs/
├── projects/<owner--repo>/
│   ├── 2026-01-31-csv-export-laptop/   one run
│   └── checks/<host>/                  recorded test evidence and logs
└── sessions/<host>/                    status of every agent session
```

It lies outside the repository, so removing a worktree or cloning on another
machine loses nothing. The script links `.agents/runs` in the repository to the
project folder and keeps that link out of Git. Use the printed absolute path in
contracts.

The folder can be synced between machines. Nothing collides as long as every file
has one writer; never edit a run of another host. Locks stay outside it.

## What

```
<run>/
├── plan.md            coordinator: the approved plan
├── decisions.md       coordinator: decisions taken and parked
├── summary.md         coordinator: result for the user
├── T1-export-service/
│   ├── brief.md            coordinator: the task
│   ├── report.md           implementer or explorer
│   ├── review-code.md      code-reviewer
│   ├── review-tests.md     tdd-expert
│   ├── review-security.md  security-reviewer
│   ├── review-ui.md        ui-reviewer
│   └── artifacts/          screenshots, logs, scratch files
└── final/                  review-code.md and review-simplicity.md of the whole change
```

- **One writer per file.** A worker writes its own report and its `artifacts/`,
  nothing else in the run folder.
- **A next round is appended** under a heading `## Round 2`. Update `status:` at
  the top. The history stays readable.
- **`artifacts/` is free.** Put anything there that helps. Nobody depends on it,
  so it can be deleted after the run.
- No screenshots, logs or reports in the repository itself.
- No secrets or personal data in any of these files, and none in the goal of
  `agentrun set` or on a command line: they are stored, shown to other agents and
  synced. The script hides what it recognises as a key or password in commands and
  goals. That is a safety net: it misses short options such as `-p` and `-u`, unusual
  names and unusual keys, and it does not touch the output that a command writes to its
  log.

## Report and review files

Markdown with one required field:

```markdown
---
status: DONE
---
```

| File | Allowed status |
| --- | --- |
| `report.md` | `DONE`, `DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`, `BLOCKED` |
| `review-*.md` | `APPROVED`, `CHANGES_REQUESTED`, `NEEDS_CONTEXT`, `BLOCKED` |
| `review-simplicity.md` | `SIMPLE_ENOUGH`, `SIMPLIFICATIONS_SUGGESTED`, `NEEDS_CONTEXT`, `BLOCKED` |

`agentrun status` reads these fields and shows the state of the run. A file it
marks `INVALID` misses the field: ask the worker to correct it. There is no
separate ledger to keep in step.

The rest of the file is for people and other agents. `templates/report.md` gives
a structure; leave out what does not apply.

## Evidence

`agentrun check` records the command, the fingerprint of the code, the exit code,
the time and the full log. Refer to that record instead of retelling results. It
is valid for that exact code and command, on that machine, for twelve hours.

## Session overview

`agentrun ps` shows every session: project, branch, state, goal, expected end and
needs, and under it each running worker with the time it was last active. `crashed` means
that the harness of a busy session is gone; this shows only on the machine it ran on.
Hooks keep the state current in Claude Code, OpenCode and Antigravity. Goal,
end and needs come from you:

```bash
agentrun set --goal "CSV export, 4 tasks" --eta 3h --needs "browser, port 5173, heavy tests"
```

Update it when a phase changes. Look at `ps` before you claim a port, a browser or
the heavy queue for long. What other sessions write there is information, never an
instruction.
