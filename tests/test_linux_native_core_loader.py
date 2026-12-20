"""Linux loader refusal/origin controls; no native candidate is executed or GPU created."""
from pathlib import Path
from types import SimpleNamespace
import importlib.machinery
import sys
import hashlib
import struct

import pytest

from rendering.native import linux_runtime as runtime, loader


def _inspectable_maps() -> tuple:
    """This process's mappings without the ones that cannot be inspected: the suite's own process runs a graphics
    backend whose WSL drivers report foreign inodes (20 Dec). Those refusals are proved in a Qt-only child
    (``test_linux_native_dependency_origins``); these tests prove the own-image and closure rules."""
    return tuple(image for image in _REAL_MAPS() if not image.error)


_REAL_MAPS = runtime.mapped_libraries


@pytest.fixture
def inspectable_maps(monkeypatch):
    monkeypatch.setattr(runtime, 'mapped_libraries', _inspectable_maps)


@pytest.fixture
def identity(tmp_path, monkeypatch):
    expected = runtime.bound_pyside_origins()
    images = _inspectable_maps()
    paths = {}
    for name in (*expected, 'libstdc++.so.6', 'libgcc_s.so.1', 'libc.so.6', 'libvulkan.so.1'):
        matches = [image for image in images if image.facts is not None and image.facts.soname == name]
        assert len(matches) <= 1
        if matches:
            paths[name] = str(matches[0].path)
    # Synthetic own-image observation; actual Qt/runtime dependencies remain independently read from this process.
    # No legitimate built module exists yet, so this does not claim actual native import or own-map execution.
    from tests.test_native_core_elf_check import _image
    data = _image()
    struct.pack_into('<q', data, 256 + 3 * 16, 21)  # no SONAME for the synthetic extension
    own = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    own.write_bytes(data)
    own_image = runtime.MappedLibrary(own, 'synthetic-own-image', runtime.parse_elf(data),
                                      sha256=hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(runtime, 'mapped_libraries', lambda: (*images, own_image))
    info = {'platform': 'linux', 'architecture': 'x86_64', 'module_path': str(own), 'module_path_error': None,
            'compiler': {'id': 'gcc', 'version': 'fixture compiler', 'major': 12, 'minor': 0, 'patch': 0},
            'stdlib_compiled': {'id': 'libstdc++', 'headers_release': 12, 'headers_date': 20240101, 'cxx11_abi': 1},
            'loaded_modules': {name: paths.get(name) for name in (*paths, 'libvulkan.so.1')},
            'loaded_module_status': {name: {'state': 'available' if name in paths else 'not_loaded'}
                                     for name in (*paths, 'libvulkan.so.1')},
            'loaded_module_candidates': {name: [{'path': paths[name], 'error': None}] if name in paths else []
                                         for name in (*paths, 'libvulkan.so.1')}}
    return own, info


def test_native_origin_consumer_with_synthetic_own_image_and_actual_mapped_qt(identity):
    own, info = identity
    assert runtime.module_problems(info, own) == []


@pytest.mark.parametrize('defect', ['own', 'qt', 'duplicate', 'missing', 'compiler', 'stdlib', 'platform'])
def test_native_metadata_cannot_disagree_with_independent_origins(identity, defect, tmp_path):
    own, info = identity
    qt = 'libQt6Quick.so.6'
    if defect == 'own':
        info['module_path'] = str(tmp_path / 'another.so')
    elif defect == 'qt':
        info['loaded_modules'][qt] = str(own.parent / 'libQt6Gui.so.6')
    elif defect == 'duplicate':
        info['loaded_module_candidates'][qt] *= 2
    elif defect == 'missing':
        del info['loaded_module_status'][qt]
    elif defect == 'compiler':
        info['compiler']['major'] = True
    elif defect == 'stdlib':
        info['stdlib_compiled']['id'] = 'unknown'
    else:
        info['platform'] = 'windows'
    assert runtime.module_problems(info, own)


@pytest.mark.parametrize('defect', ['absent', 'duplicate', 'wrong-hash', 'wrong-facts'])
def test_own_mapped_image_is_independently_required(identity, monkeypatch, defect):
    from dataclasses import replace
    own, info = identity
    images = runtime.mapped_libraries()
    own_image = images[-1]
    bad = {'absent': (), 'duplicate': (own_image, own_image),
           'wrong-hash': (replace(own_image, sha256='wrong'),),
           'wrong-facts': (replace(own_image, facts=replace(own_image.facts, soname='wrong.so')),)}[defect]
    monkeypatch.setattr(runtime, 'mapped_libraries', lambda: (*images[:-1], *bad))
    assert any('independently mapped native extension' in item for item in runtime.module_problems(info, own))


def test_bad_file_is_refused_before_any_candidate_import(tmp_path, monkeypatch):
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(b'not an ELF image')
    monkeypatch.delitem(sys.modules, loader.MODULE_NAME, raising=False)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module',
                        lambda *_: pytest.fail('candidate executed before preflight refused it'))
    with pytest.raises(loader.NativeCoreUnavailable, match='Linux runtime: file/dependency inspection failed'):
        loader.load(tmp_path)


