"""Fail-closed dependency matching uses file facts, without loading test images."""
from dataclasses import replace

import pytest

from rendering.native.elf_check import ElfFacts
from rendering.native.linux_runtime import MappedLibrary, dependency_problems


def _facts(name=None, needed=(), requirements=None, definitions=()):
    return ElfFacts(tuple(needed), name, None, None, requirements or {}, frozenset(definitions))


@pytest.fixture
def context(tmp_path):
    qt = tmp_path / 'libQt6Core.so.6'
    libc = tmp_path / 'libc.so.6'
    qt.touch()
    libc.touch()
    loaded = (MappedLibrary(qt, '1000-2000', _facts(qt.name, [libc.name], {libc.name: frozenset({'GLIBC_2.35'})})),
              MappedLibrary(libc, '3000-4000', _facts(libc.name, definitions=['GLIBC_2.35'])))
    return _facts(needed=[qt.name]), loaded, {qt.name: qt}


def test_already_mapped_dependency_closure_passes(context):
    assert dependency_problems(*context) == []


def test_missing_transitive_dependency_refuses(context):
    candidate, loaded, expected = context
    assert any('libc.so.6' in error for error in dependency_problems(candidate, loaded[:1], expected))


def test_duplicate_same_file_mapping_refuses(context):
    candidate, loaded, expected = context
    duplicate = replace(loaded[0], address='5000-6000')
    assert any('found 2' in error for error in dependency_problems(candidate, (*loaded, duplicate), expected))


def test_required_version_absence_refuses(context):
    candidate, loaded, expected = context
    incompatible = replace(loaded[1], facts=_facts('libc.so.6', definitions=['GLIBC_2.34']))
    assert any('GLIBC_2.35' in error for error in dependency_problems(candidate, (loaded[0], incompatible), expected))


def test_wrong_or_missing_qt_origin_refuses(context, tmp_path):
    candidate, loaded, expected = context
    wrong = tmp_path / 'another-qt'
    wrong.touch()
    assert any('expected bound PySide' in error for error in dependency_problems(candidate, loaded, {next(iter(expected)): wrong}))
    assert dependency_problems(candidate, loaded, {})


def test_unreadable_required_image_is_not_guessed(context):
    candidate, loaded, expected = context
    broken = replace(loaded[1], facts=None, error='changed mapped inode')
    assert any('changed mapped inode' in error for error in dependency_problems(candidate, (loaded[0], broken), expected))


def test_valid_provider_cannot_hide_an_uninspectable_competitor(context, tmp_path):
    candidate, loaded, expected = context
    for path in (loaded[1].path, tmp_path / 'unrelated-name-could-have-any-soname'):
        broken = MappedLibrary(path, '5000-6000', None, 'changed mapped inode')
        assert any('uninspectable' in error for error in dependency_problems(candidate, (*loaded, broken), expected))


def test_direct_path_dependency_refuses(context):
    _candidate, loaded, expected = context
    assert any('non-SONAME' in error for error in dependency_problems(_facts(needed=['/untrusted/library.so']), loaded, expected))


def test_cyclic_dependencies_terminate(context):
    candidate, loaded, expected = context
    cyclic = replace(loaded[1], facts=_facts('libc.so.6', ['libQt6Core.so.6'], definitions=['GLIBC_2.35']))
    assert dependency_problems(candidate, (loaded[0], cyclic), expected) == []
