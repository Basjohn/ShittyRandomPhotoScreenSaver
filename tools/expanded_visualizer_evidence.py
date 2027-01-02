"""Expanded Visualizer M2 evidence (plan 01 §H Gate 2): digests, the ordinary round trip, display-wide renders.

    .venv/Scripts/python tools/expanded_visualizer_evidence.py                     # everything, default layout
    .venv/Scripts/python tools/expanded_visualizer_evidence.py --digests-only      # also runs on main (no M2 API)

Three proofs, all offscreen (no window is ever shown):

1. **Reactivity and payload digests.** Recorded clips replay through the production owner
   (``QuickDisplayVisualizerOwner`` on an unshown ``QuickDisplayRuntime``) and its real publication path
   (``sync_present`` -> the presentation route -> the scene controller), for every capable mode. Every published
   logical frame is hashed (``repr``: every field, exact floats). The ordinary run is the M0 path; the expanded runs
   show the display-wide card from the first frame, or enter and leave it mid-clip with the fade-through. All
   digests must match, and (``--digests-only`` on main) match main's ordinary digests. Bubble and Waveform Ribbon
   read the whole committed extent, so a display-wide record leaking into the controller would change their frames;
   ``leak_control`` proves the digests see exactly that. (Spectrum reads only the extent's height, which a landscape
   expansion keeps, so it is no sentinel on a landscape display.)
2. **Ordinary round trip.** The ordinary ``ResolvedVisualizerPresentation`` before an expand and after the
   collapse, compared by ``==`` and by ``repr`` bytes; the controller's committed extent likewise; the drawn
   item's presentation as well.
3. **Production-host renders.** The production ``DisplayScene.qml`` in the native core's hidden host
   (``HiddenDisplayHost``: its render control on the core's render thread, on Vulkan; the window is never shown or
   mapped), with the production ``QuickSceneController``, ``VisualizerRenderItem`` and the mode's native route;
   the snapshot is a replayed frame and the record is
   ``resolve_expanded_visualizer_presentation`` of the ordinary card on that display, inset by only what the card's
   chrome needs (``expanded_card_inset``; full display is not edge to edge). Extruded Bubble at 16:9, 16:10, 21:9,
   portrait and three DPRs, every
   other capable mode at 3840 x 2160 (150 %) and portrait: stills (PNG, lossless) with the card for reference, and
   one animated WebP of the fade-through.

Offscreen output is not physical acceptance (no real window, display timing or listening).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import weakref
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.gl_error_policy import disable_per_call_gl_error_checking  # noqa: E402

disable_per_call_gl_error_checking()

from tools import artifact_paths  # noqa: E402

AREA = "visualizers/extruded_bubble"
TOPIC = "expanded_m2"
MODE = "extruded_bubble"
def ordinary_edge_margin() -> float:
    """The ordinary card's slot margin: Media's anchored slot (canonical), where the ordinary card is placed here.

    The expanded card does not use it: it is inset by only what its chrome needs (``expanded_card_inset``).
    """
    from core.settings.default_contract import get_raw_default_settings
    from rendering.quick.widgets.geometry_resolver import resolve_overlay_geometry_policy

    return float(resolve_overlay_geometry_policy("media", get_raw_default_settings()["widgets"]).margin)


# Neutral-but-real card chrome: a visible border and radius, so the shell/clip are exercised.
CARD = {
    "border_width": 3.0, "corner_radius": 8.0, "content_inset": 0.0,
    "background_color": (20, 22, 26, 200), "border_color": (230, 234, 240, 255),
    "shadow_enabled": False, "shadow_color": (0, 0, 0, 0), "shadow_blur": 0.0,
    "shadow_offset": (0.0, 0.0), "shadow_spread": 0.0, "shadow_extensions": (0.0, 0.0, 0.0, 0.0),
}


def frame_digest(logical: Any) -> str:
    return hashlib.sha256(repr(logical).encode()).hexdigest()


def series_digest(digests: list[str]) -> str:
    return hashlib.sha256("".join(digests).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ owner replay


@contextmanager
def fresh_drift_revisions():
    """Number Extruded Bubble's drift families from 1 for one replay, then restore the process counter.

    The revision is a process-wide unique label (``extruded_bubble_drift_log._REVISIONS``), so a second replay in
    one process would otherwise publish different labels for identical frames. Main's digests come from a fresh
    process, which starts at 1 too.
    """
    import itertools

    from widgets.spotify_visualizer import extruded_bubble_drift_log

    saved = extruded_bubble_drift_log._REVISIONS
    extruded_bubble_drift_log._REVISIONS = itertools.count(1)
    try:
        yield
    finally:
        extruded_bubble_drift_log._REVISIONS = saved


def owner_replay(clip: Any, mode: str, *, preset: int = 0, settings: Any = None, expand_at: int | None = None,
                 collapse_at: int | None = None, animate: bool = False, generation: int = 9001,
                 committed: tuple[tuple[float, float, float, float], tuple[float, float]] | None = None,
                 bar_count: int = 32, keep_frames: bool = False,
                 card_shadow_kwargs: dict[str, Any] | None = None) -> dict:
    """Replay ``clip`` through the production owner's publication path; optionally expand/collapse it.

    No cadence thread runs: each recorded frame is accepted, ticked once (the authored step) and published through
    ``owner.sync_present()``, exactly the edge the logical runtime's wake drives. Returns per-frame logical digests,
    the drawn presentation records' outer rects, the controller's committed extents and the completion events.
    ``bar_count``: the owner and engine are built at it (32 by default, as every existing digest was made; the
    configuration then applies the mode's own bar count, which advances the engine's identity when it differs). The
    host binding builds them at the mode's resolved bar count (``tools/visualizer_replay/owner_production_replay.py``).
    ``keep_frames``: also return each published logical frame (``frames``) and the record the scene drew after it
    (``presentations``), for checks that measure the frames on the drawn card.
    ``card_shadow_kwargs``: explicit card chrome for same-input product parity. The default remains the evidence
    specimen ``CARD``; its border/inset can change Spectrum's physical motion span and therefore filtered frames.
    """
    from PySide6.QtWidgets import QApplication

    from rendering.quick.runtime import QuickDisplayRuntime
    from rendering.quick.scene_controller import QuickSceneFactory
    from rendering.quick.state import QuickWindowPolicy
    from tools.visualizer_replay.engine import ReplayBeatEngine
    from widgets.spotify_visualizer.feature_replay import (
        PcmReanalysis, configure_offline_controller, deterministic_clock, hears_raw_bands, offline_activation_request,
    )
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner
    from widgets.spotify_visualizer.tick_pipeline import logical_tick

    app = QApplication.instance() or QApplication([])
    # What hears raw bands (Waveform Ribbon) reads production DSP recomputed from each frame's native PCM.
    reanalysis = (PcmReanalysis() if hears_raw_bands(mode, offline_activation_request(mode, preset, None, settings)["logical_kwargs"])
                  else None)
    has_route = hasattr(QuickDisplayVisualizerOwner, "full_display")
    if not has_route and (expand_at is not None or collapse_at is not None):
        raise RuntimeError("this tree has no display-wide viewport (main): ordinary digests only")
    digests: list[str] = []
    drawn: list[tuple[float, ...]] = []
    extents: list[tuple[float, float]] = []
    views: list[tuple] = []
    events: list[tuple[int, str]] = []
    frames: list[Any] = []
    presentations: list[Any] = []
    ordinary_records: dict[str, Any] = {}
    current = [0]
    factory = QuickSceneFactory()
    runtime = QuickDisplayRuntime(
        screen_index=0, runtime_generation=generation, screen=app.primaryScreen(), scene_factory=factory,
        window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False),
    )
    owner = None
    try:
        with deterministic_clock() as clock, fresh_drift_revisions():
            engine = ReplayBeatEngine(bar_count)
            owner = QuickDisplayVisualizerOwner(
                runtime, bar_count=bar_count, initial_mode=mode, engine_factory=lambda _count: engine,
                card_shadow_kwargs=CARD if card_shadow_kwargs is None else card_shadow_kwargs,
                transition_clock=lambda: clock[0],
            )
            controller = owner.controller
            controller.engine = engine
            configure_offline_controller(controller, mode, preset, None, settings)
            if committed is not None:
                # A saved CUSTOM rect and world, hydrated exactly as the host binding does before start.
                owner.place.configure_committed_layout(local_rect=committed[0], viewport_extent=committed[1])
            owner.bind(engine_generation=engine.get_generation_id(), activation_id=engine.get_activation_id())
            item = runtime.scene_controller
            for index, feature in enumerate(clip.frames):
                current[0] = index
                clock[0] = feature.timestamp_us / 1_000_000.0
                controller.playing = feature.playing
                engine.set_playback_state(feature.playing)
                if not engine.accept_feature_frame(feature):
                    raise RuntimeError(f"rejected replay input {clip.name}:{index}")
                if reanalysis is not None:
                    reanalysis.accept(engine, feature)
                if index == expand_at:
                    ordinary_records["before"] = owner.place.resolve_ordinary_presentation()
                    ordinary_records["before_extent"] = controller.committed_viewport_extent
                    owner.full_display.set_expanded_display(True, animate=animate,
                                               on_complete=lambda: events.append((current[0], "entered")))
                if index == collapse_at:
                    owner.full_display.set_expanded_display(False, animate=animate,
                                               on_complete=lambda: events.append((current[0], "collapsed")))
                logical = logical_tick(controller.logical_tick_state)
                if logical is None:
                    raise RuntimeError(f"missing logical frame {clip.name}:{index}")
                digests.append(frame_digest(logical))
                owner.sync_present()
                # The view the owner's main side would send (``VIS_SET_VIEW``) after this frame's presentation: a
                # worker replay applies it before the next tick, as the production link does (N0.4).
                views.append(controller.layout_metrics_snapshot)
                presentation = item.visualizer_item.presentation if item.visualizer_item is not None else None
                drawn.append(tuple(presentation.outer_rect) if presentation is not None else ())
                extents.append(tuple(controller.committed_viewport_extent))
                if keep_frames:
                    frames.append(logical)
                    presentations.append(presentation)
            if collapse_at is not None:
                ordinary_records["after"] = owner.place.resolve_ordinary_presentation()
                ordinary_records["after_extent"] = controller.committed_viewport_extent
                ordinary_records["after_drawn"] = item.visualizer_item.presentation
            display = tuple(runtime.display_identity.geometry)
    finally:
        from tools.visualizer_replay.owner_worker_gate import finish_runtime_retirement

        if owner is not None and not owner.is_retired:
            owner.retire()
        window = runtime.window
        runtime.close_runtime()
        factory.deleteLater()
        finish_runtime_retirement(runtime, window)   # processEvents alone never delivers the window's deletion
    result = {"digests": digests, "drawn": drawn, "extents": extents, "events": events,
              "ordinary": ordinary_records, "display": display, "views": views}
    if keep_frames:
        result.update(frames=frames, presentations=presentations)
    return result


def view_message(snapshot: tuple) -> dict:
    """A ``VIS_SET_VIEW`` payload for an owner's ``layout_metrics_snapshot`` (the link's own shape, N0.4)."""

    from core.framed_view import VIEW_MESSAGE_VERSION

    extent, rotations, override_extent, override_rotations, framed_view, drawn_world_extent, motion_span = snapshot
    return {"version": VIEW_MESSAGE_VERSION, "extent": extent, "rotations": rotations,
            "override_extent": override_extent, "override_rotations": override_rotations,
            "framed_view": None if framed_view is None else tuple(float(v) for v in framed_view),
            "drawn_world_extent": drawn_world_extent, "display_motion_span_px": motion_span}


# ------------------------------------------------------------------------------- production host, hidden render


class HiddenDisplayHost:
    """The production ``DisplayScene.qml`` and ``QuickSceneController`` in the process's hidden host of the native core.

    The host is ``rendering.native.HiddenHost`` (the core's render control on its own render thread; its window is never
    shown or mapped), claimed as a resident scene through ``native_capture.claim_hidden_host`` (facts J1: the owner's
    one kept host, made again only for another size). It draws on whichever API the process started (Vulkan, the
    product's default, or the OpenGL fallback): the backend is started here when the caller did not. One display at a
    time: a second live instance is refused. The scene controller gets the few window hooks it binds (input hit tests,
    orbit target) as inert stand-ins on the host's window: nothing here receives input.
    """

    def __init__(self, width: int, height: int, *, dpr: float, overscan_rows: int = 0,
                 display_rect: tuple[float, float, float, float] | None = None) -> None:
        """``width`` x ``height`` logical at ``dpr``. ``overscan_rows``: logical rows of an R-63 overscan above the
        display, as the product's window has one (Display 1 at 150 %: 2 logical, 3 device rows): the window is that
        much taller and publishes the display's rect inside it as its ``scene_rect``, which the scene controller lays
        the scene out on (``scene_offset``: where the display starts). ``display_rect``: the general R-63 placement
        instead (1D.13), the display's logical rect inside a window of ``width`` x ``height`` logical
        (``compat_native_rect`` and ``visible_rect_in_window`` give both: Display 0 at 150 % is a 1708 x 962 window
        holding the display at (4/3, 2)); ``overscan_rows`` is then unused."""
        from PySide6.QtGui import QGuiApplication

        from rendering.quick import bootstrap
        from rendering.quick.visualizer import native_capture

        self.app = QGuiApplication.instance()
        if self.app is None:
            raise RuntimeError("the hidden production host needs the application")
        self.logical = (width, height)
        self.dpr = float(dpr)
        overscan = int(overscan_rows)
        if overscan < 0:
            raise ValueError("the overscan is a whole number of logical rows, not negative")
        if display_rect is not None:
            # The window is width x height; the display lies at display_rect inside it.
            overscan = 0
            scene_rect = tuple(float(value) for value in display_rect)
        else:
            scene_rect = (0.0, float(overscan), float(width), float(height)) if overscan else None
        #: Where the display starts in the window, logical (x, y).
        self.scene_offset = (scene_rect[0], scene_rect[1]) if scene_rect is not None else (0.0, 0.0)
        self.pixels = (round(width * self.dpr), round((height + overscan) * self.dpr))
        if bootstrap.native_core() is None:
            from tools.tool_backend import start_tool_backend

            start_tool_backend()        # on the API the process chose (configure_quick_graphics)
        # One resident at a time: a second live display is refused ("already holds another resident scene").
        self.native = native_capture.claim_hidden_host(self, *self.pixels, dpr=self.dpr)
        _close_host_at_exit()
        self._closed = False
        # What ``close`` takes down, each set as it is made: a scene that fails part way is torn down the same way.
        self.window = self.scene = self.factory = self._owner = self._scene_rect = None
        self._hooks: tuple[str, ...] = ()
        _LIVE.add(self)
        try:
            self._open_scene(scene_rect)
        except BaseException:
            self.close()
            raise

    def _open_scene(self, scene_rect: tuple[float, float, float, float] | None) -> None:
        from PySide6.QtCore import QObject, QRectF
        from PySide6.QtGui import QColor, QGuiApplication

        from rendering.quick.scene_controller import QuickSceneController, QuickSceneFactory
        from rendering.quick.visualizer import native_capture

        self.window = native_capture.hidden_window(self.native)
        # The product window's hooks (``QuickDisplayWindow``), on the host's window for this scene's life.
        self._scene_rect = _scene_rect_type()()
        hooks = {
            "screen_index": 0, "runtime_generation": 1,
            "scene_rect": QRectF(*scene_rect) if scene_rect is not None else None,
            "scene_rect_changed": self._scene_rect.changed,
            # The product reads a display window's bound screen, never ``screen()`` (R-278): the primary.
            "bound_screen": QGuiApplication.primaryScreen(),
            **{name: _inert for name in _INERT_WINDOW_HOOKS},
        }
        self._hooks = tuple(hooks)
        for name, value in hooks.items():
            setattr(self.window, name, value)
        self.window.setColor(QColor("#0b0d10"))
        self._owner = QObject()
        self.factory = QuickSceneFactory(self._owner)
        self.scene = QuickSceneController(window=self.window, factory=self.factory)
        if scene_rect is not None:
            self._scene_rect.changed.emit(self.window.scene_rect)

    def set_wallpaper(self, rgba: tuple[int, int, int, int], identity: str = "hidden-display-wallpaper",
                      timeout_s: float = 10.0) -> None:
        """The display's photo: one flat colour over the whole display, drawn by the native background layer (N5.2h:
        the card surface backdrop is built from that layer, so a material needs a photo under it, as every product
        display has). Returns once the photo is uploaded, drawn and the layer's fade-in has ended (a harness's wait)."""
        from rendering.quick.image_state import PresentationImage

        width, height = self.pixels
        self.set_photo(PresentationImage(identity, identity, (float(width), float(height)), 1.0, (width, height),
                                         width * 4, bytes(rgba) * (width * height)), timeout_s)

    def set_photo(self, image: Any, timeout_s: float = 10.0) -> None:
        """``image`` (a ``PresentationImage`` at the display's device pixels) as the display's photo; returns as
        :meth:`set_wallpaper` does."""
        from PySide6.QtCore import QCoreApplication, QEventLoop

        from rendering.quick.bootstrap import native_core

        self.scene.set_presentation_image(image)
        self.render()
        core = native_core()
        if core is not None and not core.wait_jobs_idle(20000):
            raise RuntimeError("the native upload jobs did not finish within 20 s")
        self.render()
        layer = self.scene.background_item.native_layer
        mode = None if layer is None else layer.mode
        # perf_counter: a replay's deterministic_clock pins time.monotonic to the clip, so a monotonic deadline would
        # never pass inside one (R-309).
        deadline = time.perf_counter() + timeout_s
        while mode is not None and time.perf_counter() < deadline and mode.composite.state().get("fading"):
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 16)
            self.render()
        self.render()

    def render(self) -> None:
        """One frame: the GUI thread's queued events delivered, then the core's render thread draws it."""
        if self._closed:
            raise RuntimeError("the hidden display is closed")
        self.app.processEvents()
        self.native.frames(1)

    def read(self, *, copy: bool = True):
        """The frame, top-down RGBA (numpy, uint8). The core reads its target back at the end of a frame it renders,
        so this renders one more frame of the same state first (a native item whose inputs did not change records
        nothing new in it). ``copy=False``: a read-only view of the readback's own bytes, for a caller that only cuts
        regions from it and would pay a second copy of the whole display (18 MB at 1080p and 150 %) every frame."""
        import numpy

        frame = self.native.read()
        rows = numpy.frombuffer(frame.rgba, dtype=numpy.uint8)[: frame.width * frame.height * 4]
        rows = rows.reshape(frame.height, frame.width, 4)
        rows = rows[::-1] if frame.y_up_in_framebuffer else rows
        return rows.copy() if copy else rows

    def close(self) -> None:
        """The scene gone before this returns, the host kept for the next display (the owner closes it at the quit or
        the process's exit): the scene's admission closed, its native route and layer closed and its QML retired while
        the window lives, one frame for the core to release what they held, then the controller, its factory and
        owner deleted (deferred deletions delivered here: outside an event loop nothing else delivers them, R-173), and
        the window's hooks taken off. Idempotent."""
        from PySide6.QtCore import QCoreApplication, QEvent
        from PySide6.QtGui import QColor
        import shiboken6

        from rendering.quick.visualizer import native_capture

        if self._closed:
            return
        self._closed = True
        _LIVE.discard(self)
        try:
            if self.scene is not None:
                self.scene.quiesce_for_retirement()
                self.scene._retire_qml_objects()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()
            if not self.native.closed:
                self.native.frames(1)                 # the core releases what the closed items held at this sync
            for made in (self.scene, self.factory, self._owner, self._scene_rect):
                if made is not None and shiboken6.isValid(made):
                    made.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            self.app.processEvents()
            if self.window is not None and shiboken6.isValid(self.window):
                for name in self._hooks:
                    if name in vars(self.window):
                        delattr(self.window, name)
                self.window.setColor(QColor(0, 0, 0, 0))     # the core's own clear (transparent), as it made it
        finally:
            native_capture.release_hidden_host(self)


_SCENE_RECT_TYPE: list = []


def _scene_rect_type() -> type:
    """The one QObject class whose ``changed`` signal stands in for the product window's ``scene_rect_changed`` (made
    once: Shiboken keeps every class made for the process's life, ``tests/test_window_edge_release.py``)."""
    if not _SCENE_RECT_TYPE:
        from PySide6.QtCore import QObject, Signal

        class _SceneRect(QObject):
            changed = Signal(object)

        _SCENE_RECT_TYPE.append(_SceneRect)
    return _SCENE_RECT_TYPE[0]


def _inert(*_args: Any, **_kwargs: Any) -> None:
    """A product window hook this host never needs: nothing here receives input."""


#: The ``QuickDisplayWindow`` methods the scene controller calls on its window, each inert here.
_INERT_WINDOW_HOOKS = ("bind_semantic_double_click_hit_test", "bind_semantic_middle_click_hit_test",
                       "bind_taken_input_shield", "bind_plain_orbit_target", "watch_plain_orbit_card",
                       "set_custom_layout_input_blocked", "set_paused_shield")


#: The displays still open: closed at the process's exit before the host is (never a host closed under a scene).
_LIVE: "weakref.WeakSet[HiddenDisplayHost]" = weakref.WeakSet()
_EXIT_HOOK: list = []


def _close_host_at_exit() -> None:
    """The kept host closed when the process exits: a tool or test process that never runs an event loop never
    quits, and the host's live render thread would hold the interpreter's exit (``native_transition_capture``).
    The displays still open close first (``atexit`` runs the later registration first), releasing the resident."""
    import atexit

    from tools.native_transition_capture import _close_host_at_exit as close_at_exit

    close_at_exit()
    if not _EXIT_HOOK:
        _EXIT_HOOK.append(True)
        atexit.register(_close_live_displays)


def _close_live_displays() -> None:
    for display in list(_LIVE):
        display.close()


def _fade_sample(elapsed: float, half: float) -> tuple[bool, float]:
    """(target side drawn, opacity) of the owner's fade-through at ``elapsed`` (smoothstep halves)."""
    if elapsed >= 2.0 * half:
        return True, 1.0
    target_side = elapsed >= half
    linear = (elapsed - half) / half if target_side else 1.0 - elapsed / half
    return target_side, linear * linear * (3.0 - 2.0 * linear)


def render_views(clip: Any, *, logical: tuple[int, int], dpr: float, capture_at: int, preset: int = 0,
                 sequence: tuple[int, int] | None = None, sequence_out: Path | None = None,
                 enter_at: int | None = None, collapse_at: int | None = None, stride: int = 1,
                 mode: str = MODE, settings: Any = None) -> dict:
    """Replay ``clip`` through ``mode`` into the hidden production host on a ``logical`` display at ``dpr``.

    The ordinary record is the canonical card at an authored origin (bottom-left); the display-wide record is
    ``resolve_expanded_visualizer_presentation`` of it, published through the production presentation sync and
    committed to the production scene controller. Without ``sequence`` the card is captured at ``capture_at`` and
    then the display-wide view at ``capture_at`` of a second pass; with it every frame of the range is written to
    ``sequence_out`` (PNG, scratch) while the route fades through at ``enter_at`` / ``collapse_at`` exactly as the
    owner's does (same half duration, same smoothstep). ``settings``: a frozen resolved mapping instead of ``preset``
    (tests). Extruded Bubble runs inside ``in_process_drift_arena`` (one arena per pass). Returns the measured
    geometry and pixel coverage.
    """
    from PIL import Image

    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from tools.visualizer_replay.engine import ReplayBeatEngine
    from widgets.spotify_visualizer.feature_replay import (
        PcmReanalysis, configure_offline_controller, deterministic_clock, hears_raw_bands, offline_activation_request,
    )
    from widgets.spotify_visualizer.presentation_geometry import (
        resolve_expanded_visualizer_presentation,
        resolve_visualizer_presentation,
    )
    from widgets.spotify_visualizer.quick_display_visualizer_owner import _MODE_TRANSITION_HALF_DURATION_S
    from widgets.spotify_visualizer.quick_presentation_sync import QuickVisualizerPresentationSync
    from widgets.spotify_visualizer.runtime_controller import VisualizerRuntimeController
    from widgets.spotify_visualizer.tick_pipeline import logical_tick
    from rendering.quick.visualizer.framed_view import (
        framed_view_geometry_key, resolve_spectrum_motion_span_px)

    width, height = logical
    host = HiddenDisplayHost(width, height, dpr=dpr)
    results: dict[str, Any] = {"logical": [width, height], "dpr": dpr, "device": list(host.pixels)}
    try:
        with deterministic_clock() as clock, ExitStack() as arenas:
            scene = host.scene
            margin = ordinary_edge_margin()
            origin = (margin, float(height) - 280.0 - margin)

            def ordinary():
                return resolve_visualizer_presentation(
                    policy=get_visualizer_presentation_policy(mode), display_size=(width, height),
                    outer_origin=origin, dpr=dpr, **CARD)

            def expanded():
                return resolve_expanded_visualizer_presentation(ordinary(), display_size=(width, height), dpr=dpr)

            route = {"expanded": False, "start": None, "target": False}

            def resolve():
                start = route["start"]
                if start is None:
                    return expanded() if route["expanded"] else ordinary()
                target_side, opacity = _fade_sample(clock[0] - start, _MODE_TRANSITION_HALF_DURATION_S)
                drawn = route["target"] if target_side else not route["target"]
                if target_side and opacity >= 1.0:
                    route.update(expanded=route["target"], start=None)
                base = expanded() if drawn else ordinary()
                return replace(base, scene_fade=float(base.scene_fade) * opacity)

            passes = ("ordinary", "expanded") if sequence is None else ("sequence",)
            last = capture_at if sequence is None else sequence[1]
            for name in passes:
                # Each pass replays the clip from its start on a fresh engine and controller (one activation).
                if mode == "extruded_bubble":
                    # No engine worker opens Extruded Bubble's drift arena here, so the route would name no drift
                    # family and the native item would draw near black: the harness's stand-in (as ``run_native``),
                    # a fresh one for each pass (a replay's second start finds the first's serials "gone backwards").
                    from tools.visualizer_replay.owner_render_parity import in_process_drift_arena

                    arenas.close()
                    arenas.enter_context(in_process_drift_arena())
                engine = ReplayBeatEngine(32)
                controller = VisualizerRuntimeController(runtime_generation=1, initial_mode=mode,
                                                         engine_factory=lambda _count, e=engine: e)
                controller.engine = engine
                configure_offline_controller(controller, mode, preset, settings=settings)
                heard = offline_activation_request(mode, preset, None, settings)["logical_kwargs"]
                reanalysis = PcmReanalysis() if hears_raw_bands(mode, heard) else None
                identity = controller.begin_render_activation(
                    engine_generation=engine.get_generation_id(), activation_id=engine.get_activation_id())
                scene.set_visualizer_render_source(controller.render_bridge, identity)
                spectrum_record = None
                motion_geometry = None
                sync = QuickVisualizerPresentationSync(
                    controller, resolve_presentation=(lambda: spectrum_record) if mode == "spectrum" else resolve,
                    commit_presentation=lambda presentation: scene.apply_visualizer_presentation(
                        presentation, active=True),
                    request_present=scene.request_visualizer_present,
                )
                route.update(expanded=name == "expanded", start=None)
                for index, feature in enumerate(clip.frames[:last + 1]):
                    clock[0] = feature.timestamp_us / 1_000_000.0
                    controller.playing = feature.playing
                    engine.set_playback_state(feature.playing)
                    engine.accept_feature_frame(feature)
                    if reanalysis is not None:
                        reanalysis.accept(engine, feature)
                    if index == enter_at:
                        route.update(start=clock[0], target=True)
                    if index == collapse_at:
                        route.update(start=clock[0], target=False)
                    if mode == "spectrum":
                        # Resolve the record once before capture and reuse it
                        # for sync. Only route geometry edges publish a span.
                        spectrum_record = resolve()
                        key = framed_view_geometry_key(spectrum_record)
                        if key != motion_geometry:
                            controller.set_display_motion_span_px(resolve_spectrum_motion_span_px(spectrum_record))
                            motion_geometry = key
                    if logical_tick(controller.logical_tick_state) is None:
                        raise RuntimeError(f"missing logical frame {index}")
                    if not sync.sync_latest():
                        raise RuntimeError(f"snapshot rejected at {index}")
                    host.render()
                    if (sequence is not None and index >= sequence[0] and sequence_out is not None
                            and (index - sequence[0]) % stride == 0):
                        Image.fromarray(host.read(), "RGBA").convert("RGB").save(
                            sequence_out / f"frame_{(index - sequence[0]) // stride:04d}.png")
                if sequence is None:
                    _drawn_once_warm(scene, host)
                    rgba = host.read()
                    presentation = scene.visualizer_item.presentation
                    lit = float((rgba[..., :3].max(axis=2) > 24).mean())
                    results[name] = {
                        "outer_rect": list(presentation.outer_rect),
                        "content_rect": list(presentation.content_rect),
                        "viewport_extent": list(presentation.viewport_extent),
                        "uniform_visual_scale": presentation.uniform_visual_scale,
                        "content_device_px": [round(presentation.content_rect[2] * dpr),
                                              round(presentation.content_rect[3] * dpr)],
                        "lit_fraction": round(lit, 4),
                        "image": Image.fromarray(rgba, "RGBA").convert("RGB"),
                    }
                controller.close_render_admission()
    finally:
        host.close()
    return results


#: How long a still waits for the core to finish the mode's pipelines and draw (a cold start on a slow driver).
WARM_SECONDS = 30.0


def _drawn_once_warm(scene: Any, host: Any) -> None:
    """Render the held frame until the core has drawn it with no pipeline still warming: the core draws nothing while
    a mode's pipelines warm, and a still read before that is the empty card (20 Dec: Extruded Bubble's on Linux, whose
    driver took about 1 s for its pipelines, against 48 ms on Windows)."""
    import time

    item = scene.visualizer_item
    route = None if item is None else item.native_route
    deadline = time.monotonic() + WARM_SECONDS
    while True:
        composite = None if route is None else route.trace_composite
        status = None if composite is None else composite.content_status()
        if status is None or (status.warm_pending == 0 and status.draws > 0):
            return
        if time.monotonic() > deadline:
            raise RuntimeError(f"the core did not draw the mode within {WARM_SECONDS:.0f} s (draws {status.draws}, "
                               f"warm pending {status.warm_pending})")
        host.render()


# ------------------------------------------------------------------------------------------------------- CLI

#: The operator's takes (re-recorded 30 Nov after the loss: heavy1 is now human_heavy1, quiet_intro is
#: ragdoll_quiet_intro_loud_end1).
RECORDINGS = ("anything_mixed2", "human_heavy1", "ragdoll_quiet_intro_loud_end1", "1985_loud1")
#: Every mode that declares ``supports_expanded_display``, resolved from the registry.
def capable_modes() -> tuple[str, ...]:
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors

    return tuple(d.mode_id for d in iter_all_visualizer_mode_descriptors() if d.supports_expanded_display)


#: The modes whose logical worlds read the controller's committed extent: a display-wide record leaking into the
#: controller would change their frames, so they sentinel the ordinary-metrics rule.
EXTENT_SENSITIVE = ("bubble", "waveform_ribbon")
STUDIO_CLIPS = ("growing_pains", "human")
#: (label, logical size, DPR): 16:9 at 100 % and the operator's TV (3840 x 2160 at 150 %), 16:10, 21:9, portrait,
#: and a 125 % display, so three DPRs resolve the same ordinary card.
DISPLAYS = (
    ("16x9_1920x1080_100", (1920, 1080), 1.0),
    ("16x9_3840x2160_150", (2560, 1440), 1.5),
    ("16x10_1920x1200_100", (1920, 1200), 1.0),
    ("21x9_3440x1440_100", (3440, 1440), 1.0),
    ("portrait_1080x1920_100", (1080, 1920), 1.0),
    ("16x9_1920x1080_125", (1536, 864), 1.25),
)
#: A saved CUSTOM card (rect, world) whose ordinary geometry must come back byte-identical.
CUSTOM_CARD = ((96.0, 180.0, 840.0, 280.0), (840.0, 280.0))


def load_recording(name: str, seconds: float) -> Any:
    """The first ``seconds`` of one of the operator's recordings, read only."""
    from widgets.spotify_visualizer.feature_frame import FeatureClip, FeatureFrame

    path = artifact_paths.main_checkout() / "logs" / "visualizer_recordings" / f"{name}.jsonl"
    frames = []
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            frame = FeatureFrame.from_dict(json.loads(line))
            if frames and (frame.timestamp_us - frames[0].timestamp_us) / 1e6 > seconds:
                break
            frames.append(frame)
    return FeatureClip(name, tuple(frames))


def looped_fixture(loops: int = 8) -> Any:
    """The synthetic music fixture looped to ~11 s (as the EB exactness bar does), long enough for fades."""
    from tools.visualizer_replay.driver import load_clips
    from widgets.spotify_visualizer.feature_frame import FeatureClip

    base = load_clips()["representative_music_features"]
    span = base.frames[-1].timestamp_us - base.frames[0].timestamp_us + 11_111
    frames = tuple(replace(frame, timestamp_us=frame.timestamp_us + loop * span)
                   for loop in range(loops) for frame in base.frames)
    return FeatureClip("representative_music_features_looped", frames)


def shipped_clip(seconds: float, name: str = "growing_pains") -> Any:
    """The opening of a shipped Studio clip: compact, with native PCM on every frame (Waveform Ribbon needs it)."""
    from widgets.spotify_visualizer.compact_clip import load_feature_clip
    from widgets.spotify_visualizer.feature_frame import FeatureClip

    clip = load_feature_clip(ROOT / "assets" / "production" / "studio_clips" / f"{name}.srclip")
    origin = clip.frames[0].timestamp_us
    frames = tuple(frame for frame in clip.frames if (frame.timestamp_us - origin) / 1e6 <= seconds)
    return FeatureClip(f"studio_{name}", frames)


def _clips(seconds: float) -> list[Any]:
    clips = [looped_fixture()]
    for name in RECORDINGS:
        try:
            clips.append(load_recording(name, seconds))
        except FileNotFoundError:
            print(f"recording {name} not present; skipped", flush=True)
    return clips


def digests(seconds: float, *, ordinary_only: bool) -> dict:
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor

    rows = []
    modes = capable_modes() if not ordinary_only else tuple(m for m in (
        "extruded_bubble", "spectrum", "oscilloscope", "devcurve", "bubble", "shockwave_grid", "waveform_ribbon"))
    native = [shipped_clip(seconds, name) for name in STUDIO_CLIPS]
    for clip in [*_clips(seconds), *native]:
        frames = len(clip.frames)
        has_pcm = all(frame.capture_history is not None for frame in clip.frames)
        for mode in modes:
            if get_visualizer_mode_descriptor(mode).raw_musical_signals and not has_pcm:
                continue            # Waveform Ribbon replays only from native PCM (the shipped clips)
            row = {"clip": clip.name, "mode": mode, "frames": frames}
            ordinary = owner_replay(clip, mode)
            row["ordinary"] = series_digest(ordinary["digests"])
            if not ordinary_only:
                full = owner_replay(clip, mode, expand_at=0)
                fade = owner_replay(clip, mode, expand_at=frames // 4, collapse_at=(3 * frames) // 4, animate=True)
                row["expanded_from_first_frame"] = series_digest(full["digests"])
                row["expand_and_collapse_mid_clip"] = series_digest(fade["digests"])
                row["identical"] = row["ordinary"] == row["expanded_from_first_frame"] == row[
                    "expand_and_collapse_mid_clip"]
                row["first_frame_drawn"] = list(full["drawn"][0])
                row["display"] = list(full["display"])
                row["events"] = fade["events"]
            rows.append(row)
            print(json.dumps({k: v for k, v in row.items() if k != "events"}), flush=True)
    return {"rows": rows}


def leak_control() -> dict:
    """Negative control: commit the display-wide record's metrics to the controller (the mistake the owner's
    expanded commit avoids) and show the digests of every extent-sensitive mode change."""
    from unittest.mock import patch

    from widgets.spotify_visualizer.visualizer_full_display import VisualizerFullDisplay

    def leaky(self, presentation):
        owner = self._owner_ref()
        owner.host.apply_visualizer_presentation(presentation)
        owner.controller.commit_presentation_metrics(presentation)

    out = {}
    for mode in EXTENT_SENSITIVE:
        clip = shipped_clip(4.0) if mode == "waveform_ribbon" else looped_fixture()
        ordinary = series_digest(owner_replay(clip, mode)["digests"])
        with patch.object(VisualizerFullDisplay, "_commit_wide", leaky):
            leaked = series_digest(owner_replay(clip, mode, expand_at=0)["digests"])
        out[mode] = {"ordinary": ordinary, "leaked": leaked, "detected": ordinary != leaked}
        print("leak_control", mode, out[mode]["detected"], flush=True)
    return out


def round_trip() -> dict:
    """The ordinary record, committed extent and drawn item before an expand and after the collapse."""
    clip = looped_fixture()
    out = {}
    for label, committed in (("authored_card", None), ("custom_card", CUSTOM_CARD)):
        result = owner_replay(clip, MODE, expand_at=30, collapse_at=300, animate=True, committed=committed)
        records = result["ordinary"]
        before, after, drawn = records["before"], records["after"], records["after_drawn"]
        out[label] = {
            "equal": before == after,
            "repr_bytes_equal": repr(before).encode() == repr(after).encode(),
            "drawn_equals_ordinary": drawn == after,
            "committed_extent_before_after": [list(records["before_extent"]), list(records["after_extent"])],
            "outer_rect": list(after.outer_rect), "viewport_extent": list(after.viewport_extent),
            "expanded_drawn_rect": list(result["drawn"][200]),
            "events": result["events"],
            "sha256_before": hashlib.sha256(repr(before).encode()).hexdigest(),
            "sha256_after": hashlib.sha256(repr(after).encode()).hexdigest(),
        }
        print(label, json.dumps({k: v for k, v in out[label].items() if not k.startswith("sha")}), flush=True)
    return out


#: Every capable mode is rendered on these two (Extruded Bubble, the gate mode, on all of ``DISPLAYS``).
MODE_DISPLAYS = ("16x9_3840x2160_150", "portrait_1080x1920_100")


def renders(out_dir: Path, webp: Path, seconds: float) -> dict:
    from tools import evidence_media

    clip = shipped_clip(max(seconds, 8.0))          # native PCM: every capable mode, Waveform included, replays it
    capture_at = min(len(clip.frames) - 1, 420)
    table: dict[str, Any] = {}
    jobs = [(MODE, display) for display in DISPLAYS]
    jobs += [(mode, display) for mode in capable_modes() if mode != MODE
             for display in DISPLAYS if display[0] in MODE_DISPLAYS]
    for mode, (label, logical, dpr) in jobs:
        result = render_views(clip, logical=logical, dpr=dpr, capture_at=capture_at, mode=mode)
        for view in ("ordinary", "expanded"):
            image = result[view].pop("image")
            image.save(out_dir / f"{mode}_{label}_{'card' if view == 'ordinary' else 'expanded'}.png")
        table[f"{mode}/{label}"] = result
        print(mode, label, json.dumps(result["expanded"]), flush=True)
    with artifact_paths.scratch("expanded-m2") as scratch:
        clip = load_recording(RECORDINGS[0], seconds)
        sequence = render_views(clip, logical=(1920, 1080), dpr=1.0, capture_at=0,
                                sequence=(360, 640), sequence_out=scratch, enter_at=400, collapse_at=560, stride=4)
        frames = sorted(scratch.glob("frame_*.png"))
        receipt = evidence_media.animated_webp(frames, webp, fps=24)
        table["fade_through"] = {"frames": len(frames), "webp": receipt, "logical": sequence["logical"],
                                 "enter_at_frame": 400, "collapse_at_frame": 560, "stride": 4}
    return table


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence(AREA, TOPIC, "gate2"))
    parser.add_argument("--webp", type=artifact_paths.webp_arg,
                        default=artifact_paths.default_webp(AREA, TOPIC, "fade_through"))
    parser.add_argument("--seconds", type=float, default=12.0, help="seconds of each recording to replay")
    parser.add_argument("--digests-only", action="store_true",
                        help="ordinary digests only (runs on a tree without the M2 route, e.g. main)")
    args = parser.parse_args(argv)

    from rendering.quick.bootstrap import configure_quick_graphics
    from tools.tool_backend import start_tool_backend

    configure_quick_graphics(reason="expanded-visualizer-evidence")   # the product's default backend, Vulkan
    from PySide6.QtWidgets import QApplication

    app = QApplication(["expanded-visualizer-evidence"])
    start_tool_backend()                     # before any window: the owner replay's runtime and the hidden host
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    import subprocess

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    document: dict[str, Any] = {"commit": commit, "seconds": args.seconds, "preset": "Preset 1 (index 0)",
                                "digests": digests(args.seconds, ordinary_only=args.digests_only)}
    if not args.digests_only:
        document["leak_control"] = leak_control()
        document["round_trip"] = round_trip()
        document["renders"] = renders(out_dir, Path(args.webp), args.seconds)
    name = "main_digests.json" if args.digests_only else "summary.json"
    (out_dir / name).write_text(json.dumps(document, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"wrote {out_dir / name}", flush=True)
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
