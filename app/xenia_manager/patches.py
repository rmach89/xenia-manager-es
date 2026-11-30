"""Xenia game patches (the community *.patch.toml files).

Patch files are edited as text so their layout and comments survive; only
`is_enabled = ...` and `value = ...` lines change. The chosen patches for each
game are kept in its profile and written into the emulator's patches folder at
launch time, because both host launchers may re-sync that folder.

Changed values are kept in the game's profile too (by patch name and
address), so downloading newer patches never loses them: at launch the file
is copied fresh and the values written over it. Patches you add yourself go
in a file of your own per game, "<TitleID> - My patches.patch.toml" in
configs/xenia-manager/patches-user. Xenia only uses a patch file whose hash
matches the game, so that file borrows the hashes from the game's community
patch file.
"""

from __future__ import annotations

import io
import re
import shutil
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import platform as P

PATCHES_ZIP = "https://github.com/xenia-canary/game-patches/archive/refs/heads/main.zip"
_ASSIGN = re.compile(r'^(\s*)([A-Za-z_]+)\s*=\s*(.*?)\s*$')


# value types Xenia understands (patch_db.h)
INT_TYPES = ("be8", "be16", "be32", "be64")
FLOAT_TYPES = ("f32", "f64")
TEXT_TYPES = ("string", "u16string", "array")
TYPES = INT_TYPES + FLOAT_TYPES + TEXT_TYPES
_BITS = {"be8": 8, "be16": 16, "be32": 32, "be64": 64}
TYPE_HELP = {
    "be8": "1 byte, e.g. 0x01", "be16": "2 bytes, e.g. 0x3F80", "be32": "4 bytes, e.g. 0x60000000",
    "be64": "8 bytes", "f32": "decimal number, e.g. 60.0", "f64": "decimal number (double)",
    "string": "text", "u16string": "text (UTF-16)", "array": "hex bytes, e.g. 0x60000000",
}
USER_FILE_SUFFIX = " - My patches.patch.toml"


@dataclass
class Command:
    """One [[patch.<type>]] entry: write `value` at `address`."""
    type: str
    address: str = ""       # as written, e.g. 0x82000000
    value: str = ""         # TOML literal as written, e.g. 0x60000000, 60.0, "text"
    value_line: int = -1
    header_line: int = -1

    @property
    def key(self) -> str:
        return address_key(self.address)

    @property
    def shown(self) -> str:
        return _unquote(self.value) if self.type in TEXT_TYPES else self.value


@dataclass
class Patch:
    name: str
    desc: str = ""
    author: str = ""
    enabled: bool = False
    line: int = -1          # index of the is_enabled line (-1 if absent)
    header_line: int = -1   # index of the [[patch]] line
    commands: list[Command] = field(default_factory=list)


@dataclass
class PatchFile:
    path: Path
    title_id: str
    title_name: str
    patches: list[Patch] = field(default_factory=list)
    hashes: list[str] = field(default_factory=list)

    @property
    def is_user(self) -> bool:
        return self.path.parent == P.USER_PATCH_DIR


def address_key(address: str) -> str:
    try:
        return f"0x{int(address.strip(), 0):08X}"
    except ValueError:
        return address.strip().lower()


def _strip_comment(v: str) -> str:
    """A TOML value without a trailing # comment (a # inside quotes stays)."""
    v = v.strip()
    if v[:1] in "\"'":
        q = v[0]
        i = 1
        while i < len(v):
            if v[i] == "\\" and q == '"':
                i += 2
                continue
            if v[i] == q:
                return v[:i + 1]
            i += 1
        return v
    return v.split("#", 1)[0].strip()


