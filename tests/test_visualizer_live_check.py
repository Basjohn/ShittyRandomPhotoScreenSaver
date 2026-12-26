"""CLI overrides must survive the same curated/Custom activation used by the live owner."""
import json
import sys
from types import SimpleNamespace

import pytest
from tools.visualizer_live_check import _prepare_profile, parse_display_off
from core.settings.visualizer_presets import resolve_visualizer_activation_payload

_WINDOWS_DISPLAYS = pytest.mark.skipif(
    sys.platform != "win32",
    reason="the display hold (SetThreadExecutionState) and the console display state are Windows APIs")


def test_explicit_profile_source_reaches_copy_preparation_before_launch(tmp_path, monkeypatch):
    from tools import visualizer_live_check as live

    source = tmp_path / "private-profile-root"
    args = live.build_parser().parse_args(["--mode", "spectrum", "--profile-source", str(source)])
    calls = []
    class CopyRefused(Exception):
        pass
    def refuse_copy(*positional, **keywords):
        calls.append(keywords["appdata_root"])
        raise CopyRefused
    monkeypatch.setattr(live, "_prepare_profile", refuse_copy)
    with pytest.raises(CopyRefused):
        live._measure(args, tmp_path / "run", None)
    assert calls == [source]


def test_missing_explicit_profile_source_is_not_replaced_with_operator_data(tmp_path):
    with pytest.raises(FileNotFoundError):
        _prepare_profile(tmp_path / "run", None, None, {}, appdata_root=tmp_path / "missing")


def test_display_off_schedule_is_sorted_pairs_and_rejects_overlap_or_nonpositive_times():
    assert parse_display_off("50:10,20:5") == [(20.0, 25.0), (50.0, 60.0)]
    for bad in ("20:0", "0:5", "20:10,25:5", "x:1"):
        with pytest.raises(ValueError):
            parse_display_off(bad)


def test_isolated_profile_overrides_survive_curated_activation_without_editing_presets(tmp_path):
    appdata=tmp_path/'source'
    (appdata/'SRPSS').mkdir(parents=True)
    (appdata/'SRPSS_MC').mkdir()
    source=appdata/'SRPSS_MC/settings_v2.json'
    before=json.dumps({'snapshot':{'widgets':{'spotify_visualizer':{'mode':'waveform_ribbon','preset_waveform_ribbon':0}}}})
    source.write_text(before)
    overrides={'waveform_ribbon_mist_enabled':False,'waveform_ribbon_input_gain':.37}
    root=_prepare_profile(tmp_path/'run','waveform_ribbon',1,overrides,appdata_root=appdata)
    raw=json.loads((root/'SRPSS_Dashboard/settings_v3.visualizer.json').read_text())['snapshot']['widgets']['spotify_visualizer']
    activation=resolve_visualizer_activation_payload(raw,mode='waveform_ribbon')
    assert activation.is_custom
    assert {key:activation.resolved_config[key] for key in overrides}==overrides
    assert source.read_text()==before


def test_observation_reads_the_applied_worker_instead_of_requested_settings(qt_app):
    from tests.test_waveform_ribbon_source_policy import configured
    from tools.eb_live_phases import waveform_worker_configuration
    engine=configured()
    try:
        engine.set_input_gain(.37)
        engine._audio_worker.set_audio_block_size(256)
        actual=waveform_worker_configuration(engine)
        assert actual['waveform_ribbon_input_gain']==.37
        assert actual['waveform_ribbon_audio_block_size']==256
        # Only the analysis settings Waveform owns are reported (its sensitivity and floor ones are retired).
        from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys
        owned=set(get_owned_mode_setting_keys('waveform_ribbon','technical').values())
        assert set(actual)-{'waveform_ribbon_raw_musical_signals'}==owned
    finally:engine.force_stop()


# -- The profile copy lives only while the run needs it (operator, 7 Nov 2026: 9.8 GB over 36 runs) ----------


class _FakeRunner:
    """Stands in for the saver child: no process, exits at once with ``returncode``."""

    def __init__(self, returncode):
        self.returncode = returncode
        self.pid = 0

    def poll(self):
        return self.returncode


