"""Games on more than one disc.

Each disc is its own file, so EmulationStation lists them separately. Xenia
Manager shows them as one game (they share a Title ID, so settings, patches,
title updates, saves and play time were shared already), asks which disc to
start, and writes EmulationStation's per-game options for every disc.

Which disc a file is comes from its executable (disc n of m in the XEX
execution info, also in a Games on Demand header), else from its name
("Disc 2", "CD2", "Disk 2"). A .xbox360 playlist may list the discs one per
line; the host launchers start the first.

Swapping discs while playing is up to Xenia: when a game asks for the next
disc, Canary and Netplay open a file picker and Edge shows its own list of the
game's discs. Xenia Manager adds every disc to that list (Edge's
library/<TitleID>/<version>/game.toml), so it can be picked with a controller.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from . import platform as P
from . import tomlio, xbox

_NAME_DISC = re.compile(r"[\s._\-(\[]*(?<![A-Za-z])(?:disc|disk|cd|dvd)[\s._\-]*(\d{1,2})(?!\d)(?:\s*(?:of|/)\s*(\d{1,2}))?[\s)\]]*",
                        re.IGNORECASE)


@dataclass
class Disc:
    path: str
    number: int
    count: int = 0
    media_id: str = ""
    version: int = 0

    @property
    def label(self) -> str:
        return f"Disc {self.number}"

    @property
    def rom_name(self) -> str:
        return Path(self.path).name

    def to_json(self) -> dict:
        return {"path": self.path, "number": self.number, "count": self.count,
                "media_id": self.media_id, "version": self.version}

    @staticmethod
    def from_json(d: dict) -> "Disc":
        return Disc(d["path"], int(d.get("number", 0)), int(d.get("count", 0)),
                    d.get("media_id", ""), int(d.get("version", 0)))


def from_name(name: str) -> tuple[int, int]:
    """(disc number, count) from a file name, (0, 0) when it doesn't say."""
    m = _NAME_DISC.search(Path(name).stem if "." in name else name)
    if not m:
        return 0, 0
    return int(m.group(1)), int(m.group(2) or 0)


def strip_disc(name: str) -> str:
    """'Lost Odyssey (Disc 1)' -> 'Lost Odyssey'."""
    out = _NAME_DISC.sub(" ", name).strip(" -_.")
    out = re.sub(r"\(\s*\)|\[\s*\]", "", out)
    return re.sub(r"\s{2,}", " ", out).strip() or name


def info(path: Path) -> dict:
    """What to remember about a file: disc number and count, media ID, version."""
    ex = xbox.exec_info(path)
    num, cnt = (ex.disc_number, ex.disc_count) if ex else (0, 0)
    if not num or (cnt <= 1 and from_name(path.name)[0] > 1):
        # executables of some sets all say disc 1 of 1: trust the file name then
        n2, c2 = from_name(path.name)
        if n2:
            num, cnt = n2, max(cnt, c2, n2)
    return {"disc": num, "discs": cnt, "media": ex.media_id if ex else "",
            "ver": ex.version if ex else 0}


def playlist_paths(path: Path) -> list[Path]:
    """The files a .xbox360 playlist names, in order (only those that exist)."""
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    out = []
    for ln in lines:
        ln = ln.strip().lstrip("/")
        if ln and not ln.startswith("#"):
            p = path.parent / ln
            if p.exists():
                out.append(p)
    return out


# ---- grouping -------------------------------------------------------------------------
def group(games: list, meta: dict[str, dict]) -> list:
    """Merge the discs of one game into a single entry. `meta` is the library
    cache ({path: {"disc", "discs", "media", "ver", ...}})."""
    from .library import Game
    by_tid: dict[str, list] = {}
    for g in games:
        if g.title_id:
            by_tid.setdefault(g.title_id, []).append(g)
    merged_away: set[int] = set()
    replace: dict[int, Game] = {}
    for tid, gs in by_tid.items():
        discs: dict[int, Disc] = {}
        owner = None            # the entry that stands for the set
        members = []
        for g in gs:
            m = meta.get(g.path, {})
            if g.path.lower().endswith(".xbox360"):
                listed = playlist_paths(Path(g.path))
                if len(listed) > 1:
                    owner = owner or g
                    members.append(g)
                    for n, lp in enumerate(listed, 1):
                        lm = meta.get(str(lp)) or info(lp)
                        num = lm.get("disc") or n
                        discs.setdefault(num, Disc(str(lp), num, lm.get("discs") or len(listed),
                                                   lm.get("media", ""), lm.get("ver", 0)))
                    continue
            num = m.get("disc", 0)
            if num:
                if num in discs and discs[num].path != g.path:
                    continue            # e.g. another region's copy of the same disc: keep it apart
                discs[num] = Disc(g.path, num, m.get("discs", 0), m.get("media", ""), m.get("ver", 0))
                members.append(g)
        if len(discs) < 2:          # e.g. one disc, or two regions' copies of disc 1
            continue
        ordered = [discs[k] for k in sorted(discs)]
        if owner is None:
            owner = next(g for g in members if g.path == ordered[0].path) if any(
                g.path == ordered[0].path for g in members) else members[0]
        count = max([d.count for d in ordered] + [len(ordered)])
        for d in ordered:
            d.count = count
        name = owner.name if owner.path.lower().endswith(".xbox360") else strip_disc(owner.name)
        image = owner.image or next((g.image for g in members if g.image), None)
        replace[id(owner)] = Game(owner.path, name, tid, image, owner.kind,
                                  {**owner.extra, "discs": [d.to_json() for d in ordered]})
        for g in members:
            if g is not owner and any(d.path == g.path for d in ordered):
                merged_away.add(id(g))
    return [replace.get(id(g), g) for g in games if id(g) not in merged_away]


