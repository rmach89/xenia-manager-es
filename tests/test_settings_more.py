"""The settings added in 1.9.0: Netplay online play, controller, picture and
game fixes, with each build's own names and EmulationStation's options.

Run from the repo root:  python3 tests/test_settings_more.py
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402  (temp XM_USERDATA)

from xenia_manager import essync, profiles  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def use(os_name):
    os.environ["XM_PLATFORM"] = os_name
    P.detect_os.cache_clear()


TID, ROM = tc.TID, "Wolfenstein.iso"
keys = {s.key: s for s in profiles.CATALOG}
new = ["Live.network_mode", "Live.upnp", "HID.left_stick_deadzone_percentage",
       "HID.right_stick_deadzone_percentage", "HID.guide_button", "Display.present_letterbox",
       "GPU.anisotropic_override", "Kernel.apply_title_update", "GPU.occlusion_query",
       "GPU.readback_resolve"]
check(all(k in keys for k in new), [k for k in new if k not in keys])
# values exactly as the builds' sources define them
check([v for _, v in keys["Live.network_mode"].choices] == [2, 1, 0])
check([v for _, v in keys["GPU.occlusion_query"].choices] == ["fake", "fast", "fast-alt", "strict"])
check([v for _, v in keys["GPU.readback_resolve"].choices] == ["none", "fast", "full"])
check([v for _, v in keys["HID.left_stick_deadzone_percentage"].choices]
      == [0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3])
check(-1 in [v for _, v in keys["GPU.anisotropic_override"].choices])

# ---- HippOS: no EmulationStation options for these, so Xenia Manager applies them ----
use("hippos")
for k, v in (("GPU.occlusion_query", "fake"), ("GPU.readback_resolve", "fast"), ("HID.guide_button", False),
             ("Live.network_mode", 1), ("Live.upnp", True), ("Kernel.apply_title_update", False),
             ("HID.left_stick_deadzone_percentage", 0.1), ("Display.present_letterbox", False),
             ("GPU.anisotropic_override", 16)):
    profiles.set_setting(TID, k, v, ROM, name="Wolfenstein", rom_path=f"/r/{ROM}")
canary = profiles.effective_settings(TID, build="xenia-canary", rom_name=ROM)
edge = profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM)
net = profiles.effective_settings(TID, build="xenia-netplay", rom_name=ROM)
# Canary / Netplay: their own names and values
check(canary["GPU.occlusion_query"] == "fake" and canary["GPU.readback_resolve"] == "fast")
check(canary["HID.guide_button"] is False and "UI.guide_button" not in canary)
check(canary["Kernel.apply_title_update"] is False and canary["GPU.anisotropic_override"] == 16)
# Edge: the guide button lives in [UI], readback resolve is on/off
check(edge["UI.guide_button"] is False and "HID.guide_button" not in edge, edge)
check(edge["GPU.readback_resolve"] is True, edge)
check(edge["HID.left_stick_deadzone_percentage"] == 0.1 and edge["Display.present_letterbox"] is False)
# online play settings only reach Netplay
check("Live.network_mode" not in canary and "Live.upnp" not in edge, (canary, edge))
check(net["Live.network_mode"] == 1 and net["Live.upnp"] is True, net)
# Edge: readback "Off" stays off
profiles.set_setting(TID, "GPU.readback_resolve", "none", ROM)
check(profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM)["GPU.readback_resolve"] is False)
check(profiles.effective_settings(TID, build="xenia-canary", rom_name=ROM)["GPU.readback_resolve"] == "none")
# no build given (e.g. listing): names untouched
check("HID.guide_button" in profiles.effective_settings(TID, rom_name=ROM))

# ---- Batocera: occlusion query and deadzones sync with Edge's Advanced Options ----
use("batocera")
conf = P.HOME / "batocera.conf"
conf.parent.mkdir(parents=True, exist_ok=True)
conf.write_text("xbox360.emulator=xenia-edge\n")
ROM2 = "Halo Reach.iso"
profiles.set_setting(TID, "GPU.occlusion_query", "strict", ROM2, name="Halo", rom_path=f"/r/{ROM2}")
profiles.set_setting(TID, "HID.left_stick_deadzone_percentage", 0.15, ROM2)
txt = conf.read_text()
check(f'xbox360["{ROM2}"].xenia_edge_occlusion_query=strict' in txt, txt)
check(f'xbox360["{ROM2}"].xenia_edge_deadzone_left=0.15' in txt, txt)
# EmulationStation's value reads back as the same choice
check(essync.read("HID.left_stick_deadzone_percentage", ROM2, "xenia-edge") == 0.15)
conf.write_text(conf.read_text().replace("deadzone_left=0.15", "deadzone_left=0.3"))
check(profiles.get_setting(TID, "HID.left_stick_deadzone_percentage", ROM2) == 0.3)
# Edge's launcher applies those itself; the hook leaves them alone there
e = profiles.effective_settings(TID, build="xenia-edge", rom_name=ROM2)
check("GPU.occlusion_query" not in e and "HID.left_stick_deadzone_percentage" not in e, e)

print(f"all {ok} added-settings checks passed")

# ---- the arcade licence is only on the main screen ----
use("hippos")
from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("XM", bigscreen=True)
scr = screens.ProfileScreen(app, profiles.GLOBAL, "All games")
app.push(scr)
labels = [i.label.lstrip("* ") for i in scr.items]
assert "Xbox Live Arcade license" not in labels and "VSync" in labels, labels
ok += 1
# a game's own page has it, marked as shared with EmulationStation
conf = P.HOME / "hippos.conf"
conf.parent.mkdir(parents=True, exist_ok=True)
conf.write_text("")
from xenia_manager import library  # noqa: E402
game = library.Game(path=f"/userdata/roms/xbox360/{ROM}", name="Arcade Game", title_id=TID, kind="arcade")
scr = screens.ProfileScreen(app, TID, "Arcade Game", TID, game)
app.push(scr)
lic = next(i for i in scr.items if i.label.lstrip("* ") == "Xbox Live Arcade license")
ok += 1
if game is not None:
    assert lic.label.startswith("* "), lic.label
    ok += 1
lic.right()                                     # Default -> Full game
txt = conf.read_text()
assert f'xbox360["{ROM}"].xenia_license=1' in txt, txt
ok += 1
assert profiles.get_setting(TID, profiles.LICENSE_KEY, ROM) == 1
ok += 1
home = screens.Home(app)
app.push(home)
assert any(i.label == "Xbox Live Arcade games" for i in home.items)
ok += 1
# a licence set under "Settings for all games" before moves to the main screen's setting
g = profiles.load(profiles.GLOBAL)
g.settings[profiles.LICENSE_KEY] = -1
g.arcade_license = None
profiles.save(g)
profiles.fold_global_license()
g = profiles.load(profiles.GLOBAL)
assert profiles.LICENSE_KEY not in g.settings and g.arcade_license == -1, g
ok += 1
print(f"all {ok} added-settings checks passed (with licence moves)")

# ---- sections ----
placed = [k for _, ks in profiles.SECTIONS for k in ks]
assert len(placed) == len(set(placed)), "a setting is in two sections"
assert set(placed) == {s.key for s in profiles.CATALOG}, set(s.key for s in profiles.CATALOG) ^ set(placed)
assert [t for t, _ in profiles.sectioned()][-1] != "Other"
scr = screens.ProfileScreen(app, profiles.GLOBAL, "All games")
app.push(scr)
heads = [i.label for i in scr.items if i.header]
assert heads[:5] == ["Picture", "Performance", "Audio", "Controller", "Online play (Xenia Netplay)"], heads
assert heads[-1].startswith("Game fixes"), heads
# headers come before their settings, and no empty sections
labels = [(i.header, i.label.lstrip("* ")) for i in scr.items]
assert labels[labels.index((True, "Controller")) + 1] == (False, "Controller vibration"), labels
ok += 4
print(f"all {ok} added-settings checks passed (with sections)")
