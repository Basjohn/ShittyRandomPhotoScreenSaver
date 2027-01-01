"""Rendered parity of the production owner on its two process paths, at non-default settings (native core P2:
the design's gate 2, phase-boundary audit M4).

``tools/visualizer_replay/owner_render_parity.py`` builds the real ``QuickDisplayVisualizerOwner`` through the host
binding on a real ``WorkerType.VISUALIZER`` process and again in process, every spec control of the mode and of the
mode it switches to moved off its resting value (derived from the canonical spec, never a preset's value), and draws
what each owner commits to its scene on a hidden production scene (``QQuickRenderControl``: no window is shown).
Every drawn frame must be the same pixels on the two paths, with scene targets single-sampled (a multisampled
target does not repeat its own draw on this GPU: the tool's module notes), through play, a held orbit, a reflected
photograph, a warm pause, a park and a mode switch through the owner's crossfade.

Negative control (R-184): without the retained-frame drop in ``_activate_pending_mode_on_worker`` the worker path
keeps drawing the outgoing mode's last consumed frame for the input at which its fade-out completes, whenever the
switch changes layout profile (Voxel Sphere, Extruded Spectrum, Waveform Ribbon here): tens of thousands of pixels,
up to 31 levels, logical digests equal.
On 27 Dec 2026 those three passed with the drop removed, so R-184 has no live control here.
"""
import sys

import pytest


def _modes():
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    return tuple(d.mode_id for d in iter_all_visualizer_mode_descriptors())


@pytest.fixture(scope="module")
def supervisor():
    from core.process.supervisor import ProcessSupervisor
    from core.process.types import WorkerType
    from core.visualizer_engine.engine_worker import visualizer_worker_main

    supervisor = ProcessSupervisor()
    supervisor.register_worker_factory(WorkerType.VISUALIZER, visualizer_worker_main)
    assert supervisor.start(WorkerType.VISUALIZER)
    yield supervisor
    supervisor.shutdown()


@pytest.fixture
def no_device(monkeypatch):
    """No audio device is opened on either path; the worker's live edges get the gate's bound."""
    from core.visualizer_engine.engine_worker import EngineSession
    from widgets.spotify_visualizer import engine_worker_link

    def _device(_config=None):
        raise AssertionError("a test opened an audio device")

    monkeypatch.setattr("widgets.spotify_visualizer.audio_worker.create_audio_capture", _device)
    monkeypatch.setattr(EngineSession, "LIVE_EDGE_TIMEOUT_S", 10.0)
    engine_worker_link.reset_run_state_for_testing()
    try:
        yield
    finally:
        engine_worker_link.reset_run_state_for_testing()


#: The mode the paired oracle's fault control draws: its own case and the control compare against one worker run.
_CONTROL_MODE = "sphere"


@pytest.fixture(scope="module")
def parity_clip(qt_app):
    """Decode once on demand, after each consumer's platform/device gates; share only frozen inputs."""
    from functools import cache

    @cache
    def load():
        import tools.expanded_visualizer_evidence as evidence
        return evidence.shipped_clip(5.5)

    yield load
    load.cache_clear()


@pytest.fixture(scope="module")
def worker_runs():
    """The control mode's drawn worker run, drawn once and only read after."""
    return {}


def _sharing_the_worker_run(worker_runs, draw):
    """``draw`` (``parity.drawn_run``) with the control mode's worker run drawn once for the module: the case and the
    control ask for the same mode, settings, clip and script."""
    def drawn_run(mode, script, **kwargs):
        if not kwargs["worker"] or mode != _CONTROL_MODE:
            return draw(mode, script, **kwargs)
        if mode not in worker_runs:
            worker_runs[mode] = draw(mode, script, **kwargs)
        return worker_runs[mode]

    return drawn_run


