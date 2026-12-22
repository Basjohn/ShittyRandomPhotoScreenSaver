from __future__ import annotations

import inspect
import json
import queue
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools import build_runner


def _make_helper_inputs(root: Path, mode: str) -> None:
    paths = [
        root / "helpers" / "reddit_helper_worker.py",
        root / "core" / "constants" / "timing.py",
        root / "core" / "logging" / "logger.py",
        root / "core" / "dashboard.py",
        root / "core" / "windows" / "browser_window_routing.py",
        root / "core" / "windows" / "reddit_helper_runtime.py",
        root / "build_deps" / "requirements_helper.txt",
        root / "tools" / "build_layout.ps1",
        root / "versioning.py",
        root / "SRPSS.ico",
        root
        / "scripts"
        / ("venv" if mode == "venv" else "")
        / "build_reddit_helper.ps1",
    ]
    for index, path in enumerate(paths):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"fixture-{index}", encoding="utf-8")


def test_job_modes_share_canonical_installers_but_select_distinct_workers(tmp_path):
    normal = build_runner.jobs_for_mode("normal", tmp_path)
    venv = build_runner.jobs_for_mode("venv", tmp_path)

    assert normal[0].script == tmp_path / "scripts" / "build_nuitka.ps1"
    assert venv[0].script == tmp_path / "scripts" / "venv" / "build_nuitka.ps1"


    assert normal[2].script == tmp_path / "scripts" / "build_reddit_helper.ps1"
    assert venv[2].script == tmp_path / "scripts" / "venv" / "build_reddit_helper.ps1"
    assert normal[3].script == venv[3].script == tmp_path / "scripts" / "SRPSS_Screensaver_Installer.iss"
    assert normal[4].script == venv[4].script == tmp_path / "scripts" / "SRPSS_Dashboard_Installer.iss"
    # No separate diagnostic job: the Screensaver compile also publishes SRPSS_Screensaver_Diagnostic.scr.
    assert not {"diagnostic", "diagnostic_installer"} & {job.key for job in normal}
    for jobs in (normal, venv):
        assert jobs[0].companion_artifacts == (tmp_path / "release" / "diagnostic" / "SRPSS_Screensaver_Diagnostic.scr",)
        assert all(job.default_selected for job in jobs)
    assert [job.output_dir for job in normal] == [
        tmp_path / "release" / "screensaver",
        tmp_path / "release" / "dashboard",
        tmp_path / "release" / "reddit_helper",
        tmp_path / "release" / "installers",
        tmp_path / "release" / "installers",
    ]


@pytest.mark.parametrize("mode", ["normal", "venv", "github"])
def test_job_groups_retain_every_original_job_and_separate_optional_linux(mode, tmp_path):
    jobs = build_runner.jobs_for_mode(mode, tmp_path)
    groups = build_runner.grouped_jobs(jobs)
    flattened = [job for _label, members in groups for job in members]
    assert len(flattened) == len(jobs)
    assert {id(job) for job in flattened} == {id(job) for job in jobs}
    if mode != "github":
        assert "Linux builds on GitHub" not in dict(groups)      # the Linux Dashboard is the github tab's own job
        return
    linux = dict(groups)["Linux builds on GitHub"]
    assert all(job.key.startswith("linux_") or job.key.endswith("_linux") for job in linux)
    if any(job.key == "native_module_linux" for job in linux):
        assert linux[0].key == "native_module_linux"


def test_linux_dashboard_job_runs_the_github_runner_script_and_needs_gh(tmp_path, monkeypatch):
    for mode in ("normal", "venv"):
        assert "linux_screensaver" not in {job.key for job in build_runner.jobs_for_mode(mode, tmp_path)}   # never built
    linux = next(job for job in build_runner.jobs_for_mode("github", tmp_path) if job.key == "linux_dashboard")
    assert linux.default_selected is True and linux.kind == "powershell"
    assert linux.script == tmp_path / "scripts" / "linux" / "build_from_windows.ps1"
    assert linux.expected_artifact.name == f"SRPSS-{build_runner.APP_VERSION}-linux-dashboard-x86_64.tar.gz"
    real_which = build_runner.shutil.which
    monkeypatch.setattr(build_runner.shutil, "which", lambda name: None if name == "gh" else real_which(name))
    result = build_runner.run_preflight("github")
    assert "linux_dashboard" in result.unavailable_jobs
    assert any("GitHub CLI" in text for text in (*result.warnings, *result.errors))


