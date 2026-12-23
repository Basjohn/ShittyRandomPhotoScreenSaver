"""Native core P2 work order 4: the visualizer engine worker (P2a, the tick out of process).

The identity gate: fed the same post-DSP inputs, the engine session produces, through the frame packet ABI, exactly
the frames the production owner's in-process tick produces, for every mode; in a ``WorkerType.VISUALIZER`` process
under ``ProcessSupervisor`` too, which loads no Qt Quick, QML or Widgets."""
import pytest

from core.process.supervisor import ProcessSupervisor
from core.process.types import MessageType, WorkerType
from core.visualizer_engine.engine_worker import EngineSession, visualizer_worker_main
from core.visualizer_engine.packet_mailbox import PacketMailbox


def _modes():
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    return tuple(d.mode_id for d in iter_all_visualizer_mode_descriptors())


GENERATION = 9001


def _in_process(evidence, clip, mode):
    """The owner's digests, and the view its main side would send after each frame (applied before the next tick)."""
    replay = evidence.owner_replay(clip, mode, generation=GENERATION)
    return replay["digests"], replay["views"]


def _views_before_ticks(views):
    """For each tick index, the view message to apply first (None when it did not change), as the link sends it."""
    out, sent = [None], None
    for snapshot in views[:-1]:
        out.append(None if snapshot == sent else snapshot)
        sent = snapshot if snapshot != sent else sent
    return out


@pytest.mark.qt
@pytest.mark.parametrize("mode", _modes())
def test_the_engine_session_ticks_the_owners_frames_through_the_abi(qt_app, mode):
    import tools.expanded_visualizer_evidence as evidence

    clip = evidence.shipped_clip(1.5)
    expected, views = _in_process(evidence, clip, mode)
    reader = PacketMailbox(role="reader")
    session = EngineSession(mapping=reader.mapping_name, mode=mode, runtime_generation=GENERATION)
    try:
        seen = []
        for feature, view in zip(clip.frames, _views_before_ticks(views)):
            if view is not None:
                session.set_view(**evidence.view_message(view))
            session.tick(feature)
            seen.append(evidence.frame_digest(reader.take().state))
    finally:
        session.close()
        reader.close()
    assert len(expected) > 30 and seen == expected, mode


@pytest.mark.qt
def test_the_worker_process_ticks_identical_frames_for_every_mode(qt_app):
    import tools.expanded_visualizer_evidence as evidence

    clip = evidence.shipped_clip(1.0)
    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, visualizer_worker_main)
    assert supervisor.start(WorkerType.VISUALIZER)
    try:
        for mode in _modes():
            expected, views = _in_process(evidence, clip, mode)
            reader = PacketMailbox(role="reader")
            try:
                configured = supervisor.send_request_and_await_response(
                    WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE,
                    {"mapping": reader.mapping_name, "mode": mode, "runtime_generation": GENERATION},
                    timeout_ms=60_000)
                assert configured is not None and configured.success, (mode, configured and configured.error)
                seen = []
                for feature, view in zip(clip.frames, _views_before_ticks(views)):
                    if view is not None:
                        viewed = supervisor.send_request_and_await_response(
                            WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW, evidence.view_message(view),
                            timeout_ms=30_000)
                        assert viewed is not None and viewed.success, (mode, viewed and viewed.error)
                    response = supervisor.send_request_and_await_response(
                        WorkerType.VISUALIZER, MessageType.VIS_INPUT, {"frame": feature}, timeout_ms=30_000)
                    assert response is not None and response.success, (mode, response and response.error)
                    seen.append(evidence.frame_digest(reader.take().state))
                stopped = supervisor.send_request_and_await_response(
                    WorkerType.VISUALIZER, MessageType.VIS_STOP, {}, timeout_ms=30_000)
                assert stopped is not None and stopped.success
            finally:
                reader.close()
            assert len(expected) > 20 and seen == expected, mode
    finally:
        supervisor.shutdown()
    assert not supervisor.is_running(WorkerType.VISUALIZER)


