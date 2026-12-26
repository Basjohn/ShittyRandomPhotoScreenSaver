"""The lists of what the app asks a driver for, and what is ready (``core/shader_preparation``), without any graphics."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.shader_preparation import lists, shader_index
from core.shader_preparation.labels import PHOTO, transition_label, visualizer_label
from core.shader_preparation.lists import Entry, Store
from core.shader_preparation.notes import NoteKeeper
from core.shader_preparation.order import Order
from core.shader_preparation.shader_index import ShaderIndex
from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT

ROOT = Path(__file__).resolve().parents[1]
DEVICE = {"backend": "vulkan", "device_name": "a card", "driver_version": 1, "qt": "6", "recipe_form": 1}
INDEX = ShaderIndex({"a": "packs/a.qsb", "b": "packs/b.qsb"}, core_shaders=("own",))


def _entry(name: str, shaders=("a", "own"), labels=(), ms: float = 500.0) -> Entry:
    recipe = f"recipe {name}".encode()
    return Entry(hashlib.blake2b(recipe, digest_size=32).digest(), recipe, tuple(shaders), tuple(labels), ms)


def _entries(*entries: Entry) -> dict[bytes, Entry]:
    return {entry.key: entry for entry in entries}


def _everything(entries):
    return entries


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "prepared", "SRPSS_Screensaver.exe")


# ------------------------------------------------------------------------------------------------ a list of recipes

def test_a_list_is_read_as_it_was_written(store):
    one, two = _entry("one", labels=("visualizer/sphere/First",)), _entry("two", shaders=("b",), ms=1234.5)
    assert store.noted() == {}
    assert store.note(_entries(one, two), _everything, DEVICE) is True
    assert store.noted() == _entries(one, two)
    written = store.noted_path.stat().st_mtime_ns
    assert store.note(_entries(one), _everything, DEVICE) is False                  # nothing new: the file is left alone
    assert store.noted_path.stat().st_mtime_ns == written


def test_joined_lists_keep_every_label_and_the_longest_time():
    shipped, mine = _entry("one", labels=("transition/burn",), ms=900.0), _entry("one", labels=("photo",), ms=20.0)
    joined = lists.join(_entries(shipped), _entries(mine, _entry("two")))
    assert joined[shipped.key].labels == ("photo", "transition/burn") and joined[shipped.key].ms == 900.0
    assert len(joined) == 2


def test_a_damaged_entry_costs_itself_and_a_damaged_file_the_file(store):
    one, two = _entry("one"), _entry("two")
    store.note(_entries(one, two), _everything, DEVICE)
    document = json.loads(store.noted_path.read_text(encoding="utf-8"))
    document["entries"][0]["recipe"] = document["entries"][1]["recipe"]     # another recipe under this key
    store.noted_path.write_text(json.dumps(document), encoding="utf-8")
    assert store.noted() == _entries(two)
    store.noted_path.write_text(json.dumps(document)[:-40], encoding="utf-8")
    assert store.noted() == {}
    store.noted_path.write_text(json.dumps({**document, "form": lists.FORM + 1}), encoding="utf-8")
    assert store.noted() == {}


def test_an_entry_whose_shader_is_gone_falls_out(store):
    kept, gone = _entry("kept"), _entry("gone", shaders=("a", "replaced"))
    store.note(_entries(kept, gone), _everything, DEVICE)
    assert store.note(_entries(kept), lambda entries: lists.drawable(entries, INDEX), DEVICE) is True
    assert store.noted() == _entries(kept)


def test_a_kill_in_the_middle_of_a_write_leaves_the_old_file_and_the_next_start_clears_the_new(store):
    store.note(_entries(_entry("one")), _everything, DEVICE)
    half = store.folder / ".noted.json.abc.tmp"
    half.write_text("{", encoding="utf-8")
    store.clear_left_behind()
    assert not half.exists() and store.noted() == _entries(_entry("one"))


def test_two_programs_that_write_at_once_lose_nothing(store):
    """Each reads, joins and writes; without the lock the later one overwrites what the other had just added."""
    script = ("import sys; sys.path.insert(0, sys.argv[1])\n"
              "from pathlib import Path\n"
              "from tests.test_shader_lists import DEVICE, _entries, _entry, _everything\n"
              "from core.shader_preparation.lists import Store\n"
              "store = Store(Path(sys.argv[2]), 'one.exe')\n"
              "for n in range(25): store.note(_entries(_entry(f'{sys.argv[3]} {n}')), _everything, DEVICE)\n")
    runs = [subprocess.Popen([sys.executable, "-c", script, str(ROOT), str(store.folder), who], cwd=ROOT)
            for who in ("first", "second")]
    assert [run.wait(timeout=120) for run in runs] == [0, 0]
    assert len(store.noted()) == 50


# ----------------------------------------------------------------------------------------------------- what is ready

def test_ready_holds_under_its_head_alone(store):
    key, head = _entry("one").key, store.head(DEVICE)
    store.change_ready(head, lambda ready: ready.made(key, 800.0, now=1.0))
    assert store.ready(head).settled(key)
    for other in ({**DEVICE, "driver_version": 2}, {**DEVICE, "qt": "7"}, {**DEVICE, "device_name": "another"}):
        assert not store.ready(store.head(other)).settled(key)
    dashboard = Store(store.folder, "SRPSS_Dashboard.exe")
    assert not dashboard.ready(dashboard.head(DEVICE)).settled(key)
    renamed = json.loads(store.ready_path.read_text(encoding="utf-8"))
    dashboard.ready_path.write_text(json.dumps(renamed), encoding="utf-8")    # a file of another program's, copied
    assert not dashboard.ready(dashboard.head(DEVICE)).settled(key)


def test_a_key_whose_compile_ended_the_process_twice_is_not_tried_again(store):
    key, other, head = _entry("one").key, _entry("two").key, store.head(DEVICE)
    for _time in range(lists.MOST_ENDS):
        assert store.begin(head, other) is True
        assert store.begin(head, key, after=other) is True                              # and the process is gone
    assert store.begin(head, key) is False
    assert store.begin(head, other) is True                                    # it came back each time
    assert store.begin(store.head({**DEVICE, "driver_version": 2}), key) is True       # another driver may do better


def test_an_end_on_purpose_says_nothing_against_the_key(store):
    key, head = _entry("one").key, store.head(DEVICE)
    for _time in range(5):
        assert store.begin(head, key) is True
        store.over(head, key)


def test_a_program_that_draws_on_another_card_is_told(store):
    assert store.draws_elsewhere(DEVICE) == ""                                 # nobody has seen it draw
    store.note({}, _everything, {**DEVICE, "device_name": "the other card"})
    assert store.draws_elsewhere(DEVICE) == "the other card"
    store.note({}, _everything, {**DEVICE, "driver_version": 7})
    assert store.draws_elsewhere(DEVICE) == ""                                 # a new driver is no other card
    assert Store(store.folder, "SRPSS_Dashboard.exe").draws_elsewhere({**DEVICE, "device_name": "x"}) == ""


def _judged(store, took_ms: float, *, mark_ms: float = 2000.0, made: float = 10.0, started: float = 20.0):
    key, head = _entry("one").key, store.head(DEVICE)
    ready = store.ready(head)
    ready.made(key, mark_ms, now=made)
    return ready, ready.judge({key: took_ms}, {key: ("visualizer/sphere/First",)}, started)


def test_a_mark_is_wrong_when_it_took_more_than_half_its_time_again(store):
    ready, wrong = _judged(store, 1500.0)
    assert len(wrong) == 1 and ready.marks == {}
    ready, wrong = _judged(store, 24.0)
    assert wrong == [] and len(ready.marks) == 1


def test_a_mark_is_judged_only_by_a_program_that_began_after_it(store):
    """A driver reads its store when a program starts: one that ran already compiles anew what was just prepared."""
    ready, wrong = _judged(store, 1500.0, made=30.0, started=20.0)
    assert wrong == [] and len(ready.marks) == 1


def test_a_short_compile_is_no_evidence(store):
    ready, wrong = _judged(store, 60.0, mark_ms=80.0)
    assert wrong == [] and len(ready.marks) == 1


def test_a_driver_that_forgets_is_given_one_more_chance(store):
    ready, _wrong = _judged(store, 1500.0)
    assert ready.forgotten == 1 and not ready.off
    key = _entry("one").key
    ready.made(key, 2000.0, now=30.0)
    ready.judge({key: 1900.0}, {key: ("visualizer/sphere/First",)}, 40.0)
    assert ready.off
    assert not ready.under({**ready.head, "driver_version": 2}).off                # another driver begins anew


def test_a_driver_that_kept_it_the_second_time_is_trusted_again(store):
    ready, _wrong = _judged(store, 1500.0)
    key = _entry("one").key
    ready.made(key, 2000.0, now=30.0)
    ready.judge({key: 20.0}, {key: ("visualizer/sphere/First",)}, 40.0)
    assert ready.forgotten == 0


def test_one_wrong_mark_of_many_costs_only_itself(store):
    ready = store.ready(store.head(DEVICE))
    keys = [_entry(str(n)).key for n in range(4)]
    for key in keys:
        ready.made(key, 2000.0, now=10.0)
    took = {key: 20.0 for key in keys} | {keys[0]: 1900.0}
    ready.judge(took, {key: ("visualizer/sphere/First",) for key in keys}, 20.0)
    assert len(ready.marks) == 3 and ready.forgotten == 0


# ---------------------------------------------------------------------------------------------------------- the order

def test_the_open_preset_goes_first_and_a_mode_turned_off_not_at_all():
    names = {"open": "visualizer/sphere/B", "mode": "visualizer/sphere/A", "next": "visualizer/bubble/A",
             "then": "visualizer/devcurve/A", "transition": "transition/burn", "rest": "visualizer/spectrum/A",
             "off": "visualizer/waveform_ribbon/A", "photo": PHOTO}
    entries = _entries(*(_entry(name, labels=(names[name],)) for name in sorted(names)), _entry("nobody"),
                       _entry("both", labels=(names["off"], names["transition"])))
    order = Order("sphere", "B", cycle=("bubble", "devcurve"), off=("waveform_ribbon",))
    arranged = [entry.recipe.decode().split()[1] for entry in Order.from_text(order.text()).arrange(entries)]
    assert set(arranged[:2]) == {"open", "photo"} and arranged[2:5] == ["mode", "next", "then"]
    assert set(arranged[5:7]) == {"transition", "both"} and set(arranged[7:]) == {"rest", "nobody"}


# ----------------------------------------------------------------------------------------------- the notes of a run

class _Core:
    """The core's side: what it was asked for since the last time, told once."""

    def __init__(self) -> None:
        self.pipelines: list = []
        self.uses: list = []
        self.shaders: dict[bytes, tuple[str, ...]] = {}

    def draws(self, entry: Entry, *, asker: str = "window", ms: float | None = None, label: str = "") -> None:
        self.shaders[entry.recipe] = entry.shaders
        self.pipelines.append(SimpleNamespace(key=entry.key, recipe=entry.recipe, asker=asker,
                                              ms=entry.ms if ms is None else ms))
        if label:
            self.uses.append(SimpleNamespace(label=label, key=entry.key))

    def take_notes(self):
        notes = SimpleNamespace(pipelines=self.pipelines, uses=self.uses)
        self.pipelines, self.uses = [], []
        return notes

    def facts(self, recipe: bytes) -> dict:
        return {"shaders": [{"code": name} for name in self.shaders[recipe]]}


