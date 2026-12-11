# Xenia Manager in SUPER Unofficial Batocera Add-ons (SBUA)

> **Status: not in SBUA yet.** Submitted as a pull request from `rmach89/sbua`,
> branch `add-xenia-manager`. Until SBUA accepts it, install Xenia Manager with
> the command in the main README.

[SBUA](https://github.com/KevoBato/sbua) is KevoBato's x86_64 fork of BUA. Its
add-on uses the same files as BUA's (`../bua/xeniamanager/`); only the entry in
SBUA's `app/apps_x86.json` differs (`apps_x86-entry.json`, added at the end of
the list):

* links to `KevoBato/sbua` (SBUA's checks require it),
* category "Utilities" (SBUA has no "Game Utilities"),
* an `"added"` date (SBUA's What's New tab lists the newest add-ons by it).

Checked against SBUA's own tools: `check_apps_json.py`, `check_uninstallers.py`
and `check_custom_sh.py` pass, the update catalog lists the add-on as
`registration_status: supported`, and SBUA's Updater tests
(`.github/updater/tests/run_tests.sh`) pass.
