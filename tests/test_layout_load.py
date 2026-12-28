"""A layout load keeps the windows (operator, 23 Dec: "partial rebuilds ... like we do for many other things (the fade out
and fade in)"; ``engine.layout_load``, ``engine_handlers._admit_custom_layout_reload``).

The real display manager (two offscreen displays, never shown) over a real store; the slots are the test's own, saved and
loaded through the digit keys' owners; the engine's side is the real ``engine_handlers`` on the session rig's engine. The
reference for every end state is a FRESH START from the same store. Every fallback ends in the full rebuild, with its
reason logged.
"""
from __future__ import annotations

import logging
from dataclasses import replace
from types import SimpleNamespace

import pytest

from engine import engine_handlers as h
from engine import layout_load
from engine.pause_owner import PAUSE_USER
from engine.renewal_fades import LAYOUT_LOAD
from engine.displays_look import LAYOUT
from tests._display_manager_doubles import displays_stay_behind, settings_exit_lengths
from tests.test_settings_exit_renewal import _first, _gates, _last, _paused, _presentations, _record_order
from tests.test_settings_exit_renewal import _startup_revealed, _visit
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import (  # noqa: F401  (fixtures)
    _fresh_start,
    _projection,
    _settle,
    frig,
    two_displays,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

REBUILD = [{"exit_app": False, "reason": "custom_edit"}]


def _slots(settings, manager):
    """Four layouts that differ in what is on, in authored places, and in CUSTOM geometry. The second clock's place is stored
    with the first one's, so slot 3 is CUSTOM and slot 4, whose second clock alone says so, is not."""
    from rendering.custom_layout_contract import CUSTOM_LAYOUT_VERSION, get_screen_signature_aliases

    settings.set("widgets.clock3.enabled", False)
    settings.set("widgets.media.position", "Top Left")
    assert manager.layout_slots.save("1")
    settings.set("widgets.clock.enabled", False)
    settings.set("widgets.clock3.enabled", True)
    settings.set("widgets.clock3.position", "Bottom Right")
    settings.set("widgets.media.position", "Bottom Left")
    settings.set("widgets.clock2.enabled", False)
    assert manager.layout_slots.save("2")
    settings.set("widgets.clock2.enabled", True)
    settings.set("widgets.media.enabled", False)
    settings.set("widgets.clock.position", "Custom")
    entry = {"rect": {"x": 0.25, "y": 0.4, "width": 0.2, "height": 0.1}}
    displays = {}
    for unit in manager.displays:
        for alias in get_screen_signature_aliases(unit.runtime.window.bound_screen):
            displays.setdefault(alias, {})["clock2"] = {"digital": dict(entry), "analog": dict(entry)}
    settings.set("widgets.custom_layout", {"version": CUSTOM_LAYOUT_VERSION, "displays": displays})
    assert manager.layout_slots.save("3")
    settings.set("widgets.clock.position", "Top Right")
    settings.set("widgets.clock2.position", "Custom")
    assert manager.layout_slots.save("4")


@pytest.fixture
def lrig(frig, monkeypatch):  # noqa: F811
    """``frig`` with the engine's own reload route connected, four saved slots, and slot 1 on screen. Fades at once."""
    m = frig
    engine = m.rig.engine
    engine._pending_custom_layout_reload_intent = None
    engine._pending_settings_request_intent = None
    engine._terminal_shutdown_requested = False
    engine._display_initialized = True
    m.manager.custom_layout_reload_requested.connect(
        lambda kind, generation, identity: h.on_custom_layout_reload_requested(engine, kind, generation, identity))
    monkeypatch.setattr(h, "log_lifecycle_resource_snapshot", lambda *_a, **_k: None)
    monkeypatch.setattr(h, "ThreadManager", SimpleNamespace(
        single_shot=lambda _ms, callback, *args: m.rig.queue.append(lambda: callback(*args))))
    m.lengths = LAYOUT_LOAD
    monkeypatch.setattr(layout_load, "LAYOUT_LOAD", replace(LAYOUT_LOAD, fade_out_ms=0, hold_ms=0, fade_in_ms=0))
    m.pictures = []
    monkeypatch.setattr(type(m.manager.layout_slots.previews), "revealed", lambda self: m.pictures.append(_gates(m)))
    _startup_revealed(m)
    _slots(m.rig.manager, m.manager)
    _load(m, "1")
    assert m.rig.stops == []
    m.pictures.clear()
    return m


def _press(m, slot):
    assert m.manager.layout_slots.load(slot) is True


def _load(m, slot):
    _press(m, slot)
    m.rig.drain()
    _deliver()


def _stepped(m):
    """The product's lengths, with every fade paused as it starts so the test steps it."""
    from engine.renewal_fades import RenewalFades

    m.monkeypatch.setattr(layout_load, "LAYOUT_LOAD", m.lengths)
    fade_out, reveal = RenewalFades.start_fade_out, RenewalFades.start_reveal

    def start_fade_out(self, fade, on_faded):
        started = fade_out(self, fade, on_faded)
        if started and self._fade_out is not None:
            self._fade_out._timeline.pause()
        return started

    def start_reveal(self):
        reveal(self)
        if self._reveal is not None:
            self._reveal._timeline.pause()

    m.monkeypatch.setattr(RenewalFades, "start_fade_out", start_fade_out)
    m.monkeypatch.setattr(RenewalFades, "start_reveal", start_reveal)


def _fade_out(m, part=1.0):
    timeline = m.manager.renewal_fades._fade_out._timeline
    timeline.setCurrentTime(int(timeline.duration() * part))


def _reveal(m, part=1.0):
    timeline = m.manager.renewal_fades._reveal._timeline
    timeline.setCurrentTime(int(timeline.duration() * part))


def _retired(events):
    return [e for e in events if e[0] == "retire"]


def _assert_a_fresh_starts_layout(m):
    assert m.rig.stops == [] and m.rig.engine.display_manager is m.manager
    _settle(m)
    other = _fresh_start(m)
    for live_unit, fresh_unit in zip(m.manager.displays, other.displays):
        assert _projection(live_unit) == _projection(fresh_unit)


# --- the end state --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("before, after", [("1", "2"), ("2", "1"), ("1", "3"), ("3", "1"), ("2", "3"), ("3", "2"),
                                           ("4", "3"), ("3", "4"), ("1", "4")])
