"""A Visualizer loads its own mode's record schema and no other's, and a coming mode's is there before it is asked for on
the interface's thread (``native_schema``, ``native_route.prepare_mode`` and ``load_ahead``)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from core.visualizer_engine import native_schema
from core.visualizer_engine.packet_abi import MODE_CODES

ROOT = Path(__file__).resolve().parents[1]
MODULES = {**native_schema._SCHEMA_MODULES, **native_schema._RUNTIME_SCHEMA_MODULES}


def _fresh(code: str, *argv: str):
    """``code`` in a process of its own, with ``MODULES`` and ``held()`` (the modes whose schema module is loaded)."""
    head = ("import json, sys\nfrom core.visualizer_engine import native_schema\n"
            "MODULES = {**native_schema._SCHEMA_MODULES, **native_schema._RUNTIME_SCHEMA_MODULES}\n"
            "def held():\n    return sorted(mode for mode, module in MODULES.items() if module in sys.modules)\n")
    done = subprocess.run([sys.executable, "-c", head + code, *argv], cwd=ROOT, capture_output=True, text=True, timeout=120,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@pytest.mark.parametrize("mode_id", sorted(MODULES))
def test_asking_for_one_mode_loads_no_other_mode_s_schema(mode_id):
    # By its name and by the code in a record's head; then the whole table, which must show in the same reading.
    by_name, by_head, every = _fresh("""
mode = sys.argv[1]
size = native_schema.schema_for_mode(mode).layout.size
named = held()
native_schema.admit_slot_head(native_schema.schema_for_mode(mode).schema_id, native_schema.schema_for_mode(mode).mode_code,
                              size, accept="native")
headed = held()
native_schema.native_schemas()
print(json.dumps([named, headed, held()]))
""", mode_id)
    assert by_name == by_head == [mode_id]
    assert every == sorted(MODULES)


def test_a_record_s_head_alone_loads_its_mode_and_no_other():
    held = _fresh("""
from core.visualizer_engine.packet_abi import MODE_CODES
code = MODE_CODES["bubble"]
try:
    native_schema.admit_slot_head(native_schema.native_schema_id(code, 255), code, 16, accept="native")
except native_schema.PayloadRefused as refusal:
    print(json.dumps([refusal.cause, held()]))
""")
    assert held == ["version", ["bubble"]]


def test_the_check_the_core_makes_as_it_loads_asks_for_the_compiled_schemas_alone():
    held = _fresh("""
from rendering.native.packet_reader import python_schema_table
python_schema_table()
print(json.dumps(held()))
""")
    assert held == sorted(native_schema._SCHEMA_MODULES)


@pytest.mark.parametrize("ask", ("prepare_mode", "load_ahead"))
@pytest.mark.parametrize("mode_id", sorted(MODULES))
def test_the_pool_has_loaded_a_coming_mode_s_schema_before_the_bind_asks(mode_id, ask):
    before, after, loads = _fresh("""
import builtins, importlib
from rendering.quick.scene3d import waveform_prefetch
from rendering.quick.visualizer import native_route
waveform_prefetch.reserve = lambda: None                # its pictures are another test's
class Pool:
    work = []
    def submit_io_task(self, work):
        self.work.append(work)
mode = sys.argv[1]
getattr(native_route, sys.argv[2])([mode] if sys.argv[2] == "load_ahead" else mode, Pool())
before = held()
Pool.work.pop()()
after, known = held(), set(sys.modules)
native_route._slot_bytes(sys.argv[1])                   # the bind's own first question
print(json.dumps([before, after, sorted(set(sys.modules) - known)]))
""", mode_id, ask)
    assert mode_id not in before                          # the caller's thread loads nothing ...
    assert mode_id in after and loads == []               # ... and the bind finds it


def test_two_threads_that_ask_at_once_get_one_schema():
    # The pool's preparation and the bind may meet in the middle of a load, for every mode, whichever is first.
    same = _fresh("""
