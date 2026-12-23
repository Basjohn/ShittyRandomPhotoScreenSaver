"""L1: ordered controls cannot lose an earlier edge or fail in the Queue feeder."""
from __future__ import annotations

import multiprocessing
import pickle
import queue
import os
from types import SimpleNamespace

import pytest

from core.process.types import MessageType, WorkerType


def _windows_handles():
    import ctypes
    from ctypes import wintypes
    native = ctypes.WinDLL('kernel32', use_last_error=True)
    native.GetCurrentProcess.restype = wintypes.HANDLE
    native.GetProcessHandleCount.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    count = wintypes.DWORD()
    assert native.GetProcessHandleCount(native.GetCurrentProcess(), ctypes.byref(count))
    return count.value


def _supervisor(channel, process=None):
    from core.process.supervisor import ProcessSupervisor
    supervisor = ProcessSupervisor()
    if process is None:
        native_handle = __import__('_winapi').GetCurrentProcess() if os.name == 'nt' else None
        process = SimpleNamespace(is_alive=lambda: True, pid=os.getpid(), sentinel=native_handle)
    supervisor._workers[WorkerType.VISUALIZER] = process
    supervisor._request_queues[WorkerType.VISUALIZER] = channel
    return supervisor


def _close(supervisor):
    supervisor._workers.pop(WorkerType.VISUALIZER, None)
    supervisor.shutdown()


def test_full_ordered_channel_refuses_new_edge_and_preserves_oldest():
    channel = queue.Queue(maxsize=1)
    oldest = {'ordered': 'first'}
    channel.put_nowait(oldest)
    supervisor = _supervisor(channel)
    try:
        assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW, {}) is None
        assert channel.get_nowait() is oldest
        assert channel.empty()
    finally:
        _close(supervisor)


def test_unpickleable_ordered_payload_fails_before_queue_admission():
    channel = queue.Queue()
    supervisor = _supervisor(channel)
    try:
        with pytest.raises((pickle.PicklingError, AttributeError, TypeError)):
            supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW, {'bad': lambda: None})
        assert channel.empty()
    finally:
        _close(supervisor)


class _CountedValue:
    reductions = 0

    def __reduce__(self):
        type(self).reductions += 1
        return str, ('snapshot',)


def test_queue_feeder_only_serializes_inert_bytes_after_single_payload_reduction():
    from core.process.control_messages import decode_control
    channel = multiprocessing.get_context('spawn').Queue(maxsize=1)
    supervisor = _supervisor(channel)
    _CountedValue.reductions = 0
    try:
        assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW, {'value': _CountedValue()})
        snapshot = channel.get(timeout=5)
        assert isinstance(snapshot, bytes)
        assert decode_control(snapshot)['payload'] == {'value': 'snapshot'}
        assert _CountedValue.reductions == 1
    finally:
        _close(supervisor)
        channel.close()
        channel.join_thread()


@pytest.mark.parametrize('refusal', ('full', 'serialize'))
def test_refused_control_reaches_existing_link_failure_event(qapp, refusal):
    from widgets.spotify_visualizer.engine_worker_link import EngineWorkerLink
    channel = queue.Queue(maxsize=1)
    if refusal == 'full':
        channel.put_nowait({'earlier': True})
    supervisor = _supervisor(channel)
    supervisor._response_queues[WorkerType.VISUALIZER] = queue.Queue()
    link = EngineWorkerLink(supervisor, on_lost=lambda *_: None)
    failed = []
    try:
        payload = {'bad': lambda: None} if refusal == 'serialize' else {}
        link._send(MessageType.VIS_SET_PLAYING, payload, on_failed=failed.append)
        assert failed == []  # failure must not re-enter the edge's caller
        qapp.processEvents()
        assert len(failed) == 1 and 'could not be sent' in str(failed[0])
        assert not link.busy
        assert not supervisor._response_callbacks[WorkerType.VISUALIZER]
    finally:
        link.close()
        _close(supervisor)


def test_other_roles_keep_dictionary_consumer_and_existing_queue_policy():
    from core.process.supervisor import ProcessSupervisor
    supervisor = ProcessSupervisor()
    channel = queue.Queue(maxsize=1)
    channel.put_nowait({'speculative': 'older'})
    role = WorkerType.IMAGE_PREFETCH
    supervisor._workers[role] = SimpleNamespace(is_alive=lambda: True)
    supervisor._request_queues[role] = channel
    try:
        correlation = supervisor.send_message(role, MessageType.IMAGE_PRESCALE, {'path': 'sample'})
        delivered = channel.get_nowait()
        assert isinstance(delivered, dict) and delivered['correlation_id'] == correlation
        assert delivered['payload'] == {'path': 'sample'}
    finally:
        supervisor._workers.pop(role)
        supervisor.shutdown()