def test_every_switch_keeps_the_windows_and_equals_a_fresh_start(lrig, before, after):
    m = lrig
    windows = [unit.runtime.window for unit in m.manager.displays]
    _load(m, before)
    shown = [_projection(unit) for unit in m.manager.displays]
    _load(m, after)
    assert [unit.runtime.window for unit in m.manager.displays] == windows
    assert [_projection(unit) for unit in m.manager.displays] != shown         # the slots do differ on screen
    assert _gates(m) == {1.0} and _paused(m) == {0.0} and LAYOUT not in m.manager.look._ahead
    _assert_a_fresh_starts_layout(m)


def test_negative_control_without_the_snapshot_the_old_layout_comes_back(lrig):
    m = lrig
    displays_stay_behind(m.manager, m.monkeypatch)
    _load(m, "2")
    with pytest.raises(AssertionError):
        _assert_a_fresh_starts_layout(m)


def test_negative_control_without_the_geometry_stage_an_authored_slot_after_custom_differs(lrig):
    m = lrig
    _load(m, "3")
    m.monkeypatch.setattr(m.manager.renewal, "place", lambda: None)
    _load(m, "1")
    with pytest.raises(AssertionError):
        _assert_a_fresh_starts_layout(m)


def test_a_load_looks_only_into_the_sections_it_wrote_and_writes_nothing_after_them(lrig, monkeypatch):
    m = lrig
    before = m.rig.manager.peek_store_key("widgets")
    _press(m, "2")
    stored = m.rig.manager.peek_store_key("widgets")
    written = {f"widgets.{name}" for name in {*before, *stored} if before.get(name) is not stored.get(name)}
    assert 0 < len(written) < len(stored)
    looked: list = []
    same = layout_load.same_ignoring_inert_leaves
    monkeypatch.setattr(layout_load, "same_ignoring_inert_leaves",
                        lambda key, now, then: looked.append(key) or same(key, now, then))
    m.rig.drain()
    _deliver()
    assert m.rig.stops == [] and looked and set(looked) <= written
    assert m.rig.manager.peek_store_key("widgets") is stored


