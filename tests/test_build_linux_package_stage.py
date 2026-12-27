"""Stage graph and refusal proof with immutable fixtures; no native/frozen product executes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from tools import linux_build, linux_package_stage as packages


def payload_fixture(tmp_path):
    root = tmp_path / f"SRPSS-1.2.3-linux-{linux_build.PRODUCT}-x86_64"
    for relative in (linux_build.BINARY, "install.sh", "srpss.png", "resources/tutuogg.ogg",
                     "resources/jedimodeyall.mp3", "rendering/native/_srpss_native_core.abi3.so",
                     "rendering/native/remote_build_manifest.json", "rendering/native/product_native_identity.json",
                     "core/audio/_srpss_app_sound.abi3.so", "core/audio/remote_build_manifest.json",
                     "core/audio/product_native_identity.json",
                     "third_party_notices/README.txt", "third_party_notices/SRPSS/LICENSE.txt"):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"immutable fixture: " + relative.encode())
    for relative in ("themes", "presets/visualizer_modes"):
        (root / relative).mkdir(parents=True)
    return root


def validate(binary, report):
    assert not report.is_relative_to(binary.parent)
    assert not (report.parent.parent / "usr").exists(), "native proof must precede payload copying"
    report.write_text('{"ok":true}')
    return {"product_commit": "c" * 40, "native_commit": "d" * 40}


def inventory(root, *, readelf="readelf"):
    return {"schema_version": 1, "profile": linux_build.PRODUCT, "files": []}


@pytest.mark.parametrize("layout", ["deb", "appdir"])
def test_stage_graph_preserves_payload_and_hashes_wrappers(tmp_path, layout):
    payload = payload_fixture(tmp_path)
    before = packages.file_inventory(payload)
    output = tmp_path / "stage"
    receipt = packages.stage(payload, layout, output, validator=validate, inventory_reader=inventory)
    binary = linux_build.BINARY
    copied = output / "usr/lib" / binary / "payload"
    assert packages.file_inventory(payload) == before == packages.file_inventory(copied)
    assert receipt["payload_inventory"] == before and receipt["version"] == "1.2.3"
    assert receipt["version_source"] == "canonical_payload_directory_name"
    assert receipt["source_identity"]["product_commit"] == "c" * 40
    assert receipt["stage_only"] and not receipt["format_acceptance"]
    assert receipt["audit_only_entries"] == ["proof", "stage_manifest.json"]
    assert "proof" not in receipt["runtime_entries"]
    assert not (output / "DEBIAN").exists()
    deploy = copied.parent / "deploy.sh"
    assert deploy.read_text(encoding="utf-8") == linux_build.install_script(payload_relative="payload")
    assert (copied / "install.sh").read_bytes() == (payload / "install.sh").read_bytes()
    for relative, record in receipt["stage_inventory"].items():
        if record["type"] == "file":
            assert hashlib.sha256((output / relative).read_bytes()).hexdigest() == record["sha256"]
    for settings, mode in ((False, "/s"), (True, "/c")):
        desktop = output / "usr/share/applications" / f"{binary}{'-settings' if settings else ''}.desktop"
        assert f"Exec={binary} {mode}" in desktop.read_text()
        assert f"Icon={binary}" in desktop.read_text()
    assert (output / "usr/share/pixmaps" / f"{binary}.png").read_bytes() == (payload / "srpss.png").read_bytes()
    assert (output / "AppRun").exists() == (layout == "appdir")
    if layout == "appdir":
        assert (output / f"{binary}.desktop").exists() and (output / f"{binary}.png").exists()
    assert json.loads((output / "stage_manifest.json").read_text()) == receipt


@pytest.mark.parametrize("failure", ["existing", "inside", "assets", "probe", "mutation", "layout", "identity"])
def test_refusals_leave_no_stage_or_source_edits(tmp_path, failure):
    payload = payload_fixture(tmp_path)
    output = tmp_path / "stage"
    layout = "deb"
    validator = validate
    if failure == "existing":
        output.mkdir()
        (output / "operator").write_bytes(b"keep")
    elif failure == "inside":
        output = payload / "stage"
    elif failure == "assets":
        (payload / "srpss.png").unlink()
    elif failure == "layout":
        layout = "other"
    elif failure == "identity":
        renamed = tmp_path / "renamed"
        payload.rename(renamed)
        payload = renamed
    elif failure == "probe":
        def validator(*_args):
            raise ValueError("native proof refused")
    elif failure == "mutation":
        def validator(binary, report):
            binary.write_bytes(b"unexpected change")
            return validate(binary, report)
    before = packages.file_inventory(payload)
    with pytest.raises((ValueError, FileExistsError)):
        packages.stage(payload, layout, output, validator=validator, inventory_reader=inventory)
    if failure != "mutation":
        assert packages.file_inventory(payload) == before
    assert not output.exists() or (failure == "existing" and (output / "operator").read_bytes() == b"keep")
    assert not list(tmp_path.glob(".stage.stage-*"))


def test_relative_links_preserved_but_escaping_links_refused(tmp_path):
    payload = payload_fixture(tmp_path)
    link = payload / "resources/alias"
    try:
        link.symlink_to("tutuogg.ogg")
    except OSError:
        pytest.skip("symlink creation unavailable")
    output = tmp_path / "stage"
    packages.stage(payload, "deb", output, validator=validate, inventory_reader=inventory)
    copied = output / "usr/lib/srpss-dashboard/payload/resources/alias"
    assert copied.is_symlink() and os.readlink(copied) == "tutuogg.ogg"
    link.unlink()
    outside = tmp_path / "outside"
    outside.write_text("keep")
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="escaping"):
        packages.stage(payload, "deb", tmp_path / "bad", validator=validate, inventory_reader=inventory)
    assert not (tmp_path / "bad").exists() and outside.read_text() == "keep"


def test_template_accepts_only_canonical_relative_layouts():
    for value in ("../outside", "payload;touch something", "/tmp", ""):
        with pytest.raises(ValueError):
            linux_build.install_script(payload_relative=value)


def test_escaping_link_rejected_before_probe_even_without_link_privileges(tmp_path, monkeypatch):
    payload = payload_fixture(tmp_path)
    alias = payload / "resources/alias"
    alias.write_bytes(b"link fixture")
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == alias or original(path))
    monkeypatch.setattr(os, "readlink", lambda _path: "/outside/payload")
    def forbidden(*_args):
        pytest.fail("escaping input must be refused before probe or ELF inspection")
    with pytest.raises(ValueError, match="escaping"):
        packages.stage(payload, "deb", tmp_path / "stage", validator=forbidden, inventory_reader=forbidden)


def test_relocated_appdir_launcher_seeds_then_preserves_all_arguments(tmp_path):
    # Git Bash is an explicit local shell fixture, never WSL. Deployment-owner behavior has separate tests.
    bash = Path("C:/Program Files/Git/bin/bash.exe") if os.name == "nt" else Path(shutil.which("bash") or "/missing")
    if not bash.is_file():
        pytest.skip("non-WSL bash fixture unavailable")
    payload = payload_fixture(tmp_path)
    stage = tmp_path / "initial"
    packages.stage(payload, "appdir", stage, validator=validate, inventory_reader=inventory)
    relocated = tmp_path / "relocated with spaces"
    stage.rename(relocated)
    binary = linux_build.BINARY
    lib = relocated / "usr/lib" / binary
    # Real deployment template seeds an isolated fixture home; only flock is a local shell fixture.
    home = tmp_path / "fixture-home"
    home_shell = home.as_posix()
    if os.name == "nt":
        home_shell = "/" + home_shell[0].lower() + home_shell[2:]
    (lib / "payload" / binary).write_text('#!/usr/bin/env bash\nprintf "arg:%s\\n" "$@"\n', newline="\n")
    for path in (lib / "deploy.sh", lib / "payload" / binary):
        path.chmod(0o755)
    for args, expected in (([], ["/s"]), (["/c", "space arg", 'quote"arg'], ["/c", "space arg", 'quote"arg'])):
        import shlex
        invocation = tmp_path / "invoke.sh"
        invocation.write_text("#!/usr/bin/env bash\nexport HOME=" + shlex.quote(home_shell)
                              + "\nexport XDG_DATA_HOME=\"$HOME/data\"\nflock() { return 0; }; export -f flock\nexec "
                              + " ".join(shlex.quote(item) for item in
                              [str(relocated / "AppRun").replace("\\", "/"), *args]) + "\n", encoding="utf-8", newline="\n")
        result = subprocess.run([str(bash), str(invocation)], capture_output=True, text=True,
                                timeout=10, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        assert result.returncode == 0, result.stderr
        assert [line for line in result.stdout.splitlines() if line.startswith("arg:")] == [f"arg:{arg}" for arg in expected]
        assert (home / "data/SRPSS/themes").is_dir() and (home / "data/SRPSS/presets/visualizer_modes").is_dir()
        assert (home / "data/SRPSS/sounds/tutuogg.ogg").read_bytes() == (payload / "resources/tutuogg.ogg").read_bytes()
        assert not (home / ".local/opt").exists(), "package launcher must seed, never install another app copy"


def test_atomic_publish_refuses_destination_created_after_validation(tmp_path):
    payload = payload_fixture(tmp_path)
    output = tmp_path / "stage"
    def validator(binary, report):
        result = validate(binary, report)
        output.mkdir()
        return result
    with pytest.raises(OSError):
        packages.stage(payload, "deb", output, validator=validator, inventory_reader=inventory)
    assert output.is_dir() and list(output.iterdir()) == []
    assert not list(tmp_path.glob(".stage.stage-*"))


def test_private_readelf_is_forwarded_without_environment_configuration(tmp_path):
    payload = payload_fixture(tmp_path)
    observed = []
    def inspect(root, *, readelf):
        observed.append(readelf)
        return inventory(root, readelf=readelf)
    packages.stage(payload, "deb", tmp_path / "stage", readelf="private/readelf-wrapper",
                   validator=validate, inventory_reader=inspect)
    assert observed == ["private/readelf-wrapper"]
