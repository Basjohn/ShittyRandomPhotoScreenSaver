"""After a cut: which imports and ``module.name`` reads point at something that is gone.

    python tools/lost_names.py [--against main]

Reads every Python file of this checkout and prints what it asks for that ``--against`` had and that is not here: also in
code this machine never runs, such as the Linux tests. Exit code 1 when something is.
"""
from __future__ import annotations

import argparse
import ast
from collections.abc import Container, Iterator, Mapping
from functools import cache
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
_DOTTED = re.compile(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)+")


def _git(*arguments: str) -> bytes:
    return subprocess.run(["git", *arguments], cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout


def files_here() -> dict[str, str]:
    """The tracked and the new files of this checkout."""
    listed = _git("ls-files", "--cached", "--others", "--exclude-standard", "*.py").decode().splitlines()
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in listed if (ROOT / name).is_file()}


class FilesAt(Mapping):
    """The Python files of a commit, each read when it is asked for."""

    def __init__(self, ref: str) -> None:
        self._ref = ref
        self._names = [name for name in _git("ls-tree", "-r", "--name-only", ref).decode().splitlines()
                       if name.endswith(".py")]

    def __getitem__(self, name: str) -> str:
        return _git("show", f"{self._ref}:{name}").decode("utf-8")

    def __iter__(self) -> Iterator[str]:
        return iter(self._names)

    def __len__(self) -> int:
        return len(self._names)


def _module_of(name: str) -> str:
    return name[:-3].replace("/", ".").removesuffix(".__init__")


def _of_the_module(tree: ast.Module) -> Iterator[ast.AST]:
    """Every node that runs when the module is imported: not what stands inside a function or a class."""
    waiting: list[ast.AST] = [tree]
    while waiting:
        node = waiting.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            waiting.extend(ast.iter_child_nodes(node))


def _given(tree: ast.Module) -> set[str]:
    """Every name the module has; ``*`` or ``__getattr__`` among them where that cannot be read."""
    found: set[str] = set()
    for node in _of_the_module(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            found.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            found.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
    by_word = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            found.update(node.names)
        by_word |= isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"globals", "setattr"}
    if by_word:                                         # names it makes out of words, wherever the words stand
        found.update(node.value for node in ast.walk(tree)
                     if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isidentifier())
    return found


def _read_out(text: str, modules: Container[str]) -> tuple[str, str] | None:
    """``package.module.name.more`` as (module, name), if a module begins it."""
    parts = text.split(".")
    for end in range(len(parts) - 1, 0, -1):
        if ".".join(parts[:end]) in modules:
            return ".".join(parts[:end]), parts[end]
    return None


def _asked(name: str, tree: ast.Module, modules: Container[str]) -> set[tuple[str, str]]:
    """Every ``(module, name)`` the file imports or reads; ``""`` where it asks for the module alone."""
    found: set[tuple[str, str]] = set()
    stands_for: dict[str, str] = {}
    reads: list[tuple[str, str]] = []
    whole: set[str] = set()                             # ``import package.module``: read by its whole name
    chains: list[ast.Attribute] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            above = name.split("/")[:-1]
            above = above[:len(above) - node.level + 1] if node.level else []
            module = ".".join((*above, *([node.module] if node.module else ())))
            for alias in node.names:
                if f"{module}.{alias.name}" in modules:
                    stands_for[alias.asname or alias.name] = f"{module}.{alias.name}"
                    found.add((f"{module}.{alias.name}", ""))
                else:
                    found.add((module, "" if alias.name == "*" else alias.name))
        elif isinstance(node, ast.Import):
            found.update((alias.name, "") for alias in node.names)
            stands_for.update({alias.asname: alias.name for alias in node.names if alias.asname})
            whole.update(alias.name.split(".")[0] for alias in node.names if not alias.asname)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            if isinstance(node.value, ast.Name):
                reads.append((node.value.id, node.attr))
            chains.append(node)
        elif isinstance(node, ast.Call) and len(node.args) > 1 and isinstance(node.args[0], ast.Name) \
                and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
            if getattr(node.func, "attr", getattr(node.func, "id", "")) in {"getattr", "setattr", "delattr", "object"}:
                reads.append((node.args[0].id, node.args[1].value))     # ``monkeypatch.setattr(module, "name", ...)``
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and _DOTTED.fullmatch(node.value):
            if (asked := _read_out(node.value, modules)) is not None:   # ``monkeypatch.setattr("package.module.name", ...)``
                found.add(asked)
    found.update((stands_for[short], wanted) for short, wanted in reads if short in stands_for)
    for chain in chains:
        inner: ast.AST = chain
        while isinstance(inner, ast.Attribute):
            inner = inner.value
        if isinstance(inner, ast.Name) and inner.id in whole and (asked := _read_out(ast.unparse(chain), modules)) is not None:
            found.add(asked)
    return found


def lost(here: Mapping[str, str], there: Mapping[str, str]) -> list[tuple[str, str]]:
    """``(file, module.name)`` for each name a file of ``here`` asks for that ``there`` had and ``here`` has not."""
    trees = {name: ast.parse(text, name) for name, text in here.items()}
    now, then = ({_module_of(name): name for name in files} for files in (here, there))
    askers: dict[tuple[str, str], list[str]] = {}
    for name, tree in trees.items():
        for wanted in _asked(name, tree, then.keys() | now.keys()):
            askers.setdefault(wanted, []).append(name)
    @cache
    def given_now(module: str) -> set[str]:
        return _given(trees[now[module]])

    @cache
    def given_then(module: str) -> set[str]:
        return _given(ast.parse(there[then[module]]))

    found = []
    for (module, wanted), names in askers.items():
        if module in now:
            gone = (wanted and not wanted.startswith("__") and module in then
                    and not given_now(module) & {wanted, "*", "__getattr__"} and wanted in given_then(module))
        else:
            gone = module in then
        if gone:
            found += [(name, f"{module}.{wanted}".rstrip(".")) for name in names]
    return sorted(found)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--against", default="main", help="the state to compare with (default: main)")
    found = lost(files_here(), FilesAt(parser.parse_args().against))
    for name, wanted in found:
        print(f"{name}: {wanted} is gone")
    print(f"{len(found)} lost")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
