"""Window Motion's settings (Spec.md "Window Motion", plan step 7 rung 1): keys, repair and the Display tab's group.

Behaviour only: defaults come from the canonical literal (never a named value), and the round trip writes values the
test derives from those defaults.
"""
from __future__ import annotations

import pytest

from core.settings.default_contract import require_canonical_default
from core.settings.window_motion import (
    FADE_KEY, SLIDE_EDGES, SLIDE_FROM_KEY, SLIDE_KEY, WINDOW_MOTION_KEYS, read_window_motion, resolve_slide_from,
)

EDGES = [value for value, _label in SLIDE_EDGES]


def test_the_keys_default_from_the_canonical_literal(settings_manager):
    motion = read_window_motion(settings_manager)
    assert motion.fade == require_canonical_default(FADE_KEY)
    assert motion.slide == require_canonical_default(SLIDE_KEY)
    assert motion.slide_from == require_canonical_default(SLIDE_FROM_KEY)
    assert isinstance(motion.fade, bool) and isinstance(motion.slide, bool)
    assert motion.slide_from in EDGES                              # the literal is one of the offered edges
    for key in WINDOW_MOTION_KEYS:
        assert settings_manager.get(key) == require_canonical_default(key)


@pytest.mark.parametrize("stored", ["sideways", "", None, 3, ["top"]])
def test_an_unusable_edge_reads_as_the_canonical_default(settings_manager, stored):
    settings_manager.set(SLIDE_FROM_KEY, stored)
    assert read_window_motion(settings_manager).slide_from == require_canonical_default(SLIDE_FROM_KEY)
    assert resolve_slide_from(stored) == require_canonical_default(SLIDE_FROM_KEY)


def test_every_offered_edge_is_kept_in_any_case(settings_manager):
    for edge in EDGES:
        settings_manager.set(SLIDE_FROM_KEY, edge.upper())
        assert read_window_motion(settings_manager).slide_from == edge


@pytest.mark.parametrize("key", [FADE_KEY, SLIDE_KEY])
def test_a_non_boolean_flag_reads_as_the_canonical_default(settings_manager, key):
    settings_manager.set(key, "maybe")
    motion = read_window_motion(settings_manager)
    value = motion.fade if key == FADE_KEY else motion.slide
    assert value == require_canonical_default(key)
    settings_manager.set(key, not require_canonical_default(key))
    motion = read_window_motion(settings_manager)
    assert (motion.fade if key == FADE_KEY else motion.slide) == (not require_canonical_default(key))


def test_the_keys_are_user_settings_for_revert_changes():
    from engine.settings_session_revert import changed_setting_count
    for key in WINDOW_MOTION_KEYS:
        start = require_canonical_default(key)
        changed = (not start) if isinstance(start, bool) else next(e for e in EDGES if e != start)
        assert changed_setting_count({key: start}, lambda _k, v=changed: v) == 1, key
        assert changed_setting_count({key: start}, lambda _k, v=start: v) == 0, key
    # control: a view-state ui leaf is not counted
    assert changed_setting_count({"ui.last_tab_key": "display"}, lambda _k: "sources") == 0


def _tab(settings_manager):
    from ui.tabs.display_tab import DisplayTab
    return DisplayTab(settings_manager)


def test_the_group_loads_and_saves_in_a_round_trip(qt_app, settings_manager):
    fade, slide, edge = (require_canonical_default(k) for k in WINDOW_MOTION_KEYS)
    tab = _tab(settings_manager)
    try:
        assert tab.window_motion_fade_check.isChecked() == fade
        assert tab.window_motion_slide_check.isChecked() == slide
        assert tab.window_motion_edge_combo.currentData() == edge
        assert tab.window_motion_fade_check.property("circleIndicator") is True
        assert tab.window_motion_slide_check.property("circleIndicator") is True
        other_edge = next(e for e in EDGES if e != edge)
        tab.window_motion_fade_check.setChecked(not fade)            # each user edit saves
        tab.window_motion_edge_combo.setCurrentIndex(tab.window_motion_edge_combo.findData(other_edge))
        tab.window_motion_slide_check.setChecked(not slide)
        motion = read_window_motion(settings_manager)
        assert (motion.fade, motion.slide, motion.slide_from) == (not fade, not slide, other_edge)
    finally:
        tab.deleteLater()
    reloaded = _tab(settings_manager)                                 # a new tab shows what was stored
    try:
        assert reloaded.window_motion_fade_check.isChecked() == (not fade)
        assert reloaded.window_motion_slide_check.isChecked() == (not slide)
        assert reloaded.window_motion_edge_combo.currentData() == other_edge
    finally:
        reloaded.deleteLater()


def test_loading_writes_nothing_and_repairs_an_unusable_edge_on_screen_only(qt_app, settings_manager):
    settings_manager.set(SLIDE_FROM_KEY, "sideways")
    tab = _tab(settings_manager)
    try:
        assert tab.window_motion_edge_combo.currentData() == require_canonical_default(SLIDE_FROM_KEY)
        assert settings_manager.get(SLIDE_FROM_KEY) == "sideways"      # loading never writes
    finally:
        tab.deleteLater()


def test_the_edge_combo_is_enabled_only_while_the_slide_is_on(qt_app, settings_manager):
    tab = _tab(settings_manager)
    try:
        for on in (True, False, True):
            tab.window_motion_slide_check.setChecked(on)
            assert tab.window_motion_edge_combo.isEnabled() is on
        settings_manager.set(SLIDE_KEY, False)
        tab.load_from_settings()
        assert tab.window_motion_edge_combo.isEnabled() is False
    finally:
        tab.deleteLater()


def test_the_group_sits_on_the_interaction_page(qt_app, settings_manager):
    from PySide6.QtWidgets import QGroupBox
    tab = _tab(settings_manager)
    try:
        page = tab._section_pages[tab._section_keys.index("interaction")]
        titles = [box.title() for box in page.findChildren(QGroupBox)]
        assert titles.index("Interaction") < titles.index("Window Motion")
        for key, other in enumerate(tab._section_pages):
            if other is not page:
                assert "Window Motion" not in [b.title() for b in other.findChildren(QGroupBox)]
    finally:
        tab.deleteLater()


@pytest.mark.parametrize("windows", [True, False])
def test_the_slide_rows_are_offered_on_windows_only_and_keep_their_values(qt_app, settings_manager, monkeypatch,
                                                                          windows):
    from core import platform_paths
    monkeypatch.setattr(platform_paths, "IS_WINDOWS", windows)
    slide = not require_canonical_default(SLIDE_KEY)
    edge = next(e for e in EDGES if e != require_canonical_default(SLIDE_FROM_KEY))
    settings_manager.set(SLIDE_KEY, slide)
    settings_manager.set(SLIDE_FROM_KEY, edge)
    tab = _tab(settings_manager)
    try:
        tab.load_from_settings()
        box = tab.window_motion_fade_check.parentWidget()
        for control in (tab.window_motion_slide_check, tab.window_motion_edge_combo):
            assert control.isVisibleTo(box) is windows
        assert tab.window_motion_fade_check.isVisibleTo(box)                     # the fade is offered everywhere
        tab.window_motion_fade_check.setChecked(not tab.window_motion_fade_check.isChecked())   # a save runs
        assert settings_manager.get(SLIDE_KEY) == slide and settings_manager.get(SLIDE_FROM_KEY) == edge
    finally:
        tab.deleteLater()
