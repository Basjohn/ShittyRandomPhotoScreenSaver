"""R-279: a window owned by a live Settings session joins its owner's z-order band (``ui/settings_owner.py``).

The saver's display windows are topmost before Settings exists. A window owned after its native window was made stays
in the normal band, under the topmost displays, and ``raise_()`` lifts it only to the top of that band: Settings opened
behind the paused saver (operator, 7 Dec). These tests read the real Win32 z-order of real native windows, each kept
off screen (zero opacity, click-through, no taskbar button) and shown without activation.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QDialog

from rendering.quick.state import QuickWindowPolicy
from tests._invisible_windows import keep_off_screen
from ui import settings_owner

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the Win32 z-order band")

_GWL_EXSTYLE = -20
_WS_EX_TOPMOST = 0x00000008
_GW_HWNDNEXT = 2


def _user32():
    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    return user32


def _topmost(hwnd: int) -> bool:
    return bool(_user32().GetWindowLongPtrW(hwnd, _GWL_EXSTYLE) & _WS_EX_TOPMOST)


def _above(upper: int, lower: int) -> bool:
    """Whether ``upper`` lies above ``lower`` in the desktop's z-order (``lower`` is found below it)."""
    user32 = _user32()
    hwnd = user32.GetWindow(upper, _GW_HWNDNEXT)
    while hwnd:
        if int(hwnd) == lower:
            return True
        hwnd = user32.GetWindow(hwnd, _GW_HWNDNEXT)
    return False


@pytest.fixture
def display_owner(qtbot):
    """A window with the saver's display policy (topmost), shown off screen and never activated."""
    owner = QWindow()
    owner.setFlags(QuickWindowPolicy().flags() | Qt.WindowType.WindowDoesNotAcceptFocus)
    keep_off_screen(owner)
    owner.setGeometry(0, 0, 160, 120)
    owner.show()
    qtbot.waitUntil(owner.isExposed)
    settings_owner.set_owner_window(owner)
    yield owner
    settings_owner.set_owner_window(None)
    owner.destroy()


def _settings_like_dialog(qtbot) -> QDialog:
    dialog = QDialog()
    dialog.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)    # as SettingsDialog sets them
    keep_off_screen(dialog)            # its flags before the native window exists (``_show_raised`` repeats it: no-op)
    dialog.resize(200, 150)
    qtbot.addWidget(dialog)
    return dialog


def _show_raised(qtbot, dialog: QDialog) -> int:
    """Show and raise as the session does (``engine/settings_session.py``: show, raise_; activation left out), kept
    off screen and never activated."""
    keep_off_screen(dialog)
    dialog.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    dialog.show()
    dialog.raise_()
    qtbot.waitUntil(lambda: dialog.windowHandle() is not None and dialog.windowHandle().isExposed())
    return int(dialog.winId())


def test_settings_owned_by_a_topmost_display_window_comes_above_it(qtbot, display_owner):
    assert _topmost(int(display_owner.winId()))
    dialog = _settings_like_dialog(qtbot)
    assert settings_owner.own_window(dialog)
    assert dialog.windowHandle().transientParent() is display_owner
    hwnd = _show_raised(qtbot, dialog)
    assert _topmost(hwnd)
    assert _above(hwnd, int(display_owner.winId()))
    # A confirmation the dialog opens (Revert Changes) is owned by it at its creation, and comes above both.
    confirmation = QDialog(dialog)
    confirmation_hwnd = _show_raised(qtbot, confirmation)
    assert _above(confirmation_hwnd, hwnd) and _above(confirmation_hwnd, int(display_owner.winId()))


def test_control_a_dialog_owned_after_its_window_was_made_stays_under_the_topmost_display(qtbot, display_owner):
    # The route before R-279: the native window first, then the owner, no hint. Raising lifts it within the normal
    # band only, so it stays under the display window (the defect the operator met).
    dialog = _settings_like_dialog(qtbot)
    dialog.winId()
    dialog.windowHandle().setTransientParent(display_owner)
    hwnd = _show_raised(qtbot, dialog)
    assert not _topmost(hwnd)
    assert _above(int(display_owner.winId()), hwnd)


def test_the_studio_window_owned_by_a_topmost_display_window_comes_above_it(qtbot, display_owner):
    studio = QWindow()
    studio.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
    keep_off_screen(studio)
    studio.setGeometry(0, 0, 160, 120)
    assert settings_owner.own_window(studio)          # before its native window, as the Studio's surface calls it
    studio.show()
    qtbot.waitUntil(studio.isExposed)
    try:
        assert _topmost(int(studio.winId()))
        assert _above(int(studio.winId()), int(display_owner.winId()))
    finally:
        studio.destroy()


def test_an_owner_kept_in_the_normal_band_adds_no_hint(qtbot):
    # A Dashboard not kept on top: its owned windows stay in the normal band (nothing native is shown here).
    owner = QWindow()
    owner.setFlags(QuickWindowPolicy(always_on_top=False).flags())
    settings_owner.set_owner_window(owner)
    try:
        dialog = QDialog()
        qtbot.addWidget(dialog)
        assert settings_owner.own_window(dialog)
        assert not dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        assert dialog.windowHandle().transientParent() is owner
    finally:
        settings_owner.set_owner_window(None)
        owner.destroy()


def test_outside_a_session_nothing_is_owned_or_changed(qtbot):
    settings_owner.set_owner_window(None)
    dialog = QDialog()
    qtbot.addWidget(dialog)
    assert not settings_owner.own_window(dialog)
    assert not dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
