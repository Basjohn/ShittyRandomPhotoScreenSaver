"""When Nothing Plays: Idle or Pause (Docs/Future_Work/Pause_Controls_and_Hidden_Work.md decision 22, operator 26 Dec).

With Pause chosen a Visualizer that hears nothing freezes and comes back "exactly as after a normal pause": one more park
reason (``nothing_plays``), set from Media's own word after a short hold, taken away the moment music plays, its return
the pause's own (``_renew_session``) with a frozen-image crossfade on Vulkan when playback resumes in place.
The REAL owner on the unshown rig of ``test_visualizer_pause_session_renewal``: on
the engine worker behind the supervisor stand-in, and in process; recorded music, no device, no window.
"""
from __future__ import annotations

import itertools
from types import SimpleNamespace

import pytest

from tests.test_visualizer_owner_engine_worker import _pump
from tests.test_visualizer_owner_engine_worker_liveness import _record_fades
from tests.test_visualizer_pause_session_renewal import (  # noqa: F401  (fixtures)
    _handover, _in_process_rig, _no_device_and_a_fresh_run, _sent, _stand_in_rig, pcm)
from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module
from widgets.spotify_visualizer import visualizer_park
from widgets.spotify_visualizer.visualizer_park import (
    PARK_REASON_DISPLAY_POWER, PARK_REASON_NOTHING_PLAYS, PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, ParkState)

HOLD_MS = 120


@pytest.fixture(autouse=True)
def _short_hold(monkeypatch):
    monkeypatch.setattr(visualizer_park, "NOTHING_PLAYS_HOLD_MS", HOLD_MS)
    # These rigs' windows are never shown, so nothing is drawn and the frame a parked card is owed is always given up
    # for at the owner's bound (the pause renewal's test holds that bound): short here, or each one waits 1.5 s.
    monkeypatch.setattr(owner_module, "_PREPARED_REVEAL_DEADLINE_S", 0.1)


@pytest.fixture
def rigs(pcm):  # noqa: F811
    """``build(worker, mode, **host)``: (stand-in or None, rig, owner with Pause chosen, shown in full)."""
    from widgets.spotify_visualizer import engine_worker_link

    built = []

    def build(worker: bool = True, mode: str = "spectrum", *, pause: bool = True):
        if worker:
            stand_in, rig, owner = _stand_in_rig(pcm, mode)
        else:
            stand_in, (rig, owner) = None, _in_process_rig(pcm, mode)
        built.append((stand_in, rig))
        owner.pause_when_nothing_plays(pause)
        _shown(rig, owner)
        return stand_in, rig, owner

    with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):    # every renewed session's too
        yield build
    for stand_in, rig in reversed(built):
        rig.close()
        if stand_in is not None:
            stand_in.close()


def _shown(rig, owner) -> None:
    """Pump until the card is fully shown at rest."""
    _pump(rig, 15.0, until=lambda: not owner._owes_paused_frame() and owner._mode_transition_phase == "idle")
    assert not owner._owes_paused_frame() and owner._mode_transition_phase == "idle"


def _count_deadlines(monkeypatch, owner) -> list:
    """Every single-shot armed for the hold from now on."""
    from core.threading.manager import ThreadManager

    armed: list = []
    single_shot = ThreadManager.single_shot

    def counting(delay_ms, func, *args, **kwargs):
        handle = single_shot(delay_ms, func, *args, **kwargs)
        if getattr(func, "__self__", None) is owner and func.__name__ == "_on_silence":
            armed.append(handle)
        return handle

    monkeypatch.setattr(ThreadManager, "single_shot", staticmethod(counting))
    return armed


def _fall_silent(rig, owner) -> None:
    """Media says nothing plays, and the hold passes."""
    owner.set_playing(False)
    _pump(rig, 5.0, until=lambda: PARK_REASON_NOTHING_PLAYS in owner.park_reasons)
    assert PARK_REASON_NOTHING_PLAYS in owner.park_reasons