def _fake_appdata(tmp_path):
    appdata = tmp_path / "appdata"
    (appdata / "SRPSS" / "cache" / "steam").mkdir(parents=True)
    (appdata / "SRPSS" / "cache" / "steam" / "art.bin").write_bytes(b"\0" * 4096)
    (appdata / "SRPSS" / "gmail_imap.enc").write_bytes(b"encrypted")
    (appdata / "SRPSS" / "settings_v2.json").write_text('{"shared": true}')
    (appdata / "SRPSS_MC").mkdir()
    (appdata / "SRPSS_MC" / "settings_v2.json").write_text(json.dumps(
        {"snapshot": {"widgets": {"spotify_visualizer": {"mode": "bubble", "preset_bubble": 0}}}}))
    return appdata


def _run_live_check(monkeypatch, tmp_path, returncode, report=None):
    import tools.visualizer_live_check as live_check
    from tools import artifact_paths

    source = _fake_appdata(tmp_path)  # named explicitly: a run with no profile root uses the frozen set
    monkeypatch.setattr(live_check.live_check_display_guard, "guard_visible_run", lambda *a, **k: None)  # its own tests
    monkeypatch.setattr(live_check.subprocess, "Popen", lambda *a, **k: _FakeRunner(returncode))
    if report is not None:
        monkeypatch.setattr(live_check, "_report", report)
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.evidence_dir("visualizers/bubble", "live_check", "unit")
        try:
            code = live_check.main(["--mode", "bubble", "--preset", "1", "--load", "none", "--visible",
                                    "--clip", "none", "--profile-source", str(source), "--out", str(out)])
        except RuntimeError as exc:
            return exc, out
    return code, out


def test_hud_text_control_reaches_the_child_and_consumes_pending_text(tmp_path):
    from types import SimpleNamespace

    from tools.visualizer_live_check import _discard_perf_hud_text, build_parser, runner_command

    parser = build_parser()
    enabled = parser.parse_args(["--mode", "bubble"])
    suppressed = parser.parse_args(["--mode", "bubble", "--no-perf-hud-text"])
    assert "--no-perf-hud-text" not in runner_command(enabled, tmp_path, None)
    assert "--no-perf-hud-text" in runner_command(suppressed, tmp_path, None)

    scene = SimpleNamespace(_perf_hud_pending=("scene", "visualizer"))
    _discard_perf_hud_text(scene)
    assert scene._perf_hud_pending is None


def test_a_finished_run_keeps_its_settings_and_deletes_the_profile_copy(monkeypatch, tmp_path):
    seen = {}

    def report(args, out, *rest):
        # The copy exists for the whole run, up to the report.
        seen["profile_during_report"] = (out / "profile" / "SRPSS_Dashboard" / "settings_v3.json").is_file()
        return 0

    code, out = _run_live_check(monkeypatch, tmp_path, 0, report)
    assert code == 0 and seen["profile_during_report"]
    assert not (out / "profile").exists(), "the profile copy outlived the run"
    mc = json.loads((out / "run_settings_v3_dashboard.visualizer.json").read_text())
    assert mc["snapshot"]["widgets"]["spotify_visualizer"]["mode"] == "bubble"
    assert json.loads((out / "run_settings_v2.json").read_text()) == {"shared": True}


def test_a_failed_run_still_deletes_the_profile_copy(monkeypatch, tmp_path):
    outcome, out = _run_live_check(monkeypatch, tmp_path, 1)
    assert isinstance(outcome, RuntimeError) and "Live runner exited 1" in str(outcome)
    assert not (out / "profile").exists(), "a failed run left the profile copy behind"
    assert (out / "run_settings_v3_dashboard.json").is_file()


# -- the run deadline: a hung saver is killed and fails the run, never waited on (the Vulkan --stills deadlock) ------

class _HungRunner:
    """A saver child that ends only at ``ends_at`` s of the fake clock (None: never; it stopped answering), or when
    its tree is killed."""

    def __init__(self, clock, ends_at=None):
        self.clock, self.ends_at, self.returncode, self.pid = clock, ends_at, None, 4242

    def poll(self):
        if self.returncode is None and self.ends_at is not None and self.clock.now >= self.ends_at:
            self.returncode = 0
        return self.returncode


