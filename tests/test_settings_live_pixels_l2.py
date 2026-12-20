"""L2 pixel proof: a live Settings session changes what a composed display shows (read back, offscreen).

A real ``DisplayManager`` composes a real Quick display (wallpaper image, the dimming layer, the clock family bound), the
session runs through the product's own path (the journal rig: ``open``, store writes, the queued drain, ``revert_session``,
the close), and the frame is read back at four points. Nothing is shown: the unit's scene root is drawn by the
process's hidden host of the native core (no window is shown, mapped or grabbed; a window-based version of this
test disturbed the operator's primary display on 5 Dec). Nothing here pins a colour or a
value: each edit moves the store's current value to another one and the gates are relations between frames.

Gates: the clock's area differs from "before" while the edit is open; outside it the frame is unchanged; after Revert
Changes the whole frame equals "before"; after a kept close it equals the "while open" frame. The negative controls run
the same measurement with the live apply stubbed out and require the "differs" gate to be False.
"""
from __future__ import annotations

import time
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtCore import QCoreApplication

from engine import settings_session as s
from rendering.quick.image_state import PresentationImage
from tests.test_settings_session_l2_journal import _close, rig  # noqa: F401  (fixture)

LOGICAL = (1707, 960)
PAD = 24                       # device px around a widget's item: shadow and glow belong to it
WALLPAPER_GREY = 180


def _deliver():
    QCoreApplication.sendPostedEvents()


def _settle(app, passes=12):
    for _ in range(passes):
        app.processEvents()
        time.sleep(0.01)


def _settle_the_renewal(app):
    """The kept close is the gentle partial rebuild: the renewed widgets come back with the exit's coordinated reveal
    (immediate under ``scene``). The frame the open session showed is held once the renewed layer has drawn."""
    deadline = time.monotonic() + 0.3
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    _settle(app)


def _as_after_the_startup_reveal(manager):
    """As on a running screensaver: the start-up reveal has completed and every gate is open (offscreen no wallpaper is
    ever displayed through the engine, so the rig's start-up reveal would otherwise stay primed and own the gates)."""
    manager._cancel_quick_startup_reveal()
    manager._startup_reveal_emitted = True
    manager._apply_quick_startup_reveal_opacity(1.0)


class _Display:
    """One display unit of the real manager, drawn without any window: its scene root is the content of the process's
    hidden host of the native core (``bootstrap.native_hidden_host``, the route ``tools/surface_material_capture.py``
    draws by), a flat wallpaper presented. The unit's own window is never shown, mapped or grabbed."""

    def __init__(self, manager, app):
        from rendering.quick import bootstrap

        self.app = app
        self.unit = manager.displays[0]
        self.dpr = 1.0
        self.root = self.unit.runtime._scene.scene_root
        try:
            self.native = bootstrap.native_hidden_host(*LOGICAL, dpr=self.dpr)
        except ValueError:                       # another test's size: the kept host is closed and made again
            bootstrap.close_native_hidden_host()
            self.native = bootstrap.native_hidden_host(*LOGICAL, dpr=self.dpr)
        self.native.set_content(self.root)
        self.root.setWidth(LOGICAL[0])
        self.root.setHeight(LOGICAL[1])
        data = bytes([WALLPAPER_GREY, WALLPAPER_GREY, WALLPAPER_GREY, 255]) * (LOGICAL[0] * LOGICAL[1])
        self.unit.present_captured_image(PresentationImage(
            "l2-pixels", "", (float(LOGICAL[0]), float(LOGICAL[1])), self.dpr, LOGICAL, LOGICAL[0] * 4, data))
        self.unit.presenter.set_startup_reveal_opacity(1.0)
        self.render(2)
        core = bootstrap.native_core()
        assert core is None or core.wait_jobs_idle(20000), "the wallpaper upload did not finish"
        # The background layer fades in with its first drawn photo over its fade, on the wall clock (a harness's wait,
        # never the product's). Equal frames before it has drawn are no rest: the fade had not begun (20 Dec: the
        # frame went on brightening through every gate once the process's core hosted the unit from its start).
        from rendering.quick.render import native_background

        layer = self.unit.runtime._scene.background_item.native_layer
        deadline = time.monotonic() + 15.0
        while layer is not None and not layer.photo_drawn():
            assert time.monotonic() < deadline, "the background layer never drew the wallpaper"
            self.render(1)
        faded = time.monotonic() + native_background._fade_ms() / 1000.0
        while time.monotonic() < faded:
            self.render(1)
        # Then read until three frames in a row are the same picture.
        deadline, same, last = time.monotonic() + 15.0, 0, self.grab()
        while same < 3:
            assert time.monotonic() < deadline, "the composed frame never came to rest"
            frame = self.grab()
            same, last = (same + 1 if np.array_equal(frame, last) else 0), frame

    def render(self, frames=1):
        for _ in range(frames):
            self.app.processEvents()
            self.native.frames(1)

    def release(self):
        """The root off the hidden host before the manager retires it."""
        if not self.native.closed:
            self.native.set_content(None)
            self.native.frames(1)

    def grab(self) -> np.ndarray:
        import sys

        from tools.native_transition_capture import _HARNESS
        if str(_HARNESS) not in sys.path:
            sys.path.insert(0, str(_HARNESS))
        from composite_analysis import frame_rows

        self.render(6)
        frame = self.native.read()
        rows = frame_rows({"rgba": frame.rgba, "width": frame.width, "height": frame.height,
                           "y_up_in_framebuffer": frame.y_up_in_framebuffer})
        return np.array(rows, dtype=np.uint8, copy=True)

    def rect(self, widget_id: str):
        """The family's item rectangle in device pixels as (x0, y0, x1, y1), padded and clipped."""
        item = self.unit.presenter.presentation_for_widget_id(widget_id).item
        x0, y0 = int(item.x() * self.dpr) - PAD, int(item.y() * self.dpr) - PAD
        x1, y1 = int((item.x() + item.width()) * self.dpr) + PAD, int((item.y() + item.height()) * self.dpr) + PAD
        return max(x0, 0), max(y0, 0), x1, y1

    def widgets_mask(self, shape) -> np.ndarray:
        """True where any bound family's padded item lies."""
        mask = np.zeros(shape[:2], dtype=bool)
        for widget_id in self.unit.presenter.bound_widget_ids:
            x0, y0, x1, y1 = self.rect(widget_id)
            mask[y0:y1, x0:x1] = True
        return mask


