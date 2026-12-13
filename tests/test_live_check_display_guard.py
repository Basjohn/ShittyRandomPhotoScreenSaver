"""No live-check tool ever shows a window on the primary screen (Display 0): the refusal, the confinement of every
display generation, and where the Settings dialog is placed (``tools/live_check_display_guard.py``).

Offscreen and invisible: no window is shown here (placement is read off windows that were never shown) and the screens
are fakes."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QRect, Qt

from core.diagnostics import experiment_flags as ef
from core.settings.display_selection import SELECTION_KEY
from tests._display_manager_doubles import bare_display_manager
from tools import live_check_display_guard as guard


class _Screen:
    """A screen by identity: its full and available rectangles (the taskbar takes the difference)."""

    def __init__(self, geometry: QRect, available: QRect | None = None) -> None:
        self._geometry, self._available = geometry, available or geometry

    def geometry(self) -> QRect:
        return self._geometry

    def availableGeometry(self) -> QRect:
        return self._available


def _two_screens():
    return _Screen(QRect(0, 0, 1920, 1080), QRect(0, 0, 1920, 1040)), _Screen(QRect(1920, 0, 2560, 1440))


@pytest.fixture(autouse=True)
def _reset_active_flags():
    ef.override_active_flags_for_testing(None)
    yield
    ef.override_active_flags_for_testing(None)


def _facts(monkeypatch, platform, screens, primary):
    monkeypatch.setattr(guard, "read_screens", lambda: (platform, screens, primary))


# -- 1. the refusal --------------------------------------------------------------------------------------------------

def test_a_visible_run_without_display_is_refused(monkeypatch, capsys):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    assert guard.guard_visible_run(None, tool="tools/x.py") == guard.EXIT_REFUSED
    assert "REFUSED" in capsys.readouterr().out


def test_a_visible_run_on_the_primary_screen_is_refused_wherever_qt_lists_it(monkeypatch, capsys):
    first, second, third = _Screen(QRect(0, 0, 10, 10)), _Screen(QRect(10, 0, 10, 10)), _Screen(QRect(20, 0, 10, 10))
    _facts(monkeypatch, "windows", [first, second, third], second)        # the primary is not index 0
    assert guard.guard_visible_run(1, tool="tools/x.py") == guard.EXIT_REFUSED
    assert "primary" in capsys.readouterr().out
    assert guard.guard_visible_run(0, tool="tools/x.py") is None           # index 0 is an ordinary screen here
    assert guard.guard_visible_run(2, tool="tools/x.py") is None


def test_a_display_no_screen_has_is_refused(monkeypatch):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    assert guard.guard_visible_run(2, tool="tools/x.py") == guard.EXIT_REFUSED
    assert guard.guard_visible_run(-1, tool="tools/x.py") == guard.EXIT_REFUSED


@pytest.mark.parametrize("platform", ["offscreen", "minimal"])
def test_an_offscreen_run_is_not_a_visible_run(monkeypatch, platform):
    only = _Screen(QRect(0, 0, 800, 600))
    _facts(monkeypatch, platform, [only], only)
    assert guard.guard_visible_run(None, tool="tools/x.py") is None
    assert guard.guard_visible_run(0, tool="tools/x.py") is None


def _live_check(monkeypatch, tmp_path):
    import tools.visualizer_live_check as live_check

    reached = []
    monkeypatch.setattr(live_check, "default_out", lambda args: tmp_path / "out")
    monkeypatch.setattr(live_check, "displays_off_reason", lambda: None)
    monkeypatch.setattr(live_check, "_measure", lambda args, out, clip: reached.append(args.display) or 0)
    monkeypatch.setattr(live_check, "retire_profile_copy", lambda out: [])
    return live_check, reached


def test_the_live_check_refuses_before_anything_is_created(monkeypatch, tmp_path):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    live_check, reached = _live_check(monkeypatch, tmp_path)
    run = ["--mode", "bubble", "--clip", "none"]
    assert live_check.main(run) == guard.EXIT_REFUSED
    assert live_check.main([*run, "--display", "0"]) == guard.EXIT_REFUSED
    assert reached == [] and not (tmp_path / "out").exists()
    assert live_check.main([*run, "--display", "1"]) == 0                        # the named non-primary screen runs
    assert reached == [1]


def test_the_hidden_runner_entry_is_gated_like_the_parent(monkeypatch, tmp_path):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    import tools.visualizer_live_check as live_check

    started = []
    monkeypatch.setattr(live_check, "_runner", lambda *args, **kwargs: started.append(args))
    run = ["--runner", "--mode", "bubble", "--clip", "none"]
    assert live_check.main(run) == guard.EXIT_REFUSED                        # no display named
    assert live_check.main([*run, "--display", "0"]) == guard.EXIT_REFUSED   # the primary
    assert started == []                                                      # the runner never began
    assert live_check.main([*run, "--display", "1"]) == 0
    assert len(started) == 1


def test_the_runner_gate_leaves_no_application_for_the_products_bootstrap():
    """The runner builds the product next, and its Qt Quick bootstrap refuses to run once a QGuiApplication exists
    (the first real run with the gate in the runner: exit 1, "must run before QApplication creation")."""
    import os
    import subprocess
    import sys

    script = (
        "import os\n"
        "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
        "from PySide6.QtGui import QGuiApplication\n"
        "from tools import live_check_display_guard as guard\n"
        "assert guard.guard_runner_entry(None, tool='t') is None\n"
        "assert QGuiApplication.instance() is None\n"
        "assert guard.guard_visible_run(None, tool='t') is None\n"
        "assert QGuiApplication.instance() is not None\n"
        "print('ok')\n")
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-c", script], cwd=root, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONPATH": str(root)})
    assert done.returncode == 0 and done.stdout.strip() == "ok", done.stderr[-800:]


# -- 2. every display generation stays on the named display ----------------------------------------------------------

def test_the_runner_is_given_the_named_display(tmp_path):
    import tools.visualizer_live_check as live_check
    from tools import artifact_paths

    args = live_check.build_parser().parse_args(["--mode", "bubble", "--display", "1"])
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.evidence_dir("visualizers/bubble", "live_check", "unit")
        command = live_check.runner_command(args, out, None)
        assert command[command.index("--display") + 1] == "1"
        assert live_check.build_parser().parse_args(command[2:]).display == 1


@pytest.mark.usefixtures("qt_app")
def test_a_rebuilt_generation_is_admitted_on_the_named_display_only(tmp_path, monkeypatch):
    import tools.visualizer_live_check as live_check
    from core.settings import SettingsManager, monitor_routes

    monkeypatch.setattr(monitor_routes, "current_screen_identities", lambda: ("serial:one", "serial:two", "serial:three"))
    settings = SettingsManager(application="LiveCheckGuardTest", storage_base_dir=tmp_path)
    settings.set(SELECTION_KEY, "ALL")                                   # the profile selects every display
    manager = bare_display_manager(settings_manager=settings)
    assert manager._get_allowed_screen_indices(3) == {0, 1, 2}            # without the flag: the profile's displays
    argv = live_check.saver_argv(30, 1, False, ())
    ef.activate_experiment_flags(ef.parse_experiment_flags(argv))
    first = manager._get_allowed_screen_indices(3)
    rebuilt = manager._get_allowed_screen_indices(3)                      # the legacy Settings route builds again
    after_topology = manager._get_allowed_screen_indices(2)
    assert first == rebuilt == after_topology == {1}


# -- 3. the dialog is placed on the named display before it is shown ---------------------------------------------------

def _dialog(rect: QRect):
    from PySide6.QtWidgets import QDialog

    dialog = QDialog()                    # never shown
    dialog.setGeometry(rect)
    return dialog


@pytest.mark.usefixtures("qt_app")
def test_the_dialog_is_centred_on_the_named_screen_over_a_restored_primary_position():
    _primary, other = _two_screens()
    dialog = _dialog(QRect(100, 100, 1280, 760))                          # a saved ui.dialog_geometry on the primary
    placed = guard.place_on_screen(dialog, other)
    assert other.geometry().contains(placed) and dialog.geometry() == placed
    assert placed.center() == other.availableGeometry().center()
    assert dialog.testAttribute(Qt.WidgetAttribute.WA_Moved)               # Qt's own centring (on the primary) is off


@pytest.mark.usefixtures("qt_app")
def test_a_dialog_larger_than_the_screens_available_area_is_refused():
    huge = _Screen(QRect(0, 0, 5000, 3000), QRect(2000, 100, 1000, 700))
    with pytest.raises(guard.DisplayRefused):
        guard.place_on_screen(_dialog(QRect(0, 0, 1280, 760)), huge)


def test_a_window_the_toolkit_leaves_outside_the_screen_is_refused():
    _primary, other = _two_screens()

    class Stubborn:
        def size(self):
            return QRect(0, 0, 400, 300).size()

        def setGeometry(self, rect):
            pass

        def geometry(self):
            return QRect(0, 0, 400, 300)                                    # still on the primary

    with pytest.raises(guard.DisplayRefused):
        guard.place_on_screen(Stubborn(), other)


class _FakeDialog:
    """What the harness's show hook sees: a dialog whose own placement put it on the primary screen."""

    shown_at: list = []

    def __init__(self) -> None:
        self._rect = QRect(100, 100, 1280, 760)

    def size(self):
        return self._rect.size()

    def setGeometry(self, rect):
        self._rect = QRect(rect)

    def geometry(self):
        return QRect(self._rect)

    def isVisible(self):
        return False

    def setWindowFlag(self, *_args):
        pass

    handle = 0x51D                                                          # a native handle: the region guard's input

    def winId(self):
        return self.handle

    def setVisible(self, visible):                                          # the product's show: where it lands
        type(self).shown_at.append(self.geometry())

    def showEvent(self, event):
        pass

    def closeEvent(self, event):
        pass


