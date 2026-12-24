"""RUN-only self-termination CLI for bounded physical/diagnostic sessions."""
from __future__ import annotations

import time

import pytest

import main
from engine.application_kernel import ApplicationKernel


def test_exit_after_parses_separate_and_equals_forms() -> None:
    assert main._parse_exit_after_seconds(["main.py", "--exit-after", "15", "/s"]) == 15.0
    assert main._parse_exit_after_seconds(["main.py", "--exit-after=60.5", "/s"]) == 60.5
    assert main._parse_exit_after_seconds(["main.py", "/s"]) is None


@pytest.mark.parametrize(
    "argv",
    [
        ["main.py", "--exit-after"],
        ["main.py", "--exit-after", "0", "/s"],
        ["main.py", "--exit-after=-1", "/s"],
        ["main.py", "--exit-after=nan", "/s"],
        ["main.py", "--exit-after=inf", "/s"],
        ["main.py", "--exit-after=1", "--exit-after=2", "/s"],
    ],
)
def test_exit_after_rejects_missing_nonpositive_nonfinite_or_duplicate_values(argv) -> None:
    with pytest.raises(ValueError):
        main._parse_exit_after_seconds(argv)


def test_exit_after_value_does_not_leak_into_windows_mode_parsing(monkeypatch) -> None:
    monkeypatch.setattr(main.sys, "argv", ["main.py", "--exit-after", "15", "/s"])
    mode, preview_hwnd = main.parse_screensaver_args()
    assert mode is main.ScreensaverMode.RUN
    assert preview_hwnd is None

    monkeypatch.setattr(main.sys, "argv", ["main.py", "--exit-after=15", "/c"])
    mode, preview_hwnd = main.parse_screensaver_args()
    assert mode is main.ScreensaverMode.CONFIG
    assert preview_hwnd is None


def _run_kernel(qt_app, *, exit_after_seconds, stop, longest_s=0.6):
    """The kernel's own event loop, left after ``longest_s`` if no stop leaves it; how long it ran."""
    from PySide6.QtCore import QTimer

    kernel = ApplicationKernel()
    guard = QTimer(singleShot=True, interval=int(longest_s * 1000))
    guard.timeout.connect(qt_app.quit)
    guard.start()
    began = time.monotonic()
    kernel.run(qt_app, stop=stop, loop_left=lambda: None, exit_after_seconds=exit_after_seconds)
    guard.stop()
    return time.monotonic() - began


def test_without_the_switch_nothing_stops_the_run(qt_app) -> None:
    stopped = []
    _run_kernel(qt_app, exit_after_seconds=None, stop=lambda: stopped.append(True), longest_s=0.2)
    assert stopped == []


def test_exit_after_asks_once_for_the_normal_stop(qt_app) -> None:
    """The loop goes on until that stop leaves it."""
    stopped = []
    ran = _run_kernel(qt_app, exit_after_seconds=0.1, stop=lambda: stopped.append(True))
    assert stopped == [True]
    assert ran > 0.5


def test_a_stop_that_fails_is_followed_by_a_quit(qt_app, monkeypatch) -> None:
    from engine import runtime_destruction

    quits = []
    monkeypatch.setattr(runtime_destruction, "request_application_quit",
                        lambda reason: (quits.append(reason), qt_app.quit()))

    def stop():
        raise RuntimeError("no")

    ran = _run_kernel(qt_app, exit_after_seconds=0.05, stop=stop, longest_s=5)
    assert quits == ["cli_exit_after_stop_failed"]
    assert ran < 4
