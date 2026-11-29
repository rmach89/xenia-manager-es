"""Settings shared with EmulationStation's Advanced options (batocera.conf /
hippos.conf). Run from the repo root:  python3 tests/test_essync.py
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402  (temp XM_USERDATA, XM_PLATFORM=batocera)

from xenia_manager import essync, hook, profiles, tomlio  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def use(os_name):
    os.environ["XM_PLATFORM"] = os_name
    P.detect_os.cache_clear()
    P._host_variants.cache_clear()


ROM = "Halo #1=Reach.iso"
TID = tc.TID

# ===================== Batocera =====================
use("batocera")
conf = P.HOME / "batocera.conf"
conf.parent.mkdir(parents=True, exist_ok=True)
conf.write_text("system.language=en_US\nxbox360.emulator=xenia-canary\n")

# a game setting EmulationStation also has: written to every build's key, no private copy
profiles.set_setting(TID, "GPU.vsync", False, ROM, name="Halo", rom_path=f"/r/{ROM}")
txt = conf.read_text()
check(f'xbox360["{ROM}"].xenia_vsync=False' in txt and f'xbox360["{ROM}"].xenia_edge_vsync=False' in txt, txt)
check("GPU.vsync" not in profiles.load(TID).settings)
check(profiles.get_setting(TID, "GPU.vsync", ROM) is False)
check(txt.startswith("system.language=en_US\nxbox360.emulator=xenia-canary\n"))      # other lines untouched

# changed in EmulationStation -> Xenia Manager shows it
conf.write_text(conf.read_text().replace(f'"{ROM}"].xenia_vsync=False', f'"{ROM}"].xenia_vsync=True'))
check(profiles.get_setting(TID, "GPU.vsync", ROM, "xenia-canary") is True)
check(profiles.get_setting(TID, "GPU.vsync", ROM, "xenia-edge") is False)          # Edge's own key

# API values use EmulationStation's spelling
profiles.set_setting(TID, "GPU.gpu", "vulkan", ROM)
check(f'xbox360["{ROM}"].xenia_api=Vulkan' in conf.read_text())
check(profiles.get_setting(TID, "GPU.gpu", ROM) == "vulkan")

# only Edge has an option for resolution scale: Xenia Manager keeps a copy for Canary / Xenia
k = "GPU.draw_resolution_scale_x+GPU.draw_resolution_scale_y"
profiles.set_setting(TID, k, 2, ROM)
check(f'xbox360["{ROM}"].xenia_edge_resolution_scale=2' in conf.read_text())
check(profiles.load(TID).settings.get(k) == 2)
check(k in profiles.effective_settings(TID, build="xenia-canary", rom_name=ROM))
check(k not in profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM))
check("GPU.vsync" not in profiles.effective_settings(TID, build="xenia-canary", rom_name=ROM))
check("GPU.gpu" not in profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM))  # N/A for Edge

# clear memory page state: Canary/Xenia have it, Edge doesn't
profiles.set_setting(TID, "GPU.clear_memory_page_state", True, ROM)
check(f'xbox360["{ROM}"].xenia_page_state=True' in conf.read_text())
check(profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM).get("GPU.clear_memory_page_state") is True)
check("GPU.clear_memory_page_state" not in profiles.effective_settings(TID, build="xenia-canary", rom_name=ROM))

# back to default removes EmulationStation's lines
profiles.set_setting(TID, "GPU.clear_memory_page_state", None, ROM)
check("xenia_page_state" not in conf.read_text())

# all games -> xbox360.<key>
profiles.set_setting(profiles.GLOBAL, "UI.show_achievement_notification", True)
check("xbox360.xenia_achievement=True" in conf.read_text() and "xbox360.xenia_edge_achievement=True" in conf.read_text())
check(profiles.all_settings(profiles.GLOBAL) == {"UI.show_achievement_notification": True})

# arcade unlock (Xenia Manager only) vs a game's own license in EmulationStation
g = profiles.load(profiles.GLOBAL); g.arcade_license = -1; profiles.save(g)
check(profiles.effective_settings("58410B00", arcade=True, build="xenia-canary", rom_name="Arcade.xbox360")
      ["Content.license_mask"] == -1)
profiles.set_setting("58410B00", "Content.license_mask", 1, "Arcade.xbox360")
check('xbox360["Arcade.xbox360"].xenia_license=1' in conf.read_text())
check("Content.license_mask" not in profiles.effective_settings("58410B00", arcade=True, build="xenia-canary",
                                                                rom_name="Arcade.xbox360"))
g.arcade_license = None; profiles.save(g)

# reset clears EmulationStation's per-game keys too
profiles.clear_settings(TID, ROM)
check(f'xbox360["{ROM}"]' not in conf.read_text() and profiles.load(TID).settings == {})

# ---- launch: the hook leaves shared settings to Batocera's launcher -----------------
P.ROMS_DIR.mkdir(parents=True, exist_ok=True)
rom = P.ROMS_DIR / "Halo.iso"
tc.make_iso(rom, TID)
profiles.set_setting(TID, "GPU.vsync", False, rom.name)                       # ES key
profiles.set_setting(TID, "GPU.clear_memory_page_state", True, rom.name)      # ES key for Canary
profiles.set_setting(TID, k, 3, rom.name)                                     # copy kept for Canary
canary = P.variant("xenia-canary")
canary.toml.parent.mkdir(parents=True, exist_ok=True)
base = {"GPU": {"vsync": False, "clear_memory_page_state": True, "gpu": "d3d12"}}   # as Batocera writes it
tomlio.save(canary.toml, {"GPU": {"vsync": True}})
launcher = subprocess.Popen(["sleep", "2"])
t = threading.Thread(target=hook.handle_launch, args=(str(rom), "xenia-canary", launcher.pid))
t.start(); time.sleep(0.3)
tomlio.save(canary.toml, base)
time.sleep(0.6)
cfg = tomlio.load(canary.toml)
check(cfg["GPU"]["draw_resolution_scale_x"] == 3 and cfg["GPU"]["vsync"] is False, cfg)
check(cfg["GPU"]["clear_memory_page_state"] is True)
launcher.wait(); t.join(timeout=15)
check(tomlio.load(canary.toml) == base, tomlio.load(canary.toml))      # only our own key was restored

# ---- migration of profiles from before 1.4.0 ----------------------------------------
profiles.clear_settings(TID, rom.name)
p = profiles.load(TID)
p.rom = str(rom)
p.settings = {"GPU.vsync": False, k: 2, "APU.use_new_decoder": True, "Content.license_mask": 1}
profiles.save(p)
conf.write_text(conf.read_text() + 'xbox360["Halo.iso"].xenia_license=-1\n')   # ES already has one
profiles.SYNC_MARKER.unlink(missing_ok=True)
check(profiles.migrate_to_es() == 2)          # vsync + resolution scale; license already set in ES
txt = conf.read_text()
check('xbox360["Halo.iso"].xenia_vsync=False' in txt and 'xbox360["Halo.iso"].xenia_edge_resolution_scale=2' in txt)
check('xbox360["Halo.iso"].xenia_license=-1' in txt and 'xbox360["Halo.iso"].xenia_edge_license' not in txt)   # ES value kept
left = profiles.load(TID).settings
check(left == {k: 2, "APU.use_new_decoder": True}, left)
check(profiles.migrate_to_es() == 0)                                                     # once only

# ===================== HippOS =====================
use("hippos")
hconf = P.HOME / "hippos.conf"
check(not hconf.exists())
profiles.set_setting(TID, "GPU.vsync", True, ROM)
htxt = hconf.read_text()
check('xbox360["Halo 1Reach.iso"].xenia_vsync=True' in htxt and "edge" not in htxt, htxt)   # HippOS key name rules
check(essync.handled_by_es("GPU.vsync", "xenia-edge"))          # HippOS's Edge launcher reads xenia_vsync
check("GPU.vsync" not in profiles.load(TID).settings)
# license: Canary key only; HippOS's Edge launcher sets none -> Xenia Manager applies it there
profiles.set_setting(TID, "Content.license_mask", -1, ROM)
check('xbox360["Halo 1Reach.iso"].xenia_license=-1' in hconf.read_text())
check(profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM).get("Content.license_mask") == -1)
check("Content.license_mask" not in profiles.effective_settings(TID, build="xenia-canary", rom_name=ROM))
check(not essync.is_shared("HID.vibration"))                     # no HippOS option for it

print(f"all {ok} EmulationStation sync checks passed")
