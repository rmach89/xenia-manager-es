"""Installing title updates and DLC from a USB drive.
Run from the repo root:  python3 tests/test_usb.py
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402  (temp XM_USERDATA)

os.environ["XM_PLATFORM"] = "hippos"
os.environ["XM_USB_ANY_FOLDER"] = "1"            # plain folders stand in for mounted drives
from xenia_manager import content, saves, xbox  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


base = P.USERDATA / "usbroots"
media, runmedia = base / "media", base / "run" / "media"
P.USB_ROOTS[:] = [media, runmedia]
check(P.usb_drives() == [])
# Batocera style: /media/<drive>; HippOS (udisks2): /run/media/<user>/<drive>
stick = media / "STICK"
other = runmedia / "hippos" / "BACKUP"
stick.mkdir(parents=True)
other.mkdir(parents=True)
(media / ".hidden").mkdir()
check(P.usb_drives() == [("STICK", stick), ("BACKUP", other)], P.usb_drives())
# save exports offer them too
check([n for n, _ in saves.export_destinations()][1:] == ["USB: STICK", "USB: BACKUP"])

TID, OTHER = tc.TID, "41560817"
tu = stick / "Content" / "0000000000000000" / TID / "000B0000" / "TU_UPDATE"
tc.make_stfs(tu, TID, xbox.TYPE_TU, "Title Update 3")
dlc = stick / "dlc" / "map pack"
tc.make_stfs(dlc, TID, xbox.TYPE_DLC, "Map Pack")
tc.make_stfs(stick / "other game", OTHER, xbox.TYPE_TU, "Other Update")
(stick / "photo.jpg").write_bytes(b"\xff\xd8" + b"\0" * 64)               # not a package: ignored
deep = stick / "a" / "b" / "c" / "d" / "e" / "f" / "g" / "too deep"
tc.make_stfs(deep, TID, xbox.TYPE_TU, "Too Deep")                         # past 6 folders: not searched
tc.make_stfs(stick / "System Volume Information" / "x", TID, xbox.TYPE_TU, "Skip")

found = content.usb_packages(stick)
names = sorted(i.display_name for _, i in found)
check(names == ["Map Pack", "Other Update", "Title Update 3"], names)
check(sorted(i.display_name for _, i in content.usb_packages(stick, TID)) == ["Map Pack", "Title Update 3"])

# the screens: a USB drive's list copies (the drive is left as it is)
from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("XM", bigscreen=True)


def finish_task() -> None:
    """Wait for the background search and hand its result on, as the UI does."""
    task = app.dialog
    while True:
        kind, *rest = task.q.get(timeout=30)
        if kind == "ok":
            app.dialog = None
            task.on_done(rest[0])
            return
        if kind == "err":
            raise rest[0]
home = screens.Home(app)
app.push(home)
usb_item = next(i for i in home.items if i.label == "Install from USB drive")
check(usb_item.value() == "2")
app.call(usb_item.action)                                                 # two drives: pick one
check(isinstance(app.stack[-1], screens.ChoiceScreen))
app.call(app.stack[-1].items[0].action)                                   # STICK
finish_task()
scr = app.stack[-1]
check(isinstance(scr, screens.InboxScreen) and scr.title == "USB: STICK", scr)
check(scr.items[0].label == "Install all (3)", [i.label for i in scr.items])
installs = []
screens.install_many = lambda a, paths, move=False, link=False: installs.append((paths, move or link))
app.call(scr.items[0].action)
check(installs and len(installs[0][0]) == 3 and installs[0][1] is False, installs)   # copied: not moved, not linked
check(tu.exists())

# one drive only: straight to its list; a game's own page looks for that game only
(other).rmdir()
app.push(home)
installs.clear()
screens.open_usb(app, TID)
finish_task()
check(sorted(l for l in (i.label for i in app.stack[-1].items) if not l.startswith("Install")
             and l != "Packages") == ["Map Pack", "Title Update 3"])
# no drive at all
import shutil  # noqa: E402
shutil.rmtree(base)
screens.open_usb(app)
check(app.dialog.title.startswith("!") is False and "No USB drive" in app.dialog.title)
print(f"all {ok} USB checks passed")
