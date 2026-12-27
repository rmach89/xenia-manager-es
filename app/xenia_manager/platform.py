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
USER_PATCH_DIR = DATA_DIR / "patches-user"             # patches you add yourself
RUN_DIR = DATA_DIR / "run"                             # launch-time restore state
LOGS_DIR = HOME / "logs"                               # all logs live here (system log folder)
LOG_FILE = LOGS_DIR / "xenia-manager.log"              # launches, applied settings, app errors
HOOK_LOG = LOGS_DIR / "xenia-manager-hook.log"         # raw output of the Batocera game-start helper
WATCH_LOG = LOGS_DIR / "xenia-manager-watch.log"       # raw output of the HippOS launch watcher
INSTALL_LOG = LOGS_DIR / "xenia-manager-install.log"   # installer / updater / uninstaller output
BACKUP_DIR = USERDATA / "saves" / "xenia-manager" / "backups"
EXPORT_DIR = USERDATA / "saves" / "xenia-manager" / "exports"
INBOX_DIR = USERDATA / "updates_dlc" / "xbox360-content"   # drop DLC / TUs here (never moved out)
INBOX_UPDATES = INBOX_DIR / "updates"
INBOX_DLC = INBOX_DIR / "dlc"
OLD_INBOX_DIR = USERDATA / "xbox360-content"           # the drop folder before 1.16.12: still read, removed once empty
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


@lru_cache(maxsize=1)
def batocera_launch() -> bool:
    """Batocera 44's launcher (batocera-launch) is here. Batocera 42 to 43.1
    start games with configgen's emulatorlauncher, which only knows its own
    emulators: Netplay can't be an EmulationStation emulator there, and a few
    options EmulationStation shows on 44 aren't read by the launcher."""
    forced = os.environ.get("XM_BATOCERA_LAUNCH")
    if forced is not None:
        return forced == "1"
    return detect_os() == "batocera" and shutil.which("batocera-launch") is not None


def netplay_in_launcher() -> bool:
    """Netplay can be picked in EmulationStation and started by the system's
    launcher (HippOS; Batocera 44+ through the Netplay plugin)."""
    os_name = detect_os()
    return os_name == "hippos" or (os_name == "batocera" and batocera_launch())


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


def _user_xenia_dirs() -> list[Path]:
    """Where Xenia keeps its files when started without a storage root:
    $XDG_DATA_HOME/Xenia, else $HOME/Xenia (xenia_main.cc / GetUserFolder)."""
    dirs = []
    for var in ("XDG_DATA_HOME", "HOME"):
        v = os.environ.get(var)
        if v:
            dirs.append(Path(v) / "Xenia")
    # HippOS sets XDG_DATA_HOME=/userdata/.local/share for its desktop, but
    # this app may run without it (service, front end), so name it outright
    dirs += [USERDATA / ".local" / "share" / "Xenia", USERDATA / "Xenia",
             HOME / "Xenia", HOME / ".local" / "share" / "Xenia"]
    for base in (Path("/home"),):
        try:
            dirs += [d / "Xenia" for d in base.iterdir() if d.is_dir()]
            dirs += [d / ".local" / "share" / "Xenia" for d in base.iterdir() if d.is_dir()]
        except OSError:
            pass
    out: list[Path] = []
    for d in dirs:
        if d not in out:
            out.append(d)
    return out


def edge_log_roots(program: Optional[Path] = None) -> dict[str, Path]:
    """The storage and content folders Edge last used, from its own log.

    Edge always writes xenia.log next to its program and logs
    "Storage root: ..." and "Content root: ..." on every start, with the
    user name in paths replaced by $USER.
    """
    program = program or _hippos_edge_marker()
    logs = [program.parent / "xenia.log"]
    try:
        logs.append(program.resolve().parent / "xenia.log")
    except OSError:
        pass
    try:
        import getpass
        user = os.environ.get("USER") or getpass.getuser()
    except Exception:
        user = ""
    out: dict[str, Path] = {}
    for log in logs:
        try:
            with open(log, "r", errors="replace") as fh:
                head = fh.read(256 * 1024)        # these come first, right after start-up
        except OSError:
            continue
        for key, label in (("storage", "Storage root: "), ("content", "Content root: ")):
            i = head.rfind(label)
            if i < 0:
                continue
            value = head[i + len(label):].splitlines()[0].strip()
            if user:
                value = "/".join(user if part == "$USER" else part for part in value.split("/"))
            if value.startswith("/"):
                out[key] = Path(value)
        if out:
            break
    return out


def _hippos_edge_toml() -> Path:
    """Where Xenia Edge keeps its config on this HippOS install.

    Edge reads <storage_root>/xenia-edge.config.toml. First choice is the
    storage root Edge itself logged on its last start; otherwise the most
    recently written config among HippOS's launcher folder, the Edge program
    folder and Xenia's per-user folder ($HOME/Xenia) wins.
    """
    name = "xenia-edge.config.toml"
    logged = edge_log_roots().get("storage")
    if logged and (logged / name).is_file():
        return logged / name
    edge = HIPPOS_EMULATORS / "xenia-edge"
    found = _walk_find(edge, {name}, 4) + _walk_find(HOME / "configs", {name}, 2)
    for d in _user_xenia_dirs():
        if (d / name).is_file():
            found.append(d / name)
    return _newest(found) or (logged / name if logged else HOME / "configs" / "xenia-edge" / name)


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
    logged = [edge_log_roots().get("content")] if detect_os() == "hippos" else []
    for root in [content_root()] + [_toml_content_root(v.toml) for v in variants() if v.toml.is_file()] \
            + logged + [DEFAULT_CONTENT_ROOT]:
        if root and root not in out and (root.is_dir() or not out):
            out.append(root)
    return out


# where removable drives are mounted: Batocera /media/<name>; HippOS (udisks2)
# /run/media/<user>/<name>, or /media/<name> when shared
USB_ROOTS = [Path("/media"), Path("/run/media")]


def usb_drives() -> list[tuple[str, Path]]:
    """(name, folder) for each mounted USB drive."""
    out: list[tuple[str, Path]] = []
    for root in USB_ROOTS:
        try:
            entries = sorted(root.iterdir())
        except OSError:
            continue
        for d in entries:
            if d.name.startswith(".") or not d.is_dir():
                continue
            # /run/media/<user>/<drive>: one level deeper
            if root.parts[-2:] == ("run", "media"):
                try:
                    subs = sorted(x for x in d.iterdir() if x.is_dir() and not x.name.startswith("."))
                except OSError:
                    continue
                out += [(x.name, x) for x in subs if _mounted(x)]
            elif _mounted(d):
                out.append((d.name, d))
    return out


def _mounted(path: Path) -> bool:
    """A mounted drive (tests may point USB_ROOTS at plain folders)."""
    return os.path.ismount(path) or os.environ.get("XM_USB_ANY_FOLDER") == "1"


def ensure_data_dirs() -> None:
    for d in (DATA_DIR, PROFILES_DIR, DISABLED_CONTENT_DIR, PATCH_DB_DIR, RUN_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)
    # logs used to live in the config folder (before 1.2.2)
    for old in ("xenia-manager.log", "xenia-manager.log.1", "hook.out", "watch.out"):
        try:
            (DATA_DIR / old).unlink()
        except OSError:
            pass
