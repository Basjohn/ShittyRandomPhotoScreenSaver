"""An open Settings session dims every display behind a bold centred PAUSED (operator, 6 Dec).

The overlay is a scene layer (``DisplayScene.qml`` ``settingsPausedOverlay``) the session's park edges drive
(``DisplayManager.set_settings_session_park`` -> ``QuickSceneController.set_settings_paused``): it fades in over
``SETTINGS_PAUSED_FADE_IN_S`` when Settings opens and out over ``RENEWAL_FADE_IN_S`` with the exit's renewal. Pixels are
read from a real composed display drawn by the process's hidden native host (no window is shown, mapped or grabbed:
``tests.test_settings_live_pixels_l2``'s harness). Gates are relations between frames, nothing pinned.
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from engine.display_manager import RENEWAL_FADE_IN_S, SETTINGS_PAUSED_FADE_IN_S
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import REBUILD, frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import (  # noqa: F401  (fixtures)
    _another,
    _deliver,
    _differs,
    _outside_differs,
    _settle,
    composed_scene,
)
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)


def _wait(app, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    _settle(app)


def _label_rect(display):
    """The PAUSED label's rectangle in device pixels (x0, y0, x1, y1)."""
    label = display.root.findChild(type(display.root), "settingsPausedLabel")
    if label is None:
        from PySide6.QtQuick import QQuickItem

        label = display.root.findChild(QQuickItem, "settingsPausedLabel")
    assert label is not None
    top_left = label.mapToItem(display.root, 0.0, 0.0)
    x0, y0 = int(top_left.x() * display.dpr), int(top_left.y() * display.dpr)
    return x0, y0, x0 + int(label.width() * display.dpr), y0 + int(label.height() * display.dpr)


def _luma(frame):
    return frame[..., :3].astype(float).mean(axis=2)


# --- the edges on the real manager -----------------------------------------------------------------------------------------

def _roots(m):
    return [unit.runtime.scene_controller._scene_root for unit in m.manager.displays]


def test_settings_open_pauses_every_display_and_the_close_fades_it_out_with_the_renewal(frig):
    m = frig
    assert all(root.property("settingsPaused") is False for root in _roots(m))
    m.rig.open()
    _deliver()
    for root in _roots(m):
        assert root.property("settingsPaused") is True
        assert root.property("settingsPausedFadeMs") == int(round(SETTINGS_PAUSED_FADE_IN_S * 1000))
    _close(m.rig)
    assert m.rig.stops == []
    for root in _roots(m):
        assert root.property("settingsPaused") is False
        assert root.property("settingsPausedFadeMs") == int(round(RENEWAL_FADE_IN_S * 1000))


def test_a_refusal_after_the_unpark_shows_paused_again_for_the_fallback(frig):
    from engine.display_manager import DisplayManager

    m = frig
    m.monkeypatch.setattr(DisplayManager, "finish_live_presence",
                          lambda self, admitted: (_ for _ in ()).throw(RuntimeError("synthetic")))
    m.rig.open()
    _deliver()
    _close(m.rig)
    assert m.rig.stops == REBUILD
    assert all(root.property("settingsPaused") is True for root in _roots(m))     # re-parked for the rebuild


# --- the pixels ------------------------------------------------------------------------------------------------------------

def test_the_open_session_dims_the_display_behind_a_centred_paused_and_the_close_returns_every_pixel(composed_scene):
    sc = composed_scene
    display = sc.display
    before = display.grab()
    sc.rig.open()
    _deliver()
    _wait(sc.app, SETTINGS_PAUSED_FADE_IN_S + 0.3)
    opened = display.grab()
    x0, y0, x1, y1 = _label_rect(display)
    assert x0 < display.root.width() / 2 * display.dpr < x1 and y0 < display.root.height() / 2 * display.dpr < y1
    outside = np.ones(before.shape[:2], dtype=bool)
    outside[y0:y1, x0:x1] = False
    dimmed = _luma(opened)[outside].mean()
    assert dimmed < _luma(before)[outside].mean() * 0.7, "the display is not dimmed while Settings is open"
    # The label: bright strokes well above the dimmed picture around it.
    assert (_luma(opened)[y0:y1, x0:x1] > dimmed + 80).mean() > 0.05, "no bright PAUSED strokes in the label"
    _close(sc.rig)
    assert sc.rig.stops == []
    _wait(sc.app, RENEWAL_FADE_IN_S + 0.6)
    after = display.grab()
    assert not _differs(before, after), "the frame after the close is not the frame before the session"


def test_negative_control_without_the_paused_edge_the_open_frame_is_not_dimmed(composed_scene, monkeypatch):
    from engine.display_manager import DisplayManager

    monkeypatch.setattr(DisplayManager, "_project_settings_paused", lambda self, paused: None)
    sc = composed_scene
    before = sc.display.grab()
    sc.rig.open()
    _deliver()
    _wait(sc.app, SETTINGS_PAUSED_FADE_IN_S + 0.3)
    assert not _differs(before, sc.display.grab())
    _close(sc.rig)


def test_an_edit_while_paused_still_shows_through_the_dim_and_only_on_its_widget(composed_scene):
    sc = composed_scene
    sc.rig.open()
    _deliver()
    _wait(sc.app, SETTINGS_PAUSED_FADE_IN_S + 0.3)
    paused = sc.display.grab()
    key = "widgets.clock.color"
    sc.store.set(key, _another(sc.store.get(key), "colour"))
    _deliver()
    edited = sc.display.grab()
    assert _differs(paused, edited, sc.display.rect("clock")), "the edit does not show through the PAUSED dim"
    assert not _outside_differs(paused, edited, sc.display, ["clock"])
    _close(sc.rig)
    assert sc.rig.stops == []
