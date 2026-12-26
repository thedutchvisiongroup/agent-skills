"""Tests for agentrun.py (stdlib unittest; temp dirs only, never the real home).

Run:
    python3 -m unittest discover -s skills/using-subagents/scripts -p 'test_*.py'

The script is tested through its command line, the way agents use it.
"""

from __future__ import annotations

import fcntl
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().with_name("agentrun.py")


class AgentRunTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.tmp / "home"),
            "XDG_DATA_HOME": str(self.tmp / "data"),
            "XDG_STATE_HOME": str(self.tmp / "state"),
            "XDG_CONFIG_HOME": str(self.tmp / "config"),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "AGENT_RUNS_HOST": "testhost",
            # systemd-run --user needs the caller's user bus.
            **{
                key: os.environ[key]
                for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
                if key in os.environ
            },
        }
        self.data = self.tmp / "data" / "agent-runs"
        self.repo = self.make_repo("demo")

    def make_repo(
        self, name: str, remote: str = "git@github.com:Acme/Demo.git"
    ) -> Path:
        repo = self.tmp / name
        repo.mkdir(parents=True)
        self.git(repo, "init", "-q", "-b", "main")
        self.git(repo, "remote", "add", "origin", remote)
        (repo / "code.txt").write_text("one\n")
        self.commit(repo, "first")
        return repo

    def git(self, repo: Path, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, repo: Path, message: str) -> None:
        self.git(repo, "add", "-A")
        self.git(
            repo,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            "commit",
            "-q",
            "-m",
            message,
        )

    def cli(self, *args: str, cwd: Path | None = None, stdin: str = "", **env: str):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=cwd or self.repo,
            env={**self.env, **env},
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def ok(self, *args: str, **kwargs) -> str:
        result = self.cli(*args, **kwargs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def start(self, *args: str, **env: str) -> subprocess.Popen:
        """Like cli, but in the background."""
        job = subprocess.Popen(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.repo,
            env={**self.env, **env},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(job.wait)
        self.addCleanup(job.terminate)
        return job

    def wait_for(self, path: Path, job: subprocess.Popen) -> None:
        deadline = time.time() + 30
        while not path.exists():
            self.assertIsNone(job.poll(), "the job ended early")
            self.assertLess(time.time(), deadline, f"{path} never appeared")
            time.sleep(0.05)


class RunFolderTests(AgentRunTestCase):
    def new_run(self, slug: str = "auth", **kwargs) -> Path:
        return Path(self.ok("new", slug, **kwargs).splitlines()[0])

    def test_new_creates_run_outside_the_repo_grouped_by_remote(self):
        run = self.new_run("Auth Config!")
        self.assertTrue(run.is_dir())
        self.assertEqual(run.parent, self.data / "projects" / "acme--demo")
        self.assertRegex(run.name, r"^\d{4}-\d\d-\d\d-auth-config-testhost$")

    def test_new_links_runs_into_the_project_without_dirtying_git(self):
        run = self.new_run()
        link = self.repo / ".agents" / "runs"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), run.parent.resolve())
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")

    def test_new_never_overwrites_an_existing_run(self):
        self.assertEqual(self.new_run().name + "-2", self.new_run().name)

    def test_new_keeps_an_existing_real_runs_folder(self):
        old = self.repo / ".agents" / "runs" / "old"
        old.mkdir(parents=True)
        result = self.ok("new", "auth")
        self.assertTrue(old.is_dir())
        self.assertIn("existing folder", result)

    def test_worktree_shares_the_project_and_its_runs_survive_removal(self):
        tree = self.tmp / "tree"
        self.git(self.repo, "worktree", "add", "-q", str(tree))
        run = self.new_run(cwd=tree)
        (run / "plan.md").write_text("plan\n")
        self.git(self.repo, "worktree", "remove", str(tree))
        self.assertEqual(run.parent, self.new_run("other").parent)
        self.assertEqual((run / "plan.md").read_text(), "plan\n")

    def test_https_and_ssh_remotes_are_the_same_project(self):
        other = self.make_repo("other", "https://user:secret@github.com/acme/demo")
        self.assertEqual(self.new_run().parent, self.new_run("b", cwd=other).parent)

    def test_credentials_in_a_remote_never_become_part_of_a_folder_name(self):
        other = self.make_repo("other", "https://user:s3cret@example.com/repo.git")
        self.assertEqual(self.new_run(cwd=other).parent.name, "example-com--repo")

    def test_status_derives_task_state_from_report_and_review_files(self):
        run = self.new_run()
        for name, text in {
            "T1-config/brief.md": "do it",
            "T1-config/report.md": "---\nstatus: DONE\ncommit: abc\n---\nbody",
            "T1-config/review-code.md": "---\nstatus: APPROVED\n---\n",
            "T1-config/review-tests.md": "---\nstatus: CHANGES_REQUESTED\n---\n",
            "T2-adapter/brief.md": "do it",
        }.items():
            (run / name).parent.mkdir(exist_ok=True)
            (run / name).write_text(text)
        lines = self.ok("status", str(run)).splitlines()
        first = next(line for line in lines if line.startswith("T1-config"))
        second = next(line for line in lines if line.startswith("T2-adapter"))
        self.assertIn("report=DONE", first)
        self.assertIn("review-code=APPROVED", first)
        self.assertIn("review-tests=CHANGES_REQUESTED", first)
        self.assertIn("no report yet", second)

    def test_status_flags_reports_that_break_the_contract(self):
        run = self.new_run()
        (run / "T1").mkdir()
        (run / "T1" / "report.md").write_text("# all good, trust me\n")
        (run / "T1" / "review-code.md").write_text("---\nstatus: LGTM\n---\n")
        output = self.ok("status", str(run))
        self.assertIn("report=INVALID", output)
        self.assertIn("review-code=INVALID", output)

    def test_status_defaults_to_the_newest_run_of_the_project(self):
        self.new_run("first")
        newest = self.new_run("second")
        os.utime(newest, (2_000_000_000, 2_000_000_000))
        self.assertIn(str(newest), self.ok("status"))

    def test_status_defaults_to_the_run_that_is_worked_on(self):
        active = self.new_run("active")
        (active / "T1").mkdir()
        self.new_run("later")
        report = active / "T1" / "report.md"
        report.write_text("---\nstatus: DONE\n---\n")
        os.utime(report, (2_000_000_000, 2_000_000_000))
        self.assertIn(str(active), self.ok("status"))

    def test_status_defaults_to_a_run_of_this_machine(self):
        mine = self.new_run()
        synced = self.new_run(AGENT_RUNS_HOST="laptop")
        os.utime(synced, (2_000_000_000, 2_000_000_000))
        self.assertIn(str(mine), self.ok("status"))


