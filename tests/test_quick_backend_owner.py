"""The one Qt Quick backend owner and the Vulkan rehearsal path (D10, D6; N2.7).

In process: the owner's choice and its remembered starts (no Qt application is created or changed). In subprocesses
(the graphics API is process-wide): the real product window on Vulkan, hosted on the native core's device, the
start-up fallback to OpenGL before any window exists, and which failures send the next start to OpenGL. No
window is ever shown (N5.2h): a probe's first presented frame is its window's frameSwapped edge, emitted by the probe;
the frames themselves are the hidden-host harnesses' and the lead's display runs'. The subprocess tests
need the built module (``release/native_module``, a GitHub build) and skip without it.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from rendering.native import loader
from rendering.quick import bootstrap

ROOT = Path(__file__).resolve().parents[1]
from tests._native_module import BUILT as MODULE_BUILT, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT
needs_module = pytest.mark.skipif(not BUILT, reason=f"{NOT_BUILT} (only GitHub builds it)")
#: Windows' recovery: a failed Vulkan start runs on OpenGL; one that could show no picture is remembered by a record.
#: Linux refuses a failed selected API instead, with no record and no fallback (``start_quick_backend``,
#: ``_choose_quick_backend``); ``test_a_module_that_cannot_load_refuses_the_linux_start`` holds that.
windows_fallback = pytest.mark.skipif(sys.platform != "win32", reason="Linux refuses a failed selected API: no "
                                      "OpenGL fallback and no start record (rendering/quick/bootstrap.py)")


@pytest.fixture(autouse=True)
def _fresh_owner():
    # The owner's state is process-wide; these tests change only its record keeping, never the Qt graphics API.
    saved = bootstrap._owner
    bootstrap.reset_quick_backend_for_testing()
    yield
    bootstrap._owner = saved


@pytest.fixture
def windows_backend_policy(monkeypatch):
    # Select the Windows policy without changing sys.platform for Qt or pytest.
    class WindowsSys:
        platform = "win32"

        def __getattr__(self, name):
            return getattr(sys, name)

    monkeypatch.setattr(bootstrap, "sys", WindowsSys())


def _records(state_dir: Path) -> list[dict]:
    """Every record there is, whichever product's."""
    folder = state_dir / bootstrap.START_RECORD_FOLDER
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.rglob("*.json"))]


def _write(state_dir: Path, name: str, record: dict, product: str = "") -> Path:
    folder = state_dir / bootstrap.START_RECORD_FOLDER / product
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{bootstrap.START_RECORD_PREFIX}{name}.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


# ------------------------------------------------------------------------------------------------- the choice, in process


def test_without_a_request_the_owner_runs_vulkan_the_default_and_keeps_no_record():
    # Vulkan is the default and OpenGL only its fallback: a start nobody asked a backend of (a harness, a tool) runs
    # Vulkan, the Graphics Backend setting's canonical default, without reading the setting or keeping a start record.
    from core.settings.render_backend import render_backend_default

    chosen = bootstrap._choose_quick_backend(None, None)
    assert chosen == bootstrap.QuickBackend() == bootstrap.active_quick_backend()
    assert (chosen.api, chosen.requested, chosen.reason, chosen.qt_graphics_api) == ("vulkan", "vulkan", "", "Vulkan")
    assert chosen.api == render_backend_default() and bootstrap.quick_backend_api() == "vulkan"
    assert chosen.requested_by == "default" and bootstrap._owner.record is None


def test_the_switch_is_the_request_when_none_is_named(tmp_path):
    from core.diagnostics import experiment_flags as ef

    ef.activate_experiment_flags(ef.parse_experiment_flags(["main.py", f"{ef.GRAPHICS_BACKEND_FLAG}=vulkan"]))
    try:
        assert bootstrap._choose_quick_backend(None, tmp_path).api == "vulkan"
    finally:
        ef.override_active_flags_for_testing(None)


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_vulkan_request_records_one_pending_start_for_this_process(tmp_path):
    chosen = bootstrap._choose_quick_backend("vulkan", tmp_path)
    assert (chosen.api, chosen.requested, chosen.fell_back, chosen.qt_graphics_api) == ("vulkan", "vulkan", False,
                                                                                        "Vulkan")
    [record] = _records(tmp_path)
    assert record["state"] == "pending" and record["pid"] == os.getpid() and record["backend"] == "vulkan"
    with pytest.raises(ValueError):
        bootstrap._choose_quick_backend("metal", tmp_path)


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_failed_start_sends_the_next_start_to_opengl_once_and_says_why(tmp_path, caplog):
    _write(tmp_path, "1", {"backend": "vulkan", "state": "failed", "pid": 1, "started": "2026-11-13T01:00:00+00:00",
                           "reason": "vkCreateDevice: VK_ERROR_INITIALIZATION_FAILED"})
    with caplog.at_level("ERROR"):
        chosen = bootstrap._choose_quick_backend("vulkan", tmp_path)
    loud = [r for r in caplog.records if "Starting on OpenGL instead of Vulkan" in r.getMessage()]
    assert len(loud) == 1 and loud[0].levelname == "ERROR"            # a fallback is never a quiet warning
    assert (chosen.api, chosen.requested, chosen.fell_back) == ("opengl", "vulkan", True)
    assert "VK_ERROR_INITIALIZATION_FAILED" in chosen.reason and "2026-11-13T01:00:00" in chosen.reason
    assert _records(tmp_path) == []                                    # read once: the start after tries Vulkan
    assert bootstrap._choose_quick_backend("vulkan", tmp_path).api == "vulkan"


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_pending_start_whose_process_is_gone_did_not_complete(tmp_path):
    # This pid is alive but was created at another time: the recorded process is gone (a reused pid).
    _write(tmp_path, "2", {"backend": "vulkan", "state": "pending", "pid": os.getpid(), "process_created": 1.0,
                           "started": "2026-11-13T02:00:00+00:00", "reason": ""})
    chosen = bootstrap._choose_quick_backend("vulkan", tmp_path)
    assert chosen.api == "opengl" and "ended before its first frame" in chosen.reason


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_pending_start_of_a_running_process_is_another_start_and_left_alone(tmp_path):
    live = _write(tmp_path, "3", {"backend": "vulkan", "state": "pending", "pid": os.getpid(),
                                  "process_created": bootstrap._process_created(os.getpid()),
                                  "started": "2026-11-13T03:00:00+00:00", "reason": ""})
    assert bootstrap._choose_quick_backend("vulkan", tmp_path).api == "vulkan"
    assert live.is_file()