def _unquote(v: str) -> str:
    v = _strip_comment(v)
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        inner = v[1:-1]
        if v[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner
    return v


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def format_value(ctype: str, text: str) -> str:
    """Check what was typed for a value of this type; return it as a TOML
    literal. Raises ValueError with a message for the user."""
    t = text.strip()
    if ctype in INT_TYPES:
        try:
            n = int(t, 0)
        except ValueError:
            raise ValueError("Type a whole number, e.g. 0x60000000 or 1.") from None
        bits = _BITS[ctype]
        if n < 0:
            n += 1 << bits
        if not 0 <= n < (1 << bits):
            raise ValueError(f"Too big for {ctype} ({bits // 8} byte(s)).")
        return f"0x{n:0{bits // 4}X}" if bits >= 16 else f"0x{n:02X}"
    if ctype in FLOAT_TYPES:
        try:
            f = float(t)
        except ValueError:
            raise ValueError("Type a number, e.g. 60.0") from None
        r = repr(f)
        return r if ("." in r or "e" in r or "n" in r) else r + ".0"
    if ctype == "array":
        h = t[2:] if t.lower().startswith("0x") else t
        h = h.replace(" ", "")
        if not h or any(c not in "0123456789abcdefABCDEF" for c in h):
            raise ValueError("Type hex bytes, e.g. 0x60000000")
        return _quote("0x" + h.upper())
    if ctype in ("string", "u16string"):
        return _quote(text)
    raise ValueError(f"Unknown type {ctype}.")


def format_address(text: str) -> str:
    try:
        n = int(text.strip(), 16 if not text.strip().lower().startswith("0x") else 0)
    except ValueError:
        raise ValueError("Type the address in hex, e.g. 0x82000000") from None
    if not 0 <= n <= 0xFFFFFFFF:
        raise ValueError("Addresses are 8 hex digits, e.g. 0x82000000")
    return f"0x{n:08X}"


def parse(path: Path) -> PatchFile:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    tid = path.name.split(" ", 1)[0].upper()
    pf = PatchFile(path, tid, "")
    cur: Optional[Patch] = None
    cmd: Optional[Command] = None
    in_sub = False
    in_hash = False
    for i, raw in enumerate(lines):
        s = raw.strip()
        if cur is None and (in_hash or s.startswith("hash")):
            # hash = "..."  or  hash = ["...", "..."] (maybe over several lines)
            pf.hashes += [h.upper() for h in re.findall(r'"([0-9A-Fa-f]{16})"', s.split("#", 1)[0])]
            in_hash = (in_hash or "[" in s.split("#", 1)[0]) and "]" not in s.split("#", 1)[0]
            continue
        if s == "[[patch]]":
            cur = Patch(name="", header_line=i)
            pf.patches.append(cur)
            in_sub = False
            cmd = None
            continue
        if s.startswith("["):
            in_sub = cur is not None
            cmd = None
            m = re.match(r"^\[\[patch\.([a-z0-9]+)\]\]", s)
            if cur is not None and m:
                cmd = Command(m.group(1), header_line=i)
                cur.commands.append(cmd)
            continue
        m = _ASSIGN.match(raw)
        if not m:
            continue
        key, val = m.group(2), m.group(3)
        if cur is None:
            if key == "title_name":
                pf.title_name = _unquote(val)
            elif key == "title_id":
                pf.title_id = _unquote(val).upper() or tid
            continue
        if in_sub:
            if cmd is not None and key == "address":
                cmd.address = val.split(" #", 1)[0].strip()
            elif cmd is not None and key == "value":
                cmd.value = _strip_comment(val)
                cmd.value_line = i
            continue
        if key == "name":
            cur.name = _unquote(val)
        elif key == "desc":
            cur.desc = _unquote(val)
        elif key == "author":
            cur.author = _unquote(val)
        elif key == "is_enabled":
            cur.enabled = _unquote(val).lower() == "true"
            cur.line = i
    for n, p in enumerate(pf.patches):
        if not p.name:
            p.name = f"Patch {n + 1}"
    return pf


def write_states(path: Path, states: dict[str, bool]) -> int:
    """Set is_enabled for the named patches. Returns how many lines changed."""
    pf = parse(path)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    changed = 0
    inserts: list[tuple[int, str]] = []
    for p in pf.patches:
        if p.name not in states:
            continue
        want = bool(states[p.name])
        if p.line >= 0:
            indent = re.match(r"^\s*", lines[p.line]).group(0)
            new = f"{indent}is_enabled = {'true' if want else 'false'}"
            if lines[p.line] != new:
                lines[p.line] = new
                changed += 1
        else:
            inserts.append((p.header_line + 1, f"    is_enabled = {'true' if want else 'false'}"))
            changed += 1
    for idx, text in sorted(inserts, reverse=True):
        lines.insert(idx, text)
    if changed:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changed


def write_values(path: Path, values: dict[str, dict[str, str]]) -> int:
    """Set changed values: {patch name: {address: TOML literal}}."""
    if not values:
        return 0
    pf = parse(path)
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    changed = 0
    for p in pf.patches:
        want = values.get(p.name)
        if not want:
            continue
        for c in p.commands:
            new = want.get(c.key)
            if new is None or c.value_line < 0 or c.value == new:
                continue
            indent = re.match(r"^\s*", lines[c.value_line]).group(0)
            lines[c.value_line] = f"{indent}value = {new}"
            changed += 1
    if changed:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changed


# ---- patches of your own --------------------------------------------------------------
def user_file(title_id: str) -> Path:
    return P.USER_PATCH_DIR / f"{title_id.upper()}{USER_FILE_SUFFIX}"


def game_hashes(title_id: str) -> list[str]:
    """The game's executable hashes, from its community patch files."""
    out: list[str] = []
    for pf in files_for(title_id):
        if pf.is_user:
            continue
        for h in pf.hashes:
            if h not in out:
                out.append(h)
    return out


def _new_user_file(title_id: str, title_name: str, hashes: list[str]) -> Path:
    path = user_file(title_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    hl = _quote(hashes[0]) if len(hashes) == 1 else "[" + ", ".join(_quote(h) for h in hashes) + "]"
    path.write_text(f"title_name = {_quote(title_name)}\n"
                    f"title_id = {_quote(title_id.upper())}\n"
                    f"hash = {hl}\n"
                    "# Made with Xenia Manager. Your own patches for this game.\n", encoding="utf-8")
    return path


def add_user_patch(title_id: str, title_name: str, name: str, ctype: str, address: str,
                   value: str, desc: str = "") -> Path:
    """Add a patch with one change to the game's own patch file (made if needed)."""
    path = user_file(title_id)
    if not path.is_file():
        hashes = game_hashes(title_id)
        if not hashes:
            raise ValueError("No community patch file for this game to take its hash from.")
        _new_user_file(title_id, title_name, hashes)
    if any(p.name == name for p in parse(path).patches):
        raise ValueError(f"There's already a patch called {name}.")
    block = ["", "[[patch]]", f"    name = {_quote(name)}"]
    if desc:
        block.append(f"    desc = {_quote(desc)}")
    block += ["    author = \"You\"", "    is_enabled = false", ""]
    block += _command_lines(ctype, address, value)
    text = path.read_text(encoding="utf-8").rstrip("\n") + "\n" + "\n".join(block) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def _command_lines(ctype: str, address: str, value: str) -> list[str]:
    return [f"    [[patch.{ctype}]]", f"        address = {format_address(address)}",
            f"        value = {format_value(ctype, value)}"]


def _patch_span(lines: list[str], pf: PatchFile, name: str) -> tuple[int, int]:
    """Line range [start, end) of a patch block."""
    for n, p in enumerate(pf.patches):
        if p.name == name:
            end = pf.patches[n + 1].header_line if n + 1 < len(pf.patches) else len(lines)
            while end > p.header_line + 1 and not lines[end - 1].strip():
                end -= 1
            return p.header_line, end
    raise ValueError(f"No patch called {name}.")


def add_user_command(path: Path, name: str, ctype: str, address: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    _, end = _patch_span(lines, parse(path), name)
    lines[end:end] = [""] + _command_lines(ctype, address, value)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def set_user_value(path: Path, name: str, index: int, literal: str) -> None:
    pf = parse(path)
    p = next(p for p in pf.patches if p.name == name)
    c = p.commands[index]
    lines = path.read_text(encoding="utf-8").splitlines()
    indent = re.match(r"^\s*", lines[c.value_line]).group(0)
    lines[c.value_line] = f"{indent}value = {literal}"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def remove_user_command(path: Path, name: str, index: int) -> None:
    pf = parse(path)
    p = next(p for p in pf.patches if p.name == name)
    c = p.commands[index]
    lines = path.read_text(encoding="utf-8").splitlines()
    _, end = _patch_span(lines, pf, name)
    nxt = p.commands[index + 1].header_line if index + 1 < len(p.commands) else end
    while nxt > c.header_line and not lines[nxt - 1].strip():
        nxt -= 1
    start = c.header_line
    if start > 0 and not lines[start - 1].strip():
        start -= 1
    del lines[start:nxt]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def remove_user_patch(path: Path, name: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    start, end = _patch_span(lines, parse(path), name)
    if start > 0 and not lines[start - 1].strip():
        start -= 1
    del lines[start:end]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _search_dirs() -> list[Path]:
    dirs = [P.USER_PATCH_DIR, P.PATCH_DB_DIR, P.DATA_DIR / "patches-netplay"]
    for v in P.variants():
        if v.patches_dir:
            dirs.append(v.patches_dir)
    dirs += P.shipped_patch_dirs()
    return dirs


def files_for(title_id: str) -> list[PatchFile]:
    """All known patch files for a Title ID (first source wins per file name)."""
    seen: dict[str, PatchFile] = {}
    tid = title_id.upper()
    for d in _search_dirs():
        if not d.is_dir():
            continue
        for f in sorted(d.glob(f"{tid}*.patch.toml")):
            if f.name not in seen:
                try:
                    seen[f.name] = parse(f)
                except OSError:
                    continue
    return list(seen.values())


def source_for(filename: str) -> Optional[Path]:
    for d in _search_dirs():
        p = d / filename
        if p.is_file():
            return p
    return None


def apply(variant: P.Variant, selection: dict[str, dict[str, bool]],
          values: Optional[dict[str, dict[str, dict[str, str]]]] = None) -> list[str]:
    """Write the profile's patch choices (and changed values) into the
    emulator's patches folder."""
    log: list[str] = []
    values = values or {}
    if not variant.patches_dir or not variant.initialised:
        return log
    variant.patches_dir.mkdir(parents=True, exist_ok=True)
    for filename, states in selection.items():
        target = variant.patches_dir / filename
        src = source_for(filename)
        # copy fresh when values were changed (or put back) and for your own
        # patches, so the emulator's copy never keeps old values
        fresh = src is not None and src.resolve() != target.resolve() and (
            filename in values or src.parent == P.USER_PATCH_DIR)
        if fresh or not target.is_file():
            if src is None:
                log.append(f"patch file missing: {filename}")
                continue
            shutil.copy2(src, target)
        n = write_values(target, values.get(filename, {}))
        n += write_states(target, states)
        log.append(f"{filename}: {n} change(s)")
    return log


def download(progress=None) -> int:
    """Download the latest community patches from xenia-canary/game-patches."""
    P.ensure_data_dirs()
    req = urllib.request.Request(PATCHES_ZIP, headers={"User-Agent": "xenia-manager-es"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        buf = io.BytesIO()
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            buf.write(chunk)
            if progress:
                progress(buf.tell(), total)
    count = 0
    tmp = P.PATCH_DB_DIR.with_name("patches-db.new")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    with zipfile.ZipFile(buf) as zf:
        for info in zf.infolist():
            parts = info.filename.split("/")
            if len(parts) == 3 and parts[1] == "patches" and parts[2].endswith(".patch.toml"):
                (tmp / parts[2]).write_bytes(zf.read(info))
                count += 1
    if count == 0:
        shutil.rmtree(tmp)
        raise RuntimeError("Download did not contain any patches.")
    if P.PATCH_DB_DIR.exists():
        shutil.rmtree(P.PATCH_DB_DIR)
    tmp.rename(P.PATCH_DB_DIR)
    return count
