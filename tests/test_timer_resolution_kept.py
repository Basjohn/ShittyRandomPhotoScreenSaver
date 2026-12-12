"""The saver's 1 ms timer resolution is kept while Windows deems it invisible (main.py's timer-resolution owner).

Windows 11 may stop honouring a process's timeBeginPeriod while it deems the process invisible; the hidden runs of
12 Dec then swapped on 15.6 ms ticks (~50 frames a second). RUN opts the process out of that throttling right after
its request is granted, and only then.
"""

from __future__ import annotations

import ctypes
import sys

import pytest

import main


class _Winmm:
    def __init__(self, result: int) -> None:
        self.result, self.calls = result, []

    def timeBeginPeriod(self, ms):
        self.calls.append(("begin", ms))
        return self.result

    def timeEndPeriod(self, ms):
        self.calls.append(("end", ms))
        return 0


@pytest.fixture
def fresh(monkeypatch):
    monkeypatch.setattr(main, "_timer_resolution_set", False)
    monkeypatch.setattr(main, "_winmm", None)
    monkeypatch.setattr(main.sys, "platform", "win32")
    kept = []
    monkeypatch.setattr(main, "_keep_timer_resolution_when_invisible", lambda: kept.append(True) or True)
    return kept


def _use_winmm(monkeypatch, winmm):
    class _Windll:
        pass
    windll = _Windll()
    windll.winmm = winmm
    monkeypatch.setattr(main.ctypes, "windll", windll, raising=False)


def test_a_granted_request_is_kept_while_invisible(fresh, monkeypatch):
    winmm = _Winmm(0)
    _use_winmm(monkeypatch, winmm)
    assert main._set_windows_timer_resolution(1) is True
    assert winmm.calls == [("begin", 1)] and fresh == [True]


def test_a_refused_request_is_not_followed_by_the_opt_out(fresh, monkeypatch):
    _use_winmm(monkeypatch, _Winmm(97))   # TIMERR_NOCANDO
    assert main._set_windows_timer_resolution(1) is False
    assert fresh == []


def test_a_failing_opt_out_never_costs_the_request(monkeypatch):
    monkeypatch.setattr(main, "_timer_resolution_set", False)
    monkeypatch.setattr(main.sys, "platform", "win32")
    _use_winmm(monkeypatch, _Winmm(0))

    def refuse():
        raise OSError("refused")
    monkeypatch.setattr(main, "_keep_timer_resolution_when_invisible", refuse)
    assert main._set_windows_timer_resolution(1) is True and main._timer_resolution_set is True


def test_the_opt_out_names_the_documented_class_and_flag():
    state = main._PowerThrottlingState(main._POWER_THROTTLING_CURRENT_VERSION,
                                       main._POWER_THROTTLING_IGNORE_TIMER_RESOLUTION, 0)
    assert (main._PROCESS_POWER_THROTTLING, state.Version, state.ControlMask, state.StateMask) == (4, 1, 0x4, 0)
    assert ctypes.sizeof(state) == 12


@pytest.mark.skipif(sys.platform != "win32", reason="Windows API")
def test_windows_accepts_the_opt_out():
    assert main._keep_timer_resolution_when_invisible() is True
