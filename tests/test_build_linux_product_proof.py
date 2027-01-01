import copy
import hashlib
import json
from pathlib import Path

import pytest

from tools import artifact_paths
from tools.linux_product_proof import validate_probe, validate_sound_probe


@pytest.fixture
def packaged_probe(tmp_path):
    binary = tmp_path / "srpss-dashboard"
    binary.touch()
    native = tmp_path / "rendering/native"
    native.mkdir(parents=True)
    module = native / "_srpss_native_core.abi3.so"
    module.write_bytes(b"module")
    shader = native / "shaders/proof.qsb"
    shader.parent.mkdir()
    shader.write_bytes(b"shader")
    identity = {"native_commit": "a" * 40, "product_commit": "b" * 40,
                "native_run_id": "123", "native_run_attempt": "1"}
    manifest = {"target": "native_module_linux", "commit": identity["native_commit"],
                "github_run_id": "123", "github_run_attempt": "1", "native_abi": 900,
                "qt_version": "6.99.0", "qt_runtime": "6.99.0", "py_limited_api": 123,
                "files": {"release/linux/native_module/" + p.relative_to(native).as_posix():
                          {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                          for p in (module, shader)}}
    (native / "remote_build_manifest.json").write_text(json.dumps(manifest))
    (native / "product_native_identity.json").write_text(json.dumps(identity))
    runtime = {"abi": 900, "qt_compiled": "6.99.0", "qt_runtime": "6.99.0", "py_limited_api": 123,
               "platform": "linux", "with_quick": True, "loaded_modules": {
                   f"libQt6{part}.so.6": str(tmp_path / f"libQt6{part}.so.6")
                   for part in ("Core", "Gui", "Qml", "Quick")}}
    report = {"ok": True, "frozen": True, "executable": str(binary), "module_path": str(module),
              "module_sha256": hashlib.sha256(module.read_bytes()).hexdigest(), "runtime_info": runtime}
    return binary, report


@pytest.fixture
def packaged_sounds(packaged_probe):
    """Beside the native core: the module that plays the app's own sounds, and what its probe says."""
    binary, _report = packaged_probe
    module = binary.parent / "core/audio/_srpss_app_sound.abi3.so"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"sounds")
    sha256 = hashlib.sha256(b"sounds").hexdigest()
    (module.parent / "remote_build_manifest.json").write_text(json.dumps({
        "target": "audio_module_linux", "commit": "a" * 40, "native_abi": 16, "github_run_id": "77", "github_run_attempt": "2",
        "files": {f"release/linux/app_sound/{module.name}": {"bytes": 6, "sha256": sha256}}}))
    (module.parent / "product_native_identity.json").write_text(json.dumps({
        "native_commit": "a" * 40, "product_commit": "b" * 40, "native_run_id": "77", "native_run_attempt": "2"}))
    return binary, {"ok": True, "frozen": True, "executable": str(binary), "module_path": str(module), "module_sha256": sha256,
                    "checks": {"load": "ok"}, "runtime_info": {"abi": 16, "module": "_srpss_app_sound"}}


@pytest.mark.parametrize("damage", ["none", "bytes", "commit", "not played", "source", "executable", "elsewhere", "abi"])
def test_the_packaged_sounds_are_the_module_admitted_for_this_commit_and_play(packaged_sounds, tmp_path, damage):
    binary, report = packaged_sounds
    module, commit = Path(report["module_path"]), "b" * 40
    if damage == "bytes":
        module.write_bytes(b"other")
    elif damage == "commit":
        commit = "c" * 40
    elif damage == "not played":
        report["ok"] = False
    elif damage == "source":
        report["frozen"] = False
    elif damage == "executable":
        report["executable"] = str(tmp_path / "other")
    elif damage == "elsewhere":
        report["module_path"] = str(tmp_path / module.name)
    elif damage == "abi":
        report["runtime_info"]["abi"] = 15
    if damage == "none":
        assert validate_sound_probe(binary, report, commit)["app_sound_sha256"] == report["module_sha256"]
    else:
        with pytest.raises(ValueError):
            validate_sound_probe(binary, report, commit)


def test_accepts_matching_packaged_identity(packaged_probe):
    binary, report = packaged_probe
    assert validate_probe(binary, report)["module_sha256"] == report["module_sha256"]


def test_launcher_runs_both_probes_but_payload_identity_remains_authoritative(packaged_probe, packaged_sounds, tmp_path,
                                                                               monkeypatch):
    from types import SimpleNamespace
    from tools import linux_product_proof as proof

    binary, report = packaged_probe
    launcher = tmp_path / "launcher"
    launcher.touch()
    calls = []
    def run(command, **_kwargs):
        calls.append(command)
        Path(command[2]).write_text(json.dumps(report if command[1] == "--native-core-probe" else packaged_sounds[1]))
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
    monkeypatch.setattr(proof.subprocess, "run", run)
    result = proof.run_probe(binary, tmp_path / "report.json", launch_path=launcher)
    assert [(call[0], call[1]) for call in calls] == [(str(launcher.resolve()), "--native-core-probe"),
                                                     (str(launcher.resolve()), "--app-sound-probe")]
    assert result["module_sha256"] == report["module_sha256"]
    assert result["app_sound_sha256"] == packaged_sounds[1]["module_sha256"]
    report["executable"] = str(launcher)
    with pytest.raises(ValueError):
        proof.run_probe(binary, tmp_path / "report.json", launch_path=launcher)


