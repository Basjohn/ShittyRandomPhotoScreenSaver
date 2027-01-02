"""No window of a test reaches the operator's screen, whoever opens it and however the run was started (operator, 23 Dec:
"check the newer batches of visual tests ... for ones that render on screen").

The process is kept off the user's desktop, not its windows, so nothing here lists ways to show one. Asked of Windows, on
both desktops: a child process of this test opens what no test code can hold back (a combo's list, a menu, a tooltip, a
message box) and they stand on the test desktop; a run started on the user's desktop arrives there with its output, its
exit status and its end. The controls show that the question can be answered with yes.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows desktops (Linux: a private X display)")

ROOT = Path(__file__).resolve().parents[1]
NOT_WHERE_IT_WOULD_BE_SEEN = f"""\
import sys
sys.path.insert(0, {str(ROOT)!r})
from tools.private_desktop import on_the_users_desktop, rerun_on_the_test_desktop
"""
POPUPS = NOT_WHERE_IT_WOULD_BE_SEEN + """\
if on_the_users_desktop():
    sys.exit("this child would show its windows to the user")
from PySide6.QtCore import QPoint, QTimer
from PySide6.QtWidgets import QApplication, QComboBox, QMenu, QMessageBox, QToolTip, QVBoxLayout, QWidget
app = QApplication(sys.argv[:1])
host = QWidget()
combo = QComboBox()
combo.addItems(["one", "two", "three"])
QVBoxLayout(host).addWidget(combo)
host.show()
kind = sys.argv[1]
if kind == "combo":
    combo.showPopup()
elif kind == "menu":
    menu = QMenu(host)
    menu.addAction("one")
    menu.popup(QPoint(200, 200))
elif kind == "tooltip":
    # Any focus change hides a tooltip, and the host's own activation is one: shown again until it stays.
    again = QTimer(host)
    again.timeout.connect(lambda: QToolTip.isVisible() or QToolTip.showText(QPoint(200, 200), "a tooltip", host))
    again.start(100)
else:
    QTimer.singleShot(0, lambda: QMessageBox.information(host, "a title", "a message box"))
app.exec()
"""
PLACE = NOT_WHERE_IT_WOULD_BE_SEEN + """\
if on_the_users_desktop():
    sys.exit(rerun_on_the_test_desktop())
