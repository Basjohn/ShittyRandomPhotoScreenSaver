"""No product code that only tests ask for (operator, 28 Dec; ``Docs/Guardrails.md``, "The shape only gets better").

When a feature goes, its helpers stay behind and the tests keep them green: in December 4,000 lines had lived like that. So
a function, a class or a constant whose name stands nowhere but where it is made is a fault, and one that besides only
tests name is a fault when it is longer than ``WINDOW`` lines. A few lines that let a test see inside are no dead code,
nor is what says in its name that it is for tests, what Qt or Python calls by itself (the class it stands on has it), or
what is asked by a name put together at run time (``getattr(self, f"_build_{page}")``).

**Unfinished work is never its target.** A scaffold, a stub or a part that waits stands in ``WAITS`` with the open plan
item it waits for. When this fails, look first whether the code is meant for something: then name its item there. Only what
nobody waits for goes, with its tests.
"""
from __future__ import annotations

import ast
import collections
import importlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("core", "engine", "helpers", "rendering", "smp", "sources", "ui", "utils", "weather", "widgets")
READ = (".py", ".qml", ".js", ".cpp", ".h", ".ps1", ".yml", ".json", ".iss", ".frag", ".vert", ".comp", ".glsl", ".toml",
        ".cfg", ".sh", ".bat", ".cmd")
#: The most lines of a window for tests.
WINDOW = 8
FOR_TESTS = ("_for_tests", "_for_testing")
#: "file" or "file:name" -> "page#place" of the open plan item it waits for.
WAITS = {
    "rendering/gl_programs/smoke_flow.py": "Docs/Tasks/Design/N6_3_Smoke.md#where-everything-is",
    "rendering/gl_programs/fog_volume.py:fog_march_source": "Docs/Tasks/Design/N4_Ports.md#fine-fog-and-veil-study",
    "rendering/gl_programs/fog_volume.py:fog_detail_noise": "Docs/Tasks/Design/N4_Ports.md#fine-fog-and-veil-study",
    "rendering/quick/widgets/host.py:create_widget": "Docs/Tasks/DeadCode.md#only-tests",
    "ui/tabs/widgets_tab.py:ensure_all_sections_built": "Docs/Tasks/DeadCode.md#only-tests",
}
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class _Product:
    """Every name the product makes, and how often each word stands in the product and in the tests."""

    def __init__(self, root: Path, files: list[str]) -> None:
        self.words, self.in_tests = collections.Counter(), set()
        self.made: list[tuple[str, str, ast.AST, ast.ClassDef | None]] = []
        self.classes: dict[str, list[tuple[str, ast.ClassDef]]] = collections.defaultdict(list)
        self.imports: dict[str, dict[str, tuple[str, str]]] = {}
        self.put_together: set[re.Pattern] = set()
        for name in files:
            path = root / name
            if name.startswith("tests/") and not name.endswith(".py"):
                continue
            if not name.endswith(READ) or name.startswith(("Docs/", ".", "tools/baselines/")) or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8-sig", errors="ignore")
            if name.startswith("tests/"):
                self.in_tests.update(_WORD.findall(text))
                continue
            self.words.update(_WORD.findall(text))
            if name.endswith(".py") and (name.split("/")[0] in PACKAGES or "/" not in name):
                self._read(name, ast.parse(text))

    def _read(self, name: str, tree: ast.Module) -> None:
        self.imports[name] = table = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and not node.level:
                table.update({alias.asname or alias.name: (node.module, alias.name) for alias in node.names})
            elif isinstance(node, ast.Import):
                table.update({alias.asname or alias.name.split(".")[0]: (alias.name if alias.asname else alias.name.split(".")[0], "")
                              for alias in node.names})
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("getattr", "hasattr"):
                for part in node.args[1:2]:
                    if isinstance(part, ast.JoinedStr):
                        self.put_together.add(re.compile("".join(
                            re.escape(piece.value) if isinstance(piece, ast.Constant) else r"\w+" for piece in part.values)))
        self._walk(name, tree, None)

    def _walk(self, name: str, node: ast.AST, owner: ast.ClassDef | None) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                self.classes[child.name].append((name, child))
                self.made.append((child.name, name, child, None))
                self._walk(name, child, child)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.made.append((child.name, name, child, owner))
                self._walk(name, child, None)
            elif isinstance(child, (ast.Assign, ast.AnnAssign)) and isinstance(node, ast.Module):
                for target in child.targets if isinstance(child, ast.Assign) else [child.target]:
                    if isinstance(target, ast.Name):
                        self.made.append((target.id, name, child, None))
            else:
                self._walk(name, child, owner)

    def called_from_outside(self, name: str, owner: ast.ClassDef, method: str, seen: tuple = ()) -> bool:
        """Whether a class it stands on, that is not the product's, has the method: whoever made that calls it."""
        if any(isinstance(line, ast.Assign) and ast.unparse(line.targets[0]) == "_com_interfaces_" for line in owner.body):
            return True                                     # Windows calls it by the interface's names
        for base in owner.bases:
            head, _, tail = ast.unparse(base).split("[")[0].partition(".")
            module, attribute = self.imports[name].get(head, ("", head))
            if module and module.split(".")[0] not in PACKAGES:
                try:
                    found = importlib.import_module(module)
                    for part in [*filter(None, (attribute, *tail.split(".")))]:
                        found = getattr(found, part)
                except (ImportError, AttributeError):       # another system's: its caller cannot be asked here
                    return True
                if hasattr(found, method):
                    return True
            for place in self.classes.get((tail or attribute or head).split(".")[-1], ()):
                if place not in seen and self.called_from_outside(*place, method, (*seen, place)):
                    return True
        return False