_PROBE = r"""
import json, sys
from core.process.supervisor import ProcessSupervisor
from core.process.types import MessageType, WorkerType
from core.visualizer_engine.engine_worker import visualizer_worker_main
from core.visualizer_engine.packet_mailbox import PacketMailbox
if __name__ == "__main__":
    import tools.expanded_visualizer_evidence as evidence

    frame = evidence.shipped_clip(0.05).frames[0]
    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, visualizer_worker_main)
    supervisor.start(WorkerType.VISUALIZER)
    loaded = {}
    # At spawn (no session yet), then after the first activation (one live configure: the owner's configuration),
    # in call order: checkpoint audit 5, A5-L2.
    stopped = supervisor.send_request_and_await_response(WorkerType.VISUALIZER, MessageType.VIS_STOP, {},
                                                         timeout_ms=60000)
    loaded["@spawn"] = stopped.payload["qt_modules"]
    for mode in sys.argv[1:]:
        # P2b's live engine first (its ThreadManager, capture lane, compute pool and recorded capture, one input
        # ticked), then the reply of a plain configure lists every Qt module the process has loaded so far.
        reader = PacketMailbox(role="reader")
        configured = supervisor.send_request_and_await_response(
            WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE,
            {"mapping": reader.mapping_name, "mode": mode, "runtime_generation": 1, "inputs": "live"}, timeout_ms=60000)
        loaded.setdefault("@first_activation", configured.payload["qt_modules"])
        ticked = supervisor.send_request_and_await_response(
            WorkerType.VISUALIZER, MessageType.VIS_INPUT, {"frame": frame}, timeout_ms=60000)
        reader.close()
        if not (ticked and ticked.success):
            loaded[mode] = repr(ticked and ticked.error)
            continue
        reader = PacketMailbox(role="reader")
        response = supervisor.send_request_and_await_response(
            WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE,
            {"mapping": reader.mapping_name, "mode": mode, "runtime_generation": 1}, timeout_ms=60000)
        loaded[mode] = response.payload["qt_modules"] if response and response.success else repr(response and response.error)
        reader.close()
    supervisor.shutdown()
    print(json.dumps(loaded))
"""


def test_the_worker_loads_no_gui_stack_in_a_production_spawn(tmp_path):
    # A fresh interpreter, as the app spawns it: the worker loads QtCore only, at spawn and after every mode's
    # activation, never QtGui, Quick, QML or Widgets; the live engine (P2b) adds nothing to that. (A child spawned from
    # inside pytest also carries the test environment's imports, so this runs outside it.) Flipped by work order 5
    # slice 5.4 (checkpoint audit 5, A5-L2): the presentation config the tick reads holds its colours Qt-free
    # (``config_applier._color_or_none`` gives the (r, g, b, a) a QColor froze to), so an activation loads no QtGui.
    import json
    import subprocess
    import sys
    from pathlib import Path

    script = tmp_path / "probe.py"
    script.write_text(_PROBE, encoding="utf-8")
    root = Path(__file__).resolve().parents[1]
    out = subprocess.run([sys.executable, str(script), *_modes()], cwd=root, capture_output=True, text=True,
                         timeout=300, env={**__import__("os").environ, "PYTHONPATH": str(root)})
    assert out.returncode == 0, out.stderr[-2000:]
    loaded = json.loads(out.stdout.strip().splitlines()[-1])
    spawn, first = loaded.pop("@spawn"), loaded.pop("@first_activation")
    assert set(spawn) <= {"PySide6.QtCore"}, spawn
    assert set(first) <= {"PySide6.QtCore"}, first                       # slice 5.4: QtCore only after an activation
    assert set(loaded) == set(_modes())
    for mode, modules in loaded.items():
        assert isinstance(modules, list) and set(modules) <= {"PySide6.QtCore"}, (mode, modules)