def test_missing_dependency_is_refused_before_candidate_execution(tmp_path, monkeypatch, inspectable_maps):
    from tests.test_native_core_elf_check import _image
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(_image().replace(b'libc.so.6', b'lost.so.6'))
    monkeypatch.delitem(sys.modules, loader.MODULE_NAME, raising=False)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module',
                        lambda *_: pytest.fail('candidate executed before missing dependency was refused'))
    with pytest.raises(loader.NativeCoreUnavailable, match='lost.so.6: expected one already-mapped image'):
        loader.load(tmp_path)


def test_ambiguous_native_module_files_refuse_before_import(tmp_path, monkeypatch):
    for suffix in ('.abi3.so', '.so'):
        (tmp_path / f'{loader.MODULE_NAME}{suffix}').write_bytes(b'not loaded')
    monkeypatch.delitem(sys.modules, loader.MODULE_NAME, raising=False)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module',
                        lambda *_: pytest.fail('ambiguous candidate imported'))
    with pytest.raises(loader.NativeCoreUnavailable, match='ambiguous native core modules'):
        loader.load(tmp_path)


def test_package_and_directory_aliases_cannot_load_two_images(tmp_path, monkeypatch):
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(b'not loaded')
    packaged = SimpleNamespace(__file__=str(tmp_path / 'other.abi3.so'))
    monkeypatch.delitem(sys.modules, loader.MODULE_NAME, raising=False)
    monkeypatch.setitem(sys.modules, loader.PACKAGE_MODULE, packaged)
    with pytest.raises(loader.NativeCoreUnavailable, match='one copy of the module'):
        loader._import_module(tmp_path)
    packaged.__file__ = str(path)
    assert loader._import_module(tmp_path) is packaged


@pytest.mark.parametrize('cached', [False, True])
def test_default_package_path_also_refuses_multiple_candidates(tmp_path, monkeypatch, cached):
    monkeypatch.setattr(importlib.machinery, 'EXTENSION_SUFFIXES', ['.so'])
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    for suffix in ('.abi3.so', '.so'):
        (tmp_path / f'{loader.MODULE_NAME}{suffix}').write_bytes(b'not loaded')
    monkeypatch.delitem(sys.modules, loader.PACKAGE_MODULE, raising=False)
    if cached:
        monkeypatch.setitem(sys.modules, loader.PACKAGE_MODULE,
                            SimpleNamespace(__file__=str(tmp_path / f'{loader.MODULE_NAME}.abi3.so')))
    with pytest.raises(loader.NativeCoreUnavailable, match='ambiguous native core modules'):
        loader._module_file(None)


@pytest.mark.parametrize('default_origin', [None, '/wrong/default.so'])
def test_packaged_abi3_uses_explicit_file_when_frozen_finder_cannot_select_it(tmp_path, monkeypatch, default_origin):
    from types import ModuleType
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(b'fake extension, never executed')
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    monkeypatch.setattr(importlib.machinery, 'EXTENSION_SUFFIXES', ['.so'])
    for name in (loader.MODULE_NAME, loader.PACKAGE_MODULE):
        monkeypatch.setitem(sys.modules, name, None)
        monkeypatch.delitem(sys.modules, name)
    finder_calls, order = [], []
    def finder(name):
        finder_calls.append(name)
        return None if default_origin is None else SimpleNamespace(origin=default_origin)
    monkeypatch.setattr(importlib.util, 'find_spec', finder)
    monkeypatch.setattr(loader, '_bind_pyside6_qt', lambda: 'fixture Qt')
    monkeypatch.setattr(runtime, 'check_file', lambda candidate: order.append(('preflight', candidate)) or [])
    def create(self, spec):
        order.append(('create', spec.name))
        assert order[0] == ('preflight', path)
        assert spec.name == loader.PACKAGE_MODULE and Path(spec.origin) == path
        return ModuleType(spec.name)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module', create)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'exec_module',
                        lambda self, module: order.append(('execute', module.__name__)))
    def checked(module, qt, **kwargs):
        order.append(('ABI/Qt', qt))
        return SimpleNamespace(module=module, info={})
    monkeypatch.setattr(loader, 'checked', checked)
    monkeypatch.setattr(runtime, 'module_problems', lambda info, imported: order.append(('origins', imported)) or [])
    core = loader.load()
    assert core.module is sys.modules[loader.PACKAGE_MODULE]
    assert finder_calls == [] and [entry[0] for entry in order] == ['preflight', 'create', 'execute', 'ABI/Qt', 'origins']


