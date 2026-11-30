"""Reading Title IDs and metadata from Xbox 360 files.

Written from public format documentation (Free60 wiki: STFS, XEX2, XDVDFS).
No code is taken from other projects.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Optional

SECTOR = 2048
XDVDFS_MAGIC = b"MICROSOFT*XBOX*MEDIA"
# Game partition offsets: rebuilt/plain, XGD2, XGD3, XGD1
ISO_PARTITIONS = (0x0, 0xFD90000, 0x2080000, 0x18300000)
STFS_MAGICS = (b"CON ", b"LIVE", b"PIRS")

CONTENT_TYPES = {
    0x00000001: "Saved game",
    0x00000002: "DLC",
    0x00000003: "Publisher content",
    0x00004000: "Installed game",
    0x00007000: "Games on Demand",
    0x00080000: "Game demo",
    0x000B0000: "Title update",
    0x000D0000: "Arcade title",
    0x00009000: "Avatar item",
    0x00020000: "Gamer picture",
    0x00030000: "Theme",
}
TYPE_SAVE = 0x00000001
TYPE_DLC = 0x00000002
TYPE_TU = 0x000B0000

_TITLE_RE = re.compile(r"[\[(]?\b([0-9A-Fa-f]{8})\b[\])]?")


@dataclass
class StfsInfo:
    magic: str
    title_id: str
    content_type: int
    display_name: str
    title_name: str
    version: int
    base_version: int

    @property
    def type_hex(self) -> str:
        return f"{self.content_type:08X}"

    @property
    def type_label(self) -> str:
        return CONTENT_TYPES.get(self.content_type, f"Type {self.type_hex}")


def _utf16(raw: bytes) -> str:
    try:
        text = raw.decode("utf-16-be", errors="ignore")
    except Exception:
        return ""
    return text.split("\x00", 1)[0].strip()


def read_stfs(path: Path) -> Optional[StfsInfo]:
    """Parse the header of a CON/LIVE/PIRS package (DLC, TU, GoD, XBLA, saves)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(0x1800)
    except OSError:
        return None
    if len(head) < 0x1700 or head[:4] not in STFS_MAGICS:
        return None
    content_type = struct.unpack_from(">I", head, 0x344)[0]
    version, base_version = struct.unpack_from(">II", head, 0x358)  # media id sits at 0x354
    title_id = struct.unpack_from(">I", head, 0x360)[0]
    return StfsInfo(
        magic=head[:4].decode("ascii").strip(),
        title_id=f"{title_id:08X}",
        content_type=content_type,
        display_name=_utf16(head[0x411:0x411 + 0x80]),
        title_name=_utf16(head[0x1691:0x1691 + 0x80]),
        version=version,
        base_version=base_version,
    )


@dataclass
class ExecInfo:
    """The XEX execution info (xex2_opt_execution_info); GoD packages carry
    the same block in their header at 0x354."""
    title_id: str
    media_id: str
    version: int
    disc_number: int
    disc_count: int

    @property
    def version_text(self) -> str:
        """As Xenia writes it, e.g. 1.0.5.0 (major:4 minor:4 build:16 qfe:8)."""
        v = self.version
        return f"{v >> 28 & 0xF}.{v >> 24 & 0xF}.{v >> 8 & 0xFFFF}.{v & 0xFF}"


def _exec_from(block: bytes) -> Optional[ExecInfo]:
    if len(block) < 0x18:
        return None
    media, version, _base, title = struct.unpack_from(">IIII", block, 0)
    return ExecInfo(f"{title:08X}", f"{media:08X}", version, block[0x12], block[0x13])


def _xex_exec(header: bytes) -> Optional[ExecInfo]:
    if len(header) < 0x18 or header[:4] != b"XEX2":
        return None
    count = struct.unpack_from(">I", header, 0x14)[0]
    for i in range(min(count, 64)):
        off = 0x18 + i * 8
        if off + 8 > len(header):
            break
        key, value = struct.unpack_from(">II", header, off)
        if key == 0x00040006:  # execution info
            if value + 0x18 > len(header):
                return None
            return _exec_from(header[value:value + 0x18])
    return None


def _xex_title_id(header: bytes) -> Optional[str]:
    info = _xex_exec(header)
    return info.title_id if info else None


def read_xex(path: Path) -> Optional[str]:
    try:
        with open(path, "rb") as fh:
            head = fh.read(0x10000)
    except OSError:
        return None
    return _xex_title_id(head)


def _read_at(fh: BinaryIO, offset: int, size: int) -> bytes:
    fh.seek(offset)
    return fh.read(size)


