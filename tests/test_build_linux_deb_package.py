import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from tools import linux_deb_package as tool


def fixture(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    (stage / "usr/bin").mkdir(parents=True)
    (stage / "usr/bin/srpss-dashboard").write_bytes(b"runtime")
    (stage / "proof").mkdir()
    (stage / "proof/native.json").write_text("audit")
    manifest = {"profile": "dashboard", "version": "1.0", "source_identity": {"commit": "abc"},
                "runtime_entries": ["usr"], "audit_only_entries": ["proof", "stage_manifest.json"]}
    raw = b"stage identity"
    files = [{"path": "srpss-dashboard", "sha256": "a"}]
    monkeypatch.setattr(tool, "_verified_stage", lambda _stage: (manifest, raw, stage, files))
    receipt = {"kind": "linux_deb_linked_dependencies", "schema_version": 1, "profile": "dashboard",
               "package": "srpss-dashboard", "version": "1.0", "source_identity": {"commit": "abc"},
               "stage_manifest_sha256": hashlib.sha256(raw).hexdigest(), "elf_files": files,
               "depends": "libc6 (>= 2.35)", "substitution_output": "shlibs:Depends=libc6 (>= 2.35)\n"}
    path = tmp_path / "dependencies.json"
    path.write_text(json.dumps(receipt))
    return stage, path, receipt


def test_assembles_runtime_only_and_refuses_existing_output(tmp_path, monkeypatch):
    stage, receipt, _ = fixture(tmp_path, monkeypatch)
    output = tmp_path / "out.deb"
    commands = []
    def run(args, **_kwargs):
        commands.append(args)
        if args[0] == "dpkg-deb":
            root = Path(args[-2])
            assert (root / "usr/bin/srpss-dashboard").read_bytes() == b"runtime"
            assert not (root / "proof").exists()
            assert "Installed-Size: 1\n" in (root / "DEBIAN/control").read_text()
            assert "Depends: libc6 (>= 2.35), pulseaudio-utils, libpulse0\n" in (root / "DEBIAN/control").read_text()
            assert "usr/bin/srpss-dashboard" in (root / "DEBIAN/md5sums").read_text()
            Path(args[-1]).write_bytes(b"deb")
    tool.package(stage, receipt, output, maintainer="Test <test@example.org>", runner=run)
    assert output.read_bytes() == b"deb"
    assert commands[0] == ["dpkg", "--validate-version", "1.0"]
    with pytest.raises(FileExistsError):
        tool.package(stage, receipt, output, maintainer="Test", runner=run)


@pytest.mark.parametrize("field", ["profile", "version", "source_identity", "stage_manifest_sha256", "elf_files"])
def test_rejects_mismatched_dependency_receipt_before_commands(tmp_path, monkeypatch, field):
    stage, path, receipt = fixture(tmp_path, monkeypatch)
    receipt[field] = "wrong"
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="does not match"):
        tool.package(stage, path, tmp_path / "out.deb", maintainer="Test", runner=lambda *a, **k: pytest.fail("command ran"))


@pytest.mark.parametrize("depends,stdout", [
    ("libc6", "shlibs:Depends=libc6 (>= 2.35)\n"),
    ("libqt6core6", "shlibs:Depends=libqt6core6\n"),
])
def test_rejects_tampered_or_host_qt_dependencies(tmp_path, monkeypatch, depends, stdout):
    stage, path, receipt = fixture(tmp_path, monkeypatch)
    receipt.update(depends=depends, substitution_output=stdout)
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        tool.package(stage, path, tmp_path / "out.deb", maintainer="Test", runner=lambda *a, **k: pytest.fail("command ran"))


@pytest.mark.parametrize("linked, expected", [
    ("libc6, pulseaudio-utils (>= 1)", "libc6, pulseaudio-utils (>= 1), libpulse0"),
    ("libc6, pulseaudio-utils | other", "libc6, pulseaudio-utils | other, pulseaudio-utils, libpulse0"),
    ("libc6, libpulse0", "libc6, libpulse0, pulseaudio-utils"),
])
def test_audio_requirement_deduplicates_only_an_unconditional_dependency(tmp_path, monkeypatch, linked, expected):
    stage, path, receipt = fixture(tmp_path, monkeypatch)
    receipt.update(depends=linked, substitution_output=f"shlibs:Depends={linked}\n")
    path.write_text(json.dumps(receipt))
    def run(args, **_kwargs):
        if args[0] == "dpkg-deb":
            assert f"Depends: {expected}\n" in (Path(args[-2]) / "DEBIAN/control").read_text()
            Path(args[-1]).write_bytes(b"deb")
    tool.package(stage, path, tmp_path / "out.deb", maintainer="Test", runner=run)


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("dpkg-deb") or not shutil.which("dpkg"),
                    reason="requires Linux dpkg tools")
def test_real_dpkg_deb_builds_verified_stage_fixture(tmp_path, monkeypatch):
    # Stage verification is stubbed by fixture: this tests the packaging boundary, not a product payload.
    stage, receipt, _ = fixture(tmp_path, monkeypatch)
    output = tmp_path / "out.deb"
    tool.package(stage, receipt, output, maintainer="Test <test@example.org>")
    control = subprocess.run(["dpkg-deb", "-f", str(output)], check=True, capture_output=True, text=True).stdout
    assert "Package: srpss-dashboard\n" in control and "Architecture: amd64\n" in control
    assert "Depends: libc6 (>= 2.35), pulseaudio-utils, libpulse0\n" in control
    listing = subprocess.run(["dpkg-deb", "--contents", str(output)], check=True, capture_output=True, text=True).stdout
    assert "root/root" in listing and "usr/bin/srpss-dashboard" in listing and "proof/" not in listing
    extracted = tmp_path / "extracted"
    subprocess.run(["dpkg-deb", "-x", str(output), str(extracted)], check=True)
    assert (extracted / "usr/bin/srpss-dashboard").read_bytes() == b"runtime"
    assert not (extracted / "proof").exists()
