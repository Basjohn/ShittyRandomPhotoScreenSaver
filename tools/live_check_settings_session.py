"""Settings open/close cycles on the REAL Settings path, nothing patched out (``tools/visualizer_live_check.py
--settings-session``).

``tools/live_check_settings_roundtrip.py`` replaces ``SettingsDialog.exec`` with a dwell in a local event loop, so it can
only ever show the destroy path. This driver leaves ``exec`` (and any ``open``/``show`` the product uses) alone. It makes
the request the way the production input does (``engine_handlers.request_settings_requested``), lets the product open
its dialog, browses a few Settings tabs through their real buttons, closes the dialog through its real ``closeEvent``
(``dialog.close()``, as the title bar's close button does) and waits until the engine is idle again. Whatever the
product does between those edges (today: stop, destroy, modal ``exec()``, rebuild; after L1: nothing) is what is
measured.

**Invisible only.** The dialog is shown to Qt for real (its native window is created, shown and, under the product's
modality, blocks input) but the runner gives its native window an EMPTY WINDOW REGION before the show (no pixel, no
click: the live check's own method for the display windows), never topmost and never accepting focus. The parent's
once-a-second guard (``tools/visualizer_live_check.py``) kills the run if any window of the run could show a pixel. A
popup (``StyledPopup.exec``) is answered "dismissed" without showing and fails the run.

**Only on the named display.** The run is confined to ``--display N`` (never the primary screen: the parent refuses it,
``tools/live_check_display_guard.py``). Both routes show the dialog on that screen by construction: before the dialog's
first show the driver centres it on screen N (the product's restored ``ui.dialog_geometry`` from the profile copy and
Qt's default centring, which takes the primary screen, are both overridden before any show); a dialog that cannot fit
there is never shown and the run exits 8. The session route's owner window is the display window of screen N (the only
one the run builds); the legacy route's rebuilt generations stay on N through the process-wide ``--only-display``.
The Studio is not opened by this driver and a Studio window is refused.

**Per cycle, three snapshots** (before the request, with the dialog open and browsed, after the engine is idle again
and settled):

* identities: every display window (Python object, Qt object pointer, HWND, native visible/enabled/topmost/region),
  its display unit, runtime, scene controller, ``BackgroundRenderItem``, Visualizer owner, runtime controller and
  engine-worker link, the shared beat engine and its audio worker (the capture owner), the engine-worker process
  (PID and start time), the display manager, the engine, the Settings manager, the application-service registry;
* counters: engine and display-manager runtime generations, the dialog generation, engine-worker retirements, the
  Settings store's change marker ``(state revision, change ops)`` (``SettingsManager._store_state_revision``);
* resources: the round-trip probe's census (tracked Python heap by type, QObject wrappers and native QObject trees,
  windows and widgets, GL accounting, threads/handles/GDI/USER, retired generations' survivors,
  ``tools/live_check_settings_roundtrip.py``), RSS and private bytes, the ThreadManager's ownership snapshot (scheduled
  single shots and queued UI callbacks per generation), resources per generation, the application-service registry.

**The GC record** (``Live_Settings_Transactional_Runtime`` section 4A): freeze/thaw edges with whether a Settings
session was open, the policy's post-barrier collection, every collection of 10 ms or more with the phase it ran in, the
tracked (unfrozen) and frozen counts at each snapshot, gen2 collections per cycle.

**Gates** (``analyse_settings_session``). ``expect=preserved`` (L1 for the Dashboard): A1 (every identity equal with
the dialog open; after the close every identity the exit keeps is equal and the Visualizer owner is a new one, with no
child processes accumulated: the gentle partial rebuild, operator 6 Dec; store change marker unchanged; one dialog, no second instance on a repeated
request; bounded private memory; no new windows, widgets or timers; no dialog-generation object left; swaps continue
while the dialog is open) and A9's no-change half (no freeze while a session is open, no collection of 10 ms or more
while one is open, the unfrozen tracked count back at its baseline after each close). ``expect=full-stop`` is the same
record read as today's destroy path: the identities MUST change, and the run fails if they do not (the negative control
for A1 on today's code). ``negative=`` injects a fake failure inside the run, and the gate must fail:

* ``rebuild``: a real setting is written during the session (the store moves; today's rule is a full rebuild at close);
* ``freeze``: the GC policy thaws and freezes while the session is open;
* ``collect``: a full collection of the whole heap while the session is open;
* ``retain``: a strong reference to the closed dialog survives the close (a retired owner kept alive).

**Edits during the session** (``edit=NAME[+NAME]``, ``expect=live|close-apply|rebuild``): the cycle makes named edits
through the manager's normal write path after the browse, reads the session's per-edit bookkeeping after the drain,
optionally reverts through the product, and is judged by ``tools/live_check_settings_edits.py``.
"""
from __future__ import annotations

import gc
import itertools
import json
import math
import os
import re
import statistics
import sys
import time
import weakref
from functools import partial
from pathlib import Path

from tools import live_check_display_guard
from tools.live_check_settings_edits import (
    DEFAULT_DRAIN_MS, EDIT_EXPECTS, analyse_edit_session, check_edit_spec, make_edit, make_pill_edit, parse_edit_names,
    print_edit_session,
    revert_edit, session_view,
)

DEFAULTS = {"cycles": 3, "dwell_ms": 1500, "settle_ms": 1500, "browse": 2, "first_s": 20.0, "reopen": 0,
            "negative": "", "expect": "preserved", "cycle_timeout_s": 90.0, "control": 0, "grow": 0,
            "variant": "", "maps": 0, "hold_ms": 0, "hold_cycle": 1, "transition": 0,
            "census": 0, "tab_first": 0, "exit": 0, "edit": "", "still": 1, "drain_ms": DEFAULT_DRAIN_MS, "resume_s": 0.0,
            "mix": 0, "pill": ""}

# A bounded script in the existing driver, with a single current-run warm baseline. No profile values are authored here.
MIXED_RECIPES = (
    {"name": "warm-nochange", "edit": "", "expect": "preserved"},
    {"name": "appearance", "edit": "look", "expect": "close-apply"},
    {"name": "capability-off", "edit": "capability", "expect": "close-apply"},
    {"name": "capability-on", "edit": "capability", "expect": "close-apply"},
    {"name": "mode", "edit": "mode", "expect": "close-apply"},
    {"name": "runtime-edit", "edit": "", "expect": "preserved"},
    {"name": "forced-rebuild", "edit": "unknown", "expect": "rebuild"},
    {"name": "final-nochange", "edit": "", "expect": "preserved"},
)
#: ``resume=SECONDS`` adds the resume gate (``tools/live_check_resume.py``): a stretch of that length before the first
#: session and one after the last has settled, frame time, tick-to-publish latency, revisions per second and private
#: memory compared. It needs ``--process-samples`` for the memory figure and ``first`` and ``--seconds`` long enough for both.
#: ``exit=1`` ends the last cycle through ``SettingsDialog._on_exit_without_sources`` (the no-sources popup's "Exit" branch,
#: called directly: the popup itself is never shown) instead of a close; the run is then judged by ``_analyse_exit``.
#: ``census=1`` makes cycle ``i`` visit the one Settings tab ``(tab_first + i) % tabs`` (instead of ``browse`` tabs) and
#: records the close's decision (keep or rebuild, with ``decide_close``'s reasons) per cycle: which visits force a rebuild
#: with nothing saved. Recorded only, never a gate.
#: ``hold`` (ms) is the dwell of cycle ``hold_cycle`` only (a photo transition needs a dwell of two or more image
#: intervals, ``--setting=timing.interval=N``); ``transition=1`` makes the run judge that a photo transition presented
#: inside that held-open dialog (``_gate_photo_transition``) and report "no transition occurred" as not proven.
#: Memory-split variants (harness only; the product code is untouched): ``dialog`` never parks the Visualizer,
#: ``park`` parks and unparks for the dwell with no dialog (a control cycle), ``legacy`` routes every request through
#: today's stop-and-restart path.
VARIANTS = ("", "dialog", "park", "legacy")
NEGATIVES = ("", "rebuild", "freeze", "collect", "retain", "unpark")
#: ``edit=NAME[+NAME]`` makes named edits during the open session (``tools/live_check_settings_edits.py``) and the cycle is
#: judged by ``expect=live|close-apply|rebuild`` instead of ``preserved``/``full-stop``. ``still=0`` takes no stills,
#: ``drain=MS`` is how long the runner waits for the per-edit drain before reading the session.
EXPECTS = ("preserved", "full-stop", *EDIT_EXPECTS)
SLOW_GC_MS = 10.0
#: Private bytes may grow by this much per cycle (a linear fit over the cycles after the warm-up) before A1's memory
#: bound fails. The legacy route measured about 4 MB a trip on 5 Dec (R-175's known residual); this route must not.
PRIVATE_SLOPE_LIMIT_MB = 0.3
#: With the default heap's figures (Windows), the per-exit bound judges its allocated bytes instead: what a native leak
#: grows. Private bytes also count the committed free space the heap keeps, and an exit that frees one generation of the
#: renewed owners and builds the next (about 60 MB of blocks, 7 Dec) grows that space by fragmentation while the
#: allocated bytes stay flat (R-275). Private is then recorded per exit, and its outer bound reads it less that space.
HEAP_ALLOCATED_SLOPE_LIMIT_MB = 0.5
#: Store keys the driver's own dialog placement writes at a close (the dialog remembers the geometry it was given).
DRIVER_PLACED_KEYS = frozenset({"ui.dialog_geometry"})
#: The unfrozen tracked count after a close may exceed the same cycle's count before the request by this many objects.
TRACKED_RETURN_TOLERANCE = 3000
#: A swap gap (ms) the running display may show while a session is open before "the image is healthy" fails.
SWAP_GAP_LIMIT_MS = 250.0
WARMUP_CYCLES = 1


# The ``--settings-session`` option names and the spec field and type each sets: the one table the parser reads and
# ``visualizer_live_check`` writes the spec back through.
OPTIONS = {"cycles": ("cycles", int), "dwell": ("dwell_ms", int), "settle": ("settle_ms", int),
           "browse": ("browse", int), "first": ("first_s", float), "reopen": ("reopen", int),
           "negative": ("negative", str), "expect": ("expect", str), "timeout": ("cycle_timeout_s", float),
           "control": ("control", int), "grow": ("grow", int),
           "variant": ("variant", str), "maps": ("maps", int), "hold": ("hold_ms", int),
           "hold_cycle": ("hold_cycle", int), "transition": ("transition", int),
           "census": ("census", int), "tab_first": ("tab_first", int), "exit": ("exit", int),
           "edit": ("edit", str), "still": ("still", int), "drain": ("drain_ms", int),
           "resume": ("resume_s", float), "mix": ("mix", int), "pill": ("pill", str)}


def parse_settings_session(text: str) -> dict:
    """``cycles=50,dwell=1500,settle=1500,browse=2,first=20,reopen=1,negative=rebuild,expect=preserved``."""
    spec = dict(DEFAULTS)
    names = OPTIONS
    supplied = set()
    for part in str(text).split(","):
        if not part.strip():
            continue
        key, separator, value = part.partition("=")
        key = key.strip()
        if not separator or key not in names:
            raise ValueError(f"--settings-session takes {', '.join(names)} as key=value, got {part!r}")
        field, kind = names[key]
        supplied.add(key)
        spec[field] = kind(value.strip())
    if spec["mix"] not in (0, 1):
        raise ValueError("--settings-session mix takes 0 or 1")
    if spec["mix"]:
        if "cycles" in supplied and spec["cycles"] != len(MIXED_RECIPES):
            raise ValueError(f"--settings-session mix=1 needs exactly {len(MIXED_RECIPES)} cycles")
        if spec["edit"] or spec["negative"] or spec["variant"] or spec["control"] or spec["exit"] or spec["expect"] != "preserved":
            raise ValueError("--settings-session mix=1 owns its edit, expect and control recipes")
        spec["cycles"] = len(MIXED_RECIPES)
    if spec["cycles"] < 1 or spec["dwell_ms"] < 0 or spec["settle_ms"] < 0 or not math.isfinite(spec["first_s"]):
        raise ValueError(f"--settings-session needs positive cycles and times, got {text!r}")
    if spec["variant"] not in VARIANTS:
        raise ValueError(f"--settings-session variant is one of {VARIANTS[1:]}")
    if spec["variant"] == "park":
        spec["control"] = 1
    if spec["negative"] not in NEGATIVES or spec["expect"] not in EXPECTS:
        raise ValueError(f"--settings-session negative is one of {NEGATIVES[1:]}, expect one of {EXPECTS}")
    spec["edit"] = "+".join(parse_edit_names(spec["edit"]))
    if spec["pill"] and "modepill" not in spec["edit"].split("+"):
        raise ValueError("--settings-session pill=MODE names the mode edit=modepill clicks")
    if spec["drain_ms"] < 0:
        raise ValueError("--settings-session drain is a number of milliseconds")
    check_edit_spec(spec)
    if not math.isfinite(spec["resume_s"]) or spec["resume_s"] < 0:
        raise ValueError("--settings-session resume is a number of seconds (0 = no resume gate)")
    if spec["resume_s"] > 0 and (spec["exit"] or spec["negative"] or spec["variant"] or spec["control"]):
        raise ValueError("--settings-session resume cannot be combined with exit, negative, variant or control")
    return spec


# -- identities --------------------------------------------------------------------------------------------------------

def _pointer(obj) -> int | None:
    """The Qt object's native address (a Python wrapper's ``id`` changes with the wrapper; this does not)."""
    try:
        from shiboken6 import getCppPointer, isValid

        if obj is None or not isValid(obj):
            return None
        return int(getCppPointer(obj)[0])
    except Exception:
        return None


def _native_window(hwnd: int) -> dict:
    """Windows' view of one top-level window: exists, visible, enabled, topmost, empty region."""
    if sys.platform != "win32" or not hwnd:
        return {}
    import ctypes

    user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    style = int(user32.GetWindowLongW(hwnd, -20))
    region = gdi32.CreateRectRgn(0, 0, 0, 0)
    kind = int(user32.GetWindowRgn(hwnd, region))
    gdi32.DeleteObject(region)
    return {"exists": bool(user32.IsWindow(hwnd)), "visible": bool(user32.IsWindowVisible(hwnd)),
            "enabled": bool(user32.IsWindowEnabled(hwnd)), "topmost": bool(style & 0x8), "layered": bool(style & 0x80000),
            "region_empty": kind == 1}


def native_z_info(dialog_hwnd: int, display_hwnds: list) -> dict:
    """Windows' owner chain, z-order (top first, only the watched windows) and foreground window for the dialog."""
    if sys.platform != "win32" or not dialog_hwnd:
        return {}
    import ctypes

    user32 = ctypes.WinDLL("user32")
    user32.GetWindow.restype = ctypes.c_void_p
    user32.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user32.GetTopWindow.restype = ctypes.c_void_p
    user32.GetTopWindow.argtypes = [ctypes.c_void_p]
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    watched = {int(dialog_hwnd): "dialog", **{int(h): f"display:{h}" for h in display_hwnds if h}}
    order, node, guard = [], user32.GetTopWindow(None), 0
    while node and guard < 4000:
        if int(node) in watched:
            order.append(watched[int(node)])
        node = user32.GetWindow(node, 2)            # GW_HWNDNEXT
        guard += 1
    owner = int(user32.GetWindow(dialog_hwnd, 4) or 0)         # GW_OWNER
    foreground = int(user32.GetForegroundWindow() or 0)
    return {"dialog_owner": owner, "owner_is_display": owner in {int(h) for h in display_hwnds if h},
            "z_order_top_first": order, "foreground": foreground,
            "foreground_is": watched.get(foreground, "other" if foreground else "none")}


def _find_named(root, class_name: str) -> list:
    found = []
    try:
        from engine.runtime_destruction import qobject_descendants

        # Never findChildren: from a long-lived display window it would pin every wrapper it returns (R-270).
        found = [child for child in qobject_descendants(root) if type(child).__name__ == class_name]
    except Exception:
        pass
    return found


def _rect(value) -> list | None:
    try:
        return [round(float(value.x()), 2), round(float(value.y()), 2), round(float(value.width()), 2),
                round(float(value.height()), 2)]
    except Exception:
        return None