@pytest.mark.usefixtures("windows_backend_policy")
def test_an_unreadable_record_counts_as_a_start_that_did_not_complete(tmp_path):
    folder = tmp_path / bootstrap.START_RECORD_FOLDER
    folder.mkdir(parents=True)
    (folder / f"{bootstrap.START_RECORD_PREFIX}9.json").write_text("{torn", encoding="utf-8")
    assert bootstrap._choose_quick_backend("vulkan", tmp_path).api == "opengl"


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_clean_quit_or_the_first_frame_completes_the_start(tmp_path):
    bootstrap._choose_quick_backend("vulkan", tmp_path)
    assert len(_records(tmp_path)) == 1
    bootstrap._on_about_to_quit()
    assert _records(tmp_path) == []
    bootstrap.reset_quick_backend_for_testing()
    bootstrap._choose_quick_backend("vulkan", tmp_path)
    bootstrap._complete_start("first frame presented")
    assert _records(tmp_path) == []


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_recorded_failure_survives_the_clean_quit_that_follows_it(tmp_path):
    bootstrap._choose_quick_backend("vulkan", tmp_path)
    bootstrap._record_failed_start("forced")
    bootstrap._on_about_to_quit()
    [record] = _records(tmp_path)
    assert record["state"] == "failed" and record["reason"] == "forced"


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_normal_interpreter_exit_forgets_a_pending_start_and_keeps_a_failure(tmp_path):
    # The atexit hook (a return, sys.exit or an exception before Qt's quit edge): the start did not crash.
    bootstrap._choose_quick_backend("vulkan", tmp_path)
    bootstrap._forget_at_normal_exit()
    assert _records(tmp_path) == []
    bootstrap.reset_quick_backend_for_testing()
    bootstrap._choose_quick_backend("vulkan", tmp_path)
    bootstrap._record_failed_start("forced")
    bootstrap._forget_at_normal_exit()
    assert [record["state"] for record in _records(tmp_path)] == ["failed"]


def _product_state(tmp_path: Path, monkeypatch) -> Path:
    """The product's state folder, redirected into ``tmp_path`` (never the operator's)."""
    from core.settings import storage_paths

    product = tmp_path / "product_state"
    product.mkdir()
    monkeypatch.setattr(storage_paths, "get_state_dir", lambda profile=None: product)
    return product


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_start_that_died_sends_only_its_own_product_to_opengl(tmp_path, monkeypatch):
    from core import product as products

    state = _product_state(tmp_path, monkeypatch)
    runs = [products.DASHBOARD]
    monkeypatch.setattr(products, "current_product", lambda: runs[0])
    bootstrap._choose_quick_backend("vulkan", None, product_start=True)
    record, bootstrap._owner.record = bootstrap._owner.record, None
    assert record.parent == state / bootstrap.START_RECORD_FOLDER / "Dashboard"
    died = json.loads(record.read_text(encoding="utf-8"))
    record.write_text(json.dumps({**died, "process_created": 1.0}), encoding="utf-8")       # as after a crash
    for product in (products.SCREENSAVER, products.PLAYER):
        runs[0] = product
        assert bootstrap._choose_quick_backend("vulkan", None, product_start=True).api == "vulkan", product.name
        assert bootstrap._drop_start_record()
    runs[0] = products.DASHBOARD
    assert bootstrap._choose_quick_backend("vulkan", None, product_start=True).api == "opengl"
    assert bootstrap._choose_quick_backend("vulkan", None, product_start=True).api == "vulkan"       # once
    assert bootstrap._drop_start_record()


@pytest.mark.usefixtures("windows_backend_policy")
def test_a_caller_other_than_the_product_start_reads_and_keeps_no_product_record(tmp_path, monkeypatch):
    # 29 Nov: a tool run on Vulkan wrote a pending record into the operator's folder (and could eat a real one).
    product = _product_state(tmp_path, monkeypatch)
    crash = _write(product, "1", {"backend": "vulkan", "state": "failed", "pid": 1,
                                  "started": "2026-11-29T00:00:00+00:00", "reason": "TEST INPUT"}, "Screensaver")
    chosen = bootstrap._choose_quick_backend("vulkan", None)
    assert (chosen.api, chosen.fell_back) == ("vulkan", False)          # no fallback: a tool's failure is its own
    assert sorted((product / bootstrap.START_RECORD_FOLDER).rglob("*.json")) == [crash]
    assert _records(product)[0]["reason"] == "TEST INPUT"               # the product's crash record is not consumed
    assert bootstrap._owner.record is None
    # The product start still reads it (and is sent to OpenGL once).
    bootstrap.reset_quick_backend_for_testing()
    assert bootstrap._choose_quick_backend("vulkan", None, product_start=True).api == "opengl"
    assert _records(product) == []


def test_the_test_suite_resolves_the_state_folder_inside_its_own_data_root():
    # conftest redirects %APPDATA% before anything resolves the data root; a test that reaches the product's state
    # folder (a product start, a record without its own folder) lands there, never in the operator's.
    from core.platform_paths import user_roaming_root
    from core.settings import storage_paths

    test_root = (ROOT / "tests_tmp_appdata").resolve()
    assert user_roaming_root().resolve() == test_root
    assert storage_paths.resolve_app_data_dir().is_relative_to(test_root)
    assert storage_paths.get_state_dir().resolve().is_relative_to(test_root)


@pytest.mark.usefixtures("windows_backend_policy")
def test_hosting_a_window_on_opengl_hosts_it_on_the_core_or_degrades_that_window_alone(qt_app, caplog, monkeypatch):
    # N5.2h: OpenGL windows are hosted on the native core too (its frame driver records the background layer); with no
    # core there is nothing to host on. Audit item 6: a window the core refuses shows the degraded display alone (one
    # error for it), never a quit, and the core stays loaded: the next window is hosted, and the started process never
    # reloads a core for a hidden host once it runs the degraded display.
    from PySide6.QtQuick import QQuickWindow

    attached: list = []

    class Host:
        def __init__(self, handle):
            self.handle, self.closed = handle, False

        def close(self):
            return {}

    class Core:
        refuse: set = set()

        def attach_host(self, window):
            if window in self.refuse:
                raise RuntimeError("refused")
            attached.append(window)
            return Host(10 + len(attached))

    monkeypatch.setattr(bootstrap._owner, "backend", bootstrap.QuickBackend("opengl", "opengl"))   # the subject: OpenGL
    refused, other = QQuickWindow(), QQuickWindow()            # never shown: no frame, no device
    try:
        assert bootstrap._owner.backend.api == "opengl"
        assert bootstrap.host_quick_window(refused) is None and bootstrap.degraded_reason() == ""   # no core yet
        assert bootstrap.window_hosted(refused) is False
        core = bootstrap._owner.core = Core()
        core.refuse = {refused}
        with caplog.at_level("ERROR"):
            assert bootstrap.host_quick_window(refused) is None
            assert bootstrap.host_quick_window(refused) is None
        assert len([r for r in caplog.records if "Degraded display on one window" in r.getMessage()]) == 1
        assert bootstrap.window_hosted(refused) is False and bootstrap.degraded_reason() == ""
        assert bootstrap._owner.core is core                    # the process keeps its core ...
        host = bootstrap.host_quick_window(other)               # ... and the next window is hosted on it
        assert isinstance(host, Host) and attached == [other] and bootstrap._owner.window_hosts == {11: host}
        assert bootstrap.window_hosted(other) is True
        # One-way: a started process with no core runs the degraded display; a hidden host never reloads one.
        bootstrap._owner.core, bootstrap._owner.started = None, True
        loads: list = []
        original = bootstrap.load_native_core
        bootstrap.load_native_core = lambda: loads.append(1)
        try:
            with pytest.raises(RuntimeError, match="degraded display"):
                bootstrap.native_hidden_host(16, 16)
        finally:
            bootstrap.load_native_core = original
        assert loads == [] and bootstrap._owner.core is None
    finally:
        refused.deleteLater()
        other.deleteLater()
        qt_app.processEvents()


