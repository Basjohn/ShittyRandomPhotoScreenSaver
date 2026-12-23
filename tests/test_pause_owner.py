"""The one pause owner (Current_Plan step 13.3; ``Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`` decisions 1-2).

Qt-free: the owner composes reasons and display power, its one bound sink receives the composed state. The sink here
records what a display generation applies: the paused edge (the Visualizer park, the PAUSED fade, the widget work
edge) and the display power edge, the way ``DisplayManager.apply_pause_state`` reads them.
"""
from __future__ import annotations

import pytest

from engine.pause_owner import (
    MANUAL_RESUME_REASONS,
    PAUSE_AUTO_IDLE,
    PAUSE_MINIMIZED,
    PAUSE_REASONS,
    PAUSE_SAVER,
    PAUSE_SETTINGS_SESSION,
    PAUSE_USER,
    PauseOwner,
    PauseState,
)


class _Generation:
    """What a display generation applies, edge by edge."""

    def __init__(self) -> None:
        self.paused: list[bool] = []
        self.power: list[tuple[bool, int]] = []
        self.binds = 0

    def apply_pause_state(self, state: PauseState, previous: PauseState | None) -> bool:
        if previous is None:
            self.binds += 1
            if not state.display_power_on:
                self.power.append((state.display_power_on, state.display_power_generation))
            if state.paused:
                self.paused.append(True)
                return True
            return False
        if (state.display_power_on, state.display_power_generation) != (
                previous.display_power_on, previous.display_power_generation):
            self.power.append((state.display_power_on, state.display_power_generation))
        if state.paused != previous.paused:
            self.paused.append(state.paused)
            return True
        return False


def _bound():
    owner, sink = PauseOwner(), _Generation()
    owner.bind(sink)
    return owner, sink


@pytest.mark.parametrize("first,second", [(PAUSE_USER, PAUSE_AUTO_IDLE), (PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED),
                                          (PAUSE_MINIMIZED, PAUSE_SETTINGS_SESSION), (PAUSE_AUTO_IDLE, PAUSE_MINIMIZED),
                                          (PAUSE_SAVER, PAUSE_USER), (PAUSE_SETTINGS_SESSION, PAUSE_SAVER)])
def test_one_reason_clearing_never_unpauses_another(first, second):
    owner, sink = _bound()
    assert owner.set_reason(first, True) is True
    assert owner.set_reason(second, True) is False                 # already paused: no second edge
    assert owner.set_reason(first, False) is False                 # still paused by the other
    assert owner.paused and owner.reasons == frozenset({second}) and sink.paused == [True]
    assert owner.set_reason(second, False) is True
    assert not owner.paused and sink.paused == [True, False]


@pytest.mark.parametrize("held", [(reason,) for reason in MANUAL_RESUME_REASONS] + [MANUAL_RESUME_REASONS])
def test_settings_takes_an_earlier_pause_over_and_its_close_is_the_resume(held):
    """O1 (operator, 16 Dec: "Once settings have opened it's a settings pause and follows that path of resume regardless
    of how it started"): the earlier reason outlived the session, so closing Settings left the saver paused."""
    owner, sink = _bound()
    edges = []
    for reason in held:
        owner.set_reason(reason, True)
    owner.set_reason(PAUSE_MINIMIZED, True)
    owner.set_display_power(False, generation=4)
    owner.observe(lambda reason, active: edges.append((reason, active)))
    applied = len(sink.paused)
    owner.set_reason(PAUSE_SETTINGS_SESSION, True)
    assert owner.reasons == {PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED}              # never Minimize, nor the dark
    assert edges == [(reason, False) for reason in sorted(held)] + [(PAUSE_SETTINGS_SESSION, True)]
    for reason in MANUAL_RESUME_REASONS:
        assert owner.set_reason(reason, True) is False                             # none arrives while it holds
    assert owner.reasons == {PAUSE_SETTINGS_SESSION, PAUSE_MINIMIZED} and len(edges) == len(held) + 1
    owner.set_reason(PAUSE_MINIMIZED, False)
    assert len(sink.paused) == applied                                             # paused throughout: no edge
    owner.set_reason(PAUSE_SETTINGS_SESSION, False)
    assert not owner.paused and sink.paused[-1] is False and owner.state.display_power_on is False
    assert owner.set_reason(PAUSE_USER, True) is True                              # and a later pause is its own


