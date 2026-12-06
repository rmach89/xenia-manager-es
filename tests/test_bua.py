"""Batocera Unofficial Add-ons (BUA): the installer and BUA's wrapper report
versions the way BUA's Updater expects. Run:  python3 tests/test_bua.py"""
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# Like BUA's helper (bua_updater_overlay.py): one __BUA_REGISTER__ JSON line
# per call, to $BUA_REGISTRATION_FILE or stdout. Only the arguments we use.
HELPER = r'''
bua_register() {
    python3 - "$@" <<'PY'
import json, os, sys
a = sys.argv[1:] + [""] * 20
reg = {"app_version": a[0], "update_identity": a[8] or a[0],
       "upstream": {"type": a[1], "owner": a[2], "repo": a[3]}, "update_method": a[4]}
if a[5]:
    reg["version_probe"] = {"type": a[5], "path": a[6], "key": a[7]}
line = "__BUA_REGISTER__=" + json.dumps(reg)
t = os.environ.get("BUA_REGISTRATION_FILE")
open(t, "a").write(line + "\n") if t else print(line)
PY
}
export -f bua_register
'''
FAKE_CURL = 'curl() { printf "%s\\n" "\\"\\"\\"doc\\"\\"\\"" "__version__ = \\"9.8.7\\""; }\n'
VERSION = re.search(r'__version__ = "(.+)"', (ROOT / "app/xenia_manager/__init__.py").read_text()).group(1)


def registration(script: Path, extra: str = "") -> list[dict]:
    """Run a script the way BUA's Updater asks for the latest version."""
    text = HELPER + "export BUA_REGISTRATION_ONLY=1\n" + FAKE_CURL + extra + script.read_text()
    r = subprocess.run(["bash"], input=text, capture_output=True, text=True, timeout=60)
    check(r.returncode == 0, r.stdout + r.stderr)
    return [json.loads(ln.split("=", 1)[1]) for ln in r.stdout.splitlines() if ln.startswith("__BUA_REGISTER__=")]


for script in (ROOT / "install.sh", ROOT / "extras/bua/xeniamanager/xeniamanager.sh"):
    regs = registration(script)
    check(len(regs) == 1, (script, regs))
    reg = regs[0]
    check(reg["app_version"] == "9.8.7", reg)                          # the latest, from main
    check(reg["upstream"] == {"type": "github_branch", "owner": "rmach89", "repo": "xenia-manager-es"})
    check(reg["update_method"] == "reinstall")
    check(reg["update_identity"] == "xenia-manager-es:main")           # never changes: versions decide
    check(reg["version_probe"] == {"type": "json", "path": "/userdata/system/xenia-manager/bua-version.json",
                                   "key": "version"})
    # nothing else ran: no install output
    r = subprocess.run(["bash"], input=HELPER + "export BUA_REGISTRATION_ONLY=1\n" + FAKE_CURL + script.read_text(),
                       capture_output=True, text=True, timeout=60)
    check("Installing" not in r.stdout and "Downloading" not in r.stdout, r.stdout)

# GitHub can't be reached: a clear failure, nothing registered
r = subprocess.run(["bash"], input=HELPER + "export BUA_REGISTRATION_ONLY=1\ncurl() { return 22; }\n"
                   + (ROOT / "install.sh").read_text(), capture_output=True, text=True, timeout=60)
check(r.returncode != 0 and "__BUA_REGISTER__" not in r.stdout and "latest Xenia Manager version" in r.stderr)

# after an install: the installed version, with the same probe, to BUA's file
with tempfile.TemporaryDirectory() as tmp:
    regfile = Path(tmp) / "reg.txt"
    src = (ROOT / "install.sh").read_text()
    funcs = src[src.index("BUA_VERSION_FILE="):src.index('if [ "${BUA_REGISTRATION_ONLY')]
    script = (HELPER + f"export BUA_REGISTRATION_FILE={regfile}\n" + 'REPO="rmach89/xenia-manager-es"\nREF=main\n'
              + 'APP_DIR=/userdata/system/xenia-manager\n' + funcs + f'xm_bua_register "{VERSION}"\n')
    subprocess.run(["bash"], input=script, check=True, text=True, timeout=60)
    reg = json.loads(regfile.read_text().split("=", 1)[1])
    check(reg["app_version"] == VERSION and reg["update_identity"] == "xenia-manager-es:main")
    # without BUA (plain curl | bash, or Xenia Manager's own updater): nothing happens
    r = subprocess.run(["bash"], input='REPO="r/x"\nREF=main\nAPP_DIR=/x\n' + funcs + 'xm_bua_register 1.0; echo rc=$?\n',
                       capture_output=True, text=True, timeout=60)
    check(r.stdout.strip() == "rc=0", r.stdout + r.stderr)

# every install writes the version file BUA reads (also when Xenia Manager updates itself)
src = (ROOT / "install.sh").read_text()
check('bua-version.json"' in src and '"version": "%s"' in src)
check(src.index('>"${APP_DIR}.new/bua-version.json"') > src.index('VERSION="$(PYTHONPATH'))
check(src.index('xm_bua_register "${VERSION}"') > src.index('mv "${APP_DIR}.new" "${APP_DIR}"'))

# BUA's wrapper: the uninstaller runs ours without asking; the logo is where BUA looks
un = (ROOT / "extras/bua/xeniamanager/xeniamanager_uninstall.sh").read_text()
check("\"$local_uninstaller\" --yes" in un and "bash -s -- --yes" in un)
check((ROOT / "extras/bua/xeniamanager/extra/xeniamanager-logo.png").is_file())
# BUA's own check that an installer reports its version
check(re.search(r"^[^#\n]*\bbua_register\b", (ROOT / "extras/bua/xeniamanager/xeniamanager.sh").read_text(), re.M))
print(f"all {ok} BUA checks passed")
