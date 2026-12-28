"""Display 1 run: the real saver from source on ONE named display, bounded, with grabbed frames, logs and the trace.

The lead's verification harness (operator, 11 Nov: bounded runs on Display 1 are permitted,
Display 0 is rare: the lead only, through ``--allow-primary``, never in a test, recipe or automated run, and agents never take it). It starts ``main_dashboard.py`` (or ``main.py``) with the product's own RUN-only flags
``--only-display <index>`` and ``--exit-after <seconds>``, from a COPY of a profile, and brings back:

* **frames**: at the requested times after the first reveal, the saver window's own content on that display (the
  next frame it renders, read back from its swap chain through QRhi on its render thread at the window's device
  pixels, on OpenGL and Vulkan; held during the run and made and encoded at the runner's exit, PNG, so the run's
  timing outside the grabbed frames is its own (``_FrameWriter``);
  ``QQuickWindow.grabWindow`` deadlocks against the saver's Python render nodes), cropped around named points of a
  named scene item (default the Visualizer card's frame) and zoomed nearest-neighbour; ``screen`` steps also grab the
  composited desktop of that display (what DWM shows), visible runs only;
* **no live network** unless ``--updates``: the saver runs with ``--noupdates`` (cached feeds, mail and weather);
* **input** driven only by messages posted to the saver's own window on that display (``PostMessageW``: key, move,
  click, right click, double click at device-pixel client coordinates or at a named item's centre); never global
  input, and the system cursor is never moved; an event filter records what the window received;
* **logs and the frame trace** (``--frame-trace`` is always on) in the run folder, ``d1_state.json`` (reveal, every
  step and its result, the self-exit), ``summary.json`` and a verdict;
* **cold native pipelines** with ``--salt``: every shader the native core gives the driver carries one number for the run
  (the core's own among them; recipes, keys and pictures stay), so no cache has seen them, and the core's files start
  empty. The number is in ``plan.json``. What the core made of any run's pipelines, and who waited, is in
  ``pipelines.json``; its files are never the user's (``--core-files``).

Fail closed, everything torn down on every path:

* refused before anything starts (exit 2): not Windows; fewer than two displays; an index no display has; the
  chosen display is the primary (Qt's or Windows') unless ``--allow-primary`` (the lead's, rarely, for a specific check nothing else can make; never in tests or automated runs; agents never pass it); its Windows
  monitor cannot be matched; a step after the self-exit; a ``screen`` or ``settings`` step in a ``--hidden`` run;
  an unknown setting;
* a ``--hidden`` run whose display is absent goes on Display 0, and the widgets the profile has on the absent one go
  with it (``moved_routes``; a ``--setting`` for one of them stays as given);
* a guard checks the saver's visible windows four times a second and kills the run (exit 5) if one lies on another
  display (``--hidden``: if one could show a pixel at all, ``visualizer_live_check``'s guard); a declared sleep
  window (``AT:sleep:N``, the lead sleeping and waking the displays with ``tools/display_control.py`` meanwhile; the
  step itself never touches a display) admits such a window only while the chosen monitor is out of Windows'
  topology or back for less than ``SLEEP_SETTLE_S``, at most N s, and records what it admitted; the step fails
  unless the saver's window is back on the chosen screen at its geometry and DPR when the window closes (N s, or
  ``SLEEP_SETTLE_S`` after that screen rejoined), and the guard is strict again from then on;
* the displays are held on for the run, except when it switches the idle pause on (that hold counts as activity);
* a watchdog kills the process tree (exit 4) if ``--exit-after`` has not ended it ``--startup-grace`` +
  ``--teardown-grace`` seconds after its deadline;
* any failure (no reveal, a step that failed, no self-exit, a non-zero exit, a native fault line in the logs, no
  frame trace) is exit 3. The profile copy is deleted on every path (its settings files are kept beside the results).

Output goes through ``tools/artifact_paths.py`` + ``tools/evidence_media.py``: the run writes into owner scratch and
is published to ``.artifacts/evidence/display/d1_run/<YYYYMMDD>_<label>/`` on success; a failed run's scratch is kept
and its path printed. ``--hidden`` (agents): the same run with the saver's windows presented but invisible
(``visualizer_live_check.install_invisible_windows``): it proves the plumbing, not what the panel shows.
A ``--hidden`` run whose display is absent (Display 1 switched off) runs on the primary display instead, every window
still invisible under the same guard, and says so (operator, 12 Dec); a visible run still refuses.

``--private-desktop`` (operator, 16 Dec; agents too): the same run on a desktop that is not the user's, where a secure
screen saver runs (``tools/private_desktop.py``, which says what it cannot reproduce). Its windows are ordinary ones
that no display shows, so posted input and grabs work, any display may be named, and the guard only checks that the
desktop never became the active one.
"""
from __future__ import annotations

import argparse
import atexit
import contextlib
import ctypes
import json
import os
import re
import runpy
import secrets
import subprocess
import sys
import threading
import time
from collections.abc import Collection, Mapping
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import artifact_paths, evidence_media, tool_backend  # noqa: E402
from tools import visualizer_live_check as live_check  # noqa: E402
from tools.live_check_settings_roundtrip import EXIT_AFTER_REASON  # noqa: E402
from tools.run_matrix import FAULT_RE, SAFE_FLAGS  # noqa: E402

ENTRIES = {"dashboard": ("main_dashboard.py", "Dashboard", "SRPSS_Dashboard"), "main": ("main.py", "Screensaver", "SRPSS"),
           "diagnostic": ("main_diagnostic.py", "Screensaver", "SRPSS")}
# --frame-trace is always on; --fresh is pointless (logs go to the run's own folder); the short aliases are left out.
DIAG_FLAGS = frozenset(flag for flag in SAFE_FLAGS - {"--fresh", "--frame-trace"} if flag.startswith("--"))


