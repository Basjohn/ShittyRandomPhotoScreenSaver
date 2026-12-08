"""Step 6 (8 Dec): the native visualizer path never imports a module that loads PyOpenGL. The Python GL renderer's
modules (``rendering.quick.scene3d``'s GL classes) import ``OpenGL.GL`` at load (~0.3-1.1 s cold, on the GUI thread);
the native path's programs, values and records read only GL-free owners (``rendering.gl_programs``,
``scene3d.waveform_plan``, ``waveform_values``, ``ribbon_values``, ``shadow_geometry``). Static: every import statement,
function-local ones included, of every module under the native path's roots, against the modules that load PyOpenGL
at module level directly or through another such import."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: The native path: the native route and its programs, values, schemas, the worker's logical side.
NATIVE_ROOTS = ("rendering/native", "rendering/quick/visualizer", "rendering/gl_programs", "core/visualizer_engine",
                "widgets/spotify_visualizer")
#: Under a root but not the native path: PyOpenGL's own dispatch helper (its GL consumers' only).
NOT_NATIVE = {"rendering.gl_programs.mip_chain"}


def _module(path: Path) -> str:
    parts = path.relative_to(ROOT).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imports(tree: ast.AST, module: str, top_level_only: bool) -> set[str]:
    package = module.rsplit(".", 1)[0]
    found: set[str] = set()
    nodes = tree.body if top_level_only else ast.walk(tree)
    for node in nodes:
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = module if module.endswith("__init__") else package
                for _ in range(node.level - 1):
                    anchor = anchor.rsplit(".", 1)[0]
                base = f"{anchor}.{base}" if base else anchor
            found.add(base)
            found.update(f"{base}.{a.name}" for a in node.names)
    return found


def _sources() -> dict[str, ast.AST]:
    trees = {}
    for top in ("rendering", "core", "widgets", "engine"):
        for path in (ROOT / top).rglob("*.py"):
            trees[_module(path)] = ast.parse(path.read_text(encoding="utf-8"))
    return trees


def _gl_loading(trees: dict[str, ast.AST]) -> set[str]:
    """Modules that load PyOpenGL when imported: an ``OpenGL`` import at module level, or a module-level import of
    such a module (to a fixed point)."""
    top = {name: _imports(tree, name, top_level_only=True) for name, tree in trees.items()}
    loading = {name for name, found in top.items() if any(m == "OpenGL" or m.startswith("OpenGL.") for m in found)
               and name != "rendering.gl_error_policy"}       # imports the bare package only, to set its flags
    changed = True
    while changed:
        changed = False
        for name, found in top.items():
            if name not in loading and found & loading:
                loading.add(name)
                changed = True
    return loading


def test_the_native_path_imports_no_module_that_loads_pyopengl():
    trees = _sources()
    loading = _gl_loading(trees)
    assert "rendering.quick.scene3d.waveform" in loading      # control: the Python renderer's scene is found
    offenders = {}
    for name, tree in trees.items():
        if not name.startswith(tuple(r.replace("/", ".") for r in NATIVE_ROOTS)) or name in NOT_NATIVE:
            continue
        bad = sorted(_imports(tree, name, top_level_only=False) & loading)
        if bad:
            offenders[name] = bad
    assert offenders == {}, offenders
