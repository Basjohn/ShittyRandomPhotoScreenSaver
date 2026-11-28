"""PyOpenGL bound at its first use, not at module import (N5.2h fix 7).

The ``scene3d`` helpers and GL owners hold both values (shader texts, block layouts, sizes) and GL code. The native
transitions read only their values, and the idle warm-up imports their modules one per spaced frame on the GUI
thread; a module-level ``from OpenGL import GL`` made one such unit pay PyOpenGL's own import (about 130 ms with
bytecode cached), and the Vulkan backend never needs it at all. A module that keeps GL code therefore binds its
names through ``gl_module``:

    gl = gl_module("OpenGL.GL", __name__, "gl")

When ``target`` is already imported (an OpenGL run, a Python 3D Visualizer mode: their modules import
``OpenGL.GL`` themselves) this returns that module, so nothing changes for them. Otherwise it returns a stand-in that
imports ``target`` at its first attribute read and puts the real module in place of itself in the owner's globals
(``owner.<attribute>``), so every later read is the plain module attribute it always was (no per-call cost, and a
test or tool that patches ``OpenGL.GL`` reaches the code as before).
"""
from __future__ import annotations

import importlib
import sys
from types import ModuleType
from typing import Any


class _UnboundGL(ModuleType):
    """``target`` not imported yet: imported at the first attribute read, which also rebinds the owner's name."""

    def __init__(self, target: str, owner: str, attribute: str) -> None:
        super().__init__(f"{target} (bound at first use by {owner})")
        self.__dict__["_gl_binding"] = (target, owner, attribute)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(resolve(self), name)


def resolve(value: Any) -> Any:
    """``value`` itself, or, for a stand-in, its target module (imported now; the owner's name is rebound)."""
    if not isinstance(value, _UnboundGL):
        return value
    target, owner, attribute = value.__dict__["_gl_binding"]
    module = importlib.import_module(target)
    namespace = getattr(sys.modules.get(owner), "__dict__", None)
    if namespace is not None and namespace.get(attribute) is value:
        namespace[attribute] = module
    return module


def gl_module(target: str, owner: str, attribute: str) -> Any:
    """The module ``target`` for ``owner``'s global ``attribute``: itself when already imported, else the stand-in."""
    module = sys.modules.get(target)
    return module if module is not None else _UnboundGL(target, owner, attribute)


__all__ = ["gl_module", "resolve"]
