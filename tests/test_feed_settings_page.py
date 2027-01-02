"""The Feeds Settings page: News/Custom buckets, closed by default, one open per level."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QCheckBox, QLabel, QPushButton

from core.feeds.news import NEWS_CATEGORIES
from core.settings.feed_settings import NEWS_FEEDS, OWN_FEEDS
from core.settings.section_spec import Several


@pytest.fixture
def feeds_tab(qt_app, settings_manager):
    from ui.tabs.widgets_tab import WidgetsTab

    settings_manager.set("widgets.family_activation.feeds", True)
    tab = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": "feeds"})
    try:
        yield tab
    finally:
        tab.deleteLater()


def _toggles(tab):
    from PySide6.QtWidgets import QToolButton

    root = tab._feeds_container
    return [button for button in root.findChildren(QToolButton) if button.isCheckable()]


def _toggle(tab, title, within=None):
    matches = [
        button for button in _toggles(tab)
        if button.text() == title and (within is None or within.isAncestorOf(button))
    ]
    assert len(matches) == 1, (title, len(matches))
    return matches[0]


def _body(toggle):
    """The bucket body follows its toggle row in the host layout."""
    host = toggle.parentWidget().layout()
    for index in range(host.count()):
        item = host.itemAt(index)
        if item.layout() is not None and item.layout().indexOf(toggle) >= 0:
            return host.itemAt(index + 1).widget()
    raise AssertionError(toggle.text())


def test_page_is_news_then_custom_with_nested_card_buckets(feeds_tab):
    tab = feeds_tab
    news = _toggle(tab, "News")
    custom = _toggle(tab, "Custom")
    news_body, custom_body = _body(news), _body(custom)
    # Top level: exactly the two group buckets.
    top = [b for b in _toggles(tab) if not news_body.isAncestorOf(b) and not custom_body.isAncestorOf(b)]
    assert [b.text() for b in top] == ["News", "Custom"]

    for category in NEWS_CATEGORIES:
        card = _toggle(tab, category.label, news_body)
        body = _body(card)
        enable = getattr(tab, f"{category.widget_id}_enabled")
        assert body.isAncestorOf(enable) and enable.text() == f"Enable {category.label}"
        leaves = [b.text() for b in _toggles(tab) if body.isAncestorOf(b)]
        assert leaves == ["Sources", "Content", "Layout", "Appearance"]
    for slot in (1, 2, 3, 4):
        card = _toggle(tab, f"Custom {slot}", custom_body)
        leaves = [b.text() for b in _toggles(tab) if _body(card).isAncestorOf(b)]
        assert leaves == ["Source", "Content", "Layout", "Appearance"]

    # Every bucket starts closed.
    assert not any(button.isChecked() for button in _toggles(tab))


def test_one_bucket_is_open_per_level_and_parents_stay_open(feeds_tab):
    tab = feeds_tab
    news, custom = _toggle(tab, "News"), _toggle(tab, "Custom")
    news_body = _body(news)
    world = _toggle(tab, "World News", news_body)
    us = _toggle(tab, "US News", news_body)
    world_body = _body(world)
    sources = _toggle(tab, "Sources", world_body)
    content = _toggle(tab, "Content", world_body)

    news.click()
    world.click()
    sources.click()
    assert news.isChecked() and world.isChecked() and sources.isChecked()
    content.click()  # a sibling leaf closes Sources, never its card or group
    assert content.isChecked() and not sources.isChecked()
    assert world.isChecked() and news.isChecked()
    us.click()  # a sibling card closes World News, never the News group
    assert us.isChecked() and not world.isChecked() and news.isChecked()
    custom.click()
    assert custom.isChecked() and not news.isChecked()

    stored = {key for key, value in tab._widget_bucket_state.items() if value and key.startswith("feeds:")}
    # One active editing PATH, not one bucket per previously visited scope.
    # The News branch and its nested descendants must be retired on switching
    # to Custom, despite cached/lazy child widgets having existed already.
    assert stored == {"feeds:custom"}
    assert not world.isChecked() and not us.isChecked() and not content.isChecked()


def test_one_refresh_control_for_the_whole_family(feeds_tab):
    from PySide6.QtWidgets import QSpinBox

    minutes = [box for box in feeds_tab._feeds_container.findChildren(QSpinBox) if box.suffix() == " min"]
    assert minutes == [feeds_tab.feeds_refresh_minutes]


def test_the_name_and_the_address_keep_room_for_their_shadow(feeds_tab):
    """They fill their rows, and a row's edge cuts the shadow of a box that ends at it."""
    from ui.tabs.shared_styles import FIELD_SHADOW_ROOM

    for part in ("name", "feed_url"):
        field = getattr(feeds_tab, f"feeds_custom_1_{part}")
        row = field.parentWidget()
        for width in (640, 900):
            row.resize(width, row.sizeHint().height())
            row.layout().activate()
            assert field.width() > width / 2
            assert width - field.geometry().right() - 1 >= FIELD_SHADOW_ROOM, (part, width)