def visualizer_card(window) -> dict | None:
    """The Visualizer card's placement in a display window: the scene's presentation loader (its geometry is the card's
    Custom Layout rect, display-local) and the drawn card it publishes (``drawnCardRect``). None when the scene has none."""
    try:
        from engine.runtime_destruction import qobject_descendants

        loader = next((child for child in qobject_descendants(window.contentItem())
                       if child.objectName() == "visualizerPresentationLoader"), None)
        if loader is None:
            return None
        root = loader.property("item")
        return {"active": bool(loader.property("active")), "visible": bool(loader.isVisible()),
                "geometry": [round(float(loader.x()), 2), round(float(loader.y()), 2), round(float(loader.width()), 2),
                             round(float(loader.height()), 2)],
                "drawn": _rect(root.property("drawnCardRect")) if root is not None else None}
    except Exception as exc:  # observation only
        return {"error": repr(exc)}


def display_identities(engine) -> list[dict]:
    """One row per display unit of the engine's display manager (empty while the manager does not exist)."""
    manager = getattr(engine, "display_manager", None)
    rows = []
    for unit in list(getattr(manager, "displays", ()) or ()):
        row: dict = {"screen_index": getattr(unit, "screen_index", None), "unit": _ident(unit)}
        try:
            runtime = getattr(unit, "_runtime", None)
            window = getattr(runtime, "window", None)
            row["runtime"] = _pointer(runtime)
            row["window"] = _pointer(window)
            row["hwnd"] = int(window.winId()) if window is not None and row["window"] else None
            row["window_object"] = _ident(window) if window is not None else None
            row["native"] = _native_window(row["hwnd"] or 0)
            row["scene_controller"] = _pointer(getattr(runtime, "scene_controller", None))
            row["background_items"] = sorted(p for p in (_pointer(i) for i in _find_named(window, "BackgroundRenderItem"))
                                             if p)
            row["presenter"] = _ident(getattr(unit, "_presenter", None))
            owner = getattr(unit, "_visualizer_owner", None)
            row["visualizer_owner"] = _ident(owner) if owner is not None else None
            row["runtime_controller"] = _ident(getattr(owner, "_controller", None)) if owner is not None else None
            link = getattr(owner, "_worker", None) if owner is not None else None
            row["engine_worker_link"] = _ident(link) if link is not None else None
            identity = getattr(owner, "render_identity", None) if owner is not None else None
            row["render_identity"] = {key: getattr(identity, key, None) for key in
                                      ("runtime_generation", "engine_generation", "activation_id", "mode_id")}
            row["visualizer_card"] = visualizer_card(window) if window is not None and owner is not None else None
        except Exception as exc:  # observation only: the record names what it could not read
            row["error"] = repr(exc)
        rows.append(row)
    return rows


def process_identities(engine) -> dict:
    """The owners that outlive a display generation, and the engine worker's process."""
    result: dict = {"engine": _ident(engine), "settings_manager": _ident(getattr(engine, "settings_manager", None)),
                    "application_services": _ident(getattr(engine, "application_services", None)),
                    "display_manager": _ident(getattr(engine, "display_manager", None)),
                    "gc_policy": _ident(getattr(engine, "_gc_policy", None))}
    try:
        from widgets.spotify_visualizer.beat_engine import BeatEngineRegistry

        beat = BeatEngineRegistry.get_instance()._engine
        result["beat_engine"] = _ident(beat) if beat is not None else None
        capture = getattr(beat, "_audio_worker", None)
        result["audio_capture_owner"] = _ident(capture) if capture is not None else None
    except Exception as exc:
        result["beat_engine_error"] = repr(exc)
    try:
        from widgets.spotify_visualizer import engine_worker_lifetime

        result["engine_worker_lifetime"] = {key: (sorted(value) if isinstance(value, set) else value)
                                           for key, value in engine_worker_lifetime.describe().items()}
        result["engine_worker_retirements"] = int(engine_worker_lifetime._retirements)
    except Exception as exc:
        result["engine_worker_error"] = repr(exc)
    try:
        import psutil

        children = psutil.Process().children(recursive=True)
        result["child_processes"] = sorted((c.pid, c.name(), round(c.create_time(), 2)) for c in children)
    except Exception as exc:
        result["child_processes_error"] = repr(exc)
    return result


_IDENT_SERIALS = itertools.count(1)


def _ident(value) -> int | None:
    """A serial stamped on the object at first sight, or None for None. Never a bare ``id()``: CPython reuses a freed
    object's address, so a renewed Visualizer owner allocated where its predecessor was freed read as "kept through the
    close" (6 Dec census, one cycle in six), and a replaced window could read as kept the same way. ``id()`` only for
    objects that take no attribute."""
    if value is None:
        return None
    serial = getattr(value, "_live_check_ident", None)
    if serial is None:
        serial = next(_IDENT_SERIALS)
        try:
            setattr(value, "_live_check_ident", serial)
        except (AttributeError, TypeError):
            return id(value)
    return serial


def counters(engine) -> dict:
    manager = getattr(engine, "display_manager", None)
    store = None
    try:
        store = list(engine.settings_manager._store_state_revision())
    except Exception:
        pass
    state = getattr(getattr(engine, "_get_state", lambda: None)(), "name", None)
    return {"engine_state": state, "engine_runtime_generation": getattr(engine, "_runtime_generation", None),
            "manager_runtime_generation": getattr(manager, "_runtime_generation", None),
            "store_change_marker": store,
            "settings_dialog_active": bool(getattr(engine, "_settings_dialog_active", False)),
            "pending_barrier": getattr(engine, "_pending_runtime_destruction_barrier", None) is not None,
            "active_dialog": _ident(getattr(engine, "_active_settings_dialog", None)),
            "settings_session": _ident(getattr(engine, "_settings_session", None))}


def ownership(engine, dialog_generation=None) -> dict:
    """Generation-scoped work and resources still alive: what a closed dialog generation must not leave."""
    result: dict = {}
    try:
        snapshot = engine.thread_manager.get_lifecycle_ownership_snapshot()
        ui = snapshot["ui"]
        result["active_tasks"] = len(snapshot["active_tasks"])
        result["scheduled_single_shots"] = ui["scheduled_single_shots"]
        result["queued_ui_depth"] = ui["queue_depth"]
        result["scheduled_by_generation"] = {str(k): v for k, v in ui["scheduled_single_shots_by_generation"].items() if v}
        result["queued_by_generation"] = {str(k): v for k, v in ui["queued_by_generation"].items() if v}
    except Exception as exc:
        result["thread_manager_error"] = repr(exc)
    try:
        resources = engine.resource_manager
        result["resources_by_dialog_generation"] = (
            len(resources.get_resources_by_runtime_generation(dialog_generation)) if dialog_generation is not None else None)
    except Exception as exc:
        result["resource_manager_error"] = repr(exc)
    try:
        result["application_services"] = json.loads(json.dumps(engine.application_services.describe(), default=str))
    except Exception as exc:
        result["application_services_error"] = repr(exc)
    try:
        from widgets.clock_ticker import GlobalClockTicker

        ticker = GlobalClockTicker._instance
        result["clock_subscribers_by_generation"] = (
            {str(k): v for k, v in ticker.get_lifecycle_ownership_snapshot().get("subscribers_by_generation", {}).items()
             if v} if ticker is not None else {})
    except Exception as exc:
        result["clock_ticker_error"] = repr(exc)
    return result


def gc_record(engine=None) -> dict:
    """The collector's state at one edge: the unfrozen tracked count (what a gen2 scan walks) and the frozen count."""
    objects = gc.get_objects()
    tracked = len(objects)
    del objects
    stats = gc.get_stats()
    policy = getattr(engine, "_gc_policy", None)
    snapshot = policy.snapshot() if policy is not None and hasattr(policy, "snapshot") else None
    return {"tracked": tracked, "frozen": gc.get_freeze_count(), "counts": list(gc.get_count()),
            "collections": [s["collections"] for s in stats], "policy_frozen": bool(getattr(policy, "frozen", False)),
            "freeze_duration_ms": getattr(snapshot, "freeze_duration_ms", None),
            "slow_collections": list(getattr(snapshot, "slow_collections", ()) or ())}


def swap_gaps_in(swaps_by_screen: dict, start_ns: int, stop_ns: int) -> dict:
    """Per screen: the swaps inside [start, stop] and the largest gap, edges included (an empty window is one gap)."""
    result = {}
    for screen, stamps in swaps_by_screen.items():
        inside = [t for t in stamps if start_ns <= t <= stop_ns]
        points = [start_ns, *inside, stop_ns]
        gaps = [(b - a) / 1e6 for a, b in zip(points, points[1:])]
        result[str(screen)] = {"swaps": len(inside), "max_gap_ms": round(max(gaps), 1)}
    return result


# -- the runner side ---------------------------------------------------------------------------------------------------

