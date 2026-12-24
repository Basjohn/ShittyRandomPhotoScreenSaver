"""
Shared pytest fixtures for screensaver tests.

Chunked test execution:
  Use ``python tests/run_chunked.py --chunks 32 --jobs 3 --log`` for
  duration-balanced batches, with separate processes and a per-batch timeout.
  Each test file belongs to exactly one batch. Direct ``pytest tests/``
  remains a single process. Use ``--isolated`` only for diagnostics.
"""
import os
import pytest
import sys
import time
import uuid
from pathlib import Path

# The data roots are the tests' own before anything can resolve them (the Quick bootstrap below included): no test
# run reads or writes the operator's %APPDATA%\SRPSS (its settings, caches or state, e.g. the Vulkan start records).
ROOT = Path(__file__).resolve().parents[1]
TEST_APPDATA = ROOT / "tests_tmp_appdata"
TEST_LOCALAPPDATA = ROOT / "tests_tmp_localappdata"
TEST_APPDATA.mkdir(parents=True, exist_ok=True)
TEST_LOCALAPPDATA.mkdir(parents=True, exist_ok=True)
os.environ["APPDATA"] = str(TEST_APPDATA)
os.environ["LOCALAPPDATA"] = str(TEST_LOCALAPPDATA)
# Linux resolves the same roots from XDG base directories (core/platform_paths.py);
# isolate them identically so no test run touches the real ~/.config or ~/.local.
if not sys.platform.startswith("win"):
    TEST_SHARED_DATA = ROOT / "tests_tmp_shareddata"
    TEST_SHARED_DATA.mkdir(parents=True, exist_ok=True)
    os.environ["XDG_CONFIG_HOME"] = str(TEST_APPDATA)
    os.environ["XDG_STATE_HOME"] = str(TEST_LOCALAPPDATA)
    os.environ["XDG_DATA_HOME"] = str(TEST_SHARED_DATA)

# So are the logs: a test that arms the hang watchdog or starts logging writes here, never beside the product's own
# (14 Dec: three test headers in the operator's live run and its evidence zip). A test of the default folder clears it.
TEST_LOGS = ROOT / "tests_tmp_logs"
TEST_LOGS.mkdir(parents=True, exist_ok=True)
from core.logging.logger import set_forced_log_dir

set_forced_log_dir(TEST_LOGS)

# No test process runs where the operator sees its windows, on either system, and it is the process that is kept away,
# not its windows: nobody can list every popup, tooltip, message box and child process a test's product code opens.
# Linux: a private display (tools/linux_pytest.py's Xvfb). A run that inherited the desktop's Wayland socket or its own X
# display (WSLg: WAYLAND_DISPLAY=wayland-0, DISPLAY=:0) is refused before the first Qt application exists.
# Windows: the shared test desktop (tools/private_desktop.py), which a run started on the user's desktop moves to itself
# (``pytest_cmdline_main``).
if sys.platform.startswith("linux"):
    from tools.linux_headless import visible_desktop_reason

    _visible_desktop = visible_desktop_reason(os.environ)
    if _visible_desktop:
        pytest.exit(f"refusing to run Linux tests on the visible desktop: {_visible_desktop}; run them through "
                    "tools/linux_pytest.py (a private Xvfb display)", returncode=4)


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config):
    """On the user's desktop this process only starts itself on the test desktop, waits and passes the exit status on:
    no application, no collection, no test. Output and Ctrl+C go straight to the run (pytest's capture is off here)."""
    if sys.platform == "win32":
        from tools.private_desktop import on_the_users_desktop, rerun_on_the_test_desktop

        if on_the_users_desktop():
            return rerun_on_the_test_desktop()
    return None


def _refuse_the_users_desktop() -> None:
    """This file was loaded too late to move the process (a run started from another folder's tests)."""
    if sys.platform == "win32":
        from tools.private_desktop import on_the_users_desktop

        if on_the_users_desktop():
            pytest.exit("refusing to open test windows on the user's desktop: name the test files under tests/ on the "
                        "command line, so that the run can move to the test desktop", returncode=4)


from PySide6.QtWidgets import QApplication

from core.diagnostics.experiment_flags import GRAPHICS_BACKEND_FLAG, GRAPHICS_BACKENDS

_PROCESS_QT_APPLICATION = None


def _start_the_process_qt(backend: str | None) -> None:
    """The process's Qt, as the product starts it: the Quick graphics contract before the first application (or Qt's
    Windows default, D3D11, would exercise a renderer production never runs), the process's one QApplication, then
    the backend owner's start (``start_quick_backend``: on Vulkan the native core and its instance, so every window is
    hosted on the core's device; on OpenGL the core loaded for the background family).

    ``backend`` is the run's ``--graphics-backend`` (the product's own diagnostic switch); unset, the product default
    decides: Vulkan. No file needs an OpenGL process: each check whose subject is the fallback starts its own OpenGL
    child process or GL context (Qt fixes the backend once a process). A test whose subject depends on what the run
    can draw states it (``run_on``, ``vulkan_run``).

    The one application is a QApplication, made before any test can make another kind. Qt allows one application per
    process and never replaces it: a test that ran first and made its own QGuiApplication (``QGuiApplication.instance()
    or QGuiApplication(...)``, a common shape for GL-only tests and the tools they drive) left every later QWidget
    without a QApplication, and Qt's fatal "Cannot create a QWidget without QApplication" killed the process with no
    traceback (exit 127 in Git Bash, 0xC0000409 natively; 1D.13, 14 Nov). A QApplication is a QGuiApplication, so those
    tests run unchanged on this one."""
    global _PROCESS_QT_APPLICATION
    from rendering.quick.bootstrap import configure_quick_graphics
    from tools.tool_backend import start_tool_backend

    if QApplication.instance() is None:
        configure_quick_graphics(backend=backend, reason="pytest-conftest")
    _PROCESS_QT_APPLICATION = QApplication.instance() or QApplication(sys.argv[:1])
    start_tool_backend()


