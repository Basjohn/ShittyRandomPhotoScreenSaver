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


def _program_window(qtbot) -> QWindow:
    """Another program's window (a browser): the normal band, kept off screen, never activated."""
    window = QWindow()
    window.setFlags(Qt.WindowType.Window | Qt.WindowType.WindowDoesNotAcceptFocus)
    keep_off_screen(window)
    window.setGeometry(0, 0, 160, 120)
    window.show()
    window.raise_()                                     # as a browser brought forward
    qtbot.waitUntil(window.isExposed)
    return window


_STUBS: dict[int, object] = {}


def _lower(display_owner, lowered: bool) -> bool:
    """The display window's own edge (``QuickDisplayWindow.set_settings_session_lowered``) on the test's window (one
    stand-in per window, so the close sees what the open lowered)."""
    from types import SimpleNamespace

    from rendering.quick.window import QuickDisplayWindow

    stub = _STUBS.setdefault(id(display_owner), SimpleNamespace(
        flags=QuickWindowPolicy().flags, isVisible=display_owner.isVisible, winId=display_owner.winId))
    return QuickDisplayWindow.set_settings_session_lowered(stub, lowered)


def test_a_window_hidden_before_the_close_still_returns_to_the_topmost_band(qtbot, display_owner):
    """8 Dec audit: the close skipped a hidden window, and Qt's show never restores the band, so a display window
    hidden between the open and the close came back in the normal band, under other programs."""
    owner = int(display_owner.winId())
    assert _lower(display_owner, True) and not _topmost(owner)
    display_owner.hide()
    try:
        assert _lower(display_owner, False) and _topmost(owner)
    finally:
        keep_off_screen(display_owner)
        display_owner.show()
        qtbot.waitUntil(display_owner.isExposed)
    assert _topmost(owner)


def test_control_a_window_hidden_at_the_open_is_left_alone_at_the_close(qtbot, display_owner):
    display_owner.hide()
    try:
        assert not _lower(display_owner, True)
        assert not _lower(display_owner, False)          # it was never lowered: nothing to return
    finally:
        keep_off_screen(display_owner)
        display_owner.show()
        qtbot.waitUntil(display_owner.isExposed)
    assert _topmost(int(display_owner.winId()))


def test_an_interactive_session_lets_settings_and_other_programs_come_over_the_displays(qtbot, display_owner):
    owner = int(display_owner.winId())
    assert _lower(display_owner, True) and not _topmost(owner)
    dialog = _settings_like_dialog(qtbot)
    assert settings_owner.own_window(dialog)
    assert not dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint      # the owner's real band is the normal one
    hwnd = _show_raised(qtbot, dialog)
    assert not _topmost(hwnd) and _above(hwnd, owner)
    browser = _program_window(qtbot)
    try:
        assert _above(int(browser.winId()), owner) and _above(int(browser.winId()), hwnd)
        # The close: the display window returns to the topmost band, over the other program again.
        assert _lower(display_owner, False) and _topmost(owner)
        assert _above(owner, int(browser.winId()))
    finally:
        browser.destroy()


def test_control_another_programs_window_stays_under_a_display_left_topmost(qtbot, display_owner):
    # Without the session's band edge a browser Settings opens (Gmail's Authorize) is raised under the displays.
    browser = _program_window(qtbot)
    try:
        assert _above(int(display_owner.winId()), int(browser.winId()))
    finally:
        browser.destroy()


@pytest.mark.parametrize("ignored,moved", [(0, True), (2, True), (99, False)])
def test_the_band_is_asked_for_until_the_window_is_in_it(monkeypatch, ignored, moved):
    """Windows accepts a move and now and then does nothing (28 Dec: 6 of 100 while other programs order windows)."""
    from types import SimpleNamespace

    from core.windows import window_band

    asked, band = [], [window_band._WS_EX_TOPMOST]

    def ask(_hwnd, after, *_rest):
        asked.append(after)
        if len(asked) > ignored:
            band[0] = window_band._WS_EX_TOPMOST if after == window_band._HWND_TOPMOST else 0
        return 1

    monkeypatch.setattr(window_band.sys, "platform", "win32")
    monkeypatch.setattr(window_band, "_user32", lambda: SimpleNamespace(
        SetWindowPos=ask, GetWindowLongPtrW=lambda *_args: band[0]))
    assert window_band.set_topmost(1, False) is moved
    assert len(asked) == (ignored + 1 if moved else window_band._TRIES)
    assert (band[0] == 0) is moved


