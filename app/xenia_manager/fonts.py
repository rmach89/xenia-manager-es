"""Fonts for text the built-in font can't draw (Chinese, Japanese, Korean).

pygame's built-in font covers English, Spanish, French, Portuguese, Italian,
German, Russian, Turkish and Croatian, so nothing is needed for those. For
Chinese we use a font the system already has:

  1. EmulationStation's DroidSansFallbackFull.ttf (Batocera; HippOS uses the
     same EmulationStation),
  2. anything fontconfig lists for Chinese,
  3. the usual font folders.

Only when none of those exist is a small Chinese-only font fetched, once,
into configs/xenia-manager/fonts - it isn't part of the install.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import platform as P

ES_FALLBACK = Path("/usr/share/emulationstation/resources/DroidSansFallbackFull.ttf")
FONT_DIRS = (Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), P.HOME / ".fonts",
             P.USERDATA / ".local/share/fonts")
# file names to look for when fontconfig isn't there, best first
KNOWN = ("DroidSansFallbackFull.ttf", "NotoSansSC-Bold.otf", "NotoSansSC-Medium.otf",
         "NotoSansSC-Regular.otf", "NotoSansCJKsc-Bold.otf", "NotoSansCJKsc-Medium.otf",
         "NotoSansCJKsc-Regular.otf", "wqy-microhei.ttc", "wqy-zenhei.ttc",
         "NotoSansCJK-Bold.ttc", "NotoSansCJK-Medium.ttc", "NotoSansCJK-Regular.ttc",
         "NotoSansSC-VF.ttf", "NotoSansCJKsc-VF.otf", "NotoSansCJK-VF.ttc")
FALLBACK_NAME = "xm-chinese.otf"
FALLBACK_PATH = "extras/fonts/" + FALLBACK_NAME   # in the repository, not installed


def fallback_file() -> Path:
    return P.DATA_DIR / "fonts" / FALLBACK_NAME


def is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF
            or 0xFE30 <= o <= 0xFE4F or 0xFF00 <= o <= 0xFFEF or 0x20000 <= o <= 0x2FA1F)


def has_cjk(text: str) -> bool:
    return any(is_cjk(c) for c in text)


def _weight(path: Path) -> int:
    """Rank: bold-ish static fonts first (they match the bold built-in font),
    variable fonts last (pygame draws them at their thin default weight)."""
    n = path.name.lower()
    if "vf" in n.replace(".", "-").split("-") or "[" in n:
        return 4
    if "bold" in n or "heavy" in n or "black" in n:
        return 0
    if "medium" in n or "droid" in n or "wqy" in n:
        return 1
    if "regular" in n:
        return 2
    return 3


def _fontconfig() -> list[Path]:
    exe = shutil.which("fc-list")
    if not exe:
        return []
    try:
        out = subprocess.run([exe, ":lang=zh-cn", "file", "index"], capture_output=True,
                             text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for line in out.splitlines():
        path, _, rest = line.partition(":")
        # pygame opens the first face of a collection only
        if "index=" in rest and rest.split("index=")[1].strip() not in ("0", ""):
            continue
        p = Path(path.strip())
        if p.suffix.lower() in (".ttf", ".otf", ".ttc") and "serif" not in p.name.lower() \
                and "mono" not in p.name.lower():
            found.append(p)
    return sorted(set(found), key=lambda p: (_weight(p), str(p)))


def _scan() -> list[Path]:
    found = []
    for d in FONT_DIRS:
        if not d.is_dir():
            continue
        for dirpath, _, files in os.walk(d):
            for f in files:
                if f in KNOWN:
                    found.append(Path(dirpath) / f)
    return sorted(found, key=lambda p: (KNOWN.index(p.name), str(p)))


@lru_cache(maxsize=1)
def system_cjk() -> Optional[Path]:
    """A font on this system that can draw Simplified Chinese, if there is one."""
    forced = os.environ.get("XM_CJK_FONT")
    if forced is not None:
        return Path(forced) if forced and Path(forced).is_file() else None
    if ES_FALLBACK.is_file():
        return ES_FALLBACK
    for p in _fontconfig() + _scan():
        if p.is_file():
            return p
    return None


def cjk_font() -> Optional[Path]:
    """The font to draw Chinese/Japanese/Korean text with, or None."""
    sys_font = system_cjk()
    if sys_font:
        return sys_font
    fb = fallback_file()
    return fb if fb.is_file() else None


def need_download() -> bool:
    return cjk_font() is None


def download(timeout: float = 60) -> Path:
    """Fetch the Chinese-only fallback font (for systems without a CJK font)."""
    from . import updater
    data = updater._fetch(FALLBACK_PATH, "main", timeout)
    if len(data) < 1024 or data[:4] not in (b"OTTO", b"\x00\x01\x00\x00", b"true"):
        raise RuntimeError("The downloaded font isn't a font file.")
    dest = fallback_file()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return dest
