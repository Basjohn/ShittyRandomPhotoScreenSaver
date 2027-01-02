"""A healthy display's widgets are never held behind a failed or stalled sibling.

The coordinated retained reveal used to wait for *every* selected display
without bound, so one display whose Quick readiness failed, or that never
reached a first frame, kept all widgets on the healthy displays at opacity 0.
The bounded wait that fixed it then drove the shared fade on every display,
so a stalled display inherited the fade before its first wallpaper presented.

These bars run the real DisplayManager gate and per-display gate projection,
the real startup-reveal coordinator (QVariantAnimation) and ThreadManager's
real one-shot on the Qt loop. Display units are primitive stand-ins that store
each display's startup gate the way the retained host does; they prove the
gating contract, not native Windows presentation.
"""

from __future__ import annotations

import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSize

import engine.startup_reveal as startup_reveal_module
from engine.display_manager import DisplayManager
from rendering.quick.state import QuickSceneReadiness
from tests._display_manager_doubles import scene_controller_double, visualizer_surface_double

GENERATION = 91


class _Gate:
    """One display's stored startup gate (host or Visualizer root)."""

    def __init__(self) -> None:
        self.value = 1.0  # the retained host's pre-prime default
        self.history: list[tuple[float, float]] = []

    def set(self, value: float) -> None:
        self.value = float(value)
        self.history.append((time.monotonic(), self.value))

    def set_startup_reveal_opacity(self, value: float) -> tuple[str, ...]:
        self.set(value)
        return ("clock",)


def _ready(screen_index: int) -> QuickSceneReadiness:
    return QuickSceneReadiness(
        screen_index=screen_index,
        runtime_generation=GENERATION,
        qml_root_created=True,
        scene_graph_initialized=True,
        frame_presented=True,
        background_drawn=True,
    )


def _display(screen_index: int):
    widgets = _Gate()
    visualizer = _Gate()

    def _set_visualizer(value: float) -> bool:
        visualizer.set(value)
        return True

    unit = SimpleNamespace(
        screen_index=screen_index,
        is_retired=False,
        presenter=widgets,
        runtime=SimpleNamespace(
            scene_readiness=_ready(screen_index),
            scene_controller=scene_controller_double(
                visualizer_surface=visualizer_surface_double(set_startup_reveal_opacity=_set_visualizer),
            ),
        ),
    )
    return unit, widgets, visualizer


def _make_manager(monkeypatch, *, reveal_ms: int | None):
    monkeypatch.setattr(
        startup_reveal_module,
        "QUICK_STARTUP_REVEAL_STALL_DEADLINE_MS",
        120,
    )
    if reveal_ms is not None:
        monkeypatch.setattr(
            startup_reveal_module,
            "QUICK_STARTUP_REVEAL_DURATION_MS",
            reveal_ms,
        )
    manager = DisplayManager(
        thread_manager=None,
        runtime_generation=GENERATION,
    )
    units = [_display(0), _display(1)]
    manager.displays = [unit for unit, _widgets, _visualizer in units]
    manager.startup_reveal.prime()
    reveals: list[int] = []
    first_frames: list[int] = []
    manager.startup_reveal_completed.connect(reveals.append)
    manager.authoritative_first_frames_ready.connect(first_frames.append)
    return manager, units, reveals, first_frames


def _retire(manager) -> None:
    manager.startup_reveal.cancel()
    manager.disconnect_monitor_detection()
    manager.displays = []
    manager.deleteLater()


@pytest.fixture
def two_display_manager(qt_app, monkeypatch):
    manager, units, reveals, first_frames = _make_manager(monkeypatch, reveal_ms=40)
    yield manager, manager.startup_reveal.shared, units, reveals, first_frames
    _retire(manager)


