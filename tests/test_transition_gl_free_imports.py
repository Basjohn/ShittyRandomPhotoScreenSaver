"""Fix 7 (Current_Plan.md N5.2h, 28 Nov): no transition's import closure loads PyOpenGL. The warm-up imported it in two
GUI-thread units (``gl_query`` 28 ms, ``scene3d.stream`` 100-121 ms: ``OpenGL.GL``) for modules whose values the
transitions read; the GL modules now bind it at first use (``rendering.lazy_gl``), which only the Python Visualizer
modes' GL code reaches.

Each check runs in a fresh interpreter (imports are process-wide). The control: a module that imports PyOpenGL at its
top level, imported after the transitions, is reported with the project modules that asked for it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CHILD = Path(__file__).with_name("transition_gl_free_child.py")


def _imports(*extra: str) -> dict:
    done = subprocess.run([sys.executable, str(CHILD), *extra], capture_output=True, text=True, timeout=300,
                          cwd=str(CHILD.parents[1]))
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_no_transition_import_or_resolve_loads_pyopengl():
    result = _imports()
    assert result["transitions"] > 0
    assert result["opengl"] == 0, result["first"]


def test_the_check_reports_a_module_that_imports_pyopengl():
    """The control: a Scene3D GL module imports ``OpenGL.GL`` at its top level (the Visualizer's render host, the
    earlier control, went with the Python renderer)."""
    result = _imports("rendering.quick.scene3d.shadows")
    assert result["opengl"] > 0
    assert any(name.startswith("rendering.quick.scene3d") for name in result["first"]), result["first"]