def test_every_order_of_adding_and_clearing_ends_unpaused_exactly_once():
    reasons = (PAUSE_USER, PAUSE_MINIMIZED, PAUSE_AUTO_IDLE)
    for clear in (reasons, tuple(reversed(reasons)), (reasons[1], reasons[0], reasons[2])):
        owner, sink = _bound()
        for reason in reasons:
            owner.set_reason(reason, True)
        for index, reason in enumerate(clear):
            owner.set_reason(reason, False)
            assert owner.paused == (index < len(clear) - 1), clear
        assert sink.paused == [True, False], clear


def test_repeating_an_edge_changes_nothing():
    owner, sink = _bound()
    assert owner.set_reason(PAUSE_USER, False) is False            # absent: nothing
    owner.set_reason(PAUSE_USER, True)
    assert owner.set_reason(PAUSE_USER, True) is False             # present: nothing
    assert sink.paused == [True]


def test_an_unknown_reason_is_refused_and_changes_nothing():
    owner, sink = _bound()
    with pytest.raises(ValueError):
        owner.set_reason("because", True)
    assert owner.reasons == frozenset() and sink.paused == []
    assert set(PAUSE_REASONS) == {"settings_session", "user", "auto_time", "auto_idle", "auto_display", "minimized",
                                  "screensaver"}


def test_display_power_composes_with_the_pause_and_survives_its_end():
    owner, sink = _bound()
    owner.set_reason(PAUSE_SETTINGS_SESSION, True)
    owner.set_display_power(False, generation=3)                   # the console sleeps during Settings
    assert sink.power == [(False, 3)] and sink.paused == [True]
    owner.set_reason(PAUSE_SETTINGS_SESSION, False)                # Settings closes: unpaused, still powered off
    assert sink.paused == [True, False] and owner.state.display_power_on is False
    assert owner.set_display_power(False, generation=3) is False and sink.power == [(False, 3)]
    owner.set_display_power(True, generation=4)
    assert sink.power == [(False, 3), (True, 4)]


def test_a_generation_bound_later_starts_in_the_current_state_and_a_retired_one_hears_nothing():
    owner, old = _bound()
    owner.set_reason(PAUSE_USER, True)
    owner.set_display_power(False, generation=2)
    owner.unbind(old)
    owner.set_reason(PAUSE_SETTINGS_SESSION, True)                 # between generations: recorded, applied by none
    new = _Generation()
    owner.bind(new)
    assert new.binds == 1 and new.paused == [True] and new.power == [(False, 2)]
    owner.set_reason(PAUSE_USER, False)
    owner.set_reason(PAUSE_SETTINGS_SESSION, False)
    assert new.paused == [True, False] and old.paused == [True]


def test_unbinding_a_generation_that_is_not_bound_keeps_the_bound_one():
    owner, sink = _bound()
    owner.unbind(_Generation())
    owner.set_reason(PAUSE_USER, True)
    assert sink.paused == [True]


def test_paused_crossfades_every_selected_screen_and_otherwise_only_the_covered_one():
    unpaused, paused = PauseState(), PauseState(reasons=frozenset({PAUSE_USER}))
    assert unpaused.crossfade_screens((0, 1, 2)) == frozenset()
    assert unpaused.crossfade_screens((0, 1, 2), covered=(1, 7)) == frozenset({1})
    assert paused.crossfade_screens((0, 1, 2)) == frozenset({0, 1, 2})
    assert paused.crossfade_screens((), covered=(1,)) == frozenset()


def test_an_observer_that_raises_still_leaves_the_state_applied():
    owner, sink = _bound()
    heard: list[tuple[str, bool]] = []

    def _broken(reason: str, active: bool) -> None:
        raise RuntimeError("observer failure")

    owner.observe(_broken)
    owner.observe(lambda reason, active: heard.append((reason, active)))
    assert owner.set_reason(PAUSE_USER, True) is True
    assert owner.paused and sink.paused == [True]
    assert heard == [(PAUSE_USER, True)]                           # the next observer still hears it
