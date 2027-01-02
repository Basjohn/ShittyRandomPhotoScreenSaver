from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
LAYOUT_SCRIPT = REPO_ROOT / "tools" / "build_layout.ps1"


def test_waveform_floor_maps_are_required_and_packaged_by_both_product_workers():
    for script in ('build_nuitka.ps1','build_nuitka_dashboard_onedir.ps1'):
        source=(REPO_ROOT/'scripts'/'venv'/script).read_text(encoding='utf-8')
        assert '--include-data-dir=assets/textures/waveform_floor=assets/textures/waveform_floor' in source
    layout=LAYOUT_SCRIPT.read_text(encoding='utf-8')
    preflight=(REPO_ROOT/'tools'/'build_runner.py').read_text(encoding='utf-8')
    for name in ('concrete_albedo.png','concrete_roughness.png','wet_surface_height.png'):
        assert (REPO_ROOT/'assets'/'textures'/'waveform_floor'/name).is_file()
        assert layout.count('assets\\textures\\waveform_floor\\'+name)==2
        assert name in preflight


def _run_layout_command(command: str, **paths: Path) -> subprocess.CompletedProcess[str]:
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("PowerShell 7 is not available")

    env = os.environ.copy()
    env["SRPSS_LAYOUT_SCRIPT"] = str(LAYOUT_SCRIPT)
    for name, path in paths.items():
        env[f"SRPSS_{name.upper()}"] = str(path)
    return subprocess.run(
        [pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
        check=False,
        env=env,
        text=True,
    )


def test_friend_pulse_and_system_stats_assets_are_in_the_product_contract() -> None:
    contract = LAYOUT_SCRIPT.read_text(encoding="utf-8")

    assert "rendering\\quick\\qml\\FriendPulsePresentation.qml" in contract
    assert "rendering\\quick\\qml\\SystemStatsPresentation.qml" in contract
    assert "ui\\resources\\assets.qrc" in contract
    assert "ui\\resources\\onboarding_assets.qrc" in contract
    assert "--include-data-files=ui/resources/assets.rcc=ui/resources/assets.rcc" in contract
    assert "--include-data-files=ui/resources/onboarding_assets.rcc=ui/resources/onboarding_assets.rcc" in contract
    assert "--include-module=ui.resources.assets_rc" not in contract
    assert "--include-module=ui.resources.onboarding_assets_rc" not in contract
    assert "--include-data-dir=images=images" not in contract


def test_build_runner_preflight_checks_friend_pulse_and_system_stats_assets() -> None:
    contract = (REPO_ROOT / "tools" / "build_runner.py").read_text(encoding="utf-8")

    assert '"rendering" / "quick" / "qml" / "FriendPulsePresentation.qml"' in contract
    assert '"rendering" / "quick" / "qml" / "SystemStatsPresentation.qml"' in contract
    assert '"ui" / "resources" / "assets.qrc"' in contract
    assert '"ui" / "resources" / "onboarding_assets.qrc"' in contract


def test_every_product_worker_generates_and_retains_the_two_binary_qrc_packs() -> None:
    scripts = (
        REPO_ROOT / "scripts" / "venv" / "build_nuitka.ps1",
        REPO_ROOT / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1",
    )
    for script in scripts:
        worker = script.read_text(encoding="utf-8")
        assert "Invoke-SRPSSQrcRegeneration" in worker
        assert "--include-data-dir=images=images" not in worker
        assert "--include-data-files=ui/resources/assets.rcc=ui/resources/assets.rcc" in worker
        assert "--include-data-files=ui/resources/onboarding_assets.rcc=ui/resources/onboarding_assets.rcc" in worker
        assert "--include-module=ui.resources.assets_rc" not in worker
        assert "--include-module=ui.resources.onboarding_assets_rc" not in worker


def test_every_product_worker_emits_nuitka_and_footprint_reports_without_dropping_qrc() -> None:
    scripts = (
        REPO_ROOT / "scripts" / "venv" / "build_nuitka.ps1",
        REPO_ROOT / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1",
    )
    for script in scripts:
        worker = script.read_text(encoding="utf-8")
        assert "--report=$NuitkaReportFile" in worker
        assert "Write-SRPSSBuildFootprintReport" in worker
        assert "--include-data-files=ui/resources/onboarding_assets.rcc=ui/resources/onboarding_assets.rcc" in worker
        assert "--include-module=ui.resources.assets_rc" not in worker
        assert "--include-module=ui.resources.onboarding_assets_rc" not in worker

    shared = LAYOUT_SCRIPT.read_text(encoding="utf-8")
    assert "function Write-SRPSSBuildFootprintReport" in shared
    assert "function Get-SRPSSQrcSourceMetrics" in shared
    assert "generated_pack_bytes" in shared


def test_build_footprint_report_records_current_payload_and_qrc_source_reference(tmp_path):
    repo = tmp_path / "repo"
    resources = repo / "ui" / "resources"
    assets = repo / "ui" / "assets"
    resources.mkdir(parents=True)
    assets.mkdir(parents=True)

    ordinary = assets / "ordinary.bin"
    onboarding = assets / "onboarding.bin"
    ordinary.write_bytes(b"ordinary-source")
    onboarding.write_bytes(b"onboarding-source-bytes")
    (resources / "assets.qrc").write_text(
        '<RCC><qresource prefix="/srpss"><file>../assets/ordinary.bin</file></qresource></RCC>',
        encoding="utf-8",
    )
    (resources / "onboarding_assets.qrc").write_text(
        '<RCC><qresource prefix="/srpss/onboarding"><file>../assets/onboarding.bin</file></qresource></RCC>',
        encoding="utf-8",
    )
    (resources / "assets.rcc").write_bytes(b"x" * 47)
    (resources / "onboarding_assets.rcc").write_bytes(b"y" * 113)

    published = repo / "release" / "fixture"
    internal = published / "_internal"
    internal.mkdir(parents=True)
    artifact = published / "fixture.exe"
    artifact.write_bytes(b"artifact-bytes")
    (internal / "runtime.dll").write_bytes(b"r" * 31)
    nuitka_report = repo / "logs" / "fixture_report.xml"
    nuitka_report.parent.mkdir()
    nuitka_report.write_text("<nuitka-compilation-report />", encoding="utf-8")
    footprint = repo / "logs" / "fixture_footprint.json"

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Write-SRPSSBuildFootprintReport `
    -RepoRoot $env:SRPSS_REPO `
    -ProductName 'fixture' `
    -PublishedRoot $env:SRPSS_PUBLISHED `
    -PrimaryArtifact $env:SRPSS_ARTIFACT `
    -NuitkaReportPath $env:SRPSS_NUITKA_REPORT `
    -OutputPath $env:SRPSS_FOOTPRINT | Out-Null
""",
        repo=repo,
        published=published,
        artifact=artifact,
        nuitka_report=nuitka_report,
        footprint=footprint,
    )

    assert result.returncode == 0, result.stderr + result.stdout
    payload = __import__("json").loads(footprint.read_text(encoding="utf-8-sig"))
    assert payload["schema_version"] == 2
    assert payload["product"] == "fixture"
    assert payload["primary_artifact"]["bytes"] == len(b"artifact-bytes")
    assert payload["published_payload"]["file_count"] == 2
    qrc = {row["qrc"]: row for row in payload["qrc_source_reference"]}
    assert qrc[r"ui\resources\assets.qrc"]["source_bytes"] == len(b"ordinary-source")
    assert qrc[r"ui\resources\assets.qrc"]["generated_pack_bytes"] == 47
    assert qrc[r"ui\resources\onboarding_assets.qrc"]["source_bytes"] == len(b"onboarding-source-bytes")
    assert qrc[r"ui\resources\onboarding_assets.qrc"]["generated_pack_bytes"] == 113
    assert any("current build and current package contents only" in note for note in payload["notes"])


def test_publish_replaces_only_the_canonical_product_directory(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "artifact.exe").write_bytes(b"new")
    (source / "runtime.dll").write_bytes(b"runtime")

    release_root = tmp_path / "release"
    target = release_root / "screensaver"
    target.mkdir(parents=True)
    (target / "obsolete.exe").write_bytes(b"old")
    sibling = release_root / "installers"
    sibling.mkdir()
    (sibling / "keep.exe").write_bytes(b"keep")

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Publish-SRPSSDirectory `
    -SourcePath $env:SRPSS_SOURCE `
    -TargetPath $env:SRPSS_TARGET `
    -ReleaseRoot $env:SRPSS_RELEASE_ROOT `
    -RequiredRelativePaths @('artifact.exe') | Out-Null
""",
        source=source,
        target=target,
        release_root=release_root,
    )

    assert result.returncode == 0, result.stderr
    assert (target / "artifact.exe").read_bytes() == b"new"
    assert (target / "runtime.dll").read_bytes() == b"runtime"
    assert not (target / "obsolete.exe").exists()
    assert (sibling / "keep.exe").read_bytes() == b"keep"


