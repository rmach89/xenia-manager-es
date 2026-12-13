"""Start a game from Xenia Manager through the system's own launcher.

The game starts exactly as if it had been picked in EmulationStation: the
same launcher (batocera-launch on Batocera, emulatorlauncher on HippOS), the
same emulator choice (per game, else for all Xbox 360 games), and Xenia
Manager's launch hook applies the game's settings just as it does for a
front-end launch.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

from . import autologin, hook, library, platform as P, profiles

log = logging.getLogger("xenia_manager.play")

LAUNCHERS = {
    "batocera": ("batocera-launch", "emulatorlauncher"),
    "hippos": ("emulatorlauncher", "/usr/bin/emulatorlauncher"),
}


def launcher() -> Optional[str]:
    for name in LAUNCHERS.get(P.detect_os(), ()):
        found = shutil.which(name) or (name if name.startswith("/") and Path(name).exists() else None)
        if found:
            return found
    return None


def emulator_for(rom: str) -> Optional[str]:
    try:
        return profiles.get_game_emulator(Path(rom).name) or profiles.get_system_emulator()
    except Exception:
        return None


def builds(title_id: Optional[str]) -> list[tuple[str, str]]:
    """(build, label) for each Xenia build installed here that can start a
    game, in the order Canary, Edge, Netplay, Xenia. Netplay only for games
    its compatibility list has (or when that can't be told)."""
    from . import onlinedata
    order = ["xenia-canary", "xenia-edge", "xenia-netplay", "xenia"]
    have = {key for _, key in profiles.emulator_choices() if key}
    from . import netplay
    if netplay.installed():
        have.add("xenia-netplay")     # Batocera 42 to 43.1: started by Xenia Manager itself
    out = []
    for key in order:
        if key not in have:
            continue
        if key == "xenia-netplay" and onlinedata.netplay_supported(title_id) is False:
            continue
        out.append((key, profiles.EMULATOR_LABELS.get(key, key)))
    return out


def command(rom: str, emulator: Optional[str] = None) -> list[str]:
    exe = launcher()
    if not exe:
        raise RuntimeError("This system's game launcher wasn't found, so games can only be "
                           "started from EmulationStation.")
    cmd = [exe, "-system", "xbox360", "-rom", rom]
    if emulator:
        # just for this launch: the launchers let -emulator / -core win over
        # the game's own choice, which stays as it is in EmulationStation
        core = profiles._CORES.get(P.detect_os(), {}).get(emulator, emulator)
        cmd += ["-emulator", emulator, "-core", core]
    return cmd


def play(rom: str, profile_xuid: Optional[str] = None, emulator: Optional[str] = None) -> int:
    """Run the game and wait for it to end, with `emulator` (a build key,
    just for this launch) or the game's usual build. `profile_xuid` signs
    that gamer profile in as player 1 (and stays the automatic choice); ""
    signs nobody in; None leaves the automatic sign-in as it is."""
    if profile_xuid is not None:
        autologin.choose(profile_xuid)
    build = emulator or emulator_for(rom)
    if build == "xenia-netplay" and not P.netplay_in_launcher():
        # Batocera 42 to 43.1: their launcher can't start Netplay; run it
        # directly (with the console language, save backup and play time)
        from . import netplay
        log.info("play %s with Xenia Netplay, started directly", rom)
        return netplay.launch(rom)
    cmd = command(rom, emulator)
    log.info("play %s: %s (build %s)", rom, " ".join(cmd), build or "system default")
    if build == "xenia-netplay":
        # the Netplay plugin prepares everything itself
        from . import saves
        try:
            hook.apply_console_language(rom)
            saves.auto_backup(library.find(rom).title_id)
        except Exception as e:
            log.warning("automatic save backup failed: %s", e)
        return subprocess.call(cmd)
    proc = subprocess.Popen(cmd)
    # the same launch handling a front-end launch gets (settings, playtime);
    # on HippOS the background service may get there first: the lock in
    # handle_launch makes sure only one applies the settings
    worker = threading.Thread(target=hook.handle_launch, args=(rom, build, proc.pid),
                              daemon=True)
    worker.start()
    rc = proc.wait()
    worker.join(timeout=10)
    return rc


def can_play() -> bool:
    return launcher() is not None
