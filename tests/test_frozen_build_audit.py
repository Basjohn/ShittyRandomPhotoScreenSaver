"""Pure source/report checks; never launch Nuitka or a frozen application."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tools.frozen_build_audit import (
    included_modules, main, native_core_identity, qt_gui_imports_on_qtcore_import, source_fingerprint, verify_report,
)


REQUIRED = {
    "rendering.native._srpss_native_core",
    "core.audio._srpss_app_sound", "core.audio.app_sounds",
    "rendering.quick.context_menu", "core.sources.image_bans",
    "engine.display_manager", "engine.screensaver_engine", "engine.image_queue",
    # The engine worker's spawn target, imported by name in the frozen child (native core P2b slice 5.7).
    "core.visualizer_engine.engine_worker",
}


def test_native_bytes_change_cache_identity_without_tracking_arbitrary_binaries(tmp_path):
    root = _repo(tmp_path)
    before = source_fingerprint(root)[0]
    ignored = root / "rendering/developer.pyd"
    ignored.write_bytes(b"unrelated")
    assert source_fingerprint(root)[0] == before
    module = root / "release/native_module/_srpss_native_core.pyd"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"native A")
    first = source_fingerprint(root)[0]
    assert first != before
    module.write_bytes(b"native B")
    assert source_fingerprint(root)[0] != first


def _native(root: Path, data: bytes = b"native A", *, copy: bytes | None = b"native A", manifest: bool = True,
            manifest_sha: str | None = None, sibling: bool = True) -> None:
    """The product-build inputs the worker has before it fingerprints: the validated staging core with its own
    manifest, and the ignored build-tree copy the worker refreshed from it."""
    folder = root / "release/native_module"
    folder.mkdir(parents=True, exist_ok=True)
    if sibling:
        (folder / "_srpss_native_core.pyd").write_bytes(data)
    if manifest:
        listed = manifest_sha or hashlib.sha256(data).hexdigest()
        (folder / "remote_build_manifest.json").write_text(json.dumps({"files": {
            "release/native_module/_srpss_native_core.pyd": {"bytes": len(data), "sha256": listed}}}), encoding="utf-8")
    if copy is not None:
        (root / "rendering/native").mkdir(parents=True, exist_ok=True)
        (root / "rendering/native/_srpss_native_core.pyd").write_bytes(copy)
    _sound(root)


def _sound(root: Path, data: bytes = b"sounds", *, copy: bytes | None = b"sounds", listed: bytes = b"sounds") -> None:
    """The same of the module that plays the app's own sounds."""
    folder = root / "release/app_sound"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "_srpss_app_sound.pyd").write_bytes(data)
    (folder / "remote_build_manifest.json").write_text(json.dumps({"files": {
        "release/app_sound/_srpss_app_sound.pyd": {"sha256": hashlib.sha256(listed).hexdigest()}}}), encoding="utf-8")
    (root / "core/audio").mkdir(parents=True, exist_ok=True)
    (root / "core/audio/_srpss_app_sound.pyd").unlink(missing_ok=True)
    if copy is not None:
        (root / "core/audio/_srpss_app_sound.pyd").write_bytes(copy)


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "src"
    (root / "core" / "sources").mkdir(parents=True)
    (root / "rendering" / "quick").mkdir(parents=True)
    (root / "main.py").write_text("# entry\n", encoding="utf-8")
    (root / "rendering" / "quick" / "context_menu.py").write_text("# Ban Image\n", encoding="utf-8")
    (root / "core" / "sources" / "image_bans.py").write_text("# file\n", encoding="utf-8")
    return root