@pytest.fixture
def composed_scene(rig, settings_manager, qt_app, monkeypatch):  # noqa: F811
    """The journal rig over the real store, with the real manager composed from that store (analog clock without its
    ticking seconds hand so a frame is stable, dimming on) and the first display ready to read back."""
    settings_manager.set("widgets.clock.show_seconds", False)
    settings_manager.set("accessibility.dimming.enabled", True)
    settings_manager.set("accessibility.dimming.opacity", 30)
    # The OSD follows the machine's real audio (it reveals and fades on its own), so the frame would not hold still.
    settings_manager.set("widgets.system_audio_osd.enabled", False)
    # The Visualizer draws continuously once its reveal gate is open (the harness emulates a completed start-up reveal).
    settings_manager.set("widgets.spotify_visualizer.enabled", False)
    monkeypatch.setattr("core.dashboard.is_dashboard_build", lambda: False)
    # One fixed instant for every Clock snapshot: a live apply rebuilds the snapshot from "now", and the minute hand
    # follows the seconds, so without this the hands move between "before" and any later frame (not a live-apply drift).
    frozen = datetime.now().replace(microsecond=0)
    monkeypatch.setattr("rendering.quick.widgets.clock._datetime_in_timezone", lambda _tz=None: frozen)
    from engine.display_manager import DisplayManager
    from rendering.quick.display_unit import QuickDisplayUnit
    monkeypatch.setattr(QuickDisplayUnit, "show_on_screen", lambda _unit: None)
    # The widgets lay out on the display's identity (the screen's geometry), the frame on LOGICAL: the display reports
    # LOGICAL whatever screen this machine has (one TV, two monitors), so the layout and the frame agree.
    import dataclasses
    from rendering.quick import window as quick_window
    real_identity = quick_window.capture_display_identity

    def logical_identity(**kwargs):
        identity = real_identity(**kwargs)
        rect = (0, 0, *LOGICAL)
        return dataclasses.replace(identity, geometry=rect, available_geometry=rect)

    monkeypatch.setattr(quick_window, "capture_display_identity", logical_identity)
    manager = DisplayManager(settings_manager=settings_manager, runtime_generation=812)
    assert manager.initialize_displays() >= 1
    rig.engine.display_manager = manager
    rig.engine.pause_owner.bind(manager)               # the engine binds its live generation to the pause owner
    _as_after_the_startup_reveal(manager)
    display = _Display(manager, qt_app)
    assert "clock" in display.unit.presenter.bound_widget_ids
    try:
        yield SimpleNamespace(rig=rig, store=settings_manager, manager=manager, display=display, app=qt_app)
    finally:
        _deliver()
        display.release()
        manager._quick_visualizer_owner = None
        manager._quick_visualizer_unit = None
        manager._expanded_display_coordinator = None
        if manager.displays:
            manager.cleanup()
            deadline = time.monotonic() + 3.0
            while manager._retiring_quick_units and time.monotonic() < deadline:
                qt_app.processEvents()
        if not manager._retired:
            manager.retire_runtime()
        qt_app.processEvents()