def test_all_ready_displays_reveal_together_without_waiting(two_display_manager, qtbot):
    manager, coordinator, units, reveals, _first = two_display_manager

    manager.startup_reveal.display_ready(0)
    assert coordinator.is_started is False
    manager.startup_reveal.display_ready(1)
    assert coordinator.is_started is True
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
    # The ordinary shape: one shared fade opened every display.
    for _unit, widgets, visualizer in units:
        assert widgets.value == 1.0
        assert visualizer.value == 1.0
    assert manager.startup_reveal._late == {}


def test_stalled_display_releases_healthy_reveal_after_bounded_wait(
    two_display_manager,
    qtbot,
):
    manager, coordinator, units, reveals, _first = two_display_manager
    (_u0, widgets0, _v0), (_u1, widgets1, visualizer1) = units

    manager.startup_reveal.display_ready(0)
    # Healthy siblings are still given the bounded window to arrive.
    qtbot.wait(40)
    assert coordinator.is_started is False

    qtbot.waitUntil(lambda: coordinator.is_started, timeout=2000)
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
    assert widgets0.value == 1.0
    # The stalled display did not inherit the healthy display's fade.
    assert widgets1.value == 0.0
    assert visualizer1.value == 0.0

    # The late sibling gets its own reveal; the shared one neither restarts
    # nor re-emits lifecycle completion.
    manager.startup_reveal.display_ready(1)
    qtbot.waitUntil(lambda: widgets1.value == 1.0, timeout=2000)
    qtbot.wait(100)
    assert reveals == [GENERATION]
    manager.startup_reveal.display_ready(1)  # every later image re-marks ready
    assert len(manager.startup_reveal._late) == 1


def _gates(units):
    return [gate for _unit, *gates in units for gate in gates]


def _show_wallpaper(manager, screen: int, path: str) -> None:
    unit = manager.displays[screen]
    manager._on_quick_readiness_changed(unit, _ready(screen), manager._display_startup_generation)
    manager._on_image_displayed(screen, path)


def test_a_later_wallpaper_fades_no_widget_again(two_display_manager, qtbot):
    """Every picture marks its display ready anew: neither the shared fade nor a late display's own runs twice."""
    manager, coordinator, units, reveals, _first = two_display_manager
    _show_wallpaper(manager, 0, "first.jpg")
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)     # without display 1, after the wait
    _show_wallpaper(manager, 1, "late.jpg")
    qtbot.waitUntil(lambda: units[1][1].value == 1.0, timeout=2000)
    written = [len(gate.history) for gate in _gates(units)]
    for unit in manager.displays:
        _show_wallpaper(manager, unit.screen_index, "next.jpg")
    qtbot.wait(400)                                                     # past the hold and a whole fade
    assert [len(gate.history) for gate in _gates(units)] == written
    assert [gate.value for gate in _gates(units)] == [1.0] * 4


def test_a_display_that_fails_during_the_shared_fade_does_not_start_it_again(two_display_manager, qtbot):
    manager, coordinator, units, reveals, _first = two_display_manager
    for unit in manager.displays:
        _show_wallpaper(manager, unit.screen_index, "first.jpg")
    assert coordinator.is_started and not coordinator.is_completed
    manager.startup_reveal.display_failed(1)
    assert manager.startup_reveal._cohort == {0, 1}
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
    assert [gate.value for gate in _gates(units)] == [1.0] * 4


def test_a_renewal_ends_a_late_displays_fade_where_it_stands(qt_app, monkeypatch, qtbot):
    manager, units, reveals, _first = _make_manager(monkeypatch, reveal_ms=600)
    try:
        reveal = manager.startup_reveal
        _show_wallpaper(manager, 0, "first.jpg")
        qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=4000)
        assert not reveal.is_running
        _show_wallpaper(manager, 1, "late.jpg")
        assert reveal.is_running                                        # the renewal has to take this one over too
        qtbot.waitUntil(lambda: 0.0 < units[1][1].value < 1.0, timeout=4000)
        reveal.cancel()
        assert not reveal.is_running
        stands = units[1][1].value
        qtbot.wait(300)
        assert units[1][1].value == stands < 1.0
    finally:
        _retire(manager)


