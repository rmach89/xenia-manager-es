"""Small pygame UI toolkit: a stack of list screens driven by controller,
keyboard or mouse. Works fullscreen (Big Screen mode) or in a window (F1)."""

from __future__ import annotations

import logging
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

# Before pygame loads: no "Hello from the pygame community" greeting, and the
# window introduces itself as Xenia Manager (taskbar / dock name and grouping;
# X11 WM_CLASS matches StartupWMClass in the .desktop files), not "pygame".
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_APP_NAME", "Xenia Manager")
os.environ.setdefault("SDL_VIDEO_X11_WMCLASS", "xenia-manager")
os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", "xenia-manager")

import pygame  # noqa: E402

from .. import fonts, i18n  # noqa: E402

log = logging.getLogger("xenia_manager.ui")
_HERE = os.path.dirname(os.path.abspath(__file__))
# installed: <app>/xenia_manager/ui -> <app>/assets; from the repo: app/xenia_manager/ui -> assets
ICON_PATHS = [os.path.join(_HERE, "..", "..", "assets", "icon.png"),
              os.path.join(_HERE, "..", "..", "..", "assets", "icon.png")]

# ---- actions -----------------------------------------------------------------
UP, DOWN, LEFT, RIGHT, ACCEPT, BACK, OPTIONS, PAGE_UP, PAGE_DOWN, QUIT = (
    "up", "down", "left", "right", "accept", "back", "options", "pgup", "pgdn", "quit")

KEYMAP = {
    pygame.K_UP: UP, pygame.K_DOWN: DOWN, pygame.K_LEFT: LEFT, pygame.K_RIGHT: RIGHT,
    pygame.K_RETURN: ACCEPT, pygame.K_KP_ENTER: ACCEPT, pygame.K_SPACE: ACCEPT,
    pygame.K_ESCAPE: BACK, pygame.K_BACKSPACE: BACK, pygame.K_TAB: OPTIONS, pygame.K_x: OPTIONS,
    pygame.K_PAGEUP: PAGE_UP, pygame.K_PAGEDOWN: PAGE_DOWN,
}

# ---- theme -------------------------------------------------------------------
BG = (16, 18, 20)
PANEL = (28, 31, 35)
ROW = (36, 40, 45)
ROW_SEL = (16, 124, 16)
TEXT = (232, 234, 237)
DIM = (150, 156, 163)
ACCENT = (82, 196, 82)
WARN = (232, 168, 56)
ERR = (232, 84, 84)


class UIFont:
    """pygame's built-in font, with a system CJK font for text it can't draw
    (Chinese menus, Japanese game names). Used like a pygame Font."""

    def __init__(self, size: int, cjk_path: Optional[str] = None, cjk_always: bool = False):
        self.base = pygame.font.Font(None, size)
        self.cjk = None
        self.cjk_always = False
        if cjk_path:
            try:
                probe = pygame.font.Font(cjk_path, 100)
                ratio = max(0.5, probe.get_height() / 100)
                self.cjk = pygame.font.Font(cjk_path, max(6, round(self.base.get_height() / ratio)))
                self.cjk_always = cjk_always
            except Exception as e:  # unreadable font: keep the built-in one
                log.warning("CJK font %s: %s", cjk_path, e)

    def pick(self, text: str):
        if self.cjk is not None and (self.cjk_always or fonts.has_cjk(text)):
            return self.cjk
        return self.base

    def size(self, text: str):
        return self.pick(text).size(text)

    def render(self, text: str, aa, color):
        return self.pick(text).render(text, aa, color)

    def get_height(self) -> int:
        return self.base.get_height()


@dataclass
class Item:
    label: str
    action: Optional[Callable[[], Any]] = None      # ACCEPT
    value: Optional[Callable[[], str]] = None       # right-aligned text, re-evaluated each frame
    left: Optional[Callable[[], Any]] = None
    right: Optional[Callable[[], Any]] = None
    options: Optional[Callable[[], Any]] = None     # X / Tab
    hint: str = ""
    enabled: bool = True
    image: Optional[str] = None
    header: bool = False                            # non-selectable section title