@pytest.fixture
def scene(composed_scene, monkeypatch):
    """``composed_scene`` without the open session's PAUSED overlay and with the exit's reveal at once: these gates read
    the edits' own pixels against the frame before the session. The overlay, the reveal's timing and an edit seen
    through the overlay are proven in ``tests/test_settings_paused_overlay.py``."""
    from engine import display_manager as dm

    monkeypatch.setattr(dm.DisplayManager, "_fade_settings_paused", lambda self, target, *, start: None)
    monkeypatch.setattr(dm.DisplayManager, "_project_settings_paused_opacity", lambda self, opacity: None)
    monkeypatch.setattr(dm, "SETTINGS_EXIT_REVEAL_DELAY_MS", 0)
    monkeypatch.setattr(dm, "SETTINGS_EXIT_REVEAL_DURATION_MS", 0)
    monkeypatch.setattr(dm, "SETTINGS_EXIT_FADE_OUT_MS", 0)
    monkeypatch.setattr(dm, "SETTINGS_EXIT_PAUSED_LIFT_MS", 0)
    return composed_scene



def _another(old, kind):
    """A value that differs from the stored one (never a pinned value)."""
    if kind == "colour":
        channels = list(old)
        channels[0] = (int(channels[0]) + 90) % 256
        channels[1] = (int(channels[1]) + 40) % 256
        return channels
    return int(old) + 25 if int(old) <= 50 else int(old) - 25


def _differs(a, b, region=None) -> bool:
    if region is not None:
        x0, y0, x1, y1 = region
        a, b = a[y0:y1, x0:x1], b[y0:y1, x0:x1]
    return not np.array_equal(a, b)


def _where(a, b):
    """Where two frames differ: pixel count and device-pixel bounding box (for a failure message)."""
    ys, xs = np.nonzero(np.any(a != b, axis=2))
    return "identical" if not len(ys) else f"{len(ys)} px in x {xs.min()}..{xs.max()}, y {ys.min()}..{ys.max()}"


def _outside_differs(a, b, display, widget_ids) -> bool:
    keep = np.ones(a.shape[:2], dtype=bool)
    for widget_id in widget_ids:
        x0, y0, x1, y1 = display.rect(widget_id)
        keep[y0:y1, x0:x1] = False
    return bool(np.any(a[keep] != b[keep]))


def _edit_while_open(sc, key, kind):
    """Open the session, edit ``key`` to another value, drain once; returns (before, open) frames."""
    before = sc.display.grab()
    again = sc.display.grab()
    assert np.array_equal(before, again), "the composed frame is not stable at rest: no gate can be read"
    sc.rig.open()
    old = sc.store.get(key)
    sc.store.set(key, _another(old, kind))
    _deliver()
    return before, sc.display.grab()


# --- the clock's colour ------------------------------------------------------------------------------------------------

def _revert_cycle(sc):
    """Edit the clock's colour inside a session, then Revert Changes: (before, open, reverted) frames."""
    before, opened = _edit_while_open(sc, "widgets.clock.color", "colour")
    assert sc.rig.engine._settings_session.live_applies == 1
    assert _differs(before, opened, sc.display.rect("clock")), "the clock's area shows no change while the edit is open"
    assert not _outside_differs(before, opened, sc.display, ["clock"]), "the edit changed pixels outside the clock"
    assert s.revert_session(sc.rig.engine).reverted
    _deliver()
    reverted = sc.display.grab()
    _close(sc.rig)
    assert sc.rig.stops == []
    return before, opened, reverted


def test_a_clock_colour_edit_changes_only_the_clock_while_open_and_revert_returns_the_picture(scene):
    """Open: the clock's area differs, nothing else does. Revert: nothing outside the clock differs from before and the
    clock's area is back to the same picture (colour restored) up to the edge pixels the next test pins."""
    sc = scene
    before, opened, reverted = _revert_cycle(sc)
    assert not _outside_differs(before, reverted, sc.display, ["clock"])
    x0, y0, x1, y1 = sc.display.rect("clock")
    gap_open = np.abs(before[y0:y1, x0:x1].astype(int) - opened[y0:y1, x0:x1].astype(int)).sum()
    gap_reverted = np.abs(before[y0:y1, x0:x1].astype(int) - reverted[y0:y1, x0:x1].astype(int)).sum()
    assert gap_reverted * 4 < gap_open, "the revert left the clock nearer the edited look than the original"