@pytest.mark.qt
@pytest.mark.skipif(sys.platform != "win32", reason="the hidden production scene needs the Windows QPA GL")
@pytest.mark.parametrize("mode", _modes())
def test_the_worker_path_draws_the_in_process_pixels_at_non_default_settings(qt_app, supervisor, no_device,
                                                                             monkeypatch, worker_runs, mode, parity_clip):
    from tools.visualizer_replay import owner_render_parity as parity

    if qt_app.platformName().strip().lower() != "windows":
        pytest.skip("the hidden production scene needs the Windows QPA GL")
    monkeypatch.setattr(parity, "drawn_run", _sharing_the_worker_run(worker_runs, parity.drawn_run))
    verdict = parity.rendered_parity(mode, "a", parity_clip().frames, supervisor, sampling="single",
                                     controls=False)
    summary = {key: value for key, value in verdict.items() if key != "region"}
    assert verdict["stayed_on_worker"], summary
    assert verdict["digests_identical"], summary
    assert verdict["native_drew"] == [True, True], summary
    assert verdict["meaningful"], summary                     # the frames changed over the run and lit the card
    assert verdict["frames_drawn"][0] == verdict["frames_drawn"][1] == verdict["inputs"] > 300, summary
    assert verdict["paths"]["first"] is None, summary         # every drawn frame, pixel for pixel
    assert verdict["identical"], summary


@pytest.mark.qt
@pytest.mark.skipif(sys.platform != "win32", reason="the hidden production scene needs the Windows QPA GL")
def test_a_drawn_run_does_not_depend_on_the_wall_time_it_takes(qt_app, no_device, monkeypatch, parity_clip):
    """Rule (a)'s run is the replay's, frame for frame, however long the machine takes to draw it (N2.5 leftovers, 14
    Nov). The switch's target waits hidden for its prepared reveal on the replay's clock, while the owner's activation
    deadline is wall time: a run slowed by load passed the deadline mid-wait and the target was failed and reloaded,
    so every frame from there on moved (in process the owner read no progress from its own unshown scene; on the
    worker none before the commit's reply). Here the deadline is shorter than the wait instead of the run slower: the
    frames must equal a run under the product's deadline, and no activation fails. Red before the fix: the target
    failed at the deadline and every later frame differed."""
    import contextlib

    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate
    from widgets.spotify_visualizer import engine_worker_link
    from widgets.spotify_visualizer import quick_display_visualizer_owner as owner_module

    if qt_app.platformName().strip().lower() != "windows":
        pytest.skip("the hidden production scene needs the Windows QPA GL")
    mode = "spectrum"
    script = parity.parity_script(parity_clip().frames, mode)
    settings = parity.section_settings(mode, "a")
    failures: list = []
    signal = owner_module.QuickDisplayVisualizerOwner._signal_transition_failure
    expired = owner_module.QuickDisplayVisualizerOwner._on_transition_deadline
    deadlines_reached: list = []

    def recording(self, reason):
        failures.append(str(reason))
        return signal(self, reason)

    def reached(self, serial):
        deadlines_reached.append(self._mode_transition_phase)
        return expired(self, serial)

    monkeypatch.setattr(owner_module.QuickDisplayVisualizerOwner, "_signal_transition_failure", recording)
    monkeypatch.setattr(owner_module.QuickDisplayVisualizerOwner, "_on_transition_deadline", reached)
    with parity.single_sample_scene_targets():
        reference = parity.drawn_run(mode, script, worker=False, supervisor=None, namespace=None, settings=settings)
        assert failures == []
        # A window shorter than the target's hidden wait (its reveal is 1.5 s of the replay after a 0.25 s fade-out,
        # ~150 drawn frames, several seconds drawn here) and longer than the fade-out's 22 frames. The replay's hang
        # guard stands aside for this run: it raises every deadline armed inside it to 120 s, this window too.
        monkeypatch.setattr(owner_module, "_ACTIVATION_TRANSACTION_DEADLINE_MS", 2500)
        monkeypatch.setattr(gate, "replay_hang_deadline", contextlib.nullcontext)
        deadlines_reached.clear()
        engine_worker_link.reset_run_state_for_testing()
        hurried = parity.drawn_run(mode, script, worker=False, supervisor=None, namespace=None, settings=settings)
    assert failures == []
    assert deadlines_reached, "the window never passed: the run was not slower than it, so nothing was tried"
    from tools.visualizer_replay.owner_worker_gate import PARTNER

    assert reference["final_mode"] == hurried["final_mode"] == PARTNER[mode]
    assert len(reference["pixels"]) == len(hurried["pixels"]) == reference["inputs"] > 300
    # The partner (Extruded Bubble) does not repeat its own draw byte for byte: from its first frame its pixels are
    # reported, not judged (``parity.NONREPEATING_MODES``, the operator's acceptance); Spectrum's frames before it are,
    # and a target failed at the deadline is still caught by ``failures`` above.
    accepted = parity.accepted_from(reference, hurried)
    assert accepted is not None and accepted > 300
    difference = parity.pair_difference(reference, hurried, accepted)
    assert difference["first"] is None and difference["regions_equal"], difference
    assert reference["digests"] == hurried["digests"]


