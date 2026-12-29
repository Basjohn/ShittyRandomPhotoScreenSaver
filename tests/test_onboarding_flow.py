"""Production Settings onboarding seams, using isolated settings and offscreen Qt."""
import os
from copy import deepcopy
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt

from core.settings.defaults import get_default_settings
from core.sources.readiness import has_image_sources
from ui.onboarding.basic_pages import SourcesPage, DisplaysPage, InteractionPage
from core.settings.stored_values import thaw
from tests._products import DASHBOARD, run_as


class Settings:
    def __init__(self):
        self.values = deepcopy(get_default_settings())
        self.writes = []

    def get(self, key, default=None):
        value = self.values
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                return default
            value = value[part]
        return deepcopy(value)

    def get_bool(self, key, default=False):
        return bool(self.get(key, default))

    def set(self, key, value):
        self.writes.append(key)
        target = self.values
        parts = key.split(".")
        for part in parts[:-1]: target = target.setdefault(part, {})
        target[parts[-1]] = deepcopy(value)

    def save(self): pass


@pytest.fixture
def settings():
    result = Settings()
    result.values["sources"]["folders"] = []
    result.values["sources"]["rss_feeds"] = []
    result.values["sources"]["wallpaper_pools"] = {"enabled": False, "selected": ["wallhaven.nature"], "discovery_order": "latest"}
    return result


@pytest.fixture
def qapp(qt_app):
    return qt_app


def test_reddit_members_setup_independently_through_draft(qapp, settings):
    from PySide6.QtWidgets import QLineEdit, QToolButton
    from ui.onboarding.setup_page import SetupPage
    from ui.onboarding.state import selected_setup_dependencies
    from ui.onboarding.draft import SettingsDraft
    from core.settings.capability_activation import set_widget_family_activated
    widgets = thaw(settings.get("widgets"))
    widgets = set_widget_family_activated(widgets, "reddit", True)
    widgets["reddit"]["enabled"] = widgets["reddit2"]["enabled"] = True
    settings.set("widgets", widgets)
    settings.writes.clear()
    draft = SettingsDraft(settings)
    assert {"reddit", "reddit2"} <= set(selected_setup_dependencies(draft))
    page = SetupPage(draft)
    try:
        for toggle in page.findChildren(QToolButton):
            if toggle.text() in ("Reddit 1", "Reddit 2"):
                toggle.setChecked(True)
        for member, name in (("reddit", "Games"), ("reddit2", "cats")):
            field = page.findChild(QLineEdit, f"{member}_subreddit")
            field.setText(f"r/{name}"); field.editingFinished.emit()
            assert draft.get(f"widgets.{member}.subreddit") == name
        assert settings.writes == []
        draft.commit()
        assert settings.get("widgets.reddit.subreddit") == "Games"
        assert settings.get("widgets.reddit2.subreddit") == "cats"
    finally:
        page.retire(); page.deleteLater()


@pytest.mark.parametrize("commit", [True, False])
def test_enabled_feeds_setup_publisher_custom_and_layout_stays_staged(qapp, settings, commit):
    from PySide6.QtWidgets import QCheckBox, QLineEdit, QToolButton
    from ui.onboarding.setup_page import SetupPage
    from ui.onboarding.draft import SettingsDraft
    from ui.widgets.styled_combo_box import StyledComboBox
    from core.settings.capability_activation import set_widget_family_activated
    from core.feeds.config import FEED_WIDGET_IDS
    from core.feeds.news import news_providers_for
    widgets = thaw(settings.get("widgets"))
    widgets = set_widget_family_activated(widgets, "feeds", True)
    for member in FEED_WIDGET_IDS:
        widgets[member]["enabled"] = member in ("feeds_news_gaming", "feeds_custom_1")
    settings.set("widgets", widgets)
    before = settings.get("widgets")
    settings.writes.clear()
    draft = SettingsDraft(settings)
    page = SetupPage(draft)
    try:
        next(toggle for toggle in page.findChildren(QToolButton) if toggle.text() == "Feeds").setChecked(True)
        assert page._manager is None  # authoring admits no network worker
        assert page.findChild(QLineEdit, "feeds_custom_2_feed_url") is None
        address = page.findChild(QLineEdit, "feeds_custom_1_feed_url")
        address.setText("file:///C:/private.xml"); address.editingFinished.emit()
        assert draft.get("widgets.feeds_custom_1.feed_url") == before["feeds_custom_1"]["feed_url"]
        address.setText("example.org/feed.xml"); address.editingFinished.emit()
        mode = page.findChild(StyledComboBox, "feeds_custom_1_view_mode")
        mode.setCurrentIndex(mode.findData("grid"))
        provider = news_providers_for("feeds_news_gaming")[0]
        check = page.findChild(QCheckBox, f"feeds_news_gaming_{provider.provider_id}")
        check.setChecked(not check.isChecked())
        assert draft.get("widgets.feeds_custom_1.feed_url") == "https://example.org/feed.xml"
        assert draft.get("widgets.feeds_custom_1.view_mode") == "grid"
        assert settings.writes == [] and settings.get("widgets") == before
        if commit:
            draft.commit()
            assert settings.get("widgets.feeds_custom_1.view_mode") == "grid"
            assert settings.get("widgets.feeds_news_gaming.providers") == draft.get("widgets.feeds_news_gaming.providers")
        else:
            draft.discard()
            assert settings.get("widgets") == before
    finally:
        page.retire(); page.deleteLater()


@pytest.mark.parametrize("sources,expected", [(False, "wizard"), (True, None)])
def test_one_settings_no_source_decision(settings, sources, expected):
    from ui.settings_dialog import SettingsDialog
    settings.set("sources.folders", ["C:/Pictures"] if sources else [])
    settings.set("sources.guided_setup_silenced", True)     # an older profile's choice no longer keeps it away
    calls = []
    host = SimpleNamespace(_closing=False, _settings=settings, isVisible=lambda: True,
                           _has_image_sources=lambda: has_image_sources(settings),
                           run_guided_setup=lambda: calls.append("wizard"),
                           _show_no_sources_popup=lambda: calls.append("popup"),
                           _show_visualizer_quarantine_notice=lambda: calls.append("quarantine notice"))
    SettingsDialog._decide_no_sources_after_show(host)
    # The Visualizer quarantine's one notice (settings proposal 5) is asked first, whatever the sources decide.
    assert calls == ["quarantine notice"] + ([expected] if expected else [])


def test_sources_readiness_does_not_change_other_settings(qapp, settings):
    page = SourcesPage(settings)
    before = deepcopy(settings.values)
    assert not page.can_continue()
    assert not hasattr(page, "skip")  # Skip lives in the Guided Setup header only
    settings.set("sources.folders", ["C:/Pictures"])
    page.refresh()
    assert page.can_continue()
    assert page.folders_toggle.text() == "Folders  ·  1"
    before["sources"]["folders"] = ["C:/Pictures"]
    assert settings.values == before
    page.deleteLater()


