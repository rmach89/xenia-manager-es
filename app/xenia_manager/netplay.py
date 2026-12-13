"""Xenia Netplay (AdrianCassar/xenia-canary) support - native Linux build.

Neither Batocera nor HippOS ships Netplay, so Xenia Manager installs it (see
platform.netplay_paths for the folders). It uses Netplay's native Linux
build; nothing runs under Wine:

  * stable:  built for Linux by this project's GitHub Actions workflow
             (.github/workflows/build-netplay-linux.yml) and published as a
             "netplay-linux-<version>" release of rmach89/xenia-manager-es.
             It builds the latest Netplay release when that release supports
             Linux; releases up to v6.0.0 don't, so meanwhile it builds the
             newest commit of upstream's Netplay branch, kept permanently.
  * nightly: upstream's newest Linux CI build, via nightly.link.

How it starts:
  * Batocera: as the emulator "xenia-netplay", through a batocera-launch
    plugin that reuses Batocera's native Xenia Edge setup (Vulkan check,
    controllers, hotkeys) and swaps in the Netplay program.
  * HippOS: as the emulator "xenia-netplay", through a launcher HippOS loads
    from /userdata/emulators/xenia-netplay/hippos/launcher/. Also from the
    app (game page > Play with Xenia Netplay now).

Saves, DLC and title updates are shared with the other Xenia builds.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Optional

from . import library, patches, profiles, tomlio
from . import platform as P

log = logging.getLogger("xenia_manager.netplay")

UPSTREAM = "AdrianCassar/xenia-canary"
BUILDS_REPO = "rmach89/xenia-manager-es"              # where our Linux builds are published
BUILDS_API = f"https://api.github.com/repos/{BUILDS_REPO}/releases?per_page=30"
RELEASE_PREFIX = "netplay-linux-"
ASSET = "xenia_canary_netplay_linux.zip"
NIGHTLY_URL = ("https://nightly.link/AdrianCassar/xenia-canary/workflows/Orchestrator/"
               "netplay_canary_experimental/xenia_canary_netplay_linux.zip.zip")
PATCHES_ZIP = "https://github.com/AdrianCassar/Xenia-WebServices/archive/refs/heads/main.zip"
BINARY = "xenia_canary_netplay"
PATCH_DB = P.DATA_DIR / "patches-netplay"
UNDO_NAME = ".xm-last-profile.json"
# user files kept across updates (they live in the program folder on Batocera)
KEEP = {"patches", "portable.txt", "xenia-canary-netplay.config.toml", UNDO_NAME, "cache", "content"}
STAGING_SUFFIX = ".xm-staging"   # never ".new": HippOS's updater deletes those
UA = {"User-Agent": "xenia-manager-es"}


def _paths() -> P.NetplayPaths:
    return P.netplay_paths()


def _undo_file() -> Path:
    return _paths().home / UNDO_NAME


# ---- install state ---------------------------------------------------------------

def _migrate_legacy() -> None:
    """HippOS: an install from before 1.2.3 sat in /userdata/system/xenia-netplay.
    Its config and patches move to /userdata/emulators/xenia-netplay/current;
    its program was the Windows build, which is no longer used."""
    n = _paths()
    old = P.LEGACY_NETPLAY_DIR
    if not n.separate_home or not (old / ".xm-installed").is_file():
        return
    n.home.mkdir(parents=True, exist_ok=True)
    for name in KEEP:
        src = old / name
        dest = n.home / name
        if src.exists() and not dest.exists():
            shutil.move(str(src), str(dest))
    shutil.rmtree(old, ignore_errors=True)


def info() -> Optional[dict]:
    """Install record: {'version', 'channel', 'platform', 'missing_libs', ...}."""
    _migrate_legacy()
    try:
        return json.loads(_paths().marker.read_text())
    except (OSError, ValueError):
        return None


def windows_build_left() -> bool:
    """True when an older Xenia Manager installed Netplay's Windows build."""
    inf = info()
    return bool(inf) and inf.get("platform") != "linux"


