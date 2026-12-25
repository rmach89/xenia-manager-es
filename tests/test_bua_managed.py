"""Installed from BUA: BUA updates and uninstalls it. Run:  python3 tests/test_bua_managed.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402,F401

from xenia_manager import updater  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


P.DATA_DIR.mkdir(parents=True, exist_ok=True)
marker = P.DATA_DIR / "installed-by"
for f in (marker, P.DATA_DIR / "installed-by-bua"):
    f.unlink(missing_ok=True)
check(updater.installed_by() == "" and not updater.managed_by_bua())        # the curl install updates itself
marker.write_text("hippos-store\n")
check(updater.installed_by() == "hippos-store" and not updater.managed_by_bua())
marker.write_text("bua\n")
check(updater.managed_by_bua())
try:
    updater.update()
    check(False, "update must refuse")
except RuntimeError as e:
    check("BUA's Updater" in str(e))
marker.unlink()
(P.DATA_DIR / "installed-by-bua").write_text("")                          # 1.16.2's name for it
check(updater.managed_by_bua())
(P.DATA_DIR / "installed-by-bua").unlink()

# the main menu: no in-app uninstaller when BUA / the Content Downloader installed it
sys.path.insert(0, str(HERE / "fakepygame"))
from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("Xenia Manager", bigscreen=True)


def labels():
    s = screens.Home(app)
    s.build()
    return [i.label for i in s.items]


check("Uninstall Xenia Manager" in labels())
marker.write_text("bua\n")
check("Uninstall Xenia Manager" not in labels() and labels()[-1] == "Exit")
marker.unlink()
print(f"all {ok} BUA-managed checks passed")
