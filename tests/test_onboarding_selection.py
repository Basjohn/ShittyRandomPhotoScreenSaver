"""Focused Settings-only admission tests for Guided Setup selection pages."""

from __future__ import annotations

from copy import deepcopy

import pytest
from PySide6.QtCore import Qt

from core.settings.capability_activation import is_widget_family_effective
from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
from ui.onboarding import state
from core.settings.stored_values import thaw
from ui.onboarding.selection_pages import (
    ReadyPage,
    ThemePage,
    TransitionsPage,
    VisualizerPage,
    WidgetsPage,
)


class _Settings:
    def __init__(self) -> None:
        from core.settings.defaults import get_default_settings
        self.values = deepcopy(get_default_settings())
        self.writes: list[str] = []

    def get(self, key: str, default=None):
        value = self.values
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                return deepcopy(default)
            value = value[part]
        return deepcopy(value)

    def set(self, key: str, value) -> None:
        self.writes.append(key)
        target = self.values
        parts = key.split(".")
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = deepcopy(value)


@pytest.fixture
def settings() -> _Settings:
    return _Settings()


def test_a_steam_cards_tick_is_what_is_shown_and_ticking_one_reveals_no_other(qapp, settings) -> None:
    from PySide6.QtWidgets import QCheckBox
    from core.settings.widget_family_catalog import get_widget_family_descriptor, get_widget_member_label

    for card in ("steam_progress", "friend_pulse"):
        settings.set(f"widgets.{card}.enabled", True)
    settings.set("widgets.steam.enabled", False)
    members = get_widget_family_descriptor("steam").member_widget_ids
    page = WidgetsPage(settings)

    def ticked():
        page.refresh()
        page.rows.setCurrentRow(next(row for row in range(page.rows.count())
                                     if page.rows.item(row).data(Qt.ItemDataRole.UserRole) == "steam"))
        boxes = {box.text(): box for box in page.panel.findChildren(QCheckBox) if not box.isHidden()}
        assert len(boxes) == len(members)
        return {card for card in members
                if next(box for text, box in boxes.items() if get_widget_member_label(card) in text).isChecked()}
    try:
        assert ticked() == set()
        page._member("abandonment_issues", True)
        assert ticked() == {"abandonment_issues"}
        page._member("friend_pulse", True)
        assert ticked() == {"abandonment_issues", "friend_pulse"}
    finally:
        page.deleteLater()


def test_selection_page_hydration_is_read_only(qapp, settings) -> None:
    """Opening the wizard must not normalize or select on the user's behalf."""

    pages = [ThemePage(settings), WidgetsPage(settings), VisualizerPage(settings), TransitionsPage(settings)]
    try:
        for page in pages:
            page.refresh()
        assert settings.writes == []
    finally:
        for page in pages:
            page.deleteLater()


def test_change_every_writes_the_interval_without_its_connection_keeping_the_page_alive(qapp, settings) -> None:
    """The Change Every spin writes ``timing.interval``; its connection does not close over the page (audit 13 Nov,
    low 6), so a page nothing else holds is released with its widgets."""
    import gc
    import weakref

    page = TransitionsPage(settings)
    value = page.interval.value() + page.interval.singleStep()
    page.interval.setValue(value)
    assert settings.values["timing"]["interval"] == value
    released = weakref.ref(page)
    del page
    gc.collect()
    qapp.processEvents()
    gc.collect()
    assert released() is None, "the Change Every connection keeps the page alive"


