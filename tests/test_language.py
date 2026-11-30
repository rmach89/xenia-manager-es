"""Console language in every build: Edge's [Console], Canary's and Netplay's
xconfig.settings. Run from the repo root:  python3 tests/test_language.py
"""
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402  (temp XM_USERDATA)

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import hook, library, profiles, xconfigfile  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def console_file(path: Path, language: int = 1) -> None:
    """An xconfig.settings like Xenia writes: 0x1A18 bytes, language at 0x912."""
    data = bytearray(xconfigfile.FILE_SIZE)
    struct.pack_into(">I", data, 0x8E6 + 0x2C, language)
    data[0x926] = 103                                        # country, untouched
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(data))


P.HOME.mkdir(parents=True, exist_ok=True)
(P.HOME / "hippos.conf").write_text("")
canary_toml = P.USERDATA / "emulators" / "xenia-canary" / "current" / "xenia-canary.config.toml"
canary_toml.parent.mkdir(parents=True, exist_ok=True)
canary_toml.write_text("[Storage]\n")
cx = xconfigfile.path_for(canary_toml)
console_file(cx)
np_toml = P.netplay_paths().home / "xenia-canary-netplay.config.toml"
np_toml.parent.mkdir(parents=True, exist_ok=True)
np_toml.write_text("")
nx = xconfigfile.path_for(np_toml)
console_file(nx)

check(xconfigfile.get_language(cx) == 1)
check(xconfigfile.set_language(cx, 2) and xconfigfile.get_language(cx) == 2)
check(not xconfigfile.set_language(cx, 2))                   # unchanged: not rewritten
check(cx.read_bytes()[0x926] == 103 and len(cx.read_bytes()) == xconfigfile.FILE_SIZE)
# not made yet, or too small: left alone
check(not xconfigfile.set_language(cx.with_name("missing.settings"), 3))
small = cx.with_name("small.settings")
small.write_bytes(b"\0" * 16)
check(not xconfigfile.set_language(small, 3) and small.read_bytes() == b"\0" * 16)

# a game's language, else the one for all games
ROM = "Lost Odyssey.iso"
rom = f"/userdata/roms/xbox360/{ROM}"
g = library.Game(path=rom, name="Lost Odyssey", title_id="4D5307F1", kind="disc")
library.find = lambda r: g
profiles.set_setting(profiles.GLOBAL, profiles.LANGUAGE_KEY, 4)          # French for all games
check(profiles.console_language(g.key, ROM) == 4)
hook.apply_console_language(rom)
check(xconfigfile.get_language(cx) == 4 and xconfigfile.get_language(nx) == 4)
profiles.set_setting(g.key, profiles.LANGUAGE_KEY, 2, ROM, name=g.name, rom_path=rom)   # Japanese for this one
check(profiles.console_language(g.key, ROM) == 2)
hook.apply_console_language(rom)
check(xconfigfile.get_language(cx) == 2 and xconfigfile.get_language(nx) == 2)

# Edge takes it from [Console]
edge = profiles.effective_settings(g.key, build="xenia-edge", rom_name=ROM)
check(edge.get("Console.user_language") == 2 and "XConfig.user_language" not in edge, edge)
canary = profiles.effective_settings(g.key, build="xenia-canary", rom_name=ROM)
# on HippOS the Canary launcher writes [XConfig] from EmulationStation's option itself
check("XConfig.user_language" not in canary, canary)

# nothing chosen anywhere: files left as they are
profiles.set_setting(g.key, profiles.LANGUAGE_KEY, None, ROM)
profiles.set_setting(profiles.GLOBAL, profiles.LANGUAGE_KEY, None)
check(profiles.console_language(g.key, ROM) is None)
hook.apply_console_language(rom)
check(xconfigfile.get_language(cx) == 2)
print(f"all {ok} console language checks passed")