def test_publish_rejects_a_target_outside_release(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "artifact.exe").write_bytes(b"new")
    release_root = tmp_path / "release"
    outside = tmp_path / "outside"

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Publish-SRPSSDirectory `
    -SourcePath $env:SRPSS_SOURCE `
    -TargetPath $env:SRPSS_TARGET `
    -ReleaseRoot $env:SRPSS_RELEASE_ROOT `
    -RequiredRelativePaths @('artifact.exe') | Out-Null
""",
        source=source,
        target=outside,
        release_root=release_root,
    )

    assert result.returncode != 0
    assert "outside" in (result.stderr + result.stdout).lower()
    assert not outside.exists()


def test_build_scratch_reset_removes_stale_output_and_prunes_empty_parents(tmp_path):
    build_root = tmp_path / "build"
    product = build_root / "venv" / "reddit_helper"
    product.mkdir(parents=True)
    (product / "stale.exe").write_bytes(b"stale")

    reset = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Reset-SRPSSBuildDirectory `
    -Path $env:SRPSS_TARGET `
    -BuildRoot $env:SRPSS_BUILD_ROOT | Out-Null
""",
        target=product,
        build_root=build_root,
    )

    assert reset.returncode == 0, reset.stderr
    assert product.is_dir()
    assert not (product / "stale.exe").exists()
    (product / "current.exe").write_bytes(b"current")

    cleanup = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Remove-SRPSSBuildDirectory `
    -Path $env:SRPSS_TARGET `
    -BuildRoot $env:SRPSS_BUILD_ROOT
