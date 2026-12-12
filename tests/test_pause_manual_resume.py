"""Manual unpausing (Current_Plan 13.6; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decision 11), through the
one pause owner and the Space route on the display manager.

One owner call clears ``user`` and every ``auto_*`` reason and nothing else; Space is media Play/Pause while unpaused,
resumes (consumed) while a user or auto reason holds, never starts a pause, never clears Settings' pause.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine.display_manager import DisplayManager
from engine.pause_owner import (
    MANUAL_RESUME_REASONS,
    PAUSE_AUTO_DISPLAY,
    PAUSE_AUTO_IDLE,
    PAUSE_AUTO_TIME,
    PAUSE_MINIMIZED,
    PAUSE_REASONS,
    PAUSE_SETTINGS_SESSION,
    PAUSE_USER,
    PauseOwner,
)


class _Sink:
    def __init__(self) -> None:
        self.states = []

    def apply_pause_state(self, state, previous):
        self.states.append(state)
        return False


def _owner() -> tuple[PauseOwner, _Sink]:
    owner, sink = PauseOwner(), _Sink()
    owner.bind(sink)
    return owner, sink


def test_manual_reasons_are_exactly_user_and_every_auto_reason():
    assert set(MANUAL_RESUME_REASONS) == {PAUSE_USER, PAUSE_AUTO_TIME, PAUSE_AUTO_IDLE, PAUSE_AUTO_DISPLAY}
    assert set(PAUSE_REASONS) - set(MANUAL_RESUME_REASONS) == {PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED}


def test_one_call_clears_user_and_every_auto_reason_as_one_edge():
    owner, sink = _owner()
    for reason in MANUAL_RESUME_REASONS:
        owner.set_reason(reason, True)
    edges = len(sink.states)
    assert owner.manually_resumable is True
    assert owner.manual_resume() is True
    assert owner.reasons == frozenset() and not owner.paused
    assert len(sink.states) == edges + 1                                   # one edge, not four
    assert owner.manual_resume() is False                                  # nothing left: nothing happens
    assert len(sink.states) == edges + 1


def test_settings_minimized_and_display_power_survive_a_manual_resume():
    owner, _sink = _owner()
    for reason in (*MANUAL_RESUME_REASONS, PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED):
        owner.set_reason(reason, True)
    owner.set_display_power(False, generation=3)
    assert owner.manual_resume() is True
    assert owner.reasons == frozenset({PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED})
    assert owner.paused is True                                            # Settings still holds the pause
    assert owner.state.display_power_on is False and owner.state.display_power_generation == 3


@pytest.mark.parametrize("kept", [PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED])
def test_a_manual_resume_never_starts_nor_clears_a_non_manual_pause(kept):
    owner, sink = _owner()
    bound = len(sink.states)
    assert owner.manual_resume() is False and not owner.paused and len(sink.states) == bound
    owner.set_reason(kept, True)
    edges = len(sink.states)
    assert owner.manually_resumable is False
    assert owner.manual_resume() is False
    assert owner.reasons == frozenset({kept}) and len(sink.states) == edges


def test_negative_control_clearing_through_set_reason_one_at_a_time_makes_one_edge_each():
    owner, sink = _owner()
    for reason in (PAUSE_USER, PAUSE_AUTO_TIME):
        owner.set_reason(reason, True)
    edges = len(sink.states)
    for reason in (PAUSE_USER, PAUSE_AUTO_TIME):
        owner.set_reason(reason, False)
    assert len(sink.states) == edges + 2                                   # what the single owner call replaces


def test_the_owner_hands_itself_to_a_sink_that_asks_for_it():
    class _Asking(_Sink):
        owner = None

        def attach_pause_owner(self, owner):
            self.owner = owner

    owner, sink = PauseOwner(), _Asking()
    owner.bind(sink)
    assert sink.owner is owner


def _space(owner):
    media: list[str] = []
    stand_in = SimpleNamespace(_pause_owner=owner,
                               _route_quick_media_transport=lambda display, key: media.append(key) or True)
    DisplayManager._route_space(stand_in, object())
    return media


def test_space_is_media_play_pause_while_unpaused_and_never_starts_a_pause():
    owner, _sink = _owner()
    assert _space(owner) == ["play"]
    assert not owner.paused


@pytest.mark.parametrize("reason", MANUAL_RESUME_REASONS)
def test_space_resumes_a_user_or_auto_pause_and_is_consumed(reason):
    owner, _sink = _owner()
    owner.set_reason(reason, True)
    assert _space(owner) == []                                             # consumed: no media key
    assert not owner.paused


def test_space_while_settings_holds_is_not_a_resume_and_leaves_the_pause():
    owner, _sink = _owner()
    owner.set_reason(PAUSE_SETTINGS_SESSION, True)
    assert _space(owner) == ["play"]
    assert owner.reasons == frozenset({PAUSE_SETTINGS_SESSION})
    owner.set_reason(PAUSE_USER, True)
    assert _space(owner) == []
    assert owner.reasons == frozenset({PAUSE_SETTINGS_SESSION})            # the display stays paused for the session


def test_space_without_a_bound_owner_is_media():
    media: list[str] = []
    stand_in = SimpleNamespace(_pause_owner=None, _route_quick_media_transport=lambda d, key: media.append(key))
    DisplayManager._route_space(stand_in, object())
    assert media == ["play"]
