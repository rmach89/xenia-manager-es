#!/usr/bin/env python3
"""List every piece of text Xenia Manager shows, for translators.

Reads the source (no imports needed for the screens) and writes
app/xenia_manager/locale/en.json: {"English text": ""}. Text built at run
time becomes a template: f"Play with {label}" -> "Play with {0}".

  python3 tools/i18n_extract.py          write en.json
  python3 tools/i18n_extract.py --check  exit 1 if en.json is out of date
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "app" / "xenia_manager"
OUT = PKG / "locale" / "en.json"

# whole files whose text is all on screen (except what's skipped below)
UI_FILES = [PKG / "ui" / "screens.py", PKG / "ui" / "core.py", PKG / "ui" / "app.py"]
# elsewhere: only text in these calls / tables
DATA_FILES = [p for p in PKG.glob("*.py") if p.name not in ("i18n.py",)]
SHOWN_CALLS = {"Setting", "ValueError", "RuntimeError", "FileNotFoundError", "PermissionError",
               "_c", "Item", "message", "confirm", "toast", "ask_text", "ChoiceScreen", "task", "Dialog",
               "OSError", "XMError"}
# functions in other modules that build text for the screens: all their text is shown
SHOWN_FUNCS = {"fmt_duration", "summary", "label", "license_label", "emulator_choices", "compat_label",
               "netplay_status", "os_label", "gamertag_label", "_game_file_label"}
SHOWN_NAMES = {"SECTIONS", "ARCADE_CHOICES", "AUTO_CHOICES", "GAME_SORTS", "STATE_HELP",
               "EMULATOR_LABELS", "LICENSE_LABELS", "CHOICES"}
SKIP_CALLS = {"debug", "info", "warning", "error", "exception", "critical", "getLogger", "get_path",
              "set_path", "setdefault", "startswith", "endswith", "split", "replace", "join", "strip",
              "rstrip", "lstrip", "format_map", "glob", "rglob", "open", "Path", "environ", "getenv",
              "which", "run", "Popen", "call", "check_output", "re", "compile", "match", "search",
              # (dict .get() defaults can be shown text, so "get" isn't skipped)
              "sub", "fullmatch", "findall", "strftime", "encode", "decode", "struct", "pack",
              "unpack", "pack_into", "unpack_from", "isinstance", "hasattr", "getattr", "setattr",
              "Request", "urlopen", "add_argument", "add_parser", "relative_to", "with_name",
              "with_suffix", "write_text", "read_text", "mkdir", "unlink", "rename", "partition",
              "rpartition", "index", "find", "count", "lower", "upper", "fromhex", "hex", "dumps",
              "loads", "translate", "makedirs", "exists", "walk", "_l", "Link", "Variant",
              "NetplayPaths", "_arg", "_get_key", "_set_keys", "load", "font", "SysFont", "Font",
              "set_caption", "Color", "event", "_wrap"}


def is_text(s: str) -> bool:
    """Looks like words a person reads (not a key, path, code or format)."""
    if not re.search(r"[A-Za-z]{2}", s):
        return False
    if re.fullmatch(r"[A-Za-z0-9_.\-+/]+", s) and not re.fullmatch(r"[A-Z][a-z]+", s):
        return False                                    # keys, ids, file names (but "Default", "Off")
    if "[tuple]" in s or "Queue" in s:
        return False                                    # type annotations
    if s.startswith(("/", "http", "$", ".", "%", "#", "xbox360", "xenia_", "--")):
        return False
    if re.search(r"\.(py|toml|json|zip|log|txt|cfg|sh|desktop|iso|xex)\b", s) and " " not in s.strip():
        return False
    return True


def text_template(t: str) -> bool:
    """is_text for a template: {n} parts don't count as text, but a template
    starting with {n} isn't mistaken for a file name or path."""
    stripped = re.sub(r"\{\d+\}", "", t)
    if t.startswith("{") and re.search(r"[A-Za-z]{2}", stripped):
        return is_text(stripped.lstrip(" .:-|()"))
    return is_text(stripped)


def renumber(t: str) -> str:
    """Number the {n} parts of a piece from {0}, in order."""
    seen: dict[str, str] = {}

    def sub(m):
        return "{" + seen.setdefault(m.group(1), str(len(seen))) + "}"
    return re.sub(r"(?<!\{)\{(\d+)\}(?!\})", sub, t)


