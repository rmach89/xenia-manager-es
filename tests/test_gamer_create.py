"""Creating gamer profiles, reading gamertags, and the on-screen keyboard.

The Account format was cross-checked against Xenia's own encrypt/decrypt
code (profile_manager.cc) compiled as-is: each side reads the other's files.

Run from the repo root:  python3 tests/test_gamer_create.py
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fakepygame"))
import test_core as tc  # noqa: E402,F401  (sets XM_USERDATA to a temp dir)

os.environ["XM_PLATFORM"] = "hippos"
from xenia_manager import gamer  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

P.detect_os.cache_clear()
ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


# ---- Account file -------------------------------------------------------------------
info = gamer.new_account_info("Master Chief")
check(len(info) == 0x17C and gamer.account_gamertag(info) == "Master Chief")
check(info[8:10] == b"\0M")                                      # UTF-16 big-endian at 0x08
f = gamer.encrypt_account(info)
check(len(f) == 0x194, len(f))
check(gamer.decrypt_account(f) == info)
check(gamer.encrypt_account(info) != f)                          # random confounder
bad = bytearray(f)
bad[0x40] ^= 1
check(gamer.decrypt_account(bytes(bad)) is None)                 # tampered: rejected
check(gamer.decrypt_account(f[:0x100]) is None)
# 15 characters max (the 16th slot is the terminator)
check(gamer.account_gamertag(gamer.new_account_info("A" * 20)) == "A" * 15)


# a devkit-key Account (what some imported profiles use) reads too
def devkit_encrypt(info: bytes) -> bytes:
    key = gamer.ACCOUNT_KEYS[1]
    plain = b"\xfd" * 8 + info
    digest = gamer._hmac(key, plain)[:16]
    return digest + gamer._rc4(gamer._hmac(key, digest)[:16], plain)


check(gamer.account_gamertag(gamer.decrypt_account(devkit_encrypt(gamer.new_account_info("Dev")))) == "Dev")

# a known vector: RC4 key "Key", plaintext "Plaintext"
check(gamer._rc4(b"Key", b"Plaintext").hex() == "bbf316e8d940af0ad3")

# ---- gamertag rules (Xenia's IsGamertagValid) ---------------------------------------------
for good in ("Player", "Master Chief", "A1", "x", "abcdefghijklmno"):
    check(gamer.valid_gamertag(good), good)
for badname in ("", "1Player", " Lead", "Two  Spaces", "Trail ", "abcdefghijklmnop", "Dash-Name", "Émile"):
    check(not gamer.valid_gamertag(badname), badname)

# ---- creating ---------------------------------------------------------------------------
root = P.content_root()
p = gamer.create_profile("  Player One ")
check(p.gamertag == "Player One" and p.label == "Player One")
check(p.xuid.startswith("E03") and len(p.xuid) == 16, p.xuid)
check(p.path == root / p.xuid / "FFFE07D1" / "00010000" / p.xuid)
check((p.path / "Account").stat().st_size == 0x194)
check([q.xuid for q in gamer.profiles()] == [p.xuid])
for name, msg in (("player one", "already"), ("9lives", "starts with a letter")):
    try:
        gamer.create_profile(name)
        check(False, name)
    except ValueError as e:
        check(msg in str(e), str(e))
q = gamer.create_profile("Arbiter")
check({x.gamertag for x in gamer.profiles()} == {"Player One", "Arbiter"} and q.xuid != p.xuid)
check(q.gamerscore() == (0, 0) and q.titles() == [])               # no GPD until Xenia signs in
# a profile without a readable Account still lists, by ID
r = root / "E030000000000042" / "FFFE07D1" / "00010000" / "E030000000000042"
r.mkdir(parents=True)
(r / "Account").write_bytes(b"\0" * 0x194)
odd = next(x for x in gamer.profiles() if x.xuid == "E030000000000042")
check(odd.gamertag is None and odd.label == "Profile E030000000000042")

# ---- the screen and the on-screen keyboard --------------------------------------------------
from xenia_manager.ui import core, screens  # noqa: E402

app = core.App("XM", bigscreen=True)
scr = screens.GamerProfilesScreen(app)
app.push(scr)
labels = [i.label for i in scr.items]
check(labels[0] == "Create a gamer profile" and "Player One" in labels and "Arbiter" in labels, labels)
app.call(scr.items[0].action)
kb = app.dialog
check(isinstance(kb, core.TextInput))


def press(*acts):
    for a in acts:
        kb.handle(app, a)


# "Cortana": C is row 0 col 2
press(core.RIGHT, core.RIGHT, core.ACCEPT)                       # C
press(core.OPTIONS)                                              # lower case
kb.row, kb.col = 1, 4
press(core.ACCEPT)                                               # o
kb.row, kb.col = 1, 7
press(core.ACCEPT)                                               # r
kb.row, kb.col = 1, 9
press(core.ACCEPT)                                               # t
kb.row, kb.col = 0, 0
press(core.ACCEPT)                                               # a
kb.row, kb.col = 1, 3
press(core.ACCEPT, core.ACCEPT)                                  # n n
press(core.BACK)                                                 # B deletes one
kb.row, kb.col = 0, 0
press(core.ACCEPT)                                               # a
check(kb.value == "Cortana", kb.value)
check(kb.grid()[-1] == ["Space", "Delete", "Done", "Cancel"])
for _ in range(20):
    kb.type("x")
check(len(kb.value) == 15)                                       # stops at 15
kb.value = "Cortana"
kb.type("-")
check(kb.value == "Cortana")                                     # only letters, numbers, spaces
kb.row, kb.col = 4, 2
press(core.ACCEPT)                                               # Done
check(kb.closed)
check(any(x.gamertag == "Cortana" for x in gamer.profiles()))
check(app.dialog is not None and app.dialog.title == "Profile created", app.dialog and app.dialog.title)
app.dialog = None
app.refresh()
check("Cortana" in [i.label for i in app.stack[-1].items])

# a bad name shows the reason instead of crashing
app.call(app.stack[-1].items[0].action)
app.dialog.value = "Cortana"
app.dialog.finish(app)
check(app.dialog.title.startswith("!") and "already" in app.dialog.text, app.dialog.text)
app.dialog = None

# B on an empty box cancels
app.call(app.stack[-1].items[0].action)
kb = app.dialog
press(core.BACK)
check(kb.closed)
app.dialog = None


# a real keyboard types straight in
class Ev:
    def __init__(self, key, uni=""):
        self.key, self.unicode = key, uni


import pygame  # noqa: E402

app.call(app.stack[-1].items[0].action)
kb = app.dialog
for ch in "Sgt Johnson":
    kb.key(app, Ev(0, ch))
kb.key(app, Ev(pygame.K_BACKSPACE))
kb.key(app, Ev(0, "n"))
check(kb.value == "Sgt Johnson")
check(kb.key(app, Ev(pygame.K_LEFT)) == core.LEFT)               # arrows still move the selection
kb.key(app, Ev(pygame.K_RETURN))
check(any(x.gamertag == "Sgt Johnson" for x in gamer.profiles()))

print(f"all {ok} gamer profile creation checks passed")
