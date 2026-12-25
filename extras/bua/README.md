# Xenia Manager in Batocera Unofficial Add-ons (BUA)

> **Status: not in BUA yet.** Submitted as a pull request from
> `rmach89/batocera-unofficial-addons`, branch `add-xenia-manager` (pull request #279). Until BUA
> accepts it, Xenia Manager doesn't appear in BUA's menu; install it with the
> command in the main README.

The files BUA's repository needs for a "Xenia Manager" add-on. They live here so
they stay in step with Xenia Manager's installer.

| File in BUA's repository | From |
|---|---|
| `xeniamanager/xeniamanager.sh` | `xeniamanager/xeniamanager.sh` |
| `xeniamanager/xeniamanager_uninstall.sh` | `xeniamanager/xeniamanager_uninstall.sh` |
| `xeniamanager/extra/xeniamanager-logo.png` | `xeniamanager/extra/xeniamanager-logo.png` (Xenia Manager's icon) |
| entry in `app/apps_x86.json` (before "Xonotic") | `apps_x86-entry.json` |

* Following BUA's rules (no script from outside BUA's repository is run), the
  installer does every install step itself: it downloads the latest Xenia
  Manager release archive from GitHub (`/archive/refs/tags/<tag>.tar.gz`),
  checks it, swaps the program files into `/userdata/system/xenia-manager`,
  writes `bua-version.json`, marks the install as BUA's
  (`configs/xenia-manager/installed-by`), links and starts the boot-time
  `xenia_manager` service and adds the Ports entry once. With
  `BUA_REGISTRATION_ONLY=1` it only reports the latest release through
  `bua_register` (`github_release`, update method `reinstall`, version read from
  `bua-version.json`).
* The uninstaller uses BUA's shared helpers, removes everything the installer
  and service added, and asks before deleting profiles and settings.
* Installed from BUA, Xenia Manager doesn't update itself (it points to BUA's
  Updater), makes no GitHub call at start, and shows no uninstaller of its own
  (F1 or menu).
* Checked against BUA's own tools: `check_apps_json.py`, `check_uninstallers.py`
  and `check_custom_sh.py` pass, the update catalog lists the add-on as
  `registration_status: supported`, `reinstall_safety: keeps_settings`, and
  BUA's Updater tests pass. `tests/test_bua.py` here checks both scripts.
* x86_64 only (Xenia only runs there), so no `apps_arm64.json` entry.
* BUA's rules: contributions need evidence the add-on works (a screenshot or
  video in the pull request), and BUA's repository is GPL-3.0, so these two
  scripts are contributed under GPL-3.0 (Xenia Manager itself stays MIT).
  Their CI checks the app list, the uninstallers (`bash -n`, leftovers),
  that nothing overwrites `custom.sh`, and update tracking; all pass.