class SettingsSessionDriver:
    """Runner side: ``spec['cycles']`` open/browse/close cycles, one at a time, each recorded in full."""

    def __init__(self, spec: dict, *, began: float, state_path: Path | None, out_dir: Path | None = None,
                 memory_probe=None, memory=None, display: int | None = None, abort=None, stills=None) -> None:
        from tools.live_check_settings_roundtrip import process_memory

        #: The screen index the run is confined to (``--display``): every top-level window of this driver is placed on
        #: it before its first show (``tools/live_check_display_guard.py``).
        self.display = display
        self._abort = abort if abort is not None else os._exit
        self.spec = dict(spec)
        self.began = float(began)
        self.state_path = Path(state_path) if state_path is not None else None
        self.out_dir = Path(out_dir) if out_dir is not None else None
        self.memory_probe = memory_probe
        self._memory = memory or process_memory
        self.cycles: list[dict] = []
        self.events: list[dict] = []
        self.gc_collections: list[dict] = []
        self.gc_by_phase: dict[str, list[int]] = {}
        self.exit: dict | None = None
        self.phase = "idle"
        self.session_open = False
        self._current: dict | None = None
        self._engine_ref = None
        self._revealed_generation = None
        self._dialogs_shown = 0
        self._dialog_ref = None
        self._popups: list[dict] = []
        self._retained: list = []
        self._swap_log: dict[int, list[int]] = {}
        #: Photo transitions the scenes were handed (start/end) and images the display manager reported fully displayed.
        self._photo: dict[str, list] = {"runs": [], "displayed": []}
        self._swap_hooked: set[int] = set()
        self._cycle_started = 0.0
        #: The stills reader of ``edit=`` cycles (``tools/live_check_stills.py``'s grab: the run's ``--stills`` driver
        #: when one is handed in, else made on first use) and whether the Visualizer owner's activation entry is
        #: observed (``install``).
        self._stills = stills
        self._owner_hooked = False
        self._mode_owner_hooked = False
        self._installed = False
        self._gc_started_ns = 0

    # -- installation ------------------------------------------------------------------------------------------------

    def install(self, *, engine_class=None, policy_class=None, barrier_class=None, scene_class=None,
                manager_class=None, session_module=None, owner_class=None) -> None:
        if owner_class is None:
            try:
                from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner as owner_class
            except Exception:                                  # observation only: the cycle records that it is not observed
                owner_class = None
        if session_module is None:
            from engine import settings_session as session_module
        if scene_class is None:
            from rendering.quick.scene_controller import QuickSceneController as scene_class
        if manager_class is None:
            from engine.display_manager import DisplayManager as manager_class
        if engine_class is None:
            from engine.screensaver_engine import ScreensaverEngine as engine_class
        if policy_class is None:
            from core.performance.gc_policy import RuntimeGCPolicy as policy_class
        if barrier_class is None:
            from engine.runtime_destruction import RuntimeDestructionBarrier as barrier_class
        driver = self
        initialize = engine_class.initialize

        def initialize_and_schedule(engine, *args, **kwargs):
            result = initialize(engine, *args, **kwargs)
            if result and driver._engine_ref is None:
                driver.attach(engine)
            return result

        reveal = engine_class._freeze_revealed_generation

        def recorded_reveal(engine, *args, **kwargs):
            driver._event("reveal_freeze_edge", generation=getattr(engine, "_runtime_generation", None),
                          session_open=driver.session_open, **driver._dialog_state())
            try:
                return reveal(engine, *args, **kwargs)
            finally:
                driver._revealed_generation = getattr(engine, "_runtime_generation", None)

        freeze = policy_class.freeze_stable_generation

        def recorded_freeze(policy, *args, **kwargs):
            result = freeze(policy, *args, **kwargs)
            driver._event("freeze", result=bool(result), session_open=driver.session_open, phase=driver.phase,
                          **driver._dialog_state())
            return result

        thaw = policy_class.thaw_for_runtime_retirement

        def recorded_thaw(policy, *args, **kwargs):
            result = thaw(policy, *args, **kwargs)
            driver._event("thaw", result=bool(result), session_open=driver.session_open, phase=driver.phase)
            return result

        set_run = scene_class.set_transition_run

        def recorded_run(scene, run, *args, **kwargs):
            result = set_run(scene, run, *args, **kwargs)
            try:
                if result:
                    request = getattr(run, "request", None)
                    driver._photo["runs"].append(
                        {"perf_ns": time.perf_counter_ns(), "event": "start" if run is not None else "end",
                         "run_id": int(getattr(run, "run_id", -1)) if run is not None else None,
                         "transition_id": str(getattr(request, "transition_id", "")) if run is not None else None,
                         "duration_ms": int(getattr(request, "duration_ms", 0)) if run is not None else None,
                         "session_open": driver.session_open})
            except Exception:                                  # observation only
                pass
            return result

        displayed = manager_class._on_image_displayed

        def recorded_displayed(manager, screen_index, image_path, *args, **kwargs):
            driver._photo["displayed"].append({"perf_ns": time.perf_counter_ns(), "screen": int(screen_index),
                                               "path": str(image_path), "session_open": driver.session_open})
            return displayed(manager, screen_index, image_path, *args, **kwargs)

        decide = session_module.decide_close

        def recorded_decision(engine, session, *args, **kwargs):
            result = decide(engine, session, *args, **kwargs)
            try:
                rebuild, sources_changed, reasons = result
                if driver._current is not None:
                    driver._current["close_decision"] = {"decision": "rebuild" if rebuild else "keep",
                                                         "sources_changed": bool(sources_changed),
                                                         "reasons": [str(r) for r in reasons][:12]}
            except Exception:                                  # observation only
                pass
            return result

        in_place = getattr(session_module, "_apply_appearance_in_place", None)

        def recorded_in_place(engine, session, *args, **kwargs):
            # ``decide_close`` says "rebuild" for any net change; an appearance-only one is then applied to the kept
            # generation (L2-b). The cycle's decision is what the close DID: keep when this apply succeeded.
            result = in_place(engine, session, *args, **kwargs)
            try:
                decision = (driver._current or {}).get("close_decision")
                if decision is not None:
                    decision["first_decision"] = decision["decision"]
                    decision["applied_in_place"] = result is not None
                    if result is not None:
                        decision["decision"] = "keep"
            except Exception:                                  # observation only
                pass
            return result

        apply_pause = manager_class.apply_pause_state

        def recorded_pause(manager, state, previous, *args, **kwargs):
            # The pause owner's edges as the live generation applies them: a paused edge is the session's park.
            result = apply_pause(manager, state, previous, *args, **kwargs)
            if previous is not None and state.paused != previous.paused:
                driver._note("park_calls", {"parked": bool(state.paused), "result": bool(result)})
            return result

        patches = [(manager_class, "apply_pause_state", recorded_pause)]
        fade_out = getattr(manager_class, "fade_out_for_settings_exit", None)
        fade_out_done = getattr(manager_class, "_on_settings_exit_fade_out_finished", None)
        if callable(fade_out) and callable(fade_out_done):
            # The close fades the old layer (the parked Visualizer's last frame with it) out before the renewal: the
            # resume gate allows that frame until the fade-out's end.
            def recorded_fade_out(manager, *args, **kwargs):
                result = fade_out(manager, *args, **kwargs)
                driver._note("exit_fade_out", {"edge": "start", "result": bool(result)})
                return result

            def recorded_fade_out_done(manager, *args, **kwargs):
                driver._note("exit_fade_out", {"edge": "finished"})
                return fade_out_done(manager, *args, **kwargs)

            patches += [(manager_class, "fade_out_for_settings_exit", recorded_fade_out),
                        (manager_class, "_on_settings_exit_fade_out_finished", recorded_fade_out_done)]
        reveal_start = getattr(manager_class, "_start_settings_exit_reveal", None)
        if callable(reveal_start):
            # The close collection runs between the fade-out's end and this edge, behind the closed gates (A9).
            def recorded_reveal_start(manager, *args, **kwargs):
                if getattr(manager, "_settings_exit_reveal_pending", False):
                    driver._note("exit_reveal", {"edge": "start"})
                return reveal_start(manager, *args, **kwargs)

            patches.append((manager_class, "_start_settings_exit_reveal", recorded_reveal_start))
        if owner_class is not None:
            preset_change = owner_class.request_preset_change

            def recorded_preset_change(owner, *args, **kwargs):
                result = preset_change(owner, *args, **kwargs)
                driver._note("activation_calls", {"layer": "owner", "result": bool(result),
                                                  "mode": str(args[0] if args else kwargs.get("target_mode", ""))})
                return result

            patches.append((owner_class, "request_preset_change", recorded_preset_change))
            self._owner_hooked = True
            mode_change = getattr(owner_class, "request_mode_change", None)
            if callable(mode_change):
                def recorded_mode_change(owner, *args, **kwargs):
                    result = mode_change(owner, *args, **kwargs)
                    driver._note("activation_calls", {"layer": "owner", "kind": "mode", "result": bool(result),
                                                      "mode": str(args[0] if args else kwargs.get("target_mode", ""))})
                    return result

                patches.append((owner_class, "request_mode_change", recorded_mode_change))
                self._mode_owner_hooked = True
        if callable(in_place):
            patches.append((session_module, "_apply_appearance_in_place", recorded_in_place))
        patches += [(session_module, "decide_close", recorded_decision),
                   (scene_class, "set_transition_run", recorded_run),
                   (manager_class, "_on_image_displayed", recorded_displayed),
                   (engine_class, "initialize", initialize_and_schedule),
                   (engine_class, "_freeze_revealed_generation", recorded_reveal),
                   (policy_class, "freeze_stable_generation", recorded_freeze),
                   (policy_class, "thaw_for_runtime_retirement", recorded_thaw)]
        for name in ("collect_retired_generations", "collect_closed_settings_session"):
            original = getattr(policy_class, name, None)
            if original is not None:
                patches.append((policy_class, name, self._recorded_collect(name, original)))
        run_continuation = barrier_class._run_continuation

        def recorded_continuation(barrier, *args, **kwargs):
            if not getattr(barrier, "_live_check_recorded", False):
                barrier._live_check_recorded = True
                driver._barrier(barrier, "complete")
            return run_continuation(barrier, *args, **kwargs)

        on_timeout = barrier_class._on_timeout

        def recorded_timeout(barrier, *args, **kwargs):
            if not barrier._completed:
                barrier._live_check_recorded = True
                driver._barrier(barrier, "timeout")
            return on_timeout(barrier, *args, **kwargs)

        patches += [(barrier_class, "_run_continuation", recorded_continuation),
                    (barrier_class, "_on_timeout", recorded_timeout)]
        for owner, name, value in patches:
            setattr(owner, name, value)
        gc.callbacks.append(self._gc_callback)

    def _dialog_state(self) -> dict:
        """At a GC freeze: can the session's dialog objects still be alive (the dialog's weakref, the engine's flag)?"""
        engine = self._engine()
        return {"dialog_alive": bool(self._dialog_ref is not None and self._dialog_ref() is not None),
                "engine_dialog_active": bool(getattr(engine, "_settings_dialog_active", False))}

    def _note(self, kind: str, entry: dict) -> None:
        """One observed call of the product (park edge, activation request) in the running cycle, with the driver's phase
        at the time (``open`` is the dialog open, ``closing`` and ``settled`` the close). Observation only."""
        if self._current is not None:
            self._current.setdefault(kind, []).append({**entry, "phase": self.phase, "session_open": self.session_open,
                                                       "perf_ns": time.perf_counter_ns()})

    def _recorded_collect(self, name, original):
        driver = self

        def recorded(policy, *args, **kwargs):
            before_phase, driver.phase = driver.phase, name
            started, started_ns = time.perf_counter(), time.perf_counter_ns()
            try:
                return original(policy, *args, **kwargs)
            finally:
                driver.phase = before_phase
                driver._event(name, ms=round((time.perf_counter() - started) * 1000.0, 2), session_open=driver.session_open,
                              perf_ns=started_ns, end_perf_ns=time.perf_counter_ns())
        return recorded

    def _gc_callback(self, phase: str, info: dict) -> None:
        """Leaf-like (no logging, no Qt): one counter and, for a slow collection, one record."""
        if phase == "start":
            self._gc_started_ns = time.perf_counter_ns()
            return
        elapsed = (time.perf_counter_ns() - self._gc_started_ns) / 1e6
        generation = int(info.get("generation", 0))
        counts = self.gc_by_phase.setdefault(self.phase, [0, 0, 0])
        counts[generation] += 1
        if elapsed >= SLOW_GC_MS:
            self.gc_collections.append({"generation": generation, "ms": round(elapsed, 1), "phase": self.phase,
                                        "session_open": self.session_open, "at": self._now(),
                                        "collected": int(info.get("collected", 0)), "perf_ns": time.perf_counter_ns()})

    def _refuse(self, what: str, reason: object) -> None:
        """A window that cannot be placed on the named screen is never shown: the run ends here (exit code 8)."""
        self._event("window_refused", window=what, reason=str(reason))
        print(f"REFUSED: {what}: {reason}", file=sys.stderr, flush=True)
        self._abort(live_check_display_guard.EXIT_REFUSED)

    def _place_before_show(self, widget, what: str) -> None:
        """Decide where ``widget`` appears before its first show: centred on the named screen, whatever the product's
        restored geometry or default placement would do (both route's dialogs, the legacy one has no display window
        to be owned by). Prevention: the window is moved before it exists on any screen, never closed after."""
        try:
            screen = live_check_display_guard.screen_for_display(self.display)
            if screen is None:
                return
            placed = live_check_display_guard.place_on_screen(widget, screen)
            self._event("window_placed", window=what, display=self.display,
                        rect=[placed.x(), placed.y(), placed.width(), placed.height()])
        except live_check_display_guard.DisplayRefused as exc:
            self._refuse(what, exc)

    def install_dialog_patches(self, dialog_class=None, studio_surface_class=None) -> None:
        """Invisible, never focused, on the named screen; the product's show/open/exec path itself is untouched.
        ``StyledPopup.exec`` fails; the Studio (not opened by this driver) is refused."""
        if self._installed:
            return
        self._installed = True
        from PySide6.QtCore import Qt
        from engine import engine_handlers
        from ui.styled_popup import StyledPopup

        if dialog_class is None:
            dialog_class = engine_handlers._settings_dialog_class()
        if studio_surface_class is None:
            from ui.studio.surface import StudioWindowSurface as studio_surface_class
        driver = self
        set_visible = dialog_class.setVisible
        studio_surface_class.show = lambda surface: driver._refuse("Studio window", "the harness opens no Studio")

        def invisible_set_visible(dialog, visible):
            if visible and not dialog.isVisible():
                driver._place_before_show(dialog, "Settings dialog")
                dialog.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
                hwnd = int(dialog.winId())              # the native window exists, not yet shown
                if sys.platform == "win32" and hwnd:
                    import ctypes

                    ctypes.WinDLL("user32").SetWindowRgn(hwnd, ctypes.WinDLL("gdi32").CreateRectRgn(0, 0, 0, 0), False)
            return set_visible(dialog, visible)

        show_event = dialog_class.showEvent

        def recorded_show(dialog, event):
            result = show_event(dialog, event)
            driver._on_dialog_shown(dialog)
            return result

        close_event = dialog_class.closeEvent

        def recorded_close(dialog, event):
            result = close_event(dialog, event)
            if event.isAccepted():
                driver._event("dialog_close_accepted", generation=str(getattr(dialog, "_runtime_generation", None)))
            return result

        dialog_class.setVisible = invisible_set_visible
        dialog_class.showEvent = recorded_show
        dialog_class.closeEvent = recorded_close
        StyledPopup.exec = lambda popup: driver._popup(popup)

    def _popup(self, popup) -> int:
        entry = {"title": str(getattr(popup, "windowTitle", lambda: "")()), "at": self._now()}
        self._popups.append(entry)
        self._event("popup", **entry)
        return 0

    def attach(self, engine) -> None:
        from PySide6.QtCore import QTimer

        self._engine_ref = weakref.ref(engine)
        delay_ms = max(0, int(round((self.began + self.spec["first_s"] - time.monotonic()) * 1000.0)))
        QTimer.singleShot(delay_ms, engine, self._start_cycle)
        self._event("armed", first_s=self.spec["first_s"], cycles=self.spec["cycles"])

    # -- the cycle ---------------------------------------------------------------------------------------------------

    def _engine(self):
        return self._engine_ref() if self._engine_ref is not None else None

    def _idle(self, engine) -> bool:
        state = getattr(engine._get_state(), "name", "")
        return (state == "RUNNING" and self._revealed_generation == getattr(engine, "_runtime_generation", None)
                and getattr(engine, "display_manager", None) is not None
                and not getattr(engine, "_settings_dialog_active", False)
                and getattr(engine, "_pending_runtime_destruction_barrier", None) is None)

    def _later(self, ms: int, callback) -> None:
        from PySide6.QtCore import QTimer

        engine = self._engine()
        if engine is not None:
            QTimer.singleShot(max(0, int(ms)), engine, callback)

    def _start_cycle(self) -> None:
        engine = self._engine()
        if engine is None:
            self._event("engine_gone")
            return
        if len(self.cycles) >= self.spec["cycles"]:
            return
        if not self._idle(engine):
            self._later(250, self._start_cycle)
            return
        self.install_dialog_patches()
        self._apply_variant(engine)
        self._hook_swaps(engine)
        index = len(self.cycles)
        self._cycle_started = time.monotonic()
        record = {"index": index, "fired_at": self._now(), "browsed": [], "requests": 0, "popups": 0}
        self.cycles.append(record)
        self._current = record
        self.phase = "idle"
        if int(self.spec.get("mix", 0)):
            record["recipe"] = dict(MIXED_RECIPES[index])
            if record["recipe"]["name"] == "runtime-edit":
                self._start_runtime_edit(engine, record)
        record["before"] = self._snapshot(engine, f"before{index}")
        record["writes"] = {}
        self._remove_write_observer()

        def observe(keys, _previous=None, *, _record=record, _driver=self):
            _record["writes"].setdefault(_driver.phase, []).extend(sorted(str(k) for k in keys))

        self._write_observer_remove = engine.settings_manager.observe_store_changes(observe)
        record["writes_observed"] = self._write_observer_remove is not None
        if self.memory_probe is not None:
            self.phase = "probe"
            record["before_census"] = self._census(engine, f"{index}:before")
        self.phase = "requested"
        record["request_perf_ns"] = time.perf_counter_ns()
        if int(self.spec.get("control", 0)):
            # No-session control: the same snapshots, census, flushes and wall time per cycle, with no Settings request.
            record["control"] = True
            if self.spec["variant"] == "park":
                engine.pause_owner.set_reason("settings_session", True)
            self._flush()
            self._later(int(self.spec["dwell_ms"]) + 2400, partial(self._control_finish, index))
            return
        from engine import engine_handlers

        engine_handlers.request_settings_requested(engine)
        record["requests"] += 1
        self._flush()
        self._later(int(self.spec["cycle_timeout_s"] * 1000), partial(self._timeout, index))
        self._later(300, partial(self._poll_ready, index, "shown"))

    @staticmethod
    def _start_runtime_edit(engine, record: dict) -> None:
        """Start the real runtime Edit owner; Settings entry, rather than the harness, must cancel it."""
        action = record["runtime_edit"] = {}
        try:
            manager = engine.display_manager
            displays = list(manager.displays)
            if not displays:
                raise RuntimeError("no display for runtime Edit")
            action["started"] = bool(manager._start_quick_custom_layout_session(displays[0]))
            owner = manager._quick_custom_layout_owner
            action["owner"] = _ident(owner)
            action["active_before_request"] = bool(owner is not None and owner.is_active)
        except Exception as exc:
            action["error"] = f"{type(exc).__name__}: {exc}"

    _write_observer_remove = None

    def _control_finish(self, index: int) -> None:
        record = self._current
        if record is None or record["index"] != index:
            return
        engine = self._engine()
        if self.spec["variant"] == "park" and engine is not None:
            engine.pause_owner.set_reason("settings_session", False)
        record["close_called"] = True
        record["open_perf_ns"] = record["close_perf_ns"] = time.perf_counter_ns()
        self._finish_cycle(index)

    _variant_applied = False

    def _apply_variant(self, engine) -> None:
        """Harness-side switches for the memory split; applied once, on the objects the session calls."""
        if self._variant_applied or not self.spec["variant"]:
            return
        self._variant_applied = True
        from engine import settings_session

        if self.spec["variant"] == "dialog":
            settings_session._set_session_pause = lambda _engine, _active: False
        elif self.spec["variant"] == "legacy":
            settings_session.use_session_route = lambda _engine: False

    def _hook_swaps(self, engine) -> None:
        """Count every display window's ``frameSwapped``: Qt's own present counter for the photo background (and
        everything else drawn in that window). Observation only; one slot per window for the run."""
        for row_unit in list(getattr(getattr(engine, "display_manager", None), "displays", ()) or ()):
            try:
                window = row_unit.runtime.window
                screen = int(row_unit.screen_index)
                key = _pointer(window)
                if key is None or key in self._swap_hooked:
                    continue
                self._swap_hooked.add(key)
                log = self._swap_log.setdefault(screen, [])
                window.frameSwapped.connect(lambda _log=log: _log.append(time.perf_counter_ns()))
            except Exception as exc:
                self._event("swap_hook_failed", error=repr(exc))

    def _remove_write_observer(self) -> None:
        remove, self._write_observer_remove = self._write_observer_remove, None
        if remove is not None:
            remove()

    def _timeout(self, index: int) -> None:
        record = self._current
        if record is not None and record["index"] == index and "after" not in record:
            record["timed_out"] = self.phase
            self._event("cycle_timeout", index=index, phase=self.phase)
            self._flush()

    def _poll_ready(self, index: int, stage: str) -> None:
        """Harness-only polling: the shown dialog arrives through ``showEvent``; a missing one is a failure at timeout."""
        record = self._current
        engine = self._engine()
        if record is None or engine is None or record["index"] != index or record.get("timed_out"):
            return
        if stage == "shown" and "dialog" not in record:
            self._later(100, partial(self._poll_ready, index, "shown"))
        elif stage == "closed":
            if self._idle(engine) and record.get("close_called"):
                self._later(int(self.spec["settle_ms"]), partial(self._finish_cycle, index))
            else:
                self._later(100, partial(self._poll_ready, index, "closed"))

    def _on_dialog_shown(self, dialog) -> None:
        engine = self._engine()
        record = self._current
        self._dialogs_shown += 1
        self.session_open = True
        self.phase = "open"
        self._dialog_ref = weakref.ref(dialog)
        if record is None or engine is None or "dialog" in record:
            self._event("dialog_shown_outside_cycle", count=self._dialogs_shown)
            return
        generation = getattr(dialog, "_runtime_generation", None)
        record["dialog"] = {"object": _pointer(dialog), "python": id(dialog), "generation": str(generation),
                            "hwnd": int(dialog.winId()), "modal": bool(dialog.isModal()),
                            "window_modality": int(dialog.windowModality().value),
                            "native": _native_window(int(dialog.winId()))}
        record["open_perf_ns"] = time.perf_counter_ns()
        if "runtime_edit" in record:
            owner = getattr(engine.display_manager, "_quick_custom_layout_owner", None)
            record["runtime_edit"].update(owner_at_open=_ident(owner), active_at_open=(
                bool(owner.is_active) if owner is not None else None))
        if self.memory_probe is not None:
            from engine.runtime_destruction import qobject_descendants

            self.memory_probe.watch_generation(f"dialog:{generation}", [dialog, *qobject_descendants(dialog)], [])
        self._event("dialog_shown", index=record["index"], generation=str(generation))
        self._later(400, partial(self._opened, record["index"]))

    def _opened(self, index: int) -> None:
        record, engine = self._current, self._engine()
        if record is None or engine is None or record["index"] != index:
            return
        record["open"] = self._snapshot(engine, f"open{index}")
        dialog = self._dialog_ref() if self._dialog_ref is not None else None
        if dialog is not None:
            record["z"] = native_z_info(int(dialog.winId()),
                                        [row.get("hwnd") for row in display_identities(engine)])
            record["open"]["windows"] = self._display_enabled_states(engine)
            record["open"]["dialogs_alive"] = self._dialog_instances()
        self._flush()
        self._browse(index, 0)

    @staticmethod
    def _dialog_instances() -> int:
        try:
            from PySide6.QtWidgets import QApplication
            from engine import engine_handlers

            cls = engine_handlers._settings_dialog_class()
            return sum(1 for widget in QApplication.topLevelWidgets() if isinstance(widget, cls))
        except Exception:
            return -1

    @staticmethod
    def _display_enabled_states(engine) -> list:
        return [{"screen": row.get("screen_index"), "native": row.get("native")} for row in display_identities(engine)]

    def _browse(self, index: int, step: int) -> None:
        record, engine = self._current, self._engine()
        dialog = self._dialog_ref() if self._dialog_ref is not None else None
        if record is None or engine is None or dialog is None or record["index"] != index:
            return
        census = bool(int(self.spec.get("census", 0) or 0))
        browse = 1 if census else int(self.spec["browse"])
        if step < browse:
            buttons = list(getattr(dialog, "tab_buttons", ()) or ())
            target = (step + 1) % max(1, len(buttons))
            if census:
                target = (int(self.spec.get("tab_first", 0)) + index) % max(1, len(buttons))
            if buttons:
                buttons[target].click()                   # the real tab button: lazy tab build, ui.* writes, persisted state
                record["browsed"].append(target)
                keys = list(getattr(dialog, "_tab_keys", ()) or ())
                if census and target < len(keys):
                    record["tab_key"] = str(keys[target])
            self._later(250, partial(self._browse, index, step + 1))
            return
        if int(self.spec["reopen"]) and not record.get("reopened"):
            record["reopened"] = True
            before = self._dialog_instances()
            from engine import engine_handlers

            engine_handlers.request_settings_requested(engine)      # the second open: it must re-focus, not rebuild
            record["requests"] += 1
            record["reopen_before_instances"] = before
            self._later(500, partial(self._after_reopen, index))
            return
        self._after_browse(index)

    def _after_reopen(self, index: int) -> None:
        record = self._current
        if record is None or record["index"] != index:
            return
        record["reopen_after_instances"] = self._dialog_instances()
        dialog = self._dialog_ref() if self._dialog_ref is not None else None
        record["reopen_same_dialog"] = bool(dialog is not None and _pointer(dialog) == record["dialog"]["object"])
        self._after_browse(index)

    def _after_browse(self, index: int) -> None:
        record, engine = self._current, self._engine()
        if record is None or engine is None or record["index"] != index:
            return
        self._negative_inject(engine, record)
        dwell = int(self.spec["dwell_ms"])
        hold = int(self.spec.get("hold_ms", 0) or 0)
        if hold > 0 and index == int(self.spec.get("hold_cycle", 1)):
            dwell = hold
            record["hold_ms"] = hold
        names = parse_edit_names(record.get("recipe", self.spec).get("edit", ""))
        if names:
            self._begin_edits(index, names, dwell)
            return
        if int(self.spec.get("exit", 0) or 0) and index == int(self.spec["cycles"]) - 1:
            self._later(dwell, partial(self._exit_without_sources, index))
            return
        self._later(dwell, partial(self._close, index))

    # -- edits during the open session (tools/live_check_settings_edits.py) ---------------------------------------------

    def _begin_edits(self, index: int, names: list[str], dwell: int) -> None:
        """The cycle's edit script: every named edit written through the manager's normal path on the GUI thread (the
        store's observer posts ONE drain for them), then, after ``drain_ms`` (``_later``: the queued drain has run by
        then), the session's own bookkeeping is read."""
        record, engine = self._current, self._engine()
        if record is None or engine is None or record["index"] != index:
            return
        edits = {"names": list(names), "made": [], "stills": {}, "activation_observed": self._owner_hooked,
                 "mode_activation_observed": self._mode_owner_hooked}
        record["edits"] = edits
        for name in names:
            if name == "modepill":
                dialog = self._dialog_ref() if self._dialog_ref is not None else None
                edits["made"].append(make_pill_edit(dialog, engine.settings_manager, self.spec.get("pill", "")))
            elif name != "revert":
                edits["made"].append(make_edit(name, engine.settings_manager))
        self._event("edits_made", index=index, names=names)
        self._later(int(self.spec["drain_ms"]), partial(self._edits_drained, index, dwell))

    def _edits_drained(self, index: int, dwell: int) -> None:
        record, engine = self._current, self._engine()
        if record is None or engine is None or record["index"] != index:
            return
        edits = record["edits"]
        edits["after_drain"] = session_view(engine)
        self._still(engine, record, "open")
        if "revert" in edits["names"]:
            edits["revert"] = revert_edit(engine)            # the product's revert for the open session
            self._event("edit_revert", index=index, **{k: v for k, v in edits["revert"].items() if k != "name"})
            self._later(int(self.spec["drain_ms"]), partial(self._edits_reverted, index, dwell))
            return
        self._flush()
        self._later(dwell, partial(self._close, index))

    def _edits_reverted(self, index: int, dwell: int) -> None:
        record, engine = self._current, self._engine()
        if record is None or engine is None or record["index"] != index:
            return
        record["edits"]["after_revert"] = session_view(engine)
        self._still(engine, record, "reverted")
        self._flush()
        self._later(dwell, partial(self._close, index))

    _STILL_SLOTS = {"open": 1, "reverted": 2, "after": 3}

    def _still(self, engine, record: dict, label: str) -> None:
        """One read-back of the shown display (``tools/live_check_stills.py``'s render-thread grab, the one the live check's
        ``--stills`` uses) taken now; saved at the runner's exit as ``stills/still_<at>s_0.png`` (``at`` = 1000 x
        (cycle + 1) + 1 open, 2 reverted, 3 after the close). ``still=0`` takes none."""
        if not int(self.spec.get("still", 1) or 0) or "edits" not in record:
            return
        at = float(1000 * (record["index"] + 1) + self._STILL_SLOTS[label])
        entry = {"at": at, "file": f"stills/still_{at:g}s_0.png", "requested_perf_ns": time.perf_counter_ns()}
        record["edits"]["stills"][label] = entry
        try:
            stills = self._stills_driver(engine)
            window = stills._window(engine)
            if window is None:
                entry["error"] = "no live Quick display window to read back"
            else:
                stills.grab(window, at, 0)
        except Exception as exc:
            entry["error"] = repr(exc)

    def _stills_driver(self, engine):
        """The run's stills driver (``--stills``'s, handed in, so one ``stills.json`` lists both; a second driver on the
        same folder overwrote it), else one of the session's own."""
        if self._stills is None:               # the run's own is attached and revealed by its install
            from tools.live_check_stills import StillsDriver

            out = self.out_dir or (self.state_path.parent if self.state_path is not None else Path("."))
            stills = StillsDriver([], began=self.began, out_dir=out, frames=1, gap_ms=0)
            stills._engine_ref = weakref.ref(engine)
            stills._revealed = True
            stills._live_defaults()
            self._stills = stills
        return self._stills

    def _exit_without_sources(self, index: int) -> None:
        """The popup's "Exit" branch on the real dialog: ``_on_exit_without_sources`` hands off to the product's session
        exit hook (``engine.settings_session.request_terminal_exit``). The process is expected to end after this."""
        record = self._current
        dialog = self._dialog_ref() if self._dialog_ref is not None else None
        if record is None or dialog is None or record["index"] != index:
            return
        record["exit_called"] = {"perf_ns": time.perf_counter_ns(), "wall": time.time(), "at": self._now(),
                                 "session_exit_hook": callable(getattr(dialog, "_session_exit_hook", None))}
        self._event("exit_without_sources_called", index=index)
        self._flush()
        dialog._on_exit_without_sources()

    def _negative_inject(self, engine, record) -> None:
        kind = self.spec["negative"]
        if not kind:
            return
        record["negative"] = kind
        if kind == "rebuild":
            manager = engine.settings_manager
            key = "display.sharpen_downscale"
            manager.set(key, not bool(manager.get(key)))
            manager.flush(timeout=5.0)
        elif kind == "unpark":
            # The Visualizer is un-parked while the dialog is open: an unparked run must show its work and GPU time
            # moving, and the park gate must catch it.
            engine.pause_owner.set_reason("settings_session", False)
        elif kind == "freeze":
            policy = getattr(engine, "_gc_policy", None)
            if policy is not None:
                policy.thaw_for_runtime_retirement()
                policy.freeze_stable_generation()
        elif kind == "collect":
            was_frozen = gc.get_freeze_count() > 0
            gc.unfreeze()
            gc.collect()
            if was_frozen:
                gc.freeze()

    def _close(self, index: int) -> None:
        record, engine = self._current, self._engine()
        dialog = self._dialog_ref() if self._dialog_ref is not None else None
        if record is None or engine is None or record["index"] != index:
            return
        if dialog is None:
            record["close_failed"] = "dialog gone before the close"
            self._flush()
            return
        record["close_called"] = True
        record["close_perf_ns"] = time.perf_counter_ns()
        record["dialog_at_close"] = str(getattr(dialog, "_runtime_generation", None))
        self.phase = "closing"
        self._event("close_called", index=index)
        if self.spec["negative"] == "retain":
            self._retained.append(dialog)
        self._later(100, partial(self._poll_ready, index, "closed"))
        dialog.close()                                    # the real closeEvent, as the title bar's close button
        self._flush()

    def _finish_cycle(self, index: int) -> None:
        record, engine = self._current, self._engine()
        if record is None or engine is None or record["index"] != index:
            return
        self.session_open = False
        self._remove_write_observer()
        self.phase = "settled"
        record["settled_perf_ns"] = time.perf_counter_ns()
        self._still(engine, record, "after")
        record["after"] = self._snapshot(engine, f"after{index}", dialog_generation=record.get("dialog_at_close"))
        record["after"]["dialog_ref_alive"] = bool(self._dialog_ref is not None and self._dialog_ref() is not None)
        record["after"]["dialogs_alive"] = self._dialog_instances()
        if self.memory_probe is not None:
            self.phase = "probe"
            record["census"] = self._census(engine, f"{index}:after")
        self._growth_hook(index, record)
        record["completed"] = True
        record["total_ms"] = round((time.monotonic() - self._cycle_started) * 1000.0, 1)
        self._current = None
        self.phase = "idle"
        self._event("cycle_complete", index=index)
        self._flush()
        if len(self.cycles) < self.spec["cycles"]:
            self._later(250, self._start_cycle)
        else:
            self._event("all_cycles_complete")

    _growth_ids = None

    def _growth_hook(self, index: int, record: dict) -> None:
        """Diagnostic (``grow=A``): the ids of every tracked object after cycle A, then at cycle A+4 a grouping of the
        survivors that are new since, with what the weakrefs point at and who refers to a sample. Harness only."""
        if self.spec.get("maps") and index in (3, 23) and self.state_path is not None:
            import os
            from tools import win_memory_map

            snap = win_memory_map.snapshot(os.getpid())
            (self.state_path.parent / f"memory_map_{index}_after.json").write_text(json.dumps(snap), encoding="utf-8")
        start = int(self.spec.get("grow", 0) or 0)
        if not start:
            return
        if index == start:
            gc.collect()
            objs = gc.get_objects()
            self._growth_ids = ({id(o) for o in objs}, self._growth_groups(objs, {}, None))
            del objs
            return
        if index != start + 4 or self._growth_ids is None:
            return
        gc.collect()
        old, old_groups = self._growth_ids
        samples = {}
        current = gc.get_objects()
        groups = self._growth_groups(current, samples, old)
        new_count = sum(1 for o in current if id(o) not in old)
        del current
        net = {k: groups.get(k, 0) - old_groups.get(k, 0) for k in set(groups) | set(old_groups)}
        top = sorted(net.items(), key=lambda kv: -kv[1])[:40]
        report = {"new_ids": new_count, "net_growth_by_group": top, "referrers": {}}
        for key, _count in top[:14]:
            rows = []
            for obj in samples.get(key, [])[:1]:
                for ref in gc.get_referrers(obj)[:8]:
                    if isinstance(ref, list) and any(ref is v for vs in samples.values() for v in (vs,)):
                        continue
                    rows.append(f"{type(ref).__qualname__}:{repr(ref)[:160]}")
                    if not isinstance(ref, (list, dict)) or isinstance(ref, dict) and len(ref) < 3:
                        for up in gc.get_referrers(ref)[:6]:
                            if up is rows or up is samples or up is report:
                                continue
                            rows.append(f"   ^ {type(up).__qualname__}:{repr(up)[:200]}")
            report["referrers"][key] = rows
        record["growth_report"] = report
        self._growth_ids = None

    @staticmethod
    def _growth_groups(objs, samples: dict, old) -> dict:
        groups: dict = {}
        for obj in objs:
            kind = type(obj).__name__
            detail = ""
            try:
                if isinstance(obj, weakref.ReferenceType):
                    target = obj()
                    detail = type(target).__qualname__ if target is not None else "dead"
                    cb = getattr(obj, "__callback__", None)
                    if cb is not None:
                        detail += f" cb={getattr(cb, '__qualname__', type(cb).__name__)}"
                elif isinstance(obj, tuple):
                    detail = ",".join(type(x).__name__ for x in obj[:4])
                elif isinstance(obj, dict):
                    detail = ",".join(str(k)[:20] for k in list(obj)[:4])
                elif isinstance(obj, (list, set)):
                    detail = type(obj).__name__ + str(len(obj))
                else:
                    detail = type(obj).__module__
            except Exception as exc:
                detail = f"err {exc!r}"[:40]
            key = f"{kind}:{detail}"
            groups[key] = groups.get(key, 0) + 1
            if old is not None and id(obj) not in old and len(samples.get(key, ())) < 1:
                samples.setdefault(key, []).append(obj)
        return groups

    def _census(self, engine, label: str) -> dict:
        row = self.memory_probe.observe(engine, index=label, memory=self._memory)
        return {key: row[key] for key in ("tracked", "qt", "native_qt", "gl", "os", "retired_survivors", "memory",
                                          "probe_ms", "delta") if key in row}

    def _snapshot(self, engine, label: str, *, dialog_generation=None) -> dict:
        self_phase = self.phase
        started = time.perf_counter()
        snap = {"label": label, "at": self._now(), "wall": time.time(), "perf_ns": time.perf_counter_ns(),
                "displays": display_identities(engine), "process": process_identities(engine),
                "counters": counters(engine), "memory": self._memory(),
                "ownership": ownership(engine, dialog_generation), "gc": gc_record(engine),
                "windows_total": self._window_count(), "z": self._foreground(engine)}
        snap["gc"]["own"] = self._own_retention()
        snap["snapshot_ms"] = round((time.perf_counter() - started) * 1000.0, 1)
        self.phase = self_phase
        return snap

    def _own_retention(self) -> int | None:
        """The collector objects this driver's and its probe's records hold (they grow by a record per exit)."""
        from tools.live_check_settings_roundtrip import own_retention

        roots = [self.cycles, self.events, self.gc_collections, self.gc_by_phase]
        if self.memory_probe is not None and hasattr(self.memory_probe, "own_roots"):
            roots.extend(self.memory_probe.own_roots())
        try:
            return own_retention(*roots)
        except RuntimeError:          # a record changed size under the walk: no figure rather than a wrong one
            return None

    @staticmethod
    def _foreground(engine) -> dict:
        try:
            import ctypes

            user32 = ctypes.WinDLL("user32")
            user32.GetForegroundWindow.restype = ctypes.c_void_p
            hwnds = {int(row.get("hwnd") or 0): f"display:{row.get('screen_index')}" for row in display_identities(engine)}
            fg = int(user32.GetForegroundWindow() or 0)
            return {"foreground": fg, "foreground_is": hwnds.get(fg, "other" if fg else "none")}
        except Exception:
            return {}

    @staticmethod
    def _window_count() -> dict:
        try:
            from PySide6.QtGui import QGuiApplication
            from PySide6.QtWidgets import QApplication

            return {"gui_windows": len(QGuiApplication.allWindows()), "top_level_widgets": len(QApplication.topLevelWidgets()),
                    "all_widgets": len(QApplication.allWidgets())}
        except Exception:
            return {}

    def _barrier(self, barrier, outcome: str) -> None:
        created = getattr(barrier, "_created_ts", None)
        entry = {"outcome": outcome, "reason": str(getattr(barrier, "reason", "")),
                 "retiring_generation": str(getattr(barrier, "retiring_generation", "")),
                 "elapsed_ms": round((time.monotonic() - created) * 1000.0, 1) if created is not None else None,
                 "session_open": self.session_open}
        if self._current is not None:
            self._current.setdefault("barriers", []).append(entry)
        self._event("barrier", **entry)

    # -- state -------------------------------------------------------------------------------------------------------

    def _now(self) -> float:
        return round(time.monotonic() - self.began, 3)

    def _event(self, name: str, **fields) -> None:
        self.events.append({"event": name, "at": self._now(), "wall": time.time(), **fields})
        self._flush()

    def finish(self) -> None:
        self.exit = {"at": self._now(), "wall": time.time()}
        if self._stills is not None:
            self._stills.finish()               # the encodes still pending are waited for; their records are state()'s
        self._flush()

    def state(self) -> dict:
        return {"spec": self.spec, "cycles": self.cycles, "events": self.events, "gc_slow_collections": self.gc_collections,
                "gc_collections_by_phase": self.gc_by_phase, "popups": self._popups, "exit": self.exit,
                "dialogs_shown": self._dialogs_shown, "window_swaps": self._swap_log, "photo": self._photo,
                "stills": list(self._stills.stills) if self._stills is not None else []}

    def _flush(self) -> None:
        if self.state_path is not None:
            self.state_path.write_text(json.dumps(self.state(), indent=1, default=str), encoding="utf-8")