def test_failed_display_readiness_stops_gating_immediately(two_display_manager, qtbot):
    manager, coordinator, units, reveals, first_frames = two_display_manager
    failed_unit = manager.displays[1]
    widgets1 = units[1][1]

    manager._on_image_displayed(0, "healthy.jpg")
    manager.startup_reveal.display_ready(0)
    assert first_frames == []
    assert coordinator.is_started is False

    manager._on_quick_readiness_changed(
        failed_unit,
        QuickSceneReadiness(
            screen_index=1,
            runtime_generation=GENERATION,
            qml_root_created=True,
            error="render thread failed",
        ),
        manager._display_startup_generation,
    )

    assert first_frames == [GENERATION]
    assert coordinator.is_started is True
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
    assert widgets1.value == 0.0


@pytest.mark.parametrize("lost", [True, False])
def test_a_display_windows_took_away_is_no_error_in_the_log(two_display_manager, caplog, lost):
    """Its window's scene ends with it (16 Dec, a real loss logged an ERROR); a scene that ends by itself is one."""
    import logging

    manager, *_rest = two_display_manager
    unit = manager.displays[1]
    unit.runtime = SimpleNamespace(**{**vars(unit.runtime), "binding_loss": object() if lost else None})
    with caplog.at_level(logging.INFO):
        manager._on_quick_readiness_changed(unit, QuickSceneReadiness(
            screen_index=1, runtime_generation=GENERATION, qml_root_created=True, scene_graph_invalidated=True),
            manager._display_startup_generation)
    levels = {record.levelno for record in caplog.records if "[DISPLAY] " in record.getMessage()}
    assert levels == {logging.INFO if lost else logging.ERROR}
    assert 1 in manager.startup_reveal._failed                      # its siblings stop waiting either way


def test_retired_manager_deadline_never_reveals(two_display_manager, qtbot):
    manager, coordinator, units, reveals, _first = two_display_manager

    manager.startup_reveal.display_ready(0)
    manager.startup_reveal.end()  # the generation's displays retired
    qtbot.wait(300)
    assert coordinator.is_started is False
    assert reveals == []
    assert [widgets.value for _unit, widgets, _vis in units] == [0.0, 0.0]


def _pictures(manager, desktop) -> tuple[dict[int, object], dict[int, object]]:
    """Displays that take pictures: ``desktop`` is what they show before. What each was given at once, and by a fade."""
    from PySide6.QtGui import QImage

    from rendering.quick.image_boundary import capture_qimage

    at_once: dict[int, object] = {}
    faded: dict[int, object] = {}
    for unit in manager.displays:
        picture = QImage(64, 36, QImage.Format.Format_RGB32)
        picture.fill(0x406080)
        before = capture_qimage(picture, identity=f"desktop{unit.screen_index}", source_path="desktop",
                                device_pixel_ratio=1.5) if desktop else None
        unit.target_size = lambda: QSize(64, 36)
        unit.runtime.window = SimpleNamespace(bound_screen=SimpleNamespace(devicePixelRatio=lambda: 1.5))
        unit.current_image = lambda before=before: before
        unit.has_running_transition = lambda screen=unit.screen_index: screen in faded
        unit.present_captured_image = lambda image, screen=unit.screen_index: at_once.__setitem__(screen, image)
        unit.start_transition = lambda request, screen=unit.screen_index: faded.__setitem__(screen, request)
    if desktop:
        manager.startup_reveal.desktop_screens.update(unit.screen_index for unit in manager.displays)
    return at_once, faded


def test_a_reveal_that_has_begun_is_not_darkened(two_display_manager, qtbot):
    manager, coordinator, _units, reveals, _first = two_display_manager
    at_once, faded = _pictures(manager, True)
    for screen in (0, 1):
        manager.startup_reveal.display_ready(screen)
    assert coordinator.is_started and reveals == []
    manager.startup_reveal.go_without_a_wallpaper()
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
    manager.startup_reveal.go_without_a_wallpaper()
    assert at_once == faded == {}