# ---------------------------------------------------------------------------
# Stale-test reconciliation — CLOSED (2026-09-05 test-truth audit)
# ---------------------------------------------------------------------------
# The former deferred skip list is fully reconciled. Of the 16 previously
# ignored modules: 13 whole-file pre-cutover fossils were deleted (they imported
# removed subsystems — rendering.widget_manager / display_widget /
# gl_compositor_pkg, widgets.spotify_bars_gl_overlay, etc.) and 3 were repaired
# and restored to normal collection (test_widget_import_dormancy: dropped the two
# deleted legacy-host probes; test_logging_routing: dropped the deleted
# gl_programs.program_cache test; test_f0_5_shadow_controls: negative-control
# guards now skip source files the cutover deleted). No module needs skipping.
# See the 2026-09-05 reconciliation section in Docs/TestSuite.md.
collect_ignore: list[str] = []

# Linux-only tests (tests/test_linux_*.py) are neither collected from a directory
# nor run when named explicitly off Linux (Docs/Guardrails/Linux_Compatibility.md §7).
from tools.impacted_tests import LINUX_ONLY_TEST_GLOB, runs_on_this_platform  # noqa: E402

collect_ignore_glob: list[str] = [] if sys.platform.startswith("linux") else [LINUX_ONLY_TEST_GLOB]


# ---------------------------------------------------------------------------
# Chunked-suite support
# ---------------------------------------------------------------------------

def pytest_addoption(parser):
    parser.addoption("--chunk", type=int, default=None,
                     help="1-indexed chunk number to run (requires --total-chunks)")
    parser.addoption("--total-chunks", type=int, default=None,
                     help="Total number of chunks the suite is split into")
    parser.addoption("--display-disruptive", action="store_true", default=False,
                     help="Also run tests that open full display windows (QuickDisplayWindow.show_on_screen), on the test "
                          "desktop like every other window. Only when directly relevant.")
    parser.addoption(GRAPHICS_BACKEND_FLAG, default=None, choices=GRAPHICS_BACKENDS,
                     help="This process's Qt Quick backend (the product's own switch). Unset, the product default "
                          "decides (Vulkan).")


# ---------------------------------------------------------------------------
# Guards on production classes, installed the moment their module is imported (at collection, or lazily inside a
# test or inside production code), so no test can reach the guarded call unguarded.
# ---------------------------------------------------------------------------
import importlib.abc

_POST_IMPORT_GUARDS: dict = {}


class _GuardLoader(importlib.abc.Loader):
    """Delegates to the real loader, then installs the module's guard."""

    def __init__(self, loader, install):
        self._srpss_loader = loader
        self._srpss_install = install

    def create_module(self, spec):
        return self._srpss_loader.create_module(spec)

    def exec_module(self, module):
        self._srpss_loader.exec_module(module)
        self._srpss_install(module)

    def __getattr__(self, name):           # get_source, get_resource_reader, ...
        return getattr(self._srpss_loader, name)


class _GuardFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        install = _POST_IMPORT_GUARDS.get(name)
        if install is None:
            return None
        for finder in sys.meta_path:
            if finder is self or not hasattr(finder, "find_spec"):
                continue
            spec = finder.find_spec(name, path, target)
            if spec is not None:
                if spec.loader is not None:
                    spec.loader = _GuardLoader(spec.loader, install)
                return spec
        return None


