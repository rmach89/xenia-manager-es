"""DLC and title update management.

Xenia loads packages straight from its content folder:
    <content_root>/0000000000000000/<TitleID>/<ContentType>/<package>
(00000002 = DLC, 000B0000 = title update). Packages can stay as single STFS
files; extracted folders work too. Switched-off items are moved to
DATA_DIR/disabled-content so Xenia no longer sees them.
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import platform as P
from . import xbox


log = logging.getLogger(__name__)


@dataclass
class ContentItem:
    title_id: str
    content_type: int
    path: Path
    enabled: bool
    display_name: str
    version: int = 0

    @property
    def type_hex(self) -> str:
        return f"{self.content_type:08X}"

    @property
    def label(self) -> str:
        name = self.display_name or self.path.name
        return name if self.enabled else f"{name}  (off)"


def _active_dir(title_id: str, ctype: int) -> Path:
    return P.content_root() / P.SHARED_XUID / title_id.upper() / f"{ctype:08X}"


def _disabled_dir(title_id: str, ctype: int) -> Path:
    return P.DISABLED_CONTENT_DIR / title_id.upper() / f"{ctype:08X}"


def _describe(path: Path) -> tuple[str, int]:
    target = path
    if path.is_dir():
        # extracted package: name comes from the matching header if Xenia wrote one
        return path.name, 0
    info = xbox.read_stfs(target)
    if info:
        return info.display_name or path.name, info.version
    return path.name, 0


def package_files(path: Path) -> list[tuple[str, int]]:
    """(path inside, size in bytes) for each file in a package, or in an
    already unpacked one (a folder). Folders end in "/" with size -1."""
    out: list[tuple[str, int]] = []
    if path.is_dir():
        for dirpath, dirnames, files in os.walk(path):
            dirnames.sort()
            for d in dirnames:
                out.append((os.path.relpath(os.path.join(dirpath, d), path) + "/", -1))
            for f in files:
                full = os.path.join(dirpath, f)
                try:
                    out.append((os.path.relpath(full, path), os.path.getsize(full)))
                except OSError:
                    continue
        return sorted(out, key=lambda e: e[0].lower())
    with xbox.Stfs(path) as pkg:
        entries = pkg.entries()
    def full(i: int, depth: int = 0) -> str:
        e = entries[i]
        par = e["parent"]
        if par == 0xFFFF or par >= len(entries) or depth > 64:
            return e["name"]
        return full(par, depth + 1) + "/" + e["name"]
    for i, e in enumerate(entries):
        out.append((full(i) + ("/" if e["dir"] else ""), -1 if e["dir"] else e["size"]))
    return sorted(out, key=lambda e: e[0].lower())


def list_items(title_id: str, ctype: int) -> list[ContentItem]:
    items: list[ContentItem] = []
    for enabled, base in ((True, _active_dir(title_id, ctype)), (False, _disabled_dir(title_id, ctype))):
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if entry.name.startswith("."):
                continue
            name, ver = _describe(entry)
            items.append(ContentItem(title_id, ctype, entry, enabled, name, ver))
    return items


def _unique(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, i = dest.name, 2
    while (dest.parent / f"{stem}.{i}").exists():
        i += 1
    return dest.parent / f"{stem}.{i}"


def _copy(src: Path, dest: Path, progress: Optional[Callable[[int, int], None]] = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dest)
        return
    total = src.stat().st_size
    done = 0
    tmp = dest.with_name(dest.name + ".part")
    with open(src, "rb") as fi, open(tmp, "wb") as fo:
        while True:
            buf = fi.read(4 * 1024 * 1024)
            if not buf:
                break
            fo.write(buf)
            done += len(buf)
            if progress:
                progress(done, total)
    os.replace(tmp, dest)


def _link(src: Path, dest: Path) -> bool:
    """Hard-link src (a file, or every file of an extracted update folder) to
    dest, so the package is in both places without taking space twice. False
    (and nothing left at dest) where hard links can't be made: another drive,
    or a drive format without them (exFAT)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        if src.is_dir():
            shutil.copytree(src, dest, copy_function=os.link)
        else:
            os.link(src, dest)
        return True
    except OSError as e:
        log.info("hard link %s -> %s not possible (%s); copying", src, dest, e)
        if dest.is_dir() and not dest.is_symlink():
            shutil.rmtree(dest, ignore_errors=True)
        else:
            dest.unlink(missing_ok=True)
        return False


