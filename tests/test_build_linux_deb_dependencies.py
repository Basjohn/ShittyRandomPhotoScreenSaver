"""Production stage receipts and fake Debian owner; no native/Linux process executes."""
import hashlib
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from tools import linux_deb_dependencies as deb
from tools import linux_package_stage as packages
from tools.linux_build import BINARY, PRODUCT


def fixture_stage(tmp_path, monkeypatch):
    source = tmp_path / "SRPSS-1.2.3-linux-dashboard-x86_64"
    facts = {}
    for relative in (BINARY, "install.sh", "srpss.png", "resources/tutuogg.ogg",
                     "resources/jedimodeyall.mp3", "rendering/native/_srpss_native_core.abi3.so",
                     "rendering/native/remote_build_manifest.json", "rendering/native/product_native_identity.json",
                     "core/audio/_srpss_app_sound.abi3.so", "core/audio/remote_build_manifest.json",
                     "core/audio/product_native_identity.json",
                     "third_party_notices/README.txt", "third_party_notices/SRPSS/LICENSE.txt",
                     "PySide6/libQt6Core.so.6", "numpy.libs/libopenblas.so", "libpyside6.abi3.so.6.12"):
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (b"\x7fELF" if ".so" in relative or relative == BINARY else b"data:") + relative.encode()
        path.write_bytes(data)
        if data.startswith(b"\x7fELF"):
            facts[data] = {"needed": ["libQt6Core.so.6", "libc.so.6"], "soname":
                           "libQt6Core.so.6" if "libQt6" in relative else "libopenblas.so" if "openblas" in relative else None,
                           "rpath": "$ORIGIN", "runpath": None, "version_needed": {}, "version_defined": []}
    for relative in ("themes", "presets/visualizer_modes"):
        (source / relative).mkdir(parents=True)
    monkeypatch.setattr(deb, "parse_elf", lambda data: facts[data])
    monkeypatch.setattr(deb, "facts_record", lambda facts: facts)

    def inventory(payload, **kwargs):
        return {"schema_version": 1, "profile": PRODUCT, "files": [
            {"path": path.relative_to(payload).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
             **facts[path.read_bytes()]} for path in sorted(payload.rglob("*"))
            if path.is_file() and path.read_bytes() in facts]}

    def proof(binary, output):
        output.write_text('{"ok":true}')
        return {"product_commit": "a" * 40, "native_sha256": "b" * 64}
    stage = tmp_path / "stage"
    packages.stage(source, "deb", stage, validator=proof, inventory_reader=inventory)
    return stage


class DebianOwner:
    def __init__(self, failure=False):
        self.commands = []
        self.failure = failure

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        assert kwargs["timeout"] > 0 and kwargs["check"]
        if command[-1] == "--version":
            return SimpleNamespace(stdout="Debian dpkg-shlibdeps fixture", stderr="")
        local = Path(next(arg[2:] for arg in command if arg.startswith("-L")))
        assert local.read_text() == "libQt6Core 6 srpss-dashboard\n"
        assert "-xsrpss-dashboard" in command
        assert not any("ignore-missing-info" in arg for arg in command)
        assert len([arg for arg in command if arg.startswith("-e")]) == 6
        assert any(arg.startswith("-l") and "PySide6" in arg for arg in command)
        if self.failure:
            raise subprocess.CalledProcessError(2, command, output="", stderr="no dependency information found for libhost.so.1")
        Path(next(arg[2:] for arg in command if arg.startswith("-O"))).write_text(
            "shlibs:Depends=libc6 (>= 2.35), libstdc++6 (>= 12)\n")
        return SimpleNamespace(stdout="verbose diagnostics\n", stderr="fixture diagnostics\n")