class _Clock:
    """``time`` for the parent's wait: ``sleep`` advances ``monotonic``; a parent still waiting long past any deadline
    fails the test instead of hanging it (the pre-deadline loop waited forever)."""

    def __init__(self):
        import time as real_time

        self.real, self.now, self.sleeps = real_time, 1000.0, 0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps += 1
        if self.sleeps > 100_000:
            raise AssertionError("the parent waited on a hung saver with no deadline")
        self.now += seconds

    def __getattr__(self, name):
        return getattr(self.real, name)


def _run_with_runner(monkeypatch, tmp_path, ends_at):
    import tools.bench_stability as bench_stability
    import tools.visualizer_live_check as live_check
    from tools import artifact_paths

    clock, killed = _Clock(), []
    runner = _HungRunner(clock, ends_at)

    def kill(pid):
        killed.append(pid)
        runner.returncode = 1

    source = _fake_appdata(tmp_path)  # named explicitly: a run with no profile root uses the frozen set
    monkeypatch.setattr(live_check.live_check_display_guard, "guard_visible_run", lambda *a, **k: None)  # its own tests
    monkeypatch.setattr(live_check, "time", clock)
    monkeypatch.setattr(live_check.subprocess, "Popen", lambda *a, **k: runner)
    monkeypatch.setattr(live_check, "_kill_tree", kill)
    monkeypatch.setattr(live_check, "_tree_snapshot", lambda pid: [])
    monkeypatch.setattr(live_check, "_report", lambda *a, **k: 0)
    monkeypatch.setattr(bench_stability, "SystemSampler", lambda: SimpleNamespace(sample=lambda: {}))
    monkeypatch.setattr(bench_stability, "summarise_environment", lambda conditions: {})
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        out = artifact_paths.evidence_dir("visualizers/bubble", "live_check", "unit")
        code = live_check.main(["--mode", "bubble", "--preset", "1", "--load", "none", "--visible", "--clip", "none",
                                "--seconds", "40", "--profile-source", str(source), "--out", str(out)])
    return code, out, killed, clock, runner


def test_a_saver_that_stops_answering_is_killed_at_the_run_deadline_and_fails_the_run(monkeypatch, tmp_path, capsys):
    import tools.visualizer_live_check as live_check

    code, out, killed, clock, runner = _run_with_runner(monkeypatch, tmp_path, ends_at=None)
    deadline = live_check.run_deadline_s(40)
    assert code == live_check.EXIT_DEADLINE and code not in (0, 2, 3, 4, 5, 6)
    assert killed == [runner.pid]                                   # the tree, by its exact PID
    assert deadline < clock.now - 1000.0 <= deadline + 1.0          # killed at the deadline, not long after it
    record = json.loads((out / "deadline.json").read_text(encoding="utf-8"))
    assert record["deadline_s"] == deadline and record["runner_pid"] == runner.pid
    assert "run deadline" in capsys.readouterr().out
    assert not (out / "profile").exists()                           # the profile copy still goes


def test_control_a_saver_that_ends_inside_its_deadline_is_never_killed(monkeypatch, tmp_path):
    import tools.visualizer_live_check as live_check

    deadline = live_check.run_deadline_s(40)
    code, out, killed, _clock, _runner = _run_with_runner(monkeypatch, tmp_path, ends_at=1000.0 + deadline - 2.0)
    assert code == 0 and killed == [] and not (out / "deadline.json").exists()


def test_the_deadline_covers_the_run_and_its_startup_and_teardown_graces():
    import tools.visualizer_live_check as live_check

    for seconds in (40.0, 600.0):
        assert live_check.run_deadline_s(seconds) == (live_check.RUN_STARTUP_GRACE_S + seconds
                                                      + live_check.RUN_TEARDOWN_GRACE_S)
        assert live_check.run_deadline_s(seconds) > seconds + 30.0      # a normal run's ~30 s overhead fits


# -- the age chain on the engine-worker path (native core P2 gate 3 preparation) ----------------------------------

