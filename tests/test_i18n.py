"""Xenia Manager in other languages. Run:  python3 tests/test_i18n.py"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401  (temp XM_USERDATA)

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import i18n  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# every piece of on-screen text is in the English list (rerun the collector to update it)
r = subprocess.run([sys.executable, str(ROOT / "tools" / "i18n_extract.py"), "--check"],
                   capture_output=True, text=True)
check(r.returncode == 0, r.stdout + r.stderr + "\n-> run: python3 tools/i18n_extract.py, then translate the new text")
en = list(json.load(open(i18n.LOCALE_DIR / "en.json", encoding="utf-8")))

# every language translates everything, keeping {n} parts and edge spaces
for code in [c for c in i18n.LANGUAGES if c != "en"]:
    cat = json.load(open(i18n.LOCALE_DIR / f"{code}.json", encoding="utf-8"))
    missing = [k for k in en if k not in cat]
    check(not missing, f"{code}: {len(missing)} untranslated, e.g. {missing[:5]}")
    for k, v in cat.items():
        extra = set(re.findall(r"\{\d+\}", v)) - set(re.findall(r"\{\d+\}", k))
        check(not extra, f"{code}: {k!r} -> {v!r} has {extra}")
        check((len(k) - len(k.lstrip(" "))) == (len(v) - len(v.lstrip(" "))), f"{code}: leading spaces {k!r}")

# which language: the system's, unless one is chosen
check(i18n.code_for("es_ES") == "es" and i18n.code_for("es_MX") == "es" and i18n.code_for("fr_CA") == "fr")
check(i18n.code_for("pt_PT") == "pt-BR" and i18n.code_for("pt_BR") == "pt-BR" and i18n.code_for("de_AT") == "de")
check(i18n.code_for("ja_JP") == "en" and i18n.code_for(None) == "en" and i18n.code_for("") == "en")
P.HOME.mkdir(parents=True, exist_ok=True)
(P.HOME / "hippos.conf").write_text("xbox360.emulator=xenia-edge\nsystem.language=de_DE\n")
check(i18n.chosen() == "auto" and i18n.current() == "de")
i18n.choose("fr")
check(i18n.current() == "fr")
i18n.choose("auto")
check(i18n.current() == "de")

# translating
tr = i18n.tr
check(tr("Games", "es") == "Juegos" and tr("Games", "en") == "Games")
check(tr("Play with Xenia Edge", "es") == "Jugar con Xenia Edge")              # template, name kept
check(tr("Who's playing Halo Reach?", "fr") == "Qui joue à Halo Reach ?")
check(tr("Halo Reach", "es") == "Halo Reach")                                  # names pass through
check(tr("/userdata/saves/xbox360", "es") == "/userdata/saves/xbox360")        # paths too
check(tr("* VSync", "de") == "* " + tr("VSync", "de"))                         # "shared" marker kept
check(tr("Player 1  |  0 / 0 G  |  3 game(s)", "es") == "Jugador 1  |  0 / 0 G  |  3 juego(s)",
      tr("Player 1  |  0 / 0 G  |  3 game(s)", "es"))
check(tr("Delete updates that don't match (2)", "it") == "Elimina gli aggiornamenti non corrispondenti (2)")
check(tr("Deleted 3 updates", "es") == "Actualizaciones borradas: 3")          # plural "s" dropped cleanly
check(tr("Not included.  Program: /x/y (not found)", "pt-BR").startswith("Não incluído.  Programa: /x/y"))
check(tr("Line one\nGames", "es") == "Line one\nJuegos")

# on screen: headings, values with arrows, the language choice
from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("Xenia Manager", bigscreen=True)
drawn = []
orig = core.App._text


def spy(self, font, text, *a, **kw):
    drawn.append(i18n.tr(text))
    return orig(self, font, text, *a, **kw)


core.App._text = spy
home = screens.Home(app)
app.push(home)
app.draw()
check("BIBLIOTHEK" in drawn and "Spiele" in drawn, [d for d in drawn if d.isupper()][:5])   # German (system)
lang = next(i for i in home.items if i.label == "Language")
check(lang.value() == "Automatic (Deutsch)")
check(i18n.tr(lang.value()) == "Automatisch (Deutsch)", i18n.tr(lang.value()))
lang.right()                                    # Automatic -> English
check(i18n.current() == "en")
lang.right()                                    # -> Español
check(i18n.current() == "es" and lang.value() == "Español")
drawn.clear()
home.sel = home.items.index(lang)
app.draw()
check("<  Español  >" in drawn and "Idioma" in drawn, drawn[-12:])
i18n.choose("auto")
print(f"all {ok} translation checks passed")
