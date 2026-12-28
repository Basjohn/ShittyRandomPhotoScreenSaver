"""Expanded Visualizer M3b: Visualizers → Fullscreen Mode, on the real SettingsDialog (never shown).

Operator, 8 Nov: "These settings should all go into a new pill in Visualizers "Fullscreen Mode". Have it as the tab
first after Setup." The bars are structural (position, persistence, buckets), never wording or authored values: the
pill sits right after Setup and before every mode pill; each control writes the one canonical value
``widgets.spotify_visualizer.fullscreen_overlays`` (and nothing it does not show, such as Fullscreen Edit's placement);
a reload shows what is stored; its buckets start closed with one open at a time; the page is the remembered
editing path that Settings reopens on. Every value written is test-owned or derived from the canonical default.
"""
from __future__ import annotations

from copy import deepcopy

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QCheckBox, QSlider, QToolButton

from core.settings.capability_activation import set_widget_family_activated
from core.settings.default_contract import require_canonical_default
from core.settings.fullscreen_overlays import (
    CHILD_GEOMETRY_KEY,
    CORNERS,
    CUSTOM_POSITION_KEY,
    FULLSCREEN_OVERLAYS_KEY,
    OVERLAY_IDS,
    PLACEMENT_KEYS,
    canonical_fullscreen_overlays,
    normalize_fullscreen_overlays,
    rebase_offset_for_corner,
)
from rendering.widget_descriptors import CUSTOM_POSITION_OPTION_LABEL
from core.settings.settings_manager import SettingsManager
from core.settings.visualizer_mode_registry import build_visualizer_mode_activation, iter_visualizer_mode_descriptors
from core.settings.stored_values import thaw

pytestmark = pytest.mark.qt


@pytest.fixture
def manager(tmp_path, monkeypatch):
    from ui.styled_popup import StyledPopup

    monkeypatch.setattr(StyledPopup, "exec", lambda popup: 0)
    QApplication.instance() or QApplication([])
    manager = SettingsManager(application="fullscreen_pill", storage_base_dir=tmp_path)
    modes = [d.mode_id for d in iter_visualizer_mode_descriptors()]
    config = deepcopy(require_canonical_default("widgets.spotify_visualizer"))
    config.update({"enabled": True, "visualizers_enabled": True, "mode": modes[0],
                   "mode_activation": build_visualizer_mode_activation(modes)})
    widgets = thaw(manager.get("widgets", {}))
    widgets["spotify_visualizer"] = config
    for family in ("media", "visualizers"):
        widgets = set_widget_family_activated(widgets, family, True)
    manager.set("widgets", widgets)
    manager.set("sources.folders", [str(tmp_path)])
    yield manager
    assert manager.flush(timeout=5.0)


def _dialog(manager):
    from ui.settings_dialog import SettingsDialog

    dialog = SettingsDialog(manager)
    QCoreApplication.processEvents()
    dialog._switch_tab(dialog._tab_index_for_key("visualizers"))
    QCoreApplication.processEvents()
    return dialog, dialog.visualizers_tab


def _destroy(dialog):
    dialog.close()
    QCoreApplication.processEvents()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


def _stored(manager) -> dict:
    return manager.get(FULLSCREEN_OVERLAYS_KEY)


def _flush(tab) -> None:
    tab.flush_pending_changes()
    QCoreApplication.processEvents()


def test_the_pill_is_first_after_setup_and_before_every_mode_pill(manager):
    dialog, tab = _dialog(manager)
    flow = tab._nav_flow.layout()                     # the pills' one ordered row (it wraps on narrow pages)
    pills = [flow.itemAt(index).widget() for index in range(flow.count())]
    assert pills[0] is tab._setup_pill and pills[1] is tab._fullscreen_pill
    assert set(pills[2:]) == set(tab._mode_pills.values())
    assert tab._fullscreen_pill in tab._nav_group.buttons() and tab._fullscreen_pill.isCheckable()
    pages = tab._page_stack.layout()
    stack = [pages.itemAt(index).widget() for index in range(pages.count())]
    assert stack.index(tab._setup_page) < stack.index(tab._fullscreen_page) < stack.index(tab._mode_page)
    tab._fullscreen_pill.click()
    assert tab._page_stack.currentWidget() is tab._fullscreen_page and tab._fullscreen_pill.isChecked()
    _destroy(dialog)


