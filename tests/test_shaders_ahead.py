"""Who compiles ahead while Settings is open (``rendering/quick/shaders_ahead.py``), the running app's own helpings
(``core/shader_preparation/helpings.py``) and the one of a name that may (``holding.py``). No graphics: the core's compile
threads are ``_Window``, the preparer a real process with a driver that only takes time."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from core.shader_preparation import holding, running
from core.shader_preparation.helpings import Helpings
from core.shader_preparation.lists import Store
from core.shader_preparation.order import Order
from core.shader_preparation.shader_index import ShaderIndex
from rendering.quick import bootstrap, shader_notes, shaders_ahead
from tests.shader_preparer_child import DEVICE, entries

ROOT = Path(__file__).resolve().parents[1]
CHILD = ROOT / "tests" / "shader_preparer_child.py"
OPEN = Order("sphere", "A")


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "prepared", "python.exe")


class _Window:
    """``Pipelines.submit``: it compiles what it is told to have compiled."""

    def __init__(self) -> None:
        self.runs = True
        self.taken: list[list[bytes]] = []
        self.state_of: dict[bytes, dict] = {}
        self.dropped = 0

    def submit(self, recipes):
        if not self.runs:
            return None, "no running window has two compile threads"
        self.taken.append([listed.recipe for listed in recipes])
        return _Ticket(self, self.taken[-1]), ""

    def compiled(self, state: str = "made", ms: float = 700.0) -> None:
        for recipe in self.taken[-1]:
            self.state_of.setdefault(recipe, {"state": state, "ms": ms, "why": "" if state == "made" else "because"})


class _Ticket:
    def __init__(self, window: _Window, recipes: list[bytes]) -> None:
        self._window, self._recipes = window, recipes

    def state(self) -> dict:
        waiting = {"state": "running", "ms": 0.0, "why": ""}
        return {"recipes": [self._window.state_of.get(recipe, waiting) for recipe in self._recipes]}

    def drop(self) -> None:
        self._window.dropped += 1
        self._recipes = []


def _helpings(window, store, work) -> Helpings:
    helpings = Helpings(window, store, DEVICE, lambda: ShaderIndex({}), shipped=lambda: {e.key: e for e in work})
    helpings.arrange(OPEN)
    return helpings


# ------------------------------------------------------------------------------------------------------- the helpings

def test_a_helping_is_one_long_entry_or_a_dozen_short(store):
    window, short = _Window(), entries(40, ms=30.0)
    long = [entry.with_((), 4000.0) for entry in entries(42)[40:]]
    helpings = _helpings(window, store, long + short)
    while helpings.progress.left:
        assert helpings.hand_over() == "" and helpings.is_out
        assert helpings.over() is False                                          # it is out until the window is through
        window.compiled()
        assert helpings.over() is True
    helpings.stand()
    assert [len(helping) for helping in window.taken] == [1, 1, 12, 12, 12, 4]
    ready = store.ready(store.head(DEVICE))
    assert len(ready.marks) == 42 and helpings.progress.done == 42 and store.suspected(store.head(DEVICE)) == set()


def test_what_no_thread_has_begun_is_taken_back(store):
    """Three are out: one is made, one is being compiled, one waits."""
    window, head = _Window(), store.head(DEVICE)
    helpings = _helpings(window, store, entries(3, ms=30.0))
    helpings.hand_over()
    window.state_of[b"recipe 0"] = {"state": "made", "ms": 30.0, "why": ""}
    window.state_of[b"recipe 2"] = {"state": "waiting", "ms": 0.0, "why": ""}
    helpings.take_back()
    helpings.stand()
    assert not helpings.is_out and window.dropped == 1 and helpings.progress.left == 2 and helpings.progress.done == 1
    assert len(store.ready(head).marks) == 1 and store.suspected(head) == set()
    assert helpings.hand_over() == "" and window.taken[-1] == [b"recipe 1", b"recipe 2"]


def test_the_lists_are_read_once_and_a_helping_is_two_writes(store, monkeypatch):
    """Settings is in use meanwhile."""
    from core.shader_preparation import lists

    window, writes, reads = _Window(), [], []
    helpings = _helpings(window, store, entries(40, ms=300.0))
    real, noted = lists.atomic_write_text, Store.noted
    monkeypatch.setattr(lists, "atomic_write_text", lambda path, text: (writes.append(path.name), real(path, text)))
    monkeypatch.setattr(Store, "noted", lambda self: (reads.append(1), noted(self))[1])
    while helpings.progress.left:
        helpings.hand_over()
        window.compiled()
        helpings.over()
    assert not reads and len(window.taken) > 5 and len(writes) <= 2 * len(window.taken)


def test_another_order_leaves_the_helping_that_is_out_alone(store):
    work = [entry.with_((f"visualizer/{mode}/A",), 0.0) for entry, mode in zip(entries(3, ms=2000.0), "abc")]
    window = _Window()
    helpings = Helpings(window, store, DEVICE, lambda: ShaderIndex({}), shipped=lambda: {e.key: e for e in work})
    helpings.arrange(Order("a", "A"))
    helpings.hand_over()
    helpings.arrange(Order("c", "A"))
    window.compiled()
    assert helpings.over() and helpings.hand_over() == "" and window.taken == [[b"recipe 0"], [b"recipe 2"]]


def test_what_a_window_dropped_as_it_went_goes_to_the_next(store):
    window = _Window()
    helpings = _helpings(window, store, entries(1))
    helpings.hand_over()
    window.compiled("dropped")
    assert helpings.over() and store.ready(store.head(DEVICE)).marks == {}
    window.runs, window.state_of = False, {}
    assert "window" in helpings.hand_over() and not helpings.is_out and helpings.progress.left == 1
    window.runs = True
    assert helpings.hand_over() == "" and window.taken == [[b"recipe 0"]] * 2


def test_only_the_one_that_ends_the_app_is_left_out(store):
    """A dozen were being compiled when the process went: they go one by one, until one of them has done it again."""
    work = entries(12, ms=30.0)
    head = store.head(DEVICE)
    for start in range(4):
        window = _Window()
        helpings = _helpings(window, store, work)                                # a new process
        while helpings.progress.left:
            helpings.hand_over()
            if not helpings.is_out or b"recipe 5" in window.taken[-1]:
                break                                                            # here it goes, or nothing is left
            window.compiled()
            helpings.over()
    ready = store.ready(head)
    assert set(ready.left_out) == {work[5].key.hex()} and len(ready.marks) == 11


def test_the_apps_end_holds_nothing_against_what_it_leaves_behind(store):
    for _start in range(3):
        helpings = _helpings(_Window(), store, entries(1, ms=9000.0))
        helpings.hand_over()
        assert store.suspected(store.head(DEVICE))
        helpings.left_behind()
    assert store.suspected(store.head(DEVICE)) == set() and _helpings(_Window(), store, entries(1)).progress.left == 1


def test_a_driver_that_refuses_everything_is_not_asked_on(store):
    window = _Window()
    helpings = _helpings(window, store, entries(9, ms=2000.0))
    why = ""
    while not why:
        why = helpings.hand_over()
        window.compiled("failed")
        helpings.over()
    helpings.stand()
    assert "refuses" in why and len(window.taken) < 9
    ready = store.ready(store.head(DEVICE))
    assert ready.left_out == {} and ready.failed == {} and not store.suspected(store.head(DEVICE))


# ------------------------------------------------------------------------------------------------------- the one name

def test_beside_a_program_of_its_name_a_preparer_compiles_nothing(store):
    """The driver gives it another store, in which it would call everything ready that is not."""
    app = subprocess.Popen([sys.executable, str(CHILD), str(store.folder), "hold"], stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE, text=True, cwd=ROOT)
    assert app.stdout.readline().strip() == "True"
    preparer = subprocess.run([sys.executable, str(CHILD), str(store.folder), "compile", "10", "3"], cwd=ROOT,
                              capture_output=True, text=True, timeout=60)
    assert preparer.returncode == 2 and "recipe" not in preparer.stdout and not store.ready_path.exists()
    app.communicate("", timeout=60)


def test_a_program_name_is_one_process_at_a_time_and_goes_with_it(tmp_path):
    first = subprocess.Popen([sys.executable, str(CHILD), str(tmp_path), "hold"], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, cwd=ROOT)
    assert first.stdout.readline().strip() == "True"
    assert holding.hold(tmp_path, "python.exe") is False and not holding.holds(tmp_path, "python.exe")
    assert holding.hold(tmp_path, "SRPSS_Dashboard.exe") is True                 # another name has a store of its own
    first.communicate("", timeout=60)
    assert holding.hold(tmp_path, "python.exe") is True and holding.holds(tmp_path, "python.exe")
    assert holding.hold(tmp_path, "python.exe") is True


# ------------------------------------------------------------------------------------------------------ who compiles

@pytest.fixture
def ahead(qapp, app_shared_thread_manager, monkeypatch, store):
    monkeypatch.setattr(shader_notes, "followed", lambda: None)
    monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "vulkan")
    monkeypatch.setattr(bootstrap, "backend_started", lambda: False)
    made = []

    def make(*what):
        made.append(shaders_ahead.ShadersAhead(
            command=lambda: (sys.executable, [str(CHILD), str(store.folder), *map(str, what)])))
        return made[-1]

    yield make
    for each in made:
        each._leave()
        each._hear_no_more()                                                     # the product's one listens to its process's end


def _follow(monkeypatch, window, store, work, *, holds=True) -> None:
    monkeypatch.setattr("core.shader_preparation.lists.shipped", lambda: {entry.key: entry for entry in work})
    monkeypatch.setattr(Helpings.__init__, "__kwdefaults__", {"shipped": lambda: {entry.key: entry for entry in work}})
    followed = shader_notes.Followed(window, store, DEVICE, lambda: ShaderIndex({}), holds)
    monkeypatch.setattr(shader_notes, "followed", lambda: followed)


class _Card:
    """A Visualizer's owner, for ``running``."""


