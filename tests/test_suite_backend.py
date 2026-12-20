"""The in-process suite runs on the product default, Vulkan: ``tests/conftest.py`` names no backend and starts the
native core once a process after its QApplication. ``--graphics-backend=opengl`` (the product's own switch) runs a
deliberate OpenGL process; no file needs one (each check whose subject is the fallback starts its own OpenGL child
process or GL context)."""
from __future__ import annotations


def test_this_process_runs_the_product_default_unless_the_switch_named_opengl(request):
    from rendering.quick import bootstrap

    asked = request.config.getoption("--graphics-backend")
    assert bootstrap.active_quick_backend().requested == (asked or "vulkan")
    assert bootstrap.native_core() is not None                       # the core started with the process