def test_a_slot_already_on_screen_fades_and_builds_nothing(lrig):
    m = lrig
    before = _presentations(m)
    events = _record_order(m)
    _load(m, "1")
    after = _presentations(m)
    assert events == [] and all(after[key] is before[key] for key in before)
    assert m.pictures == [{1.0}] and m.rig.engine._pending_custom_layout_reload_intent is None
    assert m.manager.look.held_widgets is None                                   # nothing was renewed: still let go
    _load(m, "2")
    assert _retired(events)                                                      # another one is loaded


# --- the fades -------------------------------------------------------------------------------------------------------------

def test_the_old_layer_fades_out_then_the_new_one_fades_in_with_no_paused_and_no_hold(lrig):
    m = lrig
    _stepped(m)
    events = _record_order(m)
    _press(m, "2")
    m.rig.drain()
    assert m.lengths.fade_out_ms + m.lengths.hold_ms + m.lengths.fade_in_ms <= 1200      # a key answers in about a second
    _fade_out(m, 0.5)
    assert _gates(m) == {0.5} and not _retired(events) and _paused(m) == {0.0} and m.pictures == []
    assert m.manager.pause.input_hold is None
    _fade_out(m)
    assert _last(events, "retire") and events.index(("gate", 0.0)) < _first(events, "retire")
    assert _gates(m) == {0.0} and m.pictures == []
    _reveal(m)
    assert _gates(m) == {1.0} and m.pictures == [{1.0}] and _paused(m) == {0.0}
    _assert_a_fresh_starts_layout(m)


def test_the_newest_of_several_loads_during_the_fade_is_the_one_shown(lrig):
    m = lrig
    _stepped(m)
    events = _record_order(m)
    bound = sum(len(unit.presenter.bound_widget_ids) for unit in m.manager.displays)
    _press(m, "2")
    m.rig.drain()
    _fade_out(m, 0.4)
    _press(m, "3")
    m.rig.drain()
    _fade_out(m)
    assert len(_retired(events)) == bound                                        # one renewal
    _reveal(m)
    _assert_a_fresh_starts_layout(m)


def test_loaded_there_and_back_during_the_fade_the_old_layer_returns_untouched(lrig):
    m = lrig
    _stepped(m)
    events = _record_order(m)
    before = _presentations(m)
    _press(m, "2")
    m.rig.drain()
    _press(m, "1")
    m.rig.drain()
    _fade_out(m)
    assert not _retired(events) and _gates(m) == {0.0}
    _reveal(m)
    after = _presentations(m)
    assert _gates(m) == {1.0} and all(after[key] is before[key] for key in before)
    assert m.rig.stops == [] and m.pictures == [{1.0}] and m.manager.look.held_widgets is None


def test_a_load_while_the_new_layer_fades_in_goes_on_from_there(lrig):
    m = lrig
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    _fade_out(m)
    _reveal(m, 0.55)
    (standing,) = _gates(m)
    assert 0.0 < standing < 1.0
    _press(m, "3")
    m.rig.drain()
    assert _gates(m) == {standing} and m.pictures == []
    _fade_out(m, 0.5)
    assert max(_gates(m)) < standing
    _fade_out(m)
    _reveal(m)
    assert _gates(m) == {1.0} and m.pictures == [{1.0}]                          # once, with the last one in
    _assert_a_fresh_starts_layout(m)


# --- what else may happen while it fades --------------------------------------------------------------------------------------

def test_a_settings_request_during_the_fade_opens_once_the_layout_is_there(lrig):
    m = lrig
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    h.request_settings_requested(m.rig.engine, target="")
    m.rig.drain()
    assert m.rig.engine._settings_session is None and m.manager.renewal_fades.is_fading_out
    _fade_out(m)
    _reveal(m)
    m.rig.drain()
    session = m.rig.engine._settings_session
    assert session is not None and LAYOUT not in m.manager.look._ahead
    _close(m.rig)
    assert m.rig.stops == [] and _gates(m) == {1.0}