# -- parent side -------------------------------------------------------------------------------------------------------

#: What the Settings exit's gentle partial rebuild replaces at every kept close (operator, 6 Dec): the Visualizer owner
#: and what it owns (its controller, its engine-worker link, the worker process it may start again). The compositor,
#: the windows, the scene and the presenter stay; the families inside the presenter are renewed too.
RENEWED_DISPLAY_KEYS = frozenset({"visualizer_owner", "runtime_controller", "engine_worker_link"})
RENEWED_PROCESS_KEYS = frozenset({"engine_worker_retirements", "child_processes"})
_DISPLAY_KEYS = ("screen_index", "unit", "runtime", "window", "hwnd", "window_object", "scene_controller", "presenter",
                 "visualizer_owner", "runtime_controller", "engine_worker_link")
_PROCESS_KEYS = ("engine", "settings_manager", "application_services", "display_manager", "gc_policy", "beat_engine",
                 "audio_capture_owner", "engine_worker_retirements")


def _display_key(row: dict, *, renewal: bool = False) -> tuple:
    """What identifies one display's owners; two snapshots with equal keys saw the same objects. ``renewal``: only the
    owners a kept close keeps (not ``RENEWED_DISPLAY_KEYS``)."""
    keys = tuple(key for key in _DISPLAY_KEYS if not (renewal and key in RENEWED_DISPLAY_KEYS))
    return tuple(row.get(key) for key in keys) + (tuple(row.get("background_items") or ()),)


