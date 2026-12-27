"""The drop folder: files are never moved out of it; installing hard-links them
into Xenia (or copies them). Run:  python3 tests/test_dropfolder.py"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
sys.path.insert(0, str(HERE))
import test_core as tc  # noqa: E402

from xenia_manager import content, xbox  # noqa: E402
from xenia_manager import platform as P  # noqa: E402

ok = 0


def check(cond, msg=""):
    global ok
    assert cond, msg
    ok += 1


TID = "41560817"
check(P.INBOX_DIR == P.USERDATA / "updates_dlc" / "xbox360-content")
check(P.INBOX_UPDATES == P.INBOX_DIR / "updates" and P.INBOX_DLC == P.INBOX_DIR / "dlc")
content.prepare_inbox()
check(P.INBOX_UPDATES.is_dir() and P.INBOX_DLC.is_dir() and (P.INBOX_DIR / "README.txt").is_file())
check("never moves" in (P.INBOX_DIR / "README.txt").read_text())

tu = P.INBOX_UPDATES / "Some Game TU2"
dlc = P.INBOX_DLC / "maps" / "Map Pack"
tc.make_stfs(tu, TID, xbox.TYPE_TU, "Title Update 2")
tc.make_stfs(dlc, TID, xbox.TYPE_DLC, "Map Pack")
before = {p: p.read_bytes() for p in (tu, dlc)}
check(sorted(p.name for p, _ in content.inbox(TID)) == ["Map Pack", "Some Game TU2"])

# install from the drop folder: linked, the files stay where they are, unchanged
items = [content.install(p, link=True) for p, _ in content.inbox(TID)]
for it in items:
    src = tu if it.content_type == xbox.TYPE_TU else dlc
    check(src.exists() and src.read_bytes() == before[src], src)                 # never moved or changed
    check(os.path.samefile(src, it.path), it.path)                               # the same file: a hard link
    check(it.path.is_relative_to(P.content_root() / P.SHARED_XUID / TID))
check(content.inbox(TID) == [] and content.inbox() == [])                        # installed: not waiting
# switching off and on again keeps the link (a rename on the same drive)
t = [i for i in items if i.content_type == xbox.TYPE_TU][0]
t = content.set_enabled(t, False)
check(os.path.samefile(tu, t.path) and content.inbox(TID) == [])
t = content.set_enabled(t, True)
check(os.path.samefile(tu, t.path))
# removing it in Xenia Manager removes only Xenia's link; your file stays, waiting again
content.remove(t)
check(not t.path.exists() and tu.exists() and tu.read_bytes() == before[tu])
check([p.name for p, _ in content.inbox(TID)] == ["Some Game TU2"])
# a file deleted from the drop folder stays installed
d = [i for i in items if i.content_type == xbox.TYPE_DLC][0]
dlc.unlink()
check(d.path.exists() and d.path.read_bytes() == before[dlc])

# where a hard link can't be made (another drive, exFAT): copied, never moved
real_link = os.link
os.link = lambda *a, **k: (_ for _ in ()).throw(OSError(18, "Invalid cross-device link"))
try:
    it = content.install(tu, link=True)
finally:
    os.link = real_link
check(tu.exists() and it.path.exists() and not os.path.samefile(tu, it.path))
check(it.path.read_bytes() == before[tu])
check([p.name for p, _ in content.inbox(TID)] == ["Some Game TU2"])   # a copy: the original still lists
content.remove(it)

# an extracted update folder is linked file by file
folder = P.INBOX_UPDATES / "extracted"
(folder / "sub").mkdir(parents=True)
(folder / "default.xexp").write_bytes(b"XEX2" + b"\0" * 64)
(folder / "sub" / "data.bin").write_bytes(b"x" * 100)
dest = P.content_root() / "linktest"
check(content._link(folder, dest))
check(os.path.samefile(folder / "sub" / "data.bin", dest / "sub" / "data.bin"))
check((folder / "default.xexp").exists())

# the drop folder before 1.16.12 is still read, and never emptied either
old = P.OLD_INBOX_DIR / "Old DLC"
tc.make_stfs(old, TID, xbox.TYPE_DLC, "Old DLC")
check("Old DLC" in [p.name for p, _ in content.inbox(TID)])
it = content.install(old, link=True)
check(old.exists() and os.path.samefile(old, it.path) and "Old DLC" not in [p.name for p, _ in content.inbox(TID)])

# it is removed only when nothing but our README and empty folders is in it
OLD = P.OLD_INBOX_DIR
ours = "Xenia Manager drop folder\n-------------------------\nCopy Xbox 360 DLC...\n"
(OLD / "README.txt").write_text(ours)
content.prepare_inbox()
check(old.exists() and (OLD / "README.txt").exists())                # your file is there: untouched
old.unlink()
(OLD / "sub" / "deeper").mkdir(parents=True)
(OLD / "sub" / "deeper" / ".hidden").write_text("mine")
content.prepare_inbox()
check((OLD / "sub" / "deeper" / ".hidden").exists() and (OLD / "README.txt").exists())
(OLD / "sub" / "deeper" / ".hidden").unlink()
(OLD / "README.txt").write_text("my own notes")
content.prepare_inbox()
check((OLD / "README.txt").read_text() == "my own notes")            # a README that isn't ours
(OLD / "README.txt").write_text(ours)
content.prepare_inbox()
check(not OLD.exists() and P.INBOX_UPDATES.is_dir() and P.INBOX_DLC.is_dir())
content.prepare_inbox()                                              # not made again
check(not OLD.exists())
elsewhere = P.USERDATA / "elsewhere"
elsewhere.mkdir()
OLD.symlink_to(elsewhere)
content.prepare_inbox()
check(OLD.is_symlink() and elsewhere.is_dir())                       # a link the user made
OLD.unlink()

print(f"all {ok} drop folder checks passed")
