"""Runtime-shaped contract tests for the coordinated ordinary Quick startup reveal."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QPauseAnimation, QTimer
from PySide6.QtGui import QGuiApplication

from rendering.quick.startup_reveal import (
    QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS,
    QUICK_STARTUP_REVEAL_DELAY_MS,
    QUICK_STARTUP_REVEAL_DURATION_MS,
    QuickStartupRevealCoordinator,
)


def _app() -> QCoreApplication:
    # Quick startup needs a GUI application for QScreen/screen-hotplug ownership,
    # not a QWidget QApplication. Keep this runtime-shaped test on QtGui.
    return QGuiApplication.instance() or QGuiApplication([])


# Hang guard only: the tests wait on the completion edge, never on a duration.
_HANG_GUARD_MS = 60_000


def _run_until_completed(reveal: QuickStartupRevealCoordinator) -> None:
    """Spin the event loop until the coordinator's completion edge, however long
    a loaded machine takes to get there. The guard below only ends a genuine hang
    (the edge never arriving); it is not a deadline the product must meet."""
    if reveal.is_completed:
        return
    loop = QEventLoop()
    reveal.completed.connect(lambda _generation: loop.quit())
    QTimer.singleShot(_HANG_GUARD_MS, loop.quit)
    loop.exec()
    assert reveal.is_completed, "startup reveal never published its completion edge"



def test_startup_reveal_primes_zero_then_completes_at_one_once() -> None:
    _app()
    values: list[float] = []
    completions: list[int] = []

    def sink(value: float) -> int:
        values.append(float(value))
        return 3

    reveal = QuickStartupRevealCoordinator(
        runtime_generation=7,
        opacity_sink=sink,
        duration_ms=12,
        delay_ms=0,
    )
    reveal.completed.connect(completions.append)

    assert reveal.prime() == 3
    assert values == [0.0]
    assert reveal.start() is True
    assert reveal.start() is False

    _run_until_completed(reveal)

    assert completions == [7]
    assert reveal.is_completed is True
    assert values[-1] == 1.0
    assert all(0.0 <= value <= 1.0 for value in values)


def test_startup_reveal_cancel_never_publishes_completion() -> None:
    _app()
    values: list[float] = []
    completions: list[int] = []

    reveal = QuickStartupRevealCoordinator(
        runtime_generation=9,
        opacity_sink=lambda value: values.append(float(value)) or 2,
        duration_ms=50,
        delay_ms=0,
    )
    reveal.completed.connect(completions.append)

    reveal.prime()
    assert reveal.start() is True
    assert reveal.cancel() is True
    assert reveal.cancel() is False

    loop = QEventLoop()
    QTimer.singleShot(80, loop.quit)
    loop.exec()

    assert values[0] == 0.0
    assert completions == []
    assert reveal.is_completed is False


def test_startup_reveal_with_no_initial_targets_still_runs_shared_scalar() -> None:
    _app()
    values: list[float] = []
    completions: list[int] = []

    reveal = QuickStartupRevealCoordinator(
        runtime_generation=11,
        opacity_sink=lambda value: values.append(float(value)) or 0,
        duration_ms=12,
        delay_ms=0,
    )
    reveal.completed.connect(completions.append)

    assert reveal.prime() == 0
    assert reveal.start() is True
    assert completions == []

    _run_until_completed(reveal)

    assert completions == [11]
    assert reveal.is_completed is True
    assert values[0] == 0.0
    assert values[-1] == 1.0



def test_startup_reveal_rescans_targets_created_during_wallpaper_crossfade() -> None:
    _app()
    values: list[float] = []
    target_count = 0

    def sink(value: float) -> int:
        values.append(float(value))
        return target_count

    reveal = QuickStartupRevealCoordinator(
        runtime_generation=13,
        opacity_sink=sink,
        duration_ms=12,
        delay_ms=0,
    )

    # Nothing existed when the hidden scene was primed. A retained family then
    # finishes construction while the desktop -> wallpaper crossfade is running.
    assert reveal.prime() == 0
    target_count = 2
    assert reveal.start() is True
    assert reveal.target_count == 2
    assert values[:2] == [0.0, 0.0]

    _run_until_completed(reveal)

    assert reveal.is_completed is True
    assert values[-1] == 1.0


def _stepped(monkeypatch, frame_ms: float, counted_ms: int, *, pause_at: int | None = None,
             counts_the_pause: bool = False) -> tuple[list[float], list[float]]:
    """A 300 ms hold and a 600 ms fade stepped as Qt Quick's driver steps it: a frame every ``frame_ms``, each counted as
    ``counted_ms``; before frame ``pause_at`` nothing is drawn for 800 ms. (when it ended, the opacities by frame)."""
    from rendering.quick import startup_reveal

    _app()
    clock, values, ended = [1000.0], [], []
    monkeypatch.setattr(startup_reveal, "_now_ms", lambda: clock[0])
    reveal = QuickStartupRevealCoordinator(runtime_generation=1, opacity_sink=lambda v: values.append(v) or 1,
                                           duration_ms=600, delay_ms=300)
    reveal.completed.connect(lambda _generation: ended.append(clock[0] - 1000.0))
    assert reveal.start()
    by_frame = []
    for frame in range(2000):
        clock[0] += frame_ms + (800.0 if frame == pause_at else 0.0)
        counted = counted_ms + (800 if counts_the_pause and frame == pause_at else 0)
        reveal._timeline.setCurrentTime(reveal._timeline.currentTime() + counted)
        by_frame.append(values[-1])
        if reveal.is_completed:
            break
    return ended, by_frame


def test_a_fade_takes_its_time_however_few_frames_are_drawn(monkeypatch) -> None:
    """Qt Quick's driver counts a frame as one refresh of the first display (6 ms at 165 Hz) with two windows, so 60
    frames a second made every fade 2.7 times as long. Its counting stands where the frames keep up."""
    from PySide6.QtCore import QSequentialAnimationGroup

    from rendering.quick import startup_reveal

    ended, _ = _stepped(monkeypatch, 16.7, 6)
    assert len(ended) == 1 and 900 <= ended[0] <= 935
    ended, _ = _stepped(monkeypatch, 6.0, 6)
    assert len(ended) == 1 and 900 <= ended[0] <= 910
    monkeypatch.setattr(startup_reveal, "_RealTimeline", QSequentialAnimationGroup)     # the driver's own count
    ended, _ = _stepped(monkeypatch, 16.7, 6)
    assert ended[0] > 2400


def test_a_fade_goes_on_from_where_a_pause_found_it(monkeypatch) -> None:
    """Nothing drawn for 800 ms in the middle of the fade: the next step is a twelfth of it, not the end."""
    ended, by_frame = _stepped(monkeypatch, 16.7, 6, pause_at=35)
    steps = [b - a for a, b in zip(by_frame, by_frame[1:])]
    assert 0.0 < by_frame[34] < 1.0 and by_frame[35] < 1.0 and max(steps) <= 0.38     # its steepest twelfth
    assert 1650 <= ended[0] <= 1750


def test_a_driver_that_counts_the_pause_does_not_end_the_fade_in_one_step(monkeypatch) -> None:
    """A driver by the clock says after the 800 ms that all of them passed: the fade goes on from where it stood too."""
    from PySide6.QtCore import QSequentialAnimationGroup

    from rendering.quick import startup_reveal

    def steepest(by_frame):
        return max(b - a for a, b in zip(by_frame, by_frame[1:]))

    ended, by_frame = _stepped(monkeypatch, 16.7, 17, pause_at=35, counts_the_pause=True)
    assert by_frame[35] < 1.0 and steepest(by_frame) <= 0.38 and 1650 <= ended[0] <= 1750
    monkeypatch.setattr(startup_reveal, "_RealTimeline", QSequentialAnimationGroup)     # the driver's own count
    _ended, by_frame = _stepped(monkeypatch, 16.7, 17, pause_at=35, counts_the_pause=True)
    assert steepest(by_frame) > 0.4


def test_startup_reveal_adds_relative_hold_then_gentler_animation() -> None:
    """300 ms later and 700 ms longer than previous 1,800 ms baseline."""
    assert QUICK_STARTUP_REVEAL_DELAY_MS == 300
    assert QUICK_STARTUP_REVEAL_DURATION_MS == 1800 + 700
    _app()
    values: list[float] = []
    completions: list[int] = []
    reveal = QuickStartupRevealCoordinator(
        runtime_generation=27,
        opacity_sink=lambda opacity: values.append(float(opacity)) or 1,
        delay_ms=160,  # Shorten only this test; keep a measurable held gate.
        duration_ms=80,
    )
    reveal.completed.connect(completions.append)
    assert reveal.prime() == 1
    assert reveal.start() is True
    assert isinstance(reveal._timeline.currentAnimation(), QPauseAnimation)
    assert reveal._timeline.duration() == 240
    assert values == [0.0, 0.0]

    # The hold ends at the timeline's own edge (pause -> opacity animation), not
    # after a wall-clock wait: nothing may have been published or completed there.
    at_hold_end: list[tuple[list[float], list[int]]] = []
    def on_hold_end(_animation) -> None:
        at_hold_end.append((list(values), list(completions)))
        # A loaded machine may tick straight past the whole easing in one frame,
        # so land one value mid-curve deterministically instead of hoping a
        # frame falls inside the 80 ms.
        reveal._animation.setCurrentTime(reveal._animation.duration() // 2)

    reveal._timeline.currentAnimationChanged.connect(on_hold_end)
    _run_until_completed(reveal)
    assert at_hold_end, "the held gate never handed over to the opacity animation"
    held_values, held_completions = at_hold_end[0]
    assert held_values == [0.0, 0.0]  # No premature opacity publication.
    assert held_completions == []
    assert completions == [27]
    assert values[-1] == 1.0
    assert any(0.0 < value < 1.0 for value in values)
    assert all(0.0 <= value <= 1.0 for value in values)


def test_startup_reveal_cancel_during_delay_keeps_gate_closed() -> None:
    _app()
    values: list[float] = []
    completions: list[int] = []
    reveal = QuickStartupRevealCoordinator(
        runtime_generation=29,
        opacity_sink=lambda opacity: values.append(float(opacity)) or 1,
        delay_ms=110,
        duration_ms=30,
    )
    reveal.completed.connect(completions.append)
    reveal.prime()
    assert reveal.start() is True
    assert reveal.cancel() is True
    hold = QEventLoop()
    QTimer.singleShot(180, hold.quit)
    hold.exec()
    assert values == [0.0, 0.0]
    assert completions == []


def test_startup_desktop_crossfade_is_one_shot_signal_driven_and_precedes_reveal() -> None:
    root = Path(__file__).resolve().parents[1]
    manager = (root / "engine" / "display_manager.py").read_text(encoding="utf-8")
    engine = (root / "engine" / "screensaver_engine.py").read_text(encoding="utf-8")
    overlay = (root / "rendering" / "quick" / "qml" / "OverlayWidget.qml").read_text(encoding="utf-8")

    assert QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS == 1300
    assert "screen.grabWindow(0)" in manager
    assert "capture_startup_desktop_pixmap" in manager
    assert "display.capture_image(" not in manager
    assert 'transition_id="crossfade"' in manager
    assert "_startup_desktop_seed_screens" in manager
    assert manager.index("_prime_quick_startup_desktop_sources(pending_displays)") < manager.index(
        "_prepare_quick_startup_reveal(pending_displays)"
    )
    assert "self._startup_desktop_seed_screens.discard(int(screen_index))" in manager
    assert "if not self._desktop_startup_crossfade_enabled:" in manager
    assert "desktop_startup_crossfade_enabled=(self._runtime_generation == 0)" in engine
    assert "startupRevealOpacity" in overlay
    assert "opacity: fadeOpacity * startupRevealOpacity" in overlay

    # Startup staging must not introduce a recurring timer/poller. The existing
    # reveal uses one Qt animation timeline (pause then QVariantAnimation)
    # and the crossfade uses the retained transition lifecycle/finalization signal.
    prime_start = manager.index("    def _prime_quick_startup_desktop_sources")
    prime_end = manager.index("    def _apply_quick_startup_reveal_opacity", prime_start)
    prime = manager[prime_start:prime_end]
    assert "QTimer" not in prime
    assert "singleShot" not in prime



def test_replacement_runtime_does_not_recapture_desktop() -> None:
    from engine.display_manager import DisplayManager

    app = _app()

    class _MustNotBeTouched:
        @property
        def is_retired(self):
            raise AssertionError("disabled desktop staging must return before display access")

    manager = DisplayManager(
        runtime_generation=4,
        desktop_startup_crossfade_enabled=False,
    )
    manager._startup_desktop_seed_screens = {99}
    try:
        manager._prime_quick_startup_desktop_sources([_MustNotBeTouched()])
        assert manager._startup_desktop_seed_screens == set()
    finally:
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        app.processEvents()

def test_seeded_first_image_uses_fixed_crossfade_without_settings_transition(qt_app) -> None:
    from types import SimpleNamespace

    from PySide6.QtGui import QColor, QImage

    from engine.display_manager import DisplayManager
    from rendering.quick.display_image_route import presentation_image_from_processed_qimage

    def _presentation(width: int, height: int, path: str):
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("#223344"))
        return presentation_image_from_processed_qimage(image, image_path=path)

    class _Unit:
        def __init__(self) -> None:
            self.screen_index = 0
            self._current = _presentation(
                6, 4, "__startup_desktop_screen_0__"
            )
            self.request = None
            self.is_retired = False
            self.runtime = SimpleNamespace(
                scene_controller=SimpleNamespace(presentation_image=self._current)
            )

        def current_image(self):
            return self._current

        def present_captured_image(self, image) -> None:
            self._current = image
            self.runtime.scene_controller.presentation_image = image

        def start_transition(self, request) -> None:
            self.request = request

        def has_running_transition(self) -> bool:
            return False

    manager = DisplayManager(runtime_generation=23)
    unit = _Unit()
    manager.displays = [unit]
    manager._startup_desktop_seed_screens = {0}
    destination = _presentation(8, 5, "first-wallpaper.jpg")
    try:
        # A presentation-only desktop seed is deliberately NOT image/history
        # authority, so engine admission still treats this as the first image.
        assert manager.has_presented_image() is False
        result = manager._present_quick_captured_image(
            unit,
            destination,
            "first-wallpaper.jpg",
            implicit_expected_screens={0},
        )
        assert result == "transition_started"
        assert unit.request is not None
        assert unit.request.transition_id == "crossfade"
        assert unit.request.duration_ms == QUICK_STARTUP_DESKTOP_CROSSFADE_DURATION_MS
        assert unit.request.source_image.source_path == "__startup_desktop_screen_0__"
        assert unit.request.destination_image.source_path == "first-wallpaper.jpg"
        assert manager.current_images == {}

        manager._on_image_displayed(0, "first-wallpaper.jpg")
        assert manager.current_images == {0: "first-wallpaper.jpg"}
        assert manager._startup_desktop_seed_screens == set()
        assert manager.has_presented_image() is True
    finally:
        manager.displays = []
        manager.disconnect_monitor_detection()
        manager.deleteLater()
        qt_app.processEvents()
