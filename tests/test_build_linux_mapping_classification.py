"""Portable proc-maps classification; fixtures do not load executable code."""
from pathlib import Path

import pytest

from rendering.native import linux_runtime as runtime


@pytest.fixture
def mapped_fixture(tmp_path, monkeypatch):
    image = tmp_path / 'fixture.so'
    image.write_bytes(b'\x7fELFfixture')
    inode = image.stat().st_ino
    interpreter = tmp_path / 'interpreter'
    interpreter.touch()
    def mapped_path(value):
        if str(value) == '/proc/self/exe':
            return interpreter
        if str(value).startswith('/fixture.so'):
            return Path(str(image) + str(value)[len('/fixture.so'):])
        return Path(value)
    monkeypatch.setattr(runtime, 'Path', mapped_path)
    monkeypatch.setattr(runtime.os, 'major', lambda _device: 1, raising=False)
    monkeypatch.setattr(runtime.os, 'minor', lambda _device: 2, raising=False)
    facts = runtime.ElfFacts((), 'libicudata.so.fixture', None, None, {}, frozenset())
    monkeypatch.setattr(runtime, 'parse_elf', lambda data: facts)
    maps = tmp_path / 'maps'
    return '/fixture.so', inode, facts, maps


def test_deleted_nonexecutable_data_does_not_become_an_uninspectable_library(mapped_fixture):
    image, inode, facts, maps = mapped_fixture
    maps.write_text(f'1000-2000 rw-s 00000000 01:02 {inode} {image} (deleted)\n')
    assert runtime.mapped_libraries(maps, mapped_header=lambda _address: b'\x01\0\0\0') == ()


def test_readonly_headers_follow_executable_group_and_preserve_duplicate_images(mapped_fixture):
    image, inode, facts, maps = mapped_fixture
    maps.write_text(f'1000-2000 r--p 00000000 01:02 {inode} {image}\n'
                    f'2000-3000 r-xp 00001000 01:02 {inode} {image}\n'
                    f'5000-6000 r--p 00000000 01:02 {inode} {image}\n')
    loaded = runtime.mapped_libraries(maps, mapped_header=lambda _: pytest.fail('executable groups must not inspect mapped headers'))
    assert [entry.address for entry in loaded] == ['1000-2000', '5000-6000']
    assert all(entry.facts is facts and entry.error is None and entry.sha256 for entry in loaded)
    candidate = runtime.ElfFacts((facts.soname,), None, None, None, {}, frozenset())
    assert any('found 2' in error for error in runtime.dependency_problems(candidate, loaded, {facts.soname: loaded[0].path}))


@pytest.mark.parametrize('defect', ['deleted', 'escaped', 'inode'])
def test_uninspectable_executable_group_is_still_refused(mapped_fixture, defect):
    image, inode, _facts, maps = mapped_fixture
    suffix = {'deleted': ' (deleted)', 'escaped': r'\012', 'inode': ''}[defect]
    observed_inode = inode + (defect == 'inode')
    maps.write_text(f'1000-2000 r--p 00000000 01:02 {observed_inode} {image}{suffix}\n'
                    f'2000-3000 r-xp 00001000 01:02 {observed_inode} {image}{suffix}\n')
    loaded = runtime.mapped_libraries(maps, mapped_header=lambda _: pytest.fail('executable groups must remain strict'))
    assert len(loaded) == 1 and loaded[0].error and loaded[0].facts is None


@pytest.mark.parametrize('header', [b'\x7fELF', b'', b'\x01', None])
def test_unavailable_data_requires_exact_positive_nonelf_observation(mapped_fixture, header):
    image, inode, _facts, maps = mapped_fixture
    maps.write_text(f'1000-2000 rw-s 00000000 01:02 {inode} {image} (deleted)\n')
    def read(_address):
        if header is None:
            raise PermissionError('fixture denied')
        return header
    loaded = runtime.mapped_libraries(maps, mapped_header=read)
    assert len(loaded) == 1 and loaded[0].error


def test_readable_data_only_elf_provider_is_retained(mapped_fixture):
    # ICU's required libicudata provider has no executable segment.
    image, inode, facts, maps = mapped_fixture
    maps.write_text(f'1000-2000 r--p 00000000 01:02 {inode} {image}\n')
    loaded = runtime.mapped_libraries(maps, mapped_header=lambda _: pytest.fail('readable ELF uses file identity'))
    assert len(loaded) == 1 and loaded[0].facts is facts and loaded[0].sha256
    candidate = runtime.ElfFacts((facts.soname,), None, None, None, {}, frozenset())
    assert runtime.dependency_problems(candidate, loaded, {facts.soname: loaded[0].path}) == []


def test_nonexecutable_inode_mismatch_cannot_be_ignored_by_memory_probe(mapped_fixture):
    image, inode, _facts, maps = mapped_fixture
    maps.write_text(f'1000-2000 r--p 00000000 01:02 {inode + 1} {image}\n')
    loaded = runtime.mapped_libraries(maps, mapped_header=lambda _: pytest.fail('identity mismatch remains strict'))
    assert len(loaded) == 1 and loaded[0].error


def test_each_unavailable_header_is_observed_independently(mapped_fixture):
    image, inode, _facts, maps = mapped_fixture
    maps.write_text(f'1000-2000 rw-s 00000000 01:02 {inode} {image} (deleted)\n'
                    f'5000-6000 rw-s 00000000 01:02 {inode} {image} (deleted)\n')
    loaded = runtime.mapped_libraries(maps, mapped_header=lambda address: b'data' if address.startswith('1000') else b'\x7fELF')
    assert len(loaded) == 1 and loaded[0].address == '5000-6000' and loaded[0].error


def test_malformed_data_only_elf_cannot_use_nonelf_memory_escape(mapped_fixture, monkeypatch):
    image, inode, _facts, maps = mapped_fixture
    def malformed(_data):
        raise runtime.ElfFormatError('fixture malformed ELF')
    monkeypatch.setattr(runtime, 'parse_elf', malformed)
    maps.write_text(f'1000-2000 r--p 00000000 01:02 {inode} {image}\n')
    loaded = runtime.mapped_libraries(maps, mapped_header=lambda _: pytest.fail('malformed ELF remains strict'))
    assert len(loaded) == 1 and 'malformed ELF' in loaded[0].error