@pytest.mark.qt
def test_a_setting_that_hears_raw_bands_has_them_in_a_replay_and_crosses_the_mailbox(qt_app):
    """Neon Lake's Water Swell hears the recording's own bands and rides in every frame; the codec refused its value once."""
    import tools.expanded_visualizer_evidence as evidence
    from tests._visualizer_frozen_settings import frozen_visualizer_settings

    settings = {**frozen_visualizer_settings("shockwave_grid"), "shockwave_grid_water_swell": 1.0}
    reader = PacketMailbox(role="reader")
    session = EngineSession(mapping=reader.mapping_name, mode="shockwave_grid", runtime_generation=GENERATION, settings=settings)
    try:
        for feature in evidence.shipped_clip(2.0).frames:
            session.tick(feature)
        swell = reader.take().state.mode_state.water_swell
        assert swell.moving and swell.sea > 0.0 and swell.clock > 0.0
    finally:
        session.close()
        reader.close()


@pytest.mark.qt
def test_sessions_never_reuse_a_drift_family_label(qt_app):
    # Extruded Bubble's drift revisions are the renderer's geometry cache identity: two sessions (a mode switch, a
    # restarted worker) with their own namespaces never share one, so a stale geometry can never be reused.
    import tools.expanded_visualizer_evidence as evidence

    clip = evidence.shipped_clip(1.0)
    seen = {}
    for namespace in (3, 4):
        reader = PacketMailbox(role="reader")
        session = EngineSession(mapping=reader.mapping_name, mode="extruded_bubble", runtime_generation=GENERATION,
                                label_namespace=namespace)
        revisions = set()
        try:
            for feature in clip.frames:
                session.tick(feature)
                frame = reader.take().state
                for family in getattr(frame.mode_state, "drift_families", ()) or ():
                    revisions.add(int(family.revision))
        finally:
            session.close()
            reader.close()
        assert revisions and all(revision >> 32 == namespace for revision in revisions), (namespace, revisions)
        seen[namespace] = revisions
    assert not seen[3] & seen[4]
    with pytest.raises(ValueError):
        EngineSession(mapping="unused", mode="spectrum", runtime_generation=1, label_namespace=-1)


@pytest.mark.qt
def test_the_worker_writer_wakes_the_owner_on_every_publish(qt_app):
    # Across processes the edge cannot be derived from the reader's acknowledgement (it lands only after the decode,
    # so a publish in between was mistaken for "still unread" and no wake was ever sent again: audit C1). One byte per
    # publish; the owner's emitter coalesces them.
    import tools.expanded_visualizer_evidence as evidence

    class Recorder:
        def __init__(self):
            self.sent = 0

        def send_bytes(self, _data):
            self.sent += 1

        def close(self):
            pass

    from core.visualizer_engine import packet_mailbox

    frames = evidence.shipped_clip(0.3).frames
    reader = PacketMailbox(role="reader")
    sender = Recorder()
    session = EngineSession(mapping=reader.mapping_name, mode="spectrum", runtime_generation=GENERATION)
    from core.framed_view import VIEW_MESSAGE_VERSION

    session.set_view(version=VIEW_MESSAGE_VERSION, extent=(400.0, 300.0), rotations={},
                     display_motion_span_px=300.0)
    session.mailbox._wake_sender = sender                 # the writer end of the owner's wake pipe
    # The recorder stands in for the pipe's non-blocking write (slice 5.5): one byte per publish.
    saved = packet_mailbox.send_wake_byte_without_blocking
    packet_mailbox.send_wake_byte_without_blocking = lambda conn: (conn.send_bytes(b"w"), True)[1]
    try:
        session.tick(frames[0])
        reader.peek()                                     # the owner has accepted but not yet acknowledged
        session.tick(frames[1])
        reader.take()
        session.tick(frames[2])
        session.tick(frames[3])
        assert sender.sent == 4
    finally:
        packet_mailbox.send_wake_byte_without_blocking = saved
        session.close()
        reader.close()


def _free_running_writer(mapping, wake, count, words):
    import time

    mailbox = PacketMailbox(role="writer", attach=mapping, wake_sender=wake)
    try:
        for index in range(1, count+1):
            mailbox.publish((index,)*words, generation=1, activation_id=1, now_ts=float(index))
            time.sleep(1/165)
    finally:
        mailbox.close()


