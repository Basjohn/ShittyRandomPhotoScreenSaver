"""Real asynchronous dialog close resolves linked selections before catalogue release."""
from dataclasses import replace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from tests.test_settings_session_l2d_revert import rig as dialog_rig  # noqa: F401
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME
from tests.test_settings_live_theme_l4 import _light_theme


@pytest.mark.qt
@pytest.mark.parametrize("via_ui", [False, True])
def test_linked_selection_survives_real_dialog_destruction(dialog_rig, tmp_path, monkeypatch, via_ui):
    from ui import settings_theme_catalog as settings_catalog, widget_theme_catalog as widget_catalog
    from ui.settings_theme_io import save_settings_theme_file
    from ui.widget_theme_io import save_widget_theme_file
    from ui.settings_theme_runtime import get_active_settings_theme, set_active_settings_theme
    from ui.widget_theme_active import get_active_widget_theme, set_active_widget_theme

    prior_settings, prior_widget = get_active_settings_theme(), get_active_widget_theme()
    monkeypatch.setattr(settings_catalog, "_current_settings_theme_catalog", settings_catalog.get_current_settings_theme_catalog())
    monkeypatch.setattr(widget_catalog, "_current_widget_theme_catalog", widget_catalog.get_current_widget_theme_catalog())
    themes = tmp_path / "themes"
    for name, widget in (("first", DEFAULT_DARK_WIDGET_THEME), ("second", _light_theme())):
        save_settings_theme_file(replace(DEFAULT_DARK_SETTINGS_THEME, name=name.title()), themes / f"{name}.srtheme")
        save_widget_theme_file(replace(widget, theme_id=name, name=name.title(),
                                       linked_settings_theme_id=f"file:{name}.srtheme"),
                               themes / "widgets" / f"{name}.srwtheme")
    rig = dialog_rig
    base = rig.dialog_cls

    class ThemedDialog(base):
        def __init__(self, *args, **kwargs):
            kwargs["themes_directory"] = themes
            super().__init__(*args, **kwargs)

    rig.dialog_cls = ThemedDialog
    rig.manager.set("ui.settings_theme_selection", "file:first.srtheme")
    rig.manager.set("widget_theme.keep_synced", True)
    manager = rig.engine.display_manager
    order = []
    manager.replace_widgets_snapshots = lambda: order.append("snapshot")
    manager.apply_live_theme_typography = lambda: order.append("typography")
    manager.apply_live_card_chrome = lambda: order.append("chrome")
    manager.apply_live_family_appearance = lambda *args, **kwargs: order.append("families")
    manager.apply_live_expanded_overlays = lambda: order.append("overlays")
    manager.apply_live_hud_presentation = lambda **kwargs: None
    manager.renew_live_presentation = lambda: order.append("renew") or ()      # the close renews every family instead
    manager.finish_live_presence = lambda admitted: order.append("finish")
    try:
        rig.open()
        assert settings_catalog.get_current_settings_theme_catalog().entry_by_id("file:second.srtheme") is not None
        first_widget = get_active_widget_theme()
        if via_ui:
            page = rig.dialog._get_tab_instance("themes")
            selection = next(entry.theme_id for entry in widget_catalog.get_current_widget_theme_catalog().entries
                             if entry.theme.name == "Second")
            page._select_widget_theme_id(selection)
            assert get_active_widget_theme().colors == _light_theme().colors
        else:
            # A store-only writer does not activate anything while the dialog is open.
            rig.manager.set("ui.settings_theme_selection", "file:second.srtheme")
            assert get_active_widget_theme() == first_widget
        destroyed = []
        rig.dialog.destroyed.connect(lambda: destroyed.append(get_active_settings_theme().name))
        rig.dialog.close()
        # The never-shown QDialog has no visible-window completion; deliver the same public completion signal after
        # running the real closeEvent. The session then runs its queued close/flush and real destruction barrier.
        rig.dialog.finished.emit(0)
        rig.drain()
        assert rig.manager.get("ui.settings_theme_selection") == "file:second.srtheme"
        for _ in range(4):
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            QCoreApplication.processEvents()
            rig.drain()
        assert destroyed == ["Second"]
        assert rig.engine._settings_session is None
        assert rig.stops == []
        assert "typography" in order and "renew" in order and "families" not in order
        assert get_active_widget_theme().colors == _light_theme().colors
        remaining = settings_catalog.get_current_settings_theme_catalog()
        assert remaining.entry_by_id("file:second.srtheme") is not None
        assert remaining.entry_by_id("file:first.srtheme") is None
    finally:
        from shiboken6 import isValid
        if rig.dialog is not None and not isValid(rig.dialog):
            rig.dialog = None
        set_active_settings_theme(prior_settings)
        set_active_widget_theme(prior_widget)
