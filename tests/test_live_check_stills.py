"""The live check's ``--stills`` (``tools/live_check_stills.py``): full-resolution grabs of the shown display's window,
consecutive grabs at each time, saved and listed; a time that grabbed nothing fails the run."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from tools import live_check_stills as stills
from tools import visualizer_live_check as live_check


def test_the_times_parse_and_are_forwarded_to_the_runner(tmp_path):
    args = live_check.build_parser().parse_args(["--mode", "shockwave_grid", "--stills", "40,20"])
    assert args.stills == [20.0, 40.0]
    command = live_check.runner_command(args, tmp_path, None)
    assert command[command.index("--stills") + 1] == "20,40"
    plain = live_check.runner_command(live_check.build_parser().parse_args(["--mode", "spectrum"]), tmp_path, None)
    assert "--stills" not in plain
    for bad in ("0", "5,5", "x"):
        with pytest.raises(ValueError):
            stills.parse_stills(bad)


class _Image:
    def __init__(self, n):
        self.n = n

    def width(self):
        return 2560

    def height(self):
        return 1440

    def save(self, path):
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(str(self.n))
        return True


class _Window:
    def __init__(self):
        self.grabs = 0

    def grabWindow(self):
        self.grabs += 1
        return _Image(self.grabs)


def _engine(window):
    runtime = SimpleNamespace(view_orbit_requested=object(), window=window)
    retired = SimpleNamespace(is_retired=True, runtime=SimpleNamespace(view_orbit_requested=object(), window=None))
    return SimpleNamespace(display_manager=SimpleNamespace(displays=[retired, SimpleNamespace(is_retired=False,
                                                                                             runtime=runtime)]))


def _driven(tmp_path, *, revealed=True):
    window = _Window()
    engine = _engine(window)
    driver = stills.StillsDriver([20.0], began=0.0, out_dir=tmp_path, frames=3, gap_ms=17)
    driver._engine_ref = lambda: engine
    driver._revealed = revealed
    scheduled = []
    driver.fire(20.0, schedule=lambda ms, call: scheduled.append((ms, call)))
    for _ms, call in scheduled:
        call()
    return driver, window, scheduled


def test_each_time_grabs_the_shown_window_consecutively_and_saves_every_grab(tmp_path):
    driver, window, scheduled = _driven(tmp_path)
    assert [ms for ms, _call in scheduled] == [0, 17, 34]
    assert window.grabs == 3
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    paths = [s["path"] for s in state["stills"]]
    assert [open(p, encoding="utf-8").read() for p in paths] == ["1", "2", "3"]      # each grab its own file
    assert all(s["size"] == [2560, 1440] and s["saved"] for s in state["stills"])
    summary = stills.analyse_stills(state, frames=3)
    assert summary["failures"] == [] and summary["times"][0]["saved"] == 3


def test_a_time_before_the_reveal_grabs_nothing_and_fails_the_run(tmp_path):
    driver, window, scheduled = _driven(tmp_path, revealed=False)
    assert window.grabs == 0 and scheduled == []
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    assert state["events"][-1]["event"] == "not_grabbed"
    assert stills.analyse_stills(state, frames=3)["failures"] == ["the stills at 20s saved 0 of 3"]
    assert stills.analyse_stills(None)["failures"]
