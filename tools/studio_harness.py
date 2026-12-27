"""The Studio harness: Settings and a Studio through the product's real
path, every stage as an animated WebP, with the ``[STUDIO] live`` times and the time to full visibility.

One ``tools/d1_run.py`` run of the real saver on ONE named display (``--studio-session``). Inside the saver this
module's ``StudioSessionDriver`` takes the saver's own Settings entry ``--settings-at`` seconds after its first reveal
(the context menu's Settings action on that display's window, ``DisplayManager._handle_quick_context_action``: the
saver has no Settings key), then drives the rest the way a person would, through the product's own objects:

1. ``settings_open``: from the Settings request until the dialog is fully visible, plus a dwell;
2. ``studio_open``: the Visualizers page, the mode's OPEN STUDIO button (a press and a release queued to the button,
   d1_run's in-process route: an empty-region window drops posted pointers) until the Studio is fully visible;
3. ``studio_swap``: the shell's mode picker route (``modeSwitchRequested``) until the next mode is fully visible;
4. ``studio_exit``: the shell's Close route (``requestCloseFrom("close button")``) until the Studio window is gone;
5. ``settings_close``: the dialog's own close (as its title bar's) until it is hidden.

"Fully visible": Settings shown at opacity 1; the Studio's controller ``presented`` (the reveal, and after rung 3
the end of its fade-in). Each stage's frames are grabbed every ``FRAME_MS`` and written as one animated WebP at the
run's exit (``tools/evidence_media.animated_webp``), with ``studio_harness.json`` (the timeline, the ``[STUDIO]``
lines, each stage's times).

**Who.** ``--hidden`` (agents, the default for anything automated): every window of the run is presented with an
EMPTY WINDOW REGION before its first show, so nothing can show a pixel or take a click
(``visualizer_live_check.install_invisible_windows`` for the saver's windows; the same region here for Settings and the
Studio; tooltips and ``StyledPopup`` never shown; the parent's guard kills the run if any window could show a
pixel). Frames are then composed in process: Settings rendered by Qt at its window opacity, each Studio window's
swap chain read back on its render thread (``d1_run._FrameGrab``'s route, alpha kept) at its place. Without
``--hidden`` (the lead only, on Display 1) the windows are real and each frame is the display's own picture.

**The Theme Studio** (``--theme-studio``): stage 2 is the Themes page's OPEN STUDIO, ``--commit KEY=JSON`` edits a part of
the draft (``ui/studio/appearance/draft.py``'s keys) and ``--save`` is Save As New Theme, its question answered with
``THEME_NAME``. The report then says which theme the profile chose and which one the saver behind it drew with
(``theme``), and the saver's own pictures before Settings and after it come from ``--step AT:grab:LABEL``.

``PY tools/studio_harness.py --hidden [--display 1] [--mode spectrum] [--switch-to sphere] [--profile DIR]
[--clip PATH|none] [--settings-at 8] [--dwell 0.8] [--out DIR] [--label L]``. Output: layout ``studio/harness``.

A Studio opens paused, where an edit shows at once and is then replayed exactly (about 1 s for Waveform at 4K).
``--play`` before ``--commit`` presses Play, so the edit plays on: use it to time an edit while playing.
"""
from __future__ import annotations

import argparse
import atexit
import contextlib
import ctypes
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths  # noqa: E402
from tools.hidden_window_region import set_empty_region as _set_empty_region  # noqa: E402

STAGES = ("settings_open", "studio_open", "studio_swap", "studio_exit", "settings_close")
FRAME_MS = 50                       # a frame every 50 ms while a stage runs
WAIT_S = 25.0                       # a stage that does not reach its edge in this long fails (and the run cleans up)
MAX_FRAME_SIDE = 960
REPORT_NAME = "studio_harness.json"
THEME_NAME = "Harness Theme"


# -- runner side (inside the saver) -------------------------------------------------------------------------------------

def _grabs_abandoned_in_flight() -> int:
    """Grabs dropped while Qt still had their read-back (d1_run keeps those until filled; plan 13.1c)."""
    import tools.d1_run as d1_run
    return int(getattr(d1_run, "GRABS_ABANDONED_IN_FLIGHT", 0))