def _keeper(core, store, *, submit=lambda work: work(), shipped=lambda: {}, started=100.0) -> NoteKeeper:
    return NoteKeeper(core, store, DEVICE, lambda: INDEX, submit=submit, shipped=shipped, started=lambda: started)


def test_a_quiet_moment_writes_what_was_new_with_who_asked(store):
    core, one = _Core(), _entry("one")
    keeper = _keeper(core, store)
    core.draws(one, asker="twin", ms=700.0, label=visualizer_label("sphere", "First"))
    core.draws(one, asker="window", ms=18.0)
    keeper.quiet_moment()
    held = store.noted()[one.key]
    assert (held.ms, held.labels, held.shaders) == (700.0, ("visualizer/sphere/First",), one.shaders)
    core.uses.append(SimpleNamespace(label=transition_label("burn"), key=one.key))      # nothing made, a new asker
    keeper.quiet_moment()
    assert store.noted()[one.key].labels == ("transition/burn", "visualizer/sphere/First")


def test_what_the_apps_own_list_says_already_is_not_the_users(store):
    core, one = _Core(), _entry("one", labels=("photo",))
    keeper = _keeper(core, store, shipped=lambda: _entries(one))
    core.draws(one, label="photo")
    keeper.quiet_moment()
    assert store.noted() == {}
    core.uses.append(SimpleNamespace(label="visualizer/sphere/Custom", key=one.key))
    keeper.quiet_moment()
    assert list(store.noted()) == [one.key]