import threading
from rendering.quick.visualizer import native_route
sys.setswitchinterval(1e-5)
answers = {}
def ask(mode, which, gate):
    gate.wait()
    try:
        if which % 2:
            native_route._prepare_first_draw(mode, None)
        answers[mode, which] = id(native_schema.schema_for_mode(mode))
    except BaseException as exc:
        answers[mode, which] = repr(exc)
for mode in MODULES:
    gate = threading.Barrier(4)
    threads = [threading.Thread(target=ask, args=(mode, which, gate)) for which in range(4)]
    for thread in threads: thread.start()
    for thread in threads: thread.join()
print(json.dumps({mode: [answers[mode, which] for which in range(4)] for mode in MODULES}))
""")
    assert set(same) == set(MODULES)
    for mode_id, answers in same.items():
        assert len(set(answers)) == 1 and isinstance(answers[0], int), (mode_id, answers)


def _refusal(schema: int, code: int, size: int) -> tuple[str, str]:
    with pytest.raises(native_schema.PayloadRefused) as refused:
        native_schema.admit_slot_head(schema, code, size, accept="native")
    return refused.value.cause, str(refused.value)


@pytest.mark.parametrize("mode_id", sorted(MODULES))
def test_a_mode_not_loaded_yet_is_refused_for_the_reason_it_has_once_loaded(mode_id, monkeypatch):
    code = MODE_CODES[mode_id]
    schema = native_schema.schema_for_mode(mode_id)
    newer = native_schema.native_schema_id(code, schema.version + 1)
    cases = ((newer, code, schema.layout.size), (schema.schema_id, code, schema.layout.size + 16))
    known = [_refusal(*case) for case in cases]
    monkeypatch.setattr(native_schema, "_loaded", {})
    unknown = []
    for case in cases:
        native_schema._loaded.clear()
        unknown.append(_refusal(*case))
    assert unknown == known and [cause for cause, _text in known] == ["version", "size"]
    assert f"{schema.version + 1} is newer than" in known[0][1]


def test_a_mode_without_a_schema_keeps_its_reasons(monkeypatch):
    monkeypatch.setitem(native_schema._MODES_BY_CODE, 250, "a_mode_without_one")
    cause, text = _refusal(native_schema.native_schema_id(250, 1), 250, 16)
    assert cause == "schema" and "has no native schema in this build" in text
    with pytest.raises(native_schema.NativeSchemaError, match="has no native schema"):
        native_schema.schema_for_mode("a_mode_without_one")
    with pytest.raises(KeyError):
        native_schema.decode_native_payload(native_schema.native_schema_id(250, 1), b"")


def test_a_host_asks_once_a_process_for_the_modes_a_click_may_bring(monkeypatch):
    from rendering.quick.visualizer import native_route

    loaded, jobs = [], []

    def prepare(mode_id, parameters):
        loaded.append((mode_id, parameters))
        if mode_id == "broken":
            raise ImportError("broken")

    monkeypatch.setattr(native_route, "_loaded_ahead", set())
    monkeypatch.setattr(native_route, "_prepare_first_draw", prepare)
    from types import SimpleNamespace

    pool = SimpleNamespace(submit_io_task=jobs.append)
    native_route.load_ahead(["broken", "sphere"], None)                      # no pool: not taken as asked
    native_route.load_ahead(["broken", "sphere", "broken"], pool)
    native_route.load_ahead(["sphere", "bubble"], pool)
    native_route.load_ahead(["broken", "bubble"], pool)
    assert len(jobs) == 2 and loaded == []                                    # nothing on the caller's thread
    for job in jobs:
        job()
    assert loaded == [("broken", None), ("sphere", None), ("bubble", None)]   # one that fails costs the others nothing


def test_the_studio_loads_the_other_modes_once_its_first_is_on_screen(monkeypatch):
    from types import SimpleNamespace

    from core.threading.manager import ThreadManager
    from rendering.quick.visualizer import native_route
    from ui.studio.controller import StudioController
    from ui.studio.editor_controller import EditorController

    asked, pool = [], object()
    monkeypatch.setattr(ThreadManager, "get_app_shared", classmethod(lambda cls: pool))
    monkeypatch.setattr(native_route, "load_ahead", lambda modes, manager: asked.append((modes, manager)))
    monkeypatch.setattr(EditorController, "_on_shown_in_full", lambda self: setattr(self, "_shown_in_full", True))
    monkeypatch.setattr(EditorController, "_on_presented", lambda self: setattr(self, "state", "presented"))
    monkeypatch.setattr(StudioController, "modes", lambda self: (("spectrum", "S"), ("sphere", "O"), ("bubble", "B")))
    for first, second in (("_on_presented", "_on_shown_in_full"), ("_on_shown_in_full", "_on_presented")):    # a slow open: the other way round
        studio = StudioController.__new__(StudioController)
        studio.adapter, studio.state, studio._shown_in_full = SimpleNamespace(mode_id="spectrum"), "opening", False
        getattr(studio, first)()
        assert asked == []
        getattr(studio, second)()
        assert asked == [(["sphere", "bubble"], pool)]
        asked.clear()
    studio.state = "closed"
    studio._on_shown_in_full()
    assert asked == []


def test_a_pool_that_refuses_the_job_leaves_the_modes_to_be_asked_for_again(monkeypatch):
    from types import SimpleNamespace

    from rendering.quick.visualizer import native_route

    monkeypatch.setattr(native_route, "_loaded_ahead", set())
    jobs = []

    def refuse(_job):
        raise RuntimeError("the pool has ended")

    with pytest.raises(RuntimeError):
        native_route.load_ahead(["sphere"], SimpleNamespace(submit_io_task=refuse))
    native_route.load_ahead(["sphere"], SimpleNamespace(submit_io_task=jobs.append))
    assert len(jobs) == 1


def test_a_mode_asked_for_is_told_to_the_engine_at_once_and_a_failure_costs_no_session(monkeypatch):
    from types import SimpleNamespace

    from core.process.types import MessageType
    from rendering.quick.visualizer import native_route
    from widgets.spotify_visualizer.engine_worker_link import EngineWorkerFailure, EngineWorkerLink
    from widgets.spotify_visualizer.quick_display_visualizer_owner import QuickDisplayVisualizerOwner

    monkeypatch.setattr(native_route, "prepare_mode", lambda mode, manager: False)
    link = EngineWorkerLink.__new__(EngineWorkerLink)
    sent = []
    link._send = lambda message, payload, **ways: sent.append((message, payload, ways))
    link._report_lost = lambda failure: pytest.fail("a head start that fails ended the session")
    link._closed = False
    owner = QuickDisplayVisualizerOwner.__new__(QuickDisplayVisualizerOwner)
    owner._worker, owner._thread_manager, owner._preparation_held = link, None, False
    owner._prepare_requested_mode("sphere", "sphere")
    assert sent == []                                        # the mode in use has all it needs
    owner._prepare_requested_mode("sphere", "bubble")
    (message, payload, ways), = sent
    assert message == MessageType.VIS_PREPARE_MODE and payload == {"mode": "sphere"}
    ways["on_failed"](EngineWorkerFailure("not sent"))


def test_the_engine_loads_what_a_coming_mode_steps_with_when_it_is_told_and_keeps_its_session():
    replies, late, still = _fresh("""
import queue
from core.process.types import MessageType, WorkerMessage
from core.visualizer_engine.engine_worker import EngineSession, VisualizerEngineWorker
from widgets.spotify_visualizer.logical_edges import load_what_a_mode_steps_with
worker = VisualizerEngineWorker(queue.Queue(), queue.Queue())
tell = lambda mode: worker.handle_message(WorkerMessage(msg_type=MessageType.VIS_PREPARE_MODE, seq_no=1, correlation_id="1", payload={"mode": mode})).success
replies = [tell("extruded_bubble")]                      # no session: nothing to load for
session = worker._session = object.__new__(EngineSession)
replies += [tell("extruded_bubble"), tell("not_a_mode")]
known = set(sys.modules)
load_what_a_mode_steps_with("extruded_bubble")
print(json.dumps([replies, sorted(set(sys.modules) - known), worker._session is session]))
""")
    assert replies == [True, True, True] and late == [] and still
