"""Tests for scripts/link.py (stdlib unittest; temp dirs only, never the real home).

Run:
    PYTHONDONTWRITEBYTECODE=1 uv run python -m unittest discover -s scripts -p 'test_*.py' -v
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rich.console import Console

SCRIPT = Path(__file__).resolve().with_name("link.py")
_spec = importlib.util.spec_from_file_location("link_under_test", SCRIPT)
link = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = link  # dataclasses resolve annotations via sys.modules
_spec.loader.exec_module(link)


class LinkTestCase(unittest.TestCase):
    """Points every HOME/repo-derived module constant at a temp dir."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        self.home = self.tmp / "home"
        self.repo.mkdir()
        self.home.mkdir()
        self.managed = self.tmp / "etc-opencode"
        oc_target = self.home / ".config" / "opencode"
        cl_target = self.home / ".claude"
        ag_target = self.home / ".gemini" / "config"
        ag_settings = self.home / ".gemini" / "antigravity-cli" / "settings.json"
        overrides = {
            "REPO_ROOT": self.repo,
            "HOME": self.home,
            "SKILLS_SOURCE_DIR": self.repo / "skills",
            "AGENTS_GLOBAL": self.home / ".agents" / "skills",
            "STATE_FILE": self.repo / "scripts" / ".link-state.json",
            "OPENCODE_SOURCE_DIR": self.repo / "opencode",
            "OPENCODE_TARGET_DIR": oc_target,
            "MANAGED_TARGET_DIR": self.managed,
            "CONFIG_FILE_MAP": {
                "tdvg-standards.json": oc_target / "config.json",
                "tdvg-required.json": self.managed / "opencode.jsonc",
            },
            "CLAUDE_SOURCE_DIR": self.repo / "claude",
            "CLAUDE_TARGET_DIR": cl_target,
            "MERGE_FILE_MAP": {
                "tdvg-settings.json": cl_target / "settings.json",
                "tdvg-mcp.json": self.home / ".claude.json",
            },
            "ANTIGRAVITY_SOURCE_DIR": self.repo / "antigravity",
            "ANTIGRAVITY_TARGET_DIR": ag_target,
            "ANTIGRAVITY_SETTINGS_FILE": ag_settings,
            "ANTIGRAVITY_MERGE_FILE_MAP": {
                "tdvg-settings.json": ag_settings,
                "tdvg-mcp.json": ag_target / "mcp_config.json",
            },
            "console": Console(file=io.StringIO(), width=200),
        }
        for name, value in overrides.items():
            patcher = mock.patch.object(link, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, rel: str, text: str = "x") -> Path:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def write_json(self, path: Path, data) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return path

    def read_json(self, path: Path):
        return json.loads(path.read_text())

    def output(self) -> str:
        return link.console.file.getvalue()

    def clear_output(self) -> None:
        link.console.file.seek(0)
        link.console.file.truncate()

    def flat_output(self) -> str:
        """The output with whitespace collapsed (rich wraps long lines)."""
        return " ".join(self.output().split())

    def table_row(self, label: str) -> list[str]:
        """The cells of the table row whose first cell is label."""
        for line in self.output().splitlines():
            cells = [cell.strip() for cell in line.strip().strip("│").split("│")]
            if cells[0] == label:
                return cells
        self.fail(f"no table row for {label}")


class DiscoveryTests(LinkTestCase):
    def test_claude_files_map_one_to_one_into_claude_dir(self):
        self.write("claude/CLAUDE.md")
        self.write("claude/agents/implementer.md")
        items = {i.key: i for i in link.discover_claude_items()}
        self.assertEqual(set(items), {"claude/CLAUDE.md", "claude/agents/implementer.md"})
        agent = items["claude/agents/implementer.md"]
        self.assertEqual(agent.target, self.home / ".claude" / "agents" / "implementer.md")
        self.assertEqual(agent.kind, "symlink")
        self.assertEqual(agent.label, "claude/agents/implementer.md")

    def test_claude_discovery_skips_repo_only_files(self):
        self.write("claude/hooks/guard.py")
        for skipped in (
            "claude/hooks/test_guard.py",
            "claude/hooks/guard_test.py",
            "claude/hooks/guard.test.ts",
            "claude/hooks/__pycache__/guard.cpython-314.pyc",
            "claude/hooks/stray.pyc",
        ):
            self.write(skipped)
        keys = [i.key for i in link.discover_claude_items()]
        self.assertEqual(keys, ["claude/hooks/guard.py"])

    def test_claude_configs_are_merge_items_with_fixed_targets(self):
        self.write("claude/configs/tdvg-settings.json", "{}")
        self.write("claude/configs/tdvg-mcp.json", "{}")
        self.write("claude/configs/unmapped.json", "{}")
        items = {i.key: i for i in link.discover_claude_items()}
        self.assertEqual(
            set(items),
            {"claude/configs/tdvg-settings.json", "claude/configs/tdvg-mcp.json"},
        )
        settings = items["claude/configs/tdvg-settings.json"]
        self.assertEqual(settings.kind, "merge")
        self.assertEqual(settings.target, self.home / ".claude" / "settings.json")
        self.assertEqual(
            items["claude/configs/tdvg-mcp.json"].target, self.home / ".claude.json"
        )

    def test_claude_discovery_without_source_dir_is_empty(self):
        self.assertEqual(link.discover_claude_items(), [])

    def test_opencode_discovery_is_unchanged(self):
        self.write("opencode/agents/a.md")
        self.write("opencode/plugins/p/x.ts")
        self.write("opencode/plugins/p/x.test.ts")
        self.write("opencode/configs/tdvg-standards.json", "{}")
        items = {i.key: i for i in link.discover_opencode_items()}
        self.assertEqual(
            set(items),
            {
                "opencode/agents/a.md",
                "opencode/plugins/p/x.ts",
                "opencode/configs/tdvg-standards.json",
            },
        )
        oc = self.home / ".config" / "opencode"
        self.assertEqual(items["opencode/agents/a.md"].target, oc / "agents" / "a.md")
        cfg = items["opencode/configs/tdvg-standards.json"]
        self.assertEqual(cfg.target, oc / "config.json")
        self.assertEqual(cfg.kind, "symlink")
        self.assertFalse(cfg.managed)

    def test_opencode_required_config_stays_managed(self):
        self.write("opencode/configs/tdvg-required.json", "{}")
        (item,) = link.discover_opencode_items()
        self.assertTrue(item.managed)

    def test_antigravity_files_map_one_to_one_into_gemini_config(self):
        self.write("antigravity/AGENTS.md")
        self.write("antigravity/agents/implementer.md")
        self.write("antigravity/hooks/test_guard.py")
        items = {i.key: i for i in link.discover_antigravity_items()}
        self.assertEqual(
            set(items), {"antigravity/AGENTS.md", "antigravity/agents/implementer.md"}
        )
        config = self.home / ".gemini" / "config"
        self.assertEqual(items["antigravity/AGENTS.md"].target, config / "AGENTS.md")
        agent = items["antigravity/agents/implementer.md"]
        self.assertEqual(agent.target, config / "agents" / "implementer.md")
        self.assertEqual(agent.kind, "symlink")
        self.assertEqual(agent.label, "antigravity/agents/implementer.md")

    def test_antigravity_configs_are_merge_items_with_their_own_targets(self):
        for tree in ("claude", "antigravity"):
            self.write(f"{tree}/configs/tdvg-settings.json", "{}")
            self.write(f"{tree}/configs/tdvg-mcp.json", "{}")
        self.write("antigravity/configs/unmapped.json", "{}")
        items = {i.key: i for i in link.discover_antigravity_items()}
        self.assertEqual(
            set(items),
            {
                "antigravity/configs/tdvg-settings.json",
                "antigravity/configs/tdvg-mcp.json",
            },
        )
        settings = items["antigravity/configs/tdvg-settings.json"]
        self.assertEqual(settings.kind, "merge")
        self.assertEqual(
            settings.target, self.home / ".gemini" / "antigravity-cli" / "settings.json"
        )
        self.assertEqual(
            items["antigravity/configs/tdvg-mcp.json"].target,
            self.home / ".gemini" / "config" / "mcp_config.json",
        )
        claude = {i.key: i.target for i in link.discover_claude_items()}
        self.assertEqual(
            claude["claude/configs/tdvg-settings.json"],
            self.home / ".claude" / "settings.json",
        )

    def test_antigravity_discovery_without_source_dir_is_empty(self):
        self.assertEqual(link.discover_antigravity_items(), [])


