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
from tests.test_settings_live_mode_switch_l3d import _real_owner, rrig  # noqa: F401  (fixture)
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

    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    prior_themes = get_active_settings_theme(), get_active_widget_theme()      # the real dialog activates its own
    from ui import settings_theme_catalog as settings_catalog, widget_theme_catalog as widget_catalog

    # The real dialog replaces the process's theme catalogues; restored with the test (monkeypatch undoes the names).
    monkeypatch.setattr(settings_catalog, "_current_settings_theme_catalog", settings_catalog.get_current_settings_theme_catalog())
    monkeypatch.setattr(widget_catalog, "_current_widget_theme_catalog", widget_catalog.get_current_widget_theme_catalog())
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
    set_active_settings_theme(prior_themes[0])
    set_active_widget_theme(prior_themes[1])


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


def _overlay_session(m):
    """Open, move the stored display style and font size, deliver the edits, close. Returns the start and target styles."""
    from core.settings.fullscreen_overlays import resolve_display_style

    start = resolve_display_style(m.rig.manager.get(_OVERLAYS))
    m.rig.open()
    overlays = dict(m.rig.manager.get(_OVERLAYS))
    target = _other_style(start)
    m.rig.manager.set(_OVERLAYS, {**overlays, "display_style": target, "font_size": int(overlays["font_size"]) + 3})
    _deliver()
    # Released at the open (Pause_Controls_and_Hidden_Work.md decision 2, 14 Dec): no owner while the session holds.
    assert m.manager._quick_visualizer_owner is None and m.owner.is_retired
    _close(m.rig)
    return start, target


def _fresh_start_overlays(rig):
    """What a fresh start's takeover creation publishes from this store (``_publish_expanded_overlays``' resolvers)."""
    from core.settings.fullscreen_overlays import resolve_display_style
    from widgets.spotify_visualizer.expanded_overlays import resolve_expanded_overlay_config

    section = rig.manager.get_widgets_map()["spotify_visualizer"]
    return resolve_display_style(section.get("fullscreen_overlays")), resolve_expanded_overlay_config(section)


def test_the_close_admits_a_fresh_owner_that_ends_in_the_style_a_fresh_start_resolves_after_the_unpark(rrig):
    """The close is a renewal: no in-place style fade-through on the running owner; the fresh owner is handed the stored
    style, after the unpark, and the scene holds the overlay config a fresh start publishes."""
    m = rrig
    styled_at_start = len(m.owner.styles or [])
    _start, target = _overlay_session(m)
    new = m.manager._quick_visualizer_owner
    assert m.rig.stops == [] and m.rig.engine.display_manager is m.manager and new is not m.owner and m.owner.is_retired
    fresh_style, fresh_config = _fresh_start_overlays(m.rig)
    assert fresh_style == target
    assert new.styles and new.styles[-1] == (fresh_style, False)             # the stored style, to an unparked owner
    scene = m.manager.displays[0].runtime.scene_controller
    assert dict(scene._visualizer_overlay_config) == dict(fresh_config)
    assert len(m.owner.styles or []) == styled_at_start                      # the retired owner is never styled


def test_negative_control_without_any_overlays_publish_the_scene_keeps_the_old_config_and_the_owner_no_style(rrig, monkeypatch):
    """The renewal's admission and the close's overlays step both publish through ``_publish_expanded_overlays``; with
    that route gone the scene keeps the old overlay config and the fresh owner is never handed the stored style."""
    m = rrig
    monkeypatch.setattr(type(m.manager), "_publish_expanded_overlays", lambda self: None)
    _start, _target = _overlay_session(m)
    assert m.rig.stops == []
    new = m.manager._quick_visualizer_owner
    _style, fresh_config = _fresh_start_overlays(m.rig)
    scene = m.manager.displays[0].runtime.scene_controller
    assert dict(scene._visualizer_overlay_config) != dict(fresh_config)
    assert not new.styles


def test_negative_control_without_the_release_an_overlays_publish_before_the_unpark_styles_a_parked_owner(
        rrig, monkeypatch):
    """Before decision 2 an owner was parked through the session and the renewal admitted one born parked, so a
    publish moved before the unpark styled a parked owner. The release made that unreachable (no owner exists before
    the unpark); with the release and the paused refusal gone (``_visualizer_held_reason``) it is seen again."""
    m = rrig
    manager_type = type(m.manager)
    real_renew = manager_type.renew_live_presentation

    def early(manager_):
        admitted = real_renew(manager_)
        manager_._publish_expanded_overlays()                                # before the close's unpark
        return admitted

    monkeypatch.setattr(manager_type, "_visualizer_held_reason", lambda self: None)
    monkeypatch.setattr(manager_type, "renew_live_presentation", early)
    m.rig.open()
    overlays = dict(m.rig.manager.get(_OVERLAYS))
    m.rig.manager.set(_OVERLAYS, {**overlays, "font_size": int(overlays["font_size"]) + 3})
    _deliver()
    _close(m.rig)
    new = m.manager._quick_visualizer_owner
    assert new is not m.owner and new.styles and new.styles[0][1] is True    # the style reached a parked owner


def test_with_the_release_an_overlays_publish_before_the_unpark_styles_nothing(rrig, monkeypatch):
    """The same early publish under decision 2: no owner exists before the unpark, so it styles nothing, and the
    fresh owner is only ever styled unparked."""
    m = rrig
    real_renew = type(m.manager).renew_live_presentation

    def early(manager_):
        admitted = real_renew(manager_)
        manager_._publish_expanded_overlays()                                # before the close's unpark
        return admitted

    monkeypatch.setattr(type(m.manager), "renew_live_presentation", early)
    _overlay_session(m)
    new = m.manager._quick_visualizer_owner
    assert new is not m.owner and new.styles and all(parked is False for _style, parked in new.styles)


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
