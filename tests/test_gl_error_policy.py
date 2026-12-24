"""PyOpenGL belongs to tools and checks: the application's entries load none of it, a tool turns its per-call checking
off before ``OpenGL.GL`` loads, and an offscreen read still reports a pending GL error, once."""
from __future__ import annotations

import subprocess
import sys

import pytest


@pytest.mark.parametrize("entry", ["main", "main_dashboard"])
def test_the_application_loads_no_pyopengl(entry):
    code = f"import sys, {entry}\nprint(sorted(m for m in sys.modules if m.split('.')[0] == 'OpenGL'))\n"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=180, check=True)
    assert result.stdout.strip().splitlines()[-1] == "[]"


@pytest.mark.parametrize("first, expected", [("", "True False"), ("import OpenGL.GL\n", "False True")])
def test_per_call_checking_goes_off_only_before_gl_loads(first, expected):
    """Too late once ``OpenGL.GL`` is bound: the policy says so instead of pretending."""
    code = (first + "from tools.gl_error_policy import disable_per_call_gl_error_checking\n"
            "import OpenGL\nprint(disable_per_call_gl_error_checking(), OpenGL.ERROR_CHECKING)\n")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True)
    assert result.stdout.strip().splitlines()[-1] == expected


@pytest.mark.qt
def test_a_pending_gl_error_is_drained_and_raised_once(qt_app):
    from OpenGL import GL as gl
    from OpenGL.platform import PLATFORM

    from tools.gl_reference.offscreen_target import GLFrameError, pending_gl_errors, raise_pending_gl_error
    from tools.labs.render_target import OffscreenRenderTarget

    capture = OffscreenRenderTarget(64, 64)
    try:
        assert pending_gl_errors(gl) == ()
        raise_pending_gl_error(gl, "clean frame")                      # nothing set: no error
        PLATFORM.GL.glEnable(0xFFFF)              # GL_INVALID_ENUM straight through ctypes, unchecked
        with pytest.raises(GLFrameError, match=r"offscreen: GL error\(s\) 0x0500"):
            raise_pending_gl_error(gl, "offscreen")
        assert pending_gl_errors(gl) == ()                              # drained
    finally:
        capture.close()