def _record_phases(rig, owner) -> list:
    """The owner's phases in order, each once, from now on, as its presentations pass through them."""
    phases = [owner._mode_transition_phase]
    sync = owner._sync_present_transaction

    def recording():
        done = sync()
        if owner._mode_transition_phase != phases[-1]:
            phases.append(owner._mode_transition_phase)
        return done

    owner._sync_present_transaction = recording
    return phases


@pytest.mark.qt
@pytest.mark.parametrize("worker, mode", [(True, "spectrum"), (False, "spectrum"), (True, "sphere"), (False, "sphere")])
def test_the_return_renews_once_and_only_vulkan_blends_without_replaying_the_old_state(qt_app, rigs, worker, mode):
    from rendering.quick.bootstrap import quick_backend_api

    _stand_in, rig, owner = rigs(worker, mode)
    phases = _record_phases(rig, owner)
    walks, handovers = [], []
    for silence in (False, True):
        held = owner.controller.logical_mailbox.last_taken
        if silence:
            _fall_silent(rig, owner)
        else:
            owner.set_park_reason(PARK_REASON_PAUSED, True)
        assert owner.park_state is ParkState.ENDED and owner._worker is None
        held = owner._worker_recovery["held"]
        assert held is not None
        frozen = len(rig.published)
        _pump(rig, 0.3)
        assert len(rig.published) == frozen                       # frozen: nothing more is presented
        fades = _record_fades(rig, owner)
        phases[:] = [owner._mode_transition_phase]
        if silence:
            owner.set_playing(True)                               # at once, no hold on the way back
        else:
            owner.set_park_reason(PARK_REASON_PAUSED, False)
        assert owner.park_state is ParkState.RENEWING and (owner._worker is not None) is worker
        _shown(rig, owner)
        walks.append(list(phases))
        if silence and quick_backend_api() == "vulkan":
            assert fades and all(value == 1.0 and logical is not held.state for value, logical in fades)
        else:
            handovers.append(_handover(fades, held.state))
    assert walks[0] == walks[1] and walks[1][0] == "recovering" and walks[1][-1] == "idle", walks
    for handover in handovers:
        assert handover["monotone"] and handover["ends_shown"] and not handover["cuts"], handover["values"]
        assert handover["fading_out"] >= 2 and handover["fading_in"] >= 2, handover["values"]
        assert handover["held_in_fade_out"] and not handover["held_after_fade_out"]


@pytest.mark.qt
def test_the_hold_is_one_deadline_and_a_change_of_song_never_freezes(qt_app, rigs, monkeypatch):
    _stand_in, rig, owner = rigs()
    link, armed = owner._worker, _count_deadlines(monkeypatch, owner)
    owner.set_playing(True)
    assert armed == []                                            # playing: nothing runs
    for _word in range(5):
        owner.set_playing(False)                                  # a player says so again and again
    assert len(armed) == 1 and armed[0].active
    _pump(rig, HOLD_MS / 4000.0)
    owner.set_playing(True)                                       # the next song
    assert not armed[0].active and owner.park_reasons == frozenset()
    _pump(rig, HOLD_MS / 400.0)
    assert owner.park_reasons == frozenset() and owner._worker is link and len(armed) == 1
    _fall_silent(rig, owner)
    assert len(armed) == 2 and not armed[1].active
    for _word in range(5):
        owner.set_playing(False)
    _pump(rig, HOLD_MS / 400.0)
    assert len(armed) == 2 and owner.park_state is ParkState.ENDED     # frozen: nothing runs


@pytest.mark.qt
@pytest.mark.parametrize("worker", (True, False))
def test_idle_leaves_everything_as_it_was(qt_app, rigs, monkeypatch, worker):
    _stand_in, rig, owner = rigs(worker, pause=False)
    link, armed = owner._worker, _count_deadlines(monkeypatch, owner)
    owner.set_playing(False)
    presented = len(rig.published)
    _pump(rig, HOLD_MS / 1000.0 + 0.4)
    assert armed == [] and owner.park_reasons == frozenset() and owner.park_state is ParkState.RUNNING
    assert owner._worker is link and len(rig.published) > presented    # its Idle goes on


