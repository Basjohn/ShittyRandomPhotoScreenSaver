"""The Settings exit is a gentle partial rebuild (Decided, operator 6 Dec).

"the gentle partial rebuild after settings exit, which reinits everything but the compositor with a gentle fade in".
Every kept close, one that changed nothing included, retires every family instance and the Visualizer and admits them
anew from the store through the L3-a/L3-b owners (``DisplayManager.renew_live_presentation``), while the Visualizer is
still parked; the display windows, wallpaper, transitions, sources and services stay. The ordinary lanes are hidden at
once before the retirements and fade back in after the unpark. GC: the revealed generation's frozen heap is thawed
before the retirements, the close's one collection runs after the last retirement and before the unpark, and the
generation is frozen again once the session is gone.

The real display manager (two offscreen displays, never shown) through the real session over a real store; the
Visualizer cases use L3-b's stand-in owner (the real ``construct``/``retire``) and, for release, the real owner.
"""
from __future__ import annotations

import gc
import logging
import weakref
from types import SimpleNamespace

import pytest

from engine import settings_session as s
from engine.display_manager import RENEWAL_FADE_IN_S
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_family_presence_l3a import (  # noqa: F401  (fixtures)
    REBUILD,
    _assert_equals_a_fresh_start,
    _settle,
    frig,
    two_displays,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _visit(m, key=None, value=None):
    """One Settings session: open, optionally one write, close."""
    m.rig.open()
    if key is not None:
        m.rig.manager.set(key, value)
    _deliver()
    _close(m.rig)


def _presentations(m):
    return {(index, widget_id): unit.presenter.presentation_for_widget_id(widget_id)
            for index, unit in enumerate(m.manager.displays) for widget_id in unit.presenter.bound_widget_ids}


# --- every exit renews every family and equals a fresh start --------------------------------------------------------------

@pytest.mark.parametrize("key, value", [(None, None),
                                        ("widgets.clock3.enabled", True),
                                        ("widgets.media.enabled", False),
                                        ("widgets.global.widget_opacity_adjust", 0.2)],
                         ids=["nothing", "enable", "disable", "restyle"])
def test_every_exit_renews_every_family_and_equals_a_fresh_start(frig, key, value):
    m = frig
    before = _presentations(m)
    assert before
    _visit(m, key, value)
    assert m.rig.stops == []
    after = _presentations(m)
    assert [k for k in after if k in before and after[k] is before[k]] == []     # nothing kept: every one is new
    del before, after
    _assert_equals_a_fresh_start(m)


def test_negative_control_without_the_renewal_an_exit_that_changed_nothing_keeps_every_family(frig):
    from engine import settings_live_apply as live

    m = frig

    real = live.apply_live_appearance
    m.monkeypatch.setattr(live, "apply_live_appearance",
                          lambda manager, plan, resume, *, renew=False: real(manager, plan, resume))
    before = _presentations(m)
    _visit(m)
    assert m.rig.stops == []
    after = _presentations(m)
    assert all(after[k] is before[k] for k in before)


# --- the renewed-out presentations die by reference counting ----------------------------------------------------------------

def _renewal_cycles(m, count):
    refs, sizes = [], []
    for _ in range(count):
        for unit in m.manager.displays:
            host = unit.runtime.scene_controller.ordinary_widget_host
            for widget_id in unit.presenter.bound_widget_ids:
                presentation = unit.presenter.presentation_for_widget_id(widget_id)
                retained = host.presentation_for_model_identity(widget_id)
                refs += [weakref.ref(presentation), weakref.ref(presentation.model), weakref.ref(retained)]
                del presentation, retained
            sizes.append((len(unit.presenter.bound_widget_ids), len(host._live)))
            del host
        _visit(m)
        assert m.rig.stops == []
    _settle(m)
    return refs, sizes


def test_renewed_out_presentations_are_freed_without_a_collection_and_nothing_grows(frig):
    m = frig
    gc.disable()
    try:
        refs, sizes = _renewal_cycles(m, 3)
        assert len(refs) >= 3 * len(m.manager.displays) * 3
        assert [r for r in refs if r() is not None] == []
        per_display = len(m.manager.displays)
        assert sizes[:per_display] * 3 == sizes                  # the same count of bound and live roots every exit
    finally:
        gc.enable()


# --- the lanes: hidden at once before the retirements, a gentle fade in after the unpark ------------------------------------

def _record_order(m):
    from rendering.quick.display_presenter import QuickDisplayPresenter
    from rendering.quick.scene_controller import QuickSceneController

    events: list = []
    cover = QuickSceneController.set_ordinary_widgets_covered
    m.monkeypatch.setattr(QuickSceneController, "set_ordinary_widgets_covered",
                          lambda self, covered, *, fade_s=0.0: events.append(("cover", bool(covered), float(fade_s)))
                          or cover(self, covered, fade_s=fade_s))
    retire = QuickDisplayPresenter.retire_live_family_widget
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget",
                          lambda self, widget_id: events.append(("retire", widget_id)) or retire(self, widget_id))
    park = m.manager.set_settings_session_park
    m.monkeypatch.setattr(m.manager, "set_settings_session_park",
                          lambda parked: events.append(("park", bool(parked))) or park(parked))
    return events