""",
        target=product,
        build_root=build_root,
    )

    assert cleanup.returncode == 0, cleanup.stderr
    assert not build_root.exists()


def test_shader_contract_is_derived_from_live_source_assets(tmp_path):
    repo_root = tmp_path / "repo"
    shader_source = repo_root / "widgets" / "spotify_visualizer" / "shaders"
    shader_source.mkdir(parents=True)
    (shader_source / "spectrum.frag").write_text("spectrum", encoding="utf-8")
    (shader_source / "bubble.frag").write_text("bubble", encoding="utf-8")

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
@(Get-SRPSSVisualizerShaderNames -RepoRoot $env:SRPSS_REPO_ROOT) -join ','
""",
        repo_root=repo_root,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "bubble.frag,spectrum.frag"
    assert "blob.frag" not in result.stdout


def test_onedir_shader_contract_rejects_a_missing_live_shader(tmp_path):
    repo_root = tmp_path / "repo"
    shader_source = repo_root / "widgets" / "spotify_visualizer" / "shaders"
    shader_source.mkdir(parents=True)
    (shader_source / "spectrum.frag").write_text("spectrum", encoding="utf-8")
    (shader_source / "bubble.frag").write_text("bubble", encoding="utf-8")

    dist_root = tmp_path / "dist"
    shader_dist = dist_root / "widgets" / "spotify_visualizer" / "shaders"
    shader_dist.mkdir(parents=True)
    (shader_dist / "spectrum.frag").write_text("spectrum", encoding="utf-8")

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Assert-SRPSSOnedirVisualizerShaders `
    -RepoRoot $env:SRPSS_REPO_ROOT `
    -DistributionRoot $env:SRPSS_DIST_ROOT | Out-Null
""",
        repo_root=repo_root,
        dist_root=dist_root,
    )

    assert result.returncode != 0
    assert "bubble.frag" in (result.stdout + result.stderr)


@pytest.mark.parametrize("pack_shipped", (False, True))
def test_onedir_shader_contract_requires_the_baked_fragment_packs(tmp_path, pack_shipped):
    # Audit 14 Nov, L7: the native core loads <mode>.frag.qsb at run time, so a pack beside its source must ship too.
    # Control (pack_shipped): the same payload with the pack passes.
    repo_root = tmp_path / "repo"
    shader_source = repo_root / "widgets" / "spotify_visualizer" / "shaders"
    shader_source.mkdir(parents=True)
    (shader_source / "spectrum.frag").write_text("spectrum", encoding="utf-8")
    (shader_source / "spectrum.frag.qsb").write_bytes(b"pack")

    dist_root = tmp_path / "dist"
    shader_dist = dist_root / "widgets" / "spotify_visualizer" / "shaders"
    shader_dist.mkdir(parents=True)
    (shader_dist / "spectrum.frag").write_text("spectrum", encoding="utf-8")
    if pack_shipped:
        (shader_dist / "spectrum.frag.qsb").write_bytes(b"pack")

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Assert-SRPSSOnedirVisualizerShaders `
    -RepoRoot $env:SRPSS_REPO_ROOT `
    -DistributionRoot $env:SRPSS_DIST_ROOT | Out-Null
""",
        repo_root=repo_root,
        dist_root=dist_root,
    )

    if pack_shipped:
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode != 0
        assert "spectrum.frag.qsb" in (result.stdout + result.stderr)