def test_revert_restores_every_pixel_of_the_clock_area(scene):
    """Holds because the Quick bootstrap starts every text grayscale-antialiased. Qt 6.12's distance-field Text
    otherwise starts subpixel and any paint-node update recycles its glyph nodes as grayscale for good, so a recoloured
    and reverted numeral never matched a fresh bind's (about 3.7k edge pixels). Without that bootstrap line this fails."""
    sc = scene
    before, opened, reverted = _revert_cycle(sc)
    assert not _differs(before, reverted), (
        f"Revert Changes left the frame different from before the session: {_where(before, reverted)}")


def test_a_clock_colour_edit_kept_at_close_holds_the_frame_that_was_shown_while_open(scene):
    sc = scene
    before, opened = _edit_while_open(sc, "widgets.clock.color", "colour")
    assert _differs(before, opened, sc.display.rect("clock"))
    _close(sc.rig)
    assert sc.rig.stops == [] and sc.rig.engine.display_manager is sc.manager
    _settle_the_renewal(sc.app)
    kept = sc.display.grab()
    assert not _differs(opened, kept), "the kept close changed the frame the open session was showing"


def test_negative_control_clock_edit_with_the_live_apply_stubbed_out_shows_nothing(scene, monkeypatch):
    """The 'differs while open' gate must fail when nothing is applied (run: stub the one apply function)."""
    monkeypatch.setattr("engine.settings_live_apply.apply_live_appearance", lambda manager, plan, resume, **kw: None)
    sc = scene
    before, opened = _edit_while_open(sc, "widgets.clock.color", "colour")
    assert not _differs(before, opened, sc.display.rect("clock"))


def test_negative_control_a_revert_that_applies_nothing_leaves_the_frame_different_from_before(scene, monkeypatch):
    """The 'equals before after Revert' gate must fail when the revert's drain applies nothing."""
    sc = scene
    before, opened = _edit_while_open(sc, "widgets.clock.color", "colour")
    assert _differs(before, opened, sc.display.rect("clock"))
    monkeypatch.setattr("engine.settings_live_apply.apply_live_appearance", lambda manager, plan, resume, **kw: None)
    s.revert_session(sc.rig.engine)
    _deliver()
    assert _differs(before, sc.display.grab(), sc.display.rect("clock"))


# --- the dimming opacity ---------------------------------------------------------------------------------------------

def _background_mean(frame, display):
    keep = ~display.widgets_mask(frame.shape)
    return float(frame[..., :3][keep].mean())


def test_a_dimming_edit_darkens_the_wallpaper_while_open_and_revert_restores_every_pixel(scene):
    sc = scene
    key = "accessibility.dimming.opacity"
    old = sc.store.get(key)
    before = sc.display.grab()
    sc.rig.open()
    sc.store.set(key, int(old) + 25)                       # more dimming: darker
    _deliver()
    opened = sc.display.grab()
    assert _background_mean(opened, sc.display) < _background_mean(before, sc.display) - 1.0
    assert s.revert_session(sc.rig.engine).reverted
    _deliver()
    reverted = sc.display.grab()
    assert not _differs(before, reverted)
    _close(sc.rig)
    assert sc.rig.stops == []


def test_a_dimming_edit_kept_at_close_holds_the_darker_frame(scene):
    sc = scene
    key = "accessibility.dimming.opacity"
    before = sc.display.grab()
    sc.rig.open()
    sc.store.set(key, int(sc.store.get(key)) + 25)
    _deliver()
    opened = sc.display.grab()
    assert _background_mean(opened, sc.display) < _background_mean(before, sc.display) - 1.0
    _close(sc.rig)
    assert sc.rig.stops == []
    _settle_the_renewal(sc.app)
    assert not _differs(opened, sc.display.grab())


def test_negative_control_dimming_edit_with_the_live_apply_stubbed_out_shows_nothing(scene, monkeypatch):
    monkeypatch.setattr("engine.settings_live_apply.apply_live_appearance", lambda manager, plan, resume, **kw: None)
    sc = scene
    key = "accessibility.dimming.opacity"
    before = sc.display.grab()
    sc.rig.open()
    sc.store.set(key, int(sc.store.get(key)) + 25)
    _deliver()
    assert not _differs(before, sc.display.grab())
