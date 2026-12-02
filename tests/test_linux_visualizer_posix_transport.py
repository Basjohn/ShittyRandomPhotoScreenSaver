"""Bounded POSIX transport proof; this is not a visualizer worker or native proof."""
from __future__ import annotations

import multiprocessing
import os
import stat
from contextlib import ExitStack
from multiprocessing import shared_memory
from pathlib import Path
import sys
import uuid

import pytest

from core.visualizer_engine.packet_abi import FramePacketReader, FramePacketWriter, create_frame_mapping, mode_code
from core.visualizer_engine.packet_mailbox import send_wake_byte_without_blocking
from core.visualizer_engine.wake_channel import open_wake_channel, open_wake_sender

pytestmark = pytest.mark.skipif(sys.platform != 'linux', reason='real Linux POSIX transport')


def _writer(name, wake_name, control, abrupt):
    memory = sender = writer = None
    try:
        memory = shared_memory.SharedMemory(name=name)
        writer = FramePacketWriter(memory.buf)
        sender = open_wake_sender(wake_name)
        control.send(('ready', multiprocessing.get_start_method()))
        if not control.poll(10) or control.recv() != 'publish':
            raise RuntimeError('publish command missing')
        seq = writer.publish(b'linux-packet', payload_schema=7, logical_timestamp=1.25,
                             runtime_generation=3, engine_generation=4, activation_id=5,
                             mode_code=mode_code('spectrum'), protected_edges=1)
        if not send_wake_byte_without_blocking(sender):
            raise RuntimeError('wake pipe full')
        control.send(('published', seq))
        if abrupt:
            os._exit(0)
        if not control.poll(10) or control.recv() != 'ack':
            raise RuntimeError('ack command missing')
        control.send(('consumed', writer.consumed_sequence))
    finally:
        if writer is not None:
            writer.release()
        if sender is not None:
            sender.close()
        if memory is not None:
            memory.close()
        control.close()


@pytest.mark.parametrize('abrupt', [False, True], ids=['normal', 'abrupt-exit'])
def test_forkserver_named_wake_and_frame_mapping_cleanup(abrupt):
    ctx = multiprocessing.get_context('forkserver')
    with ExitStack() as cleanup:
        channel = open_wake_channel()
        cleanup.callback(channel.receiver.close)
        cleanup.callback(channel.release_sender)
        wake_path = Path(channel.transfer.path)
        assert wake_path.is_fifo()
        assert stat.S_IMODE(wake_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(wake_path.parent.stat().st_mode) == 0o700
        memory = create_frame_mapping(generation=3, slot_bytes=256, engine_generation=4, activation_id=5,
                                      mode_code=mode_code('spectrum'), token=uuid.uuid4().hex)
        name = memory.name
        cleanup.callback(memory.unlink)
        cleanup.callback(memory.close)
        reader = FramePacketReader(memory.buf)
        cleanup.callback(reader.release)
        parent, child = ctx.Pipe()
        cleanup.callback(parent.close)
        cleanup.callback(child.close)
        process = ctx.Process(target=_writer, args=(name, channel.transfer, child, abrupt))
        process.start()
        def finish_process():
            if process.is_alive():
                process.terminate()
            process.join(5)
            if process.is_alive():
                process.kill()
                process.join(5)
            process.close()
        cleanup.callback(finish_process)
        child.close()
        assert parent.poll(10) and parent.recv() == ('ready', 'forkserver')
        channel.release_sender()
        assert not wake_path.exists() and not wake_path.parent.exists()
        parent.send('publish')
        assert channel.receiver.poll(10) and channel.receiver.recv_bytes() == b'w'
        assert parent.poll(10)
        kind, sequence = parent.recv()
        assert kind == 'published'
        if abrupt:
            process.join(10)
            assert process.exitcode == 0
        packet = reader.read_latest()
        assert packet is not None and packet.sequence == sequence and packet.payload == b'linux-packet'
        assert (packet.runtime_generation, packet.engine_generation, packet.activation_id, packet.mode_code) == (
            3, 4, 5, mode_code('spectrum'))
        assert packet.payload_schema == 7 and packet.protected_edge_mask == 1
        reader.acknowledge(sequence)
        if not abrupt:
            parent.send('ack')
            assert parent.poll(10) and parent.recv() == ('consumed', sequence)
        process.join(10)
        assert process.exitcode == 0
        assert channel.receiver.poll(10)
        with pytest.raises(EOFError):
            channel.receiver.recv_bytes()
    assert not wake_path.exists() and not wake_path.parent.exists()
    with pytest.raises(FileNotFoundError):
        shared_memory.SharedMemory(name=name)
