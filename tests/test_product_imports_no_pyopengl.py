"""No product module imports PyOpenGL, or the tools that still run a shader text with it (``tools/gl_reference``).

The native core draws everything. PyOpenGL took 0.3 to 1.1 s to load cold on the GUI thread and is not in the shipped
programs, so an import of it anywhere in the product is a stall in the source tree and a crash in the build. The scan
reads every import statement of every product module, those inside functions too, and every string that names such a
module (``importlib``); it imports nothing.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = ("core", "engine", "helpers", "rendering", "smp", "sources", "ui", "utils", "weather", "widgets")
BARRED = ("OpenGL", "tools")
_NAMED = re.compile(r"(?:OpenGL|tools)(?:\.\w+)+")


def barred_imports(root: Path) -> list[str]:
    found = []
    for path in (*root.glob("main*.py"), *(p for top in PRODUCT for p in (root / top).rglob("*.py"))):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [] if node.level else [node.module or ""]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                names = [node.value] if _NAMED.fullmatch(node.value) else []
            else:
                continue
            found += [f"{path.relative_to(root).as_posix()}:{node.lineno} {name}"
                      for name in names if name.partition(".")[0] in BARRED]
    return sorted(found)


def test_no_product_module_imports_pyopengl_or_a_tool() -> None:
    assert barred_imports(ROOT) == []


def test_the_scan_sees_every_way_to_import_it(tmp_path) -> None:
    """A control: at the top, in a function, behind a ``try``, by name, through the tools; Qt's own OpenGL module, a
    package's own module and a word in a text are none."""
    for name, text in {
        "main.py": "def later():\n    from OpenGL import GL\n",
        "core/a.py": "try:\n    import OpenGL.GL as gl\nexcept ImportError:\n    gl = None\n",
        "rendering/b.py": "import importlib\nGL = importlib.import_module('OpenGL.GL')\n",
        "ui/c.py": "from tools.gl_reference.gl_resources import compile_program\n",
        "widgets/fine.py": "from PySide6 import QtOpenGL\nfrom .tools import x\nNAME = 'OpenGL'\n",
    }.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert barred_imports(tmp_path) == [
        "core/a.py:2 OpenGL.GL", "main.py:2 OpenGL", "rendering/b.py:2 OpenGL.GL", "ui/c.py:1 tools.gl_reference.gl_resources"]
