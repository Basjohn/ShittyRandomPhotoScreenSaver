import hashlib
import json
from pathlib import Path
import subprocess

import pytest

from tools import linux_appimage_package as tool
from tools.linux_package_stage import file_inventory


def test_builds_only_runtime_entries_with_pinned_tools(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    (stage / "usr/bin").mkdir(parents=True)
    (stage / "usr/bin/app").write_bytes(b"payload")
    (stage / "AppRun").write_text("run")
    (stage / "app.desktop").write_text("desktop")
    (stage / "app.png").write_bytes(b"icon")
    (stage / "proof").mkdir()
    (stage / "proof/native.json").write_text("audit")
    manifest = {"profile": "dashboard", "version": "1", "source_identity": {"commit": "a"},
                "runtime_entries": ["usr", "AppRun", "app.desktop", "app.png"],
                "stage_inventory": file_inventory(stage)}
    monkeypatch.setattr(tool, "_verified_stage", lambda _stage: (manifest, b"manifest"))
    binary = tmp_path / "appimagetool"
    runtime = tmp_path / "runtime"
    binary.write_bytes(b"tool")
    runtime.write_bytes(b"runtime")
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    output = tmp_path / "result.AppImage"
    def run(command, **_kwargs):
        assert command[:5] == [str(binary), "--appimage-extract-and-run", "--no-appstream", "--runtime-file", str(runtime)]
        assert command[5:7] == ["--mksquashfs-opt=-processors", "--mksquashfs-opt=2"]
        appdir = Path(command[7])
        assert (appdir / "usr/bin/app").read_bytes() == b"payload"
        assert not (appdir / "proof").exists()
        Path(command[8]).write_bytes(b"image")
    result = tool.package(stage, output, appimagetool=binary, tool_sha256=sha(binary),
                          runtime=runtime, runtime_sha256=sha(runtime), tool_extract_and_run=True, runner=run)
    assert output.read_bytes() == b"image" and result["image_sha256"] == sha(output)
    with pytest.raises(FileExistsError):
        tool.package(stage, output, appimagetool=binary, tool_sha256=sha(binary),
                     runtime=runtime, runtime_sha256=sha(runtime), runner=run)


def test_refuses_unpinned_tool_before_stage_work(tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    binary = tmp_path / "tool"
    binary.write_bytes(b"tool")
    with pytest.raises(ValueError, match="hash mismatch"):
        tool.package(stage, tmp_path / "out", appimagetool=binary, tool_sha256="0" * 64,
                     runtime=binary, runtime_sha256="0" * 64, runner=lambda *a, **k: pytest.fail("ran"))


def _verified_fixture(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    payload = stage / "usr/lib/srpss-dashboard/payload"
    native = payload / "rendering/native"
    native.mkdir(parents=True)
    (payload / "srpss-dashboard").write_bytes(b"ELF fixture")
    (native / "_srpss_native_core.abi3.so").write_bytes(b"ELF fixture")
    for entry in ("AppRun", "srpss-dashboard.desktop", "srpss-dashboard.png"):
        (stage / entry).write_bytes(b"fixture")
    (stage / "proof").mkdir()
    manifest = {"schema_version": 1, "kind": "linux_package_stage", "layout": "appdir",
                "profile": "dashboard", "binary": "srpss-dashboard",
                "runtime_entries": ["usr", "AppRun", "srpss-dashboard.desktop", "srpss-dashboard.png"],
                "audit_only_entries": ["proof", "stage_manifest.json"],
                "payload_inventory": file_inventory(payload), "stage_inventory": file_inventory(stage)}
    (stage / "stage_manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(tool, "parse_elf", lambda _data: None)
    return stage, payload, manifest


@pytest.mark.parametrize("change", ["stage", "payload", "roots"])
def test_verifier_rejects_changed_stage_payload_or_roots(tmp_path, monkeypatch, change):
    stage, payload, manifest = _verified_fixture(tmp_path, monkeypatch)
    tool._verified_stage(stage)
    if change == "stage":
        (stage / "AppRun").write_text("changed")
    elif change == "payload":
        (payload / "srpss-dashboard").write_text("changed")
        manifest["stage_inventory"] = file_inventory(stage)
        manifest["stage_inventory"].pop("stage_manifest.json")
        (stage / "stage_manifest.json").write_text(json.dumps(manifest))
    else:
        manifest["runtime_entries"].append("proof")
        (stage / "stage_manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        tool._verified_stage(stage)


def test_runtime_pin_and_tool_failure_leave_no_output(tmp_path, monkeypatch):
    stage, _, manifest = _verified_fixture(tmp_path, monkeypatch)
    manifest.update(version="1", source_identity={"commit": "a"})
    (stage / "stage_manifest.json").write_text(json.dumps(manifest))
    executable, runtime = tmp_path / "tool", tmp_path / "runtime"
    executable.write_bytes(b"tool")
    runtime.write_bytes(b"runtime")
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    output = tmp_path / "out.AppImage"
    with pytest.raises(ValueError, match="hash mismatch"):
        tool.package(stage, output, appimagetool=executable, tool_sha256=sha(executable),
                     runtime=runtime, runtime_sha256="0" * 64)
    def fail(*_args, **_kwargs):
        raise subprocess.CalledProcessError(1, "appimagetool")
    with pytest.raises(subprocess.CalledProcessError):
        tool.package(stage, output, appimagetool=executable, tool_sha256=sha(executable),
                     runtime=runtime, runtime_sha256=sha(runtime), runner=fail)
    assert not output.exists()


def test_cli_uses_checked_in_toolchain_pins(monkeypatch, capsys):
    pins = json.loads((tool.ROOT / "tools/linux_appimage_toolchain.json").read_text())
    seen = {}
    def capture(*_args, **kwargs):
        seen.update(kwargs)
        return {}
    monkeypatch.setattr(tool, "package", capture)
    assert tool.main(["--stage", "stage", "--output", "out", "--appimagetool", "tool", "--runtime", "runtime"]) == 0
    assert seen["tool_sha256"] == pins["appimagetool"]["sha256"]
    assert seen["runtime_sha256"] == pins["runtime"]["sha256"]
    assert "checked-in sidecar" in capsys.readouterr().out


def test_cli_refuses_existing_receipt_before_build(tmp_path, monkeypatch):
    receipt = tmp_path / "receipt.json"
    receipt.write_text("existing")
    monkeypatch.setattr(tool, "package", lambda *_args, **_kwargs: pytest.fail("build ran"))
    with pytest.raises(SystemExit):
        tool.main(["--stage", str(tmp_path / "stage"), "--output", str(tmp_path / "out"),
                   "--appimagetool", "tool", "--runtime", "runtime", "--receipt", str(receipt)])
    assert receipt.read_text() == "existing"
