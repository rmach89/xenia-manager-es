"""Gamer profiles and achievements.

Xenia keeps each profile at
    <content_root>/<XUID>/FFFE07D1/00010000/<XUID>/
        Account          profile info (gamertag...), encrypted
        FFFE07D1.gpd     dashboard: one entry per game played
        <TitleID>.gpd    that game's achievements
GPD files use the XDBF container (documented by the Free60 project).

The Account file is read and written exactly as Xenia does it
(src/xenia/kernel/xam/profile_manager.cc, BSD licence): HMAC-SHA1 with
Xenia's account key, then RC4. A profile made here is one Xenia Canary, Edge
and Netplay all load, and one made in any of them shows its gamertag here.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import struct
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Optional

from . import platform as P

DASH = "FFFE07D1"
PROFILE_TYPE = "00010000"
NS_ACHIEVEMENT, NS_IMAGE, NS_SETTING, NS_TITLE, NS_STRING = 1, 2, 3, 4, 5
FLAG_EARNED = 0x00020000
FLAG_EARNED_ONLINE = 0x00010000
FLAG_SHOW_UNACHIEVED = 0x00000008
FILETIME_EPOCH = 116444736000000000

# ---- Account file ----------------------------------------------------------------
# Key 0x19 from Xenia's crypto_utils.cc (retail, then devkit); both are tried
# when reading, like Xenia does.
ACCOUNT_KEYS = (bytes.fromhex("E1BC159C73B1EAE9AB3170F3AD47EBF3"),
                bytes.fromhex("DAB69AD98E28764F977EE2487E4F3F68"))
ACCOUNT_INFO_SIZE = 0x17C          # X_XAMACCOUNTINFO
ACCOUNT_FILE_SIZE = ACCOUNT_INFO_SIZE + 0x18
GAMERTAG_OFFSET, GAMERTAG_CHARS = 8, 0x10
GAMERTAG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*( [A-Za-z0-9]+)*$")   # Xenia's IsGamertagValid


def _rc4(key: bytes, data: bytes) -> bytes:
    sbox = list(range(256))
    j = 0
    for i in range(256):
        j = (j + sbox[i] + key[i % len(key)]) & 0xFF
        sbox[i], sbox[j] = sbox[j], sbox[i]
    out = bytearray(len(data))
    i = j = 0
    for n, b in enumerate(data):
        i = (i + 1) & 0xFF
        j = (j + sbox[i]) & 0xFF
        sbox[i], sbox[j] = sbox[j], sbox[i]
        out[n] = b ^ sbox[(sbox[i] + sbox[j]) & 0xFF]
    return bytes(out)


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha1).digest()


def decrypt_account(data: bytes) -> Optional[bytes]:
    """The 0x17C-byte account info from an Account file, or None."""
    if len(data) < ACCOUNT_FILE_SIZE:
        return None
    for key in ACCOUNT_KEYS:
        rc4_key = _hmac(key, data[:0x10])[:0x10]
        plain = _rc4(rc4_key, data[0x10:ACCOUNT_FILE_SIZE])      # confounder + info
        if _hmac(key, plain)[:0x10] == data[:0x10]:
            return plain[8:]
    return None


def encrypt_account(info: bytes) -> bytes:
    """An Account file holding the given account info (retail key)."""
    assert len(info) == ACCOUNT_INFO_SIZE
    key = ACCOUNT_KEYS[0]
    plain = os.urandom(8) + info                              # random confounder
    digest = _hmac(key, plain)[:0x10]
    return digest + _rc4(_hmac(key, digest)[:0x10], plain)


def account_gamertag(info: bytes) -> str:
    raw = info[GAMERTAG_OFFSET:GAMERTAG_OFFSET + GAMERTAG_CHARS * 2]
    return raw.decode("utf-16-be", "replace").split("\0", 1)[0]


def new_account_info(gamertag: str) -> bytes:
    """Account info as Xenia's CreateAccount makes it: only the gamertag set;
    Xenia fills in the rest (country, language, ...) the first time it loads it."""
    info = bytearray(ACCOUNT_INFO_SIZE)
    tag = gamertag[:GAMERTAG_CHARS - 1].encode("utf-16-be")
    info[GAMERTAG_OFFSET:GAMERTAG_OFFSET + len(tag)] = tag
    return bytes(info)


# ---- Xbox Live-enabled profiles (X_XAMACCOUNTINFO fields, xam.h) ----------------------
LIVE_ENABLED = 0x20000000                      # reserved_flags @0x00
XUID_ONLINE_OFFSET = 0x28                      # u64, "09..."
USER_FLAGS_OFFSET = 0x30                       # cached_user_flags: country, tier, language
NETWORK_ID_OFFSET = 0x34                       # service provider
COUNTRY_MASK, TIER_MASK, LANGUAGE_MASK = 0xFF00, 0xF00000, 0x3E000000
TIER_NONE, TIER_GOLD = 0, 6
PRODUCTION_NET = 0x50524F44                    # "PROD"
COUNTRY_US, LANGUAGE_ENGLISH = 103, 1


def account_live_enabled(info: bytes) -> bool:
    return bool(struct.unpack_from(">I", info, 0)[0] & LIVE_ENABLED)


def account_online_xuid(info: bytes) -> str:
    x = struct.unpack_from(">Q", info, XUID_ONLINE_OFFSET)[0]
    return f"{x:016X}" if x else ""


def set_account_live(info: bytes, on: bool) -> bytes:
    """What Xenia Netplay's "Convert to Xbox Live-Enabled Profile" (and back
    to offline) does to the account: the Live flag, Gold, the production
    service, and an online XUID made once and kept."""
    b = bytearray(info)
    flags = struct.unpack_from(">I", b, 0)[0]
    user = struct.unpack_from(">I", b, USER_FLAGS_OFFSET)[0]
    if on:
        flags |= LIVE_ENABLED
        if not (user & COUNTRY_MASK):
            user |= (COUNTRY_US << 8) & COUNTRY_MASK
        if not (user & LANGUAGE_MASK):
            user |= (LANGUAGE_ENGLISH << 25) & LANGUAGE_MASK
        user = (user & ~TIER_MASK) | ((TIER_GOLD << 20) & TIER_MASK)
        struct.pack_into(">I", b, NETWORK_ID_OFFSET, PRODUCTION_NET)
        if not struct.unpack_from(">Q", b, XUID_ONLINE_OFFSET)[0]:
            struct.pack_into(">Q", b, XUID_ONLINE_OFFSET, (0x9 << 48) + secrets.randbelow(1 << 31))
    else:
        flags &= ~LIVE_ENABLED
        user = (user & ~TIER_MASK) | ((TIER_NONE << 20) & TIER_MASK)
        struct.pack_into(">I", b, NETWORK_ID_OFFSET, 0)
    struct.pack_into(">I", b, 0, flags & 0xFFFFFFFF)
    struct.pack_into(">I", b, USER_FLAGS_OFFSET, user & 0xFFFFFFFF)
    return bytes(b)


def valid_gamertag(name: str) -> bool:
    return 1 <= len(name) <= 15 and bool(GAMERTAG_RE.match(name))


@dataclass
class Achievement:
    id: int
    name: str
    description: str
    locked_description: str
    gamerscore: int
    earned: bool
    unlock_time: Optional[float]
    secret: bool


@dataclass
class TitleStats:
    title_id: str
    name: str
    achievements: int
    unlocked: int
    gamerscore: int
    gamerscore_total: int
    last_played: Optional[float]


@dataclass
class Profile:
    xuid: str
    path: Path            # .../<XUID>/FFFE07D1/00010000/<XUID>

    @property
    def gamertag(self) -> Optional[str]:
        try:
            info = decrypt_account((self.path / "Account").read_bytes())
        except OSError:
            return None
        return (account_gamertag(info) or None) if info else None

    def account_info(self) -> Optional[bytes]:
        try:
            return decrypt_account((self.path / "Account").read_bytes())
        except OSError:
            return None

    @property
    def live_enabled(self) -> bool:
        info = self.account_info()
        return bool(info) and account_live_enabled(info)

    @property
    def online_xuid(self) -> str:
        info = self.account_info()
        return account_online_xuid(info) if info else ""

    def set_live(self, on: bool) -> None:
        info = self.account_info()
        if info is None:
            raise ValueError("This profile's account file can't be read.")
        (self.path / "Account").write_bytes(encrypt_account(set_account_live(info, on)))

    @property
    def label(self) -> str:
        return self.gamertag or f"Profile {self.xuid}"

    @property
    def content_root(self) -> Path:
        return self.path.parents[3]

    @property
    def root(self) -> Path:
        """content_root/<XUID>: profile plus that profile's saves."""
        return self.path.parents[2]

    def titles(self) -> list[TitleStats]:
        gpd = self.path / f"{DASH}.gpd"
        return read_titles(gpd) if gpd.is_file() else []

    def gamerscore(self) -> tuple[int, int]:
        ts = self.titles()
        return sum(t.gamerscore for t in ts), sum(t.gamerscore_total for t in ts)

    def achievements(self, title_id: str) -> list[Achievement]:
        gpd = self.path / f"{title_id.upper()}.gpd"
        return read_achievements(gpd) if gpd.is_file() else []


