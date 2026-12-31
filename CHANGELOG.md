# What's new in Xenia Manager

## 1.16.16
- Send to the developer also takes tests: say that something works, or isn't right, besides reporting a problem.

## 1.16.15
- Send to the developer: sends your logs as an issue on Xenia Manager's GitHub page, without an account. Logins, gamertags and addresses are blanked, and you read everything before it's sent.

## 1.16.14
- The old drop folder /userdata/xbox360-content is removed when only Xenia Manager's README and empty folders are left in it. If your files are in it, it stays as it is.

## 1.16.13
- No separate "Xenia Manager Uninstaller" entry in F1 or the start menu any more: uninstall from inside Xenia Manager (or from BUA / the Content Downloader, when they installed it). Entries added by earlier versions are removed.

## 1.16.12
- The drop folder is now /userdata/updates_dlc/xbox360-content, with title updates in "updates" and DLC in "dlc". Installing never moves your files out of it: they're hard-linked into Xenia (no extra space), or copied where that isn't possible, and installed ones no longer show as waiting. The old /userdata/xbox360-content is still read and left as it is.

## 1.16.11
- Installed from Batocera Unofficial Add-ons (BUA): BUA's Updater updates it and BUA uninstalls it, so Xenia Manager no longer updates itself, checks GitHub at start or shows its own uninstaller there.

## 1.16.10
- HippOS: Xenia Manager and its uninstaller are in the start menu's Accessories folder, not Games.

## 1.16.9
- Batocera 42, 43 and 43.1: Xenia Netplay starts from a game's page in Xenia Manager and from F1 (their game launcher can't start it, so it isn't offered in EmulationStation there), and the scaling and anti-aliasing settings for Xenia and Xenia Canary now take effect.

## 1.16.8
- Fixed: Xenia Netplay sat on a black screen for a long time at every launch and played without its server. Its Linux build points at a placeholder address on your local network; Xenia Manager now sets it to the public Netplay server.
- Netplay server on the Xenia Netplay screen: automatic (the public server), another server Netplay lists, or your own.

## 1.16.7
- Fixed: Xenia Netplay closed right away when opened from F1 or a game on Batocera. Xenia Edge's audio setting "Dedicated XMA thread: Off", which Netplay's Linux build can't start with, is no longer passed on to Netplay.
- The "Dedicated XMA thread" game setting notes that Xenia Netplay ignores Off.