def test_sources_page_is_two_large_buckets_and_adds_custom_feeds(qapp, settings):
    page = SourcesPage(settings)
    try:
        for toggle in (page.folders_toggle, page.feeds_toggle):
            assert toggle.property("bucketSize") == "large"
        page.custom_feed.setText("example.org/wallpapers.rss")
        page.add_custom_feed()
        assert settings.get("sources.rss_feeds") == ["https://example.org/wallpapers.rss"]
        assert page.can_continue()
        from ui.tabs import online_source_rows as rows
        custom = next(item for item in rows.rows_of_kind(page.feeds, rows.FEED)
                      if item.data(rows.KEY_ROLE) == "https://example.org/wallpapers.rss")
        # Removing is Settings' Remove Selected (the shared online sources list), staged in the wizard's draft.
        page.feeds.setCurrentItem(custom)
        page.remove_custom_feed()
        assert settings.get("sources.rss_feeds") == []
        assert not rows.rows_of_kind(page.feeds, rows.FEED)
        page.custom_feed.setText("not a feed")
        page.add_custom_feed()
        assert settings.get("sources.rss_feeds") == []
        assert "web address" in page.custom_message.text().lower()
    finally:
        page.deleteLater()


def test_header_skip_replaces_close_and_leaves_settings_alone(qapp, settings):
    from PySide6.QtWidgets import QPushButton
    from ui.onboarding.wizard import GuidedSetupPanel
    wizard = GuidedSetupPanel(settings)
    before = deepcopy(settings.values)
    finished = []
    wizard.finished.connect(finished.append)
    try:
        texts = [button.text() for button in wizard.findChildren(QPushButton)]
        assert "Close" not in texts and texts.count("Skip") == 1
        wizard.skip.click()
        assert finished == [False]
        assert settings.values == before
    finally:
        wizard.deleteLater()


@pytest.mark.parametrize("choice,finishes", [("skip",True),("continue",False)])
def test_curated_action_shared_and_both_followups(qapp, settings, monkeypatch, choice, finishes):
    from sources.rss.pools import WallpaperPoolSelection, read_pool_selection, write_pool_selection
    import ui.onboarding.basic_pages as module
    import ui.wallpaper_pool_popup as chooser
    captured = {}
    class Popup:
        def __init__(self, parent, title, message, **kwargs):
            captured.update(message=message, **kwargs)
            self.result_value = choice
        def exec(self): pass
    monkeypatch.setattr(module, "StyledPopup", Popup)
    def select(parent, store):
        current = read_pool_selection(store)
        write_pool_selection(store, WallpaperPoolSelection(True, ("nasa.space",), current.discovery_order))
        return True
    monkeypatch.setattr(chooser, "choose_wallpaper_pools", select)
    page = SourcesPage(settings)
    finished = []
    page.finishRequested.connect(lambda: finished.append(True))
    before = deepcopy(settings.values)
    page.make_it_work()
    before["sources"]["wallpaper_pools"]["enabled"] = True
    before["sources"]["wallpaper_pools"]["selected"] = ["nasa.space"]
    assert settings.values == before
    assert bool(finished) is finishes
    assert captured["message"] == "You're Lazy And So Am I! Skip The Rest?"
    assert captured["buttons"] == [("No, I Can Do It!", "continue"), ("Skip", "skip")]
    page.deleteLater()


def test_media_center_keeps_interaction_on_and_greys_the_other_choice(qapp, settings, monkeypatch):
    run_as(monkeypatch, DASHBOARD)
    page = InteractionPage(settings)
    try:
        assert page.group.button(1).isChecked()
        assert not page.group.button(0).isEnabled()
        assert page.group.button(0).toolTip()
    finally:
        page.deleteLater()


def test_interaction_changes_only_interaction_setting(qapp, settings):
    page = InteractionPage(settings)
    settings.writes.clear()
    page.group.button(1).click()
    assert settings.writes == ["input.interaction_mode"]
    page.deleteLater()


def _borderless_stored(settings) -> bool:
    from core.settings.surface_borders import BORDERLESS, widgets_border_choice
    return widgets_border_choice(settings.get("widgets")) == BORDERLESS


def test_interaction_page_has_no_practice_story_and_offers_three_border_choices_two_with_stills(qapp, settings):
    from ui.onboarding.basic_pages import BorderlessStill
    page = InteractionPage(settings)
    try:
        assert not hasattr(page, "card") and not hasattr(page, "demonstrate")
        assert set(page.stills) == {"bordered", "borderless"}
        assert all(isinstance(still, BorderlessStill) for still in page.stills.values())
        assert set(page.border_choices) == {"theme", "bordered", "borderless"}
        assert page.border_choices["theme"].isChecked()          # nothing chosen: the theme decides
    finally:
        page.deleteLater()


def test_borderless_choice_writes_the_one_setting_only_to_the_draft_and_finish_saves(qapp, settings):
    """The choice goes through the real wizard's draft to the key Style Overrides writes; only Finish saves."""
    from core.settings.surface_borders import WIDGETS_BORDERS_KEY
    from ui.onboarding.wizard import GuidedSetupPanel
    settings.set("sources.folders", ["C:/Pictures"])
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    try:
        wizard.show_page("interaction")
        page = wizard.pages["interaction"][0]
        assert not _borderless_stored(wizard.settings)
        page.border_choices["borderless"].click()
        assert _borderless_stored(wizard.settings)
        assert page.stills["borderless"]._selected and not page.stills["bordered"]._selected
        assert wizard.settings._entries == [(WIDGETS_BORDERS_KEY, "borderless")]
        assert settings.writes == [] and not _borderless_stored(settings)
        wizard.finish()
        assert _borderless_stored(settings)
        assert settings.writes == [WIDGETS_BORDERS_KEY]
    finally:
        wizard.deleteLater()


def test_the_ready_summary_follows_the_borderless_choice(qapp, settings, monkeypatch):
    """The last page lists the choice as it stands in the wizard's draft, beside the others."""
    import ui.onboarding.state as state
    from ui.onboarding.wizard import GuidedSetupPanel
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": False, "gmail": False})
    settings.set("sources.folders", ["C:/Pictures"])
    wizard = GuidedSetupPanel(settings)

    def ready_lines():
        wizard.show_page("ready")
        return wizard.pages["ready"][0].summary.text().splitlines()
    try:
        kept = ready_lines()
        wizard.show_page("interaction")
        wizard.pages["interaction"][0].border_choices["borderless"].click()
        gone = ready_lines()
        assert len(kept) == len(gone)
        changed = [(before, after) for before, after in zip(kept, gone) if before != after]
        assert len(changed) == 1 and all("border" in line.casefold() for line in changed[0])
    finally:
        wizard.deleteLater()


def test_clicking_a_still_chooses_it_and_a_stored_choice_is_shown_on_entry(qapp, settings):
    settings.set("widgets.global.borders", "borderless")
    settings.writes.clear()
    page = InteractionPage(settings)
    try:
        assert settings.writes == []  # entry shows the stored choice and writes nothing
        assert page.border_choices["borderless"].isChecked() and page.stills["borderless"]._selected
        page.stills["bordered"].clicked.emit()
        assert page.border_choices["bordered"].isChecked() and page.stills["bordered"]._selected
        assert not _borderless_stored(settings) and settings.writes == ["widgets.global.borders"]
    finally:
        page.deleteLater()


def test_cancelling_guided_setup_discards_the_borderless_choice(qapp, settings, monkeypatch):
    from ui.onboarding.wizard import GuidedSetupPanel
    from ui.styled_popup import StyledPopup
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", "discard"))
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    finished = []
    wizard.finished.connect(finished.append)
    try:
        wizard.show_page("interaction")
        wizard.pages["interaction"][0].border_choices["borderless"].click()
        assert wizard.has_unsaved_changes()
        wizard.skip.click()
        assert finished == [False]
        assert settings.writes == [] and not _borderless_stored(settings)
    finally:
        wizard.deleteLater()


