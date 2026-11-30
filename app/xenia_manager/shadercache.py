"""A game's shader cache, in every Xenia build.

Xenia keeps compiled shaders per game under <cache_root>/shaders/:
  shareable/<TitleID>.xsh, shareable/<TitleID>.*.xpso   (shader_storage.h,
  local/<TitleID>.vk.bin                                  pipeline caches)
cache_root is [Storage] cache_root from the build's config (relative to the
config's folder), or <storage_root>/cache_host when that's empty. HippOS's
launchers point it at /userdata/cache/xenia.

Clearing it makes Xenia rebuild the shaders the next time the game runs:
slower to start for a while, and a common fix for graphics glitches after a
Xenia update or a graphics setting change.
"""

from __future__ import annotations

from pathlib import Path

from . import platform as P
from . import tomlio


def cache_roots() -> list[Path]:
    """Every cache folder any Xenia build on this system uses."""
    from . import autologin
    out: list[Path] = []

    def add(p: Path) -> None:
        if p not in out:
            out.append(p)

    for cfg in autologin.configs():
        try:
            root = str(tomlio.get_path(tomlio.load(cfg), "Storage.cache_root", "") or "")
        except Exception:
            root = ""
        if root:
            r = Path(root)
            add(r if r.is_absolute() else cfg.parent / r)
        else:
            add(cfg.parent / "cache_host")
    if P.detect_os() == "hippos":
        add(P.USERDATA / "cache" / "xenia")
    return [r for r in out if (r / "shaders").is_dir()]


def files(title_id: str) -> list[Path]:
    tid = title_id.upper()
    out: list[Path] = []
    for root in cache_roots():
        for f in (root / "shaders").rglob(f"{tid}*"):
            if f.is_file() and f.name.upper().startswith(tid + ".") and f not in out:
                out.append(f)
    return out


def size(title_id: str) -> int:
    total = 0
    for f in files(title_id):
        try:
            total += f.stat().st_size
        except OSError:
            pass
    return total


def clear(title_id: str) -> int:
    """Delete the game's shader cache everywhere. Returns files removed."""
    n = 0
    for f in files(title_id):
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    return n


def label(nbytes: int) -> str:
    if nbytes <= 0:
        return "Empty"
    for unit, div in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if nbytes >= div:
            return f"{nbytes / div:.1f} {unit}"
    return f"{nbytes} B"