def parse_attribution_window(text: str) -> str:
    """``--cpu-attribution START:END``, checked here and forwarded to the runner as written."""
    from tools.cpu_attribution import parse_window
    try:
        parse_window(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None
    return str(text)


def parse_diag(text: str) -> str:
    """``perf`` (or ``--perf`` in the ``--diag=--perf`` form) -> ``--perf``; only ``run_matrix``'s safe flags."""
    flag = "--" + str(text).lstrip("-")
    if flag not in DIAG_FLAGS:
        raise argparse.ArgumentTypeError(f"--diag takes one of {', '.join(sorted(f[2:] for f in DIAG_FLAGS))}")
    return flag
CROP_NAMES = ("left-mid", "right-mid", "top-mid", "bottom-mid", "top-left", "top-right", "bottom-left", "bottom-right",
              "center")
DEFAULT_ITEM = "visualizerCardFrame"
MAX_SECONDS = 600.0
STATE_NAME = "d1_state.json"

RECIPE = r"""
Recipe: Spline Curve's bar border at the card edge (1B.14 first use). The operator sees the mode's white lines reach
about one pixel past the card border at the left edge (mid height), the bottom edge and both bottom corners; no
off-screen render reproduces it. From the main checkout, on Display 1, with a COPY of the operator's profile (a folder
holding SRPSS and SRPSS_Dashboard, as %APPDATA% does: theme Amethyst Night [Single] [Glass], CUSTOM layout, the mode's white
bar border on; the run copies it again and edits only that copy):

  .venv\Scripts\python.exe tools\d1_run.py --display 1 --profile <profile copy> --mode devcurve
      --setting widgets.global.card_border_width_px=5
      --setting widgets.spotify_visualizer.expanded_display_requested=false
      --clip logs\visualizer_recordings\anything_mixed2.jsonl --seconds 30 --label devcurve_card_edge
      --step 12:grab:steady_a --step 16:grab:steady_b
      --crop left-mid --crop bottom-mid --crop bottom-left --crop bottom-right --zoom 4

and the display-wide card: the same line with expanded_display_requested=true and --label devcurve_display_wide.

Recipe: a Visualizer display move toward Display 1 (Current_Plan 1C.2). Display 0 joins the run with its window ALWAYS
invisible (--with-hidden-display 0: presented, empty region, the guard kills the run if it could show a pixel); the
Visualizer starts display-wide on Display 0 and its up-right glyph, pressed in process, moves it to Display 1 as one
fade-through. Frames on Display 1 across the move; one hidden frame on Display 0 (read back from its back buffer):

  .venv\Scripts\python.exe tools\d1_run.py --display 1 --with-hidden-display 0 --profile <profile copy>
      --mode extruded_bubble --setting widgets.spotify_visualizer.monitor=\"1\"
      --setting widgets.spotify_visualizer.expanded_display_requested=true
      --clip logs\visualizer_recordings\anything_mixed2.jsonl --seconds 40 --label 1c2_move_to_d1
      --step 12:hover@0:@visualizerCardFrame --step 13.5:press@0:@visualizerExpandRightGlyph
      --step 13.6:grab@0:d0_fading --step 13.7:grab:d1_a --step 13.9:grab:d1_b --step 14.1:grab:d1_c
      --step 14.3:grab:d1_d --step 14.6:grab:d1_e --step 15.0:grab:d1_f --step 16.0:grab:d1_g --step 20:grab:d1_steady

Recipe: the Fullscreen Visualizer's display styles (Current_Plan 1D.2). One run per style on Display 1, the
Visualizer display-wide from the reveal, the card frame's edges read at native pixels as in R-192 (``--setting`` and
``set`` take a member of a mapping setting as a dotted key). For STYLE in default, borders_to_edge, hide_borders:

  .venv\Scripts\python.exe tools\d1_run.py --display 1 --profile <profile copy> --mode extruded_bubble
      --setting widgets.spotify_visualizer.monitor=\"1\"
      --setting widgets.spotify_visualizer.expanded_display_requested=true
      --setting widgets.spotify_visualizer.fullscreen_overlays.display_style=\"STYLE\"
      --clip logs\visualizer_recordings\anything_mixed2.jsonl --seconds 30 --label 1d2_STYLE
      --step 12:grab:steady_a --step 16:grab:steady_b
      --crop top-left --crop left-mid --crop right-mid --crop bottom-mid --crop bottom-right --zoom 4

(the same with --mode devcurve for a 2D mode). Then a switch while expanded: the ``set`` steps write the style
through the running saver's own SettingsManager, as Settings would; the product's settings route retargets the card
in place with one fade-through (0.25 s out, 0.25 s in; nothing rebuilt):

  .venv\Scripts\python.exe tools\d1_run.py --display 1 --profile <profile copy> --mode extruded_bubble
      --setting widgets.spotify_visualizer.monitor=\"1\"
      --setting widgets.spotify_visualizer.expanded_display_requested=true
      --setting widgets.spotify_visualizer.fullscreen_overlays.display_style=\"default\"
      --clip logs\visualizer_recordings\anything_mixed2.jsonl --seconds 40 --label 1d2_switch
      --step 12:grab:default_steady
      --step 13:set:widgets.spotify_visualizer.fullscreen_overlays.display_style=\"borders_to_edge\"
      --step 13.1:grab:edge_out --step 13.25:grab:edge_swap --step 13.4:grab:edge_in --step 15:grab:edge_steady
      --step 17:set:widgets.spotify_visualizer.fullscreen_overlays.display_style=\"hide_borders\"
      --step 17.25:grab:hide_swap --step 19:grab:hide_steady
      --step 21:set:widgets.spotify_visualizer.fullscreen_overlays.display_style=\"default\"
      --step 21.25:grab:back_swap --step 23:grab:back_steady
      --crop top-left --crop right-mid --crop bottom-mid --zoom 4

Recipe: the saver where a secure screen saver runs, on a desktop that is not the user's (--private-desktop, 16 Dec).
Nothing is shown on any display, so it may name Display 0 and two displays without --allow-primary, and agents may run
it. The Diagnostic build opens Settings, closes it and shows the live scene again (tools/private_desktop.py says what
it does not reproduce: lock and unlock, the job object, real input, cadence):

  .venv\Scripts\python.exe tools\d1_run.py --private-desktop --display 1 --entry diagnostic --seconds 34
      --setting input.interaction_mode=true --diag life --diag verbose --label private_desktop_settings
      --step 5:grab:running --step 8:settings:open --step 13:grab:settings_open --step 15:settings:close
      --step 26:grab:resumed

Agents prove it only with --hidden added (every window invisible); never without it, and never with --allow-primary.
Frames land in frames/: <step>.png (the whole window), <step>__<crop>_x4.png, and d1_state.json records each item's
exact scene rectangle (logical and device pixels), the window's DPR and screen. List the displays first:
  .venv\Scripts\python.exe tools\d1_run.py --list-displays
"""


class Refusal(Exception):
    """The run must not start (exit 2)."""


# -- displays ---------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Display:
    index: int                 # the 0-based screen index the product's logs use (``--only-display``)
    name: str
    primary: bool
    x: int                     # Qt geometry (logical size, native top-left)
    y: int
    width: int
    height: int
    dpr: float

    @property
    def device_size(self) -> tuple[int, int]:
        return round(self.width * self.dpr), round(self.height * self.dpr)

    def describe(self) -> str:
        w, h = self.device_size
        return (f"Display {self.index}: {w} × {h} · {round(self.dpr * 100)}%  {self.name}"
                f"{'  (primary)' if self.primary else ''}")


def enumerate_displays() -> list[Display]:
    """The screens as the saver numbers them: Qt's screen list, with the saver's DPI policy (no window is created)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication

    if QGuiApplication.instance() is None:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        enumerate_displays._app = QGuiApplication([sys.argv[0]])        # kept alive for the parent's lifetime
    primary = QGuiApplication.primaryScreen()
    displays = []
    for index, screen in enumerate(QGuiApplication.screens()):
        geometry = screen.geometry()
        displays.append(Display(index, screen.name(), screen is primary, geometry.x(), geometry.y(), geometry.width(),
                                geometry.height(), float(screen.devicePixelRatio())))
    return displays


def hidden_fallback_display(displays: list[Display], index: int, *, hidden: bool) -> int | None:
    """The display a ``--hidden`` run uses when ``index`` is absent: the primary one, or None (no fallback).

    Operator, 12 and 28 Dec: while Display 1 is off, hidden runs go on Display 0. Every window of a hidden run stays
    invisible (the hidden guard kills the run if one could show a pixel) and refuses the focus
    (``visualizer_live_check.install_invisible_windows``), so nobody at the primary display notices. A visible run never
    falls back."""
    if not hidden or any(display.index == index for display in displays):
        return None
    return next((display.index for display in displays if display.primary), None)


def moved_routes(widgets: Mapping, absent: int, onto: int, named: Collection[str] = ()) -> list[tuple[str, object]]:
    """The settings that take the widgets of an absent display along to the one that stands in for it. What the caller
    has ``named`` stays theirs. Without it such a run has no Visualizer: the frozen profile has it on Display 1."""
    routes = [(f"widgets.{name}.monitor", card.get("monitor")) for name, card in widgets.items() if isinstance(card, Mapping)]
    return [(key, type(route)(onto + 1)) for key, route in routes
            if key not in named and not isinstance(route, bool) and str(route) == str(absent + 1)]


def check_display_choice(displays: list[Display], index: int, *, allow_primary: bool = False,
                         hidden_fallback: bool = False) -> Display:
    """The chosen display, or ``Refusal``: two or more displays, the index present, not the primary.
    ``hidden_fallback``: a hidden run moved here by :func:`hidden_fallback_display` (one display is enough)."""
    if hidden_fallback:
        chosen = next((display for display in displays if display.index == index), None)
        if chosen is None:
            raise Refusal(f"no display {index} (present: {', '.join(str(d.index) for d in displays)})")
        return chosen
    if len(displays) < 2:
        raise Refusal(f"only {len(displays)} display present; a D1 run needs a second display")
    chosen = next((display for display in displays if display.index == index), None)
    if chosen is None:
        raise Refusal(f"no display {index} (present: {', '.join(str(d.index) for d in displays)})")
    if chosen.primary and not allow_primary:
        raise Refusal(f"display {index} is the primary display; pass --allow-primary only for a rare lead check nothing else can make")
    return chosen


@dataclass(frozen=True)
class Monitor:
    left: int
    top: int
    right: int
    bottom: int
    primary: bool
    device: str


def win32_monitors() -> list[Monitor]:
    """Every Windows monitor (physical pixels: the parent is per-monitor DPI aware once Qt is up)."""
    from ctypes import wintypes

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found: list[Monitor] = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                   wintypes.LPARAM)

    def collect(hmonitor, _hdc, _rect, _lparam):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            r = info.rcMonitor
            found.append(Monitor(r.left, r.top, r.right, r.bottom, bool(info.dwFlags & 1), info.szDevice))
        return True

    user32.EnumDisplayMonitors(None, None, proc_type(collect), 0)
    return found


def match_monitor(display: Display, monitors: list[Monitor], *, allow_primary: bool = False) -> Monitor:
    """The Windows monitor showing ``display``: its native top-left and device size (2 px tolerance), exactly one."""
    width, height = display.device_size
    matches = [m for m in monitors if (m.left, m.top) == (display.x, display.y)
               and abs((m.right - m.left) - width) <= 2 and abs((m.bottom - m.top) - height) <= 2]
    if len(matches) != 1:
        raise Refusal(f"display {display.index} matches {len(matches)} Windows monitors "
                      f"({display.describe()}; monitors {[asdict(m) for m in monitors]})")
    if matches[0].primary and not allow_primary:
        raise Refusal(f"display {display.index} is Windows' primary monitor ({matches[0].device})")
    return matches[0]


# -- steps ------------------------------------------------------------------------------------------------------------

_VK = {"ESC": 0x1B, "ESCAPE": 0x1B, "SPACE": 0x20, "RETURN": 0x0D, "ENTER": 0x0D, "TAB": 0x09, "LEFT": 0x25,
       "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28, **{f"F{n}": 0x6F + n for n in range(1, 13)}}
POINTER_KINDS = ("move", "click", "rclick", "dblclick", "rdblclick", "drag")
# ``drag``: a held-left drag from the target by DRAG_DELTA device pixels, its moves spread over DRAG_SECONDS (the
# live card's orbit gesture); the step completes at the release.
DRAG_DELTA, DRAG_MOVES, DRAG_SECONDS = (300, 90), 24, 0.6
# ``dblclick`` (``rdblclick`` the right button's: entering Arrange): between its two presses. Qt reads two presses with
# one timestamp as two clicks, never a double click.
DOUBLE_CLICK_GAP_MS = 60
# In-process input (1C.2): delivered to the window through Qt's own event queue (QCoreApplication.postEvent), the
# route for the always-invisible window of --with-hidden-display, whose empty region makes Qt drop posted pointers.
# ``mpress`` is a middle press and release: the card's preset cycle (``MiddleClickAdmission``).
IN_PROCESS_KINDS = ("hover", "press", "mpress")
# A live setting change (1D.2): ``set:DOTTED.KEY=JSON`` writes one persisted setting through the running saver's own
# SettingsManager (the copied profile's), as a Settings write would, so the product's live settings route reacts.
SETTING_KIND = "set"
# The product's own Settings (16 Dec): ``settings:open`` makes the request the display input makes, ``settings:close``
# closes the open dialog as its title bar's close button does.
SETTINGS_KIND, SETTINGS_ACTIONS = "settings", ("open", "close")
# The product's pause and the console displays (16 Dec): ``pause:on`` / ``pause:off`` press the Pause glyph (refused
# when it would do the other), ``displays:off`` / ``displays:on`` send the console display state to the saver's own
# power window as Windows does; no display changes.
PAUSE_KIND, DISPLAYS_KIND, SWITCH_ACTIONS = "pause", "displays", ("on", "off")
# A declared sleep window (NF rehearsal, 29 Nov): ``AT:sleep:N`` announces that the displays go away for up to N s
# (the lead runs display_control.py off/on; the step itself never sleeps a display). The guard admits the saver's
# window off the chosen display only inside it, while that monitor is gone or back for less than SLEEP_SETTLE_S; the
# step passes only if the window is back on the chosen screen at its geometry when the window closes.
SLEEP_KIND = "sleep"
SLEEP_SETTLE_S = 15.0           # after the chosen screen rejoins: the product's topology rebuild (about 5 s) and margin
SLEEP_STATE_SLACK_S = 5.0       # the parent's own bound past N s, should the runner never close the window
STEP_KINDS = ("grab", "screen", "key", *POINTER_KINDS, *IN_PROCESS_KINDS, SETTING_KIND, SETTINGS_KIND, PAUSE_KIND,
              DISPLAYS_KIND, SLEEP_KIND)


@dataclass(frozen=True)
class Step:
    at: float                  # seconds after the first reveal
    kind: str
    arg: str
    display: int | None = None  # ``KIND@N``: the step acts on display N (the run's --with-hidden-display); None: --display

    def text(self) -> str:
        kind = self.kind if self.display is None else f"{self.kind}@{self.display}"
        return f"{self.at:g}:{kind}:{self.arg}"


def virtual_key(name: str) -> int:
    token = name.strip().upper()
    if len(token) == 1 and token.isalnum():
        return ord(token)
    if token in _VK:
        return _VK[token]
    raise ValueError(f"unknown key {name!r} (a letter, a digit or one of {', '.join(sorted(_VK))})")


def shifted_key(name: str) -> str | None:
    """The key of ``Shift+NAME``, or None for a plain one."""
    head, plus, key = name.strip().partition("+")
    return key if plus and head.strip().lower() == "shift" else None


def parse_watch(text: str) -> tuple[str, str]:
    """``objectName.property``."""
    item, dot, name = str(text).rpartition(".")
    if not dot or not item or not name.isidentifier():
        raise argparse.ArgumentTypeError(f"--watch takes OBJECTNAME.PROPERTY, got {text!r}")
    return item, name


def parse_target(text: str) -> tuple[str, int, int] | tuple[str, str]:
    """``X,Y`` (device-pixel client coordinates) or ``@objectName`` (the centre of that scene item)."""
    if text.startswith("@") and len(text) > 1:
        return ("item", text[1:])
    match = re.fullmatch(r"\s*(\d+)\s*,\s*(\d+)\s*", text)
    if not match:
        raise ValueError(f"a pointer target is X,Y (device pixels) or @objectName, got {text!r}")
    return ("point", int(match.group(1)), int(match.group(2)))


def in_process_events(kind: str) -> list:
    """The mouse events an in-process step queues, as (type, button, buttons): ``hover`` a move; ``press`` a move,
    a left press and its release; ``mpress`` the same with the middle button."""
    from PySide6.QtCore import QEvent, Qt

    none = Qt.MouseButton.NoButton
    events = [(QEvent.Type.MouseMove, none, none)]
    button = {"press": Qt.MouseButton.LeftButton, "mpress": Qt.MouseButton.MiddleButton}.get(kind)
    if button is not None:
        events += [(QEvent.Type.MouseButtonPress, button, button), (QEvent.Type.MouseButtonRelease, button, none)]
    return events


def parse_step(text: str) -> Step:
    """``AT:KIND:ARG``: AT seconds after the first reveal; grab/screen take a label, key a key name, move/click/rclick/
    dblclick (posted) and hover/press (in process) a target, sleep the declared window's seconds. ``KIND@N`` acts on
    display N (--with-hidden-display)."""
    parts = str(text).split(":", 2)
    if len(parts) != 3:
        raise argparse.ArgumentTypeError(f"a step is AT:KIND:ARG, got {text!r}")
    at_text, kind, arg = parts
    display: int | None = None
    if "@" in kind:
        kind, _at, index = kind.partition("@")
        if not index.isdigit():
            raise argparse.ArgumentTypeError(f"a step's display is KIND@N (N a display index), got {parts[1]!r}")
        display = int(index)
    try:
        at = float(at_text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"step time must be seconds, got {at_text!r}") from None
    if not at > 0.0 or at != at:
        raise argparse.ArgumentTypeError(f"step time must be positive, got {at_text!r}")
    if kind not in STEP_KINDS:
        raise argparse.ArgumentTypeError(f"step kind must be one of {', '.join(STEP_KINDS)}, got {kind!r}")
    try:
        if kind in ("grab", "screen"):
            arg = artifact_paths.slug(arg)
        elif kind == "key":
            virtual_key(shifted_key(arg) or arg)
        elif kind == SETTING_KIND:
            parse_key_value(arg)
        elif kind == SETTINGS_KIND:
            if arg not in SETTINGS_ACTIONS or display is not None:
                raise ValueError(f"a settings step is {' or '.join(f'settings:{name}' for name in SETTINGS_ACTIONS)}, "
                                 f"got {parts[1]}:{arg}")
        elif kind in (PAUSE_KIND, DISPLAYS_KIND):
            if arg not in SWITCH_ACTIONS or display is not None:
                raise ValueError(f"a {kind} step is {kind}:on or {kind}:off, got {parts[1]}:{arg}")
        elif kind == SLEEP_KIND:
            seconds = float(arg)
            if not 0.0 < seconds <= MAX_SECONDS or display is not None:
                raise ValueError(f"a sleep window is {SLEEP_KIND}:N, N seconds in (0, {MAX_SECONDS:g}], on --display "
                                 f"only, got {parts[1]}:{arg}")
            arg = f"{seconds:g}"
        else:
            parse_target(arg)
    except (ValueError, artifact_paths.ArtifactPathError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None
    return Step(at, kind, arg, display)


def parse_key_value(text: str) -> tuple[str, object]:
    key, sep, raw = str(text).partition("=")
    if not sep or not key.strip():
        raise argparse.ArgumentTypeError(f"expected KEY=JSON, got {text!r}")
    try:
        return key.strip(), json.loads(raw)
    except json.JSONDecodeError:
        raise argparse.ArgumentTypeError(f"{key}: the value must be JSON (e.g. 5, true, \"text\"), got {raw!r}") from None


def setting_target(key: str, application: str) -> tuple[str, tuple[str, ...]] | None:
    """``(persisted key, member path)`` for a ``set`` step's key: the key itself, or a member inside a mapping-valued
    setting (``widgets.spotify_visualizer.fullscreen_overlays.display_style``); None when it is neither."""
    from core.settings.default_contract import require_canonical_default

    parts = str(key).split(".")
    for cut in range(len(parts), 0, -1):
        try:
            default = require_canonical_default(".".join(parts[:cut]), application)
        except KeyError:
            continue
        members = tuple(parts[cut:])
        node = default
        for member in members:
            if not isinstance(node, Mapping) or member not in node:
                return None
            node = node[member]
        return ".".join(parts[:cut]), members
    return None


def write_setting(manager, key: str, value: object) -> tuple[object, object]:
    """Write one setting, or one member of a mapping-valued setting merged into a copy of it, through ``manager``;
    returns (before, after) of what ``key`` names, read back."""
    from copy import deepcopy

    target = setting_target(key, manager.get_application_name())
    if target is None:
        raise KeyError(f"{key} is neither a persisted setting nor a member of one")
    persisted, members = target

    def member_of(stored):
        for member in members:
            stored = stored[member] if isinstance(stored, dict) and member in stored else None
        return stored

    stored = manager.get(persisted)
    before = member_of(stored)
    written = value
    if members:
        written = deepcopy(dict(stored)) if isinstance(stored, dict) else {}
        node = written
        for member in members[:-1]:
            node = node.setdefault(member, {})
        node[members[-1]] = value
    manager.set(persisted, written)
    return before, member_of(manager.get(persisted))


def check_plan(args) -> None:
    """Refusals that need no display: the steps fit inside the self-exit, ``screen`` only when visible, known keys."""
    for step in args.step:
        if step.at + 3.0 > args.seconds:
            raise Refusal(f"step {step.text()} is not at least 3 s before the self-exit (--seconds {args.seconds:g}; "
                          "step times count from the first reveal, which comes after the engine starts)")
        if step.kind == SLEEP_KIND and step.at + float(step.arg) + 3.0 > args.seconds:
            raise Refusal(f"step {step.text()}: the sleep window must close at least 3 s before the self-exit "
                          f"(--seconds {args.seconds:g})")
        if step.kind == SETTINGS_KIND and args.hidden:
            raise Refusal("Settings opens as the window it is, and a --hidden run ends where a window could show: "
                          "--private-desktop in place of --hidden opens it unseen")
        if step.kind == "screen" and (args.hidden or args.private_desktop):
            raise Refusal("a screen step grabs what that display shows; a --hidden or --private-desktop run's window is "
                          "not shown")
        if step.display is not None and step.display != args.display:
            if step.display != getattr(args, "with_hidden_display", None):
                raise Refusal(f"step {step.text()} names display {step.display}, which is neither --display nor "
                              "--with-hidden-display")
            if step.kind not in ("grab", *IN_PROCESS_KINDS) and not args.private_desktop:
                raise Refusal(f"step {step.text()}: the always-invisible display takes only grab and in-process "
                              "(posted input is dropped by its empty region; its desktop shows something else)")
        if step.kind == SETTING_KIND:
            key, _value = parse_key_value(step.arg)
            if setting_target(key, ENTRIES[args.entry][1]) is None:
                raise Refusal(f"step {step.text()}: {key} is neither a persisted setting nor a member of one")
    if args.crop and not any(step.kind in ("grab", "screen") for step in args.step):
        raise Refusal("--crop needs a grab or screen step")
    application = ENTRIES[args.entry][1]
    # The running mode's own settings, from its spec: Spectrum's carry no ``spectrum_`` prefix (``bar_count``).
    mode_keys: set[str] = set()
    if args.mode:
        from core.settings.visualizer_mode_settings import require_mode_settings
        mode_keys = {control.key for control in require_mode_settings(args.mode).controls}
    for key, _value in args.setting:
        if setting_target(key, application) is None:
            raise Refusal(f"--setting {key}: not a persisted setting of {application} (nor a member of one)")
        leaf = key.split(".")[-1]
        if key.startswith("widgets.spotify_visualizer.") and args.mode and (leaf.startswith(f"{args.mode}_")
                                                                             or leaf in mode_keys):
            raise Refusal(f"--setting {key}: a {args.mode} mode setting goes through --viz-set (the curated preset "
                          "would overwrite it at activation)")


# -- crops (pure; tested on synthetic images) --------------------------------------------------------------------------

def anchor_point(rect: tuple[float, float, float, float], name: str) -> tuple[float, float]:
    """A named point of ``rect`` (x, y, width, height): its edges' middles, its corners or its centre."""
    x, y, w, h = rect
    columns = {"left": x, "mid": x + w / 2.0, "right": x + w}
    rows = {"top": y, "mid": y + h / 2.0, "bottom": y + h}
    if name == "center":
        return columns["mid"], rows["mid"]
    first, second = name.split("-")
    if first in ("left", "right"):              # left-mid / right-mid
        return columns[first], rows[second]
    if second == "mid":                         # top-mid / bottom-mid
        return columns["mid"], rows[first]
    return columns[second], rows[first]         # top-left, bottom-right ...


def crop_rect(rect: tuple[float, float, float, float], name: str, size: int, bounds: tuple[int, int]
              ) -> tuple[int, int, int, int]:
    """The ``size``-pixel square centred on the named point, kept inside ``bounds`` (image width, height)."""
    if name not in CROP_NAMES:
        raise ValueError(f"unknown crop {name!r}")
    px, py = anchor_point(rect, name)
    width, height = bounds
    side = max(1, min(int(size), width, height))
    left = min(max(0, int(round(px - side / 2.0))), width - side)
    top = min(max(0, int(round(py - side / 2.0))), height - side)
    return left, top, side, side


def zoom_crop(image, rect: tuple[int, int, int, int], zoom: int):
    """``rect`` of a QImage, scaled ``zoom`` times with nearest-neighbour (every source pixel a zoom x zoom block)."""
    from PySide6.QtCore import QRect, Qt

    x, y, w, h = rect
    crop = image.copy(QRect(x, y, w, h))
    crop.setDevicePixelRatio(1.0)
    return crop.scaled(w * zoom, h * zoom, Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.FastTransformation)


# -- settings on the copy -----------------------------------------------------------------------------------------------

def _stored_widgets(profile: Path, folder: str) -> Mapping:
    """The widgets of the copied profile, through the store that owns them."""
    from core.settings import SettingsManager

    manager = SettingsManager(application="Dashboard" if folder == "SRPSS_Dashboard" else "Screensaver", storage_base_dir=profile)
    widgets = manager.get("widgets") or {}
    if not manager.flush(timeout=10.0):                         # a profile that was moved to today's form is on the disk
        raise RuntimeError("the copied profile's settings did not reach disk")
    return widgets


def apply_settings(settings: list[tuple[str, object]], *, application: str, storage_base_dir: Path | None = None
                   ) -> dict:
    """Write ``settings`` through the real ``SettingsManager`` of the copied profile; read each back (fail closed).

    In the runner the profile paths already point at the copy (``isolate_profile_paths``), so ``storage_base_dir``
    stays ``None``; tests pass their own folder.
    """
    from core.settings import SettingsManager
    from core.settings.default_contract import require_canonical_default

    manager = SettingsManager(application=application, storage_base_dir=storage_base_dir)
    applied = {}
    for key, value in settings:
        if setting_target(key, application) is None:
            require_canonical_default(key, application)          # the refusal names the key
        before, after = write_setting(manager, key, value)
        if after != value:
            raise ValueError(f"setting {key}={value!r} read back as {after!r}")
        applied[key] = {"before": before, "after": after}
    manager.save()
    if not manager.flush(timeout=10.0):
        raise RuntimeError("the copied profile's settings did not reach disk")
    applied["_path"] = str(manager.get_storage_path())
    return applied


# -- runner (child process) ---------------------------------------------------------------------------------------------

class _InputReceipt:
    """Counts the input events the saver's window received (posted messages arrive as ordinary Qt events)."""

    def __init__(self) -> None:
        from PySide6.QtCore import QEvent, QObject

        names = {QEvent.Type.MouseMove: "mouse_move", QEvent.Type.MouseButtonPress: "mouse_press",
                 QEvent.Type.MouseButtonRelease: "mouse_release", QEvent.Type.MouseButtonDblClick: "mouse_dblclick",
                 QEvent.Type.KeyPress: "key_press", QEvent.Type.KeyRelease: "key_release"}
        self.counts = {name: 0 for name in names.values()}
        receipt = self

        class Filter(QObject):
            def eventFilter(self, _watched, event):        # noqa: N802 (Qt override)
                name = names.get(event.type())
                if name is not None:
                    receipt.counts[name] += 1
                return False

        self.filter = Filter()


def client_size(window) -> tuple[int, int]:
    """The window's client area in device pixels, as Windows sizes it (the swap chain's size)."""
    from ctypes import wintypes

    rect = wintypes.RECT()
    if not ctypes.WinDLL("user32").GetClientRect(ctypes.c_void_p(int(window.winId())), ctypes.byref(rect)):
        raise OSError("GetClientRect failed")
    return rect.right - rect.left, rect.bottom - rect.top


@dataclass(frozen=True)
class RawFrame:
    """A swap chain read-back as the render thread hands it over: Qt's bytes, not yet an image (``frame_image``)."""
    data: object                 # QByteArray, rows of ``width * 4`` bytes
    texture_format: object       # QRhiTexture.Format
    width: int
    height: int
    y_up: bool                   # rows run bottom-up (OpenGL)


# Plan 13.1c (R-282, 12 Dec): Qt writes a read-back's QRhiReadbackResult when the frame that recorded it completes,
# at a later frame's beginFrame on the render thread, never when its requester asks. A grab dropped before that (its
# timeout while the window rendered nothing, a newer grab, the window's step ending) freed the result under Qt, and
# the window's next frame wrote into freed memory: the access violation in QRhi::beginFrame seen twice on the Studio
# harness's operator path (dumps of 12 Dec). So every result recorded here is kept until Qt filled it (a non-empty
# pixelSize, also set when a QRhi's destruction completes it), whoever drops the grab; the core keeps its own the same
# way (native/core/src/rhi_owned.h, keepReadbackUntilDone). Each entry is pruned only on the render thread that
# recorded it, outside its beginFrame: Qt completes a read-back there and sets pixelSize before it writes data, so a
# prune from another window's render thread could free a result between the two.
_READBACKS_IN_FLIGHT: list = []                    # (recording thread's ident, QRhiReadbackResult)
_READBACKS_LOCK = threading.Lock()
GRABS_ABANDONED_IN_FLIGHT = 0                      # grabs dropped while Qt still had their read-back (13.1c's proof)


def _keep_readback(result=None) -> None:
    """Render thread, in ``afterRendering``: drops this thread's filled results, then keeps ``result``."""
    me = threading.get_ident()
    with _READBACKS_LOCK:
        _READBACKS_IN_FLIGHT[:] = [(t, r) for t, r in _READBACKS_IN_FLIGHT if t != me or r.pixelSize.isEmpty()]
        if result is not None:
            _READBACKS_IN_FLIGHT.append((me, result))


def request_back_buffer_read(window):
    """Render thread, inside ``afterRendering``: record a read-back of the frame just rendered into the window's swap
    chain, through QRhi; returns the ``QRhiReadbackResult`` Qt fills when that frame's commands complete (a later
    frame on the render thread; ``completed_frame`` reads it). The caller keeps it alive until then.

    Backend-neutral (OpenGL and Vulkan; N2.8): the read-back of the swap chain's current back buffer is recorded on
    the frame's own command buffer after the scene's pass (``afterRendering`` is outside it). No ``QRhi.finish``: in
    a frame that is then presented, it split the frame into two submissions and the window presented black for the
    rest of the run on Vulkan (14 Nov; Qt Quick's own grab calls it only in an extra frame it never presents:
    ``Docs/Research/QRhi_Swapchain_Readback_2026-11-14.md``). Nothing waits; turning the bytes into an image (copy,
    row flip) is ``frame_image``'s, on the writer thread (1C.2: copies on the render thread cost the other display a
    frame per 4K grab).
    """
    from PySide6.QtGui import QRhiReadbackDescription, QRhiReadbackResult

    rhi, swap_chain = window.rhi(), window.swapChain()
    if rhi is None or swap_chain is None:
        raise RuntimeError("the window has no QRhi swap chain in afterRendering")
    batch = rhi.nextResourceUpdateBatch()
    if batch is None:
        raise RuntimeError("QRhi has no free resource update batch")
    result = QRhiReadbackResult()
    batch.readBackTexture(QRhiReadbackDescription(), result)   # no texture: the current swap chain's back buffer
    swap_chain.currentFrameCommandBuffer().resourceUpdate(batch)
    _keep_readback(result)                                     # alive until Qt filled it, whoever drops the grab
    return result


def completed_frame(window, result) -> RawFrame | None:
    """Render thread: the ``RawFrame`` of a read-back ``request_back_buffer_read`` recorded, once Qt has filled it
    (PySide6 6.12 exposes no completion callback: a non-empty ``pixelSize`` is the edge), else None."""
    from PySide6.QtCore import QByteArray

    size = result.pixelSize
    if size.isEmpty():
        return None
    _keep_readback()                                           # those Qt has filled leave the keep
    # ``result.data`` wraps the member of ``result`` (gone with it): a QByteArray copy shares the bytes, no deep copy.
    return RawFrame(QByteArray(result.data), result.format, size.width(), size.height(),
                    window.rhi().isYUpInFramebuffer())


def frame_image(frame):
    """Writer thread: a ``RawFrame`` as a top-down QImage that owns its bytes; anything else is returned unchanged.

    Alpha is ignored (the window is opaque; the panel shows RGB). The bytes are copied (and OpenGL's bottom-up rows
    turned over) row band by row band in Python, so the writer thread never holds the GIL for long (the saver's
    Python render nodes need it on the render threads): one 4K ``bytes()`` plus ``QImage.flipped`` held it 16 ms
    in one piece. The QImage is made over the new buffer without another copy (PySide keeps the buffer alive).
    """
    if not isinstance(frame, RawFrame):
        return frame
    from PySide6.QtGui import QImage, QRhiTexture

    formats = {QRhiTexture.Format.RGBA8: QImage.Format.Format_RGBX8888,
               QRhiTexture.Format.BGRA8: QImage.Format.Format_RGB32}      # BGRA bytes: 0xffRRGGBB little-endian
    image_format = formats.get(frame.texture_format)
    if image_format is None:
        raise RuntimeError(f"no image format for the swap chain's {frame.texture_format}")
    source = memoryview(frame.data)
    stride = frame.width * 4
    if len(source) != stride * frame.height:
        raise RuntimeError(f"read {len(source)} bytes for {frame.width}x{frame.height}")
    pixels = bytearray(len(source))
    if frame.y_up:
        last = (frame.height - 1) * stride
        for row in range(0, len(source), stride):
            pixels[row:row + stride] = source[last - row:last - row + stride]
    else:
        band = stride * 64
        for start in range(0, len(source), band):
            pixels[start:start + band] = source[start:start + band]
    return QImage(pixels, frame.width, frame.height, stride, image_format)


def rhi_memory(window) -> dict:
    """Render thread: what this window's graphics allocator holds (``QRhi.statistics``; Vulkan, zeros on OpenGL).
    ``unused`` is the part it keeps from the driver though no resource uses it: the process's VRAM and private bytes
    count it, so a release that only raises it frees nothing anybody can see."""
    stats = window.rhi().statistics()
    return {"used_mb": round(stats.usedBytes / 2**20, 1), "unused_mb": round(stats.unusedBytes / 2**20, 1),
            "blocks": int(stats.blockCount), "allocations": int(stats.allocCount)}


class _FrameGrab:
    """One frame of a window, read back on its render thread (``afterRendering``) and handed to the GUI thread.

    ``QQuickWindow.grabWindow`` cannot be used on the live saver: it blocks the GUI thread (holding the GIL) until the
    render thread renders, and the saver's Python render nodes need the GIL on that thread (the first hidden run hung
    there until the watchdog ended it). This waits for nothing: the next frame the window renders anyway is read.
    ``render_thread_ms`` is how long the read-back held the render thread (the image is made on the writer thread).
    """

    def __init__(self, window, on_done, timeout_ms: int = 5000) -> None:
        from PySide6.QtCore import QObject, Qt, QTimer, Signal

        class Relay(QObject):
            ready = Signal(object)
            again = Signal()

        self.window, self.on_done, self.pending = window, on_done, True
        self.render_thread_ms: float | None = None
        self.memory: dict | None = None
        self._readback = None                          # the QRhiReadbackResult Qt fills (kept alive here)
        self.relay = Relay()
        self.relay.ready.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self.relay.again.connect(window.update, Qt.ConnectionType.QueuedConnection)
        window.afterRendering.connect(self._after_rendering, Qt.ConnectionType.DirectConnection)
        QTimer.singleShot(timeout_ms, self.relay, self._timeout)
        window.update()

    def _after_rendering(self) -> None:                # render thread
        if not self.pending:
            return
        began = time.perf_counter()
        try:
            if self._readback is None:                 # this frame: record the read-back, then render on
                self._readback = request_back_buffer_read(self.window)
                result = None
            else:                                      # a later frame: Qt has filled it once its frame completed
                result = completed_frame(self.window, self._readback)
        except Exception as exc:                      # handed over and recorded as the step's failure
            result = exc
        self.render_thread_ms = (self.render_thread_ms or 0.0) + (time.perf_counter() - began) * 1000.0
        if self.memory is None and not isinstance(result, Exception):
            with contextlib.suppress(Exception):       # an extra figure, never a failed grab
                self.memory = rhi_memory(self.window)
        if result is None:
            self.relay.again.emit()                    # one more frame, from the GUI thread
            return
        self.pending = False
        self.relay.ready.emit(result)

    def _deliver(self, result) -> None:                # GUI thread
        with contextlib.suppress(RuntimeError, TypeError):
            self.window.afterRendering.disconnect(self._after_rendering)
        callback, self.on_done = self.on_done, None
        if callback is not None:
            callback(result)

    def _timeout(self) -> None:
        global GRABS_ABANDONED_IN_FLIGHT
        if self.on_done is not None:
            readback = self._readback
            if readback is not None and readback.pixelSize.isEmpty():
                GRABS_ABANDONED_IN_FLIGHT += 1         # the old crash's precondition: the keep holds it now
            self.pending = False
            self._deliver(TimeoutError("the window rendered no frame within the grab timeout"))


class _FrameWriter:
    """Grabbed frames are held during the run and encoded only by ``drain``, at the runner's exit, on worker threads;
    each completion is delivered on the thread that drains, in submission order.

    Never while the saver runs. On its GUI thread an encode stalled the run it measured (1C.2, 12 Nov): a 3840x2160
    PNG takes 2.0-2.7 s, no window renders while the GUI thread is busy, and a 1.85 s display move took 7 s. On a
    worker thread during the run it still costs the whole run (29 Nov): ``QImage.save`` releases the GIL (longest
    Python-thread gap 0.7 ms in a 2.7 s save) but the encodes are serial CPU work, eight 4K stills kept the writer busy
    for about 24 s from the first grab to past the steady window, and Neon Lake on Vulkan (the CPU-heaviest native
    route) fell from 84 to 62 fps (8-31 fps on a busier machine), so its read-backs, which wait for frames, took
    271-369 ms. Held, a frame costs its memory until the exit (a 4K read-back is 33 MB) and the run's timing outside
    the grabbed frames is the run's own. ``workers`` encodes run at once in the drain (the run is over by then).

    The workers are started at the first ``submit``, during the run, and wait on a queue until the drain (no cost
    meanwhile): the drain runs in an ``atexit`` callback, where Python 3.14 starts no thread (a pool made there raised
    "cannot schedule new futures after interpreter shutdown" and no still was saved, 29 Nov). Daemon threads, so an
    idle worker never holds the interpreter's exit; if none could start, the drain encodes on its own thread.
    """

    def __init__(self, workers: int = 4) -> None:
        self.workers = max(1, int(workers))
        self.pending: list = []                          # (work, on_done), in submission order
        self._queue = None
        self._threads: list = []

    def submit(self, work, on_done) -> None:
        self._start_workers()
        self.pending.append((work, on_done))

    def _start_workers(self) -> None:
        import queue
        import threading

        if self._threads:
            return
        self._queue = queue.SimpleQueue()
        for n in range(self.workers):
            thread = threading.Thread(target=self._serve, args=(self._queue,), name=f"d1-frame-writer-{n}", daemon=True)
            try:
                thread.start()
            except RuntimeError:                         # at interpreter shutdown: the drain encodes itself
                break
            self._threads.append(thread)

    @staticmethod
    def _serve(jobs) -> None:                            # writer thread
        while (job := jobs.get()) is not None:
            future, work = job
            try:
                future.set_result(work())
            except BaseException as exc:                 # handed over as the work's outcome
                future.set_exception(exc)

    def drain(self) -> None:
        """At exit: encode everything held and deliver each outcome (its result, or the exception it raised), in
        submission order on this thread; the workers end with it."""
        from concurrent.futures import Future

        entries, self.pending = self.pending, []
        futures = []
        for work, _on_done in entries:
            future = Future()
            if self._threads:
                self._queue.put((future, work))
            else:
                try:
                    future.set_result(work())
                except BaseException as exc:
                    future.set_exception(exc)
            futures.append(future)
        for future, (_work, on_done) in zip(futures, entries):
            error = future.exception()
            on_done(error if error is not None else future.result())
        for _thread in self._threads:
            self._queue.put(None)
        self._threads = []


class D1Driver:
    """Runner side: at the first reveal, schedule the steps on the GUI thread; record everything in ``d1_state.json``."""

    def __init__(self, steps, *, display: int, out: Path, crops=(), item: str = DEFAULT_ITEM, crop_size: int = 32,
                 zoom: int = 4, watch: tuple[str, str] | None = None) -> None:
        self.steps = list(steps)
        self.display = int(display)
        self.out = Path(out)
        self.crops, self.item, self.crop_size, self.zoom = tuple(crops), item, int(crop_size), int(zoom)
        self.began = time.monotonic()
        self.events: list[dict] = []
        self.results: list[dict] = []
        self._engine = None
        self._scheduled = False
        self._receipt: _InputReceipt | None = None
        self._receipt_window = None
        self._grabs: list[_FrameGrab] = []
        self._writer: _FrameWriter | None = None
        self._step_timers: list = []
        self._screens = None                    # the screenRemoved/screenAdded source (None: the QGuiApplication)
        self.sleep_settle_s = SLEEP_SETTLE_S
        self.first_reveal_hooks: list = []     # called once, on the GUI thread, at the first reveal
        self.reveal_hooks: list = []           # called with the engine at every reveal (a rebuilt scene's too)
        self.watch, self.watched, self._watched_window = watch, [], None

    def install(self, *, engine_class=None, patch=setattr) -> None:
        if engine_class is None:
            from engine.screensaver_engine import ScreensaverEngine as engine_class
        driver = self
        initialize, stop, reveal = engine_class.initialize, engine_class.stop, engine_class._freeze_revealed_generation

        def recorded_initialize(engine, *args, **kwargs):
            result = initialize(engine, *args, **kwargs)
            driver._engine = engine
            driver._event("initialized", ok=bool(result))
            return result

        def recorded_stop(engine, *args, **kwargs):
            try:
                return stop(engine, *args, **kwargs)
            finally:
                driver._event("stop", reason=kwargs.get("reason"))
                if kwargs.get("reason") == EXIT_AFTER_REASON:
                    driver._event("exit_after_stop")

        def recorded_reveal(engine, *args, **kwargs):
            try:
                return reveal(engine, *args, **kwargs)
            finally:
                driver._on_reveal(engine)

        patch(engine_class, "initialize", recorded_initialize)
        patch(engine_class, "stop", recorded_stop)
        patch(engine_class, "_freeze_revealed_generation", recorded_reveal)
        atexit.register(self.finish)

    def _on_reveal(self, engine) -> None:
        self._event("reveal", generation=getattr(engine, "_runtime_generation", None),
                    windows=self._window_census(engine))
        for hook in self.reveal_hooks:
            hook(engine)
        if self._scheduled:
            return
        self._scheduled = True
        for hook in self.first_reveal_hooks:
            hook()
        self._watch_window()
        from PySide6.QtCore import Qt, QTimer

        # Precise: Qt's default coarse single-shot may fire 5 % early or late (about 1 s at 22 s), which reordered
        # steps a tenth of a second apart (12 Nov: a grab planned 0.6 s after a press fired before it).
        for index, step in enumerate(self.steps):
            timer = QTimer(engine)                       # parented: lives as long as the engine
            timer.setSingleShot(True)
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.timeout.connect(partial(self.fire, index))
            timer.start(int(round(step.at * 1000.0)))
            self._step_timers.append(timer)
        self._event("armed", steps=[step.text() for step in self.steps])

    def _watch_window(self) -> None:
        """``--watch``: the named item's property at every frame the window animates, each time it changed."""
        if self.watch is None or self._watched_window is not None:
            return
        from PySide6.QtCore import QObject

        window = self._window()
        item = window.contentItem().findChild(QObject, self.watch[0])
        if item is None:
            self._event("watch_failed", error=f"no scene item named {self.watch[0]!r}")
            return
        last = [object()]

        def look() -> None:
            value = item.property(self.watch[1])
            if value != last[0]:
                last[0] = value
                self.watched.append([time.perf_counter_ns(), value])

        window.afterAnimating.connect(look)
        self._watched_window = window

    def _window_census(self, engine) -> list[dict]:
        rows = []
        for unit in tuple(getattr(getattr(engine, "display_manager", None), "displays", ()) or ()):
            try:
                window = unit.runtime.window
                geometry = window.geometry()
                rows.append({"screen_index": unit.screen_index, "screen": _screen_name(window.bound_screen),
                             "geometry": [geometry.x(), geometry.y(), geometry.width(), geometry.height()],
                             "dpr": window.devicePixelRatio(), "hwnd": int(window.winId())})
            except Exception as exc:                      # a retired unit: recorded, never fatal
                rows.append({"screen_index": getattr(unit, "screen_index", None), "error": repr(exc)})
        return rows

    def _window(self, display: int | None = None):
        engine = self._engine
        manager = getattr(engine, "display_manager", None)
        wanted = self.display if display is None else int(display)
        units = [unit for unit in tuple(getattr(manager, "displays", ()) or ())
                 if unit.screen_index == wanted and not unit.is_retired]
        if len(units) != 1:
            raise RuntimeError(f"{len(units)} live display units on screen {wanted}")
        return units[0].runtime.window

    def fire(self, index: int) -> None:
        step = self.steps[index]
        record = {"index": index, "step": step.text(), "fired_at": self._now()}
        try:
            if step.kind == SLEEP_KIND:
                self._open_sleep(record, float(step.arg))            # completed when the window closes
                return
            if step.kind == SETTING_KIND:
                record.update(self._set_setting(step.arg))
                record["ok"] = True
                self._complete(record)
                return
            if step.kind == SETTINGS_KIND:
                record.update(self._settings(step.arg))
                record["ok"] = True
                self._complete(record)
                return
            if step.kind in (PAUSE_KIND, DISPLAYS_KIND):
                record.update((self._pause if step.kind == PAUSE_KIND else self._displays)(step.arg == "on"))
                record["ok"] = True
                self._complete(record)
                return
            window = self._window(step.display)
            if step.kind in IN_PROCESS_KINDS:
                record.update(self._send_pointer(window, step.kind, parse_target(step.arg)))
                record["ok"] = True
                self._complete(record)
                return
            if step.kind == "grab":
                # The scene geometry is read now, on the GUI thread; the pixels come from the next rendered frame.
                record.update(self._frame_facts(window))
                grab = _FrameGrab(window, lambda result: self._grabbed(window, step, record, result,
                                                                       grab.render_thread_ms, grab.memory))
                self._grabs.append(grab)
                return
            if step.kind == "screen":
                record.update(self._frame_facts(window))
                screen = window.bound_screen
                dpr = record["window_dpr"]
                offset = ((window.x() - screen.geometry().x()) * dpr, (window.y() - screen.geometry().y()) * dpr)
                # A QImage now, on the GUI thread: a QPixmap must not be used off it (the encode is at exit).
                self._write_frame(screen.grabWindow(0).toImage(), step, record, offset)
                return
            elif step.kind == "key":
                shifted = shifted_key(step.arg)
                record["posted_ns"] = time.perf_counter_ns()       # the frame trace's own clock
                record.update(self._post_key(window, virtual_key(step.arg)) if shifted is None
                              else self._send_shifted_key(window, virtual_key(shifted)))
            elif step.kind == "drag":
                self._post_drag(window, parse_target(step.arg), record)        # completed at the release
                return
            else:
                record.update(self._post_pointer(window, step.kind, parse_target(step.arg)))
            record["ok"] = True
        except Exception as exc:
            record.update(ok=False, error=repr(exc))
        self._complete(record)

    def _grabbed(self, window, step: Step, record: dict, result, render_thread_ms: float | None = None,
                 memory: dict | None = None) -> None:
        if memory is not None:
            record["rhi_memory"] = memory
        if render_thread_ms is not None:
            record["render_thread_ms"] = round(render_thread_ms, 3)
        if isinstance(result, Exception):
            record.update(ok=False, error=repr(result))
            self._complete(record)
            return
        record["frame_at"] = self._now()
        self._write_frame(result, step, record, (0.0, 0.0))

    def _write_frame(self, image, step: Step, record: dict, offset: tuple[float, float]) -> None:
        """Held and encoded at the runner's exit (``_FrameWriter``: never while the saver runs); the record is
        completed then, on the thread that drains."""
        if self._writer is None:
            self._writer = _FrameWriter()

        def written(result) -> None:
            if isinstance(result, Exception):
                record.update(ok=False, error=repr(result))
            else:
                record.update(result)
                record["ok"] = True
            self._complete(record)

        self._writer.submit(partial(self._save_frame, image, step, record, offset), written)

    # the declared sleep window ----------------------------------------------------------------------------------------

    def _placement(self) -> dict:
        window = self._window()
        geometry = window.geometry()
        return {"screen": _screen_name(window.bound_screen), "geometry": [geometry.x(), geometry.y(), geometry.width(),
                                                               geometry.height()],
                "dpr": float(window.devicePixelRatio()), "hwnd": int(window.winId())}

    def _open_sleep(self, record: dict, seconds: float) -> None:
        """``AT:sleep:N``: note where the window is, record every screen removed and added (with the windows then),
        and close after N s, or ``sleep_settle_s`` after the chosen screen rejoined; the parent's guard reads the
        ``sleep_open``/``sleep_close`` events. Nothing here touches a display."""
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QGuiApplication

        reference = self._placement()
        screens = self._screens if self._screens is not None else QGuiApplication.instance()
        sleep = {"record": record, "reference": reference, "closed": False, "screens": screens}
        record.update(window_s=seconds, reference=reference, screens_removed=[], screens_added=[])
        timers = []
        for name, ms in (("settled", self.sleep_settle_s), ("window_end", seconds)):
            timer = QTimer()
            timer.setSingleShot(True)
            timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.timeout.connect(partial(self._close_sleep, sleep, name))
            timer.setInterval(int(round(ms * 1000.0)))
            timers.append(timer)
        settle, deadline = timers

        def changed(kind: str, screen) -> None:
            name = _screen_name(screen)
            record[f"screens_{kind}"].append({"at": self._now(), "screen": name})
            self._event(f"screen_{kind}", index=record["index"], screen=name,
                        windows=self._window_census(self._engine))
            if name == reference["screen"] and kind == "added":
                settle.start()                  # (re)started: a flap restarts the settle
            elif name == reference["screen"]:
                settle.stop()

        slots = (partial(changed, "removed"), partial(changed, "added"))
        screens.screenRemoved.connect(slots[0])
        screens.screenAdded.connect(slots[1])
        sleep.update(timers=timers, slots=slots)
        self._step_timers += timers
        deadline.start()
        self._event("sleep_open", index=record["index"], seconds=seconds, reference=reference)

    def _close_sleep(self, sleep: dict, why: str) -> None:
        if sleep["closed"]:
            return
        sleep["closed"] = True
        for timer in sleep["timers"]:
            timer.stop()
        screens = sleep["screens"]
        for signal, slot in zip((screens.screenRemoved, screens.screenAdded), sleep["slots"]):
            with contextlib.suppress(RuntimeError, TypeError):
                signal.disconnect(slot)
        record, reference = sleep["record"], sleep["reference"]
        try:
            after = self._placement()
        except Exception as exc:                   # no live unit on the chosen screen: not back
            after = {"error": repr(exc)}
        back = all(after.get(key) == reference[key] for key in ("screen", "geometry", "dpr"))
        record.update(closed_by=why, after=after, returned=back, ok=back)
        if not back:
            record["error"] = (f"the window is not back on {reference['screen']} at {reference['geometry']} "
                               f"(dpr {reference['dpr']}) when the sleep window closed ({why}): {after}")
        self._event("sleep_close", index=record["index"], ok=back, closed_by=why)
        self._complete(record)

    def _complete(self, record: dict) -> None:
        record["done_at"] = self._now()
        self.results.append(record)
        self._flush()

    # grabs --------------------------------------------------------------------------------------------------------

    def _item_rects(self, window) -> list[dict]:
        """Every visible scene item named ``self.item``: its scene rectangle in logical and in device pixels."""
        found, stack = [], [window.contentItem()]
        while stack:
            item = stack.pop()
            if item is None:
                continue
            if item.objectName() == self.item and item.isVisible() and item.width() > 0 and item.height() > 0:
                scene = item.mapRectToScene(item.boundingRect())
                found.append({"logical": [scene.x(), scene.y(), scene.width(), scene.height()]})
            stack.extend(item.childItems())
        return found

    def _frame_facts(self, window) -> dict:
        """GUI thread, when the step fires: the window, its screen, the Visualizer and the crop item's rectangle."""
        facts = {"client_px": list(client_size(window)), "window_dpr": float(window.devicePixelRatio()),
                 "window_geometry": [window.x(), window.y(), window.width(), window.height()],
                 "screen": _screen_name(window.bound_screen), "visualizer": self._visualizer_facts()}
        if self.crops:
            items = self._item_rects(window)
            if items:
                largest = max(items, key=lambda row: row["logical"][2] * row["logical"][3])
                facts["item"] = {"name": self.item, "logical": largest["logical"], "matches": len(items)}
        return facts

    def _save_frame(self, image, step: Step, record: dict, offset: tuple[float, float]) -> dict:
        image = frame_image(image)                      # a grab's read-back becomes an image here, off the render thread
        if image is None or image.isNull():
            raise RuntimeError(f"{step.kind} returned an empty image")
        frames = self.out / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        path = frames / f"{step.arg}.png"
        if not image.save(str(path)):
            raise RuntimeError(f"could not write {path}")
        saved = {"frame": path.name, "image_size": [image.width(), image.height()]}
        if not self.crops:
            return saved
        item = record.get("item")
        if item is None:
            raise RuntimeError(f"no visible scene item named {self.item!r} (frame kept: {path.name})")
        dpr = record["window_dpr"]
        lx, ly, lw, lh = item["logical"]
        device = (lx * dpr + offset[0], ly * dpr + offset[1], lw * dpr, lh * dpr)
        item["device"] = list(device)
        saved["crops"] = {}
        for name in self.crops:
            rect = crop_rect(device, name, self.crop_size, (image.width(), image.height()))
            crop_path = frames / f"{step.arg}__{name}_x{self.zoom}.png"
            if not zoom_crop(image, rect, self.zoom).save(str(crop_path)):
                raise RuntimeError(f"could not write {crop_path}")
            saved["crops"][name] = {"file": crop_path.name, "source_rect": list(rect)}
        return saved

    def _visualizer_facts(self) -> dict:
        manager = getattr(self._engine, "display_manager", None)
        owner = None if manager is None else manager.visualizer_admission.visualizer
        facts = {"mode": None, "expanded_requested": None, "covered_screen": None}
        with contextlib.suppress(Exception):
            facts["mode"] = str(owner.controller.mode_id)
        with contextlib.suppress(Exception):
            facts["expanded_requested"] = bool(manager.expanded_view.is_wanted())
        with contextlib.suppress(Exception):
            facts["covered_screen"] = manager._expanded_display_coordinator.covered_unit.screen_index
        return facts

    # live settings -----------------------------------------------------------------------------------------------

    def _set_setting(self, text: str) -> dict:
        """``set`` (1D.2): one setting written through the running saver's own SettingsManager (the copied profile),
        a member of a mapping-valued setting merged into a copy of it; read back (fail closed)."""
        manager = getattr(self._engine, "settings_manager", None)
        if manager is None:
            raise RuntimeError("the saver has no settings manager")
        key, value = parse_key_value(text)
        before, after = write_setting(manager, key, value)
        if after != value:
            raise RuntimeError(f"setting {key}={value!r} read back as {after!r}")
        return {"setting": key, "before": before, "value": value}

    # the product's Settings ---------------------------------------------------------------------------------------

    def _settings(self, action: str) -> dict:
        from engine import engine_handlers

        engine = self._engine
        dialog = getattr(engine, "_active_settings_dialog", None)
        if action == "open":
            if dialog is not None:
                raise RuntimeError("Settings is already open")
            engine_handlers.request_settings_requested(engine)
            return {}
        if dialog is None or not dialog.isVisible():
            raise RuntimeError("no Settings dialog is open")
        session = getattr(engine, "_settings_session", None) is not None
        dialog.close()                                  # the real closeEvent, as the title bar's close button
        return {"live_session": session, "pause_reasons": sorted(engine.pause_owner.reasons)}

    def _pause(self, on: bool) -> dict:
        """The Pause glyph, pressed: a user pause, or the manual resume it is while one holds."""
        from rendering.quick.overlay_controls import PAUSE

        engine = self._engine
        before = sorted(engine.pause_owner.reasons)
        if engine.pause_owner.manually_resumable is on:
            raise RuntimeError(f"pause:{'on' if on else 'off'}: the glyph would do the other now (reasons {before})")
        manager = engine.display_manager
        manager.pause.press_glyph(manager.displays[0], PAUSE)
        return {"reasons_before": before, "reasons": sorted(engine.pause_owner.reasons)}

    def _displays(self, on: bool) -> dict:
        listener, delivered = live_check.send_display_state(1 if on else 0)
        if not delivered:
            raise RuntimeError(f"the display state did not arrive (power window found: {listener})")
        return {"displays_on": on}

    # posted input -------------------------------------------------------------------------------------------------

    def _receive(self, window) -> None:
        if self._receipt_window is not window:
            self._receipt = self._receipt or _InputReceipt()
            window.installEventFilter(self._receipt.filter)
            self._receipt_window = window

    def _post(self, window, message: int, wparam: int, lparam: int) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        if not user32.PostMessageW(int(window.winId()), message, wparam, lparam):
            raise OSError(ctypes.get_last_error(), f"PostMessageW {message:#x} failed")

    def _post_key(self, window, vk: int) -> dict:
        self._receive(window)
        scan = ctypes.WinDLL("user32").MapVirtualKeyW(vk, 0)
        self._post(window, 0x0100, vk, 1 | (scan << 16))                              # WM_KEYDOWN
        self._post(window, 0x0101, vk, 1 | (scan << 16) | (1 << 30) | (1 << 31))      # WM_KEYUP
        return {"vk": vk}

    def _send_shifted_key(self, window, vk: int) -> dict:
        """Shift and a letter or digit through Qt's event queue: a posted WM_KEYDOWN carries no modifier (Qt asks the
        keyboard for it, and nothing here may press a real key)."""
        from PySide6.QtCore import QCoreApplication, QEvent, Qt
        from PySide6.QtGui import QKeyEvent

        self._receive(window)
        scan = ctypes.WinDLL("user32").MapVirtualKeyW(vk, 0)
        for event_type in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QCoreApplication.postEvent(window, QKeyEvent(event_type, Qt.Key(vk), Qt.KeyboardModifier.ShiftModifier,
                                                         scan, vk, 0))
        return {"vk": vk, "shift": True, "in_process": True}

    def _target_point(self, window, target) -> tuple[float, float]:
        """The target in the window's logical scene coordinates (an item's centre, or device pixels / DPR)."""
        dpr = float(window.devicePixelRatio())
        if target[0] == "item":
            self.item, wanted = target[1], self.item
            try:
                items = self._item_rects(window)
            finally:
                self.item = wanted
            if not items:
                raise RuntimeError(f"no visible scene item named {target[1]!r}")
            lx, ly, lw, lh = max(items, key=lambda row: row["logical"][2] * row["logical"][3])["logical"]
            return lx + lw / 2.0, ly + lh / 2.0
        return target[1] / dpr, target[2] / dpr

    def _send_pointer(self, window, kind: str, target) -> dict:
        """In-process input (``in_process_events``), queued to the
        window through Qt's event queue, the route a real pointer's events take into the scene (``--with-hidden-
        display``'s invisible window drops posted pointers: its region is empty)."""
        from PySide6.QtCore import QCoreApplication, QPointF, Qt
        from PySide6.QtGui import QMouseEvent

        self._receive(window)
        x, y = self._target_point(window, target)
        local = QPointF(x, y)
        global_point = QPointF(window.mapToGlobal(local))
        modifiers = Qt.KeyboardModifier.NoModifier
        for event_type, button, buttons in in_process_events(kind):
            QCoreApplication.postEvent(window, QMouseEvent(event_type, local, global_point, button, buttons, modifiers))
        return {"logical": [x, y], "in_process": True}

    def _post_pointer(self, window, kind: str, target) -> dict:
        self._receive(window)
        dpr = float(window.devicePixelRatio())
        lx, ly = self._target_point(window, target)
        if target[0] == "item":
            x, y = int(round(lx * dpr)), int(round(ly * dpr))
        else:
            x, y = target[1], target[2]
        lparam = (y & 0xFFFF) << 16 | (x & 0xFFFF)
        self._post(window, 0x0200, 0, lparam)                                         # WM_MOUSEMOVE
        down, up, button = {"click": (0x0201, 0x0202, 0x1), "dblclick": (0x0201, 0x0202, 0x1),
                            "rclick": (0x0204, 0x0205, 0x2),
                            "rdblclick": (0x0204, 0x0205, 0x2)}.get(kind, (None, None, 0))
        if down is not None:
            self._post(window, down, button, lparam)
            self._post(window, up, 0, lparam)
        if kind in ("dblclick", "rdblclick"):
            from PySide6.QtCore import QTimer

            def second() -> None:
                try:
                    self._post(window, 0x0203 if kind == "dblclick" else 0x0206, button, lparam)  # WM_xBUTTONDBLCLK
                    self._post(window, up, 0, lparam)
                except Exception as exc:
                    self._event("dblclick_second_press_failed", error=repr(exc))

            QTimer.singleShot(DOUBLE_CLICK_GAP_MS, second)
        return {"client_px": [x, y]}

    def _post_drag(self, window, target, record: dict) -> None:
        from PySide6.QtCore import QTimer
        self._receive(window)
        dpr = float(window.devicePixelRatio())
        lx, ly = self._target_point(window, target)
        x0, y0 = (int(round(lx * dpr)), int(round(ly * dpr))) if target[0] == "item" else (target[1], target[2])
        state = {"move": 0}

        def lparam(x: int, y: int) -> int:
            return (y & 0xFFFF) << 16 | (x & 0xFFFF)

        def advance() -> None:
            try:
                state["move"] += 1
                k = state["move"]
                x = x0 + DRAG_DELTA[0] * min(k, DRAG_MOVES) // DRAG_MOVES
                y = y0 + DRAG_DELTA[1] * min(k, DRAG_MOVES) // DRAG_MOVES
                if k <= DRAG_MOVES:
                    self._post(window, 0x0200, 0x1, lparam(x, y))                     # WM_MOUSEMOVE, left held
                    QTimer.singleShot(int(1000 * DRAG_SECONDS / DRAG_MOVES), advance)
                    return
                self._post(window, 0x0202, 0, lparam(x, y))                           # WM_LBUTTONUP
                record.update(ok=True, client_px=[x0, y0], released_px=[x, y], released_at=self._now())
            except Exception as exc:
                record.update(ok=False, error=repr(exc))
            self._complete(record)

        self._post(window, 0x0200, 0, lparam(x0, y0))
        self._post(window, 0x0201, 0x1, lparam(x0, y0))                               # WM_LBUTTONDOWN
        record["pressed_at"] = self._now()
        QTimer.singleShot(int(1000 * DRAG_SECONDS / DRAG_MOVES), advance)

    # state --------------------------------------------------------------------------------------------------------

    def _now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def _event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self._now(), "wall": time.time(), **fields})
        self._flush()

    def state(self) -> dict:
        return {"display": self.display, "steps": [step.text() for step in self.steps], "events": self.events,
                "results": self.results, "received": self._receipt.counts if self._receipt else None,
                "watched": {"what": ".".join(self.watch), "values": self.watched} if self.watch else None}

    def finish(self) -> None:
        if self._writer is not None:
            self._writer.drain()                       # frames still encoding at exit are written and recorded
        self._event("finish")

    def _flush(self) -> None:
        (self.out / STATE_NAME).write_text(json.dumps(self.state(), indent=1), encoding="utf-8")