def test_settings_asked_for_before_the_load_waits_for_it_too(lrig):
    """The two keys in one turn: Settings would open over a store the displays do not show, and its close would keep them
    that way."""
    m = lrig
    h.request_settings_requested(m.rig.engine, target="")
    _press(m, "2")
    m.rig.drain()
    assert m.rig.engine._settings_session is not None and LAYOUT not in m.manager.look._ahead
    _close(m.rig)
    _assert_a_fresh_starts_layout(m)


def test_a_source_change_during_the_fade_is_applied_after_it(lrig, monkeypatch):
    m = lrig
    _stepped(m)
    applied: list = []
    monkeypatch.setattr(h, "reinitialize_sources_in_place", lambda _engine: applied.append(_gates(m)) or True)
    m.rig.engine._is_state = lambda _state: False
    _press(m, "2")
    m.rig.drain()
    h.on_sources_changed(m.rig.engine)
    assert applied == []
    _fade_out(m)
    assert applied == [{0.0}] and m.rig.engine._sources_changed_during_settings is False


def test_edit_waits_for_the_new_layer(lrig):
    m = lrig
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    unit = m.manager.displays[0]
    assert m.manager.layout_edit.start(unit) is False
    _fade_out(m)
    _reveal(m)
    assert m.manager.layout_edit.start(unit) is True
    assert m.manager.layout_edit.cancel() is True


def test_a_direct_gesture_waits_for_the_new_layer(lrig, monkeypatch):
    m = lrig
    begun: list = []
    monkeypatch.setattr(type(m.manager._quick_custom_layout_owner), "begin_direct_visualizer_gesture",
                        lambda self: begun.append(1) or False)
    m.manager.layout_edit.begin_gesture()
    assert begun == [1]                                  # control: with no load it gets as far as the owner
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    assert m.manager.layout_edit.begin_gesture() is False and begun == [1]


def test_a_load_in_the_hold_after_a_settings_close_takes_paused_away(lrig):
    """The close renewed and its gates are still shut, PAUSED over them: the load has nothing to fade out, and PAUSED is still its
    to end (the audit of 23 Dec found it standing over the running saver)."""
    m = lrig
    settings_exit_lengths(m.monkeypatch, hold_ms=300, fade_in_ms=2500, paused_lift_ms=1500)
    _stepped(m)
    _visit(m)
    fades = m.manager.renewal_fades
    assert _gates(m) == {0.0} and _paused(m) == {1.0} and fades.lifts_paused
    _press(m, "2")
    m.rig.drain()
    _reveal(m)
    _deliver()
    assert _gates(m) == {1.0} and _paused(m) == {0.0}
    _assert_a_fresh_starts_layout(m)


def test_a_fading_layer_is_not_taken_for_a_layouts_picture(lrig):
    m = lrig
    unit = m.manager.displays[0]
    assert m.manager.layout_slots.previews._shows_plain_layout(m.manager, unit)
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    assert not m.manager.layout_slots.previews._shows_plain_layout(m.manager, unit)
    _fade_out(m)
    assert not m.manager.layout_slots.previews._shows_plain_layout(m.manager, unit)
    _reveal(m)
    assert m.manager.layout_slots.previews._shows_plain_layout(m.manager, unit)


def test_a_layout_without_display_bindings_gets_a_fresh_starts(lrig, monkeypatch):
    """A fresh start binds each widget to a display before it reads the store; a load does the same, before it looks."""
    m = lrig
    order: list = []
    settings, plan = type(m.rig.manager), layout_load.plan_layout_load
    bind = settings.ensure_widget_monitor_bindings
    monkeypatch.setattr(settings, "ensure_widget_monitor_bindings", lambda self: order.append("bind") or bind(self))
    monkeypatch.setattr(layout_load, "plan_layout_load", lambda manager: order.append("plan") or plan(manager))
    _load(m, "2")
    assert order[:2] == ["bind", "plan"]