def of(game) -> list[Disc]:
    return [Disc.from_json(d) for d in (game.extra or {}).get("discs", [])]


# ---- the other discs of a file (for EmulationStation's per-game options) ---------------
def siblings(rom_name: Optional[str]) -> list[str]:
    """File names of the other discs of the game this file belongs to."""
    if not rom_name:
        return []
    try:
        cache = json.loads((P.DATA_DIR / "library.json").read_text())
    except (OSError, ValueError):
        return []
    mine = [(p, c) for p, c in cache.items() if Path(p).name == rom_name]
    if not mine:
        return []
    path, me = mine[0]
    sets = me.get("set") or []
    return [Path(p).name for p in sets if Path(p).name != rom_name]


def set_for(path: str | Path) -> list[Disc]:
    """All discs of the game a file belongs to (from the last library scan)."""
    try:
        cache = json.loads((P.DATA_DIR / "library.json").read_text())
    except (OSError, ValueError):
        return []
    me = cache.get(str(path))
    if not me or not me.get("set"):
        return []
    out = []
    for p in me["set"]:
        c = cache.get(p, {})
        out.append(Disc(p, int(c.get("disc", 0)), int(c.get("discs", 0)), c.get("media", ""),
                        int(c.get("ver", 0))))
    return sorted(out, key=lambda d: d.number)


# ---- Xenia Edge's list of a game's discs ---------------------------------------------
def _edge_library_roots() -> list[Path]:
    roots = []
    v = P.variant("xenia-edge")
    if v:
        roots.append(v.toml.parent / "library")
        m = v.installed_marker
        roots.append((m if m.is_dir() else m.parent) / "library")
    for d in P._user_xenia_dirs():
        roots.append(d / "library")
    seen, out = set(), []
    for r in roots:
        if str(r) not in seen:
            seen.add(str(r))
            out.append(r)
    return out


def _toml_value(v) -> str:
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{tomlio._key(k)} = {_toml_value(x)}" for k, x in v.items()) + " }"
    if isinstance(v, list):
        return "[ " + ", ".join(_toml_value(x) for x in v) + " ]" if v else "[]"
    return tomlio._value(v)


def _dump_flat(data: dict) -> str:
    """Top-level keys (game.toml has no sections), arrays of inline tables
    one per line, like Xenia Edge writes it."""
    lines = []
    for k, v in data.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            lines.append(f"{tomlio._key(k)} = [")
            lines += [f"    {_toml_value(x)}," for x in v]
            lines.append("]")
        else:
            lines.append(f"{tomlio._key(k)} = {_toml_value(v)}")
    return "\n".join(lines) + "\n"


def edge_add_discs(title_id: str, discs: Iterable[Disc]) -> int:
    """Add the discs Edge doesn't know yet to its library entries for the game
    (only entries Edge made itself, i.e. after it ran the game once). Returns
    how many paths were added."""
    discs = [d for d in discs if d.number]
    if len(discs) < 2:
        return 0
    added = 0
    for root in _edge_library_roots():
        tdir = root / title_id.upper()
        if not tdir.is_dir():
            continue
        for gt in sorted(tdir.glob("*/game.toml")):
            try:
                data = tomllib.loads(gt.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            paths = data.get("paths")
            if not isinstance(paths, list) or str(data.get("title_id", "")).upper() != title_id.upper():
                continue
            known = set()
            for p in paths:
                if isinstance(p, dict) and p.get("path"):
                    known.add(os.path.realpath(str(p["path"])))
            new = 0
            for d in discs:
                if os.path.realpath(d.path) in known:
                    continue
                entry = {"disc": d.number}
                if d.media_id:
                    entry["media_id"] = d.media_id
                entry["path"] = d.path
                paths.append(entry)
                new += 1
            if new:
                tmp = gt.with_name("game.toml.xm-tmp")
                tmp.write_text(_dump_flat(data), encoding="utf-8")
                os.replace(tmp, gt)
                added += new
    return added
