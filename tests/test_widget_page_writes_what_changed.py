"""A tick on a widget's page stores that tick (Docs/Tasks/DeadCode.md, 5b step 1). Before, every save read all visited
pages back into the whole widgets section and wrote it: four copies and a normalisation for one switch, and a stored value
the page had no control for was gone."""
from __future__ import annotations

import pytest

from rendering.widget_descriptors import get_widget_family_descriptors
from tests._settings_cost_counters import KINDS
from ui.tabs.page_values import PageValues
from ui.tabs.widgets_tab import WidgetsTab

PAGES = [family.settings_section_id for family in get_widget_family_descriptors() if family.family_id != "visualizers"]


@pytest.fixture
def store(qt_app, tmp_path):
    from core.settings.settings_manager import SettingsManager

    manager = SettingsManager(organization="SRPSSFocusedTests", application="WidgetWrites", storage_base_dir=tmp_path / "p")
    for family in get_widget_family_descriptors():
        manager.set(f"widgets.family_activation.{family.family_id}", True)
    yield manager
    assert manager.flush(timeout=5.0)


@pytest.fixture
def tab(store):
    made = WidgetsTab(store)
    yield made
    made.deleteLater()


@pytest.fixture
def written(store):
    """Every notice of the store since it was asked last: key -> value."""
    told: dict = {}
    store.settings_changed.connect(lambda key, value: told.__setitem__(key, value))

    def since() -> dict:
        found = dict(told)
        told.clear()
        return found
    return since


def test_looking_at_every_page_writes_nothing(tab, written):
    tab._save_settings_now()
    tab.load_from_settings()
    tab.flush_pending_changes()
    assert written() == {}


@pytest.mark.parametrize("control, key", [
    ("clock_show_seconds", "widgets.clock.show_seconds"), ("clock2_enabled", "widgets.clock2.enabled"),
    ("weather_show_forecast", "widgets.weather.show_forecast"), ("media_show_album", "widgets.media.show_album"),
    ("reddit_show_separators", "widgets.reddit.show_separators"), ("gmail_group_threads", "widgets.gmail.group_threads"),
    ("feeds_custom_1_show_images", "widgets.feeds_custom_1.show_images"),
    ("steam_show_connection_info_icon", "widgets.steam.show_connection_info_icon"),
    ("system_stats_show_uptime", "widgets.system_stats.show_uptime"),
    ("system_audio_osd_enabled", "widgets.system_audio_osd.enabled"),
    ("widget_stacking_enabled", "widgets.global.stacking_enabled"), ("widget_shadows_enabled", "widgets.shadows.enabled"),
    ("always_show_glyphs_check", "input.always_show_glyphs"),
])
def test_a_tick_stores_its_one_value(tab, store, written, control, key):
    tick = getattr(tab, control)
    tick.setChecked(not tick.isChecked())
    tab.flush_pending_changes()
    assert written() == {key: tick.isChecked()} and store.get(key) is tick.isChecked()
    tick.setChecked(not tick.isChecked())
    tab.flush_pending_changes()
    assert written() == {key: tick.isChecked()}


def test_what_was_stored_elsewhere_meanwhile_is_not_taken_back(tab, store):
    """A page visited earlier showed the old value and wrote it back with the next tick anywhere."""
    size = store.get("widgets.weather.font_size")
    store.set("widgets.weather.font_size", size + 3)
    store.set("widgets.weather.somebody_elses", {"kept": [1, 2]})
    tab.clock_show_seconds.setChecked(not tab.clock_show_seconds.isChecked())
    tab.weather_show_forecast.setChecked(not tab.weather_show_forecast.isChecked())
    tab.flush_pending_changes()
    assert store.get("widgets.weather.font_size") == size + 3
    assert store.get("widgets.weather.somebody_elses") == {"kept": [1, 2]}