class _FakeStudio:
    shown = 0

    def show(self):
        type(self).shown += 1


def _driver(display, aborted):
    from tools.live_check_settings_session import SettingsSessionDriver

    return SettingsSessionDriver({"cycles": 1}, began=0.0, state_path=None, display=display, abort=aborted.append)


def _installed(monkeypatch, display, aborted):
    from ui.styled_popup import StyledPopup

    monkeypatch.setattr(StyledPopup, "exec", StyledPopup.exec)               # restored after the test
    # The empty region itself is proved on real handles in tests/test_hidden_window_region.py; here it is recorded,
    # with the dialog's placement at that moment, so the order (placed, clipped, shown) is asserted.
    _FakeDialog.clipped = []
    monkeypatch.setattr("tools.hidden_window_region.set_empty_region", lambda hwnd: _FakeDialog.clipped.append(hwnd))
    _FakeDialog.shown_at = []
    _FakeStudio.shown = 0
    dialog_class = type("Dialog", (_FakeDialog,), {})
    studio_class = type("Studio", (_FakeStudio,), {})
    _driver(display, aborted).install_dialog_patches(dialog_class=dialog_class, studio_surface_class=studio_class)
    return dialog_class, studio_class


@pytest.mark.usefixtures("qt_app")
def test_the_session_drivers_dialog_is_on_the_named_screen_when_the_product_shows_it(monkeypatch):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    aborted = []
    dialog_class, _studio = _installed(monkeypatch, 1, aborted)
    dialog_class().setVisible(True)
    (at_show,) = dialog_class.shown_at
    assert other.geometry().contains(at_show) and not primary.geometry().intersects(at_show)
    assert dialog_class.clipped == [_FakeDialog.handle]                     # clipped before the product's show
    assert aborted == []


@pytest.mark.usefixtures("qt_app")
def test_a_dialog_with_no_named_display_on_real_screens_is_never_shown_and_ends_the_run(monkeypatch):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    aborted = []
    dialog_class, _studio = _installed(monkeypatch, None, aborted)
    dialog_class().setVisible(True)
    assert aborted == [guard.EXIT_REFUSED]


@pytest.mark.usefixtures("qt_app")
def test_the_studio_is_refused(monkeypatch):
    primary, other = _two_screens()
    _facts(monkeypatch, "windows", [primary, other], primary)
    aborted = []
    _dialog_class, studio_class = _installed(monkeypatch, 1, aborted)
    getattr(studio_class(), "show")()                      # a fake surface: nothing is shown
    assert aborted == [guard.EXIT_REFUSED] and studio_class.shown == 0