def _echo_worker(requests, responses):
    from core.process.workers.base import BaseWorker
    from core.process.types import WorkerResponse
    class Echo(BaseWorker):
        @property
        def worker_type(self):
            return WorkerType.VISUALIZER

        def handle_message(self, message):
            from core.visualizer_engine.wake_channel import open_wake_sender
            wake = open_wake_sender(message.payload['wake'])   # the writer end (Windows) or the pipe's name (POSIX)
            try:
                wake.send_bytes(b'accepted')
            finally:
                wake.close()
            return WorkerResponse(message.msg_type, message.seq_no, message.correlation_id, True,
                                  payload={'value': message.payload['value']})
    Echo(requests, responses).run()


def test_accepted_control_bytes_cross_real_worker_loop_with_live_wake_transfer():
    # The wake pipe as the product sends it (``wake_channel``): its writer end on Windows, duplicated into the worker;
    # its name on POSIX, where a raw pipe end is refused and the worker opens its own end.
    from core.process.supervisor import ProcessSupervisor
    from core.visualizer_engine.wake_channel import open_wake_channel
    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, _echo_worker)
    channel = open_wake_channel()
    receiver = channel.receiver
    try:
        assert supervisor.start(WorkerType.VISUALIZER)
        correlation = supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW,
                                             {'value': 'once', 'wake': channel.transfer})
        assert correlation is not None
        if os.name == 'nt':
            # The submitted snapshot owns its transfer (a handle already in the worker) even after the caller closes
            # its original. On POSIX the name must outlive the worker's open: the caller holds it until the answer,
            # as the link does until the configure's reply.
            channel.release_sender()
        assert receiver.poll(5) and receiver.recv_bytes() == b'accepted'
        reply = supervisor.await_response(WorkerType.VISUALIZER, correlation, timeout_ms=5000)
        assert reply is not None and reply.success and reply.payload == {'value': 'once'}
    finally:
        channel.release_sender()
        receiver.close()
        supervisor.shutdown()


@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='Windows handle ownership regression')
@pytest.mark.parametrize('refusal', ('serialize', 'enqueue'))
def test_unsubmitted_connection_transfers_release_duplicates(refusal):
    receiver, sender = multiprocessing.Pipe(duplex=False)
    class Refused(queue.Queue):
        def put_nowait(self, value):
            raise queue.Full
    channel = Refused() if refusal == 'enqueue' else queue.Queue()
    supervisor = _supervisor(channel)
    try:
        before = _windows_handles()
        for _ in range(8):
            payload = {'wake': sender}
            if refusal == 'serialize':
                payload['bad'] = lambda: None
                with pytest.raises((pickle.PicklingError, AttributeError, TypeError)):
                    supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW, payload)
            else:
                assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_SET_VIEW, payload) is None
        assert _windows_handles() == before
        sender.send_bytes(b'original still owned')
        assert receiver.recv_bytes() == b'original still owned'
    finally:
        sender.close()
        receiver.close()
        _close(supervisor)


def _unread_worker(channel, ready, release):
    ready.set()
    release.wait(15)


@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='Windows target-process handle ownership')
@pytest.mark.parametrize('_generation', range(3))
def test_accepted_unread_pipe_transfer_dies_with_its_target_not_the_parent(_generation):
    context = multiprocessing.get_context('spawn')
    channel = context.Queue(maxsize=4)
    ready, release = context.Event(), context.Event()
    child = context.Process(target=_unread_worker, args=(channel, ready, release))
    receiver, sender = context.Pipe(duplex=False)
    child.start()
    supervisor = _supervisor(channel, child)
    try:
        assert ready.wait(5)
        channel.put_nowait(b'warm feeder')
        assert channel._reader.poll(5)
        before = _windows_handles()
        assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {'wake': sender})
        child.terminate()
        child.join(5)
        assert not child.is_alive()
        # Keep the process/queue/original pipe handles open across the reading,
        # so their normal teardown cannot disguise a leaked sender-side duplicate.
        assert _windows_handles() == before
    finally:
        if child.is_alive():
            child.terminate()
            child.join(5)
        _close(supervisor)
        child.close()
        sender.close()
        receiver.close()


@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='Windows exact process-handle rollback')
def test_target_death_between_duplication_and_enqueue_refusal_needs_no_pid_lookup():
    context = multiprocessing.get_context('spawn')
    ready, release = context.Event(), context.Event()
    child = context.Process(target=_unread_worker, args=(None, ready, release))
    receiver, sender = context.Pipe(duplex=False)
    class DiesBeforeAdmission(queue.Queue):
        def put_nowait(self, value):
            child.terminate()
            child.join(5)
            assert not child.is_alive()
            raise queue.Full
    child.start()
    supervisor = _supervisor(DiesBeforeAdmission(), child)
    try:
        assert ready.wait(5)
        before = _windows_handles()
        assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {'wake': sender}) is None
        assert _windows_handles() == before
    finally:
        if child.is_alive():
            child.terminate()
            child.join(5)
        _close(supervisor)
        child.close()
        sender.close()
        receiver.close()