class ItemTargetForKeyTests(LinkTestCase):
    def test_antigravity_keys_resolve_without_repo_files(self):
        gemini = self.home / ".gemini"
        expected = {
            "antigravity/AGENTS.md": gemini / "config" / "AGENTS.md",
            "antigravity/agents/implementer.md": gemini
            / "config"
            / "agents"
            / "implementer.md",
            "antigravity/configs/tdvg-settings.json": gemini
            / "antigravity-cli"
            / "settings.json",
            "antigravity/configs/tdvg-mcp.json": gemini / "config" / "mcp_config.json",
            "antigravity/configs/unmapped.json": None,
            "antigravity": None,
        }
        for key, target in expected.items():
            self.assertEqual(link._item_target_for_key(key), target, key)

    def test_claude_and_opencode_keys_are_unchanged(self):
        self.assertEqual(
            link._item_target_for_key("claude/configs/tdvg-settings.json"),
            self.home / ".claude" / "settings.json",
        )
        self.assertEqual(
            link._item_target_for_key("opencode/agents/a.md"),
            self.home / ".config" / "opencode" / "agents" / "a.md",
        )
        self.assertIsNone(link._item_target_for_key("other/a.md"))


class ProductionTargetTests(unittest.TestCase):
    """The real targets relative to HOME and the real repo config files
    (constants and read-only repo files; never HOME)."""

    def test_repo_config_files_match_their_merge_maps(self):
        for tree, merge_map in (
            ("antigravity", link.ANTIGRAVITY_MERGE_FILE_MAP),
            ("claude", link.MERGE_FILE_MAP),
        ):
            configs = link.REPO_ROOT / tree / "configs"
            with self.subTest(tree=tree):
                self.assertEqual(
                    sorted(path.name for path in configs.iterdir()), sorted(merge_map)
                )
                for name in merge_map:
                    self.assertIsInstance(
                        json.loads((configs / name).read_text()), dict
                    )

    def test_antigravity_targets(self):
        gemini = link.HOME / ".gemini"
        self.assertEqual(link.ANTIGRAVITY_SOURCE_DIR, link.REPO_ROOT / "antigravity")
        self.assertEqual(link.ANTIGRAVITY_TARGET_DIR, gemini / "config")
        self.assertEqual(
            link.ANTIGRAVITY_MERGE_FILE_MAP,
            {
                "tdvg-settings.json": gemini / "antigravity-cli" / "settings.json",
                "tdvg-mcp.json": gemini / "config" / "mcp_config.json",
                "tdvg-hooks.json": gemini / "config" / "hooks.json",
            },
        )


SETTINGS = {
    "$schema": "https://example.invalid/schema.json",
    "permissions": {"ask": ["Bash(rm *)"], "deny": ["Read(**/.env)", "Agent(claude)"]},
}
MCP = {"mcpServers": {"context7": {"type": "http", "url": "https://mcp.example/mcp"}}}