def test_a_refused_windows_background_takes_no_native_layer_and_another_windows_does(qt_app, monkeypatch):
    # Audit item 6: the layer of an item in a window the core refused is not made (its degraded display); an item in
    # a hosted window of the same process gets its layer from the core that stays loaded.
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from rendering.quick.render import native_background

    made: list = []
    monkeypatch.setattr(native_background, "NativeBackgroundLayer", lambda core, item: made.append(item) or "layer")
    bootstrap._owner.core = object()
    refused, hosted = QQuickWindow(), QQuickWindow()            # never shown
    try:
        bootstrap._owner.unhosted_windows.add(refused)
        items = []
        for window in (refused, hosted):
            item = QQuickItem()
            item.setParentItem(window.contentItem())
            items.append(item)
        with pytest.raises(RuntimeError, match="not hosted"):
            native_background.attach_native_background(items[0], "opengl")
        assert native_background.attach_native_background(items[1], "opengl") == "layer" and made == [items[1]]
    finally:
        refused.deleteLater()
        hosted.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("admitted", [False, True])
def test_gpu_pass_timing_is_switched_on_and_drained_only_when_admitted(admitted, monkeypatch, qt_app):
    # N2.6's admission: --gpu-pass-timing with a frame trace. The window is never shown (no frame, no device).
    from PySide6.QtQuick import QQuickWindow
    from core.diagnostics import experiment_flags as ef
    import core.performance.frame_trace as frame_trace
    import rendering.native.gpu_timing as gpu_timing
    from rendering.native.frame_work import NAMES
    from types import SimpleNamespace

    calls: list = []

    class Host:
        handle, closed = 7, False

        def state(self):
            return {}                                   # no device has answered yet

        def set_gpu_timer(self, enabled=True, **_controls):
            calls.append(("timer", enabled))

        def gpu_samples(self):
            return ("sample",)

        def set_phase_stamps(self, enabled=True):
            calls.append(("stamps", enabled))

        def phase_stamps(self):
            return [], 0

        def work_counts(self):
            calls.append(("work",))
            return SimpleNamespace(frames=0, total=dict.fromkeys(NAMES, 0))

        def close(self):
            return {}

    sink = object()
    monkeypatch.setattr(frame_trace, "current_frame_trace", lambda: sink)
    monkeypatch.setattr(gpu_timing, "write_to_frame_trace",
                        lambda to, samples, *, screen_index: calls.append(("drain", to is sink, tuple(samples))))
    argv = ["main.py", ef.GPU_PASS_TIMING_FLAG] if admitted else ["main.py"]
    ef.activate_experiment_flags(ef.parse_experiment_flags(argv))
    bootstrap._owner.backend = bootstrap.QuickBackend("vulkan", "vulkan")
    bootstrap._owner.core = type("Core", (), {"attach_host": lambda self, window: Host()})()
    window = QQuickWindow()
    try:
        bootstrap.host_quick_window(window)
        window.frameSwapped.emit()
        qt_app.processEvents()
        timing = [call for call in calls if call[0] in ("timer", "drain")]
        assert timing == ([("timer", True), ("drain", True, ("sample",))] if admitted else [])
        # Visualizer_Proofs 7, a stall's kind: a frame trace switches the C++ phase stamps on whether or not the GPU timer is admitted.
        assert [call for call in calls if call[0] == "stamps"] == [("stamps", True)]
        # What the core recorded is counted always; the trace takes it at a presented frame.
        assert calls.count(("work",)) == 1
        # Step 8.0: Qt's whole frame is timed too (its QRhi created with EnableTimestamps), only when admitted.
        assert window.graphicsConfiguration().timestampsEnabled() is admitted
    finally:
        ef.override_active_flags_for_testing(None)
        window.deleteLater()
        qt_app.processEvents()


@pytest.mark.parametrize("traced", (False, True))
def test_the_performance_text_never_takes_the_frame_traces_samples(traced, monkeypatch):
    from types import SimpleNamespace

    timers: list = []
    host = SimpleNamespace(handle=73, set_gpu_timer=timers.append, gpu_samples=lambda: ["sample"])
    monkeypatch.setattr(bootstrap._owner, "text_timed_hosts", set())
    monkeypatch.setattr(bootstrap, "_existing_window_host", lambda window: window and host)
    monkeypatch.setattr(bootstrap, "_gpu_pass_timing_sink", lambda: object() if traced else None)
    for _second in range(3):
        assert bootstrap.window_gpu_samples("hosted") == (() if traced else ("sample",))
    assert timers == ([] if traced else [True])                 # set once: each setting begins the core's timer anew
    assert bootstrap.window_gpu_samples(None) == ()


# ------------------------------------------------------------------------------------------ the real process, subprocesses

@pytest.mark.skipif(sys.platform != "win32", reason="Windows keeps its existing Vulkan error routing")
def test_windows_vulkan_host_does_not_install_the_linux_surface_failure_receiver(monkeypatch, qt_app):
    from PySide6.QtQuick import QQuickWindow
    from types import SimpleNamespace
    import shiboken6

    def unexpected(window):
        raise AssertionError("Linux surface failure receiver constructed on Windows")

    host = SimpleNamespace(handle=31, close=lambda: None, state=dict)
    bootstrap._owner.backend = bootstrap.QuickBackend("vulkan", "vulkan")
    bootstrap._owner.core = SimpleNamespace(attach_host=lambda window: host)
    monkeypatch.setattr(bootstrap, "_connect_linux_vulkan_failure", unexpected)
    monkeypatch.setattr(bootstrap, "_admit_gpu_pass_timing", lambda *args: None)
    window = QQuickWindow()  # no native handle, module or rendered frame
    try:
        assert bootstrap.host_quick_window(window) is host
        assert bootstrap._owner.window_hosts[host.handle] is host
    finally:
        shiboken6.delete(window)

_PRELUDE = r'''
import json
import os
import sys
from pathlib import Path

from rendering.quick import bootstrap

state_dir = Path(sys.argv[1])
step = sys.argv[2]


def records():
    folder = state_dir / bootstrap.START_RECORD_FOLDER
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []


def emit(report, code=0):
    print("PROBE " + json.dumps(report), flush=True)
    os._exit(code)
'''