def _process_key(process: dict, *, renewal: bool = False) -> tuple:
    keys = tuple(key for key in _PROCESS_KEYS if not (renewal and key in RENEWED_PROCESS_KEYS))
    children = () if renewal else (tuple(map(tuple, process.get("child_processes") or ())),)
    return tuple(process.get(key) for key in keys) + children


def visualizer_renewed(a: dict, b: dict) -> tuple[bool, list[str]]:
    """Across a kept close: every Visualizer owner before it was replaced (the renewal, never a warm resume), one is
    still admitted, and the process's children did not accumulate (an engine worker started again replaces its
    predecessor)."""
    differences = []
    before = {row.get("screen_index"): row.get("visualizer_owner") for row in a.get("displays", ())
              if row.get("visualizer_owner")}
    after = {row.get("screen_index"): row.get("visualizer_owner") for row in b.get("displays", ())
             if row.get("visualizer_owner")}
    differences += [f"display {screen}: the Visualizer owner was kept through the close"
                    for screen, owner in before.items() if after.get(screen) == owner]
    if before and not after:
        differences.append("no Visualizer owner after the close")
    count_a = len(a.get("process", {}).get("child_processes") or ())
    count_b = len(b.get("process", {}).get("child_processes") or ())
    if count_b > count_a:
        differences.append(f"child processes {count_a} -> {count_b}")
    return not differences, differences


def identities_equal(a: dict, b: dict, *, renewal: bool = False) -> tuple[bool, list[str]]:
    """Whether two snapshots saw the same displays, windows and owners; the differing parts when not. ``renewal``
    compares only what a kept close keeps (``visualizer_renewed`` judges the rest)."""
    differences = []
    rows_a = {row.get("screen_index"): _display_key(row, renewal=renewal) for row in a.get("displays", ())}
    rows_b = {row.get("screen_index"): _display_key(row, renewal=renewal) for row in b.get("displays", ())}
    if not rows_a or not rows_b:
        differences.append("display windows: none present" if not rows_a and not rows_b
                           else f"display windows: {len(rows_a)} then {len(rows_b)}")
    for screen in sorted(set(rows_a) | set(rows_b), key=str):
        if rows_a.get(screen) != rows_b.get(screen):
            differences.append(f"display {screen}: window/owner identities differ")
    if _process_key(a["process"], renewal=renewal) != _process_key(b["process"], renewal=renewal):
        for key in (*_PROCESS_KEYS, "child_processes"):
            if renewal and key in RENEWED_PROCESS_KEYS:
                continue
            if a["process"].get(key) != b["process"].get(key):
                differences.append(f"process owner {key} differs")
    counters_a, counters_b = a["counters"], b["counters"]
    for key in ("engine_runtime_generation", "manager_runtime_generation"):
        if counters_a.get(key) != counters_b.get(key):
            differences.append(f"{key} {counters_a.get(key)} -> {counters_b.get(key)}")
    return not differences, differences


def _slope(values: list[float]) -> float:
    if len(values) < 3:
        return 0.0
    xs = list(range(len(values)))
    mean_x, mean_y = statistics.fmean(xs), statistics.fmean(values)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values)) / denominator if denominator else 0.0


def _memory_gate(rows, a1: dict) -> tuple[str, float, float]:
    """A1's per-exit memory bound over the warm cycles: (what grows, MB per cycle, limit). The default heap's allocated
    bytes when every row has them, else private bytes. Each exit's heap reading is the lower of its after-close
    reading and the next request's before-reading: a photo decode in flight at one instant swings either by tens of
    MB (census7, idle), and the level between exits is what a leak raises."""
    warm = [r for r in rows if r["private_mb"][1] is not None][WARMUP_CYCLES:]
    heap = [(r.get("heap_allocated_mb") or (None, None))[1] for r in warm]
    if warm and all(value is not None for value in heap):
        following = [(r.get("heap_allocated_mb") or (None, None))[0] for r in warm[1:]] + [None]
        resting = [min(value, nxt) if nxt is not None else value for value, nxt in zip(heap, following)]
        slope = round(_slope(resting), 3)
        a1["heap_allocated_slope_mb_per_cycle"] = slope
        a1["heap_allocated_resting_mb"] = resting
        a1["heap_free_mb_after"] = [(r.get("heap_free_mb") or (None, None))[1] for r in warm]
        return "the default heap's allocated bytes grow", slope, HEAP_ALLOCATED_SLOPE_LIMIT_MB
    return "private memory grows", round(_slope([r["private_mb"][1] for r in warm]), 3), PRIVATE_SLOPE_LIMIT_MB


def analyse_settings_session(state: dict | None, *, spec: dict, returncode: int | None,
                             trace_events: list | None = None, samples: list | None = None,
                             exit_evidence: dict | None = None, trace_records: list | None = None,
                             loop_s: float = 0.0) -> dict:
    """Per-cycle figures, gate verdicts and the run's failures (any failure fails the live check). With ``resume=`` in the
    spec the resume gate (``tools/live_check_resume.py``) is added from ``trace_records`` (six-field trace records) and
    ``loop_s`` (the recording's loop length on the engine worker, 0 when nothing loops)."""
    result = _analyse_cycles(state, spec=spec, returncode=returncode, trace_events=trace_events, samples=samples,
                             exit_evidence=exit_evidence)
    if float(spec.get("resume_s", 0) or 0) > 0:
        from tools.live_check_resume import attach_resume

        attach_resume(result, state, spec, trace_records, samples, loop_s)
    return result


def _analyse_cycles(state: dict | None, *, spec: dict, returncode: int | None,
                    trace_events: list | None = None, samples: list | None = None,
                    exit_evidence: dict | None = None) -> dict:
    failures: list[str] = []
    expect = spec.get("expect", "preserved")
    if returncode not in (0, None):
        failures.append(f"the saver process exited with code {returncode}")
    if state is None:
        failures.append("the runner left no settings_session.json (it never armed the cycles)")
        return {"cycles": [], "gates": {}, "failures": failures}
    if int(spec.get("exit", 0) or 0):
        return _analyse_exit(state, spec, returncode, exit_evidence, failures)
    cycles = state.get("cycles", [])
    completed = [c for c in cycles if c.get("completed")]
    if len(completed) < int(spec["cycles"]):
        stuck = [c for c in cycles if not c.get("completed")]
        reason = (f"cycle {stuck[-1]['index']} stopped in phase {stuck[-1].get('timed_out', '?')}" if stuck
                  else "the runner ended before the cycle started")
        failures.append(f"only {len(completed)} of {spec['cycles']} cycles completed ({reason})")
    for popup in state.get("popups", []):
        failures.append(f"a popup was raised ({popup['title']!r})")
    barrier_timeouts = [e for e in state.get("events", []) if e["event"] == "barrier" and e.get("outcome") == "timeout"]
    failures += [f"barrier timeout reason={e['reason']} generation={e['retiring_generation']}" for e in barrier_timeouts]
    if int(spec.get("mix", 0)):
        return _analyse_mixed(state, spec, completed, trace_events, samples, failures)
    if expect in EDIT_EXPECTS:
        return analyse_edit_session(state, spec, completed, trace_events, samples, failures)
    rows, a1, a9 = [], {"failures": []}, {"failures": []}
    changed_cycles = 0
    for cycle in completed:
        before, after = cycle["before"], cycle["after"]
        opened = cycle.get("open")
        same_after, diff_after = identities_equal(before, after, renewal=True)     # the exit renews the presentation
        renewed, diff_renewed = visualizer_renewed(before, after)
        same_open, diff_open = (identities_equal(before, opened) if opened else (False, ["no open snapshot"]))
        marker_equal = before["counters"].get("store_change_marker") == after["counters"].get("store_change_marker")
        changed_cycles += 0 if same_after and same_open else 1
        dialog = cycle.get("dialog", {})
        row = {"index": cycle["index"], "identities_equal_after": same_after, "identities_equal_open": same_open,
               "differences_after": diff_after[:6], "differences_open": diff_open[:6],
               "visualizer_renewed": renewed, "renewal_differences": diff_renewed[:6],
               "store_marker": (before["counters"].get("store_change_marker"), after["counters"].get("store_change_marker")),
               "store_marker_unchanged": marker_equal, "writes": cycle.get("writes", {}),
               "writes_observed": cycle.get("writes_observed", False),
               "runtime_writes": _runtime_writes(cycle.get("writes", {})), "total_ms": cycle.get("total_ms"),
               "generation": (before["counters"].get("engine_runtime_generation"),
                              after["counters"].get("engine_runtime_generation")),
               "dialog_generation": dialog.get("generation"), "dialog_modal": dialog.get("modal"),
               "dialog_native": dialog.get("native"),
               "private_mb": (before["memory"].get("private_mb"), after["memory"].get("private_mb")),
               "rss_mb": (before["memory"].get("rss_mb"), after["memory"].get("rss_mb")),
               "heap_allocated_mb": (before["memory"].get("heap_allocated_mb"), after["memory"].get("heap_allocated_mb")),
               "heap_free_mb": (before["memory"].get("heap_free_mb"), after["memory"].get("heap_free_mb")),
               "tracked": (before["gc"]["tracked"], after["gc"]["tracked"]),
               "frozen": (before["gc"]["frozen"], after["gc"]["frozen"]),
               "census_own": (before["gc"].get("own"), after["gc"].get("own")),
               "gen2_collections": after["gc"]["collections"][2] - before["gc"]["collections"][2],
               "windows": (before.get("windows_total"), after.get("windows_total")),
               "barriers": [(b["reason"], b["outcome"], b["elapsed_ms"]) for b in cycle.get("barriers", [])],
               "close_decision": cycle.get("close_decision"), "tab_key": cycle.get("tab_key"),
               "browsed": cycle.get("browsed")}
        if opened:
            row["dialogs_alive_open"] = opened.get("dialogs_alive")
            row["displays_enabled_open"] = [w.get("native", {}).get("enabled") for w in opened.get("windows", [])]
        if "reopen_before_instances" in cycle:
            row["reopen"] = {"instances": (cycle["reopen_before_instances"], cycle.get("reopen_after_instances")),
                             "same_dialog": cycle.get("reopen_same_dialog")}
        rows.append(row)
    memory_private = [r["private_mb"][1] for r in rows if r["private_mb"][1] is not None][WARMUP_CYCLES:]
    slope = round(_slope(memory_private), 3)
    gates = {"A1": {"cycles": len(rows), "identities_changed_cycles": changed_cycles,
                    "private_slope_mb_per_cycle": slope, "private_mb_first_last": (
                        (memory_private[0], memory_private[-1]) if memory_private else None)},
             "A9": {}}
    gates["browse_census"] = [{"index": r["index"], "tab_key": r["tab_key"], "browsed": r["browsed"],
                               "writes": r["writes"], "close": r["close_decision"]} for r in rows]
    if expect == "preserved":
        _gate_preserved(completed, rows, spec, state, a1, a9, _memory_gate(rows, gates["A1"]), trace_events, samples,
                        gates)
    else:
        _gate_full_stop(completed, rows, a1, changed_cycles)
    negative = spec.get("negative", "")
    verdicts = {"A1": not a1["failures"], "A9": not a9["failures"]}
    gates["A1"]["failures"], gates["A9"]["failures"] = a1["failures"], a9["failures"]
    gates["verdicts"] = verdicts
    if negative:
        failed = [name for name, ok in verdicts.items() if not ok]
        gates["negative_control"] = {"injected": negative, "gate_failed": failed,
                                     "detected": bool(failed)}
        if not failed:
            failures.append(f"negative control {negative!r} was injected and no gate failed (the gate cannot fail)")
    else:
        failures += a1["failures"] + a9["failures"]
    slow = state.get("gc_slow_collections", [])
    return {"cycles": rows, "gates": gates, "failures": failures, "expect": expect,
            "gc": {"slow_collections": slow, "by_phase": state.get("gc_collections_by_phase"),
                   "events": [e for e in state.get("events", []) if e["event"] in
                              ("freeze", "thaw", "reveal_freeze_edge", "collect_retired_generations",
                               "collect_closed_settings_session")]}}


def _mixed_resources(cycle: dict) -> dict:
    """Existing snapshot/census fields only. None means unmeasured, never zero objects or zero GPU memory."""
    after, census = cycle["after"], cycle.get("census") or {}
    native, os_counts, gl = (census.get(key) or {} for key in ("native_qt", "os", "gl"))
    process = after.get("process") or {}
    return {"private_mb": after.get("memory", {}).get("private_mb"), "threads": os_counts.get("threads"),
            "qobjects": native.get("app_tree_qobjects"), "timers": native.get("children_by_class", {}).get("QTimer"),
            "windows": native.get("windows"), "gl_known_bytes": gl.get("gl_known_bytes"),
            "gl_unknown_resources": gl.get("gl_unknown_resources"),
            "gpu_total_bytes": None, "beat_engine_instances": None, "capture_instances": None,
            "beat_engine_owner": process.get("beat_engine"), "capture_owner": process.get("audio_capture_owner"),
            "display_roots": len(after["displays"]) if "displays" in after else None,
            "tracked": after.get("gc", {}).get("tracked"), "frozen": after.get("gc", {}).get("frozen"),
            "tracked_plus_frozen": (after["gc"]["tracked"] + after["gc"]["frozen"]
                                    if {"tracked", "frozen"} <= after.get("gc", {}).keys() else None),
            "freeze_duration_ms": after.get("gc", {}).get("freeze_duration_ms")}


