# Machine safety

Other sessions, and often the user, work on the same machine. When memory runs out
the machine freezes and all of them lose their work. Preventing that has priority
over finishing your task.

## The rules

1. Run full test suites, builds, type checks of a whole project, browsers and
   anything else heavy through `agentrun check` or `agentrun heavy`. Focused tests
   of a few seconds do not need it.
2. Never start a stress, load, soak or fuzz test without explicit approval for that
   test. Then run it with `heavy --mem … --timeout …`.
3. Stop everything you start.
4. If a check does not fit, report it as not run. Never report it as passed.

## check and heavy

```bash
agentrun check -- npm test                      # tests, lint, types
agentrun heavy --timeout 45m -- npm run build   # needs its output, so never reused
agentrun heavy --mem 4G -- npx playwright test
```

Both run the command in its own memory-capped group: at most 65% of the RAM, and it
only starts with a cap that leaves 15% free. A command that needs more is killed, the
machine and the other sessions go on. If other programs grow meanwhile and half of that
reserve is gone, the command is stopped too. One such command runs at a time per
machine; the others wait in line. Limits per machine are in
`~/.config/agent-runs/config.json` and belong to the user:

```json
{ "heavy_percent": 65, "free_percent": 15 }
```

`check` remembers a pass. Running it again on unchanged code returns at once with
`REUSED PASS`. Git does not see everything: use `--again` after changing `.env`,
installed packages, a database or a service, and put variables inside the command:
`check -- env MODE=ci npm test`. Several steps in one check: `check -- sh -c 'npm run
lint && npm test'`. Use `heavy` when you need what the command produces.

Without `--mem` a command starts as soon as 2 GiB is available, with whatever is free at
that moment. When you know what a suite needs, reserve it: `--mem 7G` waits until that
much is free instead of starting too small.

The full output goes to a log file; you see the end of it. Default limits: 30
minutes to wait in line, 30 minutes to run. That is longer than most harnesses let a
command take, so start it in the background or pass a long timeout.

| Exit code | Meaning | Do |
| --- | --- | --- |
| 69 | The cap cannot be enforced here | Run only light checks, report the rest as not run |
| 75 | No turn, or too little free memory | Free what you started, or do other work and try later |
| 137 | Killed, most likely at the memory cap | Fewer workers. If the printed cap was small because the machine was busy: `--mem` |
| 143 | Stopped; the last lines say why | Time limit: a smaller part, or find out why it hangs. Memory of the machine: free something first. Log too large: find the loop |

## Workers

Test runners start one worker per core, and each takes memory. Set the number:
about one worker per 2 GiB of budget, and at most half the cores. For example
`vitest run --maxWorkers=4`, `jest -w 4`, `phpunit` through `paratest -p 4`,
`pytest -n 4`, `playwright test --workers=2`. Use the run mode, never watch or UI
mode.

## Keep an eye on it

Run `agentrun machine` before you start a batch, before you start a server or a
browser, and when things become slow. Scale down when:

- the budget is below 2 GiB;
- the load is higher than the number of cores;
- less than 10% of the disk is free;
- the memory pressure is above 1%. Above 10%: start nothing and stop your own jobs.

Put what matters into the contract of a worker, for example "4 workers at most, no
browser, port 5173 is taken".

## Containers

Containers run under the Docker daemon. `docker compose exec app php artisan test`
goes through the queue, but the cap covers only the client, not the container. So
give containers their own limit:

- your own: `docker run --rm --memory 2g --memory-swap 2g …`;
- of the project: `mem_limit` in the compose file. That is a project change, so
  propose it.

Exit code 137 from `docker compose exec` means the limit of the container, not that of
`agentrun`. And when the client stops, at a time limit for example, the tests inside go
on: look with `docker compose top app` and stop them before you start again.

`agentrun machine` lists containers without a limit. Do not stop, change or prune
containers you did not start.

## Servers and browsers

`heavy` keeps the queue closed, so it does not fit a server that must stay up.
Start such a server in its own capped unit and stop it by name:

```bash
systemd-run --user --collect --same-dir --unit=agent-web-5173 \
  -p MemoryMax=2G -p MemorySwapMax=0 -p RuntimeMaxSec=4h -- npm run dev
journalctl --user -u agent-web-5173 -n 50
systemctl --user stop agent-web-5173
```

One owner per server. Never kill processes by name (`pkill node`): that hits the
agent itself and other people's work. Close every browser you opened.

## What this does not cover

Commands you run outside `agentrun` have no cap, except in Claude Code, where all
shell commands of a session together get 8 GB. Containers, see above. A machine
that is already full before you start stays full; then the right action is to wait
or to do light work.