## 1.16.6
- Fixed: on Batocera 44, Xbox 360 games and the Xenia and Xenia Canary settings tools never started (Xenia Manager's game start helper kept the launcher waiting).
- Fixed: the Xenia Netplay menu entry from 1.16.5 was missing its files after installing or updating.

## 1.16.5
- **Xenia Netplay in F1 and the start menu:** once installed, open it on its own in a window to sign in, change its settings or open a game from its File menu. Shows in Batocera's F1 menu, BUA's KDE Plasma and HippOS's desktops.

## 1.16.4
- On HippOS, Xenia Manager is in the desktop's start menu (KDE Plasma, LXQt and the other desktops), not only on the desktop.

## 1.16.3
- Ready for HippOS's Content Downloader: it installs the latest release, and when it installed Xenia Manager, the F1 menu has no uninstaller.
- Every version is also published as a release on GitHub.
- Uninstalling says so when some files couldn't be removed, instead of reporting success.

## 1.16.2
- Installed from Batocera Unofficial Add-ons (BUA): the F1 menu has no Xenia Manager Uninstaller, since BUA handles the uninstall.

## 1.16.1
- Works with Batocera Unofficial Add-ons (BUA): installs and uninstalls without questions, and BUA's Updater shows the installed version, including updates made from inside Xenia Manager.

## 1.16.0
- **Netplay's options in EmulationStation:** a game set to Xenia Netplay has the same per-game Advanced options as the build Netplay builds on (Xenia Edge on Batocera, Xenia Canary on HippOS), plus Netplay's network mode and automatic port forwarding.
- Those options are shared with Xenia Manager: a change on the game's settings page shows in EmulationStation, and the other way round, per game and for all games.

## 1.15.0
- **Xenia Netplay in EmulationStation's emulator menu:** once installed, pick it for a game or for all Xbox 360 games in EmulationStation too. It shows after EmulationStation restarts.
- Removing Netplay also puts back games that were set to it in EmulationStation's menu.

## 1.14.0
- **Games on more than one disc** show as one game, with Discs on its page. Play asks which disc to start; settings, patches, updates, saves and play time are shared, and EmulationStation's options for the game are set on every disc.
- When a game asks for the next disc, Xenia Edge lists all of its discs to pick from with the controller.

## 1.13.0
- **Screenshots** on a game's page: see the pictures Xenia saved while you played, full size, and delete the ones you don't want.
- **Change patch values**: X on a patch shows what it changes; pick a value to change it. Your changes are kept when you download newer patches.
- **Add your own patches** to a game, from the address and value, e.g. from a patch shared online.
- **What's inside** a DLC or title update: X on it lists its files.
- **Russian, Turkish, Croatian and Chinese (Simplified).** Chinese uses a font the system already has; only if there is none is one downloaded, once. Japanese and Chinese game names now show too.
- What's new: select a line to read all of it.

## 1.12.1
- The window is called Xenia Manager, with its own icon, from the moment it opens (it briefly showed as pygame).

## 1.12.0
- **Xenia Manager in Spanish, French, Portuguese (Brazil), Italian and German.** It follows the system language set in EmulationStation; Language on the main screen changes it.

## 1.11.0
- **Play with each Xenia build** from a game's page: Play with Xenia Canary, Edge, Netplay or Xenia, just that once. EmulationStation's choice for the game doesn't change. The usual one is marked.
- **Who's playing?** With more than one gamer profile, pick who signs in before the game starts.
- **Back up saves before playing** (main screen): keeps the last 3, 5 or 10 automatic backups per game. Backups you make yourself are never removed.
- **Clear shader cache** on a game's page: fixes many graphics glitches after a Xenia update or a settings change.
- **Install from USB drive**, on the main screen and on each game's title update / DLC page. Files are copied; the drive is left as it is.
- **Console language now works in every build.** Current Canary and Netplay keep it in xconfig.settings, and Edge in [Console]; Xenia Manager writes it where each one reads it.
- **Search and sort the game list** by name, recently played or most played.
- **Netplay options only show for games Xenia Netplay supports.**
- **What's new**: this screen, after each update.

## 1.10.0
- Settings are split into sections: Picture, Performance, Audio, Controller, Online play, Game and Game fixes.

## 1.9.2
- The Xbox Live Arcade licence is back on each game's settings page, shared with EmulationStation. For all arcade games, set it on the main screen.

## 1.9.0
- New settings: Netplay network mode and automatic port forwarding, stick deadzones, Guide button, keep aspect ratio, texture sharpness, use title updates, occlusion query and readback resolve. Each is written under the name the build uses.

## 1.8.0
- Gamer profiles can be **Xbox Live-enabled** for Netplay online play, when created or from a profile's page.

## 1.7.4
- The installer and updater get through when GitHub's archive downloads fail, and say why when nothing works.

## 1.7.0
- **Sign in automatically as player 1**, in every Xenia build.

## 1.6.6
- Every Xenia build shares one content folder (updates, DLC, saves, profiles), even when started on its own. The background service keeps it that way.

## 1.6.0
- **Create gamer profiles** that every Xenia build can use, with an on-screen keyboard. Gamertags are shown.

## 1.5.0
- Title updates show whether they **match your copy of the game**, and the ones that don't can be deleted.

## 1.4.0
- Settings are shared both ways with EmulationStation's Advanced Options.