def test_borderless_choice_is_independent_of_the_media_center_interaction_rule(qapp, settings, monkeypatch):
    run_as(monkeypatch, DASHBOARD)
    page = InteractionPage(settings)
    try:
        assert all(button.isEnabled() for button in page.border_group.buttons())
        page.border_choices["borderless"].click()
        assert _borderless_stored(settings)
        assert page.group.button(1).isChecked() and not page.group.button(0).isEnabled()
    finally:
        page.deleteLater()


def _pause_wizard(settings):
    from ui.onboarding.wizard import GuidedSetupPanel
    settings.set("sources.folders", ["C:/Pictures"])
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    wizard.show_page("pause")
    return wizard, wizard.pages["pause"][0]


def _pause_switches():
    from ui.tabs.accessibility_tab import AccessibilityTab
    return [(leaf, label) for leaf, kind, label, _options, _shown in
            (*AccessibilityTab.AUTO_PAUSE_ROWS, *AccessibilityTab.AUTO_RESUME_ROWS) if kind == "check"]


def test_the_pause_page_offers_every_auto_pause_and_auto_resume_choice_settings_has(qapp, settings):
    """Its rows are the Accessibility page's own tables: a trigger added there must be explained here."""
    from ui.tabs.accessibility_tab import AccessibilityTab
    wizard, page = _pause_wizard(settings)
    try:
        assert list(page.checks) == [leaf for leaf, _label in _pause_switches()]
        for leaf, label in _pause_switches():
            name, detail = page.checks[leaf].text().split("\n")
            assert name == label and detail.strip(), leaf
        ranges = {leaf: options["range"] for leaf, kind, _label, options, _shown in AccessibilityTab.AUTO_PAUSE_ROWS
                  if kind == "slider"}
        assert {leaf: (row.minimum(), row.maximum()) for leaf, row in page.sliders.items()} == ranges
        assert settings.writes == [] and not wizard.settings.pending        # looking at it changes nothing
    finally:
        wizard.deleteLater()


def test_the_pause_page_edits_only_the_draft_and_finish_saves_it(qapp, settings):
    wizard, page = _pause_wizard(settings)
    try:
        page.checks["auto_enabled"].click()
        # A switch that does nothing is no choice: the first trigger comes on with it.
        assert page.checks["auto_idle_enabled"].isChecked()
        page.sliders["auto_idle_minutes"].valueCommitted.emit(25)
        page.checks["auto_resume_enabled"].click()
        written = {key for key, _value in wizard.settings._entries}
        assert written and all(key.startswith("accessibility.pause.auto_") for key in written)
        assert settings.writes == [] and not settings.get("accessibility.pause.auto_enabled")
        wizard.finish()
        assert settings.get("accessibility.pause.auto_enabled") is True
        assert settings.get("accessibility.pause.auto_idle_minutes") == 25
    finally:
        wizard.deleteLater()


def test_a_trigger_already_chosen_is_not_added_to_by_enabling_auto_pause(qapp, settings):
    for leaf, _label in _pause_switches():
        settings.set(f"accessibility.pause.{leaf}", leaf == "auto_display_enabled")
    wizard, page = _pause_wizard(settings)
    try:
        page.checks["auto_enabled"].click()
        assert [leaf for leaf, check in page.checks.items() if check.isChecked()] == [
            "auto_enabled", "auto_display_enabled"]
    finally:
        wizard.deleteLater()


def test_pause_choices_show_only_under_the_switch_that_uses_them(qapp, settings):
    for leaf, _label in _pause_switches():
        settings.set(f"accessibility.pause.{leaf}", True)
    wizard, page = _pause_wizard(settings)
    try:
        minutes = page.sliders["auto_idle_minutes"]
        assert all(widget.isVisibleTo(page) for widget in (page.pause_rows, page.resume_rows, minutes))
        page.checks["auto_idle_enabled"].click()
        assert not minutes.isVisibleTo(page) and page.sliders["auto_time_minutes"].isVisibleTo(page)
        page.checks["auto_resume_enabled"].click()
        assert not page.resume_rows.isVisibleTo(page) and page.checks["auto_resume_enabled"].isVisibleTo(page)
        page.checks["auto_enabled"].click()
        assert not page.pause_rows.isVisibleTo(page) and not page.resume_section.isVisibleTo(page)
    finally:
        wizard.deleteLater()


def test_the_pause_story_and_the_ready_page_say_what_was_chosen(qapp, settings):
    from PySide6.QtWidgets import QLabel
    for leaf, _label in _pause_switches():
        settings.set(f"accessibility.pause.{leaf}", False)
    wizard, page = _pause_wizard(settings)
    try:
        by_hand = page.story.steps()
        assert [len(step) for step in by_hand] == [1, 1]                   # nothing chosen: one way each, by hand
        page.checks["auto_enabled"].click()
        page.sliders["auto_idle_minutes"].valueCommitted.emit(7)
        assert "7" in page.story.steps()[0][0] and page.story.steps()[1] == by_hand[1]
        page.checks["auto_resume_enabled"].click()
        if not page.checks["auto_resume_activity_enabled"].isChecked():
            page.checks["auto_resume_activity_enabled"].click()
        assert page.story.steps()[1] != by_hand[1]
        for step in (*page.story.steps()[0], *page.story.steps()[1]):
            assert step in page.story.accessibleDescription()
        wizard.show_page("ready")
        ready = " ".join(label.text() for label in wizard.pages["ready"][0].findChildren(QLabel)).lower()
        assert "7 minutes idle" in ready and "auto-resume" in ready
    finally:
        wizard.deleteLater()


def test_display_selection_keeps_one_connected_screen_and_hydration_is_read_only(qapp, settings, monkeypatch):
    from PySide6.QtCore import QRect
    from ui.onboarding import basic_pages
    screens = [SimpleNamespace(name=lambda: "Left", geometry=lambda: QRect(0, 0, 1920, 1080), devicePixelRatio=lambda: 1.0),
               SimpleNamespace(name=lambda: "Right", geometry=lambda: QRect(1920, 0, 1280, 1024), devicePixelRatio=lambda: 1.0)]
    monkeypatch.setattr(basic_pages.QGuiApplication, "screens", staticmethod(lambda: screens))
    import core.settings.monitor_routes as identities
    monkeypatch.setattr(identities, "current_screen_identities", lambda: ("serial:left", "serial:right"))
    settings.set("display.show_on_monitors", [3])
    settings.writes.clear()
    page = DisplaysPage(settings)
    try:
        assert settings.writes == []
        assert not page.can_continue()
        page.checks[1].setChecked(True)
        assert settings.get("display.show_on_monitors") == [2]
        assert page.can_continue()
        page.checks[1].setChecked(False)
        assert page.checks[1].isChecked()
        assert settings.get("display.show_on_monitors") == [2]
        page.all.setChecked(True)
        assert settings.get("display.show_on_monitors") == "ALL"
    finally:
        page.deleteLater()