def test_the_percents_stand_beside_what_is_stored(feeds_tab, settings_manager):
    """The old page left the default's percent there until the slider was moved."""
    settings_manager.set("widgets.feeds_custom_1.bg_opacity", 0.47)
    feeds_tab.load_from_settings()
    assert feeds_tab.feeds_custom_1_page.field("bg_opacity").value.text() == "47%"


def _notes(tab, words):
    return [label for label in tab._feeds_container.findChildren(QLabel) if words in label.text()]


@pytest.mark.parametrize("load", (False, True))
def test_the_publishers_are_stored_in_the_catalogues_order_and_none_at_all_is_said(feeds_tab, settings_manager, load):
    """What the page does not know of them (one that was withdrawn) is gone with the user's first change, not before."""
    tab, key = feeds_tab, "widgets.feeds_news_world.providers"
    field = tab.feeds_news_world_page.field("providers")
    first, second = NEWS_FEEDS[0].own.control.choices[:2]
    assert NEWS_FEEDS[0].value({"feeds_news_world": {"providers": [second, first]}}, "providers") == [first, second]
    none = next(label for label in field.widget.findChildren(QLabel) if "will not appear" in label.text())
    for chosen in ([second, first], [], [first]):
        if load:
            settings_manager.set(key, [*chosen, "withdrawn"])
            tab.load_from_settings()
            tab.flush_pending_changes(force=True)
            assert settings_manager.get(key) == [*chosen, "withdrawn"]
        else:
            for tick, provider in zip(field.widget.findChildren(QCheckBox), NEWS_FEEDS[0].own.control.choices, strict=True):
                tick.setChecked(provider in chosen)
            tab.flush_pending_changes()
            assert settings_manager.get(key) == [name for name in (first, second) if name in chosen]
        assert field.said() == [name for name in (first, second) if name in chosen]
        assert none.isHidden() is bool(chosen)


def test_the_line_under_the_place_knows_a_card_that_does_not_appear(feeds_tab):
    """The old page asked again when the number of items changed, and not for the address, the publishers or the size."""
    tab, own, news = feeds_tab, feeds_tab.feeds_custom_1_page, feeds_tab.feeds_news_world_page
    for page in (own, news):
        page.field("enabled").show(True)
        page.field("position").show("Top Left")
        page.field("monitor").show("ALL")
    line = getattr(tab, news.spec.stack_status_attr)
    assert "Custom 1" not in line.text()
    own.field("feed_url").show("example.invalid/rss")
    tab._save_settings_now()
    assert "Custom 1" in line.text()
    own.field("feed_url").show("")
    tab._save_settings_now()
    assert "Custom 1" not in line.text()
    line, publishers = getattr(tab, own.spec.stack_status_attr), news.field("providers")
    own.field("feed_url").show("example.invalid/rss")
    tab._save_settings_now()
    chosen = publishers.said()
    publishers.show([])
    assert "World News" not in line.text()
    publishers.show(chosen)
    assert "World News" in line.text()


def test_typing_an_address_estimates_the_cards_once_and_not_at_every_letter(feeds_tab, monkeypatch):
    own, asked = feeds_tab.feeds_custom_1_page, []
    own.field("enabled").show(True)
    feeds_tab._save_settings_now()
    monkeypatch.setattr(feeds_tab, "_update_stack_status", lambda: asked.append(1))
    for length in range(1, 11):
        own.field("feed_url").show("example.invalid/rss"[:length])
    assert not asked
    feeds_tab._save_settings_now()
    assert len(asked) == 1


def test_a_feed_card_is_told_when_edit_has_placed_it_and_loses_the_interval_of_its_own():
    from core.settings.retired_widget_leaves import drop_retired_widget_leaves
    from rendering.widget_descriptors import get_widget_custom_position_option_descriptors

    told = {option.widget_id for option in get_widget_custom_position_option_descriptors()}
    for spec in (*OWN_FEEDS, *NEWS_FEEDS):
        assert spec.widget_id in told
        kept, held = drop_retired_widget_leaves({spec.widget_id: {"refresh_minutes": 5, "enabled": True}, "feeds": {"refresh_minutes": 7}})
        assert held and kept == {spec.widget_id: {"enabled": True}, "feeds": {"refresh_minutes": 7}}


def test_a_header_colour_that_only_the_profile_has_is_drawn():
    from rendering.quick.widgets.feeds import FeedPresentationConfig

    plain, own = (FeedPresentationConfig.from_widgets_mapping({"feeds_custom_1": more}, widget_id="feeds_custom_1")
                  for more in ({}, {"header_fill_color": [1, 2, 3, 200], "header_text_color": [9, 8, 7, 255]}))
    assert own.header_fill_color != plain.header_fill_color and own.header_text_color != plain.header_text_color


class _Tasks:
    """Takes a task and keeps it until the test lets it run."""

    def __init__(self, monkeypatch):
        self.held = []
        monkeypatch.setattr("ui.tabs.feed_rows.ThreadManager", self)

    def require_app_shared(self):
        return self

    def submit_io_task(self, work, *args, callback):
        self.held.append((work, args, callback))

    def run_on_ui_thread(self, call):
        call()

    def finish(self):
        work, args, callback = self.held.pop()
        callback(SimpleNamespace(success=True, result=work(*args)))


