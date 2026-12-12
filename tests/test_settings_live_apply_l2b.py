"""L2-b: appearance applied to the kept generation at the Settings session's close.

Three layers, each named by the line whose removal it fails on (negative controls are listed in the report):

* the classifier is plain data and fails closed (``engine/settings_live_apply.py``);
* the close path (``engine/settings_session.py``) with a real store and a fake display manager that records ORDER;
* the five families' real presentations, offscreen: a live-applied projection equals a fresh bind's projection of the same
  store. Values come from the canonical defaults and are moved, never pinned.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.session_changes import ABSENT
from engine import settings_live_apply as live
from engine import settings_session as s
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (the journal tests' rig fixture)
from tests._display_manager_doubles import paused_edges


# --- the classifier ----------------------------------------------------------------------------------------------------

def _plan(**changes):
    plan, why = live.classify_changes(changes)
    return plan, why


def test_a_known_leaf_of_a_known_map_classifies_to_its_group():
    plan, why = _plan(**{"widgets.global": ({"widget_opacity_adjust": 0.0}, {"widget_opacity_adjust": 0.2})})
    assert plan is not None and why == ""
    assert plan.groups == {live.CHROME} and plan.target_family_ids is None and plan.restyles_scene


def test_a_secondary_instances_own_leaf_names_only_that_instance_and_skips_the_scene():
    plan, _ = _plan(**{"widgets.clock2": ({"color": [1, 2, 3, 4]}, {"color": [9, 2, 3, 4]})})
    assert plan.groups == {live.FAMILY} and plan.target_family_ids == frozenset({"clock2"}) and not plan.restyles_scene


def test_a_base_section_leaf_reaches_every_instance_that_inherits_it():
    """The instances come from the inverse of `STYLE_SECTION` (clock2 and clock3 take `widgets.clock`'s style leaves,
    reddit2 takes `widgets.reddit`'s): no second copy of the names."""
    from rendering.quick.widgets.surface_material import STYLE_SECTION
    for base in sorted(set(STYLE_SECTION.values())):
        plan, _ = _plan(**{f"widgets.{base}": ({"color": [1, 2, 3, 4]}, {"color": [9, 2, 3, 4]})})
        assert plan.target_family_ids == frozenset({base, *(i for i, b in STYLE_SECTION.items() if b == base)}), base
        assert len(plan.target_family_ids) > 1
    plan, _ = _plan(**{"widgets.media": ({"color": [1, 2, 3, 4]}, {"color": [9, 2, 3, 4]})})
    assert plan.target_family_ids == frozenset({"media"})


def test_an_unknown_leaf_fails_closed():
    plan, why = _plan(**{"widgets.clock": ({"synth_unknown_leaf": "a"}, {"synth_unknown_leaf": "b"})})
    assert plan is None and "widgets.clock.synth_unknown_leaf" in why


def test_family_typography_is_carried_by_the_renewal_not_applied_in_place():
    """Typography moves a card's preferred size and layout, so it is never applied to a retained owner: the exit's
    renewal re-admits the instance (``tests/test_settings_live_typography_renewal.py``)."""
    for leaf in ("font_size", "font_family"):
        plan, _ = _plan(**{"widgets.media": ({leaf: 1}, {leaf: 2})})
        assert plan is not None and plan.groups == {live.RENEWED_FAMILY_READ}, leaf
        assert not plan.restyles_families


def test_a_mixed_change_with_one_unknown_key_rebuilds():
    plan, why = _plan(**{"widgets.global": ({"widget_opacity_adjust": 0.0}, {"widget_opacity_adjust": 0.2}),
                         "widgets.custom_layout": ({"a": 1}, {"a": 2})})
    assert plan is None and "widgets.custom_layout" in why


def test_one_unknown_leaf_beside_known_leaves_of_one_map_rebuilds():
    plan, _ = _plan(**{"widgets.global": ({"widget_opacity_adjust": 0.0, "synth_unknown_leaf": True},
                                           {"widget_opacity_adjust": 0.2, "synth_unknown_leaf": False})})
    assert plan is None


def test_known_widget_theme_inputs_classify_for_the_close_only():
    for key in ("widget_theme.selected_id", "widget_theme.keep_synced", "widget_theme.custom"):
        for pair in (("a", "b"), ({"selected_id": "a"}, {"selected_id": "b"})):
            plan, _ = _plan(**{key: pair})
            assert plan.groups == {live.THEME}, key
            assert live.THEME in live.HELD_FOR_CLOSE_GROUPS
    assert _plan(**{"widget_theme": ({"selected_id": "a"}, {"selected_id": "b"})})[0].groups == {live.THEME}
    assert _plan(**{"widget_theme": ({"unknown": 1}, {"unknown": 2})})[0] is None


def test_a_root_map_that_started_absent_or_is_not_a_map_fails_closed():
    assert _plan(**{"widgets.global": (ABSENT, {"widget_opacity_adjust": 1})})[0] is None
    assert _plan(**{"widgets.global": ("x", "y")})[0] is None


def test_the_settings_opacity_leaf_is_inert_inside_a_comparison():
    plan, _ = _plan(**{"widgets.global": ({"settings_opacity_adjust": 0.1, "widget_opacity_adjust": 0.0},
                                           {"settings_opacity_adjust": 0.9, "widget_opacity_adjust": 0.2})})
    assert plan is not None and plan.groups == {live.CHROME}


def test_a_flat_key_needs_no_value_and_an_unlisted_flat_key_fails_closed():
    plan, _ = _plan(**{"input.widget_glow_intensity": (ABSENT, 3), "accessibility.dimming.enabled": (True, False)})
    assert plan.groups == {live.HUD_INPUT, live.HUD_DIMMING}
    assert _plan(**{"accessibility.synth_unlisted": (1, 2)})[0] is None
    assert _plan(**{"input.synth_unlisted": (False, True)})[0] is None


def test_a_visualizer_look_leaf_comes_from_the_registry_and_other_leaves_rebuild():
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    descriptor = iter_all_visualizer_mode_descriptors()[0]
    look = f"{descriptor.setting_prefixes[0]}synth"
    plan, _ = _plan(**{"widgets.spotify_visualizer": ({look: 1}, {look: 2})})
    assert plan.groups == {live.VISUALIZER_LOOK}
    # L3-d: the mode leaf is its own group (the close's mode request), never the look group
    assert _plan(**{"widgets.spotify_visualizer": ({"mode": "a"}, {"mode": "b"})})[0].groups == {live.VISUALIZER_MODE}
    # L3-b: the switch is the presence group now; a leaf the table does not name still rebuilds
    assert _plan(**{"widgets.spotify_visualizer": ({"enabled": True}, {"enabled": False})})[0].groups == {
        live.VISUALIZER_PRESENCE}
    assert _plan(**{"widgets.spotify_visualizer": ({"synth_unnamed": 1}, {"synth_unnamed": 2})})[0] is None


def test_every_table_group_is_a_known_group_and_no_applier_holds_a_key_name():
    groups = {live.CHROME, live.CARD_FRAME, live.SHADOW, live.FAMILY, live.VISUALIZER_LOOK, live.VISUALIZER_MODE,
              live.VISUALIZER_STORE_READ, live.VISUALIZER_HUD, live.HUD_INPUT, live.HUD_DIMMING, live.SOURCES,
              live.DIALOG_READ, live.VISUALIZER_PRESENCE, live.FAMILY_PRESENCE, live.THEME, live.GEOMETRY,
              live.RENEWED_FAMILY_READ, live.TRANSITION_MENU, live.PICTURE_ROTATION, live.INTERACTION, live.HUD_PIXEL_SHIFT, live.HUD_PAUSE_LOOK, live.AUTO_PAUSE_READ,
              live.EDIT_READ, live.STORE_MARKER, live.STACKING, live.TRANSITION_READ,
              live.LAYOUT_SLOTS_READ, live.VISUALIZER_ADMISSION_READ, live.NEXT_START}
    for rules in live.APPEARANCE_TABLE.values():
        assert set(rules.values()) <= groups
    assert set(live.FLAT_APPEARANCE_KEYS.values()) <= groups


def test_the_applier_reads_groups_never_key_names(monkeypatch):
    """A key the table maps to CHROME is applied as chrome: the applier knows the group, not the key."""
    monkeypatch.setitem(live.APPEARANCE_TABLE, "synth_root", {"*": live.CHROME})
    plan, why = _plan(**{"synth_root": ({"a": 1}, {"a": 2})})
    assert plan is not None and plan.groups == {live.CHROME}, why
    calls: list[str] = []
    manager = SimpleNamespace(
        has_visualizer_card=lambda: False, replace_widgets_snapshots=lambda: calls.append("snapshot"),
        apply_live_card_chrome=lambda: calls.append("chrome"),
        apply_live_family_appearance=lambda ids=None: calls.append("families"))
    assert live.apply_live_appearance(manager, plan, lambda: calls.append("resume")) is None
    assert calls == ["snapshot", "chrome", "families", "resume"]


def test_a_visualizer_leaf_belongs_to_exactly_the_mode_whose_prefix_it_has():
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    first, second = iter_all_visualizer_mode_descriptors()[:2]
    mine = f"{first.setting_prefixes[0]}synth"
    assert live.visualizer_leaf_belongs_to_mode(mine, first.mode_id)
    assert live.visualizer_leaf_belongs_to_mode(f"preset_{first.mode_id}", first.mode_id)
    assert not live.visualizer_leaf_belongs_to_mode(f"preset_{first.mode_id}", second.mode_id)
    plan, _ = _plan(**{"widgets.spotify_visualizer": ({mine: 1}, {mine: 2})})
    assert plan.groups == {live.VISUALIZER_LOOK}


# --- the close path ------------------------------------------------------------------------------------------------------

@pytest.fixture
def live_rig(rig):  # noqa: F811
    """The journal rig with a display manager that records the ORDER of everything the close asks of it."""
    order: list[str] = []
    manager = rig.engine.display_manager
    manager.has_visualizer_card = lambda: bool(getattr(manager, "card", False))
    manager.replace_widgets_snapshots = lambda: order.append("snapshot")
    manager.apply_live_card_chrome = lambda: order.append("chrome")
    manager.apply_live_family_appearance = lambda ids=None, **kw: order.append(("families", None if ids is None else sorted(ids)))
    manager.apply_live_theme_typography = lambda: order.append("typography")
    # The kept close is the gentle partial rebuild: the renewal replaces every family instance and the Visualizer from
    # the store, so no restyle, activation or mode request is issued for them; `finish` follows the unpark.
    manager.renew_live_presentation = lambda: order.append("renew") or ()
    manager.finish_live_presence = lambda admitted: order.append("finish")
    manager.apply_live_expanded_overlays = lambda: order.append("overlays")
    manager.apply_live_hud_presentation = lambda refresh_menus=False: order.append(("hud", refresh_menus))
    manager.apply_live_context_menus = lambda: order.append("menus")
    manager.apply_pause_state = paused_edges(
        lambda on: order.append("park" if on else "unpark") or rig.park.append(bool(on)) or True)
    rig.order = order
    rig.live_manager = manager
    return rig


def _clock_leaf():
    return list(require_canonical_default("widgets.clock.bg_color"))


def _look_edit():
    """A real per-mode look leaf of the first registered mode, moved from its canonical default (the store drops unknown
    keys): ``(store key, new value)``."""
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    section = require_canonical_default("widgets.spotify_visualizer")
    prefix = iter_all_visualizer_mode_descriptors()[0].setting_prefixes[0]
    name, value = next((k, v) for k, v in section.items()
                       if k.startswith(prefix) and isinstance(v, float) and not isinstance(v, bool))
    return f"widgets.spotify_visualizer.{name}", round(value + 0.1, 3)


def test_an_appearance_only_session_keeps_the_generation_and_applies_in_order(live_rig):
    """`_apply_appearance_in_place` / `session.live_plan` in `_after_dialog_destroyed`."""
    rig = live_rig
    rig.open()
    manager = rig.engine.display_manager
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    rig.manager.set("widgets.clock.bg_color", [*_clock_leaf()[:3], 7])
    rig.manager.set("widgets.shadows.blur_radius", 9)
    rig.manager.set("input.widget_glow_intensity", 33)
    rig.manager.set("accessibility.dimming.opacity", 44)
    _close(rig)
    assert rig.stops == [] and rig.engine.display_manager is manager        # the same generation, never stopped
    # The renewal replaces the families (no restyle stage); the scene stages still run before it; dimming: menus refresh.
    assert rig.order == ["park", "snapshot", "chrome", "renew", "unpark", "finish", ("hud", True)]
    assert rig.engine._settings_session is None and rig.engine._settings_dialog_active is False


def test_a_family_only_session_renews_the_families_and_skips_the_scene(live_rig):
    """The instance's restyle is carried by the renewal (a fresh instance reads the store): no families stage, no scene."""
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.clock3.bg_color", [*_clock_leaf()[:3], 7])
    _close(rig)
    assert rig.stops == []
    assert rig.order == ["park", "snapshot", "renew", "unpark", "finish"]


def test_a_visualizer_look_edit_is_carried_by_the_renewal_and_issues_no_activation(live_rig):
    """The renewal admits a fresh Visualizer from the store (look and mode included), so the close issues no same-mode
    activation; the overlays and the HUD still follow the unpark and the finish."""
    rig = live_rig
    rig.open()
    key, value = _look_edit()
    rig.manager.set(key, value)
    rig.manager.set("widgets.spotify_visualizer.fullscreen_overlays.font_size", 31)
    rig.manager.set("input.halo_shape", "synth")
    _close(rig)
    assert rig.stops == []
    assert rig.order == ["park", "snapshot", "renew", "unpark", "finish", "overlays", ("hud", False)]


def test_a_halo_only_session_does_not_refresh_menus(live_rig):
    rig = live_rig
    rig.open()
    rig.manager.set("input.halo_shape", "synth")
    _close(rig)
    assert rig.order == ["park", "snapshot", "renew", "unpark", "finish", ("hud", False)]


def test_an_unknown_key_rebuilds_and_nothing_is_applied(live_rig):
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.clock.synth_unknown_leaf", "synth")
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert rig.order == ["park"]


def test_a_mixed_session_rebuilds_without_applying_the_known_half(live_rig):
    """`classify_changes` answers None for the whole set when one key is unknown."""
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    rig.manager.set("synth_l2.alpha", 1)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]
    assert rig.order == ["park"]