def test_all_elf_inputs_private_self_attribution_and_external_owner(tmp_path, monkeypatch):
    stage = fixture_stage(tmp_path, monkeypatch)
    before = packages.file_inventory(stage)
    owner = DebianOwner()
    output = tmp_path / "depends.json"
    receipt = deb.dependencies(stage, output, runner=owner, dpkg_shlibdeps="/private/dpkg-shlibdeps")
    assert receipt["depends"] == "libc6 (>= 2.35), libstdc++6 (>= 12)"
    assert receipt["stderr"] == "fixture diagnostics\n"
    assert receipt["stdout"] == "verbose diagnostics\n"
    assert receipt["substitution_output"].startswith("shlibs:Depends=")
    assert "libopenblas.so" in receipt["bundled_sonames"]
    assert "openblas" not in receipt["local_shlibs"]  # no invented ABI version for an unversioned private SONAME
    assert receipt["stage_manifest_sha256"] == hashlib.sha256((stage / "stage_manifest.json").read_bytes()).hexdigest()
    assert json.loads(output.read_text()) == receipt
    assert packages.file_inventory(stage) == before and not (stage / "DEBIAN").exists()
    assert owner.commands[0][0] == "/private/dpkg-shlibdeps"


def test_missing_host_metadata_refuses_without_receipt_or_stage_change(tmp_path, monkeypatch):
    stage = fixture_stage(tmp_path, monkeypatch)
    before = packages.file_inventory(stage)
    output = tmp_path / "depends.json"
    with pytest.raises(RuntimeError, match="libhost.so.1"):
        deb.dependencies(stage, output, runner=DebianOwner(failure=True))
    assert not output.exists() and packages.file_inventory(stage) == before


@pytest.mark.parametrize("tamper", ["bytes", "unrecorded", "facts", "qt", "rpath", "ambiguous", "loader_name", "output"])
def test_untrusted_or_unresolved_stage_refuses_before_debian(tmp_path, monkeypatch, tamper):
    stage = fixture_stage(tmp_path, monkeypatch)
    manifest_path = stage / "stage_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    first = manifest["elf_inventory"]["files"][0]
    payload = stage / "usr/lib/srpss-dashboard/payload"
    output = tmp_path / "depends.json"
    if tamper == "bytes":
        (payload / first["path"]).write_bytes(b"replaced")
    elif tamper == "unrecorded":
        (payload / "extra.so").write_bytes(b"\x7fELFunrecorded")
    elif tamper == "facts":
        first["needed"] = ["falsified"]
    elif tamper in ("qt", "rpath", "ambiguous", "loader_name"):
        # Alter both byte parser fixture and manifest to reach the policy boundary.
        if tamper == "qt":
            first["needed"] = ["libQt6Missing.so.6"]
        elif tamper == "rpath":
            first["rpath"] = "/usr/lib/host-qt"
        elif tamper == "loader_name":
            first["soname"] = "libInvented.so.1"
        else:
            first["soname"] = "libQt6Core.so.6"
            other = next(item for item in manifest["elf_inventory"]["files"] if item is not first)
            other["soname"] = "libQt6Core.so.6"
        records = {item["sha256"]: item for item in manifest["elf_inventory"]["files"]}
        monkeypatch.setattr(deb, "parse_elf", lambda data: {key: records[hashlib.sha256(data).hexdigest()][key]
                            for key in ("needed", "soname", "rpath", "runpath", "version_needed", "version_defined")})
    else:
        output = stage / "receipt.json"
    manifest_path.write_text(json.dumps(manifest))
    def forbidden(*args, **kwargs):
        pytest.fail("Debian owner invoked before stage refusal")
    with pytest.raises(ValueError):
        deb.dependencies(stage, output, runner=forbidden)
    assert not output.exists()


@pytest.mark.parametrize("case", ["host_qt", "mutation", "malformed", "timeout"])
def test_success_output_cannot_hide_host_qt_or_mutation(tmp_path, monkeypatch, case):
    stage = fixture_stage(tmp_path, monkeypatch)
    owner = DebianOwner()
    def runner(command, **kwargs):
        result = owner(command, **kwargs)
        if any(arg.startswith("-O") for arg in command):
            if case == "host_qt":
                Path(next(arg[2:] for arg in command if arg.startswith("-O"))).write_text("shlibs:Depends=libqt6core6 (>= 6.8)\n")
            elif case == "malformed":
                Path(next(arg[2:] for arg in command if arg.startswith("-O"))).write_text("unexpected analysis output\n")
            elif case == "timeout":
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            else:
                (stage / "proof/native.json").write_text("changed after analysis")
        return result
    with pytest.raises((ValueError, subprocess.TimeoutExpired)):
        deb.dependencies(stage, tmp_path / "depends.json", runner=runner)
    assert not (tmp_path / "depends.json").exists()