def test_the_non_default_settings_move_every_ranged_control_and_differ_between_variants():
    """The gate's settings come from the canonical spec: every Slider and Range inside its admitted range, the two
    variants apart, the mode's Custom preset selected (no shipped preset's values are drawn)."""
    from core.settings.visualizer_mode_settings import Range, Slider, require_mode_settings
    from core.settings.visualizer_presets import get_custom_preset_index
    from tools.visualizer_replay import owner_render_parity as parity

    for mode in _modes():
        a, b = parity.nondefault_settings(mode, "a"), parity.nondefault_settings(mode, "b")
        assert a[f"preset_{mode}"] == b[f"preset_{mode}"] == get_custom_preset_index(mode)
        ranged = [c for c in require_mode_settings(mode).controls if isinstance(c, (Slider, Range))]
        assert ranged, mode
        for control in ranged:
            low = control.low if getattr(control, "admission_low", None) is None else control.admission_low
            high = control.high if getattr(control, "admission_high", None) is None else control.admission_high
            for values in (a, b):
                value = values[control.key]
                value = value[0] if isinstance(control, Range) else value
                assert low <= value <= high, (mode, control.key, value)
            if high - low > 2 or not control.integer:
                assert a[control.key] != b[control.key], (mode, control.key)
        nudged = parity.nondefault_settings(mode, "a", nudge=True)
        assert any(nudged[c.key] != a[c.key] for c in ranged if isinstance(c, Slider)), mode


