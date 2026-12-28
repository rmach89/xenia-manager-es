# Xenia Manager for EmulationStation

Manage Xbox 360 games on **Batocera** and **HippOS**: DLC, title updates,
patches, per-game settings and saves, all applied automatically when you start a
game from the EmulationStation game list.

It uses the Xenia builds that come with your system (Xenia, Xenia Canary and
Xenia Edge) and doesn't install an emulator of its own.

> Inspired by [Xenia Manager](https://github.com/xenia-manager/xenia-manager) for
> Windows. This is an independent project, not the official app. See [CREDITS.md](CREDITS.md).

## Features

| Feature | What it does |
|---|---|
| DLC Manager | Install DLC packages, turn each one on or off and see the files inside |
| Title Update Manager | Install, switch and remove title updates (one active at a time) |
| Patch Manager | Download the community Xenia patches, pick them per game, change their values and add your own |
| Game Profiles | Per-game Xenia settings, plus defaults for all games |
| Save Manager | Back up, restore and export saves (to a folder or USB stick) |
| Screenshots | View and delete the screenshots Xenia saved for each game |
| Multi-disc games | A game's discs show as one game; Play asks which disc to start |
| Game Detection | Reads your Xbox 360 list and Title IDs from ISO, XEX, GoD/XBLA and `.xbox360` files |
| Big Screen Mode | Fullscreen, controller-friendly UI started from EmulationStation |
| Xbox Live Arcade unlock | Play arcade games as the full version instead of the trial |
| Xenia Netplay | Install, update and remove [Xenia Netplay](https://github.com/AdrianCassar/xenia-canary) (online play, native Linux build) |
| Playtime & compatibility | Play time per game, plus Canary and Netplay compatibility ratings |
| Gamer profiles & achievements | Achievements and gamerscore per game; profile backup, export and import |
| Optimized settings | One-press community optimized settings per game |
| Updater | Updates Xenia Manager itself from this repository |
| Send to the developer | Sends your logs as an issue here, without a GitHub account |

Also included: a desktop (F1) app, an uninstaller, a drop folder for DLC and
updates, and on Batocera a per-game choice of Xenia build.

Xenia Manager does **not** install or update Xenia, Xenia Canary or Xenia Edge;
Batocera and HippOS already ship and update those. The one exception is
**Xenia Netplay**, which neither system includes.

## Batocera versions

| Batocera | Xenia, Xenia Canary | Xenia Edge | Xenia Netplay |
|---|---|---|---|
| 44 (x86_64 and x86-64-v3) | yes | yes | yes, also in EmulationStation's emulator menu |
| 42, 43, 43.1 | yes | not in these versions | yes, from a game's page in Xenia Manager and from F1; not in EmulationStation's emulator menu (their game launcher, configgen, can't load extra emulators) |

On 42 to 43.1, Xenia Manager applies the Xenia / Canary scaling and
anti-aliasing settings itself at launch, as their launcher doesn't read
EmulationStation's keys for them.

## Install

There are three ways to install it. They all run the same installer and give the
same install, so you can switch between them without reinstalling.

| Way | Systems | Uninstall from |
|---|---|---|
| The command below | Batocera, HippOS | Xenia Manager (**Uninstall Xenia Manager**) |
| [Batocera Unofficial Add-ons (BUA)](#batocera-unofficial-add-ons-bua) | Batocera | BUA |
| [SUPER Unofficial Batocera Add-ons (SBUA)](#super-unofficial-batocera-add-ons-sbua) | Batocera | SBUA |
| [HippOS's Content Downloader](#hippos-content-downloader) | HippOS | the Content Downloader |

When BUA, SBUA or the Content Downloader installed it, that's where it's uninstalled,
so Xenia Manager hides its own uninstaller.

### The command

On the Batocera / HippOS machine, open a terminal (SSH, or **F1 → Applications → Terminal**) and run:

```bash
curl -fsSL https://raw.githubusercontent.com/rmach89/xenia-manager-es/main/install.sh | bash
```

To install a specific release: `curl -fsSL https://raw.githubusercontent.com/rmach89/xenia-manager-es/main/install.sh | XM_REF=v1.16.3 bash`.
Installing a release tag installs that release; updates from inside Xenia
Manager then follow `main` as usual.

### Batocera Unofficial Add-ons (BUA)

> **Not in BUA yet.** Xenia Manager has been submitted to BUA as a pull request
> but isn't in BUA's menu until it's accepted. Until then, install it with the
> command above; once it's in BUA, the BUA install is the same install, so
> nothing has to be redone.

Xenia Manager is ready to be a [BUA](https://github.com/batocera-unofficial-addons/batocera-unofficial-addons)
add-on (Game Utilities). BUA's entry runs this installer through a small wrapper
(`extras/bua/xeniamanager/`, kept here and submitted to BUA):

* **BUA's Updater** shows the installed version and offers an update when the
  main branch has a higher one. The installer supports BUA's
  `BUA_REGISTRATION_ONLY` check and reports what it installed with
  `bua_register`. The installed version is read from
  `/userdata/system/xenia-manager/bua-version.json`, which every install writes,
  so updates made from inside Xenia Manager count too.
* **BUA's uninstall** runs Xenia Manager's own uninstaller (`--yes`): profiles,
  save backups and the drop folder are kept, as with any uninstall.
* Nothing asks a question during a BUA install or uninstall.
* The wrapper scripts are GPL-3.0 like the rest of BUA's repository; Xenia
  Manager itself stays MIT.

### SUPER Unofficial Batocera Add-ons (SBUA)

> **Not in SBUA yet.** Submitted to SBUA as a pull request; until it's accepted,
> install it with the command above.

[SBUA](https://github.com/KevoBato/sbua) is KevoBato's fork of BUA. Its add-on is
the same as BUA's (the same `extras/bua/xeniamanager/` files, the same Updater
and uninstall behaviour); only its menu entry differs
(`extras/sbua/apps_x86-entry.json`: SBUA's links, the "Utilities" category and
an "added" date).

### HippOS Content Downloader

> **Not in the Content Downloader yet.** The catalog entry is ready
> (`extras/hippos/content-catalog-entry.json`) but has to be added to HippOS's
> catalog (`hippos-linux/hippos-site`, `public/store/content-catalog.json`).

Xenia Manager is a `script` package there, like the catalog's other add-ons by
rmach89:

* The store installs the **latest release** of this repository: it runs that
  release's `install.sh` with `XM_REF=<tag>`. `.github/workflows/release.yml`
  publishes a release (`v<version>`) every time the version changes on `main`;
  Netplay builds are never marked as the latest release. The entry also pins a
  reviewed tag and the SHA-256 of its `install.sh`, used when GitHub can't be
  asked. `python3 tools/hippos_catalog_entry.py` writes the entry for the
  current version.
* It runs as the `hippos` user. Files that need root (left by an earlier root
  install, or by the boot-time service) are handled with `sudo -n`, which that
  user has; Netplay's EmulationStation menu entry is rebuilt the same way.
* **Installed** means `/userdata/system/xenia-manager/VERSION` exists; the store
  uninstalls with `bash /userdata/system/xenia-manager/uninstall.sh --yes`,
  which exits with an error if the program folder couldn't be removed.
* x86_64 only (`"arch": "amd64"`).

## Updating

* In the app: **Check for updates** on the home screen (it also checks quietly
  each time the app opens and tells you when a new version is out).
* From a terminal: `xenia-manager update` (`--check` to only look, `--force` to reinstall).
* Or run the install command again.

Updates come from the branch or tag you installed from and keep your profiles,
settings and backups.

**Before first use**, start one Xbox 360 game with each Xenia build you plan to
use. That lets the system create Xenia's config, which Xenia Manager then layers
its settings on top of.

## Opening it

| Where | How |
|---|---|
| EmulationStation (Batocera) | **Ports → Xenia Manager** (Big Screen mode) |
| EmulationStation (HippOS) | **Desktop Shortcuts → Xenia Manager** (Big Screen mode) |
| Desktop / F1 | **Applications → Xenia Manager** |
| Terminal | `/userdata/system/xenia-manager/bin/xenia-manager` |

Controls: **A** select, **B** back, **X/Y** item options (remove, reset), **LB/RB** page,
**Left/Right** change a value, **Start + Select** quit. Keyboard and mouse work too
(Enter, Esc, arrows, Tab, Page Up/Down, right-click = back).

## The xenia_manager service

Xenia Manager doesn't change anything in `/usr` and doesn't use overlays. The
installer adds a service, `xenia_manager`, which links everything into place on
`/userdata` each time it starts:

| Link | Points to |
|---|---|
| `/userdata/system/scripts/xenia-manager.sh` | game-start hook (Batocera) |
| `/userdata/roms/ports/Xenia Manager.sh` + image | Big Screen mode in Ports (Batocera) |
| `/userdata/Desktop/xenia-manager.desktop` | Big Screen mode in Desktop Shortcuts (HippOS) |
| `/userdata/system/.local/share/applications/xenia-manager*.desktop` | F1 / desktop menu entries |
| `/userdata/.local/share/applications/xenia-manager*.desktop` | HippOS: the desktop's start menu (its desktops use `HOME=/userdata`) |
| `…/applications/xenia-netplay.desktop` (both folders above) | Xenia Netplay in F1 / the start menu, with Netplay's own icon (once installed) |
| `/userdata/system/.local/lib/python3.X/site-packages/xenia_manager_netplay*` | registers the `xenia-netplay` emulator with batocera-launch |
| `/userdata/emulators/xenia-netplay/hippos/launcher/xenia_manager_netplay_launcher.py` | registers the `xenia-netplay` emulator with HippOS (once Netplay is installed) |
| `/userdata/system/configs/emulationstation/es_systems_xenia-manager.cfg` | Batocera: lists Netplay in EmulationStation's emulator menu (once installed) |
| `/userdata/system/configs/emulationstation/es_features_xenia-manager.cfg` | Batocera: Netplay's per-game Advanced options |
| `/userdata/emulators/xenia-netplay/hippos/xenia-netplay.emulator.yml` | HippOS: lists Netplay in EmulationStation's emulator menu |
| `/userdata/emulators/xenia-netplay/hippos/es_features.cfg` | HippOS: Netplay's per-game Advanced options |

On HippOS the service also runs the launch watcher. Keep it enabled
(Batocera: **Main menu → System settings → Services**; HippOS: `hippos-services`).
`bash /userdata/system/services/xenia_manager status` shows what's linked.

### Where each system keeps Xenia

| | Batocera | HippOS |
|---|---|---|
| Program files | `/usr/xenia-canary`, `/usr/xenia`, `/usr/bin/xenia-edge` | `/userdata/emulators/xenia-canary/emulator`, `/userdata/emulators/xenia-edge` |
| Canary config | `/userdata/system/wine-bottles/xbox360/xenia-canary/` | `/userdata/emulators/xenia-canary/current/` |
| Edge config | `/userdata/system/configs/Xenia/` | the storage root Edge logged in `xenia.log` next to its program, else found by searching `$HOME/Xenia`, `/userdata/emulators/xenia-edge`, `/userdata/system/configs` and `~/.local/share/Xenia`; the most recently written `xenia-edge.config.toml` is the one used. The status screen shows the program and config it found |
| Saves / DLC / updates | `/userdata/saves/xbox360` | `/userdata/saves/xbox360` |

(HippOS bind-mounts `/userdata/emulators` at `/opt/emulators`; its old regular
"Xenia" build now runs Xenia Canary.)

## How launching works

You keep launching games from the normal EmulationStation list. Before every
launch the system rewrites Xenia's config; Xenia Manager waits for that,
adds the game's profile and chosen patches on top, and puts the touched settings
back when the game exits.

* **Batocera:** a game-start script in `/userdata/system/scripts/xenia-manager.sh`.
* **HippOS:** the `xenia_manager` service watches for Xbox 360 launches, since
  HippOS has no game-start hook.

### Shared with EmulationStation's Advanced options

Settings that EmulationStation's per-game **Advanced options** also has are stored
in one place: EmulationStation's own keys in `batocera.conf` / `hippos.conf`
(for example `xbox360["Halo.iso"].xenia_vsync=False`, or `xbox360.xenia_vsync` for
**Settings for all games**). Change one in Xenia Manager or in EmulationStation and
the other shows the same value, and the system's launcher applies it. These rows
are marked `*` in Xenia Manager.

* EmulationStation reads its settings file when it starts, so its menu shows a
  change made in Xenia Manager after the next EmulationStation restart. The game
  uses the new value straight away.
* Xenia Manager writes the key for every Xenia build that has the option (e.g.
  `xenia_vsync` for Canary and `xenia_edge_vsync` for Edge on Batocera), so switching
  a game's build keeps the setting.
* For a build without that EmulationStation option, Xenia Manager keeps the value
  itself and applies it when that build starts.
* Netplay follows the build its launcher is based on: Edge's options on Batocera,
  Canary's on HippOS.
* Settings saved by Xenia Manager before 1.4.0 are moved into EmulationStation's
  keys automatically; a value EmulationStation already had is kept.
* Not shared: Xenia Manager's per-patch choices (EmulationStation's **GAME
  PATCHES** is a single on/off switch) and the arcade unlock for all arcade games.

| Setting | Canary / Xenia | Edge (Batocera) | HippOS |
|---|---|---|---|
| Graphics API | `xenia_api` | (Vulkan only) | `xenia_api` |
| Internal display resolution | `xenia_resolution` | `xenia_edge_resolution` | `xenia_resolution` |
| VSync | `xenia_vsync` | `xenia_edge_vsync` | `xenia_vsync` (also Edge) |
| Frame rate limit | `xenia_vsync_fps` | `xenia_edge_vsync_fps` | `xenia_vsync_fps` (also Edge) |
| Xbox Live Arcade license | `xenia_license` | `xenia_edge_license` | `xenia_license` |
| Resolution scale | – | `xenia_edge_resolution_scale` | – |
| Render target path | `xenia_target_path` | – | `xenia_target_path` |
| Clear memory page state | `xenia_page_state` | – | `xenia_page_state` |
| Readback resolve | `xenia_readback_resolve` (regular Xenia) | – | `xenia_readback_resolve` |
| Scaling / sharpening | `xenia_postprocess_scaling_and_sharpening` | `xenia_edge_postprocess_scaling_and_sharpening` | `xenia_postprocess_scaling_and_sharpening` |
| Anti-aliasing | `xenia_postprocess_antialiasing` | `xenia_edge_postprocess_antialiasing` | `xenia_postprocess_antialiasing` |
| Mount cache | `xenia_cache` | – | `xenia_cache` |
| Achievement pop-ups | `xenia_achievement` | `xenia_edge_achievement` | `xenia_achievement` |
| Console language | `xenia_language` (regular Xenia) | `xenia_edge_language` | `xenia_language` |
| Controller vibration | – | `xenia_edge_vibration` | – |

## Xbox Live Arcade: full game instead of trial

Xenia runs arcade games in trial mode unless its `license_mask` setting grants a
license. Set **Xbox Live Arcade games** on the home screen to:

* **Full game**: the full-version license; unlocks most arcade games.
* **All licenses**: every license bit, for the few games that still say Trial.
* **Trial only** / **System default**: leave it to Xenia / your system.

This only applies to games detected as Xbox Live Arcade titles, so disc games are
unaffected. Each arcade game also has its own **Arcade license** setting on its page
that wins over the home screen choice. (HippOS's Xenia Edge launcher doesn't set a
license at all, so arcade games run there as trials until you turn this on.)

## Xenia Netplay

Open **Xenia Netplay** on the home screen to install the latest release (or the
newest nightly), update it, download its patches, or remove it. Xenia Manager uses
Netplay's **native Linux build**, so nothing runs under Wine. Saves, DLC and title
updates are shared with your other Xenia builds, and game profiles, patches and the
arcade unlock apply to it too.

### Where the Linux build comes from

Netplay's author publishes only Windows builds as releases, but the Netplay source
also builds for Linux in its own automated builds. So:

* **Stable (default):** this repository's workflow
  ([`build-netplay-linux.yml`](.github/workflows/build-netplay-linux.yml)) builds Netplay
  from source for Linux, using upstream's own Linux build recipe, and publishes it here
  as a `netplay-linux-<version>` release that never expires. Netplay releases up to
  v6.0.0 can't be built for Linux (their bundled curl is Windows-only), so until a
  Linux-capable release comes out it builds the newest commit of Netplay's main code
  line, labelled like `v6.0.0-123-gb16200a` (123 commits after v6.0.0). Once a release
  supports Linux, it builds releases. It checks every Monday and can be run by hand
  from the **Actions** tab.
* **Nightly:** upstream's newest Linux test build, through
  [nightly.link](https://nightly.link). Less tested.

After installing, Xenia Manager checks the program's libraries and warns if your
system is missing any.

### Where it's installed

* **Batocera:** `/userdata/system/xenia-netplay`
* **HippOS:** `/userdata/emulators/xenia-netplay`, laid out like HippOS's own
  emulators: `emulator/` holds the program, `current/` the config and patches.
  HippOS's updater leaves it alone (it only removes folders there ending in `.new`
  or carrying its `.hippos-sha256` stamp, which Netplay never has).

Installs made by Xenia Manager 1.2.0–1.2.4 used the Windows build. The Netplay
screen then shows **Switch to the Linux build**; config and patches are kept, and the
old Wine files are cleaned up.

### How it starts

* **From the menu:** once installed, **Xenia Netplay** is in Batocera's F1 menu
  (and BUA's KDE Plasma) and in HippOS's start menu. It opens Netplay on its own,
  in a window, with the same shared settings, saves and gamer profiles: sign in,
  change its settings, or open a game from its File menu.

* **Batocera:** Netplay becomes a real Xbox 360 emulator, `xenia-netplay`. A small
  batocera-launch plugin builds on Batocera's native Xenia Edge setup (Vulkan check,
  controllers, hotkeys, per-game Xenia options) and starts Netplay instead.
* **HippOS:** Netplay becomes a real Xbox 360 emulator, `xenia-netplay`, too. HippOS
  loads emulator launchers from `/userdata/emulators/*/hippos/launcher/`, so Xenia
  Manager links one there. HippOS writes its Xenia settings for the game, Xenia
  Manager adds the game's profile, and Netplay starts natively the way HippOS starts
  Xenia Edge. **Play with Xenia Netplay now** on the game page also works.

Pick it in EmulationStation's own emulator menu (per game or for the whole Xbox 360
system), per game in Xenia Manager (game page → **Xenia build**) or for every game
(**Use Netplay for every Xbox 360 game**), then start games from EmulationStation.
Neither system file is changed to get it into EmulationStation's menu:

* **Batocera:** EmulationStation merges `es_systems_*.cfg` files from
  `/userdata/system/configs/emulationstation`. Xenia Manager writes
  `es_systems_xenia-manager.cfg` there with the system's own Xbox 360 emulators
  (copied each time the service starts, so OS updates are picked up) plus
  `xenia-netplay`.
* **HippOS:** Netplay's folder carries `hippos/xenia-netplay.emulator.yml`, HippOS's
  own way for an emulator in `/userdata/emulators` to join its system list; the
  service has HippOS regenerate the list (`hippos-emulator-integration --force`).

Its per-game **Advanced options** come the same way (`es_features_xenia-manager.cfg`
on Batocera, `hippos/es_features.cfg` in Netplay's folder on HippOS): the options of
the build Netplay's launcher builds on (Xenia Edge's on Batocera, Xenia Canary's on
HippOS, whose keys it reads) plus Netplay's own network mode
(`xenia_netplay_network_mode`) and UPnP (`xenia_netplay_upnp`). Xenia Manager reads
and writes the same keys, so a game's settings match in both places; no launcher
reads Netplay's own two, so Xenia Manager applies them when Netplay starts.

EmulationStation reads the list when it starts. Removing Netplay (or uninstalling
Xenia Manager) removes it from the menu and switches any game set to Netplay, in
either menu, back to the system default.

### Choosing a Xenia build per game

A game's page has **Xenia build**: System default, Xenia Canary, Xenia Edge (and
Xenia on Batocera), plus Xenia Netplay once installed. Only builds your system has
are offered. It writes `xbox360["<game file>"].emulator` / `.core` to
`batocera.conf` or `hippos.conf`, the same keys EmulationStation uses, so a choice
made in EmulationStation shows up here too. On HippOS the system default is Xenia Edge.

## Play time, compatibility, achievements

* **Play time:** every launch from EmulationStation is timed; see it on the game's
  page and in the game list.
* **Compatibility:** Canary ratings (Playable / Gameplay / Loads / Unplayable) and
  Netplay ratings from the community trackers, refreshed weekly or with **Update
  online data**.
* **Gamer profiles:** **Create a gamer profile** with an on-screen keyboard (or a
  real one); it works in Canary, Edge and Netplay alike. Profiles made inside
  Xenia show up too, with their gamertag, gamerscore and per-game achievements.
  Backup (profile only, or profile with all its saves), export to USB and
  import. Profiles are looked for in every content folder a Xenia build uses.
  Profiles can be **Xbox Live-enabled** (when creating one, or on its page),
  the same as Netplay's "Convert to Xbox Live-Enabled Profile": needed for
  online play in Xenia Netplay; Canary and Edge ignore it.
  **Sign in automatically as player 1** (on a profile's page) makes every Xenia
  build sign that profile in when it starts, including builds started on their
  own such as the Canary AppImage. With only one profile, it's signed in
  without asking. Signing in to another profile inside Xenia is kept.
  From a terminal: `xenia-manager gamer-profiles` and
  `xenia-manager gamer-profiles create "Gamertag"`.
* **Optimized settings:** a game's **Game settings → Apply community optimized
  settings** adds the recommended settings for that game to its profile.

## DLC and title updates

Put title updates in **`/userdata/updates_dlc/xbox360-content/updates`** and DLC
in **`/userdata/updates_dlc/xbox360-content/dlc`** (`updates_dlc/xbox360-content`
on the network share; sub-folders are fine, and a package in the other folder
still works), then pick **Install from drop folder**. You can also browse to a
file, e.g. on a USB stick.

Your files in the drop folder are never moved or changed. Installing
hard-links them into Xenia's content folder
(`/userdata/saves/xbox360/0000000000000000/<TitleID>/…`), so a package is in
both places without taking space twice; where a hard link isn't possible
(Xenia's content on another drive, or an exFAT drive) it's copied. Installed
packages no longer show as waiting. A file deleted from the drop folder stays
installed; remove it in Xenia Manager to free its space. Switched-off items move
to `/userdata/system/configs/xenia-manager/disabled-content`. The drop folder
used before 1.16.12, `/userdata/xbox360-content`, is removed if it holds only
Xenia Manager's README and empty folders; with your files in it, it's still read
and left as it is.

On HippOS, a Xenia build started on its own (from a file manager or the
desktop rather than EmulationStation or Xenia Manager) keeps a separate
content folder, e.g. `$HOME/Xenia/content`. Xenia Manager moves everything in
it into the shared `/userdata/saves/xbox360` and sets `content_root` in that
build's own config (`xenia-edge.config.toml`, `xenia-canary.config.toml`,
`xenia-canary-netplay.config.toml`), so Edge, Canary and Netplay all see the
same updates, DLC, saves and gamer profiles however they're started. It also
writes that setting ahead for builds not yet started on their own. Nothing is
overwritten: a file that exists in both places with different contents keeps
the shared copy, and the other goes to `backups/edge-content-<date>`. A build
that is running is left until it's closed. The background service checks this every 15 seconds, so it works without opening the app.

**Playing from Xenia Manager:** a game's page has a **Play with ...** entry for
each installed Xenia build (Canary, Edge, Netplay, Xenia). It starts the game
through the system's own launcher, with the game's settings, just that once;
the build EmulationStation uses for the game doesn't change. With more than
one gamer profile, it asks who's playing. Netplay entries and settings only
appear for games Xenia Netplay's compatibility list has.

**Back up saves before playing** (main screen) keeps the last 3, 5 or 10
automatic backups per game. **Clear shader cache** on a game's page deletes
its compiled shaders from every build. **Install from USB drive** (main screen,
and on each game's title update / DLC page) finds packages on a plugged-in
drive (`/media/<drive>`, or `/run/media/<user>/<drive>` on HippOS) and copies
them. The game list can be searched and sorted. After an update, **What's
new** lists the changes (also on the main screen; see CHANGELOG.md).

**Languages:** English, Spanish, French, Portuguese (Brazil), Italian, German,
Russian, Turkish, Croatian and Chinese (Simplified). Xenia Manager follows the
system language (`system.language` in batocera.conf / hippos.conf, the one
EmulationStation uses); **Language** on the main screen picks another. Anything
not yet translated shows in English.

No fonts are installed with Xenia Manager. pygame's built-in font covers every
language except Chinese; for Chinese (and Japanese or Chinese game names) it
uses a font the system already has: EmulationStation's DroidSansFallbackFull on
Batocera, or any font fontconfig lists for Chinese. Only on a system with none
is a small Chinese-only font downloaded once, into
`configs/xenia-manager/fonts` (see CREDITS.md).

**Games on more than one disc:** discs with the same Title ID show as one
game. Which disc a file is comes from its executable (disc n of m), else its
name ("Disc 2", "CD2"); a `.xbox360` playlist may also list the discs, one per
line (the host launchers start the first). Play asks which disc to start, and
EmulationStation's per-game options are written for every disc. When a game asks
for the next disc, Xenia Edge shows a list of the game's discs (Xenia Manager
adds them all to Edge's `library/<TitleID>/<version>/game.toml` once Edge has
run the game); Canary and Netplay open a file picker instead.

**Patches:** X on a patch shows its values; changed values are kept in the
game's profile and written over a fresh copy of the patch file at each launch,
so downloading newer patches keeps them. Patches you add go in
`configs/xenia-manager/patches-user/<TitleID> - My patches.patch.toml`, which
takes the game's hash from its community patch file (Xenia only applies patches
whose hash matches the game).

The translations were written for this project and haven't all been checked
by native speakers: corrections are very welcome. They live in
`app/xenia_manager/locale/<language>.json` as `"English": "translation"`
pairs; keep `{0}`, `{1}`... as they are. After changing on-screen text,
`python3 tools/i18n_extract.py` updates the English list, and
`tests/test_i18n.py` lists anything left to translate.

**Console language** is written where each build reads it: Edge's
`[Console]`, and `xconfig.settings` for current Canary and Netplay (which no
longer read `[XConfig]`), before each launch.

Per-game and all-games settings include, besides graphics and audio:
Netplay network mode (Xbox Live / system link / offline) and automatic port
forwarding (UPnP); left and right stick deadzones; the Guide button; keep
aspect ratio or stretch; texture sharpness (anisotropic filtering); use title
updates; occlusion query and readback resolve (fixes for specific games).
Each is written under the name the build uses (Edge keeps the Guide button
in `[UI]` and readback resolve as on/off). On Batocera, occlusion query and the
deadzones are shared with Xenia Edge's own Advanced Options.

Title updates are marked **Matches** when they were made for your copy of the
game (same region and disc revision) and **Wrong version** when they weren't;
Xenia skips a wrong one. Matching ones are listed first, a wrong one is never
switched on over a matching one, and **Delete updates that don't match**
removes the wrong ones in one go. Updates that can't be checked (Games on
Demand, `.zar`) show **?** and are left alone.

## Files

| Path | What |
|---|---|
| `/userdata/system/xenia-manager` | Program files |
| `/userdata/system/xenia-netplay` (Batocera), `/userdata/emulators/xenia-netplay` (HippOS) | Xenia Netplay (if installed) |
| `/userdata/system/configs/xenia-manager` | Profiles, game cache, patches |
| `/userdata/system/logs/xenia-manager*.log` | Logs (main, game-start hook, HippOS watcher, install/update) |
| `/userdata/saves/xenia-manager/backups` | Save backups |
| `/userdata/saves/xenia-manager/exports` | Exported saves and profiles |
| `/userdata/updates_dlc/xbox360-content/updates`, `…/dlc` | Drop folder for title updates / DLC (files there are never moved) |

## Uninstall

Pick **Uninstall Xenia Manager** in the app (there's no separate menu entry for
it, to keep F1 and the start menu tidy), or run:

```bash
bash /userdata/system/xenia-manager/uninstall.sh          # keep profiles
bash /userdata/system/xenia-manager/uninstall.sh --purge  # delete profiles too
```

Uninstalling stops the service, removes every link and removes Xenia Netplay.
Games, saves, save backups and the system's own Xenia builds are never removed.

**Installed from BUA or HippOS's Content Downloader?** Uninstall it from there;
Xenia Manager then hides its own **Uninstall Xenia Manager**. The installer
writes who installed it (`bua` or `hippos-store`) to `installed-by` in
`/userdata/system/configs/xenia-manager`. Xenia Manager's own updates keep it;
installing with the curl command or uninstalling removes it, and the
uninstaller comes back in the app with a plain install.

## Command line

```
xenia-manager ui [--bigscreen]       open the manager
xenia-manager status                 show Xenia builds and folders
xenia-manager scan                   list games and Title IDs
xenia-manager info FILE              Title ID / package type of a file
xenia-manager install-content FILE…  install DLC or title updates
xenia-manager download-patches       fetch the latest community patches
xenia-manager backup-saves TITLEID   back up a game's saves
xenia-manager recover                undo settings left by a crashed launch
xenia-manager update [--check]       update Xenia Manager from GitHub
xenia-manager netplay install|update|remove|patches|status [--nightly]
xenia-manager netplay launch ROM     start a game in Xenia Netplay
xenia-manager online-data            refresh compatibility ratings / optimized-settings list
```

## Send to the developer

**Send to the developer**, on the main menu and under **Xenia status**, sends your
logs as an [issue on this page](https://github.com/rmach89/xenia-manager-es/issues).
You need no GitHub account. It's for problems with Xenia Manager itself, or a game
that doesn't start at all; a game that crashes, runs slowly or looks wrong is up
to Xenia.

It asks for a short title and what happened, then shows everything that will be
sent: Xenia Manager's logs, the newest Xenia log, Batocera's launch logs, and this
computer's details (system version, CPU, graphics, Xenia builds). Logins,
gamertags, profile IDs, e-mail, IP and MAC addresses and your own Netplay server
are blanked first. **The issue is public.** Nothing is sent until you press Send.

The logs go through a small relay shared with PS5 on Batocera and Switch 2 for
Batocera ([source](https://github.com/rmach89/ps5bato/tree/main/relay)), which
keeps the GitHub key out of the app and takes 5 logs a day from one computer.

## Troubleshooting

* **Settings don't apply:** check `/userdata/system/logs/xenia-manager.log`.
  The game needs a Title ID (shown on its page); `.zar` files only have one if it is
  in the file name, e.g. `Game [4D5307E6].zar`.
* **Patches don't apply:** patches need Xenia Canary or Xenia Edge, and the right title update for the game.
* **"Start a game with it once":** that Xenia build hasn't created its config yet.

## Development

Pure Python 3.11+, with pygame for the UI. Run the tests from the repo root:

```bash
python3 tests/test_core.py
python3 tests/test_v12.py        # Netplay plugin (stand-in batocera-launch), GPD, online data
python3 tests/test_hippos.py     # HippOS paths, hippos.conf, Netplay launcher (stand-in emulatorlauncher)
python3 tests/test_essync.py     # settings shared with EmulationStation's Advanced options
python3 tests/test_ui_smoke.py   # uses a stand-in pygame, no display needed
```

## License

[MIT](LICENSE) © 2026 rmach89. Third-party projects keep their own licenses; see [CREDITS.md](CREDITS.md).
