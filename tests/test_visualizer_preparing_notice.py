"""The card says that its Visualizer is being prepared: one line and a thin bar while the graphics driver still makes the
pipelines and there is nothing to draw (``Docs/Architecture/Shader_Preparation.md``, "What is seen").

The owner decides at the presentations it has anyway (no timer): only past a second, only for pipelines, and only until the
first drawn frame. The scene fades the notice in and out from wherever it stands and keeps nothing of it at rest.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QElapsedTimer
from PySide6.QtQuick import QQuickItem

WIDTH, HEIGHT = 960, 540
CHROME = {"border_width": 4.0, "corner_radius": 8.0, "content_inset": 0.0,
          "background_color": (20, 22, 26, 200), "border_color": (230, 234, 240, 255),
          "shadow_enabled": True, "shadow_color": (0, 0, 0, 150), "shadow_blur": 18.0,
          "shadow_offset": (4.0, 4.0), "shadow_spread": 0.0, "shadow_extensions": (0.0, 0.0, 4.0, 4.0)}


# ------------------------------------------------------------------------------------------------ the owner

@dataclass(frozen=True)
class _Identity:
    mode_id: str
    activation_id: int


class _Host:
    """The place, and the item on it."""

    def __init__(self) -> None:
        self.visualizer_item = self
        self.prepared, self.units, self.said, self.asked = False, (0, 0), [], 0

    def renderer_prepared(self, _mode, _activation) -> bool:
        self.asked += 1
        return self.prepared

    def renderer_units_left(self, _mode, _activation) -> tuple[int, int]:
        return self.units

    def show_visualizer_preparation(self, name, share) -> None:
        self.said.append((name, share))

    def set_visualizer_expanded_overlays_drawn(self, _drawn) -> None:
        pass


@pytest.fixture
def card():
    """An owner at rest on one host, and its clock: ``present(seconds)`` is one presentation so much later."""
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    host, clock = _Host(), SimpleNamespace(now=100.0)
    owner._retired, owner._sync = False, SimpleNamespace(sync_latest=lambda: True)
    owner._transition_clock = lambda: clock.now
    owner._controller = SimpleNamespace(mode_id="extruded_bubble", render_identity=object())
    owner.mode_change.phase = "idle"
    owner._host, owner._render_identity = host, _Identity("extruded_bubble", 1)

    def present(seconds: float) -> list:
        clock.now += seconds
        host.said.clear()
        owner.sync_present()
        return list(host.said)

    return SimpleNamespace(owner=owner, host=host, present=present)


def test_a_wait_longer_than_a_second_is_said_with_how_far_it_is_and_ends_with_the_first_drawn_frame(card):
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    card.host.units = (8, 8)
    assert card.present(0.0) == card.present(0.6) == []                       # nobody notices this yet
    ((name, share),) = card.present(0.6)
    assert name == get_visualizer_mode_descriptor("extruded_bubble").display_name and share == 0.0
    card.host.units = (2, 8)
    ((_name, later),) = card.present(0.5)
    assert later == pytest.approx(0.75)
    card.host.prepared, card.host.units = True, (0, 0)
    assert card.present(0.1) == [("", 0.0)]                                   # once
    asked = card.host.asked
    assert card.present(5.0) == [] and card.host.asked == asked               # and nothing is asked at rest


def test_a_visualizer_that_is_there_within_the_second_says_nothing(card):
    card.host.units = (8, 8)
    assert card.present(0.0) == card.present(0.9) == []
    card.host.prepared = True
    assert card.present(0.2) == card.present(5.0) == []


def test_a_wait_for_anything_but_pipelines_is_not_said(card):
    """No frame of the engine yet, a window that draws nothing: "Preparing" would be wrong and the bar would stand still."""
    assert card.present(0.0) == card.present(3.0) == card.present(3.0) == []


def test_between_the_last_pipeline_and_the_first_frame_the_line_stays(card):
    card.host.units = (1, 8)
    card.present(0.0)
    assert card.present(1.5)
    card.host.units = (0, 0)
    assert card.present(0.1) == []


def test_a_presentation_after_admission_closed_asks_nothing_of_a_place_that_may_be_gone(card):
    card.host.units = (4, 8)
    card.owner._controller.render_identity = None
    assert card.present(0.0) == card.present(3.0) == [] and card.host.asked == 0


def test_every_activation_has_its_own_second(card):
    card.host.prepared = True
    card.present(0.0)
    card.host.prepared, card.host.units = False, (4, 4)
    card.owner._render_identity = _Identity("waveform_ribbon", 2)
    assert card.present(30.0) == card.present(0.5) == []
    assert len(card.present(0.6)) == 1
    card.owner._render_identity = _Identity("sphere", 3)                      # that one never came
    assert card.present(0.1) == [("", 0.0)]


@pytest.mark.parametrize("park", ("_apply_park", "_end_session_for_park"))
def test_a_park_takes_the_line_away_with_the_presentations_that_would_end_it(card, monkeypatch, park):
    from widgets.spotify_visualizer import visualizer_park

    card.host.units = (4, 8)
    card.present(0.0)
    assert card.present(2.0)
    owner = card.owner
    owner._controller = SimpleNamespace(
        mode_id="extruded_bubble", engine=None, logical_mailbox=SimpleNamespace(clear=lambda: None, last_taken=None))
    owner._started, owner._engine_acquired = True, False
    for name in ("_say_whether_it_runs", "_hold_for_recovery", "_begin_worker_recovery"):
        monkeypatch.setattr(type(owner), name, lambda *_a, **_k: None)
    monkeypatch.setattr(visualizer_park, "park_logical_side", lambda *_a, **_k: False)
    card.host.said.clear()
    getattr(owner, park)(*((False,) if park == "_apply_park" else ()))
    assert card.host.said == [("", 0.0)]


def test_the_presentation_that_gives_an_owed_frame_up_and_parks_says_nothing_more(card):
    """Nothing presents after it, so a line it brought back would stand on the paused card."""
    card.host.units = (4, 8)
    card.present(0.0)
    assert card.present(2.0)

    def gives_up() -> bool:
        card.owner._unparked = False
        card.owner._stop_saying_preparing()
        return True

    card.owner._sync = SimpleNamespace(sync_latest=gives_up)
    assert card.present(1.0) == [("", 0.0)]


# ------------------------------------------------------------------------------------------------ the card

@pytest.fixture
def display(qt_app, native_core):
    from tools.expanded_visualizer_evidence import HiddenDisplayHost

    host = HiddenDisplayHost(WIDTH, HEIGHT, dpr=1.0)
    try:
        yield host
    finally:
        host.close()


def _stand(display, mode="extruded_bubble", size=(420.0, 280.0)) -> QQuickItem:
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.presentation_geometry import resolve_visualizer_presentation

    display.scene.visualizer_surface.apply_presentation(resolve_visualizer_presentation(
        policy=get_visualizer_presentation_policy(mode), display_size=(WIDTH, HEIGHT), outer_origin=(30.0, 30.0),
        committed_outer_size=size, viewport_extent=size, **CHROME), active=True)
    return display.scene.visualizer_surface.shell


def _notice(root) -> QQuickItem | None:
    return root.findChild(QQuickItem, "visualizerPreparingNotice")


def _until(display, root, reached, milliseconds: int = 5000) -> list[float]:
    """How much of the notice shows, a reading a frame, until ``reached``."""
    clock, seen = QElapsedTimer(), []
    clock.start()
    while clock.elapsed() < milliseconds:
        display.render()
        seen.append(float(root.property("preparingPresence")))
        if reached(seen[-1]):
            return seen
    raise AssertionError(f"the notice's fade stands at {seen[-1]}")


@pytest.mark.qt
def test_the_line_and_the_bar_fade_in_and_out_and_leave_nothing_behind(display):
    root = _stand(display)
    display.render()
    assert _notice(root) is None
    display.scene.visualizer_surface.show_preparation("Night Water", 0.5)
    way_in = _until(display, root, lambda value: value >= 1.0)
    assert any(0.0 < value < 1.0 for value in way_in) and way_in == sorted(way_in)
    notice = _notice(root)
    assert notice.findChild(QQuickItem, "visualizerPreparingText").property("text") == "Preparing Night Water"
    display.scene.visualizer_surface.show_preparation("", 0.0)
    way_out = _until(display, root, lambda value: value <= 0.0)
    assert any(0.0 < value < 1.0 for value in way_out) and way_out == sorted(way_out, reverse=True)
    display.render()
    assert _notice(root) is None


@pytest.mark.qt
def test_a_visualizer_that_comes_during_the_fade_in_turns_it_round_where_it_stands(display):
    root = _stand(display)
    display.scene.visualizer_surface.show_preparation("Night Water", 0.0)
    top = _until(display, root, lambda value: value > 0.2)[-1]
    display.scene.visualizer_surface.show_preparation("", 0.0)
    assert max(_until(display, root, lambda value: value <= 0.0)) < min(1.0, top + 0.2)


@pytest.mark.qt
def test_the_notice_stands_in_the_middle_of_its_card_at_every_size_and_takes_no_input(display):
    for size in ((420.0, 280.0), (150.0, 60.0), (900.0, 500.0)):
        root = _stand(display, size=size)
        display.scene.visualizer_surface.show_preparation("Night Water", 0.5)
        _until(display, root, lambda value: value >= 1.0)
        notice = _notice(root)
        placed = notice.mapRectToItem(root, notice.boundingRect())
        assert placed.left() >= 0 and placed.top() >= 0 and placed.right() <= size[0] and placed.bottom() <= size[1]
        assert abs(placed.center().x() - size[0] / 2) <= 1 and abs(placed.center().y() - size[1] / 2) <= 1
        assert not notice.isEnabled()


@pytest.mark.qt
def test_only_a_visualizer_without_a_card_gets_one_behind_the_line(display):
    for mode, own in (("extruded_bubble", True), ("sphere", False)):
        root = _stand(display, mode)
        assert bool(root.property("cardShellEnabled")) is own
        display.scene.visualizer_surface.show_preparation("Night Water", 0.5)
        _until(display, root, lambda value: value >= 1.0)
        plate = _notice(root).findChild(QQuickItem, "overlayCard")
        assert (plate is None) is own
