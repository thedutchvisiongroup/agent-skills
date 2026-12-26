# Unattended runs

For work that goes on while the user is away. Two things end such a night early:
an open question, and a machine or login that stops. Settle both before the user
leaves.

## Before the user leaves

Start a dry run of the slowest check right away, and go through this list while it runs:

- [ ] The plan is approved, with review tiers, exceptions and stop conditions.
- [ ] All foreseeable questions are asked. Write every brief now, also of later tasks,
      and ask what you would want to know when working from it.
- [ ] Permissions are settled: may workers commit, may you push or open a PR,
      may packages be installed? Commit signing and hooks work without a prompt
      (`commits.md`).
- [ ] The harness does not wait for a click (`harness-notes.md`), and the login
      stays valid for the night. An expired login stops everything.
- [ ] `agentrun machine` is healthy: budget, disk, cap works. On a laptop: on the
      charger, lid open, and suspend off for the session, for example by starting it
      under `systemd-inhibit --what=sleep:idle`.
- [ ] Tests and services work now. Containers that do heavy work have a memory limit, or
      the user accepts the risk (`machine-safety.md`).
- [ ] The user knows that an update comes about every hour, and that one which is more
      than half an hour late is a reason to run `agentrun ps` in a terminal.
- [ ] There is more independent work than one chain, so a blocked task does not
      block the night.

If something here cannot be settled, say what will not happen because of it.

## Decide or park

Never use a tool that waits for the user. Decide yourself, or park.

| | Examples | Do |
| --- | --- | --- |
| **Decide** | Naming, structure inside a module, order of tasks, a test approach, a library function that already exists in the project | Choose the simplest option that fits the plan and the code. Log it |
| **Park** | Product behaviour, scope, interfaces and data formats that others already use, a new dependency, lower quality or security, deleting data, anything outside this branch or machine | Log the question with your advice. Continue with tasks that do not depend on it |

The test is: can the user undo this tomorrow by reverting one commit, without
anything being lost or sent? If not, park.

Parking a question does not have to stop the task. When there is a cautious option that
the user can widen later, build that one and put the question in the summary: leave the
e-mail addresses out of the export, and ask.

`decisions.md`, one entry each:

```markdown
## Taken
- 02:14 T3 — kept the date format of the existing export. Alternative: ISO. Undo: revert abc1234.

## Parked
- 03:05 T4 — may the export contain e-mail addresses? Advice: no. Waiting: T4, T6.
```

## While it runs

- Keep the state in files: reports, `decisions.md`, commits. Update
  `agentrun set` at each phase.
- Every command has a time limit. Without `agentrun`, use `timeout 10m …`.
- The same failure twice: stop repeating it. Park the task with what you tried, and
  take its unfinished work out before the next task starts (`commits.md`).
- Nothing changed state in a long time: find out why before you dispatch more.
- Nothing left that is approved and unblocked: finish properly and stop. Do not
  invent work.
- At a usage limit: record where you are, so the run can be resumed.
- Approaching the deadline: start no new task, finish and verify what is open.

## The hourly update

For every run that takes longer than about an hour, also when the user is around. It
tells the user that the work goes on, and it makes you look for a stuck worker.

Right after the first dispatch, set a repeating timer of one hour with the scheduler of
the harness (`harness-notes.md`) and this prompt:

```
Hourly update of run <run>. Run `agentrun status <run>` and `agentrun ps`. Tell the user
in at most six lines: finished since the last update, running now and last active when,
waiting or parked, and the expected end. Act on a stuck worker of this run, then go on.
```

- Give the update as a normal chat message, also when nothing changed. Say so then.
- Base it on those two commands, not on what you remember.
- A long turn of your own delays the timer: it fires when you are idle. Dispatch in the
  background and end your turn.
- Remove the timer when the run is finished or stopped.
- No scheduler here: give the update whenever a worker reports and the last one is more
  than an hour old, and tell the user beforehand that it is not exact.

## Resuming after a crash or restart

1. `agentrun status <run>`, `git status`, `git log`, `decisions.md`, `agentrun ps`.
2. Trust files and commits, not your memory. A task without a report is not done;
   an interrupted command may have done half its work.
3. Check what still runs before you start anything again: servers, containers, the
   heavy queue.
4. If the machine went down, find the cause first (`journalctl -b -1 -e`), or the
   next attempt ends the same way.
5. Set the timer for the hourly update again if it is gone.
6. Continue with the first task that is not accepted.

## The summary in the morning

Fill in `templates/summary.md` and give the short version in chat: what is ready, what
was not verified, and what the user should do first.