def test_a_note_outside_the_store_beside_an_appearance_change_rebuilds(live_rig):
    from core.settings import session_changes
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    session_changes.note_runtime_state_changed_outside_store("synth preset file")
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.order == ["park"]


def test_visualizer_preset_writes_alone_keep_the_generation_with_the_renewal(live_rig):
    """R-288: a Studio's Save To Preset (Save As, an import) changed the process's preset catalogue, which the renewed
    Visualizer resolves at its admission as a rebuilt one would: the close is the renewal, never a full rebuild, however
    many writes the session made (more than the kept reasons here)."""
    from core.settings import session_changes
    rig = live_rig
    rig.open()
    manager = rig.engine.display_manager
    for index in range(session_changes._outside_recent.maxlen + 2):
        session_changes.note_runtime_state_changed_outside_store(
            f"visualizer preset catalogue replaced: bubble {index}", renewal_carries=True)
    _close(rig)
    assert rig.stops == [] and rig.engine.display_manager is manager
    assert rig.order == ["park", "snapshot", "renew", "unpark", "finish"]


def test_a_visualizer_preset_write_beside_an_appearance_change_keeps_the_generation(live_rig):
    from core.settings import session_changes
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    session_changes.note_runtime_state_changed_outside_store("visualizer preset catalogue replaced: bubble 0",
                                                             renewal_carries=True)
    _close(rig)
    assert rig.stops == [] and rig.order == ["park", "snapshot", "chrome", "renew", "unpark", "finish"]


