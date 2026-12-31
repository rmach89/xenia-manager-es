"""Send to the developer: what is collected, what is blanked, and the sending.
Run:  python3 tests/test_report.py"""
import http.server
import json
import os
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401

from xenia_manager import netplay, report  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# ---- blanking -------------------------------------------------------------------------
words = [("RMach Gamer", "[gamertag]"), ("E030000012345678", "[profile]")]
h = lambda t: report.hide_private(t, words)  # noqa: E731
check(h("Signed in rmach gamer (E030000012345678)") == "Signed in [gamertag] ([profile])")
check(h("other profile E0300000ABCDEF01 and 0009000000001234") == "other profile [profile] and [profile]")
check(h("connecting to 10.0.0.197:36000") == "connecting to [address]:36000")
check(h("mac 00:22:48:12:34:AB") == "mac [address]" and h("MAC address: 002248123456") == "MAC address: [address]")
check(h("fe80:0:0:0:1:2:3:4") == "[address]")
check(h("me@mail.example.com") == "[email]")
check(h('api_key = "abc def"') == "api_key = [hidden]" and h("Authorization: Bearer xyz") == "Authorization: [hidden]")
check(h("/home/randy/Xenia/x.log") == "/home/[user]/Xenia/x.log")
for keep in ("127.0.0.1", "v2.0.5.0", "Title version 1.0.10.0", "base 0.0.0.5", "10:41:22,123 INFO",
             "Title ID 4D5307E6", "GPU.vsync = true", "/userdata/roms/xbox360/Halo 3.iso", "1.16.15"):
    check(h(keep) == keep, (keep, h(keep)))

# ---- what is collected ----------------------------------------------------------------
for p in (P.LOG_FILE, P.HOOK_LOG, P.WATCH_LOG, P.INSTALL_LOG):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"{p.name} from 10.0.0.197\n")
(P.LOGS_DIR / "es_launch_stderr.log").write_text("x" * 50 + "\n" + "line é\x1b[0m\n" * 2000)
(P.LOGS_DIR / "es_launch_stdout.log").write_text("")
prog = P.netplay_paths().program
prog.mkdir(parents=True, exist_ok=True)
(prog / "xenia_canary_netplay.log").write_text("newest xenia log\n")
r = report.collect()
names = [lg["name"] for lg in r["logs"]]
check(names[:2] == ["xenia-manager.log", "xenia_canary_netplay.log"] and "es_launch_stderr.log" in names, names)
check("es_launch_stdout.log" not in names and len(names) <= 6)                      # empty: left out
check("[address]" in r["logs"][0]["text"] and "10.0.0.197" not in json.dumps(r))
err = next(lg["text"] for lg in r["logs"] if lg["name"] == "es_launch_stderr.log")
check(err.startswith("[earlier lines left out]\nline") and len(err) < 6100 and "\x1b" not in err)
check(r["system"].startswith("Xenia Manager ") and "Xenia Netplay:" in r["system"])
data = report.message(" Won't open 10.0.0.9 ", "password: hunter2", r)
check(data["summary"] == "Won't open [address]" and data["what"] == "password: [hidden]")
check(all(part in report.preview(data) for part in (data["summary"], data["what"], data["system"], r["logs"][0]["text"])))
# the person's own Netplay server
netplay.current_server = lambda: "myhouse.example.net:36000/"
check(report.hide_private("whoami at myhouse.example.net:36000/v1") == "whoami at [server]/v1")

# ---- the relay ------------------------------------------------------------------------
state = {"ready": b'{"ready": true}', "status": 200, "answer": b'{"number": 12, "url": "https://github.com/x/issues/12"}'}
got = {}


class Relay(http.server.BaseHTTPRequestHandler):
    def _reply(self, status, body):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        got["path"] = self.path
        self._reply(200, state["ready"])

    def do_POST(self):
        got["headers"] = dict(self.headers)
        got["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._reply(state["status"], state["answer"])

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Relay)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["XM_LOG_RELAY"] = f"http://127.0.0.1:{srv.server_port}"
check(report.ready() and got["path"] == "/xenia-manager/ready")
state["ready"] = b"PS5 on Batocera log relay. The AnyPS5 converter sends logs here.\n"  # before Xenia Manager was added
check(report.ready() is False)
state["ready"] = b'{"ready": true}'
check(report.send(data) == (12, "https://github.com/x/issues/12"))
check({k.lower(): v for k, v in got["headers"].items()}["x-xenia-manager"] == "log-1" and got["body"] == data)
state.update(status=429, answer=b'{"error": "Only 5 logs a day can be sent from one computer. Try again tomorrow."}')
try:
    report.send(data)
    check(False)
except RuntimeError as e:
    check("Only 5 logs a day" in str(e))
state.update(status=200, answer=b"<html>")
try:
    report.send(data)
    check(False)
except RuntimeError as e:
    check("couldn't be read" in str(e))

# ---- the screens ----------------------------------------------------------------------
from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("Xenia Manager", bigscreen=True)
state.update(status=200, answer=b'{"number": 13, "url": "https://github.com/x/issues/13"}')


def finish():
    t = app.dialog
    app.dialog = None
    for _ in range(1000):
        if not t.q.empty() and t.q.queue[-1][0] != "p":
            break
        time.sleep(0.01)
    while True:
        kind, *rest = t.q.get(timeout=20)
        if kind == "ok":
            return t.on_done(rest[0])
        if kind == "err":
            raise rest[0]


home = screens.Home(app)
app.push(home)
item = next(i for i in home.items if i.label == "Send to the developer")
got.clear()
item.action()
finish()
check(app.dialog.title == "Send to the developer" and [b[0] for b in app.dialog.buttons] == ["Next", "Cancel"])
app.dialog.buttons[0][1]()
check(len(app.dialog.buttons) == 3)
app._draw_dialog() if hasattr(app, "surf") else None
app.dialog.buttons[0][1]()
app.dialog.on_done("   ")
check(app.dialog.title == "Nothing was sent")
item.action()
finish()
app.dialog.buttons[0][1]()
app.dialog.buttons[1][1]()                                                           # I tested it: works
app.dialog.on_done("Title")
app.dialog.on_done("It broke")
finish()
scr = app.stack[-1]
check(isinstance(scr, screens.SendLogScreen) and "body" not in got)                  # nothing sent yet
scr.draw_screen()
check("".join(scr.lines).replace(" ", "") == scr.text.replace("\n", "").replace("\t", "").replace(" ", ""))
scr.handle(core.DOWN)
check(scr.scroll == 3)
scr.handle(core.ACCEPT)
check("public issue" in app.dialog.text and "body" not in got)
app.dialog.buttons[0][1]()
finish()
check(got["body"]["summary"] == "Test (works): Title" and got["body"]["what"] == "It broke" and app.dialog.title == "Sent" and app.stack[-1] is home)
state["ready"] = b"old relay"
item.action()
finish()
check(app.dialog.title == "Not available yet")
srv.shutdown()
print(f"all {ok} send-to-the-developer checks passed")