def _write_trace(path, *, worker, publishes=True, seconds=6):
    """A synthetic ``--frame-trace``: 90 Hz publications, sync 5 ms and swap 12 ms after each publish, a 2 ms tick.
    ``worker``: the main side records only the frames it took (every other one), at the worker's publish stamp."""
    from tools.frame_trace_report import HEADER, MAGIC, RECORD

    base, period, rows = 10 ** 12, 1e9 / 90, [(10 ** 12, 63, -1, 0)]          # LIFECYCLE_END: startup over
    for revision in range(1, 90 * seconds + 1):
        if worker and revision % 2:
            continue                                                            # superseded in the worker's slots
        publish = base + int(revision * period)
        if publishes:
            rows.append((publish, 1, revision, publish - 2_000_000))
        rows += [(publish + 5_000_000, 4, revision, 0), (publish + 12_000_000, 6, revision, 0)]
    data = HEADER.pack(MAGIC, 1, RECORD.size, 0) + b"".join(
        RECORD.pack(ts, event, 0, revision, logical, 0) for ts, event, revision, logical in rows)
    path.write_bytes(data)
    return path


def test_the_worker_paths_trace_reads_the_same_age_chain_as_in_process(tmp_path):
    from tools.visualizer_live_check import analyse_trace

    inproc = analyse_trace(_write_trace(tmp_path / "in.bin", worker=False))
    worker = analyse_trace(_write_trace(tmp_path / "worker.bin", worker=True), worker_path=True)
    assert (inproc["path"], worker["path"]) == ("in_process", "engine_worker")
    for key in ("consumed_age_at_sync_ms", "publish_to_swap_ms", "tick_to_publish_ms", "newest_age_at_sync_ms"):
        assert inproc[key] == worker[key], key
    assert worker["consumed_age_at_sync_ms"]["median"] == 5.0 and worker["publish_to_swap_ms"]["median"] == 12.0
    assert worker["tick_to_publish_ms"]["median"] == 2.0
    # Phase-boundary audit L2: this worker trace superseded every second frame, and main recorded none of them, so a
    # waiting count read from it would be zero by construction. It is reported as not measured, never as a zero.
    assert worker["revisions_waiting_at_sync"] is None and "not measured" in worker["revisions_waiting_at_sync_note"]
    assert inproc["revisions_waiting_at_sync"]["median"] == 0
    # The worker publishes at 90/s although main took 45/s: the revisions are the worker's publication count.
    assert abs(worker["revisions_per_s"] - 90.0) < 1.0 and abs(worker["publish_records_per_s"] - 45.0) < 1.0
    assert abs(inproc["revisions_per_s"] - 90.0) < 1.0
    assert inproc["revisions_per_s"] == inproc["publish_records_per_s"]


def test_negative_controls_the_worker_rate_needs_the_flag_and_the_chain_needs_the_stamps(tmp_path):
    from tools.visualizer_live_check import analyse_trace

    # Read as in process, the taken frames alone halve the worker's publication rate.
    assert abs(analyse_trace(_write_trace(tmp_path / "w.bin", worker=True))["revisions_per_s"] - 45.0) < 1.0
    # Before the stamps (no publish records on the worker path) the age chain is empty, not measured.
    blind = analyse_trace(_write_trace(tmp_path / "blind.bin", worker=True, publishes=False), worker_path=True)
    assert blind["publish_records_per_s"] == 0 and blind["revisions_per_s"] is None
    assert blind["consumed_age_at_sync_ms"] is None and blind["publish_to_swap_ms"] is None
    assert blind["tick_to_publish_ms"] is None