def install_display_pair(display: int, hidden_display: int, *, manager_class=None) -> None:
    """Runner side: the saver's windows go on exactly ``display`` and ``hidden_display`` (those present), whatever
    the profile selects; never any other screen (the run fails closed if one would show)."""
    if manager_class is None:
        from engine.display_manager import DisplayManager as manager_class
    pair = {int(display), int(hidden_display)}

    def allowed(self, screen_count: int) -> set[int]:
        return {index for index in pair if 0 <= index < int(screen_count)}

    manager_class._get_allowed_screen_indices = allowed


def hold_display_listener(holder: list) -> None:
    """One Qt window that is created and never shown, kept in ``holder``: this process hears a monitor leave or return
    while the saver has no window of its own, as it does on the active desktop (``tools/private_desktop.py``)."""
    from PySide6.QtGui import QWindow

    window = QWindow()
    window.create()
    holder.append(window)


def parse_as_display(text: str) -> tuple[int, int, int]:
    """``1920x1080@100``: device pixels and Windows' scale in percent, as ``--as-display`` takes it."""
    found = re.fullmatch(r"(\d{3,5})x(\d{3,5})@(\d{3})", text)
    if found is None:
        raise argparse.ArgumentTypeError(f"{text!r} is not like 1920x1080@100")
    width, height, percent = map(int, found.groups())
    if percent % 100:
        raise argparse.ArgumentTypeError("a scale of whole hundreds: Qt rounds the display's own to it, to no other")
    return width, height, percent


