"""Xenia Netplay in EmulationStation's own emulator menu, with its per-game
Advanced options.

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

Its per-game Advanced options come the same way: an es_features_*.cfg file
on Batocera, the package's hippos/es_features.cfg on HippOS. They copy the
options of the build Netplay's launcher builds on (Xenia Edge's on Batocera,
Xenia Canary's on HippOS: the keys that launcher reads) and add Netplay's own
network mode and UPnP. Xenia Manager reads and writes all of these keys
(essync.py), so a choice made in either place shows in the other.

EmulationStation reads the list when it starts (or on Update gamelists).
"""

from __future__ import annotations

import logging
import os
import re
import shutil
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
BATOCERA_FEATURES = ES_USER_DIR / "es_features_xenia-manager.cfg"
FEATURE_FILES = (ES_USER_DIR / "es_features.cfg", Path("/usr/share/emulationstation/es_features.cfg"))
SYSTEM_FILES = (ES_USER_DIR / "es_systems_custom.cfg", ES_USER_DIR / "es_systems.cfg",
                Path("/usr/share/emulationstation/es_systems.cfg"))
HIPPOS_SYNC = Path("/usr/lib/hippos/hippos-emulator-integration")
HIPPOS_GENERATED = Path("/var/lib/hippos/emulators/es_systems.cfg")
HIPPOS_FEATURE_FILES = (Path("/var/lib/hippos/emulators/es_features.cfg"),
                        Path("/usr/share/hippos/emulators/es_features.cfg"))

# The build each system's Netplay launcher builds on: its options are Netplay's too
BASE_BUILD = {"batocera": ("xenia-edge", "xenia-edge"), "hippos": ("xenia-canary", "xenia_canary")}
# Netplay's own options (Xenia Manager reads and writes these keys too)
NETWORK_MODE_KEY = "xenia_netplay_network_mode"
UPNP_KEY = "xenia_netplay_upnp"
NETWORK_MODES = (("Xbox Live (online)", "2"), ("System link (LAN)", "1"), ("Offline", "0"))

HIPPOS_YML = f"""# Made by Xenia Manager: Xenia Netplay in EmulationStation's emulator menu.
arch: [amd64]
systems:
- name: xbox360
  as_core: {HIPPOS_CORE}
features: []
"""


def _names(attr: str) -> list[str]:
    return [n.strip() for n in (attr or "").split(",") if n.strip()]


def _netplay_feature_nodes(sources, base_emu: str, base_core: str, our_core: str) -> list[ET.Element]:
    """Copies of the base build's <emulator> entries, renamed for Netplay."""
    out: list[ET.Element] = []
    for f in sources:
        if not f.is_file():
            continue
        try:
            root = ET.parse(f).getroot()
        except (ET.ParseError, OSError) as e:
            log.warning("esmenu: %s: %s", f, e)
            continue
        for emu in root.findall("emulator"):
            if base_emu not in _names(emu.get("name", "")):
                continue
            node = ET.fromstring(ET.tostring(emu))
            node.set("name", NAME)
            for cores in node.findall("cores"):
                for core in list(cores.findall("core")):
                    if base_core in _names(core.get("name", "")):
                        core.set("name", our_core)
                    else:
                        cores.remove(core)
            out.append(node)
        if out:
            break
    return out


def _own_features(submenu: Optional[str]) -> list[ET.Element]:
    extra = {"submenu": submenu} if submenu else {}
    mode = ET.Element("feature", {"name": "NETPLAY NETWORK MODE", "value": NETWORK_MODE_KEY,
                                  "description": "Xenia Netplay: Xbox Live for online play (needs an "
                                                 "Xbox Live-enabled gamer profile), System link for LAN.",
                                  **extra})
    for label, v in NETWORK_MODES:
        ET.SubElement(mode, "choice", {"name": label, "value": v})
    upnp = ET.Element("feature", {"name": "AUTOMATIC PORT FORWARDING (UPNP)", "value": UPNP_KEY,
                                  "description": "Xenia Netplay: opens the ports online play needs on "
                                                 "your router, if it allows it.", **extra})
    for label, v in (("Off", "0"), ("On", "1")):
        ET.SubElement(upnp, "choice", {"name": label, "value": v})
    return [mode, upnp]


def features_xml(os_name: str) -> str:
    """es_features file content: Netplay's per-game Advanced options."""
    base_emu, base_core = BASE_BUILD[os_name]
    our_core = BATOCERA_CORE if os_name == "batocera" else HIPPOS_CORE
    sources = FEATURE_FILES if os_name == "batocera" else HIPPOS_FEATURE_FILES
    nodes = _netplay_feature_nodes(sources, base_emu, base_core, our_core)
    if not nodes:
        nodes = [ET.Element("emulator", {"name": NAME})]
    uses_submenus = any(f.get("submenu") for f in nodes[0].iter("feature"))
    at = next((i for i, c in enumerate(nodes[0]) if c.tag == "cores"), len(nodes[0]))
    for n, f in enumerate(_own_features("NETPLAY" if uses_submenus else None)):
        nodes[0].insert(at + n, f)
    root = ET.Element("features")
    for n in nodes:
        root.append(n)
    ET.indent(root, space="  ")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f"<!-- Made by Xenia Manager: Xenia Netplay's options ({base_emu}'s, plus its own). "
            "Removed with Netplay. -->\n" + ET.tostring(root, encoding="unicode") + "\n")


def hippos_features_path() -> Path:
    return P.netplay_paths().root / "hippos" / "es_features.cfg"


def hippos_yml_path() -> Path:
    return P.netplay_paths().root / "hippos" / f"{NAME}.emulator.yml"


def _netplay_installed() -> bool:
    """Netplay is installed and EmulationStation's launcher can start it
    (not on Batocera 42 to 43.1: Xenia Manager starts it there itself)."""
    from . import netplay
    return netplay.installed() and P.netplay_in_launcher()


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
    """Ask HippOS to rebuild its system list (needs root: sudo -n when not)."""
    if not HIPPOS_SYNC.is_file():
        return False
    cmd = [str(HIPPOS_SYNC), "--force"]
    if os.geteuid() != 0 and shutil.which("sudo"):
        cmd = ["sudo", "-n"] + cmd          # the hippos user may (passwordless sudo)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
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
            changed = _write(BATOCERA_FEATURES, features_xml("batocera"))
            return "added" if _write(BATOCERA_FILE, text) or changed else ""
        gone = False
        for f in (BATOCERA_FILE, BATOCERA_FEATURES):
            if f.is_file():
                f.unlink()
                gone = True
        return "removed" if gone else ""
    if os_name == "hippos":
        yml, feats = hippos_yml_path(), hippos_features_path()
        changed = False
        if want:
            changed = _write(yml, HIPPOS_YML)
            changed |= _write(feats, features_xml("hippos"))
        else:
            for f in (yml, feats):
                if f.is_file():
                    f.unlink()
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
