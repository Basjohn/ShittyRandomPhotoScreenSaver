"""Persisted sink/chain health, distinct from source emission and native/physical presentation acceptance."""
from pathlib import Path
import json
import struct
import threading
import time

import pytest

from core.performance import frame_trace as ft
from tools import frame_trace_report as report
from tools import frame_trace_cadence as cadence


@pytest.fixture(autouse=True)
def admitted_writer_priority(monkeypatch):
    monkeypatch.setattr(ft, "apply_best_effort_thread_priority", lambda: (True, "test", None))


def _receipt(path):
    return path.with_name(path.name + ".health.json")


def _clean(path, *, count=5, segment_records=2, retained=4):
    sink = ft.FrameTraceSink(path, capacity=512, retained_segments=retained,
                             segment_bytes=report.HEADER.size + (segment_records + 1) * report.RECORD.size)
    for i in range(count):
        assert sink.record(1, screen_index=1, revision=i + 1, auxiliary=3, timestamp_ns=1000 + i)
    state = sink.close()
    assert state["receipt_published"] and not state["writer_alive"]
    return sink


def test_clean_close_binds_ordered_exact_bytes_and_strips_metadata_from_metrics(tmp_path, capsys):
    path = tmp_path / "trace.bin"
    sink = _clean(path)
    raw, count, health = report._read_trace_capture(path)
    receipt = json.loads(_receipt(path).read_text())
    assert health["status"] == "clean" and count == 3 and health["written_records"] == 5
    assert [entry["name"] for entry in receipt["segments"]] == ["trace.2.bin", "trace.1.bin", "trace.bin"]
    assert [entry["ordinal"] for entry in receipt["segments"]] == [0, 1, 2]
    rows = list(cadence._records_from_raw(raw))
    assert len(rows) == 5 and {row[2] for row in rows} == {1}
    assert rows[0][0] == 1000 and all(row[1] != 88 for row in rows)
    cadence.per_second(rows, verbose=True)
    assert "s-1" not in capsys.readouterr().out
    assert sink.describe()["active_record_attempts"] == 0


def test_clean_sink_receipt_cannot_claim_source_or_qt_freshness(tmp_path, capsys):
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    for event, ts, revision, logical in ((1, 100, 7, 10), (84, 200, 3, 0), (86, 200, 7, 10),
                                         (85, 300, 3, 0), (87, 300, 7, 10)):
        assert sink.record(event, timestamp_ns=ts, revision=revision, logical_timestamp_ns=logical,
                           screen_index=1, auxiliary=5)
    assert sink.close()["receipt_published"]
    raw, _count, health = report._read_trace_capture(path)
    cadence.fresh_presentation(list(cadence._records_from_raw(raw)), {}, capture_health=health)
    output = capsys.readouterr().out
    assert "trace_sink_health=clean" in output and "native_freshness_acceptance=unavailable" in output
    assert "fresh native screen=1 unavailable" in output and "observed native screen=1" in output


def test_pruned_rotation_never_claims_whole_run_health(tmp_path):
    path = tmp_path / "trace.bin"
    _clean(path, count=7, segment_records=2, retained=2)
    raw, segments, health = report._read_trace_capture(path)
    receipt = json.loads(_receipt(path).read_text())
    assert health["status"] == "pruned" and health["pruned_segments"] == 2 and segments == 2
    assert receipt["pruned_records"] == 4 and receipt["total_written_records"] == 7
    assert [row[3] for row in cadence._records_from_raw(raw)] == [5, 6, 7]


def test_a_pruned_run_keeps_its_first_segment_bound_by_the_receipt(tmp_path):
    # Soak, 13 Dec: a long run kept only its last hours; the run's first segment survives the rolling chain.
    path = tmp_path / "trace.bin"
    first = tmp_path / "trace.first.bin"
    _clean(path, count=7, segment_records=2, retained=2)
    raw, segments, health = report._read_trace_capture(first)
    assert health["status"] == "clean" and segments == 1 and health["written_records"] == 2
    assert [row[3] for row in cadence._records_from_raw(raw)] == [1, 2]
    assert "trace.first.bin" in report._read_trace_capture(path)[2]["reason"]
    first.write_bytes(first.read_bytes()[:-1] + b"\x01")             # pruned from the chain: its only link
    with pytest.raises(SystemExit, match="digest mismatch"):
        report._read_trace_capture(first)
    ft.FrameTraceSink(path).close()                                     # the next traced run starts clean
    assert not first.exists()