@pytest.mark.parametrize("drawn", (True, False), ids=("over the desktop", "over black"))
def test_a_start_that_finds_no_picture_shows_its_widgets_without_one(two_display_manager, qtbot, drawn):
    manager, coordinator, units, reveals, first_frames = two_display_manager
    first, second = manager.displays
    at_once, faded = _pictures(manager, drawn)
    known = replace(_ready(0), background_drawn=drawn)
    manager._on_quick_readiness_changed(first, known, manager._display_startup_generation)
    manager.startup_reveal.go_without_a_wallpaper()
    assert coordinator.is_started is False                              # the other display is not up yet
    # Dark behind closed gates: the desktop is not left on show, and goes by a fade. A change waits for that.
    dark = {screen: request.destination_image for screen, request in faded.items()} if drawn else at_once
    assert set(dark) == {0, 1} and all("dark" in image.source_path for image in dark.values())
    assert (at_once if drawn else faded) == {} and manager.has_transition_work_pending() is drawn
    assert not manager.has_presented_image()
    faded.clear()
    for display in manager.displays if drawn else ():
        manager.image_batch.finalized(display, SimpleNamespace(destination_image_identity=dark[display.screen_index].identity))
    assert not manager.has_transition_work_pending() and manager.current_images == {}
    manager._on_quick_readiness_changed(second, replace(_ready(1), background_drawn=drawn),
                                        manager._display_startup_generation)
    qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
    assert [gate.value for gate in _gates(units)] == [1.0] * 4
    # The first wallpaper still comes out of the desktop's picture, and moves no widget.
    assert manager.startup_reveal.desktop_screens == {0, 1} and first_frames == []
    written = [len(gate.history) for gate in _gates(units)]
    for screen in (0, 1):
        _show_wallpaper(manager, screen, "at last.jpg")
    qtbot.wait(400)
    assert first_frames == [GENERATION] and reveals == [GENERATION]
    assert [len(gate.history) for gate in _gates(units)] == written


def _presented_without_background(screen_index: int) -> QuickSceneReadiness:
    """A scene that presented a frame whose background has drawn no photo yet (the frame may be black or the desktop)."""
    return replace(_ready(screen_index), background_drawn=False)


@pytest.mark.parametrize("backend", ["vulkan", "opengl"])
def test_on_every_backend_a_display_reveals_only_once_its_first_wallpaper_is_displayed_and_drawn(
    backend,
    qt_app,
    qtbot,
    monkeypatch,
):
    # N5.2h audit item 1: on both backends a presented frame alone reveals nothing (the widgets would fade in over
    # black or the desktop); nor does a drawn background before the display's first authored wallpaper is displayed.
    # Only both, per display, open the shared reveal.
    from rendering.quick import bootstrap

    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: backend)
    manager, _units, reveals, first_frames = _make_manager(monkeypatch, reveal_ms=40)
    try:
        coordinator = manager.startup_reveal.shared
        startup = manager._display_startup_generation
        # A presented frame with no photo drawn, and the first wallpaper displayed: still nothing.
        for unit in manager.displays:
            manager._on_quick_readiness_changed(unit, _presented_without_background(unit.screen_index), startup)
            manager._on_image_displayed(unit.screen_index, f"first{unit.screen_index}.jpg")
        assert first_frames == [GENERATION]
        qtbot.wait(300)
        assert coordinator.is_started is False and reveals == []
    finally:
        _retire(manager)

    manager, _units, reveals, first_frames = _make_manager(monkeypatch, reveal_ms=40)
    try:
        coordinator = manager.startup_reveal.shared
        startup = manager._display_startup_generation
        # The background drew (the desktop snapshot, say) but no authored wallpaper is displayed: nothing.
        for unit in manager.displays:
            manager._on_quick_readiness_changed(unit, _ready(unit.screen_index), startup)
        qtbot.wait(300)
        assert coordinator.is_started is False and reveals == []
        # Each display's first wallpaper displayed: the shared reveal opens.
        for unit in manager.displays:
            manager._on_image_displayed(unit.screen_index, f"first{unit.screen_index}.jpg")
        qtbot.waitUntil(lambda: reveals == [GENERATION], timeout=2000)
        assert first_frames == [GENERATION]
    finally:
        _retire(manager)