def test_while_a_visualizer_of_the_app_runs_nothing_is_handed_over(ahead, monkeypatch, store, qtbot):
    window, first, second = _Window(), _Card(), _Card()
    _follow(monkeypatch, window, store, entries(3, ms=2000.0))
    running.tell(first, True)
    app = ahead("compile", 1, 1)
    app.prepare(OPEN)
    qtbot.wait(100)
    assert not window.taken and shaders_ahead.A_VISUALIZER_RUNS in app.held_back
    running.tell(second, True)
    running.tell(first, False)
    qtbot.wait(50)
    assert not window.taken                                                      # the other one runs
    running.tell(second, False)
    qtbot.waitUntil(lambda: len(window.taken) == 1)
    running.tell(first, True)                                                    # it wakes while one is compiled
    window.compiled()
    qtbot.waitUntil(lambda: app.progress.done == 1)                              # that one counts
    qtbot.wait(2 * shaders_ahead._ASKED_EVERY_MS)
    assert len(window.taken) == 1 and app.progress.left == 2
    running.tell(first, False)
    for number in (2, 3):
        qtbot.waitUntil(lambda: len(window.taken) == number)
        window.compiled()
    qtbot.waitUntil(lambda: not app.at_work)
    assert app.progress.left == 0


def test_after_one_event_loop_the_same_owner_still_hears_the_next_ones_visualizers(ahead, monkeypatch, store, qtbot):
    """Finish & Run (/c): Settings' loop ends with ``aboutToQuit``, and the same process runs the saver."""
    window, card = _Window(), _Card()
    _follow(monkeypatch, window, store, entries(2, ms=2000.0))
    app = ahead("compile", 1, 1)
    app._leave()
    running.tell(card, True)
    app.prepare(OPEN)
    qtbot.wait(100)
    assert not window.taken and shaders_ahead.A_VISUALIZER_RUNS in app.held_back
    running.tell(card, False)
    qtbot.waitUntil(lambda: len(window.taken) == 1)