#: ``PySide6-postLoad`` as the 8 Nov GitHub build's report records it (Nuitka 4.2, an executable icon): the package
#: configuration's ``Signal.connect`` protection imports QtCore, the PySide6 plugin's icon hook QtWidgets and QtGui.
_POST_LOAD_WITH_ICON_HOOK = (
    '<module name="PySide6-postLoad" kind="CompiledPythonModule" usage="plugins" reason="According to Yaml '
    '\'post-import-code\' configuration. Loading Qt application icon from Windows resources.">\n'
    '  <module_usages>\n'
    '    <module_usage name="PySide6" finding="absolute" line="32" />\n'
    '    <module_usage name="PySide6.QtCore" finding="relative" line="32" />\n'
    '    <module_usage name="sys" finding="absolute" line="47" />\n'
    '    <module_usage name="PySide6.QtWidgets" finding="absolute" line="48" />\n'
    '    <module_usage name="PySide6.QtGui" finding="absolute" line="51" />\n'
    '  </module_usages>\n'
    '</module>\n'
)
#: The same trigger with the hook removed (``tools/nuitka_worker_qt_plugin.py``), and QtCore's own trigger.
_POST_LOAD_QTCORE_ONLY = (
    '<module name="PySide6-postLoad" kind="CompiledPythonModule" usage="plugins">\n'
    '  <module_usages>\n'
    '    <module_usage name="PySide6" finding="absolute" line="32" />\n'
    '    <module_usage name="PySide6.QtCore" finding="relative" line="32" />\n'
    '  </module_usages>\n'
    '</module>\n'
    '<module name="PySide6.QtCore-postLoad" kind="CompiledPythonModule" usage="plugins">\n'
    '  <module_usages>\n'
    '    <module_usage name="PySide6.QtCore" finding="absolute" line="3" />\n'
    '    <module_usage name="os" finding="absolute" line="4" />\n'
    '  </module_usages>\n'
    '</module>\n'
    # A GUI import outside the QtCore-import triggers (the application's own modules) is not this check's business.
    '<module name="rendering.quick.context_menu_view" kind="CompiledPythonModule">\n'
    '  <module_usages><module_usage name="PySide6.QtGui" finding="absolute" line="9" /></module_usages>\n'
    '</module>\n'
)


def _report(tmp_path: Path, *, missing: str = "", triggers: str = _POST_LOAD_QTCORE_ONLY) -> Path:
    report = tmp_path / "nuitka.xml"
    report.write_text(
        '<nuitka-compilation-report>\n' +
        ''.join(f'<module name="{name}" kind="CompiledPythonModule" />\n' for name in sorted(REQUIRED - {missing})) +
        triggers +
        '</nuitka-compilation-report>\n', encoding="utf-8"
    )
    return report


def test_runtime_source_fingerprint_is_stable_and_changes_on_menu_edits(tmp_path):
    root = _repo(tmp_path)
    first, count = source_fingerprint(root)
    assert len(first) == 64 and count == 3
    assert source_fingerprint(root) == (first, count)
    (root / "build").mkdir()
    (root / "build" / "output.py").write_text("ignore build output")
    assert source_fingerprint(root)[0] == first
    (root / "rendering" / "quick" / "context_menu.py").write_text("# now updated\n", encoding="utf-8")
    assert source_fingerprint(root)[0] != first


def test_report_checks_required_modules_and_source_immutability(tmp_path):
    root = _repo(tmp_path)
    fingerprint = source_fingerprint(root)[0][:20]
    report = _report(tmp_path)
    assert REQUIRED <= included_modules(report)
    assert verify_report(root, report, fingerprint)["required_compiled_modules"] == sorted(REQUIRED)
    with pytest.raises(ValueError, match="source changed"):
        verify_report(root, report, "0" * 20)
    with pytest.raises(ValueError, match="rendering.quick.context_menu"):
        verify_report(root, _report(tmp_path, missing="rendering.quick.context_menu"), fingerprint)