@pytest.mark.parametrize("change", ["source", "failed", "executable", "module", "abi", "qt_origin", "shader", "missing_core"])
def test_refuses_degraded_or_unrelated_proof(packaged_probe, change):
    binary, report = packaged_probe
    report = copy.deepcopy(report)
    native = binary.parent / "rendering/native"
    if change == "source":
        report["frozen"] = False
    elif change == "failed":
        report["ok"] = False
    elif change == "executable":
        report["executable"] = str(binary.parent / "other")
    elif change == "module":
        report["module_path"] = str(binary.parent / "other.so")
    elif change == "abi":
        report["runtime_info"]["abi"] += 1
    elif change == "qt_origin":
        report["runtime_info"]["loaded_modules"]["libQt6Core.so.6"] = "/other/libQt6Core.so.6"
    elif change == "shader":
        (native / "shaders/proof.qsb").write_bytes(b"broken")
    else:
        (native / "_srpss_native_core.abi3.so").unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        validate_probe(binary, report)


@pytest.mark.parametrize("defect", [None, "photo_only", "no_swap", "partial_transition", "other_screen", "unclean",
                                   "cut", "late_swap", "no_background_draw"])
def test_smoke_requires_real_native_presentation_and_transition(tmp_path, defect):
    from core.performance.frame_trace import FrameTraceEvent as E, FrameTraceSink
    from tools.linux_smoke_dist import _native_draw_proof

    path = tmp_path / "trace.bin"
    sink = FrameTraceSink(path, capacity=512)
    sink.record(E.NATIVE_TRANSITION_TICK, screen_index=0, auxiliary=1, timestamp_ns=100)
    sink.record(E.NATIVE_TRANSITION_TICK, screen_index=0, auxiliary=1, timestamp_ns=200)
    if defect != "photo_only":
        for cycle, stamp in ((1, 150), (2, 250)):
            screen = 1 if defect == "other_screen" else 0
            sink.record(E.NATIVE_VISUALIZER_DRAW, screen_index=screen, revision=cycle,
                        auxiliary=2, timestamp_ns=stamp)
            if defect != "no_swap":
                sink.record(E.NATIVE_VISUALIZER_SWAP, screen_index=screen, revision=cycle,
                            auxiliary=2, timestamp_ns=400 if defect == "late_swap" else stamp + 1)
            if defect != "no_background_draw":
                sink.record(E.NATIVE_TRANSITION_DRAW, screen_index=0, revision=cycle,
                            auxiliary=1, timestamp_ns=stamp)
    if defect != "partial_transition":
        sink.record(E.NATIVE_TRANSITION_END, screen_index=0, auxiliary=1, timestamp_ns=300)
        sink.record(E.NATIVE_TRANSITION_OUTCOME, screen_index=0, auxiliary=1,
                    revision=0 if defect == "cut" else 1, timestamp_ns=300)
    sink.close()
    if defect == "unclean":
        path.with_name(path.name + ".health.json").unlink()
    if defect is None:
        assert _native_draw_proof(path)["native_presented_cycles"] == 2
    else:
        with pytest.raises(ValueError):
            _native_draw_proof(path)


@pytest.mark.parametrize('refusal', ['frozen', 'payload', 'music player'])
def test_failed_frozen_probe_prevents_product_archive(tmp_path, monkeypatch, refusal):
    from tools import github_remote_build, linux_build, linux_product_proof

    output = tmp_path / "output"
    artifact = tmp_path / "native_artifact"
    payload = artifact / "release/linux/native_module"
    (payload / "shaders").mkdir(parents=True)
    (payload / "_srpss_native_core.abi3.so").write_bytes(b"module")
    # The manifest lists the module, as every admitted one does (the packager ships what it lists).
    (artifact / "remote_build_manifest.json").write_text(
        '{"files": {"release/linux/native_module/_srpss_native_core.abi3.so": {"bytes": 6, "sha256": "x"}}}')
    monkeypatch.setattr(linux_build, "_app_version", lambda: "0.0.0")
    monkeypatch.setattr(linux_build, "nuitka_arguments", lambda *args: ["fake-compile"])
    monkeypatch.setattr(linux_build, "_write_payload_extras", lambda *args: None)
    monkeypatch.setattr(linux_build, "bundle_bzip_runtime", lambda *args: {})
    monkeypatch.setattr(linux_build, "write_product_notices", lambda *args: None)
    def payload_check(*args):
        if refusal == 'payload':
            raise ValueError('payload refusal')
    monkeypatch.setattr(linux_build, "assert_payload_contract", payload_check)
    monkeypatch.setattr(github_remote_build, "admit_build", lambda *args: {})
    monkeypatch.setattr(linux_build, "app_sound_payload", lambda *args: None)
    monkeypatch.setattr(linux_build, "stage_app_sound", lambda *args: None)

    def compile_stub(*args, **kwargs):
        dist = output / "build/dashboard/main_dashboard.dist"
        dist.mkdir(parents=True, exist_ok=True)
        (dist / "srpss-dashboard").touch()
        planted = '<module name="smp.audio.loader"/>' if refusal == 'music player' else ''
        (output / "build/dashboard/nuitka-report.xml").write_text(f"<report>{planted}</report>", encoding="utf-8")

    monkeypatch.setattr(linux_build.subprocess, "run", compile_stub)
    monkeypatch.setattr(linux_product_proof, "run_probe",
                        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("frozen refusal")))
    # Evidence of its own: in a fresh worktree the first use of the real one runs a command, which is a stand-in here.
    with artifact_paths.use_root(tmp_path / "artifacts"), \
            pytest.raises(ValueError, match=refusal if refusal == 'music player' else f"{refusal} refusal"):
        linux_build.build(output, 1, False, native_artifact=artifact, native_run_receipt=tmp_path / "run.json")
    assert not list(output.glob("*.tar.gz"))
