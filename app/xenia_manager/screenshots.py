"""Screenshots Xenia saved for a game.

Every build (Canary, Edge, Netplay) saves them next to its program:
<program folder>/screenshots/<TitleID>/<TitleID> - <YYYY-MM-DDTHH-MM-SS>.png
(emulator_window.cc, GetExecutableFolder()).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import platform as P

_STAMP = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2})-(\d{2})-(\d{2})")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp"}


@dataclass
class Shot:
    path: Path
    taken: datetime
    build: str            # which emulator's folder it was in

    @property
    def label(self) -> str:
        return self.taken.strftime("%Y-%m-%d %H:%M:%S")


def program_dirs() -> list[tuple[str, Path]]:
    """(build name, folder) for each place a build may keep its screenshots."""
    out: list[tuple[str, Path]] = []
    for v in P.variants():
        m = v.installed_marker
        cands = [m] if m.is_dir() else [m.parent]
        cands.append(v.toml.parent)          # Wine builds: the .exe sits beside its config
        for c in cands:
            out.append((v.label, c))
    n = P.netplay_paths()
    out.append(("Xenia Netplay", n.program))
    for d in P._user_xenia_dirs():
        out.append(("Xenia", d))
    seen: set[str] = set()
    uniq = []
    for label, d in out:
        key = str(d)
        if key not in seen:
            seen.add(key)
            uniq.append((label, d))
    return uniq


def _taken(path: Path) -> datetime:
    m = _STAMP.search(path.stem)
    if m:
        try:
            return datetime(*(int(x) for x in m.groups()))
        except ValueError:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime)


def for_game(title_id: str) -> list[Shot]:
    """Newest first."""
    tid = title_id.upper()
    shots: dict[Path, Shot] = {}
    for label, d in program_dirs():
        folder = d / "screenshots" / tid
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if f.suffix.lower() in IMAGE_EXT and f.is_file():
                real = f.resolve()
                if real not in shots:
                    try:
                        shots[real] = Shot(f, _taken(f), label)
                    except OSError:
                        continue
    return sorted(shots.values(), key=lambda s: s.taken, reverse=True)


def count(title_id: Optional[str]) -> int:
    return len(for_game(title_id)) if title_id else 0


def delete(shot: Shot) -> None:
    shot.path.unlink(missing_ok=True)
