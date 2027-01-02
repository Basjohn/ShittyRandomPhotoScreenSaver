"""One program of ours started and ended in a process of its own, and the order of its steps (``test_app_start.py``).

``app_start_child.py <entry file> <argument> ...`` prints ``RESULT`` and ``{"code": ..., "steps": [...]}``, with whose
exit handlers were registered before the process's last act (``core/process_end.py``) as ``before_last_act``. The owners
of the steps are watched as they are called (``sys.setprofile``), never the file that calls them, so the same recorder
reads the order before and after a step has moved to another file. Nothing is replaced but what would show something or
needs a computer set up for it: the engine and its pictures, the tray icon, the displays' power, Settings.
"""
from __future__ import annotations

import atexit
import ctypes
import json
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# A step is a function of its owner (the file's name without ``.py``, the function) under the word it is told by.
OWNERS = {
    ("native_threads", "configure_native_thread_pools"): "thread pools",
    ("bootstrap", "configure_quick_environment"): "render loop",
    ("logger", "set_forced_log_dir"): "log folder",
    ("logger", "clear_logs_for_fresh_start"): "fresh logs",
    ("logger", "setup_logging"): "logging",
    ("frame_trace", "start_frame_trace"): "frame trace",
    ("qt_message_capture", "install_qt_message_capture"): "Qt's messages",
    ("experiment_flags", "activate_experiment_flags"): "flags",
    ("crash_capture", "enable_diagnostic_crash_capture"): "crash capture",
    ("admission", "admit"): "own sounds",
    ("source_head", "log_source_head"): "source head",
    ("bootstrap", "configure_quick_graphics"): "graphics",
    ("screen_labels", "follow_screens"): "screens",
    ("app_icon", "application_icon"): "icon",
    ("image_decode", "configure_qt_decode_cap"): "decode limit",
    ("native_threads", "retain_qt_gui_pool_threads"): "picture threads",
    ("font_registration", "ensure_custom_fonts"): "fonts",
    ("bootstrap", "start_app_backend"): "backend",
    ("application_kernel", "start"): "kernel",
    ("application_kernel", "end"): "-kernel",
    ("bounded_dns", "close_network_admission"): "-network",
    ("frame_trace", "close_frame_trace"): "-frame trace",
    ("persistence", "flush_and_close_settings_persistence"): "-settings",
    ("bootstrap", "leave_compiles_behind"): "-compiles",
    ("qt_message_capture", "flush_qt_message_capture"): "-Qt's messages",
    ("logger", "flush_logging"): "-log flushed",
    ("logger", "flush_and_close_logging"): "-logging",
    ("crash_capture", "close_diagnostic_crash_capture"): "-crash capture",
}
QT = {
    "setHighDpiScaleFactorRoundingPolicy": "scale rounding",
    "setApplicationName": "name",
    "setOrganizationName": "organisation",
    "setApplicationVersion": "version",
    "setWindowIcon": "window icon",
    "setQuitOnLastWindowClosed": "last window",
}

steps: list[str] = []
exit_handlers: list[str] = []


def _watch_the_exit(register=atexit.register) -> None:
    def watched(handler, *arguments, **named):
        exit_handlers.append(getattr(handler, "__module__", "") or "")
        return register(handler, *arguments, **named)

    atexit.register = watched


def _say(word: str) -> None:
    for module, loaded in (("numpy", "numpy"), ("PySide6.QtCore", "Qt")):
        if module in sys.modules and loaded not in steps:
            steps.append(loaded)
    core = sys.modules.get("PySide6.QtCore")
    if core is not None and "the application" not in steps and core.QCoreApplication.instance() is not None:
        steps.append("the application")
    steps.append(word)


def _watch(frame, event, called) -> None:
    if event == "call":
        word = OWNERS.get((Path(frame.f_code.co_filename).stem, frame.f_code.co_name))
    elif event == "c_call":
        word = QT.get(getattr(called, "__name__", ""))
    else:
        return
    if word is not None:
        _say(word)
    if word == "kernel":
        _keep_out_the_displays()


def _keep_out_the_displays() -> None:
    from core import display_power

    display_power.create_display_power_backend = lambda *_a, **_k: display_power.InertDisplayPowerBackend("a test")


class _Engine:
    """The engine as ``main.run_screensaver`` sees it, on a real kernel."""

    no_pictures = False
    _pending_runtime_destruction_barrier = None
    _on_settings_requested = restore_from_minimized = lambda self, *_a: None

    def __init__(self, kernel) -> None:
        self.kernel = kernel

    def initialize(self) -> bool:
        self.kernel.start()
        return True

    def start(self) -> bool:
        return True

    def stop(self, reason: str = "") -> None:
        from PySide6.QtCore import QCoreApplication

        self.kernel.end(reason=reason)
        QCoreApplication.quit()


def _stand_ins(entry: str) -> None:
    if sys.platform == "win32":
        winmm = ctypes.windll.winmm
        for name, word in (("timeBeginPeriod", "timer"), ("timeEndPeriod", "-timer")):
            setattr(winmm, name, lambda period, real=getattr(winmm, name), word=word: (_say(word), real(period))[1])
    if entry == "main_player.py":
        return
    import main                                 # what it loads at its head is recorded, too
    from core.sources import readiness

    readiness.has_image_sources = lambda _settings: True
    main.ScreensaverEngine = _Engine
    main.ApplicationKernel.show_tray = lambda *_a, **_k: None
    main.run_config_session = lambda _app, _target=None: (_say("Settings"), (0, False))[1]


def run(entry: str, arguments: list[str]) -> int:
    sys.path.insert(0, str(ROOT))
    sys.argv = [entry, *arguments]
    sys.setprofile(_watch)
    _stand_ins(entry)
    sys.argv = [str(ROOT / entry), *arguments]
    try:
        if entry == "main.py":                  # the module the stand-ins are in, not a second one
            return sys.modules["main"].main()
        runpy.run_path(str(ROOT / entry), run_name="__main__")
    except SystemExit as leave:
        return leave.code
    finally:
        sys.setprofile(None)
    return 0


if __name__ == "__main__":
    _watch_the_exit()
    code = run(sys.argv[1], sys.argv[2:])
    from rendering.quick.bootstrap import active_quick_backend

    backend = active_quick_backend()
    print("RESULT " + json.dumps({"code": code, "steps": steps,
                                  "before_last_act": exit_handlers[:exit_handlers.index("core.process_end")],
                                  "backend": [backend.requested, backend.requested_by]}), flush=True)