@pytest.mark.qt
def test_it_wakes_only_when_the_last_reason_is_gone_and_only_once(qt_app, rigs):
    stand_in, rig, owner = rigs()
    reasons = (PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, PARK_REASON_DISPLAY_POWER, PARK_REASON_NOTHING_PLAYS)
    orders = list(itertools.permutations(reasons))

    def say(reason, on):
        if reason == PARK_REASON_NOTHING_PLAYS:
            if on:
                _fall_silent(rig, owner)
            else:
                owner.set_playing(True)
        else:
            owner.set_park_reason(reason, on)

    for index, order in enumerate(orders):
        leaving = orders[(index * 7 + 3) % len(orders)]
        for reason in order:
            say(reason, True)
        assert owner.park_reasons == frozenset(reasons) and owner.park_state is ParkState.ENDED, order
        for reason in leaving[:-1]:
            say(reason, False)
            # Displays back under another reason show one frame, then stand still again (decision 2): not a wake.
            _pump(rig, 10.0, until=lambda: not owner.is_unparked)
            assert not owner.is_unparked and owner.park_reasons, (order, leaving, reason)
        # Displays back under Settings alone: that park keeps its session (warm), so its end opens none.
        renews = int(owner.park_state is ParkState.ENDED)
        assert renews or leaving[-1] == PARK_REASON_SETTINGS_SESSION
        opened = _sent(stand_in, "VIS_CONFIGURE")
        say(leaving[-1], False)
        assert owner.is_unparked and _sent(stand_in, "VIS_CONFIGURE") == opened + renews, (order, leaving)
        _shown(rig, owner)
        assert _sent(stand_in, "VIS_CONFIGURE") == opened + renews


@pytest.mark.qt
def test_a_retired_owner_leaves_no_deadline(qt_app, rigs, monkeypatch):
    _stand_in, rig, owner = rigs()
    armed = _count_deadlines(monkeypatch, owner)
    owner.set_playing(False)
    assert armed[0].active
    owner.retire()
    assert not armed[0].active
    owner.set_playing(False)
    assert len(armed) == 1


# ------------------------------------------------------------------------- what a normal pause does not have (step 2)


def _request(rig, owner, kind: str, target: str, done: list) -> bool:
    from tools.visualizer_replay import owner_worker_gate as gate

    inputs = gate.activation_inputs(rig.widgets, target)
    return (owner.request_mode_change if kind == "mode" else owner.request_preset_change)(
        target, **inputs, on_complete=done.append)


def _record_drawn(owner) -> list:
    """(what the eye sees of the card's opacity, whether it is display-wide) of every record drawn from now on."""
    drawn: list = []
    commit = owner.place.apply_presentation

    def recording(ordinary, *, wide=None):
        presentation = ordinary if wide is None else wide
        drawn.append((float(presentation.scene_fade) * float(presentation.content_fade), wide is not None))
        commit(ordinary, wide=wide)

    owner.place.apply_presentation = recording
    owner._sync.set_presentation_route(*owner.full_display.route())
    return drawn


def _one_fade_out_and_one_in(values: list) -> bool:
    low = values.index(min(values))
    out, into = values[:low + 1], values[low:]
    return (min(values) < 0.05 and values[-1] > 0.99
            and all(b <= a + 1e-6 for a, b in zip(out, out[1:])) and all(b >= a - 1e-6 for a, b in zip(into, into[1:])))


def _stands_still(rig, owner) -> None:
    _pump(rig, 15.0, until=lambda: owner.park_state is ParkState.ENDED)
    assert owner.park_state is ParkState.ENDED and owner.park_reasons == {PARK_REASON_NOTHING_PLAYS}


