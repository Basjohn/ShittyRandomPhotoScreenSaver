"""Our apps know of each other by an open connection (``core.running_apps``), and the Dashboard pauses while a
Screensaver runs (operator, 23 Dec: "we only ever want one visualizer and one audio core going at once. If the
screensaver overlaps with the dashboard, the dashboard enters our pause mode").

The apps here are real processes where a process's death is the point, instances in this one elsewhere. Every test uses a
realm of its own, so nothing outside is met, and ``test_a_test_is_a_stranger_to_the_apps_on_the_screen`` holds that for
the engine's own.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import textwrap
import time
import uuid

import pytest

from core.running_apps import RunningApps, shared_realm
from tests import _products

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD, SCREENSAVER = _products.DASHBOARD.name, _products.SCREENSAVER.name

_CHILD = textwrap.dedent("""
    import sys, time
    from PySide6.QtCore import QCoreApplication
    from core.running_apps import RunningApps
    app = QCoreApplication([])
    apps = RunningApps(sys.argv[1], realm=sys.argv[2])
    print("runs" if apps.start() else "failed", apps.is_running("Dashboard"), flush=True)
    if sys.argv[3] == "hangs":
        time.sleep(60)
    sys.stdin.readline()
    apps.close()
""")


@pytest.fixture
def realm(qt_app):
    return f"test{uuid.uuid4().hex[:12]}"


@pytest.fixture
def make(realm):
    made: list[RunningApps] = []

    def build(role: str, *, start: bool = True, own_realm: str | None = None) -> RunningApps:
        apps = RunningApps(role, realm=own_realm or realm)
        apps.told = []
        apps.changed.connect(apps.told.append)
        made.append(apps)
        if start:
            assert apps.start()
        return apps

    yield build
    for apps in made:
        apps.close()


@pytest.fixture
def child(realm):
    children: list[subprocess.Popen] = []

    def start(role: str, how: str = "listens") -> subprocess.Popen:
        process = subprocess.Popen([sys.executable, "-c", _CHILD, role, realm, how], cwd=ROOT, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, text=True,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        children.append(process)
        process.said = process.stdout.readline().split()
        assert process.said[:1] == ["runs"]
        return process

    yield start
    for process in children:
        process.kill()
        process.wait(10)
        process.stdin.close()
        process.stdout.close()


def _until(condition, seconds: float = 5.0) -> bool:
    from PySide6.QtCore import QCoreApplication, QEventLoop

    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
    return bool(condition())


def _settle() -> None:
    """Long enough for anything on its way to have arrived (a word travels in about two milliseconds)."""
    _until(lambda: False, 0.15)


@pytest.mark.parametrize("first, second", [(DASHBOARD, SCREENSAVER), (SCREENSAVER, DASHBOARD)])
def test_whoever_starts_second_both_know_and_both_hear_the_end(make, first, second):
    one = make(first)
    assert not one.is_running(second)
    two = make(second)
    assert two.is_running(first)
    assert _until(lambda: one.is_running(second))
    assert (one.told, two.told) == ([second], [first])

    two.close()
    assert _until(lambda: not one.is_running(second))
    assert one.told == [second, second]
    assert not two.is_running(first) and two.told == [first]      # who left hears nothing of it


def test_two_apps_that_found_each_other_both_ways_count_once(make, realm):
    """The same moment: each listed the names after the other had begun to listen."""
    one, two = make(DASHBOARD), make(SCREENSAVER)
    start = f"SRPSS-runs.{realm}."
    name = next(name for name in one._names() if name.startswith(f"{start}{SCREENSAVER}."))
    one._call(name, name[len(start):])
    _settle()
    assert len(one._connections) == len(two._connections) == 2
    assert (one.told, two.told) == ([SCREENSAVER], [DASHBOARD])
    two.close()
    assert _until(lambda: not one.is_running(SCREENSAVER))
    assert one.told == [SCREENSAVER, SCREENSAVER]


def test_a_killed_app_is_gone_for_the_others_and_a_second_one_still_counts(make, child):
    dashboard = make(DASHBOARD)
    first, second = child(SCREENSAVER), child(SCREENSAVER)
    assert first.said[1] == second.said[1] == "True"
    assert _until(lambda: len(dashboard.told) == 2)
    first.kill()
    assert _until(lambda: len(dashboard.told) == 3)
    assert dashboard.is_running(SCREENSAVER)                      # the other saver
    second.kill()
    assert _until(lambda: not dashboard.is_running(SCREENSAVER))


def test_an_app_that_hangs_counts_as_running_and_holds_nobody_up(make, child):
    """After some fifty callers every place at a hung app's pipe is taken, and Qt's connect waits five seconds for one."""
    child(DASHBOARD, "hangs")
    assert make(SCREENSAVER).is_running(DASHBOARD)
    for _ in range(70):
        saver = make(SCREENSAVER, start=False)
        began = time.perf_counter()
        assert saver.start()
        took = time.perf_counter() - began
        saver.close()
        assert took < 1.0


def test_what_a_dead_app_left_behind_is_no_app(make, child):
    """Windows takes a dead process's name away; on Linux its file stays until the next app clears it."""
    child(SCREENSAVER).kill()
    time.sleep(0.05)
    dashboard = make(DASHBOARD)
    _settle()
    assert not dashboard.is_running(SCREENSAVER) and dashboard.told == []
    assert not [name for name in dashboard._names() if f"{dashboard._realm}.{SCREENSAVER}." in name]