def test_a_load_from_an_open_edit_ends_it_and_leaves_none_of_it(lrig):
    m = lrig
    assert m.manager.layout_edit.start(m.manager.displays[0]) is True
    _load(m, "2")
    assert not m.manager._quick_custom_layout_owner.is_active
    _assert_a_fresh_starts_layout(m)


def test_a_pause_during_the_fade_comes_over_it_and_the_layout_arrives_beneath(lrig):
    m = lrig
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    _fade_out(m, 0.5)
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)
    assert m.manager.renewal_fades.is_fading_out and _gates(m) == {0.5}
    _fade_out(m)
    _reveal(m)
    assert _gates(m) == {1.0} and _paused(m) == {1.0}
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    _deliver()
    assert _paused(m) == {0.0}
    _assert_a_fresh_starts_layout(m)


# --- the full rebuild stays for what a renewal cannot do -----------------------------------------------------------------------

def _rebuilds(m, monkeypatch):
    import engine.runtime_destruction as rd

    continued: list = []
    monkeypatch.setattr(rd, "continue_after_runtime_destruction", lambda _engine, callback: continued.append(callback))
    return continued


def test_a_change_no_owner_is_named_for_is_the_logged_rebuild_with_nothing_faded(lrig, monkeypatch, caplog):
    from engine import settings_live_apply as live

    m = lrig
    continued = _rebuilds(m, monkeypatch)
    monkeypatch.setitem(live.APPEARANCE_TABLE, "widgets.clock3",
                        {k: v for k, v in live.APPEARANCE_TABLE["widgets.clock3"].items() if k != "position"})
    events = _record_order(m)
    with caplog.at_level(logging.WARNING, logger="engine.layout_load"):
        _load(m, "2")
    assert m.rig.stops == REBUILD and len(continued) == 1 and events == []
    assert "full rebuild" in caplog.text and "clock3.position" in caplog.text


@pytest.mark.parametrize("fault", ["refused", "raised"])
def test_a_renewal_that_fails_is_the_logged_rebuild_behind_the_closed_gates(lrig, monkeypatch, caplog, fault):
    m = lrig
    continued = _rebuilds(m, monkeypatch)
    if fault == "refused":
        monkeypatch.setattr(m.manager.renewal, "_renew_cards", lambda units: (_ for _ in ()).throw(RuntimeError("injected")))
    else:
        monkeypatch.setattr(layout_load, "renew_presentation", lambda *_a, **_k: (_ for _ in ()).throw(OSError("injected")))
    with caplog.at_level(logging.WARNING, logger="engine"):
        _load(m, "2")
    assert m.rig.stops == REBUILD and len(continued) == 1 and "injected" in caplog.text
    assert _gates(m) == {0.0} and m.rig.engine._pending_custom_layout_reload_intent is None


def test_a_generation_at_fault_during_the_fade_is_replaced_not_renewed(lrig, monkeypatch):
    m = lrig
    continued = _rebuilds(m, monkeypatch)
    _stepped(m)
    events = _record_order(m)
    _press(m, "2")
    m.rig.drain()
    m.manager._request_custom_layout_runtime_reload("save_corrupt_retained_runtime")
    assert not m.manager.renewal_fades.is_fading_out
    m.rig.drain()
    assert m.rig.stops == REBUILD and len(continued) == 1 and not _retired(events)


def test_a_settings_request_kept_for_a_load_that_rebuilds_is_dropped(lrig, monkeypatch):
    m = lrig
    _rebuilds(m, monkeypatch)
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    h.on_settings_requested(m.rig.engine)
    assert m.rig.engine._settings_request_after_close == ""
    monkeypatch.setattr(m.manager.renewal, "_renew_cards", lambda units: (_ for _ in ()).throw(RuntimeError("injected")))
    _fade_out(m)
    assert m.rig.stops == REBUILD and m.rig.engine._settings_request_after_close is None