def test_preferences_round_trip_and_corrupt_fallback(tmp_path):
    target = tmp_path / "preferences.json"
    expected = build_runner.Preferences(auto_close=False, mode="normal")

    assert build_runner.save_preferences(expected, target) is True
    assert build_runner.load_preferences(target) == expected

    target.write_text("{broken", encoding="utf-8")
    assert build_runner.load_preferences(target) == build_runner.Preferences()



def test_helper_fingerprint_dechecks_only_after_matching_successful_build(tmp_path):
    _make_helper_inputs(tmp_path, "venv")
    artifact = (
        tmp_path
        / "release"
        / "reddit_helper"
        / "SRPSS_RedditHelper.exe"
    )
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"packaged-helper")
    state_path = tmp_path / "runner_state" / "reddit_helper_build_state.json"

    first = build_runner.helper_build_status("venv", tmp_path, state_path=state_path)
    assert first.needs_rebuild is True
    assert "fingerprint" in first.reason.lower()

    assert build_runner.record_helper_build(
        "venv",
        first.fingerprint,
        artifact=artifact,
        state_path=state_path,
    )
    unchanged = build_runner.helper_build_status("venv", tmp_path, state_path=state_path)
    assert unchanged.needs_rebuild is False
    assert "unchanged" in unchanged.reason.lower()

    runtime_file = artifact.parent / "_internal" / "runtime.dll"
    runtime_file.parent.mkdir()
    runtime_file.write_bytes(b"unexpected-payload-change")
    damaged = build_runner.helper_build_status("venv", tmp_path, state_path=state_path)
    assert damaged.needs_rebuild is True
    assert "payload changed" in damaged.reason.lower()

    worker = tmp_path / "helpers" / "reddit_helper_worker.py"
    worker.write_text("fixture-changed", encoding="utf-8")
    changed = build_runner.helper_build_status("venv", tmp_path, state_path=state_path)
    assert changed.needs_rebuild is True
    assert "changed" in changed.reason.lower()


def test_helper_fingerprint_is_environment_specific(tmp_path):
    _make_helper_inputs(tmp_path, "normal")
    _make_helper_inputs(tmp_path, "venv")

    normal, _ = build_runner.helper_fingerprint("normal", tmp_path)
    venv, _ = build_runner.helper_fingerprint("venv", tmp_path)

    assert normal != venv


def test_run_job_writes_one_clickable_runner_log(monkeypatch, tmp_path):
    script = tmp_path / "scripts" / "build.ps1"
    script.parent.mkdir()
    script.write_text("Write-Host ok", encoding="utf-8")
    output_dir = tmp_path / "release"
    job = build_runner.Job(
        "fixture",
        "Fixture Build",
        "powershell",
        script,
        output_dir,
        output_dir / "artifact.exe",
    )

    def fake_run(command, **kwargs):
        kwargs["stdout"].write(b"fixture output\n")
        job.expected_artifact.parent.mkdir(parents=True, exist_ok=True)
        job.expected_artifact.write_bytes(b"artifact")
        return SimpleNamespace(returncode=0, wait=lambda: 0)

    owner = SimpleNamespace(
        start=lambda command, **kwargs: fake_run(command, **kwargs),
        retire=lambda process: False,
    )
    monkeypatch.setattr(build_runner, "_windows_subprocess_kwargs", lambda: {})
    preflight = build_runner.PreflightResult(pwsh=Path("pwsh.exe"))

    result = build_runner.run_job(job, preflight, tmp_path / "logs", process_owner=owner)

    assert result.returncode == 0
    assert result.log_path.is_file()
    text = result.log_path.read_text(encoding="utf-8")
    assert "Fixture Build" in text
    assert "fixture output" in text
    assert "Process exit code: 0" in text
    assert "Runner exit code: 0" in text


