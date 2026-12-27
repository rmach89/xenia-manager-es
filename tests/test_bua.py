"""Batocera Unofficial Add-ons (BUA): the installer and BUA's wrapper report
versions the way BUA's Updater expects. Run:  python3 tests/test_bua.py"""
import json
import os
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


# install.sh (the curl install) still reports main's version if BUA ever runs it
regs = registration(ROOT / "install.sh")
check(len(regs) == 1 and regs[0]["upstream"]["type"] == "github_branch" and regs[0]["app_version"] == "9.8.7")

# BUA's own installer: the latest GitHub release, installed with BUA's Updater
BUA_SH = ROOT / "extras/bua/xeniamanager/xeniamanager.sh"
BUA_UN = ROOT / "extras/bua/xeniamanager/xeniamanager_uninstall.sh"
FAKE_API = 'curl() { printf \'{"tag_name": "v9.8.7", "name": "Xenia Manager 9.8.7"}\'; }\n'
r = subprocess.run(["bash"], input=HELPER + "export BUA_REGISTRATION_ONLY=1\n" + FAKE_API + BUA_SH.read_text(),
                   capture_output=True, text=True, timeout=60)
check(r.returncode == 0, r.stdout + r.stderr)
regs = [json.loads(ln.split("=", 1)[1]) for ln in r.stdout.splitlines() if ln.startswith("__BUA_REGISTER__=")]
check(len(regs) == 1, regs)
check(regs[0]["app_version"] == "v9.8.7" and regs[0]["update_identity"] == "v9.8.7")
check(regs[0]["upstream"] == {"type": "github_release", "owner": "rmach89", "repo": "xenia-manager-es"})
check(regs[0]["update_method"] == "reinstall")
check(regs[0]["version_probe"] == {"type": "json", "path": "/userdata/system/xenia-manager/bua-version.json",
                                   "key": "version"})
check("Installing" not in r.stdout and "Downloading" not in r.stdout)
# a tag that isn't a version is refused
r = subprocess.run(["bash"], input=HELPER + "export BUA_REGISTRATION_ONLY=1\ncurl() { echo \'{\"tag_name\": \"netplay-linux-x\"}\'; }\n"
                   + "dialog() { :; }\n" + BUA_SH.read_text(), capture_output=True, text=True, timeout=60)
check(r.returncode != 0 and "__BUA_REGISTER__" not in r.stdout)
# BUA's rule: no script from outside BUA's repo is downloaded and run; only the release archive
for f in (BUA_SH, BUA_UN):
    t = f.read_text()
    check("install.sh" not in t and "raw.githubusercontent" not in t and "| bash" not in t, f)
check("/archive/refs/tags/${release_tag}.tar.gz" in BUA_SH.read_text())
check("bua_uninstall_helpers.sh" in BUA_UN.read_text() and "bua_ask" in BUA_UN.read_text())
check('echo bua > "$DATA_DIR/installed-by"' in BUA_SH.read_text())
bua = BUA_SH.read_text()
check(bua.index('echo bua > "$DATA_DIR/installed-by"') < bua.index('bash "$SERVICE" start'))   # before links are made

# GitHub can't be reached: a clear failure, nothing registered
r = subprocess.run(["bash"], input=HELPER + "export BUA_REGISTRATION_ONLY=1\ncurl() { return 22; }\n"
                   + (ROOT / "install.sh").read_text(), capture_output=True, text=True, timeout=60)
check(r.returncode != 0 and "__BUA_REGISTER__" not in r.stdout and "latest Xenia Manager version" in r.stderr)

# after an install: the installed version, with the same probe, to BUA's file
with tempfile.TemporaryDirectory() as tmp:
    regfile = Path(tmp) / "reg.txt"
    src = (ROOT / "install.sh").read_text()
    funcs = src[src.index("BUA_VERSION_FILE="):src.index('if [ "${BUA_REGISTRATION_ONLY')]
    script = (HELPER + f"export BUA_REGISTRATION_FILE={regfile}\n" + 'REPO="rmach89/xenia-manager-es"\nREF=main\nTRACK_REF=main\n'
              + 'APP_DIR=/userdata/system/xenia-manager\n' + funcs + f'xm_bua_register "{VERSION}"\n')
    subprocess.run(["bash"], input=script, check=True, text=True, timeout=60)
    reg = json.loads(regfile.read_text().split("=", 1)[1])
    check(reg["app_version"] == VERSION and reg["update_identity"] == "xenia-manager-es:main")
    # without BUA (plain curl | bash, or Xenia Manager's own updater): nothing happens
    r = subprocess.run(["bash"], input='REPO="r/x"\nREF=main\nTRACK_REF=main\nAPP_DIR=/x\n' + funcs + 'xm_bua_register 1.0; echo rc=$?\n',
                       capture_output=True, text=True, timeout=60)
    check(r.stdout.strip() == "rc=0", r.stdout + r.stderr)