def test_a_value_the_control_only_shows_rounded_stays_until_it_is_moved(store):
    store.set("widgets.weather.bg_opacity", .333)
    tab = WidgetsTab(store)
    try:
        tab.weather_show_forecast.setChecked(not tab.weather_show_forecast.isChecked())
        tab.flush_pending_changes()
        assert store.get("widgets.weather.bg_opacity") == .333
        tab.weather_bg_opacity.setValue(40)
        tab.flush_pending_changes()
        assert store.get("widgets.weather.bg_opacity") == .4
    finally:
        tab.deleteLater()


def test_a_new_place_is_also_what_reset_gives_back(tab, store, written):
    combo = tab.weather_position
    chosen = next(combo.itemText(at) for at in range(combo.count())
                  if combo.itemText(at) not in (combo.currentText(), "Custom"))
    combo.setCurrentText(chosen)
    tab.flush_pending_changes()
    told = written()
    assert told.pop("widgets.weather.position") == chosen and set(told) <= {"widgets.custom_layout_restore"}
    assert store.get("widgets.custom_layout_restore")["widgets"]["weather"]["position"] == chosen
    tab.weather_monitor_combo.setCurrentText("2")
    tab.flush_pending_changes()
    assert store.get("widgets.custom_layout_restore")["widgets"]["weather"]["monitor"] == "2"
    bound = store.get("widgets.monitor_bindings", {}).get("weather")
    assert bound is None or bound["monitor"] == "2"


def test_media_switched_off_takes_the_visualizers_along(tab, store, written):
    boxes = tab._family_activation_checkboxes
    boxes["media"].setChecked(False)
    tab.flush_pending_changes()
    assert written() == {"widgets.family_activation.media": False, "widgets.family_activation.visualizers": False}


def test_a_refused_revert_gives_back_what_it_dropped_and_nothing_else(tab, store, written):
    tick, size = tab.weather_show_forecast, store.get("widgets.weather.font_size")
    tick.setChecked(not tick.isChecked())
    assert tab.cancel_pending_changes() is True
    store.set("widgets.weather.font_size", size + 3)             # stored elsewhere since the page was loaded
    written()
    tab.flush_pending_changes(force=True)
    assert written() == {"widgets.weather.show_forecast": tick.isChecked()}
    assert store.get("widgets.weather.font_size") == size + 3


def test_a_write_that_failed_is_tried_again_with_the_next(tab, store, written, monkeypatch):
    tick = tab.weather_show_forecast
    tick.setChecked(not tick.isChecked())
    with monkeypatch.context() as broken:
        broken.setattr(store, "set", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("full")))
        with pytest.raises(OSError):
            tab._save_settings_now()
    assert store.get("widgets.weather.show_forecast") is not tick.isChecked()
    tab.clock_show_seconds.setChecked(not tab.clock_show_seconds.isChecked())
    tab.flush_pending_changes()
    assert store.get("widgets.weather.show_forecast") is tick.isChecked()


def test_several_changes_are_one_write(tab, store):
    before = store._settings.state_revision
    for tick in (tab.weather_show_forecast, tab.clock_show_seconds, tab.media_show_album):
        tick.setChecked(not tick.isChecked())
    tab.flush_pending_changes()
    assert store._settings.state_revision == before + 1


def test_a_timer_that_was_overtaken_writes_nothing(tab, written):
    tab.weather_show_forecast.setChecked(not tab.weather_show_forecast.isChecked())
    overtaken = tab._save_coalesce_token
    tab.clock_show_seconds.setChecked(not tab.clock_show_seconds.isChecked())
    tab._save_settings_now(overtaken)
    assert written() == {}
    tab._save_settings_now(tab._save_coalesce_token)
    assert set(written()) == {"widgets.weather.show_forecast", "widgets.clock.show_seconds"}