def test_every_control_writes_the_one_canonical_value_and_keeps_what_it_does_not_show(manager):
    canonical = canonical_fullscreen_overlays()
    # Fullscreen Edit's placement (M3c) is stored but not shown here: a test-owned value it must keep, except that
    # a new Corner rebases the offset by the one owner's rule.
    seeded = deepcopy(canonical)
    for overlay in OVERLAY_IDS:
        seeded[overlay].update(offset_x=0.125, offset_y=-0.25, scale=1.25)
    seeded["now_playing"]["child_geometry"] = {"artwork": {"width_scale": 1.5, "height_scale": 1.5,
                                                           "x_offset": 0.0, "y_offset": 0.0}}
    manager.set(FULLSCREEN_OVERLAYS_KEY, seeded)
    dialog, tab = _dialog(manager)
    page = tab._fullscreen_page
    tab._fullscreen_pill.click()

    checks = {
        (overlay, key): getattr(page, f"{overlay}_{key}")
        for overlay in OVERLAY_IDS
        for key in ("always_show", "card", "border", "media_controls", "seek_bar", "hover_reveal")
        if hasattr(page, f"{overlay}_{key}")
    }
    assert ("system_stats", "hover_reveal") in checks
    assert len(checks) == sum(1 for overlay in OVERLAY_IDS for key, value in canonical[overlay].items()
                              if isinstance(value, bool))
    for (overlay, key), check in checks.items():
        assert check.isChecked() is canonical[overlay][key]
        check.click()
        _flush(tab)
        assert _stored(manager)[overlay][key] is (not canonical[overlay][key]), (overlay, key)
    # Each fill's slider writes its own value and no other one's.
    fills = {(overlay, key): value for overlay in OVERLAY_IDS for key, value in canonical[overlay].items()
             if key.endswith("_fill_opacity_adjust")}
    sliders = {field: page.findChild(QSlider, "fullscreen_{}_{}".format(*field)) for field in fills}
    assert len(sliders) == 3 and all(sliders.values())
    for amount, (field, slider) in enumerate(sliders.items(), start=1):
        slider.setValue(-10 * amount)
        fills[field] = -0.1 * amount
        _flush(tab)
        stored = _stored(manager)
        assert {field: stored[field[0]][field[1]] for field in fills} == pytest.approx(fills)
    page.font_size.setValue(page.font_size.value() + 1)
    _flush(tab)
    assert _stored(manager)["font_size"] == canonical["font_size"] + 1
    # Nothing the page does not show was touched: every save kept Fullscreen Edit's placement (1D.12 A2: saving
    # while CUSTOM is shown never wipes it).
    stored = _stored(manager)
    assert stored["font_family"] == canonical["font_family"]
    normal = normalize_fullscreen_overlays(seeded)
    for overlay in OVERLAY_IDS:
        assert {key: stored[overlay][key] for key in PLACEMENT_KEYS[overlay]} == {
            key: normal[overlay][key] for key in PLACEMENT_KEYS[overlay]}, overlay
    # Each moved overlay reads CUSTOM; a corner chosen from it returns only the position to the corner.
    for overlay, combo in _corners(page).items():
        assert [combo.itemData(index) for index in range(len(CORNERS))] == list(CORNERS)
        assert combo.currentText() == CUSTOM_POSITION_OPTION_LABEL
        other = next(corner for corner in CORNERS if corner != canonical[overlay]["corner"])
        combo.setCurrentIndex(combo.findData(other))
        _flush(tab)
        assert _stored(manager)[overlay]["corner"] == other
        assert combo.currentData() == other
    # Restored (plan 1D.14, checkpoint audit 1 H1): 1D.12 A2 had rewritten this to expect the whole placement
    # cleared, which wiped Fullscreen Edit's size and layout irreversibly. The Corner choice is about position only:
    # the size and the artwork survive a corner change, and only the offset returns to the corner.
    stored = _stored(manager)
    for overlay in OVERLAY_IDS:
        assert (stored[overlay]["offset_x"], stored[overlay]["offset_y"]) == (0.0, 0.0)
        assert stored[overlay]["scale"] == 1.25
    assert stored["now_playing"]["child_geometry"]["artwork"]["width_scale"] == 1.5
    _destroy(dialog)


def _corners(page) -> dict:
    """Every overlay's Corner choice on the page."""
    return {overlay: getattr(page, f"{overlay}_corner") for overlay in OVERLAY_IDS}


def _custom_item(combo):
    index = combo.findText(CUSTOM_POSITION_OPTION_LABEL)
    assert index >= 0
    return index, combo.model().item(index)


_SIZE_MEMBERS = {
    "scale": {"scale": 1.25},
    "extent": {"text_width": 4.0},
    "children": {CHILD_GEOMETRY_KEY: {"artwork": {"width_scale": 1.5, "height_scale": 1.5,
                                                  "x_offset": 0.0, "y_offset": 0.0}}},
}


