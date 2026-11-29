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
from xenia_manager import netplay, profiles, tomlio  # noqa: E402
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
n = P.netplay_paths()
check(n.root == emu / "xenia-netplay" and n.program == n.root / "emulator" and n.home == n.root / "current", n)
check(n.toml == n.home / "xenia-canary-netplay.config.toml" and n.patches == n.home / "patches")

# an install from before 1.2.3 in /userdata/system/xenia-netplay is moved over
old = P.LEGACY_NETPLAY_DIR
old.mkdir(parents=True)
(old / "xenia_canary_netplay.exe").write_bytes(b"MZ")
(old / "LICENSE").write_text("BSD")
(old / "patches").mkdir()
(old / "patches" / "mine.patch.toml").write_text("x")
(old / "xenia-canary-netplay.config.toml").write_text("[GPU]\nvsync = false\n")
(old / ".xm-installed").write_text('{"version": "v5.0.0", "channel": "stable"}')
check(netplay.info()["version"] == "v5.0.0" and not old.exists())
check((n.program / "xenia_canary_netplay.exe").is_file() and (n.program / "LICENSE").is_file())
check((n.patches / "mine.patch.toml").is_file() and n.toml.is_file() and (n.home / "portable.txt").is_file())
link = n.home / "xenia_canary_netplay.exe"
check(link.is_symlink() and link.resolve() == (n.program / "xenia_canary_netplay.exe").resolve())
check(netplay.exe_path() == n.program / "xenia_canary_netplay.exe")

# update in place: program replaced, config/patches kept, no ".new" folders
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as zf:
    zf.writestr("xenia_canary_netplay_windows/xenia_canary_netplay.exe", b"MZ2")
netplay.latest_release = lambda: ("v6.0.0", "x")
netplay._download = lambda url, progress=None: buf.getvalue()
check(netplay.install() == "v6.0.0" and netplay.installed())
check((n.program / "xenia_canary_netplay.exe").read_bytes() == b"MZ2" and not (n.program / "LICENSE").exists())
check((n.patches / "mine.patch.toml").is_file() and "vsync" in n.toml.read_text())
check(not any(p.name.endswith(".new") or p.name.endswith(".xm-staging") for p in emu.rglob("*")))
check(not (n.root / ".hippos-sha256").exists())          # never looks like a HippOS-managed emulator
check(P.variant("xenia-netplay").installed and P.variant("xenia-netplay").toml == n.toml)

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
check(cmd == [str(launcher), "--config", "z:" + str(n.toml), f"z:{rom}"], cmd)
check(env["XENIA_EXE"] == str(link) and env["XENIA_HOME"] == str(n.home), env)
check(env["XENIA_PREFIX"] == str(P.USERDATA / "wine-bottles" / "xenia-netplay"))
check(tomlio.load(n.toml)["Storage"]["storage_root"] == str(n.home))
check(("Xenia Netplay", "xenia-netplay") in profiles.emulator_choices())

# ---- picking a Xenia build per game (hippos.conf) --------------------------------
choices = profiles.emulator_choices()
check(choices[0] == ("System default (Xenia Edge)", None), choices)
check(("Xenia Canary", "xenia-canary") in choices and ("Xenia Netplay", "xenia-netplay") in choices, choices)
check(("Xenia Edge", "xenia-edge") not in choices)          # not installed in this test
conf = P.HOME / "hippos.conf"
conf.write_text("system.language=en\n")
check(profiles.set_game_emulator("Halo #1=Reach.iso", "xenia-netplay"))
txt = conf.read_text()
check('xbox360["Halo 1Reach.iso"].emulator=xenia-netplay' in txt and 'xbox360["Halo 1Reach.iso"].core=xenia_netplay' in txt, txt)
check(profiles.get_game_emulator("Halo #1=Reach.iso") == "xenia-netplay" and "system.language=en" in txt)
profiles.set_game_emulator("Halo #1=Reach.iso", "xenia-canary")
check('Reach.iso"].core=xenia_canary' in conf.read_text() and "netplay" not in conf.read_text())
profiles.set_game_emulator("Halo #1=Reach.iso", None)
check("xbox360" not in conf.read_text())
check(profiles.set_system_emulator("xenia-netplay") and profiles.get_system_emulator() == "xenia-netplay")
check("xbox360.core=xenia_netplay" in conf.read_text())

# ---- Netplay as a HippOS emulator: the launcher HippOS loads -----------------------
import importlib.util  # noqa: E402
link = netplay.hippos_launcher_link()
check(link == emu / "xenia-netplay/hippos/launcher/xenia_manager_netplay_launcher.py")
check(link.is_symlink(), "install should link the HippOS launcher")
src = HERE.parent / "integration/hippos/launcher/xenia_manager_netplay_launcher.py"
link.unlink(); link.symlink_to(src)                            # the app dir isn't installed in tests
sys.path.insert(0, str(HERE / "fakehippos"))
import emulatorlauncher_registry as reg  # noqa: E402
import emulatorlauncher_shared as sh  # noqa: E402
os.environ.setdefault("XM_APP_DIR", "")
spec = importlib.util.spec_from_file_location(link.stem, link)     # how HippOS loads it
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
check("xenia-netplay" in reg.REGISTERED and reg.REGISTERED["xenia-netplay"].hotkeys == "xenia-canary")
p = profiles.load(tc.TID); p.settings = {"GPU.vsync": False}; profiles.save(p)
rc = reg.REGISTERED["xenia-netplay"].launch(sh.LaunchContext("xbox360", rom))
cmd, env, cwd = sh.LAUNCHES[-1]
check(rc == 0 and cmd == [str(launcher), "--config", "z:" + str(n.toml), f"z:{rom}"], cmd)
check(env["XENIA_EXE"] == str(n.home / "xenia_canary_netplay.exe") and env["XENIA_HOME"] == str(n.home), env)
check(env["SDL_GAMECONTROLLERCONFIG"] == "pad" and cwd == n.home)
cfg = tomlio.load(n.toml)
check(cfg["GPU"]["gpu"] == "vulkan" and cfg["GPU"]["vsync"] is False and cfg["Content"]["license_mask"] == 1, cfg)
check(cfg["Storage"]["storage_root"] == str(n.home))         # not Canary's folder

netplay.uninstall()
check(not n.root.exists() and (emu / "xenia-canary").exists())
check(profiles.get_system_emulator() is None)                  # Netplay default cleared on removal

print(f"all {ok} HippOS checks passed")
shutil.rmtree(P.USERDATA, ignore_errors=True)
