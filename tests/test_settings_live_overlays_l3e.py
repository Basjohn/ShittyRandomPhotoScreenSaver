"""L3-e: a Settings session that changes the Fullscreen overlays (``widgets.spotify_visualizer.fullscreen_overlays``)
keeps the running generation and presents the stored overlays at the close.

The whole map is one leaf of the Visualizer section (the Visualizers tab writes it whole, ``fullscreen_overlays =
self._fullscreen_page.values()``), classified ``VISUALIZER_HUD``: held while the dialog parks the Visualizer, published at
the kept close after the unpark through ``DisplayManager._publish_expanded_overlays``, the route a fresh takeover's
creation uses. Two gates, each with a negative control:

* the REAL Visualizers tab (a never-shown SettingsDialog over the real store): an overlay edit made through its own page
  classifies as the Visualizer HUD group alone and keeps the generation;
* the REAL owner class (``QuickDisplayVisualizerOwner`` with only its rendering edges stubbed, as the L3-d tests build it)
  on the real display manager: after the kept close its display style is the one a fresh start resolves from the store,
  its style fade starts only after the unpark, and the scene holds the overlay config a fresh start publishes.

Expectations come from the store and the resolvers a fresh start uses, never pinned values.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from engine import settings_live_apply as live
from engine import settings_session as s
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_live_mode_switch_l3d import _real_owner
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

_SECTION = "widgets.spotify_visualizer"
_OVERLAYS = f"{_SECTION}.fullscreen_overlays"


# --- gate 1: the real Visualizers tab's overlay edit is the Visualizer HUD group alone ----------------------------------

@pytest.fixture
def dialog_rig(monkeypatch, settings_manager, tmp_path):
    """The L2-d rig: the real SettingsDialog (never shown) over the real store on a temporary profile."""
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from tests.test_settings_session_l2d_revert import _never_shown_dialog_class
    from tests.test_settings_session_state_machine import _Rig

    QApplication.instance() or QApplication([])
    built = _Rig(monkeypatch)
    settings_manager.set("sources.folders", [str(tmp_path)])
    built.engine.settings_manager = settings_manager
    built.manager = settings_manager
    built.dialog_cls = _never_shown_dialog_class()
    yield built
    if built.dialog is not None:
        built.dialog._closing = True
        built.dialog.deleteLater()
    QCoreApplication.processEvents()
    settings_manager.flush(timeout=5.0)


def _tab_overlay_edit(dialog_rig):
    """Move the display style, the font size and the seek bar through the tab's own Fullscreen page, then flush."""
    dialog_rig.open()
    tab = dialog_rig.dialog._get_tab_instance("visualizers")
    page = tab._fullscreen_page
    page.display_style.setCurrentIndex((page.display_style.currentIndex() + 1) % page.display_style.count())
    page.font_size.setValue(page.font_size.value() + 1)
    page.now_playing_seek_bar.setChecked(not page.now_playing_seek_bar.isChecked())
    tab.flush_pending_changes()
    session = dialog_rig.engine._settings_session
    # The rig opens the session before the dialog activates its themes; the real route reads the begin state from the
    # store the dialog opened over. Read it again so only the tab's edit is net.
    session.read_begin_state()
    return session


def test_a_real_tab_overlay_edit_is_the_visualizer_hud_group_alone(dialog_rig):
    session = _tab_overlay_edit(dialog_rig)
    _rebuild, sources_changed, reasons = s.decide_close(dialog_rig.engine, session)
    # The net key is the close's one reason; the plan turns it into the in-place apply (``_after_dialog_destroyed``).
    assert (sources_changed, reasons) == (False, [_SECTION])
    assert session.live_plan is not None and session.live_plan.groups == frozenset({live.VISUALIZER_HUD})
    assert session.live_plan.keys == (_SECTION,)


def test_negative_control_without_the_overlays_entry_the_tab_edit_rebuilds(dialog_rig, monkeypatch):
    rules = {k: v for k, v in live.APPEARANCE_TABLE[_SECTION].items() if k != "fullscreen_overlays"}
    monkeypatch.setitem(live.APPEARANCE_TABLE, _SECTION, rules)
    session = _tab_overlay_edit(dialog_rig)
    rebuild, _sources, _reasons = s.decide_close(dialog_rig.engine, session)
    assert rebuild and session.live_plan is None and "fullscreen_overlays" in session.live_refusal


# --- gate 2: the real owner ends in the style a fresh start resolves, and fades only after the unpark ------------------

def _styled_owner(manager, mode: str, style: str):
    """``_real_owner`` drawn display-wide in ``style``, its parking state and presentation route recorded."""
    owner = _real_owner(manager, mode)
    owner._park_reasons = frozenset()
    owner._display_power_on = True
    owner._recovery_stage = None
    owner._expanded_display = True
    owner._takeover = None
    owner._expanded_display_style = style
    owner.routes = []
    owner._sync = SimpleNamespace(
        set_presentation_route=lambda *_route: owner.routes.append(frozenset(owner._park_reasons)))
    return owner