def _guard_on_import(name: str, install) -> None:
    _POST_IMPORT_GUARDS[name] = install
    if not any(isinstance(finder, _GuardFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, _GuardFinder())
    module = sys.modules.get(name)
    if module is not None:
        install(module)


# Full display windows (operator, 7 Nov, when tests still ran on his desktop: "a test that causes a blue screen and a black
# screen ... it disrupts my entire display ecosystem"). A test reaching QuickDisplayWindow.show_on_screen - directly or
# through production code - is skipped unless the run asks for --display-disruptive. The window never shows.
# The refusal is an ordinary error inside production (``DisplayWindowBlocked``), so production's own show-failure path
# retires what it already started (the Visualizer's non-daemon logical runtime among it); the test is then reported
# as skipped (``pytest_runtest_makereport``). A ``pytest.skip`` raised in here escaped every ``except Exception`` and
# abandoned a running runtime: ``test_s_hotkey_workflow.py`` then never exited (7 Nov).
_DISPLAY_GUARD = {"allowed": False, "nodeid": "", "blocked": None}


class DisplayWindowBlocked(RuntimeError):
    """A test reached ``QuickDisplayWindow.show_on_screen`` without --display-disruptive."""


# The refusal's log record must not keep the refused runtime alive. Production's show-failure path logs the error
# with ``exc_info`` and the exception as an argument; production's queued handler snapshots every record without its
# traceback (``core/logging/logger.py:_snapshot_log_record``), but pytest's log capture keeps the record itself for the
# whole test. Its traceback's frames chain back (``f_back``) to ``DisplayManager.initialize_displays``, whose locals
# hold every display unit it built, so a runtime-destruction barrier waiting for those units timed out and reached
# the real ``QCoreApplication.exit(1)`` (``test_s_hotkey_workflow.py``, 7 Nov). Records about the guard's own refusal
# are detached the way production detaches them: the traceback is rendered to text, the exception to its message.
# Every other record keeps its ``exc_info`` for tests that inspect it.
def _install_display_guard_record_detach() -> None:
    import logging
    import traceback

    previous = logging.getLogRecordFactory()
    if getattr(previous, "_srpss_display_guard_detach", False):
        return

    def detach_display_guard_refusals(*args, **kwargs):
        record = previous(*args, **kwargs)
        exc_info = record.exc_info
        if exc_info and isinstance(exc_info[1], DisplayWindowBlocked):
            record.exc_text = "".join(traceback.format_exception(*exc_info)).rstrip()
            record.exc_info = None
        if isinstance(record.args, tuple) and any(isinstance(arg, DisplayWindowBlocked) for arg in record.args):
            record.args = tuple(str(arg) if isinstance(arg, DisplayWindowBlocked) else arg for arg in record.args)
        return record

    detach_display_guard_refusals._srpss_display_guard_detach = True
    logging.setLogRecordFactory(detach_display_guard_refusals)


_install_display_guard_record_detach()


def _install_display_window_guard(module) -> None:
    window = module.QuickDisplayWindow
    if getattr(window.show_on_screen, "_srpss_guard", False):
        return
    original = window.show_on_screen

    def guarded_show_on_screen(self, *args, **kwargs):
        if not _DISPLAY_GUARD["allowed"]:
            message = (f"{_DISPLAY_GUARD['nodeid']} would show a real display window; "
                       "run it only when directly relevant, with --display-disruptive")
            _DISPLAY_GUARD["blocked"] = message
            raise DisplayWindowBlocked(message)
        return original(self, *args, **kwargs)

    guarded_show_on_screen._srpss_guard = True
    window.show_on_screen = guarded_show_on_screen


# Modal popups (7 Nov): an unpatched StyledPopup.exec() shows a real modal dialog on the operator's screen and blocks
# the test forever (a Studio that failed to open under the GL-less offscreen platform hung for minutes in its error
# popup). A test that expects a popup patches StyledPopup.exec itself; any other popup is answered as dismissed, never
# shown, and fails the test at teardown with its title and message.
_POPUP_GUARD = {"shown": []}


def _install_popup_guard(module) -> None:
    popup = module.StyledPopup
    if getattr(popup.exec, "_srpss_guard", False):
        return

    def guarded_exec(self, *args, **kwargs):
        _POPUP_GUARD["shown"].append(f"{getattr(self, '_title', '')}: {getattr(self, '_message', '')}")
        return 0

    guarded_exec._srpss_guard = True
    popup.exec = guarded_exec


# The installed product's theme folder (%ProgramData%\SRPSS\themes) holds whatever this machine's user put there, and
# the conversion of older themes reads every theme root there is. A test sees an empty one unless it names its own.
_MACHINE_SHARED = os.environ.get("PROGRAMDATA")


def _install_theme_root_guard(module) -> None:
    original = module._installed_themes_directory
    if getattr(original, "_srpss_guard", False):
        return

    def installed_themes_directory():
        if sys.platform.startswith("win") and os.environ.get("PROGRAMDATA") == _MACHINE_SHARED:
            return ROOT / "tests_tmp_shareddata" / "SRPSS" / "themes"
        return original()

    installed_themes_directory._srpss_guard = True
    module._installed_themes_directory = installed_themes_directory


class _OwnClipboard:
    """A test's clipboard. Windows has one for the whole session, the test desktop included: a Studio's copied frame and
    a copied Steam id replaced what the operator had copied while he worked (23 Dec)."""

    def __init__(self) -> None:
        self._held: dict = {}

    def setText(self, text, *_mode) -> None:
        self._held = {"text": str(text)}

    def text(self, *_mode) -> str:
        return self._held.get("text", "")

    def setImage(self, image, *_mode) -> None:
        self._held = {"image": image}

    def image(self, *_mode):
        from PySide6.QtGui import QImage

        return self._held.get("image", QImage())


# A link queued in %ProgramData%\SRPSS opens in the operator's browser when his helper next runs. 24 Dec: a control that put
# a fault back queued a made-up page there and asked for his scheduled task, and an ordinary test wrote the launch record
# the saver reads before it wakes the helper. The queue is the tests' own, and no test starts a helper.
def _install_link_queue_guard(module) -> None:
    base = ROOT / "tests_tmp_shareddata" / "SRPSS"
    module._BASE_DIR, module._QUEUE_DIR, module._SIGNAL_DIR = base, base / "url_queue", base / "helper_signals"


def _install_link_helper_guard(module) -> None:
    from types import SimpleNamespace

    def refused(command, *_args, **_kwargs):
        raise RuntimeError(f"a test reached the start of the link helper: {command}")

    module.subprocess = SimpleNamespace(run=refused, Popen=refused)


def _install_own_clipboard() -> None:
    from PySide6.QtGui import QGuiApplication

    own = _OwnClipboard()
    QGuiApplication.clipboard = staticmethod(lambda: own)


_install_own_clipboard()
_guard_on_import("ui.settings_theme_paths", _install_theme_root_guard)
_guard_on_import("rendering.quick.window", _install_display_window_guard)
_guard_on_import("ui.styled_popup", _install_popup_guard)
_guard_on_import("core.windows.reddit_helper_bridge", _install_link_queue_guard)
_guard_on_import("core.windows.reddit_helper_runtime", _install_link_helper_guard)


@pytest.fixture(autouse=True)
def _no_real_display_window_unless_asked(request):
    _DISPLAY_GUARD["allowed"] = bool(request.config.getoption("--display-disruptive"))
    _DISPLAY_GUARD["nodeid"] = request.node.nodeid
    _DISPLAY_GUARD["blocked"] = None
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """A test whose setup or body reached the display-window guard is reported as skipped, whatever it raised."""
    outcome = yield
    blocked = _DISPLAY_GUARD.get("blocked")
    if blocked and call.when in ("setup", "call"):
        report = outcome.get_result()
        report.outcome = "skipped"
        report.longrepr = (str(item.path), int(item.location[1] or 0), f"Skipped: {blocked}")


@pytest.fixture(autouse=True)
def _the_quick_backend_owner_is_restored():
    """A test that asks the backend owner to choose (``_choose_quick_backend``) changes the process's answer without
    starting anything; later tests then saw Vulkan-only controls in an OpenGL process. The answer is put back."""
    from rendering.quick import bootstrap

    owner = bootstrap._owner
    kept = (owner.backend, owner.missing_abilities, owner.record)
    yield
    bootstrap._owner = owner                   # a test that reset the owner (a fresh one answers Vulkan) is undone
    owner.backend, owner.missing_abilities, owner.record = kept


@pytest.fixture
def run_on(monkeypatch):
    """``run_on(api, missing)``: this process draws on ``api`` with a device known to lack ``missing``.

    What a run can draw is learnt when its Qt Quick backend starts, once a process (an unstarted one reports OpenGL), so
    whether Vulkan-only controls and presets are offered otherwise depends on which test ran first. A test whose
    subject depends on it states the run it assumes."""
    from rendering.quick import bootstrap

    def use(api: str, missing: frozenset[str] | None = frozenset()) -> None:
        monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: api)
        monkeypatch.setattr(bootstrap._owner, "missing_abilities", missing)
    return use


