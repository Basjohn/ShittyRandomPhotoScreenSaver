"""An open Settings session dims every display behind a bold centred PAUSED (operator, 6 Dec).

The overlay is a scene layer (``DisplayScene.qml`` ``settingsPausedOverlay``) written frame by frame, never animated in
QML. The session's park fades it in with the start-up reveal's coordinator, one GUI turn after the park so the dialog
has shown (``DisplayManager._fade_settings_paused``: a hold, then one eased scalar); a renewed exit lifts it with the
exit's coordinated reveal as the renewed widgets' gate opens (overlay = 1 - gate; that reveal's order and timing are
stepped in ``tests/test_settings_exit_renewal.py``). Pixels are read from a real composed display drawn by the process's
hidden native host (no window is shown, mapped or grabbed: ``tests.test_settings_live_pixels_l2``'s harness). Gates are
relations between frames, nothing pinned.
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from engine import display_manager as dm
from tests.test_settings_live_edit_l2c import real_rig  # noqa: F401  (fixture)
from tests.test_settings_live_family_presence_l3a import REBUILD, frig, two_displays  # noqa: F401  (fixtures)
from tests.test_settings_live_pixels_l2 import (  # noqa: F401  (fixtures)
    _another,
    _deliver,
    _differs,
    _outside_differs,
    _where,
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
    from PySide6.QtQuick import QQuickItem

    label = display.root.findChild(QQuickItem, "settingsPausedLabel")
    assert label is not None
    top_left = label.mapToItem(display.root, 0.0, 0.0)
    x0, y0 = int(top_left.x() * display.dpr), int(top_left.y() * display.dpr)
    return x0, y0, x0 + int(label.width() * display.dpr), y0 + int(label.height() * display.dpr)


def _luma(frame):
    return frame[..., :3].astype(float).mean(axis=2)


#: The product's values, read before any fixture replaces them (the rigs make both fades immediate).
PAUSED_FADE_DELAY_MS, PAUSED_FADE_MS = dm.SETTINGS_PAUSED_FADE_DELAY_MS, dm.SETTINGS_PAUSED_FADE_MS


def _paused_in(sc):
    """Open the session and let the PAUSED fade run to its end."""
    sc.rig.open()
    sc.rig.drain()
    _wait(sc.app, (PAUSED_FADE_DELAY_MS + PAUSED_FADE_MS) / 1000.0 + 0.3)


# --- the edges on the real manager -----------------------------------------------------------------------------------------

def _roots(m):
    return [unit.runtime.scene_controller._scene_root for unit in m.manager.displays]


def _overlay(m):
    return {round(float(root.property("settingsPausedOpacity")), 3) for root in _roots(m)}


def _real_paused_fade(m):
    m.monkeypatch.setattr(dm, "SETTINGS_PAUSED_FADE_DELAY_MS", PAUSED_FADE_DELAY_MS)
    m.monkeypatch.setattr(dm, "SETTINGS_PAUSED_FADE_MS", PAUSED_FADE_MS)


def test_settings_open_brings_paused_in_on_every_display_and_the_exit_reveal_lifts_it(frig):
    m = frig
    assert _overlay(m) == {0.0}
    m.rig.open()
    assert _overlay(m) == {0.0}                     # nothing in the open's own turn: the dialog builds and shows there
    m.rig.drain()
    assert _overlay(m) == {1.0}
    _close(m.rig)
    assert m.rig.stops == [] and _overlay(m) == {0.0}


def test_the_open_holds_then_fades_paused_in_as_one_eased_scalar(frig):
    m = frig
    _real_paused_fade(m)
    m.rig.open()
    fade = m.manager._settings_paused_fade
    assert fade is not None and not fade.is_started
    m.rig.drain()
    assert fade.is_started
    fade._timeline.pause()
    fade._timeline.setCurrentTime(PAUSED_FADE_DELAY_MS - 1)
    assert _overlay(m) == {0.0}                     # the hold
    fade._timeline.setCurrentTime(PAUSED_FADE_DELAY_MS + PAUSED_FADE_MS // 2)
    (half,) = _overlay(m)
    assert half == pytest.approx(0.5, abs=0.01)     # InOutCubic's midpoint: eased, one value on every display
    fade._timeline.setCurrentTime(PAUSED_FADE_DELAY_MS + PAUSED_FADE_MS)
    assert _overlay(m) == {1.0} and m.manager._settings_paused_fade is None
    _close(m.rig)


def test_an_unpark_without_a_renewal_lifts_paused_with_its_own_fade(frig):
    """An abandoned open unparks without renewing anything: no exit reveal, the overlay fades out alone."""
    m = frig
    m.manager.set_settings_session_park(True)
    m.rig.drain()
    assert _overlay(m) == {1.0}
    m.manager.set_settings_session_park(False)
    assert m.manager._settings_paused_fade is not None
    m.rig.drain()
    assert _overlay(m) == {0.0}


def test_a_refusal_after_the_unpark_shows_paused_again_for_the_fallback(frig):
    m = frig
    m.monkeypatch.setattr(dm.DisplayManager, "finish_live_presence",
                          lambda self, admitted: (_ for _ in ()).throw(RuntimeError("synthetic")))
    m.rig.open()
    m.rig.drain()
    _close(m.rig)
    assert m.rig.stops == REBUILD and _overlay(m) == {1.0}          # re-parked for the rebuild


# --- the pixels ------------------------------------------------------------------------------------------------------------

def _outside_label(display, shape):
    x0, y0, x1, y1 = _label_rect(display)
    mask = np.ones(shape[:2], dtype=bool)
    mask[y0:y1, x0:x1] = False
    return mask


def test_the_open_session_dims_the_display_behind_a_centred_paused(composed_scene):
    sc = composed_scene
    display = sc.display
    before = display.grab()
    _paused_in(sc)
    opened = display.grab()
    x0, y0, x1, y1 = _label_rect(display)
    assert x0 < display.root.width() / 2 * display.dpr < x1 and y0 < display.root.height() / 2 * display.dpr < y1
    outside = _outside_label(display, before.shape)
    dimmed = _luma(opened)[outside].mean()
    assert dimmed < _luma(before)[outside].mean() * 0.7, "the display is not dimmed while Settings is open"
    assert (_luma(opened)[y0:y1, x0:x1] > dimmed + 80).mean() > 0.05, "no bright PAUSED strokes in the label"
    _close(sc.rig)
    assert sc.rig.stops == []


def test_the_exit_reveal_brightens_gradually_and_ends_on_the_frame_before_the_session(composed_scene):
    """The real hold and length, read on the wallpaper alone (outside the label and every widget: the renewed widgets are
    hidden through the hold and fade in, darkening their own areas): a frame inside the hold is still paused, frames
    across the fade brighten monotonically (no snap), and once it ends the frame is the frame before the session."""
    sc = composed_scene
    display = sc.display
    before = display.grab()
    outside = _outside_label(display, before.shape) & ~display.widgets_mask(before.shape)
    assert outside.sum() > 10000                   # tens of thousands of bare wallpaper pixels
    _paused_in(sc)
    paused_level = _luma(display.grab())[outside].mean()
    _close(sc.rig)
    assert sc.rig.stops == [] and sc.manager._settings_exit_reveal is not None
    started = time.monotonic()
    levels = [_luma(display.grab())[outside].mean()]
    assert levels[0] <= paused_level + 1.0, "the exit did not hold behind PAUSED"
    total_s = (dm.SETTINGS_EXIT_REVEAL_DELAY_MS + dm.SETTINGS_EXIT_REVEAL_DURATION_MS) / 1000.0
    while sc.manager._settings_exit_reveal is not None and time.monotonic() - started < total_s + 3.0:
        _wait(sc.app, 0.2)
        levels.append(_luma(display.grab())[outside].mean())
    assert sc.manager._settings_exit_reveal is None, "the exit reveal never ended"
    _wait(sc.app, 0.3)
    after = display.grab()
    # Every pixel but a sliver: the renewal re-creates each card's images, and a re-created texture can land elsewhere in
    # the scene graph's atlas, so one edge column of a small icon may sample differently (seen once at a 16 px icon).
    changed = int(np.count_nonzero(np.any(before != after, axis=2)))
    assert changed <= 64, (
        f"the frame after the exit reveal is not the frame before the session: {_where(before, after)} "
        f"{ {w: display.rect(w) for w in display.unit.presenter.bound_widget_ids} }")
    rising = [b - a for a, b in zip(levels, levels[1:])]
    assert min(rising) > -1.0, f"the reveal darkened on the way: {levels}"
    inside = [level for level in levels if paused_level + 2.0 < level < _luma(before)[outside].mean() - 2.0]
    assert len(inside) >= 3, f"no gradual frames between paused and revealed: {levels}"


def test_negative_control_without_the_paused_edge_the_open_frame_is_not_dimmed(composed_scene, monkeypatch):
    monkeypatch.setattr(dm.DisplayManager, "_fade_settings_paused", lambda self, target: None)
    sc = composed_scene
    before = sc.display.grab()
    _paused_in(sc)
    assert not _differs(before, sc.display.grab())
    _close(sc.rig)


def test_an_edit_while_paused_still_shows_through_the_dim_and_only_on_its_widget(composed_scene):
    sc = composed_scene
    _paused_in(sc)
    paused = sc.display.grab()
    key = "widgets.clock.color"
    sc.store.set(key, _another(sc.store.get(key), "colour"))
    _deliver()
    edited = sc.display.grab()
    assert _differs(paused, edited, sc.display.rect("clock")), "the edit does not show through the PAUSED dim"
    assert not _outside_differs(paused, edited, sc.display, ["clock"])
    _close(sc.rig)
    assert sc.rig.stops == []