def _first(events, kind):
    return next(i for i, e in enumerate(events) if e[0] == kind)


def _last(events, kind):
    return max(i for i, e in enumerate(events) if e[0] == kind)


def test_the_lanes_hide_before_the_first_retirement_and_fade_in_after_the_unpark(frig):
    m = frig
    events = _record_order(m)
    _visit(m)
    assert m.rig.stops == []
    displays = len(m.manager.displays)
    hides = [i for i, e in enumerate(events) if e == ("cover", True, 0.0)]
    reveals = [i for i, e in enumerate(events) if e == ("cover", False, RENEWAL_FADE_IN_S)]
    unpark = events.index(("park", False))
    assert len(hides) == displays and len(reveals) == displays
    assert max(hides) < _first(events, "retire") and _last(events, "retire") < unpark < min(reveals)
    for unit in m.manager.displays:
        root = unit.runtime.scene_controller._scene_root
        assert root.property("ordinaryWidgetsCovered") is False
        assert root.property("ordinaryWidgetsCoverFadeMs") == int(RENEWAL_FADE_IN_S * 1000)


def test_a_display_the_takeover_already_covers_stays_covered(frig):
    """An expanded display's takeover owns its cover and its uncover: the renewal neither hides nor reveals it."""
    m = frig
    covered, other = m.manager.displays[0], m.manager.displays[1]
    assert covered.runtime.scene_controller.set_ordinary_widgets_covered(True, fade_s=0.0) is True
    events = _record_order(m)
    _visit(m)
    assert m.rig.stops == []
    assert covered.runtime.scene_controller._scene_root.property("ordinaryWidgetsCovered") is True
    assert other.runtime.scene_controller._scene_root.property("ordinaryWidgetsCovered") is False
    assert events.count(("cover", True, 0.0)) == 1 and events.count(("cover", False, RENEWAL_FADE_IN_S)) == 1


# --- GC: thaw before the retirements, one collection after them and before the unpark, freeze after the close ---------------

def _gc_policy(m, events, *, frozen=True):
    def thaw():
        events.append(("thaw",))
        return frozen

    policy = SimpleNamespace(thaw_for_runtime_retirement=thaw,
                             collect_closed_settings_session=lambda: events.append(("collect",)) or 0,
                             freeze_stable_generation=lambda: events.append(("freeze",)) or True)
    m.monkeypatch.setattr(m.rig.engine, "_gc_policy", policy)