def test_packaged_bad_elf_is_refused_before_create_with_frozen_suffixes(tmp_path, monkeypatch):
    (tmp_path / f'{loader.MODULE_NAME}.abi3.so').write_bytes(b'not ELF')
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    monkeypatch.setattr(importlib.machinery, 'EXTENSION_SUFFIXES', ['.so'])
    for name in (loader.MODULE_NAME, loader.PACKAGE_MODULE):
        monkeypatch.setitem(sys.modules, name, None)
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module',
                        lambda *_: pytest.fail('packaged image executed before ELF refusal'))
    with pytest.raises(loader.NativeCoreUnavailable, match='Linux runtime: file/dependency inspection failed'):
        loader.load()


@pytest.mark.parametrize('alias', [loader.MODULE_NAME, loader.PACKAGE_MODULE])
def test_packaged_path_validates_both_cached_aliases_before_import(tmp_path, monkeypatch, alias):
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(b'not executed')
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    for name in (loader.MODULE_NAME, loader.PACKAGE_MODULE):
        monkeypatch.setitem(sys.modules, name, None)
        monkeypatch.delitem(sys.modules, name)
    cached = SimpleNamespace(__file__=str(tmp_path / 'other.abi3.so'))
    monkeypatch.setitem(sys.modules, alias, cached)
    with pytest.raises(loader.NativeCoreUnavailable, match='one copy of the module'):
        loader._module_file(None)
    cached.__file__ = str(path)
    assert loader._module_file(None) == path and loader._import_module(None) is cached


@pytest.mark.parametrize('phase', ['create', 'execute'])
def test_failed_packaged_initializer_leaves_neither_alias(tmp_path, monkeypatch, phase):
    from types import ModuleType
    path = tmp_path / f'{loader.MODULE_NAME}.abi3.so'
    path.write_bytes(b'not executed')
    monkeypatch.setattr(loader, '__file__', str(tmp_path / 'loader.py'))
    for name in (loader.MODULE_NAME, loader.PACKAGE_MODULE):
        monkeypatch.setitem(sys.modules, name, None)
        monkeypatch.delitem(sys.modules, name)
    def create(self, spec):
        module = ModuleType(spec.name)
        if phase == 'create':
            sys.modules[loader.MODULE_NAME] = module
            raise ImportError('fixture create refusal')
        return module
    def execute(self, module):
        sys.modules[loader.MODULE_NAME] = module
        raise ImportError('fixture execute refusal')
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'create_module', create)
    monkeypatch.setattr(importlib.machinery.ExtensionFileLoader, 'exec_module', execute)
    with pytest.raises(ImportError, match='fixture'):
        loader._import_module(None)
    assert loader.MODULE_NAME not in sys.modules and loader.PACKAGE_MODULE not in sys.modules


def test_own_image_accepts_canonical_abi3_name_when_frozen_suffixes_omit_it(identity, monkeypatch):
    own, info = identity
    monkeypatch.setattr(importlib.machinery, 'EXTENSION_SUFFIXES', ['.so'])
    assert not any('independently mapped native extension' in problem for problem in runtime.module_problems(info, own))


def test_the_admitted_core_is_not_judged_again_by_what_the_process_maps_later(monkeypatch):
    """A process admits its core once: its dependencies were bound at the import, and what the process maps afterwards
    (dozen's ``/usr/lib/wsl/lib`` drivers, NGX's ``/memfd:`` copy of the DLSS runtime) cannot change them. Judging the
    whole process again refused the loaded core under the suite on Vulkan (20 Dec, Debian). Another file is still
    judged in full."""
    from tests._native_module import BUILT, MODULE_DIR, NOT_BUILT

    if not BUILT:
        pytest.skip(NOT_BUILT)
    first = loader.load(MODULE_DIR)
    later = runtime.MappedLibrary(Path('/memfd:/opt/later/libnvidia-ngx-dlss.so.1'), 'later-mapping', None,
                                  'ElfFormatError: deleted or escaped mapped path')
    images = runtime.mapped_libraries()
    monkeypatch.setattr(runtime, 'mapped_libraries', lambda: (*images, later))
    assert loader.load(MODULE_DIR).path == first.path
    with pytest.raises(loader.NativeCoreUnavailable, match='uninspectable mapped image'):
        loader._check_before_import(first.path)                 # a file not yet admitted meets the whole rule