def test_a_note_the_renewal_does_not_carry_still_rebuilds_beside_carried_ones(live_rig):
    from core.settings import session_changes
    rig = live_rig
    rig.open()
    note = session_changes.note_runtime_state_changed_outside_store
    note("visualizer preset file written: a.json", renewal_carries=True)
    note("synth preset file")
    note("visualizer preset file written: b.json", renewal_carries=True)
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.order == ["park"]


def test_changed_sources_beside_an_appearance_change_rebuild_when_the_sources_cannot_be_rebuilt_in_place(
        live_rig, monkeypatch, tmp_path):
    """L3-c: a source change is the SOURCES group of the plan; when its in-place rebuild fails, nothing else is applied
    and the close takes the rebuild with the source change handed on (the full case is in the L3-c tests)."""
    from engine import engine_handlers as h
    rig = live_rig
    monkeypatch.setattr(h, "reinitialize_sources_in_place", lambda engine: rig.order.append("sources") or False)
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    rig.manager.set("sources.folders", [str(tmp_path / "synth")])
    rig.engine._sources_changed_during_settings = True
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.order == ["park", "sources"]
    assert rig.engine._sources_changed_during_settings is True


#: Each stage of the one apply call and the name its refusal is logged under (the stages after the unpark re-park).
_FAILING_STAGE = {"snapshot": "snapshot", "chrome": "scene chrome", "renewal": "presentation renewal",
                  "unpark": "unpark", "finish": "presence after the unpark",
                  "overlays": "visualizer hud", "hud": "hud presentation", "menus": "transition menu"}


