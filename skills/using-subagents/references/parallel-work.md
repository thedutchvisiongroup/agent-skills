# Parallel work

Parallel work saves time only when tasks are really independent. Otherwise it buys
conflicts, waiting and rework.

## How many

- **Reading** (exploring, reviewing, researching) runs side by side freely: three
  to five agents, on inputs that do not change meanwhile.
- **Writing** has one writer by default. Use two or three when the plan shows
  sizeable tasks that are ready at the same time, shorten the longest chain, and
  pass every point below:
  - no shared files;
  - no shared database, port, container, cache or generated output;
  - neither needs the result of the other;
  - no open decision between them;
  - combining the results needs no judgement.

"Probably independent" means one after the other.

## Keep it flowing

- Dispatch a task when its own dependencies are done. Waiting for a whole batch
  leaves agents idle behind the slowest one.
- Review a finished task while independent tasks go on, if it is committed: a commit
  stays the same while others write. Reviewers then read `git show <hash>`, not the
  files in the folder, and leave a doubt that needs a test run to you. Without commits,
  the next writer waits for the reviews.
- Fixes go to the front of the queue, but still one writer at a time. A task that
  builds on the reviewed work waits for the verdict.
- Wait for everything only before integration, the full checks and the final review.
- Use waiting time to prepare contracts, not to build ahead on a guess.

## Same folder or a worktree each

| Situation | Use |
| --- | --- |
| One writer | The shared folder |
| Two or three writers, disjoint files, no shared test state | The shared folder; the coordinator commits after all of them stopped |
| Writers whose tests or builds would influence each other | One worktree and branch each |

A worktree is a fresh checkout. Dependencies, `.env` files, database names and
ports must be set up per worktree, so plan that or stay with one writer. Create it
from the branch of this run, not from the default branch, and one at a time. Put it
outside the repository or in an ignored folder, or `agentrun check` records nothing.

## What breaks when agents share a folder

| Trap | What happens | Do |
| --- | --- | --- |
| Two full test suites | Memory runs out, or both use the same test database | `agentrun check`; it queues them |
| Tests while another agent edits | Failures that belong to nobody | Focused tests during work, full checks when writers are idle |
| `devbox run` twice at once, Devbox older than 0.20.0 | Both share one script file: commands fail, or end without running ([issue 3025](https://github.com/jetify-com/devbox/issues/3025)) | One call at a time: `devbox run -- sh -c 'a & b & wait'`. A pass without output is not a pass |
| Formatter or `lint --fix` on everything | Rewrites files of others | Only on your own files |
| Package installs | Lockfile and `node_modules` change under running tests | One owner, while nobody else writes or tests |
| Commits by several agents | `index.lock` errors, or files of others in your commit | See `commits.md` |
| Dev servers and browsers | Port conflicts, forgotten processes | One owner per port; stop them (`machine-safety.md`) |
| Snapshots and generated code | Overwritten results | One owner, or a last integration task |

## Integrate

Check first that no two tasks changed the same file; if they did, stop and resolve it.
Then bring in one task at a time (`commits.md`), and run the full checks at the end.
