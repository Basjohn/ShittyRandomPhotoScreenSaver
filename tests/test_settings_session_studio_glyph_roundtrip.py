"""Live -> Studio from the Visualizer's glyph -> back to live by closing the Studio and Settings (operator, 6 Dec).

The glyph's request is the Studio launch target (``DisplayManager`` emits ``settings_target_requested`` with
``make_studio_launch_target``: ``tests/test_visualizer_studio_glyph_routing.py``). Here the real display manager (two
offscreen displays, never shown; the host binding tests' Visualizer stand-in) and the production Settings dialog (never
shown) take that target through the real session: PAUSED fades in first with the displays' input held, the dialog is
built once it is up and opens the Studio one turn after its show (the production window surface, its show recorded),
the Studio closes back onto the same open session, Settings closes, and the displays come back through the exit's
renewal: no full stop, the overlay gone, every reveal gate open, the Visualizer unparked under a renewed owner, the
input hold gone, no dialog or Studio window left.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from engine import display_manager as dm
from engine import settings_session as s
from tests.test_settings_exit_renewal import _gates
from tests.test_settings_live_apply_l2b_manager import two_displays  # noqa: F401  (fixture)
from tests.test_settings_live_edit_l2c import _deliver, real_rig  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import _as_after_the_startup_reveal
from tests.test_settings_live_visualizer_presence_l3b import _admit_at_start, _running, vrig  # noqa: F401  (fixture)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)
from tests.test_settings_session_l2d_revert import _never_shown_dialog_class
from tests.test_studio_exit_every_mode import light_adapter
from tests.test_studio_exit_single_transition import (  # noqa: F401  (fixtures)
    MODE, _leave, _record_settings, _surface_factory, no_gl_checks, popups, recorded, single_transition_problems,
)

#: The product's value, read before any fixture replaces it (``real_rig`` makes the fades immediate).
PAUSED_FADE_MS = dm.SETTINGS_PAUSED_FADE_MS


def _overlay(manager):
    return {round(float(unit.runtime.scene_controller._scene_root.property("settingsPausedOpacity")), 3)
            for unit in manager.displays}


def _settle_as_a_used_profile(settings) -> None:
    """A profile whose mode page has been opened before stores what that page hydrates to (the Visualizers tab's
    ``_prepare_mode_hydration_config``, whatever slot the store references). A fresh test store pairs canonical
    defaults with its slot reference, so the page's first construction would write the difference and make the close
    an apply; a real profile's does not."""
    from copy import deepcopy
    from core.settings.visualizer_presets import apply_preset_to_config, resolve_preset_index_from_mapping

    section = deepcopy(settings.get_widgets_map()["spotify_visualizer"])
    section["mode"] = MODE
    settings.set("widgets.spotify_visualizer",
                 apply_preset_to_config(MODE, resolve_preset_index_from_mapping(MODE, section), section))


def _activate_the_persisted_widget_theme(settings) -> None:
    """The engine's start-up step (``ScreensaverEngine`` before any runtime): the store's Widget theme is active before
    the session reads its begin state, as in a running saver (the conftest restores the process-wide theme after)."""
    from ui.settings_theme_catalog import read_persisted_theme_id
    from ui.settings_theme_paths import resolve_settings_themes_directory
    from ui.widget_theme_paths import resolve_widget_themes_directory
    from ui.widget_theme_selection import activate_persisted_widget_theme

    activate_persisted_widget_theme(settings, resolve_widget_themes_directory(resolve_settings_themes_directory()),
                                    settings_theme_id=read_persisted_theme_id(settings))