def _every_close_stage_edits(rig):
    """Edits whose plan runs every stage: chrome, a HUD leaf, a look leaf, the Expanded overlays, transition activation."""
    from core.settings.capability_activation import DEFAULT_RECOVERY_TRANSITION

    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    rig.manager.set("input.halo_shape", "synth")
    rig.manager.set(*_look_edit())
    overlays = dict(rig.manager.get("widgets.spotify_visualizer.fullscreen_overlays") or {})
    overlays["display_style"] = "hide_borders" if overlays.get("display_style") != "hide_borders" else "default"
    rig.manager.set("widgets.spotify_visualizer.fullscreen_overlays", overlays)
    activation = dict(rig.manager.get("transitions.activation"))
    activation[next(k for k, v in activation.items() if v and k != DEFAULT_RECOVERY_TRANSITION)] = False
    rig.manager.set("transitions.activation", activation)


@pytest.mark.parametrize("where", list(_FAILING_STAGE))
def test_an_apply_failure_rebuilds_and_is_logged_once(live_rig, caplog, monkeypatch, where):
    """Any exception inside the one apply call, or an owner that refuses, falls back to the full rebuild, logged once
    under its stage's name; the close's outcome line names the refusal."""
    rig = live_rig
    manager = rig.engine.display_manager

    def boom(*_a, **_k):
        raise RuntimeError("synth failure")

    def park_refusing_the_unpark(on):
        if not on:
            raise RuntimeError("synth failure")
        rig.order.append("park")
        rig.park.append(True)
        return True

    if where == "unpark":
        manager.apply_pause_state = paused_edges(park_refusing_the_unpark)
    else:
        attribute = {"snapshot": "replace_widgets_snapshots", "chrome": "apply_live_card_chrome",
                     "renewal": "renew_live_presentation", "finish": "finish_live_presence",
                     "overlays": "apply_live_expanded_overlays", "hud": "apply_live_hud_presentation",
                     "menus": "apply_live_context_menus"}[where]
        setattr(manager, attribute, boom)
    rig.open()
    _every_close_stage_edits(rig)
    with caplog.at_level("INFO"):
        _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}]
    warnings = [r.getMessage() for r in caplog.records if "not applied in place" in r.getMessage()]
    assert len(warnings) == 1 and f": {_FAILING_STAGE[where]}: " in warnings[0]
    assert any("outcome=rebuild reason=live apply refused" in r.getMessage() for r in caplog.records)
    # The fallback rebuild starts from the state an ordinary changed close stops in: parked. A failure after the unpark
    # parks again; a failure before it never unparked; an unpark that raised is parked again (it may have run).
    unparked = "unpark" in rig.order
    assert unparked == (where in {"finish", "overlays", "hud", "menus"})
    # The close issues no Visualizer activation of its own any more: the renewal admits a fresh owner.
    assert rig.park[-1] is True                               # the last word on the park is "parked", on every path
    if where == "unpark":
        assert rig.park == [True, True]
    else:
        assert rig.park == ([True, False, True] if unparked else [True])
    if unparked:
        assert rig.order[-1] == "park" and rig.order.index("unpark") < len(rig.order) - 1


