"""Games on more than one disc. Run:  python3 tests/test_discs.py"""
import os
import struct
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402

from xenia_manager import discs, library, play, profiles, xbox  # noqa: E402
from xenia_manager import platform as P  # noqa: E402
from xenia_manager.ui import core, screens  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


S = 2048


def disc_iso(path: Path, tid: str, num: int, count: int, media: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tc.make_iso(path, tid)
    with open(path, "r+b") as fh:                      # execution info of default.xex
        fh.seek(50 * S + 0x100)
        fh.write(struct.pack(">IIII", media, 0x20000500, 0, int(tid, 16)))
        fh.write(bytes([0, 0, num, count]))


# ---- reading disc n of m --------------------------------------------------------------
roms = P.ROMS_DIR
LO, ME, BD, H3 = "4D530094", "4541080F", "4D5307F0", "4D5307E6"
disc_iso(roms / "Lost Odyssey (Disc 1).iso", LO, 1, 4, 0xAAAA0001)
disc_iso(roms / "Lost Odyssey (Disc 2).iso", LO, 2, 4, 0xAAAA0002)
ex = xbox.exec_info(roms / "Lost Odyssey (Disc 2).iso")
check(ex and ex.title_id == LO and ex.disc_number == 2 and ex.disc_count == 4 and ex.media_id == "AAAA0002")
check(ex.version_text == "2.0.5.0", ex.version_text)
# executables that all say 1 of 1: the file name tells
disc_iso(roms / "Mass Effect 2 CD1.iso", ME, 1, 1, 0xBB01)
disc_iso(roms / "Mass Effect 2 CD2.iso", ME, 1, 1, 0xBB02)
check(discs.info(roms / "Mass Effect 2 CD2.iso")["disc"] == 2)
# a .xbox360 playlist naming the discs
for n in (1, 2, 3):
    disc_iso(roms / "bd" / f"bd{n}.iso", BD, n, 3, 0xCC00 + n)
(roms / "Blue Dragon.xbox360").write_text("bd/bd1.iso\nbd/bd2.iso\nbd/bd3.iso\n")
# two regions' copies of a one-disc game stay two games
disc_iso(roms / "Halo 3 (USA).iso", H3, 1, 1, 0xDD01)
disc_iso(roms / "Halo 3 (Europe).iso", H3, 1, 1, 0xDD02)

check(discs.from_name("Game (Disc 2).iso") == (2, 0) and discs.from_name("Game Disc 1 of 3") == (1, 3))
check(discs.from_name("ABCD2.iso") == (0, 0) and discs.from_name("Discovery 2.iso") == (0, 0))
check(discs.strip_disc("Lost Odyssey (Disc 1)") == "Lost Odyssey")
check(discs.strip_disc("Mass Effect 2 CD1") == "Mass Effect 2")

games = library.scan(roms, force=True)
names = sorted(g.name for g in games)
check(names == ["Blue Dragon", "Halo 3 (Europe)", "Halo 3 (USA)", "Lost Odyssey", "Mass Effect 2"], names)
lo = next(g for g in games if g.name == "Lost Odyssey")
check(lo.path.endswith("(Disc 1).iso") and [d.number for d in discs.of(lo)] == [1, 2])
check(all(d.count == 4 for d in discs.of(lo)))
me = next(g for g in games if g.name == "Mass Effect 2")
check([d.rom_name for d in discs.of(me)] == ["Mass Effect 2 CD1.iso", "Mass Effect 2 CD2.iso"])
bd = next(g for g in games if g.name == "Blue Dragon")
check(bd.path.endswith("Blue Dragon.xbox360") and [d.number for d in discs.of(bd)] == [1, 2, 3])
check(not discs.of(next(g for g in games if g.name == "Halo 3 (USA)")))
# cached scan gives the same
check(sorted(g.name for g in library.scan(roms)) == names)

# ---- EmulationStation's per-game options go to every disc --------------------------
check(discs.siblings("Lost Odyssey (Disc 1).iso") == ["Lost Odyssey (Disc 2).iso"])
check(discs.siblings("Halo 3 (USA).iso") == [])
conf = P.HOME / "batocera.conf"
conf.write_text("")
profiles.set_game_emulator("Lost Odyssey (Disc 1).iso", "xenia-edge")
text = conf.read_text()
for n in (1, 2):
    check(f'xbox360["Lost Odyssey (Disc {n}).iso"].emulator=xenia-edge' in text, text)
check(profiles.get_game_emulator("Lost Odyssey (Disc 2).iso") == "xenia-edge")
from xenia_manager import essync  # noqa: E402
essync.write("GPU.vsync", "Lost Odyssey (Disc 2).iso", False)
text = conf.read_text()
for n in (1, 2):
    check(f'xbox360["Lost Odyssey (Disc {n}).iso"].xenia_edge_vsync=' in text, text)

# ---- Xenia Edge's disc list ----------------------------------------------------------
edge = P.variant("xenia-edge")
lib = edge.toml.parent / "library" / LO / "2.0.5.0"
lib.mkdir(parents=True)
d1 = str(roms / "Lost Odyssey (Disc 1).iso")
(lib / "game.toml").write_text(
    'content_type = "00000000"\nlast_played = 1700000000\nname = "Lost Odyssey"\n'
    f'paths = [\n    {{ disc = 1, media_id = "AAAA0001", path = "{d1}", default = true }},\n]\n'
    f'title_id = "{LO}"\nversion = "2.0.5.0"\n')
check(discs.edge_add_discs(LO, discs.of(lo)) == 1)
data = tomllib.loads((lib / "game.toml").read_text())
check([(p["disc"], p["path"].rsplit("/", 1)[-1]) for p in data["paths"]]
      == [(1, "Lost Odyssey (Disc 1).iso"), (2, "Lost Odyssey (Disc 2).iso")], data["paths"])
check(data["paths"][1]["media_id"] == "AAAA0002" and data["paths"][0]["default"] is True)
check(data["name"] == "Lost Odyssey" and data["last_played"] == 1700000000 and data["version"] == "2.0.5.0")
check(discs.edge_add_discs(LO, discs.of(lo)) == 0)               # nothing twice
check(discs.edge_add_discs(H3, []) == 0)
# at launch (the hook): from the cached set
check([d.number for d in discs.set_for(d1)] == [1, 2])

# ---- the game page: which disc? -----------------------------------------------------
app = core.App("Xenia Manager", bigscreen=True)
app.games = games
started = []
play.can_play = lambda: True
play.builds = lambda tid: [("xenia-edge", "Xenia Edge")]
play.play = lambda rom, xuid=None, build=None: started.append((rom, build)) or 0
gs = screens.GameScreen(app, lo)
app.push(gs)
row = next(i for i in gs.items if i.label == "Discs")
check(row.value() == "2")
row.action()
check(app.dialog and "Disc 2:" in app.dialog.text)
app.dialog = None
next(i for i in gs.items if i.label == "Play with Xenia Edge").action()
pick = app.stack[-1]
check(isinstance(pick, screens.ChoiceScreen) and [i.label.split("  -  ")[0] for i in pick.items] == ["Disc 1", "Disc 2"])
pick.items[1].action()
check(started == [(str(roms / "Lost Odyssey (Disc 2).iso"), "xenia-edge")], started)
check(app.stack[-1] is gs)
# a one-disc game starts straight away
h3 = next(g for g in games if g.name == "Halo 3 (USA)")
gs2 = screens.GameScreen(app, h3)
app.push(gs2)
check(not any(i.label == "Discs" for i in gs2.items))
next(i for i in gs2.items if i.label == "Play with Xenia Edge").action()
check(started[-1][0].endswith("Halo 3 (USA).iso"))
print(f"all {ok} multi-disc checks passed")
