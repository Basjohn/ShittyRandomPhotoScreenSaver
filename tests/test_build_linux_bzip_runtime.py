"""Package-owned BZip input fixtures; no installed packages or ELF code execute."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.native import elf_check
from tools import linux_build as build
from tools import linux_deb_dependencies as deb


def source_fixture(tmp_path, monkeypatch, *, issue=None):
    package_root = tmp_path / "package"
    library = package_root / "lib/x86_64-linux-gnu/libbz2.so.1.0.4"
    copyright_path = package_root / "usr/share/doc/libbz2-1.0/copyright"
    library.parent.mkdir(parents=True)
    copyright_path.parent.mkdir(parents=True)
    library.write_bytes(b"verified package library")
    copyright_path.write_bytes(b"BZip2 source copyright and redistribution terms")
    files = [library, copyright_path]
    metadata = "libbz2-1.0:amd64\t1.0.8-6\tamd64\tbzip2\t1.0.8-6\tinstalled"
    checksums = "\n".join(hashlib.md5(path.read_bytes()).hexdigest() + "  " + path.relative_to(package_root).as_posix()
                          for path in files)
    facts = elf_check.ElfFacts(("libc.so.6",), "libbz2.so.1.0", None, None,
                              {"libc.so.6": frozenset({"GLIBC_2.4"})}, frozenset())
    if issue == "floor":
        facts = elf_check.ElfFacts(facts.needed, facts.soname, None, None,
                                  {"libc.so.6": frozenset({"GLIBC_2.36"})}, frozenset())
    elif issue == "needed":
        facts = elf_check.ElfFacts(("libsurprise.so.1",), facts.soname, None, None, {}, frozenset())
    elif issue == "soname":
        facts = elf_check.ElfFacts(facts.needed, "libother.so.1", None, None, {}, frozenset())
    if issue != "format":
        monkeypatch.setattr(elf_check, "parse_elf", lambda data: facts)
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        assert command[0] == "dpkg-query" and kwargs["check"] and kwargs["timeout"] > 0
        if command[1] == "-W":
            output = metadata.replace("amd64", "arm64") if issue == "architecture" else metadata
        elif command[1] == "-L":
            output = "\n".join(map(str, files))
            if issue == "ambiguous":
                other = library.with_name("libbz2.so.9")
                other.write_bytes(b"second distinct provider")
                output += "\n" + str(other)
        elif command[1] == "-S":
            output = f"{'other-package' if issue == 'ownership' else 'libbz2-1.0:amd64'}: {command[-1]}"
        else:
            assert command[1:] == ["--control-show", "libbz2-1.0:amd64", "md5sums"]
            output = checksums
            if issue == "checksum":
                library.write_bytes(b"changed installed package bytes")
        return SimpleNamespace(stdout=output)

    return {"runner": runner, "distribution_reader": lambda: {"ID": "debian", "VERSION_ID": "13"},
            "checksum_root": package_root}, calls, facts


def test_bundle_owned_bytes_license_and_separate_identity_receipt(tmp_path, monkeypatch):
    kwargs, calls, facts = source_fixture(tmp_path, monkeypatch)
    dist = tmp_path / "payload"
    dist.mkdir()
    identity = dist / "product_native_identity.json"
    identity.write_bytes(b"immutable compiled/native identity")
    receipt = build.bundle_bzip_runtime(dist, **kwargs)
    canonical = dist / "libbz2.so.1.0"
    assert canonical.read_bytes() == b"verified package library" and not canonical.is_symlink()
    assert not (dist / "libbz2.so.1").exists()          # only Qt's FFmpeg asked for that name
    assert (dist / "runtime_inputs/bzip2/copyright").read_bytes().startswith(b"BZip2")
    assert json.loads((dist / "runtime_inputs/bzip2/receipt.json").read_text()) == receipt
    assert receipt["source_package"] == "bzip2" and receipt["source_version"] == "1.0.8-6"
    assert receipt["distribution"] == {"id": "debian", "version": "13"}
    assert receipt["elf"]["soname"] == facts.soname
    assert identity.read_bytes() == b"immutable compiled/native identity"
    assert len(calls) == 5


@pytest.mark.parametrize("issue", ["floor", "needed", "soname", "format", "architecture", "ownership", "checksum", "ambiguous", "conflict"])
def test_unproven_runtime_input_refuses_before_payload_changes(tmp_path, monkeypatch, issue):
    kwargs, _, _ = source_fixture(tmp_path, monkeypatch, issue=issue)
    dist = tmp_path / "payload"
    dist.mkdir()
    if issue == "conflict":
        (dist / "runtime_inputs/bzip2").mkdir(parents=True)
        (dist / "runtime_inputs/bzip2/copyright").write_bytes(b"other existing file")
    before = {path.name: path.read_bytes() for path in dist.rglob("*") if path.is_file()}
    with pytest.raises(ValueError):
        build.bundle_bzip_runtime(dist, **kwargs)
    assert {path.name: path.read_bytes() for path in dist.rglob("*") if path.is_file()} == before


@pytest.mark.parametrize("case", ["refresh", "foreign", "replace_failure", "conflict"])
def test_existing_canonical_refresh_is_validated_atomic_and_last(tmp_path, monkeypatch, case):
    kwargs, _, facts = source_fixture(tmp_path, monkeypatch)
    previous = b"Nuitka transformed canonical BZip bytes"
    dist = tmp_path / "payload"
    dist.mkdir()
    canonical = dist / "libbz2.so.1.0"
    canonical.write_bytes(previous)
    receipt_path = dist / "runtime_inputs/bzip2/receipt.json"
    copyright_path = receipt_path.with_name("copyright")
    if case == "conflict":
        copyright_path.parent.mkdir(parents=True)
        copyright_path.write_bytes(b"other bytes")
    def parse(content):
        if content == previous and case == "foreign":
            return elf_check.ElfFacts(facts.needed, "libforeign.so.1", None, None, {}, frozenset())
        return facts
    monkeypatch.setattr(elf_check, "parse_elf", parse)
    replace = build.os.replace
    replaced = []
    def atomic_replace(source, destination):
        assert destination == canonical and canonical.read_bytes() == previous
        assert receipt_path.is_file() and copyright_path.is_file()
        assert Path(source).read_bytes() == b"verified package library"
        replaced.append(destination)
        if case == "replace_failure":
            raise OSError("injected atomic replacement failure")
        replace(source, destination)
    monkeypatch.setattr(build.os, "replace", atomic_replace)
    if case == "refresh":
        receipt = build.bundle_bzip_runtime(dist, **kwargs)
        assert receipt["previous_canonical_sha256"] == hashlib.sha256(previous).hexdigest()
        assert canonical.read_bytes() == b"verified package library"
        assert replaced == [canonical]
    else:
        with pytest.raises((ValueError, OSError)):
            build.bundle_bzip_runtime(dist, **kwargs)
        assert canonical.read_bytes() == previous and not receipt_path.exists()
        if case == "conflict":
            assert copyright_path.read_bytes() == b"other bytes"
        else:
            assert not (dist / "runtime_inputs").exists()
        assert replaced == ([canonical] if case == "replace_failure" else [])
    assert not list(dist.glob(".libbz2-refresh-*"))


@pytest.mark.parametrize("case", ["verified", "absent_alias", "changed_alias", "not_needed"])
def test_private_shlibs_alias_requires_needed_same_bytes_canonical_provider(tmp_path, case):
    payload = tmp_path / "payload"
    payload.mkdir()
    def record(path, soname, digest="a" * 64, needed=()):
        return {"path": path, "soname": soname, "sha256": digest, "needed": list(needed),
                "rpath": "$ORIGIN", "runpath": None}
    files = [record("libbz2.so.1.0", "libbz2.so.1.0"),
             record("libasks.so.63", "libasks.so.63", needed=() if case == "not_needed" else ("libbz2.so.1",))]
    if case != "absent_alias":
        files.append(record("libbz2.so.1", "libbz2.so.1.0", digest="b" * 64 if case == "changed_alias" else "a" * 64))
    if case == "changed_alias":
        with pytest.raises(ValueError, match="ambiguous|differs"):
            deb._private_inputs(payload, files, "srpss-dashboard")
    else:
        local, _, providers, _ = deb._private_inputs(payload, files, "srpss-dashboard")
        assert ("libbz2 1 srpss-dashboard\n" in local) == (case == "verified")
        assert "libbz2 1.0 srpss-dashboard\n" in local
        assert ("libbz2.so.1" in providers) == (case == "verified")
