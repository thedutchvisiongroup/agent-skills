#!/usr/bin/env python3
"""Link AI agent skills and harness config from this repo into global directories.

Usage:
    uv run scripts/link.py status
    uv run scripts/link.py link
    uv run scripts/link.py unlink
    uv run scripts/link.py list

Four kinds of things are synced:

1. **Skills** — individual skill folders from `<repo>/skills/<name>/` are
   symlinked into the global skills directory of each selected agent harness.
2. **OpenCode items** — files from `<repo>/opencode/` are symlinked per file
   into `~/.config/opencode/` (e.g. `agents/code-reviewer.md`). The reserved
   subfolder `<repo>/opencode/configs/` is NOT copied 1:1; each file in it has
   a fixed target mapping (see CONFIG_FILE_MAP), including the managed layer
   in `/etc/opencode/` (requires root). Repo-only test files (`*.test.ts`)
   are never deployed. The files inside a plugin directory
   (`opencode/plugins/<name>/`) are treated as one group: the interactive
   prompt shows a single checkbox for the directory, `--opencode=` accepts
   the directory key `opencode/plugins/<name>/`, and status/list render one
   aggregated row per directory (state stays per file).

3. **Claude items** — files from `<repo>/claude/` are symlinked per file into
   `~/.claude/` (e.g. `agents/implementer.md`, `CLAUDE.md`). Repo-only files
   (`test_*.py`, `*_test.py`, `*.test.*`, bytecode) are never deployed. The
   reserved subfolder `<repo>/claude/configs/` is JSON-MERGED, not symlinked,
   into existing Claude Code files (see MERGE_FILE_MAP: `tdvg-settings.json` →
   `~/.claude/settings.json`, `tdvg-mcp.json` → `~/.claude.json`). Objects
   merge recursively, arrays are unioned, absent keys are set, `$schema` is
   skipped; a differing value asks keep/overwrite/skip. Keys not in the TDVG
   file are never touched. Writes follow symlinks, make a `.bak-<ts>` copy
   (never readable more widely than its source), are atomic and keep the file
   mode; a new file is owner-only (0600). Every change is recorded in the state
   file, so `unlink` reverts exactly those changes (values the user changed
   since are left alone). An existing empty file counts as `{}`. `--claude=`
   takes item keys like `claude/agents/implementer.md`; `--skip-claude` skips
   them all.

4. **Antigravity items** — the same for the Antigravity CLI (`agy`): files
   from `<repo>/antigravity/` are symlinked per file into `~/.gemini/config/`
   (e.g. `AGENTS.md`, `agents/implementer.md`); the reserved subfolder
   `<repo>/antigravity/configs/` is JSON-merged with the same rules (see
   ANTIGRAVITY_MERGE_FILE_MAP: `tdvg-settings.json` →
   `~/.gemini/antigravity-cli/settings.json`, which agy rewrites at startup,
   `tdvg-mcp.json` → `~/.gemini/config/mcp_config.json`, managed via `/mcp`,
   and `tdvg-hooks.json` → `~/.gemini/config/hooks.json`). `--antigravity=`
   takes keys like `antigravity/AGENTS.md`; `--skip-antigravity` skips them
   all.

`unlink` without filters removes everything tracked. With any filter it only
touches the categories whose own flag is given: skill links with `--skills=` /
`--harnesses=`, items with `--opencode=`, `--claude=` or `--antigravity=`
(flags combine). An item key is only accepted by the flag of its own tree;
unknown skills, harnesses or item keys are an error. A link that cannot be
removed (e.g. a managed /etc target without root) is reported and stays
tracked, the rest continues, and the run exits 1.

The script is idempotent: existing correct symlinks are kept, broken symlinks
are repaired, and real files/dirs trigger an interactive prompt before being
replaced. A symlink or merge that fails in `link` is reported and not tracked;
the rest continues and the run exits 1 (skips are not failures).
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import stat
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import questionary
from questionary import Choice
from rich.console import Console
from rich.table import Table

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_SOURCE_DIR = REPO_ROOT / "skills"
STATE_FILE = REPO_ROOT / "scripts" / ".link-state.json"
BACKUP_SUFFIX = ".bak"

HOME = Path.home()
AGENTS_GLOBAL = HOME / ".agents" / "skills"

# OpenCode sync: <repo>/opencode/** → ~/.config/opencode/** (per file).
# The reserved subfolder opencode/configs/ is NOT copied 1:1; see CONFIG_FILE_MAP.
OPENCODE_SOURCE_DIR = REPO_ROOT / "opencode"
RESERVED_CONFIGS_DIR = "configs"  # reserved in opencode/, claude/ and antigravity/
OPENCODE_TARGET_DIR = HOME / ".config" / "opencode"
MANAGED_TARGET_DIR = Path("/etc") / "opencode"

# Fixed targets for the reserved opencode/configs/ files.
# OpenCode loads and merges (later wins):
#   ~/.config/opencode/config.json  → opencode.json → opencode.jsonc  (global)
#   /etc/opencode/opencode.json(c)                                   (managed)
CONFIG_FILE_MAP: dict[str, Path] = {
    "tdvg-standards.json": OPENCODE_TARGET_DIR / "config.json",
    "tdvg-required.json": MANAGED_TARGET_DIR / "opencode.jsonc",
}

# Claude Code sync: <repo>/claude/** → ~/.claude/** (per file, symlinks).
# The reserved subfolder claude/configs/ is NOT symlinked; its files are
# JSON-merged into existing Claude Code config files (see MERGE_FILE_MAP).
CLAUDE_SOURCE_DIR = REPO_ROOT / "claude"
CLAUDE_TARGET_DIR = HOME / ".claude"
CLAUDE_STATE_FILENAME = ".claude.json"  # rewritten by Claude Code itself

MERGE_FILE_MAP: dict[str, Path] = {
    "tdvg-settings.json": CLAUDE_TARGET_DIR / "settings.json",
    "tdvg-mcp.json": HOME / CLAUDE_STATE_FILENAME,
}

# Antigravity CLI (agy) sync: <repo>/antigravity/** → ~/.gemini/config/**
# (per file, symlinks). The reserved antigravity/configs/ is JSON-merged like
# claude/configs/: agy rewrites its settings.json at startup (a symlink would
# be replaced) and manages mcp_config.json via /mcp.
ANTIGRAVITY_SOURCE_DIR = REPO_ROOT / "antigravity"
ANTIGRAVITY_TARGET_DIR = HOME / ".gemini" / "config"
ANTIGRAVITY_SETTINGS_FILE = HOME / ".gemini" / "antigravity-cli" / "settings.json"

ANTIGRAVITY_MERGE_FILE_MAP: dict[str, Path] = {
    "tdvg-settings.json": ANTIGRAVITY_SETTINGS_FILE,
    "tdvg-mcp.json": ANTIGRAVITY_TARGET_DIR / "mcp_config.json",
    "tdvg-hooks.json": ANTIGRAVITY_TARGET_DIR / "hooks.json",
}

# Keys in a TDVG merge file that describe the file itself, not user config.
MERGE_SKIP_KEYS = frozenset({"$schema"})


@dataclass(frozen=True)
class Harness:
    """A single agent harness and its global skills directory."""

    key: str
    name: str
    global_dir: Path
    # Whether this harness also reads the universal ~/.agents/skills/ path.
    reads_agents_dir: bool = False
    # Short note shown in the UI / used for path validation messaging.
    note: str = ""


@dataclass(frozen=True)
class SyncItem:
    """A single repo file synced to a fixed target via symlink."""

    key: str  # repo-relative posix path, e.g. "opencode/agents/code-reviewer.md"
    label: str  # short human label for the UI
    source: Path  # absolute path inside the repo
    target: Path  # absolute symlink target path
    managed: bool = False  # True when the target requires root (e.g. /etc/...)
    kind: str = "symlink"  # "symlink" or "merge" (JSON-merged into the target)


def _harnesses() -> dict[str, Harness]:
    """Return the supported harnesses keyed by their short key.

    Paths are based on official docs (see research notes in the PR):
      - OpenCode:   ~/.config/opencode/skills/, ~/.claude/skills/, ~/.agents/skills/
      - Zed:        ~/.agents/skills/  (only global path)
      - Codex CLI:  ~/.agents/skills/  (USER) + /etc/codex/skills/ (ADMIN)
      - Copilot:    ~/.copilot/skills/, ~/.claude/skills/, ~/.agents/skills/
      - Cursor:     ~/.cursor/skills/  (+ reads ~/.agents/skills/)
      - Gemini CLI: ~/.gemini/skills/   (+ reads .agents alias)
      - Claude Code:~/.claude/skills/   (does NOT read ~/.agents)
      - Windsurf:   ~/.codeium/windsurf/skills/   (does NOT read ~/.agents)
      - Antigravity:~/.gemini/config/skills/      (App: does NOT read ~/.agents;
                                                   CLI >= 1.5.16 also reads it)
    """
    return {
        "agents": Harness(
            key="agents",
            name="Universal ~/.agents/skills (OpenCode, Zed, Codex, Copilot, Cursor, Gemini)",
            global_dir=AGENTS_GLOBAL,
            reads_agents_dir=True,
            note="Universal path read by 6 harnesses.",
        ),
        "claude": Harness(
            key="claude",
            name="Claude Code",
            global_dir=HOME / ".claude" / "skills",
            note="Does NOT read ~/.agents/skills; needs its own symlink.",
        ),
        "windsurf": Harness(
            key="windsurf",
            name="Windsurf (Cascade)",
            global_dir=HOME / ".codeium" / "windsurf" / "skills",
            note="Does NOT read ~/.agents/skills; needs its own symlink.",
        ),
        "antigravity": Harness(
            key="antigravity",
            name="Google Antigravity",
            global_dir=HOME / ".gemini" / "config" / "skills",
            note="App needs its own symlink; the CLI (>= 1.5.16) also reads ~/.agents.",
        ),
    }


# Order in which harnesses are presented in the UI.
HARNESS_ORDER = ["agents", "claude", "windsurf", "antigravity"]


# --------------------------------------------------------------------------- #
# Console
# --------------------------------------------------------------------------- #

console = Console()


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #


def discover_repo_skills() -> list[str]:
    """Return the sorted list of skill names available in <repo>/skills/.

    A skill is a direct subdirectory containing a SKILL.md (any case, but the
    spec requires uppercase). We accept SKILL.md only.
    """
    if not SKILLS_SOURCE_DIR.is_dir():
        return []
    names: list[str] = []
    for entry in sorted(SKILLS_SOURCE_DIR.iterdir()):
        if not entry.is_dir():
            continue
        if (entry / "SKILL.md").is_file():
            names.append(entry.name)
    return names


def _item_target_for_key(key: str) -> Optional[Path]:
    """Reconstruct the target for an item key, even if the repo file no longer
    exists (needed for unlinking stale state)."""
    trees = {
        "opencode": (OPENCODE_TARGET_DIR, CONFIG_FILE_MAP),
        "claude": (CLAUDE_TARGET_DIR, MERGE_FILE_MAP),
        "antigravity": (ANTIGRAVITY_TARGET_DIR, ANTIGRAVITY_MERGE_FILE_MAP),
    }
    root, _, rel = key.partition("/")
    if root not in trees or not rel:
        return None
    target_dir, config_map = trees[root]
    parts = rel.split("/")
    if parts[0] == RESERVED_CONFIGS_DIR:
        return config_map.get(parts[-1])
    return target_dir.joinpath(*parts)


def _is_repo_only(rel: Path) -> bool:
    """True for files that live in the repo only (tests, bytecode) and are
    never deployed. `rel` is relative to the source dir."""
    name = rel.name
    return (
        "__pycache__" in rel.parts
        or name.endswith(".pyc")
        or (name.startswith("test_") and name.endswith(".py"))
        or name.endswith("_test.py")
        or ".test." in name
    )


def _discover_tree_items(
    source_dir: Path,
    target_dir: Path,
    config_map: dict[str, Path],
    config_kind: str,
) -> list[SyncItem]:
    """Return the sync items for one source tree (opencode/, claude/ or antigravity/).

    Every file maps 1:1 (per file, symlink) into target_dir, EXCEPT the
    reserved configs/ subfolder, whose files map via config_map to fixed
    targets and get `config_kind`. Repo-only files are skipped.
    """
    items: list[SyncItem] = []
    if not source_dir.is_dir():
        return items
    name = source_dir.name

    for path in sorted(source_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(source_dir)
        if _is_repo_only(rel) or rel.parts[0] == RESERVED_CONFIGS_DIR:
            continue
        items.append(
            SyncItem(
                key=path.relative_to(REPO_ROOT).as_posix(),
                label=f"{name}/{rel.as_posix()}",
                source=path.resolve(),
                target=target_dir.joinpath(*rel.parts),
            )
        )

    configs_dir = source_dir / RESERVED_CONFIGS_DIR
    if configs_dir.is_dir():
        for file_name, target in config_map.items():
            src = configs_dir / file_name
            if not src.is_file():
                continue
            items.append(
                SyncItem(
                    key=src.relative_to(REPO_ROOT).as_posix(),
                    label=f"{name}/{RESERVED_CONFIGS_DIR}/{file_name}",
                    source=src.resolve(),
                    target=target,
                    managed=target.is_relative_to(MANAGED_TARGET_DIR),
                    kind=config_kind,
                )
            )
    return items


def discover_opencode_items() -> list[SyncItem]:
    """Return all OpenCode sync items available in <repo>/opencode/.

    Every file under opencode/ maps 1:1 (per file) into ~/.config/opencode/,
    EXCEPT the reserved configs/ subfolder, whose files map via CONFIG_FILE_MAP
    (tdvg-standards.json → ~/.config/opencode/config.json, tdvg-required.json →
    /etc/opencode/opencode.jsonc). Repo-only files (tests) are skipped.
    """
    return _discover_tree_items(
        OPENCODE_SOURCE_DIR, OPENCODE_TARGET_DIR, CONFIG_FILE_MAP, "symlink"
    )


def discover_claude_items() -> list[SyncItem]:
    """Return all Claude Code sync items available in <repo>/claude/.

    Files map 1:1 (symlink) into ~/.claude/; the reserved configs/ files are
    JSON-merged into the targets of MERGE_FILE_MAP instead.
    """
    return _discover_tree_items(
        CLAUDE_SOURCE_DIR, CLAUDE_TARGET_DIR, MERGE_FILE_MAP, "merge"
    )


def discover_antigravity_items() -> list[SyncItem]:
    """Return all Antigravity CLI sync items available in <repo>/antigravity/.

    Files map 1:1 (symlink) into ~/.gemini/config/; the reserved configs/
    files are JSON-merged into the targets of ANTIGRAVITY_MERGE_FILE_MAP.
    """
    return _discover_tree_items(
        ANTIGRAVITY_SOURCE_DIR,
        ANTIGRAVITY_TARGET_DIR,
        ANTIGRAVITY_MERGE_FILE_MAP,
        "merge",
    )


# --------------------------------------------------------------------------- #
# Plugin-directory grouping
# --------------------------------------------------------------------------- #


def _plugin_group_key(key: str) -> Optional[str]:
    """Return the plugin-directory group key for an item key, if any.

    Files directly inside <repo>/opencode/plugins/<name>/ are grouped under
    the directory key "opencode/plugins/<name>/" (the trailing slash keeps it
    distinct from any file key).
    """
    parts = key.split("/")
    if len(parts) == 4 and parts[0] == "opencode" and parts[1] == "plugins":
        return f"opencode/plugins/{parts[2]}/"
    return None


def _plugin_group_members(items: list[SyncItem]) -> dict[str, list[SyncItem]]:
    """Map each plugin-directory group key to its discovered member items."""
    groups: dict[str, list[SyncItem]] = {}
    for item in items:
        gkey = _plugin_group_key(item.key)
        if gkey:
            groups.setdefault(gkey, []).append(item)
    return groups


def _plugin_group_target(gkey: str) -> Path:
    """The directory a plugin-group row points at (display only; members are
    still linked per file)."""
    name = gkey.split("/")[-2]
    return OPENCODE_TARGET_DIR / "plugins" / name


def _iter_display_entries(
    items: list[SyncItem],
) -> Iterator[tuple[Optional[str], list[SyncItem]]]:
    """Iterate items for display, collapsing plugin directories into groups.

    Yields (group_key, members): group_key is None for a single non-grouped
    item (members holds exactly that item), or the directory key for a plugin
    group (members holds its files, in discovery order). The sorted discovery
    order is kept; a group takes the position of its first file.
    """
    groups = _plugin_group_members(items)
    seen: set[str] = set()
    for item in items:
        gkey = _plugin_group_key(item.key)
        if gkey is None:
            yield None, [item]
        elif gkey not in seen:
            seen.add(gkey)
            yield gkey, groups[gkey]


def _expand_item_args(
    args: list[str], items: list[SyncItem]
) -> tuple[set[str], set[str]]:
    """Expand an --opencode= / --claude= / --antigravity= selection to
    per-file item keys.

    A plugin-directory key (e.g. "opencode/plugins/usage-tracking/") expands
    to all discovered files in that directory; plain file keys pass through
    unchanged.

    Returns (expanded_keys, unknown_keys).
    """
    groups = _plugin_group_members(items)
    file_keys = {item.key for item in items}
    expanded: set[str] = set()
    unknown: set[str] = set()
    for arg in args:
        if arg in file_keys:
            expanded.add(arg)
        elif arg in groups:
            expanded.update(item.key for item in groups[arg])
        else:
            unknown.add(arg)
    return expanded, unknown


# --------------------------------------------------------------------------- #
# Path / conflict helpers
# --------------------------------------------------------------------------- #


def classify_target(path: Path, expected_source: Path) -> str:
    """Classify what currently sits at a target path.

    Returns one of:
      - "missing"        nothing there
      - "symlink_ok"     symlink pointing at the expected repo source
      - "symlink_other"  symlink pointing somewhere else
      - "symlink_broken"  symlink that resolves to nothing
      - "real_dir"       real directory (not a symlink)
      - "real_file"      real file (not a symlink)
    """
    if not path.exists() and not path.is_symlink():
        return "missing"
    if path.is_symlink():
        target = path.resolve()
        if not target.exists():
            return "symlink_broken"
        if target == expected_source.resolve():
            return "symlink_ok"
        return "symlink_other"
    if path.is_dir():
        return "real_dir"
    return "real_file"


def expected_target(skill: str, harness: Harness) -> Path:
    """The absolute path where a skill symlink should live for a harness."""
    return harness.global_dir / skill


# --------------------------------------------------------------------------- #
# Symlink primitives
# --------------------------------------------------------------------------- #


def ensure_parent_dir(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _backup_path(path: Path) -> Path:
    """A free <path>.bak-<timestamp> name next to path."""
    ts = int(time.time())
    backup = path.with_name(f"{path.name}{BACKUP_SUFFIX}-{ts}")
    # Avoid clobbering an existing backup.
    i = 1
    while backup.exists():
        backup = path.with_name(f"{path.name}{BACKUP_SUFFIX}-{ts}-{i}")
        i += 1
    return backup


def make_backup(path: Path) -> Path:
    """Move an existing real file/dir aside to <path>.bak-<timestamp>."""
    backup = _backup_path(path)
    path.rename(backup)
    return backup


def copy_backup(path: Path) -> Path:
    """Copy an existing file to <path>.bak-<timestamp> (original stays).

    The copy is created owner-only and gets the source's mode only after the
    content is written, so it is never readable more widely than the source.
    """
    backup = _backup_path(path)
    with path.open("rb") as src:
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as dst:
            shutil.copyfileobj(src, dst)
    shutil.copystat(path, backup)
    return backup


def create_symlink(source: Path, target: Path) -> Path:
    """Create a symlink <target> -> <source>, replacing any existing link."""
    ensure_parent_dir(target)
    if target.is_symlink() or target.exists():
        target.unlink()
    target.symlink_to(source)
    return target


def is_root() -> bool:
    """True when running with root privileges (needed for managed targets)."""
    geteuid = getattr(os, "geteuid", None)
    return geteuid is not None and geteuid() == 0


# --------------------------------------------------------------------------- #
# State persistence
# --------------------------------------------------------------------------- #

STATE_VERSION = 3


def load_state() -> dict:
    """Load persisted link state.

    v3: {"version": 3, "linked": [[skill, harness], ...],
         "linked_items": [item_key, ...],
         "merged": {item_key: [merge_record, ...]}}
    A merge record is what one JSON-merge changed in the target file:
      {"path": [keys...], "op": "append", "value": v}
      {"path": [keys...], "op": "set", "value": v, "had_previous": bool,
       "previous": v}   ("previous" only when had_previous is true)
    v1 ({"version": 1, "linked": [...]}) and v2 files are migrated transparently.
    """
    fresh = {"version": STATE_VERSION, "linked": [], "linked_items": [], "merged": {}}
    if not STATE_FILE.exists():
        return fresh
    try:
        data = json.loads(STATE_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return fresh
    version = data.get("version", 1)
    if version == 1:
        data = {"linked": data.get("linked", [])}
    elif version not in (2, STATE_VERSION):
        return fresh
    data["version"] = STATE_VERSION
    data.setdefault("linked", [])
    data.setdefault("linked_items", [])
    data.setdefault("merged", {})
    return data


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")


def state_record(state: dict, skill: str, harness_key: str) -> None:
    pair = [skill, harness_key]
    if pair not in state["linked"]:
        state["linked"].append(pair)


def state_forget(state: dict, skill: str, harness_key: str) -> None:
    pair = [skill, harness_key]
    while pair in state["linked"]:
        state["linked"].remove(pair)


def state_record_item(state: dict, item_key: str) -> None:
    if item_key not in state["linked_items"]:
        state["linked_items"].append(item_key)


def state_forget_item(state: dict, item_key: str) -> None:
    while item_key in state["linked_items"]:
        state["linked_items"].remove(item_key)


def state_record_merge(state: dict, item_key: str, record: dict) -> None:
    records = state["merged"].setdefault(item_key, [])
    if record not in records:
        records.append(record)


def state_forget_merge(state: dict, item_key: str) -> None:
    state["merged"].pop(item_key, None)


# --------------------------------------------------------------------------- #
# JSON merge (claude/ and antigravity/ configs/ → existing config files)
# --------------------------------------------------------------------------- #


class MergeError(Exception):
    """A merge target (or source) cannot be read as a JSON object."""


class MergeSkipped(Exception):
    """The user chose to skip the whole item at a conflict prompt."""


def load_json_object(path: Path) -> dict:
    """Read a JSON object from path (symlinks followed); {} when missing or
    blank (the Antigravity CLI ships a 0-byte mcp_config.json)."""
    if not path.exists():
        return {}
    try:
        text = path.read_text()
        data = json.loads(text) if text.strip() else {}
    except (json.JSONDecodeError, OSError) as exc:
        raise MergeError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise MergeError(f"{path}: top level is not a JSON object")
    return data


def write_json_atomic(path: Path, data: dict) -> Optional[Path]:
    """Write data as JSON to path: follow symlinks, back up an existing file,
    replace atomically and keep its mode (a new file is owner-only, as merge
    targets may hold tokens). Returns the backup path, if any."""
    real = path.resolve()
    real.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if real.exists():
        mode = stat.S_IMODE(real.stat().st_mode)
        backup = copy_backup(real)
    else:
        mode = 0o600
    fd, tmp = tempfile.mkstemp(dir=real.parent, prefix=f".{real.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.chmod(tmp, mode)
        os.replace(tmp, real)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return backup


def merge_json(
    existing: dict,
    tdvg: dict,
    resolve: Callable[[list, object, object], str],
    path: tuple = (),
) -> list[dict]:
    """Merge tdvg into existing in place; return one record per change.

    Objects merge recursively, arrays are unioned (missing entries appended,
    order kept), absent keys are set. A differing scalar, or a type mismatch,
    is a conflict: resolve(path, existing_value, tdvg_value) returns "keep",
    "overwrite" or "skip" (skip raises MergeSkipped). Keys in MERGE_SKIP_KEYS
    are ignored; keys not in tdvg are never touched.
    """
    records: list[dict] = []
    for key, value in tdvg.items():
        if key in MERGE_SKIP_KEYS:
            continue
        here = [*path, key]
        if key not in existing:
            if isinstance(value, dict):
                existing[key] = {}
                records += merge_json(existing[key], value, resolve, tuple(here))
            elif isinstance(value, list):
                existing[key] = []
                records += _union_lists(existing[key], value, here)
            else:
                existing[key] = copy.deepcopy(value)
                records.append(
                    {"path": here, "op": "set", "value": value, "had_previous": False}
                )
        elif isinstance(value, dict) and isinstance(existing[key], dict):
            records += merge_json(existing[key], value, resolve, tuple(here))
        elif isinstance(value, list) and isinstance(existing[key], list):
            records += _union_lists(existing[key], value, here)
        elif existing[key] != value:
            choice = resolve(here, existing[key], value)
            if choice == "skip":
                raise MergeSkipped
            if choice == "overwrite":
                records.append(
                    {
                        "path": here,
                        "op": "set",
                        "value": value,
                        "had_previous": True,
                        "previous": existing[key],
                    }
                )
                existing[key] = copy.deepcopy(value)
    return records


def _union_lists(current: list, wanted: list, path: list) -> list[dict]:
    """Append the entries of wanted missing from current; return the records."""
    records = []
    for entry in wanted:
        if entry not in current:
            current.append(copy.deepcopy(entry))
            records.append({"path": path, "op": "append", "value": entry})
    return records


def count_merge_entries(existing: dict, tdvg: dict) -> tuple[int, int]:
    """Return (present, total) TDVG leaf entries: array items and scalars
    count one each; a scalar counts as present only when equal."""
    present = total = 0
    for key, value in tdvg.items():
        if key in MERGE_SKIP_KEYS:
            continue
        current = existing.get(key)
        if isinstance(value, dict):
            found, count = count_merge_entries(
                current if isinstance(current, dict) else {}, value
            )
        elif isinstance(value, list):
            have = current if isinstance(current, list) else []
            found, count = sum(entry in have for entry in value), len(value)
        else:
            found, count = int(key in existing and current == value), 1
        present += found
        total += count
    return present, total


def classify_merge(item: SyncItem) -> str:
    """Classify a merge item: merge_ok (all TDVG entries present and equal) |
    merge_partial (some) | merge_none (none, or target missing) |
    merge_invalid (source or target is not a JSON object)."""
    try:
        present, total = count_merge_entries(
            load_json_object(item.target), load_json_object(item.source)
        )
    except MergeError:
        return "merge_invalid"
    if present == total:
        return "merge_ok"
    return "merge_partial" if present else "merge_none"


def _get_path(data: object, path: list) -> object:
    """Follow path through nested dicts; None when it does not exist."""
    for key in path:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return data


def _prune_empty(data: dict, path: list) -> None:
    """Delete the object at path and then each parent that became empty."""
    while path:
        node = _get_path(data, path)
        if not isinstance(node, dict) or node:
            return
        del _get_path(data, path[:-1])[path[-1]]
        path = path[:-1]


def revert_merge(data: dict, records: list[dict]) -> list[str]:
    """Undo recorded merge changes in data, newest first; return warnings.

    append: remove the entry if still present. set: restore the previous
    value, or delete the key when none existed, but only while the current
    value still equals what we set (otherwise warn and leave it). A list or
    object left empty by a removal is deleted too, as are parent objects that
    became empty (this also removes an empty one that pre-existed).
    """
    warnings: list[str] = []
    for record in reversed(records):
        path = record["path"]
        parent = _get_path(data, path[:-1])
        if not isinstance(parent, dict) or path[-1] not in parent:
            continue
        key = path[-1]
        if record["op"] == "append":
            current = parent[key]
            if not isinstance(current, list):
                continue
            if record["value"] in current:
                current.remove(record["value"])
            if not current:
                del parent[key]
                _prune_empty(data, path[:-1])
        elif parent[key] != record["value"]:
            warnings.append(f"{'.'.join(path)}: changed since linking, left as-is")
        elif record["had_previous"]:
            parent[key] = record["previous"]
        else:
            del parent[key]
            _prune_empty(data, path[:-1])
    return warnings


# --------------------------------------------------------------------------- #
# Harness detection + validation
# --------------------------------------------------------------------------- #


def detect_harnesses() -> set[str]:
    """Auto-detect which harnesses appear installed on this machine.

    We look for the parent config dir that each tool creates on install
    (e.g. ~/.claude for Claude Code). Presence of the skills dir itself is
    not required — the script can create it.
    """
    detected: set[str] = set()
    markers: dict[str, Path] = {
        "agents": HOME / ".agents",
        "claude": HOME / ".claude",
        "windsurf": HOME / ".codeium",
        "antigravity": HOME / ".gemini",
    }
    for key, marker in markers.items():
        if marker.exists():
            detected.add(key)
    return detected


def validate_harness_path(harness: Harness) -> Optional[str]:
    """Return a warning string if the harness path looks unsupported.

    We currently validate the universal `agents` harness lightly (always OK,
    since creating ~/.agents/skills is fine) and otherwise just confirm the
    parent dir is writable.
    """
    parent = harness.global_dir.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return f"Cannot create {parent} (permission error?)."
    if not os.access(parent, os.W_OK):
        return f"{parent} is not writable."
    return None


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

STATUS_MARKS = {
    "missing": "[dim]·[/dim]",
    "symlink_ok": "[green]✓[/green]",
    "symlink_other": "[yellow]↗[/yellow]",
    "symlink_broken": "[red]✗[/red]",
    "real_dir": "[red]D[/red]",
    "real_file": "[red]F[/red]",
    "merge_ok": "[green]✓[/green]",
    "merge_partial": "[yellow]~[/yellow]",
    "merge_none": "[dim]·[/dim]",
    "merge_invalid": "[red]✗[/red]",
}

STATUS_LEGEND = (
    "[green]✓[/green]=linked  [dim]·[/dim]=missing  "
    "[yellow]↗[/yellow]=symlink→other  [red]✗[/red]=broken  "
    "[red]D[/red]=real dir  [red]F[/red]=real file  "
    "[yellow]~[/yellow]=merge partial/conflicting  [blue]*[/blue]=tracked"
)

# Severity used to aggregate a plugin group's status (worst case wins);
# mirrors the left-to-right ordering of STATUS_LEGEND.
STATUS_SEVERITY: dict[str, int] = {
    "symlink_ok": 0,
    "missing": 1,
    "symlink_other": 2,
    "symlink_broken": 3,
    "real_dir": 4,
    "real_file": 5,
}


def _group_status_mark(members: list[SyncItem]) -> str:
    """Aggregate status mark for a plugin-directory group row.

    All members symlink_ok → "✓"; a mix of symlink_ok and missing →
    "<linked>/<total> ✓" (partially linked); otherwise the worst-case mark
    of the members (severity per STATUS_SEVERITY).
    """
    classes = [classify_target(m.target, m.source) for m in members]
    linked = sum(1 for c in classes if c == "symlink_ok")
    if linked == len(classes):
        return STATUS_MARKS["symlink_ok"]
    if linked and all(c in ("symlink_ok", "missing") for c in classes):
        return f"{linked}/{len(classes)} {STATUS_MARKS['symlink_ok']}"
    worst = max(classes, key=lambda c: STATUS_SEVERITY[c])
    return STATUS_MARKS[worst]


def _shorten_home(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(HOME))
    except ValueError:
        return str(path)


def render_status(skills: list[str], harnesses: dict[str, Harness]) -> None:
    """Print a table of every (skill, harness) cell and its current state."""
    table = Table(title="Skill link status", show_lines=False)
    table.add_column("Skill", style="bold")
    for key in HARNESS_ORDER:
        table.add_column(harnesses[key].name.split(" (")[0])

    state = load_state()
    linked_pairs = {tuple(p) for p in state["linked"]}

    for skill in skills:
        row = [skill]
        for key in HARNESS_ORDER:
            harness = harnesses[key]
            target = expected_target(skill, harness)
            cls = classify_target(target, SKILLS_SOURCE_DIR / skill)
            mark = STATUS_MARKS[cls]
            tracked = (skill, key) in linked_pairs
            tag = "[blue]*[/blue]" if tracked else " "
            row.append(f"{mark} {tag}")
        table.add_row(*row)
    console.print(table)


def render_items_status(items: list[SyncItem]) -> None:
    """Print a table of every OpenCode sync item and its current state.

    Plugin directories (opencode/plugins/<name>/) are rendered as ONE row
    with an aggregate status over their member files.
    """
    table = Table(title="OpenCode sync status", show_lines=False)
    table.add_column("Item", style="bold")
    table.add_column("Target")
    table.add_column("Managed")
    table.add_column("Status")

    state = load_state()
    tracked_keys = set(state["linked_items"])

    for gkey, members in _iter_display_entries(items):
        if gkey is None:
            item = members[0]
            cls = classify_target(item.target, item.source)
            mark = STATUS_MARKS[cls]
            tag = "[blue]*[/blue]" if item.key in tracked_keys else " "
            managed = "[magenta]root[/magenta]" if item.managed else "[dim]·[/dim]"
            table.add_row(item.label, _shorten_home(item.target), managed, f"{mark} {tag}")
            continue
        target = f"{_shorten_home(_plugin_group_target(gkey))}/"
        mark = _group_status_mark(members)
        tracked = any(m.key in tracked_keys for m in members)
        tag = "[blue]*[/blue]" if tracked else " "
        managed = (
            "[magenta]root[/magenta]"
            if any(m.managed for m in members)
            else "[dim]·[/dim]"
        )
        table.add_row(gkey, target, managed, f"{mark} {tag}")
    console.print(table)


def render_tree_status(title: str, items: list[SyncItem]) -> None:
    """Print a table of every Claude or Antigravity sync item and its state."""
    table = Table(title=title, show_lines=False)
    table.add_column("Item", style="bold")
    table.add_column("Target")
    table.add_column("Kind")
    table.add_column("Status")

    state = load_state()
    tracked_keys = set(state["linked_items"]) | set(state["merged"])

    for item in items:
        if item.kind == "merge":
            cls = classify_merge(item)
        else:
            cls = classify_target(item.target, item.source)
        tag = "[blue]*[/blue]" if item.key in tracked_keys else " "
        table.add_row(item.label, _shorten_home(item.target), item.kind, f"{STATUS_MARKS[cls]} {tag}")
    console.print(table)


# --------------------------------------------------------------------------- #
# Interactive prompts
# --------------------------------------------------------------------------- #


def prompt_skills(skills: list[str]) -> list[str]:
    """Step: choose which skills to link."""
    choices = []
    for skill in skills:
        choices.append(Choice(title=skill, value=skill, checked=True))
    selected = questionary.checkbox(
        "Select skills to link:",
        choices=choices,
    ).ask()
    if selected is None:
        return []
    return selected


def prompt_items(items: list[SyncItem], title: str) -> list[SyncItem]:
    """Step: choose which OpenCode, Claude or Antigravity items to link.

    Files inside the same plugin directory (opencode/plugins/<name>/) are
    collapsed into one checkbox; selecting it selects the whole group.
    """
    choices = []
    for gkey, members in _iter_display_entries(items):
        if gkey is None:
            item = members[0]
            suffix = "  [managed → /etc, needs root]" if item.managed else ""
            if item.kind == "merge":
                suffix = "  [JSON merge]"
            choices.append(
                Choice(title=f"{item.label} → {_shorten_home(item.target)}{suffix}",
                       value=item.key, checked=True)
            )
        else:
            choices.append(
                Choice(title=f"{gkey} ({len(members)} files)",
                       value=gkey, checked=True)
            )
    selected = questionary.checkbox(
        title,
        choices=choices,
    ).ask()
    if selected is None:
        return []
    chosen = set(selected)
    selected_items: list[SyncItem] = []
    for item in items:
        gkey = _plugin_group_key(item.key)
        if item.key in chosen or (gkey is not None and gkey in chosen):
            selected_items.append(item)
    return selected_items


def prompt_harnesses(
    harnesses: dict[str, Harness],
    detected: set[str],
) -> list[str]:
    """Step: choose which harnesses to link into."""
    choices = []
    for key in HARNESS_ORDER:
        h = harnesses[key]
        is_detected = key in detected
        title = f"{h.name}  [{'detected' if is_detected else 'not detected'}]"
        choices.append(
            Choice(
                title=title,
                value=key,
                checked=is_detected,
            )
        )
    selected = questionary.checkbox(
        "Select target harnesses:",
        choices=choices,
    ).ask()
    if selected is None:
        return []
    return selected


def confirm_claude_json() -> bool:
    """Ask whether to merge into ~/.claude.json (default: no)."""
    return bool(
        questionary.confirm(
            f"Merge into ~/{CLAUDE_STATE_FILENAME} now? "
            "(all Claude Code sessions/apps must be closed)",
            default=False,
        ).ask()
    )


def prompt_conflict(label: str, target: Path, cls: str) -> str:
    """Ask what to do with an existing real file/dir at the target.

    Returns one of: "backup", "overwrite", "skip".
    """
    kind = {"real_dir": "real directory", "real_file": "real file"}[cls]
    return questionary.select(
        f"Conflict for [bold]{label}[/bold] in {target.parent}: "
        f"a {kind} already exists. What now?",
        choices=[
            Choice("Backup then replace (recommended)", value="backup"),
            Choice("Overwrite (delete without backup)", value="overwrite"),
            Choice("Skip this one", value="skip"),
        ],
    ).ask()


def prompt_merge_conflict(label: str, path: list, existing: object, tdvg: object) -> Optional[str]:
    """Ask what to do with a differing value in a JSON-merge target.

    Returns one of: "keep", "overwrite", "skip" (None when cancelled).
    """
    return questionary.select(
        f"Conflict in {label} at {'.'.join(map(str, path))}: "
        f"existing {json.dumps(existing)} vs TDVG {json.dumps(tdvg)}. What now?",
        choices=[
            Choice("Keep existing value", value="keep"),
            Choice("Overwrite with TDVG value", value="overwrite"),
            Choice("Skip this whole file", value="skip"),
        ],
    ).ask()


# --------------------------------------------------------------------------- #
# Commands: link / unlink / list / status
# --------------------------------------------------------------------------- #


def merge_item(item: SyncItem, state: dict) -> str:
    """JSON-merge a merge item's source into its target.

    Returns one of: "created" (target changed) | "ok" (nothing to change) |
    "skip" | "error". Changes are recorded in state only after the write.
    """

    def resolve(path: list, existing: object, tdvg: object) -> str:
        return prompt_merge_conflict(item.label, path, existing, tdvg) or "skip"

    try:
        tdvg = load_json_object(item.source)
        data = load_json_object(item.target)
        records = merge_json(data, tdvg, resolve)
        if not records:
            return "ok"
        backup = write_json_atomic(item.target, data)
    except MergeSkipped:
        return "skip"
    except (MergeError, OSError) as exc:
        console.print(f"[red]✗ {item.label}: {exc}[/red]")
        return "error"
    if backup:
        console.print(f"[blue]⟲ backup → {backup.name}[/blue]")
    for record in records:
        state_record_merge(state, item.key, record)
    return "created"


def unlink_merge_item(item_key: str, state: dict) -> str:
    """Revert the recorded changes of one merge item in its target file.

    Returns "reverted" | "noop" | "error". State is forgotten unless the
    target could not be read or written (so the unlink can be retried).
    """
    target = _item_target_for_key(item_key)
    if target is None or not target.exists():
        console.print(f"[dim]↷ {item_key}: target is gone, dropping from state[/dim]")
        state_forget_merge(state, item_key)
        return "noop"
    try:
        data = load_json_object(target)
        before = copy.deepcopy(data)
        warnings = revert_merge(data, state["merged"][item_key])
        backup = write_json_atomic(target, data) if data != before else None
    except (MergeError, OSError) as exc:
        console.print(f"[red]✗ {item_key}: {exc}[/red]")
        return "error"
    for warning in warnings:
        console.print(f"[yellow]! {item_key}: {warning}[/yellow]")
    state_forget_merge(state, item_key)
    if backup is None:
        console.print(f"[dim]↷ {item_key}: nothing to revert[/dim]")
        return "noop"
    console.print(f"[blue]⟲ backup → {backup.name}[/blue]")
    console.print(f"[green]✓ reverted {item_key}[/green]")
    return "reverted"


def _nothing_found_detail() -> str:
    """Where link and status looked when the repo has nothing to sync."""
    return (
        f"no skills in {SKILLS_SOURCE_DIR}, no OpenCode items in "
        f"{OPENCODE_SOURCE_DIR}, no Claude items in {CLAUDE_SOURCE_DIR} and no "
        f"Antigravity items in {ANTIGRAVITY_SOURCE_DIR}"
    )


def _report_unknown(what: str, unknown: set[str]) -> bool:
    """Print "Unknown <what>: ..." when unknown is not empty; True if so."""
    if unknown:
        console.print(f"[red]Unknown {what}:[/red] {', '.join(sorted(unknown))}")
    return bool(unknown)


def _select_items(
    name: str, items: list[SyncItem], arg: Optional[list[str]], skip: bool
) -> Optional[list[SyncItem]]:
    """Choose the items of one tree to link: none with --skip-<tree>, the keys
    given with --<tree>=, otherwise an interactive prompt. Returns None (after
    printing an error) when --<tree>= names unknown items."""
    if skip:
        console.print(f"[dim]↷ skipping {name} items (--skip-{name.lower()})[/dim]")
        return []
    if arg:
        expanded, unknown = _expand_item_args(arg, items)
        if _report_unknown(f"{name} items", unknown):
            return None
        return [item for item in items if item.key in expanded]
    if items:
        return prompt_items(items, f"Select {name} items to link:")
    return []


def cmd_link(
    skills_arg: Optional[list[str]],
    harness_arg: Optional[list[str]],
    opencode_arg: Optional[list[str]],
    skip_skills: bool,
    skip_opencode: bool,
    claude_arg: Optional[list[str]] = None,
    skip_claude: bool = False,
    antigravity_arg: Optional[list[str]] = None,
    skip_antigravity: bool = False,
) -> int:
    harnesses = _harnesses()
    skills = discover_repo_skills()
    items = discover_opencode_items()
    claude_items = discover_claude_items()
    antigravity_items = discover_antigravity_items()
    if not skills and not items and not claude_items and not antigravity_items:
        console.print(f"[red]Nothing found to link[/red] — {_nothing_found_detail()}")
        return 1

    # --- Step 1: skills ---
    chosen_skills: list[str] = []
    if skip_skills:
        console.print("[dim]↷ skipping skills (--skip-skills)[/dim]")
    elif skills_arg:
        if _report_unknown("skills", set(skills_arg) - set(skills)):
            return 1
        chosen_skills = skills_arg
    elif skills:
        chosen_skills = prompt_skills(skills)

    # --- Step 2: OpenCode, Claude and Antigravity items ---
    chosen_items = _select_items("OpenCode", items, opencode_arg, skip_opencode)
    if chosen_items is None:
        return 1
    chosen_claude = _select_items("Claude", claude_items, claude_arg, skip_claude)
    if chosen_claude is None:
        return 1
    chosen_antigravity = _select_items(
        "Antigravity", antigravity_items, antigravity_arg, skip_antigravity
    )
    if chosen_antigravity is None:
        return 1

    if not (chosen_skills or chosen_items or chosen_claude or chosen_antigravity):
        console.print("[yellow]Nothing selected. Aborting.[/yellow]")
        return 0

    # --- Step 3: harnesses (only relevant for skills) ---
    chosen_harness_keys: list[str] = []
    if chosen_skills:
        detected = detect_harnesses()
        if harness_arg:
            if _report_unknown("harnesses", set(harness_arg) - set(harnesses)):
                return 1
            chosen_harness_keys = harness_arg
        else:
            chosen_harness_keys = prompt_harnesses(harnesses, detected)
            if not chosen_harness_keys:
                console.print("[yellow]No harnesses selected. Aborting.[/yellow]")
                return 0

        # Validate harness paths.
        for key in chosen_harness_keys:
            warn = validate_harness_path(harnesses[key])
            if warn:
                console.print(f"[yellow]Warning ({harnesses[key].name}): {warn}[/yellow]")

    state = load_state()
    created = 0
    skipped = 0
    backed_up = 0
    already_ok = 0
    failed = 0

    def link_one(label: str, source: Path, target: Path) -> str:
        """Link a single (source → target) pair, handling conflicts.

        Returns one of: "ok" | "created" | "backup" | "skip" | "error".
        """
        cls = classify_target(target, source)
        if cls == "symlink_ok":
            return "ok"
        outcome = "created"
        if cls in ("real_dir", "real_file"):
            action = prompt_conflict(label, target, cls)
            if action == "skip":
                return "skip"
            if action == "backup":
                backup = make_backup(target)
                console.print(f"[blue]⟲ backup → {backup.name}[/blue]")
                outcome = "backup"
            # overwrite: fall through and replace
        try:
            create_symlink(source, target)
        except OSError as exc:
            console.print(f"[red]✗ {label}: {exc}[/red]")
            return "error"
        return outcome

    def report(outcome: str, label: str) -> bool:
        """Update counters and print the result. Returns True if link is in place."""
        nonlocal created, skipped, backed_up, already_ok, failed
        if outcome == "ok":
            already_ok += 1
            console.print(f"[green]✓[/green] {label} (already linked)")
            return True
        if outcome == "skip":
            skipped += 1
            console.print(f"[dim]↷ skip {label}[/dim]")
            return False
        if outcome == "error":  # already printed by link_one / merge_item
            failed += 1
            return False
        if outcome == "backup":
            backed_up += 1
        created += 1
        console.print(f"[green]✓ link {label}[/green]")
        return True

    # --- Link skills ---
    for skill in chosen_skills:
        for key in chosen_harness_keys:
            harness = harnesses[key]
            outcome = link_one(
                skill,
                (SKILLS_SOURCE_DIR / skill).resolve(),
                expected_target(skill, harness),
            )
            if report(outcome, f"{skill} → {key}"):
                state_record(state, skill, key)

    # --- Link OpenCode items ---
    for item in chosen_items:
        if item.managed and not is_root():
            skipped += 1
            console.print(
                f"[yellow]↷ skip {item.label}: managed target {item.target} "
                f"requires root. Re-run as root to link it.[/yellow]"
            )
            continue
        outcome = link_one(item.label, item.source, item.target)
        if report(outcome, item.label):
            state_record_item(state, item.key)

    # --- Link / merge Claude and Antigravity items ---
    for item in chosen_claude + chosen_antigravity:
        if item.kind == "symlink":
            outcome = link_one(item.label, item.source, item.target)
            if report(outcome, item.label):
                state_record_item(state, item.key)
            continue
        if item.target == ANTIGRAVITY_SETTINGS_FILE:
            console.print(
                f"[yellow]! {item.label} merges into {item.target}, which the "
                f"Antigravity CLI rewrites. Close all agy sessions first.[/yellow]"
            )
        elif item.target.name == CLAUDE_STATE_FILENAME:
            console.print(
                f"[yellow]! {item.label} merges into {item.target}, which Claude "
                f"Code rewrites. Close all Claude Code sessions/apps first.[/yellow]"
            )
            if not claude_arg and not confirm_claude_json():
                skipped += 1
                console.print(f"[dim]↷ skip {item.label}[/dim]")
                continue
        report(merge_item(item, state), item.label)

    save_state(state)
    console.print(
        f"\n[bold]Done.[/bold] created={created} already_ok={already_ok} "
        f"backed_up={backed_up} skipped={skipped} failed={failed}"
    )
    return 1 if failed else 0


def cmd_unlink(
    skills_arg: Optional[list[str]],
    harness_arg: Optional[list[str]],
    opencode_arg: Optional[list[str]],
    claude_arg: Optional[list[str]] = None,
    antigravity_arg: Optional[list[str]] = None,
) -> int:
    harnesses = _harnesses()
    state = load_state()
    linked = list(state["linked"])
    linked_items = list(state["linked_items"])
    merged_keys = list(state["merged"])

    if not linked and not linked_items and not merged_keys:
        console.print("[yellow]Nothing tracked as linked. Nothing to do.[/yellow]")
        return 0

    # Without filters everything tracked is unlinked. With any filter, only
    # the categories whose own flag is given are touched (skill links via
    # --skills/--harnesses, items via --opencode/--claude/--antigravity).
    if skills_arg or harness_arg or opencode_arg or claude_arg or antigravity_arg:
        # A skill is known when it is in the repo or still tracked (stale).
        known_skills = set(discover_repo_skills()) | {skill for skill, _ in linked}
        if _report_unknown("skills", set(skills_arg or ()) - known_skills):
            return 1
        if _report_unknown("harnesses", set(harness_arg or ()) - set(harnesses)):
            return 1
        if skills_arg or harness_arg:
            linked = [
                (skill, key)
                for skill, key in linked
                if (not skills_arg or skill in skills_arg)
                and (not harness_arg or key in harness_arg)
            ]
        else:
            linked = []
        tracked = set(linked_items) | set(merged_keys)
        for root, name, arg, discover in (
            ("opencode", "OpenCode", opencode_arg, discover_opencode_items),
            ("claude", "Claude", claude_arg, discover_claude_items),
            ("antigravity", "Antigravity", antigravity_arg, discover_antigravity_items),
        ):
            prefix = f"{root}/"
            selected: set[str] = set()
            if arg:
                # Plugin-directory keys expand to their discovered files.
                # Per-file keys work too, including keys of this tree that are
                # tracked but no longer discovered (stale state); anything
                # else is an error.
                selected, unknown = _expand_item_args(arg, discover())
                stale_known = {k for k in unknown & tracked if k.startswith(prefix)}
                unknown -= stale_known
                selected |= stale_known
                if _report_unknown(f"{name} items", unknown):
                    return 1
            linked_items = [
                k for k in linked_items if not k.startswith(prefix) or k in selected
            ]
            merged_keys = [
                k for k in merged_keys if not k.startswith(prefix) or k in selected
            ]

    if not linked and not linked_items and not merged_keys:
        console.print("[yellow]No matching tracked links to unlink.[/yellow]")
        return 0

    removed = 0
    failed = 0

    def remove_symlink_at(label: str, target: Path) -> bool:
        """Remove one tracked symlink. On failure (e.g. a managed /etc target
        without root) report it and return False, so it stays tracked."""
        nonlocal removed, failed
        try:
            target.unlink()
        except OSError as exc:
            failed += 1
            console.print(f"[red]✗ {label}: {exc}[/red]")
            return False
        removed += 1
        console.print(f"[green]✓ unlinked {label}[/green]")
        return True

    for skill, key in linked:
        harness = harnesses.get(key)
        if not harness:
            continue
        target = expected_target(skill, harness)
        cls = classify_target(target, SKILLS_SOURCE_DIR / skill)
        if cls in ("symlink_ok", "symlink_broken", "symlink_other"):
            if not remove_symlink_at(f"{skill} from {key}", target):
                continue
        else:
            console.print(f"[dim]↷ {skill} in {key} is {cls}, leaving as-is[/dim]")
        state_forget(state, skill, key)

    for item_key in linked_items:
        target = _item_target_for_key(item_key)
        if target is None:
            console.print(f"[dim]↷ {item_key}: unknown item, dropping from state[/dim]")
            state_forget_item(state, item_key)
            continue
        if target.is_symlink():
            if not remove_symlink_at(item_key, target):
                continue
        else:
            console.print(f"[dim]↷ {item_key} is not a symlink, leaving as-is[/dim]")
        state_forget_item(state, item_key)

    for item_key in merged_keys:
        outcome = unlink_merge_item(item_key, state)
        if outcome == "reverted":
            removed += 1
        elif outcome == "error":
            failed += 1

    save_state(state)
    console.print(f"\n[bold]Done.[/bold] removed={removed} failed={failed}")
    return 1 if failed else 0


def cmd_list() -> int:
    harnesses = _harnesses()
    detected = detect_harnesses()
    table = Table(title="Supported harnesses")
    table.add_column("Key")
    table.add_column("Name")
    table.add_column("Global path")
    table.add_column("Detected")
    table.add_column("Reads ~/.agents")
    for key in HARNESS_ORDER:
        h = harnesses[key]
        table.add_row(
            key,
            h.name,
            str(h.global_dir),
            "[green]yes[/green]" if key in detected else "[dim]no[/dim]",
            "yes" if h.reads_agents_dir else "no",
        )
    console.print(table)

    skills = discover_repo_skills()
    console.print(f"\n[bold]Skills in repo ({len(skills)}):[/bold]")
    for s in skills:
        console.print(f"  - {s}")

    items = discover_opencode_items()
    console.print(f"\n[bold]OpenCode items in repo ({len(items)}):[/bold]")
    for gkey, members in _iter_display_entries(items):
        if gkey is None:
            item = members[0]
            managed = "  [magenta]managed → /etc, needs root[/magenta]" if item.managed else ""
            console.print(f"  - {item.label} → {_shorten_home(item.target)}{managed}")
        else:
            target = f"{_shorten_home(_plugin_group_target(gkey))}/"
            console.print(f"  - {gkey} → {target} ({len(members)} files)")

    for name, tree_items in (
        ("Claude", discover_claude_items()),
        ("Antigravity", discover_antigravity_items()),
    ):
        console.print(f"\n[bold]{name} items in repo ({len(tree_items)}):[/bold]")
        for item in tree_items:
            kind = "  [cyan]JSON merge[/cyan]" if item.kind == "merge" else ""
            console.print(f"  - {item.label} → {_shorten_home(item.target)}{kind}")
    return 0


def cmd_status() -> int:
    harnesses = _harnesses()
    skills = discover_repo_skills()
    items = discover_opencode_items()
    claude_items = discover_claude_items()
    antigravity_items = discover_antigravity_items()
    if not skills and not items and not claude_items and not antigravity_items:
        console.print(f"[red]Nothing found[/red] — {_nothing_found_detail()}")
        return 1
    if skills:
        render_status(skills, harnesses)
    if items:
        render_items_status(items)
    if claude_items:
        render_tree_status("Claude sync status", claude_items)
    if antigravity_items:
        render_tree_status("Antigravity sync status", antigravity_items)
    console.print(STATUS_LEGEND)
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _parse_csv(value: Optional[str]) -> Optional[list[str]]:
    if value is None:
        return None
    parts = [v.strip() for v in value.split(",") if v.strip()]
    return parts or None


def build_parser():
    import argparse

    p = argparse.ArgumentParser(
        prog="link.py",
        description="Symlink AI skills and OpenCode, Claude Code and Antigravity CLI "
        "config from this repo into global directories (and JSON-merge Claude Code "
        "and Antigravity CLI settings).",
    )
    sub = p.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show current link status tables.")
    p_status.set_defaults(func=lambda a: cmd_status())

    p_list = sub.add_parser("list", help="List supported harnesses, skills and items.")
    p_list.set_defaults(func=lambda a: cmd_list())

    p_link = sub.add_parser(
        "link",
        help="Create symlinks for skills and OpenCode, Claude and Antigravity "
        "items (and JSON-merge config files).",
    )
    p_link.add_argument(
        "--skills",
        help="Comma-separated skill names (default: interactive prompt).",
    )
    p_link.add_argument(
        "--harnesses",
        help="Comma-separated harness keys (default: interactive prompt).",
    )
    p_link.add_argument(
        "--opencode",
        help="Comma-separated OpenCode item keys (default: interactive prompt).",
    )
    p_link.add_argument(
        "--claude",
        help="Comma-separated Claude item keys (default: interactive prompt).",
    )
    p_link.add_argument(
        "--antigravity",
        help="Comma-separated Antigravity item keys (default: interactive prompt).",
    )
    p_link.add_argument(
        "--skip-skills",
        action="store_true",
        help="Do not link any skills.",
    )
    p_link.add_argument(
        "--skip-opencode",
        action="store_true",
        help="Do not link any OpenCode items.",
    )
    p_link.add_argument(
        "--skip-claude",
        action="store_true",
        help="Do not link or merge any Claude items.",
    )
    p_link.add_argument(
        "--skip-antigravity",
        action="store_true",
        help="Do not link or merge any Antigravity items.",
    )
    p_link.set_defaults(
        func=lambda a: cmd_link(
            _parse_csv(a.skills),
            _parse_csv(a.harnesses),
            _parse_csv(a.opencode),
            a.skip_skills,
            a.skip_opencode,
            _parse_csv(a.claude),
            a.skip_claude,
            _parse_csv(a.antigravity),
            a.skip_antigravity,
        )
    )

    p_unlink = sub.add_parser(
        "unlink", help="Remove tracked symlinks and revert tracked merges."
    )
    p_unlink.add_argument(
        "--skills",
        help="Comma-separated skill names to unlink.",
    )
    p_unlink.add_argument(
        "--harnesses",
        help="Comma-separated harness keys to unlink from.",
    )
    p_unlink.add_argument(
        "--opencode",
        help="Comma-separated OpenCode item keys to unlink.",
    )
    p_unlink.add_argument(
        "--claude",
        help="Comma-separated Claude item keys to unlink (symlinks) or revert (merges).",
    )
    p_unlink.add_argument(
        "--antigravity",
        help="Comma-separated Antigravity item keys to unlink (symlinks) or "
        "revert (merges).",
    )
    p_unlink.set_defaults(
        func=lambda a: cmd_unlink(
            _parse_csv(a.skills),
            _parse_csv(a.harnesses),
            _parse_csv(a.opencode),
            _parse_csv(a.claude),
            _parse_csv(a.antigravity),
        )
    )

    return p


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