def test_a_return_that_failed_is_still_owed(monkeypatch):
    from types import SimpleNamespace

    from core.windows import window_band
    from rendering.quick.window import QuickDisplayWindow

    answers, asked = [True, False, True], []
    monkeypatch.setattr(window_band, "set_topmost", lambda _hwnd, topmost: asked.append(topmost) or answers.pop(0))
    stub = SimpleNamespace(flags=QuickWindowPolicy().flags, isVisible=lambda: True, winId=lambda: 1)
    edges = [QuickDisplayWindow.set_settings_session_lowered(stub, lowered) for lowered in (True, False, False, False)]
    assert edges == [True, False, True, False]
    assert asked == [False, True, True]                 # asked again once, and not after it came back


def test_a_display_window_kept_in_the_normal_band_is_not_moved(qtbot):
    from types import SimpleNamespace

    from rendering.quick.window import QuickDisplayWindow

    moved = []
    stub = SimpleNamespace(flags=QuickWindowPolicy(always_on_top=False).flags, isVisible=lambda: True,
                           winId=lambda: moved.append("winId") or 0)
    assert QuickDisplayWindow.set_settings_session_lowered(stub, True) is False and moved == []


def test_a_window_whose_hint_was_dropped_is_never_raised_at_the_close(qtbot):
    """8 Dec: the live check's hidden windows drop the stays-on-top hint after construction and keep the on-top
    policy; the band edge read the policy, so the close raised them into the topmost band. The window's own hint is
    the authority: without it neither edge moves the window."""
    from types import SimpleNamespace

    from rendering.quick.window import QuickDisplayWindow

    moved = []
    dropped = QuickWindowPolicy().flags() & ~Qt.WindowType.WindowStaysOnTopHint
    stub = SimpleNamespace(_policy=QuickWindowPolicy(), flags=lambda: dropped, isVisible=lambda: True,
                           winId=lambda: moved.append("winId") or 0)
    assert QuickDisplayWindow.set_settings_session_lowered(stub, True) is False
    assert QuickDisplayWindow.set_settings_session_lowered(stub, False) is False and moved == []


def test_the_manager_moves_every_display_once_per_edge_and_survives_a_failing_window():
    from types import SimpleNamespace

    from engine.display_manager import DisplayManager

    edges = []

    def window(name, fails=False):
        def edge(lowered):
            edges.append((name, lowered))
            if fails:
                raise RuntimeError("refused")
            return True
        return SimpleNamespace(runtime=SimpleNamespace(window=SimpleNamespace(set_settings_session_lowered=edge)))

    manager = SimpleNamespace(_settings_session_lowered=False, displays=[window("a", fails=True), window("b")])
    assert DisplayManager.set_settings_session_lowered(manager, True) == 1
    assert DisplayManager.set_settings_session_lowered(manager, True) == 0         # a repeated edge moves nothing
    assert DisplayManager.set_settings_session_lowered(manager, False) == 1
    assert DisplayManager.set_settings_session_lowered(manager, False) == 0
    assert edges == [("a", True), ("b", True), ("a", False), ("b", False)]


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


# ------------------------------------------------------------------------------------------------ the taskbar button
# An owned window has no taskbar button; Settings and the Studios must have one (operator, 7 Dec: with the displays
# out of the topmost band while paused, a lost Settings or Studio window could not be reached again), and the saver's
# display windows never. These windows are never shown on screen: the show is the Qt show event the owner filters
# (sent by Qt before the native window becomes visible, the test below), and the style is read from the native window.

_WS_EX_APPWINDOW = 0x00040000


def _app_window(hwnd: int) -> bool:
    return bool(_user32().GetWindowLongPtrW(hwnd, _GWL_EXSTYLE) & _WS_EX_APPWINDOW)