def test_a_visualizer_that_starts_while_a_step_is_queued_keeps_it_from_handing_over(ahead, monkeypatch, store, qtbot):
    window, card, queued = _Window(), _Card(), []
    _follow(monkeypatch, window, store, entries(2, ms=2000.0))
    monkeypatch.setattr(shader_notes, "on_the_pool", queued.append)
    app = ahead("compile", 1, 1)
    app.prepare(OPEN)
    running.tell(card, True)
    queued.pop()()                                                               # the pool comes to it only now
    qtbot.waitUntil(lambda: not app._stepping)
    assert not window.taken and not queued and app.progress.left == 2
    assert store.suspected(store.head(DEVICE)) == set()                          # and nothing stands as begun
    running.tell(card, False)
    queued.pop()()
    assert window.taken == [[b"recipe 0"]]


def test_while_a_themes_preview_lives_nobody_compiles(ahead, store, qtbot):
    """Its process draws under this program's name: beside it another one's compiles land in a store nobody reads."""
    app, preview = ahead("compile", 1500, 2), _Card()
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: app.at_work, timeout=20_000)
    running.tell(preview, True, running.A_THEME_PREVIEW)
    qtbot.waitUntil(lambda: app._process is None, timeout=5_000)
    assert app.held_back == {running.A_THEME_PREVIEW} and not running.any_runs()
    running.tell(preview, False, running.A_THEME_PREVIEW)
    qtbot.waitUntil(lambda: app._process is not None, timeout=5_000)


def test_a_studio_runs_a_visualizer_while_its_scene_plays():
    from ui.studio.transport import StudioTransport

    now = [0.0]
    transport = StudioTransport(1.0, clock=lambda: now[0], on_playing=running.tell)
    transport.loop = False
    transport.play()
    assert running.any_runs()
    for _ in range(12):
        now[0] += 0.1
        transport.on_frame()
    assert not transport.playing and not running.any_runs()                      # it played to its end
    transport.play()
    assert running.any_runs()
    transport.stop()                                                             # the Studio closes
    assert not running.any_runs()


