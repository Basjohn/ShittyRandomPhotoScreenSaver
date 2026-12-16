"""Everything about a name in one call: where it is defined (with its source), who uses it, its tests, its docs.

    python tools/code_lookup.py NAME [NAME ...] [--body N] [--uses N]
    python tools/code_lookup.py PATH [PATH ...]           a code file's outline instead of the whole file

Why it exists (measured 16 Dec 2026 over 60 agent transcripts): half of all turns only navigate, and a turn re-reads the
whole context, so search-then-open costs far more than what either prints. Ask for several names at once.

NAME may be ``Class.method``. Python is parsed; C++, GLSL (also inside Python strings) and QML are matched by the shape
of a definition. Uses are by name, not by type. It reads the checkout it is run from, so it works in a worktree; there is
no index to go stale.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

CODE = {".py", ".cpp", ".h", ".hpp", ".c", ".qml", ".vert", ".frag", ".comp", ".glsl", ".inc"}
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
WIDTH = 150


def _git(root: Path, *args: str) -> str:
    run = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    if run.returncode > 1:                                    # 1 is "nothing found"
        raise SystemExit(run.stderr.strip())
    return run.stdout


def _grep(root: Path, *patterns: str, regex: bool = False) -> list[tuple[str, int, str]]:
    flags = ["-nIE"] if regex else ["-nIwF"]
    rows = []
    for line in _git(root, "grep", "--untracked", *flags, *(a for p in patterns for a in ("-e", p))).splitlines():
        path, number, text = line.split(":", 2)
        rows.append((path, int(number), text))
    return rows


@lru_cache(maxsize=None)
def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


@lru_cache(maxsize=None)
def _nodes(path: Path) -> list[tuple[str, ast.AST]]:
    """(qualified name, node) of every def, class and module or class level assignment, outermost first."""
    try:
        tree = ast.parse("\n".join(_lines(path)))
    except (SyntaxError, ValueError):
        return []
    found = []

    def walk(body, prefix, inside_function):
        for node in body:
            if isinstance(node, DEFS):
                found.append((prefix + node.name, node))
                walk(node.body, prefix + node.name + ".", inside_function or not isinstance(node, ast.ClassDef))
            elif isinstance(node, (ast.Assign, ast.AnnAssign)) and not inside_function:
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    for part in target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]:
                        if isinstance(part, ast.Name):
                            found.append((prefix + part.id, node))
            elif isinstance(node, (ast.If, ast.Try, ast.With)):
                walk([*node.body, *getattr(node, "orelse", []), *getattr(node, "finalbody", [])], prefix,
                     inside_function)
    walk(tree.body, "", False)
    return found


def _first(node) -> int:
    return min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])


def _enclosing(path: Path, number: int) -> str:
    inner = [name for name, node in _nodes(path) if isinstance(node, DEFS) and _first(node) <= number <= node.end_lineno]
    return inner[-1] if inner else ""


def _signature(path: Path, node) -> str:
    if not isinstance(node, DEFS):
        return _lines(path)[node.lineno - 1].strip()
    return re.sub(r"\s+", " ", " ".join(_lines(path)[node.lineno - 1:max(node.lineno, node.body[0].lineno - 1)])).split(
        '"""')[0].strip()


def _outline(path: Path, nodes) -> list[str]:
    out, seen = [], set()
    for name, node in nodes:
        if id(node) not in seen and (isinstance(node, DEFS) or name.count(".") == 0):
            seen.add(id(node))                                # ``A, B = 1, 2`` is one line
            doc = (ast.get_docstring(node) or "").split("\n")[0] if isinstance(node, DEFS) else ""
            out.append(f"  {_first(node)}-{node.end_lineno}  {'  ' * name.count('.')}{_signature(path, node)}"[:WIDTH]
                       + (f"  # {doc}"[:90] if doc else ""))
    return out


def _show(path: Path, first: int, last: int, limit: int) -> list[str]:
    body = [f"{n}\t{_lines(path)[n - 1]}" for n in range(first, min(last, first + limit - 1) + 1)]
    return body + ([f"  ... to line {last} (--body {last - first + 1} shows it all)"] if last - first + 1 > limit else [])


def _shaped(name: str) -> re.Pattern:
    """A C++, GLSL or QML definition of ``name`` on one line."""
    n = re.escape(name)
    return re.compile(rf"^\s*(?:#define\s+{n}\b|(?:class|struct|enum(?:\s+class)?|namespace|union)\s+{n}\b[^;]*$"
                      rf"|function\s+{n}\s*\(|(?:readonly\s+|required\s+|default\s+)*property\s+\S+\s+{n}\b|signal\s+{n}\b"
                      rf"|id:\s*{n}\b|(?!return\b|else\b|new\b|throw\b|delete\b)(?:[\w:<>,*&\[\]]+\s+)+[*&]?(?:\w+::)*{n}"
                      rf"\s*(?:\([^;]*$|\([^;]*\)\s*(?:const\s*)?(?:noexcept\s*)?{{.*$|=.*|\[.*|;\s*(?://.*)?$))")


def _block_end(lines: list[str], first: int) -> int:
    """The last line of the braces that open at or just after ``first`` (1-based), or ``first`` itself."""
    depth, opened = 0, False
    for n in range(first, min(len(lines), first + 600) + 1):
        for c in re.sub(r"//.*|\"[^\"]*\"", "", lines[n - 1]):
            depth += (c == "{") - (c == "}")
            opened |= c == "{"
        if opened and depth <= 0:
            return n
        if not opened and (n - first >= 6 or ";" in lines[n - 1]):
            return first if n - first >= 6 else n
    return first


