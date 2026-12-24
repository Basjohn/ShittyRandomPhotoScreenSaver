"""The Sources tab describes wallpaper feeds as they currently work."""

from __future__ import annotations


def test_pool_action_describes_preserving_custom_sources(qt_app, tmp_path) -> None:
    from core.settings.settings_manager import SettingsManager
    from ui.tabs.sources_tab import SourcesTab

    settings = SettingsManager(
        organization="TestOrg",
        application="SourcesTabFeedText",
        storage_base_dir=tmp_path,
    )
    from sources.rss.pools import write_pool_selection, WallpaperPoolSelection
    write_pool_selection(settings, WallpaperPoolSelection(False, (), "latest"))
    tab = SourcesTab(settings)
    try:
        tip = tab.just_make_it_work_btn.toolTip()
        assert "pools" in tip
        assert "feeds" in tip and "folders" in tip and "kept" in tip
        assert "Flickr" not in tip and "Wikimedia" not in tip
        assert tab.rss_ratio_label.text().endswith("% Feeds")
        tab.ratio_slider.setValue(70)
        assert tab.rss_ratio_label.text() == "30% Feeds"
    finally:
        tab.deleteLater()


def test_sources_are_two_closed_buckets_with_counts_and_the_ratio_below_both(qt_app, tmp_path) -> None:
    from core.settings.settings_manager import SettingsManager
    from ui.tabs.sources_tab import SourcesTab
    from ui.widgets.outlined_button import OutlinedButton

    settings = SettingsManager(organization="TestOrg", application="SourcesTabBuckets", storage_base_dir=tmp_path)
    from sources.rss.pools import write_pool_selection, WallpaperPoolSelection
    write_pool_selection(settings, WallpaperPoolSelection(False, (), "latest"))
    settings.set("sources.folders", ["C:/Wallpapers", r"D:\More"])
    settings.set("sources.rss_feeds", ["https://example.test/feed.xml"])
    tab = SourcesTab(settings)
    try:
        assert not tab.folders_toggle.isChecked() and not tab.feeds_toggle.isChecked()
        assert tab.folders_toggle.text().endswith("2")
        assert tab.feeds_toggle.text().endswith("1 ON")
        # One accordion: opening one closes the other.
        tab.folders_toggle.setChecked(True)
        tab.feeds_toggle.setChecked(True)
        assert not tab.folders_toggle.isChecked()

        def y(widget):
            return widget.mapTo(tab, widget.rect().topLeft()).y()

        from tests._invisible_windows import keep_off_screen

        tab.resize(900, 900)
        keep_off_screen(tab).show()  # a real layout pass, never visible
        qt_app.processEvents()
        assert y(tab.folders_toggle) < y(tab.feeds_toggle) < y(tab.ratio_frame)
        # Painted, seam-free action buttons in the Sources look.
        assert isinstance(tab.add_folder_btn, OutlinedButton) and tab.add_folder_btn._role == "source"
        assert isinstance(tab.rss_save_dir_btn, OutlinedButton)
        # What the option does: every kept feed image is copied.
        assert "All" in tab.rss_save_to_disk.text() and "Disk" in tab.rss_save_to_disk.text()
    finally:
        tab.deleteLater()


def test_an_address_stored_without_its_scheme_is_a_feed_and_an_empty_one_is_nothing(qt_app, tmp_path) -> None:
    """An import or an edited store can hold one; the list once took it for a pool and the tab was not built."""
    from core.settings.settings_manager import SettingsManager
    from sources.rss.pools import WallpaperPoolSelection, online_source_count, write_pool_selection
    from ui.tabs.online_source_rows import KEY_ROLE, KIND_ROLE, NAME_ROLE
    from ui.tabs.sources_tab import SourcesTab

    settings = SettingsManager(organization="TestOrg", application="SourcesTabBareAddress", storage_base_dir=tmp_path)
    write_pool_selection(settings, WallpaperPoolSelection(True, ("wallhaven.nature",), "latest"))
    settings.set("sources.rss_feeds", ["example.test/feed", "", "https://www.example.test/other/"])
    tab = SourcesTab(settings)
    try:
        rows = [tab.rss_list.item(row) for row in range(tab.rss_list.count())]
        assert [(item.data(KEY_ROLE), item.data(KIND_ROLE)) for item in rows] == [
            ("example.test/feed", "feed"), ("https://www.example.test/other/", "feed"), ("wallhaven.nature", "pool")]
        assert [item.data(NAME_ROLE) for item in rows[:2]] == ["example.test/feed", "example.test/other"]
        assert online_source_count(settings) == 3
    finally:
        tab.deleteLater()
