"""Sign a gamer profile in to player 1 automatically, in every Xenia build.

Xenia signs in the profile named by [Profiles] logged_profile_slot_0_xuid
when it starts (slot 0 is player 1). Xenia Manager writes the chosen
profile there in every config it knows: Canary, Edge and Netplay as the
front end starts them, and each build's own config for when it's started on
its own (an AppImage, the file manager).

The choice is kept in /userdata/system/configs/xenia-manager/autologin.json:
  {"xuid": "E030..."}   sign this profile in
  {"xuid": ""}          don't sign anyone in automatically
  (no file)             sign in the only profile, when there's exactly one

Signing in to another profile inside Xenia changes that build's setting;
Xenia Manager only fills the setting where it's empty, so that choice is
kept, until a profile is chosen again here.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from . import platform as P
from . import tomlio

log = logging.getLogger("xenia_manager.autologin")

KEY = "Profiles.logged_profile_slot_0_xuid"


def _file() -> Path:
    return P.DATA_DIR / "autologin.json"


def chosen() -> Optional[str]:
    """The XUID chosen here, "" for nobody, None when never chosen."""
    try:
        return str(json.loads(_file().read_text()).get("xuid", "")).upper()
    except (OSError, ValueError, AttributeError):
        return None


def target() -> str:
    """The profile to sign in: the chosen one, else the only one there is."""
    c = chosen()
    if c is not None:
        return c
    from . import gamer
    profs = gamer.profiles()
    return profs[0].xuid if len(profs) == 1 else ""


def configs() -> list[Path]:
    """Every Xenia config file there is, for every build and way of starting it."""
    out: list[Path] = []
    found = [v.toml for v in P.variants()]
    if P.detect_os() == "hippos":
        # Edge can have several configs (HippOS's launcher, standalone): all of them
        name = "xenia-edge.config.toml"
        found += P._walk_find(P.HIPPOS_EMULATORS / "xenia-edge", {name}, 4) \
            + P._walk_find(P.HOME / "configs", {name}, 2)
    for t in found:
        if t.is_file() and t not in out:
            out.append(t)
    try:
        from . import sharedcontent
        for _build, cfg in sharedcontent.standalone_configs():
            if cfg.is_file() and cfg not in out:
                out.append(cfg)
    except Exception as e:
        log.debug("standalone configs: %s", e)
    return out


def _write(cfg: Path, xuid: str, only_if_empty: bool) -> bool:
    try:
        data = tomlio.load(cfg)
    except Exception:
        return False
    current = str(tomlio.get_path(data, KEY, "") or "").upper()
    if current == xuid or (only_if_empty and current):
        return False
    tomlio.set_path(data, KEY, xuid)
    tomlio.save(cfg, data)
    return True


def choose(xuid: str) -> list[Path]:
    """Sign this profile in automatically everywhere ("" turns it off).
    Returns the configs changed."""
    xuid = xuid.upper()
    P.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps({"xuid": xuid}))
    changed = [c for c in configs() if _write(c, xuid, only_if_empty=False)]
    log.info("automatic sign-in: %s (%d config(s) changed)", xuid or "nobody", len(changed))
    return changed


def apply() -> list[Path]:
    """Fill the setting where it's empty (new configs, launchers that reset it)."""
    xuid = target()
    if not xuid:
        return []
    changed = [c for c in configs() if _write(c, xuid, only_if_empty=True)]
    if changed:
        log.info("automatic sign-in %s set in %s", xuid, ", ".join(map(str, changed)))
    return changed


def apply_quietly() -> None:
    try:
        apply()
    except Exception as e:  # never block start-up or a launch
        log.warning("automatic sign-in: %s", e)