def test_a_load_refused_at_the_fades_end_opens_the_gates_again(lrig):
    m = lrig
    _stepped(m)
    events = _record_order(m)
    _press(m, "2")
    m.rig.drain()
    m.rig.engine._terminal_shutdown_requested = True
    _fade_out(m)
    assert not _retired(events) and _gates(m) == {1.0} and m.rig.stops == []


def test_the_generations_end_during_the_fade_renews_nothing(lrig):
    m = lrig
    _stepped(m)
    events = _record_order(m)
    _press(m, "2")
    m.rig.drain()
    m.manager.cleanup()
    m.rig.drain()
    assert not m.manager.renewal_fades.is_fading_out and m.manager.renewal_fades._reveal is None
    assert m.manager.renewal_fades._on_faded is None and m.rig.stops == []


def test_a_settings_request_kept_for_a_load_ends_with_the_engines_generation(lrig):
    """A monitor change or a shutdown ends the generation under the fade: Settings must not open by itself after some later
    load."""
    from engine import engine_lifecycle

    m = lrig
    _stepped(m)
    _press(m, "2")
    m.rig.drain()
    h.on_settings_requested(m.rig.engine)
    assert m.rig.engine._settings_request_after_close == ""

    class _RequestsAreAnswered(Exception):
        pass

    def far_enough():
        raise _RequestsAreAnswered

    m.rig.engine._get_state = far_enough                 # the rig's engine has no more of a real one
    with pytest.raises(_RequestsAreAnswered):
        engine_lifecycle.stop(m.rig.engine, exit_app=False)
    assert m.rig.engine._settings_request_after_close is None


# --- Edit's own requests take the same route ---------------------------------------------------------------------------------

def test_edits_reset_takes_the_same_route(lrig):
    m = lrig
    _load(m, "3")
    assert m.manager.layout_edit.start(m.manager.displays[0]) is True
    assert m.manager._quick_custom_layout_owner.reset_to_authored() is True
    assert m.reloads[-1] == "reset_authored"
    m.rig.drain()
    _deliver()
    _assert_a_fresh_starts_layout(m)


def test_an_edit_save_that_edit_cannot_hand_over_takes_the_same_route(lrig, monkeypatch):
    m = lrig
    owner = m.manager._quick_custom_layout_owner
    assert m.manager.layout_edit.start(m.manager.displays[0]) is True
    monkeypatch.setattr(owner, "_live_commit_topology_reason", lambda: "family_presence_changed")
    assert owner.save() is True and m.reloads[-1] == "save_continue"
    assert LAYOUT in m.manager.look._ahead
    m.rig.drain()
    _deliver()
    _assert_a_fresh_starts_layout(m)


def test_a_save_that_is_stored_and_then_fails_leaves_the_displays_with_what_is_stored(lrig, monkeypatch):
    m = lrig
    owner = m.manager._quick_custom_layout_owner
    assert m.manager.layout_edit.start(m.manager.displays[0]) is True

    def broken(_widgets) -> None:
        assert m.manager.look.held_widgets is not None
        raise TypeError("a fault of our own")

    monkeypatch.setattr(owner, "_promote_live_geometry_commit", broken)
    with pytest.raises(TypeError):
        owner.save()
    assert m.manager.look.held_widgets is None and not owner.is_active


@pytest.mark.parametrize("ask", ("save", "reset_to_authored", "a slot"))
def test_a_layout_that_could_not_be_stored_holds_nothing_back(lrig, monkeypatch, ask):
    """A full disk: nothing comes that would show the layout, so the displays go on with what is stored."""
    m = lrig
    _load(m, "3")
    m.rig.drain()
    _deliver()
    owner, asked = m.manager._quick_custom_layout_owner, list(m.reloads)
    if ask != "a slot":
        assert m.manager.layout_edit.start(m.manager.displays[0]) is True

    def full() -> None:
        assert m.manager.look.held_widgets is not None          # held while it is being written
        raise OSError("no space left")

    monkeypatch.setattr(m.manager.settings_manager, "save", full)
    if ask == "a slot":
        assert m.manager.layout_slots.load("2") is False
    else:
        with pytest.raises(OSError):
            getattr(owner, ask)()
        assert owner.is_active
    assert m.manager.look.held_widgets is None and m.reloads == asked


