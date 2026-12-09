"""HippOS's Content Downloader: Xenia Manager as a "script" package.
The store runs install.sh at a release tag (as the hippos user, stdin closed,
XM_REF=<tag>), counts it installed while installed_path exists, and runs the
uninstall command, which must remove installed_path.
Run:  python3 tests/test_hippos_store.py"""
import importlib.util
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


spec = importlib.util.spec_from_file_location("entry", ROOT / "tools/hippos_catalog_entry.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
e = gen.entry()
version = re.search(r'__version__ = "(.+)"', (ROOT / "app/xenia_manager/__init__.py").read_text()).group(1)
install = (ROOT / "install.sh").read_text()

# ---- the catalog entry ---------------------------------------------------------------
check(e["type"] == "script" and e["arch"] == "amd64" and e["category"] == "apps")
for key in ("id", "name", "description", "script", "uninstall", "installed_path", "icon_url"):
    check(key in e, key)
check(e["id"].startswith("app-") and re.fullmatch(r"[a-z0-9-]+", e["id"]))
s = e["script"]
check(s["url"] == f"https://raw.githubusercontent.com/rmach89/xenia-manager-es/v{version}/install.sh")
import hashlib  # noqa: E402
check(s["sha256"] == hashlib.sha256(install.encode()).hexdigest())
check(s["env"] == {"XM_REF": f"v{version}", "XM_INSTALLED_BY": "hippos-store"})
check(s["latest"] == {"repo": "rmach89/xenia-manager-es", "path": "install.sh", "tag_env": "XM_REF"})
# what the store checks: the installer writes installed_path, the uninstaller is installed
check(e["installed_path"] == "/userdata/system/xenia-manager/VERSION")
check('>"${APP_DIR}.new/VERSION"' in install and 'mv "${APP_DIR}.new" "${APP_DIR}"' in install)
check(e["uninstall"] == ["bash", "/userdata/system/xenia-manager/uninstall.sh", "--yes"])
check("uninstall.sh" in (ROOT / "MANIFEST.txt").read_text().split())
for url_key in ("icon_url", "preview_url"):
    rel = e[url_key].split(f"/v{version}/", 1)[1]
    check((ROOT / rel).is_file(), rel)
# the saved copy matches the generator (rerun tools/hippos_catalog_entry.py after a change)
saved = ROOT / "extras/hippos/content-catalog-entry.json"
check(json.loads(saved.read_text()) == e, "run python3 tools/hippos_catalog_entry.py")

# ---- a release tag installs that release; updates then follow main -------------------
case = install[install.index('case "${REF}" in'):install.index("esac", install.index('case "${REF}" in')) + 4]
for ref, track in (("v1.16.3", "main"), ("main", "main"), ("some-branch", "some-branch")):
    out = subprocess.run(["bash", "-c", f'REF="{ref}"\n{case}\necho "$TRACK_REF"'],
                         capture_output=True, text=True, check=True).stdout.strip()
    check(out == track, (ref, out))
check('echo "${VERSION} (${TRACK_REF})"' in install)           # VERSION: what updates follow
check("XM_REF" in install and 'REF="${XM_REF:-main}"' in install)

# ---- the store's uninstall: stdin closed, as the hippos user; must remove installed_path
un = (ROOT / "uninstall.sh").read_text()
check('[ "${YES}" -ne 1 ] && [ -t 0 ]' in un)                  # never waits for an answer


def run_uninstall(root: Path) -> subprocess.CompletedProcess:
    text = un.replace("/userdata", str(root)).replace('USERDATA="/userdata"', f'USERDATA="{root}"')
    path = root / "uninstall.sh"
    path.write_text(text)
    return subprocess.run(["bash", str(path), "--yes"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=60)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    app = root / "system/xenia-manager"
    app.mkdir(parents=True)
    (app / "VERSION").write_text(f"{version} (main)\n")
    data = root / "system/configs/xenia-manager"
    data.mkdir(parents=True)
    (data / "installed-by").write_text("hippos-store\n")
    (data / "profile.json").write_text("{}")
    r = run_uninstall(root)
    check(r.returncode == 0, r.stdout + r.stderr)
    check(not (app / "VERSION").exists() and not app.exists())          # the store sees it gone
    check(not (data / "installed-by").exists() and (data / "profile.json").exists())  # profiles kept
# a file it can't remove: the uninstaller says so and fails (the store reports it)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    app = root / "system/xenia-manager"
    app.mkdir(parents=True)
    text = un.replace("/userdata", str(root))
    text = text.replace('rm -rf "${APP_DIR}" 2>/dev/null', 'true  # (simulated: not removable)')
    text = text.replace("sudo -n rm -rf", "true")
    (root / "uninstall.sh").write_text(text)
    r = subprocess.run(["bash", str(root / "uninstall.sh"), "--yes"], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60)
    check(r.returncode != 0 and "not fully removed" in r.stdout, r.stdout)

# ---- root needs: HippOS's list rebuild uses sudo -n when not root ----------------------
esm = (ROOT / "app/xenia_manager/esmenu.py").read_text()
check('cmd = ["sudo", "-n"] + cmd' in esm and "os.geteuid() != 0" in esm)

# ---- the release HippOS installs: published for every version ------------------------
wf = (ROOT / ".github/workflows/release.yml").read_text()
check("app/xenia_manager/__init__.py" in wf and "--latest" in wf and 'tag="v$version"' in wf)
netplay_wf = (ROOT / ".github/workflows/build-netplay-linux.yml").read_text()
check("--latest=false" in netplay_wf)                           # Netplay builds never become latest
print(f"all {ok} HippOS Content Downloader checks passed")