_WINDOW = r'''
from PySide6.QtCore import QObject, Qt, QTimer, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow
from rendering.quick import window as quick_window
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.window import QuickDisplayWindow

app = QGuiApplication(sys.argv)
report = {"configured_api": configured.graphics_api, "records_before_start": records()}
backend = bootstrap.start_quick_backend(**start_kwargs)
report["backend"] = [backend.api, backend.requested, backend.reason]
report["module_loaded"] = "_srpss_native_core" in sys.modules
report["core"] = bootstrap.native_core() is not None
report["degraded"] = bootstrap.degraded_reason()
report["records_after_start"] = records()
gl_validations = []
quick_window.validate_or_quit_current_opengl_context = lambda **kw: gl_validations.append(kw["reason"])
quits = []
import engine.runtime_destruction as destruction
_quit = destruction.request_application_quit
destruction.request_application_quit = lambda reason: (quits.append(reason), _quit(reason))[1]
try:
    window = QuickDisplayWindow(screen_index=0, runtime_generation=1, screen=app.primaryScreen(),
                                policy=QuickWindowPolicy())
except RuntimeError as exc:
    report["window_error"] = str(exc)
    report["quits"] = quits
    app.exec()                       # the queued quit runs (and the clean quit's edge with it)
    report["records_after_quit"] = records()
    emit(report)


class Presented(QObject):
    @Slot()
    def frame(self):
        # Queued after the owner's own completion slot (connected first, at the window's construction).
        hosts = list(bootstrap._owner.window_hosts.values())
        report["api"] = QQuickWindow.graphicsApi().name
        report["records_after_first_frame"] = records()
        report["host"] = hosts[0].state() if hosts else None
        card = ((report["host"] or {}).get("device") or {}).get("physical_device")
        report["upscalers"] = bootstrap.native_core().upscale_availability(int(card)) if card else None
        report["gl_validations"] = list(gl_validations)      # at the first frame, before the teardown
        report["quits"] = quits
        report["binding_lost"] = window.binding_loss is not None
        if step == "driver_edge":
            # A real frame on the process's core and API with no window shown: the kept hidden host's frame driver
            # records two frames (its edges counted by the core on the render thread, none with a Python thread state).
            hidden = bootstrap.native_hidden_host(64, 64)
            before = dict(hidden.state().get("driver") or {}).get("edges", 0)
            hidden.frames(2)
            driver = dict(hidden.state().get("driver") or {})
            report["hidden_api"] = hidden.state().get("graphics_api")
            report["hidden_edges"] = int(driver.get("edges", 0)) - int(before)
            report["hidden_python_edges"] = driver.get("edges_with_python_thread_state")
        window.frameSwapped.disconnect(presented.frame)
        # The decided teardown order (facts A7): the window goes first (on Vulkan its device with it), then the
        # process ends (os._exit with the Vulkan window still alive ended this probe with 0xC0000005).
        window.destroyed.connect(app.quit)
        window.deleteLater()


presented = Presented()
window.frameSwapped.connect(presented.frame, Qt.ConnectionType.QueuedConnection)
# Never shown (no probe window reaches a screen): the window's first presented frame is its frameSwapped edge, emitted
# here once the loop runs; the frames themselves are the hidden-host harnesses' and the lead's display runs'.
report["visible"] = window.isVisible()
QTimer.singleShot(0, window.frameSwapped.emit)
QTimer.singleShot(15000, lambda: emit(dict(report, timeout=True), 2))
app.exec()
hosts = list(bootstrap._owner.window_hosts.values())
report["hosts_left"] = len(hosts)
report["gl_validations_at_exit"] = gl_validations    # a scene graph initialised again before the exit would show here
emit(report)
'''


def _probe_env() -> dict:
    """The probe's environment: Qt's own Windows platform whatever the caller's is (Qt's offscreen platform has no
    Vulkan, and the probes never show a window, so they need none)."""
    env = os.environ.copy()
    env.pop("QT_QPA_PLATFORM", None)
    return env


def _probe(script: str, state_dir: Path, step: str = "", timeout: float = 90.0) -> dict:
    completed = subprocess.run([sys.executable, "-c", script, str(state_dir), step], cwd=ROOT, env=_probe_env(),
                               text=True, capture_output=True, check=False, timeout=timeout)
    lines = [line for line in completed.stdout.splitlines() if line.startswith("PROBE ")]
    assert completed.returncode == 0 and lines, completed.stdout + completed.stderr
    return json.loads(lines[-1][len("PROBE "):])


def _window_script(configure: str, start_kwargs: str = "{}") -> str:
    return _PRELUDE + configure + f"\nstart_kwargs = {start_kwargs}\n" + _WINDOW


_CONFIGURE_VULKAN = ('configured = bootstrap.configure_quick_graphics(reason="n27-probe", backend="vulkan", '
                     'start_state_dir=state_dir)\n')


@needs_module
def test_the_rehearsal_window_renders_on_the_native_core_device_and_completes_its_start(tmp_path):
    report = _probe(_window_script(_CONFIGURE_VULKAN), tmp_path, step="driver_edge")
    assert report["configured_api"] == "Vulkan" and report["backend"] == ["vulkan", "vulkan", ""]
    # A pending start record on Windows until the first frame; Linux keeps none (it never falls back).
    assert [record["state"] for record in report["records_after_start"]] == (["pending"] if sys.platform == "win32"
                                                                             else [])
    assert report["api"] == "Vulkan"
    host = report["host"]
    assert host["graphics_api"] == "vulkan" and host["attached"] and host["device_alive"]
    assert int(host["device"]["vk_device"]) != 0                    # the module's VkDevice, given before the show
    for method in ("dlss", "fsr"):            # ABI 76, 79: each upscaler asked off the GUI thread from the device's start
        answer = report["upscalers"][method]
        assert {"available", "why"} <= set(answer) <= {"available", "why", "pending"}
        assert isinstance(answer["available"], bool)
        assert answer.get("pending") or (answer["why"] == "") == answer["available"]   # answered: a reason where missing
    assert report["visible"] is False                                # never shown
    # A real frame on the core's Vulkan device: the hidden host's driver counted both edges, off the Python thread.
    assert report["hidden_api"] == "vulkan" and report["hidden_edges"] == 2 and report["hidden_python_edges"] == 0
    assert report["records_after_first_frame"] == []                 # the first presented frame completed the start
    assert report["gl_validations"] == [] and report["quits"] == []  # no OpenGL check on a Vulkan window
    assert report["hosts_left"] == 0                                  # the destroyed window closed its host
    assert report["binding_lost"] is False and report["gl_validations_at_exit"] == []