def stand_in_a_smaller_display(width: int, height: int, percent: int) -> None:
    """The saver takes its display for one of this size and scale, and its window fills that much of the real one: sizes
    and scales nobody has a monitor of here. Before the application object. Only for the private desktop."""
    import math

    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QGuiApplication, QScreen
    from PySide6.QtWidgets import QApplication

    from rendering.quick.window import QuickDisplayWindow

    scale = percent // 100
    rounding = Qt.HighDpiScaleFactorRoundingPolicy
    whole, native_rects = QScreen.geometry, QuickDisplayWindow._native_rects

    def geometry(screen):
        return QRect(whole(screen).topLeft(), QRect(0, 0, math.ceil(width / scale), math.ceil(height / scale)).size())

    def rects(window):
        found = native_rects(window)
        if found is None:
            return None
        hwnd, current, monitor, _virtual = found
        smaller = (monitor[0], monitor[1], monitor[0] + width, monitor[1] + height)
        return hwnd, current, smaller, smaller

    set_policy = QGuiApplication.setHighDpiScaleFactorRoundingPolicy
    policy = rounding.Floor if scale == 1 else rounding.Ceil
    QApplication.setHighDpiScaleFactorRoundingPolicy = staticmethod(lambda _products: set_policy(policy))
    QScreen.geometry = QScreen.virtualGeometry = geometry
    QuickDisplayWindow._native_rects = rects


