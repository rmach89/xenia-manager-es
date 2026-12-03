"""Xenia Netplay in EmulationStation's own emulator menu.

Neither system's file changes: each has a place in /userdata for this.

  * Batocera: EmulationStation merges es_systems_*.cfg files from
    /userdata/system/configs/emulationstation into its system list; a file
    naming the xbox360 system replaces that system's emulator list. So the file
    holds the system's own Xbox 360 emulators (copied from its es_systems.cfg
    each time the service starts, in case an OS update changed them) plus
    xenia-netplay.
  * HippOS: an emulator package in /userdata/emulators/<name>/ may carry
    hippos/<name>.emulator.yml, which HippOS's emulator integration turns
    into es_systems.cfg entries (the same way it adds its own Xenia Edge).
    HippOS only regenerates when the set of packages changes, so after adding
    or removing the file it's run with --force (needs root: the service does
    it at start; the app tries, else it happens at the next start).

EmulationStation reads the list when it starts (or on Update gamelists).
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from . import platform as P

log = logging.getLogger(__name__)

NAME = "xenia-netplay"
BATOCERA_CORE = "xenia-netplay"
HIPPOS_CORE = "xenia_netplay"

ES_USER_DIR = P.HOME / "configs" / "emulationstation"
BATOCERA_FILE = ES_USER_DIR / "es_systems_xenia-manager.cfg"
SYSTEM_FILES = (ES_USER_DIR / "es_systems_custom.cfg", ES_USER_DIR / "es_systems.cfg",
                Path("/usr/share/emulationstation/es_systems.cfg"))
HIPPOS_SYNC = Path("/usr/lib/hippos/hippos-emulator-integration")
HIPPOS_GENERATED = Path("/var/lib/hippos/emulators/es_systems.cfg")

HIPPOS_YML = f"""# Made by Xenia Manager: Xenia Netplay in EmulationStation's emulator menu.
arch: [amd64]
systems:
- name: xbox360
  as_core: {HIPPOS_CORE}
features: []
"""


def hippos_yml_path() -> Path:
    return P.netplay_paths().root / "hippos" / f"{NAME}.emulator.yml"


def _netplay_installed() -> bool:
    from . import netplay
    return netplay.installed()


# ---- Batocera ------------------------------------------------------------------------
def _system_emulators() -> Optional[ET.Element]:
    """The xbox360 <emulators> element of the system list EmulationStation uses."""
    for f in SYSTEM_FILES:
        if not f.is_file():
            continue
        try:
            root = ET.parse(f).getroot()
        except (ET.ParseError, OSError) as e:
            log.warning("esmenu: %s: %s", f, e)
            continue
        for system in root.iter("system"):
            if (system.findtext("name") or "").strip() == "xbox360":
                emus = system.find("emulators")
                if emus is not None:
                    return emus
        return None
    return None


def batocera_menu_xml() -> Optional[str]:
    emus = _system_emulators()
    if emus is None:
        return None
    for e in list(emus):
        if e.get("name") == NAME:
            emus.remove(e)
    ours = ET.SubElement(emus, "emulator", {"name": NAME})
    cores = ET.SubElement(ours, "cores")
    ET.SubElement(cores, "core").text = BATOCERA_CORE
    system = ET.Element("system")
    ET.SubElement(system, "name").text = "xbox360"
    system.append(emus)
    root = ET.Element("systemList")
    root.append(system)
    ET.indent(root, space="  ")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            "<!-- Made by Xenia Manager: the Xbox 360 emulators plus Xenia Netplay. "
            "Removed with Netplay. -->\n" + ET.tostring(root, encoding="unicode") + "\n")


def _write(path: Path, text: str) -> bool:
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return True


# ---- HippOS -------------------------------------------------------------------------
def _hippos_listed() -> bool:
    try:
        return f'name="{NAME}"' in HIPPOS_GENERATED.read_text(encoding="utf-8")
    except OSError:
        return False


def hippos_regenerate() -> bool:
    """Ask HippOS to rebuild its system list (needs root)."""
    if not HIPPOS_SYNC.is_file():
        return False
    try:
        r = subprocess.run([str(HIPPOS_SYNC), "--force"], capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("esmenu: %s", e)
        return False
    if r.returncode != 0:
        log.info("esmenu: HippOS emulator integration: %s", (r.stderr or r.stdout).strip()[-300:])
        return False
    return True


# ---- both ---------------------------------------------------------------------------
def update() -> str:
    """Make EmulationStation's menu list Netplay exactly when it's installed.
    Returns 'added', 'removed', 'pending' (HippOS, needs the service) or ''."""
    os_name = P.detect_os()
    want = _netplay_installed()
    if os_name == "batocera":
        if want:
            text = batocera_menu_xml()
            if text is None:
                log.warning("esmenu: no Xbox 360 system in EmulationStation's system list")
                return ""
            return "added" if _write(BATOCERA_FILE, text) else ""
        if BATOCERA_FILE.is_file():
            BATOCERA_FILE.unlink()
            return "removed"
        return ""
    if os_name == "hippos":
        yml = hippos_yml_path()
        changed = False
        if want:
            changed = _write(yml, HIPPOS_YML)
        elif yml.is_file():
            yml.unlink()
            changed = True
        if changed or want != _hippos_listed():
            if hippos_regenerate() and want == _hippos_listed():
                return "added" if want else "removed"
            return "pending"
        return ""
    return ""


def listed() -> bool:
    """Is Netplay in EmulationStation's emulator list (from its next start)?"""
    os_name = P.detect_os()
    if os_name == "batocera":
        try:
            return f'name="{NAME}"' in BATOCERA_FILE.read_text(encoding="utf-8")
        except OSError:
            return False
    if os_name == "hippos":
        return _hippos_listed()
    return False


def forget_netplay_choices() -> int:
    """After Netplay is removed: games (or the whole system) set to it in
    EmulationStation's menu go back to the default. Returns lines removed."""
    from . import profiles
    conf = profiles._conf_file()
    if conf is None or not conf.is_file():
        return 0
    lines = conf.read_text(encoding="utf-8", errors="replace").splitlines()
    pat = re.compile(r'^(xbox360(?:\[".*"\])?\.)(emulator|core)=(xenia-netplay|xenia_netplay)\s*$')
    drop = {m.group(1) for ln in lines if (m := pat.match(ln))}
    kept = [ln for ln in lines if not any(ln.startswith((p + "emulator=", p + "core=")) for p in drop)]
    if kept != lines:
        conf.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return len(lines) - len(kept)


def main() -> int:
    """For the service: python3 -m xenia_manager.esmenu"""
    logging.basicConfig(level=logging.INFO)
    r = update()
    if r:
        print(f"EmulationStation menu: Netplay {r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