#: N5.2h: the default path (OpenGL) in its own process with no window ever shown: the start loads the native core, the
#: product window is hosted on it at its construction, and its destruction closes the host; no start record is kept.
_DEFAULT_PATH = r'''
configured = bootstrap.configure_quick_graphics(reason="n52h-default", start_state_dir=state_dir)
from PySide6.QtGui import QGuiApplication
from rendering.quick.state import QuickWindowPolicy
from rendering.quick.window import QuickDisplayWindow

app = QGuiApplication(sys.argv[:1])
start = {}
if step == "no_module":
    start = {"load_core": lambda: __import__("rendering.native", fromlist=["load"]).load(state_dir / "no_module")}
backend = bootstrap.start_quick_backend(**start)
report = {"configured_api": configured.graphics_api, "backend": [backend.api, backend.requested, backend.reason],
          "module_loaded": "_srpss_native_core" in sys.modules, "core": bootstrap.native_core() is not None,
          "degraded": bootstrap.degraded_reason()}
window = QuickDisplayWindow(screen_index=0, runtime_generation=1, screen=app.primaryScreen(), policy=QuickWindowPolicy())
hosts = list(bootstrap._owner.window_hosts.values())
report["hosts"] = len(hosts)
report["host"] = hosts[0].state() if hosts else None
report["visible"] = window.isVisible()
window.destroyed.connect(app.quit)
window.deleteLater()
app.exec()
report["hosts_left"] = len(bootstrap._owner.window_hosts)
report["records"] = records()
emit(report)
'''


@needs_module
def test_the_default_path_loads_the_native_core_and_hosts_its_windows_without_a_record(tmp_path):
    report = _probe(_PRELUDE + _DEFAULT_PATH, tmp_path)
    assert report["configured_api"] == "Vulkan" and report["backend"] == ["vulkan", "vulkan", ""]   # the default
    assert report["module_loaded"] is True and report["core"] is True and report["degraded"] == ""
    assert report["hosts"] == 1 and report["host"]["kind"] == "window" and report["host"]["attached"]
    assert report["visible"] is False and report["hosts_left"] == 0      # never shown; destroyed closes the host
    assert report["records"] == []                                       # the start completed: no record is left


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' core-less degraded display; Linux refuses a start "
                    "without its core")
def test_the_default_path_without_a_module_runs_the_degraded_display(tmp_path):
    (tmp_path / "no_module").mkdir()
    report = _probe(_PRELUDE + _DEFAULT_PATH, tmp_path, step="no_module")
    # The default asks for Vulkan; with no core the start falls back to OpenGL and says why (the fallback, never the
    # default), and nothing is remembered: the next start asks for Vulkan again.
    assert report["configured_api"] == "Vulkan" and report["backend"][:2] == ["opengl", "vulkan"]
    assert "not built" in report["backend"][2]
    assert report["core"] is False and "did not load" in report["degraded"]
    assert report["hosts"] == 0 and report["visible"] is False
    assert report["records"] == []


_PLAIN_START = r'''
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

app = QGuiApplication(sys.argv)
report = {"before": QQuickWindow.graphicsApi().name}
early = QQuickWindow() if step == "a_window_first" else None
try:
    report["backend"] = bootstrap.start_quick_backend().api
except RuntimeError as exc:
    emit(dict(report, refused=str(exc)))
report["windows"] = QQuickWindow.graphicsApi().name
hidden = bootstrap.native_hidden_host(64, 64)
hidden.frames(1)
report["host"] = hidden.state().get("graphics_api")
bootstrap.close_native_hidden_host()
emit(report)
'''


@needs_module
def test_a_start_nobody_configured_draws_on_the_api_the_owner_reports(tmp_path):
    """R-314: a script that never called configure_quick_graphics had an owner on Vulkan and Qt's windows on Direct3D,
    where the core has no compile threads: Concrete Rain's capture compiled the whole mode in one hidden frame."""
    report = _probe(_PRELUDE + _PLAIN_START, tmp_path)
    assert report["before"] != "Vulkan"                               # Qt's own choice, or this proves nothing
    assert (report["backend"], report["windows"], report["host"]) == ("vulkan", "Vulkan", "vulkan")


@needs_module
def test_a_start_after_a_window_on_another_api_is_refused_not_left_on_it(tmp_path):
    report = _probe(_PRELUDE + _PLAIN_START, tmp_path, step="a_window_first")
    assert report["before"] in report["refused"] and "before the Vulkan start" in report["refused"]


@needs_module
@windows_fallback
def test_a_module_that_cannot_load_falls_back_to_opengl_before_any_window(tmp_path):
    empty = tmp_path / "no_module"
    empty.mkdir()
    start = '{"load_core": lambda: __import__("rendering.native", fromlist=["load"]).load(Path(sys.argv[1]) / "no_module")}'
    report = _probe(_window_script(_CONFIGURE_VULKAN, start), tmp_path)
    api, requested, reason = report["backend"]
    assert (api, requested) == ("opengl", "vulkan") and "not built" in reason
    assert report["api"] == "OpenGL"                                  # the same process, set before any window
    # No core loaded: no host (the degraded display). Never shown, the window's scene graph is never initialised, so
    # its OpenGL context check (at that edge) does not run here.
    assert report["host"] is None and report["visible"] is False
    assert report["binding_lost"] is False and report["gl_validations_at_exit"] == []
    assert report["records_after_first_frame"] == []
    # This process showed its pictures, so nothing is remembered: the next start asks for Vulkan again.
    nxt = _probe(_PRELUDE + _CONFIGURE_VULKAN + 'emit({"api": configured.graphics_api, '
                 '"reason": bootstrap.active_quick_backend().reason, "records": records()})\n', tmp_path)
    assert nxt["api"] == "Vulkan" and nxt["reason"] == ""
    assert [record["state"] for record in nxt["records"]] == ["pending"]



@pytest.mark.skipif(sys.platform != "linux", reason="Linux's own start contract; Windows falls back instead")
def test_a_module_that_cannot_load_refuses_the_linux_start(tmp_path):
    """Linux refuses a failed selected API: the start raises with the reason, asks the application to quit, and makes
    no window; it keeps no start record, so the next start tries the same API again."""
    empty = tmp_path / "no_module"
    empty.mkdir()
    start = '{"load_core": lambda: __import__("rendering.native", fromlist=["load"]).load(Path(sys.argv[1]) / "no_module")}'
    completed = subprocess.run([sys.executable, "-c", _window_script(_CONFIGURE_VULKAN, start), str(tmp_path), ""],
                               cwd=ROOT, env=_probe_env(), text=True, capture_output=True, check=False, timeout=90.0)
    output = completed.stdout + completed.stderr
    assert completed.returncode != 0 and "Linux vulkan start refused" in output and "not built" in output, output
    assert not [line for line in completed.stdout.splitlines() if line.startswith("PROBE ")]   # no window was made
    assert not list(tmp_path.rglob(f"{bootstrap.START_RECORD_PREFIX}*"))                 # no start record kept


def test_the_products_start_keeps_closed_windows_devices_for_the_next_ones():
    """ABI 88: destroying a device waits for the driver's own background compiles (10 to 16 s when a layout loads during
    Concrete Rain), so the product keeps it. Asked for once the instance exists, before any window."""
    import inspect

    start = inspect.getsource(bootstrap.start_quick_backend)
    assert 0 < start.index("created = core.vulkan_instance()") < start.index(
        "core.keep_window_devices(_KEPT_WINDOW_DEVICES)") < start.index("_owner.core = core\n")
    assert bootstrap._KEPT_WINDOW_DEVICES >= 4                         # a display each, and one still compiling