def test_the_caller_never_does_the_work_and_asks_once_for_it(store):
    core, one, asked = _Core(), _entry("one"), []
    keeper = _keeper(core, store, submit=asked.append)
    core.draws(one)
    keeper.quiet_moment()
    keeper.quiet_moment()
    assert len(asked) == 1 and core.pipelines and not store.noted_path.exists()
    asked.pop()()
    assert store.noted() == _entries(one)
    keeper.quiet_moment()
    assert len(asked) == 1


def test_a_refused_or_failed_write_keeps_the_notes_for_the_next_moment(store, monkeypatch):
    core, one = _Core(), _entry("one")
    pools = [None, lambda work: work()]

    def submit(work):
        pool = pools.pop(0)
        if pool is None:
            raise RuntimeError("no pool runs")
        pool(work)

    keeper = _keeper(core, store, submit=submit)
    core.draws(one)
    keeper.quiet_moment()
    assert core.pipelines                                                     # not taken yet
    with monkeypatch.context() as broken:
        broken.setattr(lists, "atomic_write_text", lambda *_args: (_ for _ in ()).throw(OSError("the disk is full")))
        keeper.quiet_moment()
    assert store.noted() == {}
    pools.append(lambda work: work())
    keeper.quiet_moment()
    assert store.noted() == _entries(one)


