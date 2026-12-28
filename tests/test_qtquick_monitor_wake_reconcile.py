"""Regression bars for Qt-native display sleep/wake reconciliation.

The production contract is event-driven: display-manager topology authority must
observe Qt application/screen metric edges in addition to screen add/remove.
There is no recurring poller.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

from PySide6.QtCore import QRect, Qt

import engine.display_manager as display_module
import engine.monitor_watch as watch_module
from engine.display_manager import DisplayManager


class _Signal:
    def __init__(self) -> None:
        self._callbacks: list[object] = []

    def connect(self, callback) -> None:
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def disconnect(self, callback) -> None:
        if callback not in self._callbacks:
            raise TypeError("callback is not connected")
        self._callbacks.remove(callback)

    def emit(self, *args) -> None:
        for callback in tuple(self._callbacks):
            callback(*args)

    @property
    def callback_count(self) -> int:
        return len(self._callbacks)


class _Screen:
    def __init__(self, name: str, x: int, width: int = 1920, height: int = 1080) -> None:
        self._name = name
        self._geometry = QRect(x, 0, width, height)
        self._available = QRect(x, 0, width, height - 40)
        self.geometryChanged = _Signal()
        self.availableGeometryChanged = _Signal()
        self.virtualGeometryChanged = _Signal()
        self.logicalDotsPerInchChanged = _Signal()
        self.physicalDotsPerInchChanged = _Signal()

    def name(self) -> str:
        return self._name

    def manufacturer(self) -> str:
        return "Fixture"

    def model(self) -> str:
        return "Panel"

    def serialNumber(self) -> str:
        return self._name

    def geometry(self) -> QRect:
        return QRect(self._geometry)

    def availableGeometry(self) -> QRect:
        return QRect(self._available)

    def devicePixelRatio(self) -> float:
        return 1.0

    def set_geometry(self, rect: QRect) -> None:
        self._geometry = QRect(rect)
        self._available = QRect(rect.x(), rect.y(), rect.width(), rect.height() - 40)


class _App:
    def __init__(self, screens: list[_Screen]) -> None:
        self.screenAdded = _Signal()
        self.screenRemoved = _Signal()
        self.primaryScreenChanged = _Signal()
        self.applicationStateChanged = _Signal()
        self.screens = list(screens)
        self.primary = screens[0] if screens else None


class _FakeQGuiApplication:
    app: _App | None = None

    @classmethod
    def instance(cls):
        return cls.app

    @classmethod
    def screens(cls):
        return [] if cls.app is None else list(cls.app.screens)

    @classmethod
    def primaryScreen(cls):
        return None if cls.app is None else cls.app.primary


class _Scheduler:
    def __init__(self) -> None:
        self.calls: list[tuple[int, object]] = []

    def single_shot(self, delay_ms: int, callback, *args) -> None:
        self.calls.append((int(delay_ms), lambda: callback(*args)))

    def run_next(self) -> None:
        _delay, callback = self.calls.pop(0)
        callback()


@dataclass
class _Window:
    revalidations: int = 0

    def revalidate_bound_screen_geometry(self) -> None:
        self.revalidations += 1


@dataclass
class _Runtime:
    window: _Window
    binding_loss: object | None = None
    display_identity: object = field(default_factory=lambda: SimpleNamespace(screen_key="Fixture|Panel"))


class _Unit:
    def __init__(self, screen_index: int = 0) -> None:
        self.is_retired = False
        self.screen_index = screen_index
        self.runtime = _Runtime(_Window())
        self.reanchors = 0

    def reanchor_for_current_bounds(self) -> None:
        self.reanchors += 1


def _manager(monkeypatch, screens: list[_Screen]):
    app = _App(screens)
    _FakeQGuiApplication.app = app
    for module in (display_module, watch_module):
        monkeypatch.setattr(module, "QGuiApplication", _FakeQGuiApplication)
    scheduler = _Scheduler()
    manager = DisplayManager(thread_manager=scheduler)
    return manager, app, scheduler


def test_same_count_screen_metric_change_rebuilds_generation_authority(monkeypatch):
    """A surviving QScreen geometry change must not remain a window-local mutation."""

    screen = _Screen("DISPLAY1", 0, 2560, 1440)
    manager, _app, scheduler = _manager(monkeypatch, [screen])
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    screen.set_geometry(QRect(-1920, 0, 1920, 1080))
    screen.geometryChanged.emit(screen.geometry())
    # A same-burst work-area signal is coalesced onto the same existing one-shot.
    screen.availableGeometryChanged.emit(screen.availableGeometry())

    assert len(scheduler.calls) == 1
    assert manager.monitor_watch._is_pending is True

    scheduler.run_next()

    assert changes == [1]
    assert len(manager.monitor_watch.signature) == 1
    assert manager.monitor_watch.signature[0][-2] == (-1920, 0, 1920, 1080)
    manager.disconnect_monitor_detection()


def test_work_area_only_change_does_not_rebuild_healthy_displays(monkeypatch):
    """A taskbar/work-area edge is reconciled, but it is not a topology change.

    Each Quick window re-applies its bound screen geometry on this edge itself;
    tearing down every healthy display for it was unnecessary churn.
    """

    screen = _Screen("DISPLAY1", 0, 2560, 1440)
    manager, _app, scheduler = _manager(monkeypatch, [screen])
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    screen._available = QRect(0, 0, 2560, 1380)
    screen.availableGeometryChanged.emit(screen.availableGeometry())
    assert len(scheduler.calls) == 1
    scheduler.run_next()

    assert changes == []
    assert len(manager.monitor_watch.signature) == 1
    manager.disconnect_monitor_detection()


def test_application_resume_with_same_signature_reapplies_bound_quick_geometry(monkeypatch):
    """Resume must repair a displaced native window even when topology ends identical."""

    screen = _Screen("DISPLAY1", 0, 2560, 1440)
    manager, app, scheduler = _manager(monkeypatch, [screen])
    unit = _Unit()
    monkeypatch.setattr(display_module, "QuickDisplayUnit", _Unit)
    manager.displays = [unit]
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    assert len(scheduler.calls) == 1
    scheduler.run_next()

    assert changes == []
    assert unit.runtime.window.revalidations == 1
    assert unit.reanchors == 1
    manager.disconnect_monitor_detection()


def test_same_signature_screen_replacement_rebuilds_displaced_runtime(monkeypatch):
    """A coalesced wake must replace closed input/render owners despite matching facts."""

    original = _Screen("LG", 0, 2560, 1440)
    manager, app, scheduler = _manager(monkeypatch, [original])
    unit = _Unit()
    monkeypatch.setattr(display_module, "QuickDisplayUnit", _Unit)
    manager.displays = [unit]
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)
    original_signature = manager.monitor_watch.signature

    # Windows re-enumerates the same physical monitor with a new QScreen. The
    # first add/remove edge owns the callback; binding loss arrives later in
    # that burst and must survive its coalescing into the unchanged signature.
    replacement = _Screen("LG", 0, 2560, 1440)
    app.screens = [replacement]
    app.primary = replacement
    app.screenAdded.emit(replacement)
    app.screenRemoved.emit(original)
    unit.runtime.binding_loss = object()
    manager.monitor_watch.look_again("quick_binding_loss")
    assert len(scheduler.calls) == 1

    scheduler.run_next()

    assert manager.monitor_watch.signature == original_signature
    assert changes == [1]
    assert unit.runtime.window.revalidations == 0
    assert unit.reanchors == 0
    manager.disconnect_monitor_detection()


def test_same_signature_resume_rebuilds_displaced_runtime(monkeypatch):
    """Resume revalidation cannot revive a runtime whose binding loss closed input."""

    screen = _Screen("LG", 0, 2560, 1440)
    manager, app, scheduler = _manager(monkeypatch, [screen])
    unit = _Unit()
    unit.runtime.binding_loss = object()
    monkeypatch.setattr(display_module, "QuickDisplayUnit", _Unit)
    manager.displays = [unit]
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    scheduler.run_next()

    assert changes == [1]
    assert unit.runtime.window.revalidations == 0
    assert unit.reanchors == 0
    manager.disconnect_monitor_detection()


def test_inactive_application_state_does_not_schedule_reconcile(monkeypatch):
    """Only ApplicationActive is a resume/recovery edge."""

    screen = _Screen("DISPLAY1", 0, 2560, 1440)
    manager, app, scheduler = _manager(monkeypatch, [screen])

    app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationInactive)

    assert scheduler.calls == []
    assert manager.monitor_watch._is_pending is False
    assert manager.monitor_watch._has_resumed is False
    manager.disconnect_monitor_detection()


def test_metric_edge_then_resume_edge_preserves_same_signature_revalidation(monkeypatch):
    """Coalescing must not discard resume intent when another edge scheduled first."""

    screen = _Screen("DISPLAY1", 0, 2560, 1440)
    manager, app, scheduler = _manager(monkeypatch, [screen])
    unit = _Unit()
    monkeypatch.setattr(display_module, "QuickDisplayUnit", _Unit)
    manager.displays = [unit]

    # A metric signal can arrive first during wake even when the final signature
    # settles back to exactly what the manager already owns. It schedules the
    # single coalesced pass. The later ApplicationActive edge must add its resume
    # revalidation intent without adding a second timer.
    screen.geometryChanged.emit(screen.geometry())
    app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)

    assert len(scheduler.calls) == 1
    assert manager.monitor_watch._is_pending is True
    assert manager.monitor_watch._has_resumed is True

    scheduler.run_next()

    assert unit.runtime.window.revalidations == 1
    assert unit.reanchors == 1
    assert manager.monitor_watch._has_resumed is False
    manager.disconnect_monitor_detection()

def test_primary_screen_change_is_part_of_topology_signature(monkeypatch):
    left = _Screen("DISPLAY1", 0)
    right = _Screen("DISPLAY2", 1920)
    manager, app, scheduler = _manager(monkeypatch, [left, right])
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    assert manager.monitor_watch.signature[0][5] is True
    assert manager.monitor_watch.signature[1][5] is False

    app.primary = right
    app.primaryScreenChanged.emit(right)
    assert len(scheduler.calls) == 1
    scheduler.run_next()

    assert changes == [2]
    assert manager.monitor_watch.signature[0][5] is False
    assert manager.monitor_watch.signature[1][5] is True
    manager.disconnect_monitor_detection()


def test_monitor_detection_disconnect_fences_screen_and_resume_edges(monkeypatch):
    screen = _Screen("DISPLAY1", 0)
    manager, app, scheduler = _manager(monkeypatch, [screen])

    # Prove a queued reconcile cannot run after the manager has been detached, though it would find a change.
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)
    screen.set_geometry(QRect(0, 0, 800, 600))
    screen.geometryChanged.emit(screen.geometry())
    assert len(scheduler.calls) == 1
    manager.disconnect_monitor_detection()

    assert screen.geometryChanged.callback_count == 0
    assert screen.availableGeometryChanged.callback_count == 0
    assert app.applicationStateChanged.callback_count == 0
    assert app.primaryScreenChanged.callback_count == 0
    assert manager.monitor_watch._has_resumed is False

    scheduler.run_next()
    assert changes == []
    assert manager.monitor_watch._is_pending is False
    assert manager.monitor_watch._has_resumed is False

    # Later stale Qt edges are fully detached and cannot schedule more work.
    screen.geometryChanged.emit(screen.geometry())
    app.applicationStateChanged.emit(Qt.ApplicationState.ApplicationActive)
    assert scheduler.calls == []

def test_the_look_follows_a_screen_no_signal_told_of(monkeypatch):
    first, second = _Screen("DISPLAY1", 0), _Screen("DISPLAY2", 1920)
    manager, app, scheduler = _manager(monkeypatch, [first])
    app.screens = [first, second]
    first.geometryChanged.emit(first.geometry())
    scheduler.run_next()
    second.geometryChanged.emit(second.geometry())
    assert len(scheduler.calls) == 1
    manager.disconnect_monitor_detection()


def test_a_screen_qt_deletes_under_the_look_is_a_lost_one_and_a_refused_timer_ends_nothing(monkeypatch):
    kept, gone = _Screen("DISPLAY1", 0), _Screen("DISPLAY2", 1920)
    manager, app, scheduler = _manager(monkeypatch, [kept, gone, _Screen("DISPLAY3", 3840)])
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    def deleted():
        raise RuntimeError("Internal C++ object already deleted.")

    gone.geometry = gone.serialNumber = gone.name = deleted
    app.screens = [kept, gone]
    refused = SimpleNamespace(single_shot=lambda *_args: SimpleNamespace(active=False))
    manager._thread_manager, scheduler = refused, manager._thread_manager
    kept.geometryChanged.emit(kept.geometry())
    manager._thread_manager = scheduler
    kept.geometryChanged.emit(kept.geometry())      # the next signal asks again
    scheduler.run_next()
    assert changes == [2]
    manager.disconnect_monitor_detection()


def test_distinct_settled_wake_topologies_reconcile_independently(monkeypatch):
    """A later genuinely different screen set must not be hidden by burst coalescing."""

    lg = _Screen("LG", 0, 2560, 1440)
    msi = _Screen("MSI", 0, 2560, 1440)
    manager, app, scheduler = _manager(monkeypatch, [lg])
    changes: list[int] = []
    manager.monitors_changed.connect(changes.append)

    # First settled wake state: Windows replaces the old logical screen with MSI.
    app.screens = [msi]
    app.primary = msi
    app.screenAdded.emit(msi)
    assert len(scheduler.calls) == 1
    scheduler.run_next()
    assert changes == [1]
    assert [part[1] for part in manager.monitor_watch.signature] == ["MSI"]

    # A distinct topology arriving after that coalesced pass is real new authority,
    # not another edge from the first burst. It must schedule a second reconcile.
    app.screens = [msi, lg]
    app.primary = msi
    app.screenAdded.emit(lg)
    assert len(scheduler.calls) == 1
    scheduler.run_next()
    assert changes == [1, 2]
    assert [part[1] for part in manager.monitor_watch.signature] == ["MSI", "LG"]
    manager.disconnect_monitor_detection()



# A monitor SRPSS is not shown on changes nothing (decision 19, C1, operator's overnight run of 15 Dec) -----------------
def _running_on(monkeypatch, tmp_path, screens, shown, *, selection=None):
    """A manager whose generation was built on ``screens`` and runs on the ``shown`` indices; its real selection,
    resolved against the live list by identity. Returns it with the app, the scheduler, its units and both edges."""
    from core.settings import SettingsManager, monitor_routes
    from rendering.custom_layout_contract import get_screen_signature

    manager, app, scheduler = _manager(monkeypatch, screens)
    monkeypatch.setattr(monitor_routes, "current_screen_identities",
                        lambda: tuple(get_screen_signature(screen) for screen in app.screens))
    monkeypatch.setattr(display_module, "QuickDisplayUnit", _Unit)
    settings = SettingsManager(application="KeptDisplaysTest", storage_base_dir=tmp_path)
    settings.set("display.show_on_monitors", [index + 1 for index in shown] if selection is None else selection)
    manager.settings_manager = settings
    manager.displays = [_Unit(index) for index in shown]
    manager.monitor_watch.built_on(screens)                 # as initialize does
    rebuilt, kept = [], []
    manager.monitors_changed.connect(rebuilt.append)
    manager.displays_kept.connect(lambda: kept.append(True))
    return manager, app, scheduler, rebuilt, kept


def _settle(app, scheduler, screens, primary):
    app.screens, app.primary = list(screens), primary
    app.primaryScreenChanged.emit(primary)
    scheduler.run_next()


def test_a_monitor_it_is_not_shown_on_leaves_returns_and_becomes_primary_without_a_teardown(monkeypatch, tmp_path):
    """15 Dec 00:31 and 15:49: the MSI went, the TV became screen 0, primary, at the origin, and its saver was rebuilt."""
    msi, tv = _Screen("MSI", 0), _Screen("TV", 2560, 2560, 1440)
    manager, app, scheduler, rebuilt, kept = _running_on(monkeypatch, tmp_path, [msi, tv], [1])
    unit = manager.displays[0]
    lost = []
    manager.display_lost.connect(lost.append)

    tv.set_geometry(QRect(0, 0, 2560, 1440))
    _settle(app, scheduler, [tv], tv)
    assert (rebuilt, len(kept), len(manager.monitor_watch.signature)) == ([], 1, 1)
    assert [part[1] for part in manager.monitor_watch.signature] == ["TV"]
    assert (unit.screen_index, unit.runtime.window.revalidations, unit.reanchors) == (1, 1, 1)

    tv.set_geometry(QRect(2560, 0, 2560, 1440))
    _settle(app, scheduler, [msi, tv], msi)
    _settle(app, scheduler, [msi, tv], tv)
    _settle(app, scheduler, [tv, msi], tv)
    assert (rebuilt, len(kept), len(manager.monitor_watch.signature), lost) == ([], 4, 2, [])
    assert manager.displays == [unit] and not unit.is_retired
    manager.disconnect_monitor_detection()


def test_what_still_rebuilds(monkeypatch, tmp_path):
    def rebuilds(name, change, *, shown=(1,), selection=None, serial=True):
        msi, tv = _Screen("MSI", 0), _Screen("TV", 2560, 2560, 1440)
        if not serial:
            tv.serialNumber = lambda: ""
        manager, app, scheduler, rebuilt, kept = _running_on(
            monkeypatch, tmp_path / name, [msi, tv], list(shown), selection=selection)
        screens = change(manager, msi, tv)
        _settle(app, scheduler, screens, screens[0])
        manager.disconnect_monitor_detection()
        assert bool(rebuilt) != bool(kept), name
        return bool(rebuilt)

    def moved(_manager, _msi, tv):
        tv.set_geometry(QRect(0, 0, 2560, 1440))
        return [tv]

    def resized(_manager, msi, tv):
        tv.set_geometry(QRect(2560, 0, 1920, 1080))
        return [msi, tv]

    def rescaled(_manager, msi, tv):
        tv.devicePixelRatio = lambda: 1.5
        return [msi, tv]

    def displaced(manager, msi, tv):
        # 15 Dec 09:17 and 15:51: the MSI came back where the TV was and Qt put the TV's window on it. A live
        # generation is never rebound (R-79), though its own screen is still there.
        manager.displays[0].runtime.binding_loss = object()
        tv.set_geometry(QRect(0, 0, 2560, 1440))
        return [tv]

    assert not rebuilds("control", moved)
    assert rebuilds("shown one resized", resized)
    assert rebuilds("shown one rescaled", rescaled)
    assert rebuilds("shown one gone", lambda _m, msi, _tv: [msi])
    assert rebuilds("window on another screen", displaced)
    assert rebuilds("one of two shown gone", moved, shown=(0, 1))
    assert rebuilds("a display to add", lambda _m, msi, tv: [msi, tv, _Screen("NEW", 9000)], shown=(0, 1), selection="ALL")
    assert rebuilds("no serial, so its saved layout is keyed by its position", moved, serial=False)
    assert rebuilds("nothing shown yet", moved, shown=(), selection=[2])


def test_a_kept_generation_resolves_its_visualizer_route_by_the_numbers_it_started_with(monkeypatch, tmp_path):
    from core.settings.monitor_routes import BINDINGS_KEY
    from engine.visualizer_admission import visualizer_screen_index as resolve
    from rendering.custom_layout_contract import get_screen_signature

    msi, tv = _Screen("MSI", 0), _Screen("TV", 2560, 2560, 1440)
    manager, app, scheduler, _rebuilt, _kept = _running_on(monkeypatch, tmp_path, [msi, tv], [1])
    widgets = {"spotify_visualizer": {"position": "Custom", "monitor": "2"},
               BINDINGS_KEY: {"spotify_visualizer": {"monitor": "2", "screen": get_screen_signature(tv)}}}
    assert manager.monitor_watch.kept_identities is None                     # nothing changed yet: the live list, as always
    tv.set_geometry(QRect(0, 0, 2560, 1440))
    _settle(app, scheduler, [tv], tv)
    assert resolve(widgets, manager.monitor_watch.kept_identities) == manager.displays[0].screen_index == 1
    assert resolve(widgets) == 0                                       # control: the live list calls it 0 now
    manager.disconnect_monitor_detection()