def test_a_failing_plan_is_no_plan_and_the_close_rebuilds(live_rig, monkeypatch, caplog):
    """An exception while planning must not escape `decide_close` (the session would stay set): rebuild."""
    rig = live_rig

    def boom(_changes):
        raise RuntimeError("synth classifier failure")

    monkeypatch.setattr(live, "classify_changes", boom)
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    with caplog.at_level("WARNING"):
        _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.order == ["park"]
    assert rig.engine._settings_session is None
    assert [r for r in caplog.records if "plan failed" in r.getMessage()]


def test_a_visualizer_card_accepts_shadow_changes_through_its_refresh_entry(live_rig):
    rig = live_rig
    rig.live_manager.card = True
    rig.open()
    rig.manager.set("widgets.shadows.blur_radius", 9)
    _close(rig)
    assert rig.stops == [] and rig.order == ["park", "snapshot", "chrome", "renew", "unpark", "finish"]


def test_the_same_shadow_edit_applies_when_no_visualizer_card_is_admitted(live_rig):
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.shadows.blur_radius", 9)
    _close(rig)
    assert rig.stops == [] and rig.order == ["park", "snapshot", "chrome", "renew", "unpark", "finish"]


def test_a_widget_theme_metadata_change_keeps_the_generation_beside_an_appearance_key(live_rig):
    import dataclasses
    from ui.widget_theme_active import DEFAULT_DARK_WIDGET_THEME, get_active_widget_theme, set_active_widget_theme
    rig = live_rig
    original = get_active_widget_theme()
    try:
        rig.open()
        rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
        set_active_widget_theme(dataclasses.replace(DEFAULT_DARK_WIDGET_THEME, name="Synthetic L2-b Theme"))
        _close(rig)
    finally:
        set_active_widget_theme(original)
    assert rig.stops == []