def installed() -> bool:
    inf = info()
    return bool(inf) and inf.get("platform") == "linux" and exe_path() is not None


def exe_path() -> Optional[Path]:
    """The native Netplay program."""
    exe = _paths().program / BINARY
    return exe if exe.is_file() else None


def missing_libraries(exe: Optional[Path] = None) -> list[str]:
    """Shared libraries the program needs that this system lacks (from ldd)."""
    exe = exe or exe_path()
    if exe is None or not shutil.which("ldd"):
        return []
    try:
        out = subprocess.run(["ldd", str(exe)], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return sorted({ln.split("=>")[0].strip() for ln in out.splitlines() if "not found" in ln})


# ---- downloads -------------------------------------------------------------------

def _get(url: str, timeout: float = 60) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def latest_release() -> tuple[str, str]:
    """(version, download url) of the newest Linux build we publish.

    Versions are upstream release tags (v7.0.0) or, while no release can be
    built for Linux, <release>-<commits since>-g<commit> (v6.0.0-123-gb16200a).
    The most recently published build wins."""
    rels = json.loads(_get(BUILDS_API, 30))
    best: Optional[tuple[str, str, str]] = None
    for rel in rels:
        tag = rel.get("tag_name", "")
        if not tag.startswith(RELEASE_PREFIX) or rel.get("draft"):
            continue
        url = next((a["browser_download_url"] for a in rel.get("assets", []) if a.get("name") == ASSET), None)
        if not url:
            continue
        when = rel.get("published_at") or rel.get("created_at") or ""
        if best is None or when > best[0]:
            best = (when, tag[len(RELEASE_PREFIX):], url)
    if best is None:
        raise RuntimeError("No Linux build of Xenia Netplay has been published yet. "
                           "Try the nightly build, or check the project's Actions page.")
    return best[1], best[2]


def check_update() -> tuple[Optional[str], str]:
    cur = (info() or {}).get("version")
    tag, _ = latest_release()
    return cur, tag


def _download(url: str, progress=None) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        buf = io.BytesIO()
        while chunk := resp.read(512 * 1024):
            buf.write(chunk)
            if progress:
                progress(buf.tell(), total)
    return buf.getvalue()


def _extract(data: bytes, dest: Path) -> None:
    """Unpack a build zip. nightly.link wraps the CI artifact in another zip,
    and some archives put everything in one folder; handle both."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        zf.extractall(dest)
    for _ in range(3):
        entries = list(dest.iterdir())
        if len(entries) == 1 and entries[0].is_dir():
            inner = entries[0]
            for e in inner.iterdir():
                shutil.move(str(e), str(dest / e.name))
            inner.rmdir()
            continue
        inner_zips = [e for e in entries if e.suffix == ".zip"]
        if len(entries) == 1 and inner_zips:
            data = inner_zips[0].read_bytes()
            inner_zips[0].unlink()
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                zf.extractall(dest)
            continue
        break


def install(channel: str = "stable", progress=None) -> str:
    """Install or update Netplay's Linux build. Keeps its config and patches."""
    if channel == "nightly":
        tag, url = time.strftime("nightly-%Y%m%d"), NIGHTLY_URL
    else:
        tag, url = latest_release()
    data = _download(url, progress)
    _migrate_legacy()
    n = _paths()
    new = n.program.with_name(n.program.name + STAGING_SUFFIX)
    if new.exists():
        shutil.rmtree(new)
    new.mkdir(parents=True)
    _extract(data, new)
    exe = new / BINARY
    if not exe.is_file():
        found = sorted(p for p in new.iterdir() if p.is_file() and p.name.startswith("xenia_canary") and not p.suffix)
        if found:
            found[0].rename(exe)
    if not exe.is_file():
        shutil.rmtree(new)
        raise RuntimeError("The download didn't contain the Linux Xenia Netplay program.")
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)   # zips drop the exec bit
    if n.program.is_dir():
        if not n.separate_home:          # Batocera: user files sit next to the program
            for name in KEEP:
                src = n.program / name
                if src.exists():
                    dst = new / name
                    if dst.exists():
                        shutil.rmtree(dst) if dst.is_dir() else dst.unlink()
                    shutil.move(str(src), str(dst))
        shutil.rmtree(n.program)
    new.rename(n.program)
    _prepare_home(n)
    # Netplay's server: never the build's LAN placeholder (see _fix_server)
    try:
        data = _load_toml()
        _fix_server(data)
        tomlio.save(n.toml, data)
    except Exception as e:
        log.warning("Netplay server: %s", e)
    # the Windows build's Wine prefix (HippOS) is no longer needed
    shutil.rmtree(P.USERDATA / "wine-bottles" / "xenia-netplay", ignore_errors=True)
    missing = missing_libraries(n.program / BINARY)
    n.marker.write_text(json.dumps({"version": tag, "channel": channel, "platform": "linux",
                                    "installed": int(time.time()), "missing_libs": missing}))
    link_hippos_launcher()
    _update_es_menu()
    update_menu_entry()
    return tag