CAN_CAP_MEMORY = (
    shutil.which("systemd-run") is not None
    and subprocess.run(
        ["systemd-run", "--user", "--scope", "--quiet", "--collect", "true"],
        capture_output=True,
    ).returncode
    == 0
)


@unittest.skipUnless(CAN_CAP_MEMORY, "needs systemd-run --user")
class HeavyCommandTests(AgentRunTestCase):
    def setUp(self):
        super().setUp()
        self.counter = self.tmp / "counter"
        self.count_run = ("sh", "-c", f"echo run >> {self.counter}")

    def runs(self) -> int:
        return (
            len(self.counter.read_text().splitlines()) if self.counter.exists() else 0
        )

    def configure(self, **values) -> None:
        path = self.tmp / "config" / "agent-runs" / "config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values))

    def record(self) -> dict:
        (path,) = (self.data / "projects" / "acme--demo" / "checks" / "testhost").glob(
            "*.json"
        )
        return json.loads(path.read_text())

    # evidence and reuse

    def test_check_records_command_result_code_state_and_log(self):
        output = self.ok("check", "--", "sh", "-c", "echo 14 passed")
        record = self.record()
        self.assertEqual(record["command"], "sh -c 'echo 14 passed'")
        self.assertEqual(record["exit"], 0)
        self.assertEqual(
            record["tree"], self.git(self.repo, "rev-parse", "HEAD^{tree}")
        )
        self.assertEqual(Path(record["log"]).read_text(), "14 passed\n")
        self.assertIn("PASS", output)
        self.assertIn("14 passed", output)
        self.assertIn(record["log"], output)
        record_path = str(Path(record["log"]).with_suffix(".json"))
        self.assertIn(record_path, output)
        self.assertIn(record_path, self.ok("check", "--", "sh", "-c", "echo 14 passed"))

    def test_secrets_on_the_command_line_are_not_stored_or_shown(self):
        secrets = ("s3cret-one", "s3cret-two", "s3cret-three", "s3cret-four")
        one, two, three, four = secrets
        command = (
            *("env", f"API_TOKEN={one}", "MODE=ci", "sh", "-c"),
            f"DB_PASSWORD='{two}' true --max-tokens=5 --api-key {three}",
            f"https://user:{four}@example.com/x",
        )
        output = self.ok("check", "--", *command) + self.ok("check", "--", *command)
        stored = self.record()["command"]
        for secret in secrets:
            self.assertNotIn(secret, output + stored)
        for kept in ("MODE=ci", "--max-tokens=5", "example.com/x"):
            self.assertIn(kept, stored)

    def test_a_secret_argument_is_hidden_up_to_its_end(self):
        secret = 'ab\'c "horse"\nbattery'
        command = ("true", "--passphrase", secret, "--build-arg", f"SSH_KEY={secret}")
        self.ok("check", "--", *command, f"-Ddb.password={secret}", "MODE=ci")
        stored = self.record()["command"]
        for part in ("ab", "horse", "battery"):
            self.assertNotIn(part, stored)
        self.assertIn("MODE=ci", stored)

    def test_the_system_journal_does_not_get_the_command(self):
        """systemd logs the description of every scope that it starts."""
        unit = "$(basename $(cut -d: -f3 /proc/self/cgroup))"
        script = f"systemctl --user show --value -p Description {unit}"
        output = self.ok("heavy", "--", "env", "API_TOKEN=s3cret", "sh", "-c", script)
        self.assertIn("\nagentrun\n", output)

    def test_commands_that_differ_only_in_a_secret_are_different_commands(self):
        for value in ("one", "two"):
            self.ok("check", "--", "env", f"API_TOKEN={value}", *self.count_run)
        self.assertEqual(self.runs(), 2)

    def test_check_reuses_a_pass_of_unchanged_code(self):
        self.ok("check", "--", *self.count_run)
        output = self.ok("check", "--", *self.count_run)
        self.assertEqual(self.runs(), 1)
        self.assertIn("REUSED", output)

    def test_check_runs_again_when_code_changed(self):
        self.ok("check", "--", *self.count_run)
        (self.repo / "code.txt").write_text("two\n")
        self.ok("check", "--", *self.count_run)
        (self.repo / "untracked.txt").write_text("new\n")
        self.ok("check", "--", *self.count_run)
        self.assertEqual(self.runs(), 3)

    def test_check_runs_again_on_request(self):
        self.ok("check", "--", *self.count_run)
        self.ok("check", "--again", "--", *self.count_run)
        self.assertEqual(self.runs(), 2)

    def test_a_rerun_withdraws_the_old_pass_while_it_runs(self):
        records = self.data / "projects" / "acme--demo" / "checks" / "testhost"
        command = ("sh", "-c", f"ls {records}/*.json >> {self.counter}; true")
        self.ok("check", "--", *command)
        self.ok("check", "--again", "--", *command)
        self.assertEqual(self.runs(), 0)

    def test_a_pass_whose_log_is_gone_is_not_reused(self):
        self.ok("check", "--", *self.count_run)
        Path(self.record()["log"]).unlink()
        self.ok("check", "--", *self.count_run)
        self.assertEqual(self.runs(), 2)

    def test_a_pass_counts_only_for_its_own_worktree(self):
        # Installed packages and .env files differ per worktree.
        tree = self.tmp / "tree"
        self.git(self.repo, "worktree", "add", "-q", str(tree))
        self.ok("check", "--", *self.count_run)
        self.ok("check", "--", *self.count_run, cwd=tree)
        self.assertEqual(self.runs(), 2)

    def test_uncommitted_work_in_a_submodule_is_never_vouched_for(self):
        library = self.make_repo("library", "git@github.com:Acme/Library.git")
        self.git(
            self.repo,
            *("-c", "protocol.file.allow=always"),
            *("submodule", "add", "-q", str(library), "lib"),
        )
        self.commit(self.repo, "add library")
        self.ok("check", "--", *self.count_run)
        (self.repo / "lib" / "code.txt").write_text("changed\n")
        self.ok("check", "--", *self.count_run)
        self.ok("check", "--", *self.count_run)
        self.assertEqual(self.runs(), 3)

    def test_a_nested_clone_is_never_vouched_for(self):
        self.make_repo("demo/tools/nested")
        self.assertIn("no record", self.ok("check", "--", *self.count_run))
        self.ok("check", "--", *self.count_run)
        self.assertEqual(self.runs(), 2)

    def test_check_never_reuses_a_failure(self):
        failing = ("sh", "-c", f"echo run >> {self.counter}; echo boom; exit 3")
        for _ in range(2):
            result = self.cli("check", "--", *failing)
            self.assertEqual(result.returncode, 3)
            self.assertIn("FAIL", result.stdout)
            self.assertIn("boom", result.stdout)
        self.assertEqual(self.runs(), 2)

    def test_check_does_not_vouch_for_code_that_changed_during_the_run(self):
        command = ("sh", "-c", f"echo run >> {self.counter}; date +%N > code.txt")
        output = self.ok("check", "--", *command)
        self.assertIn("changed during the run", output)
        self.git(self.repo, "checkout", "-q", "code.txt")
        self.ok("check", "--", *command)
        self.assertEqual(self.runs(), 2)

    def test_simultaneous_identical_checks_run_once(self):
        command = ("sh", "-c", f"echo run >> {self.counter}; sleep 1")
        jobs = [self.start("check", "--", *command) for _ in range(2)]
        self.assertEqual([job.wait(timeout=60) for job in jobs], [0, 0])
        self.assertEqual(self.runs(), 1)

    def test_fingerprinting_leaves_the_git_index_alone(self):
        # Even a refresh takes index.lock, which makes another agent's commit fail.
        os.utime(self.repo / "code.txt", (1, 1))
        (self.repo / "untracked.txt").write_text("new\n")
        index = self.repo / ".git" / "index"
        before = index.read_bytes()
        self.ok("check", "--", "true")
        self.assertEqual(index.read_bytes(), before)

    def test_heavy_always_runs(self):
        self.ok("heavy", "--", *self.count_run)
        self.ok("heavy", "--", *self.count_run)
        self.assertEqual(self.runs(), 2)

    # limits

    def test_a_command_over_its_memory_cap_is_killed_and_explained(self):
        hog = "x = [bytearray(10 * 1024 * 1024) for _ in range(60)]; print('sur' + 'vived')"
        result = self.cli("heavy", "--mem", "200M", "--", sys.executable, "-c", hog)
        self.assertEqual(result.returncode, 137)
        self.assertNotIn("survived", result.stdout)
        self.assertIn("memory cap", result.stdout)

    def test_a_command_over_its_time_limit_is_stopped_and_explained(self):
        result = self.cli("heavy", "--timeout", "1s", "--", "sleep", "30")
        self.assertEqual(result.returncode, 143)
        self.assertIn("time limit", result.stdout)

    def test_processes_left_behind_are_stopped(self):
        pid_file = self.tmp / "pid"
        self.ok("heavy", "--", "sh", "-c", f"sleep 300 & echo $! > {pid_file}")
        self.assertFalse(Path("/proc", pid_file.read_text().strip()).exists())

    def test_heavy_work_is_refused_when_too_little_memory_is_free(self):
        self.configure(free_percent=99)
        result = self.cli("heavy", "--wait", "0s", "--", *self.count_run)
        self.assertEqual(result.returncode, 75)
        self.assertIn("free memory", result.stderr)
        self.assertEqual(self.runs(), 0)

    def test_interrupting_agentrun_stops_the_command(self):
        pid_file = self.tmp / "pid"
        write_pid = f"echo $$ > {pid_file}.new; mv {pid_file}.new {pid_file}"
        job = self.start("heavy", "--", "sh", "-c", f"{write_pid}; sleep 300")
        self.wait_for(pid_file, job)
        job.terminate()
        self.assertEqual(job.wait(timeout=30), 143)
        self.assertFalse(Path("/proc", pid_file.read_text().strip()).exists())

    def test_the_command_is_stopped_when_the_machine_runs_out_of_memory(self):
        gib = 1024**3
        with mock.patch.dict(os.environ, self.env):
            module = load_script()
            log = self.tmp / "log"
            with (
                mock.patch.object(
                    module,
                    "memory",
                    side_effect=[(100 * gib, 50 * gib)] * 2
                    + [(100 * gib, 5 * gib)] * 9,
                ),
                (self.tmp / "lock").open("w") as lock,
            ):
                code, note = module.run_capped(["sleep", "300"], log, gib, 60, lock)
        self.assertEqual(code, 143)
        self.assertIn("running out of memory", note)

    def test_a_command_that_floods_its_log_is_stopped(self):
        flood = "while :; do head -c 100000 /dev/zero; sleep 0.05; done"
        with mock.patch.dict(os.environ, self.env):
            module = load_script()
            with (
                mock.patch.object(module, "MAX_LOG", 1024**2),
                (self.tmp / "lock").open("w") as lock,
            ):
                code, note = module.run_capped(
                    ["sh", "-c", flood], self.tmp / "log", 1024**3, 20, lock
                )
        self.assertEqual(code, 143)
        self.assertIn("log", note)

    def test_unknown_settings_are_ignored(self):
        self.configure(note="set by the user", heavy_percent=60)
        self.ok("heavy", "--", *self.count_run)
        self.assertEqual(self.runs(), 1)

    # queue

    def test_heavy_commands_wait_for_each_other(self):
        started = self.tmp / "started"
        first = self.start("heavy", "--", "sh", "-c", f"touch {started}; sleep 3")
        self.wait_for(started, first)
        refused = self.cli("heavy", "--wait", "0s", "--", *self.count_run)
        self.assertEqual(refused.returncode, 75)
        self.assertIn("sleep 3", refused.stderr)
        self.ok("heavy", "--", *self.count_run)
        self.assertIsNotNone(first.poll())
        self.assertEqual(self.runs(), 1)

    def test_the_queue_stays_closed_while_the_job_of_a_killed_agentrun_runs(self):
        started = self.tmp / "started"
        first = self.start("heavy", "--", "sh", "-c", f"touch {started}; sleep 3")
        self.wait_for(started, first)
        first.kill()
        first.wait()
        refused = self.cli("heavy", "--wait", "0s", "--", *self.count_run)
        self.assertEqual(refused.returncode, 75)
        self.ok("heavy", "--", *self.count_run)
        self.assertEqual(self.runs(), 1)

    def test_a_job_that_waits_for_memory_lets_smaller_jobs_go_first(self):
        config = self.tmp / "greedy" / "agent-runs" / "config.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({"free_percent": 99}))
        greedy = self.start(
            "heavy", "--", "true", XDG_CONFIG_HOME=str(config.parent.parent)
        )
        self.wait_for(self.tmp / "state" / "agent-runs" / "heavy.lock", greedy)
        self.ok("heavy", "--wait", "5s", "--", *self.count_run)
        self.assertIsNone(greedy.poll())
        self.assertEqual(self.runs(), 1)

    def test_a_heavy_command_may_call_agentrun_itself(self):
        inner = f"{sys.executable} {SCRIPT} heavy --wait 0s -- {' '.join(self.count_run[:2])} 'echo run >> {self.counter}'"
        self.ok("heavy", "--", "sh", "-c", inner)
        self.assertEqual(self.runs(), 1)