def test_widget_member_aliases_write_media_and_obey_family_dependencies(qapp, settings) -> None:
    page = WidgetsPage(settings)
    try:
        page._member("spotify_volume", False)
        widgets = settings.get("widgets")
        assert widgets["media"]["spotify_volume_enabled"] is False
        assert "spotify_volume" not in widgets
        assert settings.writes == ["widgets"]

        settings.writes.clear()
        page._member("mute_button", True)
        widgets = thaw(settings.get("widgets"))
        assert widgets["media"]["mute_button_enabled"] is True
        assert widgets["family_activation"]["media"] is True
        assert settings.writes == ["widgets"]

        # Visualizers cannot promote their Media prerequisite implicitly.
        widgets["family_activation"]["media"] = False
        widgets["family_activation"]["visualizers"] = False
        settings.values["widgets"] = widgets
        page._member("spotify_visualizer", True)
        widgets = thaw(settings.get("widgets"))
        assert widgets["spotify_visualizer"]["enabled"] is True
        assert is_widget_family_effective(widgets, "visualizers") is False

        widgets["family_activation"]["media"] = True
        settings.values["widgets"] = widgets
        page._member("spotify_visualizer", True)
        assert is_widget_family_effective(settings.get("widgets"), "visualizers") is True
    finally:
        page.deleteLater()


def test_current_summary_counts_effective_families_and_media_aliases(settings, monkeypatch) -> None:
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": False, "gmail": False})
    widgets = settings.values["widgets"]
    for family in widgets["family_activation"]:
        widgets["family_activation"][family] = False
    widgets["family_activation"]["media"] = True
    widgets["media"]["enabled"] = False
    widgets["media"]["spotify_volume_enabled"] = True
    widgets["media"]["mute_button_enabled"] = True

    summary = state.current_setup_summary(settings)
    assert summary["families"] == 1

    widgets["spotify_visualizer"]["enabled"] = True
    widgets["family_activation"]["visualizers"] = True
    widgets["family_activation"]["media"] = False
    # Visualizer is configured but its Media family prerequisite is disabled.
    assert state.current_setup_summary(settings)["visualizer_modes"] == ()


def test_visualizer_selection_offers_standard_sphere_and_can_enable_it(qapp, settings) -> None:
    widgets = settings.values["widgets"]
    widgets["family_activation"]["media"] = True
    widgets["family_activation"]["visualizers"] = True
    widgets["spotify_visualizer"]["enabled"] = False
    widgets["spotify_visualizer"]["mode_activation"]["sphere"] = False
    page = VisualizerPage(settings)
    try:
        page.refresh()
        offered = {
            page.rows.item(index).data(Qt.ItemDataRole.UserRole): page.rows.item(index)
            for index in range(page.rows.count())
        }
        assert "sphere" in offered
        assert offered["sphere"].text() == get_visualizer_mode_descriptor("sphere").display_name
        assert offered["sphere"].checkState() == Qt.CheckState.Unchecked
        assert settings.writes == []

        page._enable(True)
        offered["sphere"].setCheckState(Qt.CheckState.Checked)
        modes = settings.get("widgets.spotify_visualizer.mode_activation")
        assert settings.get("widgets.spotify_visualizer.enabled") is True
        assert modes["sphere"] is True
    finally:
        page.deleteLater()


def test_visualizer_status_asks_for_a_mode_only_while_none_is_chosen(qapp, settings) -> None:
    """With modes chosen the status line is empty (it used to ask for a mode regardless, 1D.1); with the
    Visualizer family off it still says why."""
    from core.settings.visualizer_mode_registry import resolve_admissible_enabled_modes

    widgets = settings.values["widgets"]
    widgets["family_activation"]["media"] = True
    widgets["family_activation"]["visualizers"] = True
    widgets["spotify_visualizer"]["enabled"] = True
    assert resolve_admissible_enabled_modes(widgets["spotify_visualizer"]["mode_activation"])
    page = VisualizerPage(settings)
    try:
        page.refresh()
        assert page.status.text() == ""
        rows = [page.rows.item(index) for index in range(page.rows.count())]
        unchecked = next(row for row in rows if row.checkState() == Qt.CheckState.Unchecked)
        unchecked.setCheckState(Qt.CheckState.Checked)
        assert page.status.text() == ""
        # Unchecking down to the last mode is refused with its own message, which a later toggle clears.
        for row in rows:
            row.setCheckState(Qt.CheckState.Unchecked)
        assert page.status.text()
        next(row for row in rows if row.checkState() == Qt.CheckState.Unchecked).setCheckState(Qt.CheckState.Checked)
        assert page.status.text() == ""

        widgets = thaw(settings.get("widgets"))
        widgets["family_activation"]["visualizers"] = False
        settings.values["widgets"] = widgets
        page.refresh()
        assert page.status.text()
    finally:
        page.deleteLater()


