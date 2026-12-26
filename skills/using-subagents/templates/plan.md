# Plan: [NAME]

## Goal

[What is true when this is done, and how we can tell]

## Not included

[What the user excluded, or what might be expected but is left out]

## Tasks

| Task | Size | Agent | Files | Depends on | Review tier and why |
| --- | --- | --- | --- | --- | --- |
| T1 [name] | [1 / 2 / 4 / 8] | implementer | [paths] | - | [light / standard / sensitive: reason] |
| Finish: integration, full checks, final review | [1 / 2 / 4 / 8] | - | - | all | - |

Longest chain: [T1 → T3]. Side by side: [T2 with T3, because …], or nothing.
First dispatch: [output of `date`, filled in when it happens]

## Checks

- One behaviour: `[command]`
- Affected part: `[command]`
- Everything, once per integrated version: `agentrun check --mem [need] -- [command]`,
  takes about [minutes] and [GB]
- Workers for tests at most: [number]

## Allowed without asking

- Commit per task on `[branch]`: [yes / no]
- Push, or open a PR: [yes / no]
- Install packages: [no / which]

## Exceptions

[None, or: which test or review is skipped, why, and what replaces it]

## The user is

[available / away from … until …], time zone [Europe/Amsterdam]

## Stop when

[Deadline, budget, or a finding that changes the plan]
