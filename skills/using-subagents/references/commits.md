# Commits by workers

A commit per task gives a recovery point after a crash, an exact range to review,
and a change that can be reverted on its own. The price: a commit looks finished
while it is not reviewed yet, and a careless commit takes other people's work
along. These rules keep the first and avoid the second.

## Permission

Committing is off until the user allows it, once per run, together with the plan:
"workers commit per task on branch X". That never includes push, PR, merge, amend
or rebase. Without it nobody commits.

## Before the first dispatch

```bash
git branch --show-current          # a feature branch, not the default branch
git status --short                 # note what was already there; it stays untouched
git config --get commit.gpgsign    # if true, prove that signing needs no prompt:
timeout 30 git commit-tree -S -m preflight 'HEAD^{tree}' </dev/null
```

If signing or a hook cannot work unattended, tell the user before they leave. Never
change signing or hook settings yourself.

## Who commits

| Situation | Who |
| --- | --- |
| One writer in the folder | The implementer, at the end of its task |
| A worktree and branch per writer | Each implementer, on its own branch |
| Several writers in one folder | Only the coordinator, after all writers stopped, one commit per task |

Several agents committing in one folder fail on `index.lock`, and commit hooks may
stash away the unfinished work of others.

## How

```bash
git add -A -- path/one path/two
git commit -m "feat(exports): add csv writer" -- path/one path/two
git show --stat --format='%h %s' HEAD   # only your own files?
```

- Commit when the checks of the task are green, and once more per fix round.
- Always name the paths. Not `git add .`, `git commit -a` or a commit without paths.
- Follow the commit convention of the project; the body says why.
- A failing hook: fix the cause in your own files. If the cause lies elsewhere,
  report `BLOCKED`.
- Forbidden: `--no-verify`, `--amend`, `rebase`, `reset`, `stash`, `clean`,
  switching branches, `push`, and changes to Git configuration or remotes. Undo your
  own commit with `git revert`.
- Report the hashes.

## Work that was not accepted

A blocked or rejected task leaves changes behind, and the next task would build on them
and test them. Take them out first, without losing them:

- **Committed**: the implementer reverts its own commits, `git revert --no-edit <hash>`.
- **Not committed**: the implementer saves its own files as a patch and restores them.

```bash
mkdir -p <run>/<task>/artifacts &&
git add -A -- <paths> &&
git diff --cached --binary --no-ext-diff --no-textconv --no-color -- <paths> > <patch> &&
git apply --check --reverse --index <patch> &&
git restore --source=HEAD --staged --worktree -- <paths>
```

`<patch>` is `<run>/<task>/artifacts/unfinished.patch`. Keep the `&&`: the files may
only go once Git has accepted the patch. `git apply --index <patch>` brings them back.
If the task changed a lockfile, install the packages again. Note the hashes or the
patch in `decisions.md`.

## Review and integrate

- Record `BASE=$(git rev-parse HEAD)` before each dispatch. Reviewers read
  `git diff BASE..HEAD`, never `HEAD~1`, or `git show <hashes>` when tasks alternate.
- Committed is not accepted. Fixes are new commits.
- Task branches are named `<type>/<slug>--<task>`. Merge them one at a time with
  `git merge --no-ff` and run the affected tests after each. Resolve a conflict by
  understanding it, not with `-X ours`.
- Remove a worktree only after its work is merged, and never with `--force`.
- Push only when the user asked for it: this branch, to the existing remote,
  without force.