def test_onefile_shader_contract_requires_embedded_data_declaration(tmp_path):
    repo_root = tmp_path / "repo"
    shader_source = repo_root / "widgets" / "spotify_visualizer" / "shaders"
    shader_source.mkdir(parents=True)
    (shader_source / "spectrum.frag").write_text("spectrum", encoding="utf-8")

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Assert-SRPSSOnefileVisualizerShaderContract `
    -RepoRoot $env:SRPSS_REPO_ROOT `
    -NuitkaArguments @('--onefile') | Out-Null
""",
        repo_root=repo_root,
    )

    assert result.returncode != 0
    assert "does not declare" in (result.stdout + result.stderr)


def test_qml_bloat_prune_contract_is_shared_by_every_product_worker() -> None:
    shared = LAYOUT_SCRIPT.read_text(encoding="utf-8")
    assert "function Assert-SRPSSQmlExternalImportContract" in shared
    assert "function Get-SRPSSNuitkaQmlPruneArguments" in shared
    assert "'QtWebEngine'" in shared
    assert "'QtQuick/Pdf'" in shared
    assert "'QtQuick/VirtualKeyboard'" in shared
    assert "'QtQuick/Controls/Material'" in shared         # the unused Controls styles (the Studio keeps Basic)
    assert "'QtQuick3D'" in shared
    assert "--noinclude-dlls=*qpdf.dll" in shared
    assert "*Qt6WebEngine*.dll" in shared
    assert "*Qt6Pdf*.dll" in shared
    assert "*Qt6VirtualKeyboard*.dll" in shared
    assert "function Assert-SRPSSForbiddenFrozenPayloadAbsent" in shared
    assert "--nofollow-import-to=pytz" in shared
    assert "--noinclude-data-files=pytz/**" in shared
    assert "--nofollow-import-to=tzdata" in shared
    assert "--noinclude-data-files=tzdata/**" in shared
    assert "--nofollow-import-to=smp" in shared              # core/smp.py names the music player in development

    scripts = (
        REPO_ROOT / "scripts" / "venv" / "build_nuitka.ps1",
        REPO_ROOT / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1",
    )
    for script in scripts:
        worker = script.read_text(encoding="utf-8")
        assert "'Get-SRPSSNuitkaQmlPruneArguments'," in worker
        assert "$argsList += @(Get-SRPSSNuitkaQmlPruneArguments -RepoRoot $Root)" in worker


def test_qml_prune_arguments_keep_authored_qtquick_effects_and_drop_unused_families(tmp_path):
    repo_root = tmp_path / "repo"
    qml_root = repo_root / "rendering" / "quick" / "qml"
    qml_root.mkdir(parents=True)
    (qml_root / "Scene.qml").write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    (qml_root / "Shadow.qml").write_text(
        "import QtQuick\nimport QtQuick.Effects\nItem {}\n",
        encoding="utf-8",
    )

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
@(Get-SRPSSNuitkaQmlPruneArguments -RepoRoot $env:SRPSS_REPO_ROOT) -join "`n"
""",
        repo_root=repo_root,
    )

    assert result.returncode == 0, result.stderr + result.stdout
    prune = result.stdout.replace("\\", "/")
    assert "PySide6/qml/QtWebEngine/**" in prune
    assert "PySide6/qml/QtQuick/Pdf/**" in prune
    assert "PySide6/qml/QtQuick/VirtualKeyboard/**" in prune
    assert "PySide6/qml/QtQuick/Controls/Material/**" in prune
    assert "PySide6/qml/QtQuick/Controls/**" not in prune     # the Studio's Controls.Basic closure stays
    assert "*qpdf.dll" in prune
    assert "*Qt6WebEngine*.dll" in prune
    assert "*Qt6Pdf*.dll" in prune
    assert "*Qt6VirtualKeyboard*.dll" in prune
    assert "--nofollow-import-to=pytz" in prune
    assert "--noinclude-data-files=pytz/**" in prune
    assert "--nofollow-import-to=tzdata" in prune
    assert "--noinclude-data-files=tzdata/**" in prune
    assert "--nofollow-import-to=smp" in prune
    assert "--nofollow-import-to=core.music_link" in prune
    assert "PySide6/qml/QtQuick/Effects/**" not in prune
    assert "PySide6/qml/QtQuick/**" not in prune