def test_the_tick_and_mains_work_are_labelled_by_process_and_by_what_was_measured():
    """Phase-boundary audit L2: the shares are wall time (an upper bound on GIL hold) and thread CPU time, named as
    such; no field claims a GIL share, and each path states how its audio was delivered."""
    from tools.visualizer_live_check import revision_rate, tick_shares

    worker = tick_shares({"frame_take_ms": {"median": 0.5, "cpu_mean": 0.25}, "publish_records_per_s": 40.0,
                          "revisions_per_s": 90.0, "tick_to_publish_ms": {"median": 2.0}}, worker_path=True)
    assert worker["tick_process"] == "engine_worker" and worker["main_per_frame_work"].startswith("frame take")
    assert worker["main_wall_share"] == 0.02 and worker["main_cpu_share"] == 0.01
    assert worker["worker_tick_wall_share"] == worker["tick_wall_share"] == 0.18
    assert worker["worker_tick_ms"] == {"median": 2.0}
    inproc = tick_shares({"logical_tick_wall_share": 0.21, "logical_tick_ms": {"median": 2.3, "cpu_mean": 1.0},
                          "tick_to_publish_ms": {"median": 2.0}, "revisions_per_s": 90.0}, worker_path=False)
    assert inproc["tick_process"] == "main" and inproc["main_wall_share"] == 0.21 and inproc["tick_wall_share"] == 0.18
    assert inproc["main_cpu_share"] == 0.09                    # what the tick's thread ran: below its wall share
    assert inproc["worker_tick_ms"] is None and inproc["worker_tick_wall_share"] is None
    for summary in (worker, inproc):
        assert not any("gil" in key for key in summary), sorted(summary)
    assert worker["audio_delivery"] != inproc["audio_delivery"]
    assert "cadence" in worker["audio_delivery"] and "capture thread" in inproc["audio_delivery"]
    # A run from before the CPU reading (no ``cpu_mean``) reports the wall share and no CPU share.
    older = tick_shares({"frame_take_ms": {"median": 0.5}, "publish_records_per_s": 40.0, "revisions_per_s": 90.0,
                         "tick_to_publish_ms": {"median": 2.0}}, worker_path=True)
    assert older["main_wall_share"] == 0.02 and older["main_cpu_share"] is None
    # A new session's revisions start again: the step back adds nothing.
    assert revision_rate([(0, 1), (10 ** 9, 91), (2 * 10 ** 9, 5), (3 * 10 ** 9, 95)]) == 60.0
    assert revision_rate([(0, 1)]) is None


# -- the recorded-PCM receipt on both paths (native core P2 gate 3 record) --------------------------------------------

_IDENTITY = (2, 5, 7)          # (runtime generation, engine generation, activation id)


def _worker_frame(*, playing=True, source=_IDENTITY[1:], bands=(.7, .6, .5), loudness=8.0, intensity=.8):
    """The worker-to-main seam with the real body: ``WaveformRibbonFrameRuntime.advance`` (the Waveform body) ticked
    at 90 Hz on synthetic inputs until ready and 2 s beyond, its frame built as the capture builds it, wrapped in the
    logical frame and carried through the frame codec (what main decodes from the worker's slot)."""
    from core.visualizer_engine import frame_codec
    from core.settings.visualizer_mode_settings import require_mode_settings
    from tests._visualizer_frozen_settings import frozen_visualizer_settings
    from widgets.spotify_visualizer.render_state import (
        VisualizerCommonState, VisualizerLogicalFrame, WaveformRibbonFrame)
    from widgets.spotify_visualizer.waveform_ribbon_frame_runtime import WaveformRibbonFrameRuntime

    frozen = dict(frozen_visualizer_settings("waveform_ribbon"))
    runtime = WaveformRibbonFrameRuntime()
    configuration = runtime.configure({control.key: frozen[control.key]
                                       for control in require_mode_settings("waveform_ribbon").controls})
    tick, extra = 0, None
    while extra is None or extra > 0:
        snapshot = runtime.advance(onsets=(), now_ts=tick / 90, playing=playing, identity=_IDENTITY,
                                   source_identity=source, controls=configuration.controls, body_bands=bands,
                                   intensity=intensity, loudness=loudness, presence=1.0)
        tick += 1
        if snapshot.ready:
            extra = 180 if extra is None else extra - 1
        assert tick < 5000, "the body never became ready"
    state = WaveformRibbonFrame(snapshot.packet, configuration.scene(snapshot), snapshot.time, snapshot.travel,
                                snapshot.rotation_angle, snapshot.rotation_speed, snapshot.drives, snapshot.realized,
                                ready=snapshot.ready, particle_serial=snapshot.particle_serial,
                                passage=snapshot.passage)
    logical = VisualizerLogicalFrame(
        runtime_generation=_IDENTITY[0], engine_generation=_IDENTITY[1], activation_id=_IDENTITY[2],
        source_generation=source[0], source_activation_id=source[1], mode_id="waveform_ribbon", playing=playing,
        logical_timestamp=tick / 90, source_timestamp=tick / 90, changed=True, present_frame=True,
        mode_reveal_ready=True, common=VisualizerCommonState(bars=(), bar_count=0), mode_state=state)
    return frame_codec.decode(frame_codec.encode(logical))


