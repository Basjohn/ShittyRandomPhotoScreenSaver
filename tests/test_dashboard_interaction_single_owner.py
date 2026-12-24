"""AC-22: Settings, Guided Setup and the runtime take "Interaction Mode is always on" from the running product.

The rule has one owner (``core.product``: ``interaction_mode_forced``); no surface compares the store's application name
with a literal. The tests decouple the two on purpose (an injected manager whose name says the opposite of the product)
and require every surface to follow the product.
"""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from core.settings.settings_manager import SettingsManager
from tests._products import DASHBOARD, SCREENSAVER, run_as

pytestmark = pytest.mark.qt


def _surfaces(manager):
    """(Display tab locked, Display tab shows on, Display tab saves, Guided Setup locked, its summary, runtime)."""
    from engine.display_manager import DisplayManager
    from tests._display_manager_doubles import bare_display_manager
    from ui.onboarding.basic_pages import InteractionPage
    from ui.onboarding.state import current_setup_summary
    from ui.tabs.display_tab import DisplayTab

    manager.set("input.interaction_mode", False)
    tab = DisplayTab(manager)
    try:
        locked = not tab.interaction_mode_check.isEnabled()
        shown_on = tab.interaction_mode_check.isChecked()
        tab._save_settings()
        saved_on = manager.get("input.interaction_mode") is True
    finally:
        tab.deleteLater()
    manager.set("input.interaction_mode", False)
    page = InteractionPage(manager)
    guided = not page.group.button(0).isEnabled()
    page.deleteLater()
    summary = current_setup_summary(manager)
    runtime = DisplayManager._interaction_mode_enabled(bare_display_manager(settings_manager=manager))
    return locked, shown_on, saved_on, guided, bool(summary.get("interaction")), runtime


@pytest.mark.parametrize("mc_build, application", [(True, "Screensaver"), (False, "Dashboard")])
def test_every_surface_follows_the_product_not_the_store_name(tmp_path, monkeypatch, mc_build, application):
    QApplication.instance() or QApplication([])
    run_as(monkeypatch, DASHBOARD if mc_build else SCREENSAVER)
    manager = SettingsManager(application=application, storage_base_dir=tmp_path)
    assert _surfaces(manager) == (mc_build,) * 6
