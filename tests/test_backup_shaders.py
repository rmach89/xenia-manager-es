"""Automatic save backups before playing, and clearing a game's shader cache.
Run:  python3 tests/test_backup_shaders.py"""
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import saves, shadercache  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


TID = tc.TID
root = P.content_root()
save = root / "E030000011111111" / TID / "00000001" / "slot1"
save.parent.mkdir(parents=True, exist_ok=True)
save.write_bytes(b"save data")

# off by default: nothing made
check(saves.auto_keep() == 0 and saves.auto_backup(TID) is None)
saves.set_auto_keep(3)
check(saves.auto_keep() == 3)
made = []
for n in range(5):
    p = saves.auto_backup(TID)
    os.utime(p, (time.time() + n, time.time() + n))      # distinct times
    made.append(p)
    time.sleep(1.05)                                    # distinct names (one per second)
manual = saves.backup(TID)                              # one made by hand
autos = [b for b in saves.backups(TID) if saves.AUTO_TAG in b.path.name]
check(len(autos) == 3, [b.path.name for b in autos])
check(set(b.path for b in autos) == set(made[2:]))      # the newest three kept
check(manual.exists())                                  # manual backups never removed
check(any("(auto, before playing)" in b.label for b in autos))
# no saves yet for a game: nothing to back up
check(saves.auto_backup("41560817") is None)

# ---- shader cache ----
cache = P.USERDATA / "cache" / "xenia" / "shaders"       # HippOS's launchers' cache_root
(cache / "shareable").mkdir(parents=True)
(cache / "local").mkdir(parents=True)
mine = [cache / "shareable" / f"{TID}.xsh", cache / "shareable" / f"{TID}.rtvf.d3d12.xpso",
        cache / "local" / f"{TID}.vk.bin"]
for f in mine:
    f.write_bytes(b"x" * 2048)
theirs = cache / "shareable" / "41560817.xsh"
theirs.write_bytes(b"y" * 10)
# a standalone build's own cache_host
cfg = P.USERDATA / ".local" / "share" / "Xenia" / "xenia-edge.config.toml"
cfg.parent.mkdir(parents=True)
cfg.write_text("[Storage]\n")
(cfg.parent / "cache_host" / "shaders" / "shareable").mkdir(parents=True)
extra = cfg.parent / "cache_host" / "shaders" / "shareable" / f"{TID}.xsh"
extra.write_bytes(b"z" * 1024)
from xenia_manager import autologin  # noqa: E402
autologin.configs = lambda: [cfg]
check(set(shadercache.files(TID)) == set(mine) | {extra}, shadercache.files(TID))
check(shadercache.size(TID) == 3 * 2048 + 1024)
check(shadercache.label(shadercache.size(TID)) == "7.0 KB" and shadercache.label(0) == "Empty")
check(shadercache.clear(TID) == 4)
check(shadercache.files(TID) == [] and theirs.exists())   # other games' shaders untouched
print(f"all {ok} backup and shader cache checks passed")