def _other_style(current: str) -> str:
    from core.settings.fullscreen_overlays import DISPLAY_STYLES, normalize_display_style

    current = normalize_display_style(current)
    return next(style for style in DISPLAY_STYLES if style != current)


def _overlay_session(rig, manager):
    """Open, move the stored display style and font size, deliver the edits, close. Returns the owner and the styles."""
    from core.settings.fullscreen_overlays import resolve_display_style

    rig.manager.set(f"{_SECTION}.enabled", True)
    start = resolve_display_style(rig.manager.get(_OVERLAYS))
    owner = _styled_owner(manager, str(rig.manager.get(f"{_SECTION}.mode")), start)
    manager._quick_visualizer_owner = owner
    manager._quick_visualizer_unit = manager.displays[0]
    rig.open()
    assert owner.park_reasons
    overlays = dict(rig.manager.get(_OVERLAYS))
    target = _other_style(start)
    rig.manager.set(_OVERLAYS, {**overlays, "display_style": target, "font_size": int(overlays["font_size"]) + 3})
    _deliver()
    assert owner.expanded_display_style == start and owner.routes == []     # held while parked
    _close(rig)
    return owner, start, target


def _fresh_start_overlays(rig):
    """What a fresh start's takeover creation publishes from this store (``_publish_expanded_overlays``' resolvers)."""
    from core.settings.fullscreen_overlays import resolve_display_style
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    section = rig.manager.get_widgets_map()["spotify_visualizer"]
    return resolve_display_style(section.get("fullscreen_overlays")), resolve_expanded_overlay_config(section)


def test_the_real_owner_ends_in_the_style_a_fresh_start_resolves_after_the_unpark(real_rig):  # noqa: F811
    rig, manager = real_rig
    try:
        owner, start, target = _overlay_session(rig, manager)
        assert rig.stops == [] and rig.engine.display_manager is manager and manager._quick_visualizer_owner is owner
        fresh_style, fresh_config = _fresh_start_overlays(rig)
        assert owner.expanded_display_style == fresh_style == target
        assert owner._takeover is not None and (owner._takeover.source_style, owner._takeover.target_style) == (
            start, target)                                                   # the in-place fade-through
        assert owner.routes == [frozenset()]                                 # begun once, unparked
        scene = manager.displays[0].runtime.scene_controller
        assert dict(scene._visualizer_overlay_config) == dict(fresh_config)
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


def test_negative_control_without_the_overlays_apply_the_owner_keeps_the_old_style(real_rig, monkeypatch):  # noqa: F811
    rig, manager = real_rig
    monkeypatch.setattr(manager, "apply_live_expanded_overlays", lambda: None)
    try:
        owner, start, target = _overlay_session(rig, manager)
        assert rig.stops == []
        fresh_style, _config = _fresh_start_overlays(rig)
        assert owner.expanded_display_style == start != fresh_style          # the store names another: the ruling broken
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


def test_negative_control_an_overlays_apply_before_the_unpark_fades_a_parked_owner(real_rig, monkeypatch):  # noqa: F811
    rig, manager = real_rig
    real_apply = live.apply_live_appearance

    def early(manager_, plan, resume):
        if live.VISUALIZER_HUD in plan.groups:
            manager_.apply_live_expanded_overlays()
        return real_apply(manager_, plan, resume)

    monkeypatch.setattr(live, "apply_live_appearance", early)
    try:
        owner, _start, _target = _overlay_session(rig, manager)
        assert owner.routes and owner.routes[0] != frozenset()               # the fade began on a parked owner
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None


@pytest.mark.parametrize("key", [_OVERLAYS, _SECTION, "widgets"])
def test_direct_overlay_event_publishes_all_options_without_a_session(real_rig, key):
    from engine.screensaver_engine import ScreensaverEngine

    rig, manager = real_rig
    try:
        owner = _styled_owner(manager, str(rig.manager.get(f"{_SECTION}.mode")),
                              _fresh_start_overlays(rig)[0])
        manager._quick_visualizer_owner = owner
        manager._quick_visualizer_unit = manager.displays[0]
        overlays = dict(rig.manager.get(_OVERLAYS))
        rig.manager.set(_OVERLAYS, {**overlays, "font_size": int(overlays["font_size"]) + 3})
        ScreensaverEngine._on_settings_changed(rig.engine, SimpleNamespace(data={"key": key}))
        scene = manager.displays[0].runtime.scene_controller
        assert dict(scene._visualizer_overlay_config) == dict(_fresh_start_overlays(rig)[1])
    finally:
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None
