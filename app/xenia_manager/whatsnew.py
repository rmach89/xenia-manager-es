"""Show what changed after an update: the CHANGELOG.md entries newer than
the version this app last showed (kept in configs/xenia-manager/seen-version)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from . import __version__, platform as P


def _changelog() -> Optional[Path]:
    here = Path(__file__).resolve().parent
    for c in (here.parent / "CHANGELOG.md", here.parent.parent / "CHANGELOG.md", here / "CHANGELOG.md"):
        if c.is_file():
            return c
    return None


def _key(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def entries() -> list[tuple[str, list[str]]]:
    """(version, lines) newest first."""
    f = _changelog()
    if not f:
        return []
    out: list[tuple[str, list[str]]] = []
    for line in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^##\s+(\d+\.\d+(?:\.\d+)?)", line)
        if m:
            out.append((m.group(1), []))
        elif out and line.strip().startswith("- "):
            out[-1][1].append(re.sub(r"\*\*(.+?)\*\*", r"\1", line.strip()[2:]))
    return out


def _seen_file() -> Path:
    return P.DATA_DIR / "seen-version"


def seen() -> Optional[str]:
    try:
        return _seen_file().read_text().strip() or None
    except OSError:
        return None


def mark_seen() -> None:
    P.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _seen_file().write_text(__version__)


def pending() -> list[tuple[str, list[str]]]:
    """Entries to show now: newer than the last version shown, up to this one.
    A first install shows nothing (there's no "before" to compare with)."""
    last = seen()
    if last is None:
        return []
    return [(v, lines) for v, lines in entries() if _key(last) < _key(v) <= _key(__version__)]