def test_a_free_running_writer_never_strands_or_tears_a_frame():
    # Audit C1: a writer in its own process at ~165 Hz, the reader taking on wakes with random 0-20 ms stalls; the
    # newest frame is always taken by a wake (the old edge rule stranded the reader). Any frame taken is whole (its
    # payload repeats its own number), though a free run rarely lands a torn read at all: the C2 tests interleave.
    import multiprocessing
    import random
    import threading

    count, words = 330, 4096
    reader = PacketMailbox(role="reader")
    receiver, sender = multiprocessing.Pipe(duplex=False)
    woke = threading.Event()
    reader.set_wake_callback(woke.set)
    reader.listen_for_wakes(receiver)
    child = multiprocessing.get_context("spawn").Process(
        target=_free_running_writer, args=(reader.mapping_name, sender, count, words))
    child.start()
    sender.close()
    rng = random.Random(7)
    taken = []
    try:
        while not taken or taken[-1] != count:
            assert woke.wait(5.0), f"stranded after {taken[-1:] or 'nothing'}"   # no poll: only a wake may deliver it
            woke.clear()
            publication = reader.take()
            if publication is not None:
                state = publication.state
                assert len(set(state)) == 1 and len(state) == words, "a torn frame was accepted"
                taken.append(state[0])
            threading.Event().wait(rng.uniform(0.0, 0.02))
        assert taken == sorted(taken) and taken[-1] == count
    finally:
        child.join(30)
        if child.is_alive():
            child.terminate()
            child.join(10)
        reader.close()


@pytest.mark.qt
def test_a_worker_frame_wakes_the_owner_across_processes(qt_app):
    import threading

    import tools.expanded_visualizer_evidence as evidence
    from core.visualizer_engine.wake_channel import open_wake_channel

    frames = evidence.shipped_clip(0.3).frames
    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, visualizer_worker_main)
    assert supervisor.start(WorkerType.VISUALIZER)
    reader = PacketMailbox(role="reader")
    # The wake pipe as the product sends it through the ordered control channel: its writer end on Windows, its name
    # on POSIX (a raw pipe end is refused there: it could only cross through the resource sharer).
    channel = open_wake_channel()
    receiver = channel.receiver
    taken, woke = [], threading.Event()

    def on_wake():                                        # what the owner's GUI wake does: take the newest frame
        publication = reader.take()
        if publication is not None:
            taken.append(publication.revision)
            woke.set()

    reader.set_wake_callback(on_wake)
    reader.listen_for_wakes(receiver)
    try:
        configured = supervisor.send_request_and_await_response(
            WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE,
            {"mapping": reader.mapping_name, "mode": "spectrum", "runtime_generation": GENERATION,
             "wake": channel.transfer},
            timeout_ms=60_000)
        assert configured is not None and configured.success, configured and configured.error
        channel.release_sender()                          # the worker holds its own end now
        from core.framed_view import VIEW_MESSAGE_VERSION

        viewed = supervisor.send_request_and_await_response(
            WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW,
            {"version": VIEW_MESSAGE_VERSION, "extent": (400.0, 300.0), "rotations": {},
             "display_motion_span_px": 300.0}, timeout_ms=30_000)
        assert viewed is not None and viewed.success, viewed and viewed.error
        for index in range(3):
            woke.clear()
            response = supervisor.send_request_and_await_response(
                WorkerType.VISUALIZER, MessageType.VIS_INPUT, {"frame": frames[index]}, timeout_ms=30_000)
            assert response is not None and response.success
            assert woke.wait(10.0), index                 # the frame arrived by a wake, never a poll
        assert taken == [1, 2, 3]
    finally:
        channel.release_sender()
        supervisor.shutdown()
        reader.close()


def test_a_writer_attaches_only_to_an_owned_mapping():
    with pytest.raises(ValueError):
        PacketMailbox(role="writer")
    with pytest.raises(ValueError):
        PacketMailbox(role="reader", attach="srpss_viz_x")