def test_a_rendered_worker_frame_is_the_receipt_only_when_audible_input_reached_a_live_body():
    from tools.eb_live_phases import note_waveform_frame

    receipt = {}
    assert note_waveform_frame(receipt, _worker_frame())
    assert receipt["rendered_frames"] == 1 and receipt["first_identity"] == list(_IDENTITY)
    assert receipt["passage_max"] > 0.
    # Negative controls through the same seam: silence, a paused body and another activation's source all leave the
    # body's passage at 0 or the frame not live, so none of them is a receipt.
    for kwargs in ({"bands": (0., 0., 0.), "loudness": 0., "intensity": 0.}, {"playing": False},
                   {"source": (4, 7)}):
        assert not note_waveform_frame(receipt, _worker_frame(**kwargs)), kwargs
    assert receipt["rendered_frames"] == 1


def test_the_pcm_check_is_path_aware_and_fails_closed_on_both_paths():
    from tools.visualizer_live_check import waveform_pcm_receipt

    row = {"bands": [.4, .2, .1], "playing": True, "identity": [2, 5, 7], "source_identity": [5, 7], "bursts": 3}
    receipt = {"rendered_frames": 120, "first_identity": [2, 5, 7], "passage_max": .6, "burst_serial": 9}
    inproc = waveform_pcm_receipt({"waveform_signals": [row]}, recorded=True, worker_path=False)
    assert inproc["waveform_signal_samples"] == 1 and inproc["waveform_burst_serial"] == 3
    assert inproc["waveform_pcm_evidence"].startswith("body input rows")
    worker = waveform_pcm_receipt({"waveform_frame_receipt": receipt}, recorded=True, worker_path=True)
    assert worker["waveform_signal_samples"] == 0 and worker["waveform_burst_serial"] == 9
    assert worker["waveform_pcm_evidence"].startswith("rendered worker frames")
    # Negative controls: no evidence on either path is an error (the 8 Nov gate 3 worker run's crash was the in-process
    # check reading an empty list on the worker path); a stale or silent row is no evidence; rendered frames do not
    # stand in for the input rows in process; input rows on the worker path mean the body ran in main.
    for phases, worker_path in (({}, True), ({"waveform_frame_receipt": {"rendered_frames": 0}}, True), ({}, False),
                                ({"waveform_signals": [dict(row, source_identity=[4, 7])]}, False),
                                ({"waveform_signals": [dict(row, bands=[0., 0., 0.])]}, False),
                                ({"waveform_frame_receipt": receipt}, False),
                                ({"waveform_signals": [row], "waveform_frame_receipt": receipt}, True)):
        with pytest.raises(RuntimeError):
            waveform_pcm_receipt(phases, recorded=True, worker_path=worker_path)
    # Without a recording nothing is required.
    assert waveform_pcm_receipt({}, recorded=False, worker_path=True)["waveform_pcm_evidence"] is None