def test_publication_is_refused_when_a_qtcore_import_would_load_the_qt_gui_stack(tmp_path):
    # R-176's frozen half: in the 8 Nov build every compiled process importing PySide6.QtCore also loaded QtWidgets and
    # QtGui through ``PySide6-postLoad`` (the engine worker and the image workers mapped Qt6Gui.dll and Qt6Widgets.dll).
    # Negative control: that build's trigger, as its report records it, is refused, naming what it imports; the same
    # report with the hook removed passes and the receipt lists the triggers it checked.
    root = _repo(tmp_path)
    fingerprint = source_fingerprint(root)[0][:20]
    present, gui = qt_gui_imports_on_qtcore_import(_report(tmp_path, triggers=_POST_LOAD_WITH_ICON_HOOK))
    assert present == {"PySide6-postLoad"} and gui == {"PySide6-postLoad": ["PySide6.QtWidgets", "PySide6.QtGui"]}
    with pytest.raises(ValueError, match=r"PySide6-postLoad imports PySide6\.QtGui, PySide6\.QtWidgets"):
        verify_report(root, _report(tmp_path, triggers=_POST_LOAD_WITH_ICON_HOOK), fingerprint)
    proof = verify_report(root, _report(tmp_path), fingerprint)
    assert proof["qtcore_import_triggers_without_gui"] == ["PySide6-postLoad", "PySide6.QtCore-postLoad"]


def test_a_report_without_any_qtcore_import_trigger_cannot_pass_the_qt_weight_check(tmp_path):
    # Nuitka renaming its trigger modules must not turn the check into a silent pass.
    root = _repo(tmp_path)
    with pytest.raises(ValueError, match="no PySide6/QtCore load trigger"):
        verify_report(root, _report(tmp_path, triggers=""), source_fingerprint(root)[0][:20])


def test_verify_receipt_identifies_specific_compiled_file(tmp_path):
    root = _repo(tmp_path)
    report = _report(tmp_path)
    exe = tmp_path / "SRPSS_Screensaver.scr"
    exe.write_bytes(b"compiled sample")
    _native(root)
    receipt = tmp_path / "receipt.json"
    result = main([
        "verify", "--root", str(root), "--report", str(report),
        "--expected", source_fingerprint(root)[0][:20],
        "--artifact", str(exe), "--receipt", str(receipt),
    ])
    assert result == 0
    saved = json.loads(receipt.read_text(encoding="utf-8"))
    assert saved["artifact_bytes"] == len(b"compiled sample")
    assert saved["artifact_path"] == str(exe.resolve())
    assert "core.sources.image_bans" in saved["required_compiled_modules"]
    assert saved["native_core"]["sha256"] == hashlib.sha256(b"native A").hexdigest()      # the receipt names the bytes
    assert saved["native_core"]["build_copy_sha256"] == saved["native_core"]["sha256"]
    assert saved["app_sound"]["sha256"] == saved["app_sound"]["build_copy_sha256"] == hashlib.sha256(b"sounds").hexdigest()


@pytest.mark.parametrize("damage", [{"copy": b"planted"}, {"copy": None}, {"data": b"another build", "copy": b"another build"}])
def test_a_stale_or_wrong_module_for_the_apps_sounds_is_refused_and_a_changed_one_is_another_build(tmp_path, damage, capsys):
    root = _repo(tmp_path)
    _native(root)
    assert main(["fingerprint", "--root", str(root)]) == 0
    before = source_fingerprint(root)[0]
    _sound(root, **damage)
    assert source_fingerprint(root)[0] != before
    assert main(["fingerprint", "--root", str(root)]) == 1
    assert "app_sound" in capsys.readouterr().err


def test_a_product_with_qt_multimedia_is_refused(tmp_path):
    root = _repo(tmp_path)
    report = _report(tmp_path, triggers=_POST_LOAD_QTCORE_ONLY + '<module name="PySide6.QtMultimedia" kind="Extension" />')
    with pytest.raises(ValueError, match="QtMultimedia"):
        verify_report(root, report, source_fingerprint(root)[0][:20])


