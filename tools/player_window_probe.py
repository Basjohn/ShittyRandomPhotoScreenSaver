"""What the class of the player's window depends on, measured in a bare window with one Visualizer mode in it.

    python tools/player_window_probe.py all [--out <evidence dir>]          every question, each in a process of its own
    python tools/player_window_probe.py ask    --way expanded [--percent 100]
    python tools/player_window_probe.py step   --way titled --mode concrete_rain
    python tools/player_window_probe.py behind --way titled --mode extruded_bubble
    python tools/player_window_probe.py loop   --way titled
    python tools/player_window_probe.py full   --way titled
    python tools/player_window_probe.py show   --way titled --display 1     THE LEAD ONLY: a window one sees
    python tools/player_window_probe.py player --view small --display 1     THE LEAD ONLY: the built one (``smp/window``)

Everything but ``show`` and ``player`` runs on the tests' own desktop (``private_desktop.py``), where nobody sees a window and nothing
is composited: what it says of styles, rectangles, hit tests, messages, the GUI thread's time and the frames themselves
holds, and it says nothing of the pace on a screen, of the taskbar, or of a promotion to a direct flip.

Ways to a title bar of our own over a window that Windows still knows as an ordinary one:

- ``expanded``: Qt's ``ExpandedClientAreaHint`` with ``NoTitleBarBackgroundHint``;
- ``hooked``: a frameless Qt window that is given the real styles, its ``WM_NCCALCSIZE`` and ``WM_NCHITTEST`` answered by a
  hook on the window. In Python here, which is the measured price of it: a product would answer them in C++.

and to compare: ``titled`` (Windows' own bar) and ``tool`` (a tool window, as the Dashboard's displays are).

The mode is drawn by the product's own route, from the Studio's stored recording of it, its frames evaluated before
anything is timed. No sound is played and none is listened to. ``Docs/Research/Player_Window_Probe_2027-01-02.md``
has the results.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import statistics
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths  # noqa: E402

WAYS = ("titled", "expanded", "hooked", "tool")
SEEN = ("show", "player")                # what opens a window before the user's eyes
MODES = {"light": "spectrum", "extruded_bubble": "extruded_bubble", "concrete_rain": "concrete_rain"}
SIZE = (1200, 750)                      # the client area in device pixels; the steps go out from it
RATE = 90.0                             # the Visualizer's frames a second
HUNG = 110.0                            # seconds after which a question is hung
BAR = 32                                # our title bar's height, logical
BACK = (255, 0, 255)                    # the window's own colour: where it shows, the card is not

STYLES = {0x80000000: "POPUP", 0x00C00000: "CAPTION", 0x00080000: "SYSMENU", 0x00040000: "THICKFRAME",
          0x00020000: "MINIMIZEBOX", 0x00010000: "MAXIMIZEBOX"}
REAL = 0x00C00000 | 0x00080000 | 0x00040000 | 0x00020000 | 0x00010000
EX_STYLES = {0x00000080: "TOOLWINDOW", 0x00040000: "APPWINDOW", 0x08000000: "NOACTIVATE", 0x00000008: "TOPMOST",
             0x00080000: "LAYERED", 0x00200000: "NOREDIRECTIONBITMAP"}
HITS = {-1: "TRANSPARENT", 0: "NOWHERE", 1: "CLIENT", 2: "CAPTION", 3: "SYSMENU", 8: "MINBUTTON", 9: "MAXBUTTON", 10: "LEFT",
        11: "RIGHT", 12: "TOP", 13: "TOPLEFT", 14: "TOPRIGHT", 15: "BOTTOM", 16: "BOTTOMLEFT", 17: "BOTTOMRIGHT", 20: "CLOSE"}
WM_NCCALCSIZE, WM_NCHITTEST, WM_SYSCOMMAND, WM_NCLBUTTONDOWN = 0x0083, 0x0084, 0x0112, 0x00A1
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
SC_MINIMIZE, SC_MAXIMIZE, SC_RESTORE = 0xF020, 0xF030, 0xF120
NO_MOVE, NO_Z_NO_ACTIVATE, FRAME_CHANGED = 0x0002, 0x0004 | 0x0010, 0x0020

Rect = tuple[int, int, int, int]


# ----------------------------------------------------------------------------------------------------------- Windows

def _user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    lresult, wparam, lparam = ctypes.c_ssize_t, ctypes.c_size_t, ctypes.c_ssize_t
    for name, result, arguments in (
            ("GetWindowLongPtrW", lresult, [wintypes.HWND, ctypes.c_int]),
            ("SetWindowLongPtrW", lresult, [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]),
            ("SendMessageW", lresult, [wintypes.HWND, wintypes.UINT, wparam, lparam]),
            ("PostMessageW", wintypes.BOOL, [wintypes.HWND, wintypes.UINT, wparam, lparam]),
            ("GetWindow", wintypes.HWND, [wintypes.HWND, wintypes.UINT]),
            ("MonitorFromWindow", wintypes.HANDLE, [wintypes.HWND, wintypes.DWORD]),
            ("GetMonitorInfoW", wintypes.BOOL, [wintypes.HANDLE, ctypes.c_void_p]),
            ("SetWindowPos", wintypes.BOOL, [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]),
            ("ChildWindowFromPointEx", wintypes.HWND, [wintypes.HWND, wintypes.POINT, wintypes.UINT]),
            ("IsZoomed", wintypes.BOOL, [wintypes.HWND]), ("IsIconic", wintypes.BOOL, [wintypes.HWND]),
            ("IsWindowVisible", wintypes.BOOL, [wintypes.HWND]),
            ("GetDpiForWindow", wintypes.UINT, [wintypes.HWND])):
        function = getattr(user32, name)
        function.restype, function.argtypes = result, arguments
    return user32


USER32 = _user32() if sys.platform == "win32" else None


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


def _tuple(rect: wintypes.RECT) -> Rect:
    return rect.left, rect.top, rect.right, rect.bottom


def window_rect(hwnd: int) -> Rect:
    rect = wintypes.RECT()
    USER32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    return _tuple(rect)


def client_rect(hwnd: int) -> Rect:
    """On the screen."""
    rect, at = wintypes.RECT(), wintypes.POINT()
    USER32.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    USER32.ClientToScreen(wintypes.HWND(hwnd), ctypes.byref(at))
    return at.x, at.y, at.x + rect.right, at.y + rect.bottom


def monitor_rects(hwnd: int) -> tuple[Rect, Rect]:
    info = _MonitorInfo(ctypes.sizeof(_MonitorInfo))
    USER32.GetMonitorInfoW(USER32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    return _tuple(info.rcMonitor), _tuple(info.rcWork)


def frame_width(hwnd: int) -> int:
    """The sizing border with its padding, in pixels of the window's own scale."""
    dpi = USER32.GetDpiForWindow(hwnd)
    return USER32.GetSystemMetricsForDpi(32, dpi) + USER32.GetSystemMetricsForDpi(92, dpi)