# ---- desktop menu entry (F1 on Batocera, the desktops' start menu) -------------------

MENU_ENTRY = "xenia-netplay.desktop"


def menu_entry_links() -> list[Path]:
    """Where the menu entry is linked: F1's apps folder (root's, HOME=/userdata/system;
    BUA's KDE Plasma reads it too) and, on HippOS, its desktops' (HOME=/userdata)."""
    links = [P.HOME / ".local/share/applications" / MENU_ENTRY]
    if P.detect_os() == "hippos":
        links.append(P.USERDATA / ".local/share/applications" / MENU_ENTRY)
    return links


def update_menu_entry() -> None:
    """Link the entry while Netplay is installed, remove it otherwise. The
    service does the same at boot."""
    source = P.APP_DIR / "integration" / "desktop" / MENU_ENTRY
    want = installed() and source.is_file()
    for link in menu_entry_links():
        try:
            if want:
                link.parent.mkdir(parents=True, exist_ok=True)
                if link.is_symlink() or link.exists():
                    if link.is_symlink() and os.readlink(link) == str(source):
                        continue
                    link.unlink()
                link.symlink_to(source)
            elif link.is_symlink() and os.readlink(link).startswith(str(P.APP_DIR) + "/"):
                link.unlink()
        except OSError as e:
            log.warning("menu entry %s: %s", link, e)


def _update_es_menu() -> str:
    """List (or stop listing) Netplay in EmulationStation's emulator menu."""
    try:
        from . import esmenu
        r = esmenu.update()
        if r:
            log.info("EmulationStation emulator menu: Netplay %s", r)
        return r
    except Exception as e:  # never fail an install over the menu
        log.warning("EmulationStation emulator menu: %s", e)
        return ""


def _prepare_home(n: P.NetplayPaths) -> None:
    n.home.mkdir(parents=True, exist_ok=True)
    n.patches.mkdir(exist_ok=True)
    for old in n.home.glob("*.exe"):          # links to the old Windows build
        if old.is_symlink():
            old.unlink()


def uninstall() -> None:
    for folder in (_paths().root, P.LEGACY_NETPLAY_DIR):
        if folder.exists():
            shutil.rmtree(folder)
    shutil.rmtree(P.USERDATA / "wine-bottles" / "xenia-netplay", ignore_errors=True)
    profiles.set_system_emulator(None, only_if="xenia-netplay")
    for prof in profiles.all_profiles():
        if prof.emulator == "xenia-netplay":
            prof.emulator = None
            profiles.save(prof)
            if prof.rom:
                profiles.set_game_emulator(Path(prof.rom).name, None)
    # games set to Netplay in EmulationStation's own menu, and the menu entry
    try:
        from . import esmenu
        esmenu.forget_netplay_choices()
    except Exception as e:
        log.warning("EmulationStation choices: %s", e)
    _update_es_menu()
    update_menu_entry()