@pytest.mark.qt
@pytest.mark.parametrize("song", (False, True))
def test_nothing_plays_at_the_start_shows_one_full_frame_then_stands_still(qt_app, pcm, monkeypatch, song):  # noqa: F811
    from widgets.spotify_visualizer import engine_worker_link
    from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module

    monkeypatch.setattr(visualizer_park, "NOTHING_PLAYS_HOLD_MS", 1)      # the hold is long over before it has appeared
    monkeypatch.setattr(owner_module, "ACTIVATION_SCENE_FADE_DURATION_S", 0.6)
    with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):
        stand_in, rig, owner = _stand_in_rig(pcm, playing=False)
        try:
            owner.pause_when_nothing_plays(True)
            _pump(rig, 5.0, until=lambda: owner.park_state is ParkState.FRAME_OWED)
            assert owner.park_state is ParkState.FRAME_OWED and owner.park_reasons == {PARK_REASON_NOTHING_PLAYS}
            if song:
                owner.set_playing(True)                                  # it wins: nothing freezes, nothing restarts
                _shown(rig, owner)
                _pump(rig, 0.3)
                assert owner.park_state is ParkState.RUNNING and owner.park_reasons == frozenset()
            else:
                _stands_still(rig, owner)
                assert owner._activation_scene_fade() == 1.0 and owner._worker_recovery["held"] is not None
                assert owner._worker_recovery["fade_from"] == 1.0
            assert _sent(stand_in, "VIS_CONFIGURE") == 1
        finally:
            rig.close()
            stand_in.close()


@pytest.mark.qt
@pytest.mark.parametrize("worker", (True, False))
@pytest.mark.parametrize("kind, target", [("mode", "oscilloscope"), ("preset", "spectrum")])
def test_a_request_while_it_stands_still_is_shown_with_one_fade_then_it_stands_still_again(
        qt_app, rigs, worker, kind, target):
    _stand_in, rig, owner = rigs(worker)
    _fall_silent(rig, owner)
    drawn, done = _record_drawn(owner), []
    assert _request(rig, owner, kind, target, done)
    assert not _request(rig, owner, kind, target, done)                  # one at a time, as in a mode's own fade
    _pump(rig, 15.0, until=lambda: bool(done))
    assert done == [target] and owner.controller.mode_id == target
    values = [value for value, _wide in drawn]
    assert _one_fade_out_and_one_in(values), values
    _stands_still(rig, owner)
    assert owner.controller.mode_id == target and owner._worker_recovery["held"].state.mode_id == target
    assert owner._pending_mode_activation is None


@pytest.mark.qt
def test_a_request_in_the_middle_of_its_own_fade_is_never_cut_short_by_the_silence(qt_app, rigs):
    _stand_in, rig, owner = rigs()
    done: list = []
    assert _request(rig, owner, "mode", "oscilloscope", done)
    owner.set_playing(False)
    _pump(rig, 0.05)
    owner._drop_silence_deadline()
    owner._on_silence()                                                   # falls due while the old mode fades out
    assert owner._mode_transition_phase == "fading_out" and owner.park_state is ParkState.FRAME_OWED
    _stands_still(rig, owner)
    assert done == ["oscilloscope"] and owner._worker_recovery["held"].state.mode_id == "oscilloscope"


@pytest.mark.qt
@pytest.mark.parametrize("phase", ("asked", "recovering", "waiting_target", "fading_in"))
def test_a_song_starting_in_the_middle_of_a_request_wins(qt_app, rigs, phase):
    stand_in, rig, owner = rigs()
    _fall_silent(rig, owner)
    done: list = []
    assert _request(rig, owner, "mode", "oscilloscope", done)
    if phase != "asked":
        _pump(rig, 10.0, until=lambda: owner._mode_transition_phase == phase and not owner.renewal_waits())
        assert owner._mode_transition_phase == phase
    opened = _sent(stand_in, "VIS_CONFIGURE")
    owner.set_playing(True)
    _pump(rig, 15.0, until=lambda: bool(done))
    _shown(rig, owner)
    _pump(rig, HOLD_MS / 1000.0 + 0.2)
    assert done == ["oscilloscope"] and owner.controller.mode_id == "oscilloscope"
    assert owner.park_state is ParkState.RUNNING and owner.park_reasons == frozenset()
    assert _sent(stand_in, "VIS_CONFIGURE") == opened                      # one session, never a second start