class _LineTap(logging.Handler):
    """The ``[STUDIO]`` log lines, with when they were written."""

    def __init__(self, driver) -> None:
        super().__init__(logging.INFO)
        self.driver = driver

    def emit(self, record) -> None:
        try:
            message = record.getMessage()
        except Exception:
            return
        if message.startswith("[STUDIO] "):
            self.driver.lines.append({"at": self.driver.now(), "line": message})


def _natively_visible(widget) -> bool:
    try:
        return bool(ctypes.WinDLL("user32").IsWindowVisible(int(widget.winId())))
    except Exception:
        return False


def _alpha_image(frame):
    """A swap chain read-back (``d1_run.RawFrame``) as a premultiplied QImage that owns its bytes (alpha kept: a
    Studio window fading over Settings is transparent where it has not faded in)."""
    from PySide6.QtGui import QImage, QRhiTexture
    formats = {QRhiTexture.Format.RGBA8: QImage.Format.Format_RGBA8888_Premultiplied,
               QRhiTexture.Format.BGRA8: QImage.Format.Format_ARGB32_Premultiplied}
    image_format = formats.get(frame.texture_format)
    if image_format is None:
        raise RuntimeError(f"no image format for {frame.texture_format}")
    image = QImage(bytes(frame.data), frame.width, frame.height, frame.width * 4, image_format).copy()
    return image.mirrored(False, True) if frame.y_up else image