def _heavy_unread_worker(channel, ready, release):
    ballast = bytearray(96 * 1024 * 1024)                   # a longer teardown, as a real worker's
    for index in range(0, len(ballast), 4096):
        ballast[index] = 1
    ready.set()
    release.wait(30)


@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='the Windows process-handle teardown window')
@pytest.mark.parametrize('pre_fix', (False, True))
def test_a_worker_being_torn_down_is_not_running_and_a_send_to_it_never_raises(monkeypatch, pre_fix):
    # R-185: a killed worker's process handle is signalled only when its teardown has finished (5 to 24 ms measured),
    # but its handle table goes first: the session's wake pipe ends (the owner starts recovering) while ``is_alive()``
    # still says True. The replacement's configure was then sent "to a running worker", and the wake handle's
    # duplication into the dying process raised access denied out of ``send_message``: a second failure, the engine
    # worker off for the run. The exit status is set when termination begins, so the supervisor reads it: the role
    # is not running (the link starts a fresh worker), a send returns None, nothing is duplicated or leaked.
    # Negative control (``is_alive()`` alone, as before): still "running" right after the kill.
    import _winapi

    from core.process import supervisor as supervisor_module

    if pre_fix:
        monkeypatch.setattr(supervisor_module, 'process_has_exited', lambda process: not process.is_alive())
    context = multiprocessing.get_context('spawn')
    channel = context.Queue(maxsize=4)
    ready, release = context.Event(), context.Event()
    child = context.Process(target=_heavy_unread_worker, args=(channel, ready, release))
    receiver, sender = context.Pipe(duplex=False)
    child.start()
    supervisor = _supervisor(channel, child)
    try:
        assert ready.wait(30)
        assert supervisor.is_running(WorkerType.VISUALIZER)
        before = _windows_handles()
        _winapi.TerminateProcess(child.sentinel, 1)
        running = supervisor.is_running(WorkerType.VISUALIZER)       # at once: teardown has only begun
        assert running is pre_fix, running
        if pre_fix:
            return
        assert child.is_alive() or child.exitcode is not None        # either way the role reads as gone
        for _ in range(200):                                         # all through the teardown and after it
            assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE,
                                           {'wake': sender}) is None
        child.join(5)
        assert not child.is_alive() and not supervisor.is_running(WorkerType.VISUALIZER)
        assert _windows_handles() == before
        sender.send_bytes(b'original still owned')
        assert receiver.recv_bytes() == b'original still owned'
    finally:
        if child.is_alive():
            child.terminate()
            child.join(5)
        _close(supervisor)
        child.close()
        sender.close()
        receiver.close()


@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='the Windows process-handle teardown window')
def test_a_send_whose_target_dies_during_the_handle_transfer_is_not_running_not_an_error(monkeypatch):
    # The target exits between the supervisor's check and the wake handle's duplication into it: the send answers
    # None (the worker is not running), never an exception. An OSError from a live target still propagates.
    from core.process import control_messages
    from core.process import supervisor as supervisor_module

    exited: list = []

    class _Refused:
        def __init__(self, _message, _process):
            raise PermissionError(5, 'Access is denied')

    monkeypatch.setattr(control_messages, 'EncodedControl', _Refused)
    monkeypatch.setattr(supervisor_module, 'process_has_exited', lambda _process: bool(exited))
    channel = queue.Queue()
    supervisor = _supervisor(channel)
    try:
        with pytest.raises(PermissionError):
            supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {})

        def exits_after_the_check(_process, _calls=[]):
            _calls.append(True)
            return len(_calls) > 1                           # alive at the check, gone at the transfer

        monkeypatch.setattr(supervisor_module, 'process_has_exited', exits_after_the_check)
        assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {}) is None
        assert channel.empty()
    finally:
        _close(supervisor)


def _socket_connections():
    """A sharer-backed pair: ``multiprocessing.connection.Connection`` over a socket (the class every POSIX pipe end
    has; on Windows, where pipes are ``PipeConnection``, the socket-backed one)."""
    import socket
    from multiprocessing import connection
    first, second = socket.socketpair()
    return connection.Connection(first.detach()), connection.Connection(second.detach())


