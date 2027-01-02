"""``tools/private_desktop.py``: a process on a desktop that is not the user's, seen by nobody (operator, 16 Dec).

The children here are real and create no window; the saver itself is ``tools/d1_run.py --private-desktop``.
"""
from __future__ import annotations

import ctypes
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows desktops")

ROOT = Path(__file__).resolve().parents[1]
REPORT = """\
import sys
sys.path.insert(0, sys.argv[1])
from core.windows.desktop_context import _NativeDesktopWin32, is_interactive_user_desktop
from core.windows.secure_url_launcher import on_secure_desktop
print(_NativeDesktopWin32().current_thread_desktop_name(), is_interactive_user_desktop(), on_secure_desktop())
sys.exit(7)
"""


def _report(tmp_path, start) -> tuple[list[str], int]:
    script = tmp_path / "report.py"
    script.write_text(REPORT, encoding="utf-8")
    with open(tmp_path / "out.txt", "w", encoding="utf-8") as log:
        process = start([sys.executable, str(script), str(ROOT)], cwd=ROOT, stdout=log)
        code = process.wait(60)
    return (tmp_path / "out.txt").read_text(encoding="utf-8").split(), code


def test_the_product_sees_a_secure_desktop_there_and_the_users_own_everywhere_else(tmp_path):
    from tools.private_desktop import PrivateDesktop, active_desktop_name

    before = active_desktop_name()
    with PrivateDesktop() as desktop:
        words, code = _report(tmp_path, desktop.start)
        assert words == [desktop.name, "False", "True"] and code == 7
        assert desktop.violation() == [] and active_desktop_name() == before       # never switched to

    def plain(command, *, cwd, stdout):                                            # control: the same report, here
        return subprocess.Popen(command, cwd=cwd, stdout=stdout, creationflags=subprocess.CREATE_NO_WINDOW)

    from core.windows.desktop_context import _NativeDesktopWin32

    words, code = _report(tmp_path, plain)
    assert words[0] == _NativeDesktopWin32().current_thread_desktop_name() != desktop.name and code == 7


def test_a_process_there_is_polled_waited_for_and_killed_like_any_other(tmp_path):
    from tools.private_desktop import PrivateDesktop

    with PrivateDesktop() as desktop:
        process = desktop.start([sys.executable, "-c", "import time; time.sleep(120)"])
        assert process.poll() is None
        with pytest.raises(subprocess.TimeoutExpired):
            process.wait(0.05)
        process.kill()
        assert process.wait(15) == 1 == process.poll() == process.returncode


def test_the_guard_names_the_private_desktop_only_when_it_is_the_active_one(monkeypatch):
    from tools import private_desktop

    desktop = private_desktop.PrivateDesktop("SRPSS_Test")
    for active, found in (("Default", []), (None, []), ("Winlogon", []),
                          ("SRPSS_Test", ["the private desktop SRPSS_Test became the active one"])):
        monkeypatch.setattr(private_desktop, "active_desktop_name", lambda active=active: active)
        assert desktop.violation() == found


def test_the_display_listener_is_a_real_window_that_is_never_shown(qt_app):
    """Without one, a saver whose only display left never heard it return there (R-292)."""
    from tools.d1_run import hold_display_listener

    holder: list = []
    hold_display_listener(holder)
    assert ctypes.WinDLL("user32").IsWindow(ctypes.c_void_p(int(holder[0].winId()))) and not holder[0].isVisible()
    holder.pop().destroy()


@pytest.mark.parametrize("name", ["Default", "default", "Winlogon", "Screen-saver", "Harness"])
def test_a_desktop_that_a_product_would_not_know_for_ours_is_refused(name):
    from tools.private_desktop import PrivateDesktop

    with pytest.raises(ValueError):
        PrivateDesktop(name)


CARELESS = """\
import sys
sys.path.insert(0, sys.argv[1])
from tools import private_desktop
if sys.argv[2] == "nameless":
    private_desktop.on_the_users_desktop = lambda: True          # as where Windows will not name a desktop
print("here", flush=True)
sys.exit(private_desktop.rerun_on_the_test_desktop())
"""


@pytest.mark.parametrize("case", ("named", "nameless"))
def test_a_script_that_reruns_itself_without_looking_ends_instead_of_starting_itself_for_ever(tmp_path, case):
    script = tmp_path / "careless.py"
    script.write_text(CARELESS, encoding="utf-8")
    done = subprocess.run([sys.executable, str(script), str(ROOT), case], capture_output=True, text=True, timeout=60,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    assert done.returncode != 0 and "ask on_the_users_desktop() before the rerun" in done.stderr
    assert done.stdout.split() == ["here"] * (1 if case == "named" else 2)       # the tests stand there already