def download_patches(progress=None) -> int:
    """Netplay-specific patches from AdrianCassar/Xenia-WebServices."""
    data = _download(PATCHES_ZIP, progress)
    tmp = PATCH_DB.with_name("patches-netplay.xm-staging")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    n = 0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for m in zf.infolist():
            parts = m.filename.split("/")
            if len(parts) == 3 and parts[1] == "patches" and parts[2].endswith(".patch.toml"):
                (tmp / parts[2]).write_bytes(zf.read(m))
                n += 1
    if not n:
        shutil.rmtree(tmp)
        raise RuntimeError("No Netplay patches found in the download.")
    if PATCH_DB.exists():
        shutil.rmtree(PATCH_DB)
    tmp.rename(PATCH_DB)
    return n


# ---- HippOS registration ------------------------------------------------------------

LAUNCHER_NAME = "xenia_manager_netplay_launcher.py"


def hippos_launcher_link() -> Path:
    """Where HippOS looks for this emulator's launcher:
    /userdata/emulators/xenia-netplay/hippos/launcher/ (= /opt/emulators/...)."""
    return _paths().root / "hippos" / "launcher" / LAUNCHER_NAME


def link_hippos_launcher() -> bool:
    """Register Netplay with HippOS's emulatorlauncher (HippOS only)."""
    if P.detect_os() != "hippos" or not _paths().marker.exists():
        return False
    src = P.APP_DIR / "integration" / "hippos" / "launcher" / LAUNCHER_NAME
    link = hippos_launcher_link()
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(src)
    return True


# ---- config -------------------------------------------------------------------------

def _shared_content() -> Path:
    """The content folder every build shares (profiles, saves, updates)."""
    from . import sharedcontent
    return sharedcontent.shared_root()


def base_settings() -> dict[str, Any]:
    cache = P.USERDATA / "cache" / "xenia-netplay"
    cache.mkdir(parents=True, exist_ok=True)
    return {
        "Display.fullscreen": True,
        "HID.hid": "sdl",
        "GPU.gpu": "vulkan",
        "General.discord": False,
        "Storage.content_root": str(_shared_content()),
        "Storage.storage_root": str(_paths().home),
        "Storage.cache_root": str(cache),
        "Storage.mount_scratch": True,
        "Memory.protect_zero": False,
        "CPU.break_on_unimplemented_instructions": False,
        "Logging.log_level": 1,
    }


# Settings Netplay's Linux build can't run with: the value(s) here make it abort
# (SIGABRT right after listing the Vulkan devices). Edge's config carries
# [APU] use_dedicated_xma_thread = false, and a game's profile can set it too.
# Dropped from Netplay's config, so Netplay uses its own default instead.
NETPLAY_UNSUPPORTED: dict[str, tuple] = {"APU.use_dedicated_xma_thread": (False,)}


# The Netplay server. The Linux build's default address is a LAN placeholder:
# where nothing answers there, Netplay sits on a black screen until the
# connection times out, then plays without its server. The public server is
# the first entry of its own api_list (and PUBLIC_SERVER when that is empty).
BUILD_DEFAULT_SERVER = "192.168.0.1:36000/"
PUBLIC_SERVER = "https://xenia-netplay-2a0298c0e3f4.herokuapp.com/"
SERVER_FILE = P.DATA_DIR / "netplay-server"      # a server picked in Xenia Manager


def server_list(data: Optional[dict] = None) -> list[str]:
    """The servers Netplay knows (Live.api_list), public server first if missing."""
    if data is None:
        data = _load_toml()
    raw = tomlio.get_path(data, "Live.api_list", "") or ""
    found = [x.strip() for x in str(raw).split(",") if x.strip()]
    return found or [PUBLIC_SERVER]


def chosen_server() -> str:
    """The server picked on the Netplay screen, or "" (automatic)."""
    try:
        return SERVER_FILE.read_text().strip()
    except OSError:
        return ""


def normalize_server(addr: str) -> str:
    """Netplay adds "v1/..." straight after the address: it must end in "/"."""
    addr = addr.strip()
    return addr if not addr or addr.endswith("/") else addr + "/"


