"""1.13: screenshots, patch values and your own patches, what's inside a
package, new languages and the font for Chinese.
Run:  python3 tests/test_v13.py"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402

os.environ["XM_PLATFORM"] = "hippos"
os.environ["XM_CJK_FONT"] = ""                 # start with no CJK font on the "system"
from xenia_manager import content, fonts, i18n, library, patches, profiles, screenshots  # noqa: E402
from xenia_manager import platform as P  # noqa: E402
from xenia_manager.ui import core, screens  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


TID = tc.TID
game = library.Game(path="/userdata/roms/xbox360/Halo 3.iso", name="Halo 3", title_id=TID, kind="disc")
app = core.App("Xenia Manager", bigscreen=True)
app.games = [game]

# ---- languages -----------------------------------------------------------------------
for code in ("ru", "tr", "hr", "zh-CN"):
    check(code in i18n.LANGUAGES, code)
check(i18n.code_for("ru_RU") == "ru" and i18n.code_for("tr_TR") == "tr" and i18n.code_for("hr_HR") == "hr")
check(i18n.code_for("zh_CN") == "zh-CN" and i18n.code_for("zh_TW") == "zh-CN" and i18n.code_for("bs_BA") == "hr")
check(i18n.CJK_LANGUAGES == {"zh-CN"})

# ---- fonts: nothing shipped, system font used, fallback only when missing -----------
fonts.system_cjk.cache_clear()
check(fonts.has_cjk("光环 3") and not fonts.has_cjk("Привет Çğış čćđšž"))
check(fonts.cjk_font() is None and fonts.need_download())
check(screens._language_name("zh-CN") == "Chinese (Simplified)")    # can't draw 简体中文 yet
fake = P.USERDATA / "sysfonts" / "DroidSansFallbackFull.ttf"
fake.parent.mkdir(parents=True)
fake.write_bytes(b"\x00\x01\x00\x00" + b"\x00" * 2000)
os.environ["XM_CJK_FONT"] = str(fake)
fonts.system_cjk.cache_clear()
check(fonts.cjk_font() == fake and not fonts.need_download())
check(screens._language_name("zh-CN") == "简体中文")
check(not (HERE.parent / "app" / "xenia_manager" / "fonts").exists())  # no font in the app
manifest = (HERE.parent / "MANIFEST.txt").read_text()
check(".ttf" not in manifest and ".otf" not in manifest)               # nor in the install
check(fonts.FALLBACK_PATH.startswith("extras/"))
check((HERE.parent / fonts.FALLBACK_PATH).is_file())                   # but the repo has it to fetch
try:                                    # ... and it can draw every Chinese string
    from fontTools.ttLib import TTFont
    import json as _json
    cmap = TTFont(HERE.parent / fonts.FALLBACK_PATH).getBestCmap()
    zh = _json.loads((HERE.parent / "app/xenia_manager/locale/zh-CN.json").read_text())
    missing = {c for v in zh.values() for c in v if c != "\n" and ord(c) not in cmap}
    missing |= {c for c in i18n.LANGUAGES["zh-CN"] if ord(c) not in cmap}
    check(not missing, f"rebuild extras/fonts/xm-chinese.otf, missing: {sorted(missing)}")
except ImportError:
    pass
# English menus: the CJK font only for CJK text (e.g. a Japanese game name)
i18n.choose("en")
app._fonts()
check(app.f_row.cjk is not None and app.f_row.pick("Halo 3") is app.f_row.base)
check(app.f_row.pick("ブルードラゴン") is app.f_row.cjk)
# Chinese menus: everything in the CJK font
i18n.choose("zh-CN")
screens.ensure_language_font(app)
check(app.dialog is None)                                              # system font: no download
check(app.f_row.pick("Halo 3") is app.f_row.cjk)
# Chinese wraps by character
lines = app._wrap("这是一个很长的句子没有空格" * 6, app.f_row, 200)
check(len(lines) > 1 and all(app.f_row.size(ln)[0] <= 200 for ln in lines), lines)
i18n.choose("auto")
app._fonts()
# Turkish, Croatian and Russian: the built-in font
for code in ("ru", "tr", "hr"):
    i18n.choose(code)
    app._fonts()
    check(app.f_row.pick("Привет") is app.f_row.base, code)
i18n.choose("auto")
app._fonts()

# ---- screenshots ---------------------------------------------------------------------
edge_bin = P.HIPPOS_EMULATORS / "xenia-edge" / "bin"
(edge_bin / "screenshots" / TID).mkdir(parents=True)
exe = edge_bin / "xenia-edge.bin"
exe.write_text("#!/bin/sh\n")
exe.chmod(0o755)
for stamp in ("2026-11-01T10-00-00", "2026-11-03T09-30-15"):
    (edge_bin / "screenshots" / TID / f"{TID} - {stamp}.png").write_bytes(b"png")
npl = P.netplay_paths().program / "screenshots" / TID
npl.mkdir(parents=True)
(npl / f"{TID} - 2026-11-02T12-00-00.png").write_bytes(b"png")
(npl / "notes.txt").write_text("not a picture")
shots = screenshots.for_game(TID)
check([s.label for s in shots] == ["2026-11-03 09:30:15", "2026-11-02 12:00:00", "2026-11-01 10:00:00"],
      [s.label for s in shots])
check(shots[0].build == "Xenia Edge" and shots[1].build == "Xenia Netplay")
check(screenshots.for_game("41560817") == [])

gs = screens.GameScreen(app, game)
app.push(gs)
item = next(i for i in gs.items if i.label == "Screenshots")
check(item.enabled and item.value() == "3")
item.action()
ss = app.stack[-1]
check(isinstance(ss, screens.ScreenshotsScreen) and len(ss.items) == 3 and ss.items[0].image)
ss.items[0].action()
viewer = app.stack[-1]
check(isinstance(viewer, screens.ImageViewer) and viewer.index == 0)
viewer.handle(core.RIGHT)
check(viewer.index == 1)
viewer.handle(core.LEFT)
viewer.handle(core.LEFT)
check(viewer.index == 2)                          # wraps around
app.draw()                                        # draws the picture screen
viewer.handle(core.OPTIONS)                       # delete -> confirm
check(app.dialog is not None)
app.dialog.buttons[0][1]()                        # "Delete"
app.dialog = None
check(len(viewer.shots) == 2 and len(screenshots.for_game(TID)) == 2)
viewer.handle(core.BACK)
check(app.stack[-1] is ss)
app.pop()
app.pop()

# ---- patches: changed values and your own -----------------------------------------
P.PATCH_DB_DIR.mkdir(parents=True, exist_ok=True)
community = P.PATCH_DB_DIR / f"{TID} - Halo 3.patch.toml"
community.write_text(f'''title_name = "Halo 3"
title_id = "{TID}"
hash = "19EB90F06A070ED6" # default.xex

[[patch]]
    name = "60 FPS"
    author = "someone"
    is_enabled = false

    [[patch.be32]]
        address = 0x8202588c
        value = 0x4018e38e

    [[patch.f32]]
        address = 0x82000010
        value = 30.0
''')
check(patches.game_hashes(TID) == ["19EB90F06A070ED6"])
ps = screens.PatchScreen(app, game)
app.push(ps)
add = next(i for i in ps.items if i.label == "Add your own patch")
check(add.enabled)
row = next(i for i in ps.items if i.label == "60 FPS")
row.options()                                     # X: values
ds = app.stack[-1]
check(isinstance(ds, screens.PatchDetailScreen))
vals = [i for i in ds.items if i.label.startswith(("be32", "f32"))]
check([v.value() for v in vals] == ["0x4018e38e", "30.0"], [v.value() for v in vals])
vals[1].action()                                  # change the f32 -> keyboard
check(isinstance(app.dialog, core.TextInput) and "." in "".join(app.dialog.rows[-1]))
app.dialog.on_done("60")
app.dialog = None
prof = profiles.load(game.key)
check(prof.patch_values == {community.name: {"60 FPS": {"0x82000010": "60.0"}}}, prof.patch_values)
ds.build()
f32 = next(i for i in ds.items if i.label.startswith("f32"))
check(f32.value() == "60.0" and f32.label.endswith("*"))
# a bad value is refused
f32.action()
app.dialog.on_done("fast")
check(app.dialog.title.endswith("Value"))
app.dialog = None
# launch: fresh copy with the changed value; the community file itself untouched
ds.items[0].action()                              # turn the patch on
emu = P.variant("xenia-edge")
emu.patches_dir.mkdir(parents=True, exist_ok=True)
emu.toml.parent.mkdir(parents=True, exist_ok=True)
prof = profiles.load(game.key)
sel = {f: s for f, s in prof.patches.items() if s}
patches.apply(emu, sel, prof.patch_values)
copy = (emu.patches_dir / community.name).read_text()
check("value = 60.0" in copy and "is_enabled = true" in copy and "value = 30.0" in community.read_text())
# downloading newer patches keeps the change (it's in the profile)
community.write_text(community.read_text().replace("someone", "someone else"))
patches.apply(emu, sel, profiles.load(game.key).patch_values)
copy = (emu.patches_dir / community.name).read_text()
check("someone else" in copy and "value = 60.0" in copy)
# put back
f32 = next(i for i in ds.items if i.label.startswith("f32"))
f32.options()
prof = profiles.load(game.key)
check(prof.patch_values == {community.name: {"60 FPS": {}}})
patches.apply(emu, sel, prof.patch_values)
check("value = 30.0" in (emu.patches_dir / community.name).read_text())
app.pop()

# your own patch: name, type, address, value
ps.build()
add = next(i for i in ps.items if i.label == "Add your own patch")
add.action()
app.dialog.on_done("No HUD")
app.dialog = None
choice = app.stack[-1]
check(isinstance(choice, screens.ChoiceScreen) and len(choice.items) == len(patches.TYPES))
next(i for i in choice.items if i.label.startswith("be32 ")).action()
check(isinstance(app.dialog, core.TextInput))
app.dialog.on_done("82001000")
app.dialog = app.dialog if isinstance(app.dialog, core.TextInput) else None
app.dialog.on_done("0x60000000")
app.dialog = None
own = patches.user_file(TID)
check(own.is_file() and P.USER_PATCH_DIR in own.parents)
pf = patches.parse(own)
check(pf.hashes == ["19EB90F06A070ED6"] and pf.title_id == TID)
check([(p.name, [(c.type, c.key, c.value) for c in p.commands]) for p in pf.patches]
      == [("No HUD", [("be32", "0x82001000", "0x60000000")])])
check(profiles.load(game.key).patches[own.name] == {"No HUD": True})   # turned on
# Xenia (Canary/Netplay) only loads files named <TitleID>...patch.toml
import re  # noqa: E402
check(re.match(r"^[A-Fa-f0-9]{8}.*\.patch\.toml$", own.name))
ps.build()
check(any(i.header and i.label == "Your patches" for i in ps.items))
row = next(i for i in ps.items if i.label == "No HUD")
row.options()
ds = app.stack[-1]
add_v = next(i for i in ds.items if i.label == "Add a value")
add_v.action()
next(i for i in app.stack[-1].items if i.label.startswith("f32 ")).action()
app.dialog.on_done("0x82001004")
app.dialog.on_done("1.5")
app.dialog = None
check([c.value for c in patches.parse(own).patches[0].commands] == ["0x60000000", "1.5"])
ds.build()
v = next(i for i in ds.items if i.label.startswith("be32"))
v.action()
app.dialog.on_done("0x38600001")
app.dialog = None
check(patches.parse(own).patches[0].commands[0].value == "0x38600001")
# launch copies your file fresh every time
sel = {f: s for f, s in profiles.load(game.key).patches.items() if s}
patches.apply(emu, sel, profiles.load(game.key).patch_values)
check("0x38600001" in (emu.patches_dir / own.name).read_text())
ds.build()
next(i for i in ds.items if i.label == "Delete this patch").action()
app.dialog.buttons[0][1]()
app.dialog = None
check(patches.parse(own).patches == [] and "No HUD" not in profiles.load(game.key).patches[own.name])
app.pop()

# no community file: can't add (no hash to match)
g2 = library.Game(path="/r/x.iso", name="Other", title_id="41560817", kind="disc")
ps2 = screens.PatchScreen(app, g2)
app.push(ps2)
check(not next(i for i in ps2.items if i.label == "Add your own patch").enabled)
app.pop()

# ---- what's inside a package --------------------------------------------------------
dlc = P.content_root() / P.SHARED_XUID / TID / "00000002" / "Map Pack"
(dlc / "maps" / "sub").mkdir(parents=True)
(dlc / "maps" / "sub" / "a.map").write_bytes(b"x" * 3000)
(dlc / ".hidden").write_bytes(b"y")
files = content.package_files(dlc)
check(files == [(".hidden", 1), ("maps/", -1), ("maps/sub/", -1), ("maps/sub/a.map", 3000)], files)
items = content.list_items(TID, 0x00000002)
cs = screens.ContentScreen(app, game, 0x00000002)
app.push(cs)
row = next(i for i in cs.items if i.label == items[0].display_name)
row.options()
menu = app.stack[-1]
check([i.label for i in menu.items] == ["What's inside", "Remove"])
menu.items[0].action()
pk = app.stack[-1]
check(isinstance(pk, screens.PackageScreen) and "2 files" in pk.subtitle, pk.subtitle)
check(any(i.label.strip() == "a.map" and i.value() == "2.9 KB" for i in pk.items))
app.draw()
app.pop()

# ---- What's new: each line opens in full ------------------------------------------
from xenia_manager import whatsnew  # noqa: E402
wn = screens.WhatsNewScreen(app, whatsnew.entries()[:1])
app.push(wn)
first = next(i for i in wn.items if not i.header)
first.action()
check(app.dialog is not None and app.dialog.text == i18n.tr(whatsnew.entries()[0][1][0]))
app.dialog = None
print(f"all {ok} 1.13 checks passed")
