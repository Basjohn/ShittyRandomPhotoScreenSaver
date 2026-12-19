"""``native_capture`` remembers the kept host's window and pixel ratio by ``id(host)``. A host closed elsewhere
(``bootstrap.close_native_hidden_host``, which never clears them) and a new one made at the recycled id must not get the
old window or ratio: each entry names its host and is used only for that host, still open.

GPU-free: the hosts are stand-ins; the window is a plain never-shown ``QQuickWindow``. Control: an entry that names the
asking host is used (the cache works), so the refusals below are the identity check, not a cold cache."""
from __future__ import annotations

import weakref

import pytest

pytestmark = pytest.mark.qt


class _Host:
    """A hidden host's face as ``hidden_window`` uses it: the content goes into its window."""

    closed = False

    def __init__(self, window) -> None:
        self._window = window

    def set_content(self, item) -> None:
        if item is not None:
            item.setParentItem(self._window.contentItem())


@pytest.fixture
def windows(qt_app):
    from PySide6.QtQuick import QQuickWindow

    from rendering.quick.visualizer import native_capture

    made = [QQuickWindow(), QQuickWindow()]           # never shown
    saved_windows, saved_ratios = dict(native_capture._windows), dict(native_capture._ratios)
    yield made
    native_capture._windows.clear(), native_capture._windows.update(saved_windows)
    native_capture._ratios.clear(), native_capture._ratios.update(saved_ratios)
    for window in made:
        window.deleteLater()


def test_a_recycled_id_never_gets_the_old_hosts_window(windows):
    from PySide6.QtQuick import QQuickItem

    from rendering.quick.visualizer import native_capture

    old_window, new_window = windows
    old, new = _Host(old_window), _Host(new_window)
    # What a host closed without ``_close_host`` leaves: an entry at the id the new host now has, naming the old one.
    native_capture._windows[id(new)] = (old_window, QQuickItem(), weakref.ref(old))
    assert native_capture.hidden_window(new) is new_window
    # Control: the entry the call just made names the new host, so the next call takes it from the cache.
    assert native_capture._windows[id(new)][2]() is new
    assert native_capture.hidden_window(new) is new_window
    # A closed host's own entry is never used either: the window is asked of the host again.
    native_capture._windows[id(new)] = (old_window, QQuickItem(), weakref.ref(new))
    new.closed = True
    assert native_capture.hidden_window(new) is new_window


def test_a_recycled_id_never_gets_the_old_hosts_ratio(windows):
    from rendering.quick.visualizer import native_capture

    old, new = _Host(windows[0]), _Host(windows[1])
    native_capture._ratios[id(new)] = (weakref.ref(old), 2.0)
    assert native_capture._host_ratio(new, 1.0) == 1.0
    native_capture._ratios[id(new)] = (weakref.ref(new), 2.0)        # control: its own entry is read
    assert native_capture._host_ratio(new, 1.0) == 2.0