def test_a_native_run_is_compared_with_its_accepted_baseline_run_by_run():
    # A native run after a build round: its frames bit-identical to the accepted run's (``--against``).
    import copy

    from tools.visualizer_replay import owner_render_parity as parity

    run = {"frames_drawn": [549, 549], "native_frames": 359, "differing_inputs": 2, "differing_pixels_total": 7,
           "max_level": 1, "differences": [{"input": 3, "pixels": 4, "max_level": 1}, {"input": 9, "pixels": 3,
                                                                                         "max_level": 1}]}
    baseline = {"results": {"spectrum": run, "spectrum:b": dict(run, native_frames=350)}}
    report = copy.deepcopy(baseline)
    # Without frame hashes only the difference rows compare (audit N29 round 2, L8): equal rows are
    # "difference-identical", never "same" (bit-identical frames are not proved by them).
    verdict = parity.against_baseline(baseline, report)
    assert verdict["same"] is False and verdict["difference_identical"] is True
    assert verdict["runs"]["spectrum"]["by"] == "differences" and verdict["runs"]["spectrum"]["same"] is False
    # Controls: one pixel more in one input, a run missing, a key missing are each a difference.
    moved = copy.deepcopy(report)
    moved["results"]["spectrum"]["differences"][1]["pixels"] = 4
    verdict = parity.against_baseline(baseline, moved)
    assert verdict["same"] is False and verdict["runs"]["spectrum"]["differing"] == ["differences"]
    missing = {"results": {"spectrum": run}}
    assert parity.against_baseline(baseline, missing)["runs"]["spectrum:b"] == {"same": False,
                                                                                 "only_in": "the baseline"}
    keyless = copy.deepcopy(report)
    del keyless["results"]["spectrum"]["differing_pixels_total"]
    assert parity.against_baseline(baseline, keyless)["same"] is False
    assert parity.against_baseline({"results": {}}, {"results": {}})["same"] is False      # nothing compared
    # With frame hashes on both sides the native frames decide: a moved Python reference alone is no difference.
    hashed = {"results": {"spectrum": dict(run, native_hashes=["n0", "n1"], python_hashes=["p0", "p1"])}}
    drifted = copy.deepcopy(hashed)
    drifted["results"]["spectrum"].update(python_hashes=["p0", "p9"], differing_pixels_total=8)
    verdict = parity.against_baseline(hashed, drifted)
    assert verdict["same"] is True and verdict["runs"]["spectrum"]["python_same"] is False
    drifted["results"]["spectrum"]["native_hashes"] = ["n0", "n9"]                     # control: a native frame moved
    verdict = parity.against_baseline(hashed, drifted)
    assert verdict["same"] is False and verdict["runs"]["spectrum"]["native_changed"] == [1]


def test_a_nonrepeating_modes_frames_are_reported_and_the_frames_before_them_judged():
    # The accepted speckle (``NONREPEATING_MODES``): from the first frame either run drew with such a mode, a
    # difference is sized under "accepted", not counted; every frame before it is judged exactly.
    import zlib

    import numpy

    from tools.visualizer_replay import owner_render_parity as parity

    accepted_mode = next(iter(parity.NONREPEATING_MODES))

    def run(levels, modes, regions=None):
        frames = [numpy.full((2, 3, 4), level, dtype=numpy.uint8) for level in levels]
        regions = regions or [[0, 0, 3, 2]] * len(levels)
        return {"frames": [(f.shape, zlib.compress(f.tobytes())) for f in frames], "modes": modes,
                "pixels": [{"region": r, "hash": f"{level}"} for level, r in zip(levels, regions)]}

    modes = ["plain", "plain", accepted_mode, accepted_mode]
    a = run([0, 1, 2, 3], modes)
    b = run([0, 1, 9, 3], ["plain", "plain", "plain", accepted_mode])     # the other run bound it a frame later
    assert parity.accepted_from(a, b) == 2 and parity.accepted_from(run([0], ["plain"])) is None
    verdict = parity.pair_difference(a, b, parity.accepted_from(a, b))
    assert verdict["first"] is None and verdict["frames"] == 0 and verdict["regions_equal"]
    assert verdict["accepted"]["frames"] == 1 and verdict["accepted"]["max_level"] == 7
    # Controls: a difference before the accepted frames is judged; a moved region there still counts; no acceptance
    # without the mode.
    early = run([0, 5, 2, 3], modes)
    assert parity.pair_difference(a, early, parity.accepted_from(a, early))["first"] == 1
    moved = run([0, 1, 2, 3], modes, regions=[[0, 0, 3, 2]] * 3 + [[1, 0, 3, 2]])
    moved["pixels"][3]["hash"] = "moved"
    assert parity.pair_difference(a, moved, parity.accepted_from(a, moved))["regions_equal"] is False
    assert parity.pair_difference(a, b)["first"] == 2


