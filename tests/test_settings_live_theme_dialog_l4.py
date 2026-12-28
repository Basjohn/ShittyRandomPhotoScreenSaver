"""Real asynchronous dialog close resolves the stored theme before the catalogue is released."""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from tests.test_settings_session_l2d_revert import rig as dialog_rig  # noqa: F401
from ui.settings_theme_spec import DEFAULT_DARK_SETTINGS_THEME
from ui.widget_theme_spec import DEFAULT_DARK_WIDGET_THEME
from tests.test_settings_live_theme_l4 import _light_theme


@pytest.mark.qt
@pytest.mark.parametrize("via_ui", [False, True])
def test_a_selection_survives_real_dialog_destruction(dialog_rig, tmp_path, via_ui):
    from PySide6.QtCore import Qt
    from ui.appearance_active import get_active_appearance
    from ui.appearance_catalog import appearance_filename, get_current_appearance_catalog
    from ui.appearance_projection import appearance_from_projections
    from ui.appearance_theme import save_appearance_file
    from ui.widget_theme_active import get_active_widget_theme

    themes = tmp_path / "themes"
    for name, widget in (("first", DEFAULT_DARK_WIDGET_THEME), ("second", _light_theme())):
        theme = appearance_from_projections(replace(DEFAULT_DARK_SETTINGS_THEME, name=name), widget,
                                            theme_id=f"srpss:{name}", name=name.title())
        save_appearance_file(theme, themes / appearance_filename(theme.theme_id))
    rig = dialog_rig
    base = rig.dialog_cls

    class ThemedDialog(base):
        def __init__(self, *args, **kwargs):
            kwargs["themes_directory"] = themes
            super().__init__(*args, **kwargs)

    rig.dialog_cls = ThemedDialog
    rig.manager.set("appearance.selected_id", "srpss:first")
    manager = rig.engine.display_manager
    order = []
    manager.replace_widgets_snapshots = lambda: order.append("snapshot")
    manager.apply_live_theme_typography = lambda: order.append("typography")
    manager.apply_live_card_chrome = lambda: order.append("chrome")
    manager.apply_live_family_appearance = lambda *args, **kwargs: order.append("families")
    manager.expanded_overlays = SimpleNamespace(publish=lambda: order.append("overlays"))
    manager.apply_live_hud_presentation = lambda **kwargs: None
    manager.renew_live_presentation = lambda fade: order.append("renew") or ()      # the close renews every family instead
    manager.finish_live_presence = lambda admitted: order.append("finish")
    try:
        rig.open()
        assert get_current_appearance_catalog().entry_by_id("srpss:second") is not None
        first_widget = get_active_widget_theme()
        if via_ui:
            view = rig.dialog._get_tab_instance("themes").theme_list
            view.setCurrentRow(next(row for row in range(view.count())
                                    if view.item(row).data(Qt.ItemDataRole.UserRole) == "srpss:second"))
            assert get_active_widget_theme().colors == _light_theme().colors
        else:
            # A store-only writer does not activate anything while the dialog is open.
            rig.manager.set("appearance.selected_id", "srpss:second")
            assert get_active_widget_theme() == first_widget
        destroyed = []
        rig.dialog.destroyed.connect(lambda: destroyed.append(get_active_appearance().name))
        rig.dialog.close()
        # The never-shown QDialog has no visible-window completion; deliver the same public completion signal after
        # running the real closeEvent. The session then runs its queued close/flush and real destruction barrier.
        rig.dialog.finished.emit(0)
        rig.drain()
        assert rig.manager.get("appearance.selected_id") == "srpss:second"
        for _ in range(4):
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            QCoreApplication.processEvents()
            rig.drain()
        assert destroyed == ["Second"]
        assert rig.engine._settings_session is None
        assert rig.stops == []
        assert "typography" in order and "renew" in order and "families" not in order
        assert get_active_widget_theme().colors == _light_theme().colors
        remaining = get_current_appearance_catalog()
        assert remaining.entry_by_id("srpss:second") is not None
        assert remaining.entry_by_id("srpss:first") is None
    finally:
        from shiboken6 import isValid
        if rig.dialog is not None and not isValid(rig.dialog):
            rig.dialog = None
