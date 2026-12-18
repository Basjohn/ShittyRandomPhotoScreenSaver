"""The live check's ``--stills`` (``tools/live_check_stills.py``): full-resolution stills of the shown display's window,
consecutive grabs at each time, read back on the render thread (never ``grabWindow``), saved and listed; a time that
grabbed nothing fails the run."""
from __future__ import annotations

import json
from pathlib import Path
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
    """A live window: ``grabWindow`` is the call that deadlocked the saver (it blocks the GUI thread holding the GIL
    while the render thread's Python slots wait for it), so here it fails the test."""

    def grabWindow(self):
        raise AssertionError("grabWindow blocks the GUI thread against the threaded render loop")


class _Grabber:
    """The render-thread read-back's stand-in: one call per still, each delivered its own frame. ``later`` holds the
    deliveries until ``deliver`` (a real read-back arrives frames later)."""

    def __init__(self, *, later=False, fail=None):
        self.windows, self.later, self.fail, self.pending = [], later, fail, []

    def __call__(self, window, on_done):
        self.windows.append(window)
        result = self.fail if self.fail is not None else _Image(len(self.windows))
        grab = SimpleNamespace(render_thread_ms=0.5)
        if self.later:
            self.pending.append((on_done, result))
        else:
            on_done(result)
        return grab

    def deliver(self):
        for on_done, result in self.pending:
            on_done(result)
        self.pending.clear()


class _Writer:
    def __init__(self):
        self.drained = False

    def submit(self, work, on_done):
        try:
            outcome = work()
        except Exception as exc:  # noqa: BLE001 - as the real writer hands the error over
            outcome = exc
        on_done(outcome)

    def drain(self):
        self.drained = True


def _engine(window):
    runtime = SimpleNamespace(view_orbit_requested=object(), window=window)
    retired = SimpleNamespace(is_retired=True, runtime=SimpleNamespace(view_orbit_requested=object(), window=None))
    return SimpleNamespace(display_manager=SimpleNamespace(displays=[retired, SimpleNamespace(is_retired=False,
                                                                                             runtime=runtime)]))


def _driven(tmp_path, *, revealed=True, grabber=None, backend="opengl"):
    window = _Window()
    engine = _engine(window)
    grabber = grabber if grabber is not None else _Grabber()
    driver = stills.StillsDriver([20.0], began=0.0, out_dir=tmp_path, frames=3, gap_ms=17, grabber=grabber,
                                 writer=_Writer(), backend=lambda: backend)
    driver._engine_ref = lambda: engine
    driver._revealed = revealed
    scheduled = []
    driver.fire(20.0, schedule=lambda ms, call: scheduled.append((ms, call)))
    for _ms, call in scheduled:
        call()
    return driver, window, grabber, scheduled


@pytest.mark.parametrize("backend", ["opengl", "vulkan"])
def test_each_time_reads_the_shown_window_back_consecutively_on_either_backend_and_never_calls_grab_window(
        tmp_path, backend):
    """One grab path on both APIs: the render-thread read-back of the shown window, never ``grabWindow`` (the
    window's ``grabWindow`` raises); the run's API is recorded with the stills."""
    driver, window, grabber, scheduled = _driven(tmp_path, backend=backend)
    assert [ms for ms, _call in scheduled] == [0, 17, 34]
    assert grabber.windows == [window, window, window]
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    assert state["backend"] == backend and state["grab"] == "render_thread_readback"
    paths = [s["path"] for s in state["stills"]]
    assert [open(p, encoding="utf-8").read() for p in paths] == ["1", "2", "3"]      # each grab its own file
    assert all(s["size"] == [2560, 1440] and s["saved"] for s in state["stills"])
    summary = stills.analyse_stills(state, frames=3)
    assert summary["failures"] == [] and summary["times"][0]["saved"] == 3


def test_the_analysis_expects_the_burst_the_run_asked_for():
    """18 Dec: a --still-frames 2 run saved both grabs and failed as "saved 2 of 4" (the analysis ignored the burst
    size its stills.json records)."""
    stills_saved = lambda n: [{"at": 20.0, "saved": True, "path": f"s{k}.png", "size": [8, 8], "grab_ms": 1.0}
                              for k in range(n)]  # noqa: E731
    assert stills.analyse_stills({"times": [20.0], "frames": 2, "stills": stills_saved(2)})["failures"] == []
    assert stills.analyse_stills({"times": [20.0], "frames": 2, "stills": stills_saved(1)})["failures"] == [
        "the stills at 20s saved 1 of 2"]
    # A state without the field keeps the default burst; an explicit count still wins.
    assert stills.analyse_stills({"times": [20.0], "stills": stills_saved(2)})["failures"] == [
        f"the stills at 20s saved 2 of {stills.FRAMES}"]
    assert stills.analyse_stills({"times": [20.0], "frames": 2, "stills": stills_saved(2)}, frames=3)["failures"]


def test_a_read_back_waits_for_nothing_and_is_kept_until_it_arrives(tmp_path):
    grabber = _Grabber(later=True)
    driver, _window, _grabber, _scheduled = _driven(tmp_path, grabber=grabber)
    assert len(driver._grabs) == 3 and driver.stills == []            # the GUI turn returned with all three pending
    grabber.deliver()
    assert driver._grabs == [] and [s["saved"] for s in driver.stills] == [True, True, True]
    assert [s["render_thread_ms"] for s in driver.stills] == [0.5, 0.5, 0.5]     # the grab's own render-thread time
    # On the frame trace's clock, so the grabbed frames can be cut out of the run's timing.
    assert all(0 < s["requested_ns"] <= s["delivered_ns"] for s in driver.stills)