@pytest.mark.parametrize("damage", ["mutated", "missing", "extra", "gap", "bad_header", "tail", "wrong_nonce", "wrong_count", "interior_marker"])
def test_mutated_missing_extra_noncontiguous_or_truncated_chains_are_refused(tmp_path, damage):
    path = tmp_path / "trace.bin"
    _clean(path)
    if damage == "mutated":
        raw = bytearray(path.read_bytes())
        raw[-1] ^= 1
        path.write_bytes(raw)
    elif damage == "missing":
        path.with_name("trace.1.bin").unlink()
    elif damage == "extra":
        path.with_name("trace.3.bin").write_bytes(path.read_bytes())
    elif damage == "gap":
        path.with_name("trace.2.bin").replace(path.with_name("trace.3.bin"))
    elif damage == "bad_header":
        raw = path.read_bytes()
        path.write_bytes(b"INVALID!" + raw[8:])
    elif damage == "tail":
        path.write_bytes(path.read_bytes()[:-1])
    elif damage == "interior_marker":
        raw = bytearray(path.read_bytes())
        struct.pack_into("<H", raw, report.HEADER.size + report.RECORD.size + 8, 88)
        path.write_bytes(raw)
        receipt = json.loads(_receipt(path).read_text())
        import hashlib
        receipt["segments"][-1]["sha256"] = hashlib.sha256(raw).hexdigest()
        _receipt(path).write_text(json.dumps(receipt))
    else:
        receipt = json.loads(_receipt(path).read_text())
        if damage == "wrong_nonce":
            receipt["run_id"] = "0" * 32
        else:
            receipt["total_written_records"] += 1
        _receipt(path).write_text(json.dumps(receipt))
    with pytest.raises(SystemExit, match="REFUSED|unsupported"):
        report._read_trace_capture(path)


def test_run_marker_prevents_stale_receipt_binding_identical_v1_data(tmp_path):
    path = tmp_path / "trace.bin"
    _clean(path, count=1)
    old_receipt, old_raw = _receipt(path).read_bytes(), path.read_bytes()
    _clean(path, count=1)
    raw = path.read_bytes()
    start = report.HEADER.size + report.RECORD.size
    assert old_raw[start:] == raw[start:] and old_raw != raw
    _receipt(path).write_bytes(old_receipt)
    with pytest.raises(SystemExit, match="REFUSED"):
        report._read_trace_capture(path)


def test_stale_receipt_is_invalidated_before_clear_or_truncate_even_when_startup_fails(tmp_path, monkeypatch):
    path = tmp_path / "trace.bin"
    _clean(path, count=1)
    original = ft.FrameTraceSink._clear_stale_segments

    def clear(self):
        assert not _receipt(path).exists()
        original(self)

    def failed_open(_self):
        raise OSError("startup interrupted")

    monkeypatch.setattr(ft.FrameTraceSink, "_clear_stale_segments", clear)
    monkeypatch.setattr(ft.FrameTraceSink, "_open_segment", failed_open)
    with pytest.raises(OSError, match="interrupted"):
        ft.FrameTraceSink(path)
    assert not _receipt(path).exists()
    assert report._read_trace_capture(path)[2]["status"] == "unknown"


def test_smallest_segment_reserves_marker_and_one_data_record(tmp_path):
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path, segment_bytes=1)
    assert sink.record(1, timestamp_ns=1)
    assert sink.record(1, timestamp_ns=2)
    state = sink.close()
    assert state["receipt_published"] and state["rotations"] == 1
    assert len(list(cadence._records(path))) == 2


def test_ring_can_drop_an_entire_draw_companion_pair_without_issuing_clean_receipt(tmp_path, monkeypatch):
    path = tmp_path / "trace.bin"
    release, entered = threading.Event(), threading.Event()
    original = ft.FrameTraceSink._writer_loop

    def delayed(self):
        entered.set()
        assert release.wait(3)
        original(self)

    monkeypatch.setattr(ft.FrameTraceSink, "_writer_loop", delayed)
    sink = ft.FrameTraceSink(path, capacity=512)
    assert entered.wait(1)
    try:
        for i in range(512):
            assert sink.record(1, timestamp_ns=i + 1)
        assert not sink.record(84, timestamp_ns=1000)
        assert not sink.record(86, timestamp_ns=1000)
    finally:
        release.set()
        state = sink.close()
    assert state["dropped_records"] == 2 and not state["receipt_published"]
    assert not _receipt(path).exists() and report._read_trace_capture(path)[2]["status"] == "unknown"


