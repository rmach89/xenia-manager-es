"""Send to the developer: turns the logs into an issue on Xenia Manager's
GitHub repository, without a GitHub account.

The logs go to a small relay (the one PS5 on Batocera and Switch 2 for
Batocera use, source in rmach89/ps5bato relay/), which holds the GitHub key and
opens the issue. Issues are public, so logins, gamertags and addresses are
blanked first, and the person reads everything before it is sent. Nothing is
ever sent without them asking.
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from . import __version__
from . import platform as P

log = logging.getLogger("xenia-manager")

RELAY = "https://ps5bato-log-relay.rmachnowski2000.workers.dev/"
HEADERS = {"X-Xenia-Manager": "log-1", "User-Agent": f"xenia-manager/{__version__}"}


def relay() -> str:
    addr = os.environ.get("XM_LOG_RELAY", RELAY)
    return addr if addr.endswith("/") else addr + "/"


# what the title of a report about a test starts with
TEST_OK, TEST_BAD = "Test (works): ", "Test (not right): "


# ---- blanking private details -------------------------------------------------------

def _private_words() -> list[tuple[str, str]]:
    """This computer's gamertags, profile IDs and own Netplay server."""
    out: list[tuple[str, str]] = []
    try:
        from . import gamer
        for prof in gamer.profiles():
            out.append((prof.xuid, "[profile]"))
            tag = prof.gamertag
            if tag and len(tag) >= 3:
                out.append((tag, "[gamertag]"))
    except Exception as e:
        log.info("send log: gamer profiles not read: %s", e)
    try:
        from . import netplay
        own = netplay.current_server()
        if own and own != netplay.PUBLIC_SERVER and own != netplay.BUILD_DEFAULT_SERVER:
            out.append((own.rstrip("/"), "[server]"))
            host = re.sub(r"^\w+://", "", own).split("/")[0].split(":")[0]
            if len(host) >= 3:
                out.append((host, "[server]"))
    except Exception as e:
        log.info("send log: Netplay server not read: %s", e)
    return sorted(out, key=lambda x: -len(x[0]))


def _address(m: re.Match) -> str:
    """An IP address, but not a version number (v1.2.3.4, version 2.0.5.0)."""
    ip = m.group(0)
    before = m.string[max(0, m.start() - 12):m.start()]
    if ip == "127.0.0.1" or ip.startswith("0.") or any(int(x) > 255 for x in ip.split(".")) \
            or re.search(r"(?i)(?:\bv|version\W{0,3})$", before):
        return ip
    return "[address]"


def hide_private(text: str, words: Optional[list[tuple[str, str]]] = None) -> str:
    for word, label in _private_words() if words is None else words:
        text = re.sub(r"(?<!\w)" + re.escape(word) + r"(?!\w)", label, text, flags=re.I)
    text = re.sub(r"(?<![0-9A-Fa-f])(?:E03|000900|B13E)[0-9A-Fa-f]+(?![0-9A-Fa-f])",
                  lambda m: "[profile]" if len(m.group(0)) == 16 else m.group(0), text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    text = re.sub(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.]*\d)", _address, text)
    text = re.sub(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b", "[address]", text)
    text = re.sub(r"(?i)(\bmac\b[^\n:=]{0,20}[:=]\s*)(?:0x)?[0-9a-f]{12}\b", r"\1[address]", text)
    text = re.sub(r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){4,7}(?::?[0-9a-fA-F]{1,4})\b", "[address]", text)
    text = re.sub(r"(/home/)[^/\s\"']+", r"\1[user]", text)
    return re.sub(r"(?i)((?:token|password|passwd|secret|api_?key|authorization)[\"']?\s*[=:]\s*)[^\n]+",
                  r"\1[hidden]", text)


# ---- what is sent -------------------------------------------------------------------

def tail(path: Path, limit: int) -> str:
    size = path.stat().st_size
    with open(path, "rb") as fh:
        fh.seek(max(0, size - limit))
        text = fh.read().decode("utf-8", "replace")
    text = "".join(ch for ch in text if ch in "\n\t" or ch.isprintable())
    return text if size <= limit else "[earlier lines left out]\n" + text.split("\n", 1)[-1]


def xenia_log() -> Optional[Path]:
    """The newest log any Xenia build wrote, next to its program or config."""
    dirs: list[Path] = []
    for v in P.variants():
        dirs += [v.toml.parent, v.installed_marker.parent]
        try:
            dirs.append(v.installed_marker.resolve().parent)
        except OSError:
            pass
    n = P.netplay_paths()
    dirs += [n.home, n.program]
    found: dict[Path, float] = {}
    for d in dict.fromkeys(dirs):
        try:
            for f in d.glob("*.log"):
                if f.is_file() and "xenia" in f.name.lower():
                    found[f] = f.stat().st_mtime
        except OSError:
            continue
    return max(found, key=lambda f: found[f]) if found else None


def _system() -> str:
    lines = [f"Xenia Manager {__version__}"]
    try:
        from . import updater
        lines[0] += f" (installed by: {updater.installed_by() or 'command'})"
    except Exception:
        pass
    version = ""
    try:
        version = Path("/usr/share/batocera/batocera.version").read_text().strip()
    except OSError:
        try:
            m = re.search(r'^PRETTY_NAME="?([^"\n]+)', Path("/etc/os-release").read_text(), re.M)
            version = m.group(1) if m else ""
        except OSError:
            pass
    lines.append(f"System: {P.os_label()} {version}".rstrip())
    try:
        m = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text())
        if m:
            lines.append("CPU: " + m.group(1).strip())
    except OSError:
        pass
    try:
        out = subprocess.run(["lspci", "-mm"], capture_output=True, text=True, timeout=10).stdout
        lines += ["Graphics: " + ln.split('" "', 2)[-1].strip('"') for ln in out.splitlines()
                  if '"VGA' in ln or '"3D' in ln or '"Display' in ln]
    except (OSError, subprocess.SubprocessError):
        pass
    lines.append("Display: " + ("Wayland" if os.environ.get("WAYLAND_DISPLAY") else "X11"))
    for v in P.variants():
        if v.key == "xenia-netplay":
            continue                       # below, with its version
        state = "not included" if not v.installed else "ready" if v.initialised else "not started yet"
        lines.append(f"{v.label}: {state}")
    try:
        from . import netplay
        lines.append(f"Xenia Netplay: {(netplay.info() or {}).get('version', 'not installed')}")
    except Exception:
        pass
    return "\n".join(lines)


