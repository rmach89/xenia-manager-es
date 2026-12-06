# Xenia Manager in Batocera Unofficial Add-ons (BUA)

> **Status: not in BUA yet.** Submitted as a pull request from
> `rmach89/batocera-unofficial-addons`, branch `add-xenia-manager`. Until BUA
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

* The installer wrapper downloads and runs Xenia Manager's own `install.sh`.
  With `BUA_REGISTRATION_ONLY=1` it only reports the version on Xenia Manager's
  main branch through `bua_register` (`github_branch`, update method
  `reinstall`, version read from
  `/userdata/system/xenia-manager/bua-version.json`). `install.sh` reports the
  installed version itself after a successful install.
* The uninstaller runs Xenia Manager's own uninstaller with `--yes`.
* Checked against BUA's own tools: `.github/scripts/check_apps_json.py` passes,
  and the update catalog builder lists the add-on as `registration_status:
  supported`, `reinstall_safety: keeps_settings`. `tests/test_bua.py` here runs
  both scripts the way BUA's Updater does.
* x86_64 only (Xenia only runs there), so no `apps_arm64.json` entry.