# --- the garbage collector ---------------------------------------------------------------------------------------------------

def test_a_load_thaws_collects_once_after_the_retirements_and_freezes_after_its_reveal(lrig):
    m = lrig
    _stepped(m)
    events = _record_order(m)
    m.rig.engine._gc_policy = SimpleNamespace(
        thaw_for_runtime_retirement=lambda: events.append(("thaw",)) or True,
        collect_renewed_generation=lambda: events.append(("collect",)),
        freeze_stable_generation=lambda: events.append(("freeze",)) or True)
    _press(m, "2")
    m.rig.drain()
    _fade_out(m)
    assert _first(events, "thaw") < _first(events, "retire") and _last(events, "retire") < _first(events, "collect")
    assert ("freeze",) not in events
    _reveal(m)
    assert events.count(("collect",)) == 1 and events.count(("freeze",)) == 1 and events[-1] == ("freeze",)


# --- with the real Visualizer --------------------------------------------------------------------------------------------------

from tests.test_settings_live_visualizer_presence_l3b import _running, real_owner_rig  # noqa: E402,F401  (fixture)


@pytest.fixture
def vload(real_owner_rig, monkeypatch, qt_app):
    m = real_owner_rig
    m.monkeypatch, m.app, m.fresh = monkeypatch, qt_app, []
    engine = m.rig.engine
    engine._pending_custom_layout_reload_intent = None
    engine._terminal_shutdown_requested = False
    engine._display_initialized = True
    m.manager.custom_layout_reload_requested.connect(
        lambda kind, generation, identity: h.on_custom_layout_reload_requested(engine, kind, generation, identity))
    monkeypatch.setattr(h, "ThreadManager", SimpleNamespace(
        single_shot=lambda _ms, callback, *args: m.rig.queue.append(lambda: callback(*args))))
    m.lengths = LAYOUT_LOAD
    monkeypatch.setattr(layout_load, "LAYOUT_LOAD", replace(LAYOUT_LOAD, fade_out_ms=0, hold_ms=0, fade_in_ms=0))
    m.pictures = []
    monkeypatch.setattr(type(m.manager.layout_slots.previews), "revealed", lambda self: m.pictures.append(1))
    _startup_revealed(m)
    settings = m.rig.manager
    assert m.manager.layout_slots.save("1")
    settings.set("widgets.spotify_visualizer.enabled", False)
    assert m.manager.layout_slots.save("2")
    _load(m, "1")
    assert m.rig.stops == [] and _running(m) is not None
    return m


def test_a_load_turns_the_visualizer_off_and_on_again(vload):
    m = vload
    first = _running(m)
    _load(m, "2")
    assert m.rig.stops == [] and _running(m) is None and first.is_retired
    _load(m, "1")
    second = _running(m)
    assert m.rig.stops == [] and second is not None and second is not first and second.is_unparked


def test_the_visualizer_plays_on_while_the_old_layer_fades_out(vload):
    m = vload
    _load(m, "2")
    _load(m, "1")
    _stepped(m)
    owner = _running(m)
    _press(m, "2")
    m.rig.drain()
    _fade_out(m, 0.5)
    assert _running(m) is owner and owner.is_unparked
    _fade_out(m)
    assert owner.is_retired


def test_a_load_during_a_user_pause_shows_the_visualizers_first_frame_then_parks_it(vload):
    """A paused Visualizer with nothing on screen yet owes one frame, never an empty card (``ParkState.FRAME_OWED``)."""
    from widgets.spotify_visualizer.visualizer_park import PARK_REASON_PAUSED, ParkState

    m = vload
    _load(m, "2")
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, True)
    _load(m, "1")
    owner = _running(m)
    assert m.rig.stops == [] and owner.park_reasons == frozenset({PARK_REASON_PAUSED})
    assert owner.park_state is ParkState.FRAME_OWED
    m.rig.engine.pause_owner.set_reason(PAUSE_USER, False)
    m.rig.drain()
    assert _running(m).park_reasons == frozenset() and _running(m).is_unparked
