"""Signing a gamer profile in to player 1 automatically, in every Xenia build.

Run from the repo root:  python3 tests/test_autologin.py
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401  (sets XM_USERDATA to a temp dir)

os.environ["XM_PLATFORM"] = "hippos"
os.environ.pop("XDG_DATA_HOME", None)
from xenia_manager import autologin as AL, gamer, netplay, sharedcontent as SC, tomlio  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
SC.running = lambda build: False
SC.edge_running = lambda: False
os.environ["HOME"] = str(P.USERDATA / "nohome")
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def slot(cfg: Path) -> str:
    return str(tomlio.get_path(tomlio.load(cfg), AL.KEY, ""))


emu = P.USERDATA / "emulators"
shared = P.USERDATA / "saves" / "xbox360"
canary = emu / "xenia-canary" / "current" / "xenia-canary.config.toml"
write(canary, f'[Storage]\ncontent_root = "{shared}"\n')
(emu / "xenia-canary" / "emulator").mkdir(parents=True)
edge_bin = emu / "xenia-edge" / "bin" / "xenia-edge"
write(edge_bin, "#!/bin/sh\n")
edge_bin.chmod(0o755)
edge = P.HOME / "configs" / "xenia-edge" / "xenia-edge.config.toml"
write(edge, f'[Storage]\ncontent_root = "{shared}"\n')
# the Canary AppImage / standalone Edge and Netplay folder, like the user's
standalone = P.USERDATA / ".local" / "share" / "Xenia"
appimage = standalone / "xenia-canary.config.toml"
write(appimage, '[Profiles]\nlogged_profile_slot_0_xuid = ""\n\n[Storage]\ncontent_root = ""\n')
SC.unify()                                    # shares content, sets up configs ahead

# no profiles: nothing to sign in
check(AL.chosen() is None and AL.target() == "" and AL.apply() == [])

# exactly one profile and no choice made: it signs in everywhere
z = gamer.create_profile("zipper89")
check(AL.target() == z.xuid)
changed = AL.apply()
for cfg in (canary, edge, appimage, standalone / "xenia-edge.config.toml"):
    check(slot(cfg) == z.xuid, (cfg, slot(cfg)))
check(set(changed) >= {canary, edge, appimage}, changed)
check(AL.apply() == [])                       # already done
# other settings untouched
check(tomlio.load(appimage)["Storage"]["content_root"] == str(shared))

# signing in another profile inside Xenia is kept (only empty ones are filled)
other = gamer.create_profile("Guest")
check(AL.target() == "")                      # two profiles, none chosen: not guessed
tomlio.save(appimage, {**tomlio.load(appimage), "Profiles": {"logged_profile_slot_0_xuid": other.xuid}})
AL.choose(z.xuid)                             # but choosing here sets it everywhere
check(slot(appimage) == z.xuid and slot(canary) == z.xuid)
check(AL.chosen() == z.xuid)
tomlio.save(appimage, {**tomlio.load(appimage), "Profiles": {"logged_profile_slot_0_xuid": other.xuid}})
AL.apply()
check(slot(appimage) == other.xuid)           # a sign-in made inside Xenia stays

# a launcher that resets the setting to empty gets it filled again
tomlio.save(canary, {**tomlio.load(canary), "Profiles": {"logged_profile_slot_0_xuid": ""}})
AL.apply()
check(slot(canary) == z.xuid)

# turning it off clears it everywhere and stays off
AL.choose("")
check(AL.chosen() == "" and AL.target() == "")
check(all(slot(c) == "" for c in (canary, edge, appimage)))
AL.apply()
check(slot(canary) == "")

# Netplay, started from Xenia Manager or the game list: the chosen profile signs in
AL.choose(other.xuid)
cfg = netplay.prepare_config(str(P.USERDATA / "roms" / "xbox360" / "Game.iso"),
                             base_toml=canary)
check(slot(cfg) == other.xuid, slot(cfg))

# the screens
from xenia_manager.ui import core, screens  # noqa: E402

app = core.App("XM", bigscreen=True)
lst = screens.GamerProfilesScreen(app)
app.push(lst)
row = next(i for i in lst.items if i.label == "Guest")
check(row.value().startswith("Player 1"), row.value())
check(not next(i for i in lst.items if i.label == "zipper89").value().startswith("Player 1"))
scr = screens.GamerProfileScreen(app, z)
app.push(scr)
item = scr.items[0]
check(item.label == "Sign in automatically as player 1" and item.value() == "Off")
app.call(item.action)
check(item.value() == "On" and AL.chosen() == z.xuid and slot(appimage) == z.xuid)
app.call(item.action)
check(item.value() == "Off" and AL.chosen() == "" and slot(appimage) == "")

print(f"all {ok} automatic sign-in checks passed")
