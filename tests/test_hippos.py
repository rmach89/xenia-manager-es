"""HippOS layout: emulators live in /userdata/emulators (bind-mounted at
/opt/emulators); Netplay launches through HippOS's Canary launcher.

Run from the repo root:  python3 tests/test_hippos.py
"""

import io
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402  (sets XM_USERDATA to a temp dir)

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import netplay, profiles  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
P._host_variants.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


emu = P.USERDATA / "emulators"
check([v.key for v in P.variants()] == ["xenia-canary", "xenia-edge", "xenia-netplay"], P.variants())
canary = P.variant("xenia-canary")
check(canary.toml == emu / "xenia-canary/current/xenia-canary.config.toml")
check(canary.installed_marker == emu / "xenia-canary/emulator" and not canary.installed)
(emu / "xenia-canary/emulator").mkdir(parents=True)
check(canary.installed)
check(P.variant("xenia") is None)                      # folded into Canary on HippOS
check(P.shipped_patch_dirs() == [emu / "xenia-canary/emulator/patches"])
check(not str(P.NETPLAY_DIR).startswith(str(emu)))     # HippOS's updater prunes /userdata/emulators

# Netplay goes through HippOS's Canary launcher when it exists
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as zf:
    zf.writestr("xenia_canary_netplay.exe", b"MZ")
netplay.latest_release = lambda: ("v6.0.0", "x")
netplay._download = lambda url, progress=None: buf.getvalue()
netplay.install()
check(not (P.HOME / "xenia-netplay.new").exists() and not any(emu.glob("*.new")))
P.ROMS_DIR.mkdir(parents=True, exist_ok=True)
rom = P.ROMS_DIR / "Halo.iso"
tc.make_iso(rom, tc.TID)
launcher = emu / "xenia-canary/bin/xenia-canary"
netplay.HIPPOS_CANARY_LAUNCHER = launcher
try:
    netplay.launch_command(str(rom))
    check(False, "should need wine or the launcher")
except RuntimeError as e:
    check("Wine was not found at /opt/wine-builds/wine-proton/bin/wine" in str(e), e)
launcher.parent.mkdir(parents=True)
launcher.write_text("#!/bin/bash\n")
cmd, env = netplay.launch_command(str(rom))
check(cmd == [str(launcher), "--config", "z:" + str(P.NETPLAY_TOML), f"z:{rom}"], cmd)
check(env["XENIA_EXE"] == str(netplay.exe_path()) and env["XENIA_HOME"] == str(P.NETPLAY_DIR), env)
check(env["XENIA_PREFIX"] == str(P.USERDATA / "wine-bottles" / "xenia-netplay"))
check(("Xenia Netplay", "xenia-netplay") in profiles.emulator_choices())

print(f"all {ok} HippOS checks passed")
shutil.rmtree(P.USERDATA, ignore_errors=True)
