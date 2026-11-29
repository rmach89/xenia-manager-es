"""Moving Xenia Edge's own content folder into the shared one.

Run from the repo root:  python3 tests/test_sharedcontent.py
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402,F401  (sets XM_USERDATA to a temp dir)

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import gamer, sharedcontent as SC, tomlio  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    (path.write_bytes if isinstance(data, bytes) else path.write_text)(data)


emu = P.USERDATA / "emulators"
shared = P.USERDATA / "saves" / "xbox360"
home = P.USERDATA / "fakehome"
os.environ["HOME"] = str(home)
os.environ.pop("XDG_DATA_HOME", None)
SC.edge_running = lambda: False

# nothing installed: nothing to do
check(SC.unify() is None)

# Canary uses the shared folder; Edge, started without HippOS's storage root, its own
write(emu / "xenia-canary" / "current" / "xenia-canary.config.toml", f'[Storage]\ncontent_root = "{shared}"\n')
write(emu / "xenia-edge" / "bin" / "xenia-edge", "#!/bin/sh\n")
(emu / "xenia-edge" / "bin" / "xenia-edge").chmod(0o755)
edge_toml = home / "Xenia" / "xenia-edge.config.toml"
write(edge_toml, '[GPU]\ngpu = "vulkan"\n\n[Storage]\nmount_cache = true\n')
own = home / "Xenia" / "content"
check(SC.shared_root() == shared)
check(SC.edge_root() == (edge_toml, own), SC.edge_root())

# Edge's profile and saves; a title update in the shared folder; one save in both places
prof = own / "E0300000ABCDEF01" / "FFFE07D1" / "00010000" / "E0300000ABCDEF01"
write(prof / "Account", gamer.encrypt_account(gamer.new_account_info("zipper89")))
write(own / "E0300000ABCDEF01" / "4D53085B" / "00000001" / "save1" / "data", b"edge save")
write(own / "0000000000000000" / "4D53085B" / "00000002" / "dlc1", b"same dlc")
write(shared / "0000000000000000" / "4D53085B" / "00000002" / "dlc1", b"same dlc")       # identical
write(own / "E0300000ABCDEF01" / "4D53085B" / "00000001" / "clash", b"edge version")
write(shared / "E0300000ABCDEF01" / "4D53085B" / "00000001" / "clash", b"shared version")
write(shared / "0000000000000000" / "4D53085B" / "000B0000" / "TU_1", b"title update")

# while Edge runs, nothing moves
SC.edge_running = lambda: True
r = SC.unify()
check(r["skipped"] == "Xenia Edge running" and r["moved"] == 0 and (prof / "Account").exists(), r)
check(tomlio.load(edge_toml)["Storage"].get("content_root") is None)              # Edge's config untouched
SC.edge_running = lambda: False

r = SC.unify()
check(r["moved"] == 2 and r["same"] == 1 and r["kept_aside"] == 1, r)
check(r["from"] == str(own) and r["to"] == str(shared) and str(edge_toml) in r["configs"], r)
moved_prof = shared / "E0300000ABCDEF01" / "FFFE07D1" / "00010000" / "E0300000ABCDEF01"
check(gamer.Profile("E0300000ABCDEF01", moved_prof).gamertag == "zipper89")
check((shared / "E0300000ABCDEF01" / "4D53085B" / "00000001" / "save1" / "data").read_bytes() == b"edge save")
check((shared / "E0300000ABCDEF01" / "4D53085B" / "00000001" / "clash").read_bytes() == b"shared version")
aside = Path(r["kept_aside_in"]) / "E0300000ABCDEF01" / "4D53085B" / "00000001" / "clash"
check(aside.read_bytes() == b"edge version", aside)                                     # nothing lost
check((shared / "0000000000000000" / "4D53085B" / "000B0000" / "TU_1").exists())
check(not own.exists())                                                                 # emptied and removed
# Edge's config now points at the shared folder; its other settings untouched
cfg = tomlio.load(edge_toml)
check(cfg["Storage"]["content_root"] == str(shared) and cfg["Storage"]["mount_cache"] is True
      and cfg["GPU"]["gpu"] == "vulkan", cfg)
check(P._toml_content_root(edge_toml) == shared)
# done: nothing more to do, and every build now lists the same profiles
check(SC.edge_root() is None and SC.unify() is None)
check([p.gamertag for p in gamer.profiles()] == ["zipper89"], [p.label for p in gamer.profiles()])
check(P.content_roots() == [shared], P.content_roots())

# Edge's folder kept as a link to the shared one: already the same, nothing to do
write(edge_toml, '[Storage]\ncontent_root = "content"\n')
own.symlink_to(shared)
check(SC.edge_root() is None)
own.unlink()

# a file in Edge's folder where the shared one has a folder: kept aside, never merged into
write(edge_toml, '[Storage]\n')
write(own / "0000000000000000", b"odd file")
r = SC.unify()
check(r["kept_aside"] == 1 and (shared / "0000000000000000").is_dir())
check((Path(r["kept_aside_in"]) / "0000000000000000").read_bytes() == b"odd file")

# Netplay started from the file manager: $HOME/Xenia/xenia-canary-netplay.config.toml
np_prog = emu / "xenia-netplay" / "emulator"
write(np_prog / "xenia_canary_netplay", b"\x7fELF")
np_cfg = home / "Xenia" / "xenia-canary-netplay.config.toml"
check(not np_cfg.exists())
r = SC.unify()                                    # installed, not started on its own yet: set up ahead
check(np_cfg.is_file() and tomlio.load(np_cfg)["Storage"]["content_root"] == str(shared), r)
check(SC.unify() is None)                         # nothing more to do
# it was started on its own before the fix: its own content folder holds a profile
write(np_cfg, '[Storage]\n')
nprof = own / "E0300000ABCDEF03" / "FFFE07D1" / "00010000" / "E0300000ABCDEF03"
write(nprof / "Account", gamer.encrypt_account(gamer.new_account_info("NetGuy")))
r = SC.unify()
check(r["moved"] == 1 and tomlio.load(np_cfg)["Storage"]["content_root"] == str(shared), r)
check("NetGuy" in [p.gamertag for p in gamer.profiles(shared)])
# its log names another storage root: that config is set up too
other = P.USERDATA / "np-storage"
other.mkdir()
write(np_prog / "xenia.log", f"i> 00000001 Storage root: {other}\ni> 00000001 Content root: {other}/content\n")
r = SC.unify()
check((other / "xenia-canary-netplay.config.toml").is_file(), r)
check(tomlio.load(other / "xenia-canary-netplay.config.toml")["Storage"]["content_root"] == str(shared))

# exactly what the user's logs showed: Netplay started from the desktop used
# /userdata/.local/share/Xenia with content_root = "", and this app runs
# without XDG_DATA_HOME, with HOME somewhere else
os.environ["HOME"] = str(P.USERDATA / "elsewhere")
(np_prog / "xenia.log").unlink()
real = P.USERDATA / ".local" / "share" / "Xenia"
write(real / "xenia-canary-netplay.config.toml", '[Storage]\ncache_root = ""\ncontent_root = ""\nstorage_root = ""\n')
write(real / "content" / "E0300000ABCDEF04" / "FFFE07D1" / "00010000" / "E0300000ABCDEF04" / "Account",
      gamer.encrypt_account(gamer.new_account_info("Desk")))
r = SC.unify()
check(tomlio.load(real / "xenia-canary-netplay.config.toml")["Storage"]["content_root"] == str(shared), r)
check(tomlio.load(real / "xenia-canary-netplay.config.toml")["Storage"]["storage_root"] == "")
check("Desk" in [p.gamertag for p in gamer.profiles(shared)])
# the same folder also gets Edge and Canary set up ahead
check(tomlio.load(real / "xenia-edge.config.toml")["Storage"]["content_root"] == str(shared))

# the background service does this on its own, every 15 seconds
from xenia_manager import hook  # noqa: E402
check("unify_quietly()" in Path(hook.__file__).read_text())

# a long process name is matched by its first 15 characters, as Linux stores it
calls = []
SC.subprocess.run = lambda cmd, **kw: (calls.append(cmd), type("R", (), {"returncode": 1})())[1]
SC.running("xenia-netplay")
check(calls and calls[0][-1] == "xenia_canary_ne", calls)
import subprocess as _sp  # noqa: E402
SC.subprocess.run = _sp.run
os.environ["HOME"] = str(home)

# Netplay: a launch first brings Edge's profiles over, then uses the shared folder
from xenia_manager import netplay  # noqa: E402
write(edge_toml, '[Storage]\n')
prof2 = own / "E0300000ABCDEF02" / "FFFE07D1" / "00010000" / "E0300000ABCDEF02"
write(prof2 / "Account", gamer.encrypt_account(gamer.new_account_info("Netplayer")))
cfg = netplay.prepare_config(str(P.USERDATA / "roms" / "xbox360" / "Halo Reach.iso"))
check(tomlio.load(cfg)["Storage"]["content_root"] == str(shared))
check((shared / "E0300000ABCDEF02" / "FFFE07D1" / "00010000" / "E0300000ABCDEF02" / "Account").is_file())
check("Netplayer" in [p.gamertag for p in gamer.profiles(shared)])

# not HippOS: never touched
os.environ["XM_PLATFORM"] = "batocera"
P.detect_os.cache_clear()
check(SC.edge_root() is None)

print(f"all {ok} shared content checks passed")
