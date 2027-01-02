"""Windows of tests that cost their neighbours nothing: transparent, click-through, on the core's device.

What keeps a test off the operator's screen is the desktop its process runs on (``tests/conftest.py``,
``tools/private_desktop.py``; ``tests/test_no_visible_test_windows.py``), for every window, whoever opens it. A test needs
nothing from here for that. These helpers do what the desktop cannot:

- :func:`keep_off_screen` hosts a Qt Quick window a test made itself on the native core before its show, as the product
  hosts its own (on Vulkan a window renders only there). It also makes any window transparent, click-through and a tool
  window, so that windows of tests running at once on the shared desktop never take each other's input or focus. Such a
  window is still genuinely shown, exposed and GPU-rendered, and gets synthetic (QTest) input. Pixel reads use
  ``grabWindow()`` / ``grab()``, which render the scene itself, so opacity does not affect them. Wait for its exposure
  with ``qtbot.waitUntil(window.isExposed)``: ``QTest.qWaitForWindowExposed`` never returned for a zero-opacity window.
- :func:`keep_on_own_screen` settles which screen a window belongs to.
- :func:`keep_off_screen_unlayered` is for a test whose subject is the native window state itself.

A tool that is started by hand has the user's desktop. One that opens Settings, a popup or a list first moves itself as the
tests do (``tools/private_desktop.py::rerun_on_the_test_desktop``): what such a window opens in turn is not held here.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QWindow

#: The alpha a Tk window keeps under :func:`keep_tk_off_screen`.
_TK_TRANSPARENT = 0.0


def keep_off_screen(window):
    """Make a QWindow/top-level QWidget invisible and click-through; returns it.

    A Qt Quick window a test made itself is also hosted on the native core before its show, as the product hosts every
    window it shows (``bootstrap.host_quick_window``): on Vulkan, the suite's default, a window renders only on the
    core's device. A product window that hosted itself (a display window, the Studio's) is left as it is."""
    if isinstance(window, QWindow):
        window.setOpacity(0.0)
        window.setFlag(Qt.WindowType.WindowTransparentForInput, True)
        window.setFlag(Qt.WindowType.Tool, True)
        _host_on_the_native_core(window)
    else:
        window.setWindowOpacity(0.0)
        if sys.platform == "win32":
            from tools.private_desktop import on_the_users_desktop

            if on_the_users_desktop():
                # Settings fades itself in, and so it came up before the user (2 Jan 2027). On the tests' own desktop
                # nobody sees it, and its fades are measured there.
                window.setWindowOpacity = lambda _value, kind=type(window): kind.setWindowOpacity(window, 0.0)
        window.setWindowFlag(Qt.WindowType.WindowTransparentForInput, True)
        window.setWindowFlag(Qt.WindowType.Tool, True)
    return window


def _host_on_the_native_core(window) -> None:
    """On Vulkan, a not yet shown Qt Quick window goes to the native core through the product's owner, which hosts a
    window once (a product window that hosted itself keeps its host). On OpenGL a test's own window renders on Qt's
    own context, as before."""
    from PySide6.QtQuick import QQuickWindow

    if not isinstance(window, QQuickWindow) or window.isVisible():
        return
    from rendering.quick import bootstrap

    if bootstrap.active_quick_backend().api == "vulkan":
        bootstrap.host_quick_window(window)


def keep_on_own_screen(window):
    """Place a not-yet-shown QWindow inside the screen it is bound to; returns it.

    An unplaced top-level gets the OS cascade position, which on a multi-monitor desktop can land on a different
    screen than the one the runtime window is bound to: Qt then reports a screen change and the runtime window
    (correctly) declares its binding lost. Pair with :func:`keep_off_screen` (no pixels, no clicks); this only decides
    which screen the transparent window belongs to, from the window's own screen, so it holds on any topology.
    Never ``window.screen()``: the test's window would own the shared wrapper, and its deletion would kill it for the
    next test's holders (R-278).
    """
    from ui.widget_screen import window_screen

    screen = getattr(window, "bound_screen", None) or window_screen(window)
    if screen is not None:
        window.setScreen(screen)
        area = screen.geometry()
        window.setGeometry(area.x(), area.y(), min(window.width(), area.width()), min(window.height(), area.height()))
    return window


def keep_tk_off_screen(window):
    """Make a Tk top-level (``tk.Tk()``/``tk.Toplevel()``) invisible for the rest of its life; returns it.

    Withdrawn now and fully transparent from then on: a later ``attributes("-alpha", x)`` from the code under test
    (the Build Foundry maps itself at alpha 0, then restores 1.0) is held at transparent, so mapping it shows no
    pixels. A test that maps the window also places it off every monitor (the Build Foundry clamps itself into its
    ``_work_area``, so the test translates that area past the virtual screen).
    """
    window.withdraw()
    set_attributes = window.attributes

    def attributes(*args):
        if len(args) >= 2 and args[0] == "-alpha":
            args = ("-alpha", _TK_TRANSPARENT, *args[2:])
        return set_attributes(*args)

    window.attributes = attributes
    window.wm_attributes = attributes
    window.attributes("-alpha", _TK_TRANSPARENT)
    return window


def keep_off_screen_unlayered(widget) -> int:
    """Windows only: no pixels, no clicks, never focused or topmost, and NOT a layered window.

    For a test whose subject is the native window state itself (layered or not, exposed or not), where the zero
    opacity of :func:`keep_off_screen` would make the window layered and change what is measured: an empty window
    region (set before the first show) on a tool window that does not accept focus. Returns the native handle.
    """
    import ctypes
    from ctypes import wintypes

    widget.setWindowFlags(widget.windowFlags() | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
    hwnd = int(widget.winId())
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32")
    gdi32.CreateRectRgn.restype = ctypes.c_void_p
    gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    user32.SetWindowRgn.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
    assert user32.SetWindowRgn(hwnd, gdi32.CreateRectRgn(0, 0, 0, 0), False)
    return hwnd