def _names(value: int, table: dict[int, str]) -> list[str]:
    return [name for bits, name in table.items() if value & bits == bits]


def _dwm(hwnd: int, attribute: int, value) -> Any:
    result = ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), attribute, ctypes.byref(value),
                                                        ctypes.sizeof(value))
    if result:
        return f"refused 0x{result & 0xFFFFFFFF:08x}"
    return _tuple(value) if isinstance(value, wintypes.RECT) else value.value


def hit(hwnd: int, x: int, y: int) -> str:
    """What Windows is told for a pointer at this place of the window (from its top left): asked of the child that lies
    there first, and of the window when that one lets it through."""
    left, top, _right, _bottom = window_rect(hwnd)
    x, y = left + x, top + y
    place = ((y & 0xFFFF) << 16) | (x & 0xFFFF)
    at = wintypes.POINT(x, y)
    USER32.ScreenToClient(wintypes.HWND(hwnd), ctypes.byref(at))
    child = USER32.ChildWindowFromPointEx(hwnd, at, 0x0001 | 0x0002)          # no hidden and no disabled one
    if child and child != hwnd:
        said = USER32.SendMessageW(child, WM_NCHITTEST, 0, place)
        if said != -1:
            return f"{HITS.get(said, said)} (Qt's child)"
    return str(HITS.get(said := USER32.SendMessageW(hwnd, WM_NCHITTEST, 0, place), said))


def children(hwnd: int) -> list[str]:
    found: list[str] = []

    def one(child, _data) -> bool:
        name = ctypes.create_unicode_buffer(128)
        USER32.GetClassNameW(wintypes.HWND(child), name, 128)
        found.append(name.value)
        return True

    USER32.EnumChildWindows(wintypes.HWND(hwnd), ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(one), 0)
    return found