def _filetime(v: int) -> Optional[float]:
    if v <= FILETIME_EPOCH:
        return None
    return (v - FILETIME_EPOCH) / 10_000_000


class Xdbf:
    """Read-only XDBF reader (big- or little-endian)."""

    def __init__(self, data: bytes):
        magic = data[:4]
        if magic == b"XDBF":
            self.e = ">"
        elif magic == b"FBDX":
            self.e = "<"
        else:
            raise ValueError("not a GPD/XDBF file")
        _, _ver, table_len, count, free_len, _free_count = struct.unpack_from(self.e + "4sIIIII", data, 0)
        self.data = data
        self.base = 0x18 + table_len * 18 + free_len * 8
        self.entries: list[tuple[int, int, int, int]] = []
        for i in range(min(count, table_len)):
            ns, eid, off, length = struct.unpack_from(self.e + "HQII", data, 0x18 + i * 18)
            self.entries.append((ns, eid, off, length))

    def blobs(self, namespace: int):
        for ns, eid, off, length in self.entries:
            if ns == namespace:
                start = self.base + off
                yield eid, self.data[start:start + length]

    def strings(self, blob: bytes, start: int, count: int, e: Optional[str] = None) -> list[str]:
        enc = "utf-16-be" if (e or self.e) == ">" else "utf-16-le"
        out, pos = [], start
        for _ in range(count):
            end = pos
            while end + 1 < len(blob) and blob[end:end + 2] != b"\x00\x00":
                end += 2
            out.append(blob[pos:end].decode(enc, errors="replace"))
            pos = end + 2
        return out