def test_dashboard_workers_fail_if_forbidden_frozen_payload_survives() -> None:
    for relative in (
        "scripts/venv/build_nuitka_dashboard_onedir.ps1",
    ):
        worker = (REPO_ROOT / relative).read_text(encoding="utf-8")
        assert "'Assert-SRPSSForbiddenFrozenPayloadAbsent'," in worker
        assert "Assert-SRPSSForbiddenFrozenPayloadAbsent -DistributionRoot $Exe.DirectoryName" in worker
        assert "Forbidden unused frozen families (including pytz) absent from onedir payload." in worker



@pytest.mark.parametrize('relative', [
    'pytz/zoneinfo/Africa/Johannesburg',
    'PySide6/qml/QtQuick/Scene2D/plugin.dll',
    'PySide6/qml/QtQuick/Scene3D/plugin.dll',
    'PySide6/qml/QtGraphs2D/impl/plugin.dll',
    'PySide6/qml/QtQuick/Controls/Native/plugin.dll',
    'PySide6/qml/QtWayland/Compositor/plugin.dll',
    'Qt6WaylandCompositor.dll', 'Qt6QuickControls2Native.dll',
])
def test_forbidden_frozen_payload_assertion_rejects_pytz_tree(tmp_path, relative):
    dist_root = tmp_path / "dist"
    entry = dist_root / relative
    entry.parent.mkdir(parents=True)
    entry.write_bytes(b"fixture")

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Assert-SRPSSForbiddenFrozenPayloadAbsent -DistributionRoot $env:SRPSS_DIST_ROOT | Out-Null
""",
        dist_root=dist_root,
    )

    assert result.returncode != 0
    output = (result.stdout + result.stderr).casefold()
    assert relative.lower() in output.replace('\\', '/')
    assert "unused frozen payload" in output

def test_qml_import_contract_rejects_new_external_qt_family_until_packaging_is_reviewed(tmp_path):
    repo_root = tmp_path / "repo"
    qml_root = repo_root / "rendering" / "quick" / "qml"
    qml_root.mkdir(parents=True)
    (qml_root / "Scene.qml").write_text(
        "import QtQuick\nimport QtQuick.Effects\nimport QtQuick.Controls\nItem {}\n",
        encoding="utf-8",
    )

    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Assert-SRPSSQmlExternalImportContract -RepoRoot $env:SRPSS_REPO_ROOT | Out-Null
""",
        repo_root=repo_root,
    )

    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "QtQuick.Controls" in output
    assert "packaging" in output.lower()

def test_pytz_is_retired_from_requirements_and_frozen_payload_contract() -> None:
    requirements = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8").casefold()
    shared = LAYOUT_SCRIPT.read_text(encoding="utf-8").casefold()

    assert "pytz==" not in requirements
    assert "qtimezone" in requirements
    assert "'pytz'" in shared
    assert "--nofollow-import-to=pytz" in shared
    assert "--noinclude-data-files=pytz/**" in shared
    assert "--nofollow-import-to=tzdata" in shared
    assert "--noinclude-data-files=tzdata/**" in shared



def test_frozen_bloat_contract_preserves_qtquick_opengl_binding_and_rejects_unused_qt_qml_fossils() -> None:
    contract = LAYOUT_SCRIPT.read_text(encoding="utf-8")

    # PySide6.QtQuick has a binding-level dependency on PySide6.QtOpenGL. A
    # source grep is not sufficient grounds to prune it, and the Qt Windows
    # software-GL deployment DLL is likewise retained until a frozen runtime
    # probe proves that this specific package can start without it.
    assert "--nofollow-import-to=PySide6.QtOpenGL" not in contract
    assert "pyside6/qtopengl.pyd" not in contract
    assert "opengl32sw.dll" not in contract
    assert '$arguments.Add("--noinclude-dlls=$dllPattern")' in contract

    # These frameworks were measured as dependency fossils of QML namespaces
    # outside the authored QtQuick + QtQuick.Effects allowlist.
    for pattern in (
        "*Qt6Labs*.dll",
        "*Qt6QuickDialogs2*.dll",
        "*Qt6QuickLayouts.dll",
        "*Qt6QuickParticles.dll",
        "*Qt6QuickTimeline*.dll",
        "*Qt6QuickVectorImage*.dll",
        "*Qt6WebChannel*.dll",
        "*Qt6WebSockets.dll",
        "*Qt6StateMachine*.dll",
        "*Qt6QmlLocalStorage.dll",
        "*Qt6QmlXmlListModel.dll",
        "*Qt6Multimedia*.dll",
        "*avcodec*.dll",
        "*avformat*.dll",
        "*avutil*.dll",
        "*swresample*.dll",
        "*swscale*.dll",
        "*Qt6SpatialAudio.dll",
        "*Qt6OpenGLWidgets.dll",
        "*Qt6QuickTest.dll",
        "*Qt6Test.dll",
    ):
        assert pattern in contract