def test_parity_script_switches_near_the_end_of_a_long_clip_and_at_4_2_s_otherwise():
    # A long recorded take shows the mode for its whole length (Bubble's 60 s rule-(a) clips): the switch comes 1.3 s
    # before the clip's end; the 5.5 s clip's script is exactly the gate's own (switch at 4.2 s).
    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import owner_render_parity as parity
    from tools.visualizer_replay import owner_worker_gate as gate

    def switch_s(script):
        start = next(value for kind, value in script if kind == "input").timestamp_us
        last = None
        for kind, value in script:
            if kind == "input":
                last = value.timestamp_us
            elif kind == "mode":
                return (last - start) / 1e6

    short = evidence.shipped_clip(5.5).frames
    assert parity.parity_script(short, "bubble") == gate.identity_script(short, "bubble")
    long = evidence.shipped_clip(20.0).frames
    span = (long[-1].timestamp_us - long[0].timestamp_us) / 1e6
    assert span > 10.0
    assert switch_s(parity.parity_script(long, "bubble")) > span - 2.0
    assert switch_s(gate.identity_script(long, "bubble")) < 5.0          # the gate's default stays 4.2 s


@pytest.mark.parametrize("paired_pixels,unprimed,warmed", [(False, False, False), (True, False, True),
                                                         (True, True, False)])
def test_diagnostic_warm_all_is_only_for_paired_generic_pixel_items(monkeypatch, paired_pixels, unprimed, warmed):
    """Exercise the route factory seam: Spectrum and ordinary/unprimed replay keep their own preparation."""
    from types import SimpleNamespace
    from tools.visualizer_replay import owner_render_parity as parity
    from rendering.quick.visualizer import native_route

    calls = []

    class Route:
        surface_format = "route-default"

        def __init__(self, core, parent):
            self._core = core

    class Generic:
        def program(self, *args, **kwargs):
            calls.append("program")
            return "installed"

        def diagnostic_warm_all(self, enabled):
            calls.append(enabled)

    # Spectrum deliberately has no generic setter. Applying it indiscriminately must fail this test.
    spectrum = object()
    generic = Generic()
    core = SimpleNamespace(spectrum=lambda parent: spectrum, mode=lambda parent: generic)
    monkeypatch.setattr(native_route, "NativeVisualizerRoute", Route)
    monkeypatch.setattr(parity, "NATIVE_UNPRIMED", unprimed)
    monkeypatch.setattr(parity, "NATIVE_SURFACE_FORMAT", None)
    mirror = parity.NativeSceneMirror(core, paired_pixels=paired_pixels)
    route = parity._ParityRoute.make(core, None, mirror)
    assert route._core.spectrum(None) is spectrum
    assert route._core.mode(None) is generic
    assert calls == []
    assert generic.program("passes") == "installed"
    assert calls == (["program", True] if warmed else ["program"])
    assert generic.program("replacement") == "installed"
    assert calls == (["program", True, "program", True] if warmed else ["program", "program"])
    assert route.surface_format == "route-default"
    assert parity.NativeSceneMirror(core).paired_pixels is False


@pytest.mark.qt
@pytest.mark.skipif(sys.platform != "win32", reason="the hidden production scene needs the Windows QPA GL")
def test_paired_pixel_oracle_rejects_one_changed_native_readback(qt_app, supervisor, no_device, monkeypatch,
                                                                 worker_runs, parity_clip):
    """A one-level pixel fault on the in-process native readback must fail the exact paired oracle."""
    from tools.visualizer_replay import owner_render_parity as parity

    if qt_app.platformName().strip().lower() != "windows":
        pytest.skip("the hidden production scene needs the Windows QPA GL")
    original = _sharing_the_worker_run(worker_runs, parity.drawn_run)
    changed = []

    def with_fault(*args, **kwargs):
        if kwargs["worker"]:
            return original(*args, **kwargs)
        read = parity.NativeSceneMirror._read

        def changed_read(self, region):
            pixels = read(self, region)
            if not changed:
                pixels = pixels.copy()
                pixels[0, 0, 0] ^= 1
                changed.append(True)
            return pixels

        with monkeypatch.context() as patch:
            patch.setattr(parity.NativeSceneMirror, "_read", changed_read)
            return original(*args, **kwargs)

    monkeypatch.setattr(parity, "drawn_run", with_fault)
    verdict = parity.rendered_parity(_CONTROL_MODE, "a", parity_clip().frames, supervisor,
                                     sampling="single", controls=False)
    assert changed == [True]
    assert verdict["digests_identical"] and verdict["stayed_on_worker"] and verdict["meaningful"]
    assert verdict["frames_drawn"][0] == verdict["frames_drawn"][1] == verdict["inputs"] > 0
    assert verdict["paths"]["first"] == 0 and verdict["paths"]["frames"] == 1
    assert verdict["paths"]["max_pixels"] == 1 and verdict["paths"]["max_level"] == 1
    assert verdict["pixels_identical"] is False and verdict["identical"] is False