def _qt_show_event(window) -> None:
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QShowEvent

    QCoreApplication.sendEvent(window, QShowEvent())


def _studio_like_window() -> QWindow:
    studio = QWindow()
    studio.setFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)   # as the Studio's surface sets them
    studio.setGeometry(0, 0, 160, 120)
    return studio


@pytest.mark.parametrize("kind", ["settings", "studio"])
def test_an_owned_settings_or_studio_window_has_its_taskbar_button_at_every_show(qtbot, display_owner, kind):
    if kind == "settings":
        window = QDialog()
        window.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        qtbot.addWidget(window)
        assert settings_owner.own_window(window)               # makes its native window, as the session does
        hwnd = lambda: int(window.winId())                      # noqa: E731
    else:
        window = _studio_like_window()
        assert settings_owner.own_window(window)               # before its native window, as the surface calls it
        window.create()
        hwnd = lambda: int(window.winId())                      # noqa: E731
    try:
        assert not _app_window(hwnd())                          # owned and not yet shown: Qt sets no button style
        _qt_show_event(window)
        assert _app_window(hwnd())
        # Qt rewrites the extended style when a flag changes (a widget's native window is even made again): the next
        # show sets it again. The owner is topmost, so both took the stay-on-top hint (``own_window``).
        if kind == "settings":
            window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, False)
        else:
            window.setFlag(Qt.WindowType.WindowStaysOnTopHint, False)
        assert not _app_window(hwnd())
        _qt_show_event(window)
        assert _app_window(hwnd())
        assert not _app_window(int(display_owner.winId()))      # the display window never has one
        assert not _user32().IsWindowVisible(hwnd())            # never on screen
    finally:
        if kind == "studio":
            window.destroy()


def test_control_a_window_owned_without_the_owner_has_no_taskbar_button(qtbot, display_owner):
    # The route before: the transient parent alone. Shown, it would have no button (the operator's defect).
    window = QDialog()
    window.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
    qtbot.addWidget(window)
    window.winId()
    window.windowHandle().setTransientParent(display_owner)
    _qt_show_event(window)
    assert not _app_window(int(window.winId()))


def test_a_tool_window_never_takes_a_taskbar_button(qtbot):
    # The display windows are tool windows (the saver never has a taskbar presence), as is a test's off-screen window.
    display = QWindow()
    display.setFlags(QuickWindowPolicy().flags() | Qt.WindowType.WindowDoesNotAcceptFocus)
    display.create()
    try:
        settings_owner.keep_taskbar_button(display)
        _qt_show_event(display)
        assert not _app_window(int(display.winId()))
    finally:
        display.destroy()


@pytest.mark.parametrize("kind", ["widget", "window"])
def test_qt_sends_the_show_event_before_the_native_window_is_visible(qtbot, kind):
    """What the owner's keeper rests on: at the show event the native window exists and is not yet visible, so the
    style is in place when the shell reads it. Shown for real, off screen (a tool window: no button either way)."""
    from PySide6.QtCore import QEvent, QObject

    seen = []

    class Probe(QObject):
        def eventFilter(self, watched, event):
            if event.type() == QEvent.Type.Show:
                handle = int(watched.internalWinId() or 0) if kind == "widget" else int(watched.winId())
                seen.append((handle, bool(handle) and bool(_user32().IsWindowVisible(handle))))
            return False

    if kind == "widget":
        window = QDialog()
        qtbot.addWidget(window)
        keep_off_screen(window)
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        window.resize(200, 150)
        window.winId()
    else:
        window = QWindow()
        window.setFlags(Qt.WindowType.Window | Qt.WindowType.WindowDoesNotAcceptFocus)
        keep_off_screen(window)
        window.setGeometry(0, 0, 160, 120)
    probe = Probe(window)
    window.installEventFilter(probe)
    window.show()
    try:
        exposed = (lambda: window.windowHandle().isExposed()) if kind == "widget" else window.isExposed
        qtbot.waitUntil(exposed)
        assert seen and seen[0][0] and not seen[0][1]
        native = int(window.winId())
        assert _user32().IsWindowVisible(native)
    finally:
        window.hide()
        if kind == "window":
            window.destroy()