def _runner(args) -> int:
    from tools import eb_live_phases as phases

    os.chdir(ROOT)
    if args.private_desktop:
        from core.windows.desktop_context import is_interactive_user_desktop
        if is_interactive_user_desktop():
            print("REFUSED: --private-desktop, and this process is on the user's own desktop", file=sys.stderr)
            return 6
    out = Path(args.out)
    entry, application, _folder = ENTRIES[args.entry]
    live_check.isolate_profile_paths(out)
    phases.production_startup()          # before anything below can import OpenGL
    if args.setting:
        try:
            applied = apply_settings(args.setting, application=application)
        except (KeyError, ValueError, RuntimeError) as exc:
            (out / "settings_refused.txt").write_text(str(exc), encoding="utf-8")
            print(f"REFUSED setting: {exc}", file=sys.stderr)
            return 6
        (out / "applied_settings.json").write_text(json.dumps(applied, indent=1, default=str), encoding="utf-8")
    hidden_display = getattr(args, "with_hidden_display", None)
    if hidden_display is None:
        only = ["--only-display", str(args.display)]
    else:
        # Two displays (1C.2): the product's RUN flag names one screen, so the runner narrows the manager's own
        # selection to exactly these two; the second one's window is always invisible (below).
        only = []
        install_display_pair(args.display, hidden_display)
    sys.argv = [str(ROOT / entry), *args.diag, "--frame-trace", "--exit-after", f"{args.seconds:g}",
                *only, *args.app_arg, "/s"]
    if args.hidden:
        live_check.install_invisible_windows()
    elif hidden_display is not None and not (args.second_display_visible or args.private_desktop):
        live_check.install_invisible_windows({int(hidden_display)})
    driver = D1Driver(args.step, display=args.display, out=out, crops=args.crop, item=args.item,
                      crop_size=args.crop_size, zoom=args.zoom, watch=args.watch)
    driver.install()
    if args.as_display:
        stand_in_a_smaller_display(*args.as_display)
    if args.private_desktop:
        listener: list = []
        driver.first_reveal_hooks.append(partial(hold_display_listener, listener))
    if getattr(args, "cpu_attribution", None):
        from tools import cpu_attribution      # 8.V / 8.C: per-thread CPU and Python stacks over a steady window
        sampler = cpu_attribution.CpuAttribution(out, cpu_attribution.parse_window(args.cpu_attribution))
        driver.first_reveal_hooks.append(sampler.start_after_reveal)
        atexit.register(sampler.finish)
        cpu_attribution.install_worker_sampler(sampler)     # the engine worker samples itself over the same window
    if getattr(args, "studio_session", None):
        from tools import studio_harness           # the Studio harness's session, inside this saver process
        studio_harness.StudioSessionDriver(json.loads(args.studio_session), out=out, display=args.display,
                                           hidden=args.hidden).install()
    if getattr(args, "showcase_session", None):
        from tools import showcase_session         # a showcase's slides, one after the other, inside this saver process
        showcase_session.install(args.showcase_session, out=out, driver=driver)
    if getattr(args, "shader_session", None):
        from tools import shader_recipes_session   # what the app's list of pipelines is made of, one after the other
        shader_recipes_session.install(args.shader_session, out=out, driver=driver)
    cores: list = []
    tool_backend.take_the_core(core_files(args, out), args.salt or 0, cores)
    try:
        with contextlib.ExitStack() as stack:
            if args.clip != "system":
                live_check.install_recorded_music(stack, None if args.clip == "silence" else Path(args.clip),
                                                  clip_start=args.clip_start,
                                                  seconds=args.seconds, app_args=args.app_arg)
            runpy.run_path(str(ROOT / entry), run_name="__main__")
    finally:
        for core in cores:
            state = {**core.pipelines.state(), "app_returned": time.time()}
            (out / "pipelines.json").write_text(json.dumps(state, indent=1), encoding="utf-8")
    return 0


