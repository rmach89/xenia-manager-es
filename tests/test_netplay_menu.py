"""Xenia Netplay in the desktop menus (F1, KDE Plasma, HippOS's start menu), and
opening it on its own. Run:  python3 tests/test_netplay_menu.py"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402,F401

from xenia_manager import netplay, tomlio  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


ROOT = HERE.parent
entry = (ROOT / "integration/desktop/xenia-netplay.desktop").read_text()
check("batocera.linux" in entry.split("Categories=")[1])               # F1 lists only this category
check("Exec=/userdata/system/xenia-manager/bin/xenia-manager netplay launch\n" in entry)
check((ROOT / "assets/netplay-icon.png").is_file())

# the program folder as the installer leaves it
source = P.APP_DIR / "integration/desktop/xenia-netplay.desktop"
source.parent.mkdir(parents=True, exist_ok=True)
source.write_text(entry)
installed = {"v": True}
netplay.installed = lambda: installed["v"]

for os_name in ("batocera", "hippos"):
    os.environ["XM_PLATFORM"] = os_name
    P.detect_os.cache_clear()
    links = netplay.menu_entry_links()
    check(links[0] == P.HOME / ".local/share/applications/xenia-netplay.desktop")
    check(len(links) == (2 if os_name == "hippos" else 1))
    if os_name == "hippos":
        check(links[1] == P.USERDATA / ".local/share/applications/xenia-netplay.desktop")
    installed["v"] = True
    netplay.update_menu_entry()
    netplay.update_menu_entry()                                          # twice is fine
    check(all(l.is_symlink() and os.readlink(l) == str(source) for l in links), os_name)
    installed["v"] = False
    netplay.update_menu_entry()
    check(not any(l.exists() or l.is_symlink() for l in links), os_name)
    # someone else's file of that name is left alone
    links[0].parent.mkdir(parents=True, exist_ok=True)
    links[0].write_text("theirs")
    netplay.update_menu_entry()
    check(links[0].read_text() == "theirs")
    links[0].unlink()

# ---- opening Netplay on its own: windowed, shared settings, no game's profile ----------
os.environ["XM_PLATFORM"] = "batocera"
P.detect_os.cache_clear()
n = P.netplay_paths()
n.program.mkdir(parents=True, exist_ok=True)
exe = n.program / netplay.BINARY
exe.write_text("#!/bin/sh\n")
exe.chmod(0o755)
n.marker.write_text(json.dumps({"version": "t", "platform": "linux"}))
installed["v"] = True
netplay.exe_path = lambda: exe
# the last game left a resolution scale behind (undo says it was not set before)
n.home.mkdir(parents=True, exist_ok=True)
tomlio.save(n.toml, {"GPU": {"draw_resolution_scale_x": 3}, "Netplay": {"api_address": "keep"}})
(n.home / netplay.UNDO_NAME).write_text(json.dumps({"GPU.draw_resolution_scale_x": "__xm_missing__"}))
cmd, env = netplay.plain_command()
check(cmd[0] == str(exe) and cmd[1] == f"--config={n.toml}" and "--fullscreen=false" in cmd and len(cmd) == 3)
check(env.get("SDL_JOYSTICK_HIDAPI") == "0")
data = tomlio.load(n.toml)
check(tomlio.get_path(data, "GPU.draw_resolution_scale_x", None) is None)   # the game's profile is undone
check(tomlio.get_path(data, "Netplay.api_address", None) == "keep")         # Netplay's own settings stay
check(tomlio.get_path(data, "Storage.content_root", None))                  # shared saves / profiles
check(json.loads((n.home / netplay.UNDO_NAME).read_text()) == {})

# ---- settings Netplay's Linux build can't start with -----------------------------------
# Edge's config turns the dedicated XMA thread off: Netplay aborts with that
edge = P.HOME / "configs/Xenia/xenia-edge.config.toml"
edge.parent.mkdir(parents=True, exist_ok=True)
tomlio.save(edge, {"APU": {"use_dedicated_xma_thread": False, "apu": "sdl"}})
netplay.plain_command()
data = tomlio.load(n.toml)
check(tomlio.get_path(data, "APU.use_dedicated_xma_thread", "gone") == "gone")
check(tomlio.get_path(data, "APU.apu", None) == "sdl")                     # the rest is still copied
tomlio.save(edge, {"APU": {"use_dedicated_xma_thread": True}})
netplay.plain_command()
check(tomlio.get_path(tomlio.load(n.toml), "APU.use_dedicated_xma_thread", None) is True)   # on is fine
# a game's profile can set it off too
d = {"APU": {"use_dedicated_xma_thread": False}}
check(tomlio.get_path(netplay._drop_unsupported(d), "APU.use_dedicated_xma_thread", "gone") == "gone")
src = (HERE.parent / "app/xenia_manager/netplay.py").read_text()
prep = src[src.index("def prepare_config("):src.index("def _host_base_toml(")]
check(prep.index("_drop_unsupported(data)") < prep.index("tomlio.save(_paths().toml, data)"))

# ---- the Netplay server: never the build's LAN placeholder -----------------------------
edge.unlink()
PUB = netplay.PUBLIC_SERVER
srv = lambda: tomlio.get_path(tomlio.load(n.toml), "Live.api_address", None)
for start in (None, "", "192.168.0.1:36000/"):                      # missing, empty, build default
    live = {"api_list": "https://other.example/, " + PUB + ","}
    if start is not None:
        live["api_address"] = start
    tomlio.save(n.toml, {"Live": live})
    netplay.plain_command()
    check(srv() == "https://other.example/", start)                 # first of Netplay's own list
tomlio.save(n.toml, {"Live": {"api_address": "192.168.0.1:36000/"}})
netplay.plain_command()
check(srv() == PUB)                                                  # no list: the public server
tomlio.save(n.toml, {"Live": {"api_address": "10.0.0.5:36000/"}})
netplay.plain_command()
check(srv() == "10.0.0.5:36000/")                                    # the user's own server is kept
# picked in Xenia Manager: always used, even the placeholder address; "/" added
netplay.set_server("192.168.0.1:36000")
check(netplay.chosen_server() == "192.168.0.1:36000/" and srv() == "192.168.0.1:36000/")
netplay.plain_command()
check(srv() == "192.168.0.1:36000/" and netplay.current_server() == "192.168.0.1:36000/")
netplay.set_server("")                                               # back to automatic
check(netplay.chosen_server() == "" and srv() == PUB)
# a game launch (prepare_config) goes through the same base config
src = (HERE.parent / "app/xenia_manager/netplay.py").read_text()
base = src[src.index("def _base_config("):src.index("def prepare_config(")]
check("_fix_server(data)" in base)

print(f"all {ok} Netplay menu checks passed")
