"""The window is Xenia Manager's from the first moment, never "pygame".
Run:  python3 tests/test_window.py"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401

for k in ("PYGAME_HIDE_SUPPORT_PROMPT", "SDL_APP_NAME", "SDL_VIDEO_X11_WMCLASS", "SDL_VIDEO_WAYLAND_WMCLASS"):
    os.environ.pop(k, None)
import pygame  # noqa: E402
from xenia_manager.ui import core  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# set before pygame starts the display
check(os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] == "1")
check(os.environ["SDL_APP_NAME"] == "Xenia Manager")
check(os.environ["SDL_VIDEO_X11_WMCLASS"] == "xenia-manager" == os.environ["SDL_VIDEO_WAYLAND_WMCLASS"])
# the .desktop entries name the same window class
for f in ("xenia-manager.desktop", "xenia-manager-bigscreen.desktop"):
    check("StartupWMClass=xenia-manager" in (HERE.parent / "integration" / "desktop" / f).read_text())
# the icon is found from the repo layout (and from the installed one: <app>/assets)
check(any(os.path.isfile(p) for p in core.ICON_PATHS), core.ICON_PATHS)

calls = []
d = pygame.display
orig = {n: getattr(d, n) for n in ("init", "set_caption", "set_icon", "set_mode")}
for n, f in orig.items():
    setattr(d, n, (lambda n=n, f=f: (lambda *a, **k: (calls.append((n, a[0] if a else None)), f(*a, **k))[1]))())
app = core.App("Xenia Manager", bigscreen=False)
names = [c[0] for c in calls]
check(names.index("set_caption") < names.index("set_mode") and names.index("set_icon") < names.index("set_mode"), names)
check(("set_caption", "Xenia Manager") in calls)
# and again when the window comes back after a game
calls.clear()
app.run_external(lambda: 0)
names = [c[0] for c in calls]
check(names[:1] == ["init"] and names.index("set_caption") < names.index("set_mode"), names)
print(f"all {ok} window checks passed")
