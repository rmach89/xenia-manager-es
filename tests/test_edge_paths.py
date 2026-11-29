"""HippOS Xenia Edge: config found wherever Edge keeps it, and gamer
profiles found in every content folder any build uses.

Run from the repo root:  python3 tests/test_edge_paths.py
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402,F401  (sets XM_USERDATA to a temp dir)

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import gamer  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def edge():
    return P.variant("xenia-edge")


emu = P.USERDATA / "emulators"
std = P.HOME / "configs" / "xenia-edge" / "xenia-edge.config.toml"
cur = emu / "xenia-edge" / "current" / "xenia-edge.config.toml"

# nothing yet: /userdata/emulators/xenia-edge/current, like Canary
check(edge().toml == cur and not edge().installed and not edge().initialised, edge())
check(edge().patches_dir == cur.parent / "patches")

# HippOS ships Edge as /userdata/emulators/xenia-edge/bin/xenia-edge
(emu / "xenia-edge" / "bin").mkdir(parents=True)
(emu / "xenia-edge" / "bin" / "xenia-edge").write_text("#!/bin/sh\n")
check(edge().installed and edge().installed_marker.name == "xenia-edge")

# Edge started outside the front end, no storage root: ~/.local/share/Xenia
xdg = P.HOME / ".local" / "share" / "Xenia"
xdg.mkdir(parents=True)
(xdg / "xenia-edge.config.toml").write_text("[Storage]\n")
check(edge().toml == xdg / "xenia-edge.config.toml" and edge().initialised, edge().toml)
check(edge().patches_dir == xdg / "patches")
# no content_root in it: Xenia's default, <storage_root>/content
check(xdg / "content" not in P.content_roots())           # not there yet
(xdg / "content").mkdir()
check(P.content_roots()[-1] == xdg / "content" or xdg / "content" in P.content_roots(), P.content_roots())

# the launcher's config in /userdata/system/configs is found too
std.parent.mkdir(parents=True)
std.write_text('[Storage]\ncontent_root = "%s"\n' % (P.USERDATA / "saves" / "xbox360"))
check(edge().toml == std and edge().initialised)
check(P.content_root() == P.USERDATA / "saves" / "xbox360")

# HippOS's own layout, /userdata/emulators/xenia-edge/{emulator,current}, comes first
(emu / "xenia-edge" / "emulator" / "bin").mkdir(parents=True)
(emu / "xenia-edge" / "emulator" / "bin" / "xenia-edge").write_text("#!/bin/sh\n")
check(edge().installed_marker == emu / "xenia-edge" / "emulator" / "bin" / "xenia-edge")
cur.parent.mkdir(parents=True)
cur.write_text('[Storage]\ncontent_root = "%s"\n' % (P.USERDATA / "saves" / "xbox360"))
check(edge().toml == cur and edge().initialised and edge().patches_dir == cur.parent / "patches", edge())
cur.unlink()

# relative content_root is relative to the storage root (the config's folder)
(xdg / "xenia-edge.config.toml").write_text('[Storage]\ncontent_root = "mycontent"\n')
check(P._toml_content_root(xdg / "xenia-edge.config.toml") == xdg / "mycontent")
check(P._toml_content_root(xdg / "xenia-edge.config.toml", explicit_only=True) == xdg / "mycontent")
(xdg / "xenia-edge.config.toml").write_text("[Storage]\n")
check(P._toml_content_root(xdg / "xenia-edge.config.toml", explicit_only=True) is None)


# profiles: one made by Edge in its own folder, one in the shared folder
def make_profile(root: Path, xuid: str, account: bool = True):
    p = root / xuid / "FFFE07D1" / "00010000" / xuid
    p.mkdir(parents=True)
    (p / ("Account" if account else "FFFE07D1.gpd")).write_bytes(b"\0" * 0x194)
    return p


shared = P.USERDATA / "saves" / "xbox360"
make_profile(shared, "E030000011111111")
make_profile(xdg / "content", "E030000022222222")              # only Account, no GPD yet
make_profile(xdg / "content", "E030000011111111", account=False)  # same profile copied: listed once

# Edge's own config points elsewhere, so look in the folder it would use
canary_toml = emu / "xenia-canary" / "current" / "xenia-canary.config.toml"
canary_toml.parent.mkdir(parents=True)
canary_toml.write_text('[Storage]\ncontent_root = "%s"\n' % shared)
std.unlink()
roots = P.content_roots()
check(roots[0] == shared and xdg / "content" in roots, roots)
found = {p.xuid: p for p in gamer.profiles()}
check(set(found) == {"E030000011111111", "E030000022222222"}, found)
check(found["E030000011111111"].content_root == shared)
check(found["E030000022222222"].content_root == xdg / "content")
check(found["E030000022222222"].root == xdg / "content" / "E030000022222222")
# one folder only, when asked
check([p.xuid for p in gamer.profiles(shared)] == ["E030000011111111"])

# a backup of a profile from Edge's folder is stored relative to that folder
z = gamer.backup_profile(found["E030000022222222"], include_saves=True, dest_dir=P.BACKUP_DIR / "t")
import zipfile  # noqa: E402
with zipfile.ZipFile(z) as zf:
    names = zf.namelist()
check(names and all(n.startswith("E030000022222222/") for n in names), names)

print(f"test_edge_paths: {ok} checks passed")