def read_achievements(gpd: Path) -> list[Achievement]:
    x = Xdbf(gpd.read_bytes())
    out = []
    for eid, blob in x.blobs(NS_ACHIEVEMENT):
        if len(blob) < 0x1C:
            continue
        # Some writers store entries in host (little-endian) order; detect per entry.
        e = next((o for o in (x.e, "<" if x.e == ">" else ">")
                  if struct.unpack_from(o + "I", blob, 0)[0] == 0x1C), None)
        if e is None:
            continue
        _size, aid, _img, gs, flags, utime = struct.unpack_from(e + "IIIiIq", blob, 0)
        name, unlocked_desc, locked_desc = x.strings(blob, 0x1C, 3, e)
        earned = bool(flags & (FLAG_EARNED | FLAG_EARNED_ONLINE))
        out.append(Achievement(aid, name, unlocked_desc, locked_desc, gs, earned,
                               _filetime(utime) if earned else None, not flags & FLAG_SHOW_UNACHIEVED))
    out.sort(key=lambda a: (not a.earned, a.id))
    return out


def read_titles(gpd: Path) -> list[TitleStats]:
    x = Xdbf(gpd.read_bytes())
    out = []
    for eid, blob in x.blobs(NS_TITLE):
        if len(blob) < 0x28:
            continue
        tid, ach, unl, gs_total, gs = struct.unpack_from(x.e + "Iiiii", blob, 0)
        last = struct.unpack_from(x.e + "q", blob, 0x20)[0]
        name = x.strings(blob, 0x28, 1)[0]
        out.append(TitleStats(f"{tid:08X}", name, ach, unl, gs, gs_total, _filetime(last)))
    out.sort(key=lambda t: t.last_played or 0, reverse=True)
    return out


