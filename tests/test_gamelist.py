"""Searching and sorting the game list. Run:  python3 tests/test_gamelist.py"""
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import library, playtime  # noqa: E402
from xenia_manager.ui import core, screens  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


G = [library.Game(path=f"/r/{n}.iso", name=n, title_id=t, kind="disc") for n, t in
     (("Halo Reach", "4D53085B"), ("Halo 3", "4D5307E6"), ("Gears of War", "4D5307D5"), ("Alan Wake", "4D5307FC"))]
screens._games = lambda app: G
now = time.time()
data = {G[2].key: {"seconds": 7200, "sessions": 3, "last": now - 86400},
        G[3].key: {"seconds": 600, "sessions": 1, "last": now}}
playtime.get = lambda key: data.get(key, {"seconds": 0, "sessions": 0, "last": 0})

app = core.App("XM", bigscreen=True)
gl = screens.GameList(app)
app.push(gl)


def names():
    return [i.label for i in app.stack[-1].items if not i.header and i.label not in ("Search", "Sort by")]


check(names() == ["Alan Wake", "Gears of War", "Halo 3", "Halo Reach"], names())
sort = next(i for i in gl.items if i.label == "Sort by")
sort.right()
check(sort.value() == "Recently played" and names()[:2] == ["Alan Wake", "Gears of War"], names())
next(i for i in app.stack[-1].items if i.label == "Sort by").right()
check(names()[:2] == ["Gears of War", "Alan Wake"], names())                 # most played
next(i for i in app.stack[-1].items if i.label == "Sort by").right()          # back to name

search = next(i for i in app.stack[-1].items if i.label == "Search")
check(search.value() == "All games")
app.call(search.action)
kb = app.dialog
check(isinstance(kb, core.TextInput))
kb.value = "halo"
kb.finish(app)
app.dialog = None
check(names() == ["Halo 3", "Halo Reach"], names())
s2 = next(i for i in app.stack[-1].items if i.label == "Search")
check(s2.value() == '"halo"  (2 of 4)', s2.value())
check([g.name for g in screens.filter_games(G, "reach halo")] == ["Halo Reach"])       # every word, any order
check([g.name for g in screens.filter_games(G, "4d5307d5")] == ["Gears of War"])     # Title ID works too
screens.GameList.search = "zzz"
app.refresh()
check(any(i.label == 'No games match "zzz"' for i in app.stack[-1].items))
s3 = next(i for i in app.stack[-1].items if i.label == "Search")
s3.options()                                                                         # X clears
check(screens.GameList.search == "" and len(names()) == 4)
print(f"all {ok} game list checks passed")