def test_run_job_rejects_zero_exit_without_expected_artifact(monkeypatch, tmp_path):
    script = tmp_path / "scripts" / "build.ps1"
    script.parent.mkdir()
    script.write_text("Write-Host ok", encoding="utf-8")
    output_dir = tmp_path / "release" / "fixture"
    job = build_runner.Job(
        "fixture",
        "Fixture Build",
        "powershell",
        script,
        output_dir,
        output_dir / "missing.exe",
    )

    def fake_run(command, **kwargs):
        kwargs["stdout"].write(b"fixture output\n")
        return SimpleNamespace(returncode=0, wait=lambda: 0)

    owner = SimpleNamespace(
        start=lambda command, **kwargs: fake_run(command, **kwargs),
        retire=lambda process: False,
    )
    monkeypatch.setattr(build_runner, "_windows_subprocess_kwargs", lambda: {})
    preflight = build_runner.PreflightResult(pwsh=Path("pwsh.exe"))

    result = build_runner.run_job(job, preflight, tmp_path / "logs", process_owner=owner)

    assert result.returncode == 1
    assert "expected artifact is missing" in result.detail.lower()



def test_a_standard_build_without_its_diagnostic_copy_fails(tmp_path, monkeypatch):
    job = next(job for job in build_runner.jobs_for_mode("venv", tmp_path) if job.key == "screensaver")
    stale = job.companion_artifacts[0]
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"stale diagnostic from an older build")

    def compile_standard_only(*_args, **_kwargs):
        assert not stale.exists(), "the old diagnostic copy survived until the worker started"
        job.expected_artifact.parent.mkdir(parents=True, exist_ok=True)
        job.expected_artifact.write_bytes(b"fresh screensaver")
        return SimpleNamespace(wait=lambda: 0)

    owner = SimpleNamespace(start=compile_standard_only, retire=lambda _process: False)
    monkeypatch.setattr(build_runner, "_windows_subprocess_kwargs", lambda: {})
    result = build_runner.run_job(
        job, build_runner.PreflightResult(pwsh=Path("pwsh.exe")),
        tmp_path / "logs", process_owner=owner,
    )
    assert result.returncode == 1
    assert "expected artifact is missing" in result.detail.lower()


