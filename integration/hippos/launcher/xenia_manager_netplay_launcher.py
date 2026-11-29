"""Xenia Netplay emulator for HippOS's emulatorlauncher (native Linux build, no Wine).

Part of Xenia Manager (https://github.com/rmach89/xenia-manager-es), MIT.

HippOS loads emulator launchers from /opt/emulators/*/hippos/launcher/*.py
(/opt/emulators is /userdata/emulators). Xenia Manager links this file to
/userdata/emulators/xenia-netplay/hippos/launcher/, so "xenia-netplay"
becomes a normal Xbox 360 emulator that EmulationStation can start.

Netplay is Canary-based, so HippOS's own Xenia Canary config writer builds
the base config for this game (per-game Xenia options from hippos.conf);
Xenia Manager layers the game's profile on top, and the native Netplay
program starts the way HippOS starts native Xenia Edge.
"""

from __future__ import annotations

import sys
from pathlib import Path

import emulatorlauncher_xenia as hippos_xenia
from emulatorlauncher_registry import Emulator, register
from emulatorlauncher_shared import (
    LaunchContext,
    _build_game_env,
    _load_effective_hippos_conf,
    _run_game_command,
)

APP_DIR = "/userdata/system/xenia-manager"


def launch_xenia_netplay(ctx: LaunchContext) -> int:
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)
    from xenia_manager import netplay, xbox
    from xenia_manager import platform as xm_paths

    exe = netplay.exe_path()
    if exe is None or not netplay.installed():
        raise RuntimeError("Xenia Netplay (Linux) isn't installed. Install it from Xenia Manager > Xenia Netplay.")
    paths = xm_paths.netplay_paths()

    rom = Path(ctx.rom)
    if rom.suffix.lower() == ".xbox360":
        rom = xbox.resolve_playlist(rom)

    # HippOS's Canary config for this game becomes the base for Netplay's config
    _runtime, _prefix, canary_dir = hippos_xenia._write_xenia_config(ctx)
    cfg = netplay.prepare_config(str(ctx.rom), base_toml=canary_dir / hippos_xenia.XENIA_CONFIG_NAME)

    cache = xm_paths.USERDATA / "cache" / "xenia-netplay"
    cache.mkdir(parents=True, exist_ok=True)
    env = _build_game_env(_load_effective_hippos_conf(), ctx)
    env["SDL_JOYSTICK_HIDAPI"] = "0"

    cmd = [str(exe), f"--config={cfg}", str(rom)]
    result = _run_game_command(ctx, cmd, env, cwd=paths.home)
    return result.returncode


register(Emulator("xenia-netplay", launch_xenia_netplay, hotkeys="xenia-canary"))
