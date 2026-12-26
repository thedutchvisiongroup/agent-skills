# Planning

How to split work, choose agents and get the plan approved.

## Is delegation worth it

Every dispatch pays for a fresh system prompt, a contract and a report. It pays
off when the worker's reading and test output would flood your context, when the
work needs an independent look, or when tasks really run side by side. It does
not pay off for a few lines, for work that needs the conversation, or for a
decision that is still open. Group small edits into one task, also unrelated ones: a
typo or a changed setting is not worth a worker and a review of its own.

| Work | Agents in total, without the reviewers |
| --- | --- |
| A fact, a small change | none, or one |
| A bounded feature or fix | one to three |
| Several parts that can be described apart | four or more, each with its own responsibility |

This counts the whole run, not what runs at once; `parallel-work.md` limits that.

Good size for a task: one outcome, specified on one page, with checks that prove
it. Larger means open decisions inside the task; smaller means overhead.

## Split along dependencies

Two tasks belong together, or run one after the other, when they share:

- **files**, including registries, routes, lockfiles, changelogs and generated code;
- **knowledge**, such as the same pricing rule in two places;
- **state**, such as a database, port, container or environment file;
- **a decision** that is still open. Decide it in the plan, or two workers will
  decide it differently.

A feature and its tests are one task. An interface that others build on is its
own task and goes first. Files that everything touches get one owner, or a last
integration task.

Write tasks as a small graph: `T3 depends on T1`. Find the longest chain and
start it first; that chain decides the total time.

Give every task a size of 1, 2, 4 or 8, compared with the other tasks and with its
review included. The finish (integration, full checks, final review) gets one too. The
hourly update calculates the percentage done from these sizes.

## Choose agents

List the agents that exist now and read their descriptions. For TDVG work:

| Work | Agent |
| --- | --- |
| Tests and source, configuration, scripts, review fixes | `implementer` |
| Review of code (and of tests, in the light tier) | `code-reviewer` |
| Review of tests | `tdd-expert` |
| Review of sensitive paths | `security-reviewer` |
| Review of rendered UI | `ui-reviewer`, optional, needs screenshots or a browser |
| Final simplicity check | `simple-code-checker` |
| Reading and searching | the harness's read-only explorer |

If a required agent is missing, that work is blocked until the user agrees on a
replacement. Do not silently use a general agent, and do not write agent definitions
yourself.

Use a strong model for planning, review and debugging, and a cheaper one for
mechanical, fully specified work. Name the choice in the plan.

## The plan

Copy `templates/plan.md` and fill in every section. `reviews.md` explains the tiers
and which exceptions need a yes in advance. Know what the full test suite costs in
minutes and memory; the schedule of the whole run depends on it.

Present the outline in chat with the path to the file. Mention the run folder; ask
about its location only when the user wants it elsewhere.

## Changing an approved plan

Ask again when the change touches what the user agreed to: goal, scope,
behaviour, guarantees, review tier, exceptions or permissions.

Decide yourself, and note it in `decisions.md`, when it only touches execution:
the order, splitting or merging tasks inside the scope, another model, one more
worker, or repeating a failed dispatch in another form.