def test_workers_fail_closed_and_onefile_cache_does_not_reuse_stale_snapshot():
    root = Path(__file__).resolve().parents[1]
    screensaver = (root / "scripts/venv/build_nuitka.ps1").read_text(encoding="utf-8")
    mc = (root / "scripts/venv/build_nuitka_dashboard_onedir.ps1").read_text(encoding="utf-8")
    assert "$OnefileCacheName/$SourceFingerprint" in screensaver
    assert "--onefile-tempdir-spec={CACHE_DIR}/SRPSS/$OnefileCacheName" in screensaver
    for worker in (screensaver, mc):
        assert "frozen_build_audit.py" in worker
        assert "fingerprint --root $Root" in worker
        assert "verify --root $Root --report $NuitkaReportFile" in worker
        assert "if ($LASTEXITCODE -ne 0) { throw 'Frozen" in worker
    assert "--onefile-tempdir-spec=" not in mc


def test_menu_contract_is_real_source_not_baked_preset():
    root = Path(__file__).resolve().parents[1]
    source = (root / "rendering/quick/context_menu.py").read_text(encoding="utf-8")
    engine = (root / "engine/screensaver_engine.py").read_text(encoding="utf-8")
    manager = (root / "engine/display_manager.py").read_text(encoding="utf-8")
    assert 'QuickContextMenuEntry("ban_image",' in source
    assert 'QuickContextMenuEntry("clear_image_bans",' in source
    assert '"ban_image_requested"' in engine
    assert '"clear_image_bans_requested"' in engine
    assert 'if action == "ban_image":' in manager
    assert 'if action == "clear_image_bans":' in manager


@pytest.mark.parametrize("damage", ["stale_build_copy", "no_build_copy", "sibling_not_its_manifest",
                                    "no_sibling_manifest", "no_sibling"])
def test_a_stale_or_wrong_native_input_is_refused_before_and_after_compilation(tmp_path, damage, capsys):
    # Box 2: the ignored rendering/native copy is derived from the staged core; planted, stale or unmatched native
    # bytes must stop both the identity step and the post-compile verify, never be fingerprinted and compiled.
    root = _repo(tmp_path)
    _native(root, **{"stale_build_copy": {"copy": b"stale planted core"}, "no_build_copy": {"copy": None},
                     "sibling_not_its_manifest": {"manifest_sha": "0" * 64}, "no_sibling_manifest": {"manifest": False},
                     "no_sibling": {"sibling": False}}[damage])
    assert main(["fingerprint", "--root", str(root)]) == 1
    assert "FAILED" in capsys.readouterr().err
    exe = tmp_path / "SRPSS_Screensaver.scr"
    exe.write_bytes(b"compiled")
    receipt = tmp_path / "receipt.json"
    assert main(["verify", "--root", str(root), "--report", str(_report(tmp_path)), "--expected", source_fingerprint(root)[0][:20],
                 "--artifact", str(exe), "--receipt", str(receipt)]) == 1
    assert not receipt.exists()


def test_every_native_byte_that_enters_the_product_changes_its_identity_and_stale_evidence_is_rejected(tmp_path):
    root = _repo(tmp_path)
    _native(root)
    base = source_fingerprint(root)[0]
    _native(root, copy=b"native B")                                    # the derived copy alone
    assert source_fingerprint(root)[0] != base
    _native(root, b"native B", copy=b"native A")                       # the staged core alone
    assert source_fingerprint(root)[0] != base
    _native(root, b"native B", copy=b"native B")
    changed = source_fingerprint(root)[0]
    assert changed not in {base}
    report = _report(tmp_path)
    assert verify_report(root, report, changed[:20])["source_sha256"] == changed
    with pytest.raises(ValueError, match="source changed"):            # evidence/identity from before the change
        verify_report(root, report, base[:20])
    _native(root, b"native C", copy=b"native C")                       # bytes changed while Nuitka compiled
    with pytest.raises(ValueError, match="source changed"):
        verify_report(root, report, changed[:20])


