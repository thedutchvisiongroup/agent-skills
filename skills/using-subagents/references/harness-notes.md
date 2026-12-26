# Harness notes

How the concepts map to three harnesses. Checked on 2026-12-26 against the official
documentation of Claude Code 2.1.357, OpenCode 2.6.7 and Antigravity CLI 1.6.4.
Harnesses change fast: when something differs, trust the tool you have in front of you.

| | Claude Code | OpenCode v2 | Antigravity CLI |
| --- | --- | --- | --- |
| Start a worker | `Agent` | `subagent` (`agent`, `description`, `prompt`) | `invoke_subagent` |
| Several at once | several calls in one message | several calls in one message | several entries in `Subagents` |
| In the background | default | always | always |
| Resume a worker | `SendMessage` | `subagent` with its `sessionID` | `send_message` |
| List agents | the `Agent` tool, `/agents` | the `subagent` tool, `opencode debug agents` | `agy agents` |
| Ask the user (never in a worker) | `AskUserQuestion`, absent in workers | `question`, reaches the user directly | `ask_question`, keep out of `tools` |
| Nesting by default | 3 levels | 2 levels | 5 levels |
| Worktree per worker | `isolation: worktree` | none; create one yourself | `Workspace: branch` |
| Model per worker | per call or in the definition | per call or in the definition | `inherit`, `flash`, `pro` |
| Overview hooks | full | full | no waiting state, no end of session, workers without a name |
| Timer for the hourly update | `CronCreate`, `CronDelete` | `automation` tools | `schedule`, stop with `manage_task` |

A worker never sees your conversation, and its result is not shown to the user. The
harness maximum for nesting is no invitation: only the coordinator dispatches.

## Claude Code

- The main conversation is the coordinator. `skills:` in an agent definition loads
  the full skill text at the start of every worker.
- Background workers wake you when they finish. The built-in `Explore` and `Plan`
  agents cannot write a report and cannot be resumed; take their answer from the
  message.
- A timer from `CronCreate` belongs to this conversation. It fires only when you are idle,
  an hourly one up to half an hour late, and not under `claude -p`. After
  `claude --resume` it is still there; check with `CronList`.
- Worktrees start from the default branch unless the setting `worktree.baseRef` is
  `"head"`. Ignored files such as `.env` come along only through `.worktreeinclude`.
- A foreground command may run 10 minutes at most; use `run_in_background` for
  longer ones. At exit, background commands are killed and not restarted on resume.
- `CLAUDE_CODE_TOOL_MEMORY_LIMIT` caps all shell commands of a session together.
  The TDVG settings set 8 GB. `agentrun` commands have their own cap. If the
  harness cannot apply it, only `claude --debug` tells.
- Unattended: choose a permission mode that does not prompt (Shift+Tab switches it in a
  running session). Better, before the start: let the rest be denied instead of waited
  on, with
  `claude --settings '{"permissions":{"denyInsteadOfPrompting":true}}'`. Start with
  `CLAUDE_CODE_RETRY_WATCHDOG=1` to keep retrying and wait for a usage reset. A running
  conversation goes on under new flags with `claude --continue`. A failed login still
  ends the run.

## OpenCode

- Workers always run in the background; you get a message when they finish. The
  setting for nesting is `experimental.subagent_depth`.
- There is no to-do tool. The run folder holds the state.
- The timer is an automation: `tools.automation.create` with trigger
  `{ type: "every", every: "1 hour" }` and a prompt action to this session. The tools are
  still experimental, and an automation outlives the session: delete yours when the run
  ends. The list also shows those of other sessions; leave them alone.
- An `ask` permission waits forever when nobody is there; `opencode run` rejects it
  instead and goes on. The TDVG rules ask for `rm` and `git push`. `--auto` approves
  everything that is not denied, those two included, so use it only with a policy in the
  user's own configuration. A policy wins from every rule and from `--auto`:

  ```jsonc
  "policies": [
    { "action": "tool.use", "resource": "shell:git push *", "effect": "deny" },
    { "action": "tool.use", "resource": "shell:git -C * push *", "effect": "deny" },
    { "action": "tool.use", "resource": "shell:rm -rf *", "effect": "deny" },
    { "action": "tool.use", "resource": "shell:rm -fr *", "effect": "deny" }
  ]
  ```
- The TDVG orchestrator may not run `check` and `heavy`, because those run any
  command. It has `implementer` run all tests, also after a merge, and reads the
  record.
- `$(…)` inside a command makes the orchestrator's rules ask for permission. Write
  commit messages as plain `-m "…"` texts.
- Shell commands stop after 2 minutes by default. Pass a longer `timeout`, or
  `background: true` for long ones.
- Sessions live in a background service and turns resume after a restart. No resume
  after a usage limit was found.
- `explore` cannot edit files; take its answer from the message.
- The plugin `agent-runs.ts` gives every agent the machine rules and fills the
  overview.

## Antigravity CLI

- An agent definition with an unknown tool name does not start, and without `tools`
  it gets only a small read-only set. `skills:` does not load the skill text; the
  agent has to activate its skills.
- `schedule` takes a `CronExpression` and a `Prompt`. Set `IsDaemon` to true, or the timer
  stops with your current task.
- Workers keep their context after they finish; `manage_subagents` lists and stops
  them. `self`, `/swarm`, `/boost` and `/teamwork` are not a TDVG route.
- Permission prompts of workers reach the user and wait. `agy -p` refuses what is not
  approved, reports it only on stderr and still exits with 0, so check the result.
- Writing outside the workspace asks for approval. For the night add an `allow` rule
  `write_file(/home/<user>/.local/share/agent-runs)`; rules need the absolute path.
- The terminal sandbox can block `systemd-run` and Docker. `agentrun machine` shows
  whether the cap works.
- A bare `agy` stops when the terminal closes. `agy server` keeps turns running. No
  automatic resume after a crash or a spent quota was found.

## Another harness

Find out how to start a worker with an empty context, which agents exist, whether a
worker can ask the user, and whether hooks exist. Without hooks, keep the overview
going yourself with `agentrun set --state working` and `--state ended`.