def _non_decreasing(history: list[tuple[float, float]]) -> bool:
    values = [value for _t, value in history]
    return all(later >= earlier for earlier, later in zip(values, values[1:]))


def test_late_display_fades_in_on_its_own_after_its_first_wallpaper(
    qt_app,
    qtbot,
    monkeypatch,
):
    """Two monitors, real 300 ms hold + 2,500 ms fades: late sibling."""

    manager, units, reveals, _first = _make_manager(monkeypatch, reveal_ms=None)
    try:
        coordinator = manager.startup_reveal.shared
        (unit0, widgets0, visualizer0), (unit1, widgets1, visualizer1) = units
        startup = manager._display_startup_generation
        duration_s = startup_reveal_module.QUICK_STARTUP_REVEAL_DURATION_MS / 1000.0
        assert duration_s == 2.5
        from rendering.quick.startup_reveal import QUICK_STARTUP_REVEAL_DELAY_MS
        assert QUICK_STARTUP_REVEAL_DELAY_MS == 300

        # Before: every display is primed closed.
        assert [widgets0.value, visualizer0.value, widgets1.value, visualizer1.value] == [0.0] * 4

        # Display 0 becomes ready the production way; display 1 stalls.
        manager._on_quick_readiness_changed(unit0, _ready(0), startup)
        manager._on_image_displayed(0, "healthy.jpg")
        assert coordinator.is_started is False
        qtbot.waitUntil(lambda: coordinator.is_started, timeout=2000)
        shared_started = time.monotonic()

        # During the healthy fade the stalled display stays closed.
        qtbot.waitUntil(lambda: 0.2 < widgets0.value < 0.8, timeout=2000)
        assert widgets1.value == 0.0 and visualizer1.value == 0.0

        # Quick readiness alone (its wallpaper not yet displayed) is not enough.
        manager._on_quick_readiness_changed(unit1, _ready(1), startup)
        qtbot.wait(100)
        assert widgets1.value == 0.0 and visualizer1.value == 0.0

        # Its first wallpaper finishes presenting mid-way through the healthy fade.
        healthy_at_recovery = widgets0.value
        assert 0.0 < healthy_at_recovery < 1.0
        late_started = time.monotonic()
        manager._on_image_displayed(1, "late.jpg")

        # The healthy display finishes on its own schedule, never restarted.
        qtbot.waitUntil(lambda: widgets0.value == 1.0, timeout=4000)
        healthy_done = time.monotonic()
        assert healthy_done - shared_started < duration_s + 0.3 + 0.6
        assert _non_decreasing(widgets0.history)
        assert reveals == [GENERATION]
        # Display 1 is still mid-fade when display 0 completes.
        assert 0.0 < widgets1.value < 1.0

        # After: display 1 reaches full opacity through its own gentle fade.
        qtbot.waitUntil(lambda: widgets1.value == 1.0, timeout=4000)
        late_done = time.monotonic()
        assert late_done - late_started >= duration_s + 0.3 - 0.2
        assert all(value == 0.0 for t, value in widgets1.history if t < late_started)
        assert _non_decreasing(widgets1.history)
        intermediate = [value for t, value in widgets1.history if 0.0 < value < 1.0]
        assert len(intermediate) >= 10  # gradual, not an abrupt jump to 1.0
        assert visualizer1.value == 1.0
        assert all(value == 0.0 for t, value in visualizer1.history if t < late_started)
        # The late reveal publishes no second generation completion.
        qtbot.wait(100)
        assert reveals == [GENERATION]
    finally:
        _retire(manager)