def _size_and_layout(options: dict, overlay: str) -> dict:
    """The placement members other than the position (the offset): what the Corner choice must never change."""
    return {key: options[key] for key in PLACEMENT_KEYS[overlay] if key not in ("offset_x", "offset_y")}


def _seed_moved(canonical: dict, overlay: str) -> dict:
    """A test-owned Fullscreen Edit placement: moved inward from the overlay's corner and sized on every member."""
    seeded = deepcopy(canonical)
    corner = canonical[overlay]["corner"]
    seeded[overlay].update(offset_x=0.125 if corner.endswith("_left") else -0.125,
                           offset_y=0.0625 if corner.startswith("top_") else -0.0625)
    for member, values in _SIZE_MEMBERS.items():
        if member != "children" or CHILD_GEOMETRY_KEY in PLACEMENT_KEYS[overlay]:
            seeded[overlay].update(deepcopy(values))
    return seeded


@pytest.mark.parametrize("overlay", OVERLAY_IDS)
@pytest.mark.parametrize("pick", ["same_corner", "other_corner"])
def test_a_corner_keeps_size_and_layout_and_custom_restores_the_moved_position(manager, overlay, pick):
    """1D.14 (checkpoint audit 1 H1): a corner chosen from CUSTOM returns only the position to the corner, keeps the
    scale, the extents and the child layout, and keeps the moved position so that CUSTOM restores it."""
    canonical = canonical_fullscreen_overlays()
    seeded = _seed_moved(canonical, overlay)
    manager.set(FULLSCREEN_OVERLAYS_KEY, seeded)
    normal = normalize_fullscreen_overlays(seeded)
    dialog, tab = _dialog(manager)
    try:
        page = tab._fullscreen_page
        tab._fullscreen_pill.click()
        combo = _corners(page)[overlay]
        other_combo = page.now_playing_corner if overlay == "preset" else page.preset_corner
        index, item = _custom_item(combo)
        assert combo.currentIndex() == index and item.isEnabled()
        # The other overlay was never moved: CUSTOM is offered there but disabled, its corner shown.
        other_index, other_item = _custom_item(other_combo)
        assert other_combo.currentIndex() != other_index and not other_item.isEnabled()

        corner = seeded[overlay]["corner"] if pick == "same_corner" else next(
            c for c in CORNERS if c != seeded[overlay]["corner"])
        combo.setCurrentIndex(combo.findData(corner))
        _flush(tab)
        stored = _stored(manager)[overlay]
        assert stored["corner"] == corner
        assert (stored["offset_x"], stored["offset_y"]) == (0.0, 0.0)
        assert _size_and_layout(stored, overlay) == _size_and_layout(normal[overlay], overlay)
        # Every option the Corner choice does not own is unchanged.
        owned = {"corner", "offset_x", "offset_y", CUSTOM_POSITION_KEY}
        assert {k: v for k, v in stored.items() if k not in owned} == {
            k: v for k, v in normal[overlay].items() if k not in owned}
        # CUSTOM stays enabled (the moved position is kept), as for ordinary widgets; a reload shows the same.
        assert combo.currentData() == corner and item.isEnabled()
        tab.load_from_settings()
        index, item = _custom_item(combo)
        assert combo.currentData() == corner and item.isEnabled()

        # CUSTOM restores the moved position (its corner and offset); the size and layout are still the seeded ones.
        combo.setCurrentIndex(index)
        _flush(tab)
        stored = _stored(manager)[overlay]
        assert {key: stored[key] for key in ("corner", "offset_x", "offset_y")} == {
            key: normal[overlay][key] for key in ("corner", "offset_x", "offset_y")}
        assert _size_and_layout(stored, overlay) == _size_and_layout(normal[overlay], overlay)
        tab.load_from_settings()
        assert combo.currentIndex() == _custom_item(combo)[0]
    finally:
        _destroy(dialog)


