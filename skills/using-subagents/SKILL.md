---
name: using-subagents
description: Coordinates delegated and unattended work with subagents. Covers planning and approval, dispatch, parallel work, risk-tiered independent review, commits per task, a shared run folder and session overview, and keeping the machine alive with memory-capped commands. Use for delegated features, refactors, fixes and multi-part work, for autonomous or overnight runs, and before running full test suites, builds, browsers or other heavy commands on a machine shared with other agents.
---

# Using Subagents

You coordinate; workers execute. You own the plan, every decision, all contact
with the user and the machine you run on.

## Rules that always hold

1. **The user approves the plan before the first dispatch.** Approval is a yes
   in words, not silence.
2. **Workers write the project files.** One implementer owns the tests and the
   source of its task. A coordinator that edits project files loses its overview
   and its independence.
3. **Nothing is accepted on the author's word.** The review tier in the approved
   plan decides how much independent review a task gets.
4. **Heavy commands go through `agentrun`**, by you and by every worker. One
   uncapped test suite can freeze the machine and stop every session on it.
5. **Never start a stress or load test without explicit approval** for that test,
   with a memory and a time limit.
6. **Only you dispatch, ask the user, integrate and push.** Workers report
   questions and concerns; they do not start agents of their own. Push only when
   the user asked for it.

## Choose a route

| Route | When |
| --- | --- |
| Direct | Small, tightly coupled or interactive work. This skill ends here; rule 4 and 5 still hold. A dedicated coordinator does not edit project files and uses one implementer instead. |
| One worker | One bounded task that you can specify in a page, or reading that would flood your context. |
| Orchestration | Several bounded tasks, or one long chain you would rather steer than execute. |

More agents cost more tokens and more coordination. Delegate when it buys a
clean context, independence or real parallel time, not by default.

## Workflow

### 1. Prepare

- Ask everything you need, bundled: goal, what "done" means, constraints,
  forbidden areas, and whether the user stays available. Another round only for
  what the answers raise. For work without the
  user, follow `references/unattended-runs.md` from here on.
- Look at the machine and the other sessions: `agentrun machine`, `agentrun ps`.
  A session without hooks does not show up in `ps`.
- List the agents that exist here and now. Definitions differ per machine.

### 2. Plan

- `agentrun new <slug>` creates the run folder and prints its path. Write
  `plan.md` there from `templates/plan.md`; `references/planning.md` explains how
  to split the work and pick agents.
- The plan holds the tasks as a dependency graph, the exact test commands, the
  review tier per task and what you may do without asking (commit, push, install).
- Present it briefly and wait for the yes. Then `agentrun set --goal … --eta …`.

### 3. Run

- Dispatch every task whose dependencies are met, in the background when the
  harness can. When a worker finishes, handle its result and dispatch what
  became ready. Do not wait for a whole batch.
- One writer at a time is the default. `references/parallel-work.md` says when
  two or three are worth it.
- Give each worker a complete contract (`references/dispatching.md`). It knows
  nothing but what you write down.
- When the run takes longer than about an hour, set a timer after the first dispatch and
  give the user an update in the chat every hour, with the percentage done, the hours
  left and the expected end (`references/unattended-runs.md`).
- After each result: `agentrun status <run>`, log decisions in `decisions.md`, and move
  on. Do not redo or shadow the work of a running agent.

### 4. Review

- All review seats of a task start together on the same frozen version. Combine
  their findings into one fix round for the same implementer, then re-review only
  the fixes. See `references/reviews.md`.
- Reviewers read recorded evidence. They run a single deciding test for a
  concrete doubt, never the full suite.
- When the third review still finds blockers, the plan is wrong, not the code.
  Stop that task and take its work out (`references/commits.md`).

### 5. Finish

- Integrate, then run the full checks on that version: `agentrun check -- <command>`.
  In OpenCode `implementer` runs them and you read the record. When later fixes
  change the code, run them once more at the very end.
- Final review of the whole change and the mandatory `simple-code-checker` run,
  in parallel. For a single task the task review is the final review.
- Stop servers, browsers and containers you started. Write `summary.md` from
  `templates/summary.md` and give the user the result, what was not verified, and
  the decisions that are theirs.

## agentrun

`python3 ~/.agents/skills/using-subagents/scripts/agentrun.py <command>`, or the
same file in the `scripts/` folder next to this SKILL.md. Python standard library
only; `--help` explains the options.

| Command | Purpose |
| --- | --- |
| `machine` | What the machine can take now: memory budget, load, disk, queue, uncapped containers |
| `check -- CMD` | Tests, lint, types. Memory-capped, one at a time per machine, reuses a recorded pass of the same code |
| `heavy -- CMD` | Builds, browsers and anything else heavy. Same cap and queue, always runs |
| `new SLUG` | Create a run folder outside the repository, reachable through `.agents/runs` |
| `status [RUN]` | Task states, read from the report files |
| `set --goal … --eta 90m --needs …` | Tell other sessions what this session does |
| `ps` | All sessions on all synced machines, their workers and when each was last active, and the heavy queue |

## References

Read a reference when you reach its phase, not up front.

| Reference | Read it when |
| --- | --- |
| `references/planning.md` | Splitting work, choosing agents and models, getting approval |
| `references/dispatching.md` | Writing a contract, handling statuses, resuming workers |
| `references/run-contract.md` | Writing or reading files in the run folder |
| `references/parallel-work.md` | More than one worker is active |
| `references/reviews.md` | Choosing a tier, reviewing, fixing, the final checks |
| `references/machine-safety.md` | Running anything heavy, starting servers, a slow or full machine |
| `references/unattended-runs.md` | The user leaves, a run takes longer than an hour, or a run must be resumed |
| `references/commits.md` | Workers may commit |
| `references/harness-notes.md` | Using OpenCode, Claude Code or Antigravity CLI mechanics |

Templates to copy: `templates/plan.md`, `implementer.md`, `reviewer.md`,
`explorer.md`, `report.md`, `summary.md`.
