"""L2-b, the REAL bodies of the display manager's live entries, over a real offscreen manager with two displays.

The close-path tests fake the manager; these run `has_visualizer_card`, `apply_live_card_chrome`,
`apply_live_family_appearance`, `apply_live_hud_presentation` and `apply_live_expanded_overlays` as written. Two Quick units are built from the one offscreen screen (the suite's
screen list is widened to two entries, the way the cutover tests build units); a widget is retired on one of them to
get "bound on one display only". Values are moved from the canonical defaults, never pinned.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtGui import QGuiApplication

from core.settings.default_contract import require_canonical_default
from engine import settings_live_apply as live
from tests._products import DASHBOARD, SCREENSAVER, run_as


@pytest.fixture
def two_displays(qt_app, settings_manager, monkeypatch, qtbot):
    yield from _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=False)


@pytest.fixture
def two_displays_with_an_unentried_family(qt_app, settings_manager, monkeypatch, qtbot):
    yield from _two_displays(qt_app, settings_manager, monkeypatch, qtbot, unentried=True)


#: A family with no live entry (``LIVE_APPLY_COMPONENTS``): Abandonment Issues, behind the shared Steam switch.
_UNENTRIED = "abandonment_issues"


def _two_displays(qt_app, settings_manager, monkeypatch, qtbot, *, unentried: bool, dashboard: bool = False,
                  thread_manager=None):
    from engine.display_manager import DisplayManager
    from rendering.quick.display_unit import QuickDisplayUnit

    run_as(monkeypatch, DASHBOARD if dashboard else SCREENSAVER)
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)
    real_screens = QGuiApplication.screens

    def two_of_the_first_screen():
        # Resolved afresh at every call, never captured: both units sit on the one real screen, and a unit's window
        # closing invalidates the Python wrapper it was handed (the C++ screen lives), so a held wrapper would be dead
        # for the next unit built (a fresh start after a retirement) once an earlier test left a wrapper to invalidate.
        first = real_screens()[0]
        return [first, first]

    monkeypatch.setattr(QGuiApplication, "screens", staticmethod(two_of_the_first_screen))
    settings_manager.set("widgets.clock2.enabled", True)
    if unentried:
        settings_manager.set("widgets.steam.enabled", True)
        settings_manager.set(f"widgets.{_UNENTRIED}.enabled", True)
    manager = DisplayManager(settings_manager=settings_manager, runtime_generation=811, thread_manager=thread_manager)
    assert manager.initialize_displays() == 2
    try:
        yield manager
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None
        manager._expanded_display_coordinator = None
        if manager.displays:
            manager.cleanup()
            qtbot.waitUntil(lambda: not manager._retiring_quick_units, timeout=3000)
        if not manager._retired:
            manager.retire_runtime()
        qt_app.processEvents()


def _moved_colour(path: str):
    channels = list(require_canonical_default(path))
    channels[0] = (int(channels[0]) + 40) % 256
    return channels


def _plan_for(settings, key: str, leaf: str, value):
    """A real plan for one leaf edit of a root map, started from what the store held."""
    start = dict(settings.get(key))
    settings.set(f"{key}.{leaf}", value)
    plan, why = live.classify_changes({key: (start, dict(settings.get(key)))})
    assert plan is not None, why
    return plan


def test_the_family_apply_runs_on_every_display_and_follows_the_store(two_displays, settings_manager):
    manager = two_displays
    plan = _plan_for(settings_manager, "widgets.clock", "bg_color", _moved_colour("widgets.clock.bg_color"))
    assert {"clock", "clock2", "clock3"} <= set(plan.target_family_ids)
    manager.replace_widgets_snapshots()
    before = {(i, w): unit.presenter.presentation_for_widget_id(w).model.config
              for i, unit in enumerate(manager.displays) for w in ("clock", "clock2")}
    assert manager.apply_live_family_appearance(plan.target_family_ids) >= 2 * 2          # clock and clock2, both displays
    for (i, widget_id), old in before.items():
        # the inheriting secondary moved with its base, on each display
        assert manager.displays[i].presenter.presentation_for_widget_id(widget_id).model.config != old, (i, widget_id)


def test_a_widget_bound_on_one_display_only_is_applied_where_it_is_and_skipped_elsewhere(two_displays, settings_manager):
    manager = two_displays
    first, second = manager.displays
    assert second.presenter.retire_live_custom_layout_item("reddit2") is True
    assert "reddit2" in first.presenter.bound_widget_ids and "reddit2" not in second.presenter.bound_widget_ids
    plan = _plan_for(settings_manager, "widgets.reddit", "bg_color", _moved_colour("widgets.reddit.bg_color"))
    assert "reddit2" in plan.target_family_ids
    manager.replace_widgets_snapshots()
    stale = [u.presenter.presentation_for_widget_id("reddit").model.config for u in manager.displays]
    manager.apply_live_family_appearance(plan.target_family_ids)         # no error for the display that has no reddit2
    for unit, old in zip(manager.displays, stale):
        assert unit.presenter.presentation_for_widget_id("reddit").model.config != old
    assert second.presenter.presentation_for_widget_id("reddit2") is None
    assert first.presenter.presentation_for_widget_id("reddit2") is not None
    # the stored reddit2 section carries its own bg_color, so the base edit does not reach it (`from_widgets_mapping`)


def test_a_global_apply_over_a_bound_family_without_an_entry_is_refused_and_touches_nothing(
        two_displays_with_an_unentried_family, settings_manager):
    from rendering.quick.widgets.family_binder import LIVE_APPLY_COMPONENTS, LiveApplyUnavailable
    manager = two_displays_with_an_unentried_family
    first = manager.displays[0]
    assert _UNENTRIED not in LIVE_APPLY_COMPONENTS
    assert _UNENTRIED in first.presenter.bound_widget_ids
    models = {u: u.presenter.presentation_for_widget_id("clock").model for u in manager.displays}
    styles = {u: m.style for u, m in models.items()}
    settings_manager.set("widgets.global.widget_opacity_adjust", 0.2)
    manager.replace_widgets_snapshots()
    with pytest.raises(LiveApplyUnavailable):
        manager.apply_live_family_appearance(None)
    assert all(models[u].style == styles[u] for u in models)


def test_has_visualizer_card_follows_the_admitted_owner(two_displays):
    manager = two_displays
    assert manager.has_visualizer_card() is False
    manager._quick_visualizer_owner = SimpleNamespace(is_retired=False)
    assert manager.has_visualizer_card() is True
    manager._quick_visualizer_owner = SimpleNamespace(is_retired=True)
    assert manager.has_visualizer_card() is False
    manager._quick_visualizer_owner = None


def test_the_card_chrome_follows_the_snapshot_on_every_live_display_and_a_refusing_scene_raises(
        two_displays, settings_manager, monkeypatch):
    from rendering.quick.widgets.surface_material import NORMAL, SURFACE_MATERIALS
    manager = two_displays
    material = next(m for m in SURFACE_MATERIALS if m not in {NORMAL, "inherit", "theme"})
    settings_manager.set("widgets.global.surface_material", material)
    manager.replace_widgets_snapshots()
    manager.apply_live_card_chrome()
    for unit in manager.displays:
        assert unit.runtime.scene_controller._scene_root.property("contextMenuSurfaceMaterial") == material
    settings_manager.set("widgets.global.surface_material", NORMAL)
    manager.replace_widgets_snapshots()
    monkeypatch.setattr(manager.displays[1].runtime.scene_controller, "apply_context_menu_shadow_style",
                        lambda _value: False)
    with pytest.raises(RuntimeError):
        manager.apply_live_card_chrome()


def test_a_display_removed_during_the_session_is_skipped_by_every_apply(two_displays, settings_manager, monkeypatch):
    """Retired units are not live units: no entry is called on them, and the remaining display still applies."""
    from rendering.quick.display_unit import QuickDisplayUnit
    manager = two_displays
    first, victim = manager.displays
    calls: list[str] = []
    monkeypatch.setattr(victim.presenter, "apply_live_appearance", lambda *a, **k: calls.append("presenter") or ())
    monkeypatch.setattr(victim.runtime.scene_controller, "apply_context_menu_shadow_style",
                        lambda _v: calls.append("scene") or True)
    monkeypatch.setattr(victim.runtime.auxiliary_controller, "set_dimming", lambda *a: calls.append("hud") or True)
    settings_manager.set("accessibility.dimming.enabled", True)
    manager.replace_widgets_snapshots()
    with monkeypatch.context() as scoped:
        scoped.setattr(QuickDisplayUnit, "is_retired", property(lambda unit: unit is victim))
        assert manager._live_quick_units() == (first,)
        manager.apply_live_card_chrome()
        manager.apply_live_hud_presentation()
        applied_here = manager.apply_live_family_appearance(None)
    assert calls == []
    assert isinstance(applied_here, int)
    assert first.runtime.auxiliary_controller.state.dimming_enabled is True


def test_the_hud_apply_follows_the_store_and_a_dimming_change_refreshes_the_menus(two_displays, settings_manager):
    manager = two_displays

    def checked(unit) -> bool:
        return next(e["checked"] for e in unit.runtime.context_menu_model.entries if e["actionId"] == "toggle_dimming")

    initial = bool(settings_manager.get("accessibility.dimming.enabled"))
    assert [checked(u) for u in manager.displays] == [initial, initial]
    settings_manager.set("accessibility.dimming.enabled", not initial)
    settings_manager.set("accessibility.dimming.opacity", 40)
    manager.apply_live_hud_presentation()                                    # no refresh asked: the menu is still stale
    for unit in manager.displays:
        state = unit.runtime.auxiliary_controller.state
        assert state.dimming_enabled is (not initial) and state.dimming_opacity == pytest.approx(0.4)
    assert [checked(u) for u in manager.displays] == [initial, initial]
    manager.apply_live_hud_presentation(refresh_menus=True)
    assert [checked(u) for u in manager.displays] == [not initial, not initial]


def test_a_fresh_binds_auxiliary_order_is_the_original(two_displays, monkeypatch):
    """The split of `_configure_quick_auxiliary` leaves a fresh bind's order as it was on main: dimming, pixel shift,
    halo, glow, then the card chrome."""
    manager = two_displays
    unit = manager.displays[0]
    seen: list[str] = []
    auxiliary = unit.runtime.auxiliary_controller
    monkeypatch.setattr(auxiliary, "set_dimming", lambda *a: seen.append("dimming") or True)
    monkeypatch.setattr(auxiliary, "configure_pixel_shift", lambda *a: seen.append("pixel_shift") or True)
    monkeypatch.setattr(auxiliary, "set_halo_shape", lambda *a: seen.append("halo") or True)
    monkeypatch.setattr(unit.runtime.input_controller, "configure_widget_glow", lambda **k: seen.append("glow") or True)
    monkeypatch.setattr(manager, "_apply_quick_card_chrome", lambda u: seen.append("chrome") or [])
    manager._configure_quick_auxiliary(unit)
    assert seen == ["dimming", "pixel_shift", "halo", "glow", "chrome"]      # `git show main:engine/display_manager.py`


# --- the Visualizer: activation, completion, overlays ----------------------------------------------------------------------

def _owner(mode_id: str, requests: list):
    def request_preset_change(mode, **kwargs):
        requests.append((mode, kwargs))
        return True
    return SimpleNamespace(is_retired=False, controller=SimpleNamespace(mode_id=mode_id),
                           request_preset_change=request_preset_change)


def _two_modes():
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    first, second = iter_all_visualizer_mode_descriptors()[:2]
    mine, theirs = f"{first.setting_prefixes[0]}synth", f"{second.setting_prefixes[0]}synth"
    if live.visualizer_leaf_belongs_to_mode(theirs, first.mode_id):
        pytest.skip("the first two modes share a prefix")
    return first.mode_id, mine, theirs


def test_the_ordinary_completion_runs_the_shared_work_and_announces_to_a_takeover(two_displays, monkeypatch):
    """The ordinary preset completion's shared helpers run for real; only what they reach (menus, envelope, overlay
    announce, the coordinator) is recorded. (The Settings close's same-mode activation and its own completion are gone:
    the close renews the Visualizer instead.)"""
    manager = two_displays
    seen: list[str] = []
    monkeypatch.setattr(manager, "_refresh_all_quick_context_menus", lambda: seen.append("menus"))
    monkeypatch.setattr(manager, "_refresh_quick_visualizer_edit_content_envelope", lambda: seen.append("envelope"))
    monkeypatch.setattr(manager, "_announce_expanded_overlay_preset", lambda: seen.append("announce"))
    manager._expanded_display_coordinator = SimpleNamespace(mode_activated=lambda: seen.append("mode_activated"))
    mode, _mine, _theirs = _two_modes()
    owner = _owner(mode, [])
    manager._quick_visualizer_owner = owner
    target = SimpleNamespace(mode=mode, visualizer_config={"mode": mode}, custom_presets={}, source_index=0,
                             target_index=0, custom_presets_changed=False)
    persisted: list = []
    manager.settings_manager.replace_visualizer_runtime_preset_state = lambda config, presets: persisted.append(config)
    manager._quick_view_orbit_pending = ("x", {"a": 1.0})
    manager._complete_quick_visualizer_preset_change(mode, expected_owner=owner, target=target)
    assert len(persisted) == 1 and manager._quick_view_orbit_pending is None
    assert seen == ["menus", "envelope", "announce", "mode_activated"]


def test_the_overlays_apply_publishes_every_option_not_only_the_display_style(two_displays, settings_manager):
    """`fullscreen_overlays` reaches the scene through `_publish_expanded_overlays`: the scene's overlay config equals
    the one resolved from the store (what a takeover's creation publishes), and the owner hears the style too."""
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config
    manager = two_displays
    heard: list = []
    manager._quick_visualizer_owner = SimpleNamespace(
        is_retired=False, controller=SimpleNamespace(mode_id=_two_modes()[0]),
        set_expanded_display_style=lambda style: heard.append(style) or True)
    manager._quick_visualizer_unit = manager.displays[0]
    size = int(require_canonical_default("widgets.spotify_visualizer.fullscreen_overlays.font_size"))
    settings_manager.set("widgets.spotify_visualizer.fullscreen_overlays.font_size", size + 6)
    scene = manager.displays[0].runtime.scene_controller
    before = dict(scene._visualizer_overlay_config)
    manager.apply_live_expanded_overlays()
    expected = resolve_expanded_overlay_config(settings_manager.get("widgets.spotify_visualizer"))
    assert dict(scene._visualizer_overlay_config) == dict(expected)
    assert dict(scene._visualizer_overlay_config) != before                   # the option, not only the style, moved
    assert heard                                                              # and the style refresh ran with it
    manager._quick_visualizer_owner = None
    manager._quick_visualizer_unit = None


def test_the_routes_overlay_publish_runs_only_when_the_shared_slice_changed(two_displays, settings_manager):
    """Settings proposal 2 step 3: ``apply_live_expanded_overlays(unless_unchanged=True)`` (the engine's settings route)
    publishes nothing after a write that changed only a mode's own slice, and publishes after a write to what the
    overlays read; without ``unless_unchanged`` (the Settings close, a takeover) it always publishes. Values are moved
    from whatever they hold."""
    from core.settings.stored_values import SlicedSection

    manager = two_displays
    manager._quick_visualizer_owner = SimpleNamespace(
        is_retired=False, controller=SimpleNamespace(mode_id=_two_modes()[0]),
        set_expanded_display_style=lambda _style: True)
    manager._quick_visualizer_unit = manager.displays[0]
    published: list = []
    real = manager._publish_expanded_overlays
    manager._publish_expanded_overlays = lambda: published.append(1) or real()
    try:
        manager.apply_live_expanded_overlays()
        assert published == [1]

        section = settings_manager.peek_store_key("widgets.spotify_visualizer")
        assert isinstance(section, SlicedSection)
        mode_key, value = next((key, value) for values in section.slices.values() if values is not section.slices["shared"]
                               for key, value in values.items() if type(value) is bool)
        settings_manager.set(f"widgets.spotify_visualizer.{mode_key}", not value)
        manager.apply_live_expanded_overlays(unless_unchanged=True)
        assert published == [1], "a mode slice write published the overlays"

        manager.apply_live_expanded_overlays()
        assert published == [1, 1], "the unconditional publish was skipped"

        size = settings_manager.get("widgets.spotify_visualizer.fullscreen_overlays.font_size")
        settings_manager.set("widgets.spotify_visualizer.fullscreen_overlays.font_size", int(size) + 2)
        manager.apply_live_expanded_overlays(unless_unchanged=True)
        assert published == [1, 1, 1], "an overlay write did not publish"
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


def test_every_input_the_overlays_publish_is_in_the_shared_slice():
    """The skip above holds only while the overlays read nothing from a mode's slice: their options, the mode, each
    mode's preset index and the preset references are all shared keys."""
    from core.settings.visualizer_mode_registry import VISUALIZER_MODE_IDS, visualizer_setting_slice
    from widgets.spotify_visualizer.expanded_overlays import active_preset_display_name_keys

    for mode_id in VISUALIZER_MODE_IDS:
        for key in ("fullscreen_overlays", *active_preset_display_name_keys(mode_id)):
            assert visualizer_setting_slice(key) is None, (mode_id, key)
