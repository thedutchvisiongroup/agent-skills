# Reviews

Independent review finds what the author cannot see. It costs time, so its weight
follows the risk. You propose the tier per task, the user approves it with the plan.

## Tiers

| Tier | For | Seats |
| --- | --- | --- |
| Light | Small and contained: documentation, texts, a local fix or refactor behind existing tests | One `code-reviewer`, who judges code and tests together |
| Standard | Normal features, refactors and fixes | `code-reviewer` and `tdd-expert`, side by side |
| Sensitive | Anything in the list below, whatever its size | Standard plus `security-reviewer` |

Sensitive: login, sessions, permissions and roles; payments; personal data;
cryptography and secrets; uploads and parsing external input; dependencies and
lockfiles; security-relevant configuration and infrastructure.

When in doubt, take the higher tier. Raise it when a task turns out larger or more
sensitive than planned; lowering it needs the user.

Optional for visible UI: `ui-reviewer`, with screenshots of about 1440 and 390
pixels wide in `artifacts/`, or a page it can open.

## Freeze first

All seats of a task judge the same version. With commits that is `BASE..HEAD`;
record `BASE` before you dispatch the implementer.
When tasks alternate on one branch, give the hashes of this task instead of a range.
Without commits nobody writes in that folder until the reviews are back.

## What a reviewer gets

- the brief with the requirements, and the report of the implementer;
- the exact change: the commit range, or the list of files;
- where the evidence is: the `record:` path that `agentrun check` printed;
- its file: `<run>/<task>/review-code.md`, and which other seats are planned;
- concerns the implementer raised.

Do not tell a reviewer what to ignore or how serious something is.

## What a reviewer does

- Judge its own field. A signal for another field is one line under "handoff";
  you decide who looks at it.
- Read evidence instead of repeating it. Evidence counts when it belongs to this
  version. For a concrete doubt, run the one test that settles it. A reviewer does
  not run the full suite, coverage of everything, or a stress test.
- Look something up when the verdict depends on it, not as a ritual.
- Report every finding with `path:line`, what goes wrong, and `Critical`,
  `Important` or `Minor`. Only the first two block.
- Never change the reviewed files.

## Fixing

1. Wait for all seats and combine their findings into one list.
2. Resume the implementer with that list. It fixes, runs the covering tests and
   appends the round to its report.
3. The seats that had blocking findings check the fixes and what those fixes touch.
   They do not start over. A seat that approved looks again only when the fixes
   change what it judged.
4. When the third review still finds blockers, stop. Take the work out (`commits.md`)
   and rethink the task with the user. In an unattended run, park it.

Nothing builds on work with an open `Critical` or `Important` finding.

## The final checks

After integration, on one frozen version and side by side:

- **The whole change**, one `code-reviewer`: do the parts fit, is anything built
  twice, does it meet the goal? Skip it for a single task; its review covered this.
- **Simplicity**, `simple-code-checker`: always, once, over all written work.

Simplicity findings do not block. With the user present, show them and let the user
choose. In an unattended run, apply only findings rated High that provably keep the
behaviour, each as a separate commit so it can be reverted. Resume the implementer who
wrote that code, or give them to one implementer as a small task. Park the rest in the
summary.

Changes after the final review get a review of those changes, not a new round of
everything, and the full checks run once more on the result.

## Exceptions

Skipping new tests, skipping the test review and lowering a tier are three separate
exceptions. Each needs the user's yes in advance, a reason and another check in its
place. A small task is a reason for the light tier, not for no review.
