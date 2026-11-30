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

# ---- Netplay options only for games Xenia Netplay supports ----
import json, time as _t  # noqa: E402,E401
from xenia_manager import onlinedata, netplay, library  # noqa: E402
ON, OFF = "4D530919", "41560817"                   # one on Netplay's list, one not
onlinedata.CACHE.mkdir(parents=True, exist_ok=True)
for name in onlinedata.SOURCES:
    (onlinedata.CACHE / f"{name}.json").write_text("[]")
(onlinedata.CACHE / "compat-netplay.json").write_text(json.dumps(
    [{"id": ON, "status": {"working_public": None, "tested_locally": "ok", "systemlink": "partial"}}]))
onlinedata._mem.clear() if hasattr(onlinedata, "_mem") else None
# no online data yet: can't tell, so nothing is hidden
(onlinedata.CACHE / "updated").unlink(missing_ok=True)
assert onlinedata.netplay_supported(ON) is None and onlinedata.netplay_supported(OFF) is None
(onlinedata.CACHE / "updated").write_text(str(int(_t.time())))
assert onlinedata.netplay_supported(ON) is True and onlinedata.netplay_supported(OFF) is False
assert onlinedata.netplay_supported(None) is None
ok += 3

netplay.installed = lambda: True
P.detect_os.cache_clear()
os.environ["XM_PLATFORM"] = "hippos"
P.detect_os.cache_clear()
(P.HOME / "hippos.conf").write_text("")
# installed builds to choose from: Canary, Edge and Netplay
(P.USERDATA / "emulators" / "xenia-canary" / "emulator").mkdir(parents=True, exist_ok=True)
_edge = P.USERDATA / "emulators" / "xenia-edge" / "bin" / "xenia-edge"
_edge.parent.mkdir(parents=True, exist_ok=True)
_edge.write_text("#!/bin/sh\n")
_edge.chmod(0o755)
_npm = P.netplay_paths().marker
_npm.parent.mkdir(parents=True, exist_ok=True)
_npm.write_text("x")


def page(tid, rom):
    g = library.Game(path=f"/userdata/roms/xbox360/{rom}", name=rom, title_id=tid, kind="disc")
    scr = screens.GameScreen(app, g)
    app.push(scr)
    return scr, g


from xenia_manager import play  # noqa: E402
# no system launcher found: only the direct Netplay start, for supported games
play.launcher = lambda: None
on_page, _ = page(ON, "Online Game.iso")
off_page, off_game = page(OFF, "Offline Game.iso")
assert any(i.label == "Play with Xenia Netplay" for i in on_page.items)
assert not any(i.label.startswith("Play with") for i in off_page.items)
ok += 2
# with the launcher: one Play button per installed build; Netplay only where supported
play.launcher = lambda: "/usr/bin/emulatorlauncher"
on_page, _ = page(ON, "Online Game.iso")
off_page, off_game = page(OFF, "Offline Game.iso")
on_play = [i.label for i in on_page.items if i.label.startswith("Play with")]
off_play = [i.label for i in off_page.items if i.label.startswith("Play with")]
assert on_play == ["Play with Xenia Canary", "Play with Xenia Edge", "Play with Xenia Netplay"], on_play
assert off_play == ["Play with Xenia Canary", "Play with Xenia Edge"], off_play
# HippOS's default build for Xbox 360 is Edge: marked as usual
assert next(i for i in off_page.items if i.label == "Play with Xenia Edge").value() == "Usual"
# a one-off launch passes -emulator/-core and leaves the game's choice alone
assert play.command("/r/x.iso", "xenia-canary")[-4:] == ["-emulator", "xenia-canary", "-core", "xenia_canary"]
assert play.command("/r/x.iso") == ["/usr/bin/emulatorlauncher", "-system", "xbox360", "-rom", "/r/x.iso"]
ok += 5
# the Xenia build choice skips Netplay for an unsupported game
build = next(i for i in off_page.items if i.label == "Xenia build")
seen = set()
for _ in range(8):
    build.right()
    seen.add(profiles.get_game_emulator(off_game.rom_name))
assert "xenia-netplay" not in seen and len(seen) >= 2, seen
ok += 1
build_on = next(i for i in on_page.items if i.label == "Xenia build")
seen_on = set()
for _ in range(8):
    build_on.right()
    seen_on.add(profiles.get_game_emulator("Online Game.iso"))
assert "xenia-netplay" in seen_on, seen_on
ok += 1


def heads(tid, title):
    scr = screens.ProfileScreen(app, tid, title, tid)
    app.push(scr)
    return [i.label for i in scr.items if i.header]


assert "Online play (Xenia Netplay)" in heads(ON, "Online Game")
assert "Online play (Xenia Netplay)" not in heads(OFF, "Offline Game")
assert "Online play (Xenia Netplay)" in heads(profiles.GLOBAL, "All games")      # all games: always
ok += 3
print(f"all {ok} added-settings checks passed (with Netplay filtering)")

# ---- Play: profile picker, launcher run, launch handling with the chosen build ----
from xenia_manager import autologin, gamer, hook  # noqa: E402
fake = P.USERDATA / "fake-launcher.sh"
log_file = P.USERDATA / "launcher-args.txt"
fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{log_file}"\n')
fake.chmod(0o755)
play.launcher = lambda: str(fake)
handled = []
hook.handle_launch = lambda rom, emu, pid, **kw: handled.append((rom, emu))
for name in ("Alpha", "Bravo"):
    gamer.create_profile(name)
pg, g_on = page(ON, "Online Game.iso")
btn = next(i for i in pg.items if i.label == "Play with Xenia Netplay")
app.call(btn.action)
assert isinstance(app.stack[-1], screens.ChoiceScreen), app.stack[-1]          # two profiles: who's playing?
labels = [i.label for i in app.stack[-1].items]
assert any("Alpha" in l for l in labels) and labels[-1] == "No profile", labels
bravo = next(p for p in gamer.profiles() if p.gamertag == "Bravo")
app.call(next(i for i in app.stack[-1].items if "Bravo" in i.label).action)
assert autologin.chosen() == bravo.xuid
args = log_file.read_text().splitlines()
assert args[:4] == ["-system", "xbox360", "-rom", g_on.path] and args[-4:] == ["-emulator", "xenia-netplay", "-core", "xenia_netplay"], args
assert not isinstance(app.stack[-1], screens.ChoiceScreen)
# Canary: the launch hook gets the build being launched, not the game's usual one
pg, g_on = page(ON, "Online Game.iso")
app.call(next(i for i in pg.items if i.label == "Play with Xenia Canary").action)
app.call(app.stack[-1].items[-1].action)                                       # No profile
assert handled and handled[-1] == (g_on.path, "xenia-canary"), handled
assert autologin.chosen() == ""
ok += 6
print(f"all {ok} added-settings checks passed (with Play)")
