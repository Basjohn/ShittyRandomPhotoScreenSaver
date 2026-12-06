"""Session + production Studio/presence/surface composition; windows and native focus calls recorded, never shown.

The authoritative-frame signal is injected, so these are ownership/event-order checks, not a GPU pixel proof.
"""
import pytest

from engine import settings_session as session
from tests.test_settings_session_l2d_revert import rig  # noqa: F401
from tests.test_studio_exit_single_transition import (
    MODE, _record_settings, _surface_factory, _leave, single_transition_problems,
    recorded, no_gl_checks, popups,  # noqa: F401
)


@pytest.mark.usefixtures("native_core_loaded")
@pytest.mark.parametrize("path,switch", [("close button", False), ("escape", False),
                                       ("window close", False), ("close button", True)])
def test_studio_restores_same_open_session_after_first_frame_and_close(
        rig, recorded, no_gl_checks, popups, monkeypatch, path, switch):
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from ui.studio.settings_link import open_mode_studio
    from tests.test_studio_exit_every_mode import light_adapter
    from ui.studio import settings_link

    second = "spectrum"
    monkeypatch.setattr(settings_link, "studio_adapter", light_adapter)

    rig.manager.set("widgets.family_activation.media", True)
    rig.manager.set("widgets.family_activation.visualizers", True)
    rig.manager.set("widgets.spotify_visualizer.mode", MODE)
    rig.manager.set("widgets.spotify_visualizer.mode_activation", build_visualizer_mode_activation([MODE, second]))
    rig.open()
    active, dialog, manager = rig.engine._settings_session, rig.dialog, rig.engine.display_manager
    dialog._switch_tab(dialog._tab_index_for_key("visualizers"), animate=False)
    record, state = recorded
    _record_settings(dialog, record)
    made = []
    controller = open_mode_studio(dialog.visualizers_tab, MODE, adapter=light_adapter(MODE),
                                  surface_factory=_surface_factory(record, state, made))
    try:
        assert controller.state == "opening" and not controller.presence.concealed
        assert rig.engine._settings_session is active and active.state == session.OPEN
        made[0].presented.emit()
        assert controller.presence.concealed and controller.presence.widget is dialog
        assert rig.engine._settings_session is active and rig.engine._settings_dialog_active
        assert rig.park == [True] and rig.stops == []
        if switch:
            record.recording = True
            controller.request_mode_switch(second)
            assert controller.adapter.mode_id == second and len(made) == 2
            assert controller.presence.concealed and controller.presence.widget is dialog
            made[-1].presented.emit()
            from PySide6.QtCore import QCoreApplication, QEvent
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            QCoreApplication.processEvents()
            record.recording = False
            assert not any("settings" in str(event).lower() for event in record.events), record.events
            record.events.clear()
            assert rig.engine._settings_session is active and rig.park == [True] and rig.stops == []
        record.recording = True
        _leave(controller, made[-1], path)
        record.recording = False
        assert single_transition_problems(record.events) == []
        assert rig.engine._settings_session is active and active.state == session.OPEN
        assert rig.dialog is dialog and rig.engine.display_manager is manager
        assert rig.park == [True] and rig.stops == [] and popups == []
    finally:
        record.recording = False
        if controller.state != "closed":
            controller.close()
        if controller.presence.watch is not None:
            controller.presence.watch.disarm()
