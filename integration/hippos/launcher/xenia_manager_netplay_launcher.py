"""Xenia Netplay emulator for HippOS's emulatorlauncher.

Part of Xenia Manager (https://github.com/rmach89/xenia-manager-es), MIT.

HippOS loads emulator launchers from /opt/emulators/*/hippos/launcher/*.py
(/opt/emulators is /userdata/emulators). Xenia Manager links this file to
/userdata/emulators/xenia-netplay/hippos/launcher/, so "xenia-netplay"
becomes a normal Xbox 360 emulator that EmulationStation can start.

It follows HippOS's own Xenia Canary launch: HippOS writes its Xenia config
for this game (per-game Xenia options from hippos.conf), Xenia Manager layers
the game's profile on top for Netplay, and HippOS's Canary launcher script
runs the Netplay program with the same Wine / DXVK / VKD3D setup.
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
    _require_emulator_bin,
    _run_game_command,
)

APP_DIR = "/userdata/system/xenia-manager"


def launch_xenia_netplay(ctx: LaunchContext) -> int:
    if APP_DIR not in sys.path:
        sys.path.insert(0, APP_DIR)
    from xenia_manager import netplay, xbox
    from xenia_manager import platform as xm_paths

    exe = netplay.exe_path()
    if exe is None:
        raise RuntimeError("Xenia Netplay isn't installed. Install it from Xenia Manager > Xenia Netplay.")
    paths = xm_paths.netplay_paths()
    launcher = _require_emulator_bin("xenia-canary")      # HippOS's Canary launcher script

    rom = Path(ctx.rom)
    if rom.suffix.lower() == ".xbox360":
        rom = xbox.resolve_playlist(rom)

    # HippOS's Canary config for this game becomes the base for Netplay's config
    _runtime, _prefix, canary_dir = hippos_xenia._write_xenia_config(ctx)
    cfg = netplay.prepare_config(str(ctx.rom), base_toml=canary_dir / hippos_xenia.XENIA_CONFIG_NAME)

    home_exe = paths.home / exe.name
    prefix = xm_paths.USERDATA / "wine-bottles" / "xenia-netplay"
    prefix.mkdir(parents=True, exist_ok=True)
    cache = xm_paths.USERDATA / "cache" / "xenia-netplay"
    cache.mkdir(parents=True, exist_ok=True)

    env = _build_game_env(_load_effective_hippos_conf(), ctx)
    env["HOME"] = str(xm_paths.HOME)
    env["XENIA_HOME"] = str(paths.home)
    env["XENIA_PREFIX"] = str(prefix)
    env["XENIA_EXE"] = str(home_exe if home_exe.exists() else exe)
    env["WINEPREFIX"] = str(prefix)
    env["WINEARCH"] = "win64"
    env["WINEDEBUG"] = "-all"
    env["WINEDLLOVERRIDES"] = hippos_xenia.WINE_NO_INSTALLER_PROMPTS
    env["VKD3D_SHADER_CACHE_PATH"] = str(cache)
    env["SDL_JOYSTICK_HIDAPI"] = "0"
    env["LD_LIBRARY_PATH"] = f'/usr/lib:{env.get("LD_LIBRARY_PATH", "")}'
    env["LIBGL_DRIVERS_PATH"] = "/usr/lib/dri"
    if Path("/var/tmp/hippos-nvidia.prime").exists():
        for k in ("__NV_PRIME_RENDER_OFFLOAD", "__VK_LAYER_NV_optimus", "__GLX_VENDOR_LIBRARY_NAME"):
            env.pop(k, None)
        env["VK_ICD_FILENAMES"] = "/usr/share/vulkan/icd.d/nvidia_icd.x86_64.json"
        env["VK_LAYER_PATH"] = "/usr/share/vulkan/explicit_layer.d"

    cmd = [str(launcher), "--config", netplay.winpath(cfg), netplay.winpath(rom)]
    result = _run_game_command(ctx, cmd, env, cwd=paths.home)
    return result.returncode


register(Emulator("xenia-netplay", launch_xenia_netplay, hotkeys="xenia-canary"))