def test_a_generation_that_is_not_the_sessions_is_not_applied_to(live_rig):
    rig = live_rig
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    rig.engine.display_manager._runtime_generation = 99
    _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.order == ["park"]


def test_a_rebuild_whose_teardown_raises_ends_in_the_labelled_lifecycle_exit(live_rig, monkeypatch, caplog):
    """R-49: no half-retired generation can be proven gone, so a teardown that raises is never continued into a
    replacement; the process takes the labelled lifecycle exit and no restart is scheduled."""
    from engine import engine_handlers as h
    from engine import runtime_destruction

    rig = live_rig
    exits: list = []
    restarts: list = []
    monkeypatch.setattr(h, "_exit_after_lifecycle_failure", lambda engine, reason: exits.append(reason))
    monkeypatch.setattr(runtime_destruction, "continue_after_runtime_destruction",
                        lambda engine, then: restarts.append(then))

    def raising_stop(**_kw):
        raise RuntimeError("synth teardown failure")

    rig.open()
    rig.manager.set("widgets.clock.synth_unknown_leaf", "synth")              # unknown: the close rebuilds
    monkeypatch.setattr(rig.engine, "stop", raising_stop)
    with caplog.at_level("CRITICAL"):
        _close(rig)
    assert exits == ["settings_teardown_failed"] and restarts == []
    assert rig.engine._settings_dialog_active is False and rig.engine._settings_session is None
    assert "Settings close aborted because runtime teardown failed" in caplog.text


@pytest.mark.parametrize("refusal", ["unknown key", "outside note", "unreadable store", "other generation"])
def test_each_refusal_before_the_apply_names_its_reason_in_the_close_outcome(live_rig, caplog, refusal):
    """L4-d: a refusal decided before the apply is named in the close's ``outcome=rebuild`` line (or, for a display
    generation that is not the session's, in its own warning the outcome line points to); nothing is applied."""
    from core.settings import session_changes

    rig = live_rig
    rig.open()
    rig.manager.set("widgets.global.widget_opacity_adjust", 0.2)
    if refusal == "unknown key":
        rig.manager.set("widgets.clock.synth_unknown_leaf", "synth")
        named = "reason=widgets.clock.synth_unknown_leaf"
    elif refusal == "outside note":
        session_changes.note_runtime_state_changed_outside_store("synth preset file")
        named = "reason=a reason other than a changed store key: "
    elif refusal == "unreadable store":
        rig.engine.settings_manager.peek_store_key = None
        named = "reason=the store cannot be read for the current values"
    else:
        rig.engine.display_manager._runtime_generation = 99
        named = "reason=live apply refused (logged above)"
    with caplog.at_level("INFO"):
        _close(rig)
    assert rig.stops == [{"exit_app": False, "reason": "settings"}] and rig.order == ["park"]
    outcome = [r.getMessage() for r in caplog.records if "outcome=rebuild" in r.getMessage()]
    assert len(outcome) == 1 and named in outcome[0], outcome
    if refusal == "outside note":
        assert "synth preset file" in outcome[0]
    if refusal == "other generation":
        assert "the display generation is not the session's; full rebuild" in caplog.text


# --- the five families, real presentations offscreen ------------------------------------------------------------------------

_FAMILIES = ("clock", "media", "gmail", "reddit", "weather")