def test_native_visualizer_receipt_counts_drawn_cycles_and_only_their_swaps(tmp_path):
    from tools.frame_trace_report import HEADER, MAGIC, RECORD
    from tools.visualizer_live_check import analyse_trace

    base = 10**12
    ms = 10**6
    rows = [
        (base, 63, -1, -1, 0, 0),                         # Startup finished.
        (base + 20*ms, 84, 1, 1, 0, 5),
        (base + 21*ms, 85, 1, 1, 0, 5),                    # Post-startup draw and swap.
        (base + 2100*ms, 84, 1, 2, 0, 5),
        (base + 2101*ms, 85, 1, 2, 0, 5),
        (base + 2102*ms, 85, 1, 2, 0, 5),                  # Duplicate swap is not another frame.
        (base + 2110*ms, 85, 1, 3, 0, 5),                  # No draw in this cycle.
        (base + 2113*ms, 84, 1, 4, 0, 5),                  # Draw without a swap.
        (base + 2114*ms, 85, 0, 4, 0, 5),                  # Same cycle, another screen.
        (base + 2115*ms, 85, 1, 4, 0, 6),                  # Same screen, another generation.
        (base + 2116*ms, 81, 1, 4, 0, 12),                 # A native transition tick is not a Visualizer draw.
        (base + 2117*ms, 99, 1, 4, 0, 5),                 # An unrelated marker is also not a draw.
        (base + 2128*ms, 84, 1, 5, 0, 5),
        (base + 2129*ms, 85, 1, 5, 0, 5),
        (base + 3000*ms, 62, -1, -1, 0, 0),
    ]

    def report(name, rows):
        path = tmp_path / name
        path.write_bytes(HEADER.pack(MAGIC, 1, RECORD.size, 0) + b"".join(RECORD.pack(*row) for row in rows))
        return analyse_trace(path)

    active = report("native.bin", rows)
    assert active["frames_per_s"] == 2.0
    assert active["native_visualizer_draws"] == 3 and active["native_visualizer_swaps"] == 2
    assert active["swap_gap_ms"] == {"median": 28.0, "p90": 28.0}
    assert active["steady_late_pct"] == 100
    assert active["post_startup_frames"] == 1
    assert active["publish_to_swap_ms"] is None          # Render-cycle numbers are not logical revisions.

    # What the core recorded a frame, from its totals: the steady window's alone, on the screen that drew.
    from rendering.native.frame_work import NAMES, packed

    assert active["core_work_per_frame"] == {}
    draws = NAMES.index("draws")
    counted = [(base + at*ms, 92, 1, frame, 0, packed(draws, total))
               for at, frame, total in ((21, 1, 40), (2101, 2, 43), (2129, 4, 49))]      # 40: the warm-up's frame
    work = report("counted.bin", sorted(rows + counted))["core_work_per_frame"]
    assert set(work) == {1} and work[1]["frames"] == 3 and work[1]["draws"] == 3.0

    idle = report("idle.bin", [row for row in rows if row[1] != 84])
    assert idle["frames_per_s"] == idle["post_startup_frames"] == 0
    assert idle["native_visualizer_draws"] == idle["native_visualizer_swaps"] == 0
    assert idle["swap_gap_ms"] is None


@pytest.mark.parametrize(
    "mode, off_ms, swap_ms, close_ms, worker, expected",
    [
        ("spectrum", None, None, 4000, True, 3),        # Valid publications, no draw.
        ("spectrum", None, None, 4000, False, 3),       # Same guard on the in-process path.
        ("spectrum", 3000, 3400, 4000, True, 3),       # A draw after the first off edge cannot rescue the row.
        ("spectrum", None, 4100, 4000, True, 3),       # A draw during teardown cannot rescue the row.
        ("spectrum", 1500, None, 4000, True, 0),       # Off before the steady window intentionally clips it out.
        ("spectrum", None, None, 1500, True, 0),       # Teardown before steady timing also leaves no window.
        ("none", None, None, 4000, True, 0),           # Transition-only or otherwise no Visualizer measurement.
        ("spectrum", None, 2450, 26000, True, 0),      # One measured swap legitimately rounds to 0.0 fps.
    ],
)
def test_live_report_requires_a_measured_swap_in_an_active_steady_window(
    tmp_path, mode, off_ms, swap_ms, close_ms, worker, expected,
):
    from tools.frame_trace_report import HEADER, MAGIC, RECORD
    from tools.visualizer_live_check import _report, build_parser

    args = build_parser().parse_args(["--mode", mode, "--app-arg=--graphics-backend=vulkan"])
    if not worker:
        args.app_arg.append("--viz-in-process")
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "screensaver_perf.log").touch()
    base, ms = 10**12, 10**6
    rows = [(base, 63, -1, -1, 0, 0), (base + close_ms*ms, 62, -1, -1, 0, 0),
            (base + 2400*ms, 1, 0, 8, base + 2399*ms, 5)]
    if swap_ms is not None:
        rows += [(base + (swap_ms - 1)*ms, 84, 0, 9, 0, 5), (base + swap_ms*ms, 85, 0, 9, 0, 5)]
    trace = logs / "screensaver_frame_trace.bin"
    data = HEADER.pack(MAGIC, 1, RECORD.size, 0) + b"".join(RECORD.pack(*row) for row in rows)
    trace.write_bytes(data)
    if off_ms is not None:
        args.display_off = f"{off_ms / 1000}:1"
        (tmp_path / "power_edges.jsonl").write_text(
            json.dumps({"perf_ns": base + off_ms*ms, "state": 0}), encoding="utf-8",
        )

    assert _report(args, tmp_path, None, {}, {}, [], None, None) == expected
    assert trace.read_bytes() == data
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["frames_per_s"] == 0.0
    if expected:
        assert summary["visualizer_timing_failure"] == "no correlated Visualizer swaps in the steady window"
        assert summary["steady_visualizer_swap_count"] == 0
    else:
        assert "visualizer_timing_failure" not in summary
        assert summary["steady_visualizer_swap_count"] == (1 if swap_ms is not None else 0)