def names_nobody_asks(root: Path, files: list[str]) -> dict[str, int]:
    """"file:name" -> its lines."""
    product, found = _Product(root, files), {}
    for made, name, node, owner in product.made:
        lines = node.end_lineno - node.lineno + 1
        if product.words[made] != 1 or made.startswith("__") or made.endswith(FOR_TESTS):
            continue
        if made in product.in_tests and lines <= WINDOW:
            continue
        if any(pattern.fullmatch(made) for pattern in product.put_together):
            continue
        if owner is not None and product.called_from_outside(name, owner, made):
            continue
        found[f"{name}:{made}"] = lines
    return found


def _heading(line: str) -> str:
    return re.sub(r"[^a-z0-9 _-]", "", line.lstrip("# ").strip().lower()).replace(" ", "-")


def faults(found: dict[str, int], waits: dict[str, str], pages: dict[str, str | None]) -> list[str]:
    told = [f"{name} ({lines} lines): nobody asks for it. Meant for something? Then its plan item goes into WAITS"
            for name, lines in sorted(found.items()) if name not in waits and name.split(":")[0] not in waits]
    for entry, item in waits.items():
        if not any(name == entry or name.split(":")[0] == entry for name in found):
            told.append(f"{entry}: it is asked for now, or gone: take it out of WAITS")
            continue
        page, _, place = item.partition("#")
        line = next((line for line in (pages[page] or "").splitlines()
                     if f'<a id="{place}">' in line or line.startswith("#") and _heading(line) == place), None)
        if line is None or "- [x]" in line:
            told.append(f"{entry}: what it waits for ({item}) is {'gone' if line is None else 'closed'}")
    return told


def test_no_product_code_is_there_for_tests_alone() -> None:
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout.splitlines()
    pages = {page: path.read_text(encoding="utf-8") if (path := ROOT / page).exists() else None
             for page in {item.partition("#")[0] for item in WAITS.values()}}
    assert not (told := faults(names_nobody_asks(ROOT, files), WAITS, pages)), "\n".join(told)


def test_the_scan_sees_what_it_is_for(tmp_path) -> None:
    long = "\n".join(["    x = 1"] * WINDOW)
    deep = "\n".join(["        x = 1"] * WINDOW)
    for name, text in {
        "core/a.py": f"def asked():\n{long}\ndef only_tests():\n{long}\ndef a_window():\n    pass\ndef left_behind():\n    pass\n"
                     f"def reset_all_for_tests():\n{long}\nLOST = 1\nKNOWN = asked\n",
        "core/b.py": f"import json\nfrom core.a import KNOWN\nclass Own(json.JSONEncoder):\n    def iterencode(self):\n{deep}\n"
                     f"    def mine(self):\n{deep}\nclass Com:\n    _com_interfaces_ = []\n    def OnNotify(self):\n{deep}\nclass Deeper(Own):\n    def default(self):\n        pass\n"
                     "    def _build_page(self):\n        getattr(self, f'_build_{KNOWN}')\nDeeper, Com\n",
        "tests/test_a.py": "only_tests, a_window, mine, reset_all_for_tests\n",
        "Docs/page.md": "left_behind\n",
    }.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = names_nobody_asks(tmp_path, ["core/a.py", "core/b.py", "tests/test_a.py", "Docs/page.md", "core/gone.py"])
    assert set(found) == {"core/a.py:only_tests", "core/a.py:left_behind", "core/a.py:LOST", "core/b.py:mine"}
    pages = {"plan.md": '- [ ] <a id="open"></a>\n- [x] <a id="done"></a>\n### Fine fog, and more\n'}
    waits = {"core/a.py": "plan.md#fine-fog-and-more", "core/b.py:mine": "plan.md#open"}
    assert faults(found, waits, pages) == []
    assert [told.split(":")[0] for told in faults({**found, "core/c.py:new": 9}, waits, pages)] == ["core/c.py"]
    assert faults(found, {**waits, "core/b.py:mine": "plan.md#done"}, pages) == [
        "core/b.py:mine: what it waits for (plan.md#done) is closed"]
    assert faults(found, {**waits, "core/b.py:mine": "plan.md#lost"}, pages) == [
        "core/b.py:mine: what it waits for (plan.md#lost) is gone"]
    assert faults(found, {**waits, "core/c.py": "plan.md#open"}, pages) == [
        "core/c.py: it is asked for now, or gone: take it out of WAITS"]