def core_files(args, out: Path) -> Path:
    """Never the user's: the folder a run names, one of its own for a run whose shaders nobody has seen, else the tools'."""
    if args.core_files is not None:
        return Path(args.core_files)
    return tool_backend.pipeline_cache_home() if args.salt is None else out / "core_files"


def parse_salt(text: str) -> int:
    """``random``, or a nonzero 32-bit number (decimal or 0x hex), as ``--salt`` takes it."""
    if text.strip().lower() == "random":
        return secrets.randbelow(0xFFFFFFFF) + 1
    value = int(text, 0)
    if not 0 < value <= 0xFFFFFFFF:
        raise ValueError(f"a salt is a nonzero 32-bit number, not {text}")
    return value


# -- parent: launch, guard, watchdog, teardown, verdict -----------------------------------------------------------------

def runner_command(args, out: Path) -> list[str]:
    """The child's command line: the runner with every option it needs, forwarded as given."""
    command = [sys.executable, str(Path(__file__).resolve()), "--runner", "--display", str(args.display),
               "--entry", args.entry, "--seconds", f"{args.seconds:g}", "--out", str(out), "--clip", str(args.clip),
               "--clip-start", f"{args.clip_start:g}", "--item", args.item, "--crop-size", str(args.crop_size),
               "--zoom", str(args.zoom)]
    command += ["--hidden"] if args.hidden else []
    command += ["--private-desktop"] if args.private_desktop else []
    if getattr(args, "as_display", None):
        command += ["--as-display={}x{}@{}".format(*args.as_display)]
    if getattr(args, "with_hidden_display", None) is not None:
        command += ["--with-hidden-display", str(args.with_hidden_display)]
    if getattr(args, "second_display_visible", False):
        command += ["--second-display-visible", "--allow-primary"]
    command += [f"--diag={flag}" for flag in args.diag]
    command += [f"--app-arg={token}" for token in args.app_arg]
    command += [f"--step={step.text()}" for step in args.step]
    command += [f"--crop={name}" for name in args.crop]
    command += [f"--setting={key}={json.dumps(value)}" for key, value in args.setting]
    if getattr(args, "salt", None) is not None:
        command += [f"--salt={args.salt}"]
    if getattr(args, "core_files", None) is not None:
        command += [f"--core-files={args.core_files}"]
    if getattr(args, "studio_session", None):
        command += [f"--studio-session={args.studio_session}"]
    if getattr(args, "showcase_session", None):
        command += [f"--showcase-session={args.showcase_session}"]
    if getattr(args, "shader_session", None):
        command += [f"--shader-session={args.shader_session}"]
    if getattr(args, "cpu_attribution", None):
        command += [f"--cpu-attribution={args.cpu_attribution}"]
    if getattr(args, "watch", None):
        command += ["--watch=" + ".".join(args.watch)]
    return command