def test_every_offered_mode_is_listed_and_can_be_enabled(qapp, settings) -> None:
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors
    offered_ids = [d.mode_id for d in iter_visualizer_mode_descriptors() if d.guided_setup_offered]
    widgets = settings.values["widgets"]
    widgets["family_activation"]["media"] = True
    widgets["family_activation"]["visualizers"] = True
    widgets["spotify_visualizer"]["enabled"] = True
    page = VisualizerPage(settings)
    try:
        page.refresh()
        rows = {page.rows.item(index).data(Qt.ItemDataRole.UserRole): page.rows.item(index)
                for index in range(page.rows.count())}
        assert set(offered_ids) <= set(rows)
        for mode_id in offered_ids:
            rows[mode_id].setCheckState(Qt.CheckState.Checked)
            assert settings.get("widgets.spotify_visualizer.mode_activation")[mode_id] is True, mode_id
    finally:
        page.deleteLater()


def test_visualizer_guided_setup_prioritizes_bubble(qapp, settings) -> None:
    page = VisualizerPage(settings)
    try:
        page.refresh()
        ordered = [page.rows.item(index).data(Qt.ItemDataRole.UserRole) for index in range(page.rows.count())]
        assert ordered[:2] == ["bubble", "extruded_bubble"]
    finally:
        page.deleteLater()


def test_every_mode_shows_how_heavy_it_is_in_its_row_and_beside_its_name(qapp, settings) -> None:
    from core.settings.scene3d_quality import read_scene3d_section
    from core.settings.scene3d_quality_features import estimated_system_load
    from ui.widgets.load_pill import LoadPill, load_words

    page = VisualizerPage(settings)
    scene3d = read_scene3d_section(settings.get)
    try:
        page.refresh()
        for row in range(page.rows.count()):
            item = page.rows.item(row)
            mode_id = item.data(Qt.ItemDataRole.UserRole)
            load = estimated_system_load(scene3d, mode_id)
            check = page.rows.itemWidget(item)
            assert [pill.load() for pill in check.findChildren(LoadPill)] == [load], mode_id
            assert check.accessibleDescription() == load_words(mode_id, scene3d)      # the row is what a screen reader reads
            page.rows.setCurrentRow(row)
            assert page.preview_load.load() == load, mode_id
            assert page.preview_load.parentWidget() is page.preview_title.parentWidget()
        assert settings.writes == []
    finally:
        page.deleteLater()


def test_a_click_on_a_rows_pill_shows_that_mode_and_ticks_nothing(qapp, settings) -> None:
    from PySide6.QtTest import QTest
    from ui.widgets.load_pill import LoadPill

    page = VisualizerPage(settings)
    page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    page.resize(1180, 620)
    try:
        page.show()
        page.refresh()
        qapp.processEvents()
        item = page.rows.item(2)
        assert page.rows.currentItem() is not item
        QTest.mouseClick(page.rows.itemWidget(item).findChild(LoadPill), Qt.MouseButton.LeftButton)
        assert page.rows.currentItem() is item
        assert settings.writes == []
    finally:
        page.close()
        page.deleteLater()


