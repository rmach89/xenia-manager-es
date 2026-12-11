"""Batocera 44: the game-start script must not let its background helper keep
the launcher's sockets open (batocera-launch waits for them to close before
starting the emulator). Run:  python3 tests/test_gamestart_fds.py"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


def run_script(script: Path, extra_fd_closes: bool) -> float:
    """Start the script the way batocera-launch does: output through a socket,
    plus an extra inherited socketpair end. Returns how long until every
    socket the launcher reads reached EOF (the helper is still running)."""
    out_r, out_w = socket.socketpair()
    extra_r, extra_w = socket.socketpair()
    os.set_inheritable(extra_w.fileno(), True)
    proc = subprocess.Popen(["bash", str(script), "gameStart", "xbox360", "xenia-edge", "xenia-edge", "/x.iso"],
                            stdin=subprocess.DEVNULL, stdout=out_w.fileno(), stderr=out_w.fileno(),
                            pass_fds=(extra_w.fileno(),))
    out_w.close()
    extra_w.close()
    proc.wait(timeout=10)
    start = time.time()
    for s in (out_r, extra_r):
        s.settimeout(3)
        try:
            while s.recv(4096):
                pass
        except socket.timeout:
            return 99.0
    return time.time() - start


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    app = tmp / "system/xenia-manager"
    (app / "xenia_manager").mkdir(parents=True)
    # a stand-in helper that lives as long as a game: it must not hold the sockets
    (app / "xenia_manager/__init__.py").write_text("")
    (app / "xenia_manager/__main__.py").write_text("import time\ntime.sleep(8)\n")
    text = (ROOT / "integration/batocera-gamestart.sh").read_text().replace("/userdata", str(tmp))
    fixed = tmp / "gamestart.sh"
    fixed.write_text(text)
    check(run_script(fixed, True) < 2, "the helper kept the launcher's sockets open")
    # without the descriptor loop it hangs (so the test does catch the bug)
    start = text.index("for fd in /proc/$$/fd/*")
    old = tmp / "old.sh"
    old.write_text(text[:start] + text[text.index("done\n", start) + 5:])
    check(run_script(old, False) == 99.0, "the test should see the old script hang")
    subprocess.run(["pkill", "-f", str(app)], check=False)

# the hook and watcher close inherited descriptors before anything else
sys.path.insert(0, str(ROOT / "app"))
src = (ROOT / "app/xenia_manager/cli.py").read_text()
for name in ("_cmd_hook", "_cmd_watch"):
    body = src[src.index(f"def {name}("):]
    check(body.split("\n")[1].strip().startswith("_close_inherited_fds()"), name)
r, w = os.pipe()
os.set_inheritable(w, True)
code = ("import sys, time; sys.path.insert(0, %r); from xenia_manager import cli; "
        "cli._close_inherited_fds(); time.sleep(5)" % str(ROOT / "app"))
proc = subprocess.Popen([sys.executable, "-c", code], pass_fds=(w,))
os.close(w)
import select
readable, _, _ = select.select([r], [], [], 3)
check(readable and os.read(r, 10) == b"" and proc.poll() is None, "closed while still running")
proc.kill()
print(f"all {ok} game-start descriptor checks passed")
