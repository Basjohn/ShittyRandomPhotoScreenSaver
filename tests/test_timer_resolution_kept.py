"""The 1 ms timer resolution is kept while Windows deems the app invisible (``core/windows/timer_resolution.py``).

Windows 11 may stop honouring a process's timeBeginPeriod while it deems the process invisible; the hidden runs of
12 Dec then swapped on 15.6 ms ticks (~50 frames a second). RUN opts the process out of that throttling right after
its request is granted, and only then.
"""

from __future__ import annotations

import ctypes
import sys

import pytest

from core.windows import timer_resolution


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
    monkeypatch.setattr(timer_resolution, "_winmm", None)
    monkeypatch.setattr(timer_resolution.sys, "platform", "win32")
    kept = []
    monkeypatch.setattr(timer_resolution, "_keep_when_invisible", lambda: kept.append(True) or True)
    return kept


def _use_winmm(monkeypatch, winmm):
    class _Windll:
        pass
    windll = _Windll()
    windll.winmm = winmm
    monkeypatch.setattr(timer_resolution.ctypes, "windll", windll, raising=False)


def test_a_granted_request_is_kept_while_invisible(fresh, monkeypatch):
    winmm = _Winmm(0)
    _use_winmm(monkeypatch, winmm)
    assert timer_resolution.hold(1) is True
    assert winmm.calls == [("begin", 1)] and fresh == [True]
    assert timer_resolution.hold(1) is True and timer_resolution.release(1) is True
    assert winmm.calls == [("begin", 1), ("end", 1)] and timer_resolution.release(1) is False      # asked and given back once


def test_a_refused_request_is_not_followed_by_the_opt_out(fresh, monkeypatch):
    _use_winmm(monkeypatch, _Winmm(97))   # TIMERR_NOCANDO
    assert timer_resolution.hold(1) is False
    assert fresh == [] and timer_resolution.release(1) is False


def test_a_failing_opt_out_never_costs_the_request(monkeypatch):
    monkeypatch.setattr(timer_resolution, "_winmm", None)
    monkeypatch.setattr(timer_resolution.sys, "platform", "win32")
    _use_winmm(monkeypatch, _Winmm(0))

    def refuse():
        raise OSError("refused")
    monkeypatch.setattr(timer_resolution, "_keep_when_invisible", refuse)
    assert timer_resolution.hold(1) is True and timer_resolution._winmm is not None


def test_the_opt_out_names_the_documented_class_and_flag():
    state = timer_resolution._PowerThrottlingState(timer_resolution._POWER_THROTTLING_CURRENT_VERSION,
                                                   timer_resolution._POWER_THROTTLING_IGNORE_TIMER_RESOLUTION, 0)
    assert (timer_resolution._PROCESS_POWER_THROTTLING, state.Version, state.ControlMask, state.StateMask) == (4, 1, 0x4, 0)
    assert ctypes.sizeof(state) == 12


@pytest.mark.skipif(sys.platform != "win32", reason="Windows API")
def test_windows_accepts_the_opt_out():
    assert timer_resolution._keep_when_invisible() is True
