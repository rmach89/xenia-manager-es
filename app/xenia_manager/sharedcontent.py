"""One content folder for every Xenia build.

A Xenia build started on its own (from a file manager or the desktop, not
from EmulationStation or Xenia Manager) uses its own storage root, $HOME/Xenia
or its program folder with portable.txt, and keeps a content folder there
(<storage_root>/content). Title updates, DLC and saves installed into the
shared folder (/userdata/saves/xbox360, used by HippOS's launcher, Canary and
Netplay from Xenia Manager) don't show up in it, and its gamer profiles and
saves don't show up anywhere else.

`unify()` finds every such config, for Edge, Canary and Netplay, moves the
content folder it uses into the shared one and sets Storage.content_root to
the shared folder. It also writes that setting for builds that haven't been
started on their own yet, so their first standalone start already shares.
Nothing is overwritten: when both folders hold a file at the same place with
different contents, the shared one is kept and the other copy goes to the
backups folder.
"""

from __future__ import annotations

import filecmp
import logging
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

from . import platform as P
from . import tomlio

log = logging.getLogger("xenia_manager.sharedcontent")

# build -> (config file name, program names, its program folder)
def _builds() -> dict[str, tuple[str, tuple[str, ...], Optional[Path]]]:
    emu = P.HIPPOS_EMULATORS
    edge_prog = P._hippos_edge_marker()
    return {
        "xenia-edge": ("xenia-edge.config.toml", ("xenia-edge.bin", "xenia-edge", "xenia_edge"),
                       edge_prog.parent if edge_prog.exists() else None),
        "xenia-canary": ("xenia-canary.config.toml", ("xenia_canary", "xenia-canary"),
                         emu / "xenia-canary" / "emulator" if (emu / "xenia-canary" / "emulator").is_dir() else None),
        "xenia-netplay": ("xenia-canary-netplay.config.toml", ("xenia_canary_netplay",),
                          P.netplay_paths().program if P.netplay_paths().program.is_dir() else None),
    }

_last_busy = ""

EDGE_PROCESSES = ("xenia-edge.bin", "xenia-edge", "xenia_edge")


def shared_root() -> Path:
    """The folder every build should use: Canary's from HippOS (or the default)."""
    canary = P.HIPPOS_EMULATORS / "xenia-canary" / "current" / "xenia-canary.config.toml"
    if canary.is_file():
        root = P._toml_content_root(canary, explicit_only=True)
        if root:
            return root
    return P.DEFAULT_CONTENT_ROOT


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return a == b


def standalone_configs() -> list[tuple[str, Path]]:
    """(build, config file) for each place a build started on its own keeps,
    or will keep, its config. Files may not exist yet."""
    if P.detect_os() != "hippos":
        return []
    out: list[tuple[str, Path]] = []
    users = [d for d in P._user_xenia_dirs() if d.is_dir()]
    for build, (name, _procs, prog) in _builds().items():
        if prog is None:
            continue                                      # not installed
        places: list[Path] = []
        logged = P.edge_log_roots(prog / "x").get("storage")
        if logged:
            places.append(logged)
        if (prog / "portable.txt").exists():
            places.append(prog)
        places += users
        for d in places:
            cfg = d / name
            if not any(_same(cfg, c) for _, c in out):
                out.append((build, cfg))
    return out


def edge_root() -> Optional[tuple[Path, Path]]:
    """(Edge's config, the content folder it uses) when that isn't the shared one."""
    shared = shared_root()
    for build, cfg in standalone_configs():
        if build == "xenia-edge" and cfg.is_file():
            root = P._toml_content_root(cfg)
            if root and not _same(root, shared):
                return cfg, root
    return None


def running(build: str) -> bool:
    for name in _builds()[build][1]:
        try:
            # Linux keeps only the first 15 characters of a process name
            if subprocess.run(["pgrep", "-x", name[:15]], capture_output=True, timeout=5).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def edge_running() -> bool:
    return running("xenia-edge")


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
    """Move every standalone build's own content into the shared folder and
    point its config there.

    Returns what was done, or None when there was nothing to do. A build that
    is running is skipped (and retried next time), since Xenia rewrites its
    config when it exits.
    """
    shared = shared_root()
    todo = []
    for build, cfg in standalone_configs():
        if cfg.is_file():
            try:
                explicit = P._toml_content_root(cfg, explicit_only=True)
            except Exception:
                continue
            if explicit and _same(explicit, shared):
                continue
            todo.append((build, cfg, P._toml_content_root(cfg)))
        elif cfg.parent.is_dir():
            todo.append((build, cfg, None))               # not started on its own yet: set it up ahead
    if not todo:
        return None
    busy = sorted({b for b, _, _ in todo if running_check(b)})
    global _last_busy
    if busy:
        labels = ", ".join(P.variant(b).label for b in busy)
        if labels != _last_busy:                          # the watcher checks often: say it once
            log.info("%s running; its content folder will be moved once it's closed", labels)
        _last_busy = labels
        todo = [t for t in todo if t[0] not in busy]
    counts = {"moved": 0, "same": 0, "kept_aside": 0}
    conflicts = P.BACKUP_DIR / f"edge-content-{time.strftime('%Y%m%d-%H%M%S')}"
    n = 1
    while conflicts.exists():
        n += 1
        conflicts = conflicts.with_name(f"edge-content-{time.strftime('%Y%m%d-%H%M%S')}-{n}")
    moved_from: list[str] = []
    configs: list[str] = []
    for build, cfg, root in todo:
        if root is not None and root.is_dir() and not root.is_symlink() and not _same(root, shared):
            before = counts["moved"] + counts["same"] + counts["kept_aside"]
            shared.mkdir(parents=True, exist_ok=True)
            _merge(root, shared, conflicts, counts)
            if counts["moved"] + counts["same"] + counts["kept_aside"] > before:
                moved_from.append(str(root))
            if not any(root.iterdir()):
                try:
                    root.rmdir()
                except OSError:
                    pass
        data = tomlio.load(cfg) if cfg.is_file() else {}
        tomlio.set_path(data, "Storage.content_root", str(shared))
        tomlio.save(cfg, data)
        configs.append(str(cfg))
    result = {"to": str(shared), "from": ", ".join(moved_from), "configs": configs, **counts,
              "kept_aside_in": str(conflicts) if counts["kept_aside"] else ""}
    if busy:
        result["skipped"] = ", ".join(P.variant(b).label for b in busy) + " running"
    if configs:
        log.info("content folders shared: %s", result)
    return result


def running_check(build: str) -> bool:
    return edge_running() if build == "xenia-edge" else running(build)


def unify_quietly() -> Optional[dict]:
    try:
        return unify()
    except Exception as e:  # never block start-up or a launch
        log.warning("could not move Edge's content into the shared folder: %s", e)
        return None