def test_every_runtime_worker_explicitly_keeps_pyside_qtopengl_for_qtquick() -> None:
    workers = (
        REPO_ROOT / "scripts" / "venv" / "build_nuitka.ps1",
        REPO_ROOT / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1",
    )
    for worker in workers:
        source = worker.read_text(encoding="utf-8")
        assert '"--include-module=PySide6.QtQuick"' in source
        assert '"--include-module=PySide6.QtOpenGL"' in source
        assert source.index('"--include-module=PySide6.QtQuick"') < source.index(
            '"--include-module=PySide6.QtOpenGL"'
        )


def test_every_product_worker_clears_published_payload_before_nuitka() -> None:
    scripts = (
        REPO_ROOT / "scripts" / "venv" / "build_nuitka.ps1",
        REPO_ROOT / "scripts" / "venv" / "build_nuitka_dashboard_onedir.ps1",
    )
    for script in scripts:
        worker = script.read_text(encoding="utf-8")
        clear_index = worker.index("Clear-SRPSSPublishedProductDirectory -Path $DistributionDir")
        compile_index = worker.index("Starting Nuitka")
        assert clear_index < compile_index, script
        assert "Existing published payload is locked; aborting before compilation" in worker


def test_publication_uses_bounded_retry_for_late_windows_locks() -> None:
    contract = LAYOUT_SCRIPT.read_text(encoding="utf-8")
    assert "function Remove-SRPSSPathWithRetry" in contract
    assert "AttemptCount = 4" in contract
    assert "Start-Sleep -Milliseconds" in contract
    publish = contract[contract.index("function Publish-SRPSSDirectory") :]
    assert "Remove-SRPSSPathWithRetry -Path $targetFull" in publish


def test_qml_sources_import_only_the_frozen_packaging_allowlist() -> None:
    """The build refuses QML Qt imports outside build_layout.ps1's allowlist; catch them here, not at release time.
    (Qt 6's QtQuick already provides Window/Screen attached properties and Instantiator: neither QtQuick.Window nor
    QtQml.Models is needed for them.)"""
    from tools.qml_import_contract import violations
    assert not violations(), violations()


def test_qml_import_contract_flags_a_new_namespace_and_reads_the_build_allowlist(tmp_path):
    from tools.qml_import_contract import allowed_imports, violations
    assert {"QtQuick", "QtQuick.Effects"} <= allowed_imports()
    (tmp_path / "Ok.qml").write_text("import QtQuick\nimport QtQuick.Effects\nItem {}\n", encoding="utf-8")
    assert violations(tmp_path) == []
    (tmp_path / "New.qml").write_text("import QtQuick\nimport QtQml.Models\nItem {}\n", encoding="utf-8")
    assert len(violations(tmp_path)) == 1 and violations(tmp_path)[0].endswith("QtQml.Models")


def _qml_prune_rules() -> tuple[list[str], list[str]]:
    """(pruned PySide6/qml families, pruned DLL basename patterns) from the build's own prune function."""
    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
