"""The window a live Settings session is owned by (Dashboard, L1).

While a Settings session keeps the display windows alive, the dialog is an owned window (Qt transient parent) of the
display window it opens on, so it stays above that window without changing the display's native state. A Studio opened
from Settings is a separate top-level window: it takes the same owner, because an owned window hides with its owner and
Settings (which the Studio conceals) is not the owner. Empty outside a session (the legacy flow has no live display).
"""
from __future__ import annotations

import weakref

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


def own_window(window: object) -> bool:
    """Make ``window`` (a QWindow, or a QWidget once it has a native window) owned by the session's owner window."""
    owner = owner_window()
    if owner is None:
        return False
    handle = window
    if not hasattr(handle, "setTransientParent"):
        handle = getattr(window, "windowHandle", lambda: None)()
    if handle is None or not hasattr(handle, "setTransientParent"):
        return False
    handle.setTransientParent(owner)
    return True