def test_parse_args_uses_only_canonical_mode_spelling() -> None:
    assert build_runner.parse_args(["--mode", "venv"]).mode == "venv"

    try:
        build_runner.parse_args(["--venv"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("retired --venv alias unexpectedly remains accepted")

@pytest.mark.parametrize("debug", [False, True])
def test_the_dpi_debug_line_is_the_debug_argument_not_an_environment_variable(monkeypatch, capsys, debug) -> None:
    """``--debug`` prints the window's DPI mode; nothing in the environment turns it on (no environment flags). The
    window itself is replaced: no Tk window is created or shown."""

    class _Root:
        tk = type("_Tcl", (), {"call": staticmethod(lambda *a: None)})()

        def withdraw(self):
            pass

        def winfo_fpixels(self, _spec):
            return 96.0

        def mainloop(self):
            pass

    monkeypatch.setattr(build_runner, "load_preferences", lambda: build_runner.Preferences())
    monkeypatch.setattr(build_runner, "enable_windows_dpi_awareness", lambda: "probe-dpi-mode")
    monkeypatch.setattr(build_runner, "set_windows_app_user_model_id", lambda: None)
    monkeypatch.setattr(build_runner.tk, "Tk", _Root)
    monkeypatch.setattr(build_runner, "BuildRunnerApp", lambda *a, **k: None)

    assert build_runner.main(["--debug"] if debug else []) == 0
    assert ("probe-dpi-mode" in capsys.readouterr().out) is debug


def test_smoke_payload_uses_only_tools_runner_owner():
    payload = build_runner.smoke_payload("venv")

    assert payload["mode"] == "venv"
    assert len(payload["jobs"]) == 5
    assert all(job["default_selected"] for job in payload["jobs"])
    assert Path(payload["jobs"][3]["script"]) == build_runner.REPO_ROOT / "scripts" / "SRPSS_Screensaver_Installer.iss"
    assert not (build_runner.REPO_ROOT / "scripts" / "build_runner.py").exists()
    assert not (build_runner.REPO_ROOT / "scripts" / "venv" / "build_runner_venv.py").exists()


def test_preflight_passes_a_complete_release_tree(
    tmp_path,
    monkeypatch,
):
    jobs = build_runner.jobs_for_mode("normal", tmp_path)
    for job in jobs:
        if not job.default_selected:
            continue
        job.script.parent.mkdir(parents=True, exist_ok=True)
        job.script.write_text("fixture", encoding="utf-8")
    for asset in (
        tmp_path / "SRPSS.ico",
        tmp_path / "ui" / "assets" / "installer" / "SRPSSWizard.png",
        tmp_path / "ui" / "resources" / "assets.qrc",
        tmp_path / "ui" / "resources" / "onboarding_assets.qrc",
        tmp_path / "resources" / "tutuogg.ogg",
        tmp_path / "resources" / "jedimodeyall.mp3",
        # Waveform floor textures became required release assets in b7e61b87.
        tmp_path / "assets" / "textures" / "waveform_floor" / "concrete_albedo.png",
        tmp_path / "assets" / "textures" / "waveform_floor" / "concrete_roughness.png",
        tmp_path / "assets" / "textures" / "waveform_floor" / "wet_surface_height.png",
        # The Visualizer Studios' shipped audio clips and shell became release assets (5 Nov).
        tmp_path / "assets" / "production" / "studio_clips" / "clips.json",
        tmp_path / "assets" / "production" / "studio_clips" / "rag_doll.srclip",
        tmp_path / "assets" / "production" / "studio_clips" / "human.srclip",
        tmp_path / "assets" / "production" / "studio_clips" / "growing_pains.srclip",
        tmp_path / "ui" / "studio" / "qml" / "StudioShell.qml",
        tmp_path / "rendering" / "quick" / "qml" / "DisplayScene.qml",
        tmp_path / "rendering" / "quick" / "qml" / "VisualizerPresentation.qml",
        tmp_path / "rendering" / "quick" / "qml" / "FriendPulsePresentation.qml",
        tmp_path / "rendering" / "quick" / "qml" / "SystemStatsPresentation.qml",
        tmp_path / "rendering" / "quick" / "qml" / "WidgetInteractionGlow.qml",
        tmp_path / "rendering" / "quick" / "qml" / "WidgetHoverEditGlyphs.qml",
        tmp_path / "rendering" / "quick" / "qml" / "shaders" / "widget_glow.frag.qsb",
        tmp_path / "rendering" / "quick" / "qml" / "MaterialSurface.qml",
        tmp_path / "rendering" / "quick" / "qml" / "shaders" / "surface_material.vert.qsb",
        tmp_path / "rendering" / "quick" / "qml" / "shaders" / "surface_material.frag.qsb",
        tmp_path / "themes" / "Default.srtheme",
        tmp_path / "themes" / "widgets" / "Default.srwtheme",
        tmp_path / "presets" / "visualizer_modes" / "bubble" / "preset_1.json",
        tmp_path / "widgets" / "spotify_visualizer" / "shaders" / "bubble.frag",
        tmp_path / "themes" / "any.srappearance",
        tmp_path / "themes" / "shipped-older-themes.txt",
        # The native modes' fragment packs became required release assets with N2.5 (b8457c3c).
        tmp_path / "widgets" / "spotify_visualizer" / "shaders" / "spectrum.frag.qsb",
        tmp_path / "build_deps" / "requirements_helper.txt",
    ):
        asset.parent.mkdir(parents=True, exist_ok=True)
        asset.write_bytes(b"fixture")
    # Pinned frozen-runtime requirements are a preflight gate. Use the verbatim
    # ``pip freeze`` spellings (dotted/underscored) to prove the check normalizes
    # names per PEP 503 rather than demanding a canonical hyphenated form.
    (tmp_path / "requirements.txt").write_text(
        "\n".join(
            (
                "PySide6==6.11.2",
                "PySide6_Addons==6.11.2",
                "PySide6_Essentials==6.11.2",
                "shiboken6==6.11.2",
                "PyOpenGL==3.1.10",
                "PyAudioWPatch==0.2.12.7",
                "sounddevice==0.5.3",
                "winrt-Windows.Media.Control==3.2.1",
                "winrt-Windows.Storage.Streams==3.2.1",
            )
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(build_runner, "_find_pwsh", lambda: Path("pwsh.exe"))
    monkeypatch.setattr(build_runner, "_find_iscc", lambda _override=None: Path("ISCC.exe"))
    monkeypatch.setattr(build_runner, "_query_iscc_version", lambda _path: (7, 1, 0))
    # This test pins job/asset preflight against a synthetic tree. The defaults
    # authority audit is a separate cross-cutting concern (it inspects the real
    # settings snapshot + Python sources and has its own focused suite), so hold
    # it neutral here rather than staging a whole derived defaults snapshot.
    monkeypatch.setattr(build_runner, "audit_defaults_authority", lambda _root: [])

    result = build_runner.run_preflight("normal", tmp_path)

    # Generated binary packs may be absent: the Foundry prerequisite creates them.
    assert not (tmp_path / "ui" / "resources" / "assets.rcc").exists()
    assert result.errors == []
    # Only optional jobs this synthetic tree does not stage (the Linux job needs gh and its own script) may be
    # unavailable; every default-selected job is ready.
    assert result.unavailable_jobs <= {job.key for job in jobs if not job.default_selected}
    assert any("both build modes" in warning for warning in result.warnings)



def test_inno_discovery_prefers_7_then_6_and_falls_back_to_path(monkeypatch, tmp_path):
    seven = tmp_path / "Inno Setup 7" / "ISCC.exe"
    six = tmp_path / "Inno Setup 6" / "ISCC.exe"
    seven.parent.mkdir(parents=True)
    six.parent.mkdir(parents=True)
    seven.write_bytes(b"fixture")
    six.write_bytes(b"fixture")

    monkeypatch.setattr(build_runner, "ISCC_CANDIDATES", (seven, six))
    monkeypatch.setattr(build_runner.shutil, "which", lambda _name: None)
    assert build_runner._find_iscc() == seven
    # The --iscc argument is the one override: it wins when it names an ISCC.exe, and nothing else overrides.
    custom = tmp_path / "Elsewhere" / "ISCC.exe"
    custom.parent.mkdir()
    custom.write_bytes(b"fixture")
    assert build_runner._find_iscc(custom) == custom
    assert build_runner._find_iscc(tmp_path / "missing" / "ISCC.exe") == seven
    assert build_runner.parse_args(["--iscc", str(custom)]).iscc == custom

    seven.unlink()
    assert build_runner._find_iscc() == six

    six.unlink()
    path_iscc = tmp_path / "path" / "ISCC.exe"
    monkeypatch.setattr(
        build_runner.shutil,
        "which",
        lambda name: str(path_iscc) if name == "ISCC.exe" else None,
    )
    assert build_runner._find_iscc() == path_iscc


def test_inno_version_parser_accepts_6_7_2_and_7_series():
    assert build_runner._parse_iscc_version_output("6.7.2") == (6, 7, 2)
    assert build_runner._parse_iscc_version_output("Inno Setup 7.1.0") == (7, 1, 0)
    assert build_runner._parse_iscc_version_output("not a version") is None


def test_preflight_blocks_unverifiable_or_old_inno(monkeypatch, tmp_path):
    monkeypatch.setattr(build_runner, "_find_pwsh", lambda: Path("pwsh.exe"))
    monkeypatch.setattr(build_runner, "_find_iscc", lambda _override=None: Path("ISCC.exe"))
    monkeypatch.setattr(build_runner, "audit_defaults_authority", lambda _root: [])
    monkeypatch.setattr(build_runner, "audit_qml_source_contract", lambda _root: [])

    # We only care about the compiler gate here; missing fixture inputs are noisy
    # but independent, so assert specifically on the Inno jobs/error.
    monkeypatch.setattr(build_runner, "_query_iscc_version", lambda _path: (6, 7, 1))
    old = build_runner.run_preflight("normal", tmp_path)
    assert "screensaver_installer" in old.unavailable_jobs
    assert "dashboard_installer" in old.unavailable_jobs
    assert any("6.7.2 or newer is required" in error for error in old.errors)

    monkeypatch.setattr(build_runner, "_query_iscc_version", lambda _path: None)
    unknown = build_runner.run_preflight("normal", tmp_path)
    assert "screensaver_installer" in unknown.unavailable_jobs
    assert any("Could not determine Inno Setup compiler version" in error for error in unknown.errors)

def test_workers_and_installers_share_the_canonical_output_layout():
    scripts = build_runner.REPO_ROOT / "scripts"
    normal_standard = (scripts / "build_nuitka.ps1").read_text(encoding="utf-8")
    venv_standard = (scripts / "venv" / "build_nuitka.ps1").read_text(encoding="utf-8")
    screensaver_installer = (scripts / "SRPSS_Screensaver_Installer.iss").read_text(encoding="utf-8")
    media_installer = (scripts / "SRPSS_Dashboard_Installer.iss").read_text(
        encoding="utf-8"
    )

    assert "-BuildWorkspace normal" in normal_standard
    assert '[string]$BuildTarget = "screensaver"' in venv_standard
    assert '("{0}\\{1}" -f $BuildWorkspace, $BuildTarget)' in venv_standard
    assert "venv\\build_nuitka.ps1" in normal_standard
    assert "--output-dir=$BuildOutputDir" in venv_standard
    assert r"OutputDir=..\release\installers" in screensaver_installer
    assert r"release\screensaver\SRPSS_Screensaver.scr" in screensaver_installer
    assert r"release\reddit_helper\*" in screensaver_installer
    assert r"OutputDir=..\release\installers" in media_installer
    assert r"release\dashboard\*" in media_installer
    # The Screensaver worker publishes its own binary as the diagnostic file, never a second compile.
    assert not (scripts / "venv" / "build_nuitka_diagnostic.ps1").exists()
    assert '[string]$DiagnosticArtifactName = "SRPSS_Screensaver_Diagnostic"' in venv_standard
    assert "-TargetPath $DiagnosticDir" in venv_standard
    assert "Copy-Item -LiteralPath $primaryArtifact.FullName" in venv_standard

    for mode in ("normal", "venv"):
        jobs = {
            job.key: job
            for job in build_runner.jobs_for_mode(mode)
        }
        for key in ("screensaver", "dashboard", "reddit_helper"):
            job = jobs[key]
            worker = job.script.read_text(encoding="utf-8")
            if mode == "normal":
                assert "-BuildWorkspace normal" in worker
                assert "& $worker" in worker
            else:
                assert "$BuildExit = $LASTEXITCODE" in worker
                assert "if ($BuildExit -ne 0)" in worker


def test_visualizer_shader_validation_tracks_source_assets_without_retired_blob():
    scripts = build_runner.REPO_ROOT / "scripts" / "venv"
    onefile = (scripts / "build_nuitka.ps1").read_text(encoding="utf-8")
    onedir = (scripts / "build_nuitka_dashboard_onedir.ps1").read_text(encoding="utf-8")
    shared = (build_runner.REPO_ROOT / "tools" / "build_layout.ps1").read_text(
        encoding="utf-8"
    )

    assert "Assert-SRPSSOnefileVisualizerShaderContract" in onefile
    assert "Assert-SRPSSOnedirVisualizerShaders" in onedir
    assert "Get-SRPSSVisualizerShaderNames" in shared
    assert "blob.frag" not in onefile
    assert "blob.frag" not in onedir
    assert "blob.frag" not in shared


def test_helper_state_record_is_bounded_metadata(tmp_path):
    artifact = tmp_path / "helper.exe"
    artifact.write_bytes(b"binary")
    state = tmp_path / "state.json"

    assert build_runner.record_helper_build(
        "normal",
        "a" * 64,
        artifact=artifact,
        state_path=state,
    )
    payload = json.loads(state.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 2
    assert payload["mode"] == "normal"
    assert payload["artifact_size"] == 6
    assert payload["bundle_file_count"] == 1
    assert payload["bundle_size"] == 6
    assert state.stat().st_size < 4096


def test_linux_cleanup_preserves_native_inputs_and_peer_products(tmp_path):
    jobs = {job.key: job for job in build_runner.jobs_for_mode("github", tmp_path)}
    job = jobs["linux_dashboard"]
    peer = SimpleNamespace(expected_artifact=job.output_dir / "SRPSS-0-linux-peer-x86_64.tar.gz")
    job.output_dir.mkdir(parents=True, exist_ok=True)
    manifest = job.output_dir / "native_module" / "remote_build_manifest.json"
    manifest.parent.mkdir(parents=True)
    native_identity = b'{"github_run_id": "46872168542"}'
    manifest.write_bytes(native_identity)
    peer.expected_artifact.write_bytes(b"accepted peer archive")
    job.expected_artifact.write_bytes(b"stale selected profile")
    unpacked = job.output_dir / "previously_unpacked_product"
    unpacked.mkdir()
    (unpacked / "sentinel").write_bytes(b"not owned by this dispatch")

    build_runner._clear_previous_product_output(job)

    assert not job.expected_artifact.exists()
    assert manifest.read_bytes() == native_identity
    assert build_runner._linux_native_run_id(tmp_path) == "46872168542"
    assert peer.expected_artifact.read_bytes() == b"accepted peer archive"
    assert (unpacked / "sentinel").read_bytes() == b"not owned by this dispatch"


def test_run_job_clears_previous_product_output_before_expensive_worker(monkeypatch, tmp_path):
    script = tmp_path / "scripts" / "build.ps1"
    script.parent.mkdir()
    script.write_text("Write-Host ok", encoding="utf-8")
    output_dir = tmp_path / "release" / "diagnostic"
    output_dir.mkdir(parents=True)
    stale = output_dir / "SRPSS_Screensaver_Diagnostic.scr"
    stale.write_bytes(b"stale locked-candidate")
    job = build_runner.Job(
        "diagnostic",
        "Diagnostic Runtime",
        "powershell",
        script,
        output_dir,
        output_dir / "SRPSS_Screensaver_Diagnostic.scr",
    )

    def fake_run(command, **kwargs):
        assert not stale.exists(), "stale published artifact survived until worker launch"
        job.expected_artifact.parent.mkdir(parents=True, exist_ok=True)
        job.expected_artifact.write_bytes(b"fresh")
        return SimpleNamespace(returncode=0, wait=lambda: 0)

    owner = SimpleNamespace(
        start=lambda command, **kwargs: fake_run(command, **kwargs),
        retire=lambda process: False,
    )
    monkeypatch.setattr(build_runner, "_windows_subprocess_kwargs", lambda: {})

    result = build_runner.run_job(
        job,
        build_runner.PreflightResult(pwsh=Path("pwsh.exe")),
        tmp_path / "logs",
        process_owner=owner,
    )

    assert result.returncode == 0
    assert job.expected_artifact.read_bytes() == b"fresh"


def test_run_job_reports_locked_previous_payload_before_worker_launch(monkeypatch, tmp_path):
    script = tmp_path / "scripts" / "build.ps1"
    script.parent.mkdir()
    script.write_text("Write-Host should-not-run", encoding="utf-8")
    output_dir = tmp_path / "release" / "diagnostic"
    output_dir.mkdir(parents=True)
    job = build_runner.Job(
        "diagnostic",
        "Diagnostic Runtime",
        "powershell",
        script,
        output_dir,
        output_dir / "SRPSS_Screensaver_Diagnostic.scr",
    )

    monkeypatch.setattr(
        build_runner,
        "_clear_previous_product_output",
        lambda _job: (_ for _ in ()).throw(PermissionError("fixture lock")),
    )
    owner = SimpleNamespace(
        start=lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("worker started")),
        retire=lambda _process: False,
    )

    result = build_runner.run_job(
        job,
        build_runner.PreflightResult(pwsh=Path("pwsh.exe")),
        tmp_path / "logs",
        process_owner=owner,
    )

    assert result.returncode == 1
    assert "previous published payload" in result.detail.lower()
    assert "fixture lock" in result.detail.lower()
    assert result.log_path.is_file()
    assert "Build not started" in result.log_path.read_text(encoding="utf-8")


class _Shown:
    """A Tk widget as the window uses one: its options, its ttk state and its variable."""

    def __init__(self, **options) -> None:
        self.options, self.disabled, self.value = options, False, None

    def configure(self, **options) -> None:
        self.options.update(options)

    def cget(self, name):
        return self.options.get(name, "")

    def state(self, change=None):
        if change is None:
            return ("disabled",) if self.disabled else ()
        self.disabled = change == ["disabled"]

    def set(self, value) -> None:
        self.value = value


def _preflight_window(monkeypatch):
    """The window's pre-flight parts without a window; a check answers when ``answer`` is called."""
    window = build_runner.BuildRunnerApp.__new__(build_runner.BuildRunnerApp)
    window._running, window._iscc_override, window._events = False, None, queue.Queue()
    window._preflight, window._unavailable_jobs = build_runner.PreflightResult(), set()
    window._mode_var = SimpleNamespace(get=lambda: "github")
    for name in ("_start_button", "_preflight_button", "_preflight_label", "_preflight_detail", "_footer_status"):
        setattr(window, name, _Shown(text="Ready."))
    window._jobs = tuple(SimpleNamespace(key=key) for key in ("screensaver", "native_module"))
    window._job_widgets = {job.key: SimpleNamespace(checkbox=_Shown(), variable=_Shown(), status=_Shown(text="Pending"),
                                                    selected_by_default=True) for job in window._jobs}
    checks = []
    monkeypatch.setattr(build_runner.threading, "Thread",
                        lambda target, args, daemon: SimpleNamespace(start=lambda: checks.append((target, args))))

    def answer(result) -> None:
        def run(_mode, **_options):
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(build_runner, "run_preflight", run)
        target, args = checks.pop()
        target(*args)
        window._dispatch_event(window._events.get_nowait())

    return window, checks, answer


def test_run_preflight_checks_again_without_touching_the_ticked_rows(monkeypatch):
    """A push after the check left Start refusing every build until the tab was switched (16 Dec)."""
    window, checks, answer = _preflight_window(monkeypatch)
    rows = window._job_widgets
    rows["screensaver"].variable.set(False)                                     # unticked by hand
    window._on_run_preflight()
    assert window._start_button.disabled and window._preflight_button.disabled  # nothing starts on the old answer
    fresh = build_runner.PreflightResult(notes=["GitHub builds origin/main @ new"], remote_commit="new")
    answer(fresh)
    assert window._preflight is fresh and not window._start_button.disabled and not window._preflight_button.disabled
    assert rows["screensaver"].variable.value is False and rows["screensaver"].status.cget("text") == "Pending"
    window._running = True
    window._on_run_preflight()
    assert checks == []                                                         # never under a running build


def test_a_row_the_preflight_greyed_returns_once_its_cause_is_gone(monkeypatch):
    window, _checks, answer = _preflight_window(monkeypatch)
    row = window._job_widgets["native_module"]
    window._on_run_preflight()
    answer(build_runner.PreflightResult(errors=["not signed in"], unavailable_jobs={"native_module"}))
    assert row.checkbox.disabled and row.variable.value is False and row.status.cget("text") == "Unavailable"
    assert window._start_button.disabled and "not signed in" in window._footer_status.cget("text")
    window._on_run_preflight()
    answer(build_runner.PreflightResult())
    assert not row.checkbox.disabled and row.variable.value is True and row.status.cget("text") == "Pending"
    assert not window._start_button.disabled and "disabled" not in window._footer_status.cget("text")


def test_a_preflight_that_fails_says_so_and_can_be_run_again(monkeypatch):
    window, _checks, answer = _preflight_window(monkeypatch)
    window._on_run_preflight()
    answer(OSError("network down"))
    assert window._start_button.disabled and "network down" in window._footer_status.cget("text")
    assert not window._preflight_button.disabled