def test_3d_quality_is_asked_with_a_mode_that_has_one_and_is_the_general_one(qapp, settings) -> None:
    from core.settings.scene3d_quality import has_own_tier, scene3d_entry_key

    page = VisualizerPage(settings)
    try:
        page.refresh()
        rows = {page.rows.item(row).data(Qt.ItemDataRole.UserRole): row for row in range(page.rows.count())}
        for mode_id, row in rows.items():
            page.rows.setCurrentRow(row)
            assert page.quality_row.isVisibleTo(page) == has_own_tier(mode_id), mode_id
        own = [mode_id for mode_id in rows if has_own_tier(mode_id)]
        assert own and len(own) < len(rows)

        page.rows.setCurrentRow(rows[own[0]])
        assert page.quality.isEnabled() and settings.writes == []
        chosen = next(value for value in page.quality.values() if value != page.quality.value())
        page.quality._choose(page.quality.values().index(chosen))
        assert settings.writes == ["scene3d.detail"] and settings.get("scene3d.detail") == chosen

        # A mode with a quality of its own would not follow: the row shows that one, and says where to change it.
        ordinary = page.quality_note.text()
        other = next(value for value in page.quality.values()[1:] if value != chosen)
        settings.set(f"scene3d.{scene3d_entry_key(own[0])}", other)
        page.refresh()
        assert not page.quality.isEnabled() and page.quality.value() == other
        assert page.quality_note.text() not in ("", ordinary)
        page.rows.setCurrentRow(rows[own[1]])
        assert page.quality.isEnabled() and page.quality.value() == chosen
    finally:
        page.deleteLater()


def test_transition_toggle_updates_activation_pool_and_random_semantics(qapp, settings) -> None:
    transitions = settings.values["transitions"]
    transitions["type"] = "Random"
    transitions["random_always"] = False
    page = TransitionsPage(settings)
    try:
        page.refresh()
        crossfade = next(
            page.rows.item(index)
            for index in range(page.rows.count())
            if page.rows.item(index).data(Qt.ItemDataRole.UserRole) == "Crossfade"
        )
        crossfade.setCheckState(Qt.CheckState.Checked)
        cfg = settings.get("transitions")
        assert cfg["activation"]["Crossfade"] is True
        assert cfg["pool"]["Crossfade"] is True
        assert cfg["random_always"] is True
        assert cfg["type"] != "Random"
    finally:
        page.deleteLater()


def test_ready_page_accounts_are_optional_and_do_not_block(qapp, settings, monkeypatch) -> None:
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": False, "gmail": False})
    page = ReadyPage(settings)
    try:
        page.refresh()
        assert page.can_continue() is True
        assert "Steam: Needs Setup" in page.summary.text()
        assert "Gmail: Needs Setup" in page.summary.text()
    finally:
        page.deleteLater()


def test_transition_strip_is_ninety_percent_wide_and_undistorted(qapp) -> None:
    from ui.onboarding.selection_pages import TransitionStrip, _transition_manifest

    strip = TransitionStrip()
    try:
        strip.set_transition("crossfade")
        row = _transition_manifest()["crossfade"]
        assert row["path"].endswith(".jpg") and len(row["progress"]) == 3
        assert not strip._source.isNull() and strip._source.width() == row["size"][0]  # Qt decodes the JPEG strip
        count, frame_width, frame_height = strip._layout(1000)
        assert count == 3
        assert frame_width * 3 + strip.GAP * 2 == 900  # 90% of the width
        assert abs(frame_width / frame_height - 16 / 9) < 1e-9
        assert strip.heightForWidth(1000) == round(frame_height)
        strip.resize(1000, strip.heightForWidth(1000))
        image = strip.grab().toImage()
        background = image.pixelColor(2, 2)
        assert image.pixelColor(40, 60) == background  # the 5% side margin stays clear
        assert image.pixelColor(200, 100) != background  # the first frame is painted
    finally:
        strip.deleteLater()


def test_widget_previews_never_upscale_past_native_pixels(qapp) -> None:
    from ui.onboarding.common import ImagePanel, asset_path

    panel = ImagePanel(asset_path("onboarding/widget_system_audio_osd.png"), upscale=False)
    try:
        source = panel._source.size()
        panel.resize(source.width() * 3, source.height() * 3)
        panel._rescale()
        shown = panel.pixmap()
        assert shown.width() <= source.width() and shown.height() <= source.height()
    finally:
        panel.deleteLater()


