"""Xenia Manager in other languages.

Text is translated when it's drawn (ui/core.py), from catalogs in
xenia_manager/locale/<code>.json: {"English text": "translation"}. Keys may
hold {0}, {1}... for parts filled in at run time (names, numbers, paths):
"Play with {0}" -> "Jugar con {0}"; the filled-in part is translated too when
it has its own entry, so "Play with Xenia Edge" works either way. Anything
without a translation is shown in English.

The language follows the system's (system.language in batocera.conf /
hippos.conf, as EmulationStation uses), unless one is chosen on the main
screen (kept in configs/xenia-manager/language.json).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from . import platform as P

LOCALE_DIR = Path(__file__).resolve().parent / "locale"
# code -> name shown in the language list (in that language)
LANGUAGES = {"en": "English", "es": "Español", "fr": "Français", "pt-BR": "Português (Brasil)",
             "it": "Italiano", "de": "Deutsch", "ru": "Русский", "tr": "Türkçe", "hr": "Hrvatski",
             "zh-CN": "简体中文"}
# drawn with a CJK font (fonts.py) instead of pygame's built-in one
CJK_LANGUAGES = {"zh-CN"}
SEPARATORS = ("  |  ", "   ", " - ")


# ---- which language ---------------------------------------------------------------
def _choice_file() -> Path:
    return P.DATA_DIR / "language.json"


def chosen() -> str:
    """"auto" (follow the system) or a language code."""
    try:
        c = json.loads(_choice_file().read_text()).get("language", "auto")
        return c if c == "auto" or c in LANGUAGES else "auto"
    except (OSError, ValueError, AttributeError):
        return "auto"


def choose(code: str) -> None:
    P.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _choice_file().write_text(json.dumps({"language": code}))
    _reset()


def system_language() -> Optional[str]:
    """system.language from batocera.conf / hippos.conf, e.g. "es_ES"."""
    for conf in (P.HOME / "batocera.conf", P.HOME / "hippos.conf"):
        try:
            for line in conf.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("system.language="):
                    return line.split("=", 1)[1].strip() or None
        except OSError:
            continue
    return None


def code_for(locale: Optional[str]) -> str:
    """Our language code for a system locale ("pt_PT" -> "pt-BR", "es_MX" -> "es")."""
    if not locale:
        return "en"
    loc = locale.replace("-", "_")
    lang = loc.split("_")[0].lower()
    if lang == "pt":
        return "pt-BR"
    if lang == "zh":
        # Traditional Chinese (Taiwan, Hong Kong) isn't translated yet; Simplified reads closer than English
        return "zh-CN"
    if lang in ("bs", "sr", "sh"):
        return "hr"
    return lang if lang in LANGUAGES else "en"


def current() -> str:
    c = chosen()
    return code_for(system_language()) if c == "auto" else c


# ---- translating ----------------------------------------------------------------
@lru_cache(maxsize=None)
def _catalog(code: str) -> dict[str, str]:
    if code == "en":
        return {}
    try:
        data = json.loads((LOCALE_DIR / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str) and v}


@lru_cache(maxsize=None)
def _templates(code: str) -> list[tuple[re.Pattern, str, int]]:
    """Keys with {n} parts, as patterns; most specific first."""
    out = []
    for key, value in _catalog(code).items():
        if "{" not in key:
            continue
        literal = re.sub(r"\{\d+\}", "", key)
        if len(re.sub(r"[^A-Za-z]", "", literal)) < 3:
            continue                                    # too generic to match safely
        parts = re.split(r"(\{\d+\})", key)
        rx = "".join(f"(?P<p{p[1:-1]}>.*?)" if re.fullmatch(r"\{\d+\}", p) else re.escape(p) for p in parts)
        out.append((re.compile(f"^{rx}$", re.S), value, len(literal)))
    out.sort(key=lambda t: -t[2])
    return out


_cache: dict[tuple[str, str], str] = {}


def _reset() -> None:
    _cache.clear()
    _catalog.cache_clear()
    _templates.cache_clear()


def tr(text: str, code: Optional[str] = None) -> str:
    """The text in the current language (or as it is, when there's no translation)."""
    if not text:
        return text
    code = code or current()
    if code == "en":
        return text
    key = (code, text)
    if key in _cache:
        return _cache[key]
    out = _translate(text, code, depth=0)
    if len(_cache) > 20000:
        _cache.clear()
    _cache[key] = out
    return out


def _translate(text: str, code: str, depth: int) -> str:
    cat = _catalog(code)
    hit = cat.get(text)
    if hit is not None:
        return hit
    # a leading marker the screens add ("* " = shared with EmulationStation, "! " = error)
    for mark in ("* ", "! ", "> "):
        if text.startswith(mark) and len(text) > 2:
            return mark + _translate(text[2:], code, depth)
    if depth < 3:
        for rx, value, _ in _templates(code):
            m = rx.match(text)
            if m:
                vals = {name[1:]: _translate(v, code, depth + 1) for name, v in m.groupdict().items()}
                try:
                    return value.format(*[vals[str(i)] for i in range(len(vals))])
                except (IndexError, KeyError):
                    return value
        # "A  |  B": each part on its own
        for sep in SEPARATORS:
            if sep in text:
                parts = text.split(sep)
                new = [_translate(p, code, depth + 1) for p in parts]
                if new != parts:
                    return sep.join(new)
        # several lines / sentences: each on its own
        if "\n" in text:
            return "\n".join(_translate(ln, code, depth + 1) for ln in text.split("\n"))
    return text


def missing(code: str, keys: list[str]) -> list[str]:
    cat = _catalog(code)
    return [k for k in keys if k not in cat]