def _analyse_mixed(state, spec, completed, trace_events, samples, failures) -> dict:
    # Reuse the row builder and all the existing lifecycle/GC/pacing limits. The full-stop verdict itself is irrelevant
    # here: each declared recipe below chooses its keep or rebuild judgement.
    base = _analyse_cycles(state, spec={**spec, "mix": 0, "expect": "full-stop"}, returncode=0)
    rows = base["cycles"]
    a1, a9 = {"failures": []}, {"failures": []}
    values = [r["private_mb"][1] for r in rows if r["private_mb"][1] is not None][WARMUP_CYCLES:]
    gates = {"A1": {"private_slope_mb_per_cycle": round(_slope(values), 3)}, "A9": {}}
    kept_private = [row["private_mb"][1] for cycle, row in zip(completed, rows)
                    if row["index"] > 0 and row["private_mb"][1] is not None
                    and cycle.get("close_decision", {}).get("decision") == "keep"]
    gates["A1"]["private_diagnostics"] = {
        "all_after_warm_mb": values, "kept_after_warm_mb": kept_private,
        "kept_slope_mb_per_cycle": round(_slope(kept_private), 3),
        "scope": "diagnostic only; does not replace the whole-run growth gate or prove recovery released its memory"}
    _gate_preserved(completed, rows, spec, state, a1, a9, _memory_gate(rows, gates["A1"]), trace_events, samples,
                    gates)
    recipe_results = []
    trend = []
    warmed = _mixed_resources(completed[0]) if completed and completed[0]["index"] == 0 else None
    for cycle, row in zip(completed, rows):
        index = cycle["index"]
        expected = MIXED_RECIPES[index] if 0 <= index < len(MIXED_RECIPES) else None
        recipe = cycle.get("recipe")
        if expected is None or recipe != expected:
            failures.append(f"cycle {index}: missing or wrong mixed recipe {recipe!r}, expected {expected!r}")
            continue
        row["recipe"] = recipe["name"]
        if recipe["edit"]:
            result = analyse_edit_session(state, {**spec, **recipe}, [cycle], trace_events, samples, [])
            if (cycle.get("edits") or {}).get("names") != parse_edit_names(recipe["edit"]):
                result["failures"].append(f"cycle {index}: recipe edit script was not recorded exactly")
        else:
            result = {"gates": {"identities_preserved": row["identities_equal_after"]}, "failures": []}
            if cycle.get("edits"):
                result["failures"].append(f"cycle {index}: no-change recipe unexpectedly recorded edits")
        if recipe["name"] == "runtime-edit":
            action = cycle.get("runtime_edit") or {}
            if (action.get("error") or action.get("started") is not True
                    or action.get("active_before_request") is not True or action.get("active_at_open") is not False
                    or action.get("owner") is None or action.get("owner_at_open") != action.get("owner")):
                result["failures"].append(f"cycle {index}: runtime Edit start/cancel was not proven {action}")
            result["runtime_edit"] = action
        if recipe["name"].startswith("capability-"):
            made = (cycle.get("edits") or {}).get("made") or []
            wanted = recipe["name"] == "capability-on"
            if not made or made[0].get("new") is not wanted or made[0].get("old") is not (not wanted):
                result["failures"].append(f"cycle {index}: capability recipe did not toggle to {wanted}")
        if recipe["expect"] == "rebuild":
            result["identity_negative_control"] = {"identities_preserved": row["identities_equal_after"],
                                                   "detected": not row["identities_equal_after"]}
        failures.extend(result["failures"])
        recipe_results.append({"index": index, "recipe": recipe["name"], **result})
        resources = _mixed_resources(cycle)
        delta = {key: value - warmed[key] if warmed is not None and isinstance(value, (int, float))
                 and isinstance(warmed.get(key), (int, float)) else None for key, value in resources.items()}
        # Owner addresses and duration are evidence, not quantities whose numeric difference describes growth.
        for key in ("beat_engine_owner", "capture_owner", "freeze_duration_ms"):
            delta.pop(key, None)
        trend.append({"index": index, "recipe": recipe["name"], "after": resources, "delta_from_warm": delta,
                      "missing": [key for key, value in resources.items() if value is None],
                      "instance_count_status": "not_proven", "total_gpu_memory_status": "not_proven"})
        if recipe["expect"] != "rebuild" and index > 0 and warmed is not None:
            tracked = delta.get("tracked")
            if tracked is not None and tracked > TRACKED_RETURN_TOLERANCE:
                a9["failures"].append(f"cycle {index}: unfrozen tracked count is {tracked} above this run's warm "
                                      f"baseline (tolerance {TRACKED_RETURN_TOLERANCE})")
    failures += a1["failures"] + a9["failures"]
    gates.update(recipes=recipe_results, resources={"baseline": "after warm-nochange in this run", "warmed": warmed,
                                                   "cycles": trend,
                  "limits": "existing private slope, Qt/timer growth and tracked-return gates; GL/thread counts recorded",
                  "count_limitations": "canonical owner identities do not count all instances; tracked GL bytes are not total GPU memory"})
    gates["A1"]["failures"], gates["A9"]["failures"] = a1["failures"], a9["failures"]
    return {"expect": "mixed", "cycles": rows, "gates": gates, "failures": failures,
            "acceptance": {"scope": "implemented_gates", "resource_proof": "incomplete",
                           "missing": sorted({key for entry in trend for key in entry["missing"]}
                                             | {"gpu_total_bytes", "beat_engine_instances", "capture_instances"})},
            "gc": {"events": state.get("events", []), "slow_collections": state.get("gc_slow_collections", []),
                   "by_phase": state.get("gc_collections_by_phase")}}


#: The saver must end this long after the Exit call (the engine's terminal stop, one GUI turn later, then teardown).
EXIT_LIMIT_S = 20.0
CRASH_FILE_SUFFIXES = (".dmp", ".mdmp")


def _analyse_exit(state: dict, spec: dict, returncode: int | None, evidence: dict | None, failures: list) -> dict:
    """``exit=1``: the dialog's "Exit" without sources ended the saver through the product's terminal exit. Judged: the
    call ran, the process ended normally (interpreter exit hooks ran) within ``EXIT_LIMIT_S`` and before its own run
    deadline, the engine logged the exit's reason, no crash dump or native fault, no traceback, and no process of the
    saver's tree is left. The exit code is recorded; anything but 0 fails (the product's terminal exit is a clean quit)."""
    cycles = state.get("cycles", [])
    called = next((c["exit_called"] for c in reversed(cycles) if "exit_called" in c), None)
    exit_row = state.get("exit")
    evidence = evidence or {}
    gate = {"returncode": returncode, "called": called, "atexit_ran": exit_row is not None,
            "completed_cycles": sum(1 for c in cycles if c.get("completed")), "evidence": evidence}
    if called is None:
        failures.append("the Exit call never ran (the dialog never reached the no-sources exit)")
    else:
        if not called.get("session_exit_hook"):
            failures.append("the dialog had no session exit hook: Exit would have called sys.exit")
        if exit_row is None:
            failures.append("the saver did not end through a normal interpreter exit (its exit hook never ran)")
        else:
            gate["call_to_exit_s"] = round(exit_row["wall"] - called["wall"], 2)
            if gate["call_to_exit_s"] > EXIT_LIMIT_S:
                failures.append(f"the saver took {gate['call_to_exit_s']} s to end after Exit (limit {EXIT_LIMIT_S:g})")
        seconds = evidence.get("seconds")
        if seconds is not None and called["at"] > float(seconds) - 2.0:
            failures.append(f"Exit was called at {called['at']} s, too close to the run's own end ({seconds} s) to tell them apart")
    if evidence:
        if not evidence.get("log_reason"):
            failures.append("the engine's log never named reason=settings_exit_without_sources (the exit did not go through "
                            "request_terminal_exit)")
        if evidence.get("crash_files"):
            failures.append(f"crash dump file(s) left: {evidence['crash_files']}")
        if evidence.get("fault_log_extra"):
            failures.append(f"native fault log has entries beyond enable/close: {evidence['fault_log_extra'][:3]}")
        if evidence.get("runner_tracebacks"):
            failures.append(f"{evidence['runner_tracebacks']} traceback or fatal-exception line(s) in the runner's output")
        if evidence.get("orphans"):
            failures.append(f"process(es) of the saver's tree still alive after its exit: {evidence['orphans']}")
    else:
        failures.append("no exit evidence was collected (logs, crash files, orphan scan)")
    return {"cycles": [], "gates": {"exit": gate, "verdicts": {"exit": not failures}}, "failures": failures,
            "expect": "exit"}


def exit_evidence(out: Path, seen: dict, *, seconds: float, wait_s: float = 5.0) -> dict:
    """Parent side, after the runner ended: the logs' exit reason, crash files, native fault log entries, tracebacks, and
    which processes of the tree (pid -> creation time, seen while it ran) are still alive after ``wait_s``."""
    import psutil

    out = Path(out)
    logs = out / "logs"
    log_text = (logs / "screensaver.log").read_text(encoding="utf-8", errors="replace") if (logs / "screensaver.log").exists() else ""
    fault = logs / "native_faults.log"
    fault_lines = [line for line in (fault.read_text(encoding="utf-8", errors="replace").splitlines() if fault.exists() else [])
                   if line.strip() and "native fault capture enabled" not in line and "native fault capture closed" not in line]
    runner = out / "runner.txt"
    runner_text = runner.read_text(encoding="utf-8", errors="replace") if runner.exists() else ""
    procs = []
    for pid, created in seen.items():
        try:
            process = psutil.Process(int(pid))
            if abs(process.create_time() - float(created)) < 1.0:
                procs.append(process)
        except psutil.Error:
            continue
    _gone, alive = psutil.wait_procs(procs, timeout=wait_s)
    orphans = []
    for process in alive:
        try:
            orphans.append({"pid": process.pid, "name": process.name()})
        except psutil.Error:
            orphans.append({"pid": process.pid})
    crash = sorted(str(p.relative_to(out)) for p in out.rglob("*")
                   if p.is_file() and (p.suffix.lower() in CRASH_FILE_SUFFIXES or "crash" in p.name.lower())
                   and "profile" not in p.parts)
    return {"seconds": seconds, "log_reason": "settings_exit_without_sources" in log_text, "crash_files": crash,
            "fault_log_extra": fault_lines, "orphans": orphans, "tree_pids_seen": len(seen),
            "runner_tracebacks": runner_text.count("Traceback (most recent call last)")
            + runner_text.count("Windows fatal exception")}


def _gate_full_stop(completed, rows, a1, changed_cycles) -> None:
    """Today's route: every cycle must show the identities changing (the negative control for A1)."""
    unchanged = [r["index"] for r in rows if r["identities_equal_after"]]
    if unchanged:
        a1["failures"].append(f"expected the full stop but the identities were unchanged in cycles {unchanged}")


#: Frame-trace event kinds (``core.performance.frame_trace.FrameTraceEvent``; the live check reads them as numbers too).
PLACEHOLDER_SHELLS = 3
CLOSE_COLLECTION_LIMIT_MS = 67.0         # today's legacy collect_retired_generations; a close above it fails
#: A kept close's collection behind the closed gates (after the exit fade-out, before the exit reveal) shows nothing: the
#: old layer is gone, the new one not yet revealed, the PAUSED dim still; it only starts the reveal that much later.
#: Bounded so it cannot grow unnoticed.
HIDDEN_CLOSE_COLLECTION_LIMIT_MS = 150.0
CLOSE_COLLECTION_RULING_MS = 16.0        # one 60 Hz frame: a close at or above it goes to the lead (recorded, not failed)
EV_PUBLISH, EV_CONSUME, EV_SWAP, EV_RENDER_MODE_BEGIN = 1, 4, 6, 12
# The native route (Vulkan and OpenGL native modes) records its resolved logical revision at its draw and swap.
EV_NATIVE_LOGICAL_DRAW, EV_NATIVE_LOGICAL_SWAP = 86, 87
SWAP_KINDS = (EV_SWAP, EV_NATIVE_LOGICAL_SWAP)
CONSUME_KINDS = (EV_CONSUME, EV_NATIVE_LOGICAL_DRAW)
#: The session's park settles within this long of the dialog's first show (the park's own reply, one frame in flight).
PARK_SETTLE_MS = 700.0
#: Pacing windows (ns): the baseline before the first request and the window after the last cycle's settle.
PACING_WINDOW_S = 10.0
PACING_SKIP_AFTER_SETTLE_S = 1.0
#: The parked Visualizer's last frame may still be drawn this long after the exit fade-out's end (frames in flight).
EXIT_FADE_STALE_SLACK_MS = 100
#: Each post-cycles pacing percentile may exceed the baseline's by this factor plus this many ms (the run's own noise).
PACING_FACTOR, PACING_SLACK_MS = 1.25, 1.0
#: Private bytes after the cycles over the run's own pre-cycle level (in-runner readings, MB); the first open pays once.
PRIVATE_BASELINE_ALLOWANCE_MB = 40.0


def read_trace_events_safe(path: Path) -> list | None:
    """The run's frame trace as ``(ts, kind, screen, revision, aux)`` records, or None when there is none."""
    if not Path(path).exists():
        return None
    from tools.live_check_transition_session import read_trace_events

    return read_trace_events(Path(path))


def _native_kinds() -> tuple[int, ...]:
    """The native route's draw and swap records count as Visualizer work too (the Vulkan route records only these)."""
    try:
        from core.performance.frame_trace import FrameTraceEvent

        return (int(FrameTraceEvent.NATIVE_VISUALIZER_DRAW), int(FrameTraceEvent.NATIVE_VISUALIZER_SWAP))
    except Exception:
        return ()


def visualizer_activity(events, start_ns: int, stop_ns: int) -> dict:
    """Counts of the Visualizer's work inside ``[start, stop)``: logical publications, GUI consumes, render-mode
    passes, swaps (the Python node's and the native route's). ``events`` are ``(ts, kind, screen, revision, aux)``."""
    native = set(_native_kinds())
    counts = {"publishes": 0, "consumes": 0, "render_passes": 0, "swaps": 0, "native": 0}
    for ts, kind, *_rest in events:
        if ts < start_ns:
            continue
        if ts >= stop_ns:
            break
        if kind == EV_PUBLISH:
            counts["publishes"] += 1
        elif kind == EV_CONSUME:
            counts["consumes"] += 1
        elif kind == EV_RENDER_MODE_BEGIN:
            counts["render_passes"] += 1
        elif kind == EV_SWAP:
            counts["swaps"] += 1
        elif kind in native:
            counts["native"] += 1
    counts["total"] = sum(counts.values())
    return counts


def publish_to_swap_ms(events, start_ns: int, stop_ns: int) -> list[float]:
    """Each revision's publish to its first swap, for swaps inside the window (the live check's age figure)."""
    published, first_swap = {}, {}
    for ts, kind, _screen, revision, *_rest in events:
        if kind == EV_PUBLISH:
            published[revision] = ts
        elif kind in SWAP_KINDS and start_ns <= ts < stop_ns and revision in published:
            # A rebuilt worker may restart its revisions. Pair each swap with the preceding publish in this stream,
            # rather than the first occurrence of that revision in an earlier generation.
            first_swap.setdefault((revision, published[revision]), ts)
    return [(ts - published_at) / 1e6 for (_revision, published_at), ts in first_swap.items()]


def percentiles(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    pick = lambda q: ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + 0.5))]
    return {"n": len(ordered), "p50": round(pick(0.5), 2), "p90": round(pick(0.9), 2), "p99": round(pick(0.99), 2)}


def _gate_background_and_z(completed, state, rows, gates, fail) -> None:
    """The photo background keeps presenting while the dialog is open (the windows' own ``frameSwapped`` counter), and
    the dialog is owned by a display window and above it, with the foreground window recorded around the session."""
    swaps = {int(k): v for k, v in (state.get("window_swaps") or {}).items()}
    health, total_open = [], 0
    for cycle in completed:
        if "open_perf_ns" not in cycle or "close_perf_ns" not in cycle:
            continue
        start = cycle["open_perf_ns"] + int(PARK_SETTLE_MS * 1e6)
        stop = cycle["close_perf_ns"]
        seconds = max(1e-9, (stop - start) / 1e9)
        before_start = cycle.get("request_perf_ns", start) - int(seconds * 1e9)
        entry = {"index": cycle["index"], "open_seconds": round(seconds, 2), "by_screen": {}}
        settled = cycle.get("settled_perf_ns")
        entry["after_close_swaps"] = (sum(1 for stamps in swaps.values() for ts in stamps if stop <= ts < settled)
                                      if settled else None)
        for screen, stamps in swaps.items():
            opened = sum(1 for ts in stamps if start <= ts < stop)
            before = sum(1 for ts in stamps if before_start <= ts < cycle.get("request_perf_ns", start))
            entry["by_screen"][screen] = {"open": opened, "before_same_length": before,
                                          "open_per_s": round(opened / seconds, 1), "before_per_s": round(before / seconds, 1)}
            total_open += opened
        health.append(entry)
    gates["A1"]["photo_background_swaps"] = health
    if not swaps:
        fail("no display window frameSwapped counter was recorded (the photo background's health is unknown)")
    # While the session is open the Visualizer is parked, and it is the only thing that draws every frame: a static
    # photo between transitions presents nothing, so zero swaps while open is the park working (20261205_r1_repro: 0, 0,
    # 2 swaps while open on Display 1; the same run with the park off, variant=dialog, 76 to 85 swaps per second, the
    # rate before the request). The display window being unable to present is judged where it would show: after the
    # close, the unpark must bring the frames back in every cycle.
    elif any(entry["after_close_swaps"] == 0 for entry in health):
        silent = [entry["index"] for entry in health if entry["after_close_swaps"] == 0]
        fail(f"no display window presented a frame between the close and the settle in cycle(s) {silent} "
             f"(the photo background did not come back after the Settings session)")
    gates["A1"]["photo_background_open_total"] = total_open
    z_rows = []
    for cycle in completed:
        z, before_z, after_z = cycle.get("z"), cycle["before"].get("z"), cycle["after"].get("z")
        if not z:
            continue
        z_rows.append({"index": cycle["index"], "owner_is_display": z.get("owner_is_display"),
                       "z_order_top_first": z.get("z_order_top_first"), "foreground_before": (before_z or {}).get("foreground_is"),
                       "foreground_open": z.get("foreground_is"), "foreground_after": (after_z or {}).get("foreground_is"),
                       "dialog_topmost": (cycle.get("dialog", {}).get("native") or {}).get("topmost")})
        if not z.get("owner_is_display"):
            fail(f"cycle {cycle['index']}: the dialog is not owned by a display window (owner {z.get('dialog_owner')})")
        order = z.get("z_order_top_first") or []
        owner_name = f"display:{z.get('dialog_owner')}"
        if "dialog" in order and owner_name in order and order.index(owner_name) < order.index("dialog"):
            fail(f"cycle {cycle['index']}: the dialog is below its owner display window {order}")
    gates["A1"]["dialog_z_order"] = z_rows


