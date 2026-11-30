"""Title update matching: reading default.xexp inside STFS packages and
comparing with the installed game's XEX signature, like Xenia does.

Run from the repo root:  python3 tests/test_titleupdates.py
"""

import hashlib
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fakepygame"))
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402  (temp XM_USERDATA, XM_PLATFORM=batocera)

from xenia_manager import content, library, xbox  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


TID = "4D53085B"
SIG_A = bytes(range(256))                     # "retail disc" signature
SIG_B = bytes(255 - b for b in range(256))    # another region / revision


def game_xex(sig: bytes) -> bytes:
    h = bytearray(0x400)
    h[0:4] = b"XEX2"
    struct.pack_into(">III", h, 0x8, 0x400, 0, 0x200)        # header size, reserved, security offset
    struct.pack_into(">I", h, 0x14, 1)
    struct.pack_into(">II", h, 0x18, 0x00040006, 0x100)      # execution info
    struct.pack_into(">IIII", h, 0x100, 0x1234, 0, 0, int(TID, 16))
    h[0x208:0x308] = sig
    return bytes(h)


def xexp_for(sig: bytes) -> bytes:
    h = bytearray(0x1800)                                     # spans two STFS blocks
    h[0:4] = b"XEX2"
    struct.pack_into(">I", h, 0x4, 0x40)                      # XEX_MODULE_PATCH_DELTA
    struct.pack_into(">I", h, 0x14, 1)
    struct.pack_into(">II", h, 0x18, 0x000005FF, 0x1100)      # descriptor in the 2nd block
    struct.pack_into(">III", h, 0x1100, 0x70, 0x20000002, 0x20000000)
    h[0x110C:0x1120] = hashlib.sha1(sig).digest()
    return bytes(h)


def make_package(path: Path, files: dict, mode: str = "ro", name: str = "Title Update 1",
                 ctype: int = xbox.TYPE_TU) -> None:
    """mode: 'ro' read-only contiguous, 'chain' read-only with blocks out of
    order, 'rw' two hash tables per level using the secondary one."""
    per_table = 1 if mode in ("ro", "chain") else 2
    base = 0xA000

    def off(i):  # independent of the reader: single level-0 table for < 170 blocks
        return base + (i + per_table) * 0x1000

    nxt = {}
    data = {}
    entries = []
    block = 1
    for fname, payload in files.items():
        nblk = (len(payload) + 0xFFF) // 0x1000
        blocks = list(range(block, block + nblk))
        if mode == "chain":
            blocks = blocks[::-1]                               # stored back to front
        for j, b in enumerate(blocks):
            data[b] = payload[j * 0x1000:(j + 1) * 0x1000].ljust(0x1000, b"\0")
            nxt[b] = blocks[j + 1] if j + 1 < len(blocks) else 0xFFFFFF
        e = bytearray(0x40)
        e[:len(fname)] = fname.encode()
        e[0x28] = len(fname) | (0x40 if mode == "ro" else 0)
        e[0x29:0x2C] = nblk.to_bytes(3, "little")
        e[0x2C:0x2F] = nblk.to_bytes(3, "little")
        e[0x2F:0x32] = blocks[0].to_bytes(3, "little")
        struct.pack_into(">H", e, 0x32, 0xFFFF)
        struct.pack_into(">I", e, 0x34, len(payload))
        entries.append(bytes(e))
        block += nblk
    total = block
    data[0] = b"".join(entries).ljust(0x1000, b"\0")
    nxt[0] = 0xFFFFFF

    h = bytearray(base)
    h[0:4] = b"LIVE"
    struct.pack_into(">I", h, 0x340, 0x971A)
    struct.pack_into(">I", h, 0x344, ctype)
    struct.pack_into(">I", h, 0x360, int(TID, 16))
    n = name.encode("utf-16-be")
    h[0x411:0x411 + len(n)] = n
    vd = bytearray(0x24)
    vd[0] = 0x24
    vd[2] = 1 if per_table == 1 else 2          # read-only / root uses secondary table
    struct.pack_into("<H", vd, 3, 1)
    vd[5:8] = (0).to_bytes(3, "little")
    struct.pack_into(">I", vd, 0x1C, total)
    h[0x379:0x379 + 0x24] = vd

    out = bytearray(h) + bytearray(off(total))
    table = bytearray(0x1000)
    for b, v in nxt.items():
        struct.pack_into(">I", table, b * 0x18 + 0x14, 0x80000000 | v)
    if per_table == 1:
        out[base:base + 0x1000] = table
    else:
        out[base:base + 0x1000] = b"\xEE" * 0x1000          # stale primary table
        out[base + 0x1000:base + 0x2000] = table             # active secondary table
    for b, payload in data.items():
        out[off(b):off(b) + 0x1000] = payload
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))


