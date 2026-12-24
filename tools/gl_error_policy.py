"""PyOpenGL's per-call error checking, off for the tools and checks that measure or replay a production cost.

PyOpenGL, by default, calls ``glGetError`` after every GL call and raises ``GLError``: a GIL-held C round trip per
call, measured (2026-10-03, offscreen) at 45-60% of each Python Visualizer mode's render-thread CPU. The product draws
with the native core and loads no PyOpenGL; what still draws from Python are labs, probes and reference checks. Those
that measure call ``disable_per_call_gl_error_checking`` before ``OpenGL.GL`` is first imported, which is when PyOpenGL
binds its checker; everything else keeps the per-call checking, which is stricter. An offscreen read still reports what
is pending (``tools/gl_reference/offscreen_target.py::raise_pending_gl_error``).
"""
from __future__ import annotations

import sys


def disable_per_call_gl_error_checking() -> bool:
    """Turn PyOpenGL's per-call error checking off; True when it takes effect (``OpenGL.GL``
    not imported yet). Call first thing in a tool."""
    import OpenGL

    if "OpenGL.GL" in sys.modules:
        return False
    OpenGL.ERROR_CHECKING = False
    return True