def test_a_tick_made_just_before_another_page_opens_is_stored(store, written):
    tab = WidgetsTab(store, lazy_sections=True, initial_view_state={"subtab_id": "weather"})
    try:
        tab.weather_show_forecast.setChecked(not tab.weather_show_forecast.isChecked())
        tab._build_lazy_subtab_content(tab._widget_section_index("reddit"))
        assert hasattr(tab, "reddit_show_separators")
        tab.flush_pending_changes()
        assert written() == {"widgets.weather.show_forecast": tab.weather_show_forecast.isChecked()}
    finally:
        tab.deleteLater()


def test_a_page_whose_family_was_switched_off_does_not_stop_the_others_from_saving(store, written, qt_app):
    """Its Surface Material row stayed behind: the next page's load ran into a control that was gone, and nothing on
    that page was stored any more."""
    from PySide6.QtCore import QCoreApplication, QEvent

    tab = WidgetsTab(store, lazy_sections=True, initial_view_state={"subtab_id": "weather"})
    try:
        tab._retire_widget_section("weather")
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        tab._build_lazy_subtab_content(tab._widget_section_index("reddit"))
        written()
        tab.reddit_show_separators.setChecked(not tab.reddit_show_separators.isChecked())
        tab.flush_pending_changes()
        assert written() == {"widgets.reddit.show_separators": tab.reddit_show_separators.isChecked()}
    finally:
        tab.deleteLater()


def test_a_chosen_surface_material_is_stored(tab, written):
    for section, combo in tab._surface_material_rows.items():
        combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())
        tab.flush_pending_changes()
        assert written() == {f"widgets.{section}.surface_material": combo.currentData()}, section


def test_a_game_no_longer_pinned_does_not_come_back_with_the_library(store, written):
    from ui.tabs.widgets_tab_steam import _apply_abandonment_library_choices

    store.set("widgets.abandonment_issues.pinned_appid", 440)
    tab = WidgetsTab(store)
    try:
        combo = tab.abandonment_issues_pinned_game
        assert combo.currentData() == 440
        _apply_abandonment_library_choices(tab, ((570, "Dota 2"),))
        assert combo.currentData() == 440                        # a stored game the library does not have stays
        combo.setCurrentIndex(combo.findText("Not set"))
        _apply_abandonment_library_choices(tab, ((440, "Team Fortress 2"), (570, "Dota 2")))
        assert combo.currentData() is None
        written()
        tab.flush_pending_changes()
        assert store.get("widgets.abandonment_issues.pinned_appid") is None
    finally:
        tab.deleteLater()


@pytest.mark.parametrize("page", PAGES)
def test_a_page_built_again_has_changed_nothing(store, written, page):
    tab = WidgetsTab(store, lazy_sections=True, initial_view_state={"subtab_id": page})
    try:
        tab._retire_widget_section(page)
        tab._build_lazy_subtab_content(tab._widget_section_index(page))
        written()
        tab._save_settings_now()
        assert written() == {}
    finally:
        tab.deleteLater()


def test_a_page_never_remembered_is_compared_with_the_store():
    stored = {"widgets.a": {"on": True, "size": 3}, "widgets.b": None}
    said = {"widgets.a": {"on": False, "size": 3}, "widgets.b": {"on": True}}
    values = PageValues()
    assert values.changed(said, stored.get) == {"widgets.a.on": False, "widgets.b": {"on": True}}
    values.remember(said)
    assert values.changed(said, stored.get) == {}
    values.remember({"widgets.c": {"on": True}})                  # another page: the first two stay known
    assert values.changed(said, stored.get) == {}
    assert values.changed({"widgets.a": {"on": 0, "size": 3}}, stored.get) == {"widgets.a.on": 0}        # 0 is not off


def test_the_cost_kinds_are_the_contracts_own():
    from tests.test_settings_visualizer_route_write_cost import CONTRACTS
    assert set(CONTRACTS["widget_tick"]) == set(KINDS) and CONTRACTS["widget_tick"]["section_copies"] == 0
