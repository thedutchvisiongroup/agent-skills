# Dispatching

A worker starts with an empty context. Whatever you do not write down, it guesses.

## The contract

The brief in `<run>/<Tn-name>/brief.md` says what must become true. The message, from
the matching template, says how to work here and points to the brief. A named agent
already knows its method; give it the task, not the method.

The templates use XML tags, so a worker can tell the task from its context, limits and
output. Keep the tags as they are, and keep the text inside them short: every extra rule
makes the others weaker.

| Part | Where | Content |
| --- | --- | --- |
| Objective | brief | One task, one sentence |
| Requirements | brief | What must be true afterwards, in checkable terms, with the user's decisions |
| Context | brief | Where it fits, interfaces to follow, files to start from as `path:line` |
| Scope | message | What it may touch, what others are working on now |
| Commands | message | The exact commands for one test, the affected tests, and lint and types |
| Authority | message | Whether it may commit (`commits.md`), install packages, use a browser |
| Output | message | The path of its report |

Leave out the full plan, the conversation and other tasks; they pull the worker
into decisions that are yours. Hand over paths instead of pasted files. Explore or
research something once and pass the path of the report.

An agent without a role prompt of its own also needs the rules that ours carry: test
first, no questions to the user, no agents of its own, a report with `status:` and a
short answer.

## Status messages

Every worker writes its report file and returns fewer than 15 lines.

| Status | Meaning | You |
| --- | --- | --- |
| `DONE` | Finished and verified by the worker | Start the review of its tier |
| `DONE_WITH_CONCERNS` | Finished, with doubts | Read the concerns first; pass them to the reviewers |
| `NEEDS_CONTEXT` | A question only you or the user can answer | Answer and resume the same worker |
| `BLOCKED` | Cannot finish as specified | Change something: more context, smaller scope, a stronger model, or the user |

Never repeat the same prompt and hope for another result. If a task is blocked
twice, the split is wrong.

Answer questions yourself when the plan, the code or the user's earlier words
hold the answer. Otherwise bundle them into one question to the user, or park
them when the user is away (`unattended-runs.md`). Workers never use a tool that
asks the user: in some harnesses the question bypasses you, in others it hangs.

## Resuming

Resume the same worker for fixes and answers; it still knows the task. Start a
fresh one when the approach failed or the worker lost its way.

## While workers run

- Prepare the contracts of the next tasks, read finished reports, or wait. Do not
  investigate or build the same thing yourself.
- Do not poll in a loop. Let the harness wake you, or wait on a condition.
- `agentrun ps` shows per worker when it was last active. During a command that time
  stands still. A worker is stuck when it is quiet for longer than its longest command
  may take; for `agentrun` that includes up to 30 minutes of waiting for its turn. Look
  at its output, then stop and re-brief it.
- Do not send a worker a message to ask whether it is alive. It reads messages between
  two steps, so a stuck worker does not answer and a healthy one loses its thread.

## Your own context

Read the status line and the concerns; open the full report when the status or a
review gives a reason. The diff shows what happened, a report shows what the
worker believes happened. Keep state in the run folder, so a compaction or a
crash costs you nothing.