@pytest.mark.qt
def test_a_move_to_fullscreen_while_it_stands_still_goes_with_the_one_fade(qt_app, rigs):
    _stand_in, rig, owner = rigs()
    _fall_silent(rig, owner)
    drawn, done = _record_drawn(owner), []
    assert owner.full_display.set_expanded_display(True, animate=True, on_complete=lambda: done.append(owner._mode_transition_phase))
    _pump(rig, 15.0, until=lambda: bool(done))
    values = [value for value, _wide in drawn]
    assert done == ["idle"] and owner.full_display.expanded_display, values
    assert _one_fade_out_and_one_in(values), values
    turn = [wide for _value, wide in drawn].index(True)
    assert max(value for value, _wide in drawn[max(0, turn - 1):turn + 1]) < 0.2, drawn       # swapped unseen
    _stands_still(rig, owner)


@pytest.mark.qt
def test_a_touch_wakes_it_the_hold_runs_from_the_last_one_and_a_held_one_keeps_it_awake(qt_app, rigs, monkeypatch):
    _stand_in, rig, owner = rigs()
    _fall_silent(rig, owner)
    armed = _count_deadlines(monkeypatch, owner)
    owner.stir()
    assert owner.is_unparked and owner.returning
    woken: list = []
    assert owner.when_awake(lambda: woken.append(owner._mode_transition_phase))
    for _touch in range(50):                                              # a drag: no timer of its own per step
        owner.stir()
    assert len(armed) == 1
    _pump(rig, 10.0, until=lambda: bool(woken))
    assert woken == ["idle"]
    _stands_still(rig, owner)
    owner.keep_awake("edit", True)
    owner.keep_awake("orbit keys", True)
    owner.keep_awake("orbit keys", False)                                # Edit is still open
    _shown(rig, owner)
    before = len(armed)
    _pump(rig, HOLD_MS / 1000.0 + 0.3)
    assert len(armed) == before and owner.park_state is ParkState.RUNNING
    owner.keep_awake("edit", False)
    owner._drop_silence_deadline()
    owner._on_silence()                                                   # falls due just after a touch
    assert owner.park_state is ParkState.RUNNING and armed[-1].active     # the rest of the hold, not a freeze
    _stands_still(rig, owner)


def test_a_flight_key_released_in_a_mode_without_flight_no_longer_keeps_it_awake(monkeypatch):
    from engine import visualizer_view
    from tests._display_manager_doubles import bare_display_manager
    from widgets.spotify_visualizer import view_orbit

    kept = {}
    controller = SimpleNamespace(mode_id="framed", presentation_state=None)
    owner = SimpleNamespace(is_retired=False, controller=controller, keep_awake=kept.__setitem__)
    manager = bare_display_manager(visualizer=owner)
    view = manager.visualizer_view
    monkeypatch.setattr(visualizer_view, "spec_for_mode", lambda mode: object() if mode == "framed" else None)
    monkeypatch.setattr(view_orbit, "set_framed_flight_rates", lambda *_args: None)

    view.set_flight_rates(0.0, 0.0, 0.0, 1.0)
    assert kept == {"flight keys": True}
    controller.mode_id = "flat"                                          # another mode while the key is down
    view.set_flight_rates(0.0, 0.0, 0.0, 0.0)
    assert kept == {"flight keys": False}


@pytest.mark.qt
@pytest.mark.parametrize("other", (PARK_REASON_PAUSED, PARK_REASON_SETTINGS_SESSION, PARK_REASON_DISPLAY_POWER))
def test_a_touch_never_wakes_what_another_reason_holds(qt_app, rigs, other):
    stand_in, rig, owner = rigs()
    _fall_silent(rig, owner)
    owner.set_park_reason(other, True)
    opened = _sent(stand_in, "VIS_CONFIGURE")
    owner.stir()
    owner.keep_awake("edit", True)
    owner.keep_awake("edit", False)
    assert not owner.when_awake(lambda: None) and owner.park_state is ParkState.ENDED
    assert not _request(rig, owner, "mode", "oscilloscope", [])
    assert _sent(stand_in, "VIS_CONFIGURE") == opened


