"""Batocera 42 to 43.1 (configgen's emulatorlauncher) and 44+ (batocera-launch).
Run:  python3 tests/test_batocera_versions.py"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402,F401

from xenia_manager import esmenu, essync, netplay, play, profiles  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def as_batocera(new_launcher: bool) -> None:
    os.environ["XM_PLATFORM"] = "batocera"
    os.environ["XM_BATOCERA_LAUNCH"] = "1" if new_launcher else "0"
    P.detect_os.cache_clear()
    P.batocera_launch.cache_clear()


# Netplay installed (Linux build)
n = P.netplay_paths()
n.program.mkdir(parents=True, exist_ok=True)
exe = n.program / netplay.BINARY
exe.write_text("#!/bin/sh\n")
exe.chmod(0o755)
n.marker.write_text(json.dumps({"version": "t", "platform": "linux"}))
netplay.exe_path = lambda: exe
# an EmulationStation system list with an Xbox 360 system
profiles.BATOCERA_CONF.parent.mkdir(parents=True, exist_ok=True)
profiles.BATOCERA_CONF.write_text("xbox360.emulator=xenia-canary\n")

# ---- Batocera 44: Netplay is an EmulationStation emulator --------------------------------
as_batocera(True)
check(P.batocera_launch() and P.netplay_in_launcher())
check("xenia-netplay" in [k for _, k in profiles.emulator_choices()])
check(esmenu._netplay_installed())
check(netplay._host_base_toml() == P.HOME / "configs/Xenia/xenia-edge.config.toml")
check(essync.handled_by_es("Display.postprocess_antialiasing", "xenia-canary"))      # 44's launcher reads it

# ---- Batocera 42 / 43 / 43.1: configgen can't start Netplay ------------------------------
as_batocera(False)
check(not P.batocera_launch() and not P.netplay_in_launcher())
check("xenia-netplay" not in [k for _, k in profiles.emulator_choices()])     # not an ES emulator
check(not esmenu._netplay_installed())                                          # nor in ES's menu
check(netplay._host_base_toml() is None)          # no Edge; Canary is the Windows build there
# Xenia Manager still offers it, and starts it directly
check("xenia-netplay" in [k for k, _ in play.builds(None)])
called = {}
netplay.launch = lambda rom: called.setdefault("rom", rom) and 0
play.command = lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not use the launcher"))
check(play.play("/userdata/roms/xbox360/game.iso", emulator="xenia-netplay") == 0)
check(called.get("rom") == "/userdata/roms/xbox360/game.iso")
play.launcher = lambda: "/usr/bin/emulatorlauncher"      # 42 to 43.1 have configgen's launcher
check(play.can_play())
# post-processing: configgen doesn't read these keys, so Xenia Manager applies them
check(not essync.handled_by_es("Display.postprocess_antialiasing", "xenia-canary"))
check(not essync.handled_by_es("Display.postprocess_scaling_and_sharpening", "xenia"))
check(essync.handled_by_es("GPU.vsync", "xenia-canary"))                         # read since long before 42
# the ES menu files are removed if they were written before
esmenu.BATOCERA_FILE.parent.mkdir(parents=True, exist_ok=True)
esmenu.BATOCERA_FILE.write_text("<systemList/>")
esmenu.BATOCERA_FEATURES.write_text("<features/>")
check(esmenu.update() == "removed" and not esmenu.BATOCERA_FILE.exists())

print(f"all {ok} Batocera version checks passed")
