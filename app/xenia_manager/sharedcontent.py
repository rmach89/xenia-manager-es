"""One content folder for every Xenia build.

Xenia Edge started without HippOS's storage root keeps its own content
folder (<storage_root>/content, e.g. $HOME/Xenia/content), so title updates,
DLC and saves installed into the shared folder (/userdata/saves/xbox360,
used by Canary, Netplay and HippOS's launcher) don't show up in it, and its
gamer profiles and saves don't show up anywhere else.

`unify()` moves everything from Edge's own folder into the shared one and
sets Storage.content_root in Edge's config to the shared folder, the same
setting HippOS's launcher uses. Nothing is overwritten: when both folders
hold a file at the same place with different contents, the shared one is
kept and Edge's copy goes to the backups folder.
"""

from __future__ import annotations

import filecmp
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

from . import platform as P
from . import tomlio

log = logging.getLogger("xenia_manager.sharedcontent")

EDGE_PROCESSES = ("xenia-edge.bin", "xenia-edge", "xenia_edge")


def shared_root() -> Path:
    """The folder every build should use: Canary's (or HippOS's default)."""
    for v in P.variants():
        if v.key == "xenia-edge" or not v.toml.is_file():
            continue
        root = P._toml_content_root(v.toml, explicit_only=True)
        if root:
            return root
    return P.DEFAULT_CONTENT_ROOT


def edge_root() -> Optional[tuple[Path, Path]]:
    """(Edge's config, the content folder it uses) when that isn't the shared one."""
    if P.detect_os() != "hippos":
        return None
    try:
        edge = P.variant("xenia-edge")
    except KeyError:
        return None
    if not edge.toml.is_file():
        return None
    root = P._toml_content_root(edge.toml)
    if root is None:
        return None
    shared = shared_root()
    try:
        same = root.resolve() == shared.resolve()
    except OSError:
        same = root == shared
    return None if same else (edge.toml, root)


def edge_running() -> bool:
    for name in EDGE_PROCESSES:
        try:
            if subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=5).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def _merge(src: Path, dest: Path, conflicts: Path, counts: dict[str, int]) -> None:
    """Move src's contents into dest; nothing in dest is ever overwritten."""
    for entry in sorted(src.iterdir()):
        target = dest / entry.name
        if entry.is_dir() and not entry.is_symlink():
            if target.exists() and not target.is_dir():
                _keep_aside(entry, conflicts, counts)
                continue
            target.mkdir(parents=True, exist_ok=True)
            _merge(entry, target, conflicts / entry.name, counts)
            try:
                entry.rmdir()
            except OSError:
                pass
        elif not target.exists():
            dest.mkdir(parents=True, exist_ok=True)
            shutil.move(str(entry), str(target))
            counts["moved"] += 1
        elif target.is_file() and filecmp.cmp(entry, target, shallow=False):
            entry.unlink()
            counts["same"] += 1
        else:
            _keep_aside(entry, conflicts, counts)


def _keep_aside(entry: Path, conflicts: Path, counts: dict[str, int]) -> None:
    conflicts.mkdir(parents=True, exist_ok=True)
    shutil.move(str(entry), str(conflicts / entry.name))
    counts["kept_aside"] += 1


def unify() -> Optional[dict]:
    """Move Edge's own content into the shared folder and point Edge at it.

    Returns what was done, or None when there was nothing to do. Skipped
    (and retried next time) while Edge is running, since Edge rewrites its
    config when it exits.
    """
    found = edge_root()
    if not found:
        return None
    toml, root = found
    if edge_running():
        log.info("Edge uses its own content folder %s; will move it once Edge is closed", root)
        return {"skipped": "Xenia Edge is running"}
    shared = shared_root()
    shared.mkdir(parents=True, exist_ok=True)
    counts = {"moved": 0, "same": 0, "kept_aside": 0}
    conflicts = P.BACKUP_DIR / f"edge-content-{time.strftime('%Y%m%d-%H%M%S')}"
    n = 1
    while conflicts.exists():
        n += 1
        conflicts = conflicts.with_name(f"edge-content-{time.strftime('%Y%m%d-%H%M%S')}-{n}")
    if root.is_dir() and not root.is_symlink():
        _merge(root, shared, conflicts, counts)
    data = tomlio.load(toml)
    tomlio.set_path(data, "Storage.content_root", str(shared))
    tomlio.save(toml, data)
    if root.is_dir() and not any(root.iterdir()):
        try:
            root.rmdir()
        except OSError:
            pass
    result = {"from": str(root), "to": str(shared), "config": str(toml), **counts,
              "kept_aside_in": str(conflicts) if counts["kept_aside"] else ""}
    log.info("Edge now uses the shared content folder: %s", result)
    return result


def unify_quietly() -> Optional[dict]:
    try:
        return unify()
    except Exception as e:  # never block start-up or a launch
        log.warning("could not move Edge's content into the shared folder: %s", e)
        return None