@pytest.mark.qt
def test_settings_opening_during_the_owed_frame_ends_it_and_completes_nothing_behind_it(qt_app, rigs):
    _stand_in, rig, owner = rigs()
    done: list = []
    owner.set_playing(False)
    assert _request(rig, owner, "mode", "oscilloscope", done)
    owner._drop_silence_deadline()
    owner._on_silence()
    assert owner.park_state is ParkState.FRAME_OWED
    owner.set_park_reason(PARK_REASON_SETTINGS_SESSION, True)
    assert owner.park_state is ParkState.ENDED
    _pump(rig, 1.0)
    assert done == [] and owner.controller.mode_id == "spectrum"


# ----------------------------------------------------------------------------------------------------- the quiet dim


@pytest.mark.qt
@pytest.mark.parametrize("mode", ("spectrum", "sphere"))                      # with a card, and without one
def test_its_quiet_dim_does_not_add_to_paused_and_stays_on_the_held_frame(qt_app, rigs, mode):
    from PySide6.QtQuick import QQuickItem

    _stand_in, rig, owner = rigs(mode=mode)
    scene = owner.host.scene_controller
    root, display = scene.visualizer_surface.shell, scene._scene_root
    box = root.findChild(QQuickItem, "visualizerQuietShade")
    shade = lambda: float(root.property("quietShade"))  # noqa: E731
    owner.set_park_reason(PARK_REASON_PAUSED, True)                           # a pause has its own dim
    _pump(rig, 0.1)
    assert root.property("quiet") is False and shade() == 0.0
    owner.set_park_reason(PARK_REASON_PAUSED, False)
    _shown(rig, owner)
    _fall_silent(rig, owner)
    strength = float(display.property("pausedDimOpacity"))
    assert root.property("quiet") is True and strength > 0.0 and shade() < strength
    _pump(rig, 5.0, until=lambda: shade() == pytest.approx(strength))
    card = bool(root.property("cardShellEnabled"))
    silhouette = root.findChild(QQuickItem, "visualizerQuietSilhouette")      # without a card only what is drawn dims
    assert box.isVisible() is card and bool(silhouette.property("active")) is not card
    for paused in (0.25, 0.6, 1.0, 0.0):                                      # PAUSED (or Settings) coming and going
        display.setProperty("settingsPausedOpacity", paused)
        light = (1.0 - shade()) * (1.0 - paused * strength)
        assert light == pytest.approx(1.0 - strength)
    fades = []
    present = owner.place.apply_presentation

    def recording(presentation):
        fades.append((float(presentation.content_fade), bool(root.property("quiet"))))
        present(presentation)

    owner.place.apply_presentation = recording
    owner._sync.set_presentation_route(owner.place.resolve_ordinary_presentation, recording)
    owner.set_playing(True)
    assert root.property("quiet") is True                                     # nothing new to show yet: still dim
    _pump(rig, 10.0, until=lambda: len(fades) >= 2)
    assert fades[1][1] is True                                                # the outgoing frame stays dim
    _shown(rig, owner)
    _pump(rig, 5.0, until=lambda: shade() == 0.0)
    assert root.property("quiet") is False and shade() == 0.0
    assert not box.isVisible() and not silhouette.property("active")