_FORCED_DEVICE_FAILURE = r'''{"load_core": lambda: NoInstance(__import__("rendering.native", fromlist=["load"]).load(
    bootstrap._native_module_dir()))}


class NoInstance:
    """The real core, with the process instance never created: the module's device creation then fails for real."""

    def __init__(self, core):
        self._core = core

    def vulkan_instance(self, **_kwargs):
        return {"ok": True}

    def __getattr__(self, name):
        return getattr(self._core, name)
'''


@needs_module
@windows_fallback
def test_a_forced_device_failure_quits_before_any_frame_and_the_next_start_runs_opengl(tmp_path):
    # start_kwargs is assigned before NoInstance is defined; its lambda runs only inside start_quick_backend.
    script = _PRELUDE + _CONFIGURE_VULKAN + "\nstart_kwargs = " + _FORCED_DEVICE_FAILURE + _WINDOW
    report = _probe(script, tmp_path)
    assert report["backend"] == ["vulkan", "vulkan", ""]              # the start itself succeeded ...
    assert "native core's device" in report["window_error"]           # ... the device did not
    assert "no Vulkan process instance" in report["window_error"]     # the module's own refusal, not a Python one
    assert report["quits"] == ["quick_backend_window_host_failed"]
    [record] = report["records_after_quit"]                           # the clean quit did not erase the failure
    assert record["state"] == "failed" and "no Vulkan process instance" in record["reason"]

    nxt = _probe(_window_script(_CONFIGURE_VULKAN), tmp_path)
    assert nxt["configured_api"] == "OpenGL" and nxt["api"] == "OpenGL"
    assert "no Vulkan process instance" in nxt["backend"][2]
    # N5.2h: the OpenGL start loads the core too (the native background on both APIs).
    assert nxt["module_loaded"] is True and nxt["records_after_first_frame"] == []

    again = _probe(_window_script(_CONFIGURE_VULKAN), tmp_path)        # the one after tries Vulkan again
    assert again["api"] == "Vulkan" and again["records_after_first_frame"] == []


_NO_VULKAN_INSTANCE = r'''{"load_core": lambda: RefusedInstance(__import__("rendering.native", fromlist=["load"]).load(
    bootstrap._native_module_dir()))}


class RefusedInstance:
    """The real core, whose Vulkan instance creation is refused: the module loaded, only its Vulkan instance failed."""

    def __init__(self, core):
        self._core = core

    def vulkan_instance(self, **_kwargs):
        return {"ok": False, "error": "forced instance refusal"}

    def __getattr__(self, name):
        return getattr(self._core, name)
'''


@needs_module
@windows_fallback
def test_a_vulkan_start_whose_instance_fails_runs_native_opengl_with_the_core_it_loaded(tmp_path):
    # bootstrap.start_quick_backend: the module loaded but its Vulkan instance did not; the process falls back to
    # OpenGL before any window and keeps the core (native OpenGL, never the degraded display).
    script = _PRELUDE + _CONFIGURE_VULKAN + "\nstart_kwargs = " + _NO_VULKAN_INSTANCE + _WINDOW
    report = _probe(script, tmp_path, step="driver_edge")
    api, requested, reason = report["backend"]
    assert (api, requested) == ("opengl", "vulkan") and "forced instance refusal" in reason
    assert report["api"] == "OpenGL" and report["core"] is True and report["degraded"] == ""
    host = report["host"]
    assert host is not None and host["kind"] == "window" and host["attached"]       # hosted on the core it loaded
    assert report["hidden_api"] == "opengl" and report["hidden_edges"] == 2 and report["hidden_python_edges"] == 0
    assert report["records_after_first_frame"] == []                  # not remembered: the next start asks for Vulkan
    assert report["quits"] == [] and report["hosts_left"] == 0 and report["visible"] is False


@needs_module
@windows_fallback
def test_a_start_that_dies_before_its_first_frame_sends_the_next_start_to_opengl(tmp_path):
    # As a driver crashing at device creation leaves it: the process ends with its start pending.
    died = subprocess.run([sys.executable, "-c", _PRELUDE + _CONFIGURE_VULKAN + "os._exit(3)\n", str(tmp_path), ""],
                          cwd=ROOT, env=_probe_env(), text=True, capture_output=True, check=False, timeout=60)
    assert died.returncode == 3, died.stderr
    assert [record["state"] for record in _records(tmp_path)] == ["pending"]
    nxt = _probe(_window_script(_CONFIGURE_VULKAN), tmp_path)
    assert nxt["configured_api"] == "OpenGL" and "ended before its first frame" in nxt["backend"][2]
    assert nxt["api"] == "OpenGL"


#: A process that ends before Qt's quit edge (no application: PREVIEW's return, the invalid --exit-after's exit 2, an
#: exception before app.exec), its data root redirected to the test's folder. ``tool`` is any caller but the product
#: start asking for Vulkan; ``crash`` ends as a hard crash or a kill does (no atexit).
_ENDS_BEFORE_QUIT = r'''
import os
import sys

from rendering.quick import bootstrap

step = sys.argv[1]
configured = bootstrap.configure_quick_graphics(reason="record-exit", backend="vulkan", from_setting=step != "tool")
print("API " + configured.graphics_api, flush=True)
if step == "crash":
    os._exit(3)
if step == "sysexit":
    sys.exit(2)
if step == "raise":
    raise RuntimeError("an exception before app.exec")
'''


def _end_before_quit(tmp_path: Path, step: str) -> tuple[subprocess.CompletedProcess, Path]:
    appdata = tmp_path / "appdata"
    env = _probe_env()
    env["APPDATA"] = env["XDG_CONFIG_HOME"] = str(appdata)
    product = appdata / "SRPSS" / "state"
    if step == "tool":
        _write(product, "1", {"backend": "vulkan", "state": "failed", "pid": 1,
                              "started": "2026-11-29T00:00:00+00:00", "reason": "TEST INPUT"}, "Screensaver")
    ended = subprocess.run([sys.executable, "-c", _ENDS_BEFORE_QUIT, step], cwd=ROOT, env=env, text=True,
                           capture_output=True, check=False, timeout=90)
    return ended, product


@pytest.mark.parametrize("step, code", [("return", 0), ("sysexit", 2), ("raise", 1)])
def test_a_product_start_that_ends_normally_before_the_quit_edge_leaves_no_pending_record(tmp_path, step, code):
    ended, product = _end_before_quit(tmp_path, step)
    assert ended.returncode == code and "API Vulkan" in ended.stdout, ended.stdout + ended.stderr
    assert _records(product) == []                                     # nothing crashed: the next start runs Vulkan


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' Vulkan start records; Linux keeps none (it never "
                    "changes the selected API after a failed start)")
