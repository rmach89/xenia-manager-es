"""Host OS detection and the paths each supported Xenia build uses.

Paths mirror what the host launchers write:
  * Batocera: batocera-launch emulators/xenia.py and xenia_edge.py
  * HippOS:   /usr/lib/hippos/emulatorlauncher_xenia.py and emulatorlauncher_extras.py
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

USERDATA = Path(os.environ.get("XM_USERDATA", "/userdata"))
HOME = USERDATA / "system"

APP_DIR = HOME / "xenia-manager"                       # installed program files
DATA_DIR = HOME / "configs" / "xenia-manager"          # profiles, caches, settings
PROFILES_DIR = DATA_DIR / "profiles"
DISABLED_CONTENT_DIR = DATA_DIR / "disabled-content"   # switched-off DLC / title updates
PATCH_DB_DIR = DATA_DIR / "patches-db"                 # downloaded community patches
RUN_DIR = DATA_DIR / "run"                             # launch-time restore state
LOGS_DIR = HOME / "logs"                               # all logs live here (system log folder)
LOG_FILE = LOGS_DIR / "xenia-manager.log"              # launches, applied settings, app errors
HOOK_LOG = LOGS_DIR / "xenia-manager-hook.log"         # raw output of the Batocera game-start helper
WATCH_LOG = LOGS_DIR / "xenia-manager-watch.log"       # raw output of the HippOS launch watcher
INSTALL_LOG = LOGS_DIR / "xenia-manager-install.log"   # installer / updater / uninstaller output
BACKUP_DIR = USERDATA / "saves" / "xenia-manager" / "backups"
EXPORT_DIR = USERDATA / "saves" / "xenia-manager" / "exports"
INBOX_DIR = USERDATA / "xbox360-content"               # drop DLC / TUs here
ROMS_DIR = USERDATA / "roms" / "xbox360"
HIPPOS_EMULATORS = USERDATA / "emulators"              # HippOS only
LEGACY_NETPLAY_DIR = HOME / "xenia-netplay"            # HippOS Netplay location before 1.2.3
DEFAULT_CONTENT_ROOT = USERDATA / "saves" / "xbox360"

SHARED_XUID = "0000000000000000"


@dataclass(frozen=True)
class Variant:
    key: str                 # emulator / core name used by the host launcher
    label: str
    toml: Path               # config file the host launcher writes before each launch
    patches_dir: Optional[Path]
    installed_marker: Path   # exists when the host OS ships this build

    @property
    def installed(self) -> bool:
        return self.installed_marker.exists()

    @property
    def initialised(self) -> bool:
        """True once the host launcher has run this build at least once.

        We never create the emulator's own folders ourselves: on Batocera an
        existing-but-empty bottle folder stops the launcher from copying
        xenia into it.
        """
        return self.toml.parent.is_dir()


@lru_cache(maxsize=1)
def detect_os() -> str:
    forced = os.environ.get("XM_PLATFORM")
    if forced:
        return forced
    if Path("/usr/lib/hippos").is_dir() or Path("/usr/bin/hippos").exists():
        return "hippos"
    if Path("/usr/share/batocera").is_dir() or Path("/usr/bin/batocera-version").exists():
        return "batocera"
    return "unknown"


def os_label() -> str:
    return {"batocera": "Batocera", "hippos": "HippOS"}.get(detect_os(), "Unknown OS")


@dataclass(frozen=True)
class NetplayPaths:
    """Where Xenia Netplay (installed by Xenia Manager) lives.

    Batocera: everything in /userdata/system/xenia-netplay.
    HippOS:   /userdata/emulators/xenia-netplay, laid out like HippOS's own
              emulators: emulator/ holds the program, current/ the config,
              patches and portable.txt (plus a link to the program).
    """
    root: Path       # removed on uninstall
    program: Path    # unpacked release
    home: Path       # config, patches, portable.txt (Xenia's storage root)

    @property
    def toml(self) -> Path:
        return self.home / "xenia-canary-netplay.config.toml"

    @property
    def patches(self) -> Path:
        return self.home / "patches"

    @property
    def marker(self) -> Path:
        return self.root / ".xm-installed"

    @property
    def separate_home(self) -> bool:
        return self.home != self.program


def netplay_paths() -> NetplayPaths:
    if detect_os() == "hippos":
        root = HIPPOS_EMULATORS / "xenia-netplay"
        return NetplayPaths(root, root / "emulator", root / "current")
    root = HOME / "xenia-netplay"
    return NetplayPaths(root, root, root)


def _netplay_variant() -> Variant:
    n = netplay_paths()
    return Variant("xenia-netplay", "Xenia Netplay", n.toml, n.patches, n.marker)


def variants() -> tuple[Variant, ...]:
    return _host_variants() + (_netplay_variant(),)


def _first_file(candidates: list[Path]) -> Path:
    """The first candidate that exists as a file, else the first candidate."""
    for c in candidates:
        if c.is_file():
            return c
    return candidates[0]


def _walk_find(top: Path, names: set[str], depth: int, want_exec: bool = False) -> list[Path]:
    """Files called one of `names` under `top`, at most `depth` folders down."""
    found: list[Path] = []
    if not top.is_dir():
        return found
    top_depth = len(top.parts)
    for dirpath, dirnames, filenames in os.walk(top, followlinks=True):
        here = Path(dirpath)
        if len(here.parts) - top_depth >= depth:
            dirnames[:] = []
        # skip big folders that never hold the program or its config
        dirnames[:] = [d for d in dirnames if d not in ("content", "cache", "cache0", "cache1", "shader_cache",
                                                       "patches", "logs", ".git")]
        for f in filenames:
            if f in names:
                path = here / f
                if not want_exec or os.access(path, os.X_OK):
                    found.append(path)
    return found


def _newest(paths: list[Path]) -> Optional[Path]:
    def mtime(p: Path) -> float:
        try:
            return p.stat().st_mtime
        except OSError:
            return 0.0
    return max(paths, key=mtime) if paths else None


def _hippos_edge_toml() -> Path:
    """Where Xenia Edge keeps its config on this HippOS install.

    Edge reads <storage_root>/xenia-edge.config.toml. HippOS's launcher uses
    /userdata/system/configs/xenia-edge, but installs differ, so every likely
    place is searched and the most recently written config wins (that's the
    one the last game launch used).
    """
    name = "xenia-edge.config.toml"
    edge = HIPPOS_EMULATORS / "xenia-edge"
    found = _walk_find(edge, {name}, 4) + _walk_find(HOME / "configs", {name}, 2) \
        + _walk_find(HOME / ".local" / "share" / "Xenia", {name}, 1)
    return _newest(found) or HOME / "configs" / "xenia-edge" / name


def _hippos_edge_marker() -> Path:
    """The Edge program: in /userdata/emulators/xenia-edge (any layout) or on PATH."""
    edge = HIPPOS_EMULATORS / "xenia-edge"
    found = _walk_find(edge, {"xenia-edge", "xenia_edge", "xenia-edge.bin"}, 3, want_exec=True)
    if found:
        return sorted(found, key=lambda p: (p.name != "xenia-edge", len(p.parts)))[0]
    for b in ("xenia-edge", "xenia_edge"):
        w = shutil.which(b)
        if w:
            return Path(w)
    return edge / "bin" / "xenia-edge"


def _host_variants() -> tuple[Variant, ...]:
    if detect_os() == "hippos":
        # HippOS keeps emulators in /userdata/emulators (bind-mounted at /opt/emulators):
        #   <name>/emulator  the program files      <name>/current  runtime + config
        # Its old regular "xenia" build now launches Xenia Canary.
        emu = HIPPOS_EMULATORS
        edge_toml = _hippos_edge_toml()
        return (
            Variant("xenia-canary", "Xenia Canary", emu / "xenia-canary/current/xenia-canary.config.toml",
                    emu / "xenia-canary/current/patches", emu / "xenia-canary/emulator"),
            Variant("xenia-edge", "Xenia Edge", edge_toml,
                    edge_toml.parent / "patches", _hippos_edge_marker()),
        )
    bottle = HOME / "wine-bottles" / "xbox360"
    edge_dir = HOME / "configs" / "Xenia"
    return (
        Variant("xenia-canary", "Xenia Canary", bottle / "xenia-canary/xenia-canary.config.toml",
                bottle / "xenia-canary/patches", Path("/usr/xenia-canary")),
        Variant("xenia", "Xenia", bottle / "xenia/xenia.config.toml",
                None, Path("/usr/xenia")),
        Variant("xenia-edge", "Xenia Edge", edge_dir / "xenia-edge.config.toml",
                edge_dir / "patches", Path("/usr/bin/xenia-edge/xenia_edge")),
    )


def variant(key: str) -> Optional[Variant]:
    for v in variants():
        if v.key == key:
            return v
    return None


def shipped_patch_dirs() -> list[Path]:
    """Read-only patch folders bundled with the OS image."""
    if detect_os() == "hippos":
        return [HIPPOS_EMULATORS / "xenia-canary/emulator/patches"]
    return [Path("/usr/xenia-canary/patches")]


def _toml_content_root(toml: Path, explicit_only: bool = False) -> Optional[Path]:
    """The content folder a build uses, read from its config file.

    Like Xenia: a relative content_root is relative to the storage root (the
    config file's folder), and no content_root means <storage_root>/content.
    """
    from . import tomlio
    try:
        root = tomlio.load(toml).get("Storage", {}).get("content_root")
    except Exception:
        return None
    if not root:
        return None if explicit_only else toml.parent / "content"
    root = Path(str(root))
    return root if root.is_absolute() else toml.parent / root


def content_root() -> Path:
    """Where Xenia keeps saves, DLC and title updates (Storage.content_root)."""
    for v in variants():
        if v.toml.is_file():
            root = _toml_content_root(v.toml, explicit_only=True)
            if root:
                return root
    return DEFAULT_CONTENT_ROOT


def content_roots() -> list[Path]:
    """Every content folder in use by any build, main one first.

    Builds normally share one, but a build started outside the front end can
    keep its own; gamer profiles are looked for in all of them.
    """
    out: list[Path] = []
    for root in [content_root()] + [_toml_content_root(v.toml) for v in variants() if v.toml.is_file()] \
            + [DEFAULT_CONTENT_ROOT]:
        if root and root not in out and (root.is_dir() or not out):
            out.append(root)
    return out


def ensure_data_dirs() -> None:
    for d in (DATA_DIR, PROFILES_DIR, DISABLED_CONTENT_DIR, PATCH_DB_DIR, RUN_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    # logs used to live in the config folder (before 1.2.2)
    for old in ("xenia-manager.log", "xenia-manager.log.1", "hook.out", "watch.out"):
        try:
            (DATA_DIR / old).unlink()
        except OSError:
            pass