def test_a_running_app_compiles_itself_and_pause_only_stops_the_next_helping(ahead, monkeypatch, store, qtbot):
    window = _Window()
    _follow(monkeypatch, window, store, entries(3, ms=2000.0))
    app = ahead("compile", 1, 1)
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: len(window.taken) == 1)
    app.hold_back(shaders_ahead.PAUSE)
    window.compiled()
    qtbot.waitUntil(lambda: app.progress.done == 1)                              # what was in flight counts
    qtbot.wait(2 * shaders_ahead._ASKED_EVERY_MS)
    assert len(window.taken) == 1 and app.at_work and app.held_back == {shaders_ahead.PAUSE}
    app.go_on(shaders_ahead.PAUSE)
    for number in (2, 3):
        qtbot.waitUntil(lambda: len(window.taken) == number)
        window.compiled()
    qtbot.waitUntil(lambda: not app.at_work)
    assert app.progress.left == 0 and app._process is None and len(store.ready(store.head(DEVICE)).marks) == 3


def test_with_the_settings_closed_nothing_more_is_handed_over(ahead, monkeypatch, store, qtbot):
    window = _Window()
    _follow(monkeypatch, window, store, entries(2, ms=2000.0))
    app = ahead("compile", 1, 1)
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: len(window.taken) == 1)
    app.rest()
    window.compiled()
    qtbot.waitUntil(lambda: app.progress.done == 1)
    qtbot.wait(2 * shaders_ahead._ASKED_EVERY_MS)
    assert len(window.taken) == 1


@pytest.mark.parametrize("why", ("second", "no window", "opengl"))
def test_where_nobody_can_nobody_does(ahead, monkeypatch, store, qtbot, why):
    window = _Window()
    if why == "second":
        _follow(monkeypatch, window, store, entries(2), holds=False)
    elif why == "no window":
        monkeypatch.setattr(bootstrap, "backend_started", lambda: True)
    else:
        monkeypatch.setattr(bootstrap, "quick_backend_api", lambda: "opengl")
    app = ahead("compile", 1, 1)
    app.prepare(OPEN)
    qtbot.wait(100)
    assert not window.taken and app._process is None and not app.at_work


def test_settings_by_itself_has_a_process_do_it(ahead, store, qtbot):
    app = ahead("compile", 40, 5)
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: app.at_work, timeout=20_000)
    qtbot.waitUntil(lambda: app._process is None, timeout=20_000)
    assert app.progress.done == 5 and not app.at_work and len(store.ready(store.head(DEVICE)).marks) == 5


def test_pause_ends_the_process_in_the_middle_and_go_on_goes_on(ahead, store, qtbot):
    app = ahead("compile", 1500, 2)
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: app.at_work, timeout=20_000)
    app.hold_back(shaders_ahead.PAUSE)
    qtbot.waitUntil(lambda: app._process is None, timeout=5_000)
    assert app.at_work and store.suspected(store.head(DEVICE)) == set()
    app.go_on(shaders_ahead.PAUSE)
    qtbot.waitUntil(lambda: not app.at_work, timeout=20_000)
    assert len(store.ready(store.head(DEVICE)).marks) == 2


@pytest.mark.parametrize("by", ("a process", "the app"))
def test_on_a_battery_from_the_start_it_is_only_counted_how_much_is_left(ahead, monkeypatch, store, qtbot, by):
    """So that Settings can say it waits; without anything left it says nothing."""
    window = _Window()
    if by == "the app":
        _follow(monkeypatch, window, store, entries(3))
    app = ahead("compile", 20, 3)
    app.hold_back(shaders_ahead.ON_BATTERY)
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: app.at_work and app._process is None, timeout=20_000)
    qtbot.wait(100)
    assert (app.progress.done, app.progress.left) == (0, 3) and not window.taken
    assert app._process is None and not store.ready(store.head(DEVICE)).marks
    app.go_on(shaders_ahead.ON_BATTERY)                                           # plugged in
    if by == "the app":
        qtbot.waitUntil(lambda: bool(window.taken))
    else:
        qtbot.waitUntil(lambda: not app.at_work, timeout=20_000)
        assert len(store.ready(store.head(DEVICE)).marks) == 3


def test_the_app_that_starts_is_not_answered_with_another_process(ahead, store, qtbot):
    """Whoever takes the name ends the preparer itself; it is not started again under the app."""
    from core.shader_preparation import ending

    app = ahead("compile", 60_000, 2)
    app.prepare(OPEN)
    qtbot.waitUntil(lambda: app.at_work, timeout=20_000)
    ending.end_preparer(store.folder)
    qtbot.waitUntil(lambda: app._process is None, timeout=5_000)
    qtbot.wait(100)
    assert app._process is None and not app.at_work