@pytest.fixture
def vulkan_run(run_on):
    """The product's primary run: Vulkan, with every device ability."""
    run_on("vulkan")


@pytest.fixture
def core_less_display(monkeypatch):
    """The run the degraded display belongs to: OpenGL with no native core (only the OpenGL fallback has a display
    without the core; Vulkan hosts every window on the core's device). For a contract written for a display whose item
    has no route until the test gives it one. The windows it makes are never shown, so nothing draws on the process's
    own backend; the owner's answer is put back after the test."""
    from rendering.quick import bootstrap

    monkeypatch.setattr(bootstrap._owner, "backend", bootstrap.QuickBackend("opengl", "opengl"))
    monkeypatch.setattr(bootstrap._owner, "core", None)


_DECODED_CLIPS: dict = {}


@pytest.fixture
def decode_each_clip_once(monkeypatch):
    """A Studio replay test that replays the same shipped clip many times decodes it once per process.

    ``engine_answers.extract`` decodes its whole clip on every call (about 0.8 s, most of a 1 s replay); the frames are
    immutable and the replay filters a copy, so the answers are identical. Keyed on the file's size and mtime."""
    from ui.studio import engine_answers
    real = engine_answers.load_source

    def load(source):
        text = str(source)
        if text.startswith(engine_answers.SYNTHETIC_PREFIX):
            return real(source)
        stat = Path(text).stat()
        key = (text, stat.st_size, stat.st_mtime_ns)
        if key not in _DECODED_CLIPS:
            _DECODED_CLIPS[key] = real(source)
        return _DECODED_CLIPS[key]

    monkeypatch.setattr(engine_answers, "load_source", load)


@pytest.fixture(autouse=True)
def _no_unpatched_modal_popup():
    _POPUP_GUARD["shown"].clear()
    yield
    shown, _POPUP_GUARD["shown"] = list(_POPUP_GUARD["shown"]), []
    if shown:
        pytest.fail("the test reached a real modal StyledPopup without patching StyledPopup.exec (it would show "
                    "on the operator's screen and block): " + " | ".join(shown), pytrace=False)


def pytest_collection_modifyitems(config, items):
    """Skip Linux-only tests off Linux; select a deterministic requested chunk."""

    linux_only = pytest.mark.skip(reason="Linux-only test (tests/test_linux_*.py)")
    for item in items:
        if not runs_on_this_platform(item.path):
            item.add_marker(linux_only)

    chunk = config.getoption("--chunk")
    total = config.getoption("--total-chunks")
    if chunk is None or total is None:
        return
    chunk = max(1, min(chunk, total))
    # Stable sort by nodeid so chunks are deterministic
    items.sort(key=lambda item: item.nodeid)
    per_chunk = len(items) // total
    remainder = len(items) % total
    start = 0
    for i in range(1, chunk):
        start += per_chunk + (1 if i <= remainder else 0)
    size = per_chunk + (1 if chunk <= remainder else 0)
    selected = items[start:start + size]
    deselected = [it for it in items if it not in selected]
    if deselected:
        config.hook.pytest_deselected(items=deselected)
    items[:] = selected


def _ensure_resource_packs() -> None:
    """The binary Qt resource packs are generated and gitignored (34 MB, recompressed on every asset change), so a
    fresh checkout or worktree has none and every UI import fails. A pack that is missing, or whose provenance schema
    is older than ``regen_qrc``'s (schema 2 may be zstd, which the Windows Qt refuses), is built here once from the
    manifests (``tools/regen_qrc.py``: the selected toolchain, a temporary file and an atomic replace). A current one
    is left alone without a toolchain probe (its content staleness is ``test_qt_resource_assets``'s). A build that
    fails warns and lets the session run: only the tests that need the packs fail, with the registration's message.
    Two sessions starting together may both build; the loser's publish can fail on the winner's registered file."""
    import json
    import warnings

    from tools import regen_qrc

    def needs_build(target) -> bool:
        try:
            provenance = json.loads(target.provenance_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return True
        return not target.output_path.is_file() or provenance.get("schema") != regen_qrc._PROVENANCE_SCHEMA

    targets = regen_qrc.resource_targets()
    if not any(needs_build(target) for target in targets):
        return
    try:
        regen_qrc.ensure_qrc_targets_current(python_executable=sys.executable, targets=targets)
    except regen_qrc.QrcRegenerationError as exc:
        if any(needs_build(target) for target in targets):
            warnings.warn(f"resource packs could not be built ({exc}); UI tests will fail to register them")


def pytest_sessionstart(session):
    """Keep storage-path resolution deterministic for the whole suite; build missing resource packs first."""
    _ensure_resource_packs()
    try:
        from core.settings.storage_paths import reset_module_cache
        reset_module_cache()
    except Exception:
        pass
    # The app's first settings load reads every mode's preset catalogue (index resolution) before any window; the
    # test process starts the same way, so a test that points the preset root at one mode's tree keeps the others'
    # (the canonicaliser's key used to read them all on import, and those tests leaned on it: 19 Dec). Subprocess
    # tests and the lazy-catalogue tests set their own state.
    try:
        from core.settings import visualizer_presets as presets
        for mode in presets.MODES:
            presets.get_presets(mode)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Qt exit tripwire: one real QCoreApplication.exit() poisons the whole process
# ---------------------------------------------------------------------------
# pytest never runs QCoreApplication.exec(). Outside it, exit() leaves Qt's
# per-thread quit flag set, so every later nested QEventLoop.exec() (qtbot.wait
# / waitUntil / local loops) returns at once and unrelated event-loop tests fail
# in cascade (measured: the loop's own timer never runs; only a real exec()
# clears it; quit() outside exec() is harmless). Production reaches exit(1) by
# fail-closed paths such as a replacement destruction-barrier timeout (R-53),
# which is correct there but leaves this process's Qt state untrustworthy.
# Tests that exercise those paths stub exit with monkeypatch and never reach
# the real one. Anything that does reach it stops the session right after that
# test, naming it, instead of letting later tests fail for the wrong reason.
_QT_EXIT_CODES: list[int] = []


def _install_qt_exit_tripwire() -> None:
    from PySide6.QtCore import QCoreApplication

    real_exit = QCoreApplication.exit
    if getattr(real_exit, "_srpss_exit_tripwire", False):
        return

    def exit_tripwire(returnCode: int = 0) -> None:  # noqa: N803 - Qt's name
        _QT_EXIT_CODES.append(int(returnCode))
        real_exit(returnCode)

    exit_tripwire._srpss_exit_tripwire = True
    QCoreApplication.exit = staticmethod(exit_tripwire)


_install_qt_exit_tripwire()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    """A settings disk job a test started (a preset catalogue check, ``visualizer_presets.check_presets_on_disk``, on
    the settings disk owner's thread) finishes inside that test, before its fixtures undo a redirected preset
    root: a job left running would read the next test's catalogue from the wrong folder."""
    yield
    disk = sys.modules.get("core.settings.disk_owner")
    owner = getattr(disk, "DISK_OWNER", None) if disk is not None else None
    if owner is not None and owner._thread is not None and not owner.wait_idle(60.0):
        pytest.fail(f"{item.nodeid}: a settings disk job did not finish within 60 s")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item, nextitem):
    yield
    if _QT_EXIT_CODES:
        code = _QT_EXIT_CODES[0]
        _QT_EXIT_CODES.clear()
        pytest.exit(
            f"{item.nodeid} reached the real QCoreApplication.exit({code}) (e.g. a "
            "runtime destruction-barrier timeout). Every later Qt event loop in this "
            "process would return immediately, so later results would be invalid. "
            "Fix or isolate that test, then run the remaining tests in a fresh process.",
            returncode=3,
        )