def off_display_violates(hwnd, window_monitor: tuple[int, int, int, int], monitor: Monitor, *,
                         unseen_ok: bool) -> bool:
    """A visible saver window on ``window_monitor`` breaks the run: it is on another monitor than the chosen one, and
    (with ``unseen_ok``, the always-invisible display's run) it could show a pixel or take a click."""
    if window_monitor == (monitor.left, monitor.top, monitor.right, monitor.bottom):
        return False
    return not (unseen_ok and live_check.window_could_show(hwnd) is None)


@dataclass(frozen=True)
class VisibleWindow:
    """One visible window of the saver's process tree, as one scan saw it."""

    hwnd: int
    monitor: tuple[int, int, int, int]      # the rcMonitor of its nearest monitor
    description: str


def visible_windows(pids: set[int]) -> list[VisibleWindow]:
    """Every visible top-level window of ``pids`` with its monitor: one ``EnumWindows`` scan."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    found: list[VisibleWindow] = []

    def collect(hwnd, _lparam):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(info)
            user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))     # NEAREST
            r = info.rcMonitor
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            name = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, name, 256)
            monitor_rect = (r.left, r.top, r.right, r.bottom)
            found.append(VisibleWindow(
                int(hwnd), monitor_rect,
                f"hwnd {hwnd} class {name.value} rect {(rect.left, rect.top, rect.right, rect.bottom)} "
                f"on monitor {monitor_rect}"))
        return True

    user32.EnumWindows(live_check._EnumWindowsProc(collect), 0)
    return found


def windows_off_monitors(windows: list[VisibleWindow], monitors: tuple[Monitor, ...], *,
                         unseen_ok: bool = False) -> list[str]:
    """The windows of one scan that are on none of ``monitors`` (``off_display_violates`` against each), by handle."""
    return [window.description for window in windows
            if all(off_display_violates(window.hwnd, window.monitor, monitor, unseen_ok=unseen_ok)
                   for monitor in monitors)]


def off_display_windows(pids: set[int], monitor: Monitor, *, unseen_ok: bool = False,
                        scan=visible_windows) -> list[str]:
    """Visible windows of ``pids`` whose monitor is not ``monitor`` (``unseen_ok``: except those that cannot show a
    pixel or take a click, ``visualizer_live_check.window_could_show``: the always-invisible display's window)."""
    return windows_off_monitors(scan(pids), (monitor,), unseen_ok=unseen_ok)


def two_display_guard(monitor: Monitor, second: Monitor, *, scan=visible_windows):
    """The lead's two-display run (``--second-display-visible``): a window violates only when it is on neither named
    monitor. Each check is one scan, each window judged against both monitors by its handle in that scan (two scans
    compared as strings missed a window that moved, or changed its rect, between them)."""
    def guard(pids: set[int]) -> list[str]:
        return windows_off_monitors(scan(pids), (monitor, second))
    return guard


def sleep_window_guard(guard, monitor: Monitor, state_path: Path, *, monitors=None, clock=time.monotonic,
                       settle_s: float = SLEEP_SETTLE_S):
    """``guard`` with the declared sleep windows (``AT:sleep:N``) admitted: a violation is admitted only while a
    window is open in the runner's state (``sleep_open`` without its ``sleep_close``, at most N +
    ``SLEEP_STATE_SLACK_S`` s after this guard first saw it) AND the chosen monitor is out of Windows' topology or
    back for less than ``settle_s``. Outside that it is ``guard`` itself (exit 5). ``.record`` holds the chosen
    monitor's leave/return times and each admitted violation (wall clock, as the runner's events)."""
    chosen = (monitor.left, monitor.top, monitor.right, monitor.bottom)
    record: dict = {"topology": [], "admitted": []}
    seen: dict[int, float] = {}                   # step index -> this guard's clock when the open was first read
    track = {"present": True, "back_at": None, "last": None, "events": []}

    def open_windows(now: float) -> list[int]:
        try:
            track["events"] = json.loads(state_path.read_text(encoding="utf-8")).get("events", [])
        except (OSError, ValueError):
            pass                                  # not written yet, or mid-write: the last good read stands
        closed = {event.get("index") for event in track["events"] if event.get("event") == "sleep_close"}
        live = []
        for event in track["events"]:
            if event.get("event") == "sleep_open":
                first = seen.setdefault(event["index"], now)
                if event["index"] not in closed and now - first <= float(event["seconds"]) + SLEEP_STATE_SLACK_S:
                    live.append(event["index"])
        return live

    def checked(pids: set[int]) -> list[str]:
        found = guard(pids)
        now = clock()
        live = open_windows(now)
        present = chosen in [(m.left, m.top, m.right, m.bottom) for m in (monitors or win32_monitors)()]
        if present != track["present"]:
            track["present"], track["back_at"] = present, (now if present else None)
            record["topology"].append({"wall": time.time(), "chosen_present": present})
        settling = track["back_at"] is not None and now - track["back_at"] < settle_s
        if not found or not live or not (not present or settling):
            track["last"] = None
            return found
        if found != track["last"]:
            record["admitted"].append({"wall": time.time(), "steps": live, "chosen_present": present,
                                       "windows": found})
            track["last"] = found
        return []

    checked.record = record
    return checked


def supervise(command: list[str], *, log_path: Path, deadline_s: float, guard=None, poll_s: float = 0.25,
              kill=None, tree=None, start=None) -> dict:
    """Run ``command``; end it on a guard violation or at the deadline; always leave nothing running.

    ``guard(pids) -> list[str]`` names violations; ``kill(pid)`` ends a process tree (``taskkill /T /F``);
    ``start(command, cwd=, stdout=)`` starts it elsewhere (``PrivateDesktop.start``).
    """
    kill = kill or live_check._kill_tree
    tree = tree or live_check._process_tree
    started = time.monotonic()
    with open(log_path, "w", encoding="utf-8") as log:
        process = (start(command, cwd=ROOT, stdout=log) if start is not None
                   else subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT))
        ended, violation = "exited", None
        try:
            while process.poll() is None:
                if time.monotonic() - started > deadline_s:
                    ended = "watchdog"
                    break
                if guard is not None:
                    found = guard(tree(process.pid))
                    if found:
                        ended, violation = "guard", found
                        break
                time.sleep(poll_s)
        finally:
            if process.poll() is None:
                kill(process.pid)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=15)
    return {"ended": ended, "returncode": process.returncode, "violation": violation, "pid": process.pid,
            "seconds": round(time.monotonic() - started, 1), "gone": time.time()}


def analyse_run(out: Path, outcome: dict, steps: list[Step], *, hidden: bool = False) -> dict:
    """The verdict from the runner's state, the logs and how the process ended.

    Posted input that never reached the window as a Qt event fails a visible run. A ``--hidden`` run only notes it:
    its window has an empty region, so Qt finds another window under a posted pointer position and drops the event
    (seen in the first hidden run); delivery is the visible run's to prove.
    """
    failures: list[str] = []
    notes: list[str] = []
    if outcome["ended"] == "watchdog":
        failures.append("the watchdog ended the run: --exit-after did not end it in time")
    elif outcome["ended"] == "guard":
        failures.append("the guard ended the run (a window where it may not be): "
                        + "; ".join(outcome["violation"] or ()))
    elif outcome["returncode"] != 0:
        failures.append(f"the saver process exited with code {outcome['returncode']}")
    state_path = out / STATE_NAME
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else None
    events = [event["event"] for event in (state or {}).get("events", [])]
    if state is None or "reveal" not in events:
        failures.append("the saver never revealed (it exited or was ended before its first frame)")
    results = {row["index"]: row for row in (state or {}).get("results", [])}
    for index, step in enumerate(steps):
        row = results.get(index)
        if row is None:
            failures.append(f"step {step.text()} never ran")
        elif not row.get("ok"):
            failures.append(f"step {step.text()} failed: {row.get('error')}")
        elif step.kind == SLEEP_KIND and not row.get("screens_removed"):
            notes.append(f"step {step.text()}: no screen left during the declared sleep window")
    received = (state or {}).get("received") or {}
    for kinds, label in ((POINTER_KINDS, "mouse"), (("key",), "key")):
        posted = [step for step in steps if step.kind in kinds]
        if posted and state is not None and not any(count for name, count in received.items()
                                                     if name.startswith(label)):
            message = (f"{len(posted)} posted {label} step(s) and the window received no {label} event "
                       f"({received or 'no receipt'})")
            (notes if hidden else failures).append(message)
    if state is not None and "exit_after_stop" not in events:
        failures.append("the process ended without the --exit-after terminal stop")
    logs = out / "logs"
    faults = []
    for log in sorted(logs.glob("*.log*")) if logs.exists() else ():
        faults += [f"{log.name}: {line.strip()[:200]}"
                   for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if FAULT_RE.search(line)]
    if faults:
        failures.append(f"{len(faults)} native fault line(s) in the logs")
    if not (logs / "screensaver_frame_trace.bin").exists() and "reveal" in events:
        failures.append("no frame trace in the run's logs")
    return {"outcome": outcome, "failures": failures, "notes": notes, "faults": faults[:20],
            "frames": sorted(path.name for path in (out / "frames").glob("*.png")) if (out / "frames").exists() else [],
            "received": (state or {}).get("received"), "results": (state or {}).get("results", [])}


