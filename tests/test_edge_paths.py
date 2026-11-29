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


def touch(path: Path, text: str, when: float, exe: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if exe:
        path.chmod(0o755)
    os.utime(path, (when, when))


# nothing yet: HippOS's launcher folder, not found, so "start a game once"
check(edge().toml == std and not edge().installed and not edge().initialised, edge())

# the program, wherever HippOS put it under /userdata/emulators/xenia-edge
touch(emu / "xenia-edge" / "lib" / "libc++.so.1", "", 1)
touch(emu / "xenia-edge" / "bin" / "xenia-edge.bin", "", 1, exe=True)
check(edge().installed and edge().installed_marker.name == "xenia-edge.bin")
touch(emu / "xenia-edge" / "bin" / "xenia-edge", "#!/bin/sh\n", 1, exe=True)
check(edge().installed_marker == emu / "xenia-edge" / "bin" / "xenia-edge")      # the wrapper preferred
nonexec = emu / "xenia-edge" / "share" / "xenia-edge"
touch(nonexec, "doc", 1)
check(edge().installed_marker != nonexec)                                          # must be runnable

# Edge started outside the front end, no storage root: ~/.local/share/Xenia
xdg = P.HOME / ".local" / "share" / "Xenia"
touch(xdg / "xenia-edge.config.toml", "[Storage]\n", 1000)
check(edge().toml == xdg / "xenia-edge.config.toml" and edge().initialised, edge().toml)
check(edge().patches_dir == xdg / "patches")
check(xdg / "content" not in P.content_roots())           # not there yet
(xdg / "content").mkdir()
check(xdg / "content" in P.content_roots(), P.content_roots())

# a game launched from the front end writes the launcher's config: newest wins
touch(std, '[Storage]\ncontent_root = "%s"\n' % (P.USERDATA / "saves" / "xbox360"), 2000)
check(edge().toml == std and edge().initialised)
check(P.content_root() == P.USERDATA / "saves" / "xbox360")

# a config inside /userdata/emulators/xenia-edge, written later, wins in turn
touch(cur, '[Storage]\ncontent_root = "%s"\n' % (P.USERDATA / "saves" / "xbox360"), 3000)
check(edge().toml == cur and edge().patches_dir == cur.parent / "patches", edge())
# configs inside content/ or cache/ are never picked
touch(emu / "xenia-edge" / "current" / "content" / "xenia-edge.config.toml", "", 9000)
check(edge().toml == cur)
cur.unlink()
check(edge().toml == std)

# ---- Edge started some other way: $HOME/Xenia, and what Edge's own log says ----------------
home = P.USERDATA / "fakehome"
os.environ["HOME"] = str(home)
os.environ.pop("XDG_DATA_HOME", None)
os.environ["USER"] = "hippos"
touch(home / "Xenia" / "xenia-edge.config.toml", "[Storage]\n", 5000)       # newest: Edge's per-user folder
check(edge().toml == home / "Xenia" / "xenia-edge.config.toml", edge().toml)
check(home / "Xenia" / "content" in P.content_roots() or not (home / "Xenia" / "content").is_dir())

# the log next to the program names the folders; "$USER" stands for the user name
elsewhere = P.USERDATA / "home-of" / "hippos" / "EdgeData"
touch(elsewhere / "xenia-edge.config.toml", "[Storage]\n", 10)              # oldest, but the log says so
log = emu / "xenia-edge" / "bin" / "xenia.log"
touch(log, "i> 00000001 Build: detached@1eae962\n"
           f"i> 00000001 Storage root: {str(elsewhere).replace('/hippos/', '/$USER/')}\n"
           f"i> 00000001 Content root: {str(elsewhere).replace('/hippos/', '/$USER/')}/content\n"
           "i> 00000001 Cache root: /x\n", 6000)
r = P.edge_log_roots()
check(r == {"storage": elsewhere, "content": elsewhere / "content"}, r)
check(edge().toml == elsewhere / "xenia-edge.config.toml", edge().toml)
(elsewhere / "content").mkdir()
check(elsewhere / "content" in P.content_roots(), P.content_roots())
make_profile_dir = elsewhere / "content" / "E0300000ABCDEF01" / "FFFE07D1" / "00010000" / "E0300000ABCDEF01"
make_profile_dir.mkdir(parents=True)
(make_profile_dir / "Account").write_bytes(gamer.encrypt_account(gamer.new_account_info("zipper89")))
check(any(p.gamertag == "zipper89" for p in gamer.profiles()), [p.label for p in gamer.profiles()])
# the logged folder no longer holds a config: back to the newest one
(elsewhere / "xenia-edge.config.toml").unlink()
check(edge().toml == home / "Xenia" / "xenia-edge.config.toml")
log.unlink()
import shutil as _sh  # noqa: E402
_sh.rmtree(home)
_sh.rmtree(P.USERDATA / "home-of")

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
