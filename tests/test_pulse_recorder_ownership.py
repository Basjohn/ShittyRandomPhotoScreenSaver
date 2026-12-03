"""Focused reader ownership and rejected-open cleanup without a sound server."""
import io
from types import SimpleNamespace

from core.media import sidecar_reader
from utils import audio_capture_pulse
from utils.audio_capture import AudioCaptureConfig


def test_explicit_reader_manager_does_not_use_app_shared(monkeypatch):
    submitted = []
    lane = SimpleNamespace(submit=lambda fn: submitted.append(fn) or True)
    manager = SimpleNamespace(create_affinity_lane=lambda **kwargs: lane)
    monkeypatch.setattr('core.threading.manager.ThreadManager.get_app_shared',
                        lambda: (_ for _ in ()).throw(AssertionError('global manager used')))
    callback = lambda: None
    assert sidecar_reader.start_reader('test', 'test', callback, manager=manager) is lane
    assert submitted == [callback]


def test_rejected_reader_reaps_process_and_closes_pipes(monkeypatch):
    calls = []
    process = SimpleNamespace(stdout=io.BytesIO(), stderr=io.BytesIO(),
                              terminate=lambda: calls.append('terminate'),
                              wait=lambda timeout: calls.append('wait'), kill=lambda: calls.append('kill'))
    monkeypatch.setattr(audio_capture_pulse, 'default_monitor_source', lambda: 'test.monitor')
    monkeypatch.setattr(audio_capture_pulse.subprocess, 'Popen', lambda *a, **kw: process)
    monkeypatch.setattr(audio_capture_pulse, 'start_reader', lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('refused')))
    backend = audio_capture_pulse.PulseMonitorBackend(AudioCaptureConfig(block_size=64))
    assert not backend.start(lambda _: None)
    assert calls == ['terminate', 'wait']
    assert process.stdout.closed and process.stderr.closed
    assert backend._process is None