class StudioSessionDriver:
    """Runner side: after the saver's first reveal, follows the Settings request the run's key step makes, then
    drives the Studio's stages; records frames and times, writes the WebPs and ``studio_harness.json`` at exit."""

    themes = False   # ``--theme-studio``: the Themes page's OPEN STUDIO instead of the Visualizers page's

    def __init__(self, spec: dict, *, out: Path, display: int, hidden: bool) -> None:
        self.spec = dict(spec)
        self.mode = str(self.spec["mode"])
        self.switch_to = str(self.spec["switch_to"])
        self.themes = bool(self.spec.get("theme_studio", False))
        self.theme: dict = {}
        # Plan 13.1: ``--switch-to none`` exits from the opened mode; ``steps`` (in command-line order) run through the
        # bridge, one per dwell, once the first mode is fully visible (the operator's path): ["workspace", id],
        # ["value", property id, JSON value] (``commitValue``), ["preset", group, preset id] (``applyPreset``) or ["play",
        # true] (the Play button; a Studio opens paused, where an edit is replayed exactly instead of playing on).
        self.commits = [tuple(step) for step in self.spec.get("steps", ())]
        self.save = bool(self.spec.get("save", False))   # Save (Custom only) after the commits
        self.dwell_s = float(self.spec.get("dwell", 0.8))
        self.out = Path(out)
        self.display = int(display)
        self.hidden = bool(hidden)
        self.began = time.monotonic()
        self.events: list[dict] = []
        self.lines: list[dict] = []
        self.failures: list[str] = []
        self.popups: list[str] = []
        self.frames: dict[str, list] = {stage: [] for stage in STAGES}
        self.frame_cost_ms: list[float] = []
        self.stage: str | None = None
        self.dialog = None
        self.controller = None
        self._timer = None
        self._grabs: dict[int, object] = {}            # id(window) -> pending d1_run._FrameGrab
        self._latest: dict[int, object] = {}           # id(window) -> its latest QImage
        self._wait = None                              # (predicate, on_done, deadline, what)
        self._done = False

    # -- installation ------------------------------------------------------------------------------------------------

    def install(self) -> None:
        from engine import engine_handlers
        driver = self
        request = engine_handlers.request_settings_requested

        def recorded_request(engine, *args, **kwargs):
            if "settings_requested" not in {event["event"] for event in driver.events}:
                if getattr(driver, "_no_tooltips", None) is not None:
                    from PySide6.QtWidgets import QApplication
                    QApplication.instance().installEventFilter(driver._no_tooltips)
                driver.event("settings_requested")
                driver._begin_stage("settings_open")
            return request(engine, *args, **kwargs)

        engine_handlers.request_settings_requested = recorded_request
        from engine.screensaver_engine import ScreensaverEngine
        reveal = ScreensaverEngine._freeze_revealed_generation

        def recorded_reveal(engine, *args, **kwargs):
            try:
                return reveal(engine, *args, **kwargs)
            finally:
                driver._arm(engine)

        ScreensaverEngine._freeze_revealed_generation = recorded_reveal
        self._patch_windows()
        atexit.register(self.finish)

    def _patch_windows(self) -> None:
        from PySide6.QtCore import QEvent, QObject, Qt
        from PySide6.QtWidgets import QApplication
        from engine import engine_handlers
        from ui.styled_popup import StyledPopup
        from ui.studio.surface import StudioWindowSurface

        driver = self
        dialog_class = engine_handlers._settings_dialog_class()
        set_visible, show_event = dialog_class.setVisible, dialog_class.showEvent

        def harness_set_visible(dialog, visible):
            if visible and not dialog.isVisible():
                driver._place(dialog)
                if driver.hidden:
                    dialog.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
                    _set_empty_region(int(dialog.winId()))     # the native window exists, not yet shown
            return set_visible(dialog, visible)

        def recorded_show(dialog, event):
            result = show_event(dialog, event)
            if driver.dialog is None:
                driver.dialog = dialog
                driver.event("settings_shown")
            return result

        dialog_class.setVisible = harness_set_visible
        dialog_class.showEvent = recorded_show
        surface_show = StudioWindowSurface.show

        def harness_surface_show(surface):
            if driver.hidden:
                # Never the foreground: the Studio window asks for activation at its show and at each raise
                # (ui/studio/surface.py), and an empty region does not stop Windows from moving the foreground to it,
                # which took the operator's focus from a game (12 Dec). Qt refuses requestActivate on this flag.
                surface.window.setFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
                _set_empty_region(int(surface.window.winId()))
            driver.event("studio_window_shown", mode=getattr(surface, "_harness_mode", None))
            return surface_show(surface)

        StudioWindowSurface.show = harness_surface_show
        if self.themes:
            from ui.studio.appearance.surface import AppearanceWindowSurface

            AppearanceWindowSurface.show = harness_surface_show     # the shell windows share the inherited one
        if self.hidden:
            # An invisible window is never topmost (the guard's rule): the Settings session's close returns the display
            # windows to the topmost band (R-279), which a hidden run's windows never join.
            from rendering.quick.window import QuickDisplayWindow
            lowered = QuickDisplayWindow.set_settings_session_lowered
            QuickDisplayWindow.set_settings_session_lowered = (
                lambda window, value: lowered(window, value) if value else False)
            def no_popup(popup):
                driver.popups.append(str(getattr(popup, "_title", "") or popup.windowTitle()))
                driver.event("popup", title=driver.popups[-1])
                field = getattr(popup, "_content", None)
                if driver.themes and field is not None and field.objectName() == "themeNameInput":
                    field.setText(THEME_NAME)
                    popup._result_value = "save"
                    return 1
                return 0
            StyledPopup.exec = no_popup

            class NoToolTips(QObject):
                def eventFilter(self, _watched, event):            # noqa: N802 (Qt override)
                    return event.type() == QEvent.Type.ToolTip

            self._no_tooltips = NoToolTips()      # installed on the application at the Settings request

    def _place(self, dialog) -> None:
        from tools import live_check_display_guard
        try:
            screen = live_check_display_guard.screen_for_display(self.display)
            if screen is not None:
                live_check_display_guard.place_on_screen(dialog, screen)
        except live_check_display_guard.DisplayRefused as exc:
            self.fail(f"Settings cannot be placed on display {self.display}: {exc}")

    # -- the session -------------------------------------------------------------------------------------------------

    def _arm(self, engine) -> None:
        """The saver's first reveal: its own Settings entry (the context menu's Settings action, on this display's
        window) is taken ``settings_at`` seconds later."""
        if getattr(self, "_armed", False):
            return
        self._armed = True
        from PySide6.QtCore import QTimer
        # After the saver's own logging setup (which replaces the root logger's handlers).
        logging.getLogger().addHandler(_LineTap(self))
        self.event("armed")

        def open_settings() -> None:
            try:
                manager = engine.display_manager
                unit = next(unit for unit in tuple(manager.displays)
                            if unit.screen_index == self.display and not unit.is_retired)
                self.event("context_menu_settings")
                manager._handle_quick_context_action(unit, "settings", "")
            except Exception as exc:
                self.fail(f"settings_open: the Settings entry could not be taken: {exc!r}")

        QTimer.singleShot(int(float(self.spec.get("settings_at", 8.0)) * 1000.0), engine, open_settings)

    def now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self.now(), "stage": self.stage, **fields})

    def fail(self, why: str) -> None:
        self.failures.append(why)
        self.event("failure", why=why)

    def _begin_stage(self, stage: str) -> None:
        from PySide6.QtCore import QTimer
        self.stage = stage
        self.event("stage_begin")
        if self._timer is None:
            self._timer = QTimer()
            self._timer.setInterval(FRAME_MS)
            self._timer.timeout.connect(self._tick)
            self._timer.start()
            self._wait = (self._settings_full, self._after_settings_open, time.monotonic() + WAIT_S,
                          "Settings fully visible")

    def _until(self, predicate, on_done, what: str) -> None:
        self._wait = (predicate, on_done, time.monotonic() + WAIT_S, what)

    def _after(self, seconds: float, on_done) -> None:
        end = time.monotonic() + seconds
        self._wait = (lambda: time.monotonic() >= end, on_done, end + 1.0, "dwell")

    def _sample_native(self) -> None:
        """Plan 13.1: an event whenever the core's in-flight counts change (``job_images_retiring`` and the other
        kinds a destruction barrier waits for), so the timeline shows which step leaves work in flight."""
        core = getattr(self, "_native_core", False)
        if core is False:
            try:
                from rendering.quick.bootstrap import native_core
                core = native_core()        # the running backend's core (None on a degraded display)
            except Exception:
                core = None
            self._native_core = core
        if core is None:
            return
        try:
            jobs = core.job_counts()
        except Exception:
            return
        counts = {kind: int(jobs.get(kind, 0)) for kind in core.IN_FLIGHT_WORK}
        # R-282's counters where the core has them (ABI 63): what a window's invalidation released or left to services.
        for kind in ("job_windows_invalidated", "job_images_released_at_invalidation",
                     "job_images_retired_after_invalidation", "job_images_left_to_services", "readbacks_kept"):
            if kind in jobs:
                counts[kind] = int(jobs[kind])
        if counts != getattr(self, "_native_counts", None):
            self._native_counts = counts
            self.event("native_in_flight", **counts)

    def _tick(self) -> None:
        began = time.perf_counter()
        self._sample_native()
        try:
            self._grab_frame()
        except Exception as exc:                       # a frame is evidence, never the run's end
            self.event("frame_error", error=repr(exc))
        self.frame_cost_ms.append(round((time.perf_counter() - began) * 1000.0, 2))
        if self._wait is None:
            return
        predicate, on_done, deadline, what = self._wait
        try:
            reached = bool(predicate())
        except Exception as exc:
            reached = False
            self.event("wait_error", what=what, error=repr(exc))
        if reached:
            self._wait = None
            on_done()
        elif time.monotonic() > deadline:
            self._wait = None
            self.fail(f"{self.stage}: {what} not reached in {WAIT_S:g} s")
            self._clean_up()

    # stage edges

    def _settings_full(self) -> bool:
        dialog = self.dialog
        return dialog is not None and _natively_visible(dialog) and dialog.windowOpacity() >= 0.999

    def _after_settings_open(self) -> None:
        self.event("settings_full")
        self._after(self.dwell_s, self._open_studio)

    def _open_studio(self) -> None:
        from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from core.settings.visualizer_mode_settings import require_mode_settings
        self.stage = "studio_open"
        self.event("stage_begin")
        try:
            dialog = self.dialog
            dialog._switch_tab(dialog._tab_index_for_key("themes" if self.themes else "visualizers"))
            if self.themes:
                button = dialog.themes_tab.studio_btn
            else:
                tab = dialog.visualizers_tab
                tab._select_mode_page(self.mode)
                button = getattr(tab, f"_{require_mode_settings(self.mode).prefix}_studio_button")
            centre = QPointF(button.width() / 2.0, button.height() / 2.0)
            for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                                  (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
                QCoreApplication.postEvent(button, QMouseEvent(kind, centre, QPointF(button.mapToGlobal(centre)),
                                                               Qt.MouseButton.LeftButton, buttons,
                                                               Qt.KeyboardModifier.NoModifier))
            self.event("studio_button_pressed", button=button.objectName())
        except Exception as exc:
            self.fail(f"studio_open: the Studio button could not be pressed: {exc!r}")
            self._clean_up()
            return
        self._until(self._studio_attached, self._watch_presented, "a Studio controller")

    def _studio_attached(self) -> bool:
        if self.themes:
            from ui.studio.appearance.controller import AppearanceController as StudioController
        else:
            from ui.studio.controller import StudioController
        self.controller = StudioController.active()
        return self.controller is not None

    def _watch_presented(self) -> None:
        controller = self.controller
        self._presented_count = 0

        def presented() -> None:
            self._presented_count += 1
            self.event("studio_full", mode="themes" if self.themes else controller.adapter.mode_id)

        controller.presented.connect(presented)
        controller.closed.connect(lambda: self.event("studio_closed"))
        self._until(lambda: self._presented_count >= 1, lambda: self._after(self.dwell_s, self._commit_next),
                    "the Studio fully visible")

    def _commit_next(self) -> None:
        if not self.commits:
            if self.save and self.themes:
                self.save = False
                self.event("studio_save")
                self.controller.bridge.saveAsNew()
                self.event("studio_saved", words=self.controller.bridge.property("message"))
                self._after(self.dwell_s, self._commit_next)
                return
            if self.save:
                self.save = False
                store = getattr(self.controller, "store", None)
                curated = getattr(store, "_curated_index", lambda: None)()
                if curated is not None:     # never write a curated preset's file (presets are the operator's)
                    self.fail(f"save refused: the selected slot is curated preset {curated}, not Custom")
                    return
                self.event("studio_save")
                self.controller.bridge.saveCurrent()
                self._after(self.dwell_s, self._commit_next)
                return
            self._exit_studio() if self.switch_to == "none" else self._switch_mode()
            return
        kind, first, *rest = self.commits.pop(0)
        bridge = self.controller.bridge
        if kind == "play":
            self.event("studio_play", playing=not self.controller.transport.playing)
            bridge.togglePlay()
        elif kind == "workspace":
            self.event("studio_workspace", workspace=first)
            bridge.setWorkspace(first)
        elif kind == "preset":
            self.event("studio_preset", group=first, preset=rest[0])
            bridge.applyPreset(first, rest[0])
        elif self.themes:
            self.event("studio_commit", property_id=first, value=rest[0])
            self.controller.session.set((first,), rest[0], first)
        else:
            self.event("studio_commit", property_id=first, value=rest[0])
            bridge.commitValue(first, 0, rest[0])
        self._after(self.dwell_s, self._commit_next)

    def _switch_mode(self) -> None:
        self.stage = "studio_swap"
        self.event("stage_begin", to=self.switch_to)
        self.controller.bridge.modeSwitchRequested.emit(self.switch_to)
        self._until(lambda: self._presented_count >= 2, lambda: self._after(self.dwell_s, self._exit_studio),
                    "the next mode fully visible")

    def _exit_studio(self) -> None:
        self.stage = "studio_exit"
        self.event("stage_begin")
        surface = self.controller.surface
        self._exit_window_gone = False
        if surface is not None:
            surface.window.destroyed.connect(lambda *_a: self._mark_exit_window_gone())
        self.controller.bridge.requestCloseFrom("close button")
        self._until(lambda: self._exit_window_gone and self.controller.state == "closed" and self._settings_full(),
                    lambda: self._after(self.dwell_s, self._close_settings), "the Studio gone, Settings back")

    def _mark_exit_window_gone(self) -> None:
        self._exit_window_gone = True
        self.event("studio_window_gone")

    def _close_settings(self) -> None:
        self.stage = "settings_close"
        self.event("stage_begin")
        if self.themes:
            from ui.appearance_selection import read_appearance_state

            self.theme["chosen"] = read_appearance_state(self.dialog._settings).selected_id
        self.dialog.close()
        self._until(lambda: self.dialog is None or not _natively_visible(self.dialog),
                    lambda: self._after(self.dwell_s, self._end), "Settings hidden")

    def _end(self) -> None:
        self.event("session_end")
        if self.themes:
            from ui.widget_theme_active import get_active_widget_theme

            drawn = get_active_widget_theme()
            self.theme.update(drawn=drawn.theme_id, name=drawn.name, card=drawn.colors["card.background"].as_list())
        self.stage = None
        self._done = True
        if self._timer is not None:
            self._timer.stop()

    def _clean_up(self) -> None:
        """A stage failed: close what is open (the Studio, then Settings) so the run ends as it began."""
        with contextlib.suppress(Exception):
            if self.controller is not None and self.controller.state in ("opening", "presented"):
                self.controller.close_from("harness clean-up")
        with contextlib.suppress(Exception):
            if self.dialog is not None and self.dialog.isVisible():
                self.dialog.close()
        self._end()

    # -- frames ------------------------------------------------------------------------------------------------------

    def _studio_windows(self) -> list:
        """(window, on screen) of the held old window and the current one, bottom to top."""
        controller = self.controller
        rows = []
        for surface in (getattr(controller, "_outgoing", None), getattr(controller, "surface", None)):
            if surface is None or getattr(surface, "_retired", True):
                continue
            window = surface.window
            rows.append((window, not getattr(surface, "_cloaked", False) and window.isVisible()))
        return rows

    def _grab_frame(self) -> None:
        if self.stage is None:
            return
        if not self.hidden:
            self._grab_screen()
            return
        from PySide6.QtCore import QRect, QRectF
        from PySide6.QtGui import QColor, QImage, QPainter
        dialog = self.dialog
        layers = []                                    # (rect in global logical px, QImage, opacity)
        if dialog is not None and _natively_visible(dialog):
            layers.append((dialog.frameGeometry(), dialog.grab().toImage(), float(dialog.windowOpacity())))
        for window, shown in self._studio_windows() if self.controller is not None else ():
            if not shown:
                # Cloaked: nothing of it is on screen, and a frame read now must never stand for it once shown.
                self._latest.pop(id(window), None)
                self._grabs.pop(id(window), None)
                continue
            self._request_studio_grab(window)
            image = self._latest.get(id(window))
            if shown and image is not None:
                layers.append((window.geometry(), image, 1.0))
        if not layers:
            # Nothing on screen: the backdrop alone, at the last frame's size, keeps the stage's time.
            size = getattr(self, "_last_size", None)
            if size is None:
                self.frames[self.stage].append(None)
                return
            blank = QImage(size[0], size[1], QImage.Format.Format_RGB32)
            blank.fill(QColor(48, 48, 52))
            self.frames[self.stage].append(blank)
            return
        bounds = QRect(layers[0][0])
        for rect, _image, _opacity in layers[1:]:
            bounds = bounds.united(rect)
        self._bounds = bounds if getattr(self, "_bounds", None) is None else self._bounds.united(bounds)
        bounds = self._bounds
        scale = min(1.0, MAX_FRAME_SIDE / max(bounds.width(), bounds.height()))
        canvas = QImage(max(1, round(bounds.width() * scale)), max(1, round(bounds.height() * scale)),
                        QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(QColor(48, 48, 52))
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for rect, image, opacity in layers:
            painter.setOpacity(opacity)
            target = QRectF((rect.x() - bounds.x()) * scale, (rect.y() - bounds.y()) * scale,
                            rect.width() * scale, rect.height() * scale)
            painter.drawImage(target, image)
        painter.end()
        self._last_size = (canvas.width(), canvas.height())
        self.frames[self.stage].append(canvas.convertToFormat(QImage.Format.Format_RGB32))

    def _request_studio_grab(self, window) -> None:
        from tools.d1_run import _FrameGrab
        key = id(window)
        if key in self._grabs:
            return

        token = object()

        def done(result, key=key) -> None:
            if self._grabs.get(key, (None,))[0] is not token:
                return                                 # requested before the window was cloaked again: dropped
            self._grabs.pop(key, None)
            if isinstance(result, Exception):
                return
            with contextlib.suppress(Exception):
                image = _alpha_image(result)
                if image.width() > MAX_FRAME_SIDE * 2:
                    image = image.scaledToWidth(MAX_FRAME_SIDE * 2)
                self._latest[key] = image

        self._grabs[key] = (token, _FrameGrab(window, done, timeout_ms=1000))

    def _grab_screen(self) -> None:
        """Visible runs (the lead's): the display's own picture around Settings and the Studio."""
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage
        from tools import live_check_display_guard
        screen = live_check_display_guard.screen_for_display(self.display)
        if screen is None:
            return
        image = screen.grabWindow(0).toImage()
        if max(image.width(), image.height()) > MAX_FRAME_SIDE:
            image = image.scaled(MAX_FRAME_SIDE, MAX_FRAME_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        self.frames[self.stage].append(image.convertToFormat(QImage.Format.Format_RGB32))

    # -- the report --------------------------------------------------------------------------------------------------

    def _at(self, name: str, *, stage: str | None = None, nth: int = 1) -> float | None:
        hits = [e["at"] for e in self.events if e["event"] == name and (stage is None or e.get("stage") == stage)]
        return hits[nth - 1] if len(hits) >= nth else None

    def _stage_begin(self, stage: str) -> float | None:
        return self._at("stage_begin", stage=stage) if stage != "settings_open" else self._at("settings_requested")

    def report(self) -> dict:
        def span(start, end):
            return None if start is None or end is None else round((end - start) * 1000.0)

        live = [line for line in self.lines if line["line"].startswith("[STUDIO] live ")]
        return {
            "mode": self.mode, "switch_to": self.switch_to, "hidden": self.hidden, "display": self.display,
            "complete": self._done and not self.failures, "failures": self.failures, "popups": self.popups,
            "grabs_abandoned_in_flight": _grabs_abandoned_in_flight(),   # 13.1c: kept by d1_run until Qt filled them
            "time_to_full_visibility_ms": {
                "settings_open": span(self._at("settings_requested"), self._at("settings_full")),
                "studio_open": span(self._stage_begin("studio_open"), self._at("studio_full", nth=1)),
                "studio_swap": span(self._stage_begin("studio_swap"), self._at("studio_full", nth=2)),
                "studio_exit_window_gone": span(self._stage_begin("studio_exit"), self._at("studio_window_gone")),
                "settings_close": span(self._stage_begin("settings_close"), self._at("session_end"))},
            "studio_live_lines": [line["line"] for line in live],
            "frame_grab_ms": {"count": len(self.frame_cost_ms),
                              "max": max(self.frame_cost_ms, default=0.0),
                              "mean": round(sum(self.frame_cost_ms) / max(1, len(self.frame_cost_ms)), 2)},
            "theme": self.theme, "events": self.events, "studio_lines": self.lines,
        }

    def finish(self) -> None:
        report = self.report()
        webps = {}
        for stage in STAGES:
            frames = [frame for frame in self.frames[stage]]
            images = _pil_frames(frames)
            if len(images) >= 2:
                try:
                    from tools.evidence_media import animated_webp
                    webps[stage] = animated_webp(images, self.out / f"{stage}.webp", fps=1000 // FRAME_MS)
                except Exception as exc:
                    webps[stage] = {"error": repr(exc)}
        report["webps"] = webps
        (self.out / REPORT_NAME).write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")


def _pil_frames(frames: list) -> list:
    """QImages as PIL images (a blank frame repeats the stage's first real size in grey)."""
    from PIL import Image
    images = []
    size = next(((f.width(), f.height()) for f in frames if f is not None), None)
    if size is None:
        return images
    for frame in frames:
        if frame is None:
            images.append(Image.new("RGB", size, (48, 48, 52)))
            continue
        frame = frame.convertToFormat(frame.Format.Format_RGB888)
        image = Image.frombuffer("RGB", (frame.width(), frame.height()), bytes(frame.constBits()), "raw", "RGB",
                                 frame.bytesPerLine(), 1)
        images.append(image.resize(size) if image.size != size else image.copy())
    return images


# -- parent: the d1_run run ----------------------------------------------------------------------------------------------

def _commit_pair(text: str) -> tuple:
    property_id, _, value = text.partition("=")
    if not property_id or not value:
        raise argparse.ArgumentTypeError("expected PROPERTY_ID=JSON")
    return "value", property_id, json.loads(value)


def _preset_pair(text: str) -> tuple:
    group, _, preset_id = text.rpartition("=")
    if not group or not preset_id:
        raise argparse.ArgumentTypeError("expected GROUP=PRESET_ID")
    return "preset", group, preset_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--display", type=int, default=1, help="the display (default 1; never 0)")
    parser.add_argument("--hidden", action="store_true", help="agents: every window invisible (empty region)")
    parser.add_argument("--mode", default="spectrum", help="the Studio opened first (default spectrum)")
    parser.add_argument("--switch-to", default="sphere", help="the mode the Studio switches to (default sphere)")
    parser.add_argument("--profile", type=Path, help="a profile folder (copied, never edited; default d1_run's frozen set, tests/fixtures/"
                             "saver_frozen_profile; %%APPDATA%% only to reproduce the operator's own setup)")
    parser.add_argument("--clip", default="none", help="recorded-music JSONL, or none (default)")
    parser.add_argument("--theme-studio", action="store_true", help="the Themes page's Studio instead of a Visualizer's")
    parser.add_argument("--step", action="append", default=[], metavar="AT:KIND:ARG", help="passed to d1_run (repeatable)")
    parser.add_argument("--settings-at", type=float, default=8.0, help="seconds after the saver's reveal (default 8)")
    parser.add_argument("--dwell", type=float, default=0.8, help="seconds kept after each stage's edge (default 0.8)")
    parser.add_argument("--seconds", type=float, default=90.0, help="the saver's --exit-after (default 90)")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, help="output folder (default layout studio/harness)")
    parser.add_argument("--label", help="run label for the default output folder")
    parser.add_argument("--commit", dest="steps", action="append", default=[], type=_commit_pair,
                        metavar="PROPERTY_ID=JSON",
                        help="a Studio edit committed once the first mode is fully visible (repeatable, one per dwell)")
    parser.add_argument("--apply-preset", dest="steps", action="append", type=_preset_pair, metavar="GROUP=PRESET_ID",
                        help="a card's starting point applied, e.g. 'Sheet=satin' (repeatable, in order)")
    parser.add_argument("--workspace", dest="steps", action="append", type=lambda text: ("workspace", text),
                        metavar="ID", help="switch the Studio's workspace, e.g. appearance (in order with the edits)")
    parser.add_argument("--play", dest="steps", action="append_const", const=("play", True),
                        help="press Play (again: Pause), in order with the edits; a Studio opens paused")
    parser.add_argument("--save", action="store_true",
                        help="Save after the commits; refused unless the mode's selected slot is Custom")
    parser.add_argument("--gui-stall-stacks", action="store_true",
                        help="the saver's GUI stall stacks, a Settings session's heartbeat included "
                             "(gui_stall_stacks_settings_session.log; Current_Plan 13.2t)")
    parser.add_argument("--setting", action="append", default=[], metavar="DOTTED.KEY=JSON",
                        help="passed to d1_run (repeatable), e.g. widgets.spotify_visualizer.expanded_display_requested=true")
    return parser


def d1_arguments(args, out: Path) -> list[str]:
    session = {"mode": args.mode, "switch_to": args.switch_to, "dwell": args.dwell, "settings_at": args.settings_at,
               "steps": [list(step) for step in args.steps], "save": bool(args.save), "theme_studio": args.theme_studio}
    argv = ["--display", str(args.display), "--seconds", f"{args.seconds:g}", "--mode", args.mode,
            "--clip", str(args.clip), "--out", str(out),
            f"--studio-session={json.dumps(session, separators=(',', ':'))}",
            "--setting", "widgets.spotify_visualizer.mode_activation=" + json.dumps(_activation(args))]
    if args.hidden:
        argv.append("--hidden")
    if args.gui_stall_stacks:
        argv += ["--diag", "gui-stall-stacks"]
    if args.profile is not None:
        argv += ["--profile", str(args.profile)]
    for setting in args.setting:
        argv += ["--setting", setting]
    for step in args.step:
        argv += ["--step", step]
    return argv


def _activation(args) -> dict:
    from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
    return build_visualizer_mode_activation([args.mode] + ([] if args.switch_to == "none" else [args.switch_to]))


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.theme_studio:
        args.switch_to = "none"
    if args.display == 0:
        print("REFUSED: never Display 0")
        return 2
    if args.mode == args.switch_to:
        print("REFUSED: --switch-to names another mode")
        return 2
    out = (artifact_paths.checked_output(args.out) if args.out is not None else artifact_paths.evidence_dir(
        "studio", "harness", artifact_paths.slug(args.label or artifact_paths.run_label(
            "hidden" if args.hidden else f"d{args.display}", args.mode, args.switch_to))))
    from tools import d1_run, evidence_media
    code = d1_run.main(d1_arguments(args, out))
    evidence_media.finish(0)                 # d1_run's scratch published whatever the verdict: a failure is evidence too
    report_path = Path(out) / REPORT_NAME
    if not report_path.exists():
        print(f"no {REPORT_NAME}: the session never ran (d1_run exit {code})")
        return code or 3
    report = json.loads(report_path.read_text(encoding="utf-8"))
    print(json.dumps({key: report[key] for key in ("complete", "failures", "time_to_full_visibility_ms",
                                                    "studio_live_lines", "frame_grab_ms", "theme")}, indent=1))
    for stage, receipt in report.get("webps", {}).items():
        print(f"{stage}: {receipt.get('path') or receipt}")
    print(f"evidence: {out}")
    return code or (0 if report["complete"] else 3)


if __name__ == "__main__":
    from tools import evidence_media
    raise SystemExit(evidence_media.finish(main()))
