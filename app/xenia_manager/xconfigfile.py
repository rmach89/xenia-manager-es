"""The console language in Xenia Canary's and Netplay's xconfig.settings.

Current Canary and Netplay keep the emulated console's own settings in a
binary file, <storage_root>/xconfig.settings (kernel/xconfig.h, struct
XConfigData, packed), not in their .toml: [XConfig] user_language there is
no longer read. The language is the user block's u32 big-endian `language`
field at 0x912 (user block 0x8E6 + 0x2C; Canary asserts the 0x2C).
Xenia doesn't verify a checksum for that block.

Xenia Edge still takes [Console] user_language from its .toml, so it doesn't
need this.
"""

from __future__ import annotations

import logging
import struct
from pathlib import Path
from typing import Optional

log = logging.getLogger("xenia_manager.xconfigfile")

FILE_NAME = "xconfig.settings"
FILE_SIZE = 0x1A18
LANGUAGE_OFFSET = 0x912


def path_for(toml: Path) -> Path:
    """The file sits in the build's storage root, next to its config."""
    return toml.parent / FILE_NAME


def get_language(path: Path) -> Optional[int]:
    try:
        with open(path, "rb") as f:
            f.seek(LANGUAGE_OFFSET)
            raw = f.read(4)
    except OSError:
        return None
    return struct.unpack(">I", raw)[0] if len(raw) == 4 else None


def set_language(path: Path, language: int) -> bool:
    """Change only the language. Returns True when the file was changed.

    Xenia makes the file the first time it starts; until then there's
    nothing to change (and it starts in English)."""
    try:
        if path.stat().st_size < FILE_SIZE:
            log.warning("%s is smaller than expected; left alone", path)
            return False
    except OSError:
        return False
    if get_language(path) == int(language):
        return False
    with open(path, "r+b") as f:
        f.seek(LANGUAGE_OFFSET)
        f.write(struct.pack(">I", int(language)))
    return True
