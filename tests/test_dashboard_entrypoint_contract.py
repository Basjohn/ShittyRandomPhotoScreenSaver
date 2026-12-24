from __future__ import annotations


def test_the_dashboard_starts_the_core_and_opens_no_settings_of_its_own(monkeypatch) -> None:
    """Interaction Mode is on in this build whatever is stored (``effective_interaction_mode``), so nothing is written
    before the application opens its one settings manager."""
    import core.settings.settings_manager as settings_manager
    import main_dashboard

    calls: list[tuple[str, object]] = []

    def _no_manager(*_args, **_kwargs):
        raise AssertionError("the Dashboard's entry must not open the settings")

    monkeypatch.setattr(settings_manager.SettingsManager, "__init__", _no_manager)
    monkeypatch.setattr(main_dashboard, "parse_screensaver_args", lambda: calls.append(("parse", True)))
    def _core_main(*, entrypoint):
        calls.append(("entrypoint", entrypoint))
        return 123

    monkeypatch.setattr(main_dashboard, "core_main", _core_main)

    result = main_dashboard.main()

    assert calls == [("parse", True), ("entrypoint", "main_dashboard")]
    assert result == 123


def test_dashboard_identity_is_resolved_without_constructing_settings(monkeypatch) -> None:
    import sys

    import core.settings.settings_manager as settings_manager
    from core.product import DASHBOARD, SCREENSAVER, current_product

    def _no_manager(*_args, **_kwargs):
        raise AssertionError("asking which product runs must not open the settings")

    monkeypatch.setattr(settings_manager.SettingsManager, "__init__", _no_manager)

    monkeypatch.setattr(sys, "argv", ["SRPSS.exe"])
    assert current_product() is SCREENSAVER

    monkeypatch.setattr(sys, "argv", ["SRPSS_Dashboard.exe"])
    assert current_product() is DASHBOARD