@pytest.fixture(autouse=True)
def _the_process_application_stays_the_qapplication(request):
    """Stop the session after a test that leaves anything but conftest's QApplication as the process's application.

    Qt allows one application per process and it cannot be replaced; conftest creates it at import. A different
    one (a plain QCoreApplication: later OpenGL context creation crashed with an access violation, as with
    ``test_release_media``; a QGuiApplication: a later QWidget aborted the process, 1D.13) can only appear if a test
    destroyed that one, and every later Qt test in the process would then fail far from the cause.
    """
    yield
    # Through the module-level QApplication, not a fresh ``from PySide6.QtCore import``: a test may hold a stub
    # PySide6.QtCore in sys.modules (test_qt_message_capture_contract) while this teardown runs.
    app = QApplication.instance()
    if app is not None and not isinstance(app, QApplication):
        pytest.exit(
            f"{request.node.nodeid} left a {type(app).__name__} as this process's Qt application instead of "
            "conftest's QApplication. Later QWidget or OpenGL work in this process would crash.",
            returncode=3,
        )


@pytest.fixture(autouse=True)
def _build_runner_never_touches_the_real_evidence_folder(monkeypatch, tmp_path_factory):
    """A pipeline worker clears the batch's receipts at its start: never the checkout's real build evidence."""
    runner = sys.modules.get("tools.build_runner")
    if runner is not None:
        monkeypatch.setattr(runner, "EVIDENCE_DIR", tmp_path_factory.mktemp("build_evidence_guard") / "build_evidence")
    yield


@pytest.fixture(autouse=True)
def _forget_idle_generation_cancellations():
    """Tests reuse generation numbers; a cancellation must not outlive its test.

    Only generations with no queued or scheduled work are forgotten (see
    ``forget_idle_generation_cancellations_for_tests``); production fencing is
    untouched.
    """
    yield
    manager = sys.modules.get("core.threading.manager")
    # A test may hold a stub module under this name (test_refresh_transition_gate): it has no cancellations to forget.
    forget = getattr(manager, "forget_idle_generation_cancellations_for_tests", None)
    if forget is not None:
        forget()


#: Hosted windows a process may keep between tests before the retired ones are collected. On Vulkan each hosted window
#: has its own device of the core's (D6), and a process gets about 56 (20 Dec, RTX 4090: ``vkCreateDevice`` answered
#: VK_ERROR_INITIALIZATION_FAILED at the 57th live window; destroyed windows free theirs, 120 in a row).
_HOSTED_WINDOWS_KEPT = 8


@pytest.fixture(autouse=True)
def _retired_hosted_windows_go_between_tests():
    """A test's retired Qt Quick windows go before the next test, as the product's event loop deletes them. pytest runs
    no event loop, so a retired display's window waited for its deferred deletion or the collector, and a module that
    builds a runtime per case ran the process out of Vulkan devices (``test_qtquick_custom_layout_owner``'s
    huge-world cases). Free while few windows are hosted (one count)."""
    yield
    # A test may hold a stand-in module under the owner's name (``test_runtime_destruction_native_work``).
    owner = getattr(sys.modules.get("rendering.quick.bootstrap"), "_owner", None)
    hosts = getattr(owner, "window_hosts", None)
    if not isinstance(hosts, dict) or len(hosts) <= _HOSTED_WINDOWS_KEPT:
        return
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    if len(hosts) > _HOSTED_WINDOWS_KEPT:
        gc.collect()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture(autouse=True)
def _retire_settings_stores_under_the_pytest_temp_root(tmp_path_factory):
    """One live store per resolved path is the product's contract (two managers on one file share it). A test's
    ``tmp_path`` goes with the test, and under ``tmp_path_retention_policy = failed`` pytest hands the very same path to
    the next test of that name, so a store still alive from the earlier test (held by a manager in a cycle) answered
    the later test's ``get_json_settings_store`` with the earlier test's snapshot (``shockwave_grid`` read the
    ``extruded_spectrum`` case's 0.7). A store whose file lies under the temp root ends with its test."""
    yield
    module = sys.modules.get("core.settings.json_store")
    registry = getattr(module, "_STORE_REGISTRY", None)
    if registry is None:
        return
    root = os.path.normcase(str(Path(tmp_path_factory.getbasetemp()).resolve()))
    with module._STORE_REGISTRY_LOCK:
        for key in [key for key in registry.keys() if key.startswith(root)]:
            registry.pop(key, None)