def _probed(monkeypatch, fails=()):
    from core.feeds.probe import FeedProbeResult

    asked = []

    def probe(url):
        asked.append(url)
        return FeedProbeResult(ok=url not in fails, item_count=4, failure="FeedEmptyError" if url in fails else "")
    monkeypatch.setattr("core.feeds.probe.probe_feed_url", probe)
    return asked


def _press(within, words):
    button = next(button for button in within.findChildren(QPushButton) if button.text() == words)
    button.click()
    return button


def test_an_address_is_tried_only_when_its_button_is_pressed(feeds_tab, monkeypatch):
    tasks, asked = _Tasks(monkeypatch), _probed(monkeypatch)
    page = feeds_tab.feeds_custom_1_page
    _press(page._rows, "TEST FEED")
    assert not tasks.held and not _notes(feeds_tab, "Enter a feed")[0].isHidden()
    page.field("feed_url").widget.setText("example.invalid/rss")
    feeds_tab.flush_pending_changes()
    assert not tasks.held and not asked
    button = _press(page._rows, "TEST FEED")
    assert len(tasks.held) == 1 and not button.isEnabledTo(page._rows)
    tasks.finish()
    assert asked == ["example.invalid/rss"] and button.isEnabledTo(page._rows)
    assert not _notes(feeds_tab, "OK · FEED · 4 items")[0].isHidden()
    feeds_tab.load_from_settings()                          # another profile's address: the word was not about it
    assert not _notes(feeds_tab, "4 items")


def test_the_chosen_publishers_are_tried_and_the_failed_ones_named(feeds_tab, monkeypatch):
    from core.feeds.news import news_providers_for

    good, bad, unasked = news_providers_for("feeds_news_world")[:3]
    tasks, asked = _Tasks(monkeypatch), _probed(monkeypatch, fails=(bad.url,))
    page = feeds_tab.feeds_news_world_page
    page.field("providers").show([good.provider_id, bad.provider_id])
    _press(page._rows, "TEST SOURCES")
    tasks.finish()
    said = _notes(feeds_tab, "1 of 2 publishers")[0].text()
    assert asked == [good.url, bad.url] and f"\n{bad.display_name}: " in said
    assert good.display_name not in said and unasked.display_name not in said


def test_a_result_that_comes_after_its_page_is_gone_is_dropped(feeds_tab, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEvent

    tasks = _Tasks(monkeypatch)
    _probed(monkeypatch)
    page = feeds_tab.feeds_custom_1_page
    page.field("feed_url").show("example.invalid/rss")
    _press(page._rows, "TEST FEED")
    feeds_tab._retire_widget_section("feeds")
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    tasks.finish()


@pytest.mark.parametrize("spec", (OWN_FEEDS[1], NEWS_FEEDS[1]), ids=lambda spec: spec.widget_id)
def test_each_setting_of_a_feed_reaches_its_own_place_on_the_card_and_no_other(spec):
    from core.settings.controls import Choice, Colour, Slider, Toggle
    from rendering.quick.widgets.feeds import FeedPresentationConfig

    #: The switch, the frame every card has, and what the theme's colours are mixed with.
    elsewhere = {"enabled", "surface_material", "color", "bg_color", "border_color", "bg_opacity", "border_opacity"}

    def drawn(values):
        said = vars(FeedPresentationConfig.from_widgets_mapping({spec.widget_id: values}, widget_id=spec.widget_id))
        return {**said, **vars(said["custom"]), "custom": None}

    plain, first = drawn({}), spec.read({})
    for control in spec.page_controls:
        if control.key in elsewhere:
            continue
        value = {Toggle: lambda: not first[control.key], Slider: lambda: control.high, Colour: lambda: [1, 2, 3, 4],
                 Choice: lambda: control.choices[-1], Several: lambda: list(control.choices[-1:])}.get(type(control), lambda: "Consolas")()
        now = drawn({control.key: value})
        assert [field for field in now if now[field] != plain[field]] == [control.key]


def test_a_feed_without_a_source_is_on_and_not_shown():
    """The cards that are made, their marks, the line under the place and the question at the way out ask one function."""
    from core.settings.capability_activation import is_widget_shown, is_widget_switched_on
    from rendering.widget_descriptors import widgets_routed_off_monitors

    for widget_id, source, none in (("feeds_custom_1", {"feed_url": "example.invalid/rss"}, {"feed_url": "no address"}),
                                    ("feeds_news_us", {}, {"providers": ["withdrawn"]})):
        for more, shown in ((source, True), (none, False)):
            widgets = {widget_id: {"enabled": True, "monitor": 2, **more}, "family_activation": {"feeds": True}}
            assert is_widget_switched_on(widgets, widget_id) and is_widget_shown(widgets, widget_id) is shown
            assert widgets_routed_off_monitors(widgets, (widget_id,), {1}) == ((widget_id,) if shown else ())