def test_the_exit_thaws_first_collects_after_the_retirements_before_the_unpark_and_freezes_after_the_close(frig):
    m = frig
    events = _record_order(m)
    _gc_policy(m, events)
    _visit(m)
    assert m.rig.stops == []
    kinds = [e[0] for e in events]
    assert kinds.count("thaw") == 1 and kinds.count("collect") == 1 and kinds.count("freeze") == 1
    assert kinds.index("thaw") < _first(events, "retire")
    assert _last(events, "retire") < kinds.index("collect") < events.index(("park", False))
    assert kinds[-1] == "freeze" and m.rig.engine._settings_session is None


def test_a_generation_that_was_not_frozen_is_not_frozen_by_the_exit(frig):
    m = frig
    events: list = []
    _gc_policy(m, events, frozen=False)
    _visit(m)
    assert m.rig.stops == [] and ("freeze",) not in events and events.count(("collect",)) == 1


def test_negative_control_without_the_thaw_the_frozen_generation_is_never_frozen_again(frig, monkeypatch):
    """The thaw is what makes the close's freeze run: skipped, the renewed owners would stay in every gen2 scan."""
    m = frig
    events: list = []
    _gc_policy(m, events)
    monkeypatch.setattr(s, "_thaw_for_the_renewal", lambda engine: False)
    _visit(m)
    assert m.rig.stops == [] and ("freeze",) not in events


# --- a refusal is a logged full rebuild ------------------------------------------------------------------------------------

def test_a_refused_renewal_build_is_a_logged_rebuild(frig, caplog):
    from rendering.quick.widgets import family_binder

    m = frig
    m.monkeypatch.setattr(family_binder.ClockFamilyAdapter, "build", lambda self, **_k: None)
    with caplog.at_level(logging.INFO):
        _visit(m)
    assert m.rig.stops == REBUILD
    assert "presentation renewal: " in caplog.text and "full rebuild" in caplog.text


def test_a_refused_renewal_retirement_is_a_logged_rebuild(frig, caplog):
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget", lambda self, widget_id: False)
    with caplog.at_level(logging.INFO):
        _visit(m)
    assert m.rig.stops == REBUILD and "presentation renewal: " in caplog.text and "was not retired" in caplog.text


# --- the Visualizer: a new owner every exit, built parked, resumed by the close -------------------------------------------

from tests.test_settings_live_visualizer_presence_l3b import (  # noqa: E402,F401  (fixtures)
    _admit_at_start,
    _running,
    real_owner_rig,
    vrig,
)


def test_each_exit_replaces_the_visualizer_owner_built_parked_and_resumed(vrig):
    m = vrig
    first = _admit_at_start(m)
    parks: dict = {}
    owner_class = type(first)

    def park(self, parked):
        parks.setdefault(id(self), []).append(bool(parked))
        self.session_parked = bool(parked)
        return True

    m.monkeypatch.setattr(owner_class, "set_settings_session_park", park)
    seen = [first]
    for _ in range(2):
        _visit(m)
        assert m.rig.stops == [] and m.reloads == []
        owner = _running(m)
        assert owner is not None and all(owner is not old for old in seen)
        assert all(old.is_retired for old in seen)
        assert parks[id(owner)] == [True, False] and owner.session_parked is False
        seen.append(owner)
    attached = [unit.visualizer_owner for unit in m.manager.displays if unit.visualizer_owner is not None]
    assert attached == [seen[-1]]


def test_real_visualizer_owners_renewed_out_are_freed_without_a_collection(real_owner_rig):
    m = real_owner_rig
    _visit(m)                                   # the store names the Visualizer (the rig's setup): the renewal admits it
    assert m.rig.stops == [] and _running(m) is not None
    gc.disable()
    try:
        refs = []
        for _ in range(3):
            refs.append(weakref.ref(_running(m)))
            _visit(m)
            assert m.rig.stops == [] and _running(m) is not None and refs[-1]() is not _running(m)
        _deliver()
        _settle(SimpleNamespace(app=_qt_app()))
        assert [r for r in refs if r() is not None] == []
    finally:
        gc.enable()