def test_a_hard_crash_before_the_first_frame_still_leaves_its_start_pending(tmp_path):
    ended, product = _end_before_quit(tmp_path, "crash")
    assert ended.returncode == 3, ended.stdout + ended.stderr
    [record] = _records(product)
    assert record["state"] == "pending"


def test_a_vulkan_tool_neither_writes_nor_consumes_the_products_records(tmp_path):
    ended, product = _end_before_quit(tmp_path, "tool")
    assert ended.returncode == 0 and "API Vulkan" in ended.stdout, ended.stdout + ended.stderr
    assert [record["reason"] for record in _records(product)] == ["TEST INPUT"]


_EXIT = r'''
import threading
import shiboken6
from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

configured = bootstrap.configure_quick_graphics(reason="n27-exit", backend="vulkan", start_state_dir=state_dir)
app = QApplication(sys.argv[:1])
bootstrap.start_quick_backend()
from engine import engine_lifecycle
from engine.screensaver_engine import EngineState
from rendering.quick.runtime import QuickDisplayRuntime
from rendering.quick.scene_controller import QuickSceneFactory
from rendering.quick.state import QuickWindowPolicy

factory = QuickSceneFactory()
# The display manager is the runtime's one owner: the probe holds it in one place the teardown empties, so no global
# of the probe keeps the generation alive and the lifecycle barrier proves its drain (it timed out on this global).
held = {"runtime": QuickDisplayRuntime(screen_index=0, runtime_generation=1, screen=app.primaryScreen(),
                                       scene_factory=factory,
                                       window_policy=QuickWindowPolicy(always_on_top=False, blank_cursor=False))}
window = held["runtime"].window


class Manager(QObject):
    """The display manager's teardown contract around the one real runtime: cleanup begins its retirement."""
    _runtime_generation = 1

    def collect_runtime_retirement_roots(self):
        return [held["runtime"], window], []

    def get_display_count(self):
        return 1

    def cleanup(self):
        held.pop("runtime").close_runtime()


from engine.application_kernel import ApplicationKernel


class Engine(QObject):
    """engine_lifecycle.stop's collaborators (the stop, the teardown and the finalization are the real ones)."""
    stopped = Signal()

    def __init__(self):
        super().__init__()
        self._state = EngineState.RUNNING
        self._running = True
        self.display_manager = Manager()
        self.kernel = ApplicationKernel()
        self.thread_manager = self.resource_manager = self._process_supervisor = None
        self._pending_runtime_destruction_barrier = None
        self._terminal_shutdown_requested = False
        self._rotation_timer = None
        self._runtime_generation = 1
        self._instance_lock = threading.Lock()

    def _get_state(self):
        return self._state

    def _transition_state(self, target, expected_from=()):
        self._state = target
        return True

    def _advance_runtime_generation(self, _reason):
        self._runtime_generation += 1


import core.windows.reddit_helper_runtime as reddit_helper_runtime
reddit_helper_runtime.clear_session_ticket = lambda **_kwargs: False
engine = Engine()
report = {}
# The order the stop ends in: the window's destruction (the Quick retirement drained) against the quit request.
order = []
window.destroyed.connect(lambda *_: order.append("window_destroyed"))
import engine.runtime_destruction as destruction
_quit = destruction.request_application_quit
destruction.request_application_quit = lambda reason: (order.append("quit"), _quit(reason))[1]


class Presented(QObject):
    @Slot()
    def frame(self):
        window.frameSwapped.disconnect(presented.frame)
        report["api"] = QQuickWindow.graphicsApi().name
        if step == "stop":
            engine_lifecycle.stop(engine, exit_app=True, reason="cli_exit_after")       # what --exit-after runs
        else:
            # The negative control: the stop before the fix. Its barrier was a replacement one (the reason was not
            # "application_exit"), which cancels itself under terminal shutdown, so the stop finalized and quit at once.
            engine._terminal_shutdown_requested = True
            engine_lifecycle.teardown_display_runtime(engine, reason="cli_exit_after", terminal=False)
            engine_lifecycle._run_stop_finalization(engine, True)


presented = Presented()
window.frameSwapped.connect(presented.frame, Qt.ConnectionType.QueuedConnection)
report["visible"] = window.isVisible()       # never shown: the frame edge is emitted once the loop runs
QTimer.singleShot(0, window.frameSwapped.emit)
QTimer.singleShot(15000, lambda: emit(dict(report, timeout=True), 2))
app.exec()
report["window_alive_at_loop_end"] = shiboken6.isValid(window)
report["hosts_left"] = len(bootstrap._owner.window_hosts)
report["order"] = order
print("PROBE " + json.dumps(report), flush=True)
sys.exit(0)          # a normal interpreter exit, never os._exit: the process's own end is what is tested
'''


@needs_module
@pytest.mark.parametrize("step", ["stop", "old_stop"])
def test_an_exiting_stop_releases_the_vulkan_window_and_the_process_exits_cleanly(step, tmp_path):
    # Lead's run, 14 Nov: --exit-after on Vulkan ended with 0xC0000005, its window still alive when the loop ended.
    # The probe's window is never shown (N5.2h: no probe window on a screen). The fixed stop quits only once the Quick
    # retirement drained (the window destroyed first); the old stop (the negative control) requested the quit before
    # the window was destroyed. Its crash needed a window rendering on the device, so its exit code is not judged.
    completed = subprocess.run([sys.executable, "-c", _PRELUDE + _EXIT, str(tmp_path), step], cwd=ROOT,
                               env=_probe_env(), text=True, capture_output=True, check=False, timeout=60)
    lines = [line for line in completed.stdout.splitlines() if line.startswith("PROBE ")]
    assert lines, completed.stdout + completed.stderr
    report = json.loads(lines[-1][len("PROBE "):])
    assert report["api"] == "Vulkan" and "timeout" not in report and report["visible"] is False
    if step == "stop":
        assert report["order"] == ["window_destroyed", "quit"]
        assert report["window_alive_at_loop_end"] is False and report["hosts_left"] == 0
        assert completed.returncode == 0, completed.stderr
        # The drain is proved, not timed out (the probe's own global once kept one QuickDisplayRuntime live).
        assert "[LIFECYCLE_BARRIER] timeout" not in completed.stderr, completed.stderr[-1500:]
    else:
        assert report["order"][0] == "quit"