@pytest.fixture(autouse=True)
def _forget_runtime_pointer_suppression():
    """The pointer guard (``suppress_runtime_pointer_input``) is process-wide on purpose: in the product it spans a
    runtime replacement, so the NEXT runtime ignores the click burst that closed Edit or chose a menu action. Tests
    build runtimes back to back within its 700 ms, so one test's Save/Cancel or double-right Edit silently swallowed
    the next test's right-click (``menuVisible`` False, Alt gestures never beginning). A test's guard ends with it."""
    yield
    module = sys.modules.get("rendering.runtime_input")
    if module is not None:
        module.clear_runtime_pointer_input_suppression()
        module.forget_display_wake()            # the same for a test's display power edge


@pytest.fixture(autouse=True)
def _reopen_network_admission():
    """Network admission closes one way at process exit (``core.network.bounded_dns.close_network_admission``), and a
    test that shuts a real engine down calls it: every later lookup in the process was refused with "network admission
    closed for process exit" (``test_feed_dns_stall`` after an engine test in its batch, 13 Dec). A test's close ends
    with it."""
    yield
    module = sys.modules.get("core.network.bounded_dns")
    if module is not None:
        module._admission_closed.clear()


#: The operating system's own flush, before any test can replace it.
_REAL_FSYNC = os.fsync


def _fsync_that_only_checks_the_descriptor(fd) -> None:
    """``os.fsync`` for a test: a file that is not open is refused as ever, and nothing waits for the disk. The bytes
    are read back through the system's cache, so only a power cut could tell; a flush costs 10 to 40 ms and a Settings
    dialog's test makes dozens. A test about the flush itself says so: ``@pytest.mark.real_fsync``."""
    os.fstat(fd if isinstance(fd, int) else fd.fileno())


@pytest.fixture(autouse=True)
def _no_flush_waits_for_the_disk(request):
    """Set by hand and not through ``monkeypatch``: a test that undoes its own patches keeps this one."""
    held = os.fsync
    os.fsync = _REAL_FSYNC if request.node.get_closest_marker("real_fsync") else _fsync_that_only_checks_the_descriptor
    yield
    os.fsync = held


def _living_settings_dialogs() -> list:
    dialog_type = getattr(sys.modules.get("ui.settings_dialog"), "SettingsDialog", None)
    if not isinstance(dialog_type, type) or QApplication.instance() is None:
        return []
    return [widget for widget in QApplication.topLevelWidgets() if isinstance(widget, dialog_type)]


@pytest.fixture(autouse=True)
def _forget_active_theme():
    """The active theme (``ui.appearance_active``, its two projections) is one process-local authority: a test that
    builds Settings, starts an engine or applies a theme selection leaves its theme active for every later test in
    the process, whose colours then resolve through it (a System Audio OSD track read another theme's role). Each
    test starts on the default theme. Restored through the owners, so live subscribers hear it like any change.

    The Settings dialogs the test built end first. pytest runs no event loop, so a dialog a test closed or dropped
    lived on, and every reset restyled all of them: 4 to 7 s of teardown for one test (24 Dec). Only deleted, never
    closed here: closing asks and saves. A dialog older than the test (a module's own) stays."""
    before = _living_settings_dialogs()
    yield
    left = [dialog for dialog in _living_settings_dialogs() if not any(dialog is held for held in before)]
    if left:
        from PySide6.QtCore import QCoreApplication, QEvent

        for dialog in left:
            dialog.deleteLater()
        del dialog, left
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    module = sys.modules.get("ui.widget_theme_active")
    if module is not None:
        module.reset_active_widget_theme()
    module = sys.modules.get("ui.settings_theme_runtime")
    if module is not None:
        module.reset_active_settings_theme()


@pytest.fixture(autouse=True)
def _restore_process_global_theme_catalogues_and_lifecycle_window():
    """Two more process-wide authorities a test can leave behind for every later test: the theme catalogue a real
    dialog replaces (a hundred entries read from disk, where a bare process holds the built-in entry),
    and the lifecycle window a Settings pause or a runtime teardown opens (``core.diagnostics.lifecycle_window``), which
    silences stall and latency diagnostics until a reveal closes it (``test_tick_pipeline_latency`` read nothing after a
    Settings round trip). Each test ends on what it began with, restored through the owners' own names."""
    catalog = sys.modules.get("ui.appearance_catalog")
    lifecycle = sys.modules.get("core.diagnostics.lifecycle_window")
    held = None if catalog is None else (catalog._current, catalog._pending)
    held_open = None if lifecycle is None else lifecycle.is_open()
    yield
    catalog = sys.modules.get("ui.appearance_catalog")
    if catalog is not None:
        catalog._current, catalog._pending = held or (catalog.AppearanceCatalog((catalog._BUILTIN_ENTRY,)), None)
    lifecycle = sys.modules.get("core.diagnostics.lifecycle_window")
    if lifecycle is not None and held_open is False and lifecycle.is_open():
        lifecycle.close_window()


@pytest.fixture(autouse=True, scope="module")
def _no_studio_worker_outlives_its_module():
    """A module that started a Studio clip worker (``ClipLoadJob``) leaves none running: every job is cancelled or
    finished, and its whole process tree with it. Free for every other module (one counter read)."""
    def started() -> int:
        module = sys.modules.get("ui.studio.waveform_recorded_inputs")
        return module.STARTED[0] if module is not None and hasattr(module, "STARTED") else 0
    before = started()
    yield
    if started() == before:
        return
    from PySide6.QtCore import QCoreApplication
    from tests.studio_worker_probe import kill_all, surviving_workers
    from ui.studio.waveform_recorded_inputs import worker_tag
    tag = worker_tag()
    deadline = time.monotonic() + 20.0          # finished-signal handling needs the event loop
    left = surviving_workers(tag)
    while left and time.monotonic() < deadline:
        if QCoreApplication.instance() is not None:
            QCoreApplication.processEvents()
        time.sleep(0.2)
        left = surviving_workers(tag)
    if left:
        lines = [" ".join(p.cmdline()[-4:]) for p in left if p.is_running()]
        kill_all(left)
        pytest.fail(f"Studio clip workers outlived their test module: {lines}", pytrace=False)