def test_display_diagram_click_toggles_a_display(qapp, settings, monkeypatch):
    from PySide6.QtCore import QRect
    from ui.onboarding import basic_pages
    screens = [SimpleNamespace(name=lambda: "Left", geometry=lambda: QRect(0, 0, 1920, 1080), devicePixelRatio=lambda: 1.0),
               SimpleNamespace(name=lambda: "Right", geometry=lambda: QRect(1920, 0, 1920, 1080), devicePixelRatio=lambda: 1.0)]
    monkeypatch.setattr(basic_pages.QGuiApplication, "screens", staticmethod(lambda: screens))
    import core.settings.monitor_routes as identities
    monkeypatch.setattr(identities, "current_screen_identities", lambda: ("serial:left", "serial:right"))
    settings.set("display.show_on_monitors", "ALL")
    page = DisplaysPage(settings)
    try:
        page.diagram.resize(400, 170)
        assert page.diagram.active == {1, 2}
        right = page.diagram._rects()[1].center()
        assert page.diagram._hit(right) == 2
        page.diagram.displayClicked.emit(2)
        assert settings.get("display.show_on_monitors") == [1]
        assert page.diagram.active == {1} and not page.all.isChecked()
        page.diagram.displayClicked.emit(1)  # the last active display stays on
        assert settings.get("display.show_on_monitors") == [1]
        page.diagram.displayClicked.emit(2)
        assert settings.get("display.show_on_monitors") == [1, 2]
    finally:
        page.deleteLater()


def _two_screens(monkeypatch, count=2):
    from PySide6.QtCore import QRect
    from ui.onboarding import basic_pages
    import core.settings.monitor_routes as identities
    screens = [SimpleNamespace(name=lambda n=n: f"Screen {n}", geometry=lambda n=n: QRect(1920 * n, 0, 1920, 1080),
                               devicePixelRatio=lambda: 1.0) for n in range(count)]
    monkeypatch.setattr(basic_pages.QGuiApplication, "screens", staticmethod(lambda: screens))
    monkeypatch.setattr(identities, "current_screen_identities", lambda: tuple(f"serial:{n}" for n in range(count)))


def test_displays_page_asks_how_pictures_look_and_writes_the_existing_settings(qapp, settings, monkeypatch):
    from rendering.display_modes import DisplayMode
    _two_screens(monkeypatch)
    settings.set("display.show_on_monitors", "ALL")
    settings.writes.clear()
    page = DisplaysPage(settings)
    try:
        page.refresh()
        assert settings.writes == []
        assert set(page.fit.values()) == {mode.value for mode in DisplayMode}
        assert page.fit.value() == settings.get("display.mode") and page.fit_note.text()
        before = page.fit_note.text()
        other = next(value for value in page.fit.values() if value != page.fit.value())
        page.fit._choose(page.fit.values().index(other))
        assert settings.writes == ["display.mode"] and settings.get("display.mode") == other
        assert page.fit_note.text() and page.fit_note.text() != before      # it says what the chosen one does

        for check, key in ((page.same_picture, "display.same_image_all_monitors"),
                           (page.oled, "accessibility.pixel_shift.enabled")):
            settings.writes.clear()
            was = bool(settings.get(key))
            assert check.isChecked() == was
            check.setChecked(not was)
            assert settings.writes == [key] and settings.get(key) is (not was)
    finally:
        page.deleteLater()


@pytest.mark.parametrize("connected,shown,offered,usable", [(1, "ALL", False, False), (2, [1], True, False),
                                                            (2, "ALL", True, True)])
def test_the_same_picture_is_asked_only_where_there_is_more_than_one_display(qapp, settings, monkeypatch, connected,
                                                                             shown, offered, usable):
    _two_screens(monkeypatch, connected)
    settings.set("display.show_on_monitors", shown)
    page = DisplaysPage(settings)
    try:
        page.refresh()
        assert page.same_picture.isVisibleTo(page) is offered
        assert page.same_picture.isEnabled() is usable
    finally:
        page.deleteLater()


def test_the_choices_wait_in_the_draft_and_finish_changes_nothing_else(qapp, settings_manager, monkeypatch):
    from ui.onboarding.draft import SettingsDraft
    _two_screens(monkeypatch)
    settings = settings_manager                       # the real store: a commit writes the display section in one go
    settings.set("display.show_on_monitors", [2])
    before = {key: settings.get(f"display.{key}") for key in get_default_settings()["display"]}
    shift_rate = settings.get("accessibility.pixel_shift.rate")
    stored = before["mode"]
    draft = SettingsDraft(settings)
    page = DisplaysPage(draft)
    try:
        page.refresh()
        other = next(value for value in page.fit.values() if value != stored)
        page.fit._choose(page.fit.values().index(other))
        page.oled.setChecked(not page.oled.isChecked())
        assert settings.get("display.mode") == stored
        assert settings.get("accessibility.pixel_shift.enabled") is not page.oled.isChecked()
        draft.commit()
        assert {key: settings.get(f"display.{key}") for key in before} == {**before, "mode": other}
        assert settings.get("accessibility.pixel_shift.enabled") is page.oled.isChecked()
        assert settings.get("accessibility.pixel_shift.rate") == shift_rate
    finally:
        page.deleteLater()


def test_widgets_page_names_a_required_family_by_its_label(qapp, settings):
    """A family that needs another one says so with that family's label (what the list shows), never its id."""
    from core.settings.capability_activation import set_widget_family_activated
    from core.settings.widget_family_catalog import get_widget_family_descriptors
    from ui.onboarding.selection_pages import WidgetsPage
    families = {family.family_id: family for family in get_widget_family_descriptors()}
    dependent = next(family for family in families.values() if family.required_family_ids)
    for required in dependent.required_family_ids:
        settings.values["widgets"] = set_widget_family_activated(settings.values["widgets"], required, False)
    page = WidgetsPage(settings)
    try:
        page.refresh()
        row = next(page.rows.item(i) for i in range(page.rows.count())
                   if page.rows.item(i).data(Qt.ItemDataRole.UserRole) == dependent.family_id)
        tooltip = page.rows.itemWidget(row).toolTip()
        assert all(families[required].label in tooltip for required in dependent.required_family_ids)
        page.rows.setCurrentItem(row)
        from PySide6.QtWidgets import QLabel
        shown = " ".join(label.text() for label in page.panel.findChildren(QLabel)).casefold()
        assert all(families[required].label.casefold() in shown for required in dependent.required_family_ids)
    finally:
        page.deleteLater()


def test_widget_setup_clocks_section_sets_face_and_timezones(qapp, settings, monkeypatch):
    import ui.onboarding.state as state
    from PySide6.QtWidgets import QCheckBox, QToolButton
    from ui.onboarding.setup_page import SetupPage
    from ui.widgets.styled_combo_box import StyledComboBox
    settings.values["widgets"]["clock"]["enabled"] = True
    settings.values["widgets"]["clock2"]["enabled"] = True
    settings.values["widgets"]["clock"]["display_mode"] = "analog"
    settings.values["widgets"]["clock2"]["display_mode_overrides"] = {"screen": "digital"}
    assert state.selected_setup_dependencies(settings)[0] == "clocks"
    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: ("clocks",))
    page = SetupPage(settings)
    try:
        toggle = page.findChildren(QToolButton)[0]
        assert toggle.text() == "Clocks" and toggle.property("bucketSize") == "large"
        toggle.setChecked(True)
        combos = page.findChildren(StyledComboBox)
        assert len(combos) == 2  # Clock 1 and Clock 2 are on; Clock 3 is not
        combos[1].setCurrentIndex(combos[1].findData("Asia/Tokyo") if combos[1].findData("Asia/Tokyo") >= 0 else 1)
        assert settings.get("widgets.clock2.timezone") == combos[1].currentData()
        digital = next(box for box in page.findChildren(QCheckBox) if box.text() == "Digital")
        digital.setChecked(True)
        assert settings.get("widgets.clock.display_mode") == "digital"
        assert "display_mode_overrides" not in settings.get("widgets.clock2")
    finally:
        page.retire(); page.deleteLater()