def test_failed_analysis_retains_full_output_but_reports_bounded_tail(tmp_path, monkeypatch):
    stage = fixture_stage(tmp_path, monkeypatch)
    owner = DebianOwner()
    stdout = "verbose " * 20000
    stderr = "early diagnostic\n" + "long error " * 2000 + "final error"
    def runner(command, **kwargs):
        if command[-1] == "--version":
            return owner(command, **kwargs)
        raise subprocess.CalledProcessError(7, command, output=stdout, stderr=stderr)
    output = tmp_path / "depends.json"
    with pytest.raises(RuntimeError) as caught:
        deb.dependencies(stage, output, runner=runner)
    failure_path = tmp_path / "depends.json.failure.json"
    failure = json.loads(failure_path.read_text())
    assert failure["kind"] == "linux_deb_dependency_failure" and failure["returncode"] == 7
    assert failure["stdout"] == stdout and failure["stderr"] == stderr
    assert failure["stage_manifest_sha256"] == hashlib.sha256((stage / "stage_manifest.json").read_bytes()).hexdigest()
    assert str(failure_path) in str(caught.value) and "final error" in str(caught.value)
    assert len(str(caught.value)) < 4500 and "verbose verbose" not in str(caught.value)
    assert not output.exists()
    with pytest.raises(FileExistsError, match="failure receipt"):
        deb.dependencies(stage, output, runner=lambda *a, **k: pytest.fail("command ran"))


@pytest.mark.parametrize("context", ["absent", "existing", "appeared"])
def test_reported_nuitka_wheel_stale_origin_path_has_bounded_warning(tmp_path, monkeypatch, capsys, context):
    stage = fixture_stage(tmp_path, monkeypatch)
    manifest_path = stage / "stage_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    pyside = next(item for item in manifest["elf_inventory"]["files"] if item["path"] == "libpyside6.abi3.so.6.12")
    pyside["rpath"] = "$ORIGIN/../shiboken6/" if context != "appeared" else "$ORIGIN/../../../../../shiboken6/"
    facts = {item["sha256"]: {key: item[key] for key in
             ("needed", "soname", "rpath", "runpath", "version_needed", "version_defined")}
             for item in manifest["elf_inventory"]["files"]}
    monkeypatch.setattr(deb, "parse_elf", lambda data: facts[hashlib.sha256(data).hexdigest()])
    manifest_path.write_text(json.dumps(manifest))
    outside = stage / "usr/lib/srpss-dashboard/shiboken6" if context != "appeared" else tmp_path / "shiboken6"
    if context == "existing":
        outside.mkdir()
        # The directory is already in the recorded stage, so refusal must be
        # about provider context rather than an unrelated inventory mismatch.
        inventory = packages.file_inventory(stage)
        inventory.pop("stage_manifest.json")
        manifest["stage_inventory"] = inventory
        manifest_path.write_text(json.dumps(manifest))
    owner = DebianOwner()
    def runner(command, **kwargs):
        result = owner(command, **kwargs)
        if context == "appeared" and any(arg.startswith("-O") for arg in command):
            outside.mkdir()
            # Outside the complete stage, so only the provider-context recheck
            # can catch it; immutable payload/stage hashes remain identical.
        return result
    output = tmp_path / "depends.json"
    if context != "absent":
        with pytest.raises(ValueError):
            deb.dependencies(stage, output, runner=runner)
        assert not output.exists()
        if context == "existing":
            assert owner.commands == []
    else:
        receipt = deb.dependencies(stage, output, runner=runner)
        assert receipt["warnings"][0]["value"] == "$ORIGIN/../shiboken6/"
        assert receipt["warnings"][0]["resolved_directory"] == str(outside)
        assert all(arg != f"-l{outside}" for arg in owner.commands[-1])
        assert "WARNING libpyside6.abi3.so.6.12" in capsys.readouterr().err