def set_server(addr: str) -> None:
    """Remember a server ("" = automatic: the public server, unless Netplay's
    config already names another one) and write it to Netplay's config."""
    addr = normalize_server(addr)
    SERVER_FILE.parent.mkdir(parents=True, exist_ok=True)
    if addr:
        SERVER_FILE.write_text(addr + "\n")
    elif SERVER_FILE.exists():
        SERVER_FILE.unlink()
    data = _load_toml()
    if not addr:
        tomlio.del_path(data, "Live.api_address")
    _fix_server(data)
    _paths().home.mkdir(parents=True, exist_ok=True)
    tomlio.save(_paths().toml, data)


def current_server() -> str:
    data = _load_toml()
    _fix_server(data)
    return str(tomlio.get_path(data, "Live.api_address", "") or "")


def _fix_server(data: dict) -> dict:
    """The server Netplay connects to: the one picked in Xenia Manager; else an
    address the user set in Netplay's config is kept; a missing or empty one,
    or the build's LAN placeholder, becomes the public server."""
    picked = chosen_server()
    if picked:
        tomlio.set_path(data, "Live.api_address", picked)
        return data
    addr = str(tomlio.get_path(data, "Live.api_address", "") or "").strip()
    if not addr or addr == BUILD_DEFAULT_SERVER:
        tomlio.set_path(data, "Live.api_address", server_list(data)[0])
    return data


def _load_toml() -> dict:
    if _paths().toml.is_file():
        try:
            return tomlio.load(_paths().toml)
        except Exception:
            pass
    return {}


def _drop_unsupported(data: dict) -> dict:
    for key, bad in NETPLAY_UNSUPPORTED.items():
        val = tomlio.get_path(data, key, None)
        if val is not None and any(val is b or (type(val) is type(b) and val == b) for b in bad):
            tomlio.del_path(data, key)
            log.info("Netplay: left out %s = %r (Netplay's Linux build stops with it)", key, val)
    return data


def _base_config(base_toml: Optional[Path] = None) -> dict:
    """Netplay's saved config with the last game's profile undone, the host's
    Xenia settings (when given) and the settings every launch needs."""
    # Edge may still hold gamer profiles and saves in its own folder: bring
    # them into the shared one first, so Netplay sees them
    from . import sharedcontent
    sharedcontent.unify_quietly()
    data: dict = {}
    if _paths().toml.is_file():
        try:
            data = tomlio.load(_paths().toml)
        except Exception:
            data = {}
    # undo the previous game's profile so it doesn't leak into this one
    try:
        for key, prev in json.loads(_undo_file().read_text()).items():
            if prev == "__xm_missing__":
                tomlio.del_path(data, key)
            else:
                tomlio.set_path(data, key, prev)
    except (OSError, ValueError):
        pass
    if base_toml and base_toml.is_file():
        try:
            base = tomlio.load(base_toml)
            for dotted, val in tomlio.flatten(base).items():
                if not dotted.startswith(("Netplay.", "Live.")):
                    tomlio.set_path(data, dotted, val)
        except Exception:
            pass
    for k, v in base_settings().items():
        tomlio.set_path(data, k, v)
    # the profile chosen to sign in automatically (the Canary base may carry an empty one)
    from . import autologin
    if autologin.target() and not str(tomlio.get_path(data, autologin.KEY, "") or ""):
        tomlio.set_path(data, autologin.KEY, autologin.target())
    _fix_server(data)
    return _drop_unsupported(data)