def _qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance()


# --- an Expanded Visualizer takeover across the renewal ---------------------------------------------------------------------

def _expanded_start(m, monkeypatch):
    """The stand-in owner admitted and expanded display-wide through the real takeover coordinator."""
    import widgets.spotify_visualizer.quick_display_visualizer_owner as owner_module
    from engine import display_manager as dm

    def set_expanded_display(self, expanded, *, animate=False, on_complete=None, **_k):
        self.expanded_display = bool(expanded)
        if on_complete is not None:
            on_complete()
        return True

    owner_class = owner_module.QuickDisplayVisualizerOwner           # vrig's stand-in
    monkeypatch.setattr(owner_class, "expanded_display_fade_half_s", 0.25, raising=False)
    monkeypatch.setattr(owner_class, "expanded_display", False, raising=False)
    monkeypatch.setattr(owner_class, "expanded_display_transition_active", False, raising=False)
    monkeypatch.setattr(owner_class, "set_expanded_display", set_expanded_display, raising=False)
    manager_class = type(m.manager)
    capable = {"value": True}
    monkeypatch.setattr(manager_class, "_expanded_display_mode_capable", lambda self, _mode: capable["value"])
    monkeypatch.setattr(manager_class, "_expanded_display_requested", lambda self: True)
    monkeypatch.setattr(manager_class, "_persist_expanded_display_requested", lambda self, _value: None)
    monkeypatch.setattr(manager_class, "_publish_expanded_overlays", lambda self: None)
    monkeypatch.setattr(dm, "_publish_expand_glyph", lambda *a, **k: None)
    _admit_at_start(m)                                   # its admission evaluates the takeover's intent: restored
    coordinator = m.manager._expanded_display_coordinator
    unit = m.manager._quick_visualizer_unit
    assert coordinator is not None and coordinator.covered_unit is unit
    assert unit.runtime.scene_controller._scene_root.property("ordinaryWidgetsCovered") is True
    return unit, capable


def _record_cover_changes(m, monkeypatch):
    """Per display, each cover change that took effect: (covered, fade_s)."""
    from rendering.quick.scene_controller import QuickSceneController

    changes = {id(unit.runtime.scene_controller): [] for unit in m.manager.displays}
    real = QuickSceneController.set_ordinary_widgets_covered

    def recording(self, covered, *, fade_s=0.0):
        changed = real(self, covered, fade_s=fade_s)
        if changed and id(self) in changes:
            changes[id(self)].append((bool(covered), float(fade_s)))
        return changed

    monkeypatch.setattr(QuickSceneController, "set_ordinary_widgets_covered", recording)
    return changes


def _covered(unit):
    return unit.runtime.scene_controller._scene_root.property("ordinaryWidgetsCovered")


def test_a_display_the_takeover_covers_again_is_never_revealed_by_the_renewal(vrig, monkeypatch):
    m = vrig
    expanded, _capable = _expanded_start(m, monkeypatch)
    other = next(unit for unit in m.manager.displays if unit is not expanded)
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert m.rig.stops == []
    coordinator = m.manager._expanded_display_coordinator
    assert coordinator.covered_unit is m.manager._quick_visualizer_unit is expanded
    assert _covered(expanded) is True and _covered(other) is False
    # The retirement's takeover uncover is hidden again at once; the restored takeover owns the cover from then on.
    assert changes[id(expanded.runtime.scene_controller)] == [(False, 0.25), (True, 0.0)]
    assert changes[id(other.runtime.scene_controller)] == [(True, 0.0), (False, RENEWAL_FADE_IN_S)]