class RepoHooksTests(unittest.TestCase):
    """The hooks we ship must survive a missing script: a non-zero exit of a
    hook can block the agent."""

    def commands(self, value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "command":
                    yield item
                else:
                    yield from self.commands(item)
        elif isinstance(value, list):
            for item in value:
                yield from self.commands(item)

    def test_hook_commands_succeed_without_the_script(self):
        for harness, name, key in (
            ("claude", "tdvg-settings.json", "hooks"),
            ("antigravity", "tdvg-hooks.json", "agent-runs"),
        ):
            config = json.loads(
                (link.REPO_ROOT / harness / "configs" / name).read_text()
            )
            commands = set(self.commands(config[key]))
            with self.subTest(harness=harness), tempfile.TemporaryDirectory() as home:
                self.assertEqual(len(commands), 1)
                result = subprocess.run(
                    ["sh", "-c", commands.pop()],
                    env={"PATH": os.environ["PATH"], "HOME": home},
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")


def decide(answer):
    """A conflict resolver that always answers `answer` and records the calls."""
    calls = []

    def resolve(path, existing, tdvg):
        calls.append((path, existing, tdvg))
        return answer

    resolve.calls = calls
    return resolve


class MergeJsonTests(unittest.TestCase):
    def test_absent_keys_are_set_leaf_by_leaf_without_schema(self):
        existing = {}
        records = link.merge_json(existing, SETTINGS, decide("keep"))
        self.assertEqual(
            existing,
            {"permissions": {"ask": ["Bash(rm *)"], "deny": ["Read(**/.env)", "Agent(claude)"]}},
        )
        self.assertEqual(
            records[0], {"path": ["permissions", "ask"], "op": "append", "value": "Bash(rm *)"}
        )
        self.assertEqual(len(records), 3)

    def test_absent_scalar_is_recorded_as_set_without_previous(self):
        existing = {}
        (record,) = link.merge_json(existing, {"a": {"b": 1}}, decide("keep"))
        self.assertEqual(
            record, {"path": ["a", "b"], "op": "set", "value": 1, "had_previous": False}
        )

    def test_arrays_are_unioned_in_order(self):
        existing = {"permissions": {"ask": ["mine", "Bash(rm *)"]}}
        records = link.merge_json(existing, SETTINGS, decide("keep"))
        self.assertEqual(existing["permissions"]["ask"], ["mine", "Bash(rm *)"])
        self.assertEqual(existing["permissions"]["deny"], ["Read(**/.env)", "Agent(claude)"])
        self.assertNotIn(["permissions", "ask"], [r["path"] for r in records])

    def test_equal_content_is_a_noop(self):
        existing = {"permissions": dict(SETTINGS["permissions"])}
        resolve = decide("overwrite")
        self.assertEqual(link.merge_json(existing, SETTINGS, resolve), [])
        self.assertEqual(resolve.calls, [])

    def test_foreign_keys_are_untouched(self):
        existing = {"hooks": {"Stop": [1]}, "permissions": {"allow": ["x"]}}
        link.merge_json(existing, SETTINGS, decide("keep"))
        self.assertEqual(existing["hooks"], {"Stop": [1]})
        self.assertEqual(existing["permissions"]["allow"], ["x"])

    def test_scalar_conflict_keep_leaves_value_and_records_nothing(self):
        existing = {"a": 1}
        resolve = decide("keep")
        self.assertEqual(link.merge_json(existing, {"a": 2}, resolve), [])
        self.assertEqual(existing, {"a": 1})
        self.assertEqual(resolve.calls, [(["a"], 1, 2)])

    def test_scalar_conflict_overwrite_records_previous(self):
        existing = {"a": 1}
        (record,) = link.merge_json(existing, {"a": 2}, decide("overwrite"))
        self.assertEqual(existing, {"a": 2})
        self.assertEqual(
            record,
            {"path": ["a"], "op": "set", "value": 2, "had_previous": True, "previous": 1},
        )

    def test_type_mismatch_is_a_conflict(self):
        for existing_value, tdvg_value in (("s", ["x"]), (["x"], "s"), ({"k": 1}, 5)):
            existing = {"a": existing_value}
            resolve = decide("keep")
            link.merge_json(existing, {"a": tdvg_value}, resolve)
            self.assertEqual(len(resolve.calls), 1, (existing_value, tdvg_value))

    def test_skip_aborts_the_whole_merge(self):
        with self.assertRaises(link.MergeSkipped):
            link.merge_json({"a": 1}, {"a": 2}, decide("skip"))


class MergeItemTests(LinkTestCase):
    def make_item(self, name="tdvg-settings.json", data=SETTINGS):
        src = self.write_json(self.repo / "claude" / "configs" / name, data)
        return next(i for i in link.discover_claude_items() if i.source == src.resolve())

    def fresh_state(self):
        return {"version": 3, "linked": [], "linked_items": [], "merged": {}}

    def backups(self, target: Path):
        return sorted(target.parent.glob(f"{target.name}.bak-*"))

    def test_missing_target_is_created_with_parents_and_state(self):
        item = self.make_item()
        state = self.fresh_state()
        self.assertEqual(link.merge_item(item, state), "created")
        self.assertEqual(self.read_json(item.target)["permissions"]["ask"], ["Bash(rm *)"])
        self.assertTrue(item.target.read_text().endswith("\n"))
        self.assertEqual(len(state["merged"][item.key]), 3)
        self.assertEqual(self.backups(item.target), [])

    def test_new_claude_json_gets_mode_0600(self):
        item = self.make_item("tdvg-mcp.json", MCP)
        link.merge_item(item, self.fresh_state())
        self.assertEqual(os.stat(item.target).st_mode & 0o777, 0o600)

    def test_every_new_merge_target_gets_mode_0600(self):
        self.write_json(self.repo / "antigravity/configs/tdvg-mcp.json", MCP)
        items = [self.make_item(), *link.discover_antigravity_items()]
        for item in items:
            self.assertEqual(link.merge_item(item, self.fresh_state()), "created")
            self.assertEqual(os.stat(item.target).st_mode & 0o777, 0o600, item.key)

    def test_existing_target_keeps_its_wider_mode(self):
        item = self.make_item()
        self.write_json(item.target, {"x": 1})
        os.chmod(item.target, 0o644)
        link.merge_item(item, self.fresh_state())
        self.assertEqual(os.stat(item.target).st_mode & 0o777, 0o644)

    def test_backup_ends_with_the_source_mode(self):
        item = self.make_item()
        for mode in (0o600, 0o644):
            self.write_json(item.target, {"x": mode})
            os.chmod(item.target, mode)
            link.merge_item(item, self.fresh_state())
            (backup,) = self.backups(item.target)
            self.assertEqual(self.read_json(backup), {"x": mode})
            self.assertEqual(os.stat(backup).st_mode & 0o777, mode)
            backup.unlink()

    def test_backup_is_owner_only_before_the_mode_is_copied(self):
        old_umask = os.umask(0o022)
        self.addCleanup(os.umask, old_umask)
        item = self.make_item()
        self.write_json(item.target, {"secret": "token"})
        os.chmod(item.target, 0o600)
        with mock.patch.object(link.shutil, "copystat"):  # freeze the moment before
            link.merge_item(item, self.fresh_state())
        (backup,) = self.backups(item.target)
        self.assertEqual(self.read_json(backup), {"secret": "token"})
        self.assertEqual(os.stat(backup).st_mode & 0o077, 0)

    def test_existing_file_keeps_foreign_keys_mode_and_gets_backup(self):
        item = self.make_item()
        original = {"hooks": {"Stop": ["keep me"]}, "permissions": {"ask": ["mine"]}}
        self.write_json(item.target, original)
        os.chmod(item.target, 0o600)
        self.assertEqual(link.merge_item(item, self.fresh_state()), "created")
        merged = self.read_json(item.target)
        self.assertEqual(merged["hooks"], {"Stop": ["keep me"]})
        self.assertEqual(merged["permissions"]["ask"], ["mine", "Bash(rm *)"])
        self.assertEqual(os.stat(item.target).st_mode & 0o777, 0o600)
        (backup,) = self.backups(item.target)
        self.assertEqual(self.read_json(backup), original)
        self.assertEqual(
            [p.name for p in item.target.parent.iterdir() if p.name.endswith(".tmp")], []
        )

    def test_symlinked_target_is_written_through_and_stays_a_symlink(self):
        item = self.make_item()
        real = self.write_json(self.tmp / "dotfiles" / "settings.json", {"x": 1})
        item.target.parent.mkdir(parents=True)
        item.target.symlink_to(real)
        link.merge_item(item, self.fresh_state())
        self.assertTrue(item.target.is_symlink())
        self.assertEqual(self.read_json(real)["x"], 1)
        self.assertIn("permissions", self.read_json(real))

    def test_invalid_json_target_is_refused_and_untouched(self):
        item = self.make_item()
        item.target.parent.mkdir(parents=True)
        item.target.write_text("{ not json")
        state = self.fresh_state()
        self.assertEqual(link.merge_item(item, state), "error")
        self.assertEqual(item.target.read_text(), "{ not json")
        self.assertEqual(self.backups(item.target), [])
        self.assertEqual(state["merged"], {})

    def test_empty_or_blank_target_counts_as_empty_object(self):
        for content in ("", " \n\t"):
            item = self.make_item()
            item.target.parent.mkdir(parents=True, exist_ok=True)
            item.target.write_text(content)
            self.assertEqual(
                link.merge_item(item, self.fresh_state()), "created", repr(content)
            )
            self.assertEqual(
                self.read_json(item.target)["permissions"]["ask"], ["Bash(rm *)"]
            )
            item.target.unlink()

    def test_non_object_target_is_refused(self):
        item = self.make_item()
        self.write_json(item.target, [1, 2])
        self.assertEqual(link.merge_item(item, self.fresh_state()), "error")
        self.assertEqual(self.read_json(item.target), [1, 2])

    def test_second_run_is_a_noop_without_new_backup_or_records(self):
        item = self.make_item()
        state = self.fresh_state()
        link.merge_item(item, state)
        before = item.target.read_text()
        self.assertEqual(link.merge_item(item, state), "ok")
        self.assertEqual(item.target.read_text(), before)
        self.assertEqual(self.backups(item.target), [])
        self.assertEqual(len(state["merged"][item.key]), 3)

    def test_conflict_keep_writes_the_rest_and_keeps_existing(self):
        item = self.make_item("tdvg-mcp.json", MCP)
        self.write_json(item.target, {"mcpServers": {"context7": {"type": "sse"}}})
        with mock.patch.object(link, "prompt_merge_conflict", return_value="keep"):
            link.merge_item(item, self.fresh_state())
        server = self.read_json(item.target)["mcpServers"]["context7"]
        self.assertEqual(server, {"type": "sse", "url": "https://mcp.example/mcp"})

    def test_conflict_overwrite_replaces_value(self):
        item = self.make_item("tdvg-mcp.json", MCP)
        self.write_json(item.target, {"mcpServers": {"context7": {"type": "sse"}}})
        with mock.patch.object(link, "prompt_merge_conflict", return_value="overwrite"):
            link.merge_item(item, self.fresh_state())
        self.assertEqual(self.read_json(item.target)["mcpServers"]["context7"]["type"], "http")

    def test_conflict_skip_leaves_file_untouched(self):
        item = self.make_item("tdvg-mcp.json", MCP)
        self.write_json(item.target, {"mcpServers": {"context7": {"type": "sse"}}})
        before = item.target.read_text()
        state = self.fresh_state()
        with mock.patch.object(link, "prompt_merge_conflict", return_value="skip"):
            self.assertEqual(link.merge_item(item, state), "skip")
        self.assertEqual(item.target.read_text(), before)
        self.assertEqual(self.backups(item.target), [])
        self.assertEqual(state["merged"], {})

    def test_cancelled_conflict_prompt_counts_as_skip(self):
        item = self.make_item("tdvg-mcp.json", MCP)
        self.write_json(item.target, {"mcpServers": {"context7": {"type": "sse"}}})
        with mock.patch.object(link, "prompt_merge_conflict", return_value=None):
            self.assertEqual(link.merge_item(item, self.fresh_state()), "skip")


class RevertMergeTests(unittest.TestCase):
    def merged(self, original, tdvg, answer="overwrite"):
        data = json.loads(json.dumps(original))
        return data, link.merge_json(data, tdvg, decide(answer))

    def test_revert_restores_the_original_exactly(self):
        original = {"hooks": {"Stop": [1]}, "permissions": {"ask": ["mine"]}}
        data, records = self.merged(original, SETTINGS)
        self.assertNotEqual(data, original)
        self.assertEqual(link.revert_merge(data, records), [])
        self.assertEqual(data, original)

    def test_revert_prunes_containers_that_became_empty(self):
        data, records = self.merged({}, {**SETTINGS, **MCP})
        link.revert_merge(data, records)
        self.assertEqual(data, {})

    def test_revert_keeps_non_empty_containers(self):
        data, records = self.merged({"mcpServers": {"mine": {"type": "stdio"}}}, MCP)
        link.revert_merge(data, records)
        self.assertEqual(data, {"mcpServers": {"mine": {"type": "stdio"}}})

    def test_revert_restores_overwritten_previous_value(self):
        data, records = self.merged({"a": {"b": 1}}, {"a": {"b": 2}})
        self.assertEqual(data["a"]["b"], 2)
        link.revert_merge(data, records)
        self.assertEqual(data, {"a": {"b": 1}})

    def test_revert_leaves_value_the_user_changed_and_warns(self):
        data, records = self.merged({}, {"a": 1})
        data["a"] = 99
        warnings = link.revert_merge(data, records)
        self.assertEqual(data, {"a": 99})
        self.assertEqual(len(warnings), 1)
        self.assertIn("a", warnings[0])

    def test_revert_ignores_entries_already_removed(self):
        data, records = self.merged({}, SETTINGS)
        data["permissions"]["ask"].remove("Bash(rm *)")
        self.assertEqual(link.revert_merge(data, records), [])
        self.assertNotIn("permissions", data)

    def test_revert_keeps_user_entries_added_to_a_list_we_created(self):
        data, records = self.merged({}, SETTINGS)
        data["permissions"]["deny"].append("mine")
        link.revert_merge(data, records)
        self.assertEqual(data, {"permissions": {"deny": ["mine"]}})


class UnlinkMergeTests(LinkTestCase):
    def setUp(self):
        super().setUp()
        self.mcp_src = self.write_json(self.repo / "claude/configs/tdvg-mcp.json", MCP)
        self.write_json(self.repo / "claude/configs/tdvg-settings.json", SETTINGS)
        self.items = {i.key: i for i in link.discover_claude_items()}
        self.item = self.items["claude/configs/tdvg-mcp.json"]

    def link_merge(self, original=None):
        if original is not None:
            self.write_json(self.item.target, original)
        state = link.load_state()
        self.assertEqual(link.merge_item(self.item, state), "created")
        link.save_state(state)

    def unlink(self, *keys):
        return link.cmd_unlink(None, None, None, list(keys) or None)

    def test_unlink_reverts_exactly_and_forgets_state(self):
        original = {"numStartups": 3, "mcpServers": {"mine": {"type": "stdio"}}}
        self.link_merge(original)
        self.assertEqual(self.unlink(), 0)
        self.assertEqual(self.read_json(self.item.target), original)
        self.assertEqual(link.load_state()["merged"], {})

    def test_unlink_removes_file_content_we_created_but_keeps_the_file(self):
        self.link_merge()
        self.unlink()
        self.assertEqual(self.read_json(self.item.target), {})

    def test_unlink_restores_previous_value_after_overwrite(self):
        original = {"mcpServers": {"context7": {"type": "sse"}}}
        self.write_json(self.item.target, original)
        state = link.load_state()
        with mock.patch.object(link, "prompt_merge_conflict", return_value="overwrite"):
            link.merge_item(self.item, state)
        link.save_state(state)
        self.assertEqual(self.read_json(self.item.target)["mcpServers"]["context7"]["type"], "http")
        self.unlink()
        self.assertEqual(self.read_json(self.item.target), original)

    def test_unlink_leaves_values_changed_since_and_warns(self):
        self.link_merge()
        data = self.read_json(self.item.target)
        data["mcpServers"]["context7"]["url"] = "https://mine.example"
        self.write_json(self.item.target, data)
        self.unlink()
        after = self.read_json(self.item.target)
        self.assertEqual(after, {"mcpServers": {"context7": {"url": "https://mine.example"}}})
        self.assertIn("mcpServers.context7.url", self.output())

    def test_unlink_writes_a_backup_before_changing(self):
        self.link_merge({"numStartups": 1})
        self.unlink()
        self.assertEqual(len(list(self.item.target.parent.glob(".claude.json.bak-*"))), 2)

    def test_unlink_invalid_json_keeps_state_and_file(self):
        self.link_merge()
        self.item.target.write_text("{ broken")
        self.assertEqual(self.unlink(), 1)
        self.assertEqual(self.item.target.read_text(), "{ broken")
        self.assertIn(self.item.key, link.load_state()["merged"])

    def test_unlink_missing_target_drops_state(self):
        self.link_merge()
        self.item.target.unlink()
        self.unlink()
        self.assertEqual(link.load_state()["merged"], {})
        self.assertFalse(self.item.target.exists())

    def test_claude_arg_selects_only_that_merge_item(self):
        settings = self.items["claude/configs/tdvg-settings.json"]
        state = link.load_state()
        link.merge_item(self.item, state)
        link.merge_item(settings, state)
        link.save_state(state)
        self.unlink("claude/configs/tdvg-mcp.json")
        self.assertEqual(list(link.load_state()["merged"]), [settings.key])

    def test_unknown_claude_key_is_an_error(self):
        self.link_merge()
        self.assertEqual(self.unlink("claude/nope.md"), 1)

    def test_unlink_removes_tracked_claude_symlinks(self):
        src = self.write("claude/agents/implementer.md")
        target = self.home / ".claude" / "agents" / "implementer.md"
        target.parent.mkdir(parents=True)
        target.symlink_to(src)
        state = link.load_state()
        link.state_record_item(state, "claude/agents/implementer.md")
        link.save_state(state)
        self.unlink("claude/agents/implementer.md")
        self.assertFalse(target.is_symlink())

    def test_opencode_arg_does_not_drop_tracked_claude_items(self):
        state = link.load_state()
        link.state_record_item(state, "claude/CLAUDE.md")
        link.state_record_item(state, "opencode/agents/a.md")
        link.save_state(state)
        self.write("opencode/agents/a.md")
        link.cmd_unlink(None, None, ["opencode/agents/a.md"])
        self.assertEqual(link.load_state()["linked_items"], ["claude/CLAUDE.md"])


class ClassifyMergeTests(LinkTestCase):
    def setUp(self):
        super().setUp()
        self.write_json(self.repo / "claude/configs/tdvg-settings.json", SETTINGS)
        (self.item,) = link.discover_claude_items()

    def test_missing_target_is_none(self):
        self.assertEqual(link.classify_merge(self.item), "merge_none")

    def test_fully_merged_is_ok(self):
        link.merge_item(self.item, link.load_state())
        self.assertEqual(link.classify_merge(self.item), "merge_ok")

    def test_foreign_content_only_is_none(self):
        self.write_json(self.item.target, {"hooks": {}})
        self.assertEqual(link.classify_merge(self.item), "merge_none")

    def test_some_entries_present_is_partial(self):
        self.write_json(self.item.target, {"permissions": {"ask": ["Bash(rm *)"]}})
        self.assertEqual(link.classify_merge(self.item), "merge_partial")

    def test_conflicting_value_next_to_present_entries_is_partial(self):
        self.write_json(self.item.target, {"permissions": {"ask": "oops", "deny": ["Agent(claude)"]}})
        self.assertEqual(link.classify_merge(self.item), "merge_partial")

    def test_empty_target_is_none_not_invalid(self):
        self.item.target.parent.mkdir(parents=True)
        self.item.target.write_text("")
        self.assertEqual(link.classify_merge(self.item), "merge_none")

    def test_invalid_json_is_flagged(self):
        self.item.target.parent.mkdir(parents=True)
        self.item.target.write_text("{ broken")
        self.assertEqual(link.classify_merge(self.item), "merge_invalid")


class CliTests(LinkTestCase):
    def setUp(self):
        super().setUp()
        self.agent_src = self.write("claude/agents/implementer.md")
        self.write_json(self.repo / "claude/configs/tdvg-settings.json", SETTINGS)
        self.write_json(self.repo / "claude/configs/tdvg-mcp.json", MCP)
        self.agent_key = "claude/agents/implementer.md"
        self.settings_key = "claude/configs/tdvg-settings.json"
        self.mcp_key = "claude/configs/tdvg-mcp.json"

    def link_claude(self, claude_arg=None, skip_claude=False):
        return link.cmd_link(None, None, None, True, True, claude_arg, skip_claude)

    def test_link_with_claude_arg_links_symlinks_and_merges(self):
        rc = self.link_claude([self.agent_key, self.settings_key])
        self.assertEqual(rc, 0)
        target = self.home / ".claude" / "agents" / "implementer.md"
        self.assertEqual(target.resolve(), self.agent_src.resolve())
        self.assertIn("permissions", self.read_json(self.home / ".claude" / "settings.json"))
        state = link.load_state()
        self.assertEqual(state["linked_items"], [self.agent_key])
        self.assertEqual(list(state["merged"]), [self.settings_key])
        self.assertFalse((self.home / ".claude.json").exists())

    def test_unknown_claude_key_fails_without_changes(self):
        self.assertEqual(self.link_claude([self.agent_key, "claude/nope.md"]), 1)
        self.assertFalse((self.home / ".claude").exists())

    def test_skip_claude_touches_nothing(self):
        self.assertEqual(self.link_claude(skip_claude=True), 0)
        self.assertFalse((self.home / ".claude").exists())

    def test_interactive_selection_prompts_claude_items(self):
        with mock.patch.object(link, "prompt_items") as prompt:
            prompt.return_value = [
                i for i in link.discover_claude_items() if i.key == self.agent_key
            ]
            self.link_claude()
        shown = {i.key for i in prompt.call_args.args[0]}
        self.assertEqual(shown, {self.agent_key, self.settings_key, self.mcp_key})
        self.assertTrue((self.home / ".claude" / "agents" / "implementer.md").is_symlink())
        self.assertFalse((self.home / ".claude" / "settings.json").exists())

    def test_claude_json_needs_confirmation_when_selected_interactively(self):
        chosen = [i for i in link.discover_claude_items() if i.key == self.mcp_key]
        with mock.patch.object(link, "prompt_items", return_value=chosen), \
                mock.patch.object(link, "confirm_claude_json", return_value=False) as confirm:
            self.link_claude()
        confirm.assert_called_once()
        self.assertFalse((self.home / ".claude.json").exists())
        self.assertIn("Close all Claude Code", self.output())

    def test_claude_json_is_merged_after_confirmation(self):
        chosen = [i for i in link.discover_claude_items() if i.key == self.mcp_key]
        with mock.patch.object(link, "prompt_items", return_value=chosen), \
                mock.patch.object(link, "confirm_claude_json", return_value=True):
            self.link_claude()
        self.assertIn("context7", self.read_json(self.home / ".claude.json")["mcpServers"])

    def test_claude_json_with_explicit_arg_warns_but_does_not_prompt(self):
        with mock.patch.object(link, "confirm_claude_json") as confirm:
            self.link_claude([self.mcp_key])
        confirm.assert_not_called()
        self.assertIn("Close all Claude Code", self.output())
        self.assertTrue((self.home / ".claude.json").exists())

    def test_status_renders_claude_table_with_kinds_and_marks(self):
        self.link_claude([self.settings_key])
        self.write_json(self.home / ".claude.json", {"mcpServers": {"context7": {"type": "http"}}})
        self.clear_output()
        self.assertEqual(link.cmd_status(), 0)
        self.assertIn("Claude sync status", self.output())
        self.assertEqual(
            self.table_row(self.agent_key),
            [self.agent_key, "~/.claude/agents/implementer.md", "symlink", "·"],
        )
        self.assertEqual(
            self.table_row(self.settings_key),
            [self.settings_key, "~/.claude/settings.json", "merge", "✓ *"],
        )
        self.assertEqual(  # url missing
            self.table_row(self.mcp_key), [self.mcp_key, "~/.claude.json", "merge", "~"]
        )

    def test_list_shows_claude_items(self):
        self.assertEqual(link.cmd_list(), 0)
        out = self.output()
        self.assertIn("Claude items in repo (3)", out)
        self.assertIn(self.agent_key, out)

    def test_parser_accepts_claude_flags(self):
        parser = link.build_parser()
        args = parser.parse_args(["link", "--claude=a,b", "--skip-claude"])
        self.assertEqual((args.claude, args.skip_claude), ("a,b", True))
        self.assertEqual(parser.parse_args(["unlink", "--claude=a"]).claude, "a")


class NothingFoundTests(LinkTestCase):
    def test_empty_repo_message_mentions_antigravity(self):
        self.assertEqual(link.cmd_link(None, None, None, False, False), 1)
        self.assertEqual(link.cmd_status(), 1)
        expected = f"no Antigravity items in {self.repo / 'antigravity'}"
        self.assertEqual(self.flat_output().count(expected), 2)

    def test_antigravity_only_repo_is_not_empty(self):
        self.write("antigravity/AGENTS.md")
        self.assertEqual(link.cmd_status(), 0)
        rc = link.cmd_link(None, None, None, False, False, skip_antigravity=True)
        self.assertEqual(rc, 0)
        self.assertNotIn("Nothing found", self.output())


class OpenCodeLinkTests(LinkTestCase):
    """Characterizes OpenCode item selection in cmd_link."""

    def setUp(self):
        super().setUp()
        self.write("opencode/agents/a.md")
        self.write("opencode/plugins/p/x.ts")
        self.write("opencode/plugins/p/y.ts")

    def link_opencode(self, opencode_arg=None, skip_opencode=False):
        return link.cmd_link(None, None, opencode_arg, True, skip_opencode, None, True)

    def test_plugin_directory_key_links_all_its_files(self):
        self.assertEqual(self.link_opencode(["opencode/plugins/p/"]), 0)
        plugins = self.home / ".config" / "opencode" / "plugins" / "p"
        self.assertTrue((plugins / "x.ts").is_symlink())
        self.assertTrue((plugins / "y.ts").is_symlink())
        self.assertEqual(
            sorted(link.load_state()["linked_items"]),
            ["opencode/plugins/p/x.ts", "opencode/plugins/p/y.ts"],
        )

    def test_unknown_opencode_key_fails_without_changes(self):
        self.assertEqual(
            self.link_opencode(["opencode/agents/a.md", "opencode/nope.md"]), 1
        )
        self.assertIn("Unknown OpenCode items", self.output())
        self.assertFalse((self.home / ".config").exists())

    def test_skip_opencode_prints_and_touches_nothing(self):
        self.assertEqual(self.link_opencode(skip_opencode=True), 0)
        self.assertIn("skipping OpenCode items (--skip-opencode)", self.output())
        self.assertFalse((self.home / ".config").exists())

    def test_interactive_prompt_title(self):
        with mock.patch.object(link.questionary, "checkbox") as checkbox:
            checkbox.return_value.ask.return_value = []
            self.assertEqual(self.link_opencode(), 0)
        self.assertEqual(checkbox.call_args.args[0], "Select OpenCode items to link:")


class AntigravityCliTests(LinkTestCase):
    def setUp(self):
        super().setUp()
        self.agent_src = self.write("antigravity/agents/implementer.md")
        self.write_json(self.repo / "antigravity/configs/tdvg-settings.json", SETTINGS)
        self.write_json(self.repo / "antigravity/configs/tdvg-mcp.json", MCP)
        self.agent_key = "antigravity/agents/implementer.md"
        self.settings_key = "antigravity/configs/tdvg-settings.json"
        self.mcp_key = "antigravity/configs/tdvg-mcp.json"
        self.agent_target = (
            self.home / ".gemini" / "config" / "agents" / "implementer.md"
        )
        self.settings_target = (
            self.home / ".gemini" / "antigravity-cli" / "settings.json"
        )
        self.mcp_target = self.home / ".gemini" / "config" / "mcp_config.json"

    def link_antigravity(self, antigravity_arg=None, skip_antigravity=False):
        return link.cmd_link(
            None,
            None,
            None,
            True,
            True,
            skip_claude=True,
            antigravity_arg=antigravity_arg,
            skip_antigravity=skip_antigravity,
        )

    def test_link_with_antigravity_arg_links_symlinks_and_merges(self):
        self.mcp_target.parent.mkdir(parents=True)
        self.mcp_target.write_text("")  # agy ships a 0-byte mcp_config.json
        rc = self.link_antigravity([self.agent_key, self.settings_key, self.mcp_key])
        self.assertEqual(rc, 0)
        self.assertEqual(self.agent_target.resolve(), self.agent_src.resolve())
        self.assertIn("permissions", self.read_json(self.settings_target))
        self.assertIn("context7", self.read_json(self.mcp_target)["mcpServers"])
        state = link.load_state()
        self.assertEqual(state["linked_items"], [self.agent_key])
        self.assertEqual(set(state["merged"]), {self.settings_key, self.mcp_key})
        out = self.flat_output()
        self.assertEqual(out.count("Close all agy sessions"), 1)
        self.assertIn(f"! {self.settings_key} merges into {self.settings_target}", out)
        self.assertFalse((self.home / ".claude").exists())

    def test_claude_settings_merge_shows_no_agy_warning(self):
        self.write_json(self.repo / "claude/configs/tdvg-settings.json", SETTINGS)
        rc = link.cmd_link(
            None,
            None,
            None,
            True,
            True,
            claude_arg=["claude/configs/tdvg-settings.json"],
            skip_antigravity=True,
        )
        self.assertEqual(rc, 0)
        self.assertIn(
            "permissions", self.read_json(self.home / ".claude" / "settings.json")
        )
        self.assertNotIn("agy", self.output())

    def test_unknown_antigravity_key_fails_without_changes(self):
        rc = self.link_antigravity([self.agent_key, "antigravity/nope.md"])
        self.assertEqual(rc, 1)
        self.assertIn("Unknown Antigravity items", self.output())
        self.assertFalse((self.home / ".gemini").exists())

    def test_skip_antigravity_touches_nothing(self):
        self.assertEqual(self.link_antigravity(skip_antigravity=True), 0)
        self.assertIn("skipping Antigravity items (--skip-antigravity)", self.output())
        self.assertFalse((self.home / ".gemini").exists())

    def test_interactive_selection_merges_settings_with_warning_but_no_confirm(self):
        with (
            mock.patch.object(link, "prompt_items") as prompt,
            mock.patch.object(link, "confirm_claude_json") as confirm,
            mock.patch.object(link.questionary, "confirm") as any_confirm,
        ):
            prompt.return_value = [
                i
                for i in link.discover_antigravity_items()
                if i.key == self.settings_key
            ]
            self.assertEqual(self.link_antigravity(), 0)
        shown, title = prompt.call_args.args
        self.assertEqual(
            {i.key for i in shown}, {self.agent_key, self.settings_key, self.mcp_key}
        )
        self.assertEqual(title, "Select Antigravity items to link:")
        confirm.assert_not_called()
        any_confirm.assert_not_called()
        self.assertIn("permissions", self.read_json(self.settings_target))
        self.assertIn("Close all agy sessions", self.output())
        self.assertFalse(self.agent_target.exists())

    def test_status_renders_antigravity_table_with_kinds_and_marks(self):
        self.link_antigravity([self.settings_key])
        self.mcp_target.parent.mkdir(parents=True)
        self.mcp_target.write_text("")
        self.clear_output()
        self.assertEqual(link.cmd_status(), 0)
        self.assertIn("Antigravity sync status", self.output())
        self.assertEqual(
            self.table_row(self.agent_key),
            [self.agent_key, "~/.gemini/config/agents/implementer.md", "symlink", "·"],
        )
        self.assertEqual(
            self.table_row(self.settings_key),
            [
                self.settings_key,
                "~/.gemini/antigravity-cli/settings.json",
                "merge",
                "✓ *",
            ],
        )
        self.assertEqual(  # empty file: nothing merged
            self.table_row(self.mcp_key),
            [self.mcp_key, "~/.gemini/config/mcp_config.json", "merge", "·"],
        )

    def test_status_prints_the_legend_once_after_all_tables(self):
        self.write("opencode/agents/a.md")
        self.write("claude/CLAUDE.md")
        self.assertEqual(link.cmd_status(), 0)
        out = self.output()
        plain = Console(file=io.StringIO(), width=200)
        plain.print(link.STATUS_LEGEND)
        legend = plain.file.getvalue()
        self.assertEqual(out.count(legend), 1)
        self.assertGreater(out.index(legend), out.index("Antigravity sync status"))
        self.assertLess(
            out.index("OpenCode sync status"), out.index("Claude sync status")
        )
        self.assertLess(
            out.index("Claude sync status"), out.index("Antigravity sync status")
        )

    def test_list_shows_antigravity_items(self):
        self.assertEqual(link.cmd_list(), 0)
        out = self.output()
        self.assertIn("Antigravity items in repo (3)", out)
        self.assertIn(
            f"- {self.settings_key} → ~/.gemini/antigravity-cli/settings.json  JSON merge",
            out,
        )
        self.assertIn(
            f"- {self.agent_key} → ~/.gemini/config/agents/implementer.md\n", out
        )

    def test_parser_accepts_antigravity_flags(self):
        parser = link.build_parser()
        args = parser.parse_args(["link", "--antigravity=a,b", "--skip-antigravity"])
        self.assertEqual((args.antigravity, args.skip_antigravity), ("a,b", True))
        self.assertEqual(
            parser.parse_args(["unlink", "--antigravity=a"]).antigravity, "a"
        )

    def test_main_passes_antigravity_flags_to_link_and_unlink(self):
        skip_others = ["--skip-skills", "--skip-opencode", "--skip-claude"]
        self.assertEqual(link.main(["link", *skip_others, "--skip-antigravity"]), 0)
        self.assertIn("skipping Antigravity items", self.output())
        self.assertEqual(
            link.main(["link", *skip_others, f"--antigravity={self.agent_key}"]), 0
        )
        self.assertTrue(self.agent_target.is_symlink())
        self.assertEqual(link.main(["unlink", f"--antigravity={self.agent_key}"]), 0)
        self.assertFalse(self.agent_target.exists())


class AntigravityUnlinkTests(LinkTestCase):
    def setUp(self):
        super().setUp()
        for tree in ("claude", "antigravity"):
            self.write(f"{tree}/agents/implementer.md")
            self.write_json(self.repo / f"{tree}/configs/tdvg-settings.json", SETTINGS)
        self.claude_keys = {
            "claude/agents/implementer.md",
            "claude/configs/tdvg-settings.json",
        }
        self.agy_agent_key = "antigravity/agents/implementer.md"
        self.agy_settings_key = "antigravity/configs/tdvg-settings.json"
        self.agy_agent = self.home / ".gemini" / "config" / "agents" / "implementer.md"
        self.agy_settings = self.home / ".gemini" / "antigravity-cli" / "settings.json"
        self.write_json(self.agy_settings, {"theme": "dark"})
        rc = link.cmd_link(
            None,
            None,
            None,
            True,
            True,
            claude_arg=sorted(self.claude_keys),
            antigravity_arg=[self.agy_agent_key, self.agy_settings_key],
        )
        self.assertEqual(rc, 0)

    def unlink(self, opencode=None, claude=None, antigravity=None):
        return link.cmd_unlink(None, None, opencode, claude, antigravity)

    def tracked(self):
        state = link.load_state()
        return set(state["linked_items"]) | set(state["merged"])

    def assert_antigravity_untouched(self):
        self.assertTrue(self.agy_agent.is_symlink())
        self.assertIn("permissions", self.read_json(self.agy_settings))
        self.assertLessEqual(
            {self.agy_agent_key, self.agy_settings_key}, self.tracked()
        )

    def assert_claude_untouched(self):
        self.assertTrue(
            (self.home / ".claude" / "agents" / "implementer.md").is_symlink()
        )
        self.assertIn(
            "permissions", self.read_json(self.home / ".claude" / "settings.json")
        )
        self.assertLessEqual(self.claude_keys, self.tracked())

    def test_antigravity_arg_unlinks_and_reverts_only_antigravity_items(self):
        self.assertEqual(
            self.unlink(antigravity=[self.agy_agent_key, self.agy_settings_key]), 0
        )
        self.assertFalse(self.agy_agent.is_symlink())
        self.assertEqual(self.read_json(self.agy_settings), {"theme": "dark"})
        self.assertEqual(self.tracked(), self.claude_keys)
        self.assert_claude_untouched()

    def test_antigravity_arg_selects_only_the_named_item(self):
        self.unlink(antigravity=[self.agy_settings_key])
        self.assertEqual(self.read_json(self.agy_settings), {"theme": "dark"})
        self.assertTrue(self.agy_agent.is_symlink())
        self.assertIn(self.agy_agent_key, self.tracked())

    def test_bare_unlink_handles_antigravity_items(self):
        self.assertEqual(self.unlink(), 0)
        self.assertFalse(self.agy_agent.is_symlink())
        self.assertEqual(self.read_json(self.agy_settings), {"theme": "dark"})
        self.assertEqual(self.tracked(), set())

    def test_antigravity_arg_accepts_stale_tracked_keys(self):
        (self.repo / self.agy_agent_key).unlink()
        self.assertEqual(self.unlink(antigravity=[self.agy_agent_key]), 0)
        self.assertFalse(self.agy_agent.is_symlink())
        self.assertNotIn(self.agy_agent_key, self.tracked())

    def test_unknown_antigravity_key_is_an_error(self):
        self.assertEqual(self.unlink(antigravity=["antigravity/nope.md"]), 1)
        self.assertIn("Unknown Antigravity items", self.output())
        self.assert_antigravity_untouched()


class LinkOutcomeTests(LinkTestCase):
    """link reports failed symlinks/merges and then exits 1; skips are not
    failures."""

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_a_failed_symlink_or_merge_fails_the_run(self):
        self.write("opencode/agents/a.md")
        self.write("opencode/command/c.md")
        self.write_json(self.repo / "claude/configs/tdvg-settings.json", SETTINGS)
        agents = self.home / ".config" / "opencode" / "agents"
        agents.mkdir(parents=True)
        os.chmod(agents, 0o555)
        self.addCleanup(os.chmod, agents, 0o755)
        settings = self.home / ".claude" / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text("{ broken")
        rc = link.cmd_link(
            None,
            None,
            ["opencode/agents/a.md", "opencode/command/c.md"],
            True,
            False,
            claude_arg=["claude/configs/tdvg-settings.json"],
            skip_antigravity=True,
        )
        self.assertEqual(rc, 1)
        out = self.flat_output()
        self.assertIn("✗ opencode/agents/a.md: [Errno 13] Permission denied", out)
        self.assertIn("✗ claude/configs/tdvg-settings.json:", out)
        self.assertIn("created=1 already_ok=0 backed_up=0 skipped=0 failed=2", out)
        command = self.home / ".config" / "opencode" / "command" / "c.md"
        self.assertTrue(command.is_symlink())
        state = link.load_state()
        self.assertEqual(state["linked_items"], ["opencode/command/c.md"])
        self.assertEqual(state["merged"], {})

    def test_skips_are_not_failures(self):
        self.write("opencode/configs/tdvg-required.json", "{}")  # managed: needs root
        self.write("opencode/agents/a.md")
        mine = self.home / ".config" / "opencode" / "agents" / "a.md"
        mine.parent.mkdir(parents=True)
        mine.write_text("mine")
        self.write_json(self.repo / "claude/configs/tdvg-settings.json", SETTINGS)
        settings = self.write_json(
            self.home / ".claude" / "settings.json", {"permissions": {"ask": "mine"}}
        )
        with (
            mock.patch.object(link, "is_root", return_value=False),
            mock.patch.object(link, "prompt_conflict", return_value="skip"),
            mock.patch.object(link, "prompt_merge_conflict", return_value="skip"),
        ):
            rc = link.cmd_link(
                None,
                None,
                ["opencode/configs/tdvg-required.json", "opencode/agents/a.md"],
                True,
                False,
                claude_arg=["claude/configs/tdvg-settings.json"],
                skip_antigravity=True,
            )
        self.assertEqual(rc, 0)
        self.assertIn("skipped=3 failed=0", self.flat_output())
        self.assertEqual(mine.read_text(), "mine")
        self.assertEqual(self.read_json(settings), {"permissions": {"ask": "mine"}})


class UnlinkScopeTests(LinkTestCase):
    """With any filter, unlink only touches the categories whose own flag is
    given (skills: --skills/--harnesses); bare unlink touches everything."""

    def setUp(self):
        super().setUp()
        self.write("skills/s/SKILL.md")
        self.write("opencode/agents/a.md")
        for tree in ("claude", "antigravity"):
            self.write(f"{tree}/agents/x.md")
            self.write_json(self.repo / f"{tree}/configs/tdvg-settings.json", SETTINGS)
        gemini = self.home / ".gemini"
        self.places = {
            "skill@agents": self.home / ".agents" / "skills" / "s",
            "skill@claude": self.home / ".claude" / "skills" / "s",
            "opencode": self.home / ".config" / "opencode" / "agents" / "a.md",
            "claude": self.home / ".claude" / "agents" / "x.md",
            "claude-merge": self.home / ".claude" / "settings.json",
            "antigravity": gemini / "config" / "agents" / "x.md",
            "antigravity-merge": gemini / "antigravity-cli" / "settings.json",
        }
        self.state_keys = {
            "opencode": "opencode/agents/a.md",
            "claude": "claude/agents/x.md",
            "claude-merge": "claude/configs/tdvg-settings.json",
            "antigravity": "antigravity/agents/x.md",
            "antigravity-merge": "antigravity/configs/tdvg-settings.json",
        }

    def link_all(self):
        rc = link.cmd_link(
            ["s"],
            ["agents", "claude"],
            ["opencode/agents/a.md"],
            False,
            False,
            claude_arg=["claude/agents/x.md", "claude/configs/tdvg-settings.json"],
            antigravity_arg=[
                "antigravity/agents/x.md",
                "antigravity/configs/tdvg-settings.json",
            ],
        )
        self.assertEqual(rc, 0)
        self.assertEqual(self.in_place(), set(self.places))
        self.assertEqual(self.tracked(), set(self.places))

    def tracked(self):
        """The categories still tracked in the state file."""
        state = link.load_state()
        names = {f"skill@{harness}" for _, harness in state["linked"]}
        for name, key in self.state_keys.items():
            records = (
                state["merged"] if name.endswith("-merge") else state["linked_items"]
            )
            if key in records:
                names.add(name)
        return names

    def in_place(self):
        """The categories whose link or merge is still in place."""
        placed = set()
        for name, path in self.places.items():
            if name.endswith("-merge"):
                if path.is_file() and "permissions" in self.read_json(path):
                    placed.add(name)
            elif path.is_symlink():
                placed.add(name)
        return placed

    def test_each_filter_touches_only_its_own_categories(self):
        everything = set(self.places)
        skills = {"skill@agents", "skill@claude"}
        cases = [
            ({}, set()),
            ({"skills": ["s"]}, everything - skills),
            ({"harnesses": ["claude"]}, everything - {"skill@claude"}),
            ({"skills": ["s"], "harnesses": ["agents"]}, everything - {"skill@agents"}),
            ({"opencode": ["opencode/agents/a.md"]}, everything - {"opencode"}),
            (
                {"claude": ["claude/agents/x.md", "claude/configs/tdvg-settings.json"]},
                everything - {"claude", "claude-merge"},
            ),
            (
                {
                    "antigravity": [
                        "antigravity/agents/x.md",
                        "antigravity/configs/tdvg-settings.json",
                    ]
                },
                everything - {"antigravity", "antigravity-merge"},
            ),
            (
                {
                    "claude": ["claude/agents/x.md"],
                    "antigravity": ["antigravity/configs/tdvg-settings.json"],
                },
                everything - {"claude", "antigravity-merge"},
            ),
            (
                {"skills": ["s"], "opencode": ["opencode/agents/a.md"]},
                everything - skills - {"opencode"},
            ),
        ]
        for flags, expected in cases:
            with self.subTest(flags=flags):
                self.link_all()
                rc = link.cmd_unlink(
                    flags.get("skills"),
                    flags.get("harnesses"),
                    flags.get("opencode"),
                    flags.get("claude"),
                    flags.get("antigravity"),
                )
                self.assertEqual(rc, 0)
                self.assertEqual(self.in_place(), expected)
                self.assertEqual(self.tracked(), expected)

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_a_link_that_cannot_be_removed_stays_tracked_and_fails_the_run(self):
        self.link_all()
        stuck = {"skill@agents", "opencode"}
        for name in stuck:
            directory = self.places[name].parent
            os.chmod(directory, 0o555)
            self.addCleanup(os.chmod, directory, 0o755)
        self.assertEqual(link.cmd_unlink(None, None, None), 1)
        out = self.flat_output()
        self.assertIn("✗ s from agents: [Errno 13] Permission denied", out)
        self.assertIn("✗ opencode/agents/a.md: [Errno 13] Permission denied", out)
        self.assertIn("removed=5 failed=2", out)
        self.assertEqual(self.in_place(), stuck)
        self.assertEqual(self.tracked(), stuck)

    def test_unlink_rejects_unknown_skills_and_harnesses(self):
        self.link_all()
        cases = [
            ({"skills": ["zz", "aa"]}, "Unknown skills: aa, zz"),
            ({"harnesses": ["nope"]}, "Unknown harnesses: nope"),
            (
                {"skills": ["s"], "harnesses": ["agents", "nope"]},
                "Unknown harnesses: nope",
            ),
        ]
        for flags, message in cases:
            with self.subTest(flags=flags):
                self.clear_output()
                rc = link.cmd_unlink(flags.get("skills"), flags.get("harnesses"), None)
                self.assertEqual(rc, 1)
                self.assertIn(message, self.output())
                self.assertEqual(self.in_place(), set(self.places))
                self.assertEqual(self.tracked(), set(self.places))

    def test_unlink_accepts_a_tracked_skill_that_left_the_repo(self):
        self.link_all()
        shutil.rmtree(self.repo / "skills" / "s")
        self.assertEqual(link.cmd_unlink(["s"], None, None), 0)
        skill_links = {"skill@agents", "skill@claude"}
        self.assertEqual(self.in_place(), set(self.places) - skill_links)
        self.assertEqual(self.tracked(), set(self.places) - skill_links)

    def test_link_rejects_unknown_skills_and_harnesses(self):
        cases = [
            ((["zz", "s", "aa"], ["agents"]), "Unknown skills: aa, zz"),
            ((["s"], ["agents", "zz", "aa"]), "Unknown harnesses: aa, zz"),
        ]
        for (skills, harnesses), message in cases:
            with self.subTest(message=message):
                self.clear_output()
                rc = link.cmd_link(
                    skills,
                    harnesses,
                    None,
                    False,
                    True,
                    skip_claude=True,
                    skip_antigravity=True,
                )
                self.assertEqual(rc, 1)
                self.assertIn(message, self.output())
                self.assertEqual(self.in_place(), set())
                self.assertEqual(self.tracked(), set())

    def test_tracked_key_of_another_tree_is_unknown(self):
        self.link_all()
        cases = [
            ("opencode", "OpenCode", "claude/agents/x.md"),
            ("claude", "Claude", "antigravity/configs/tdvg-settings.json"),
            ("antigravity", "Antigravity", "opencode/agents/a.md"),
        ]
        for flag, name, key in cases:
            with self.subTest(flag=flag):
                self.clear_output()
                args = {"opencode_arg": None, f"{flag}_arg": [key]}
                self.assertEqual(link.cmd_unlink(None, None, **args), 1)
                self.assertIn(f"Unknown {name} items: {key}", self.output())
                self.assertEqual(self.in_place(), set(self.places))
                self.assertEqual(self.tracked(), set(self.places))


class StateTests(LinkTestCase):
    def write_state(self, data):
        self.write_json(link.STATE_FILE, data)

    def test_fresh_state_is_v3_with_merged(self):
        self.assertEqual(
            link.load_state(),
            {"version": 3, "linked": [], "linked_items": [], "merged": {}},
        )

    def test_v2_state_migrates_transparently(self):
        self.write_state({"version": 2, "linked": [["s", "agents"]], "linked_items": ["opencode/a.md"]})
        state = link.load_state()
        self.assertEqual(state["version"], 3)
        self.assertEqual(state["linked"], [["s", "agents"]])
        self.assertEqual(state["linked_items"], ["opencode/a.md"])
        self.assertEqual(state["merged"], {})

    def test_v1_state_migrates_transparently(self):
        self.write_state({"version": 1, "linked": [["s", "agents"]]})
        state = link.load_state()
        self.assertEqual(state["version"], 3)
        self.assertEqual(state["linked"], [["s", "agents"]])
        self.assertEqual(state["linked_items"], [])
        self.assertEqual(state["merged"], {})

    def test_v3_state_round_trips(self):
        state = link.load_state()
        link.state_record_merge(state, "claude/configs/x.json", {"path": ["a"], "op": "set"})
        link.save_state(state)
        self.assertEqual(link.load_state()["merged"]["claude/configs/x.json"], [{"path": ["a"], "op": "set"}])

    def test_unknown_future_version_is_ignored(self):
        self.write_state({"version": 99, "linked": [["s", "agents"]]})
        self.assertEqual(link.load_state()["linked"], [])


if __name__ == "__main__":
    unittest.main()