def _moved(widget_id: str, leaf: str):
    value = require_canonical_default(f"widgets.{widget_id}.{leaf}")
    if isinstance(value, (list, tuple)):
        channels = list(value)
        channels[0] = (int(channels[0]) + 40) % 256
        return channels
    if isinstance(value, float) or leaf.endswith("opacity"):
        return 0.5 if abs(float(value) - 0.5) > 1e-6 else 0.25
    if isinstance(value, bool):
        return not value
    raise AssertionError(f"no way to move {widget_id}.{leaf}")


def _bound(qt_app, generation, widget_id, widgets, shadows, **kw):
    from tests.test_qtquick_family_binder import _binder, _make_runtime
    from rendering.quick.widgets.family_binder import default_ordinary_family_adapters
    runtime, factory = _make_runtime(qt_app, generation)
    binder = _binder(runtime, adapters=default_ordinary_family_adapters(), shadow_values=shadows, **kw)
    built = binder.bind(widgets)
    return runtime, factory, binder, built


def _close_runtime(qt_app, runtime, factory):
    runtime.close_runtime()
    factory.deleteLater()
    qt_app.processEvents()


def _shadows(delta=0):
    base = dict(require_canonical_default("widgets.shadows"))
    base["enabled"] = True
    base["direction"] = "SE"
    base["blur_radius"] = float(base.get("blur_radius", 8)) + delta
    return base


def _global(**moved):
    return {**require_canonical_default("widgets.global"), **moved}


def _chrome_moves():
    from rendering.quick.widgets.surface_material import NORMAL, SURFACE_MATERIALS
    material = next(m for m in SURFACE_MATERIALS if m not in {NORMAL, "inherit", "theme"})
    return {"surface_material": material, "widget_opacity_adjust": 0.2, "border_surface_mode": material,
            "header_surface_mode": material}


def _card_properties(presentation):
    from rendering.quick.widgets.host import _CARD_STYLE_BINDINGS
    return {name: presentation.item.property(name) for name, _attribute in _CARD_STYLE_BINDINGS}


@pytest.mark.qt
@pytest.mark.parametrize("widget_id", _FAMILIES)
@pytest.mark.parametrize("kind", ["colours", "opacity_and_border", "global_chrome", "border_width", "borderless"])
def test_a_live_applied_family_equals_a_fresh_bind_of_the_same_store(qt_app, widget_id, kind):
    """`apply_live_appearance` presents what `bind` of the new store would: model config and style, and the card's QML
    properties (the materials, the border width, the borderless latch and the effective opacity included)."""
    before = {widget_id: {"enabled": True}, "global": _global()}
    if kind == "global_chrome":
        after = {widget_id: {"enabled": True}, "global": _global(**_chrome_moves())}
    elif kind == "border_width":
        width = require_canonical_default("widgets.global.card_border_width_px")
        after = {widget_id: {"enabled": True}, "global": _global(card_border_width_px=float(width) + 3.0)}
    elif kind == "borderless":
        latch = bool(require_canonical_default("widgets.global.borderless"))
        after = {widget_id: {"enabled": True}, "global": _global(borderless=not latch)}
    else:
        leaves = ("color", "bg_color") if kind == "colours" else ("bg_opacity", "border_color", "border_opacity")
        after = {widget_id: {"enabled": True, **{leaf: _moved(widget_id, leaf) for leaf in leaves}}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 901, widget_id, before, _shadows())
    fresh_runtime, fresh_factory, fresh_binder, fresh_built = _bound(qt_app, 902, widget_id, after, _shadows(3))
    try:
        if widget_id not in built or widget_id not in fresh_built:
            pytest.skip(f"{widget_id} is not admitted in this offscreen rig")
        presentation = binder.presentation_for_widget_id(widget_id)
        stale_style, stale_card = presentation.model.style, _card_properties(presentation)
        applied = binder.apply_live_appearance(after, _shadows(3), [widget_id])
        assert applied == (widget_id,)
        fresh = fresh_binder.presentation_for_widget_id(widget_id)
        assert binder.presentation_for_widget_id(widget_id) is presentation          # the same owner, not a rebuilt one
        assert presentation.model.config == fresh.model.config
        assert presentation.model.style == fresh.model.style
        assert presentation.model.style != stale_style                               # the apply really moved the projection
        assert _card_properties(presentation) == _card_properties(fresh)
        assert _card_properties(presentation) != stale_card
    finally:
        _close_runtime(qt_app, fresh_runtime, fresh_factory)
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_a_clock_whose_display_mode_moved_since_bind_is_refused_before_anything_is_touched(qt_app):
    """The Clock's mode is owned by its mode switch: a projection of another mode is not applied half way."""
    from rendering.quick.widgets.family_binder import LiveApplyUnavailable
    from core.widget_product_actions import _CLOCK_DISPLAY_MODES

    other_mode = min(_CLOCK_DISPLAY_MODES - {require_canonical_default("widgets.clock.display_mode")})
    before = {"clock": {"enabled": True}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 903, "clock", before, _shadows())
    try:
        assert "clock" in built
        presentation = binder.presentation_for_widget_id("clock")
        config_before, style_before = presentation.model.config, presentation.model.style
        after = {"clock": {"enabled": True, "display_mode": other_mode, "bg_color": _moved("clock", "bg_color")},
                 "global": _global()}
        with pytest.raises(LiveApplyUnavailable):
            binder.apply_live_appearance(after, _shadows(), ["clock"])
        assert presentation.model.config == config_before and presentation.model.style == style_before
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_every_family_of_a_global_apply_is_checked_before_the_first_is_touched(qt_app):
    """A global change over the bound families plus one without an entry (Abandonment Issues) changes none of them."""
    from rendering.quick.widgets.family_binder import LIVE_APPLY_COMPONENTS, LiveApplyUnavailable
    unentried = "abandonment_issues"
    assert unentried not in LIVE_APPLY_COMPONENTS
    before = {"clock": {"enabled": True}, unentried: {"enabled": True}, "steam": {"enabled": True}, "global": _global()}
    runtime, factory, binder, built = _bound(qt_app, 906, "clock", before, _shadows())
    try:
        assert unentried in built
        presentation = binder.presentation_for_widget_id("clock")
        style_before = presentation.model.style
        with pytest.raises(LiveApplyUnavailable):
            binder.apply_live_appearance({**before, "global": _global(**_chrome_moves())}, _shadows(), None)
        assert presentation.model.style == style_before
    finally:
        _close_runtime(qt_app, runtime, factory)