def test_visualizer_page_is_a_narrow_list_with_the_selected_modes_preview(qapp, settings) -> None:
    page = VisualizerPage(settings)
    try:
        page.refresh()
        assert page.rows.maximumWidth() <= 360
        for row in range(page.rows.count()):  # narrow, yet no mode name is cut off
            check = page.rows.itemWidget(page.rows.item(row))
            assert check.sizeHint().width() <= page.rows.maximumWidth() - 2 * page.rows.frameWidth()
        assert page.preview is not None
        for row in range(page.rows.count()):
            page.rows.setCurrentRow(row)
            mode_id = page.rows.item(row).data(Qt.ItemDataRole.UserRole)
            assert page.preview_title.text() == page.rows.item(row).text()
            assert not page.preview._source.isNull(), mode_id
        assert settings.writes == []
    finally:
        page.deleteLater()


def test_a_preview_picture_starts_where_the_words_around_it_do(qapp, settings) -> None:
    """The picture files carry a soft shadow all round: placed by their file's edge the pictures stood to the right of
    their title and of the choice under them."""
    from PySide6.QtWidgets import QWidget
    from ui.onboarding.common import ImagePanel

    def picture_start(panel):
        shown = panel.pixmap()
        line = shown.copy(0, shown.height() // 2, shown.width(), 1).toImage()
        first = next(x for x in range(line.width()) if line.pixelColor(x, 0).alpha() >= 250)
        return panel.x() + panel.contentsMargins().left() + first / shown.devicePixelRatio()

    for page_class in (VisualizerPage, WidgetsPage):
        page = page_class(settings)
        page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        page.resize(1000, 600)
        try:
            page.show()
            page.refresh()
            for row in range(page.rows.count()):
                page.rows.setCurrentRow(row)
                qapp.processEvents()
                picture = next(p for p in page.findChildren(ImagePanel) if p.isVisibleTo(page))
                words = [w for w in picture.parentWidget().findChildren(QWidget) if w.isVisibleTo(page) and w is not picture
                         and w.parentWidget() is picture.parentWidget()]
                assert words and len({w.x() for w in words}) == 1
                assert picture_start(picture) == pytest.approx(words[0].x(), abs=1.5), page.rows.item(row).text()
        finally:
            page.close()
            page.deleteLater()


def test_the_arrow_keys_walk_the_transitions_list_as_it_is_read(qapp, settings) -> None:
    from PySide6.QtTest import QTest

    page = TransitionsPage(settings)
    page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    page.resize(1173, 540)
    try:
        page.show()
        page.refresh()
        qapp.processEvents()
        page.rows.setCurrentRow(0)
        QTest.keyClick(page.rows, Qt.Key.Key_Right)
        assert page.rows.currentRow() == 1
        top = page.rows.visualItemRect(page.rows.item(1))
        QTest.keyClick(page.rows, Qt.Key.Key_Down)
        below = page.rows.visualItemRect(page.rows.currentItem())
        assert below.left() == top.left() and below.top() >= top.bottom()
        QTest.keyClick(page.rows, Qt.Key.Key_End)
        assert page.rows.currentRow() == page.rows.count() - 1
    finally:
        page.close()
        page.deleteLater()


def test_ready_page_summarises_the_real_context_menu(qapp, settings, monkeypatch) -> None:
    from PySide6.QtWidgets import QLabel

    from rendering.quick.context_menu import build_quick_context_menu_entries
    from ui.onboarding.selection_pages import CONTEXT_MENU_SUMMARY
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": False, "gmail": False})
    entries = build_quick_context_menu_entries(
        transition_names=("Crossfade",), current_transition="Crossfade", random_enabled=False,
        random_selectable=True, visualizer_modes=(("bubble", "Bubble"),), current_visualizer="bubble",
        visualizer_available=True, dimming_enabled=False, interaction_mode_enabled=False,
        interaction_mode_locked=False, edit_mode_active=False)
    # Every row of the menu is in the list, in the menu's order (Pause was missing from a list of the page's own).
    rows = [entry.label for entry in entries if entry.kind != "separator"]
    listed = [next((at for at, (name, _does) in enumerate(CONTEXT_MENU_SUMMARY) if row in name.split(" / ")), None) for row in rows]
    assert None not in listed and listed == sorted(set(listed)), dict(zip(rows, listed))
    page = ReadyPage(settings)
    try:
        page.refresh()
        assert page.summary.text()  # the Ready summary is filled from the draft
        shown = {label.text().casefold() for label in page.controls.findChildren(QLabel)}
        assert {text.casefold() for row in CONTEXT_MENU_SUMMARY for text in row} <= shown
    finally:
        page.deleteLater()


@pytest.mark.parametrize("page_class", [VisualizerPage, TransitionsPage])
def test_a_row_toggles_only_on_its_circle_and_its_name_selects_it(qapp, settings, page_class, monkeypatch) -> None:
    """Operator, 7 Dec: choosing a Visualizer toggled it when only its name was clicked to see its preview. A press on
    a row's name selects the row (its preview) and leaves its tick alone; only the circle toggles. Control: with the
    ordinary checkbox hit area (the label too) the same press on the name toggles."""
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QCheckBox, QStyle, QStyleOptionButton
    from ui.onboarding import common

    widgets = settings.values["widgets"]
    widgets["family_activation"]["media"] = True
    widgets["family_activation"]["visualizers"] = True
    widgets["spotify_visualizer"]["enabled"] = True
    page = page_class(settings)
    page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    page.resize(900, 700)
    page.show()
    page.refresh()
    qapp.processEvents()

    def row(key):
        return next(page.rows.item(i) for i in range(page.rows.count())
                    if page.rows.item(i).data(Qt.ItemDataRole.UserRole) == key)

    def places(key):
        check = page.rows.itemWidget(row(key))
        option = QStyleOptionButton()
        check.initStyleOption(option)
        circle = check.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, check)
        label = check.style().subElementRect(QStyle.SubElement.SE_CheckBoxClickRect, option, check)
        name = QPoint(circle.right() + 16, check.height() // 2)
        assert label.contains(name) and not circle.contains(name)       # on the name's text
        return check, circle.center(), name

    def click(key, where):
        check, circle, name = places(key)
        QTest.mouseClick(check, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         circle if where == "circle" else name)
        qapp.processEvents()

    try:
        page.rows.setCurrentRow(0)
        key = next(page.rows.item(i).data(Qt.ItemDataRole.UserRole) for i in range(1, page.rows.count())
                   if page.rows.item(i).checkState() == Qt.CheckState.Unchecked)
        click(key, "name")
        assert row(key).checkState() == Qt.CheckState.Unchecked
        assert page.rows.currentItem().data(Qt.ItemDataRole.UserRole) == key
        click(key, "circle")
        assert row(key).checkState() == Qt.CheckState.Checked

        monkeypatch.setattr(common._RowCheck, "hitButton", QCheckBox.hitButton)
        page.refresh()                                                  # new rows: PySide binds an override per object
        qapp.processEvents()
        click(key, "name")
        assert row(key).checkState() == Qt.CheckState.Unchecked
    finally:
        page.close()
        page.deleteLater()


def test_the_visualizers_list_grows_with_the_window_up_to_its_last_row(qapp, settings) -> None:
    """It stood at one height and scrolled after six of ten, with the room below it empty."""
    page = VisualizerPage(settings)
    try:
        page.refresh()
        page.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        page.show()
        heights, smallest = [], page.minimumSizeHint().height()
        for height in (smallest, smallest + 60, smallest + 120, 1400, 1800):
            page.resize(900, height)
            qapp.processEvents()
            heights.append((page.rows.height(), page.rows.verticalScrollBar().maximum()))
        shown = [height for height, _hidden in heights]
        assert shown == sorted(shown) and shown[0] < shown[2] < shown[3] and heights[0][1] > 0
        assert shown[3] == shown[4] and heights[3][1] == 0              # the last row, and not a pixel below it
    finally:
        page.close()
        page.deleteLater()
