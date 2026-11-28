"""Child process of ``test_transition_gl_free_imports.py`` (a fresh interpreter: imports are process-wide): everything
a native transition's warm-up and first start import on the GUI thread (the native layer and its item, every shared
and run module of the warm-up, every transition's module and its resolve, ``native_transition_renderer``), then the
given extra modules, printed as JSON: whether PyOpenGL got loaded and, if so, the project modules being imported when
it was first asked for (innermost first).

Usage: python tests/transition_gl_free_child.py [extra_module ...]
"""
from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_FIRST: list[list[str]] = []


class _Watch:
    """Never finds anything; notes who asked for ``OpenGL`` first."""

    def find_spec(self, name, path=None, target=None):
        if (name == "OpenGL" or name.startswith("OpenGL.")) and not _FIRST:
            chain, frame = [], sys._getframe(1)
            while frame is not None:
                module = frame.f_globals.get("__name__", "")
                if module.startswith(("rendering.", "tools.", "core.")) and module not in chain:
                    chain.append(module)
                frame = frame.f_back
            _FIRST.append(chain)
        return None


def main() -> None:
    sys.meta_path.insert(0, _Watch())
    from rendering.quick.render import native_background
    from rendering.quick.render import background_item  # noqa: F401  (the warm-up's item)
    from rendering.quick.transitions import implementation_registry as registry

    for name in (*registry.SHARED_RENDERER_MODULES, *native_background._RUN_MODULES):
        importlib.import_module(name)
    for transition_id, descriptor in sorted(registry._BY_ID.items()):
        importlib.import_module(descriptor.module_name)
        native_background.native_transition_renderer(transition_id)
    for name in sys.argv[1:]:
        importlib.import_module(name)
    loaded = sorted(name for name in sys.modules if name == "OpenGL" or name.startswith("OpenGL."))
    print(json.dumps({"transitions": len(registry._BY_ID), "opengl": len(loaded),
                      "first": _FIRST[0] if _FIRST else []}))


if __name__ == "__main__":
    main()