def _file_ids(path: Path) -> set[tuple[int, int]]:
    """(device, inode) of a package file, or of every file of a package folder."""
    out = set()
    try:
        if path.is_dir():
            for f in path.rglob("*"):
                if f.is_file():
                    st = f.stat()
                    out.add((st.st_dev, st.st_ino))
        else:
            st = path.stat()
            out.add((st.st_dev, st.st_ino))
    except OSError:
        pass
    return out


def installed_ids(title_id: Optional[str] = None) -> set[tuple[int, int]]:
    """(device, inode) of every installed package file (switched on or off):
    drop-folder files linked into Xenia have the same ones."""
    out: set[tuple[int, int]] = set()
    for base in (P.content_root() / P.SHARED_XUID, P.DISABLED_CONTENT_DIR):
        root = base / title_id.upper() if title_id else base
        if not root.is_dir():
            continue
        for f in root.rglob("*"):
            try:
                if f.is_file():
                    st = f.stat()
                    out.add((st.st_dev, st.st_ino))
            except OSError:
                continue
    return out


def install(package: Path, move: bool = False, progress=None,
            game_path: Optional[str | Path] = None, link: bool = False) -> ContentItem:
    """Install a DLC or title update package. Returns the installed item.

    Installing a title update switches off any other active update for that
    game, because Xenia should only see one at a time - unless `game_path` is
    given, the new update doesn't match that game and an installed one does:
    then the new one is installed switched off.

    link=True (the drop folder): the package stays where it is and is
    hard-linked into Xenia, or copied where a link isn't possible. Packages are
    never moved out of the drop folder.
    """
    info = xbox.read_stfs(package)
    if info is None:
        raise ValueError(f"{package.name} is not an Xbox 360 content package (CON/LIVE/PIRS).")
    if info.content_type not in (xbox.TYPE_DLC, xbox.TYPE_TU):
        raise ValueError(f"{package.name} is a {info.type_label}, not DLC or a title update.")
    enable = True
    if info.content_type == xbox.TYPE_TU:
        existing = list_items(info.title_id, xbox.TYPE_TU)
        if game_path is not None and matches_game(package, game_path) is False \
                and any(matches_game(o.path, game_path) for o in existing):
            enable = False
        else:
            for other in existing:
                if other.enabled:
                    set_enabled(other, False)
    base = _active_dir if enable else _disabled_dir
    dest = _unique(base(info.title_id, info.content_type) / package.name)
    if link:
        if not _link(package, dest):
            _copy(package, dest, progress)
    elif move:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(package), str(dest))
    else:
        _copy(package, dest, progress)
    return ContentItem(info.title_id, info.content_type, dest, enable, info.display_name or dest.name, info.version)


def set_enabled(item: ContentItem, enabled: bool) -> ContentItem:
    if item.enabled == enabled:
        return item
    if enabled and item.content_type == xbox.TYPE_TU:
        for other in list_items(item.title_id, xbox.TYPE_TU):
            if other.enabled:
                set_enabled(other, False)
    base = _active_dir if enabled else _disabled_dir
    dest = _unique(base(item.title_id, item.content_type) / item.path.name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(item.path), str(dest))
    return ContentItem(item.title_id, item.content_type, dest, enabled, item.display_name, item.version)


def remove(item: ContentItem) -> None:
    if item.path.is_dir():
        shutil.rmtree(item.path)
    else:
        item.path.unlink(missing_ok=True)


def inbox(title_id: Optional[str] = None, folder: Optional[Path] = None,
          max_depth: Optional[int] = None) -> list[tuple[Path, xbox.StfsInfo]]:
    """DLC and title update packages waiting in the drop folder (or any
    folder, e.g. a USB drive, searched at most `max_depth` folders down).
    In the drop folder, packages already installed (linked into Xenia) aren't
    waiting; the old drop folder (/userdata/xbox360-content) is read too."""
    if folder is None:
        found = []
        done = installed_ids(title_id)
        for f in (P.INBOX_DIR, P.OLD_INBOX_DIR):
            for p, info in _scan(f, title_id, None):
                ids = _file_ids(p)
                if not ids or not ids <= done:
                    found.append((p, info))
        return found
    return _scan(folder, title_id, max_depth)