def collect() -> dict:
    """{"system": text, "logs": [{"name", "text"}]}, private details blanked.
    The relay takes six logs and about 60,000 characters in all."""
    words = _private_words()
    wanted: list[tuple[Path, int]] = [
        (P.LOG_FILE, 15000),
        (P.WATCH_LOG if P.detect_os() == "hippos" else P.HOOK_LOG, 3000),
        (P.INSTALL_LOG, 4000),
    ]
    xl = xenia_log()
    if xl:
        wanted.insert(1, (xl, 18000))
    wanted += [(P.LOGS_DIR / "es_launch_stderr.log", 6000), (P.LOGS_DIR / "es_launch_stdout.log", 6000)]
    logs = []
    for path, limit in wanted:
        try:
            text = tail(path, limit) if path.is_file() else ""
        except OSError:
            continue
        if text.strip():
            logs.append({"name": path.name, "text": hide_private(text, words)})
    return {"system": hide_private(_system(), words), "logs": logs[:6]}


def message(summary: str, what: str, report: dict) -> dict:
    """Exactly what is sent; preview() shows this same data."""
    words = _private_words()
    return {"summary": hide_private(summary.strip(), words)[:80], "what": hide_private(what.strip(), words)[:2000],
            **report}


def preview(data: dict) -> str:
    parts = [f"Title: [Log] {data['summary']}", "", "What happened:", data["what"] or "(nothing written)", "",
             "This computer:", data["system"]]
    for lg in data["logs"]:
        parts += ["", f"===== {lg['name']} =====", lg["text"]]
    return "\n".join(parts)


# ---- the relay ----------------------------------------------------------------------

def ready(timeout: float = 15) -> bool:
    """The relay takes Xenia Manager's logs. Asked first, so nobody writes a
    report that can't be sent. Raises when there is no connection."""
    req = urllib.request.Request(relay() + "xenia-manager/ready", headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(4096)).get("ready") is True
    except urllib.error.HTTPError:
        return False
    except (ValueError, AttributeError):
        return False                       # a relay from before Xenia Manager was added
    except OSError as e:
        log.warning("send log: %s", e)
        raise RuntimeError("Can't reach the internet. Check the connection and try again.") from None


def send(data: dict, timeout: float = 60) -> tuple[int, str]:
    """Send message() data; returns the new issue's (number, address)."""
    req = urllib.request.Request(relay(), data=json.dumps(data).encode(), method="POST",
                                 headers={**HEADERS, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ans = json.loads(r.read())
        number, url = int(ans["number"]), str(ans["url"])
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("error")
        except (ValueError, OSError, AttributeError):
            why = None
        log.warning("send log: error %s %s", e.code, why)
        raise RuntimeError(why or f"The log was not taken (error {e.code}).") from None
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("The log service gave an answer that couldn't be read.") from None
    except OSError as e:
        log.warning("send log: %s", e)
        raise RuntimeError("The log could not be sent. Check the internet connection.") from None
    log.info("log sent as issue #%s", number)
    return number, url
