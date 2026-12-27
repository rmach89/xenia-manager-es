"""Update Xenia Manager from its GitHub repository.

Checks the version on the branch or tag this copy was installed from, then
re-runs that branch's install.sh, which keeps profiles and settings.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import urllib.request
from typing import Optional

from . import __version__
from . import platform as P

REPO = "rmach89/xenia-manager-es"
RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"


BUA_UPDATE_MESSAGE = ("Xenia Manager was installed from Batocera Unofficial Add-ons: "
                      "update it from BUA's Updater.")


def installed_by() -> str:
    """Who installed (and so updates and uninstalls) this copy: "bua", "hippos-store",
    or "" for a plain install (the curl command), which updates itself."""
    for name in ("installed-by", "installed-by-bua"):
        try:
            text = (P.DATA_DIR / name).read_text().strip()
        except OSError:
            continue
        return text or ("bua" if name == "installed-by-bua" else "")
    return ""


def managed_by_bua() -> bool:
    """BUA's Updater updates it: Xenia Manager doesn't update itself then."""
    return installed_by() == "bua"


def installed_ref() -> str:
    """Branch or tag recorded by install.sh in VERSION, e.g. '1.0.0 (main)'."""
    try:
        m = re.search(r"\(([^)]+)\)", (P.APP_DIR / "VERSION").read_text())
        if m:
            return m.group(1).strip()
    except OSError:
        pass
    return "main"


def head_commit(ref: str, timeout: float = 15) -> Optional[str]:
    """The commit a branch points to right now, from GitHub's API.

    raw.githubusercontent.com caches a branch for about five minutes, so
    right after a release it can still serve the old files; files fetched by
    commit are never stale. None if the API can't be reached (rate limit,
    offline): then the branch name is used as before.
    """
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        return ref
    url = f"https://api.github.com/repos/{REPO}/commits/{ref}"
    req = urllib.request.Request(url, headers={"User-Agent": "xenia-manager-es",
                                               "Accept": "application/vnd.github.sha"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            sha = resp.read().decode("ascii", "replace").strip()
    except Exception:
        return None
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None


def _fetch(path: str, ref: str, timeout: float = 20) -> bytes:
    ref = head_commit(ref) or ref
    url = RAW.format(repo=REPO, ref=ref, path=path)
    req = urllib.request.Request(url, headers={"User-Agent": "xenia-manager-es", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def remote_version(ref: Optional[str] = None) -> str:
    text = _fetch("app/xenia_manager/__init__.py", ref or installed_ref()).decode("utf-8", "replace")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m:
        raise RuntimeError("Couldn't read the version from the repository.")
    return m.group(1)


def check(ref: Optional[str] = None) -> tuple[str, str, bool]:
    """Returns (installed, available, newer_available)."""
    remote = remote_version(ref)
    return __version__, remote, _tuple(remote) > _tuple(__version__)


def update(ref: Optional[str] = None) -> str:
    """Download and run install.sh from the repository. Returns its output."""
    if managed_by_bua():
        raise RuntimeError(BUA_UPDATE_MESSAGE)
    ref = ref or installed_ref()
    sha = head_commit(ref)
    script = _fetch("install.sh", sha or ref, timeout=60)
    fd, path = tempfile.mkstemp(prefix="xm-install-", suffix=".sh")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(script)
        # XM_SELF_UPDATE: keep who installed / uninstalls it (BUA, the Content Downloader) as it is
        env = dict(os.environ, XM_REF=ref, NO_COLOR="1", XM_SELF_UPDATE="1")
        if sha:
            env["XM_ARCHIVE_REF"] = sha          # download exactly that commit
        r = subprocess.run(["bash", path], capture_output=True, text=True, env=env, timeout=600)
    finally:
        os.unlink(path)
    out = re.sub(r"\x1b\[[0-9;]*m", "", (r.stdout or "") + (r.stderr or ""))
    try:
        P.LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with open(P.INSTALL_LOG, "a", encoding="utf-8") as fh:
            fh.write(f"--- update from {ref} ---\n{out}\n")
    except OSError:
        pass
    if r.returncode != 0:
        raise RuntimeError(out.strip().splitlines()[-1] if out.strip() else "The installer failed.")
    return out