class Screen:
    title = ""
    footer = "A Select   B Back"

    def __init__(self, app: "App"):
        self.app = app
        self.items: list[Item] = []
        self.sel = 0
        self.scroll = 0
        self.subtitle = ""

    # subclasses fill self.items here; called on push and after children close
    def build(self) -> None:
        pass

    def on_resume(self) -> None:
        keep = self.sel
        self.build()
        self.sel = min(keep, max(0, len(self.items) - 1))
        self._skip_headers(1)

    def _skip_headers(self, step: int) -> None:
        n = len(self.items)
        if not n:
            return
        for _ in range(n):
            if not self.items[self.sel].header:
                return
            self.sel = (self.sel + step) % n

    def current(self) -> Optional[Item]:
        if 0 <= self.sel < len(self.items):
            return self.items[self.sel]
        return None

    def move(self, step: int) -> None:
        if not self.items:
            return
        self.sel = (self.sel + step) % len(self.items)
        self._skip_headers(1 if step > 0 else -1)

    def handle(self, action: str) -> None:
        it = self.current()
        if action == UP:
            self.move(-1)
        elif action == DOWN:
            self.move(1)
        elif action == PAGE_UP:
            self.sel = max(0, self.sel - self.app.visible_rows())
            self._skip_headers(1)
        elif action == PAGE_DOWN:
            self.sel = min(len(self.items) - 1, self.sel + self.app.visible_rows())
            self._skip_headers(-1)
        elif action == BACK:
            self.app.pop()
        elif it is None or not it.enabled:
            return
        elif action == ACCEPT and it.action:
            self.app.call(it.action)
        elif action == LEFT and it.left:
            self.app.call(it.left)
        elif action == RIGHT and it.right:
            self.app.call(it.right)
        elif action == ACCEPT and it.right:
            self.app.call(it.right)
        elif action == OPTIONS and it.options:
            self.app.call(it.options)


class Dialog:
    """Modal box with buttons (message, confirm, progress)."""

    def __init__(self, title: str, text: str, buttons: list[tuple[str, Optional[Callable]]]):
        self.title, self.text, self.buttons = title, text, buttons
        self.sel = 0
        self.closed = False

    def handle(self, app: "App", action: str) -> None:
        if not self.buttons:
            return
        if action in (LEFT, UP):
            self.sel = (self.sel - 1) % len(self.buttons)
        elif action in (RIGHT, DOWN):
            self.sel = (self.sel + 1) % len(self.buttons)
        elif action == BACK:
            self.closed = True
            cb = self.buttons[-1][1] if len(self.buttons) > 1 else self.buttons[0][1]
            if cb and len(self.buttons) == 1:
                app.call(cb)
        elif action == ACCEPT:
            self.closed = True
            cb = self.buttons[self.sel][1]
            if cb:
                app.call(cb)


class TextInput(Dialog):
    """On-screen keyboard for a controller; a real keyboard types directly.

    Controller: D-pad picks a key, A types it, B deletes (or cancels when
    empty), X switches upper/lower case. Keyboard: type, Backspace deletes,
    Enter finishes, Esc cancels.
    """

    ROWS = ["ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ0123", "456789"]
    SPACE, DELETE, DONE, CANCEL = "Space", "Delete", "Done", "Cancel"
    SPECIAL = [SPACE, DELETE, DONE, CANCEL]

    def __init__(self, title: str, text: str, on_done: Callable[[str], Any],
                 value: str = "", max_len: int = 15, allowed: Optional[Callable[[str], bool]] = None,
                 extra: str = ""):
        super().__init__(title, text, [("Done", None)])
        self.rows = self.ROWS[:-1] + [self.ROWS[-1] + extra] if extra else list(self.ROWS)
        self.value, self.on_done, self.max_len = value, on_done, max_len
        self.allowed = allowed or (lambda ch: ch.isalnum() or ch == " ")
        self.lower = False
        self.row, self.col = 0, 0

    def grid(self) -> list[list[str]]:
        rows = [list(r.lower() if self.lower else r) for r in self.rows]
        return rows + [self.SPECIAL]

    def type(self, ch: str) -> None:
        if len(self.value) < self.max_len and self.allowed(ch):
            self.value += ch

    def finish(self, app: "App") -> None:
        self.closed = True
        app.call(lambda: self.on_done(self.value))

    def handle(self, app: "App", action: str) -> None:
        g = self.grid()
        if action in (UP, DOWN):
            self.row = (self.row + (-1 if action == UP else 1)) % len(g)
            self.col = min(self.col, len(g[self.row]) - 1)
        elif action in (LEFT, RIGHT):
            self.col = (self.col + (-1 if action == LEFT else 1)) % len(g[self.row])
        elif action == OPTIONS:
            self.lower = not self.lower
        elif action == BACK:
            if self.value:
                self.value = self.value[:-1]
            else:
                self.closed = True
        elif action == ACCEPT:
            key = g[self.row][self.col]
            if key == self.SPACE:
                self.type(" ")
            elif key == self.DELETE:
                self.value = self.value[:-1]
            elif key == self.DONE:
                self.finish(app)
            elif key == self.CANCEL:
                self.closed = True
            else:
                self.type(key)

    def key(self, app: "App", ev) -> Optional[str]:
        """A real keyboard key; returns a navigation action or None."""
        if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.finish(app)
        elif ev.key == pygame.K_ESCAPE:
            self.closed = True
        elif ev.key == pygame.K_BACKSPACE:
            self.value = self.value[:-1]
        elif ev.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
            return KEYMAP[ev.key]
        elif getattr(ev, "unicode", "") and ev.unicode.isprintable():
            self.type(ev.unicode)
        return None