@(Get-SRPSSNuitkaQmlPruneArguments -RepoRoot $env:SRPSS_REPO_ROOT) -join "`n"
""",
        repo_root=REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    families, dlls = [], []
    for line in result.stdout.replace("\\", "/").splitlines():
        if line.startswith("--noinclude-data-files=PySide6/qml/"):
            families.append(line.split("PySide6/qml/", 1)[1].removesuffix("/**"))
        elif line.startswith("--noinclude-dlls=") and "PySide6/qml/" not in line:
            dlls.append(line.split("=", 1)[1])
    return families, dlls


def _qml_closure_losses(families: list[str], dll_patterns: list[str]) -> list[str]:
    """What the prune rules would remove from the closure of every Qt namespace the shipped QML imports: module
    directories (through each qmldir's ``depends`` / ``import`` / ``default import`` and the module's own QML imports)
    and their plugin DLLs with the Qt6 DLLs those link (read from the import table strings)."""
    import fnmatch
    import re
    import PySide6
    from tools.qml_import_contract import qt_imports
    package = Path(PySide6.__file__).resolve().parent
    qml_dir = package / "qml"
    pending = list(qt_imports())
    seen_modules, seen_dlls, losses = set(), set(), []
    dll_queue: list[Path] = []
    while pending:
        namespace = pending.pop()
        if namespace in seen_modules:
            continue
        seen_modules.add(namespace)
        relative = namespace.replace(".", "/")
        module = qml_dir / relative
        if any(relative == family or relative.startswith(family + "/") for family in families):
            losses.append(f"QML module {namespace} is pruned")
        qmldir = module / "qmldir"
        if not qmldir.is_file():
            continue            # QtQuick itself is built into the Qt6Quick binding, not a qml/ module directory
        for line in qmldir.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] in ("depends", "import"):
                pending.append(parts[1])
            elif len(parts) >= 3 and parts[:2] == ["default", "import"]:
                pending.append(parts[2])
        for qml in module.glob("*.qml"):        # its own files: sub-directories are modules of their own
            for match in re.finditer(r"^\s*import\s+(Qt[A-Za-z0-9_.]+)", qml.read_text(encoding="utf-8"), re.M):
                pending.append(match.group(1))
        dll_queue.extend(module.glob("*.dll"))
    while dll_queue:
        dll = dll_queue.pop()
        if dll.name.lower() in seen_dlls:
            continue
        seen_dlls.add(dll.name.lower())
        if any(fnmatch.fnmatch(dll.name, pattern) for pattern in dll_patterns):
            losses.append(f"DLL {dll.name} is pruned")
        for name in set(re.findall(rb"Qt6[A-Za-z0-9]+\.dll", dll.read_bytes())):
            linked = package / name.decode()
            if linked.is_file():
                dll_queue.append(linked)
    return losses


def test_every_shipped_qml_import_survives_the_frozen_prune() -> None:
    """6 Nov: frozen builds could not open any Studio ("module QtQuick.Controls.Basic is not installed"): the prune
    removed QtQuick/Controls, Templates and Shapes, which the Studio's QML needs. Walk the closure of every Qt import
    the shipped QML (saver scene and Studio) makes and prove the build keeps all of it."""
    families, dlls = _qml_prune_rules()
    assert _qml_closure_losses(families, dlls) == []
    # Negative control: the former prune of the whole Controls family loses the Studio's modules and DLLs.
    losses = _qml_closure_losses(families + ["QtQuick/Controls", "QtQuick/Templates"],
                                 dlls + ["*Qt6QuickControls2*.dll", "*Qt6QuickTemplates2*.dll"])
    assert any("QtQuick.Controls.Basic" in loss for loss in losses)
    assert any("Qt6QuickTemplates2" in loss for loss in losses)


def test_every_pytest_session_fails_on_a_qml_import_outside_the_build_allowlist() -> None:
    # Focused runs never collect this file; the session hook makes every run catch it (31 October slipped past).
    conftest = (REPO_ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "qml_import_contract" in conftest and "def pytest_sessionfinish" in conftest


RUNTIMES = ("srpss_ngx.dll", "nvngx_dlss.dll", "amd_fidelityfx_loader_vk.dll", "amd_fidelityfx_upscaler_vk.dll")


def _native_core_arguments(tmp_path: Path, *, stale: bytes | None, readonly: bool = False, staged: bool = True,
                           listed: tuple[str, ...] = (), stage: tuple[str, ...] | None = None,
                           manifest: bool = True, stale_dlls: dict[str, bytes] | None = None):
    """A fake repo: the staged core, a manifest naming ``listed`` runtimes, of which ``stage`` (default all) exist."""
    repo = tmp_path / "repo"
    copy = repo / "rendering" / "native" / "_srpss_native_core.pyd"
    copy.parent.mkdir(parents=True)
    for name, data in (stale_dlls or {}).items():
        (copy.parent / name).write_bytes(data)
    if staged:
        folder = repo / "release" / "native_module"
        folder.mkdir(parents=True)
        (folder / "_srpss_native_core.pyd").write_bytes(b"validated staged core")
        for name in (listed if stage is None else stage):
            (folder / name).write_bytes(b"staged " + name.encode())
        if manifest:
            files = {"release/native_module/_srpss_native_core.pyd": {"sha256": "0"},
                     "release/native_module/licences/dlss/LICENSE.txt": {"sha256": "0"},
                     "release/native_module/shaders/a.qsb": {"sha256": "0"}}
            files.update({f"release/native_module/{name}": {"sha256": "0"} for name in listed})
            (folder / "remote_build_manifest.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    if stale is not None:
        copy.write_bytes(stale)
        if readonly:
            copy.chmod(0o444)
    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Get-SRPSSNativeCoreNuitkaArguments -RepoRoot $env:SRPSS_REPO
""",
        repo=repo,
    )
    return result, copy