def default_out(args) -> Path:
    label = args.label or artifact_paths.run_label(f"d{args.display}", args.mode or "profile")
    return artifact_paths.evidence_dir("display", "d1_run", artifact_paths.slug(label))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, epilog=RECIPE,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--display", type=int, help="the display index, as the saver's logs number screens (1 = D1)")
    parser.add_argument("--list-displays", action="store_true", help="print the displays and exit")
    parser.add_argument("--allow-primary", action="store_true",
                        help="permit the primary display (rare: the lead only, for a specific check nothing else can make; never in a test, recipe or automated run; agents never pass it)")
    parser.add_argument("--seconds", type=float, default=30.0, help="--exit-after for the saver (default 30, max 600)")
    parser.add_argument("--entry", choices=sorted(ENTRIES), default="dashboard",
                        help="dashboard (main_dashboard.py, interaction mode; default), main (main.py: input exits the "
                             "saver) or diagnostic (main_diagnostic.py, the Diagnostic build's flavour of main)")
    parser.add_argument("--profile", type=Path,
                        help="a folder holding SRPSS and SRPSS_Dashboard (as %%APPDATA%% does); copied, never edited "
                             "(default: the one frozen set, tests/fixtures/saver_frozen_profile; %%APPDATA%% only to "
                             "reproduce the operator's own setup)")
    parser.add_argument("--mode", help="Visualizer mode id written into the copy (e.g. devcurve = Spline Curve)")
    parser.add_argument("--preset", type=int, help="curated preset, 1-based (default: the frozen set's settings for the mode; with a named "
                             "profile, that profile's own)")
    parser.add_argument("--viz-set", action="append", default=[], type=parse_key_value, metavar="KEY=JSON",
                        help="a Visualizer mode setting (needs --mode; the copy's preset becomes its Custom)")
    parser.add_argument("--setting", action="append", default=[], type=parse_key_value, metavar="DOTTED.KEY=JSON",
                        help="any persisted setting, written to the copy through SettingsManager and read back")
    parser.add_argument("--clip", default="silence",
                        help="what the Visualizers hear: a recorded-music JSONL, silence (the default: no sound device is "
                             "opened), or system (this computer's own sound; the lead only)")
    parser.add_argument("--clip-start", type=float, default=0.0, help="seconds into the recording")
    parser.add_argument("--diag", action="append", default=[], type=parse_diag, metavar="NAME",
                        help="a diagnostic flag for the saver without its dashes (repeat): "
                             f"{', '.join(sorted(flag[2:] for flag in DIAG_FLAGS))}; --frame-trace is always on")
    parser.add_argument("--updates", action="store_true",
                        help="let the saver fetch feeds, mail and weather (default: --noupdates, cached data only)")
    parser.add_argument("--app-arg", action="append", default=[], type=live_check.parse_app_arg, metavar="=TOKEN",
                        help="an experiment-flag token for the saver's argv, e.g. --app-arg=--viz-in-process")
    parser.add_argument("--step", action="append", default=[], type=parse_step, metavar="AT:KIND:ARG",
                        help="AT s after the first reveal: grab:LABEL, screen:LABEL, key:NAME (or key:Shift+NAME), move|click|rclick|"
                             "dblclick|rdblclick:X,Y (device px) or :@objectName, hover|press|mpress (in process; mpress the "
                             "middle button) at the same targets, settings:open and settings:close (the product's "
                             "Settings), set:DOTTED.KEY=JSON (a setting, or a member "
                             "of a mapping setting, written live through the saver's own SettingsManager), sleep:N "
                             "(a declared sleep window of up to N s: the guard admits the display leaving and "
                             "rejoining; the window must be back on --display when it closes; it never sleeps one). "
                             "Arrange's close glyph (@customLayoutClose-<widget id>) is hover-revealed and disabled "
                             "until shown: hover it about 2 s before pressing. A widget's monitor setting is 1-based "
                             "(\"2\" is D1)")
    parser.add_argument("--crop", action="append", default=[], choices=CROP_NAMES,
                        help="crop every grab around this point of --item (repeat)")
    parser.add_argument("--item", default=DEFAULT_ITEM, help="scene item objectName the crops follow")
    parser.add_argument("--watch", type=parse_watch, metavar="OBJECTNAME.PROPERTY",
                        help="record that scene item's property at every frame it changed in, on the frame trace's clock "
                             "(d1_state.json: watched), for the first generation")
    parser.add_argument("--crop-size", type=int, default=32, help="crop side in device pixels (default 32)")
    parser.add_argument("--zoom", type=int, default=4, help="nearest-neighbour zoom of each crop (default 4)")
    parser.add_argument("--hidden", action="store_true",
                        help="agents: the saver's windows presented but invisible (proves plumbing, not pixels)")
    parser.add_argument("--private-desktop", action="store_true",
                        help="run on a desktop that is not the user's, as a secure screen saver does: ordinary windows, "
                             "shown on no display (the guard kills the run if that desktop became the active one); "
                             "posted input and grabs work, --allow-primary is never needed, never with --hidden")
    parser.add_argument("--with-hidden-display", type=int, metavar="N",
                        help="a second display in the run whose window is ALWAYS invisible (presented, empty region, "
                             "the guard kills the run if it could show a pixel): a Visualizer can move between it and "
                             "--display; steps reach it as KIND@N with grab, hover or press (in process). With "
                             "--private-desktop it is an ordinary window")
    parser.add_argument("--second-display-visible", action="store_true",
                        help="the lead's two-display run: the --with-hidden-display window is shown, not invisible "
                             "(always needs --with-hidden-display and --allow-primary, never --hidden; never in tests, "
                             "recipes or automated runs; agents never pass it)")
    parser.add_argument("--as-display", type=parse_as_display, metavar="WxH@PERCENT",
                        help="with --private-desktop: the saver takes its display for a smaller one of this size and scale "
                             "(1920x1080@100), whichever monitor is there")
    parser.add_argument("--startup-grace", type=float, default=90.0, help="watchdog: seconds allowed before the "
                                                                          "self-exit countdown starts (default 90)")
    parser.add_argument("--teardown-grace", type=float, default=45.0, help="watchdog: seconds allowed after it")
    parser.add_argument("--out", type=artifact_paths.evidence_arg,
                        help="output folder (default .artifacts/evidence/display/d1_run/<YYYYMMDD>_<label>)")
    parser.add_argument("--label", help="run label for the default output folder")
    parser.add_argument("--salt", nargs="?", const="random", metavar="NUMBER",
                        help="harness: every shader the native core gives the driver carries NUMBER (default a random "
                             "one; 1..0xFFFFFFFF repeats one), so its pipelines are new to every cache. Vulkan's only; "
                             "not Qt Quick's own. In plan.json; pipelines.json says who made them and who waited")
    parser.add_argument("--core-files", type=lambda text: Path(text).resolve(), metavar="DIR",
                        help="harness: the core's pipeline cache and the lists of prepared shaders lie here (default the "
                             "tools' own folder; with --salt an empty one in the run's), never in the user's")
    parser.add_argument("--studio-session", metavar="JSON",
                        help="harness: the Studio session tools/studio_harness.py drives inside the saver (Settings "
                             "opened by the run's key step, the Studio button, a mode switch, the exits); set by that "
                             "tool, never by hand")
    parser.add_argument("--showcase-session", metavar="FILE",
                        help="harness: the slides tools/showcase_core.py shows one after the other in this one run (each "
                             "a wallpaper, theme, Visualizer preset and arrangement); set by that tool, never by hand")
    parser.add_argument("--shader-session", metavar="FILE",
                        help="harness: the presets or transitions tools/shader_recipes.py has the app note the pipelines "
                             "of, one after the other in this one run; set by that tool, never by hand")
    parser.add_argument("--cpu-attribution", metavar="START:END", type=parse_attribution_window,
                        help="per-thread CPU and sampled Python stacks between START and END seconds after the first "
                             "reveal, written as cpu_attribution.json/.txt (tools/cpu_attribution.py; keep the window "
                             "in steady state)")
    parser.add_argument("--runner", action="store_true", help=argparse.SUPPRESS)
    return parser


def _screen_name(screen) -> str:
    """As the saver names it: Qt may call a display back from a sleep by another monitor's name (R-300)."""
    from core.screen_labels import screen_labels

    return screen_labels(screen).name


IDLE_PAUSE_KEY = "accessibility.pause.auto_idle_enabled"


def needs_the_pc_idle(args) -> bool:
    """Whether this run switches the idle pause on: the runner then keeps no display on, because the saver counts that as
    activity and would never pause (17 Dec: 310 idle seconds, no pause)."""
    written = [*args.setting, *(parse_key_value(step.arg) for step in args.step if step.kind == SETTING_KIND)]
    return any(key == IDLE_PAUSE_KEY and value is True for key, value in written)


def parse_args(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_displays:
        return args
    if args.display is None or args.display < 0:
        parser.error("--display <index> is required (0 = the first screen the saver lists; D1 = 1)")
    if not 0.0 < args.seconds <= MAX_SECONDS:
        parser.error(f"--seconds must be in (0, {MAX_SECONDS:g}]")
    if args.zoom < 1 or args.crop_size < 4:
        parser.error("--zoom must be >= 1 and --crop-size >= 4")
    if args.viz_set and not args.mode:
        parser.error("--viz-set needs --mode")
    if args.app_arg and any(token.startswith("--only-display") for token in args.app_arg):
        parser.error("the display is --display, not an --app-arg")
    if args.with_hidden_display is not None and (args.with_hidden_display < 0
                                                 or args.with_hidden_display == args.display):
        parser.error("--with-hidden-display names another display than --display")
    if args.second_display_visible and (args.with_hidden_display is None or not args.allow_primary or args.hidden):
        parser.error("--second-display-visible needs --with-hidden-display and --allow-primary, and not --hidden")
    if args.private_desktop and (args.hidden or args.allow_primary or args.second_display_visible):
        parser.error("--private-desktop shows nothing on any display: it needs none of --hidden, --allow-primary and "
                     "--second-display-visible")
    if args.as_display and not args.private_desktop:
        parser.error("--as-display needs --private-desktop")
    if args.salt is not None:
        try:
            args.salt = parse_salt(args.salt)                    # "random" drawn once, in the parent
        except ValueError as exc:
            parser.error(f"--salt: {exc}")
    if not args.updates and not args.runner:
        # No automatic Gmail, Reddit or Weather retrieval unless asked (main.py's documented scope). News feeds still
        # fetch live under --noupdates: a run that must be offline turns its Feeds widgets off by --setting.
        args.diag.append("--noupdates")
    args.diag = list(dict.fromkeys(args.diag))
    args.crop = list(dict.fromkeys(args.crop))
    args.step = sorted(args.step, key=lambda step: step.at)
    if args.clip not in ("silence", "system"):
        args.clip = str(Path(args.clip).resolve())
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.runner:
        return _runner(args)
    if sys.platform != "win32":
        print("REFUSED: the D1 run harness is Windows-only (posted window messages, the Windows monitor guard)")
        return 2
    try:
        if args.list_displays:
            for display in enumerate_displays():
                print(display.describe())
            return 0
        check_plan(args)
        if args.clip not in ("silence", "system") and not Path(args.clip).is_file():
            raise Refusal(f"recording not found: {args.clip}")
        reason = live_check.displays_off_reason(hold=not needs_the_pc_idle(args))
        if reason:
            raise Refusal(reason)
        displays = enumerate_displays()
        unseen = args.hidden or args.private_desktop
        fallback = hidden_fallback_display(displays, args.display, hidden=unseen)
        if fallback is not None:
            if args.with_hidden_display is not None:
                raise Refusal(f"display {args.display} is absent; a two-display run cannot fall back to one display")
            print(f"NOTE: display {args.display} is absent; this run shows nothing and uses display {fallback} "
                  "(operator, 12 Dec)")
            absent, args.display = args.display, fallback
        anywhere = fallback is not None or args.private_desktop      # nothing is shown: any display present will do
        chosen = check_display_choice(displays, args.display, allow_primary=args.allow_primary, hidden_fallback=anywhere)
        monitor = match_monitor(chosen, win32_monitors(), allow_primary=args.allow_primary or anywhere)
        if args.with_hidden_display is not None and not any(
                display.index == args.with_hidden_display for display in displays):
            raise Refusal(f"no display {args.with_hidden_display} for --with-hidden-display "
                          f"(present: {', '.join(str(d.index) for d in displays)})")
    except Refusal as exc:
        print(f"REFUSED: {exc}")
        return 2
    print(chosen.describe())
    destination = artifact_paths.checked_output(args.out) if args.out is not None else default_out(args)
    args.out = destination
    out = evidence_media.redirect_output(args, "out", "d1_run")
    out.mkdir(parents=True, exist_ok=True)
    profile_root = args.profile.resolve() if args.profile else None
    entry_folder = ENTRIES[args.entry][2]
    desktop = None
    if args.private_desktop:
        from tools.private_desktop import PrivateDesktop              # Windows only
        desktop = PrivateDesktop()

        def guard(_pids):
            return desktop.violation()
    elif args.hidden:
        guard = live_check._visible_window_violations
    elif args.second_display_visible:
        # The lead's two-display run: a window violates only when it is on neither of the two named monitors.
        second = match_monitor(next(d for d in displays if d.index == args.with_hidden_display), win32_monitors(),
                               allow_primary=True)
        guard = two_display_guard(monitor, second)
    else:
        # With --with-hidden-display, a window off the chosen monitor is admitted only while it cannot show a pixel.
        guard = partial(off_display_windows, monitor=monitor,
                        unseen_ok=args.with_hidden_display is not None)
    if any(step.kind == SLEEP_KIND for step in args.step):
        guard = sleep_window_guard(guard, monitor, out / STATE_NAME)
    try:
        viz = dict(args.viz_set)
        live_check._prepare_profile(out, args.mode, args.preset, viz, appdata_root=profile_root,
                                    settings_folder=entry_folder)
        if fallback is not None:
            args.setting = [*moved_routes(_stored_widgets(out / "profile", entry_folder), absent, fallback,
                                          {key for key, _value in args.setting}), *args.setting]
        plan = {"display": asdict(chosen), "monitor": asdict(monitor), "entry": args.entry, "mode": args.mode,
                "preset": args.preset, "viz_set": viz, "setting": dict(args.setting), "seconds": args.seconds,
                "steps": [step.text() for step in args.step], "crops": args.crop, "item": args.item,
                "hidden": args.hidden, "private_desktop": desktop.name if desktop is not None else None,
                "with_hidden_display": args.with_hidden_display,
                "diag": args.diag, "app_arg": args.app_arg, "clip": args.clip,
                "salt": args.salt, "core_files": str(args.core_files) if args.core_files else None,
                "studio_session": json.loads(args.studio_session) if args.studio_session else None,
                "destination": str(destination)}
        (out / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
        with desktop if desktop is not None else contextlib.nullcontext():
            outcome = supervise(runner_command(args, out), log_path=out / "runner.txt",
                                deadline_s=args.startup_grace + args.seconds + args.teardown_grace, guard=guard,
                                start=desktop.start if desktop is not None else None)
        if hasattr(guard, "record"):
            outcome["sleep_guard"] = guard.record
            print(f"sleep window: chosen monitor {guard.record['topology'] or 'never left'}; "
                  f"{len(guard.record['admitted'])} admitted off-display scan(s)")
    finally:
        kept = live_check.retire_profile_copy(out)
        print(f"profile copy deleted; kept {', '.join(path.name for path in kept) or 'no settings'}")
    summary = analyse_run(out, outcome, args.step, hidden=args.hidden)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"ended={outcome['ended']} returncode={outcome['returncode']} seconds={outcome['seconds']}")
    if (out / "pipelines.json").is_file():
        held = json.loads((out / "pipelines.json").read_text(encoding="utf-8"))
        print(f"the process went {outcome['gone'] - held['app_returned']:.1f} s after the app had returned, with "
              f"{held['in_flight']} pipelines still being compiled")
    for row in summary["results"]:
        print(f"step {row['step']}: {'ok' if row.get('ok') else 'FAILED ' + str(row.get('error'))}")
    print(f"frames: {len(summary['frames'])}  received: {summary['received']}")
    for note in summary["notes"]:
        print(f"NOTE {note}")
    for failure in summary["failures"]:
        print(f"FAIL {failure}")
    if outcome["ended"] == "guard":
        return 5
    if outcome["ended"] == "watchdog":
        return 4
    return 3 if summary["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