def _scan(folder: Path, title_id: Optional[str], max_depth: Optional[int]) -> list[tuple[Path, xbox.StfsInfo]]:
    found: list[tuple[Path, xbox.StfsInfo]] = []
    if not folder.is_dir():
        return found
    top = len(folder.parts)
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in USB_SKIP]
        if max_depth is not None and len(Path(dirpath).parts) - top >= max_depth:
            dirnames[:] = []
        for f in filenames:
            p = Path(dirpath) / f
            info = xbox.read_stfs(p)
            if info and info.content_type in (xbox.TYPE_DLC, xbox.TYPE_TU):
                if title_id is None or info.title_id == title_id.upper():
                    found.append((p, info))
    return found


# folders on a USB drive that never hold Xbox 360 packages worth offering
USB_SKIP = {"System Volume Information", "$RECYCLE.BIN", "lost+found", "xenia-manager-exports"}


def usb_packages(drive: Path, title_id: Optional[str] = None) -> list[tuple[Path, xbox.StfsInfo]]:
    """Title updates and DLC on a USB drive (6 folders deep at most, which
    covers Content/0000000000000000/<TitleID>/000B0000/<file> layouts)."""
    return _scan(drive, title_id, 6)


INBOX_README = """Xenia Manager drop folder
-------------------------
Put Xbox 360 title updates in "updates" and DLC in "dlc" (sub-folders are
fine; a package in the other folder still works). Then open Xenia Manager >
"Install from drop folder", or a game's "Title updates" / "DLC" page.

Installing never moves or changes your files here: they are hard-linked into
Xenia (no extra space), or copied where that isn't possible. A file deleted
here stays installed; remove it in Xenia Manager to free its space.
"""


def prepare_inbox() -> None:
    """Create the drop folder (updates/, dlc/) with its README."""
    for d in (P.INBOX_UPDATES, P.INBOX_DLC):
        d.mkdir(parents=True, exist_ok=True)
    readme = P.INBOX_DIR / "README.txt"
    if not readme.exists():
        readme.write_text(INBOX_README)
    remove_old_inbox()


def remove_old_inbox() -> bool:
    """Remove the drop folder used before 1.16.12 (/userdata/xbox360-content)
    when it holds nothing but Xenia Manager's own README and empty folders.
    With any other file in it, it is left exactly as it is. True if removed."""
    old = P.OLD_INBOX_DIR
    if old.is_symlink() or not old.is_dir():
        return False
    readme = old / "README.txt"
    try:
        dirs = []
        for dirpath, dirnames, filenames in os.walk(old):
            here = Path(dirpath)
            dirs.append(here)
            if any((here / d).is_symlink() for d in dirnames):
                return False
            for f in filenames:
                if here / f != readme or readme.is_symlink() \
                        or not readme.read_text(errors="replace").startswith("Xenia Manager drop folder"):
                    return False
        readme.unlink(missing_ok=True)
        for d in reversed(dirs):
            d.rmdir()               # only ever removes empty folders
    except OSError as e:
        log.info("old drop folder %s not removed: %s", old, e)
        return False
    log.info("removed the empty old drop folder %s", old)
    return True


# ---- does a title update match the installed game? --------------------------------

_digest_cache: dict[tuple[str, int, int], Optional[str]] = {}


def game_digest(game_path: str | Path) -> Optional[str]:
    """Signature digest of the installed game (cached per file version)."""
    p = Path(game_path)
    try:
        st = p.stat()
        key = (str(p), st.st_size, int(st.st_mtime))
    except OSError:
        return None
    if key not in _digest_cache:
        _digest_cache[key] = xbox.game_signature_digest(p)
    return _digest_cache[key]


def update_target(path: Path) -> Optional[str]:
    """Which game version (signature digest) a title update is for."""
    if path.is_dir():                     # extracted update
        xexp = next((f for f in path.iterdir() if f.suffix.lower() == ".xexp"), None)
        if xexp is None:
            return None
        try:
            return xbox.xexp_source_digest(xexp.read_bytes()[:0x40000])
        except OSError:
            return None
    return xbox.title_update_target(path)


def matches_game(update: Path, game_path: str | Path) -> Optional[bool]:
    """True/False when both sides could be read; None when we can't tell
    (e.g. Games on Demand or .zar games, damaged packages)."""
    want = update_target(update)
    have = game_digest(game_path)
    if want is None or have is None:
        return None
    return want == have