def test_widget_setup_weather_section_offers_the_five_day_forecast(qapp, settings, monkeypatch):
    import ui.onboarding.state as state
    from PySide6.QtWidgets import QCheckBox, QToolButton
    from ui.onboarding.setup_page import SetupPage
    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: ("weather",))
    initial = bool(settings.get("widgets.weather.show_five_day_forecast"))
    page = SetupPage(settings)
    try:
        page.findChildren(QToolButton)[0].setChecked(True)
        five_day = next(box for box in page.findChildren(QCheckBox) if box.text() == "Show 5-Day Forecast")
        assert five_day.isChecked() == initial  # shows the current setting
        five_day.setChecked(not initial)
        assert settings.get("widgets.weather.show_five_day_forecast") is (not initial)
    finally:
        page.retire(); page.deleteLater()


def test_nothing_offers_to_keep_guided_setup_away(qapp, settings):
    """Its first page and Quick Start had a switch that hid it for good; they ask nothing now."""
    from PySide6.QtWidgets import QCheckBox
    from ui.onboarding.basic_pages import WelcomePage
    from ui.onboarding.quick_start import QuickStartPage
    for page in (WelcomePage(settings), QuickStartPage(settings, lambda: None)):
        try:
            assert page.findChildren(QCheckBox) == []
        finally:
            page.deleteLater()


def test_wizard_lazy_rerun(qapp, settings):
    from ui.onboarding.wizard import GuidedSetupPanel
    settings.set("sources.folders", ["C:/Current"])
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    assert set(wizard.pages) == {"welcome"}
    wizard.go_next()
    sources = wizard.pages["sources"][0]
    # Shown with the OS's native separators (C:\Current on Windows), stored as-is.
    assert sources.folders.item(0).text() == os.path.normpath("C:/Current")
    assert settings.writes == []
    wizard.close_setup(False); wizard.deleteLater()


def test_layout_arrange_is_lazy(qapp, settings):
    from ui.onboarding.layout_page import LayoutPage
    page = LayoutPage(settings)
    assert page.arrange is None
    assert not settings.writes
    page.deleteLater()


def test_quick_start_writes_nothing_on_construction(qapp, settings, monkeypatch):
    import ui.onboarding.quick_start as module
    monkeypatch.setattr(module, "current_setup_summary", lambda _settings: {"sources":False,"families":0,"transitions":0})
    page = module.QuickStartPage(settings, lambda: None)
    assert not settings.writes
    page.deleteLater()


class _SignedOutGmail:
    is_initialized, is_authenticated, status_text = True, False, ""


@pytest.mark.parametrize("secure_desktop", [False, True])
def test_account_sections_are_the_same_on_every_desktop(qapp, settings, monkeypatch, secure_desktop):
    """Operator, 16 Dec: no account restriction. Only the browser differs: it opens once the saver closes."""
    import ui.onboarding.setup_page as module
    import ui.onboarding.state as state
    import ui.tabs.widgets_tab_steam as steam
    from core.gmail import gmail_backend
    from core.steam.credentials import SteamCredentialStorageStatus
    from core.windows import secure_url_launcher
    from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton, QToolButton
    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: ("steam", "gmail"))
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": False, "gmail": False})
    monkeypatch.setattr(steam, "get_storage_status", lambda **_kwargs: SteamCredentialStorageStatus(True, False, ""))
    monkeypatch.setattr(gmail_backend.GmailBackend, "instance", classmethod(lambda _cls: _SignedOutGmail()))
    opened = []
    monkeypatch.setattr(secure_url_launcher, "on_secure_desktop", lambda: secure_desktop)
    monkeypatch.setattr(secure_url_launcher, "open_url", lambda url, **_kw: opened.append(url) or True)
    page = module.SetupPage(settings)
    try:
        for toggle in page.findChildren(QToolButton):
            toggle.setChecked(True)
        buttons = {button.text(): button for button in page.findChildren(QPushButton)}
        assert {"Connect ID", "Connect API Key", "Save && Test"} <= set(buttons)
        assert [field for field in page.findChildren(QLineEdit) if field.echoMode() == QLineEdit.EchoMode.Password]
        buttons["Create a Google App Password"].click()
        assert opened == ["https://myaccount.google.com/apppasswords"]
        texts = {label.text().casefold() for label in page.findChildren(QLabel)}
        assert (secure_url_launcher.LINK_OPENS_AFTER_SAVER.casefold() in texts) is secure_desktop
    finally:
        page.retire(); page.deleteLater()


@pytest.mark.parametrize("secure_desktop", [False, True])
def test_a_sign_in_that_must_return_to_srpss_says_so_where_it_could_never_finish(qapp, monkeypatch, secure_desktop):
    """The hand-off opens the browser only after this process has gone, and its callback page with it."""
    import ui.tabs.widgets_tab_steam as steam
    from PySide6.QtWidgets import QWidget
    tab, started, said = QWidget(), [], []
    monkeypatch.setattr(steam, "on_secure_desktop", lambda: secure_desktop)
    monkeypatch.setattr(steam, "_set_connection_status", lambda _tab, text, **_kw: said.append(text))
    monkeypatch.setattr(steam, "StyledPopup", lambda *a, **kw: started.append("popup") or type(
        "P", (), {"exec": lambda self: 0, "result_value": "cancel"})())
    steam._on_steam_connect_id(tab)
    assert (started, said) == (([], [steam.SIGN_IN_NEEDS_USER_DESKTOP]) if secure_desktop else (["popup"], []))
    tab.deleteLater()


def test_retired_setup_page_drops_gmail_verification_completion(qapp, settings, monkeypatch):
    """The UI commit following Gmail verification must not outlive its page."""

    import ui.onboarding.state as state
    from ui.onboarding.setup_page import SetupPage
    from core.threading.manager import ThreadManager

    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: ())
    callbacks = []

    class Manager:
        def submit_io_task(self, _work, *, callback, category):
            assert category == "guided_account_setup"
            callbacks.append(callback)

    manager = Manager()
    monkeypatch.setattr(ThreadManager, "get_app_shared", classmethod(lambda _cls: manager))
    monkeypatch.setattr(ThreadManager, "run_on_ui_thread", staticmethod(lambda callback: callback()))
    page = SetupPage(settings)
    received = []
    try:
        page._worker(lambda: SimpleNamespace(success=True), received.append)
        page.retire()
        callbacks.pop()(SimpleNamespace(success=True))
        assert received == []
    finally:
        page.deleteLater()


def test_deselecting_last_setup_dependency_can_still_advance(qapp, settings, monkeypatch):
    from ui.onboarding.wizard import GuidedSetupPanel
    from ui.onboarding import state
    dependencies = ["feeds"]
    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: tuple(dependencies))
    wizard = GuidedSetupPanel(settings)
    try:
        wizard.show_page("setup")
        dependencies.clear()
        wizard.go_next()
        assert wizard.current_key == "visualizer"
        assert "setup" not in wizard.pages
    finally:
        wizard.close_setup(False); wizard.deleteLater()


