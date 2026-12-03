"""The blocking-listener primitive: one thread per listener, registered while it runs, gone when its source closes;
the engine mailbox's wake listener runs on it (no raw ``threading.Thread`` in production code)."""
from __future__ import annotations

import multiprocessing
import threading

from core.threading import listener_threads


def _names() -> list[str]:
    return [row["name"] for row in listener_threads.snapshot()["listeners"]]


def test_listener_lives_exactly_as_long_as_its_source():
    receiver, sender = multiprocessing.Pipe(duplex=False)
    started, got = threading.Event(), []

    def listen() -> None:
        started.set()
        while True:
            try:
                got.append(receiver.recv_bytes())
            except (EOFError, OSError):
                return

    handle = listener_threads.start_listener(listen, name="test-listener-source", category="test")
    assert started.wait(5.0)
    sender.send_bytes(b"x")
    assert handle.alive and "test-listener-source" in _names()
    sender.close()                                   # the owner closes the source, never the thread
    assert handle.join(5.0)
    assert got == [b"x"] and "test-listener-source" not in _names()
    receiver.close()


def test_a_listener_that_raises_is_forgotten():
    def boom() -> None:
        raise RuntimeError("planted")

    handle = listener_threads.start_listener(boom, name="test-listener-raises", category="test")
    assert handle.join(5.0)
    assert "test-listener-raises" not in _names()


def test_mailbox_wake_listener_is_the_primitive_and_ends_with_the_mailbox():
    from core.visualizer_engine.packet_mailbox import PacketMailbox

    receiver, sender = multiprocessing.Pipe(duplex=False)
    reader = PacketMailbox(role="reader")
    try:
        woke = threading.Event()
        reader.set_wake_callback(woke.set)
        reader.listen_for_wakes(receiver)
        handle = reader._wake_thread
        assert isinstance(handle, listener_threads.ListenerHandle)
        assert "srpss-visualizer-engine-wake" in _names()
        sender.send_bytes(b"\x01")
        assert woke.wait(5.0)
    finally:
        reader.close()
        sender.close()
    assert handle.join(5.0)


def test_mailbox_local_close_racing_recv_does_not_report_listener_error(monkeypatch):
    from core.visualizer_engine.packet_mailbox import PacketMailbox

    entered, release = threading.Event(), threading.Event()
    errors, ended = [], []
    monkeypatch.setattr(listener_threads.logger, "exception", lambda *args, **kwargs: errors.append(args))
    class Receiver:
        def recv_bytes(self):
            entered.set()
            assert release.wait(5)
            raise TypeError("'NoneType' object cannot be interpreted as an integer")
        def close(self):
            release.set()
    reader = PacketMailbox(role="reader")
    receiver = Receiver()
    try:
        reader.listen_for_wakes(receiver, on_closed=lambda: ended.append(True))
        handle = reader._wake_thread
        assert entered.wait(5)
        reader.close()
        assert handle.join(5)
        assert not errors and not ended
    finally:
        release.set()
        reader.close()


def test_mailbox_unexpected_recv_type_error_is_still_reported(monkeypatch):
    from core.visualizer_engine.packet_mailbox import PacketMailbox

    errors = []
    monkeypatch.setattr(listener_threads.logger, "exception", lambda *args, **kwargs: errors.append(args))
    class Receiver:
        def recv_bytes(self):
            raise TypeError("unexpected receiver defect")
        def close(self):
            pass
    reader = PacketMailbox(role="reader")
    try:
        reader.listen_for_wakes(Receiver())
        assert reader._wake_thread.join(5)
        assert len(errors) == 1
    finally:
        reader.close()


def test_mailbox_peer_close_reports_session_end_once():
    from core.visualizer_engine.packet_mailbox import PacketMailbox

    receiver, sender = multiprocessing.Pipe(duplex=False)
    reader = PacketMailbox(role="reader")
    ended = []
    try:
        reader.listen_for_wakes(receiver, on_closed=lambda: ended.append(True))
        handle = reader._wake_thread
        sender.close()
        assert handle.join(5)
        assert ended == [True]
    finally:
        sender.close()
        reader.close()