# every install writes the version file BUA reads (also when Xenia Manager updates itself)
src = (ROOT / "install.sh").read_text()
check('bua-version.json"' in src and '"version": "%s"' in src)
check(src.index('>"${APP_DIR}.new/bua-version.json"') > src.index('VERSION="$(PYTHONPATH'))
check(src.index('xm_bua_register "${VERSION}"') > src.index('mv "${APP_DIR}.new" "${APP_DIR}"'))

# the logo is where BUA looks
check((ROOT / "extras/bua/xeniamanager/extra/xeniamanager-logo.png").is_file())
# BUA's own check that an installer reports its version
check(re.search(r"^[^#\n]*\bbua_register\b", (ROOT / "extras/bua/xeniamanager/xeniamanager.sh").read_text(), re.M))

# ---- the service's menu entries ---------------------------------------------------------
def service_run(root: Path, action: str, os_name: str = "batocera") -> None:
    """Run the service's link / unlink with /userdata pointed at `root`."""
    text = (ROOT / "integration/service.sh").read_text().replace("/userdata", str(root))
    text = text.replace('user_site() {', 'user_site() { return 0; }\n_unused() {', 1)
    funcs = text[:text.index('case "$1" in')]
    subprocess.run(["bash", "-c", funcs + f"\nOS={os_name}\ndo_{action}\n"], check=True, text=True,
                   capture_output=True, timeout=60)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    app = root / "system/xenia-manager"
    (app / "xenia_manager").mkdir(parents=True)
    desk = app / "integration/desktop"
    desk.mkdir(parents=True)
    for n in ("xenia-manager", "xenia-manager-uninstall", "xenia-manager-bigscreen"):
        (desk / f"{n}.desktop").write_text("[Desktop Entry]\n")
    apps = root / "system/.local/share/applications"
    data = root / "system/configs/xenia-manager"
    data.mkdir(parents=True)
    marker = data / "installed-by"
    # no separate uninstaller entry for any install (uninstall is in the app, or BUA /
    # the Content Downloader); the app's own entry is always there
    for who in (None, "bua", "hippos-store"):
        if who:
            marker.write_text(who + "\n")
        service_run(root, "link")
        check((apps / "xenia-manager.desktop").is_symlink() and not (apps / "xenia-manager-uninstall.desktop").exists(), who)
        marker.unlink(missing_ok=True)
    # an uninstaller entry an earlier version linked is removed (even though its file is gone)
    (desk / "xenia-manager-uninstall.desktop").unlink()
    (apps / "xenia-manager-uninstall.desktop").symlink_to(desk / "xenia-manager-uninstall.desktop")
    service_run(root, "link")
    check(not os.path.lexists(apps / "xenia-manager-uninstall.desktop"))
    # someone else's file of that name is left alone
    (apps / "xenia-manager-uninstall.desktop").write_text("theirs")
    service_run(root, "link")
    check((apps / "xenia-manager-uninstall.desktop").read_text() == "theirs")
    (apps / "xenia-manager-uninstall.desktop").unlink()
    check(not (ROOT / "integration/desktop/xenia-manager-uninstall.desktop").exists())
    check(not (ROOT / "integration/desktop/xenia-manager-uninstall-hippos.desktop").exists())
    # unlinking (uninstall) still clears everything
    service_run(root, "link")
    service_run(root, "unlink")
    check(not (apps / "xenia-manager.desktop").exists())
    # HippOS: its desktops (KDE Plasma, LXQt...) run with HOME=/userdata, so the
    # start menu entry goes in /userdata/.local/share/applications too
    hip = root / ".local/share/applications"
    hip.mkdir(parents=True)
    (hip / "xenia-manager-uninstall.desktop").symlink_to(desk / "xenia-manager-uninstall-hippos.desktop")
    service_run(root, "link", "hippos")
    check((hip / "xenia-manager.desktop").is_symlink() and not os.path.lexists(hip / "xenia-manager-uninstall.desktop"))
    check(os.readlink(hip / "xenia-manager.desktop").endswith("integration/desktop/xenia-manager-hippos.desktop"))
    # HippOS: in Accessories (Utility), not Games; F1 on Batocera still needs batocera.linux
    cats = (ROOT / "integration/desktop/xenia-manager-hippos.desktop").read_text().split("Categories=")[1].split("\n")[0]
    check(cats.split(";")[:-1] == ["Utility"])
    check("batocera.linux" in (ROOT / "integration/desktop/xenia-manager.desktop").read_text())
    service_run(root, "unlink", "hippos")
    check(not (hip / "xenia-manager.desktop").exists())
    # Xenia Netplay in F1 / the start menu: only while its Linux build is installed
    (desk / "xenia-netplay.desktop").write_text("[Desktop Entry]\n")
    marker.unlink(missing_ok=True)
    np_marker = root / "system/xenia-netplay/.xm-installed"
    np_marker.parent.mkdir(parents=True)
    service_run(root, "link")
    check(not (apps / "xenia-netplay.desktop").exists())
    np_marker.write_text('{"version": "t", "platform": "linux"}')
    service_run(root, "link")
    check((apps / "xenia-netplay.desktop").is_symlink())
    np_marker.unlink()
    service_run(root, "link")
    check(not (apps / "xenia-netplay.desktop").exists())
    hnp = root / "emulators/xenia-netplay/.xm-installed"
    hnp.parent.mkdir(parents=True)
    hnp.write_text('{"version": "t", "platform": "linux"}')
    service_run(root, "link", "hippos")
    check((apps / "xenia-netplay.desktop").is_symlink() and (hip / "xenia-netplay.desktop").is_symlink())
    service_run(root, "unlink", "hippos")
    check(not (apps / "xenia-netplay.desktop").exists() and not (hip / "xenia-netplay.desktop").exists())