@pytest.mark.qt
@pytest.mark.parametrize("expanded", (False, True), ids=("normal", "fullscreen"))
@pytest.mark.parametrize("api", ("vulkan", "opengl"))
def test_a_stalled_renewal_waits_for_the_draw_and_never_cuts(qt_app, rigs, monkeypatch, expanded, api, run_on):
    run_on(api)
    blend = api == "vulkan"
    _stand_in, rig, owner = rigs(mode="concrete_rain" if blend else "spectrum")
    ordinary_rect = owner.host.visualizer_item.presentation.outer_rect
    if expanded:
        assert owner.full_display.set_expanded_display(True)
    _fall_silent(rig, owner)
    held_rect = owner.host.visualizer_item.presentation.outer_rect
    assert (held_rect != ordinary_rect) is expanded
    root = owner.host.scene_controller.visualizer_surface.shell
    held = owner._worker_recovery["held"].state
    strength = float(root.property("quietDim"))
    _pump(rig, 5.0, until=lambda: float(root.property("quietShade")) == pytest.approx(strength))
    assert strength > 0.0 and float(root.property("quietShade")) == pytest.approx(strength)

    frames, stalled = [], set()
    sync = owner._sync_present_transaction
    # The unshown window never draws. Let the replacement renderer need several publications to prepare.
    item = owner.host.visualizer_item
    monkeypatch.setattr(item, "renderer_reveals_on_drawn_frame", lambda mode: True)
    monkeypatch.setattr(item, "renderer_preparation_running", lambda *args: True)
    monkeypatch.setattr(item, "renderer_prepared", lambda *args: sum(not frame[0] for frame in frames) >= 2)

    def record():
        phase, count = owner._mode_transition_phase, len(rig.published)
        published = sync()
        next_phase = owner._mode_transition_phase
        new_frame = len(rig.published) != count
        if new_frame:
            presentation = owner.host.visualizer_item.presentation
            assert presentation.outer_rect == held_rect
            if blend:
                assert presentation.content_fade == 1.0
            frames.append((rig.published[-1] is held, presentation.resume_mix if blend else presentation.content_fade,
                           bool(root.property("quiet")), float(root.property("quietShade"))))
        if phase == "recovering" and new_frame and phase not in stalled:
            stalled.add(phase)
            owner._transition_clock.skip(2.0 * owner._transition_half_duration_s)
        if phase == "waiting_target" and next_phase == "fading_in":
            stalled.add(next_phase)
            owner._transition_clock.skip(2.0 * owner._transition_half_duration_s)
        return published

    monkeypatch.setattr(owner, "_sync_present_transaction", record)
    owner.set_playing(True)
    _shown(rig, owner)

    assert owner.full_display.expanded_display is expanded
    assert stalled == {"recovering", "fading_in"}
    outgoing = [fade for is_held, fade, _quiet, _shade in frames if is_held]
    incoming = [fade for is_held, fade, _quiet, _shade in frames if not is_held]
    if blend:
        assert not outgoing, frames
        assert all(quiet and shade == pytest.approx(strength) for _, _, quiet, shade in frames[:3]), frames
    else:
        assert outgoing and outgoing[0] == pytest.approx(1.0), frames
        assert sum(0.0 < fade < 1.0 for fade in outgoing) >= 2, frames
    assert incoming and incoming[0] == 0.0 and incoming[-1] == pytest.approx(1.0), frames
    assert incoming[:3] == [0.0] * 3
    assert sum(0.0 < fade < 1.0 for fade in incoming) >= 2, frames
    assert outgoing == sorted(outgoing, reverse=True) and incoming == sorted(incoming), frames
    assert all(quiet and shade == pytest.approx(strength) for is_held, _fade, quiet, shade in frames if is_held), frames
    assert all(not quiet for is_held, fade, quiet, _shade in frames if not is_held and fade > 0.0), frames


@pytest.mark.qt
def test_dark_displays_and_the_end_of_the_owner_leave_no_dim_behind(qt_app, rigs):
    _stand_in, rig, owner = rigs()
    root = owner.host.scene_controller.visualizer_surface.shell
    _fall_silent(rig, owner)
    owner.set_display_power(False)
    assert root.property("quiet") is False
    owner.set_display_power(True)
    assert root.property("quiet") is False                                    # one frame first, then it dims again
    _stands_still(rig, owner)
    assert root.property("quiet") is True
    owner.retire()
    assert root.property("quiet") is False


@pytest.mark.qt
def test_a_visualizer_without_a_card_that_dimmed_is_taken_down_whole(qt_app, pcm):  # noqa: F811
    """Its silhouette holds the picture as a texture. Outside the window's scene that texture is freed at once, not at
    the next sync, and the event loop crashed after the Visualizer had gone (26 Dec). So it stands in the scene, and dim,
    wake and take-down leave the next one running."""
    from PySide6.QtQuick import QQuickItem

    from widgets.spotify_visualizer import engine_worker_link

    with engine_worker_link.recorded_capture_for_testing(pcm=pcm[0], pcm_rate=pcm[1]):
        for _generation in range(2):
            rig, owner = _in_process_rig(pcm, "sphere")
            try:
                owner.pause_when_nothing_plays(True)
                root = owner.host.scene_controller.visualizer_surface.shell
                for _round in range(2):
                    _shown(rig, owner)
                    _fall_silent(rig, owner)
                    _pump(rig, 0.8)
                    assert float(root.property("quietShade")) > 0.0
                    drawn = root.findChild(QQuickItem, "visualizerQuietSilhouette").property("item")
                    effects = [item for item in (drawn, *drawn.childItems()) if item.property("colorizationColor")]
                    assert effects and all(effect.property("source").window() is not None for effect in effects)
                    owner.set_playing(True)
                _shown(rig, owner)
                _pump(rig, 0.5)                                          # the dim has gone, and its item with it
            finally:
                rig.close()


