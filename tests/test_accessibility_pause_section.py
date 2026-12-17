"""The Accessibility tab's PAUSE section (Current_Plan 13.6; design decision 10): rows come from the spec owner's defaults,
are hidden by condition (never merely disabled), commit through the store, and reload from it."""
from __future__ import annotations

import pytest

from core.settings.default_contract import require_canonical_default

pytest_plugins = ()


@pytest.fixture
def tab(qapp, settings_manager):
    from PySide6.QtCore import Qt
    from ui.tabs.accessibility_tab import AccessibilityTab

    widget = AccessibilityTab(settings_manager)
    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)       # laid out, never on screen
    widget.resize(900, 900)
    widget.show()
    qapp.processEvents()
    yield widget
    widget.hide()
    widget.deleteLater()


def _shown(tab, leaf: str) -> bool:
    return not tab._pause_rows[leaf].isHidden()      # the row's own condition, whatever the bucket shows


def test_the_controls_start_at_the_spec_owners_defaults(tab):
    assert tab._pause_controls["auto_enabled"].isChecked() is False
    assert tab._pause_controls["border_enabled"].isChecked() is True
    assert tab._pause_controls["border_thickness"].value() == require_canonical_default("accessibility.pause.border_thickness")
    assert tab._pause_controls["text_opacity"].value() == 80


def test_the_auto_pause_rows_are_hidden_not_disabled_until_their_switches_are_on(tab):
    for leaf in ("auto_time_enabled", "auto_idle_enabled", "auto_display_enabled", "auto_time_minutes", "auto_idle_minutes"):
        assert not _shown(tab, leaf)                                        # master off: hidden
    tab._pause_controls["auto_enabled"].setChecked(True)
    assert _shown(tab, "auto_time_enabled") and _shown(tab, "auto_idle_enabled") and _shown(tab, "auto_display_enabled")
    assert not _shown(tab, "auto_time_minutes") and not _shown(tab, "auto_idle_minutes")
    tab._pause_controls["auto_time_enabled"].setChecked(True)
    assert _shown(tab, "auto_time_minutes") and not _shown(tab, "auto_idle_minutes")
    tab._pause_controls["auto_enabled"].setChecked(False)                   # master off hides the trigger's minutes again
    assert not _shown(tab, "auto_time_minutes")
    assert tab._pause_controls["auto_time_minutes"].isEnabled()             # hidden, not disabled


def test_the_auto_resume_bucket_is_there_only_with_auto_pause_and_its_rows_only_with_auto_resume(tab, qapp):
    from core.user_activity import can_watch_user_activity

    tab._section_group.button(tab._section_keys.index("pause")).click()
    tab._pause_buckets["auto"].setChecked(True)
    bucket = tab._pause_buckets["resume"]
    assert bucket.isHidden()
    tab._pause_controls["auto_enabled"].setChecked(True)
    assert not bucket.isHidden() and not bucket.isChecked()                 # there, and closed
    assert tab._pause_controls["auto_resume_enabled"].isChecked() is False  # off by default
    bucket.setChecked(True)
    qapp.processEvents()
    assert tab._pause_buckets["auto"].isChecked()                           # it lives inside Auto-Pause's
    assert tab._pause_rows["auto_resume_enabled"].isVisible()
    edges = ("auto_resume_activity_enabled", "auto_resume_display_enabled")
    assert not any(_shown(tab, leaf) for leaf in edges)
    tab._pause_controls["auto_resume_enabled"].setChecked(True)
    assert [_shown(tab, leaf) for leaf in edges] == [can_watch_user_activity(), True]
    assert all(tab._pause_controls[leaf].isChecked() for leaf in edges)     # one click gives both
    tab._pause_controls["auto_enabled"].setChecked(False)
    assert bucket.isHidden() and not bucket.isChecked() and not any(_shown(tab, leaf) for leaf in edges)


def test_a_platform_that_cannot_tell_input_offers_no_resume_on_activity(tab, monkeypatch):
    import ui.tabs.accessibility_tab as module

    monkeypatch.setattr(module, "can_watch_user_activity", lambda: False)
    tab._pause_controls["auto_enabled"].setChecked(True)
    tab._pause_controls["auto_resume_enabled"].setChecked(True)
    assert not _shown(tab, "auto_resume_activity_enabled") and _shown(tab, "auto_resume_display_enabled")