@pytest.fixture(scope='session')
def qt_app():
    """The process's QApplication (created at conftest import)."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    yield app
    # Don't quit - causes issues with pytest


def _the_core_is_missing(exc: Exception) -> None:
    """Both lanes this suite runs on (Windows, and Debian under WSL2 with the GitHub-built module) hold a native core,
    so a module that cannot load it is a broken checkout: a failure naming the reason, never a silent skip. (Provision
    it: ``tools/worktree_prepare.py``, or the staged Linux module.)"""
    pytest.fail(f"the native core is expected on this lane and did not load: {exc}", pytrace=False)


@pytest.fixture(scope="module")
def native_core():
    """For a module that draws through the native core (the Studio's hidden surface, captures): the process's core
    (loaded at the process's start, ``_start_the_process_qt``). The hidden host is closed when the module ends: with
    no event loop its render thread would hold the interpreter's exit."""
    from rendering.quick import bootstrap

    try:
        core = bootstrap.native_core()
    except Exception as exc:  # noqa: BLE001 - reported, never skipped
        _the_core_is_missing(exc)
    yield core
    bootstrap.close_native_hidden_host()


@pytest.fixture(scope="module")
def native_core_loaded():
    """For a module that opens a Studio on a real window (``StudioWindowSurface``) without first drawing through a
    hidden host: the process's core is loaded (the process's start loads it; a probe host stands in only for a process
    that started without one). The probe host is closed at once; the core stays with the process."""
    from rendering.quick import bootstrap

    try:
        if bootstrap.native_core() is None:
            bootstrap.native_hidden_host(64, 64)
            bootstrap.close_native_hidden_host()
        core = bootstrap.native_core()
    except Exception as exc:  # noqa: BLE001 - reported, never skipped
        _the_core_is_missing(exc)
    yield core
    bootstrap.close_native_hidden_host()


# ---------------------------------------------------------------------------
# Benign cross-test Qt scene-graph teardown slot-miss filter
# ---------------------------------------------------------------------------
# Retained Quick display objects (BackgroundRenderItem / QuickSceneController)
# bind a DirectConnection ``sceneGraphInvalidated -> invalidate`` slot. When a
# retired window is torn down (lazily, whenever Python releases it), that scene
# graph invalidation can strike a sibling render item whose C++ object is already
# gone, raising ``AttributeError: Slot '<Type>::' not found``. Production guards
# this teardown ordering (rendering/quick/render/background_item.py disconnects in
# a try/except and never aborts teardown), and the operator confirms live editing
# is clean -- but across a *whole-file* Qt run pytest-qt's global excepthook
# records the stray slot-miss and escalates it to whichever unrelated test happens
# to be pumping the event loop (the victim shifts if you deselect one).
#
# Patch pytest-qt's capture hook exactly once so ONLY this specific benign pattern
# is dropped; every other exception is forwarded to the original hook unchanged,
# preserving genuine Qt-slot exception capture. This is test-harness hygiene only;
# no production behavior changes.
try:  # pragma: no cover - depends on pytest-qt being installed
    import pytestqt.exceptions as _pytestqt_exceptions

    _ORIG_EXCEPT_HOOK = _pytestqt_exceptions._except_hook

    def _is_benign_qt_teardown_slot_miss(exc_type, value) -> bool:
        if exc_type is not AttributeError:
            return False
        text = str(value)
        return text.startswith("Slot '") and "::' not found" in text

    def _filtered_except_hook(type_, value, tback, exceptions=None):
        if _is_benign_qt_teardown_slot_miss(type_, value):
            return
        _ORIG_EXCEPT_HOOK(type_, value, tback, exceptions=exceptions)

    _pytestqt_exceptions._except_hook = _filtered_except_hook
except Exception:  # pragma: no cover
    pass


# ---------------------------------------------------------------------------
# A Qt fatal message names itself before the process dies
# ---------------------------------------------------------------------------
# pytest-qt records every Qt message for the running test; a fatal one is recorded too, then Qt aborts the process
# (a fast fail: no Python traceback, no faulthandler dump, and pytest's captured output is lost). 1D.13's deaths
# ("Cannot create a QWidget without QApplication") printed nothing but exit 127. The fatal message and the running
# test are written past pytest's capture first. Only fatal messages take this path.
_RUNNING = {"config": None, "nodeid": ""}


def pytest_configure(config):
    _refuse_the_users_desktop()
    _RUNNING["config"] = config
    _start_the_process_qt(config.getoption(GRAPHICS_BACKEND_FLAG))


def pytest_report_header(config):
    from rendering.quick import bootstrap

    backend = bootstrap.active_quick_backend()
    fell_back = f" (fell back: {backend.reason})" if backend.fell_back else ""
    from core.windows.desktop_context import desktop_name

    return [f"Qt Quick backend: {backend.qt_graphics_api}{fell_back}; native core "
            f"{'loaded' if bootstrap.native_core() is not None else 'not loaded: ' + bootstrap.degraded_reason()}",
            f"desktop: {desktop_name()}"]


@pytest.fixture(autouse=True)
def _name_the_running_test_for_qt_fatal_messages(request):
    _RUNNING["nodeid"] = request.node.nodeid
    yield


try:  # pragma: no cover - depends on pytest-qt being installed
    import pytestqt.logging as _pytestqt_logging
    from PySide6.QtCore import QtMsgType as _QtMsgType

    _ORIG_QT_MESSAGE_HANDLER = _pytestqt_logging._QtMessageCapture._handle_with_context

    def _handle_with_context_reporting_fatal(self, msg_type, context, message):
        if msg_type == _QtMsgType.QtFatalMsg:
            config = _RUNNING["config"]
            capture = config.pluginmanager.getplugin("capturemanager") if config is not None else None
            if capture is not None:
                capture.suspend_global_capture(in_=False)
            sys.stderr.write(f"\nQt fatal message in {_RUNNING['nodeid']} (Qt aborts the process next): "
                             f"{message}\n")
            sys.stderr.flush()
        _ORIG_QT_MESSAGE_HANDLER(self, msg_type, context, message)

    _pytestqt_logging._QtMessageCapture._handle_with_context = _handle_with_context_reporting_fatal
except Exception:  # pragma: no cover
    pass


@pytest.fixture
def windows_platform(monkeypatch):
    """Select the Windows branch of every ``core.platform_paths.IS_WINDOWS`` decision on any OS.

    For tests that pin a Windows contract: the ``%APPDATA%``/``%PROGRAMDATA%``/
    ``%LOCALAPPDATA%`` roots (Linux ignores those variables by design) or the
    Windows-only secure-desktop URL handoff.
    """
    monkeypatch.setattr("core.platform_paths.IS_WINDOWS", True)


@pytest.fixture
def visualizer_in_process():
    """State the Visualizer's in-process path (``--viz-in-process``) for a test whose owner must tick in this process
    (a patched beat engine or tick, the logical runtime's own thread). The engine worker is the product's default on
    Windows; a test that builds the owner through the host binding without stating a path follows the platform."""
    import dataclasses

    from core.diagnostics import experiment_flags

    saved = experiment_flags.active_experiment_flags()
    experiment_flags.override_active_flags_for_testing(dataclasses.replace(saved, visualizer_engine_worker=False))
    try:
        yield
    finally:
        experiment_flags.override_active_flags_for_testing(saved)


@pytest.fixture
def settings_manager(tmp_path):
    """Create SettingsManager instance for testing."""
    from core.settings import SettingsManager
    storage_base = tmp_path / "settings"
    manager = SettingsManager(
        organization="Test",
        application=f"ScreensaverTest_{uuid.uuid4().hex}",
        storage_base_dir=storage_base,
    )
    yield manager


@pytest.fixture
def thread_manager():
    """Create ThreadManager instance for testing."""
    from core.threading.manager import ThreadManager
    manager = ThreadManager()
    yield manager
    manager.shutdown(wait=True)


@pytest.fixture
def app_shared_thread_manager():
    """A ThreadManager registered as app-shared (e.g. for sidecar readers), restored afterwards."""
    from core.threading.manager import ThreadManager
    previous = ThreadManager.get_app_shared()
    manager = ThreadManager()
    ThreadManager.set_app_shared(manager)
    yield manager
    ThreadManager.set_app_shared(previous)
    manager.shutdown(wait=True)


@pytest.fixture
def resource_manager():
    """Create ResourceManager instance for testing."""
    from core.resources import ResourceManager
    manager = ResourceManager()
    yield manager
    manager.shutdown()


@pytest.fixture
def event_system():
    """Create EventSystem instance for testing."""
    from core.events import EventSystem
    system = EventSystem()
    yield system
    system.clear()


@pytest.fixture
def temp_image(tmp_path):
    """Create a temporary test image."""
    from PySide6.QtGui import QImage, QColor
    from PySide6.QtCore import QSize
    
    # Create a simple 100x100 test image
    image = QImage(QSize(100, 100), QImage.Format.Format_RGB32)
    image.fill(QColor(255, 0, 0))  # Red
    
    image_path = tmp_path / "test_image.png"
    image.save(str(image_path))
    
    return image_path


def _retire_the_sessions_quick_windows() -> None:
    """The Qt Quick windows the session's tests left are deleted before the interpreter's exit, as the product's quit
    leaves none (R-209): the deferred deletions are delivered, then every window still alive goes, each closing its
    native host on its ``destroyed`` edge. Left to the interpreter's finalisation, every Vulkan process that had shown
    a hosted window exited with an access violation after its summary (20 Dec: exit 139 / 0xC0000005, green runs)."""
    import gc

    import shiboken6
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow

    from core import process_end
    from rendering.native import hosts
    from rendering.quick import bootstrap

    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    # The hidden hosts first: each owns its own window, which goes with its close.
    bootstrap.close_native_hidden_host()
    hosts._close_open_hidden_hosts()
    if process_end.reason():
        return                      # its window is still its render thread's; the process ends itself after its summary
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    for window in QGuiApplication.topLevelWindows():
        if isinstance(window, QQuickWindow) and shiboken6.isValid(window):
            shiboken6.delete(window)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def pytest_sessionfinish(session, exitstatus):
    """Every run, focused ones included, fails on a QML import the frozen build would refuse. The release build
    rejects it anyway; this catches it on the commit that adds it (QtQml.Models slipped through a focused run)."""
    # The process's kept hidden native host (made by the Studio's snapshots and previews, never by an event loop that
    # quits) holds a render thread that stops the interpreter's exit after the summary; the product closes it on
    # ``aboutToQuit``, a test session closes it here (``native_core`` does the same per module).
    bootstrap = sys.modules.get("rendering.quick.bootstrap")
    if bootstrap is not None:
        try:
            _retire_the_sessions_quick_windows()
            bootstrap.close_native_hidden_host()
        except Exception:  # noqa: BLE001 - a teardown that cannot close it must not hide the run's result
            pass
    from tools.qml_import_contract import violations
    found = violations()
    if found:
        session.config._srpss_qml_import_violations = found
        session.exitstatus = 1


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    found = getattr(config, "_srpss_qml_import_violations", None)
    if found:
        terminalreporter.section("QML import contract", sep="=", red=True, bold=True)
        terminalreporter.write_line("Qt QML imports outside tools/build_layout.ps1's frozen packaging allowlist; "
                                    "the release build refuses them. Remove the import or review the packaging:")
        for line in found:
            terminalreporter.write_line(f"  {line}")