def test_retired_geocoder_drops_delayed_fetch_and_queued_results(qapp, monkeypatch):
    from PySide6.QtWidgets import QLineEdit
    from ui.widgets.geocode_completer import GeocodeCompleter, ThreadManager
    work = []
    monkeypatch.setattr(ThreadManager, "get_app_shared", classmethod(lambda _cls: SimpleNamespace(submit_io_task=lambda *args: work.append(args))))
    field = QLineEdit()
    completer = GeocodeCompleter(field)
    before = completer._model.stringList()
    completer._pending_query = "Paris"
    completer.retire()
    completer._fire_fetch("Paris")
    completer._on_results(["Late result"])
    assert work == []
    assert completer._model.stringList() == before
    field.deleteLater()


def test_wizard_never_saves_until_finish(qapp, settings):
    """Moving through every page, including Ready, writes nothing; Finish commits."""
    from ui.onboarding.wizard import GuidedSetupPanel
    settings.set("sources.folders", ["C:/Pictures"])
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    try:
        wizard.go_next()  # Sources
        wizard.pages["sources"][0].custom_feed.setText("https://example.org/feed.rss")
        wizard.pages["sources"][0].add_custom_feed()
        wizard.settings.set("widgets.weather.location", "Cape Town")
        for key in ("displays", "interaction", "pause", "transitions", "ready"):
            wizard.show_page(key)
        assert settings.writes == []
        assert settings.get("sources.rss_feeds") == []
        assert wizard.settings.get("sources.rss_feeds") == ["https://example.org/feed.rss"]
        assert wizard.has_unsaved_changes()
        wizard.finish()
        assert settings.get("sources.rss_feeds") == ["https://example.org/feed.rss"]
        assert settings.get("widgets.weather.location") == "Cape Town"
        assert not wizard.settings.pending
    finally:
        wizard.deleteLater()


@pytest.mark.parametrize("answer,saved,left", [("keep", True, True), ("discard", False, True),
                                               ("stay", False, False), (None, False, False)])
def test_skip_with_changes_asks_keep_or_discard(qapp, settings, monkeypatch, answer, saved, left):
    from ui.onboarding.wizard import GuidedSetupPanel
    from ui.styled_popup import StyledPopup
    shown = []
    def fake_exec(popup):
        shown.append([label for label, _value in popup._buttons])
        popup._result_value = answer
    monkeypatch.setattr(StyledPopup, "exec", fake_exec)
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    finished = []
    wizard.finished.connect(finished.append)
    try:
        wizard.settings.set("input.interaction_mode", True)
        wizard.skip.click()
        assert shown == [["Keep Changes", "Discard Changes", "Stay In Setup"]]
        assert finished == ([False] if left else [])
        assert (settings.writes == ["input.interaction_mode"]) is saved
        if not left:
            assert wizard.settings.pending  # staying keeps the draft
    finally:
        wizard.deleteLater()


def test_discarded_theme_preview_restores_the_live_theme(qapp, settings):
    from ui.onboarding.draft import SettingsDraft
    from ui.appearance_active import get_active_appearance
    from ui.appearance_selection import activate_persisted_appearance, select_appearance
    catalog = activate_persisted_appearance(settings, "themes")
    before = get_active_appearance()
    other = next(entry.theme for entry in catalog.entries if entry.theme.widgets != before.widgets)
    draft = SettingsDraft(settings)
    settings.writes.clear()
    select_appearance(draft, other.theme_id)
    assert get_active_appearance() is other            # live preview
    assert settings.writes == []
    draft.discard()
    assert get_active_appearance() is before


_HOVER_PROBE = r"""
import sys
from pathlib import Path
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
app = QApplication(["hover-probe"]); app.setStyle("windows11")
assert app.platformName() == "offscreen"
from core.settings.settings_manager import SettingsManager
from ui.settings_dialog import SettingsDialog
# The test's tmp_path (argv[1]): pytest removes it; a never-deleted %TEMP% root leaked on every run.
settings = SettingsManager(application="hoverprobe", storage_base_dir=Path(sys.argv[1]))
settings.set("sources.folders", ["C:/Pictures"])
dialog = SettingsDialog(settings); dialog.resize(1280, 820); dialog.show()
for _ in range(20): app.processEvents()
dialog.run_guided_setup(); panel = dialog._guided_setup_panel; panel.show_page("transitions")
for _ in range(20): app.processEvents()
rows = panel.pages["transitions"][0].rows; viewport = rows.viewport()
before = (rows.currentRow(), rows.verticalScrollBar().value())
for y in range(5, viewport.height() - 5, 7):
    QTest.mouseMove(viewport, QPoint(60, y)); app.processEvents()
print("RESULT", before, (rows.currentRow(), rows.verticalScrollBar().value()), flush=True)
import os; os._exit(0)  # skip Qt teardown; the probe's answer is already out
"""