class Task(Dialog):
    """Runs work on a thread with a progress bar; result goes to on_done."""

    def __init__(self, title: str, work: Callable[[Callable[[float, str], None]], Any],
                 on_done: Optional[Callable[[Any], None]] = None):
        super().__init__(title, "Working...", [])
        self.progress = -1.0
        self.q: "queue.Queue[tuple]" = queue.Queue()
        self.on_done = on_done

        def report(frac: float, text: str = "") -> None:
            self.q.put(("p", frac, text))

        def runner() -> None:
            try:
                res = work(report)
                self.q.put(("ok", res))
            except Exception as e:  # shown to the user, details in the log
                logging.getLogger("xenia-manager").exception("%s failed", title)
                self.q.put(("err", e))
        threading.Thread(target=runner, daemon=True).start()

    def poll(self, app: "App") -> None:
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "p":
                    self.progress, self.text = msg[1], msg[2] or self.text
                elif msg[0] == "ok":
                    self.closed = True
                    if self.on_done:
                        app.call(lambda: self.on_done(msg[1]))
                    app.refresh()
                else:
                    self.closed = True
                    app.message("Something went wrong", str(msg[1]), error=True)
                    app.refresh()
        except queue.Empty:
            pass


class App:
    def __init__(self, title: str, bigscreen: bool):
        os.environ.setdefault("SDL_VIDEO_ALLOW_SCREENSAVER", "0")
        pygame.font.init()
        pygame.joystick.init()
        self.bigscreen = bigscreen
        self.title = title
        self._open_window()
        if bigscreen:
            pygame.mouse.set_visible(False)
        self.stack: list[Screen] = []
        self.dialog: Optional[Dialog] = None
        self.running = True
        self.pads: dict[int, Any] = {}
        self.axis_state: dict[tuple, int] = {}
        self.repeat_action: Optional[str] = None
        self.repeat_at = 0.0
        self.images: dict[str, Any] = {}
        self.toast_text = ""
        self.toast_until = 0.0
        self.held: set[str] = set()
        self.fonts_dirty = False
        try:
            from pygame._sdl2 import controller as ctl
            ctl.init()
            self.ctl = ctl
        except Exception:
            self.ctl = None
        self._fonts()
        self._open_pads()

    # ---- setup ----
    def _fonts(self) -> None:
        h = self.surf.get_height()
        self.row_h = max(34, int(h * 0.058))
        cjk = fonts.cjk_font()
        path = str(cjk) if cjk else None
        always = i18n.current() in i18n.CJK_LANGUAGES
        self.f_title = UIFont(int(self.row_h * 1.25), path, always)
        self.f_row = UIFont(int(self.row_h * 0.78), path, always)
        self.f_small = UIFont(int(self.row_h * 0.6), path, always)

    def _open_pads(self) -> None:
        for i in range(pygame.joystick.get_count()):
            self._add_pad(i)

    def _add_pad(self, index: int) -> None:
        try:
            if self.ctl and self.ctl.is_controller(index):
                pad = self.ctl.Controller(index)
                self.pads[pad.as_joystick().get_instance_id()] = pad
            else:
                js = pygame.joystick.Joystick(index)
                js.init()
                self.pads[js.get_instance_id()] = js
        except Exception:
            pass

    # ---- stack ----
    def push(self, screen: Screen) -> None:
        screen.build()
        screen._skip_headers(1)
        self.stack.append(screen)

    def pop(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            self.stack[-1].on_resume()
        else:
            self.confirm("Exit", "Close Xenia Manager?", self.quit)

    def refresh(self) -> None:
        if self.stack:
            self.stack[-1].on_resume()

    def quit(self) -> None:
        self.running = False

    def call(self, fn: Callable) -> None:
        try:
            fn()
        except Exception as e:
            logging.getLogger("xenia-manager").exception("UI action failed")
            self.message("Something went wrong", str(e), error=True)
        if self.stack and self.dialog is None:
            self.stack[-1].on_resume()

    def _open_window(self) -> None:
        """Name and icon first, then the window: it never shows up as "pygame"."""
        pygame.display.init()
        pygame.display.set_caption(self.title)
        for path in ICON_PATHS:
            if os.path.isfile(path):
                try:
                    pygame.display.set_icon(pygame.image.load(path))
                except (pygame.error, OSError) as e:
                    log.debug("window icon: %s", e)
                break
        if self.bigscreen:
            self.surf = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.surf = pygame.display.set_mode((1280, 760), pygame.RESIZABLE)

    def run_external(self, fn: Callable[[], Any]) -> Any:
        """Hand the screen to another program (e.g. Xenia Netplay), then come back."""
        pygame.display.quit()
        try:
            rc = fn()
        finally:
            self._open_window()
            self.images.clear()
            self._fonts()
        return rc

    # ---- dialogs ----
    def message(self, title: str, text: str, error: bool = False, then: Optional[Callable] = None) -> None:
        self.dialog = Dialog(("! " if error else "") + title, text, [("OK", then)])

    def confirm(self, title: str, text: str, yes: Callable, yes_label: str = "Yes") -> None:
        self.dialog = Dialog(title, text, [(yes_label, yes), ("Cancel", None)])

    def ask_text(self, title: str, text: str, on_done: Callable[[str], Any], **kw) -> None:
        self.dialog = TextInput(title, text, on_done, **kw)

    def task(self, title: str, work, on_done=None) -> None:
        self.dialog = Task(title, work, on_done)

    def toast(self, text: str) -> None:
        self.toast_text, self.toast_until = text, time.monotonic() + 2.5

    def visible_rows(self) -> int:
        return max(3, (self.surf.get_height() - self._list_top() - self.row_h * 2) // (self.row_h + 6))

    def _list_top(self) -> int:
        return int(self.row_h * 2.9)

    # ---- input ----
    def _pad_button(self, button: int, is_ctl: bool) -> Optional[str]:
        if is_ctl:
            m = {
                pygame.CONTROLLER_BUTTON_A: ACCEPT, pygame.CONTROLLER_BUTTON_B: BACK,
                pygame.CONTROLLER_BUTTON_X: OPTIONS, pygame.CONTROLLER_BUTTON_Y: OPTIONS,
                pygame.CONTROLLER_BUTTON_DPAD_UP: UP, pygame.CONTROLLER_BUTTON_DPAD_DOWN: DOWN,
                pygame.CONTROLLER_BUTTON_DPAD_LEFT: LEFT, pygame.CONTROLLER_BUTTON_DPAD_RIGHT: RIGHT,
                pygame.CONTROLLER_BUTTON_LEFTSHOULDER: PAGE_UP,
                pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: PAGE_DOWN,
            }
            if button == pygame.CONTROLLER_BUTTON_START:
                self.held.add("start")
            if button == pygame.CONTROLLER_BUTTON_BACK:
                self.held.add("select")
            if {"start", "select"} <= self.held:
                return QUIT
            return m.get(button)
        return {0: ACCEPT, 1: BACK, 2: OPTIONS, 3: OPTIONS, 4: PAGE_UP, 5: PAGE_DOWN}.get(button)

    def _events(self) -> list[str]:
        acts: list[str] = []
        for ev in pygame.event.get():
            t = ev.type
            if t == pygame.QUIT:
                acts.append(QUIT)
            elif t == pygame.VIDEORESIZE and not self.bigscreen:
                self.surf = pygame.display.set_mode((max(800, ev.w), max(500, ev.h)), pygame.RESIZABLE)
                self._fonts()
            elif t == pygame.KEYDOWN and isinstance(self.dialog, TextInput):
                d = self.dialog
                a = d.key(self, ev)
                if a:
                    acts.append(a)
                elif d.closed and self.dialog is d:
                    self.dialog = None
                    self.refresh()
            elif t == pygame.KEYDOWN:
                a = KEYMAP.get(ev.key)
                if ev.key == pygame.K_q and (ev.mod & pygame.KMOD_CTRL):
                    a = QUIT
                if a:
                    acts.append(a)
                    if a in (UP, DOWN, LEFT, RIGHT):
                        self._start_repeat(a)
            elif t == pygame.KEYUP:
                self.repeat_action = None
            elif t == getattr(pygame, "CONTROLLERBUTTONDOWN", -1):
                a = self._pad_button(ev.button, True)
                if a:
                    acts.append(a)
                    if a in (UP, DOWN, LEFT, RIGHT):
                        self._start_repeat(a)
            elif t == getattr(pygame, "CONTROLLERBUTTONUP", -1):
                self.repeat_action = None
                self.held.discard({pygame.CONTROLLER_BUTTON_START: "start",
                                   pygame.CONTROLLER_BUTTON_BACK: "select"}.get(ev.button, ""))
            elif t == getattr(pygame, "CONTROLLERAXISMOTION", -1):
                acts += self._axis(("c", ev.instance_id, ev.axis), ev.value / 32767.0,
                                   ev.axis in (pygame.CONTROLLER_AXIS_LEFTY,), ev.axis in (pygame.CONTROLLER_AXIS_LEFTX,))
            elif t == pygame.JOYBUTTONDOWN and not self._is_ctl(ev.instance_id):
                a = self._pad_button(ev.button, False)
                if a:
                    acts.append(a)
            elif t == pygame.JOYHATMOTION and not self._is_ctl(ev.instance_id):
                x, y = ev.value
                a = UP if y > 0 else DOWN if y < 0 else LEFT if x < 0 else RIGHT if x > 0 else None
                if a:
                    acts.append(a)
                    self._start_repeat(a)
                else:
                    self.repeat_action = None
            elif t == pygame.JOYAXISMOTION and not self._is_ctl(ev.instance_id):
                acts += self._axis(("j", ev.instance_id, ev.axis), ev.value, ev.axis == 1, ev.axis == 0)
            elif t in (pygame.JOYDEVICEADDED, getattr(pygame, "CONTROLLERDEVICEADDED", -2)):
                self._add_pad(ev.device_index)
            elif t == pygame.MOUSEWHEEL:
                acts.append(UP if ev.y > 0 else DOWN)
            elif t == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
                acts += self._click(ev.pos, ev.button)
        return acts

    def _is_ctl(self, instance_id: int) -> bool:
        pad = self.pads.get(instance_id)
        return pad is not None and self.ctl is not None and isinstance(pad, self.ctl.Controller)

    def _axis(self, key: tuple, value: float, vertical: bool, horizontal: bool) -> list[str]:
        prev = self.axis_state.get(key, 0)
        cur = 1 if value > 0.6 else -1 if value < -0.6 else 0
        if cur == prev:
            return []
        self.axis_state[key] = cur
        if cur == 0:
            self.repeat_action = None
            return []
        a = None
        if vertical:
            a = DOWN if cur > 0 else UP
        elif horizontal:
            a = RIGHT if cur > 0 else LEFT
        if a:
            self._start_repeat(a)
            return [a]
        return []

    def _start_repeat(self, a: str) -> None:
        self.repeat_action, self.repeat_at = a, time.monotonic() + 0.4

    def _click(self, pos, button) -> list[str]:
        if button == 3:
            return [BACK]
        if self.dialog:
            return [ACCEPT]
        scr = self.stack[-1]
        if hasattr(scr, "draw_screen"):     # full-size picture: click for the next one
            return [RIGHT]
        idx = self._row_at(pos)
        if idx is None:
            return []
        if idx == scr.sel:
            return [ACCEPT]
        scr.sel = idx
        return []

    def _row_at(self, pos) -> Optional[int]:
        scr = self.stack[-1]
        x, y = pos
        top = self._list_top()
        if x > self._list_width() + 40:
            return None
        i = (y - top) // (self.row_h + 6)
        idx = scr.scroll + i
        if y >= top and 0 <= idx < len(scr.items) and not scr.items[idx].header:
            return idx
        return None

    # ---- drawing ----
    def _list_width(self) -> int:
        w = self.surf.get_width()
        scr = self.stack[-1] if self.stack else None
        has_img = scr and any(it.image for it in scr.items)
        return int(w * (0.62 if has_img else 1.0)) - 80

    def _text(self, font, text: str, color, pos, max_w: Optional[int] = None, right: bool = False):
        text = i18n.tr(text)
        if max_w is not None:
            while text and font.size(text)[0] > max_w:
                text = text[:-4] + "..." if len(text) > 4 else ""
        img = font.render(text, True, color)
        x, y = pos
        if right:
            x -= img.get_width()
        self.surf.blit(img, (x, y))
        return img.get_width()

    def _image(self, path: str):
        if path in self.images:
            return self.images[path]
        img = None
        try:
            img = pygame.image.load(path).convert_alpha()
        except Exception:
            img = None
        self.images[path] = img
        return img

    def _draw_list(self, scr: "Screen") -> None:
        s = self.surf
        W, H = s.get_size()
        rh = self.row_h
        # header
        self._text(self.f_title, scr.title, TEXT, (40, int(rh * 0.6)), W - 300)
        self._text(self.f_small, self.title, ACCENT, (W - 40, int(rh * 0.75)), right=True)
        if scr.subtitle:
            self._text(self.f_small, scr.subtitle, DIM, (42, int(rh * 1.85)), W - 80)
        # rows
        top = self._list_top()
        lw = self._list_width()
        vis = self.visible_rows()
        if scr.sel < scr.scroll:
            scr.scroll = scr.sel
        elif scr.sel >= scr.scroll + vis:
            scr.scroll = scr.sel - vis + 1
        scr.scroll = max(0, min(scr.scroll, max(0, len(scr.items) - vis)))
        y = top
        for idx in range(scr.scroll, min(len(scr.items), scr.scroll + vis)):
            it = scr.items[idx]
            if it.header:
                self._text(self.f_small, i18n.tr(it.label).upper(), ACCENT, (48, y + rh * 0.35), lw)
                y += rh + 6
                continue
            selected = idx == scr.sel
            pygame.draw.rect(s, ROW_SEL if selected else ROW, (40, y, lw, rh), border_radius=8)
            col = TEXT if it.enabled else DIM
            val = ""
            if it.value:
                try:
                    val = it.value() or ""
                except Exception:
                    val = "?"
            vw = self.f_row.size(val)[0] + 30 if val else 0
            ty = y + (rh - self.f_row.get_height()) // 2
            self._text(self.f_row, it.label, col, (58, ty), lw - 40 - vw)
            if val:
                arrows = it.left is not None or it.right is not None
                shown = f"<  {i18n.tr(val)}  >" if arrows and selected else val
                self._text(self.f_row, shown, TEXT if selected else DIM, (40 + lw - 18, ty), right=True)
            y += rh + 6
        if len(scr.items) > vis:
            frac = scr.scroll / max(1, len(scr.items) - vis)
            bar_h = max(30, int((H - top - rh * 2) * vis / len(scr.items)))
            by = top + int((H - top - rh * 2 - bar_h) * frac)
            pygame.draw.rect(s, ROW, (44 + lw, by, 6, bar_h), border_radius=3)
        # side image (box art)
        cur = scr.current()
        if cur and cur.image:
            img = self._image(cur.image)
            if img:
                pw, ph = W - lw - 140, H - top - rh * 2
                iw, ih = img.get_size()
                k = min(pw / iw, ph / ih)
                scaled = pygame.transform.smoothscale(img, (max(1, int(iw * k)), max(1, int(ih * k))))
                s.blit(scaled, (lw + 100 + (pw - scaled.get_width()) // 2, top))
        # footer: hint + controls
        if cur and cur.hint:
            self._text(self.f_small, cur.hint, DIM, (42, H - int(rh * 1.6)), W - 80)
        self._text(self.f_small, scr.footer, DIM, (W - 40, H - int(rh * 0.85)), right=True)

    def draw(self) -> None:
        if self.fonts_dirty:            # a font arrived from another thread
            self.fonts_dirty = False
            self._fonts()
        s = self.surf
        W, H = s.get_size()
        s.fill(BG)
        scr = self.stack[-1]
        rh = self.row_h
        if hasattr(scr, "draw_screen"):
            scr.draw_screen()           # e.g. a full-size picture
        else:
            self._draw_list(scr)
        if self.toast_text and time.monotonic() < self.toast_until:
            tw = self.f_row.size(self.toast_text)[0] + 40
            pygame.draw.rect(s, PANEL, ((W - tw) // 2, H - rh * 3, tw, rh), border_radius=10)
            self._text(self.f_row, self.toast_text, ACCENT, ((W - tw) // 2 + 20, H - rh * 3 + rh * 0.18))
        if self.dialog:
            self._draw_dialog()
        pygame.display.flip()

    def _wrap(self, text: str, font, width: int) -> list[str]:
        text = i18n.tr(text)
        out: list[str] = []
        for para in text.split("\n"):
            line = ""
            for word in para.split(" "):
                trial = (line + " " + word).strip()
                if font.size(trial)[0] <= width or not line:
                    line = trial
                else:
                    out.append(line)
                    line = word
                # a run with no spaces (Chinese) wider than the box: break it by character
                while font.size(line)[0] > width and len(line) > 1:
                    cut = len(line) - 1
                    while cut > 1 and font.size(line[:cut])[0] > width:
                        cut -= 1
                    out.append(line[:cut])
                    line = line[cut:]
            out.append(line)
        return out

    def _draw_dialog(self) -> None:
        d = self.dialog
        s = self.surf
        W, H = s.get_size()
        rh = self.row_h
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 170))
        s.blit(shade, (0, 0))
        # as wide as its buttons need, in the language shown
        labels = [i18n.tr(label) for label, _ in d.buttons]
        need = sum(self.f_row.size(label)[0] + 56 for label in labels) + 44
        dw = min(W - 80, max(int(rh * 18), need))
        lines = self._wrap(d.text, self.f_row, dw - 60)[:14]
        dh = int(rh * 2.2 + len(lines) * self.f_row.get_height() * 1.1 + rh * 1.6)
        x, y = (W - dw) // 2, (H - dh) // 2
        pygame.draw.rect(s, PANEL, (x, y, dw, dh), border_radius=14)
        col = ERR if d.title.startswith("!") else TEXT
        if isinstance(d, TextInput):
            self._draw_text_input(d)
            return
        self._text(self.f_title, d.title.lstrip("! "), col, (x + 30, y + 20), dw - 60)
        ty = y + int(rh * 1.6)
        for ln in lines:
            self._text(self.f_row, ln, TEXT, (x + 30, ty), dw - 60)
            ty += int(self.f_row.get_height() * 1.1)
        if isinstance(d, Task):
            bw = dw - 60
            pygame.draw.rect(s, ROW, (x + 30, y + dh - rh * 1.1, bw, rh * 0.4), border_radius=6)
            if d.progress >= 0:
                fill = int(bw * min(1.0, d.progress))
            else:
                fill = int(bw * 0.25)
                off = int((time.monotonic() * 300) % (bw - fill))
                pygame.draw.rect(s, ROW_SEL, (x + 30 + off, y + dh - rh * 1.1, fill, rh * 0.4), border_radius=6)
                fill = 0
            if fill:
                pygame.draw.rect(s, ROW_SEL, (x + 30, y + dh - rh * 1.1, fill, rh * 0.4), border_radius=6)
            return
        bx = x + dw - 30
        for i in range(len(d.buttons) - 1, -1, -1):
            label = labels[i]
            bw = self.f_row.size(label)[0] + 40
            bx -= bw
            pygame.draw.rect(s, ROW_SEL if i == d.sel else ROW, (bx, y + dh - rh * 1.3, bw, rh), border_radius=8)
            self._text(self.f_row, label, TEXT, (bx + 20, y + dh - rh * 1.3 + (rh - self.f_row.get_height()) // 2))
            bx -= 16

    def _draw_text_input(self, d: TextInput) -> None:
        s = self.surf
        W, H = s.get_size()
        rh = self.row_h
        grid = d.grid()
        cols = max(len(r) for r in grid[:-1])
        key = int(rh * 1.15)
        gap = 8
        dw = min(W - 60, max(int(rh * 18), cols * (key + gap) + 60))
        lines = self._wrap(d.text, self.f_small, dw - 60)[:4]
        dh = int(rh * 1.6 + len(lines) * self.f_small.get_height() * 1.1 + rh * 1.5
                 + len(grid) * (key + gap) + rh * 1.2)
        x, y = (W - dw) // 2, max(10, (H - dh) // 2)
        pygame.draw.rect(s, PANEL, (x, y, dw, dh), border_radius=14)
        self._text(self.f_title, d.title, TEXT, (x + 30, y + 16), dw - 60)
        ty = y + int(rh * 1.4)
        for ln in lines:
            self._text(self.f_small, ln, DIM, (x + 30, ty), dw - 60)
            ty += int(self.f_small.get_height() * 1.1)
        # the text typed so far
        ty += 6
        pygame.draw.rect(s, ROW, (x + 30, ty, dw - 60, rh * 1.1), border_radius=8)
        cursor = "_" if int(time.monotonic() * 2) % 2 == 0 else " "
        shown = d.value
        room = dw - 110 - self.f_small.size(f"{d.max_len}/{d.max_len}")[0]      # the counter is on the right
        while shown and self.f_row.size(shown + "_")[0] > room:
            shown = shown[1:]
        self._text(self.f_row, shown + cursor, TEXT,
                   (x + 44, ty + (rh * 1.1 - self.f_row.get_height()) // 2), dw - 90)
        self._text(self.f_small, f"{len(d.value)}/{d.max_len}", DIM, (x + dw - 44, ty + rh * 0.3), right=True)
        ty += int(rh * 1.5)
        # keys
        for r, row in enumerate(grid):
            if r == len(grid) - 1:
                kw = (dw - 60 - gap * (len(row) - 1)) // len(row)
            else:
                kw = key
            rx = x + 30
            for c, label in enumerate(row):
                sel = r == d.row and c == d.col
                pygame.draw.rect(s, ROW_SEL if sel else ROW, (rx, ty, kw, key), border_radius=8)
                lw_ = self.f_row.size(label)[0]
                self._text(self.f_row, label, TEXT, (rx + (kw - lw_) // 2, ty + (key - self.f_row.get_height()) // 2))
                rx += kw + gap
            ty += key + gap
        self._text(self.f_small, "A Type   B Delete   X Upper/lower case   (or use a keyboard)", DIM,
                   (x + 30, ty + 6), dw - 60)

    # ---- main loop ----
    def run(self) -> int:
        clock = pygame.time.Clock()
        while self.running:
            acts = self._events()
            now = time.monotonic()
            if self.repeat_action and now >= self.repeat_at:
                acts.append(self.repeat_action)
                self.repeat_at = now + 0.08
            for a in acts:
                if a == QUIT:
                    self.running = False
                    break
                if self.dialog:
                    if isinstance(self.dialog, Task):
                        continue
                    d = self.dialog
                    d.handle(self, a)
                    if d.closed and self.dialog is d:
                        self.dialog = None
                        self.refresh()
                else:
                    self.stack[-1].handle(a)
            if isinstance(self.dialog, Task):
                d = self.dialog
                d.poll(self)
                if d.closed and self.dialog is d:
                    self.dialog = None
            self.draw()
            clock.tick(60)
        pygame.quit()
        return 0