def test_a_start_that_breaks_off_takes_back_what_it_had_said(make, monkeypatch):
    """A saver was found, then something failed: whoever was told that it runs is told again, and nobody runs."""
    make(SCREENSAVER)
    dashboard = make(DASHBOARD, start=False)
    call = dashboard._call

    def broken(name, who):
        call(name, who)
        raise OSError("the next one failed")

    monkeypatch.setattr(dashboard, "_call", broken)
    assert dashboard.start() is False
    assert dashboard.told == [SCREENSAVER, SCREENSAVER] and not dashboard.is_running(SCREENSAVER)


@pytest.mark.parametrize("words", [b"Screensaver\n", b"GET / HTTP/1.1\r\n", b"x" * 500, b"Screensaver 12\nScreensaver 13\n",
                                   b"\xff\xfe 1\n", b"Screensaver 12\n|Screensaver 13\n"])
def test_a_caller_that_is_not_one_of_ours_is_not_counted(make, words):
    from PySide6.QtNetwork import QLocalSocket

    dashboard = make(DASHBOARD)
    stranger = QLocalSocket()
    stranger.connectToServer(dashboard._server.fullServerName())
    for part in words.split(b"|"):
        stranger.write(part)
        stranger.flush()
        _settle()
    assert _until(lambda: stranger.state() == QLocalSocket.LocalSocketState.UnconnectedState)
    assert not dashboard.is_running(SCREENSAVER) and dashboard._connections == {}


def test_apps_of_another_data_folder_are_strangers(make):
    here, there = make(DASHBOARD), make(SCREENSAVER, own_realm="elsewhere" + uuid.uuid4().hex[:6])
    _settle()
    assert not here.is_running(SCREENSAVER) and not there.is_running(DASHBOARD)


def test_a_test_is_a_stranger_to_the_apps_on_the_screen(monkeypatch):
    """The realm is the data folder's, which is the tests' own: a run of ours never pauses the operator's Dashboard."""
    own = shared_realm()
    assert own == shared_realm()
    monkeypatch.setattr("core.settings.storage_paths.resolve_app_data_dir", lambda profile=None: Path("C:/other/SRPSS"))
    assert shared_realm() != own


def test_an_app_that_cannot_listen_runs_on_alone(make, monkeypatch):
    from core import running_apps

    monkeypatch.setattr(running_apps.QLocalServer, "listen", lambda self, name: False)
    alone = make(DASHBOARD, start=False)
    assert alone.start() is False
    assert not alone.is_running(SCREENSAVER)


# The Dashboard's pause ---------------------------------------------------------------------------------------------------
@pytest.fixture
def engine(realm, monkeypatch):
    from core import running_apps
    from engine.screensaver_engine import ScreensaverEngine

    monkeypatch.setattr(running_apps, "shared_realm", lambda: realm)
    made: list[ScreensaverEngine] = []

    def build(profile: str) -> ScreensaverEngine:
        _products.run_as(monkeypatch, _products.product_named(profile))
        made.append(ScreensaverEngine())
        made[-1].kernel._start_running_apps()
        return made[-1]

    yield build
    for engine in made:
        engine.kernel.retire_running_apps()