@pytest.mark.parametrize("readonly", [False, True])
def test_a_planted_or_stale_build_tree_native_copy_is_replaced_by_the_staged_core(tmp_path, readonly):
    # Box 2: the ignored rendering/native copy is derived, refreshed on every build, never kept as a second authority.
    result, copy = _native_core_arguments(tmp_path, stale=b"stale or planted core", readonly=readonly)
    assert result.returncode == 0, result.stderr + result.stdout
    assert copy.read_bytes() == b"validated staged core"
    assert "--include-module=rendering.native._srpss_native_core" in result.stdout


def test_every_runtime_the_manifest_lists_ships_beside_the_core_and_is_included_as_data(tmp_path):
    # P5: the core loads these from its own folder; Nuitka puts the extension at rendering/native/ and data files at
    # their stated destination, so the DLLs land beside it. Only DLLs directly under the module folder count.
    result, copy = _native_core_arguments(tmp_path, stale=None, listed=RUNTIMES,
                                          stale_dlls={"gone_from_manifest.dll": b"old"})
    assert result.returncode == 0, result.stderr + result.stdout
    for name in RUNTIMES:
        assert (copy.parent / name).read_bytes() == b"staged " + name.encode()
        assert f"--include-data-files=rendering/native/{name}=rendering/native/{name}" in result.stdout
    assert not (copy.parent / "gone_from_manifest.dll").exists()
    assert result.stdout.count("--include-data-files=") == len(RUNTIMES)


def test_a_runtime_the_manifest_lists_but_is_not_staged_refuses_the_build(tmp_path):
    result, copy = _native_core_arguments(tmp_path, stale=None, listed=RUNTIMES, stage=RUNTIMES[:3])
    assert result.returncode != 0
    assert RUNTIMES[3] in result.stderr + result.stdout and "not staged" in result.stderr + result.stdout
    assert "--include-data-files" not in result.stdout


@pytest.mark.parametrize("staged", [True, False])
def test_the_module_for_the_apps_sounds_comes_from_its_validated_build_or_the_build_ends(tmp_path, staged):
    repo = tmp_path / "repo"
    copy = repo / "core/audio/_srpss_app_sound.pyd"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"stale or planted")
    if staged:
        (repo / "release/app_sound").mkdir(parents=True)
        (repo / "release/app_sound/_srpss_app_sound.pyd").write_bytes(b"validated")
    result = _run_layout_command(
        """
. $env:SRPSS_LAYOUT_SCRIPT
Get-SRPSSAppSoundNuitkaArguments -RepoRoot $env:SRPSS_REPO
""", repo=repo)
    if staged:
        assert result.returncode == 0, result.stderr + result.stdout
        assert copy.read_bytes() == b"validated" and "--include-module=core.audio._srpss_app_sound" in result.stdout
    else:
        assert result.returncode != 0 and "required before product compilation" in " ".join((result.stderr + result.stdout).split())


def test_a_staged_core_without_its_manifest_refuses_the_build(tmp_path):
    result, copy = _native_core_arguments(tmp_path, stale=None, manifest=False)
    assert result.returncode != 0
    assert "manifest is required" in result.stderr + result.stdout


def test_the_build_tree_runtime_copies_are_ignored_build_output() -> None:
    ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/rendering/native/*.pyd" in ignored and "/rendering/native/*.dll" in ignored


def test_no_staged_native_core_means_no_native_arguments_even_with_a_build_tree_copy(tmp_path):
    result, copy = _native_core_arguments(tmp_path, stale=b"stale or planted core", staged=False)
    assert result.returncode != 0
    assert "validated Windows native module is required" in result.stderr + result.stdout
    assert "--include-module" not in result.stdout