def _xdvdfs_entries(table: bytes) -> list[tuple[str, int, int, int]]:
    """Return (name, sector, size, attributes) for a directory table."""
    out: list[tuple[str, int, int, int]] = []
    seen: set[int] = set()
    stack = [0]
    while stack:
        pos = stack.pop()
        if pos in seen or pos + 14 > len(table):
            continue
        seen.add(pos)
        left, right, sector, size, attrib, namelen = struct.unpack_from("<HHIIBB", table, pos)
        if left == 0xFFFF and right == 0xFFFF:
            continue
        name = table[pos + 14:pos + 14 + namelen].decode("latin-1", errors="ignore")
        out.append((name, sector, size, attrib))
        if left and left != 0xFFFF:
            stack.append(left * 4)
        if right and right != 0xFFFF:
            stack.append(right * 4)
    return out


def read_iso(path: Path) -> Optional[str]:
    """Find default.xex in an Xbox 360 disc image and return its Title ID."""
    head = _iso_xex_header(path)
    return _xex_title_id(head) if head else None


def _iso_xex_header(path: Path) -> Optional[bytes]:
    """The start of default.xex in an Xbox 360 disc image."""
    try:
        with open(path, "rb") as fh:
            for base in ISO_PARTITIONS:
                vd = _read_at(fh, base + 32 * SECTOR, 32)
                if vd[:20] != XDVDFS_MAGIC:
                    continue
                root_sector, root_size = struct.unpack_from("<II", vd, 20)
                if not root_size or root_size > 64 * 1024 * 1024:
                    continue
                table = _read_at(fh, base + root_sector * SECTOR, root_size)
                for name, sector, size, _attr in _xdvdfs_entries(table):
                    if name.lower() == "default.xex":
                        head = _read_at(fh, base + sector * SECTOR, min(size, 0x10000))
                        if _xex_title_id(head):
                            return head
    except OSError:
        return None
    return None


def exec_info(path: Path) -> Optional[ExecInfo]:
    """Execution info (Title ID, media ID, version, disc n of m) of a game file:
    a disc image, an extracted game, a Games on Demand package or a playlist."""
    p = path
    if p.suffix.lower() == ".xbox360":
        p = resolve_playlist(p)
    if p.is_dir() and (p / "default.xex").is_file():
        p = p / "default.xex"
    suffix = p.suffix.lower()
    try:
        if suffix == ".iso":
            head = _iso_xex_header(p)
            return _xex_exec(head) if head else None
        if suffix == ".xex":
            with open(p, "rb") as fh:
                return _xex_exec(fh.read(0x10000))
        if p.is_file():
            with open(p, "rb") as fh:
                head = fh.read(0x370)
            if len(head) >= 0x36C and head[:4] in STFS_MAGICS:
                return _exec_from(head[0x354:0x36C])
    except OSError:
        return None
    return None


def resolve_playlist(path: Path) -> Path:
    """`.xbox360` files name the real game file on their first line."""
    try:
        first = path.read_text(encoding="utf-8", errors="ignore").splitlines()[0].strip().lstrip("/")
    except (OSError, IndexError):
        return path
    target = path.parent / first
    return target if target.exists() else path


def title_from_name(name: str) -> Optional[str]:
    """Title IDs are often embedded in file names, e.g. 'Game [4D5307E6].iso'."""
    for m in _TITLE_RE.finditer(name):
        tid = m.group(1).upper()
        # Real Title IDs start with a publisher code of two letters (ASCII 0x41-0x5A)
        try:
            a, b = int(tid[0:2], 16), int(tid[2:4], 16)
        except ValueError:
            continue
        if 0x41 <= a <= 0x5A and 0x41 <= b <= 0x5A:
            return tid
        if tid.startswith("5841") or tid.startswith("5855"):  # 'XA'/'XU' arcade
            return tid
    return None


def detect(path: Path) -> tuple[Optional[str], str]:
    """Best-effort (Title ID, kind) for any game file EmulationStation lists.

    kind is one of: disc, arcade, god (Games on Demand), demo, xex, unknown.
    """
    p = path
    if p.suffix.lower() == ".xbox360":
        p = resolve_playlist(p)
    if p.is_dir():
        xex = p / "default.xex"
        if xex.is_file():
            p = xex
    suffix = p.suffix.lower()
    tid: Optional[str] = None
    kind = "unknown"
    if suffix == ".iso":
        tid, kind = read_iso(p), "disc"
    elif suffix == ".xex":
        tid, kind = read_xex(p), "xex"
    elif p.is_file():
        info = read_stfs(p)
        if info:
            tid = info.title_id
            kind = {0x000D0000: "arcade", 0x00007000: "god", 0x00080000: "demo"}.get(info.content_type, "unknown")
    if kind == "xex" and any(part.upper() == "000D0000" for part in p.parts):
        kind = "arcade"
    return tid or title_from_name(path.name) or title_from_name(str(p)), kind