def test_nonpaired_native_probe_does_not_query_render_edge_status(monkeypatch):
    from tools.visualizer_replay import owner_render_parity as parity

    def unexpected(*args):
        raise AssertionError("timing/native-only probe queried diagnostic render edges")

    monkeypatch.setattr(parity, "route_trace", unexpected)
    mirror = parity.NativeSceneMirror(None)
    for edge in ("before_render", "after_render", "after_wait"):
        mirror._trace_edge(edge)
    assert mirror._trace_edges == {}


@pytest.mark.qt
@pytest.mark.skipif(sys.platform != "win32", reason="the hidden production scene needs the Windows QPA GL")
@pytest.mark.parametrize("worker,paired,expected", [(True, True, True), (False, True, True), (False, False, False)])
def test_native_paired_policy_state_and_actual_draw(qt_app, supervisor, no_device, monkeypatch, worker, paired, expected):
    import json
    import tools.expanded_visualizer_evidence as evidence
    from rendering.native.mode import NativeMode
    from tools.visualizer_replay import owner_render_parity as parity

    if qt_app.platformName().strip().lower() != "windows":
        pytest.skip("the hidden production scene needs the Windows QPA GL")
    states = []
    install, enable = NativeMode.program, NativeMode.diagnostic_warm_all

    def program(self, *args, **kwargs):
        result = install(self, *args, **kwargs)
        states.append(bool(self.state()["diagnostic_warm_all"]))
        return result

    def diagnostic(self, enabled):
        enable(self, enabled)
        states.append(bool(self.state()["diagnostic_warm_all"]))

    monkeypatch.setattr(NativeMode, "program", program)
    monkeypatch.setattr(NativeMode, "diagnostic_warm_all", diagnostic)
    frames = evidence.shipped_clip(0.5).frames
    with parity.native_single_sampled("sphere"):
        report = parity.drawn_run("sphere", [("input", frame) for frame in frames], worker=worker,
                                  supervisor=supervisor if worker else None, namespace=None,
                                  settings=parity.section_settings("sphere", "a"), paired_pixels=paired)
    assert states and states[-1] is expected
    if not paired:
        assert not any(states)
    draws = [row for row in report["trace"] if (row.get("draws") or 0) > 0]
    assert draws, report["trace"]
    assert any(row["warm"]["drawn_bind"] == row["warm"]["binds"] > 0 for row in draws)
    print("[NATIVE_POLICY] " + json.dumps({"worker": worker, "paired": paired, "states": states,
                                           "first_draw": draws[0], "last": report["trace"][-1]}))


def test_a_clip_too_short_for_the_script_is_refused_by_name_not_with_stop_iteration():
    import pytest

    import tools.expanded_visualizer_evidence as evidence
    from tools.visualizer_replay import owner_worker_gate as gate

    short = evidence.shipped_clip(3.0).frames          # past the pause, short of the park
    with pytest.raises(gate.ClipTooShort, match="longer clip"):
        gate.identity_script(short, "bubble")