def test_hovering_transition_rows_inside_settings_does_not_scroll(tmp_path):
    """Offscreen subprocess (never a visible window): hover alone must not move the list."""
    import os, subprocess, sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QPA_FONTDIR="C:/Windows/Fonts", PYTHONPATH=str(root))
    completed = subprocess.run([sys.executable, "-c", _HOVER_PROBE, str(tmp_path)], cwd=root, env=env,
                               capture_output=True, text=True, timeout=180)
    line = next((l for l in completed.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line is not None, completed.stderr[-3000:]
    before, after = line.split(" ", 1)[1].split(") (")
    assert before + ")" == "(" + after, line


def test_widget_setup_shows_saved_steam_connection_through_the_settings_flow(qapp, settings, monkeypatch):
    """Parity with Settings → Steam: same controller, same connected checks, no secrets read."""
    import ui.onboarding.setup_page as module
    import ui.onboarding.state as state
    import ui.tabs.widgets_tab_steam as steam
    from PySide6.QtWidgets import QLineEdit, QToolButton
    from core.steam.credentials import SteamCredentialStorageStatus
    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: ("steam",))
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": True, "gmail": False})
    monkeypatch.setattr(steam, "get_storage_status", lambda **_kwargs: SteamCredentialStorageStatus(True, True, "Saved."))
    page = module.SetupPage(settings)
    try:
        toggle = page.findChildren(QToolButton)[0]
        from core.platform_paths import IS_LINUX
        # Linux names a saved Steam key without claiming its storage was checked (setup_page, selection_pages).
        assert toggle.text() == ("Steam  ·  SAVED (UNCHECKED)" if IS_LINUX else "Steam  ·  CONNECTED")
        toggle.setChecked(True)
        host = page._steam_host
        assert host.steam_identity_check.text() == "Connected"
        assert host.steam_api_key_check.text() == "Connected"
        assert "access is ready" in host.steam_access_status.text().lower()
        assert not page.findChildren(QLineEdit)  # keys are pasted in Steam's own popup, never here
        assert settings.writes == []
    finally:
        page.retire(); page.deleteLater()
    assert host.steam_identity_check is None  # retired: late completions find nothing to touch


def test_widget_setup_gmail_bucket_offers_the_notification_sound(qapp, settings, monkeypatch):
    import ui.onboarding.setup_page as module
    import ui.onboarding.state as state
    from PySide6.QtWidgets import QCheckBox, QPushButton, QToolButton
    monkeypatch.setattr(state, "selected_setup_dependencies", lambda _settings: ("gmail",))
    monkeypatch.setattr(state, "saved_account_states", lambda _settings: {"steam": False, "gmail": False})
    from core.gmail import gmail_backend
    monkeypatch.setattr(gmail_backend.GmailBackend, "instance", classmethod(lambda _cls: _SignedOutGmail()))
    played = []
    import core.audio.app_sounds as sound
    monkeypatch.setattr(sound, "app_sounds", lambda: type("Sounds", (), {
        "mail": lambda self, path, percent, failed: played.append((path, percent, failed))})())
    settings.set("widgets.gmail.sound_volume_percent", "loud")            # typed by hand: the page opens all the same
    warned = []
    from ui.styled_popup import StyledPopup
    monkeypatch.setattr(StyledPopup, "show_warning", staticmethod(lambda _parent, _title, message: warned.append(message)))
    page = module.SetupPage(settings)
    try:
        page.findChildren(QToolButton)[0].setChecked(True)
        play = next(box for box in page.findChildren(QCheckBox) if box.text() == "Play Sound on New Mail")
        play.setChecked(True)
        page.gmail_sound_volume.setValue(40)
        assert settings.get("widgets.gmail.play_sound_on_new_mail") is True
        assert settings.get("widgets.gmail.sound_volume_percent") == 40
        next(b for b in page.findChildren(QPushButton) if b.text() == "Test").click()
        (path, percent, failed), = played
        assert path == page.gmail_sound_file.text() and percent == 40
        failed("WMA files are not supported.")
        assert warned == ["WMA files are not supported."]
    finally:
        page.retire(); page.deleteLater()
    from shiboken6 import Shiboken
    Shiboken.delete(page)
    failed("The file does not answer.")         # its disk woke up seconds later: the page is gone
    assert len(warned) == 1


# --- 1D.4: the default Visualizer mode and the image-time row, through the real wizard ---------------

_MODE_KEY = "widgets.spotify_visualizer.mode"


def _visualizer_wizard(settings):
    """The real wizard on its Visualizer page, with the Visualizer family on and two or more modes enabled."""
    from ui.onboarding.wizard import GuidedSetupPanel
    widgets = settings.values["widgets"]
    widgets["family_activation"]["media"] = True
    widgets["family_activation"]["visualizers"] = True
    widgets["spotify_visualizer"]["enabled"] = True
    settings.set("sources.folders", ["C:/Pictures"])  # Finish needs an image source
    wizard = GuidedSetupPanel(settings)
    wizard.show_page("visualizer")
    page = wizard.pages["visualizer"][0]
    rows = {page.rows.item(i).data(Qt.ItemDataRole.UserRole): page.rows.item(i) for i in range(page.rows.count())}
    for item in list(rows.values())[:2]:  # tick through the row's own control
        page.rows.itemWidget(item).setChecked(True)
    settings.writes.clear()
    return wizard, page, rows


def _enabled_modes(page):
    from core.settings.visualizer_mode_registry import resolve_admissible_enabled_modes
    return resolve_admissible_enabled_modes(page.settings.get("widgets.spotify_visualizer.mode_activation"))


def _tagged_modes(page):
    """Rows whose "Default" text shows (asked relative to the page: the wizard is never shown)."""
    return [mode for mode, tag in page._default_tags.items() if tag.isVisibleTo(page)]


def _assert_one_default(page, rows):
    from core.settings.visualizer_mode_registry import resolve_effective_mode
    draft = page.settings.get("widgets.spotify_visualizer")
    expected = resolve_effective_mode(draft["mode"], draft["mode_activation"])[0]  # the runtime's own reading
    assert expected in _enabled_modes(page)
    assert _tagged_modes(page) == [expected]
    # The tag sits inside its row's control, after the mode name (a tag laid out past the control is clipped away).
    tag = page._default_tags[expected]; check = tag.parentWidget()
    check.layout().activate()
    assert check.rect().contains(tag.geometry()) and tag.width() >= tag.sizeHint().width()
    assert tag.x() >= check.sizeHint().width()
    for mode, item in rows.items():  # the radio is ticked only on the default mode's preview
        page.rows.setCurrentItem(item)
        assert page.make_default.isChecked() is (mode == expected), mode
    return expected


def test_guided_setup_marks_exactly_one_default_mode_that_follows_make_default(qapp, settings):
    wizard, page, rows = _visualizer_wizard(settings)
    try:
        stored = settings.get(_MODE_KEY)
        default = _assert_one_default(page, rows)
        other = next(mode for mode in _enabled_modes(page) if mode != default)
        page.rows.setCurrentItem(rows[other])
        assert page.make_default.isEnabled() and not page.make_default.isChecked()
        page.make_default.click()
        assert wizard.settings.get(_MODE_KEY) == other
        assert _assert_one_default(page, rows) == other
        # Unticking the default's own radio is refused: exactly one mode holds it.
        page.rows.setCurrentItem(rows[other])
        page.make_default.click()
        assert page.make_default.isChecked() and wizard.settings.get(_MODE_KEY) == other
        assert _assert_one_default(page, rows) == other
        # A mode that is not enabled cannot be made the default.
        disabled = next((m for m in rows if m not in _enabled_modes(page)), None)
        if disabled is not None:
            page.rows.setCurrentItem(rows[disabled])
            assert not page.make_default.isEnabled()
        assert settings.writes == [] and settings.get(_MODE_KEY) == stored  # draft only
        wizard.finish()
        assert settings.get(_MODE_KEY) == other
    finally:
        wizard.deleteLater()


def test_guided_setup_unticking_the_default_mode_moves_it_by_the_runtime_rule(qapp, settings):
    """Rule: the default moves to the mode the runtime itself would start with once that mode is off
    (resolve_effective_mode: the next enabled mode in registry order, wrapping), written to the draft."""
    from core.settings.visualizer_mode_registry import resolve_effective_mode
    wizard, page, rows = _visualizer_wizard(settings)
    try:
        default = _assert_one_default(page, rows)
        page.rows.itemWidget(rows[default]).setChecked(False)
        activation = wizard.settings.get("widgets.spotify_visualizer.mode_activation")
        assert activation[default] is False
        expected, substituted = resolve_effective_mode(default, activation)
        assert substituted and expected != default and expected in _enabled_modes(page)
        assert wizard.settings.get(_MODE_KEY) == expected  # written, not merely displayed
        assert _assert_one_default(page, rows) == expected
        assert settings.writes == []
        wizard.finish()
        assert settings.get(_MODE_KEY) == expected
    finally:
        wizard.deleteLater()


def test_guided_setup_cancel_keeps_the_saved_default_mode(qapp, settings, monkeypatch):
    from ui.styled_popup import StyledPopup
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", "discard"))
    wizard, page, rows = _visualizer_wizard(settings)
    try:
        stored = settings.get(_MODE_KEY)
        default = _assert_one_default(page, rows)
        other = next(mode for mode in _enabled_modes(page) if mode != default)
        page.rows.setCurrentItem(rows[other])
        page.make_default.click()
        assert wizard.settings.get(_MODE_KEY) == other
        wizard.skip.click()  # Skip, then Discard Changes: the wizard's Cancel
        assert settings.writes == [] and settings.get(_MODE_KEY) == stored
    finally:
        wizard.deleteLater()


def _transitions_wizard(settings):
    from ui.onboarding.wizard import GuidedSetupPanel
    settings.set("sources.folders", ["C:/Pictures"])  # Finish needs an image source
    settings.writes.clear()
    wizard = GuidedSetupPanel(settings)
    wizard.show_page("transitions")
    return wizard, wizard.pages["transitions"][0]


def _another_interval(spin):
    """A value inside the control's own range that differs from the current one."""
    step = spin.singleStep()
    return spin.value() + step if spin.value() + step <= spin.maximum() else spin.value() - step


@pytest.mark.parametrize("leave", ["finish", "cancel"])
def test_guided_setup_image_time_row_edits_the_draft_and_only_finish_saves(qapp, settings, monkeypatch, leave):
    from ui.styled_popup import StyledPopup
    monkeypatch.setattr(StyledPopup, "exec", lambda popup: setattr(popup, "_result_value", "discard"))
    wizard, page = _transitions_wizard(settings)
    try:
        stored = settings.get("timing.interval")
        assert page.interval.value() == stored and settings.writes == []  # entry shows the value, writes nothing
        chosen = _another_interval(page.interval)
        page.interval.setValue(chosen)
        assert wizard.settings.get("timing.interval") == chosen
        assert settings.writes == [] and settings.get("timing.interval") == stored
        wizard.show_page("ready"); wizard.show_page("transitions")  # re-entry reads the draft
        assert page.interval.value() == chosen
        if leave == "finish":
            wizard.finish()
            assert settings.get("timing.interval") == chosen
        else:
            wizard.skip.click()  # Skip, then Discard Changes
            assert settings.writes == [] and settings.get("timing.interval") == stored
    finally:
        wizard.deleteLater()


def test_guided_setup_image_time_row_is_settings_own_control(qapp, settings, settings_manager):
    """Same range, step and unit as Settings' Display tab "Change Image Every", compared on the live controls."""
    from ui.tabs.display_tab import DisplayTab
    from ui.widgets.image_interval_spin import IMAGE_INTERVAL_UNIT
    wizard, page = _transitions_wizard(settings)
    tab = DisplayTab(settings_manager)
    try:
        ours, theirs = page.interval, tab.interval_spin
        assert (ours.minimum(), ours.maximum(), ours.singleStep(), ours.prefix(), ours.suffix(), ours.isAccelerated()) == \
               (theirs.minimum(), theirs.maximum(), theirs.singleStep(), theirs.prefix(), theirs.suffix(), theirs.isAccelerated())
        for box in (ours, theirs):  # the unit is shown inside each control
            assert box.text().endswith(IMAGE_INTERVAL_UNIT), box.text()
        # It stands in the heading's own line, first on the page (a line of its own cut the pictures below).
        assert page.body.itemAt(0).layout() is not None and page.body.itemAt(0).layout().indexOf(ours) >= 0
    finally:
        wizard.deleteLater(); tab.deleteLater()


def test_interaction_transitions_and_ready_pages_fit_the_default_settings_viewport(qapp, settings_manager):
    """The real default Settings shell shows both choices and previews without scrolling, the transitions' list with its
    three moments whole under it (they were cut by the window's lower edge), and the last page whole: two pixels too
    many gave it a scroll bar with nothing to scroll."""
    from ui.settings_dialog import SettingsDialog
    from ui.widgets.context_menu_preview import ContextMenuPreview
    settings_manager.set('sources.folders', ['C:/Pictures'])
    dialog = SettingsDialog(settings_manager)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    dialog.resize(dialog.minimumSize())
    try:
        dialog.show()
        for _ in range(10):
            qapp.processEvents()
        dialog.run_guided_setup()
        panel = dialog._guided_setup_panel
        panel.show_page('interaction')
        for _ in range(10):
            qapp.processEvents()
        page, scroll = panel.pages['interaction']
        assert scroll.verticalScrollBar().maximum() == 0
        for button in (*page.group.buttons(), *page.border_group.buttons()):
            bottom = button.mapTo(scroll.viewport(), button.rect().bottomRight())
            assert 0 <= bottom.y() < scroll.viewport().height()
        for still in page.stills.values():
            bottom = still.mapTo(scroll.viewport(), still.rect().bottomRight())
            assert bottom.y() < scroll.viewport().height()
        panel.show_page('transitions')
        for _ in range(10):
            qapp.processEvents()
        page, scroll = panel.pages['transitions']
        assert scroll.verticalScrollBar().maximum() == 0
        assert page.preview.height() >= page.preview.heightForWidth(page.preview.width())
        rows = page.rows
        whole = [i for i in range(rows.count()) if rows.viewport().rect().contains(rows.visualItemRect(rows.item(i)))]
        first = rows.visualItemRect(rows.item(0))
        assert len(whole) > rows.viewport().height() // first.height()     # more than one column of them could show
        for index in range(rows.count()):                                  # and no name is cut in its narrower cell
            check = rows.itemWidget(rows.item(index))
            assert check.sizeHint().width() <= check.width(), rows.item(index).text()
        panel.show_page('ready')
        for _ in range(10):
            qapp.processEvents()
        page, scroll = panel.pages['ready']
        assert scroll.verticalScrollBar().maximum() == 0
        # Its menu is the saver's own, drawn in the theme in use; it was an old picture of it, cut at both ends.
        menu = page.findChild(ContextMenuPreview)
        assert [entry.action_id for entry in menu.entries] == ['settings', 'edit_layout']
        assert menu.size() == menu.sizeHint()
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_the_page_scrollbar_follows_a_theme_chosen_on_the_theme_page(qapp, settings, monkeypatch):
    """Operator, 7 Dec: Guided Setup's scrollbar kept the previous theme's colours after another theme was chosen on
    the Theme page. It is a live binding now: the choice restyles it at once, in the newly active theme. Control: a
    bar given the same style by value (what the wizard set at page show) keeps the old colours. The second theme is
    test-owned (Default Dark with another list accent); shipped themes are not read."""
    from dataclasses import replace
    from PySide6.QtWidgets import QScrollBar
    from ui.appearance_active import activate_appearance, get_active_appearance
    from ui.appearance_catalog import (AppearanceCatalog, AppearanceEntry, get_current_appearance_catalog,
                                       set_current_appearance_catalog)
    from ui.onboarding.selection_pages import _prominent_scrollbar_style
    from ui.onboarding.wizard import GuidedSetupPanel
    from ui.settings_theme_spec import Rgba
    builtin = get_current_appearance_catalog().entries[0]
    other = replace(builtin.theme, theme_id="user:scrollbar-test", name="Scrollbar Test",
                    settings=replace(builtin.theme.settings, colors={
                        **builtin.theme.settings.colors, "control.list.selected_accent": Rgba(12, 200, 90, 255)}))
    set_current_appearance_catalog(AppearanceCatalog((builtin, AppearanceEntry(other))))
    activate_appearance(builtin.theme)
    wizard = GuidedSetupPanel(settings)
    control = QScrollBar()
    try:
        wizard.show_page("theme")
        page, scroll = wizard.pages["theme"]
        bar = scroll.verticalScrollBar()
        before = bar.styleSheet()
        control.setStyleSheet(_prominent_scrollbar_style())
        assert control.styleSheet() == before
        page.list.setCurrentRow(1)
        assert get_active_appearance() is other
        assert "rgba(12, 200, 90, 235)" in bar.styleSheet()
        assert bar.styleSheet() == _prominent_scrollbar_style()
        assert control.styleSheet() == before
    finally:
        control.deleteLater()
        wizard.deleteLater()
