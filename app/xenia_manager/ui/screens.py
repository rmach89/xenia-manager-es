"""The Xenia Manager screens."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable, Optional

from .. import autologin, discs, esmenu, fonts, i18n, __version__, content, essync, gamer, library, netplay, onlinedata, patches, play, playtime, profiles, screenshots, shadercache, saves, tomlio, xbox
from .. import platform as P
from .core import App, Dialog, Item, Screen, log, pygame

REPO_URL = "github.com/rmach89/xenia-manager-es"


def _games(app: App) -> list[library.Game]:
    return getattr(app, "games", [])


def _game_name(app: App, tid: str) -> str:
    for g in _games(app):
        if g.title_id == tid:
            return g.name
    return tid


def scan_task(app: App, force: bool = False, then: Optional[Callable] = None) -> None:
    def work(report):
        return library.scan(force=force, progress=lambda i, n, name: report(i / max(1, n), f"Reading {name}"))

    def done(games):
        app.games = games
        if then:
            then()
    app.task("Finding your Xbox 360 games", work, done)


def download_patches_task(app: App) -> None:
    def work(report):
        n = patches.download(lambda d, t: report(d / t if t else -1, f"Downloaded {d // 1024} KB"))
        if netplay.installed():
            report(-1, "Downloading Netplay patches")
            n += netplay.download_patches()
        return n
    app.task("Downloading community patches", work,
             lambda n: app.message("Patches updated", f"{n} patch files are ready. Choose them per game under Patches."))


# ---------------------------------------------------------------------------
class Home(Screen):
    title = "Xenia Manager"

    def build(self) -> None:
        app = self.app
        n = len(_games(app))
        self.subtitle = f"{P.os_label()}  |  {n} game(s)  |  v{__version__}"
        waiting = len(content.inbox())
        self.items = [
            Item("Library", header=True),
            Item("Games", lambda: app.push(GameList(app)), value=lambda: str(n),
                 hint="Title updates, DLC, patches, settings and saves for each game."),
            Item("Install from drop folder", lambda: app.push(InboxScreen(app)), value=lambda: str(waiting),
                 hint=f"Put title updates in {P.INBOX_UPDATES} and DLC in {P.INBOX_DLC} "
                      "(network share: updates_dlc/xbox360-content). Your files stay there."),
            Item("Install from USB drive", lambda: open_usb(app),
                 value=lambda: str(len(P.usb_drives())) if P.usb_drives() else "None",
                 hint="Finds title updates and DLC on a plugged-in USB drive and copies them into Xenia."),
            Item("Gamer profiles", lambda: app.push(GamerProfilesScreen(app)),
                 value=lambda: str(len(gamer.profiles())),
                 hint="Achievements, gamerscore, and profile backups."),
            Item("Xenia Netplay", lambda: app.push(NetplayScreen(app)),
                 value=lambda: (netplay.info() or {}).get("version", "Not installed"),
                 hint="Install, update or remove Xenia Netplay (online play, native Linux build)."),
            Item("Settings", header=True),
            Item("Xbox Live Arcade games", left=lambda: _cycle_arcade(-1), right=lambda: _cycle_arcade(1),
                 value=lambda: profiles.license_label(profiles.load(profiles.GLOBAL).arcade_license),
                 hint="Full game unlocks arcade titles that start as trials. Try All licenses if one still "
                      "says Trial. Applies to arcade games only; each game can override it."),
            Item("Back up saves before playing", left=lambda: _cycle_autobackup(-1),
                 right=lambda: _cycle_autobackup(1),
                 value=lambda: dict((v, l) for l, v in saves.AUTO_CHOICES).get(saves.auto_keep(), "Off"),
                 hint="Backs up a game's saves every time it starts, so a corrupted save is never final. "
                      "Older automatic backups are removed; ones you make yourself are kept."),
            Item("Settings for all games", lambda: app.push(ProfileScreen(app, profiles.GLOBAL, "All games")),
                 value=lambda: _count_label(len(profiles.all_settings(profiles.GLOBAL)), "changed"),
                 hint="Defaults applied to every game. A game's own settings win over these."),
            Item("Download latest patches", lambda: download_patches_task(app),
                 hint="Fetches xenia-canary/game-patches (and Netplay patches when Netplay is installed)."),
            Item("Update online data", lambda: online_data_task(app), value=_online_age,
                 hint="Compatibility ratings and the optimized-settings list. Refreshed weekly by itself."),
            Item("Rescan games", lambda: scan_task(app, force=True)),
            Item("Xenia status", lambda: app.push(StatusScreen(app))),
            Item("Check for updates", lambda: check_updates_task(app),
                 value=lambda: (f"v{app.update_available} available" if getattr(app, "update_available", None)
                                else f"v{__version__}"),
                 hint="Downloads the newest Xenia Manager from GitHub. Profiles and settings are kept."),
            Item("Language", left=lambda: _cycle_language(app, -1), right=lambda: _cycle_language(app, 1),
                 value=_language_value,
                 hint="Xenia Manager's language. Automatic follows the system language set in EmulationStation."),
            Item("What's new", lambda: app.push(WhatsNewScreen(app)),
                 hint="What changed in each version of Xenia Manager."),
            Item("Send to the developer", lambda: send_log(app), hint=SEND_HINT),
            Item("About & credits", lambda: app.push(AboutScreen(app))),
            Item("Exit", app.quit),
        ]
        from .. import updater
        if not updater.installed_by():
            # BUA or HippOS's Content Downloader installed it: uninstalled from there
            self.items.insert(len(self.items) - 1,
                              Item("Uninstall Xenia Manager", lambda: app.push(UninstallScreen(app))))


# ---------------------------------------------------------------------------
# Send to the developer: the logs become an issue on Xenia Manager's GitHub page
SEND_HINT = "Something wrong in Xenia Manager? Sends your logs. No account needed; you see everything first."


def send_log(app: App) -> None:
    from .. import report
    start: list[str] = []           # what the title starts with: a problem or a test

    def checked(ok: bool) -> None:
        if not ok:
            app.message("Not available yet", "Sending logs isn't set up yet. Please try again another day.")
            return
        app.dialog = Dialog(
            "Send to the developer",
            "This is for problems with Xenia Manager itself: installing, updating, title updates and DLC, "
            "settings, saves, the menus, or a game that doesn't start at all.\n"
            "A game that crashes, runs slowly or looks wrong is up to Xenia, and can't be fixed here.",
            [("Next", ask_kind), ("Cancel", None)])

    def ask_kind() -> None:
        app.dialog = Dialog(
            "What is it about?", "Tested something? Hearing that it works helps too.",
            [("Something is wrong", lambda: ask_title("")),
             ("I tested it: works", lambda: ask_title(report.TEST_OK)),
             ("I tested it: not right", lambda: ask_title(report.TEST_BAD))])

    def ask_title(kind: str) -> None:
        start.append(kind)
        app.ask_text("Title", "What did you test? A few words." if kind
                     else "A few words, for example: Title update won't install", got_title,
                     max_len=62, allowed=str.isprintable, extra=".,'-")

    def got_title(title: str) -> None:
        if not title.strip():
            app.message("Nothing was sent", "Give the log a short title.")
            return
        app.ask_text("What happened?", "What did you do, and in which game? You can leave this empty.",
                     lambda what: collect(title, what), max_len=500, allowed=str.isprintable, extra=".,'-")

    def collect(title: str, what: str) -> None:
        app.task("Collecting the logs", lambda rep: report.message(start[-1] + title.strip(), what, report.collect()),
                 lambda data: app.push(SendLogScreen(app, data)))

    app.task("Checking the connection", lambda rep: report.ready(), checked)


class SendLogScreen(Screen):
    """Everything that will be sent, to read before sending it."""
    footer = "Up / Down Scroll   L / R Page   A Send   B Cancel"

    def __init__(self, app: App, data: dict):
        super().__init__(app)
        from .. import report
        self.data = data
        self.text = report.preview(data)
        self.lines: list[str] = []
        self.width = 0
        self.page = 10

    def handle(self, action: str) -> None:
        from .core import ACCEPT, BACK, DOWN, LEFT, PAGE_DOWN, PAGE_UP, RIGHT, UP
        last = max(0, len(self.lines) - self.page)
        if action == BACK:
            self.app.pop()
        elif action == ACCEPT or (action == RIGHT and self.scroll >= last):
            self.app.confirm("Send this log?", "It becomes a public issue on GitHub, where anyone can read it.",
                             self._send, "Send")
        elif action in (UP, DOWN):
            self.scroll = min(last, max(0, self.scroll + (3 if action == DOWN else -3)))
        elif action in (LEFT, PAGE_UP, RIGHT, PAGE_DOWN):
            step = self.page - 1 if action in (RIGHT, PAGE_DOWN) else 1 - self.page
            self.scroll = min(last, max(0, self.scroll + step))

    def _send(self) -> None:
        from .. import report
        self.app.task("Sending the log", lambda rep: report.send(self.data), self._sent)

    def _sent(self, res: tuple) -> None:
        number, url = res
        self.app.pop()
        self.app.message("Sent", f"Thank you. Your log is issue #{number}:\n{url}")

    def _layout(self, width: int) -> None:
        """Break lines to the screen's width (the text is shown exactly as it is sent)."""
        font, self.width, self.lines = self.app.f_small, width, []
        for line in self.text.replace("\t", "    ").split("\n"):
            while line and font.size(line)[0] > width:
                lo, hi = 1, len(line)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if font.size(line[:mid])[0] <= width:
                        lo = mid
                    else:
                        hi = mid - 1
                space = line.rfind(" ", lo // 2, lo)
                cut = space + 1 if space > 0 else lo
                self.lines.append(line[:cut])
                line = line[cut:]
            self.lines.append(line)

    def draw_screen(self) -> None:
        from .core import ACCENT, DIM, TEXT
        app = self.app
        s = app.surf
        W, H = s.get_size()
        rh = app.row_h
        app._text(app.f_title, "This is everything that will be sent", TEXT, (40, int(rh * 0.6)), W - 80)
        app._text(app.f_small, "Logins, gamertags and addresses have been blanked. The issue is public.",
                  DIM, (42, int(rh * 1.85)), W - 80)
        if self.width != W - 100:
            self._layout(W - 100)
        lh = int(app.f_small.get_height() * 1.15) or 1
        top, bottom = int(rh * 2.9), int(rh * 1.2)
        self.page = max(3, (H - top - bottom) // lh)
        self.scroll = min(self.scroll, max(0, len(self.lines) - self.page))
        for i, line in enumerate(self.lines[self.scroll:self.scroll + self.page]):
            if line:
                s.blit(app.f_small.render(line, True, ACCENT if line.startswith("=====") else TEXT), (42, top + i * lh))
        end = min(len(self.lines), self.scroll + self.page)
        app._text(app.f_small, f"{end} / {len(self.lines)}", DIM, (42, H - int(rh * 0.85)))
        app._text(app.f_small, self.footer, DIM, (W - 40, H - int(rh * 0.85)), right=True)


# English names, for a language whose own name this system can't draw yet
_LANGUAGE_ENGLISH = {"zh-CN": "Chinese (Simplified)"}


def _game_file_label(g: library.Game) -> str:
    n = len(discs.of(g))
    if n:
        return f"Discs: {n}"
    return g.rom_name


def _language_name(code: str) -> str:
    from .. import i18n
    name = i18n.LANGUAGES.get(code, code)
    if fonts.has_cjk(name) and fonts.cjk_font() is None:
        return _LANGUAGE_ENGLISH.get(code, code)
    return name


def _language_value() -> str:
    from .. import i18n
    c = i18n.chosen()
    if c == "auto":
        return f"Automatic ({_language_name(i18n.current())})"
    return _language_name(c)


def _cycle_language(app: App, step: int) -> None:
    from .. import i18n
    vals = ["auto"] + list(i18n.LANGUAGES)
    cur = i18n.chosen()
    i18n.choose(vals[(vals.index(cur) + step) % len(vals)])
    ensure_language_font(app)


def ensure_language_font(app: App) -> None:
    """Chinese needs a CJK font. Use the system's; if it has none, fetch a
    small one once. Then reload the fonts for the chosen language."""
    from .. import i18n
    if i18n.current() not in i18n.CJK_LANGUAGES or not fonts.need_download():
        app._fonts()
        return

    def work(report):
        report(-1.0, "Downloading a font for Chinese (only once)")
        try:
            fonts.download()
            return None
        except Exception as e:
            log.warning("Chinese font download failed: %s", e)
            return str(e)

    def done(err) -> None:
        app._fonts()
        if err:
            app.message("No font for Chinese",
                        "This system has no font that can show Chinese, and downloading one "
                        "didn't work. Chinese text shows as boxes until it does: check the "
                        "network connection and choose the language again.\n\n" + err, error=True)
    app.task("Font for Chinese", work, done)


def font_in_background(app: App) -> None:
    """At start-up: fetch the Chinese font quietly if the language needs it."""
    from .. import i18n
    if i18n.current() not in i18n.CJK_LANGUAGES or not fonts.need_download():
        return
    import threading

    def run() -> None:
        try:
            fonts.download()
            app.fonts_dirty = True
        except Exception as e:
            log.warning("Chinese font download failed: %s", e)
    threading.Thread(target=run, daemon=True).start()


def _cycle_autobackup(step: int) -> None:
    vals = [v for _, v in saves.AUTO_CHOICES]
    cur = saves.auto_keep()
    idx = vals.index(cur) if cur in vals else 0
    saves.set_auto_keep(vals[(idx + step) % len(vals)])


def _cycle_arcade(step: int) -> None:
    g = profiles.load(profiles.GLOBAL)
    vals = [v for _, v in profiles.ARCADE_CHOICES]
    idx = vals.index(g.arcade_license) if g.arcade_license in vals else 0
    g.arcade_license = vals[(idx + step) % len(vals)]
    profiles.save(g)


def check_updates_task(app: App) -> None:
    from .. import updater

    def checked(res):
        cur, remote, newer = res
        if updater.managed_by_bua():
            if newer:
                app.message("Updates come from BUA", f"Xenia Manager {remote} is available (you have {cur}). "
                            "It was installed from Batocera Unofficial Add-ons: update it from BUA's Updater.")
            else:
                app.message("Updates come from BUA", f"You have the latest version ({cur}). "
                            "It was installed from Batocera Unofficial Add-ons: updates come from BUA's Updater.")
            return
        if newer:
            app.confirm("Update available", f"Xenia Manager {remote} is available (you have {cur}).\n"
                        "Your profiles and settings are kept.", lambda: run_update_task(app), "Update")
        else:
            app.confirm("Up to date", f"You have the latest version ({cur}).",
                        lambda: run_update_task(app), "Reinstall")
    app.task("Checking for updates", lambda report: updater.check(), checked)


def run_update_task(app: App) -> None:
    from .. import updater
    app.task("Updating Xenia Manager", lambda report: updater.update(), lambda out: app.message(
        "Updated", "Xenia Manager was updated. It will close now; open it again to use the new version.",
        then=app.quit))


def background_update_check(app: App) -> None:
    """Quietly check GitHub at startup so the home screen can show an update."""
    import threading

    def run() -> None:
        try:
            from .. import updater
            if not updater.managed_by_bua():      # BUA's Updater checks: no GitHub calls at start
                _, remote, newer = updater.check()
                if newer:
                    app.update_available = remote
                    app.toast(f"Update available: v{remote}")
        except Exception:
            pass  # offline is fine
        try:
            if onlinedata.stale():
                onlinedata.refresh()
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def _online_age() -> str:
    a = onlinedata.age()
    if a is None:
        return "Never"
    days = int(a // 86400)
    return "Today" if days == 0 else f"{days} day(s) ago"


def online_data_task(app: App) -> None:
    app.task("Updating online data", lambda report: onlinedata.refresh(report),
             lambda counts: app.message("Online data updated",
                                        f"{counts.get('compat-canary', 0)} compatibility ratings\n"
                                        f"{counts.get('compat-netplay', 0)} Netplay ratings\n"
                                        f"{counts.get('optimized-index', 0)} games with optimized settings"))


def _count_label(n: int, word: str) -> str:
    return f"{n} {word}" if n else "Default"


# ---------------------------------------------------------------------------
GAME_SORTS = [("Name", "name"), ("Recently played", "recent"), ("Most played", "most")]


class GameList(Screen):
    title = "Games"
    # kept while the app runs, so coming back to the list keeps them
    search: str = ""
    sort: str = "name"

    def build(self) -> None:
        app = self.app
        all_games = _games(app)
        games = sort_games(filter_games(all_games, GameList.search), GameList.sort)
        custom = {p.key for p in profiles.all_profiles() if not p.is_empty}
        self.subtitle = "Pick a game. Changes apply when you start it from EmulationStation."
        self.items = []
        if all_games:
            self.items.append(Item(
                "Search", self._search,
                value=lambda: f'"{GameList.search}"  ({len(games)} of {len(all_games)})' if GameList.search else "All games",
                options=self._clear_search,
                hint="Find games by name. X clears the search."))
            self.items.append(Item(
                "Sort by", left=lambda: self._sort(-1), right=lambda: self._sort(1),
                value=lambda: dict((v, l) for l, v in GAME_SORTS)[GameList.sort]))
            if games:
                self.items.append(Item("Games", header=True))
            elif GameList.search:
                self.items.append(Item(f'No games match "{GameList.search}"', enabled=False))
        for g in games:
            mark = "*  " if g.key in custom else ""
            self.items.append(Item(
                g.name, (lambda g=g: app.push(GameScreen(app, g))),
                value=(lambda g=g, m=mark: m + ("Arcade  " if g.is_arcade else "")
                       + (onlinedata.compat_label(g.title_id) if onlinedata.compat(g.title_id)
                          else (g.title_id or "no Title ID"))),
                hint=_game_file_label(g)
                     + f"  |  {g.title_id or 'no Title ID'}  |  {playtime.fmt_duration(playtime.get(g.key)['seconds'])}"
                     + ("   (* = custom profile)" if mark else ""),
                image=g.image if g.image and os.path.isfile(g.image) else None))
        if not all_games:
            self.items = [Item(f"No games found in {P.ROMS_DIR}", enabled=False),
                          Item("Rescan", lambda: scan_task(app, force=True))]

    def _search(self) -> None:
        def done(text: str) -> None:
            GameList.search = text.strip()
            self.app.refresh()
        self.app.ask_text("Search games", "Part of a game's name.", done, value=GameList.search,
                          max_len=30, allowed=lambda ch: ch.isprintable())

    def _clear_search(self) -> None:
        GameList.search = ""
        self.app.refresh()

    def _sort(self, step: int) -> None:
        vals = [v for _, v in GAME_SORTS]
        GameList.sort = vals[(vals.index(GameList.sort) + step) % len(vals)]
        self.app.refresh()


def filter_games(games: list, text: str) -> list:
    """Games whose name (or file name, or Title ID) has every word typed."""
    words = text.lower().split()
    if not words:
        return list(games)
    return [g for g in games
            if all(w in f"{g.name} {g.rom_name} {g.title_id or ''}".lower() for w in words)]


def sort_games(games: list, how: str) -> list:
    if how == "recent":
        return sorted(games, key=lambda g: (-playtime.get(g.key).get("last", 0), g.name.lower()))
    if how == "most":
        return sorted(games, key=lambda g: (-playtime.get(g.key).get("seconds", 0), g.name.lower()))
    return sorted(games, key=lambda g: g.name.lower())


# ---------------------------------------------------------------------------
class WhatsNewScreen(Screen):
    """What changed: the versions given, or every version when opened from About."""
    title = "What's new"
    footer = "A Read   B Back"

    def __init__(self, app: App, versions: Optional[list] = None):
        super().__init__(app)
        from .. import whatsnew
        self.versions = versions if versions is not None else whatsnew.entries()

    def build(self) -> None:
        self.subtitle = f"Xenia Manager {__version__}"
        self.items = []
        for v, lines in self.versions:
            self.items.append(Item(v, header=True))
            for ln in lines:
                ln = i18n.tr(ln)                 # whole line first, then split for the list
                head, _, rest = ln.partition(": ") if ": " in ln[:70] else (ln, "", "")
                self.items.append(Item(head.rstrip("."), (lambda v=v, ln=ln: self.app.message(v, ln)),
                                       hint=rest or ln))
        if not self.items:
            self.items.append(Item("No change notes found", enabled=False))


# ---------------------------------------------------------------------------
DISC_HELP = ("When the game asks for the next disc, Xenia Edge lists this game's discs to pick "
             "from with the controller. Xenia Canary and Netplay open a file picker instead: "
             "choose the next disc's file there.")


class GameScreen(Screen):
    def __init__(self, app: App, game: library.Game):
        super().__init__(app)
        self.game = game
        self.title = game.name
        if game.title_id and discs.of(game):
            try:                                  # Edge's in-game disc picker: list every disc
                discs.edge_add_discs(game.title_id, discs.of(game))
            except Exception as e:
                log.warning("discs: %s", e)

    def build(self) -> None:
        app, g = self.app, self.game
        tid = g.title_id
        prof = profiles.load(g.key)
        if prof.name != g.name or prof.rom != g.path:
            prof.name, prof.rom = g.name, g.path
            if not prof.is_empty:
                profiles.save(prof)
        kind = {"arcade": "Xbox Live Arcade", "demo": "Arcade demo", "god": "Games on Demand",
                "disc": "Disc image", "xex": "Extracted game"}.get(g.kind, "")
        self.subtitle = f"Title ID {tid or 'unknown'}  |  {kind + '  |  ' if kind else ''}{g.rom_name}"
        no_id = "This file's Title ID could not be read, so this isn't available."
        self.items = []
        if play.can_play():
            for key, label in play.builds(tid):
                self.items.append(Item(
                    f"Play with {label}", (lambda k=key: self._play(k)),
                    value=(lambda k=key: "Usual" if k == (play.emulator_for(g.path)
                                                          or profiles._system_default()) else ""),
                    hint=f"Starts {g.name} with {label} just this once, with this game's settings. "
                         "The Xenia build EmulationStation uses for it doesn't change."))
        disc_list = discs.of(g)
        if disc_list:
            self.items.append(Item(
                "Discs", lambda: app.message(f"Discs - {g.name}", "\n".join(
                    f"{d.label}: {d.path}" for d in disc_list) + "\n\n" + DISC_HELP),
                value=lambda: str(len(disc_list)),
                hint="Play asks which disc to start. Settings, patches, updates and saves are shared by all discs."))
        if g.is_arcade:
            self.items.append(Item(
                "Arcade license", left=lambda: self._cycle_license(-1), right=lambda: self._cycle_license(1),
                value=self._license_value,
                hint="Full game removes trial mode. Try All licenses if the game still says Trial."))
        if tid:
            tus = content.list_items(tid, xbox.TYPE_TU)
            dlc = content.list_items(tid, xbox.TYPE_DLC)
            active_tu = next((t.display_name for t in tus if t.enabled), "None")
            n_patch = sum(1 for s in prof.patches.values() for on in s.values() if on)
            self.items += [
                Item("Title updates", lambda: app.push(ContentScreen(app, g, xbox.TYPE_TU)),
                     value=lambda: active_tu if tus else "None installed"),
                Item("DLC", lambda: app.push(ContentScreen(app, g, xbox.TYPE_DLC)),
                     value=lambda: f"{sum(d.enabled for d in dlc)} of {len(dlc)} on" if dlc else "None installed"),
                Item("Patches", lambda: app.push(PatchScreen(app, g)), value=lambda: f"{n_patch} on"),
            ]
        else:
            self.items += [Item("Title updates", enabled=False, hint=no_id),
                           Item("DLC", enabled=False, hint=no_id),
                           Item("Patches", enabled=False, hint=no_id)]
        self.items.append(Item("Game settings", lambda: app.push(ProfileScreen(app, g.key, g.name, g.title_id, g)),
                               value=lambda: _count_label(len(profiles.all_settings(g.key, g.rom_name)), "changed")))
        if tid:
            self.items.append(Item("Saves", lambda: app.push(SavesScreen(app, g)),
                                   value=lambda: f"{len(saves.backups(tid))} backup(s)"))
            ach = gamer.achievements_for(tid)
            if ach:
                p0, a0 = ach[0]
                ach_val = f"{sum(a.earned for a in a0)} of {len(a0)}" + (f"  (+{len(ach) - 1} profiles)" if len(ach) > 1 else "")
            else:
                ach_val = "None yet"
            self.items.append(Item("Achievements", lambda: app.push(AchievementsScreen(app, g)),
                                   value=lambda: ach_val, enabled=bool(ach),
                                   hint="" if ach else "Achievements appear here after you play with a profile signed in."))
            shots = screenshots.for_game(tid)
            self.items.append(Item("Screenshots", lambda: app.push(ScreenshotsScreen(app, g)),
                                   value=lambda: str(len(shots)) if shots else "None yet",
                                   enabled=bool(shots),
                                   hint="" if shots else "Screenshots you take in Xenia show up here."))
        else:
            self.items.append(Item("Saves", enabled=False, hint=no_id))
        self.items.append(Item("Play time", value=lambda: playtime.summary(g.key),
                               options=lambda: app.confirm("Reset play time", f"Reset play time for {g.name}?",
                                                           lambda: playtime.reset(g.key), "Reset"),
                               hint="Counted when you play from EmulationStation.  X: reset"))
        if tid:
            c = onlinedata.compat(tid)
            state = c.get("state", "Unknown") if c else None
            self.items.append(Item(
                "Compatibility (Canary)", lambda: self._compat_info(c),
                value=lambda: state or ("Not listed" if onlinedata.age() is not None else "Update online data"),
                hint=onlinedata.STATE_HELP.get(state or "", "From the xenia-canary/game-compatibility tracker.")))
            nps = onlinedata.netplay_status(tid)
            if nps:
                self.items.append(Item("Netplay compatibility", value=lambda: nps,
                                       hint="From the Xenia Netplay compatibility list."))
        if P.detect_os() in ("batocera", "hippos"):
            choices = profiles.emulator_choices()
            if onlinedata.netplay_supported(tid) is False and profiles.get_game_emulator(g.rom_name) != "xenia-netplay":
                choices = [c for c in choices if c[1] != "xenia-netplay"]

            def current() -> Optional[str]:
                # the conf file is the truth: the choice may also be made in EmulationStation
                return profiles.get_game_emulator(g.rom_name)

            def cycle(step: int) -> None:
                cur = current()
                idx = next((i for i, c in enumerate(choices) if c[1] == cur), 0)
                new = choices[(idx + step) % len(choices)][1]
                profiles.set_game_emulator(g.rom_name, new)
                p = profiles.load(g.key)
                p.emulator, p.name, p.rom = new, g.name, g.path
                profiles.save(p)

            def label() -> str:
                cur = current()
                return next((c[0] for c in choices if c[1] == cur),
                            profiles.EMULATOR_LABELS.get(cur or "", cur or choices[0][0]))
            self.items.append(Item(
                "Xenia build", left=lambda: cycle(-1), right=lambda: cycle(1), value=label,
                hint="Which Xenia EmulationStation starts this game with."))
        if tid:
            self.items.append(Item(
                "Clear shader cache", self._clear_shaders,
                value=lambda: shadercache.label(shadercache.size(tid)),
                hint="Fixes many graphics glitches after a Xenia update or a graphics setting change. "
                     "The game takes longer to start for a while as shaders are rebuilt."))
        online_ok = onlinedata.netplay_supported(tid) is not False
        if netplay.installed() and P.detect_os() == "hippos" and online_ok and not play.can_play():
            # no system launcher found: start Netplay directly
            self.items.append(Item("Play with Xenia Netplay", lambda: app.run_external(lambda: netplay.launch(g.path)),
                                   hint="Starts this game in Xenia Netplay straight away."))
        if not prof.is_empty or profiles.all_settings(g.key, g.rom_name):
            self.items.append(Item("Reset this game's profile", lambda: app.confirm(
                "Reset profile", f"Remove all custom settings and patch choices for {g.name}?", self._reset)))

    def _clear_shaders(self) -> None:
        from .. import sharedcontent
        g = self.game
        if not shadercache.files(g.title_id):
            self.app.message("Shader cache", f"{g.name} has no shader cache yet; it's made the first "
                                             "time the game runs.")
            return
        busy = [b for b in ("xenia-edge", "xenia-canary", "xenia-netplay") if sharedcontent.running_check(b)]
        if busy:
            self.app.message("Close Xenia first", "Xenia is running and may be using this game's shaders. "
                                                  "Close it and try again.", error=True)
            return

        def go() -> None:
            n = shadercache.clear(g.title_id)
            self.app.toast(f"Shader cache cleared ({n} file{'s' if n != 1 else ''})")
        self.app.confirm("Clear shader cache?",
                         f"{g.name}'s compiled shaders ({shadercache.label(shadercache.size(g.title_id))}) are "
                         "deleted from every Xenia build. They're rebuilt as you play, so the game may "
                         "stutter at first.", go, "Clear")

    def _play(self, build: Optional[str] = None, rom: Optional[str] = None) -> None:
        app, g = self.app, self.game
        disc_list = discs.of(g)
        if rom is None and len(disc_list) > 1:
            app.push(ChoiceScreen(app, f"Which disc? - {g.name}", [
                (f"{d.label}  -  {d.rom_name}", (lambda d=d: self._play(build, d.path))) for d in disc_list]))
            return
        rom = rom or g.path
        profs = gamer.profiles()

        def go(xuid: Optional[str]) -> None:
            while isinstance(app.stack[-1], ChoiceScreen):
                app.pop()
            try:
                app.run_external(lambda: play.play(rom, xuid, build))
            except RuntimeError as e:
                app.message("Can't start the game", str(e), error=True)
            app.refresh()

        if len(profs) < 2:
            go(None)                       # nothing to choose: the automatic sign-in applies
            return
        current = autologin.target()
        options = [((("> " if p.xuid == current else "") + p.label
                     + ("  (Xbox Live)" if p.live_enabled else "")), (lambda x=p.xuid: go(x)))
                   for p in profs]
        options.append(("No profile", lambda: go("")))
        app.push(ChoiceScreen(app, f"Who's playing {g.name}?", options))

    def _compat_info(self, c) -> None:
        if not c:
            self.app.message("Compatibility", "This game isn't in the compatibility list yet, or online data "
                                              "hasn't been downloaded. Use Update online data on the home screen.")
            return
        st = c.get("state", "Unknown")
        self.app.message(f"Compatibility: {st}", f"{onlinedata.STATE_HELP.get(st, '')}\n\n"
                         f"Reported on the Xenia Canary tracker:\n{c.get('url', '')}")

    def _license_value(self) -> str:
        own = profiles.get_setting(self.game.key, profiles.LICENSE_KEY, self.game.rom_name,
                                   essync.game_build(self.game.rom_name))
        if own is not None:
            return profiles.license_label(own)
        glob = profiles.load(profiles.GLOBAL).arcade_license
        return f"{profiles.license_label(glob)} (all arcade games)" if glob is not None else "System default"

    def _cycle_license(self, step: int) -> None:
        g = self.game
        vals = [v for _, v in profiles.ARCADE_CHOICES]
        cur = profiles.get_setting(g.key, profiles.LICENSE_KEY, g.rom_name, essync.game_build(g.rom_name))
        idx = vals.index(cur) if cur in vals else 0
        new = vals[(idx + step) % len(vals)]
        profiles.set_setting(g.key, profiles.LICENSE_KEY, new, g.rom_name, name=g.name, rom_path=g.path)

    def _reset(self) -> None:
        if profiles.load(self.game.key).emulator:
            profiles.set_game_emulator(self.game.rom_name, None)
        profiles.clear_settings(self.game.key, self.game.rom_name)   # also EmulationStation's options
        profiles.delete(self.game.key)
        self.app.toast("Profile reset")


# ---------------------------------------------------------------------------
class ContentScreen(Screen):
    def __init__(self, app: App, game: library.Game, ctype: int):
        super().__init__(app)
        self.game, self.ctype = game, ctype
        self.kind = "title update" if ctype == xbox.TYPE_TU else "DLC"
        self.title = ("Title updates" if ctype == xbox.TYPE_TU else "DLC") + f" - {game.name}"

    def _match(self, path: Path) -> Optional[bool]:
        if self.ctype != xbox.TYPE_TU:
            return None
        if path not in self._matches:
            self._matches[path] = content.matches_game(path, self.game.path)
        return self._matches[path]

    def build(self) -> None:
        app, tid = self.app, self.game.title_id
        if not hasattr(self, "_matches"):
            self._matches: dict[Path, Optional[bool]] = {}
        items = content.list_items(tid, self.ctype)
        if self.ctype == xbox.TYPE_TU:
            # updates made for this exact game version first
            items.sort(key=lambda it: {True: 0, None: 1, False: 2}[self._match(it.path)])
        waiting = [(p, i) for p, i in content.inbox(tid) if i.content_type == self.ctype]
        self.subtitle = ("One update can be on at a time. Matches = made for your copy of the game."
                         if self.ctype == xbox.TYPE_TU
                         else "Turn DLC packs on or off.") + "  X: what's inside / remove"
        self.items = [Item("Installed", header=True)]
        for it in items:
            m = self._match(it.path)
            if self.ctype != xbox.TYPE_TU:
                hint = it.path.name
            elif m is True:
                hint = f"Made for your copy of the game.  ({it.path.name})"
            elif m is False:
                hint = ("Made for a different version of the game (another region or disc revision); "
                        f"Xenia will skip it.  ({it.path.name})")
            else:
                hint = f"Couldn't compare with your game file (e.g. Games on Demand or .zar).  ({it.path.name})"
            self.items.append(Item(
                it.display_name, (lambda it=it: self._toggle(it)),
                value=(lambda it=it, m=m: ("On" if it.enabled else "Off")
                       + ("" if self.ctype != xbox.TYPE_TU else
                          "  |  Matches" if m is True else "  |  Wrong version" if m is False else "  |  ?")),
                options=(lambda it=it: app.push(ChoiceScreen(app, it.display_name, [
                    ("What's inside", lambda it=it: (app.pop(), app.push(PackageScreen(app, it)))),
                    ("Remove", lambda it=it: (app.pop(), app.confirm(
                        "Remove", f"Delete {it.display_name}?",
                        lambda: (content.remove(it), app.toast("Removed"))))),
                ]))),
                hint=hint))
        if not items:
            self.items.append(Item(f"No {self.kind} installed yet", enabled=False))
        wrong = [it for it in items if self.ctype == xbox.TYPE_TU and self._match(it.path) is False]
        if wrong:
            self.items.append(Item(
                f"Delete updates that don't match ({len(wrong)})",
                lambda: self._delete_wrong(wrong),
                hint="Removes title updates made for a different version of your game. "
                     "Ones that match, or can't be checked, are kept."))
        self.items += [
            Item("Add", header=True),
            Item("From drop folder", lambda: self._from_inbox(waiting), value=lambda: str(len(waiting)),
                 hint=f"Files waiting in {P.INBOX_DIR}"),
            Item("From USB drive", lambda: open_usb(app, self.game.title_id),
                 hint=f"Finds this game's {self.kind} on a plugged-in USB drive."),
            Item("Browse for a file...", lambda: app.push(FileBrowser(app, P.USERDATA, self._install_file)),
                 hint="Pick a package from your drive or a USB stick."),
        ]

    def _delete_wrong(self, wrong: list) -> None:
        names = "\n".join(f"- {it.display_name}" for it in wrong[:8]) + ("\n..." if len(wrong) > 8 else "")

        def go() -> None:
            for it in wrong:
                content.remove(it)
                self._matches.pop(it.path, None)
            self.app.toast(f"Deleted {len(wrong)} update{'s' if len(wrong) != 1 else ''}")
        self.app.confirm("Delete updates that don't match",
                         f"These were made for a different version of {self.game.name} "
                         f"and will be deleted:\n{names}", go, "Delete")

    def _toggle(self, it: content.ContentItem) -> None:
        if not it.enabled and self._match(it.path) is False:
            self.app.confirm("Different game version",
                             f"{it.display_name} was made for a different version of this game "
                             "(another region or disc revision). Xenia will skip it unless "
                             "'allow incompatible title update' is on. Turn it on anyway?",
                             lambda: content.set_enabled(it, True), "Turn on")
            return
        content.set_enabled(it, not it.enabled)

    def _from_inbox(self, waiting) -> None:
        if not waiting:
            self.app.message("Drop folder is empty",
                             f"Copy {self.kind} files for this game into {P.INBOX_DIR}, then come back.")
            return
        install_many(self.app, [p for p, _ in waiting], link=True)

    def _install_file(self, path: Path) -> None:
        info = xbox.read_stfs(path)
        if info and info.title_id != self.game.title_id:
            self.app.confirm("Different game",
                             f"This package belongs to {_game_name(self.app, info.title_id)} "
                             f"({info.title_id}). Install it anyway?",
                             lambda: install_many(self.app, [path], move=False), "Install")
            return
        install_many(self.app, [path], move=False)


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


class PackageScreen(Screen):
    """The files in a DLC or title update."""

    def __init__(self, app: App, item: content.ContentItem):
        super().__init__(app)
        self.item = item
        self.title = f"What's inside - {item.display_name}"

    def build(self) -> None:
        self.items = []
        try:
            files = content.package_files(self.item.path)
        except (OSError, ValueError) as e:
            self.subtitle = ""
            self.items.append(Item("Couldn't read this package", enabled=False, hint=str(e)))
            return
        n_files = sum(1 for _, size in files if size >= 0)
        total = sum(size for _, size in files if size > 0)
        self.subtitle = f"{n_files} files, {_size(total)}  |  {self.item.path.name}"
        for name, size in files:
            depth = name.rstrip("/").count("/")
            label = "    " * depth + name.rstrip("/").rsplit("/", 1)[-1] + ("/" if size < 0 else "")
            self.items.append(Item(label, value=(lambda size=size: "" if size < 0 else _size(size)), hint=name))
        if not files:
            self.items.append(Item("This package is empty", enabled=False))


def _game_for(app: App, title_id: str) -> Optional[library.Game]:
    return next((g for g in _games(app) if g.title_id == title_id), None)


def install_many(app: App, paths: list[Path], move: bool = False, link: bool = False) -> None:
    def work(report):
        done = []
        for n, p in enumerate(paths):
            report(n / len(paths), f"Installing {p.name}")
            info = xbox.read_stfs(p)
            game = _game_for(app, info.title_id) if info else None
            done.append(content.install(
                p, move=move, progress=lambda d, t, n=n: report((n + d / max(1, t)) / len(paths), f"Copying {p.name}"),
                game_path=game.path if game else None, link=link))
        return done

    def finished(items):
        names = "\n".join(f"- {i.display_name}" + ("" if i.enabled else "  (installed switched off: "
                                                     "made for a different version of your game)")
                          for i in items[:8])
        app.message("Installed", names + ("\n..." if len(items) > 8 else ""))
    app.task("Installing content", work, finished)


def open_usb(app: App, title_id: Optional[str] = None) -> None:
    """Pick a USB drive (if there's more than one), look for packages on it."""
    drives = P.usb_drives()
    if not drives:
        app.message("No USB drive found", "Plug in a USB drive with title updates or DLC on it, "
                                          "then try again.")
        return

    def scan(drive: tuple[str, Path]) -> None:
        if isinstance(app.stack[-1], ChoiceScreen):
            app.pop()
        app.task(f"Looking on {drive[0]}",
                 lambda report: content.usb_packages(drive[1], title_id),
                 lambda found: app.push(InboxScreen(app, drive, found, title_id)))
    if len(drives) == 1:
        scan(drives[0])
    else:
        app.push(ChoiceScreen(app, "Which USB drive?", [(n, (lambda d=(n, p): scan(d))) for n, p in drives]))


# ---------------------------------------------------------------------------
class InboxScreen(Screen):
    """Packages waiting in the drop folder, or found on a USB drive."""
    title = "Drop folder"

    def __init__(self, app: App, drive: Optional[tuple[str, Path]] = None,
                 found: Optional[list] = None, title_id: Optional[str] = None):
        super().__init__(app)
        self.drive, self.found, self.title_id = drive, found, title_id
        if drive:
            self.title = f"USB: {drive[0]}"

    def build(self) -> None:
        app = self.app
        usb = self.drive is not None
        if usb:
            waiting = [(p, i) for p, i in (self.found or []) if p.exists()]
            self.subtitle = f"{self.drive[1]}  -  copied into Xenia; the drive is left as it is"
        else:
            waiting = content.inbox(self.title_id)
            self.subtitle = f"{P.INBOX_DIR}  -  your files stay here; installing links them into Xenia"
        link = not usb
        self.items = []
        if waiting:
            self.items.append(Item(f"Install all ({len(waiting)})",
                                   lambda: install_many(app, [p for p, _ in waiting], link=link)))
            self.items.append(Item("Packages", header=True))
        for p, info in waiting:
            kind = "Update" if info.content_type == xbox.TYPE_TU else "DLC"
            note = ""
            if info.content_type == xbox.TYPE_TU:
                game = _game_for(app, info.title_id)
                m = content.matches_game(p, game.path) if game else None
                note = "  |  matches" if m is True else "  |  wrong version" if m is False else ""
            self.items.append(Item(
                info.display_name or p.name, (lambda p=p: install_many(app, [p], link=link)),
                value=(lambda k=kind, t=info.title_id, note=note: f"{k}  |  {_game_name(app, t)}{note}"),
                hint=str(p)))
        if not waiting and usb:
            self.items.append(Item("No title updates or DLC found on this drive", enabled=False,
                                   hint="Packages are looked for up to 6 folders deep."))
        if not waiting and not usb:
            self.items.append(Item("Nothing waiting", enabled=False,
                                   hint=f"Put title updates in {P.INBOX_UPDATES} and DLC in {P.INBOX_DLC}"))


# ---------------------------------------------------------------------------
class ScreenshotsScreen(Screen):
    footer = "A View   X Delete   B Back"

    def __init__(self, app: App, game: library.Game):
        super().__init__(app)
        self.game = game
        self.title = f"Screenshots - {game.name}"

    def build(self) -> None:
        self.shots = screenshots.for_game(self.game.title_id)
        self.subtitle = "Pictures taken in Xenia while playing. Newest first."
        self.items = []
        for n, sh in enumerate(self.shots):
            self.items.append(Item(
                sh.label, (lambda n=n: self.app.push(ImageViewer(self.app, self.shots, n, self._delete))),
                value=(lambda sh=sh: sh.build), image=str(sh.path),
                options=(lambda sh=sh: self._delete(sh)), hint=str(sh.path)))
        if not self.shots:
            self.items.append(Item("No screenshots for this game", enabled=False))

    def _delete(self, sh: screenshots.Shot, then: Optional[Callable] = None) -> None:
        def go() -> None:
            screenshots.delete(sh)
            self.app.images.pop(str(sh.path), None)
            self.app.toast("Deleted")
            if then:
                then()
        self.app.confirm("Delete screenshot", f"Delete the screenshot from {sh.label}?", go, "Delete")


class ImageViewer(Screen):
    """One picture, as large as the screen allows. Left/Right: previous/next."""
    footer = "<  >  Previous / next   X Delete   B Back"

    def __init__(self, app: App, shots: list, index: int, on_delete: Callable):
        super().__init__(app)
        self.shots, self.index, self.on_delete = list(shots), index, on_delete

    def build(self) -> None:
        self.items = []

    def handle(self, action: str) -> None:
        from .core import BACK, LEFT, OPTIONS, RIGHT, UP, DOWN, PAGE_UP, PAGE_DOWN
        if not self.shots or action == BACK:
            self.app.pop()
        elif action in (LEFT, UP, PAGE_UP):
            self.index = (self.index - 1) % len(self.shots)
        elif action in (RIGHT, DOWN, PAGE_DOWN):
            self.index = (self.index + 1) % len(self.shots)
        elif action == OPTIONS:
            self.on_delete(self.shots[self.index], self._removed)

    def _removed(self) -> None:
        self.shots.pop(self.index)
        if not self.shots:
            self.app.pop()
            return
        self.index %= len(self.shots)

    def draw_screen(self) -> None:
        from .core import DIM, TEXT
        app = self.app
        s = app.surf
        W, H = s.get_size()
        rh = app.row_h
        s.fill((0, 0, 0))
        if not self.shots:
            return
        sh = self.shots[self.index]
        img = app._image(str(sh.path))
        top, bottom = int(rh * 0.3), int(rh * 1.3)
        if img:
            iw, ih = img.get_size()
            k = min((W - 40) / iw, (H - top - bottom) / ih)
            scaled = pygame.transform.smoothscale(img, (max(1, int(iw * k)), max(1, int(ih * k))))
            s.blit(scaled, ((W - scaled.get_width()) // 2, top + (H - top - bottom - scaled.get_height()) // 2))
        else:
            app._text(app.f_row, "This picture can't be opened", DIM, (40, H // 2))
        app._text(app.f_small, f"{sh.label}  |  {sh.build}  |  {self.index + 1} / {len(self.shots)}",
                  TEXT, (40, H - int(rh * 0.95)), W // 2)
        app._text(app.f_small, self.footer, DIM, (W - 40, H - int(rh * 0.95)), right=True)


# ---------------------------------------------------------------------------
class PatchScreen(Screen):
    footer = "A On/Off   X Values   B Back"

    def __init__(self, app: App, game: library.Game):
        super().__init__(app)
        self.game = game
        self.title = f"Patches - {game.name}"

    def build(self) -> None:
        app, g = self.app, self.game
        files = patches.files_for(g.title_id)
        prof = profiles.load(g.key)
        self.subtitle = "Turn patches on or off. They're applied when the game starts (Xenia Canary / Edge)."
        self.items = []
        for pf in files:
            self.items.append(Item("Your patches" if pf.is_user else (pf.title_name or pf.path.name),
                                   header=True))
            for p in pf.patches:
                edited = bool(prof.patch_values.get(pf.path.name, {}).get(p.name))
                self.items.append(Item(
                    p.name + ("  *" if edited else ""), (lambda pf=pf, p=p: self._toggle(pf, p)),
                    value=(lambda pf=pf, p=p: "On" if self._state(pf, p) else "Off"),
                    options=(lambda pf=pf, p=p: app.push(PatchDetailScreen(app, g, pf.path, p.name))),
                    hint=(p.desc or "") + (f"  (by {p.author})" if p.author else "")
                    + ("  * values changed" if edited else "")))
        if not files:
            self.items.append(Item("No patches found for this game", enabled=False))
        self.items.append(Item("Tools", header=True))
        hashes = patches.game_hashes(g.title_id)
        self.items.append(Item(
            "Add your own patch", self._add, enabled=bool(hashes),
            hint="Write your own values into the game's memory. Needs the address and value, "
                 "e.g. from a patch shared online." if hashes else
                 "Needs a community patch file for this game first: Xenia matches patches by the "
                 "game's hash, which comes from that file. Try Download latest patches."))
        if any(any(s.values()) for s in prof.patches.values()):
            self.items.append(Item("Turn all patches off", self._all_off))
        self.items.append(Item("Download latest patches", lambda: download_patches_task(app),
                               hint="Your changed values and your own patches are kept."))

    def _state(self, pf: patches.PatchFile, p: patches.Patch) -> bool:
        sel = profiles.load(self.game.key).patches.get(pf.path.name, {})
        return sel.get(p.name, False)

    def _toggle(self, pf: patches.PatchFile, p: patches.Patch) -> None:
        set_patch_on(self.game, pf, p.name, not self._state(pf, p))

    def _all_off(self) -> None:
        prof = profiles.load(self.game.key)
        prof.patches = {f: {n: False for n in s} for f, s in prof.patches.items()}
        profiles.save(prof)

    def _add(self) -> None:
        g = self.game

        def named(name: str) -> None:
            name = name.strip()
            if not name:
                return
            if any(p.name == name for pf in patches.files_for(g.title_id) if pf.is_user for p in pf.patches):
                self.app.message("Name in use", f"There's already a patch called {name}.", error=True)
                return
            ask_command(self.app, f"New patch: {name}", lambda ctype, addr, val: made(name, ctype, addr, val))

        def made(name: str, ctype: str, addr: str, val: str) -> None:
            path = patches.add_user_patch(g.title_id, g.name, name, ctype, addr, val)
            pf = patches.parse(path)
            set_patch_on(g, pf, name, True)
            self.app.toast("Patch added and turned on")
        self.app.ask_text("Add your own patch", "A name for the patch.", named, max_len=30,
                          allowed=lambda ch: ch.isalnum() or ch in " -_()+.")


def set_patch_on(game: library.Game, pf: patches.PatchFile, name: str, on: bool) -> None:
    prof = profiles.load(game.key)
    sel = {q.name: prof.patches.get(pf.path.name, {}).get(q.name, False) for q in pf.patches}
    sel[name] = on
    prof.patches[pf.path.name] = sel
    prof.name, prof.rom = game.name, game.path
    profiles.save(prof)


_HEX_KEYS = lambda ch: ch in "0123456789abcdefABCDEFxX"  # noqa: E731


def ask_command(app: App, title: str, done: Callable[[str, str, str], Any],
                ctype: Optional[str] = None, address: Optional[str] = None) -> None:
    """Ask for a value type, an address and a value, then call done(type, address, value)."""
    if ctype is None:
        app.push(ChoiceScreen(app, "What kind of value?", [
            (f"{t}  -  {patches.TYPE_HELP[t]}", (lambda t=t: (app.pop(), ask_command(app, title, done, t))))
            for t in patches.TYPES]))
        return
    if address is None:
        def got_addr(text: str) -> None:
            try:
                addr = patches.format_address(text)
            except ValueError as e:
                app.message("Address", str(e), error=True)
                return
            ask_command(app, title, done, ctype, addr)
        app.ask_text(title, "Address in memory, in hex (e.g. 82000000).", got_addr, max_len=10,
                     allowed=_HEX_KEYS)
        return

    def got_value(text: str) -> None:
        try:
            patches.format_value(ctype, text)
        except ValueError as e:
            app.message("Value", str(e), error=True)
            return
        try:
            done(ctype, address, text)
        except ValueError as e:
            app.message("Couldn't add it", str(e), error=True)
    ask_value(app, title, ctype, "", got_value)


def ask_value(app: App, title: str, ctype: str, current: str, done: Callable[[str], Any]) -> None:
    if ctype in patches.INT_TYPES or ctype == "array":
        allowed, extra, n = _HEX_KEYS, "", 66 if ctype == "array" else 18
    elif ctype in patches.FLOAT_TYPES:
        allowed, extra, n = (lambda ch: ch in "0123456789.-eE"), ".-", 24
    else:
        allowed, extra, n = (lambda ch: ch.isprintable()), ".,-!?'", 60
    app.ask_text(title, f"{ctype}: {patches.TYPE_HELP[ctype]}", done, value=current,
                 max_len=max(n, len(current)),
                 allowed=allowed, extra=extra)


class PatchDetailScreen(Screen):
    """One patch: what it changes, and the values to change it to."""
    footer = "A Change   X Put back / remove   B Back"

    def __init__(self, app: App, game: library.Game, path: Path, name: str):
        super().__init__(app)
        self.game, self.path, self.name = game, path, name
        self.title = name

    def _patch(self) -> tuple[Optional[patches.PatchFile], Optional[patches.Patch]]:
        try:
            pf = patches.parse(self.path)
        except OSError:
            return None, None
        return pf, next((p for p in pf.patches if p.name == self.name), None)

    def _edits(self) -> dict[str, str]:
        return profiles.load(self.game.key).patch_values.get(self.path.name, {}).get(self.name, {})

    def build(self) -> None:
        app = self.app
        pf, p = self._patch()
        self.items = []
        if p is None:
            self.subtitle = ""
            self.items.append(Item("This patch is gone", enabled=False))
            return
        own = pf.is_user
        self.subtitle = (p.desc or "") + (f"  (by {p.author})" if p.author and not own else "")
        self.items.append(Item("Patch", lambda: set_patch_on(self.game, pf, p.name, not self._on(pf)),
                               value=lambda: "On" if self._on(pf) else "Off"))
        self.items.append(Item("Values", header=True))
        edits = self._edits()
        for n, c in enumerate(p.commands):
            changed = None if own else edits.get(c.key)
            shown = c.shown if changed is None else patches._unquote(changed)
            if own:
                hint = "Your patch.  X: remove this value"
            elif changed is not None:
                hint = f"Changed. The patch's own value is {c.shown}.  X: put it back"
            else:
                hint = "The patch's own value."
            self.items.append(Item(
                f"{c.type} at {c.address}" + ("  *" if changed is not None else ""),
                (lambda n=n, c=c, shown=shown: self._change(n, c, shown)),
                value=(lambda shown=shown: shown), hint=hint,
                options=(lambda n=n, c=c: self._remove(n) if own else self._put_back(c))))
        if not p.commands:
            self.items.append(Item("Nothing in this patch yet", enabled=False))
        self.items.append(Item("Tools", header=True))
        if own:
            self.items.append(Item("Add a value", lambda: ask_command(
                app, f"Add to {p.name}",
                lambda ctype, addr, val: (patches.add_user_command(self.path, p.name, ctype, addr, val),
                                          app.toast("Added")))))
            self.items.append(Item("Delete this patch", lambda: app.confirm(
                "Delete patch", f"Delete your patch {p.name}?", self._delete, "Delete")))
        elif edits:
            self.items.append(Item("Put back all of the patch's own values", self._put_back_all))

    def _on(self, pf: patches.PatchFile) -> bool:
        return profiles.load(self.game.key).patches.get(pf.path.name, {}).get(self.name, False)

    def _change(self, n: int, c: patches.Command, shown: str) -> None:
        def done(text: str) -> None:
            try:
                literal = patches.format_value(c.type, text)
            except ValueError as e:
                self.app.message("Value", str(e), error=True)
                return
            if self._patch()[0].is_user:
                patches.set_user_value(self.path, self.name, n, literal)
            else:
                prof = profiles.load(self.game.key)
                vals = prof.patch_values.setdefault(self.path.name, {}).setdefault(self.name, {})
                try:
                    own_value = patches.format_value(c.type, c.shown)
                except ValueError:
                    own_value = c.value
                if literal == own_value:
                    vals.pop(c.key, None)          # back to the patch's own value
                else:
                    vals[c.key] = literal
                profiles.save(prof)
            self.app.toast("Saved")
        ask_value(self.app, f"{c.type} at {c.address}", c.type, shown, done)

    def _put_back(self, c: patches.Command) -> None:
        prof = profiles.load(self.game.key)
        vals = prof.patch_values.get(self.path.name, {}).get(self.name, {})
        if c.key in vals:
            vals.pop(c.key)
            profiles.save(prof)
            self.app.toast("Put back")
            self.app.refresh()

    def _put_back_all(self) -> None:
        prof = profiles.load(self.game.key)
        # the empty entry stays: it makes the next launch copy the file fresh
        prof.patch_values.setdefault(self.path.name, {})[self.name] = {}
        profiles.save(prof)
        self.app.toast("Put back")

    def _remove(self, n: int) -> None:
        def go() -> None:
            patches.remove_user_command(self.path, self.name, n)
            self.app.toast("Removed")
        self.app.confirm("Remove value", "Remove this value from your patch?", go, "Remove")

    def _delete(self) -> None:
        patches.remove_user_patch(self.path, self.name)
        prof = profiles.load(self.game.key)
        prof.patches.get(self.path.name, {}).pop(self.name, None)
        profiles.save(prof)
        self.app.pop()


# ---------------------------------------------------------------------------
def _fmt(v: Any) -> str:
    if isinstance(v, bool):
        return "On" if v else "Off"
    return str(v)


class ProfileScreen(Screen):
    def __init__(self, app: App, key: str, label: str, title_id: Optional[str] = None,
                 game: Optional[library.Game] = None):
        super().__init__(app)
        self.key = key
        self.title_id = title_id
        self.game = game
        self.rom_name = game.rom_name if game else None
        self.title = f"Settings - {label}"

    @property
    def build_key(self) -> Optional[str]:
        return essync.game_build(self.rom_name) if self.game else None

    def build(self) -> None:
        prof = profiles.load(self.key)
        self.subtitle = ("Left/Right to change, X to reset. * = also in EmulationStation's "
                         "Advanced options (ES shows changes after it restarts).")
        self.items = []
        for section, settings in profiles.sectioned():
            if section.startswith("Online play") and self.key != profiles.GLOBAL \
                    and onlinedata.netplay_supported(self.title_id) is False:
                continue                         # Xenia Netplay doesn't list this game
            shown = [s for s in settings
                     if not (s.key in profiles.MAIN_SCREEN_ONLY and self.key == profiles.GLOBAL)]
            if shown:
                self.items.append(Item(section, header=True))
            for s in shown:
                options: list[tuple[str, Any]] = [("Default", None)]
                options += [("On", True), ("Off", False)] if s.kind == "bool" else s.choices
                shared = essync.is_shared(s.key) and (self.game is not None or self.key == profiles.GLOBAL)
                self.items.append(Item(
                    ("* " if shared else "") + s.label,
                    left=(lambda s=s, o=options: self._cycle(s, o, -1)),
                    right=(lambda s=s, o=options: self._cycle(s, o, 1)),
                    value=(lambda s=s, o=options: self._label(s, o)),
                    options=(lambda s=s: self._set(s.key, None)),
                    hint=s.help))
        if self.title_id:
            avail = onlinedata.has_optimized(self.title_id)
            self.items.insert(0, Item(
                "Apply community optimized settings", self._optimized,
                value=lambda: "Available" if avail else ("Not listed" if onlinedata.age() is not None else "Check"),
                hint="Recommended settings for this game from the community optimized-settings list."))
        n_raw = len([k for k in prof.settings if k not in {s.key for s in profiles.CATALOG}])
        self.items.append(Item("More settings...", lambda: self.app.push(RawSettingsScreen(self.app, self.key, self.game)),
                               value=lambda: _count_label(n_raw, "changed"),
                               hint="Every option from Xenia's own config file."))
        if profiles.all_settings(self.key, self.rom_name):
            self.items.append(Item("Reset all settings", lambda: self.app.confirm(
                "Reset", "Put every setting back to default?\n(This also clears the matching "
                         "EmulationStation Advanced options.)", self._reset_all)))

    def _optimized(self) -> None:
        tid = self.title_id

        def done(settings: dict) -> None:
            usable = {k: v for k, v in settings.items() if k not in profiles.PROTECTED}
            if not usable:
                self.app.message("Nothing to apply", "The optimized settings for this game are empty.")
                return
            lines = "\n".join(f"{k} = {_fmt(v)}" for k, v in list(usable.items())[:10])
            more = f"\n...and {len(usable) - 10} more" if len(usable) > 10 else ""

            def apply() -> None:
                for k, v in usable.items():
                    self._set(k, v)
                self.app.toast(f"Applied {len(usable)} setting(s)")
            self.app.confirm("Optimized settings", f"Add these to this game's settings?\n{lines}{more}", apply, "Apply")

        self.app.task("Fetching optimized settings", lambda report: onlinedata.optimized_settings(tid), done)

    def _get(self, dotted: str) -> Any:
        return profiles.get_setting(self.key, dotted, self.rom_name, self.build_key)

    def _label(self, s: profiles.Setting, options) -> str:
        cur = self._get(s.key)
        for lbl, val in options:
            if val is not None and val == cur and type(val) is type(cur):
                return lbl
        return "Default" if cur is None else _fmt(cur)

    def _cycle(self, s: profiles.Setting, options, step: int) -> None:
        cur = self._get(s.key)
        idx = 0
        for i, (_, val) in enumerate(options):
            if val is not None and val == cur and type(val) is type(cur):
                idx = i
        self._set(s.key, options[(idx + step) % len(options)][1])

    def _set(self, dotted: str, value: Any) -> None:
        g = self.game
        profiles.set_setting(self.key, dotted, value, self.rom_name,
                             name=g.name if g else "", rom_path=g.path if g else None)

    def _reset_all(self) -> None:
        profiles.clear_settings(self.key, self.rom_name)


class RawSettingsScreen(Screen):
    title = "More settings"

    def __init__(self, app: App, key: str, game: Optional[library.Game] = None):
        super().__init__(app)
        self.key = key
        self.game = game
        self.rom_name = game.rom_name if game else None

    def _get(self, dotted: str) -> Any:
        build = essync.game_build(self.rom_name) if self.game else None
        return profiles.get_setting(self.key, dotted, self.rom_name, build)

    def _put(self, dotted: str, value: Any) -> None:
        g = self.game
        profiles.set_setting(self.key, dotted, value, self.rom_name,
                             name=g.name if g else "", rom_path=g.path if g else None)

    def _reference(self) -> tuple[Optional[P.Variant], dict]:
        for v in P.variants():
            if v.toml.is_file():
                try:
                    return v, tomlio.load(v.toml)
                except Exception:
                    continue
        return None, {}

    def build(self) -> None:
        v, data = self._reference()
        self.items = []
        if v is None:
            self.subtitle = ""
            self.items.append(Item("Start any Xbox 360 game once so Xenia creates its config file.", enabled=False))
            return
        self.subtitle = f"From {v.label}'s config. Left/Right to change, X to reset.  * = changed"
        overrides = profiles.all_settings(self.key, self.rom_name)
        section = None
        for dotted, base in sorted(tomlio.flatten(data).items()):
            if dotted in profiles.PROTECTED or not isinstance(base, (bool, int, float)):
                continue
            sec = dotted.rsplit(".", 1)[0]
            if sec != section:
                section = sec
                self.items.append(Item(sec, header=True))
            name = dotted.rsplit(".", 1)[1]
            self.items.append(Item(
                ("* " if dotted in overrides else "") + name,
                left=(lambda d=dotted, b=base: self._step(d, b, -1)),
                right=(lambda d=dotted, b=base: self._step(d, b, 1)),
                value=(lambda d=dotted, b=base: _fmt(v if (v := self._get(d)) is not None else b)),
                options=(lambda d=dotted: self._reset(d)), hint=dotted))

    def _step(self, dotted: str, base: Any, step: int) -> None:
        cur = self._get(dotted)
        cur = base if cur is None else cur
        if isinstance(base, bool):
            new: Any = not bool(cur)
        elif isinstance(base, int):
            new = int(cur) + step
        else:
            new = round(float(cur) + 0.1 * step, 3)
        self._put(dotted, None if (new == base and type(new) is type(base)) else new)

    def _reset(self, dotted: str) -> None:
        self._put(dotted, None)


# ---------------------------------------------------------------------------
class SavesScreen(Screen):
    def __init__(self, app: App, game: library.Game):
        super().__init__(app)
        self.game = game
        self.title = f"Saves - {game.name}"

    def build(self) -> None:
        app, g = self.app, self.game
        tid = g.title_id
        dirs = saves.save_dirs(tid)
        self.subtitle = (f"Saves found in {len(dirs)} folder(s)" if dirs else "No saves yet") + "  |  X on a backup: delete"
        self.items = [
            Item("Back up now", self._backup, enabled=bool(dirs)),
            Item("Export saves...", lambda: app.push(ChoiceScreen(
                app, "Export to", [(lbl, (lambda d=d: self._export(d))) for lbl, d in saves.export_destinations()])),
                enabled=bool(dirs), hint="Makes a zip you can copy to another machine."),
            Item("Restore from a zip file...", lambda: app.push(FileBrowser(app, P.EXPORT_DIR if P.EXPORT_DIR.is_dir()
                                                                             else P.USERDATA, self._restore_file))),
            Item("Backups", header=True),
        ]
        bks = saves.backups(tid)
        for b in bks:
            self.items.append(Item(
                b.label, (lambda b=b: app.confirm("Restore", f"Replace current saves with this backup?\n{b.label}\n"
                                                             "Your current saves are backed up first.",
                                                  lambda: self._restore(b.path), "Restore")),
                options=(lambda b=b: app.confirm("Delete backup", b.label,
                                                 lambda: (b.path.unlink(), app.toast("Deleted")), "Delete")),
                hint=str(b.path)))
        if not bks:
            self.items.append(Item("No backups yet", enabled=False))

    def _backup(self) -> None:
        p = saves.backup(self.game.title_id)
        self.app.toast(f"Saved {p.name}")

    def _export(self, dest: Path) -> None:
        p = saves.export(self.game.title_id, dest, self.game.name)
        self.app.pop()
        self.app.message("Exported", str(p))

    def _restore(self, path: Path) -> None:
        n = saves.restore(path, self.game.title_id)
        self.app.message("Restored", f"{n} file(s) restored.")

    def _restore_file(self, path: Path) -> None:
        self.app.confirm("Restore", f"Restore saves from {path.name}?\nYour current saves are backed up first.",
                         lambda: self._restore(path), "Restore")


# ---------------------------------------------------------------------------
class ChoiceScreen(Screen):
    def __init__(self, app: App, title: str, choices: list[tuple[str, Callable]]):
        super().__init__(app)
        self.title = title
        self.choices = choices

    def build(self) -> None:
        self.items = [Item(lbl, fn) for lbl, fn in self.choices]


class FileBrowser(Screen):
    footer = "A Open/Pick   B Back"

    def __init__(self, app: App, start: Path, on_pick: Callable[[Path], None]):
        super().__init__(app)
        self.cwd = start if start.is_dir() else P.USERDATA
        self.on_pick = on_pick
        self.title = "Choose a file"

    def build(self) -> None:
        self.subtitle = str(self.cwd)
        self.items = []
        if self.cwd.parent != self.cwd:
            self.items.append(Item(".. (up)", lambda: self._go(self.cwd.parent)))
        roots = [Path("/userdata"), Path("/media")]
        for r in roots:
            if r.is_dir() and r != self.cwd and not str(self.cwd).startswith(str(r) + "/"):
                self.items.append(Item(f"[{r}]", (lambda r=r: self._go(r))))
        try:
            entries = sorted(self.cwd.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError as e:
            self.items.append(Item(f"Can't open: {e}", enabled=False))
            return
        for p in entries:
            if p.name.startswith("."):
                continue
            if p.is_dir():
                self.items.append(Item(p.name + "/", (lambda p=p: self._go(p))))
            else:
                info = xbox.read_stfs(p) if p.stat().st_size >= 0x1800 else None
                tag = f"{info.type_label} {info.title_id}" if info else ""
                self.items.append(Item(p.name, (lambda p=p: self._pick(p)), value=(lambda t=tag: t)))

    def _go(self, p: Path) -> None:
        self.cwd = p
        self.sel = 0
        self.scroll = 0

    def on_resume(self) -> None:
        self.build()
        self.sel = min(self.sel, max(0, len(self.items) - 1))

    def _pick(self, p: Path) -> None:
        self.app.pop()
        self.on_pick(p)


# ---------------------------------------------------------------------------
class StatusScreen(Screen):
    title = "Xenia status"

    def build(self) -> None:
        self.subtitle = f"{P.os_label()}  |  Xenia Manager {__version__}"
        self.items = [Item("Xenia builds from your system", header=True)]
        for v in P.variants():
            if not v.installed:
                state = "Not included"
            elif v.initialised:
                state = "Ready"
            else:
                state = "Start a game with it once"
            hint = (f"{state}.  Program: {v.installed_marker}"
                    f"{'' if v.installed else ' (not found)'}  |  Config: {v.toml}"
                    f"{'' if v.toml.is_file() else ' (not found)'}")
            self.items.append(Item(v.label, value=(lambda s=state: s), hint=hint))
        self.items += [
            Item("Folders", header=True),
            Item("Saves / content", value=lambda: str(P.content_root()), hint="Where Xenia keeps saves, DLC and updates."),
            *[Item("Also used", value=(lambda r=r: str(r)),
                   hint="Another build keeps its own content here; gamer profiles in it are listed too.")
              for r in P.content_roots()[1:]],
            Item("Drop folder", value=lambda: str(P.INBOX_DIR)),
            Item("Profiles", value=lambda: str(P.PROFILES_DIR)),
            Item("Backups", value=lambda: str(P.BACKUP_DIR)),
            Item("Logs", value=lambda: str(P.LOGS_DIR), hint=f"Main log: {P.LOG_FILE.name}"),
            Item("Send to the developer", lambda: send_log(self.app), hint=SEND_HINT),
        ]


def _server_label() -> str:
    if not netplay.chosen_server():
        addr = netplay.current_server()
        return "Automatic" if addr in netplay.server_list() or not addr else addr
    return netplay.chosen_server()


class NetplayScreen(Screen):
    title = "Xenia Netplay"

    def build(self) -> None:
        app = self.app
        inf = netplay.info()
        os_label = P.os_label()
        ready = netplay.installed()
        old_windows = netplay.windows_build_left()
        self.subtitle = ("AdrianCassar's Xenia Canary fork with online play, native Linux build. "
                         "Shares saves, DLC and updates with your other Xenia builds.")
        if old_windows:
            version = f"{inf.get('version', '?')} (Windows build - no longer used)"
        elif ready:
            version = f"{inf['version']} ({inf.get('channel', 'stable')}, Linux)"
        else:
            version = "Not installed"
        self.items = [Item("Installed version", value=lambda: version, hint=str(P.netplay_paths().root))]
        missing = (inf or {}).get("missing_libs") or []
        if ready and missing:
            self.items.append(Item("Missing system libraries", value=lambda: str(len(missing)),
                                   action=lambda: app.message("Missing libraries",
                                                              "Netplay may not start until these are available:\n"
                                                              + "\n".join(missing)),
                                   hint=", ".join(missing)))
        self.items.append(Item("Switch to the Linux build" if old_windows else
                               ("Install / update (stable)" if ready else "Install Xenia Netplay (stable)"),
                               lambda: self._install("stable"),
                               hint="Latest Netplay release, built for Linux by github.com/rmach89/xenia-manager-es."))
        self.items.append(Item("Install latest nightly build", lambda: self._install("nightly"),
                               hint="Upstream's newest Linux test build. May be less stable."))
        inf = inf if ready else None
        if inf:
            self.items.append(Item("Download Netplay patches", lambda: app.task(
                "Downloading Netplay patches", lambda report: netplay.download_patches(),
                lambda n: app.message("Netplay patches", f"{n} patch files ready. Pick them under a game's Patches."))))
            self.items.append(Item(os_label, header=True))
            if P.netplay_in_launcher():
                self.items += [
                    Item("Use Netplay for every Xbox 360 game", self._toggle_default,
                         value=lambda: "On" if profiles.get_system_emulator() == "xenia-netplay" else "Off",
                         hint="Or choose it per game: game page > Xenia build."),
                    Item("Emulator link", self._relink, value=_plugin_state,
                         hint=f"Registers Netplay as an emulator with {os_label}. Select to re-link now."),
                ]
            self.items.append(Item("Netplay server", self._pick_server, value=_server_label,
                                   hint="Where Netplay finds other players. Automatic uses the public server, "
                                        "or one you set in Netplay's own config."))
            if P.netplay_in_launcher():
                self.items.append(Item(
                    "In EmulationStation's emulator menu", self._relink,
                    value=lambda: "Yes" if esmenu.listed() else "After a restart",
                    hint="Pick Xenia Netplay for a game in EmulationStation too (Edit this game / "
                         "Advanced system options > Emulator). EmulationStation reads the list when it starts."))
            else:
                self.items.append(Item(
                    "In EmulationStation's emulator menu", lambda: None, value="Batocera 44 and later",
                    hint="This Batocera's game launcher can't start Xenia Netplay, so it isn't in "
                         "EmulationStation's emulator menu. Play with it from a game's page here "
                         "(Play with Xenia Netplay) or from F1 > Xenia Netplay."))
            self.items.append(Item("Remove Xenia Netplay", lambda: app.confirm(
                "Remove Netplay", "Delete Xenia Netplay? Your saves, DLC and updates are kept.",
                self._remove, "Remove")))

    def _install(self, channel: str) -> None:
        def work(report):
            return netplay.install(channel, lambda d, t: report(d / t if t else -1, f"Downloaded {d // (1024 * 1024)} MB"))

        def done(tag):
            _run_service("start")
            missing = (netplay.info() or {}).get("missing_libs") or []
            extra = ("\n\nWarning: this system is missing " + ", ".join(missing) +
                     ", so Netplay may not start.") if missing else ""
            self.app.message("Netplay installed",
                             f"Xenia Netplay {tag} (Linux) is installed. Choose it in EmulationStation's emulator "
                             "menu (after EmulationStation restarts), per game here (game page > Xenia build) "
                             "or for every game on this screen, then start games from EmulationStation as usual."
                             + extra)
        self.app.task("Installing Xenia Netplay", work, done)

    def _pick_server(self) -> None:
        app = self.app

        def use(addr: str) -> None:
            netplay.set_server(addr)
            app.pop()
            self.build()

        options = [("Automatic (public server)", lambda: use(""))]
        for srv in netplay.server_list():
            options.append((srv, lambda srv=srv: use(srv)))

        def own() -> None:
            def done(text: str) -> None:
                if text.strip():
                    use(text)
            app.ask_text("Your own server",
                         "Address and port, e.g. 192.168.1.20:36000", done,
                         value=netplay.chosen_server(), max_len=60,
                         allowed=lambda ch: ch.isascii() and (ch.isalnum() or ch in ".:/-_"),
                         extra=".:/-")
        options.append(("Your own server...", own))
        app.push(ChoiceScreen(app, "Netplay server", options))

    def _toggle_default(self) -> None:
        prev_file = P.DATA_DIR / "previous-xbox360-emulator"
        if profiles.get_system_emulator() == "xenia-netplay":
            try:
                prev = prev_file.read_text().strip() or None
            except OSError:
                prev = None
            profiles.set_system_emulator(prev)
        else:
            prev_file.write_text(profiles.get_system_emulator() or "")
            profiles.set_system_emulator("xenia-netplay")

    def _relink(self) -> None:
        _run_service("start")
        self.app.toast("Linked" if _plugin_state() == "Linked" else "Link failed - see the log")

    def _remove(self) -> None:
        netplay.uninstall()
        self.app.toast("Xenia Netplay removed")


def _plugin_state() -> str:
    if P.detect_os() == "hippos":
        return "Linked" if netplay.hippos_launcher_link().exists() else "Not linked"
    import site
    try:
        user_site = Path(site.getusersitepackages())
    except Exception:
        return "Unknown"
    return "Linked" if (user_site / "xenia_manager_netplay.py").exists() else "Not linked"


def _run_service(action: str) -> None:
    import subprocess
    svc = P.HOME / "services" / "xenia_manager"
    if svc.exists():
        subprocess.run(["bash", str(svc), action], capture_output=True, timeout=60)


# ---------------------------------------------------------------------------
class GamerProfilesScreen(Screen):
    title = "Gamer profiles"

    def build(self) -> None:
        app = self.app
        profs = gamer.profiles()
        self.subtitle = "Profiles work in every Xenia build: Canary, Edge and Netplay."
        self.items = [Item("Create a gamer profile", self._create,
                           hint="Pick a gamertag; every Xenia build can sign in with it. "
                                "Profiles made inside Xenia show up here too.")]
        if profs:
            self.items.append(Item("Profiles", header=True))
        for p in profs:
            gs, total = p.gamerscore()
            self.items.append(Item(p.label, (lambda p=p: app.push(GamerProfileScreen(app, p))),
                                   value=(lambda gs=gs, t=total, n=len(p.titles()), x=p.xuid:
                                          ("Player 1  |  " if autologin.target() == x else "")
                                          + f"{gs} / {t} G  |  {n} game(s)"),
                                   hint=f"Profile ID {p.xuid}" + ("  |  Xbox Live-enabled" if p.live_enabled else "")
                                        + f"  |  {p.path.parents[3]}"))
        if not profs:
            self.items.append(Item("No profiles yet", enabled=False,
                                   hint="Create one above, or inside Xenia (Guide button)."))
        self.items += [
            Item("Tools", header=True),
            Item("Import a profile from a zip...", lambda: app.push(FileBrowser(
                app, P.BACKUP_DIR / "profiles" if (P.BACKUP_DIR / "profiles").is_dir() else P.USERDATA, self._import))),
        ]

    def _create(self) -> None:
        def made(name: str, live: bool) -> None:
            self.app.pop()                                   # the offline / Live choice
            prof = gamer.create_profile(name, live=live)
            kind = "Xbox Live-enabled" if live else "Offline"
            self.app.message("Profile created",
                             f"{name} is ready ({kind.lower()}). Sign in with it from the Guide button in any "
                             f"Xenia build; the first build to load it fills in the rest of its details.\n\n"
                             f"Profile ID {prof.xuid}")

        def done(name: str) -> None:
            name = name.strip()
            if not name:
                return
            if not gamer.valid_gamertag(name):
                raise ValueError("A gamertag is 1-15 letters, numbers and single spaces, "
                                 "and starts with a letter.")
            if any((p.gamertag or "").lower() == name.lower() for p in gamer.profiles()):
                raise ValueError(f"There's already a profile called {name}.")
            self.app.push(ChoiceScreen(self.app, f"{name}: what kind of profile?", [
                ("Offline profile", lambda: made(name, False)),
                ("Xbox Live-enabled (for Xenia Netplay online play)", lambda: made(name, True)),
            ]))
        self.app.ask_text("Create a gamer profile",
                          "Gamertag: up to 15 letters and numbers, starting with a letter. "
                          "Single spaces are fine.", done,
                          allowed=lambda ch: ch.isascii() and (ch.isalnum() or ch == " "))

    def _import(self, path: Path) -> None:
        self.app.confirm("Import profile", f"Import {path.name}?\nExisting files for that profile are backed up first.",
                         lambda: self.app.message("Imported", f"{gamer.import_profile(path)} file(s) restored."),
                         "Import")


class GamerProfileScreen(Screen):
    def __init__(self, app: App, profile: gamer.Profile):
        super().__init__(app)
        self.profile = profile
        self.title = profile.label

    def build(self) -> None:
        app, p = self.app, self.profile
        gs, total = p.gamerscore()
        self.subtitle = f"Gamerscore {gs} / {total}"
        self.items = [
            Item("Sign in automatically as player 1", self._toggle_autologin,
                 value=lambda: "On" if autologin.target() == p.xuid else "Off",
                 hint="Every Xenia build (Canary, Edge, Netplay, and ones started on their own) signs "
                      "this profile in when it starts."),
            Item("Xbox Live-enabled", self._toggle_live,
                 value=lambda: "On" if p.live_enabled else "Off",
                 hint="Needed for online play in Xenia Netplay (its network mode set to Xbox Live). "
                      "Same as Netplay's \"Convert to Xbox Live-Enabled Profile\". Canary and Edge "
                      "ignore it." + (f"  Online ID {p.online_xuid}" if p.online_xuid else "")),
            Item("Back up profile and its saves", lambda: self._backup(True)),
            Item("Back up profile only", lambda: self._backup(False)),
            Item("Export to...", lambda: app.push(ChoiceScreen(app, "Export profile to", [
                (lbl, (lambda d=d: self._export(d))) for lbl, d in saves.export_destinations()]))),
            Item("Games", header=True),
        ]
        for t in p.titles():
            self.items.append(Item(
                t.name or t.title_id, (lambda t=t: app.push(TitleAchievementsScreen(app, p, t.title_id, t.name))),
                value=(lambda t=t: f"{t.unlocked}/{t.achievements}  |  {t.gamerscore}/{t.gamerscore_total} G"),
                hint=t.title_id + (f"  |  last played {time.strftime('%Y-%m-%d', time.localtime(t.last_played))}"
                                   if t.last_played else "")))
        if not p.titles():
            self.items.append(Item("No games recorded yet", enabled=False))

    def _toggle_live(self) -> None:
        from .. import sharedcontent
        p = self.profile
        busy = [v.label for v in P.variants() if v.key in ("xenia-edge", "xenia-canary", "xenia-netplay")
                and sharedcontent.running_check(v.key)]
        if busy:
            self.app.message("Close Xenia first",
                             f"{', '.join(busy)} is running and would overwrite this change when it saves "
                             "the profile. Close it and try again.", error=True)
            return
        if p.live_enabled:
            self.app.confirm("Make this profile offline?",
                             f"{p.label} will no longer be Xbox Live-enabled, so it can't play online in "
                             "Xenia Netplay. Its online ID is kept, so turning it back on later gives "
                             "the same one.", lambda: self._set_live(False), "Make offline")
        else:
            self.app.confirm("Make this profile Xbox Live-enabled?",
                             f"{p.label} gets an online ID and Gold membership, like Netplay's "
                             "\"Convert to Xbox Live-Enabled Profile\". Saves and achievements are kept.\n\n"
                             "Netplay's own conversion also writes some default game settings to the "
                             "profile; those stay unset here, and games use their own defaults.",
                             lambda: self._set_live(True), "Enable")

    def _set_live(self, on: bool) -> None:
        self.profile.set_live(on)
        self.app.toast(f"{self.profile.label} is now " + ("Xbox Live-enabled" if on else "offline"))

    def _toggle_autologin(self) -> None:
        on = autologin.target() == self.profile.xuid
        autologin.choose("" if on else self.profile.xuid)
        self.app.toast(f"{self.profile.label} signs in automatically" if not on
                       else "No automatic sign-in")

    def _backup(self, with_saves: bool) -> None:
        out = gamer.backup_profile(self.profile, include_saves=with_saves)
        self.app.message("Backed up", str(out))

    def _export(self, dest: Path) -> None:
        out = gamer.backup_profile(self.profile, include_saves=True, dest_dir=dest)
        self.app.pop()
        self.app.message("Exported", str(out))


def _achievement_items(achs: list) -> list[Item]:
    items = []
    for a in achs:
        if a.earned:
            when = time.strftime("%Y-%m-%d", time.localtime(a.unlock_time)) if a.unlock_time else ""
            items.append(Item(a.name, value=(lambda a=a, w=when: f"{a.gamerscore} G  |  {w or 'Unlocked'}"),
                              hint=a.description))
        elif a.secret:
            items.append(Item("Secret achievement", value=(lambda a=a: f"{a.gamerscore} G  |  Locked"),
                              hint="Keep playing to reveal it."))
        else:
            items.append(Item(a.name, value=(lambda a=a: f"{a.gamerscore} G  |  Locked"),
                              hint=a.locked_description or a.description))
    return items


class TitleAchievementsScreen(Screen):
    def __init__(self, app: App, profile: gamer.Profile, title_id: str, name: str):
        super().__init__(app)
        self.profile, self.title_id = profile, title_id
        self.title = f"Achievements - {name or title_id}"

    def build(self) -> None:
        achs = self.profile.achievements(self.title_id)
        self.subtitle = (f"Profile {self.profile.xuid}  |  {sum(a.earned for a in achs)} of {len(achs)} unlocked  |  "
                         f"{sum(a.gamerscore for a in achs if a.earned)} G")
        self.items = _achievement_items(achs) or [Item("No achievement data for this game", enabled=False)]


class AchievementsScreen(Screen):
    def __init__(self, app: App, game: library.Game):
        super().__init__(app)
        self.game = game
        self.title = f"Achievements - {game.name}"

    def build(self) -> None:
        self.items = []
        data = gamer.achievements_for(self.game.title_id)
        self.subtitle = f"{len(data)} profile(s) have played this game"
        for prof, achs in data:
            got = sum(a.earned for a in achs)
            self.items.append(Item(f"Profile {prof.xuid}  -  {got}/{len(achs)}  "
                                   f"{sum(a.gamerscore for a in achs if a.earned)} G", header=True))
            self.items += _achievement_items(achs)
        if not data:
            self.items.append(Item("No achievements yet", enabled=False))


class UninstallScreen(Screen):
    title = "Uninstall Xenia Manager"

    def build(self) -> None:
        app = self.app
        self.subtitle = "Your games, saves and Xenia itself are never touched."
        self.items = [
            Item("Uninstall, keep my profiles and backups", lambda: app.confirm(
                "Uninstall", "Remove Xenia Manager but keep profiles, save backups and switched-off content?",
                lambda: self._run([]), "Uninstall"),
                hint="Reinstalling later picks everything back up."),
            Item("Uninstall and delete profiles", lambda: app.confirm(
                "Uninstall", "Remove Xenia Manager and delete its profiles and caches?\n"
                             "Save backups and switched-off content are kept.",
                lambda: self._run(["--purge"]), "Delete"),
                hint="Save backups in saves/xenia-manager are kept either way."),
            Item("Cancel", app.pop),
        ]

    def _run(self, args: list[str]) -> None:
        import subprocess
        script = P.APP_DIR / "uninstall.sh"

        def work(report):
            if not script.is_file():
                raise FileNotFoundError(f"{script} is missing. Run the uninstaller from the project page.")
            r = subprocess.run(["bash", str(script), "--yes", *args], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip() or r.stdout.strip() or "Uninstall failed")
            return r.stdout

        self.app.task("Uninstalling", work, lambda out: self.app.message(
            "Uninstalled", "Xenia Manager has been removed. It will disappear from menus after "
                           "EmulationStation refreshes its game lists.", then=self.app.quit))


class AboutScreen(Screen):
    title = "About & credits"

    LINES = [
        ("Xenia Manager for EmulationStation", f"v{__version__}"),
        ("Project", REPO_URL),
        ("License", "MIT"),
        ("Credits", None),
        ("Xenia Manager (original Windows app)", "xenia-manager/xenia-manager - inspiration"),
        ("Xenia emulator", "xenia-project"),
        ("Xenia Canary", "xenia-canary"),
        ("Xenia Edge", "Xenia Edge developers"),
        ("Game patches", "xenia-canary/game-patches community"),
        ("Xenia Netplay", "AdrianCassar/xenia-canary, Xenia-WebServices"),
        ("Compatibility & settings data", "xenia-manager/database, optimized-settings"),
        ("Optimized settings source", "A1eNaz's Xenia Game Settings wiki"),
        ("Batocera Linux", "batocera-linux - host OS and Xenia builds"),
        ("HippOS", "hippos-linux - host OS and Xenia builds"),
        ("File format docs", "Free60 project"),
        ("UI", "pygame / SDL"),
        ("Not affiliated with", None),
        ("the Xenia team, Microsoft, Batocera or HippOS", ""),
    ]

    def build(self) -> None:
        self.items = []
        for a, b in self.LINES:
            if b is None:
                self.items.append(Item(a, header=True))
            else:
                self.items.append(Item(a, value=(lambda b=b: b)))
