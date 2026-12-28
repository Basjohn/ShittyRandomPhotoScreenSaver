"""Compose runtime Edit cancellation and the Settings/Guided Setup Arrange owners; nothing shown."""
from tests.test_settings_session_l2d_revert import rig  # noqa: F401
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401


def test_settings_cancels_runtime_edit_before_layout_or_guided_setup_owns_a_draft(rig, two_displays, monkeypatch):
    from tests.test_arrange_unsaved_prompt import _layout_with_draft, _answer, _drag_first_box

    from engine import paused_overlay

    # The dialog is built once PAUSED is up (fade-first open); an immediate fade builds it inside rig.open().
    monkeypatch.setattr(paused_overlay, "SETTINGS_PAUSED_FADE_MS", 0)
    monkeypatch.setattr(paused_overlay, "PAUSED_GLOW_PULSE_MS", 0)
    manager = two_displays
    rig.manager.set("display.show_on_monitors", "ALL")
    rig.manager.set("widgets.family_activation.clocks", True)
    rig.manager.set("widgets.clock.monitor", "ALL")
    rig.manager.set("widgets.clock2.monitor", "ALL")
    assert manager._start_quick_custom_layout_session(manager.displays[0])
    runtime_edit = manager._quick_custom_layout_owner
    assert runtime_edit.is_active
    rig.engine.display_manager = manager
    rig.engine.pause_owner.bind(manager)               # the engine binds its live generation to the pause owner
    rig.open()
    dialog, active = rig.dialog, rig.engine._settings_session
    assert not runtime_edit.is_active and rig.stops == []
    # The runtime fixture exposes the same QScreen twice to build two hidden units. Arrange inventories physical
    # screens by identity, so give its real provider the distinct screen rather than that artificial duplicate.
    from PySide6.QtGui import QGuiApplication
    screen = QGuiApplication.screens()[0]
    monkeypatch.setattr(QGuiApplication, "screens", staticmethod(lambda: [screen]))
    monkeypatch.setattr(dialog, "isVisible", lambda: True)
    _, layout = _layout_with_draft(dialog)
    asked = []
    _answer(monkeypatch, ["stay"], asked)
    dialog.run_guided_setup()
    assert dialog._guided_setup_panel is None and layout.model.pending
    assert len(asked) == 1 and not runtime_edit.is_active
    _answer(monkeypatch, ["discard"], asked)
    dialog.run_guided_setup()
    panel = dialog._guided_setup_panel
    assert panel is not None and not layout.model.pending and not runtime_edit.is_active
    try:
        panel.show_page("arrange")
        wizard_arrange = panel.pages["arrange"][0]
        _drag_first_box(wizard_arrange)
        assert wizard_arrange.model.pending and not layout.model.pending and not runtime_edit.is_active
        assert rig.engine._settings_session is active and rig.dialog is dialog
        assert rig.engine.display_manager is manager and rig.stops == []
    finally:
        panel.close_setup(False)
