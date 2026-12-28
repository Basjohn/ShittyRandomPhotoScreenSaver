from __future__ import annotations

from core.settings.default_contract import require_canonical_default
from core.settings.defaults import get_default_settings
from rendering.widget_runtime_services import get_runtime_service_spec


def test_reddit_defaults_use_canonical_provider() -> None:
    defaults = get_default_settings()

    assert defaults["widgets"]["reddit"]["provider"] == require_canonical_default(
        "widgets.reddit.provider"
    )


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


def test_reddit_missing_provider_uses_canonical_default() -> None:
    spec = get_runtime_service_spec("reddit")
    assert spec is not None
    service = spec.build("reddit", {"reddit": {"subreddit": "games"}})
    assert getattr(service, "provider_id", None) == require_canonical_default("widgets.reddit.provider")


def test_arctic_shift_applies_to_both_members() -> None:
    widgets = {"reddit": {"provider": "arctic_shift"}, "reddit2": {"subreddit": "Games"}}
    for member in ("reddit", "reddit2"):
        assert get_runtime_service_spec(member).build(member, widgets).provider_id == "arctic_shift"


def test_reddit_settings_shared_source_is_above_both_member_buckets(qt_app, settings_manager):
    from PySide6.QtWidgets import QToolButton
    from ui.tabs.widgets_tab import WidgetsTab
    settings_manager.set("widgets.reddit.provider", "arctic_shift")
    tab = WidgetsTab(settings_manager, lazy_sections=True, initial_view_state={"subtab_id": "reddit"})
    try:
        assert tab.reddit_provider.currentData() == "arctic_shift"
        members = [toggle for toggle in tab.reddit_page._rows.findChildren(QToolButton)
                   if toggle.text() in ("Reddit 1", "Reddit 2")]
        assert len(members) == 2
        # The provider is a family sibling, so either collapsed member keeps it available.
        provider_parent = tab.reddit_provider.parentWidget()
        assert tab.reddit_page._rows.isAncestorOf(provider_parent)
        assert tab.reddit_page._rows.layout().itemAt(0).widget().isAncestorOf(provider_parent)
        for toggle in members:
            assert not toggle._srpss_bucket_body.isAncestorOf(tab.reddit_provider)
        tab.reddit_provider.setCurrentIndex(tab.reddit_provider.findData("public_json"))
        tab.flush_pending_changes()
        assert settings_manager.get("widgets.reddit.provider") == "public_json"
    finally:
        tab.deleteLater()