def template(node: ast.AST) -> str | None:
    """A string node as translator text: f-string parts become {0}, {1}..."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out, n = [], 0
        for v in node.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value).replace("{", "{{").replace("}", "}}"))
            else:
                out.append("{" + str(n) + "}")
                n += 1
        return "".join(out)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        parts, n = [], 0
        for p in _flatten_add(node):
            t = template(p) if isinstance(p, (ast.Constant, ast.JoinedStr)) else None
            if t is None:
                parts.append("{" + str(n) + "}")
                n += 1
            else:
                # renumber the f-string's own fields after ours
                def bump(m, base=n):
                    return "{" + str(int(m.group(1)) + base) + "}"
                t2 = re.sub(r"(?<!\{)\{(\d+)\}(?!\})", bump, t)
                n += len(re.findall(r"(?<!\{)\{\d+\}(?!\})", t))
                parts.append(t2)
        return "".join(parts)
    return None


def _flatten_add(node: ast.AST) -> list[ast.AST]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _flatten_add(node.left) + _flatten_add(node.right)
    return [node]


def _call_name(node: ast.Call) -> str:
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""


class Collector(ast.NodeVisitor):
    def __init__(self, ui: bool):
        self.ui = ui
        self.depth_shown = 0       # inside a call / table whose text is shown
        self.found: dict[str, None] = {}

    def add(self, node: ast.AST) -> None:
        t = template(node)
        if t is None:
            return
        plain = t.replace("{{", "{").replace("}}", "}") if "{0}" not in t else t
        if text_template(plain):
            # parts of a "  |  " list are translated one by one
            for piece in plain.split("  |  "):
                piece = renumber(piece.strip("\n"))
                if text_template(piece) and not re.fullmatch(r"\{\d+\}", piece):
                    self.found[piece] = None

    # docstrings are never shown
    def _body(self, node):
        body = getattr(node, "body", [])
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
            body = body[1:]
        for b in body:
            self.visit(b)
        for x in getattr(node, "decorator_list", []) or []:
            self.visit(x)
        a = getattr(node, "args", None)
        if isinstance(a, ast.arguments):           # default values may be shown text
            for d in list(a.defaults) + [d for d in a.kw_defaults if d is not None]:
                self.visit(d)

    def _func(self, node):
        shown = node.name in SHOWN_FUNCS
        self.depth_shown += shown
        self._body(node)
        self.depth_shown -= shown

    visit_FunctionDef = visit_AsyncFunctionDef = _func
    visit_ClassDef = visit_Module = _body

    def visit_Call(self, node: ast.Call) -> None:
        name = _call_name(node)
        if name in SKIP_CALLS:
            return
        shown = name in SHOWN_CALLS
        self.depth_shown += shown
        self.generic_visit(node)
        self.depth_shown -= shown

    def visit_Assign(self, node: ast.Assign) -> None:
        targets = getattr(node, "targets", None) or [node.target]
        names = {t.id for t in targets if isinstance(t, ast.Name)}
        names |= {t.attr for t in targets if isinstance(t, ast.Attribute)}
        shown = bool(names & (SHOWN_NAMES | {"title", "subtitle", "text", "hint", "note", "kind"}))
        self.depth_shown += shown
        self.generic_visit(node)
        self.depth_shown -= shown

    visit_AnnAssign = visit_Assign

    def visit_Compare(self, node):          # "if x == 'abc'"
        return

    def visit_Subscript(self, node):        # d["key"]
        self.visit(node.value)

    def visit_Dict(self, node):             # keys aren't shown, values may be
        for v in node.values:
            if v is not None:
                self.visit(v)

    def visit_keyword(self, node):
        if node.arg in ("kind", "header_key", "key", "encoding", "errors", "mode", "sep", "pattern"):
            return
        self.visit(node.value)

    def visit_JoinedStr(self, node):
        if self.ui or self.depth_shown:
            self.add(node)

    def visit_BinOp(self, node):
        if isinstance(node.op, ast.Add) and any(isinstance(p, (ast.Constant, ast.JoinedStr))
                                                and isinstance(getattr(p, "value", ""), (str, list))
                                                for p in _flatten_add(node)):
            if self.ui or self.depth_shown:
                self.add(node)
                # pieces on their own too (conditional parts are drawn alone)
                for p in _flatten_add(node):
                    if isinstance(p, (ast.Constant, ast.JoinedStr)):
                        self.add(p)
                    else:
                        self.visit(p)
            return
        self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and (self.ui or self.depth_shown):
            self.add(node)


def collect() -> list[str]:
    found: dict[str, None] = {}
    for f in UI_FILES + DATA_FILES:
        c = Collector(ui=f in UI_FILES)
        c.visit(ast.parse(f.read_text(encoding="utf-8")))
        found.update(c.found)
    # what's new: each change note, and version headings stay as they are
    cl = ROOT / "CHANGELOG.md"
    if cl.is_file():
        for line in cl.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("- "):
                found[re.sub(r"\*\*(.+?)\*\*", r"\1", line.strip()[2:])] = None
            elif line.startswith("# "):
                found[line[2:].strip()] = None
    return sorted(found)


def main() -> int:
    keys = collect()
    data = {k: "" for k in keys}
    if "--check" in sys.argv:
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        if set(old) != set(data):
            print(f"en.json out of date: {len(set(data) - set(old))} new, {len(set(old) - set(data))} gone")
            return 1
        print(f"en.json up to date ({len(keys)} strings)")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(keys)} strings -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
