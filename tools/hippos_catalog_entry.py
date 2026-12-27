"""Print Xenia Manager's entry for HippOS's Content Downloader catalog
(hippos-linux/hippos-site: public/store/content-catalog.json), for the current
version, and save it to extras/hippos/content-catalog-entry.json.

    python3 tools/hippos_catalog_entry.py

The entry is a "script" package, like the catalog's other add-ons by rmach89:
it pins the release tag (v<version>) and the SHA-256 of that tag's install.sh,
which HippOS reviews; with "latest" the store installs the newest release
instead (GitHub's /releases/latest, made by .github/workflows/release.yml),
passing the tag as XM_REF. XM_INSTALLED_BY=hippos-store tells the installer
the Content Downloader uninstalls it, so Xenia Manager hides its own uninstaller.
Run this after the release workflow has published v<version>: install.sh at
that tag must be the one in this checkout.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "rmach89/xenia-manager-es"


def entry() -> dict:
    version = re.search(r'__version__ = "(.+)"', (ROOT / "app/xenia_manager/__init__.py").read_text()).group(1)
    tag = f"v{version}"
    raw = f"https://raw.githubusercontent.com/{REPO}/{tag}"
    sha = hashlib.sha256((ROOT / "install.sh").read_bytes()).hexdigest()
    return {
        "id": "app-xenia-manager",
        "name": "Xenia Manager",
        "description": "Manage Xbox 360 DLC, title updates, patches, per-game settings, saves, gamer "
                       "profiles and Xenia Netplay with a controller. Settings are shared with "
                       "EmulationStation. By rmach89.",
        "category": "apps",
        "type": "script",
        "arch": "amd64",
        "version": "latest",
        "download_size": 0,
        "script": {
            "url": f"{raw}/install.sh",
            "sha256": sha,
            "env": {"XM_REF": tag, "XM_INSTALLED_BY": "hippos-store"},
            "latest": {"repo": REPO, "path": "install.sh", "tag_env": "XM_REF"},
        },
        "uninstall": ["bash", "/userdata/system/xenia-manager/uninstall.sh", "--yes"],
        "installed_path": "/userdata/system/xenia-manager/VERSION",
        "icon_url": f"{raw}/assets/icon.png",
        "preview_url": f"{raw}/assets/boxart.png",
    }


if __name__ == "__main__":
    e = entry()
    text = json.dumps(e, indent=2, ensure_ascii=False) + "\n"
    (ROOT / "extras/hippos/content-catalog-entry.json").write_text(text)
    sys.stdout.write(text)