def detect_title_id(path: Path) -> Optional[str]:
    return detect(path)[0]


# ---- STFS package file system (reading files inside DLC / TU / XBLA packages) ----
# Block layout as implemented by Xenia (vfs/devices/xcontent_devices/
# stfs_container_device.cc), documented by the Free60 project.

_BLOCK = 0x1000
_PER_LEVEL = (170, 28900, 4913000)
_END = 0xFFFFFF


class Stfs:
    """Read-only access to the files inside a CON/LIVE/PIRS package."""

    def __init__(self, path: Path):
        self.f = open(path, "rb")
        head = self.f.read(0x3A0)
        if head[:4] not in STFS_MAGICS:
            self.f.close()
            raise ValueError("not an STFS package")
        header_size = struct.unpack_from(">I", head, 0x340)[0]
        self.base = (header_size + 0xFFF) & ~0xFFF
        vd = head[0x379:0x379 + 0x24]
        if vd[0] != 0x24:
            self.f.close()
            raise ValueError("not an STFS volume (SVOD / Games on Demand)")
        flags = vd[2]
        self.read_only = bool(flags & 1)
        self.root_active = bool(flags & 2)
        self.table_blocks = struct.unpack_from("<H", vd, 3)[0]
        self.table_start = int.from_bytes(vd[5:8], "little")
        self.total_blocks = struct.unpack_from(">I", vd, 0x1C)[0]
        self.per_table = 1 if self.read_only else 2
        self.step = (_PER_LEVEL[0] + self.per_table,
                     _PER_LEVEL[1] + (_PER_LEVEL[0] + 1) * self.per_table)
        self._tables: dict[int, bytes] = {}

    def close(self) -> None:
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _read(self, offset: int, size: int) -> bytes:
        self.f.seek(self.base + offset)
        return self.f.read(size)

    def block_offset(self, index: int) -> int:
        block = index
        for base in _PER_LEVEL:
            block += ((index + base) // base) * self.per_table
            if index < base:
                break
        return block << 12

    def _hash_block_number(self, index: int, level: int) -> int:
        if level == 2:
            return self.step[1]
        if index < _PER_LEVEL[level]:
            return 0 if level == 0 else self.step[level - 1]
        block = (index // _PER_LEVEL[level]) * self.step[level]
        if level == 0:
            block += ((index // _PER_LEVEL[1]) + 1) * self.per_table
            if index < _PER_LEVEL[1]:
                return block
        return block + self.per_table

    def _table(self, offset: int) -> bytes:
        if offset not in self._tables:
            self._tables[offset] = self._read(offset, _BLOCK)
        return self._tables[offset]

    def next_block(self, index: int) -> int:
        """Level-0 hash entry 'next block' for a block, following the active
        (primary/secondary) tables like Xenia."""
        secondary = _BLOCK if (self.root_active and not self.read_only) else 0
        levels = 0
        if not self.read_only:
            for lv, n in enumerate(_PER_LEVEL):
                if self.total_blocks < n:
                    levels = lv
                    break
        for level in range(levels, 0, -1):
            off = (self._hash_block_number(index, level) << 12) + secondary
            rec = (index // _PER_LEVEL[level - 1]) % _PER_LEVEL[0]
            info = struct.unpack_from(">I", self._table(off), rec * 0x18 + 0x14)[0]
            secondary = _BLOCK if info & 0x40000000 else 0
        off = (self._hash_block_number(index, 0) << 12) + (secondary if not self.read_only else 0)
        info = struct.unpack_from(">I", self._table(off), (index % _PER_LEVEL[0]) * 0x18 + 0x14)[0]
        return info & 0xFFFFFF

    def entries(self) -> list[dict]:
        out: list[dict] = []
        block = self.table_start
        for _ in range(max(1, self.table_blocks)):
            data = self._read(self.block_offset(block), _BLOCK)
            for i in range(_BLOCK // 0x40):
                e = data[i * 0x40:(i + 1) * 0x40]
                if not e or e[0] == 0:
                    return out
                flags = e[0x28]
                out.append({
                    "name": e[:flags & 0x3F].decode("latin-1", errors="replace"),
                    "dir": bool(flags & 0x80),
                    "contiguous": bool(flags & 0x40),
                    "start": int.from_bytes(e[0x2F:0x32], "little"),
                    "blocks": int.from_bytes(e[0x29:0x2C], "little"),
                    "size": struct.unpack_from(">I", e, 0x34)[0],
                    "parent": struct.unpack_from(">H", e, 0x32)[0],
                })
            block = self.next_block(block)
            if block == _END:
                break
        return out

    def read_file(self, name: str, max_bytes: int = 0x40000) -> Optional[bytes]:
        """First `max_bytes` of a file in the package root (case-insensitive)."""
        entry = next((e for e in self.entries()
                      if not e["dir"] and e["parent"] == 0xFFFF and e["name"].lower() == name.lower()), None)
        if entry is None:
            return None
        want = min(entry["size"], max_bytes)
        buf = bytearray()
        block = entry["start"]
        for n in range(entry["blocks"]):
            if len(buf) >= want or block == _END:
                break
            buf += self._read(self.block_offset(block), _BLOCK)
            block = block + 1 if entry["contiguous"] else self.next_block(block)
        return bytes(buf[:want])


# ---- matching title updates to the installed game -------------------------------------
# Xenia applies a title update only when the SHA-1 of the game's XEX RSA
# signature equals the "source digest" in the update's delta patch
# descriptor (kernel_state.cc IsPatchSignatureProper); otherwise it shows
# "Title Update signature doesn't match. Skipping its application!".

_XEX_DELTA_PATCH = 0x000005FF


def _xex_opt_header(head: bytes, key: int) -> Optional[int]:
    if len(head) < 0x18 or head[:4] != b"XEX2":
        return None
    for i in range(min(struct.unpack_from(">I", head, 0x14)[0], 64)):
        k, v = struct.unpack_from(">II", head, 0x18 + i * 8)
        if k == key:
            return v
    return None


def xex_signature_digest(head: bytes) -> Optional[str]:
    """SHA-1 (hex) of a base XEX's RSA signature, from its header bytes."""
    import hashlib
    if len(head) < 0x18 or head[:4] != b"XEX2":
        return None
    sec = struct.unpack_from(">I", head, 0x10)[0]
    if sec + 8 + 0x100 > len(head):
        return None
    return hashlib.sha1(head[sec + 8:sec + 8 + 0x100]).hexdigest()


def xexp_source_digest(head: bytes) -> Optional[str]:
    """The base-game signature digest a title update's default.xexp targets."""
    off = _xex_opt_header(head, _XEX_DELTA_PATCH)
    if off is None or off + 0x20 > len(head):
        return None
    return head[off + 0x0C:off + 0x20].hex()


def _game_xex_header(path: Path) -> Optional[bytes]:
    """Header bytes of the game's default.xex (disc image, folder, .xex or
    arcade package). None for formats we can't read (Games on Demand, .zar)."""
    p = path
    if p.suffix.lower() == ".xbox360":
        p = resolve_playlist(p)
    if p.is_dir() and (p / "default.xex").is_file():
        p = p / "default.xex"
    try:
        if p.suffix.lower() == ".xex":
            with open(p, "rb") as fh:
                head = fh.read(0x10000)
                if head[:4] == b"XEX2":
                    size = struct.unpack_from(">I", head, 0x8)[0]
                    if size > len(head):
                        fh.seek(0)
                        head = fh.read(min(size, 0x400000))
                return head
        if p.suffix.lower() == ".iso":
            with open(p, "rb") as fh:
                for base in ISO_PARTITIONS:
                    vd = _read_at(fh, base + 32 * SECTOR, 32)
                    if vd[:20] != XDVDFS_MAGIC:
                        continue
                    root_sector, root_size = struct.unpack_from("<II", vd, 20)
                    table = _read_at(fh, base + root_sector * SECTOR, root_size)
                    for name, sector, size, _a in _xdvdfs_entries(table):
                        if name.lower() == "default.xex":
                            head = _read_at(fh, base + sector * SECTOR, min(size, 0x10000))
                            hsize = struct.unpack_from(">I", head, 0x8)[0] if head[:4] == b"XEX2" else 0
                            if hsize > len(head):
                                head = _read_at(fh, base + sector * SECTOR, min(size, hsize, 0x400000))
                            return head
            return None
        if p.is_file():
            with Stfs(p) as pkg:
                return pkg.read_file("default.xex", 0x400000)
    except (OSError, ValueError, struct.error):
        return None
    return None


def game_signature_digest(path: Path) -> Optional[str]:
    head = _game_xex_header(path)
    return xex_signature_digest(head) if head else None


def title_update_target(package: Path) -> Optional[str]:
    """Signature digest of the game version a title update package is for."""
    try:
        with Stfs(package) as pkg:
            names = [e["name"] for e in pkg.entries() if not e["dir"]]
            xexp = next((n for n in names if n.lower() == "default.xexp"), None) \
                or next((n for n in names if n.lower().endswith(".xexp")), None)
            if not xexp:
                return None
            return xexp_source_digest(pkg.read_file(xexp, 0x40000) or b"")
    except (OSError, ValueError, struct.error):
        return None