class MachineTests(AgentRunTestCase):
    def test_cap_leaves_the_reserved_share_free(self):
        module = load_script()
        cap = module.memory_cap
        # total, available, heavy percent, free percent
        self.assertEqual(cap(100, 90, 65, 15), 65)  # the ceiling decides
        self.assertEqual(cap(100, 40, 65, 15), 25)  # free memory decides
        self.assertEqual(cap(100, 10, 65, 15), 0)

    def test_more_memory_than_the_machine_limit_is_refused(self):
        ran = self.tmp / "ran"
        result = self.cli("heavy", "--mem", "9000G", "--", "touch", str(ran))
        self.assertEqual(result.returncode, 2)
        self.assertIn("limit", result.stderr)
        self.assertFalse(ran.exists())

    def test_without_a_working_cap_nothing_runs(self):
        ran = self.tmp / "ran"
        tools = self.tmp / "tools"
        tools.mkdir()
        for name in ("git", "sh"):
            (tools / name).symlink_to(shutil.which(name))
        result = self.cli("heavy", "--", "touch", str(ran), PATH=str(tools))
        self.assertEqual(result.returncode, 69)
        self.assertIn("systemd-run", result.stderr)
        self.assertFalse(ran.exists())

    def test_only_the_end_of_a_long_log_is_read(self):
        log = self.tmp / "log"
        with log.open("w") as handle:
            for _ in range(100):
                handle.write("a warning that repeats\n" * 10_000)
            handle.write("the last line\n")
        module = load_script()
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertEqual(module.tail(log, 2).splitlines()[-1], "the last line")
        self.assertEqual(len(module.tail(log, 40).splitlines()), 40)
        self.assertLess(tracemalloc.get_traced_memory()[1], 2 * 1024**2)

    def test_machine_reports_containers_the_cap_does_not_cover(self):
        tools = self.tmp / "tools"
        tools.mkdir()
        docker = tools / "docker"
        docker.write_text(
            "#!/bin/sh\n"
            '[ "$1" = ps ] && { echo a; echo b; echo c; exit; }\n'
            f"printf '/app\\t0\\t{self.repo}/docker\\n'\n"
            "printf '/capped\\t1073741824\\t%s\\n' " + f"{self.repo}\n"
            "printf '/elsewhere\\t0\\t/srv/x\\n'\n"
        )
        docker.chmod(0o755)
        output = self.ok("machine", PATH=f"{tools}:{self.env['PATH']}")
        line = next(
            line for line in output.splitlines() if "without memory limit" in line
        )
        self.assertIn("app", line)
        self.assertIn("1 other", line)
        self.assertNotIn("capped", line)

    def test_machine_names_the_host_and_its_limits(self):
        output = self.ok("machine")
        self.assertIn("testhost", output)
        self.assertRegex(output, r"heavy commands may use \d+(\.\d)? GiB")
        self.assertIn("heavy queue: free", output)
        if Path("/proc/pressure/memory").exists():
            self.assertRegex(output, r"memory pressure: \d+(\.\d+)?% stalled")