@pytest.mark.qt
def test_without_a_card_what_is_drawn_darkens_and_nothing_around_it_does(qt_app, native_core):
    """The picture itself, read back from the hidden host: a flat wallpaper, a shape on it, and then the dim."""
    import time

    import numpy as np

    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from tools.expanded_display_styles_evidence import CARD, native_item_fading
    from tools.expanded_visualizer_evidence import HiddenDisplayHost, shipped_clip
    from tools.visualizer_replay.engine import ReplayBeatEngine
    from widgets.spotify_visualizer.feature_replay import configure_offline_controller, deterministic_clock
    from widgets.spotify_visualizer.presentation_geometry import resolve_visualizer_presentation
    from widgets.spotify_visualizer.quick_presentation_sync import QuickVisualizerPresentationSync
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from widgets.spotify_visualizer.tick_pipeline import logical_tick

    mode, wallpaper, size = "sphere", (150, 190, 230, 255), (640, 360)
    host = HiddenDisplayHost(*size, dpr=1.0)

    def picture(done) -> np.ndarray:
        end = time.perf_counter() + 20.0
        while not done() or native_item_fading(host.scene):
            assert time.perf_counter() < end
            host.render()
        return host.read()[..., :3].astype(int)

    try:
        scene = host.scene
        host.set_wallpaper(wallpaper)
        record = resolve_visualizer_presentation(
            policy=get_visualizer_presentation_policy(mode), display_size=size, outer_origin=(120.0, 60.0), dpr=1.0,
            **dict(CARD))
        with deterministic_clock() as clock:
            engine = ReplayBeatEngine(32)
            controller = VisualizerRuntimeController(runtime_generation=1, initial_mode=mode,
                                                     engine_factory=lambda _count: engine)
            controller.engine = engine
            configure_offline_controller(controller, mode, settings=frozen_visualizer_settings(mode))
            identity = controller.begin_render_activation(engine_generation=engine.get_generation_id(),
                                                          activation_id=engine.get_activation_id())
            scene.set_visualizer_render_source(controller.render_bridge, identity)
            sync = QuickVisualizerPresentationSync(
                controller, resolve_presentation=lambda: record,
                commit_presentation=lambda drawn: scene.apply_visualizer_presentation(drawn, active=True),
                request_present=scene.request_visualizer_present)
            for frame in shipped_clip(1.0).frames[:60]:
                clock[0] = frame.timestamp_us / 1e6
                controller.playing = frame.playing
                engine.set_playback_state(frame.playing)
                engine.accept_feature_frame(frame)
                logical_tick(controller.logical_tick_state)
                sync.sync_latest()
                host.render()
            root = scene.visualizer_surface.shell
            assert not root.property("cardShellEnabled")
            playing = picture(lambda: True)
            scene.set_visualizer_quiet(True, 0.0)
            quiet = picture(lambda: float(root.property("quietShade")) >= float(root.property("quietDim")) - 1e-3)
            controller.close_render_admission()
    finally:
        host.close()
    away = np.abs(playing - np.array(wallpaper[:3])).max(axis=2)
    around, shape = away == 0, away > 60
    assert around.sum() > 10_000 and shape.sum() > 5_000                     # there is a wallpaper, and a shape on it
    assert np.abs(quiet - playing)[around].max() <= 1                        # the wallpaper is as it was
    assert (quiet <= playing + 1).all()
    assert quiet[shape].sum() < 0.8 * playing[shape].sum()                   # and the shape is plainly darker