@needs_module
def test_the_hidden_host_is_created_once_per_process_and_kept(tmp_path):
    # Facts J1: on OpenGL Qt's threaded render control keeps 2 handles and 1 USER object per create and destroy, so the
    # host is kept on every backend; here on the default, Vulkan.
    script = _PRELUDE + r'''
configured = bootstrap.configure_quick_graphics(reason="n27-hidden", start_state_dir=state_dir)
from PySide6.QtGui import QGuiApplication
app = QGuiApplication(sys.argv)
bootstrap.start_quick_backend()
first = bootstrap.native_hidden_host(64, 48)
again = [bootstrap.native_hidden_host(64, 48) for _ in range(5)]
core = bootstrap._owner.core
report = {"same": all(host is first for host in again), "created": bootstrap._owner.hidden_hosts_created,
          "live_hosts": core.live_hosts(), "api": first.state()["graphics_api"]}
try:
    bootstrap.native_hidden_host(32, 32)
    report["other_size"] = "accepted"
except ValueError as exc:
    report["other_size"] = str(exc)
report["live_hosts_after"] = core.live_hosts()
try:
    bootstrap.native_hidden_host(64, 48, timestamps=True)       # a timed host is another host: refused while kept
    report["timed_while_kept"] = "accepted"
except ValueError as exc:
    report["timed_while_kept"] = str(exc)
bootstrap.close_native_hidden_host()                            # a tool's --cost: the kept host closed first
timed = bootstrap.native_hidden_host(64, 48, timestamps=True)
report["timed"] = {"created": bootstrap._owner.hidden_hosts_created, "live_hosts": core.live_hosts(),
                   "first_closed": first.closed, "kept": bootstrap.native_hidden_host(64, 48, timestamps=True) is timed}
from PySide6.QtCore import QTimer
QTimer.singleShot(0, app.quit)
app.exec()                           # the application's quit edge closes the kept host (its render thread with it)
report["closed_at_quit"] = first.closed and timed.closed
report["live_hosts_at_exit"] = core.live_hosts()
emit(report)
'''
    report = _probe(script, tmp_path)
    assert report["same"] is True and report["created"] == 1
    assert report["live_hosts"] == report["live_hosts_after"] == 1
    assert report["api"] == "vulkan" and "created once and kept" in report["other_size"]
    assert "created once and kept" in report["timed_while_kept"]
    assert report["timed"] == {"created": 2, "live_hosts": 1, "first_closed": True, "kept": True}
    assert report["closed_at_quit"] is True and report["live_hosts_at_exit"] == 0


# Where a hidden host of the native core may be created (facts J1: every other user goes through the owner).
_HIDDEN_HOST_OWNER = "rendering/quick/bootstrap.py"            # native_hidden_host: created once per process, kept
_HIDDEN_HOST_PRIMITIVE = "rendering/native/loader.py"          # NativeCore.hidden_host itself
# The core's own proof harnesses, each one bounded child process per backend, whose rounds measure a host's own
# creation, timestamps setting or teardown (host_check's lifecycle rounds are how J1 was found), or a content's draw on
# its own validated device and host (N2.5's Spectrum, N2.9's generic mode: the Vulkan child creates the instance with
# validation before its host, which the owner's host never has).
_HIDDEN_HOST_HARNESSES = frozenset({
    "native/core/python/host_check.py",
    "native/core/python/timer_check.py",
    "native/core/python/composite_check.py",
    "native/core/python/spectrum_check.py",
    "native/core/python/generic_mode_check.py",
    "native/core/python/fullscreen_pass_check.py",
    "native/core/python/job_service_check.py",
    "native/core/python/background_layer_check.py",
    "native/core/python/backdrop_pyramid_check.py",
    "native/core/python/transition_route_check.py",     # its hosts through background_layer_check._host
    "native/core/python/devcurve_check.py",
    "native/core/python/bubble_cost_matrix.py",         # its 4K-class cost hosts (one per card shape and ratio)
    "native/core/python/device_loss_check.py",          # N3.6: its forced losses rebuild a host's own QRhi and device
    "native/core/python/scene_target_check.py",
    "native/core/python/mesh_buffer_check.py",
    "tools/spectrum_corner_probe.py",                   # loads an explicit old/candidate core (--module-dir): the owner's product core would defeat it
    "tools/visualizer_replay/native_stream_player.py",  # rule (b) harness: replays a take's delivery stream on each backend
    "tools/visualizer_replay/owner_render_parity.py",   # --native --api vulkan: one kept host per process (e7a304d59)
    "native/core/python/post_stage_check.py",
    # N5.6's core children, the same shape as mesh_buffer_check above (audit 28 Nov item 2, kept here by decision):
    # each Vulkan child creates its instance with validation before any host, and each round makes and closes hosts at
    # sizes it measures (EB's card-sized and margin hosts), which the owner's one kept, never-rebuilt, unvalidated host
    # cannot be. (bubble_check, oscilloscope_check and waveform_check lost their cost rounds' hosts with the Python
    # renderer: their item rounds draw on devcurve_check's.)
    "native/core/python/eb_core_check.py",
    # N3.9: the move's two displays are two same-sized hosts, one child per API with validation before any host.
    "native/core/python/storage_carry_check.py",
})
_SKIPPED_DIRS = frozenset({"tests", "release", "build", "dist", "node_modules", "__pycache__"})


def _hidden_host_creations(source: str) -> int:
    """Calls in ``source`` that create a hidden host: ``<anything>.hidden_host(...)`` or ``host_attach("hidden", ...)``."""
    import ast

    count = 0
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name == "hidden_host":
            count += 1
        elif name == "host_attach" and node.args and isinstance(node.args[0], ast.Constant) \
                and node.args[0].value == "hidden":
            count += 1
    return count


def _hidden_host_creators(root: Path) -> dict[str, int]:
    found: dict[str, int] = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if not name.startswith(".") and name not in _SKIPPED_DIRS]
        for name in files:
            if not name.endswith(".py"):
                continue
            path = Path(folder) / name
            try:
                count = _hidden_host_creations(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            if count:
                found[path.relative_to(root).as_posix()] = count
    return found


def test_every_hidden_host_user_goes_through_the_owner():
    """Facts J1: outside the core's proof harnesses, the owner's ``native_hidden_host`` is the one place a hidden host
    is created (once per process, counted by ``hidden_hosts_created``); a user creating its own would create one per
    use. The test above counts the owner's creations."""
    creators = _hidden_host_creators(ROOT)
    assert creators.get(_HIDDEN_HOST_OWNER) == 1
    unexpected = set(creators) - {_HIDDEN_HOST_OWNER, _HIDDEN_HOST_PRIMITIVE} - _HIDDEN_HOST_HARNESSES
    assert not unexpected, f"hidden hosts created outside the owner (use bootstrap.native_hidden_host): {unexpected}"


def test_the_creation_scan_finds_a_direct_hidden_host_negative_control(tmp_path):
    (tmp_path / "rendering" / "quick").mkdir(parents=True)
    (tmp_path / "rendering" / "quick" / "bootstrap.py").write_text("host = core.hidden_host(1, 1)\n", encoding="utf-8")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "capture.py").write_text(
        "def grab(core):\n    a = core.hidden_host(64, 48)\n    b = module.host_attach('hidden', 0, 1, 1)\n",
        encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("core.hidden_host(1, 1)\n", encoding="utf-8")
    assert _hidden_host_creators(tmp_path) == {"rendering/quick/bootstrap.py": 1, "tools/capture.py": 2}