def _gate_visualizer_park(completed, events, samples, gates, fail) -> None:
    """A1 (a): while a session is open the Visualizer does no tick, publish, render pass or swap. The window starts
    ``PARK_SETTLE_MS`` after the dialog's show (the park's reply) and ends at the close call."""
    rows = []
    for cycle in completed:
        if "open_perf_ns" not in cycle or "close_perf_ns" not in cycle:
            continue
        start = cycle["open_perf_ns"] + int(PARK_SETTLE_MS * 1e6)
        stop = cycle["close_perf_ns"]
        if stop <= start:
            fail(f"cycle {cycle['index']}: the dialog stayed open {(stop - start) / 1e6 + PARK_SETTLE_MS:.0f} ms, too short "
                 f"to judge the parked Visualizer")
            continue
        before_start = cycle["request_perf_ns"] - int((stop - start) // 2) if "request_perf_ns" in cycle else start
        open_counts = visualizer_activity(events, start, stop)
        seconds = (stop - start) / 1e9
        before_counts = visualizer_activity(events, max(0, cycle["request_perf_ns"] - int(seconds * 1e9)),
                                            cycle["request_perf_ns"]) if "request_perf_ns" in cycle else {}
        row = {"index": cycle["index"], "open_seconds": round(seconds, 2), "open": open_counts, "same_length_before": before_counts}
        if samples:
            gpu = [s["gpu_pct"] for s in samples if start <= s["perf_ns"] < stop and s.get("gpu_pct") is not None]
            ref = [s["gpu_pct"] for s in samples if before_start <= s["perf_ns"] < cycle["request_perf_ns"]
                   and s.get("gpu_pct") is not None]
            row["gpu_pct_open_median"] = round(statistics.median(gpu), 2) if gpu else None
            row["gpu_pct_before_median"] = round(statistics.median(ref), 2) if ref else None
        rows.append(row)
        if open_counts["total"]:
            fail(f"cycle {cycle['index']}: the Visualizer was not parked while the dialog was open: "
                 f"{ {k: v for k, v in open_counts.items() if v and k != 'total'} } in {seconds:.1f} s "
                 f"(before the request, the same span: {before_counts})")
    gates["A1"]["visualizer_while_open"] = rows


#: A single-shot timer shorter than this fires before the next exit's census (the cycles are ~9 s apart): one in flight
#: at a census (a feed's 2.5 s stagger) cannot accumulate across exits and is not counted.
TRANSIENT_SINGLE_SHOT_MS = 10_000
_TIMER_HEAD = re.compile(r"QTimer\[(\d+)ms( single)?")


def _lasting_qtimers(native: dict) -> int:
    """QTimers that can outlive an exit: every recurring one and every single shot of ``TRANSIENT_SINGLE_SHOT_MS`` or
    more (``qtimer_owners``, the census's owner chains); the plain class count for a census without them."""
    owners = native.get("qtimer_owners")
    if owners is None:
        return native.get("children_by_class", {}).get("QTimer", 0)
    count = 0
    for chain, number in owners.items():
        head = _TIMER_HEAD.match(chain)
        if head and head.group(2) and int(head.group(1)) < TRANSIENT_SINGLE_SHOT_MS:
            continue
        count += number
    return count


def _product_growth(censuses) -> dict:
    """Product classes whose instance count (the census's ``product_instances``, frozen ones included) rises at every
    warm exit, from three warm censuses on: the same rise each time is a per-exit leak (``exact``, fails); an uneven
    steady rise is recorded (``steady``) for the lead to judge (a cache still filling to its bound looks the same)."""
    series = [census.get("product_instances") for census in censuses]
    if len(series) < 3 or any(counts is None for counts in series):
        return {"exact": {}, "steady": {}}
    exact, steady = {}, {}
    for name in sorted(set().union(*series)):
        counts = [counts.get(name, 0) for counts in series]
        steps = [b - a for a, b in zip(counts, counts[1:])]
        if all(step > 0 for step in steps):
            (exact if len(set(steps)) == 1 else steady)[name] = steps
    return {"exact": exact, "steady": steady}


def _collection_behind_closed_gates(event: dict, cycles) -> bool:
    """The kept close's collection ran after its exit fade-out ended and before its exit reveal started (``resume`` in
    ``engine/settings_session.py``, then ``finish_live_presence``), so a GUI pause there shows nothing. False without
    both edges (no fade-out, an older state file): the shown limit applies."""
    start, end = event.get("perf_ns"), event.get("end_perf_ns")
    if start is None or end is None:
        return False
    for cycle in cycles:
        close, settled = cycle.get("close_perf_ns"), cycle.get("settled_perf_ns")
        if close is None or not close <= start <= (settled if settled is not None else float("inf")):
            continue
        fade_end = next((n["perf_ns"] for n in cycle.get("exit_fade_out", []) if n.get("edge") == "finished"), None)
        reveal = next((n["perf_ns"] for n in cycle.get("exit_reveal", []) if n.get("edge") == "start"), None)
        return fade_end is not None and reveal is not None and fade_end <= start and end <= reveal
    return False


def _freeze_inside_session(event: dict) -> bool:
    """A GC freeze could capture the session's objects while its dialog lives or the engine still marks it active. The
    driver's own window (request to settle) judges only state recorded before those fields: a kept close is idle right
    after its collection, and a long ``settle`` holds the window over the exit reveal's own freeze."""
    if "dialog_alive" in event:
        return bool(event["dialog_alive"] or event.get("engine_dialog_active"))
    return bool(event.get("session_open"))


def _gate_resume_and_pacing(completed, events, rows, gates, fail) -> None:
    """A1 (b): the first frame after each close is a current one; settled pacing and memory are within the run's own
    pre-cycle baseline."""
    published, consumed = {}, []
    for ts, kind, _screen, revision, *_rest in events:
        if kind == EV_PUBLISH:
            published[revision] = ts
        elif kind in CONSUME_KINDS and revision in published:
            consumed.append((ts, revision, published[revision]))
    resumes = []
    for cycle in completed:
        close = cycle.get("close_perf_ns")
        if close is None:
            continue
        end = cycle.get("settled_perf_ns") or float("inf")
        after = [entry for entry in consumed if close <= entry[0] < end]
        first = after[0] if after else next((entry for entry in consumed if entry[0] >= close), None)
        if first is None:
            fail(f"cycle {cycle['index']}: no Visualizer frame was consumed after the close (it never resumed)")
            resumes.append({"index": cycle["index"], "first_consumed": None})
            continue
        # The close's fade-out (``fade_out_for_settings_exit``) draws the parked Visualizer's last frame while the old
        # layer fades behind the held dim: that frame is stale by design until the fade-out ends; the renewed layer's
        # first frame must be a current one.
        fade_end = next((note["perf_ns"] for note in cycle.get("exit_fade_out", []) if note.get("edge") == "finished"),
                        None)
        stale_until = fade_end + int(EXIT_FADE_STALE_SLACK_MS * 1e6) if fade_end is not None else close
        fresh = next((entry for entry in after if entry[2] >= close), None)
        late_stale = [entry for entry in after if entry[2] < close and entry[0] >= stale_until]
        published_at = first[2]
        entry = {"index": cycle["index"], "first_consume_after_close_ms": round((first[0] - close) / 1e6, 1),
                 "revision_published_after_close": published_at >= close,
                 "revision_age_ms": round((first[0] - published_at) / 1e6, 1),
                 "fade_out_finished_after_close_ms": (round((fade_end - close) / 1e6, 1) if fade_end is not None
                                                      else None),
                 "stale_consumes_in_fade_out": sum(1 for e in after if e[2] < close and e[0] < stale_until),
                 "first_current_consume_after_close_ms": (round((fresh[0] - close) / 1e6, 1) if fresh is not None
                                                          else None)}
        resumes.append(entry)
        if fade_end is None and published_at < close:
            fail(f"cycle {cycle['index']}: the first frame consumed after the close is stale (revision {first[1]} was "
                 f"published {(close - published_at) / 1e6:.0f} ms before the close)")
        elif fade_end is not None and late_stale:
            stale = late_stale[0]
            fail(f"cycle {cycle['index']}: a stale frame was consumed {(stale[0] - fade_end) / 1e6:.0f} ms after the "
                 f"exit fade-out ended (revision {stale[1]}, published {(close - stale[2]) / 1e6:.0f} ms before the close)")
        if fresh is None and after:
            fail(f"cycle {cycle['index']}: no current Visualizer frame was consumed between the close and the settle")
    gates["A1"]["resume"] = resumes
    first_request = min((c["request_perf_ns"] for c in completed if "request_perf_ns" in c), default=None)
    last_settled = max((c["settled_perf_ns"] for c in completed if "settled_perf_ns" in c), default=None)
    if first_request is None or last_settled is None or not events:
        return
    window = int(PACING_WINDOW_S * 1e9)
    base = percentiles(publish_to_swap_ms(events, first_request - window, first_request))
    post_start = last_settled + int(PACING_SKIP_AFTER_SETTLE_S * 1e9)
    post_stop = min(events[-1][0], post_start + window)
    post = percentiles(publish_to_swap_ms(events, post_start, post_stop))
    gates["A1"]["pacing_publish_to_swap_ms"] = {"baseline": base, "after_cycles": post,
                                                 "post_window_s": round((post_stop - post_start) / 1e9, 1)}
    if base.get("n", 0) < 50:
        fail(f"the pre-cycle pacing baseline has only {base.get('n', 0)} frames")
    elif post.get("n", 0) < 50:
        fail(f"only {post.get('n', 0)} frames in the {(post_stop - post_start) / 1e9:.1f} s after the last settle "
             f"(the run must outlast the cycles by {PACING_WINDOW_S:g} s)")
    else:
        for key in ("p50", "p90", "p99"):
            limit = base[key] * PACING_FACTOR + PACING_SLACK_MS
            if post[key] > limit:
                fail(f"settled publish-to-swap {key} {post[key]} ms after the cycles exceeds the pre-cycle "
                     f"{base[key]} ms (limit {limit:.2f})")
    private = [r for r in rows if r["private_mb"][0] is not None and r["private_mb"][1] is not None]
    if private:
        start_mb, end_mb = private[0]["private_mb"][0], private[-1]["private_mb"][1]
        gates["A1"]["private_mb_baseline_vs_last"] = (start_mb, end_mb)
        free_start = (private[0].get("heap_free_mb") or (None, None))[0]
        free_end = (private[-1].get("heap_free_mb") or (None, None))[1]
        what = "private memory"
        if free_start is not None and free_end is not None:
            # The heap's kept free space is the allocator's (R-275): the outer bound reads private bytes without it.
            start_mb, end_mb = round(start_mb - free_start, 1), round(end_mb - free_end, 1)
            gates["A1"]["private_less_heap_free_mb_baseline_vs_last"] = (start_mb, end_mb)
            what = "private memory less the default heap's free space"
        if end_mb > start_mb + PRIVATE_BASELINE_ALLOWANCE_MB:
            fail(f"{what} after the cycles {end_mb} MB exceeds the pre-cycle {start_mb} MB by more than "
                 f"{PRIVATE_BASELINE_ALLOWANCE_MB:g} MB")


#: Swaps (frameSwapped of a display window) a transition run must present inside the open dialog to count as drawn.
TRANSITION_MIN_SWAPS = 3


def _gate_photo_transition(completed, state, gates, fail) -> None:
    """A photo transition presents while Settings is open (``transition=1``): in the held-open cycle's window (after the
    park settles, before the close) a transition run starts and ends, the display window swaps frames inside the run, and
    the displayed image changes. No run in the window is NOT PROVEN (a distinct result, also a failed run): the dialog
    was not open across a rotation, so nothing was shown either way."""
    photo = state.get("photo") or {}
    runs, displayed = photo.get("runs", []), photo.get("displayed", [])
    swaps = [ts for stamps in (state.get("window_swaps") or {}).values() for ts in stamps]
    held = [c for c in completed if c.get("hold_ms") and "open_perf_ns" in c and "close_perf_ns" in c]
    result = {"status": "not_proven", "cycle": None}
    gates["A1"]["photo_transition"] = result
    if not held:
        result["reason"] = "no cycle was held open"
        fail("NOT PROVEN: no cycle was held open for a photo transition (hold=MS, hold_cycle=N)")
        return
    cycle = held[0]
    start, stop = cycle["open_perf_ns"] + int(PARK_SETTLE_MS * 1e6), cycle["close_perf_ns"]
    in_window = [r for r in runs if r["event"] == "start" and start <= r["perf_ns"] < stop]
    result.update(cycle=cycle["index"], open_seconds=round((stop - start) / 1e9, 2), runs_started=len(in_window),
                  hold_ms=cycle.get("hold_ms"))
    if not in_window:
        result["reason"] = "no transition occurred"
        fail("NOT PROVEN: no transition occurred while the dialog was held open (the rotation interval was not "
             "shorter than the dwell, or the engine does not rotate under Settings)")
        return
    rows = []
    for run in in_window:
        end = next((e["perf_ns"] for e in runs if e["event"] == "end" and e["perf_ns"] >= run["perf_ns"]), None)
        until = stop if end is None else min(end, stop)
        rows.append({"run_id": run["run_id"], "transition_id": run["transition_id"], "duration_ms": run["duration_ms"],
                     "ended_inside_window": end is not None and end < stop,
                     "swaps_in_run": sum(1 for ts in swaps if run["perf_ns"] <= ts < until)})
    changes, last = [], {}
    for item in sorted(displayed, key=lambda e: e["perf_ns"]):
        if item["perf_ns"] >= stop:
            break
        previous = last.get(item["screen"])
        if item["perf_ns"] >= start and previous is not None and item["path"] != previous:
            changes.append({"screen": item["screen"], "path": item["path"],
                            "after_open_ms": round((item["perf_ns"] - cycle["open_perf_ns"]) / 1e6, 1)})
        last[item["screen"]] = item["path"]
    result.update(runs=rows, image_changes=changes, swaps_in_open_window=sum(1 for ts in swaps if start <= ts < stop))
    ok = True
    if not any(r["swaps_in_run"] >= TRANSITION_MIN_SWAPS for r in rows):
        ok = False
        fail(f"a photo transition started while the dialog was open but the display window presented fewer than "
             f"{TRANSITION_MIN_SWAPS} frames in any run ({[r['swaps_in_run'] for r in rows]})")
    if not any(r["ended_inside_window"] for r in rows):
        ok = False
        fail("a photo transition started while the dialog was open and never ended before the close")
    if not changes:
        ok = False
        fail("a photo transition ran while the dialog was open but the displayed image did not change")
    result["status"] = "pass" if ok else "fail"


def _runtime_writes(writes: dict) -> list[str]:
    from core.settings.session_changes import keys_needing_runtime_rebuild

    return keys_needing_runtime_rebuild(key for keys in writes.values() for key in keys)


def _unattributed_runtime_writes(cycle: dict) -> dict:
    """Cycle-wide notifications must belong to the successfully made edits, including opening and closing writes.

    Observers may name a structured root while the planner names its leaf. Attribution is at that recorded key
    granularity; a root notification cannot distinguish two writes to separate leaves inside the same root.
    """
    allowed = set()
    for edit in (cycle.get("edits") or {}).get("made") or ():
        if edit.get("error") or not edit.get("changed"):
            continue
        allowed.update(str(key) for key in edit.get("observed_keys") or () if key)
        if edit.get("key"):
            allowed.add(str(edit["key"]))
    return {phase: unrelated for phase, writes in cycle.get("writes", {}).items()
            if (unrelated := [key for key in _runtime_writes({phase: writes})
                              if not any(key == known or key.startswith(known + ".") or known.startswith(key + ".")
                                         for known in allowed)])}


def _mixed_rebuild_gc_recovery(completed: list, state: dict) -> dict:
    """Identify only a completed, declared rebuild's post-dialog retirement/reveal GC.

    Older records have no monotonic timestamp on general events. Their ordered accepted-close and cycle-complete
    events delimit the same cycle without converting rounded ``at`` or wall-clock values into guessed nanoseconds.
    Slow collections already carry monotonic timestamps and must name the retirement collection phase.
    """
    events = state.get("events", [])
    event_indices, slow_indices, cycles = set(), set(), []
    for cycle in completed:
        index = cycle["index"]
        if (not 0 <= index < len(MIXED_RECIPES) or cycle.get("recipe") != MIXED_RECIPES[index]
                or MIXED_RECIPES[index]["expect"] != "rebuild"
                or (cycle.get("close_decision") or {}).get("decision") != "rebuild"
                or cycle["before"]["counters"].get("engine_runtime_generation")
                == cycle["after"]["counters"].get("engine_runtime_generation")):
            continue
        cycles.append(index)
        close_marker = next((i for i, event in enumerate(events)
                             if event["event"] == "close_called" and event.get("index") == index), None)
        end_marker = next((i for i, event in enumerate(events)
                           if event["event"] == "cycle_complete" and event.get("index") == index), None)
        if close_marker is not None and end_marker is not None:
            accepted = next((i for i in range(close_marker + 1, end_marker)
                             if events[i]["event"] == "dialog_close_accepted"
                             and events[i].get("generation") == cycle.get("dialog_at_close")), None)
            if accepted is not None:
                event_indices.update(i for i in range(accepted + 1, end_marker)
                                     if events[i]["event"] in ("thaw", "reveal_freeze_edge", "freeze",
                                                               "collect_retired_generations"))
        close, settled = cycle.get("close_perf_ns"), cycle.get("settled_perf_ns")
        if close is not None and settled is not None:
            slow_indices.update(i for i, item in enumerate(state.get("gc_slow_collections", []))
                                if item.get("phase") == "collect_retired_generations"
                                and item.get("perf_ns") is not None and close <= item["perf_ns"] <= settled)
    return {"cycles": cycles, "event_indices": event_indices, "slow_indices": slow_indices}


def _gate_preserved(completed, rows, spec, state, a1, a9, memory_gate, trace_events, samples, gates) -> None:
    fail = a1["failures"].append
    mixed = bool(spec.get("mix"))
    for cycle, row in zip(completed, rows):
        index = row["index"]
        recipe = cycle.get("recipe", {}) if mixed else {}
        edited = bool(recipe.get("edit"))
        rebuilding = recipe.get("expect") == "rebuild"
        if not row["identities_equal_open"]:
            fail(f"cycle {index}: identities differ with the dialog open: {row['differences_open']}")
        if not rebuilding and not row["identities_equal_after"]:
            fail(f"cycle {index}: identities differ after the close: {row['differences_after']}")
        if not rebuilding and not row["visualizer_renewed"]:
            fail(f"cycle {index}: the close did not renew the Visualizer: {row['renewal_differences']}")
        # Only a write with a runtime consumer is a failure (core/settings/session_changes.py: the ``ui`` bucket is
        # dialog state). A marker that moved with no observed write cannot be attributed, so it fails too.
        if not edited and row["runtime_writes"]:
            fail(f"cycle {index}: writes with a runtime consumer during the session {row['runtime_writes']}")
        elif not edited and not row["store_marker_unchanged"] and not (row["writes_observed"] and row["writes"]):
            fail(f"cycle {index}: SettingsManager revisions moved {row['store_marker'][0]} -> {row['store_marker'][1]} "
                 f"with no attributed write")
        if edited:
            if not row["writes_observed"]:
                fail(f"NOT PROVEN cycle {index}: no cycle-wide store observer for edit-write attribution")
            unrelated = _unattributed_runtime_writes(cycle)
            row["unattributed_runtime_writes"] = unrelated
            if unrelated:
                fail(f"cycle {index}: runtime writes outside the declared recipe edits {unrelated}")
        warm_ui_only = mixed and index == 0 and recipe.get("name") == "warm-nochange" and not row["runtime_writes"]
        # The driver itself places the dialog on screen N before its first show (6a9229b43), so the first close saves
        # that geometry once (``ui.dialog_geometry``): the driver's write, not the session's. Later cycles keep it.
        exempt = DRIVER_PLACED_KEYS if index == 0 else frozenset()
        plain_writes = {phase: [key for key in keys if key not in exempt]
                        for phase, keys in (row["writes"] or {}).items()}
        plain_writes = {phase: keys for phase, keys in plain_writes.items() if keys}
        if not edited and not warm_ui_only and int(spec.get("browse", 0) or 0) == 0 and plain_writes:
            fail(f"cycle {index}: a plain open and close (browse=0) wrote to the store {plain_writes}")
        if row.get("dialogs_alive_open") not in (1, None):
            fail(f"cycle {index}: {row['dialogs_alive_open']} Settings dialogs alive while open")
        reopen = row.get("reopen")
        if reopen and (reopen["instances"][0] != reopen["instances"][1] or not reopen["same_dialog"]):
            fail(f"cycle {index}: a repeated request did not re-focus the same dialog {reopen}")
        if any(enabled is False for enabled in row.get("displays_enabled_open", [])):
            gates.setdefault("notes", []).append(f"cycle {index}: a display window is disabled while the dialog is open "
                                                 f"(Qt's application-modal block)")
    for cycle, row in zip(completed, rows):
        before, after = cycle["before"], cycle["after"]
        index = cycle["index"]
        if after.get("windows_total") != before.get("windows_total"):
            fail(f"cycle {index}: windows/widgets {before.get('windows_total')} -> {after.get('windows_total')}")
        # Pre-existing, identical on today's legacy path (negative control run): the lazy tabs not yet built at close
        # leave their placeholder QWidget wrappers (no native object) behind. Up to PLACEHOLDER_SHELLS of them per
        # dialog are recorded, not failed; anything else, or any native object, is a survivor.
        survivors = [label for label, entry in (cycle.get("census") or {}).get("retired_survivors", {}).items()
                     if label.startswith("dialog:") and (
                         entry.get("native_total")
                         or set(entry.get("qobject_wrappers_alive") or ()) - {"QWidget"}
                         or (entry.get("qobject_wrappers_alive") or {}).get("QWidget", 0) > PLACEHOLDER_SHELLS)]
        if survivors:
            fail(f"cycle {index}: dialog generation(s) {survivors} still have objects alive after the close")
        left = {k: v for k, v in after["ownership"].get("scheduled_by_generation", {}).items()
                if k == cycle.get("dialog_at_close")}
        left.update({k: v for k, v in after["ownership"].get("queued_by_generation", {}).items()
                     if k == cycle.get("dialog_at_close")})
        if left:
            fail(f"cycle {index}: dialog generation work left after the close {left}")
        if after["ownership"].get("resources_by_dialog_generation"):
            fail(f"cycle {index}: {after['ownership']['resources_by_dialog_generation']} resources of the dialog "
                 f"generation remain")
        if after.get("dialog_ref_alive"):
            fail(f"cycle {index}: the closed dialog is still alive (a Python reference survives)")
        if after.get("dialogs_alive") not in (0, -1):
            fail(f"cycle {index}: {after.get('dialogs_alive')} Settings dialog(s) still a top-level widget")
        cur_sess = after["counters"]
        if cur_sess.get("settings_dialog_active") or cur_sess.get("settings_session"):
            fail(f"cycle {index}: the engine still reports an open Settings session after the close")
    grows, slope, limit = memory_gate
    if slope > limit:
        fail(f"{grows} {slope} MB per cycle (limit {limit})")
    census = [c.get("census") for c in completed if c.get("census")]
    warm = [c for c in completed if c["index"] >= WARMUP_CYCLES and c.get("census")]
    if len(warm) >= 2:
        first, last = warm[0]["census"], warm[-1]["census"]
        for key in ("app_tree_qobjects", "top_level_widgets", "all_widgets", "windows"):
            delta = last["native_qt"].get(key, 0) - first["native_qt"].get(key, 0)
            gates["A1"].setdefault("native_qt_delta_first_to_last_warm", {})[key] = delta
        for cls in ("QTimer",):
            delta = _lasting_qtimers(last["native_qt"]) - _lasting_qtimers(first["native_qt"])
            gates["A1"].setdefault("native_qt_delta_first_to_last_warm", {})[cls] = delta
            if delta > 0:
                fail(f"{delta} more {cls} objects after {len(warm)} warm cycles than after the first")
        for key in ("top_level_widgets", "all_widgets", "windows"):
            if gates["A1"]["native_qt_delta_first_to_last_warm"][key] > 0:
                fail(f"{key} grew by {gates['A1']['native_qt_delta_first_to_last_warm'][key]} over the warm cycles")
        growth = _product_growth([c["census"] for c in warm])
        gates["A1"]["product_instances_rising_every_warm_exit"] = growth
        for name, steps in growth["exact"].items():
            fail(f"{steps[0]} more {name} instance(s) at every warm exit ({len(steps)} exits)")
    del census
    if trace_events is None:
        fail("no frame trace: the parked Visualizer, the resume and the pacing could not be judged")
    else:
        _gate_visualizer_park(completed, trace_events, samples, gates, fail)
        _gate_background_and_z(completed, state, rows, gates, fail)
        if int(spec.get("transition", 0) or 0):
            _gate_photo_transition(completed, state, gates, fail)
        _gate_resume_and_pacing(completed, trace_events, rows, gates, fail)
    # A9: the no-change half.
    recovery = (_mixed_rebuild_gc_recovery(completed, state) if mixed
                else {"cycles": [], "event_indices": set(), "slow_indices": set()})
    if mixed:
        gates["A9"]["declared_rebuild_recovery"] = {
            "cycles": recovery["cycles"],
            "events": [event for i, event in enumerate(state.get("events", [])) if i in recovery["event_indices"]],
            "slow_collections": [item for i, item in enumerate(state.get("gc_slow_collections", []))
                                 if i in recovery["slow_indices"]],
            "scope": "post-dialog retirement/reveal only; kept close-collection limits are unchanged"}
    freezes = [(i, e) for i, e in enumerate(state.get("events", [])) if e["event"] in ("freeze", "reveal_freeze_edge")
               and e.get("result", True) and i not in recovery["event_indices"]]
    opened_events = [e for _i, e in freezes if _freeze_inside_session(e)]
    gates["A9"]["freezes_in_settle_after_the_dialog"] = sum(1 for _i, e in freezes
                                                             if e.get("session_open") and not _freeze_inside_session(e))
    for event in opened_events:
        a9["failures"].append(f"a GC freeze ran while a Settings session was open ({event['event']} at {event['at']} s, "
                              f"phase {event.get('phase')})")
    # The ONE collection a close makes (while the park holds, after the dialog's barrier) is the design's, judged by
    # its own per-close gate below; any other collection of 10 ms or more while a session is open fails.
    slow_open = [c for i, c in enumerate(state.get("gc_slow_collections", []))
                 if c.get("session_open") and c.get("phase") != "collect_closed_settings_session"
                 and i not in recovery["slow_indices"]]
    close_events = [e for e in state.get("events", []) if e["event"] == "collect_closed_settings_session"]
    close_ms = [e["ms"] for e in close_events]
    behind = [_collection_behind_closed_gates(e, completed) for e in close_events]
    gates["A9"]["close_collections_behind_closed_gates"] = behind
    expected_close_collections = len(completed) - len(recovery["cycles"])
    if (mixed or close_ms) and len(close_ms) != expected_close_collections:
        a9["failures"].append(f"{len(close_ms)} close collections for {expected_close_collections} kept closes (one per close)")
    shown = [ms for ms, hidden in zip(close_ms, behind) if not hidden]
    if shown and max(shown) >= CLOSE_COLLECTION_LIMIT_MS:
        a9["failures"].append(f"a close collection took {max(shown)} ms (limit {CLOSE_COLLECTION_LIMIT_MS:g}, today's "
                              f"legacy collect_retired_generations 67 ms)")
    hidden_ms = [ms for ms, hidden in zip(close_ms, behind) if hidden]
    if hidden_ms and max(hidden_ms) >= HIDDEN_CLOSE_COLLECTION_LIMIT_MS:
        a9["failures"].append(f"a close collection behind the closed gates took {max(hidden_ms)} ms "
                              f"(limit {HIDDEN_CLOSE_COLLECTION_LIMIT_MS:g})")
    gates["A9"]["close_collection_16ms_or_more"] = [ms for ms in close_ms if ms >= CLOSE_COLLECTION_RULING_MS]
    for item in slow_open:
        a9["failures"].append(f"a {item['ms']} ms collection (gen {item['generation']}, phase {item['phase']}) ran "
                              f"while a Settings session was open")
    returns, heap, census_own = [], [], []
    for cycle, row in zip(completed, rows):
        if mixed and cycle.get("recipe", {}).get("expect") == "rebuild":
            # Replacement deliberately changes frozen/tracked generations; its own edit gate judges the rebuild.
            # The raw counts remain in the mixed trend. Per-close return and heap gates apply to kept sessions.
            continue
        extra = row["tracked"][1] - row["tracked"][0]
        returns.append(extra)
        # The first open imports the Settings modules and fills the theme/style caches (warm-up, recorded); every later
        # close must return to its baseline.
        if extra > TRACKED_RETURN_TOLERANCE and cycle["index"] >= WARMUP_CYCLES:
            a9["failures"].append(f"cycle {cycle['index']}: the unfrozen tracked count is {extra} above its pre-open "
                                  f"level after the close (tolerance {TRACKED_RETURN_TOLERANCE})")
        # The close thaws at the renewal and the exit reveal refreezes at its end (the design), so the frozen count
        # moves at every close; a freeze while the dialog can be alive is judged by the freeze events above. What must
        # not grow across warm exits is the heap the collector holds after one: tracked plus frozen.
        # The runner's own records grow by one per exit by design and are in that heap: subtract them (R-275).
        own = (row.get("census_own") or (None, None))[1]
        heap.append((cycle["index"], row["tracked"][1] + row["frozen"][1] - (own or 0)))
        census_own.append(own)
    warm_heap = [(index, size) for index, size in heap if index >= WARMUP_CYCLES]
    if len(warm_heap) >= 2 and warm_heap[-1][1] - warm_heap[0][1] > TRACKED_RETURN_TOLERANCE:
        a9["failures"].append(f"the collector's heap after a close (tracked + frozen, less the census's records) grew "
                              f"{warm_heap[-1][1] - warm_heap[0][1]} objects from cycle {warm_heap[0][0]} to cycle "
                              f"{warm_heap[-1][0]} (tolerance {TRACKED_RETURN_TOLERANCE})")
    gates["A9"]["heap_after_close"] = heap
    gates["A9"]["census_own_after_close"] = census_own
    gates["A9"].update({"tracked_after_minus_before": returns, "slow_collections": len(state.get("gc_slow_collections", [])),
                        "slow_collections_while_open": len(slow_open),
                        "close_collections_ms": [e["ms"] for e in state.get("events", [])
                                                 if e["event"] == "collect_closed_settings_session"]})


def print_settings_session(summary: dict) -> None:
    resume = (summary.get("gates") or {}).get("resume")
    if resume:
        from tools.live_check_resume import resume_lines

        print(*resume_lines(resume), sep="\n")
    if summary.get("expect") in EDIT_EXPECTS:
        print_edit_session(summary)
        return
    if summary.get("expect") == "exit":
        print(f"settings session exit: {summary['gates'].get('exit')}")
        for failure in summary["failures"]:
            print(f"FAIL settings session: {failure}")
        return
    for row in summary["cycles"]:
        print(f"settings session cycle {row['index']}: identities after={row['identities_equal_after']} "
              f"open={row['identities_equal_open']}, store marker {row['store_marker'][0]} -> {row['store_marker'][1]}, "
              f"generation {row['generation'][0]}->{row['generation'][1]}, total {row['total_ms']} ms, "
              f"private {row['private_mb'][0]}->{row['private_mb'][1]} MB, tracked {row['tracked'][0]}->{row['tracked'][1]}, "
              f"frozen {row['frozen'][0]}->{row['frozen'][1]}")
    gates = summary["gates"]
    for item in gates.get("browse_census", ()):
        close = item["close"] or {}
        if item["tab_key"] or close.get("decision") == "rebuild":
            print(f"settings session census: cycle {item['index']} tab={item['tab_key']} browsed={item['browsed']} "
                  f"close={close.get('decision')} reasons={close.get('reasons')} writes={item['writes']}")
    print(f"settings session ({summary.get('expect')}): A1 {gates.get('A1', {})}")
    print(f"settings session: A9 {gates.get('A9', {})}")
    if "negative_control" in gates:
        print(f"settings session negative control: {gates['negative_control']}")
    for failure in summary["failures"]:
        print(f"FAIL settings session: {failure}")
