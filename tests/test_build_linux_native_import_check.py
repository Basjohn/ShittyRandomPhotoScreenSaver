"""Linux import-check report with a synthetic canonical loader; no native module or Qt app."""
import json
from pathlib import Path
from types import SimpleNamespace
from rendering.native.elf_check import ElfFacts

import pytest

from native.core.python import import_check
import rendering.native as native
import rendering.native.linux_runtime as linux_runtime


@pytest.fixture
def synthetic(tmp_path, monkeypatch):
    monkeypatch.setattr(import_check.sys, 'platform', 'linux')
    expected = {f'libQt6{name}.so.6': tmp_path / 'PySide6' / 'Qt' / 'lib' / f'libQt6{name}.so.6'
                for name in ('Core', 'Gui', 'Qml', 'Quick')}
    monkeypatch.setattr(linux_runtime, 'bound_pyside_origins', lambda: expected)
    info = {'platform': 'linux', 'architecture': 'x86_64', 'qt_compiled': 'test-qt',
            'qt_runtime': 'test-qt', 'with_quick': True, 'module_path': str(tmp_path / 'module.so'),
            'loaded_modules': {name: str(path) for name, path in expected.items()},
            'compiler': {'id': 'gcc'}, 'py_limited_api': 123, 'abi': 53}
    own = Path(info['module_path'])
    own.touch()
    mapped = linux_runtime.MappedLibrary(own, 'fixture', ElfFacts((), None, None, None, {}, frozenset()), sha256='a' * 64)
    monkeypatch.setattr(linux_runtime, 'mapped_libraries', lambda: (mapped,))
    calls = []
    def load(path):
        calls.append(path)
        return SimpleNamespace(info=info)
    monkeypatch.setattr(native, 'load', load)
    return info, calls, expected


def test_linux_report_uses_canonical_loader_and_native_info(tmp_path, synthetic):
    info, calls, _ = synthetic
    report = import_check.check(tmp_path, 'test-qt')
    assert report['ok'] and calls == [tmp_path]
    assert report['module_path'] == info['module_path'] and report['runtime_info'] == info
    assert report['module_sha256'] == 'a' * 64 and report['checks']['own mapped image'] is True
    assert report['runtime_info']['compiler'] == {'id': 'gcc'}
    assert report['runtime_info']['py_limited_api'] == 123 and report['runtime_info']['abi'] == 53


@pytest.mark.parametrize('field,value', [('qt_compiled', 'wrong'), ('qt_runtime', 'wrong'),
                                        ('platform', 'windows'), ('architecture', 'arm64'),
                                        ('with_quick', False)])
def test_linux_wrong_identity_refuses(tmp_path, synthetic, field, value):
    synthetic[0][field] = value
    assert not import_check.check(tmp_path, 'test-qt')['ok']


def test_linux_wrong_qt_origin_refuses(tmp_path, synthetic):
    info, _, expected = synthetic
    info['loaded_modules'][next(iter(expected))] = str(tmp_path / 'other' / next(iter(expected)))
    report = import_check.check(tmp_path, 'test-qt')
    assert not report['ok'] and report['checks'][f'{next(iter(expected))} from PySide6'] is False


def test_loader_refusal_is_loud_in_json(tmp_path, monkeypatch, capsys):
    def refuse(_path):
        raise native.NativeCoreUnavailable('synthetic refusal')
    monkeypatch.setattr(native, 'load', refuse)
    destination = tmp_path / 'receipt.json'
    assert import_check.main(['--module-dir', str(tmp_path), '--expect-qt', 'test-qt', '--json', str(destination)]) == 1
    report = json.loads(destination.read_text())
    assert not report['ok'] and 'synthetic refusal' in report['checks']['import']
    assert json.loads(capsys.readouterr().out) == report
