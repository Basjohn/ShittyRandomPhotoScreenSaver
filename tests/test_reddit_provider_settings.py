from __future__ import annotations

from core.settings.default_contract import require_canonical_default
from core.settings.defaults import get_default_settings
from core.settings.models import RedditWidgetSettings
from rendering.widget_runtime_services import get_runtime_service_spec


def test_reddit_defaults_use_canonical_provider() -> None:
    defaults = get_default_settings()

    assert defaults["widgets"]["reddit"]["provider"] == require_canonical_default(
        "widgets.reddit.provider"
    )


def test_reddit_widget_settings_round_trip_provider() -> None:
    settings = RedditWidgetSettings.from_mapping(
        {
            "provider": "public_json",
            "subreddit": "python",
            "limit": 7,
        }
    )

    assert settings.provider == "public_json"
    payload = settings.to_dict()
    assert payload["widgets.reddit.provider"] == "public_json"


def test_reddit_widget_settings_round_trip_html_provider() -> None:
    settings = RedditWidgetSettings.from_mapping(
        {
            "provider": "html",
            "subreddit": "python",
            "limit": 7,
        }
    )

    assert settings.provider == "html"
    payload = settings.to_dict()
    assert payload["widgets.reddit.provider"] == "html"


def test_reddit2_inherits_family_provider_from_runtime_service() -> None:
    # E1 slice 2: the Reddit post-provider lifetime is owned by the neutral
    # runtime-service registry (not the QWidget factory). reddit2 with no own
    # provider must inherit the reddit family's provider through that registry.
    spec = get_runtime_service_spec("reddit2")
    assert spec is not None

    widgets_config = {
        "reddit": {"provider": "public_json", "font_family": "Inter", "font_size": 14},
        "reddit2": {"enabled": True, "subreddit": "games", "limit": 5},
    }
    service = spec.build("reddit2", widgets_config)
    assert getattr(service, "provider_id", None) == "public_json"


def test_reddit2_own_provider_overrides_family_inheritance() -> None:
    spec = get_runtime_service_spec("reddit2")
    assert spec is not None
    widgets_config = {
        "reddit": {"provider": "public_json"},
        "reddit2": {"provider": "html"},
    }
    service = spec.build("reddit2", widgets_config)
    assert getattr(service, "provider_id", None) == "html"


def test_reddit_missing_provider_uses_canonical_default() -> None:
    spec = get_runtime_service_spec("reddit")
    assert spec is not None
    service = spec.build("reddit", {"reddit": {"subreddit": "games"}})
    assert getattr(service, "provider_id", None) == require_canonical_default("widgets.reddit.provider")


def test_arctic_shift_round_trips_and_applies_to_both_members() -> None:
    setting = RedditWidgetSettings.from_mapping({"provider": "arctic_shift"})
    assert setting.to_dict()["widgets.reddit.provider"] == "arctic_shift"
    widgets = {"reddit": {"provider": "arctic_shift"}, "reddit2": {"subreddit": "Games"}}
    for member in ("reddit", "reddit2"):
        assert get_runtime_service_spec(member).build(member, widgets).provider_id == "arctic_shift"


def test_reddit_settings_shared_source_is_above_both_member_buckets(qt_app, settings_manager):
    from PySide6.QtWidgets import QToolButton
    from ui.tabs.widgets_tab import WidgetsTab
    settings_manager.set("widgets.reddit.provider", "arctic_shift")
    tab = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": "reddit"})
    try:
        assert tab.reddit_provider_combo.currentData() == "arctic_shift"
        members = [toggle for toggle in tab._reddit_controls_container.findChildren(QToolButton)
                   if toggle.text() in ("Reddit 1", "Reddit 2")]
        assert len(members) == 2
        # The provider is a family sibling, so either collapsed member keeps it available.
        provider_parent = tab.reddit_provider_combo.parentWidget()
        assert tab._reddit_controls_container.isAncestorOf(provider_parent)
        assert tab._reddit_controls_container.layout().itemAt(0).layout().itemAt(0).widget() is provider_parent
        for toggle in members:
            assert not toggle._srpss_bucket_body.isAncestorOf(tab.reddit_provider_combo)
        tab.reddit_provider_combo.setCurrentIndex(tab.reddit_provider_combo.findData("public_json"))
        from ui.tabs.widgets_tab_reddit import save_reddit_settings
        assert save_reddit_settings(tab)[0]["provider"] == "public_json"
    finally:
        tab.deleteLater()