def test_a_run_judges_what_was_called_ready_before_it(store):
    core, one, head = _Core(), _entry("one"), store.head(DEVICE)
    store.change_ready(head, lambda ready: ready.made(one.key, 2000.0, now=50.0))
    keeper = _keeper(core, store, started=100.0)
    core.draws(one, asker="twin", ms=1900.0)
    core.draws(one, asker="window", ms=20.0)
    keeper.quiet_moment()
    assert store.ready(head).marks == {}
    # Control: a list compiled it. Nobody waited, and it says nothing.
    store.change_ready(head, lambda ready: ready.made(one.key, 2000.0, now=50.0))
    core.draws(one, asker="list", ms=1900.0)
    keeper.quiet_moment()
    assert one.key.hex() in store.ready(head).marks


# ---------------------------------------------------------------------------------------------------------- the index

def test_the_index_is_the_packs_own():
    held = shader_index.INDEX_PATH.read_text(encoding="utf-8")
    assert held == shader_index.text(shader_index.build()), "run tools/regen_qrc.py --shaders"


def test_an_index_finds_the_pack_and_only_a_known_shader():
    index = ShaderIndex.shipped(core_shaders=("own",))
    name, path = next(iter(json.loads(shader_index.INDEX_PATH.read_text(encoding="utf-8")).items()))
    assert index.read([name, "own"]) == [(ROOT / path).read_bytes()]
    assert index.holds([name, "own"]) and not index.holds([name, "0" * 64])


@pytest.mark.skipif(not BUILT, reason=NOT_BUILT)
def test_python_names_a_shader_as_the_core_does():
    from rendering.native import loader

    core = loader.load(MODULE_DIR)
    packs = shader_index.packs()
    several = packs[:: max(1, len(packs) // 40)] + [path for path in packs if path.suffix == ".spv"]
    for path in several:
        data = path.read_bytes()
        assert shader_index.code_name(data) == core.pipelines.code_name(data), path.name


def test_a_program_knows_its_own_file_and_its_beginning():
    from core.shader_preparation.notes import process_started
    from core.shader_preparation.program import program_name

    assert program_name().lower().startswith("python") and process_started() <= time.time()