def test_the_live_saver_reads_back_through_d1_runs_render_thread_grab_and_its_writer(tmp_path):
    from tools import d1_run

    driver = stills.StillsDriver([20.0], began=0.0, out_dir=tmp_path)
    driver._live_defaults()
    assert driver._grabber is d1_run._FrameGrab
    assert isinstance(driver._writer, d1_run._FrameWriter)
    assert driver._backend is stills.graphics_api_name
    assert "grabWindow()" not in open(stills.__file__, encoding="utf-8").read()


def test_a_failed_or_timed_out_read_back_is_recorded_and_fails_the_time(tmp_path):
    driver, _window, _grabber, _scheduled = _driven(
        tmp_path, grabber=_Grabber(fail=TimeoutError("the window rendered no frame within the grab timeout")))
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    assert [s["saved"] for s in state["stills"]] == [False, False, False]
    assert all("TimeoutError" in s["error"] for s in state["stills"])
    assert stills.analyse_stills(state, frames=3)["failures"] == ["the stills at 20s saved 0 of 3"]


def test_a_time_before_the_reveal_grabs_nothing_and_fails_the_run(tmp_path):
    driver, window, grabber, scheduled = _driven(tmp_path, revealed=False)
    assert grabber.windows == [] and scheduled == []
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    assert state["events"][-1]["event"] == "not_grabbed"
    assert stills.analyse_stills(state, frames=3)["failures"] == ["the stills at 20s saved 0 of 3"]
    assert stills.analyse_stills(None)["failures"]


def test_with_the_live_writer_a_still_is_written_only_at_the_runners_exit(tmp_path):
    """29 Nov: the stills' encodes on the writer thread during the run (2.7 s a 4K still, eight in a row) took Neon
    Lake on Vulkan from 84 to 62 fps for the rest of the run. With the live saver's writer a delivered grab is held:
    no file and ``saved`` false while the run goes on; the exit's ``finish`` writes every still and lists it.
    Control: on the 29 Nov writer the still files existed within the wait, written on its thread (seen failing)."""
    import time

    from tools import d1_run

    driver = stills.StillsDriver([20.0], began=0.0, out_dir=tmp_path, frames=2, gap_ms=17, grabber=_Grabber(),
                                 writer=d1_run._FrameWriter(), backend=lambda: "vulkan")
    driver._engine_ref = lambda: _engine(_Window())
    driver._revealed = True
    scheduled = []
    driver.fire(20.0, schedule=lambda ms, call: scheduled.append(call))
    for call in scheduled:
        call()
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline and not any(s["saved"] for s in driver.stills):
        time.sleep(0.01)
    assert [s["saved"] for s in driver.stills] == [False, False]
    assert not any(Path(s["path"]).exists() for s in driver.stills)
    driver.finish()
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    assert [s["saved"] for s in state["stills"]] == [True, True]
    assert [open(s["path"], encoding="utf-8").read() for s in state["stills"]] == ["1", "2"]
    assert stills.analyse_stills(state, frames=2)["failures"] == []


def test_the_runner_drains_pending_writes_at_exit(tmp_path):
    writer = _Writer()
    driver = stills.StillsDriver([20.0], began=0.0, out_dir=tmp_path, writer=writer)
    driver.finish()
    assert writer.drained


def test_a_settings_session_grabs_through_the_runs_stills_driver(tmp_path):
    """8 Dec: with ``--stills`` and ``--settings-session`` the session made a second driver on the same folder and its
    ``stills.json`` replaced the run's (its ``times`` empty, the run's grabs unlisted). Handed the run's driver, the
    session grabs through it and one ``stills.json`` lists both. Control: without one the session makes its own."""
    from tools.live_check_settings_session import SettingsSessionDriver, parse_settings_session

    window = _Window()
    engine = _engine(window)
    driver = stills.StillsDriver([20.0], began=0.0, out_dir=tmp_path, frames=1, gap_ms=0, grabber=_Grabber(),
                                 writer=_Writer(), backend=lambda: "opengl")
    driver._engine_ref = lambda: engine
    driver._revealed = True
    spec = parse_settings_session("cycles=1,edit=modepill,expect=close-apply")
    session = SettingsSessionDriver(spec, began=0.0, state_path=tmp_path / "settings_session.json", out_dir=tmp_path,
                                    stills=driver)
    driver.fire(20.0, schedule=lambda _ms, call: call())
    assert session._stills_driver(engine) is driver
    session._stills_driver(engine).grab(window, 1003.0, 0)
    state = json.loads((tmp_path / "stills.json").read_text(encoding="utf-8"))
    assert state["times"] == [20.0] and sorted(s["at"] for s in state["stills"]) == [20.0, 1003.0]
    assert stills.analyse_stills(state, frames=1)["failures"] == []
    own = SettingsSessionDriver(spec, began=0.0, state_path=tmp_path / "other.json", out_dir=tmp_path / "other")
    live = type("Engine", (), {"display_manager": engine.display_manager})()
    made = own._stills_driver(live)
    assert made is not driver and made.times == [] and own._stills_driver(live) is made
