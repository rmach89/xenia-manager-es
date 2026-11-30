"""Rebuild extras/fonts/xm-chinese.otf: Noto Sans CJK SC Bold cut down to the
characters Xenia Manager's Chinese text uses (only downloaded by systems with
no Chinese font). Needs fontTools and the Noto Sans CJK Bold collection:
    python3 tools/build_chinese_font.py [/path/to/NotoSansCJK-Bold.ttc]
"""
import json
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
from xenia_manager import i18n  # noqa: E402

src = sys.argv[1] if len(sys.argv) > 1 else "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
text = set()
for v in json.loads((ROOT / "app/xenia_manager/locale/zh-CN.json").read_text()).values():
    text |= set(v)
for v in i18n.LANGUAGES.values():
    text |= set(v)
cps = {ord(c) for c in text if c != "\n"}
cps |= set(range(0x20, 0x7F)) | set(range(0xA0, 0x180)) | set(range(0x2010, 0x2028)) \
    | set(range(0x3000, 0x3020)) | set(range(0xFF01, 0xFF5F))
f = TTFont(src, fontNumber=2)                       # face 2: Simplified Chinese
assert "SC" in f["name"].getDebugName(1), f["name"].getDebugName(1)
opts = subset.Options()
opts.layout_features = ["*"]
opts.name_IDs = ["*"]
opts.notdef_outline = True
opts.hinting = False
opts.drop_tables += ["vhea", "vmtx", "VORG"]
s = subset.Subsetter(opts)
s.populate(unicodes=cps)
s.subset(f)
names = {1: "XM Chinese", 16: "XM Chinese", 2: "Bold", 4: "XM Chinese Bold", 6: "XMChinese-Bold",
         3: "2.004;XM;XMChinese-Bold (subset of Noto Sans CJK SC Bold)"}
for rec in f["name"].names:
    if rec.nameID in names:
        rec.string = names[rec.nameID]
f["CFF "].cff.fontNames = ["XMChinese-Bold"]
out = ROOT / "extras/fonts/xm-chinese.otf"
f.save(out)
print(f"{out}: {len(cps)} characters, {out.stat().st_size} bytes")