@pytest.mark.parametrize("overlay", OVERLAY_IDS)
@pytest.mark.parametrize("member", sorted(_SIZE_MEMBERS))
def test_a_sized_overlay_that_was_not_moved_reads_its_corner(manager, overlay, member):
    """1D.14: "moved" is the position only. Fullscreen Edit's size and layout members alone never read CUSTOM, and a
    corner chosen then keeps them."""
    if member == "children" and CHILD_GEOMETRY_KEY not in PLACEMENT_KEYS[overlay]:
        pytest.skip("only Now Playing has parts")
    canonical = canonical_fullscreen_overlays()
    seeded = deepcopy(canonical)
    seeded[overlay].update(deepcopy(_SIZE_MEMBERS[member]))
    manager.set(FULLSCREEN_OVERLAYS_KEY, seeded)
    normal = normalize_fullscreen_overlays(seeded)
    dialog, tab = _dialog(manager)
    try:
        page = tab._fullscreen_page
        combo = _corners(page)[overlay]
        _index, item = _custom_item(combo)
        assert combo.currentData() == seeded[overlay]["corner"] and not item.isEnabled()
        other = next(c for c in CORNERS if c != seeded[overlay]["corner"])
        combo.setCurrentIndex(combo.findData(other))
        _flush(tab)
        stored = _stored(manager)[overlay]
        assert stored["corner"] == other
        assert _size_and_layout(stored, overlay) == _size_and_layout(normal[overlay], overlay)
        assert stored[CUSTOM_POSITION_KEY] == canonical[overlay][CUSTOM_POSITION_KEY]
        assert combo.currentData() == other and not item.isEnabled()
    finally:
        _destroy(dialog)


def test_a_value_stored_before_the_custom_position_loads(manager):
    """1D.14: the new member has a canonical default, so a value stored without it loads (no bridge) and a moved
    overlay in it still reads CUSTOM."""
    canonical = canonical_fullscreen_overlays()
    old = _seed_moved(canonical, "now_playing")
    for overlay in OVERLAY_IDS:
        old[overlay].pop(CUSTOM_POSITION_KEY)
    manager.set(FULLSCREEN_OVERLAYS_KEY, old)
    dialog, tab = _dialog(manager)
    try:
        page = tab._fullscreen_page
        for overlay in OVERLAY_IDS:
            assert page.values()[overlay][CUSTOM_POSITION_KEY] == canonical[overlay][CUSTOM_POSITION_KEY]
        assert page.now_playing_corner.currentIndex() == _custom_item(page.now_playing_corner)[0]
        assert page.preset_corner.currentData() == canonical["preset"]["corner"]
    finally:
        _destroy(dialog)


def test_an_unmoved_overlay_never_offers_custom(manager):
    """Negative control: the canonical placement shows its corner with CUSTOM disabled, and a new corner is just a
    corner (the rebase rule, nothing cleared)."""
    canonical = canonical_fullscreen_overlays()
    dialog, tab = _dialog(manager)
    try:
        page = tab._fullscreen_page
        for overlay, combo in _corners(page).items():
            index, item = _custom_item(combo)
            assert combo.currentData() == canonical[overlay]["corner"] and not item.isEnabled()
            other = next(corner for corner in CORNERS if corner != canonical[overlay]["corner"])
            combo.setCurrentIndex(combo.findData(other))
            _flush(tab)
            expected = rebase_offset_for_corner(canonical[overlay], other)
            assert _stored(manager)[overlay] == expected
            assert combo.currentData() == other and not item.isEnabled()
    finally:
        _destroy(dialog)


def test_a_reload_shows_the_stored_value(manager):
    dialog, tab = _dialog(manager)
    page = tab._fullscreen_page
    flipped = deepcopy(canonical_fullscreen_overlays())
    flipped["preset"]["always_show"] = not flipped["preset"]["always_show"]
    flipped["now_playing"]["corner"] = next(c for c in CORNERS if c != flipped["now_playing"]["corner"])
    manager.set(FULLSCREEN_OVERLAYS_KEY, flipped)
    tab.load_from_settings()
    assert page.preset_always_show.isChecked() is flipped["preset"]["always_show"]
    assert page.now_playing_corner.currentData() == flipped["now_playing"]["corner"]
    assert page.values() == flipped
    # Reset to defaults: the page shows the canonical value again (and saving it writes exactly that).
    manager.reset_to_defaults()
    tab.load_from_settings()
    assert page.values() == canonical_fullscreen_overlays()
    _destroy(dialog)


def test_transport_style_survives_save_reload_and_keeps_edit_placement(manager):
    dialog, tab = _dialog(manager)
    try:
        page = tab._fullscreen_page
        value = canonical_fullscreen_overlays()
        value["now_playing"].update(media_controls=True, media_controls_style="bar", offset_x=0.125,
                                    child_geometry={"metadata": {"x_offset": 0.04}})
        manager.set(FULLSCREEN_OVERLAYS_KEY, value)
        tab.load_from_settings()
        before = deepcopy(page.values())
        assert page.now_playing_controls_style.isEnabled()
        page.now_playing_controls_style.setCurrentIndex(page.now_playing_controls_style.findData("floating"))
        _flush(tab)
        expected = deepcopy(before)
        expected["now_playing"]["media_controls_style"] = "floating"
        assert _stored(manager) == expected
        tab.load_from_settings()
        assert page.now_playing_controls_style.currentData() == "floating"
        assert page.values() == expected
    finally:
        _destroy(dialog)