@pytest.mark.parametrize("saver_first", [False, True])
def test_the_dashboard_is_paused_exactly_while_a_screensaver_runs(engine, make, saver_first):
    from engine.pause_owner import PAUSE_SAVER, PAUSE_USER

    saver = make(SCREENSAVER) if saver_first else None
    dashboard = engine(DASHBOARD)
    if saver is None:
        assert not dashboard.pause_owner.paused
        saver = make(SCREENSAVER)
    owner = dashboard.pause_owner
    assert _until(lambda: owner.reasons == {PAUSE_SAVER})
    assert not owner.manual_resume() and owner.paused             # no hand ends it
    owner.set_reason(PAUSE_USER, True)
    saver.close()
    assert _until(lambda: owner.reasons == {PAUSE_USER})          # and it ends nobody else's


def test_the_savers_end_is_heard_while_the_dashboards_displays_are_rebuilt(engine, make):
    from engine.screensaver_engine import EngineState

    saver, dashboard = make(SCREENSAVER), engine(DASHBOARD)
    assert dashboard.pause_owner.paused
    dashboard._state = EngineState.STOPPING
    saver.close()
    assert _until(lambda: not dashboard.pause_owner.paused)


@pytest.mark.parametrize("profile, other", [(SCREENSAVER, DASHBOARD), (SCREENSAVER, SCREENSAVER), (DASHBOARD, DASHBOARD)])
def test_nobody_else_pauses(engine, make, profile, other):
    ours = engine(profile)
    make(other)
    assert _until(lambda: ours.kernel.running_apps.is_running(other))
    assert not ours.pause_owner.paused


def test_the_screensavers_exit_frees_the_dashboard_before_its_workers_end(engine, make):
    """The kernel's end may wait seconds for its workers: the Dashboard must not."""
    saver, watcher = engine(SCREENSAVER), make(DASHBOARD)
    assert watcher.is_running(SCREENSAVER)
    heard = []

    class Workers:
        def shutdown(self):
            heard.append(_until(lambda: not watcher.is_running(SCREENSAVER)))

    saver._process_supervisor = Workers()
    saver.thread_manager = None
    saver.kernel.end(reason="test")
    assert heard == [True]


@pytest.mark.parametrize("fails", ["initialize", "pictures", "start"])
def test_a_screensaver_that_failed_to_start_pauses_nobody_behind_its_message(engine, make, monkeypatch, fails):
    """Its message stands ten seconds and Settings after it as long as the user likes, with no saver on the screen."""
    import main

    watcher = make(DASHBOARD)
    saver = engine(SCREENSAVER)
    assert _until(lambda: watcher.is_running(SCREENSAVER))
    saver.initialize, saver.start = (lambda: fails == "start"), (lambda: fails != "start")
    saver.no_pictures = fails == "pictures"
    seen, said, opened = [], [], []

    class Message:
        class Icon:
            Warning = 0

        def __init__(self, _icon, _title, text) -> None:
            said.append(text)
            seen.append(_until(lambda: not watcher.is_running(SCREENSAVER)))

        def exec(self) -> None: ...
        def accept(self) -> None: ...
        def raise_(self) -> None: ...
        def activateWindow(self) -> None: ...
        def setWindowFlags(self, _flags) -> None: ...

        def windowFlags(self):
            from PySide6.QtCore import Qt

            return Qt.WindowType.Dialog

    stored = {"sources.folders": ["Z:/no such folder"]}
    monkeypatch.setattr(main, "SettingsManager", lambda: type("S", (), {
        "get_bool": lambda self, key: False, "get": lambda self, key: stored.get(key)})())
    monkeypatch.setattr(main, "ScreensaverEngine", lambda _kernel: saver)
    monkeypatch.setattr(main, "_message_box_class", lambda: Message)
    monkeypatch.setattr(main, "run_config", lambda _app, target=None: opened.append(target) or 7)
    monkeypatch.setattr("core.sources.readiness.has_image_sources", lambda _settings: True)
    assert main.run_screensaver(object()) == 7
    assert seen == [True]
    # Without a picture it names the folder, and Settings opens where folders are chosen.
    assert (stored["sources.folders"][0] in said[0]) is (fails == "pictures")
    assert opened == ["picture_sources" if fails == "pictures" else None]