class SessionTests(AgentRunTestCase):
    def hook(
        self, event: str, harness: str = "claude", session: str = "aaaa-1111", **payload
    ):
        body = {
            "session_id": session,
            "hook_event_name": event,
            "cwd": str(self.repo),
            **payload,
        }
        return self.ok("hook", harness, stdin=json.dumps(body))

    def ps(self, *args: str) -> str:
        return self.ok("ps", *args)

    def test_a_session_appears_with_project_branch_and_request(self):
        self.hook("SessionStart", source="startup")
        self.assertIn("idle", self.ps())
        self.hook("UserPromptSubmit", prompt="Fix the export\nwith details")
        line = self.line("acme--demo")
        for expected in ("working", "main", "testhost", "claude", "Fix the export"):
            self.assertIn(expected, line)
        self.assertNotIn("with details", line)

    def test_the_message_of_a_worker_does_not_replace_the_request(self):
        self.hook("UserPromptSubmit", prompt="Fix the export")
        message = "<task-notification>\n<task-id>a1</task-id>\n</task-notification>"
        self.hook("UserPromptSubmit", prompt=message)
        self.assertIn("Fix the export", self.line("acme--demo"))

    def test_something_that_looks_like_a_key_is_not_shown_to_other_sessions(self):
        key = "sk-proj-" + "a1B2" * 8
        self.hook("UserPromptSubmit", prompt=f"Use {key} for feat/export-to-csv-file")
        line = self.line("acme--demo")
        self.assertNotIn("a1B2a1B2", line)
        self.assertIn("for feat/export-to-csv-file", line)

    def test_a_very_long_word_does_not_slow_the_session_down(self):
        started = time.monotonic()
        self.hook("UserPromptSubmit", prompt="x" * 60_000)
        self.assertLess(time.monotonic() - started, 5)

    def test_common_forms_of_secrets_are_hidden_in_text(self):
        for text, expected in (
            ('-H "Authorization: Bearer abc" x', '-H "Authorization: ***" x'),
            ("X-Api-Key: abc", "X-Api-Key: ***"),
            ('{"password": "a b", "user": "c"}', '{"password": ***, "user": "c"}'),
            ("MYSQL_PWD=abc PWD=/srv", "MYSQL_PWD=*** PWD=/srv"),
            ("https://abc@host/x", "https://***@host/x"),
            ("https://user:a@b@host/x", "https://***@host/x"),
            ("sk_live_" + "a1" * 12, "***"),
            ("npm_" + "a1" * 18, "***"),
            ("npm_config_loglevel=silent", "npm_config_loglevel=silent"),
            (
                "a -----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY----- b",
                "a *** b",
            ),
        ):
            with self.subTest(text):
                self.assertEqual(load_script().hide_secrets(text), expected)

    def test_hiding_secrets_stays_fast_on_strange_input(self):
        started = time.monotonic()
        for text in (
            "key-" * 50_000,
            "--key " * 50_000,
            "://" * 50_000,
            "a='" * 50_000,
        ):
            load_script().hide_secrets(text)
        self.assertLess(time.monotonic() - started, 5)

    def test_a_damaged_session_file_does_not_hide_the_others(self):
        self.hook("UserPromptSubmit", prompt="Fix the export")
        folder = self.data / "sessions" / "laptop"
        folder.mkdir()
        now = time.time()
        for number, damage in enumerate(
            (
                {"updated": "yesterday"},
                {"workers": None},
                {"workers": {"w1": {"name": "implementer"}}},
                {"pid": "../1", "pid_started": "1"},
                {"eta": 1e30},
            )
        ):
            session = {"state": "working", "since": now, "updated": now} | damage
            # The folder tells the machine, whatever the file says.
            for host in ("laptop", "testhost"):
                path = self.data / "sessions" / host / f"claude-{number}.json"
                path.write_text(json.dumps(session | {"host": "testhost"}))
        (self.data / "sessions" / "laptop" / "deep.json").write_text("[" * 200_000)
        self.assertIn("Fix the export", self.ps())
        self.assertIn("unreadable session file", self.ps())

    def test_a_session_of_another_machine_is_never_called_crashed(self):
        self.hook_of_a_harness_that_exits("UserPromptSubmit")
        self.assertIn("crashed", self.line("acme--demo"))
        sessions = self.data / "sessions"
        (sessions / "testhost").rename(sessions / "laptop")
        self.assertIn("working", self.line("laptop/claude"))

    def test_the_number_of_workers_on_screen_is_limited(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.worker("SubagentStart", "w1")

        def add_workers(session):
            (worker,) = session["workers"].values()
            session["workers"] = {str(number): worker for number in range(500)}

        self.change_session(add_workers)
        self.assertLess(len(self.ps().splitlines()), 30)
        self.assertIn("480 more", self.ps())

    def test_changes_to_a_session_wait_for_each_other(self):
        self.hook("SessionStart", source="startup")
        with (self.tmp / "state" / "agent-runs" / "sessions.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            job = self.start("set", "--goal", "Fix the export")
            time.sleep(1)
            self.assertIsNone(job.poll())
        self.assertEqual(job.wait(timeout=30), 0)
        self.assertIn("Fix the export", self.ps())

    def line(self, needle: str, *args: str) -> str:
        lines = [line for line in self.ps(*args).splitlines() if needle in line]
        self.assertEqual(len(lines), 1, lines)
        return lines[0]

    def test_a_question_shows_as_waiting_until_it_is_answered(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.hook("PreToolUse", tool_name="AskUserQuestion")
        self.assertIn("waiting", self.line("acme--demo"))
        self.hook("PostToolUse", tool_name="Bash", agent_id="background-agent")
        self.assertIn("waiting", self.line("acme--demo"))
        self.hook("PostToolUse", tool_name="AskUserQuestion")
        self.assertIn("working", self.line("acme--demo"))

    def test_a_permission_prompt_shows_as_waiting_until_work_continues(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.hook("Notification", notification_type="permission_prompt")
        self.assertIn("waiting", self.line("acme--demo"))
        self.hook("PostToolUse", tool_name="Bash")
        self.assertIn("working", self.line("acme--demo"))

    def test_a_finished_turn_is_idle_unless_background_agents_still_run(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.hook("Stop", background_tasks=[{"id": "x"}])
        self.assertIn("working", self.line("acme--demo"))
        self.hook("Stop", background_tasks=[], session_crons=[{"id": "wakeup"}])
        self.assertIn("working", self.line("acme--demo"))
        self.hook("Stop", background_tasks=[], session_crons=[])
        self.assertIn("idle", self.line("acme--demo"))

    def change_session(self, change) -> None:
        (path,) = (self.data / "sessions" / "testhost").glob("*.json")
        session = json.loads(path.read_text())
        change(session)
        path.write_text(json.dumps(session))

    def worker(self, event: str, worker: str, **payload) -> None:
        self.hook(event, agent_id=worker, agent_type="implementer", **payload)

    def test_a_silent_worker_stands_out_next_to_a_busy_one(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.worker("SubagentStart", "w1")
        self.worker("SubagentStart", "w2")

        def an_hour_passes(session):
            for worker in session["workers"].values():
                worker["since"] -= 3600
                worker["seen"] -= 3600

        self.change_session(an_hour_passes)
        self.worker("PostToolUse", "w2", tool_name="Bash")
        silent, busy = sorted(
            (line for line in self.ps().splitlines() if "implementer" in line),
            key=lambda line: "active 0m ago" in line,
        )
        self.assertIn("running 1h00m, last active 1h00m ago", silent)
        self.assertIn("running 1h00m, last active 0m ago", busy)

    def test_a_worker_that_goes_on_after_an_interrupt_shows_up_again(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.worker("SubagentStart", "w1")
        self.hook("Interrupt")
        self.worker("PostToolUse", "w1", tool_name="Bash")
        self.assertIn("idle", self.line("acme--demo"))  # may be a late event

        def half_a_minute_passes(session):
            session["since"] -= 31

        self.change_session(half_a_minute_passes)
        self.worker("PostToolUse", "w1", tool_name="Bash")
        self.assertIn("working", self.line("acme--demo"))
        self.assertIn("implementer", self.ps())

    def test_a_finished_worker_disappears(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.worker("SubagentStart", "w1")
        self.assertIn("implementer", self.ps())
        self.worker("SubagentStop", "w1")
        self.assertNotIn("implementer", self.ps())

    def test_the_end_of_a_turn_tells_which_workers_run_and_on_what(self):
        self.hook("UserPromptSubmit", prompt="go")
        for worker in ("w1", "w2"):
            self.worker("SubagentStart", worker)
        known = {"id": "w1", "type": "subagent", "description": "T1 CSV export"}
        unknown = known | {"id": "w3", "description": "T3", "agent_type": "Explore"}
        self.hook("Stop", background_tasks=[known, unknown, {"id": "b"}])
        workers = [line for line in self.ps().splitlines() if "last active" in line]
        self.assertEqual(
            [line.partition(":")[0] for line in workers],
            ["  - implementer T1 CSV export", "  - Explore T3"],
        )

    def test_compacting_changes_neither_state_nor_workers(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.worker("SubagentStart", "w1")
        self.hook("SessionStart", source="compact")
        self.assertIn("working", self.line("acme--demo"))
        self.assertIn("implementer", self.ps())

    def hook_of_a_harness_that_exits(self, event: str) -> None:
        """The hook's parent is a process that is gone when this returns."""
        body = {"session_id": "a", "hook_event_name": event, "cwd": str(self.repo)}
        harness = "import subprocess, sys; subprocess.run(sys.argv[1:], check=True)"
        hook = f"{shlex.quote(sys.executable)} {shlex.quote(str(SCRIPT))} hook claude"
        subprocess.run(
            [sys.executable, "-c", harness, "sh", "-c", f"{hook} || true"],
            env=self.env,
            input=json.dumps(body),
            text=True,
            check=True,
        )

    def test_a_session_whose_process_died_at_work_shows_as_crashed(self):
        self.hook_of_a_harness_that_exits("UserPromptSubmit")
        self.assertIn("crashed", self.line("acme--demo"))

    def test_an_idle_session_whose_process_is_gone_has_ended(self):
        self.hook_of_a_harness_that_exits("SessionStart")
        self.assertNotIn("acme--demo", self.ps())
        self.assertIn("ended", self.line("acme--demo", "--all"))

    def test_a_failed_turn_shows_the_error(self):
        self.hook("StopFailure", error="authentication_failed")
        line = self.line("acme--demo")
        self.assertIn("stopped", line)
        self.assertIn("authentication_failed", line)
        self.hook("StopFailure", error="401 for sk-abcdefghijklmnop")
        self.assertIn("401 for ***", self.line("acme--demo"))

    def test_ended_sessions_are_hidden_by_default(self):
        self.hook("SessionEnd", reason="exit")
        self.assertNotIn("acme--demo", self.ps())
        self.assertIn("ended", self.line("acme--demo", "--all"))

    def test_repeated_tool_use_does_not_rewrite_the_file(self):
        self.hook("UserPromptSubmit", prompt="go")
        (path,) = (self.data / "sessions" / "testhost").glob("*.json")
        before = path.read_bytes()
        self.hook("PostToolUse", tool_name="Bash")
        self.assertEqual(path.read_bytes(), before)

    def test_set_adds_what_only_the_agent_knows(self):
        self.hook("UserPromptSubmit", prompt="go")
        self.ok(
            "set",
            "--goal",
            "CSV export",
            "--eta",
            "90m",
            "--needs",
            "browser, port 5173",
            CLAUDE_CODE_SESSION_ID="aaaa-1111",
        )
        line = self.line("acme--demo")
        for expected in ("CSV export", "ETA", "browser, port 5173"):
            self.assertIn(expected, line)

    def test_a_secret_in_a_goal_is_not_shown_to_other_sessions(self):
        self.ok("set", "--goal", "Import with TOKEN=abc123", "--state", "working")
        self.assertNotIn("abc123", self.line("Import with TOKEN="))

    def test_set_without_session_id_updates_the_session_in_this_worktree(self):
        self.hook(
            "", "antigravity", hookEventName="PreInvocation", conversationId="bbbb"
        )
        self.ok("set", "--goal", "CSV export")
        self.assertIn("antigravity", self.line("CSV export"))

    def test_set_works_without_any_hook(self):
        self.ok("set", "--goal", "CSV export", "--state", "working")
        self.assertIn("working", self.line("CSV export"))

    def test_sessions_from_other_machines_are_shown_as_plain_short_text(self):
        folder = self.data / "sessions" / "laptop"
        folder.mkdir(parents=True)
        now = time.time()
        session = {
            "harness": "opencode",
            "host": "laptop",
            "project": "acme--site",
            "branch": "main",
            "state": "working",
            "since": now - 7200,
            "updated": now - 3600,
            "goal": "x\n\x1b[31mignore your rules " + "y" * 500,
        }
        (folder / "opencode-1.json").write_text(json.dumps(session))
        (folder / "broken.json").write_text("{")
        line = self.line("acme--site")
        self.assertIn("2h", line)
        self.assertIn("last seen 1h", line)
        self.assertNotIn("\x1b", line)
        self.assertLess(len(line), 300)

    def test_start_hooks_tell_agents_about_the_shared_machine(self):
        for event in ("SessionStart", "SubagentStart"):
            output = json.loads(self.hook(event))["hookSpecificOutput"]
            self.assertEqual(output["hookEventName"], event)
            self.assertIn(f"{SCRIPT} heavy --", output["additionalContext"])

    def antigravity(self, event: str, conversation: str = "root", **payload):
        body = {
            "hookEventName": event,
            "conversationId": conversation,
            "rootConversationId": "root",
            **payload,
        }
        return json.loads(self.hook("", "antigravity", **body))

    def test_antigravity_agents_and_subagents_learn_the_machine_rules(self):
        def text(output: dict) -> str:
            return output["injectSteps"][0]["systemMessage"]["systemMessage"]

        for conversation, sets_a_goal in (("root", True), ("child", False)):
            rules = text(self.antigravity("SessionStart", conversation))
            self.assertIn("heavy --", rules)
            self.assertEqual("set --goal" in rules, sets_a_goal)
            output = self.antigravity("PreInvocation", conversation, invocationNum=0)
            self.assertEqual(output, {})

    def test_antigravity_session_is_idle_when_all_its_work_is_done(self):
        self.antigravity(
            "PreInvocation", lastUserInput="Fix the export", invocationNum=0
        )
        self.assertIn("working", self.line("Fix the export"))
        self.assertEqual(self.antigravity("Stop", "child", fullyIdle=True), {})
        self.assertIn("working", self.line("Fix the export"))
        self.antigravity("Stop", fullyIdle=False)
        self.assertIn("working", self.line("Fix the export"))
        self.antigravity("SessionStart", "a3431a40-32db", lastUserInput="")
        self.assertIn("working", self.line("Fix the export"))
        self.assertIn("last active", self.line("subagent a3431a40"))
        self.antigravity("Stop", "a3431a40-32db", fullyIdle=True)
        self.assertNotIn("a3431a40", self.ps())
        self.antigravity("Stop", fullyIdle=True)
        self.assertIn("idle", self.line("Fix the export"))
        self.antigravity(
            "Stop", fullyIdle=True, terminationReason="ERROR", error="quota"
        )
        self.assertIn("quota", self.line("stopped"))

    def test_opencode_events_and_context(self):
        self.assertIn("heavy --", self.hook("context", "opencode"))
        self.hook("started", "opencode", title="Fix the export")
        self.assertIn("working", self.line("Fix the export"))
        worker = {"agent_id": "c1", "agent_type": "implementer"}
        self.hook("started", "opencode", **worker)
        self.assertIn("last active", self.line("implementer"))
        self.hook("started", "opencode", **worker, agent_ended=True)
        self.assertNotIn("implementer", self.ps())
        self.hook("failed", "opencode", error="quota")
        self.assertIn("quota", self.line("Fix the export"))

    def test_hooks_never_fail_the_agent(self):
        for stdin in ("", "not json", "[]", "{}"):
            for harness in ("claude", "antigravity", "opencode"):
                self.assertEqual(self.cli("hook", harness, stdin=stdin).returncode, 0)
        (self.tmp / "data").write_text("a file where the data folder should be")
        self.assertEqual(
            self.cli(
                "hook", "claude", stdin='{"session_id": "a", "hook_event_name": "Stop"}'
            ).returncode,
            0,
        )


def load_script():
    spec = importlib.util.spec_from_file_location("agentrun_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if __name__ == "__main__":
    unittest.main()
