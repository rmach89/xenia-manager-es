"""Xenia Netplay in EmulationStation's emulator menu. Run:  python3 tests/test_esmenu.py"""
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402,F401

from xenia_manager import esmenu, netplay, profiles  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


installed = {"v": False}
netplay.installed = lambda: installed["v"]

# ---- Batocera ------------------------------------------------------------------------
os.environ["XM_PLATFORM"] = "batocera"
P.detect_os.cache_clear()
system_list = esmenu.ES_USER_DIR / "es_systems.cfg"           # stands in for the system's list
system_list.parent.mkdir(parents=True, exist_ok=True)
system_list.write_text("""<?xml version="1.0"?>
<systemList>
  <system><name>xbox</name><emulators><emulator name="xemu"><cores><core>xemu</core></cores></emulator></emulators></system>
  <system>
    <fullname>Xbox 360</fullname><name>xbox360</name><path>/userdata/roms/xbox360</path>
    <emulators>
      <emulator name="xenia"><cores><core default="true">xenia</core></cores></emulator>
      <emulator name="xenia-canary"><cores><core>xenia-canary</core></cores></emulator>
      <emulator name="xenia-edge"><cores><core>xenia-edge</core></cores></emulator>
    </emulators>
  </system>
</systemList>
""")
check(esmenu.update() == "" and not esmenu.BATOCERA_FILE.exists())      # not installed: nothing
installed["v"] = True
check(esmenu.update() == "added")
root = ET.parse(esmenu.BATOCERA_FILE).getroot()
systems = root.findall("system")
check(len(systems) == 1 and systems[0].findtext("name") == "xbox360")
# only <name> and <emulators>: EmulationStation would drop any other tag that's empty
check([c.tag for c in systems[0]] == ["name", "emulators"])
emus = [(e.get("name"), [(c.text, c.get("default")) for c in e.iter("core")]) for e in systems[0].iter("emulator")]
check(emus == [("xenia", [("xenia", "true")]), ("xenia-canary", [("xenia-canary", None)]),
               ("xenia-edge", [("xenia-edge", None)]), ("xenia-netplay", [("xenia-netplay", None)])], emus)
check(esmenu.BATOCERA_FILE.name.startswith("es_systems_") and esmenu.BATOCERA_FILE.suffix == ".cfg")
check(esmenu.listed())
check(esmenu.update() == "")                                            # nothing twice
# the core matches what Xenia Manager writes when it picks Netplay for a game
conf = P.HOME / "batocera.conf"
conf.write_text("system.language=en_US\n")
profiles.set_game_emulator("Halo 3.iso", "xenia-netplay")
check('xbox360["Halo 3.iso"].core=xenia-netplay' in conf.read_text())
# set from EmulationStation's menu (one game and the whole system), then Netplay removed
conf.write_text("system.language=en_US\n"
                'xbox360["Halo 3.iso"].emulator=xenia-netplay\nxbox360["Halo 3.iso"].core=xenia-netplay\n'
                'xbox360["Halo 3.iso"].xenia_edge_vsync=1\n'
                'xbox360["Fable II.iso"].emulator=xenia-edge\nxbox360["Fable II.iso"].core=xenia-edge\n'
                "xbox360.emulator=xenia-netplay\nxbox360.core=xenia-netplay\n")
check(esmenu.forget_netplay_choices() == 4)
text = conf.read_text()
check("xenia-netplay" not in text and 'xbox360["Fable II.iso"].emulator=xenia-edge' in text
      and 'xbox360["Halo 3.iso"].xenia_edge_vsync=1' in text and "system.language=en_US" in text, text)
installed["v"] = False
check(esmenu.update() == "removed" and not esmenu.BATOCERA_FILE.exists() and not esmenu.listed())
# no Xbox 360 system found: nothing written
installed["v"] = True
system_list.write_text("<systemList/>")
check(esmenu.update() == "" and not esmenu.BATOCERA_FILE.exists())

# ---- HippOS -------------------------------------------------------------------------
os.environ["XM_PLATFORM"] = "hippos"
P.detect_os.cache_clear()
gen = P.USERDATA / "var-lib-hippos" / "es_systems.cfg"
esmenu.HIPPOS_GENERATED = gen
fake_sync = P.USERDATA / "hippos-emulator-integration"
# stands in for HippOS's generator: lists the emulator files of /userdata/emulators
fake_sync.write_text(f"""#!/bin/sh
[ "$1" = --force ] || exit 2
mkdir -p "{gen.parent}"
echo '<systemList><system><name>xbox360</name><emulators>' > "{gen}"
for f in "{P.USERDATA}"/emulators/*/hippos/*.emulator.yml; do
  [ -f "$f" ] && echo "<emulator name=\\"$(basename "$f" .emulator.yml)\\"/>" >> "{gen}"
done
echo '</emulators></system></systemList>' >> "{gen}"
""")
fake_sync.chmod(0o755)
esmenu.HIPPOS_SYNC = fake_sync
check(esmenu.update() == "added", esmenu.HIPPOS_GENERATED)
yml = esmenu.hippos_yml_path()
check(yml == P.USERDATA / "emulators" / "xenia-netplay" / "hippos" / "xenia-netplay.emulator.yml")
check("as_core: xenia_netplay" in yml.read_text() and "- name: xbox360" in yml.read_text())
check(profiles._CORES["hippos"]["xenia-netplay"] == "xenia_netplay")
check(esmenu.listed() and esmenu.update() == "")
# the app isn't root: HippOS can't regenerate yet, the service will at its next start
installed["v"] = False
yml.unlink()
esmenu.HIPPOS_SYNC = P.USERDATA / "missing"
check(esmenu.update() == "pending" and esmenu.listed())
esmenu.HIPPOS_SYNC = fake_sync
check(esmenu.update() == "removed" and not esmenu.listed())
print(f"all {ok} EmulationStation menu checks passed")