def test_its_buckets_start_closed_one_opens_at_a_time_and_settings_reopens_on_it(manager):
    from core.settings.ui_bucket_state import project_settings_bucket_context
    from ui.settings_tabs import settings_tab_descriptor

    dialog, tab = _dialog(manager)
    tab._fullscreen_pill.click()
    page = tab._fullscreen_page
    toggles = [button for button in page.findChildren(QToolButton) if button.isCheckable()]
    assert len(toggles) >= 3 and not any(button.isChecked() for button in toggles)
    toggles[0].click()
    toggles[1].click()
    assert [button.isChecked() for button in toggles[:2]] == [False, True]
    assert sum(button.isChecked() for button in toggles) == 1
    remembered = dict(manager.get("ui.visualizer_bucket_states"))
    assert len(remembered) == 1 and next(iter(remembered)).startswith("fullscreen:")
    # The page is the editing path: its pill keeps the open bucket through the dialog's projection.
    view = tab.get_view_state()
    pill = settings_tab_descriptor("visualizers").pill_of(view)
    project_settings_bucket_context(manager, "visualizers", pill)
    assert manager.get("ui.visualizer_bucket_states") == remembered
    # An older profile also holds a mode page's bucket, which is no bucket any more: this page's stays open.
    manager.set("ui.visualizer_bucket_states", {"bubble:appearance": True, **remembered, "spectrum:shape": True})
    assert {key for key, opened in tab._load_bucket_states().items() if opened} == set(remembered)
    project_settings_bucket_context(manager, "visualizers", pill)
    assert manager.get("ui.visualizer_bucket_states") == remembered
    # Leaving it for Setup closes its editing path.
    tab._setup_pill.click()
    assert not any(button.isChecked() for button in toggles) and not manager.get("ui.visualizer_bucket_states")
    # The view state round-trips onto the page.
    tab.restore_view_state(view)
    assert tab._page_stack.currentWidget() is page
    _destroy(dialog)


def test_its_controls_carry_tooltips_and_the_checkboxes_follow_the_settings_style(manager):
    dialog, tab = _dialog(manager)
    page = tab._fullscreen_page
    for check in page.findChildren(QCheckBox):
        assert check.toolTip() and check.property("circleIndicator") is True
    for combo in (page.display_style, page.preset_corner, page.now_playing_corner, page.font_combo, page.font_size):
        assert combo.toolTip()
    _destroy(dialog)


def test_the_display_style_round_trips_through_settings_and_keeps_everything_else(manager):
    """1D.2: the Display Style control is built from its one spec declaration (its values in order, their names, its
    tooltip), each choice writes only ``display_style`` of the one canonical value, a reload shows what is stored,
    and a stored value the control does not know shows (and saves) the canonical style."""
    from core.settings.fullscreen_overlays import DISPLAY_STYLE_CONTROL, DISPLAY_STYLE_KEY

    canonical = canonical_fullscreen_overlays()
    seeded = deepcopy(canonical)
    seeded["preset"].update(offset_x=0.125, scale=1.25)
    manager.set(FULLSCREEN_OVERLAYS_KEY, seeded)
    dialog, tab = _dialog(manager)
    try:
        page = tab._fullscreen_page
        tab._fullscreen_pill.click()
        combo = page.display_style
        assert [combo.itemData(i) for i in range(combo.count())] == list(DISPLAY_STYLE_CONTROL.choices)
        assert [combo.itemText(i) for i in range(combo.count())] == list(DISPLAY_STYLE_CONTROL.labels)
        assert combo.toolTip() == DISPLAY_STYLE_CONTROL.tooltip
        assert combo.currentData() == canonical[DISPLAY_STYLE_KEY]
        for style in (*[s for s in DISPLAY_STYLE_CONTROL.choices if s != canonical[DISPLAY_STYLE_KEY]],
                      canonical[DISPLAY_STYLE_KEY]):
            combo.setCurrentIndex(combo.findData(style))
            _flush(tab)
            assert _stored(manager) == {**seeded, DISPLAY_STYLE_KEY: style}
            tab.load_from_settings()
            assert combo.currentData() == style and page.values()[DISPLAY_STYLE_KEY] == style
        manager.set(FULLSCREEN_OVERLAYS_KEY, {**seeded, DISPLAY_STYLE_KEY: "not a style"})
        tab.load_from_settings()
        assert combo.currentData() == canonical[DISPLAY_STYLE_KEY]
        assert page.values() == seeded
    finally:
        _destroy(dialog)