# ---- reading packages ---------------------------------------------------------------
tmp = P.USERDATA / "pkgs"
for mode in ("ro", "chain", "rw"):
    pkg = tmp / f"tu_{mode}"
    make_package(pkg, {"default.xexp": xexp_for(SIG_A), "readme.txt": b"hi"}, mode)
    with xbox.Stfs(pkg) as s:
        names = sorted(e["name"] for e in s.entries())
        check(names == ["default.xexp", "readme.txt"], (mode, names))
        check(s.read_file("DEFAULT.XEXP") == xexp_for(SIG_A), mode)
        check(s.read_file("readme.txt") == b"hi")
    files = content.package_files(pkg)
    check(files == [("default.xexp", len(xexp_for(SIG_A))), ("readme.txt", 2)], (mode, files))
    check(xbox.title_update_target(pkg) == hashlib.sha1(SIG_A).hexdigest(), mode)

# ---- the installed game -----------------------------------------------------------
orig = tc.make_xex
tc.make_xex = lambda title_id: game_xex(SIG_A)
P.ROMS_DIR.mkdir(parents=True, exist_ok=True)
iso = P.ROMS_DIR / "Halo Reach.iso"
tc.make_iso(iso, TID)
tc.make_xex = orig
check(xbox.read_iso(iso) == TID)
check(xbox.game_signature_digest(iso) == hashlib.sha1(SIG_A).hexdigest())
folder = P.ROMS_DIR / "Reach JP"
folder.mkdir()
(folder / "default.xex").write_bytes(game_xex(SIG_B))
check(xbox.game_signature_digest(folder / "default.xex") == hashlib.sha1(SIG_B).hexdigest())

right = tmp / "tu_ro"
wrong = tmp / "tu_wrong"
make_package(wrong, {"default.xexp": xexp_for(SIG_B)}, "ro", name="Title Update 2 (JP)")
check(content.matches_game(right, iso) is True)
check(content.matches_game(wrong, iso) is False)
check(content.matches_game(wrong, folder / "default.xex") is True)
zar = P.ROMS_DIR / "Halo [4D53085B].zar"
zar.write_bytes(b"zz")
check(content.matches_game(right, zar) is None)                       # can't read .zar
broken = tmp / "tu_broken"
make_package(broken, {"notes.txt": b"x"}, "ro")
check(content.matches_game(broken, iso) is None)                      # no .xexp in it

# ---- installing: a wrong-version update doesn't replace a matching one ---------------
it1 = content.install(right, game_path=iso)
check(it1.enabled)
it2 = content.install(wrong, game_path=iso)
check(not it2.enabled, "wrong version should be installed switched off")
tus = content.list_items(TID, xbox.TYPE_TU)
check([t.display_name for t in tus if t.enabled] == ["Title Update 1"], tus)
make_package(tmp / "tu_new", {"default.xexp": xexp_for(SIG_A)}, "rw", name="Title Update 3")
it3 = content.install(tmp / "tu_new", game_path=iso)
check(it3.enabled and [t.display_name for t in content.list_items(TID, xbox.TYPE_TU) if t.enabled] == ["Title Update 3"])

# ---- what the Title updates screen shows -----------------------------------------------
from xenia_manager.ui import core, screens  # noqa: E402
app = core.App("XM", bigscreen=True)
app.games = library.scan(force=True)
game = next(g for g in app.games if g.path == str(iso))
scr = screens.ContentScreen(app, game, xbox.TYPE_TU)
app.push(scr)
rows = [(i.label, i.value()) for i in scr.items if not i.header and i.value]
labels = [r[0] for r in rows]
check(labels.index("Title Update 3") < labels.index("Title Update 2 (JP)"), labels)   # matching first
vals = dict(rows)
check(vals["Title Update 3"] == "On  |  Matches" and vals["Title Update 1"] == "Off  |  Matches", vals)
check(vals["Title Update 2 (JP)"] == "Off  |  Wrong version", vals)
row = next(i for i in scr.items if i.label == "Title Update 2 (JP)")
check("different version" in row.hint)
app.call(row.action)                                   # turning on a wrong version asks first
check(app.dialog is not None and "Turn it on anyway" in app.dialog.text)
check(not any(t.enabled for t in content.list_items(TID, xbox.TYPE_TU) if t.display_name.endswith("(JP)")))
app.dialog = None

# ---- deleting the ones that don't match --------------------------------------------------
dele = next(i for i in scr.items if i.label.startswith("Delete updates that don't match"))
check(dele.label.endswith("(1)"), dele.label)
app.call(dele.action)
check(app.dialog is not None and "Title Update 2 (JP)" in app.dialog.text)
yes = app.dialog.buttons[0][1]
yes()
left = [t.display_name for t in content.list_items(TID, xbox.TYPE_TU)]
check(sorted(left) == ["Title Update 1", "Title Update 3"], left)       # matching ones kept
scr.build()
check(not any(i.label.startswith("Delete updates") for i in scr.items))

print(f"all {ok} title update checks passed")
