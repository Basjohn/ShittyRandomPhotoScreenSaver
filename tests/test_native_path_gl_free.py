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
#: Outside the roots but on the native path: the photo transitions' native scene and background layer (8 Dec:
#: ``native_scene.motion_geometry`` read ``scene3d.target``'s bucket, loading PyOpenGL at a run's first frame).
NATIVE_MODULES = {"rendering.quick.transitions.native_scene", "rendering.quick.render.native_background"}


def _module(path: Path) -> str:
    parts = path.relative_to(ROOT).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _load_time_nodes(tree: ast.Module):
    """Every node that runs when the module is imported: top-level statements, into ``if``/``try``/``with`` blocks and
    class bodies, never into function bodies."""
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def _imports(tree: ast.Module, module: str, is_package: bool, load_time_only: bool) -> set[str]:
    """The modules an import of ``module`` names, each with its parent packages (importing ``a.b.c`` runs ``a`` and
    ``a.b`` too). A package's relative imports anchor at the package itself, a module's at its package."""
    package = module if is_package else module.rsplit(".", 1)[0]
    found: set[str] = set()
    for node in (_load_time_nodes(tree) if load_time_only else ast.walk(tree)):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package
                for _ in range(node.level - 1):
                    anchor = anchor.rsplit(".", 1)[0]
                base = f"{anchor}.{base}" if base else anchor
            found.add(base)
            found.update(f"{base}.{a.name}" for a in node.names)
    return {".".join(name.split(".")[:i]) for name in found for i in range(1, name.count(".") + 2)}


def _sources() -> dict[str, tuple[ast.Module, bool]]:
    trees = {}
    for top in ("rendering", "core", "widgets", "engine", "ui"):
        for path in (ROOT / top).rglob("*.py"):
            trees[_module(path)] = (ast.parse(path.read_text(encoding="utf-8")), path.name == "__init__.py")
    return trees


def _gl_loading(trees: dict[str, tuple[ast.Module, bool]]) -> set[str]:
    """Modules that load PyOpenGL when imported: an ``OpenGL`` import that runs at import time (``if``/``try`` blocks
    included), or such an import of such a module (to a fixed point)."""
    top = {name: _imports(tree, name, package, load_time_only=True) for name, (tree, package) in trees.items()}
    loading = {name for name, found in top.items() if "OpenGL" in found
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
    for name, (tree, package) in trees.items():
        native = name.startswith(tuple(r.replace("/", ".") for r in NATIVE_ROOTS)) or name in NATIVE_MODULES
        if not native or name in NOT_NATIVE:
            continue
        bad = sorted(_imports(tree, name, package, load_time_only=False) & loading)
        if bad:
            offenders[name] = bad
    assert offenders == {}, offenders


def test_the_scan_sees_package_relative_parent_and_conditional_imports():
    """Controls for the scan itself (audit, 8 Dec): a package's relative import anchors at the package, an import
    names its parent packages, and an ``OpenGL`` import inside a module-level ``try`` loads it."""
    package = ast.parse("from .bootstrap import x\n")
    in_init = _imports(package, "rendering.quick", True, load_time_only=True)      # rendering/quick/__init__.py
    assert "rendering.quick.bootstrap" in in_init and "rendering.bootstrap" not in in_init
    assert "rendering.quick.bootstrap" in _imports(package, "rendering.quick.view", False, load_time_only=True)
    assert {"a", "a.b", "a.b.c"} <= _imports(ast.parse("import a.b.c\n"), "m", False, load_time_only=True)
    guarded = ast.parse("try:\n    from OpenGL import GL\nexcept ImportError:\n    GL = None\n")
    assert "OpenGL" in _imports(guarded, "m", False, load_time_only=True)
    lazy = ast.parse("def f():\n    from OpenGL import GL\n")
    assert "OpenGL" not in _imports(lazy, "m", False, load_time_only=True)
    assert "OpenGL" in _imports(lazy, "m", False, load_time_only=False)