def facts(hwnd: int) -> dict:
    """What Windows knows of it, and what follows by Windows' own published rules."""
    style, ex_style = (USER32.GetWindowLongPtrW(hwnd, index) & 0xFFFFFFFF for index in (-16, -20))
    owner = int(USER32.GetWindow(hwnd, 4) or 0)
    styles, ex_styles = _names(style, STYLES), _names(ex_style, EX_STYLES)
    listed = "APPWINDOW" in ex_styles or (not owner and "TOOLWINDOW" not in ex_styles and "NOACTIVATE" not in ex_styles)
    left, top, right, _bottom = window_rect(hwnd)
    border, scale = frame_width(hwnd), USER32.GetDpiForWindow(hwnd) / 96.0
    wide, bar = right - left, round(BAR / 2 * scale)
    return {
        "style": f"0x{style:08x}", "styles": styles, "ex_styles": ex_styles, "owner": owner,
        "taskbar_and_alt_tab_by_rule": listed,
        "snaps_by_rule": {"THICKFRAME", "MAXIMIZEBOX"} <= set(styles),
        "window": window_rect(hwnd), "client": client_rect(hwnd),
        "seen_frame": _dwm(hwnd, 9, wintypes.RECT()), "frame_drawn_by_dwm": _dwm(hwnd, 1, wintypes.BOOL()),
        "children": children(hwnd),
        "hits": {"left edge": hit(hwnd, 2, 300), "top edge": hit(hwnd, wide // 2, 2), "corner": hit(hwnd, 2, 2),
                 "title bar": hit(hwnd, wide // 2, border + bar),
                 **{name: hit(hwnd, wide - border - round((place * 46 + 23) * scale), border + bar)
                    for place, name in enumerate(("close", "maximise", "minimise"))},
                 "content": hit(hwnd, wide // 2, 400)},
    }


class Hook:
    """``WM_NCCALCSIZE`` and ``WM_NCHITTEST`` of a window with the real styles answered as a title bar of our own needs it.
    ``calls`` and ``seconds``: how often Windows asked Python anything at all, and what the asking took."""

    def __init__(self, hwnd: int) -> None:
        self.hwnd, self.calls, self.seconds = hwnd, 0, 0.0
        self._comctl32 = ctypes.WinDLL("comctl32")
        arguments = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        self._next = self._comctl32.DefSubclassProc
        self._next.restype, self._next.argtypes = ctypes.c_ssize_t, arguments
        kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, *arguments, ctypes.c_size_t, ctypes.c_size_t)
        self._procedure = kind(self._answer)
        self._comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, kind, ctypes.c_size_t, ctypes.c_size_t]
        if not self._comctl32.SetWindowSubclass(hwnd, self._procedure, 1, 0):
            raise OSError("the window took no hook")

    def _answer(self, hwnd, message, wparam, lparam, _id, _data) -> int:
        began = time.perf_counter()
        self.calls += 1
        answer = None
        if message == WM_NCCALCSIZE and wparam:
            # The client area is the whole window; a maximised one hangs over by its border, which is taken off.
            if USER32.IsZoomed(hwnd):
                border, rect = frame_width(hwnd), ctypes.cast(lparam, ctypes.POINTER(wintypes.RECT)).contents
                rect.left, rect.top, rect.right, rect.bottom = (rect.left + border, rect.top + border,
                                                                rect.right - border, rect.bottom - border)
            answer = 0
        elif message == WM_NCHITTEST:
            answer = self._hit(hwnd, ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value)
        self.seconds += time.perf_counter() - began
        return self._next(hwnd, message, wparam, lparam) if answer is None else answer

    @staticmethod
    def _hit(hwnd, x: int, y: int) -> int:
        left, top, right, bottom = client_rect(hwnd)
        scale, border = USER32.GetDpiForWindow(hwnd) / 96.0, frame_width(hwnd)
        if not USER32.IsZoomed(hwnd):
            row = 0 if y < top + border else 2 if y >= bottom - border else 1
            column = 0 if x < left + border else 2 if x >= right - border else 1
            if (row, column) != (1, 1):
                return ((13, 12, 14), (10, 1, 11), (16, 15, 17))[row][column]
        if y < top + round((BAR + 8) * scale):
            button = int((right - x) / (46 * scale))
            return {0: 20, 1: 9, 2: 8}.get(button, 2)
        return 1


# --------------------------------------------------------------------------------------------------- window and scene

class Scene:
    """One hosted window of one way, with one mode that fills it, and the hand that pumps the GUI thread."""

    def __init__(self, way: str, mode: str, *, at: tuple[int, int] = (150, 150)) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor
        from PySide6.QtQuick import QQuickWindow

        from rendering.quick import bootstrap

        self.way, self.mode = way, MODES[mode]
        self.hook = None
        self.swapped: list[float] = []              # when each frame was handed on, on the render thread's own time
        self.feeding = False
        self._next_frame = 0.0
        kind = Qt.WindowType
        self.window = QQuickWindow()
        self.window.setFlags({"titled": kind.Window, "hooked": kind.Window | kind.FramelessWindowHint,
                              "expanded": kind.Window | kind.ExpandedClientAreaHint | kind.NoTitleBarBackgroundHint,
                              "tool": kind.Tool | kind.FramelessWindowHint}[way])
        self.window.setTitle("Player window probe")
        bootstrap.host_quick_window(self.window)
        self.window.setColor(QColor(*BACK))
        self.viewport = _viewport(self.mode, bootstrap.native_core(), self.window)
        self.window.frameSwapped.connect(lambda: self.swapped.append(time.perf_counter()),
                                         Qt.ConnectionType.DirectConnection)
        self.hwnd = int(self.window.winId())
        if way == "hooked":
            self.hook = Hook(self.hwnd)
            USER32.SetWindowLongPtrW(self.hwnd, -16, USER32.GetWindowLongPtrW(self.hwnd, -16) | REAL)
        USER32.SetWindowPos(self.hwnd, None, *at, 1, 1, NO_Z_NO_ACTIVATE | FRAME_CHANGED)
        self.size_client(*SIZE)
        self.window.widthChanged.connect(self.fit)
        self.window.heightChanged.connect(self.fit)
        self.frames = _recorded_frames(self.mode)
        self.fit()
        self.window.show()
        self.draw_whole()

    def fit(self, *_args) -> None:
        """The card fills the window: what a host of the player's tells its place."""
        width, height = float(self.window.width()), float(self.window.height())
        if width > 0 and height > 0:
            self.viewport.setSize(_size(width, height))
            self.viewport.fit_slot(width, height)

    def size_client(self, width: int, height: int) -> float:
        """Windows sizes it, as its own loop does at a step of the edge. The milliseconds the call held this thread."""
        outer, inner = window_rect(self.hwnd), client_rect(self.hwnd)
        began = time.perf_counter()
        USER32.SetWindowPos(self.hwnd, None, 0, 0, width + outer[2] - outer[0] - (inner[2] - inner[0]),
                            height + outer[3] - outer[1] - (inner[3] - inner[1]), NO_MOVE | NO_Z_NO_ACTIVATE)
        return (time.perf_counter() - began) * 1000.0

    def feed(self, number: int | None = None) -> None:
        self._next_frame += 1
        self.viewport.set_frame(self.frames[(int(self._next_frame) if number is None else number) % len(self.frames)])

    def pump(self, seconds: float, until: Callable[[], bool] | None = None) -> float:
        """The event loop for so long (or until so), never asleep. The milliseconds it was held in single calls: a turn
        of the loop that takes under a third of a millisecond is the loop's own."""
        from PySide6.QtCore import QCoreApplication

        held, end = 0.0, time.perf_counter() + seconds
        while (began := time.perf_counter()) < end and not (until is not None and until()):
            QCoreApplication.processEvents()
            took = time.perf_counter() - began
            if took > 0.0003:
                held += took
        return held * 1000.0

    def draw_whole(self, seconds: float = 45.0) -> None:
        """Until the mode's program stands and its picture is whole."""
        end, steady = time.perf_counter() + seconds, 0
        while steady < 12:
            count = len(self.swapped)
            self.feed(0)
            self.pump(0.2, lambda: len(self.swapped) > count)
            composite = self.viewport.route.trace_composite
            status = composite.content_status() if composite is not None else None
            whole = status is not None and status.draws and not status.warm_pending and not self.viewport.route.records_short
            steady = steady + 1 if whole else 0
            if time.perf_counter() > end:
                view, window = self.viewport, self.window
                raise RuntimeError(
                    f"{self.mode} in the {self.way} window did not become whole: {status}; frames {len(self.swapped)}, "
                    f"waits {view.route.waits}, failures {view.route.failures}, error {view._error!r}, card "
                    f"{view.width()}x{view.height()}, window {window.width()}x{window.height()} exposed {window.isExposed()}, "
                    f"framebuffer {view.framebuffer}, client {client_rect(self.hwnd)}")

    def close(self) -> None:
        from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, Qt

        self.viewport.detach()
        QMetaObject.invokeMethod(self.window, "hide", Qt.ConnectionType.QueuedConnection)     # never window.hide()
        self.window.deleteLater()
        self.pump(0.2)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _size(width: float, height: float):
    from PySide6.QtCore import QSizeF

    return QSizeF(width, height)


def _viewport(mode: str, core, window):
    """The Studio's viewport, the one ready item that draws a mode through the product's route without a display; without
    its backing, so that the window's own colour shows wherever the card is not."""
    from PySide6.QtQuick import QQuickItem

    from ui.studio.native_viewport import NativeStudioViewport
    from widgets.spotify_visualizer.presentation_geometry import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

    viewport = NativeStudioViewport(mode, core, window.contentItem())
    viewport.setFlag(QQuickItem.Flag.ItemHasContents, False)
    viewport.set_extent(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE, fill=True)
    return viewport


def _recorded_frames(mode: str, count: int = 45) -> list:
    """Half a second of the mode from the Studio's stored recording, evaluated before anything is timed."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from ui.studio.registry import create_adapter

    values = resolve_visualizer_activation_payload({"mode": mode}, mode=mode).resolved_config
    evaluator = create_adapter(mode).create_evaluator()
    try:
        evaluator.select(evaluator.fixtures()[0].id)
        return [evaluator.evaluate(2.0 + number / RATE, values) for number in range(count)]
    finally:
        evaluator.release()


# ------------------------------------------------------------------------------------------------------ the questions

def settle(scene: Scene, seconds: float = 0.4) -> dict:
    """Frames after a change of state: how many came, and whether their size is the client area's."""
    grabs = Grabs(scene)
    before = len(scene.swapped)
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        scene.feed()
        scene.pump(1.0 / RATE)
    left, top, right, bottom = client_rect(scene.hwnd)
    images = grabs.take()
    last = images[-1] if images else None
    return {"frames": len(scene.swapped) - before, "client": (right - left, bottom - top),
            "frame": None if last is None else (last.shape[1], last.shape[0]),
            "strip": None if last is None else strip(last)}


def ask(way: str, mode: str) -> dict:
    """Styles, hit tests, maximise, minimise, and that the picture goes on in each of them."""
    scene = Scene(way, mode)
    out = {"dpi": USER32.GetDpiForWindow(scene.hwnd), "ratio": scene.window.effectiveDevicePixelRatio(),
           "normal": {**facts(scene.hwnd), "draws": settle(scene)}}
    placed = window_rect(scene.hwnd)
    for name, command in (("maximised", SC_MAXIMIZE), ("restored", SC_RESTORE), ("minimised", SC_MINIMIZE), ("back", SC_RESTORE)):
        USER32.PostMessageW(scene.hwnd, WM_SYSCOMMAND, command, 0)      # what Win+Up, the menu and the taskbar send
        scene.pump(0.3)
        monitor, work = monitor_rects(scene.hwnd)
        out[name] = {"zoomed": bool(USER32.IsZoomed(scene.hwnd)), "iconic": bool(USER32.IsIconic(scene.hwnd)),
                     "qt": scene.window.windowState().name, "exposed": scene.window.isExposed(),
                     "window": window_rect(scene.hwnd), "client": client_rect(scene.hwnd), "work_area": work, "monitor": monitor,
                     "in_its_place": window_rect(scene.hwnd) == placed, "draws": settle(scene)}
        if name == "maximised":
            out[name]["hits"] = facts(scene.hwnd)["hits"]
            out[name]["styles"] = facts(scene.hwnd)["styles"]
    if scene.hook is not None:
        out["hook"] = {"calls": scene.hook.calls, "us_each": round(scene.hook.seconds / max(1, scene.hook.calls) * 1e6, 1)}
    scene.close()
    return out


def spread(values: list[float]) -> dict:
    ordered = sorted(values)
    return {"n": len(values), "median": round(statistics.median(values), 2),
            "p95": round(ordered[int(0.95 * (len(ordered) - 1))], 2), "longest": round(ordered[-1], 2)}


def step(way: str, mode: str, rounds: int = 3) -> dict:
    """What a tick of the Visualizer's 90 a second costs the GUI thread: at rest, with the window's edge moved in each,
    and with the card alone moved in a window that stands still (what a display does today). ``call``: Windows' sizing call
    alone. The probe's own preparing of a frame is in all three."""
    scene = Scene(way, mode)
    parts: dict[str, list[float]] = {"rest": [], "edge": [], "call": [], "card": []}
    frames = {"rest": 0, "edge": 0, "card": 0}
    width, height = SIZE

    def tick(part: str, change: Callable[[], float]) -> None:
        began = time.perf_counter()
        called = change()
        fed = time.perf_counter()
        scene.feed()
        held = called + (time.perf_counter() - fed) * 1000.0
        held += scene.pump(1.0 / RATE - (time.perf_counter() - began))
        parts[part].append(held)
        if part == "edge":
            parts["call"].append(called)

    def card(number: int) -> float:
        began = time.perf_counter()
        ratio = scene.window.effectiveDevicePixelRatio()
        scene.viewport.setSize(_size((width - 4 * number) / ratio, (height - 2 * number) / ratio))
        return (time.perf_counter() - began) * 1000.0

    for _round in range(rounds):
        for part, change in (("rest", lambda _number: 0.0), ("card", card),
                             ("edge", lambda number: scene.size_client(width + 8 * number, height + 5 * number))):
            scene.fit()
            scene.pump(0.3)
            before = len(scene.swapped)
            for number in [*range(1, 31), *range(29, -1, -1)]:
                tick(part, lambda number=number: change(number))
            frames[part] += len(scene.swapped) - before
    scene.close()
    return {**{part: spread(values) for part, values in parts.items()}, "frames_for_180_ticks": frames}


class Grabs:
    """Every frame the window draws, read back from its own swap chain on the render thread, in order."""

    def __init__(self, scene: Scene) -> None:
        from PySide6.QtCore import Qt

        from tools.d1_run import completed_frame, request_back_buffer_read

        self._scene, self._waiting, self._done, self.failed = scene, [], [], []

        def rendered() -> None:
            try:
                while self._waiting and (frame := completed_frame(scene.window, self._waiting[0])) is not None:
                    self._waiting.pop(0)
                    self._done.append(frame)
                if self._taking:
                    self._waiting.append(request_back_buffer_read(scene.window))
            except Exception as exc:                                # a slot of the render thread must not raise
                self.failed.append(repr(exc))

        self._taking = True
        self._slot = rendered
        scene.window.afterRendering.connect(rendered, Qt.ConnectionType.DirectConnection)

    def count(self) -> int:
        return len(self._done) + len(self._waiting)

    def take(self) -> list:
        """The frames as arrays of RGB, top row first. A read is complete only some frames later, so a few more follow."""
        import numpy
        from PySide6.QtGui import QRhiTexture

        self._taking = False
        for _ in range(12):
            if not self._waiting:
                break
            count = len(self._scene.swapped)
            self._scene.window.update()
            self._scene.pump(0.2, lambda: len(self._scene.swapped) > count)
        self._scene.window.afterRendering.disconnect(self._slot)
        if self.failed or self._waiting:
            raise RuntimeError(f"frames were not read: {self.failed[:1]} {len(self._waiting)} open")
        images = []
        for frame in self._done:
            image = numpy.frombuffer(frame.data, numpy.uint8).reshape(frame.height, frame.width, 4)
            order = (2, 1, 0) if frame.texture_format == QRhiTexture.Format.BGRA8 else (0, 1, 2)
            images.append(image[::-1 if frame.y_up else 1, :, order])
        return images


def strip(image) -> tuple[int, int]:
    """Columns at the right and rows at the bottom that hold nothing but the window's own colour."""
    import numpy

    bare = (numpy.abs(image.astype(numpy.int16) - numpy.array(BACK, numpy.int16)) < 3).all(axis=2)
    columns, rows = bare.all(axis=0)[::-1], bare.all(axis=1)[::-1]
    return (int(numpy.argmin(columns)) if not columns.all() else len(columns),
            int(numpy.argmin(rows)) if not rows.all() else len(rows))


def behind(way: str, mode: str) -> dict:
    """For each step of the edge, every frame drawn after it: of which size it is, the strip beside the card, and how much
    of it differs from the same frame once all is at rest. One moment of the music throughout, so only the size can
    differ."""
    import numpy

    scene = Scene(way, mode)
    rows = []
    for number in range(1, 13):
        width, height = SIZE[0] + 24 * number, SIZE[1] + 15 * number
        scene.feed(0)
        scene.pump(0.15)
        grabs = Grabs(scene)
        scene.size_client(width, height)
        for _ in range(6):                                          # the stream goes on, one moment again and again
            scene.feed(0)
            scene.pump(1.0 / RATE)
        images = grabs.take()
        scene.draw_whole()
        last = Grabs(scene)
        scene.feed(0)
        scene.pump(0.2, lambda last=last: last.count() > 0)
        rest = last.take()[-1]
        frames = []
        for image in images:
            right_size = image.shape == rest.shape
            differs = None
            if right_size:
                far = (numpy.abs(image.astype(numpy.int16) - rest.astype(numpy.int16)).max(axis=2) > 24)
                differs = round(float(far.mean()) * 100.0, 2)
            frames.append({"size": (image.shape[1], image.shape[0]), "strip": strip(image), "differs_percent": differs})
        rows.append({"step": (width, height), "rest_strip": strip(rest), "frames": frames})
    scene.close()
    first_new = [[frame for frame in row["frames"] if frame["differs_percent"] is not None] for row in rows]
    return {"steps": len(rows),
            "frames_of_the_old_size": spread([float(sum(f["differs_percent"] is None for f in row["frames"])) for row in rows]),
            "strip_in_the_first_new_frame": [new[0]["strip"] if new else None for new in first_new],
            "new_frames_with_a_strip": [sum(frame["strip"] > tuple(row["rest_strip"]) for frame in new)
                                        for new, row in zip(first_new, rows)],
            "differs_percent": [[frame["differs_percent"] for frame in new] for new in first_new], "rows": rows}


class _ThreadInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


def _gaps(times: list[float], began: float, ended: float) -> dict:
    inside = [began, *(t for t in times if began < t < ended), ended]
    return {"frames": len(inside) - 2, "a_second": round((len(inside) - 2) / (ended - began), 1),
            "longest_gap_ms": round(max(b - a for a, b in zip(inside, inside[1:])) * 1000.0, 1)}


def loop(way: str, mode: str) -> dict:
    """The picture inside Windows' own loop: a press on the system's title bar that waits and then moves, our own bar that
    asks for the move once the hand moves, and the edge sized. Messages stand in for the hand (this desktop has no input),
    posted by a thread of its own, which also asks Windows when the window is in the loop."""
    from PySide6.QtCore import QEvent, QObject, Qt, QTimer

    scene = Scene(way, mode)
    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.timeout.connect(scene.feed)
    timer.start(11)
    thread = ctypes.windll.kernel32.GetCurrentThreadId()
    out: dict[str, Any] = {}

    class OwnBar(QObject):
        """Our title bar: nothing at the press, the system's move at the first movement."""
        edges = None

        def eventFilter(self, _window, event) -> bool:      # noqa: N802 - Qt override
            if event.type() == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
                out.setdefault("asked", []).append(scene.window.startSystemMove() if self.edges is None
                                                   else scene.window.startSystemResize(self.edges))
                return True
            return False

    own = OwnBar()
    scene.window.installEventFilter(own)

    def hand(press: int, where: int, word: str) -> None:
        """Press, rest a second, move for a second, let go. ``where``: the hit code of a press outside the client area."""
        left, top, right, bottom = window_rect(scene.hwnd)
        outside = press == WM_NCLBUTTONDOWN
        x, y = ((left + right) // 2, top + 20) if where != 17 else (right - 3, bottom - 3)

        def at(dx: int, dy: int, screen: bool) -> int:
            px, py = x + dx, y + dy
            if not screen:
                inner = client_rect(scene.hwnd)
                px, py = px - inner[0], py - inner[1]
            return ((py & 0xFFFF) << 16) | (px & 0xFFFF)

        marks["press"] = time.perf_counter()
        USER32.PostMessageW(scene.hwnd, press, where if outside else 1, at(0, 0, outside))
        rest(1.0)
        marks["moves"] = time.perf_counter()
        for number in range(1, 61):
            USER32.PostMessageW(scene.hwnd, WM_MOUSEMOVE, 1, at(number * 3, number * 2, False))
            rest(1.0 / 60.0)
        marks["let go"] = time.perf_counter()
        USER32.PostMessageW(scene.hwnd, WM_LBUTTONUP, 0, at(180, 120, False))
        rest(0.3)
        marks["done"] = time.perf_counter()

    def rest(seconds: float) -> None:
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            info = _ThreadInfo(ctypes.sizeof(_ThreadInfo))
            if USER32.GetGUIThreadInfo(thread, ctypes.byref(info)) and info.flags & 0x2:
                in_loop.append(time.perf_counter())
            time.sleep(0.002)

    for word, press, where, edges in (
            ("system bar", WM_NCLBUTTONDOWN, 2, None), ("own bar", WM_LBUTTONDOWN, 0, None),
            ("own edge", WM_LBUTTONDOWN, 17, Qt.Edge.RightEdge | Qt.Edge.BottomEdge)):
        own.edges = edges
        marks: dict[str, float] = {}
        in_loop: list[float] = []
        scene.pump(0.5)
        placed = window_rect(scene.hwnd)
        keys = (ctypes.c_ubyte * 256)()
        USER32.GetKeyboardState(keys)
        keys[1] = 0x80                                      # the left button, for this thread alone: no hand is here
        USER32.SetKeyboardState(keys)
        worker = threading.Thread(target=hand, args=(press, where, word))
        worker.start()
        scene.pump(6.0, lambda: "done" in marks)
        worker.join()
        keys[1] = 0
        USER32.SetKeyboardState(keys)
        out[word] = {"resting": _gaps(scene.swapped, marks["press"], marks["moves"]),
                     "moving": _gaps(scene.swapped, marks["moves"], marks["let go"]),
                     "ms_in_the_loop": round((in_loop[-1] - in_loop[0]) * 1000.0) if in_loop else 0,
                     "loop_began_after_press_ms": round((in_loop[0] - marks["press"]) * 1000.0) if in_loop else None,
                     "moved": [b - a for a, b in zip(placed, window_rect(scene.hwnd))]}
        USER32.SetWindowPos(scene.hwnd, None, *placed[:2], placed[2] - placed[0], placed[3] - placed[1], NO_Z_NO_ACTIVATE)
    timer.stop()
    scene.close()
    return out


def full(way: str, mode: str) -> dict:
    """Full screen in three ways: the displays' own rectangle (R-63), the exact monitor, and Qt's ``showFullScreen``. What
    Windows and Qt say of each, that it draws, and that the frame is the same after the way back. Whether Windows
    promotes it, this desktop cannot say."""
    from rendering.quick.device_geometry import compat_native_rect

    scene = Scene(way, mode)
    out: dict[str, Any] = {"before": facts(scene.hwnd)["styles"]}
    placed = window_rect(scene.hwnd)
    monitor, _work = monitor_rects(scene.hwnd)
    virtual = tuple(USER32.GetSystemMetrics(index) for index in (76, 77, 78, 79))
    virtual = (virtual[0], virtual[1], virtual[0] + virtual[2], virtual[1] + virtual[3])

    def place(rect: Rect) -> None:
        USER32.SetWindowPos(scene.hwnd, None, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1],
                            NO_Z_NO_ACTIVATE | FRAME_CHANGED)

    compat = compat_native_rect(monitor, virtual, scene.window.effectiveDevicePixelRatio())
    grown = [a - b for a, b in zip(client_rect(scene.hwnd), placed)]                # the client area is to cover, not the frame
    for name, go, back in (
            ("the displays' rectangle", lambda: place(tuple(r - g for r, g in zip(compat, grown))), lambda: place(placed)),
            ("the exact monitor", lambda: place(tuple(r - g for r, g in zip(monitor, grown))), lambda: place(placed)),
            ("showFullScreen", scene.window.showFullScreen, scene.window.showNormal)):
        began = time.perf_counter()
        go()
        call = (time.perf_counter() - began) * 1000.0
        scene.pump(0.3)
        client = client_rect(scene.hwnd)
        there = {"qt": scene.window.windowState().name, "styles": facts(scene.hwnd)["styles"], "window": window_rect(scene.hwnd),
                 "client": client, "covers_exactly": client == monitor or window_rect(scene.hwnd) == monitor,
                 "call_ms": round(call, 1), "draws": settle(scene)}
        back()
        scene.pump(0.3)
        out[name] = {**there, "after": {"qt": scene.window.windowState().name, "styles": facts(scene.hwnd)["styles"],
                                        "in_its_place": window_rect(scene.hwnd) == placed, "draws": settle(scene)}}
    scene.close()
    return {**out, "monitor": monitor, "compat": compat}


def show(way: str, mode: str, display: int, seconds: float, full_screen: str) -> dict:
    """THE LEAD ONLY. A window one sees on ``display``, never the main one, that says every second what it is to Windows:
    for the taskbar, Alt+Tab, Win+arrows, the snap choices, the shadow, a real hand, and full screen."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QGuiApplication

    from rendering.quick.device_geometry import compat_native_rect

    screens = QGuiApplication.screens()
    if display >= len(screens) or screens[display] == QGuiApplication.primaryScreen():
        raise SystemExit(f"display {display} is the main one or is not there")
    corner, ratio = screens[display].geometry().topLeft(), screens[display].devicePixelRatio()
    scene = Scene(way, mode, at=(round(corner.x() * ratio) + 200, round(corner.y() * ratio) + 200))
    monitor, _work = monitor_rects(scene.hwnd)
    if full_screen != "no":
        virtual = tuple(USER32.GetSystemMetrics(index) for index in (76, 77, 78, 79))
        rect = monitor if full_screen == "exact" else compat_native_rect(
            monitor, (virtual[0], virtual[1], virtual[0] + virtual[2], virtual[1] + virtual[3]),
            scene.window.effectiveDevicePixelRatio())
        outer, inner = window_rect(scene.hwnd), client_rect(scene.hwnd)
        rect = tuple(r - (i - o) for r, i, o in zip(rect, inner, outer))
        USER32.SetWindowPos(scene.hwnd, None, rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1], NO_Z_NO_ACTIVATE)
    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.timeout.connect(scene.feed)
    timer.start(11)
    said, end = [], time.perf_counter() + seconds
    while time.perf_counter() < end:
        began = time.perf_counter()
        scene.pump(1.0)
        said.append({"second": len(said), "zoomed": bool(USER32.IsZoomed(scene.hwnd)),
                     "arranged": bool(USER32.IsWindowArranged(wintypes.HWND(scene.hwnd))),
                     "iconic": bool(USER32.IsIconic(scene.hwnd)), "qt": scene.window.windowState().name,
                     "window": window_rect(scene.hwnd), **_gaps(scene.swapped, began, time.perf_counter())})
        print(said[-1], flush=True)
    timer.stop()
    scene.close()
    return {"seconds": said}


def player(view: str, display: int, seconds: float) -> dict:
    """THE LEAD ONLY. The player's own window on ``display``, never the main one, until its close button or the time ends
    it. Its places are kept for this run alone."""
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QGuiApplication

    from smp.window import top_level
    from smp.window.player_window import PlayerWindow

    class Kept(dict):
        def set(self, key, value) -> None:
            self[key] = value

        def save(self) -> None:
            print("kept", dict(self), flush=True)

    screens = QGuiApplication.screens()
    if display >= len(screens) or screens[display] == QGuiApplication.primaryScreen():
        raise SystemExit(f"display {display} is the main one or is not there")
    kept, said, closed, swapped = Kept(), [], [], []
    window = PlayerWindow(kept, view=view)
    window.closeRequested.connect(lambda: closed.append(True))
    window.stateChanged.connect(lambda state: print("state", state, flush=True))
    window.window.frameSwapped.connect(lambda: swapped.append(time.perf_counter()))
    window.open(screens[display].geometry().center())
    hwnd, end = int(window.window.winId()), time.perf_counter() + seconds
    while time.perf_counter() < end and not closed:
        began = time.perf_counter()
        while time.perf_counter() < began + 1.0 and not closed:
            QCoreApplication.processEvents()
        said.append({"second": len(said), "state": window.state(), "window": window_rect(hwnd), "client": client_rect(hwnd),
                     "monitor": top_level.monitor_at(window_rect(hwnd)).whole,
                     "arranged": bool(USER32.IsWindowArranged(wintypes.HWND(hwnd))),
                     **_gaps(swapped, began, time.perf_counter())})
        print(said[-1], flush=True)
    window.end()
    QCoreApplication.processEvents()
    return {"seconds": said, "kept": dict(kept)}


# -------------------------------------------------------------------------------------------------------- the runs

def _one(args) -> dict:
    """One question in this process."""
    import faulthandler

    from PySide6.QtWidgets import QApplication

    from core.windows import timer_resolution
    from rendering.quick import bootstrap
    from tools.tool_backend import start_tool_backend

    if args.percent == 100:             # a process that knows no scale is told 96 dpi everywhere, and Qt with it
        USER32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-1))
    bootstrap.configure_quick_graphics(backend="vulkan", reason="player-window-probe")
    app = QApplication(sys.argv[:1])
    start_tool_backend()
    timer_resolution.hold()
    if args.question not in SEEN:
        faulthandler.dump_traceback_later(HUNG, exit=True)          # a window that hangs is a finding: say where
    try:
        if args.question == "player":
            return player(args.view, args.display, args.seconds)
        if args.question == "show":
            return show(args.way, args.mode, args.display, args.seconds, args.full_screen)
        return {"ask": ask, "step": step, "behind": behind, "loop": loop, "full": full}[args.question](args.way, args.mode)
    finally:
        timer_resolution.release()
        del app


def plan() -> list[tuple[str, str, str, int]]:
    """(question, way, mode, percent) of a whole run."""
    runs = [("ask", way, "light", percent) for percent in (150, 100) for way in WAYS]
    for question in ("step", "behind"):
        # Concrete Rain's street does not become whole once a step within ``HUNG``: its frames are asked for by hand.
        runs += [(question, way, mode, 150) for mode in MODES for way in ("expanded", "hooked", "tool")
                 if (question, mode) != ("behind", "concrete_rain")]
    return runs + [(question, way, "light", 150) for question in ("loop", "full") for way in WAYS]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", choices=("all", "ask", "step", "behind", "loop", "full", *SEEN))
    parser.add_argument("--way", choices=WAYS, default="titled")
    parser.add_argument("--mode", choices=tuple(MODES), default="light")
    parser.add_argument("--percent", type=int, choices=(100, 150), default=150,
                        help="150: the monitor's own scale, whatever it is; 100: a process that knows none")
    parser.add_argument("--out", type=artifact_paths.evidence_arg,
                        default=artifact_paths.default_evidence("display", "player_window", "probe"))
    parser.add_argument("--display", type=int, default=1, help="show, player: the display, never the main one")
    parser.add_argument("--seconds", type=float, default=30.0, help="show, player: for how long")
    parser.add_argument("--view", choices=("small", "full"), default="full", help="player: which of its two")
    parser.add_argument("--full-screen", choices=("no", "compat", "exact"), default="no",
                        help="show: R-63's two rectangles. The exact one may FLASH BLACK: never before the operator")
    args = parser.parse_args(argv)
    from tools.private_desktop import on_the_users_desktop, rerun_on_the_test_desktop

    if args.question not in SEEN and on_the_users_desktop():
        return rerun_on_the_test_desktop()
    out = artifact_paths.checked_output(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.question != "all":
        name = f"{args.question}_{args.way}_{args.mode}_{args.percent}"
        result = _one(args)
        (out / f"{name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        print(f"{name}: {json.dumps({key: value for key, value in result.items() if key != 'rows'})}")
        return 0
    failed = 0
    for question, way, mode, percent in plan():
        command = [sys.executable, str(Path(__file__).resolve()), question, "--way", way, "--mode", mode,
                   "--percent", str(percent), "--out", str(out)]
        began = time.monotonic()
        try:
            done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors="replace",
                                  timeout=HUNG + 20.0, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            failed += 1
            print(f"{question} {way} {mode} {percent} %: HUNG", flush=True)
            continue
        failed += done.returncode != 0
        print(f"{question} {way} {mode} {percent} %: code {done.returncode}, {time.monotonic() - began:.0f} s", flush=True)
        if done.returncode:
            print(done.stderr[-1500:], flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