def _callees(root: Path, path: Path, node, name: str) -> list[str]:
    called = {f.id if isinstance(f, ast.Name) else f.attr for c in ast.walk(node) if isinstance(c, ast.Call)
              for f in [c.func] if isinstance(f, (ast.Name, ast.Attribute))}
    called = {c for c in called if len(c) > 3 and c != name and not hasattr(str, c) and not hasattr(dict, c)}
    if not called:
        return []
    by_name: dict[str, list[str]] = {}
    for where, number, text in _grep(root, r"^\s*(def|class)\s+(" + "|".join(sorted(called)) + r")\b", regex=True):
        if where.endswith(".py") and not where.startswith("tests/"):
            by_name.setdefault(re.search(r"(?:def|class)\s+(\w+)", text).group(1), []).append(
                f"  {where}:{number}  {text.strip()}"[:WIDTH])
    here = path.relative_to(root).as_posix()
    rows = [next((r for r in found if here in r), found[0]) for found in by_name.values()
            if len(found) <= 3 or any(here in r for r in found)]
    return rows[:14]


def lookup(root: Path, wanted: str, body: int, uses: int) -> list[str]:
    name = wanted.rsplit(".", 1)[-1]
    hits = _grep(root, name)
    out, defined = [f"===== {wanted}"], set()
    shape = _shaped(name)
    for path in dict.fromkeys(p for p, _, _ in hits if Path(p).suffix in CODE):
        full = root / path
        if path.endswith(".py"):
            for qualified, node in _nodes(full):
                if qualified != wanted and not qualified.endswith("." + wanted):
                    continue
                first, last = _first(node), node.end_lineno
                defined.update((path, n) for n in range(first, node.lineno + 1))
                out.append(f"DEFINED {path}:{first}-{last}  {qualified}")
                if isinstance(node, ast.ClassDef) and last - first + 1 > body:
                    inside = [(q, n) for q, n in _nodes(full) if q.startswith(qualified + ".")]
                    head = min(13, body, node.body[0].end_lineno - first + 1)
                    out += _show(full, first, first + head - 1, head) + _outline(full, inside)
                else:
                    out += _show(full, first, last, body)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    calls = _callees(root, full, node, name)
                    out += ["CALLS", *calls] if calls else []
        if "." in wanted:
            continue
        for where, number, text in hits:
            if where == path and (path, number) not in defined and shape.match(text):
                if path.endswith(".py") and re.match(r"\s*(?:from|import|def|class|return|if|for|with|raise|assert)\b", text):
                    continue
                last = _block_end(_lines(full), number)
                defined.add((path, number))
                out.append(f"DEFINED {path}:{number}-{last}")
                out += _show(full, number, last, body)
    if not defined:
        out.append("NO DEFINITION BY THAT NAME (uses below are text matches)" if hits else "not found")
    if "." in wanted:                          # a method: only where it is called or read from an object, or named whole
        member = re.compile(rf"\.{re.escape(name)}\b")
        hits = [row for row in hits if member.search(row[2])]
    groups: dict[str, list[str]] = {"USES": [], "TESTS": [], "DOCS": []}
    importers, data = [], []
    for path, number, text in hits:
        if (path, number) in defined:
            continue
        suffix = Path(path).suffix
        if suffix in CODE and re.match(r"\s*(?:from\s+\S+\s+import|import)\b", text):
            importers.append(path)
        elif suffix in CODE:
            inside = _enclosing(root / path, number) if suffix == ".py" else ""
            kind = "TESTS" if path.startswith("tests/") else "USES"
            groups[kind].append(f"  {path}:{number}  {f'[{inside}] ' if inside else ''}{text.strip()}"[:WIDTH])
        elif suffix == ".md":
            groups["DOCS"].append(f"  {path}:{number}  {text.strip()}"[:WIDTH])
        else:
            data.append(path)
    for kind, limit in (("USES", uses), ("TESTS", max(4, uses // 3)), ("DOCS", max(3, uses // 5))):
        rows = groups[kind]
        if rows:
            out.append(f"{kind} ({len(rows)})" + (f", first {limit}" if len(rows) > limit else ""))
            out += rows[:limit]
    if importers:
        names = list(dict.fromkeys(importers))
        out.append(f"IMPORTED BY ({len(names)}) " + ", ".join(names[:12]) + (" ..." if len(names) > 12 else ""))
    if data:
        names = list(dict.fromkeys(data))
        out.append(f"ALSO IN ({len(names)}) " + ", ".join(names[:6]) + (" ..." if len(names) > 6 else ""))
    return out


def outline(root: Path, path: Path) -> list[str]:
    lines = _lines(path)
    out = [f"===== {path.relative_to(root).as_posix() if path.is_relative_to(root) else path} ({len(lines)} lines)"]
    if path.suffix == ".py":
        return out + _outline(path, _nodes(path))
    start = re.compile(r"^\s*(?:class|struct|enum|namespace|function|property|signal|uniform|#define)\b|^[\w:<>*&,\s]+\([^;]*$"
                       r"|^#{1,4} ")
    return out + [f"  {n}  {text.strip()}"[:WIDTH] for n, text in enumerate(lines, 1) if start.match(text)]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("targets", nargs="+", metavar="NAME|PATH")
    parser.add_argument("--body", type=int, default=70, help="most lines of a definition to print (70)")
    parser.add_argument("--uses", type=int, default=24, help="most uses to print (24)")
    args = parser.parse_args(argv)
    root = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    for stream in (sys.stdout,):
        stream.reconfigure(encoding="utf-8", errors="replace")
    for target in args.targets:
        path = Path(target) if Path(target).is_absolute() else Path.cwd() / target
        print("\n".join(outline(root, path) if path.is_file() else lookup(root, target, args.body, args.uses)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