class _SharerSpy:
    """Counts the resource sharer's registrations through its public wrappers (``DupFd`` / ``DupSocket``): each
    construction registers one sender-side duplicate. The wrappers stay real, so a registration made under the spy can
    be collected again through the supported ``detach``."""

    def __init__(self, monkeypatch):
        from multiprocessing import resource_sharer
        self.made: list = []
        for name in ('DupFd', 'DupSocket'):
            wrapper_type = getattr(resource_sharer, name, None)
            if wrapper_type is None:
                continue

            def recording(wrapper, *args, _init=wrapper_type.__init__, **kwargs):
                _init(wrapper, *args, **kwargs)
                self.made.append(wrapper)

            monkeypatch.setattr(wrapper_type, '__init__', recording)   # the class stays itself (it is pickled)

    def collect(self) -> None:
        """Take back every registration made (the sender asks its own service, as a receiver would)."""
        made, self.made = self.made, []
        for wrapper in made:
            taken = wrapper.detach()
            close = getattr(taken, 'close', None)
            if callable(close):
                close()
            else:
                os.close(taken)


@pytest.mark.parametrize('pre_fix', (False, True))
def test_a_sharer_backed_connection_is_refused_before_anything_is_registered(monkeypatch, pre_fix):
    # The POSIX transfer-lifetime repair: a Connection that only the resource sharer could hand over is never
    # serialised for the ordered channel, so no sender-side duplicate exists for a worker to leave uncollected by
    # dying before it decodes the message. Refused synchronously, nothing registered, nothing queued, the caller's
    # Connection untouched. Negative control (the stock reducer, as before the repair): the send is accepted and one
    # registration sits in the sharer with no receiver that will ever ask for it.
    from multiprocessing import connection, reduction
    from core.process import control_messages
    from core.process.control_messages import SharerBackedTransferRefused

    spy = _SharerSpy(monkeypatch)
    if pre_fix:
        monkeypatch.setattr(control_messages, '_refuse_sharer_backed',
                            reduction.ForkingPickler._extra_reducers[connection.Connection])
    sender, receiver = _socket_connections()
    channel = queue.Queue()
    supervisor = _supervisor(channel)
    try:
        if pre_fix:
            assert supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {'wake': sender})
            assert len(spy.made) == 1 and not channel.empty()      # accepted: a registration nobody will collect
            return
        for _ in range(8):
            with pytest.raises(SharerBackedTransferRefused, match='wake_channel'):
                supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {'wake': sender})
        assert spy.made == [] and channel.empty()
        sender.send_bytes(b'original remains usable')
        assert receiver.recv_bytes() == b'original remains usable'
    finally:
        spy.collect()
        sender.close()
        receiver.close()
        _close(supervisor)


def test_a_socket_is_refused_like_a_sharer_backed_connection(monkeypatch):
    import socket
    from core.process.control_messages import SharerBackedTransferRefused

    spy = _SharerSpy(monkeypatch)
    first, second = socket.socketpair()
    channel = queue.Queue()
    supervisor = _supervisor(channel)
    try:
        with pytest.raises(SharerBackedTransferRefused):
            supervisor.send_message(WorkerType.VISUALIZER, MessageType.VIS_CONFIGURE, {'socket': first})
        assert spy.made == [] and channel.empty()
    finally:
        spy.collect()
        first.close()
        second.close()
        _close(supervisor)


def test_a_refused_transfer_reaches_the_links_failure_event_and_frees_what_came_before_it(qapp, monkeypatch):
    # A refused Connection behind an accepted pipe end in one payload (Windows: the pipe end was already duplicated
    # into the target): the duplicate is taken back, the link's request fails as an event, nothing is registered.
    from widgets.spotify_visualizer.engine_worker_link import EngineWorkerLink

    spy = _SharerSpy(monkeypatch)
    refused, other = _socket_connections()
    receiver, pipe_end = multiprocessing.Pipe(duplex=False)
    channel = queue.Queue()
    supervisor = _supervisor(channel)
    supervisor._response_queues[WorkerType.VISUALIZER] = queue.Queue()
    link = EngineWorkerLink(supervisor, on_lost=lambda *_: None)
    failed = []
    try:
        link._send(MessageType.VIS_SET_PLAYING, {'bad': lambda: None}, on_failed=lambda _failure: None)
        qapp.processEvents()                     # the first failure event (its one-time handles are not the subject)
        before = _windows_handles() if os.name == 'nt' else None
        link._send(MessageType.VIS_SET_PLAYING, {'first': pipe_end, 'second': refused}, on_failed=failed.append)
        assert failed == []
        qapp.processEvents()
        assert len(failed) == 1 and 'could not be sent' in str(failed[0])
        assert spy.made == [] and channel.empty() and not link.busy
        if before is not None:
            assert _windows_handles() == before
    finally:
        spy.collect()
        link.close()
        for end in (refused, other, receiver, pipe_end):
            end.close()
        _close(supervisor)