def profiles(root: Optional[Path] = None) -> list[Profile]:
    """Gamer profiles in one content folder, or in every folder any Xenia
    build uses (a profile made in one build shows up once)."""
    out: list[Profile] = []
    seen: set[str] = set()
    for r in ([root] if root else P.content_roots()):
        if not r.is_dir():
            continue
        for xuid_dir in sorted(r.iterdir()):
            base = xuid_dir / DASH / PROFILE_TYPE
            if not base.is_dir():
                continue
            for prof in sorted(base.iterdir()):
                xuid = prof.name.upper()
                if xuid in seen or not prof.is_dir():
                    continue
                if (prof / f"{DASH}.gpd").exists() or (prof / "Account").exists():
                    seen.add(xuid)
                    out.append(Profile(xuid, prof))
    return out


def new_xuid(taken: set[str]) -> str:
    """An offline XUID like Xenia's GenerateXuid: 0xE03 in the top bits."""
    while True:
        x = f"{(0xE03 << 52) + secrets.randbelow(1 << 31):016X}"
        if x not in taken:
            return x


def create_profile(gamertag: str, root: Optional[Path] = None, live: bool = False) -> Profile:
    """Make a gamer profile every Xenia build can sign in with.

    It goes in the shared content folder (where Canary, Edge and Netplay all
    look), laid out exactly like a profile Xenia makes itself.
    """
    gamertag = gamertag.strip()
    if not valid_gamertag(gamertag):
        raise ValueError("A gamertag is 1-15 letters, numbers and single spaces, "
                         "and starts with a letter.")
    existing = profiles()
    if any((p.gamertag or "").lower() == gamertag.lower() for p in existing):
        raise ValueError(f"There's already a profile called {gamertag}.")
    root = root or P.content_root()
    taken = {p.xuid for p in existing}
    if root.is_dir():
        taken |= {d.name.upper() for d in root.iterdir()}
    xuid = new_xuid(taken)
    path = root / xuid / DASH / PROFILE_TYPE / xuid
    path.mkdir(parents=True)
    info = new_account_info(gamertag)
    if live:
        info = set_account_live(info, True)
    (path / "Account").write_bytes(encrypt_account(info))
    return Profile(xuid, path)


def achievements_for(title_id: str) -> list[tuple[Profile, list[Achievement]]]:
    return [(p, a) for p in profiles() if (a := p.achievements(title_id))]


# ---- backup / export / import ---------------------------------------------------

def backup_profile(profile: Profile, include_saves: bool = True, dest_dir: Optional[Path] = None) -> Path:
    """Zip a profile (and, by default, all of its saves) with paths relative
    to the content root, so it can be restored on any Xenia install."""
    root = profile.content_root
    dest_dir = dest_dir or (P.BACKUP_DIR / "profiles")
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = f"profile-{profile.xuid}-{'full' if include_saves else 'profile'}-{stamp}"
    out = dest_dir / f"{base}.zip"
    n = 2
    while out.exists():
        out = dest_dir / f"{base}-{n}.zip"
        n += 1
    src = profile.root if include_saves else profile.path.parents[1]   # <XUID>/FFFE07D1
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in src.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(root).as_posix())
    return out


def import_profile(archive: Path) -> int:
    """Restore a profile zip made by backup_profile. Existing files for that
    profile are backed up first. Returns the number of files written."""
    root = P.content_root()
    with zipfile.ZipFile(archive) as zf:
        members = []
        xuids = set()
        for m in zf.infolist():
            pp = PurePosixPath(m.filename)
            if m.is_dir() or pp.is_absolute() or ".." in pp.parts or len(pp.parts) < 2:
                continue
            members.append(m)
            xuids.add(pp.parts[0])
    if not members or not any(DASH in PurePosixPath(m.filename).parts for m in members):
        raise ValueError("This zip doesn't contain a Xenia gamer profile.")
    for xuid in xuids:
        for p in profiles(root):
            if p.root.name == xuid:
                backup_profile(p, include_saves=True)
    with zipfile.ZipFile(archive) as zf:
        for m in members:
            target = root / PurePosixPath(m.filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m) as s, open(target, "wb") as d:
                d.write(s.read())
    return len(members)


def profile_backups() -> list[Path]:
    d = P.BACKUP_DIR / "profiles"
    return sorted(d.glob("profile-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True) if d.is_dir() else []
