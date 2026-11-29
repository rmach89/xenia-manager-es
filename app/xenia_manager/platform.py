"""Host OS detection and the paths each supported Xenia build uses.

Paths mirror what the host launchers write:
  * Batocera: batocera-launch emulators/xenia.py and xenia_edge.py
  * HippOS:   /usr/lib/hippos/emulatorlauncher_xenia.py and emulatorlauncher_extras.py
"""

from __future__ import annotations

import os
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


@lru_cache(maxsize=1)
def _host_variants() -> tuple[Variant, ...]:
    if detect_os() == "hippos":
        # HippOS keeps emulators in /userdata/emulators (bind-mounted at /opt/emulators):
        #   <name>/emulator  the program files      <name>/current  runtime + config
        # Its old regular "xenia" build now launches Xenia Canary.
        emu = HIPPOS_EMULATORS
        edge_dir = HOME / "configs" / "xenia-edge"
        return (
            Variant("xenia-canary", "Xenia Canary", emu / "xenia-canary/current/xenia-canary.config.toml",
                    emu / "xenia-canary/current/patches", emu / "xenia-canary/emulator"),
            Variant("xenia-edge", "Xenia Edge", edge_dir / "xenia-edge.config.toml",
                    edge_dir / "patches", emu / "xenia-edge"),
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


def content_root() -> Path:
    """Where Xenia keeps saves, DLC and title updates (Storage.content_root)."""
    from . import tomlio
    for v in variants():
        if v.toml.is_file():
            try:
                root = tomlio.load(v.toml).get("Storage", {}).get("content_root")
            except Exception:
                root = None
            if root:
                return Path(root)
    return DEFAULT_CONTENT_ROOT


def ensure_data_dirs() -> None:
    for d in (DATA_DIR, PROFILES_DIR, DISABLED_CONTENT_DIR, PATCH_DB_DIR, RUN_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    # logs used to live in the config folder (before 1.2.2)
    for old in ("xenia-manager.log", "xenia-manager.log.1", "hook.out", "watch.out"):
        try:
            (DATA_DIR / old).unlink()
        except OSError:
            pass