def test_a_display_the_takeover_releases_fades_in_with_the_renewal(vrig, monkeypatch):
    m = vrig
    expanded, capable = _expanded_start(m, monkeypatch)
    capable["value"] = False                     # the renewed owner's mode no longer takes the display
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert m.rig.stops == []
    assert m.manager._expanded_display_coordinator.covered_unit is None
    assert all(_covered(unit) is False for unit in m.manager.displays)
    assert changes[id(expanded.runtime.scene_controller)] == [(False, 0.25), (True, 0.0), (False, RENEWAL_FADE_IN_S)]


def test_negative_control_without_the_second_hide_the_released_display_takes_the_takeovers_fade(vrig, monkeypatch):
    from engine.display_manager import DisplayManager

    m = vrig
    expanded, capable = _expanded_start(m, monkeypatch)
    capable["value"] = False
    calls = {"n": 0}
    real = DisplayManager._hide_lanes_for_renewal

    def first_only(self, units):
        calls["n"] += 1
        return real(self, units) if calls["n"] == 1 else None

    monkeypatch.setattr(DisplayManager, "_hide_lanes_for_renewal", first_only)
    changes = _record_cover_changes(m, monkeypatch)
    _visit(m)
    assert changes[id(expanded.runtime.scene_controller)] == [(False, 0.25)]


# --- the real collector: thawed through the retirements, frozen again after the renewed layer's reveal -----------------------

def test_the_real_policy_is_thawed_through_the_retirements_and_frozen_again_after_the_exit(frig):
    from core.performance.gc_policy import RuntimeGCPolicy
    from rendering.quick.display_presenter import QuickDisplayPresenter

    m = frig
    policy = RuntimeGCPolicy()
    at_retire: list = []
    retire = QuickDisplayPresenter.retire_live_family_widget
    m.monkeypatch.setattr(QuickDisplayPresenter, "retire_live_family_widget",
                          lambda self, widget_id: at_retire.append(gc.get_freeze_count()) or retire(self, widget_id))
    m.monkeypatch.setattr(m.rig.engine, "_gc_policy", policy)
    assert policy.start() and policy.freeze_stable_generation() and gc.get_freeze_count() > 0
    try:
        _visit(m)
        assert m.rig.stops == []
        assert at_retire and set(at_retire) == {0}                     # nothing frozen while the owners retire
        assert policy._frozen is True and gc.get_freeze_count() > 0    # the renewed layer is in the frozen set
    finally:
        policy.stop()
        gc.unfreeze()


def test_the_freeze_after_the_renewal_is_fenced_to_its_generation(frig):
    m = frig
    events: list = []
    _gc_policy(m, events)
    engine = m.rig.engine
    s._freeze_after_the_renewal(engine, m.manager)
    engine.display_manager = SimpleNamespace()                       # replaced before the fade ended
    try:
        m.rig.drain()
    finally:
        engine.display_manager = m.manager
    assert ("freeze",) not in events


def test_an_engine_not_running_at_the_fade_end_records_the_skip_for_the_next_close(frig, monkeypatch):
    m = frig
    events: list = []
    _gc_policy(m, events)
    engine = m.rig.engine
    engine._reveal_freeze_skipped_for_session = False
    s._freeze_after_the_renewal(engine, m.manager)
    monkeypatch.setattr(engine, "_get_state", lambda: SimpleNamespace(name="PAUSED"))
    m.rig.drain()
    assert ("freeze",) not in events and engine._reveal_freeze_skipped_for_session is True


def test_a_refusal_after_the_unpark_parks_again_before_the_logged_rebuild(frig, caplog):
    from engine.display_manager import DisplayManager

    m = frig
    events = _record_order(m)

    def refuse(self, admitted):
        raise RuntimeError("synthetic refusal after the unpark")

    m.monkeypatch.setattr(DisplayManager, "finish_live_presence", refuse)
    with caplog.at_level(logging.INFO):
        _visit(m)
    assert m.rig.stops == REBUILD and "presence after the unpark: " in caplog.text
    parks = [e for e in events if e[0] == "park"]
    assert parks[-2:] == [("park", False), ("park", True)]
