"""How a window of ours comes up (``ui/window_life.py``): cloaked until a frame drawn after the request was swapped, once,
and never left invisible. The Studio's own order of things: ``tests/test_studio_fades.py``; real windows:
``tests/test_smp_desktop_hosts.py``."""
from __future__ import annotations

import pytest

from ui.window_life import FirstShow


class _Window:
    def __init__(self, log: list) -> None:
        self.log = log

    def winId(self) -> int:  # noqa: N802 - Qt's name
        return 1

    def title(self) -> str:
        return "a window"

    def setProperty(self, name: str, value) -> None:  # noqa: N802 - Qt's name
        self.log.append((name, value))

    def __getattr__(self, name: str):
        return lambda: self.log.append(name)


@pytest.fixture
def first_show(monkeypatch):
    from core import platform_paths
    from core.windows import dwm_cloak

    log: list = []
    can = {"cloak": True, "uncloak": True}
    monkeypatch.setattr(platform_paths, "IS_WINDOWS", True)
    monkeypatch.setattr(dwm_cloak, "set_cloaked", lambda _hwnd, on: log.append("cloak" if on else "uncloak")
                        or can["cloak" if on else "uncloak"])
    show = FirstShow(_Window(log), on_screen=lambda: log.append("on screen"), refused=lambda: log.append("refused"))
    return show, log, can


def test_it_stands_there_with_the_second_frame_after_the_request_and_only_then(first_show):
    """Control: the frame that was swapped before the request counts for nothing."""
    show, log, _can = first_show
    assert show.cloak() and log == ["cloak", ("_q_showWithoutActivating", True)]
    log.clear()
    show.swapped()
    show.swapped()
    assert log == [] and not show.pending
    show.reveal()
    show.reveal()                                       # asked twice it waits once
    show.swapped()
    assert show.pending and "uncloak" not in log
    show.swapped()
    assert log[-5:] == ["uncloak", ("_q_showWithoutActivating", False), "raise_", "requestActivate", "on screen"]
    show.swapped()
    assert log.count("on screen") == log.count("uncloak") == 1


def test_one_whose_frames_do_not_come_is_shown_all_the_same(first_show):
    show, log, _can = first_show
    show.cloak()
    show.reveal()
    show.reveal(now=True)
    assert log[-1] == "on screen" and not show.cloaked and not show.pending


@pytest.mark.parametrize("ended", (True, False), ids=("ended", "control: not ended"))
def test_a_window_that_ends_before_its_reveal_is_never_seen(first_show, ended):
    show, log, _can = first_show
    show.cloak()
    show.reveal()
    if ended:
        show.give_up()
    show.swapped()
    show.swapped()
    assert ("uncloak" in log) is not ended and show.cloaked is ended


def test_a_refused_uncloak_is_said_and_one_that_was_never_cloaked_is_there_at_once(first_show):
    show, log, can = first_show
    can["uncloak"] = False
    show.cloak()
    show.reveal(now=True)
    assert log[-1] == "refused" and "on screen" not in log and "raise_" not in log
    log.clear()
    can["cloak"] = False
    assert not show.cloak() and log == ["cloak", ("_q_showWithoutActivating", False)]
    show.reveal()
    assert log[-1] == "on screen" and "uncloak" not in log