_RUNTIMES = ("srpss_ngx.dll", "nvngx_dlss.dll", "amd_fidelityfx_loader_vk.dll", "amd_fidelityfx_upscaler_vk.dll")


def _runtimes(root: Path, *, staged: bytes = b"runtime A", copy: bytes | None = b"runtime A", only: str | None = None,
              listed: bool = True) -> None:
    """Stage upscaler runtimes beside the core, list them in its manifest and copy them beside the build-tree core."""
    folder = root / "release/native_module"
    manifest = json.loads((folder / "remote_build_manifest.json").read_text(encoding="utf-8"))
    for name in _RUNTIMES:
        if only and name != only:
            continue
        (folder / name).write_bytes(staged)
        if listed:
            manifest["files"][f"release/native_module/{name}"] = {"sha256": hashlib.sha256(b"runtime A").hexdigest()}
        if copy is not None:
            (root / "rendering/native" / name).write_bytes(copy)
    (folder / "remote_build_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_the_upscaler_runtimes_are_part_of_the_native_core_identity_and_the_fingerprint(tmp_path):
    root = _repo(tmp_path)
    _native(root)
    before = source_fingerprint(root)[0]
    _runtimes(root)
    identity = native_core_identity(root)
    assert sorted(identity["runtimes"]) == sorted(_RUNTIMES)
    assert identity["runtimes"]["nvngx_dlss.dll"] == {"sha256": hashlib.sha256(b"runtime A").hexdigest(),
                                                       "build_copy_sha256": hashlib.sha256(b"runtime A").hexdigest()}
    with_runtimes = source_fingerprint(root)[0]
    assert with_runtimes != before
    (root / "rendering/native/nvngx_dlss.dll").write_bytes(b"runtime A")            # same bytes: same identity
    assert source_fingerprint(root)[0] == with_runtimes


@pytest.mark.parametrize("damage", ["stale_copy", "no_copy", "stale_staged", "unlisted_copy", "not_staged"])
def test_a_stale_missing_or_unlisted_runtime_copy_is_refused_before_and_after_compilation(tmp_path, damage, capsys):
    root = _repo(tmp_path)
    _native(root)
    _runtimes(root)
    if damage == "stale_copy":
        (root / "rendering/native/nvngx_dlss.dll").write_bytes(b"planted runtime")
    elif damage == "no_copy":
        (root / "rendering/native/amd_fidelityfx_upscaler_vk.dll").unlink()
    elif damage == "stale_staged":
        (root / "release/native_module/srpss_ngx.dll").write_bytes(b"not what the manifest lists")
    elif damage == "unlisted_copy":
        (root / "rendering/native/other_runtime.dll").write_bytes(b"x")
    else:
        (root / "release/native_module/amd_fidelityfx_loader_vk.dll").unlink()
    assert main(["fingerprint", "--root", str(root)]) == 1
    assert "FAILED" in capsys.readouterr().err
    exe = tmp_path / "SRPSS_Screensaver.scr"
    exe.write_bytes(b"compiled")
    receipt = tmp_path / "receipt.json"
    assert main(["verify", "--root", str(root), "--report", str(_report(tmp_path)), "--expected", "0" * 20,
                 "--artifact", str(exe), "--receipt", str(receipt)]) == 1
    assert not receipt.exists()


def test_the_receipt_names_every_runtime_that_entered_the_product(tmp_path):
    root = _repo(tmp_path)
    _native(root)
    _runtimes(root)
    exe = tmp_path / "SRPSS_Screensaver.scr"
    exe.write_bytes(b"compiled")
    receipt = tmp_path / "receipt.json"
    assert main(["verify", "--root", str(root), "--report", str(_report(tmp_path)),
                 "--expected", source_fingerprint(root)[0][:20], "--artifact", str(exe), "--receipt", str(receipt)]) == 0
    assert sorted(json.loads(receipt.read_text(encoding="utf-8"))["native_core"]["runtimes"]) == sorted(_RUNTIMES)