check("export PYTHONDONTWRITEBYTECODE=1" in (ROOT / "integration/service.sh").read_text())  # no root-owned caches

# who sets the marker: BUA sets "bua", HippOS's Content Downloader "hippos-store",
# Xenia Manager's own update keeps it, a plain install clears it
src = (ROOT / "install.sh").read_text()
block = src[src.index('mkdir -p "${DATA_DIR}"\nif [ -f "${DATA_DIR}/installed-by-bua" ]'):]
block = block[:block.index("\nfi\n", block.index("elif [ \"${XM_SELF_UPDATE")) + 4]
check(src.index(block) < src.index('bash "${SERVICE}" start'))           # before the service links things


def marker_after(env: str, start: str = None, old: bool = False, helper: bool = False) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        m = Path(tmp) / "installed-by"
        if start is not None:
            m.write_text(start + "\n")
        if old:
            (Path(tmp) / "installed-by-bua").touch()
        text = (HELPER if helper else "") + f"DATA_DIR={tmp}\nINSTALLED_BY={m}\n{env}\n" + block
        subprocess.run(["bash"], input=text, check=True, text=True, timeout=60)
        check(not (Path(tmp) / "installed-by-bua").exists())
        return m.read_text().strip() if m.exists() else ""


check(marker_after("", helper=True) == "bua")                                    # BUA install
check(marker_after("export XM_INSTALLED_BY=hippos-store") == "hippos-store")    # Content Downloader
check(marker_after("export XM_SELF_UPDATE=1", start="bua") == "bua")            # own update keeps it
check(marker_after("export XM_SELF_UPDATE=1", start="hippos-store") == "hippos-store")
check(marker_after("", start="bua") == "")                                       # plain install (curl | bash)
check(marker_after("export XM_SELF_UPDATE=1", old=True) == "bua")              # 1.16.2's name, renamed
check('XM_SELF_UPDATE="1"' in (ROOT / "app/xenia_manager/updater.py").read_text())
check('rm -f "${DATA_DIR}/installed-by" "${DATA_DIR}/installed-by-bua"' in (ROOT / "uninstall.sh").read_text())
print(f"all {ok} BUA checks passed")