def test_the_sections_are_pills_one_page_at_a_time_and_the_chosen_one_is_remembered(tab, settings_manager, qapp):
    from ui.tabs.accessibility_tab import AccessibilityTab

    assert [button.text() for button in tab._section_buttons] == ["Background Dimming", "Pause", "Pixel Shift"]
    for index, button in enumerate(tab._section_buttons):
        button.click()
        assert [page.isVisible() for page in tab._section_pages] == [i == index for i in range(3)]
        assert button.isChecked() and sum(b.isChecked() for b in tab._section_buttons) == 1
    remembered = tab.get_view_state()
    other = AccessibilityTab(settings_manager)
    try:
        assert other.get_view_state() != remembered
        other.restore_view_state(remembered)
        assert other.get_view_state() == remembered and other._section_buttons[2].isChecked()
        for junk in ({}, {"section": "gone"}, {"section": ["pause"]}, None):
            other.restore_view_state(junk)
        assert other.get_view_state() == remembered
    finally:
        other.deleteLater()


def test_a_pills_label_fits_in_its_selected_bolder_font(tab):
    from PySide6.QtGui import QFont, QFontMetrics
    from PySide6.QtWidgets import QPushButton

    for button in tab._section_buttons:
        selected = QFont(button.font())
        selected.setWeight(QFont.Weight.Bold)
        selected.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
        needed = QFontMetrics(selected).horizontalAdvance(button.text())
        frame = QPushButton.sizeHint(button).width() - button.fontMetrics().horizontalAdvance(button.text())
        assert button.width() >= needed + min(frame, 36), button.text()
    long = tab._section_buttons[0]
    assert long.sizeHint().width() > QPushButton.sizeHint(long).width()      # what Qt alone would have given it


def test_the_border_rows_follow_the_border_and_the_fixed_thickness_follows_the_scaling(tab):
    assert _shown(tab, "border_color") and not _shown(tab, "border_thickness")      # scaling on: no fixed thickness
    tab._pause_controls["border_scale_with_resolution"].setChecked(False)
    assert _shown(tab, "border_thickness")
    tab._pause_controls["border_enabled"].setChecked(False)
    assert not any(_shown(tab, leaf) for leaf in
                   ("border_scale_with_resolution", "border_thickness", "border_color", "border_opacity", "border_radius"))
    assert _shown(tab, "text_color") and _shown(tab, "dim_opacity")             # the text rows never depend on the border


def test_a_commit_reaches_the_store_and_a_reload_shows_it(tab, settings_manager):
    tab._pause_controls["auto_enabled"].setChecked(True)
    tab._pause_controls["text_opacity"].valueCommitted.emit(55)
    assert settings_manager.get("accessibility.pause.auto_enabled") is True
    assert settings_manager.get("accessibility.pause.text_opacity") == 55
    settings_manager.set("accessibility.pause.border_radius", 40)
    tab.load_from_settings()
    assert tab._pause_controls["border_radius"].value() == 40 and tab._pause_controls["text_opacity"].value() == 55


def test_negative_control_loading_commits_nothing(tab, settings_manager):
    settings_manager.set("accessibility.pause.auto_idle_minutes", 33)
    seen = []
    tab.accessibility_changed.connect(lambda: seen.append(1))
    tab.load_from_settings()
    assert seen == []


def test_the_pause_sections_buckets_start_closed_with_a_tip_on_every_row(tab):
    toggles = tab._pause_buckets
    assert set(toggles) == {"auto", "resume", "indicator"}
    assert not any(toggle.isChecked() for toggle in toggles.values())        # closed by default
    assert all(tab._pause_rows[leaf].toolTip() for leaf in tab._pause_rows)
    assert all(tab._pause_controls[leaf].toolTip() for leaf in tab._pause_controls)
    toggles["auto"].setChecked(True)
    toggles["indicator"].setChecked(True)                                    # one accordion: the peer closes
    assert toggles["indicator"].isChecked() and not toggles["auto"].isChecked()


def test_the_paused_font_box_wears_the_shared_combo_skin(tab, qapp):
    """Operator, 12 Dec: the Paused Font box had "artifacts and a complete shadow mismatch for its shape": the tab never
    bound the shared combobox style, so the box drew natively under the shared knob and shadow. It now matches a hero
    font box under the shared style alone."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    from ui.tabs import shared_styles
    from ui.widgets import StyledFontComboBox

    def reference(bound: bool):
        host = QWidget()
        if bound:
            shared_styles.bind_shared_styles(host, "COMBOBOX_STYLE")
        box = StyledFontComboBox(size_variant="hero")
        QVBoxLayout(host).addWidget(box)
        box.setCurrentFont(tab._pause_controls["font_family"].currentFont())
        host.ensurePolished()
        box.ensurePolished()
        return host, box

    styled_host, styled = reference(True)
    bare_host, bare = reference(False)
    assert styled.sizeHint().height() != bare.sizeHint().height()           # negative control: the style is what differs
    assert tab._pause_controls["font_family"].sizeHint().height() == styled.sizeHint().height()
    styled_host.deleteLater()
    bare_host.deleteLater()