def test_timeout_never_late_publishes_after_writer_eventually_finishes(tmp_path, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    original = ft.FrameTraceSink._write_trace_data

    def blocked(self, data):
        entered.set()
        assert release.wait(3)
        return original(self, data)

    monkeypatch.setattr(ft.FrameTraceSink, "_write_trace_data", blocked)
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    assert sink.record(1, timestamp_ns=1)
    start = time.monotonic()
    try:
        state = sink.close(timeout=0.02)
        assert entered.is_set() and time.monotonic() - start < 1
        assert state["writer_alive"] and "timed out" in state["receipt_refusal"]
    finally:
        release.set()
        sink._thread.join(2)
    assert not sink._thread.is_alive() and sink._file.closed
    assert not sink.close()["receipt_published"] and not _receipt(path).exists()


def test_failed_trylock_drop_cannot_postdate_a_clean_close_receipt(tmp_path):
    entered, release = threading.Event(), threading.Event()

    class DelayedDrop(int):
        def __add__(self, other):
            entered.set()
            assert release.wait(3)
            return int(self) + other

    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    sink._dropped = DelayedDrop(0)
    sink._lock.acquire()
    producer = threading.Thread(target=lambda: sink.record(84, timestamp_ns=1))
    producer.start()
    try:
        assert entered.wait(1)
    finally:
        sink._lock.release()
    try:
        state = sink.close(timeout=0.5)
        assert "producer attempt still active" in state["receipt_refusal"]
        assert not _receipt(path).exists()
    finally:
        release.set()
        producer.join(2)
    assert sink._dropped == 1 and not producer.is_alive() and not sink._active_records
    assert not sink.close()["receipt_published"]


def test_stalled_producer_holding_ring_does_not_defeat_bounded_close(tmp_path):
    entered, release = threading.Event(), threading.Event()

    class DelayedEvent:
        def __int__(self):
            entered.set()
            assert release.wait(3)
            return 84

    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    producer = threading.Thread(target=lambda: sink.record(DelayedEvent(), timestamp_ns=1))
    producer.start()
    assert entered.wait(1)
    start = time.monotonic()
    try:
        state = sink.close(timeout=0.02)
        assert time.monotonic() - start < 1 and not state["receipt_published"]
    finally:
        release.set()
        producer.join(2)
        sink._thread.join(2)
    assert not sink.close()["receipt_published"] and not _receipt(path).exists()


@pytest.mark.parametrize("scope", ["gil_disabled", "unsupported_interpreter"])
def test_unsupported_gil_scope_refuses_receipt_loudly(tmp_path, monkeypatch, caplog, scope):
    from types import SimpleNamespace
    monkeypatch.setattr(ft, "sys", SimpleNamespace(implementation=SimpleNamespace(
        name="pypy" if scope == "unsupported_interpreter" else "cpython"), _is_gil_enabled=lambda: scope != "gil_disabled"))
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    assert "GIL disabled" in sink.close()["receipt_refusal"]
    assert "clean receipt refused" in caplog.text and not _receipt(path).exists()


def test_receipt_publication_error_leaves_no_partial_receipt(tmp_path, monkeypatch, caplog):
    original = Path.replace

    def refused(source, target):
        if source.name.endswith(".health.json.tmp"):
            raise OSError("atomic publication refused")
        return original(source, target)

    monkeypatch.setattr(Path, "replace", refused)
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    state = sink.close()
    assert "publication failed" in state["receipt_refusal"] and "clean receipt refused" in caplog.text
    assert not _receipt(path).exists() and not Path(str(_receipt(path)) + ".tmp").exists()


def test_producer_cannot_masquerade_as_reserved_segment_metadata(tmp_path):
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    assert not sink.record(ft.FrameTraceEvent.TRACE_SEGMENT_RUN, timestamp_ns=0)
    state = sink.close()
    assert state["dropped_records"] == 1 and not state["receipt_published"]


def test_unexpected_writer_failure_after_dequeue_never_certifies_a_clean_empty_ring(tmp_path, monkeypatch, caplog):
    original = ft.FrameTraceSink._take_batch

    def lost_batch(self):
        data = original(self)
        if data:
            raise RuntimeError("unexpected error after dequeue")
        return data

    monkeypatch.setattr(ft.FrameTraceSink, "_take_batch", lost_batch)
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path)
    assert sink.record(1, timestamp_ns=1)
    state = sink.close()
    assert state["pending_records"] == 0 and not state["writer_alive"]
    assert state["write_errors"] == 1 and not state["writer_drained_cleanly"]
    assert not state["receipt_published"] and not _receipt(path).exists()
    assert "stopped unexpectedly" in caplog.text


def test_rotation_open_failure_refuses_receipt_and_closes_the_old_file(tmp_path, monkeypatch):
    original = ft.FrameTraceSink._open_segment

    def fail_after_first(self):
        if self._rotations:
            raise OSError("new segment unavailable")
        return original(self)

    monkeypatch.setattr(ft.FrameTraceSink, "_open_segment", fail_after_first)
    path = tmp_path / "trace.bin"
    sink = ft.FrameTraceSink(path, segment_bytes=report.HEADER.size + 2 * report.RECORD.size)
    assert sink.record(1, timestamp_ns=1) and sink.record(1, timestamp_ns=2)
    state = sink.close()
    assert state["write_errors"] == 1 and sink._file.closed and not _receipt(path).exists()
