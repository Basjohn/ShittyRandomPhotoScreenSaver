"""R-300: a screen is called by the monitor it shows on now, though Qt keeps the labels it was created with. The screens
here are stand-ins that behave as Qt's do (``QWindowsScreenManager::handleScreenChanges``); the Windows half is read from
this PC's own monitors."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QRect

import core.screen_labels as screen_labels_module
from core.screen_labels import ScreenLabelFollower, ScreenLabels, screen_labels

MSI = ScreenLabels("DB9A", "osoft", "MSI G321Q", "MSI G321Q")
TV = ScreenLabels("16843009", "on", "LG TV", "LG TV")


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class _Screen:
    """Its labels are read once; its output's monitor and geometry may change under it."""

    def __init__(self, output, monitor):
        self.output, self.own = output, monitor
        self.geometryChanged = _Signal()

    def serialNumber(self):
        return self.own.serial

    def manufacturer(self):
        return self.own.manufacturer

    def model(self):
        return self.own.model

    def name(self):
        return self.own.name

    def geometry(self):
        return QRect(0, 0, 1920, 1080)

    def devicePixelRatio(self):
        return 1.0


class _Desktop:
    """Windows' outputs and Qt's screen list over them."""

    def __init__(self, **outputs):
        self.outputs = outputs
        self._screens = [_Screen(output, monitor) for output, monitor in outputs.items()]
        self.screenAdded, self.screenRemoved = _Signal(), _Signal()

    def screens(self):
        return list(self._screens)

    def monitor_of(self, screen):
        monitor = self.outputs.get(screen.output)
        return None if monitor is None else f"monitor of {monitor.name}"

    def change(self, **outputs):
        """One display change, as Qt takes it: screens found again by output move, new ones come, gone ones leave."""
        before, self.outputs = self.outputs, outputs
        known = {screen.output: screen for screen in self._screens}
        for output, monitor in outputs.items():
            if output in known:
                if before[output] != monitor:
                    known[output].geometryChanged.emit(None)
            else:
                screen = _Screen(output, monitor)
                self._screens.append(screen)
                self.screenAdded.emit(screen)
        for screen in [screen for screen in self._screens if screen.output not in outputs]:
            self._screens.remove(screen)
            self.screenRemoved.emit(screen)


def _followed(monkeypatch, **outputs):
    desktop = _Desktop(**outputs)
    monkeypatch.setattr(screen_labels_module, "_follower", ScreenLabelFollower(desktop, desktop.monitor_of, key=id))
    return desktop


def _called(desktop):
    return {screen.output: screen_labels(screen) for screen in desktop.screens()}


def test_a_tv_back_under_the_other_monitors_output_is_still_the_tv(monkeypatch):
    """The wake of 17 Dec: the TV left as DISPLAY2 and came back as DISPLAY1, the MSI as DISPLAY2."""
    desktop = _followed(monkeypatch, DISPLAY1=MSI, DISPLAY2=TV)
    desktop.change(DISPLAY1=MSI)
    assert _called(desktop) == {"DISPLAY1": MSI}
    desktop.change(DISPLAY1=TV, DISPLAY2=MSI)
    assert [screen.name() for screen in desktop.screens()] == ["MSI G321Q"] * 2       # what Qt says of both
    assert _called(desktop) == {"DISPLAY1": TV, "DISPLAY2": MSI}
    desktop.change(DISPLAY1=MSI, DISPLAY2=TV)                                          # and swapped once more
    assert _called(desktop) == {"DISPLAY1": MSI, "DISPLAY2": TV}


def test_where_qt_is_right_nothing_is_kept(monkeypatch):
    desktop = _followed(monkeypatch, DISPLAY1=MSI, DISPLAY2=TV)
    for outputs in ({"DISPLAY1": MSI}, {"DISPLAY1": MSI, "DISPLAY2": TV}):
        desktop.change(**outputs)
        assert _called(desktop) == outputs
    assert screen_labels_module._follower._moved == {}


def test_a_moved_screen_that_leaves_is_still_named_by_the_monitor_it_was(monkeypatch):
    """AUTO-PAUSE reads who left from the screen itself, after it is gone."""
    desktop = _followed(monkeypatch, DISPLAY1=MSI, DISPLAY2=TV)
    desktop.change(DISPLAY1=TV, DISPLAY2=MSI)
    left = []
    desktop.screenRemoved.connect(lambda screen: left.append(screen_labels(screen)))
    desktop.change(DISPLAY2=MSI)
    assert left == [TV]