_REAL_DISPLAYS_OFF_REASON = None


@pytest.fixture(autouse=True)
def _displays_on(monkeypatch):
    """Runs here never depend on the machine's real display power (nor hold it on); the tests below call the real check."""
    global _REAL_DISPLAYS_OFF_REASON
    from tools import visualizer_live_check as live_check

    _REAL_DISPLAYS_OFF_REASON = _REAL_DISPLAYS_OFF_REASON or live_check.displays_off_reason
    monkeypatch.setattr(live_check, "displays_off_reason", lambda **_kwargs: None)


def _displays_reporting(monkeypatch, state):
    from core.windows import display_power_notifier
    from tools import visualizer_live_check as live_check

    held = []
    monkeypatch.setattr(live_check, "displays_off_reason", _REAL_DISPLAYS_OFF_REASON)
    monkeypatch.setattr(display_power_notifier, "read_console_display_state", lambda timeout_s=1.0: state)
    monkeypatch.setattr(live_check.ctypes.windll.kernel32, "SetThreadExecutionState", held.append, raising=False)
    return held


@_WINDOWS_DISPLAYS
def test_a_run_refuses_while_windows_reports_the_displays_off(monkeypatch, tmp_path):
    """The saver parks the Visualizer while the displays are off: the run stops before it launches anything (exit 5)."""
    held = _displays_reporting(monkeypatch, 0)
    code, out = _run_live_check(monkeypatch, tmp_path, 0, report=lambda *a: pytest.fail("measured with displays off"))
    assert code == 5 and not out.exists() and held == []


@_WINDOWS_DISPLAYS
def test_control_a_run_with_the_displays_on_holds_them_on_and_measures(monkeypatch, tmp_path):
    from tools import visualizer_live_check as live_check

    held = _displays_reporting(monkeypatch, 1)
    reported = []
    code, out = _run_live_check(monkeypatch, tmp_path, 0, report=lambda *a: reported.append(1) or 0)
    assert code == 0 and reported == [1]
    assert held == [live_check.ES_CONTINUOUS | live_check.ES_DISPLAY_REQUIRED]


@_WINDOWS_DISPLAYS
def test_a_run_about_the_idle_pause_holds_no_display(monkeypatch):
    """A held display counts as activity, so the saver under test would never pause."""
    from tools import d1_run, visualizer_live_check as live_check

    held = _displays_reporting(monkeypatch, 1)
    assert live_check.displays_off_reason(hold=False) is None and held == []
    plain = ["--display", "1"]
    for switched_on in (["--setting", "accessibility.pause.auto_idle_enabled=true"],
                        ["--step", "5:set:accessibility.pause.auto_idle_enabled=true"]):
        assert d1_run.needs_the_pc_idle(d1_run.parse_args(plain + switched_on))
    for other in ([], ["--setting", "accessibility.pause.auto_idle_enabled=false"],
                  ["--setting", "accessibility.pause.auto_enabled=true"]):
        assert not d1_run.needs_the_pc_idle(d1_run.parse_args(plain + other))


@_WINDOWS_DISPLAYS
def test_the_console_display_state_is_read_from_windows():
    from core.windows.display_power_notifier import CONSOLE_DISPLAY_DIMMED, read_console_display_state

    assert read_console_display_state() in (0, 1, CONSOLE_DISPLAY_DIMMED)