@pytest.mark.qt
def test_the_scene_chrome_entries_follow_the_new_snapshot(qt_app):
    """`DisplayManager._apply_quick_card_chrome` over a real scene: the menu and Visualizer frame material follow."""
    from engine.display_manager import DisplayManager
    from rendering.quick.widgets.surface_material import SURFACE_MATERIALS, NORMAL
    from tests.test_qtquick_family_binder import _make_runtime
    runtime, factory = _make_runtime(qt_app, 905)
    try:
        material = next(m for m in SURFACE_MATERIALS if m not in {NORMAL, "inherit", "theme"})
        manager = DisplayManager.__new__(DisplayManager)
        manager._shadow_values_snapshot = _shadows()
        unit = SimpleNamespace(runtime=runtime)
        manager._widgets_config_snapshot = {"global": {"surface_material": NORMAL}}
        assert manager._apply_quick_card_chrome(unit) and all(manager._apply_quick_card_chrome(unit))
        root = runtime.scene_controller._scene_root
        manager._widgets_config_snapshot = {"global": {"surface_material": material}}
        assert all(manager._apply_quick_card_chrome(unit))
        assert root.property("contextMenuSurfaceMaterial") == material
        manager._widgets_config_snapshot = {"global": {"surface_material": NORMAL}}
        assert all(manager._apply_quick_card_chrome(unit))
        assert root.property("contextMenuSurfaceMaterial") == NORMAL
    finally:
        _close_runtime(qt_app, runtime, factory)


def test_the_manager_replaces_its_snapshot_and_never_edits_the_held_one(settings_manager):
    from engine.display_manager import DisplayManager
    manager = DisplayManager.__new__(DisplayManager)
    manager.settings_manager = settings_manager
    held = {"global": {"widget_opacity_adjust": 0.0}}
    manager._widgets_config_snapshot = held
    manager._shadow_values_snapshot = {}
    settings_manager.set("widgets.global.widget_opacity_adjust", 0.3)
    manager.replace_widgets_snapshots()
    assert manager._widgets_config_snapshot is not held
    assert held == {"global": {"widget_opacity_adjust": 0.0}}
    assert manager._widgets_config_snapshot["global"]["widget_opacity_adjust"] == 0.3
    assert manager._shadow_values_snapshot