def test_a_monitor_never_seen_keeps_what_qt_says(monkeypatch):
    """Two new facts in one change: nothing better is known, and the next fresh screen of it teaches it."""
    new = ScreenLabels("9", "x", "New", "New")
    desktop = _followed(monkeypatch, DISPLAY1=MSI)
    desktop.change(DISPLAY1=new)
    assert _called(desktop) == {"DISPLAY1": MSI}
    desktop.change(DISPLAY1=MSI, DISPLAY2=new)
    desktop.change(DISPLAY1=new, DISPLAY2=MSI)
    assert _called(desktop) == {"DISPLAY1": new, "DISPLAY2": MSI}


def test_an_unanswered_monitor_changes_nothing(monkeypatch):
    desktop = _followed(monkeypatch, DISPLAY1=MSI, DISPLAY2=TV)
    monkeypatch.setattr(desktop, "monitor_of", lambda _screen: None)
    screen_labels_module._follower._monitor_of = desktop.monitor_of
    desktop.change(DISPLAY1=TV, DISPLAY2=MSI)
    assert _called(desktop) == {"DISPLAY1": MSI, "DISPLAY2": TV}


def test_every_identity_follows_the_monitor(monkeypatch):
    """The signature layouts and routes bind to, its aliases, the presence key and the topology signature."""
    from engine.monitor_watch import screen_facts
    from rendering.custom_layout_contract import get_screen_signature, get_screen_signature_aliases

    desktop = _followed(monkeypatch, DISPLAY1=MSI, DISPLAY2=TV)
    tv = desktop.screens()[1]
    before = get_screen_signature(tv), get_screen_signature_aliases(tv)
    assert "LG TV" in before[0]
    desktop.change(DISPLAY1=TV, DISPLAY2=MSI)
    moved = desktop.screens()[0]
    assert (get_screen_signature(moved), get_screen_signature_aliases(moved)) == before
    part = screen_facts(0, moved, True)
    assert "LG TV" in part and "MSI G321Q" not in part


def test_no_identity_is_read_from_the_screen_itself():
    """One reader: a serial, model or manufacturer taken straight from a ``QScreen`` is the old one after such a wake."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    found = [f"{path.relative_to(root)}:{number}"
             for folder in ("core", "engine", "rendering", "ui", "widgets")
             for path in (root / folder).rglob("*.py") if path.name != "screen_labels.py"
             for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
             if re.search(r"\.(serialNumber|manufacturer)\(\)|[\"']serialNumber[\"']", line)]
    assert found == []


def test_the_saver_follows_its_screens_before_anything_else_can_ask():
    from pathlib import Path

    main = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    between = main.split("app = QApplication(sys.argv)", 1)[1].split("follow_screens(app)", 1)[0]
    assert between.strip() == "from core.screen_labels import follow_screens"


def test_real_screens_swap_at_their_own_geometry_edge_whichever_wrapper_asks(qt_app):
    from core.screen_labels import ScreenLabelFollower, _key, _qt_labels

    screens = qt_app.screens()
    if len(screens) < 2:
        pytest.skip("two displays")
    monitors = {_key(screen): f"monitor {index}" for index, screen in enumerate(screens)}
    follower = ScreenLabelFollower(qt_app, lambda screen: monitors[_key(screen)])
    try:
        assert [follower.labels(screen) for screen in screens] == [None] * len(screens)
        first, second = screens[:2]
        monitors[_key(first)], monitors[_key(second)] = monitors[_key(second)], monitors[_key(first)]
        first.geometryChanged.emit(first.geometry())
        again = qt_app.screens()
        assert follower.labels(again[0]) == _qt_labels(second) and follower.labels(again[1]) == _qt_labels(first)
    finally:
        for screen in screens:
            screen.geometryChanged.disconnect(follower.refresh)
        qt_app.screenAdded.disconnect(follower._on_added)
        qt_app.screenRemoved.disconnect(follower._on_removed)


@pytest.mark.skipif(os.name != "nt", reason="Windows' own monitor names")
def test_windows_names_each_of_this_pcs_monitors(qt_app):
    from core.windows.monitor_device import monitor_device

    names = [monitor_device(screen) for screen in qt_app.screens()]
    assert all(names) and len(set(names)) == len(names)
    assert not any("DISPLAY1" in name or "DISPLAY2" in name for name in names)      # never the output's own name
