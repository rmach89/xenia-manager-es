"""What's new after an update. Run:  python3 tests/test_whatsnew.py"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401

from xenia_manager import __version__, whatsnew  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


e = whatsnew.entries()
check(e and e[0][0] == __version__, (e[:1], __version__))           # the changelog covers this version
check(all(lines for _, lines in e))
check(not any("**" in ln for _, lines in e for ln in lines))
# first start: nothing shown, version remembered
check(whatsnew.seen() is None and whatsnew.pending() == [])
whatsnew.mark_seen()
check(whatsnew.seen() == __version__ and whatsnew.pending() == [])
# after updating from 1.9.0: everything newer, newest first, nothing older
whatsnew._seen_file().write_text("1.9.0")
shown = [v for v, _ in whatsnew.pending()]
check(shown[0] == __version__ and "1.10.0" in shown and "1.9.2" in shown and "1.9.0" not in shown, shown)
check(shown == sorted(shown, key=whatsnew._key, reverse=True))

from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("XM", bigscreen=True)
scr = screens.WhatsNewScreen(app, whatsnew.pending())
app.push(scr)
heads = [i.label for i in scr.items if i.header]
check(heads == shown, heads)
check(any(i.label.startswith("Play with each Xenia build") for i in scr.items))
home = screens.Home(app)
app.push(home)
check(any(i.label == "What's new" for i in home.items))
print(f"all {ok} what's new checks passed")