def prepare_config(rom: str, base_toml: Optional[Path] = None, es_values: bool = False) -> Path:
    """Write Netplay's config for this launch: the host's Xenia settings
    (when given), Netplay's own saved keys, then this game's profile."""
    data = _base_config(base_toml)
    game = library.find(rom)
    # Netplay's launchers read EmulationStation's options for the build they
    # build on (Edge on Batocera, Canary on HippOS); leave those to them.
    settings = profiles.effective_settings(game.key, arcade=game.is_arcade, build="xenia-netplay",
                                           rom_name=Path(rom).name)
    if es_values:
        # started straight from the app: no system launcher has applied
        # EmulationStation's options, so apply them here (all games, then this game)
        from . import essync
        es = {**essync.all_for(None, "xenia-netplay"), **essync.all_for(Path(rom).name, "xenia-netplay")}
        settings = {**es, **settings}
    prof = profiles.load(game.key)
    selection = {f: s for f, s in prof.patches.items() if s}
    if any(any(s.values()) for s in selection.values()):
        settings["General.apply_patches"] = True
    undo: dict = {}
    for dotted, val in settings.items():
        for key in dotted.split("+"):
            prev = tomlio.set_path(data, key, val)
            undo.setdefault(key, "__xm_missing__" if prev is tomlio.MISSING else prev)
    _drop_unsupported(data)
    _paths().home.mkdir(parents=True, exist_ok=True)
    tomlio.save(_paths().toml, data)
    _undo_file().write_text(json.dumps(undo))
    if selection:
        v = P.variant("xenia-netplay")
        if v:
            patches.apply(v, selection, prof.patch_values)
    return _paths().toml


# ---- direct launch (from the app) ------------------------------------------------------

def _host_base_toml() -> Optional[Path]:
    """The config of the build Netplay builds on (Edge on Batocera, Canary on HippOS)."""
    if P.detect_os() == "hippos":
        return P.HIPPOS_EMULATORS / "xenia-canary" / "current" / "xenia-canary.config.toml"
    if P.detect_os() == "batocera" and P.batocera_launch():
        return P.HOME / "configs" / "Xenia" / "xenia-edge.config.toml"
    return None     # Batocera 42 to 43.1: no Edge; Canary there is the Windows build


def launch_command(rom: str) -> tuple[list[str], dict[str, str]]:
    exe = exe_path()
    if exe is None or not installed():
        raise RuntimeError("Xenia Netplay (Linux) isn't installed. Install it from Xenia Manager > Xenia Netplay.")
    target = rom
    if rom.lower().endswith(".xbox360"):
        from . import xbox
        target = str(xbox.resolve_playlist(Path(rom)))
    cfg = prepare_config(rom, base_toml=_host_base_toml(), es_values=True)
    env = dict(os.environ, SDL_JOYSTICK_HIDAPI="0")
    return [str(exe), f"--config={cfg}", target], env


def plain_command() -> tuple[list[str], dict[str, str]]:
    """Netplay on its own, in a window, from the desktop menu (F1, the start
    menu): to sign in, change settings or open a game from its File menu.
    Uses the same shared settings as a game launch, without a game's profile."""
    exe = exe_path()
    if exe is None or not installed():
        raise RuntimeError("Xenia Netplay (Linux) isn't installed. Install it from Xenia Manager > Xenia Netplay.")
    data = _base_config(_host_base_toml())
    _paths().home.mkdir(parents=True, exist_ok=True)
    tomlio.save(_paths().toml, data)
    _undo_file().write_text("{}")     # the last game's profile is undone now
    env = dict(os.environ, SDL_JOYSTICK_HIDAPI="0")
    return [str(exe), f"--config={_paths().toml}", "--fullscreen=false"], env


def launch_plain() -> int:
    cmd, env = plain_command()
    return subprocess.call(cmd, env=env, cwd=str(_paths().home))


def launch(rom: str) -> int:
    from . import playtime
    cmd, env = launch_command(rom)
    game = library.find(rom)
    from . import hook, saves
    try:
        hook.apply_console_language(rom)
    except Exception as e:
        log.warning("console language failed: %s", e)
    try:
        saves.auto_backup(game.title_id)
    except Exception as e:
        log.warning("automatic save backup failed: %s", e)
    start = time.time()
    try:
        return subprocess.call(cmd, env=env, cwd=str(_paths().home))
    finally:
        playtime.record(game.key, time.time() - start)
