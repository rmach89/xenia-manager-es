"""MANIFEST.txt lists every file install.sh copies, for its file-by-file
fallback download. Run from the repo root:  python3 tests/test_manifest.py
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
want = subprocess.run(["git", "ls-files", "app/xenia_manager", "app/bin", "assets", "integration",
                       "uninstall.sh", "LICENSE", "CREDITS.md", "README.md", "CHANGELOG.md"],
                      cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
want = sorted(f for f in want if "__pycache__" not in f)
have = sorted(l for l in (ROOT / "MANIFEST.txt").read_text().split("\n") if l)
missing, extra = set(want) - set(have), set(have) - set(want)
assert not missing and not extra, f"MANIFEST.txt out of date. missing={sorted(missing)} extra={sorted(extra)}"
print(f"MANIFEST.txt lists all {len(have)} files")
