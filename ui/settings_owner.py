"""The window a live Settings session is owned by (Dashboard, L1).

While a Settings session keeps the display windows alive, the dialog is an owned window (Qt transient parent) of the
display window it opens on, so it stays above that window. A Studio opened from Settings is a separate top-level window:
it takes the same owner, because an owned window hides with its owner and Settings (which the Studio conceals) is not
the owner. Empty outside a session (the legacy flow has no live display).

The owner's z-order band (R-279): Windows keeps an owned window above its owner only within one band. The saver's
display windows (and a Dashboard kept on top) are topmost, and a window that becomes owned after its native window was
made stays in the normal band, under every topmost display window, where ``raise_()`` lifts it only to the top of that
band: Settings opened behind the paused saver and could not be reached (operator, 7 Dec). The session first moves the
display windows out of the topmost band (``engine.settings_session._hold_session_windows``), so Settings, the Studio and
what they open in other programs share the normal band. An owned window still takes its owner's band as it really is
(``own_window``): where the displays stay topmost (the move refused, another platform), it joins them there.

The taskbar button: an owned window has none, so the owner gives Settings and the Studio one back
(``core/windows/taskbar_button``, ``WS_EX_APPWINDOW``) and sets it again at every show, because Qt rewrites the style
when a flag changes. The display windows are never owned here and keep none (operator, 7 Dec: the saver never has a
taskbar presence; Settings and the Studios always do).
"""
from __future__ import annotations

import sys
import weakref

from PySide6.QtCore import QEvent, QObject, Qt

_owner_ref: "weakref.ReferenceType | None" = None


def set_owner_window(window: object | None) -> None:
    """Register (or with ``None`` clear) the display window the session's windows are owned by."""
    global _owner_ref
    _owner_ref = None
    if window is None:
        return
    try:
        _owner_ref = weakref.ref(window)
    except TypeError:
        _owner_ref = None


def owner_window() -> object | None:
    """The registered owner window, or ``None`` outside a session or once it was destroyed."""
    ref = _owner_ref
    window = ref() if ref is not None else None
    if window is None:
        return None
    try:
        from shiboken6 import isValid
        if not isValid(window):
            return None
    except Exception:
        return None
    return window


def _stays_on_top(owner: object) -> bool:
    """The owner's band as it is: on Windows a shown owner's native band (the session moves it natively, leaving the Qt
    hint), otherwise its Qt stays-on-top hint."""
    is_visible = getattr(owner, "isVisible", None)
    if sys.platform == "win32" and callable(is_visible) and is_visible():
        from core.windows.window_band import is_topmost

        return is_topmost(int(owner.winId()))
    flags = getattr(owner, "flags", None)
    return bool(callable(flags) and flags() & Qt.WindowType.WindowStaysOnTopHint)


def own_window(window: object) -> bool:
    """Make ``window`` owned by the session's owner window, in the owner's z-order band (module note).

    ``window``: a QWindow (the Studio's), or a top-level QWidget (the Settings dialog) whose native window does not
    exist yet: the stays-on-top hint goes on first (a flag change on a made widget hides it and remakes its window),
    then this makes the native window and owns it. False outside a session (nothing changed)."""
    owner = owner_window()
    if owner is None:
        return False
    on_top = _stays_on_top(owner)
    if hasattr(window, "setTransientParent"):
        handle = window
        if on_top:
            handle.setFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    else:
        if on_top:
            window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        window.winId()                                  # the native window must exist before it can be owned
        handle = window.windowHandle()
    if handle is None or not hasattr(handle, "setTransientParent"):
        return False
    handle.setTransientParent(owner)
    keep_taskbar_button(window)
    return True


_KEEPER_PROPERTY = "srpssTaskbarButtonKept"


class _TaskbarButtonKeeper(QObject):
    """Sets the taskbar button style on its window at every show: Qt sends the show event once the native window exists
    and before it becomes visible, which is when the shell reads the style. A child of the window: it ends with it."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt override; installed on its parent)
        if event.type() == QEvent.Type.Show:
            _give_taskbar_button(watched)
        return False


def _give_taskbar_button(window: object) -> bool:
    """The style on the window's native window as it exists. A QWidget's is read without making one (``winId`` would);
    a QWindow is always made before its show event (``QWindow.setVisible`` creates it first)."""
    if sys.platform != "win32":
        return False
    hwnd = int(window.internalWinId() or 0) if hasattr(window, "internalWinId") else int(window.winId())
    if not hwnd:
        return False
    from core.windows.taskbar_button import give_taskbar_button

    return give_taskbar_button(hwnd)


def keep_taskbar_button(window: QObject) -> bool:
    """Give an owned Settings or Studio window (a top-level QWidget or a QWindow) a taskbar button at every show (module
    note). Once per window; True when it was installed now."""
    if sys.platform != "win32" or window.property(_KEEPER_PROPERTY):
        return False
    window.installEventFilter(_TaskbarButtonKeeper(window))
    window.setProperty(_KEEPER_PROPERTY, True)
    return True
