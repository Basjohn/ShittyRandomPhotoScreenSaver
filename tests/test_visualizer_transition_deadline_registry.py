"""AC-10: the deadline of a change of the Visualizer's mode is a generation-owned ``ThreadManager.single_shot``.

A mode switch arms one bounded deadline. Retiring the owner's display generation
(``ThreadManager.cancel_scheduled_single_shots``, the teardown edge) must cancel it, so it never runs; a live
generation's deadline still fires (control). Until AC-10 the deadline was a raw ``QTimer.singleShot`` the registry
could not see.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest

from core.threading.manager import ThreadManager
from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module
from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
from widgets.spotify_visualizer.visualizer_mode_change import VisualizerModeChange


def _owner(generation: str, reported: list) -> QuickDisplayVisualizerOwner:
    from tests._display_manager_doubles import bare_visualizer_owner

    owner = bare_visualizer_owner()
    owner._host = SimpleNamespace(runtime_generation=generation)
    owner._retired = False
    owner._started = True
    owner._controller = SimpleNamespace(mode_id="bubble")
    owner._transition_clock = lambda: 1.0
    owner.mode_change._report_failure = reported.append
    return owner


def _switch_mode(owner: QuickDisplayVisualizerOwner) -> None:
    assert owner.mode_change.request_mode(
        "spectrum", settings_model=None, resolved_activation=None, technical_cache={},
        logical_kwargs={}, presentation_kwargs={},
    )
    assert owner.mode_change.phase == "fading_out"


@pytest.mark.qt
def test_retiring_the_generation_cancels_a_pending_mode_transition_deadline(monkeypatch, qt_app, qtbot):
    monkeypatch.setattr(owner_module.visualizer_mode_change, "ACTIVATION_DEADLINE_MS", 40)
    # The deadline's fading_out branch restores the outgoing scene; record that it ran.
    retired_reported: list = []
    live_reported: list = []
    retired_generation = f"ac10-retired-{uuid.uuid4().hex}"
    retired = _owner(retired_generation, retired_reported)
    live = _owner(f"ac10-live-{uuid.uuid4().hex}", live_reported)
    restored: list = []
    for owner, name in ((retired, "retired"), (live, "live")):
        owner.place.resolve_ordinary_presentation = lambda: "outgoing_stage"
        owner.place.apply_presentation = lambda _stage, name=name: restored.append(name)
        owner.request_present = lambda: None

    _switch_mode(retired)
    _switch_mode(live)
    cancelled = ThreadManager.cancel_scheduled_single_shots(retired_generation)   # the generation's teardown edge

    qtbot.waitUntil(lambda: "live" in restored, timeout=3000)   # control: the live generation's deadline fires
    qtbot.wait(150)
    assert restored == ["live"], "the retired generation's transition deadline ran after its cancellation"
    assert retired.mode_change.phase == "fading_out"
    assert cancelled == 1
    assert live.mode_change.phase == "idle"
    assert retired_reported == [] and live_reported == []


def test_the_deadline_holds_its_owner_weakly_and_is_tagged_with_the_display_generation(monkeypatch):
    scheduled: list = []
    monkeypatch.setattr(
        ThreadManager, "single_shot", staticmethod(lambda ms, func, *args: scheduled.append((ms, func, args))),
    )
    owner = _owner("ac10-tag", [])
    _switch_mode(owner)

    (ms, func, args), = scheduled
    assert ms == owner_module.visualizer_mode_change.ACTIVATION_DEADLINE_MS
    # A bound method: ThreadManager keeps a WeakMethod and reads the generation from its object. Nothing beside it, so
    # the shot holds neither the request nor whom that tells.
    assert func.__self__ is owner.mode_change and func.__func__ is VisualizerModeChange._on_deadline
    assert args == ()
    assert owner.mode_change._runtime_generation == "ac10-tag"


def test_a_mode_asks_for_another_mode_and_a_preset_for_the_one_that_is_shown(monkeypatch):
    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(lambda *_args: None))
    asked = dict(settings_model=None, resolved_activation=None, technical_cache={}, logical_kwargs={},
                 presentation_kwargs={})
    for request, refused, taken in (("request_mode", "bubble", "spectrum"),
                                    ("request_preset", "spectrum", "bubble")):
        owner = _owner("asked", [])
        assert getattr(owner.mode_change, request)(refused, **asked) is False
        assert getattr(owner.mode_change, request)(taken, **asked) is True