import json, os, time
from core.windows.desktop_context import desktop_name
print("said by the run", flush=True)
print("and by its error stream", file=sys.stderr, flush=True)
"""


def _wait(condition, seconds: float = 30.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = condition()
        if found:
            return found
        time.sleep(0.05)
    return condition()


@pytest.fixture(autouse=True)
def _on_the_test_desktop():
    """First of all, so that a run without the move stops here and shows nothing."""
    from core.windows.desktop_context import desktop_name
    from tools.private_desktop import TEST_DESKTOP, active_desktop_name

    assert desktop_name() == TEST_DESKTOP != active_desktop_name()


@pytest.mark.parametrize("kind", ["combo", "menu", "tooltip", "message box"])
def test_what_a_child_process_opens_stands_there_and_not_before_the_user(tmp_path, kind):
    from tools.private_desktop import TEST_DESKTOP, USER_DESKTOP
    from tools.window_watch import shown_windows

    script = tmp_path / "popups.py"
    script.write_text(POPUPS, encoding="utf-8")
    child = subprocess.Popen([sys.executable, str(script), kind], cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)

    def its(desktop: str) -> list:
        family = {child.pid, *(process.pid for process in psutil.Process(child.pid).children(recursive=True))}
        return [window for window in shown_windows(desktop) if window.pid in family]

    try:
        found = _wait(lambda: len(its(TEST_DESKTOP)) >= 2 and its(TEST_DESKTOP))        # its host, and what it opened
        assert found and len({window.hwnd for window in found}) >= 2 and all(window.alpha != 0 for window in found)
        assert its(USER_DESKTOP) == []
        assert shown_windows(USER_DESKTOP)              # control: asked of that desktop, Windows does name windows
    finally:
        for process in psutil.Process(child.pid).children(recursive=True):
            process.kill()
        child.kill()
        child.wait()


def _started_by_the_user(tmp_path, *arguments: str):
    from tools.private_desktop import start_on_the_users_desktop

    log = open(tmp_path / "output.txt", "w", encoding="utf-8")
    return start_on_the_users_desktop([sys.executable, *arguments], cwd=ROOT, stdout=log), log


@pytest.mark.parametrize("status", [0, 7, -1073741819])                 # the last: an access violation's
def test_a_run_started_on_the_users_desktop_moves_with_its_output_and_status(tmp_path, status):
    from tools.private_desktop import TEST_DESKTOP

    script = tmp_path / "place.py"
    script.write_text(PLACE + f"print(desktop_name(), flush=True)\nos._exit({status})\n", encoding="utf-8")
    process, log = _started_by_the_user(tmp_path, str(script))
    code = process.wait(60)
    log.close()
    assert code == status & 0xFFFFFFFF
    assert (tmp_path / "output.txt").read_text(encoding="utf-8").splitlines() == [
        "said by the run", "and by its error stream", TEST_DESKTOP]


def test_a_run_that_is_killed_takes_the_moved_process_with_it(tmp_path):
    script, note = tmp_path / "place.py", tmp_path / "pid.txt"
    script.write_text(PLACE + f"open({str(note)!r}, 'w').write(str(os.getpid()))\ntime.sleep(120)\n", encoding="utf-8")
    process, log = _started_by_the_user(tmp_path, str(script))
    try:
        moved = psutil.Process(int(_wait(lambda: note.exists() and note.read_text())))
        assert moved.is_running()
    finally:
        process.kill()
        log.close()
    assert _wait(lambda: not moved.is_running(), 15)


@pytest.mark.parametrize("command", [["-m", "pytest", "-q", "-p", "no:cacheprovider"],
                                     ["tests/run_chunked.py", "--no-preflight", "--chunks", "1"]],
                         ids=["pytest", "run_chunked"])
def test_tests_started_on_the_users_desktop_run_on_the_test_desktop(tmp_path, monkeypatch, command):
    """``tests/_test_desktop_probe.py`` in a run of its own. A batch of the runner must be the runner's own child there,
    never a process that only waits for the tests: the dump of a hung batch would show that one."""
    from tools.private_desktop import TEST_DESKTOP

    monkeypatch.setenv("SRPSS_PROBE_ANSWER", str(tmp_path / "answer.json"))
    process, log = _started_by_the_user(tmp_path, *command, "tests/_test_desktop_probe.py")
    code = process.wait(180)
    log.close()
    said = (tmp_path / "output.txt").read_text(encoding="utf-8")
    assert code == 1, said                              # the probe's second test fails: the status came through
    desktop, pytest_processes = json.loads((tmp_path / "answer.json").read_text(encoding="utf-8"))
    assert desktop == TEST_DESKTOP
    if "run_chunked" in command[0]:
        shutil.rmtree(re.search(r"Evidence: (.+)", said).group(1).strip())
        assert pytest_processes == (2 if sys.prefix != sys.base_prefix else 1)          # a venv's launcher and Python


def test_a_window_kept_off_screen_on_the_users_desktop_cannot_fade_itself_in(qt_app, monkeypatch):
    """A script started by hand showed Settings twice: its opening motion ends at full opacity."""
    from PySide6.QtWidgets import QWidget

    from tests._invisible_windows import keep_off_screen
    from tools import private_desktop

    for users, reached in ((True, 0.0), (False, 1.0)):
        monkeypatch.setattr(private_desktop, "on_the_users_desktop", lambda users=users: users)
        window = keep_off_screen(QWidget())
        window.setWindowOpacity(1.0)
        assert window.windowOpacity() == reached