@pytest.fixture
def studio_rig(vrig, recorded, no_gl_checks, popups, tmp_path):  # noqa: F811
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    from ui.studio import settings_link

    m = vrig
    m.monkeypatch.setattr(dm, "SETTINGS_PAUSED_FADE_MS", PAUSED_FADE_MS)
    m.rig.dialog_cls = _never_shown_dialog_class()
    m.rig.manager.set("sources.folders", [str(tmp_path)])
    m.rig.manager.set("widgets.spotify_visualizer.mode", MODE)
    m.rig.manager.set("widgets.spotify_visualizer.mode_activation", build_visualizer_mode_activation([MODE]))
    _settle_as_a_used_profile(m.rig.manager)
    _activate_the_persisted_widget_theme(m.rig.manager)
    record, state = recorded
    made: list = []
    real_open = settings_link.open_mode_studio

    def open_recorded(tab, mode_id, **kwargs):
        """The production entry point the dialog's ``open_initial_studio`` calls; its window is recorded, never shown."""
        kwargs.setdefault("adapter", light_adapter(mode_id))
        kwargs.setdefault("surface_factory", _surface_factory(record, state, made))
        return real_open(tab, mode_id, **kwargs)

    m.monkeypatch.setattr(settings_link, "open_mode_studio", open_recorded)
    m.monkeypatch.setattr(settings_link, "studio_adapter", light_adapter)
    m.record, m.made, m.popups = record, made, popups
    yield m
    dialog = m.rig.dialog
    if dialog is not None:
        import shiboken6
        if shiboken6.isValid(dialog):
            dialog._closing = True
            dialog.deleteLater()
    QCoreApplication.processEvents()
    m.rig.manager.flush(timeout=5.0)


def _turns():
    for _ in range(3):
        QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


@pytest.mark.usefixtures("native_core_loaded")
def test_live_to_studio_by_the_glyph_and_back_to_live_by_closing_the_studio_and_settings(studio_rig):
    import shiboken6
    from ui.settings_launch_targets import make_studio_launch_target
    from ui.studio.controller import StudioController

    m = studio_rig
    owner = _admit_at_start(m)
    _as_after_the_startup_reveal(m.manager)                              # a running saver's displays
    assert owner is not None and _overlay(m.manager) == {0.0} and _gates(m) == {1.0}

    m.rig.open(target=make_studio_launch_target(MODE, {}))              # the glyph's request
    session = m.rig.engine._settings_session
    fade = m.manager._settings_paused_fade
    assert fade is not None and fade.is_started
    fade._timeline.pause()
    assert session.state == s.OPENING and session.dialog is None and m.made == []
    assert m.manager._settings_input_hold is not None                    # no modal dialog yet: the fade holds input
    fade._timeline.setCurrentTime(PAUSED_FADE_MS)                        # PAUSED is up: the dialog is built and shown
    dialog = session.dialog
    assert session.state == s.OPEN and dialog is not None and m.manager._settings_input_hold is None
    _record_settings(dialog, m.record)
    m.rig.drain()                                                        # open_initial_studio, one turn after the show
    assert len(m.made) == 1
    controller = StudioController.active()
    assert controller is not None and controller.adapter.mode_id == MODE
    m.made[0].presented.emit()                                           # the Studio's first frame reached the screen
    assert controller.presence.concealed and controller.presence.widget is dialog
    assert _overlay(m.manager) == {1.0} and m.manager._settings_session_parked and m.rig.stops == []

    m.record.recording = True
    _leave(controller, m.made[0], "close button")                        # closing the Studio
    m.record.recording = False
    assert single_transition_problems(m.record.events) == []
    assert m.rig.engine._settings_session is session and session.state == s.OPEN and m.rig.dialog is dialog
    assert m.rig.stops == [] and m.popups == []

    _close(m.rig)                                                        # closing Settings
    _deliver()
    _turns()
    assert m.rig.stops == [] and m.rig.engine._settings_session is None  # back to live without a full stop
    assert _overlay(m.manager) == {0.0} and _gates(m) == {1.0}
    assert not m.manager._settings_session_parked and m.manager._settings_input_hold is None
    renewed = _running(m)
    assert renewed is not None and renewed is not owner                  # the exit's renewal: a fresh Visualizer owner
    assert StudioController.active() is None and not shiboken6.isValid(dialog)
