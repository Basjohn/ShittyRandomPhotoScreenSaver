"""Contract tests for Linux build invocation; no CMake or native compilation."""
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from native.core import build_linux as entry


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(entry.sys, 'platform', 'linux')
    monkeypatch.setattr(entry.platform, 'machine', lambda: 'x86_64')
    monkeypatch.setattr(entry.os, 'access', lambda *_: True)
    base = tmp_path / 'with spaces'
    venv, sdk, build = (base / name for name in ('python venv', 'sdk root', 'build dir'))
    for p in (venv / 'bin/python', venv / 'lib/site-packages/PySide6/qsb', sdk / 'venv/bin/ninja',
              sdk / 'qt/lib/cmake/Qt6/Qt6Config.cmake', sdk / 'vulkan_headers/include/vulkan/vulkan.h'):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('fixture')
    for name in ('Core', 'Gui', 'Qml', 'Quick'):
        for suffix in ('', 'Private'):
            package = f'Qt6{name}{suffix}'
            p = sdk / 'qt/lib/cmake' / package / f'{package}Config.cmake'
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('fixture')
    return build, venv, sdk


def test_configure_then_build_preserves_space_paths_and_explicit_sdk(inputs, monkeypatch):
    build, venv, sdk = inputs
    calls = []
    def run(argv, **kw):
        calls.append((argv, kw))
        return SimpleNamespace(stdout=str(venv / 'lib/site-packages/PySide6/qsb') + '\n')
    monkeypatch.setattr(entry.subprocess, 'run', run)
    entry.build(*inputs)
    assert len(calls) == 3 and all(k['check'] for _, k in calls)
    configure = calls[1][0]
    assert configure[:3] == ['cmake', '-S', str(entry.SOURCE)]
    assert ['-B', str(build), '-G', 'Ninja'] == configure[3:7]
    assert f'-DCMAKE_MAKE_PROGRAM={sdk / "venv/bin/ninja"}' in configure
    assert f'-DCMAKE_PREFIX_PATH={sdk / "qt"}' in configure
    assert f'-DPython_EXECUTABLE={venv / "bin/python"}' in configure
    assert f'-DCORE_QSB={venv / "lib/site-packages/PySide6/qsb"}' in configure
    assert f'-DCORE_VULKAN_INCLUDE={sdk / "vulkan_headers/include"}' in configure
    assert '-DCMAKE_BUILD_TYPE=Release' in configure and '-DCMAKE_SKIP_BUILD_RPATH=ON' in configure
    assert '-DOpenGL_GL_PREFERENCE=LEGACY' in configure
    assert calls[2][0] == ['cmake', '--build', str(build)]


@pytest.mark.parametrize('failure', [1, 2])
def test_failure_stops_and_returns_child_status(inputs, monkeypatch, capsys, failure):
    calls = []
    def run(argv, **kw):
        calls.append(argv)
        if len(calls) == failure + 1:
            raise subprocess.CalledProcessError(19, argv)
        return SimpleNamespace(stdout=str(inputs[1] / 'lib/site-packages/PySide6/qsb'))
    monkeypatch.setattr(entry.subprocess, 'run', run)
    code = entry.main(['--build-dir', str(inputs[0]), '--venv', str(inputs[1]), '--sdk-root', str(inputs[2])])
    assert code == 19 and len(calls) == failure + 1
    assert 'FAILED' in capsys.readouterr().err


def test_missing_inputs_and_unsupported_platform_stop_before_subprocess(inputs, monkeypatch):
    monkeypatch.setattr(entry.subprocess, 'run', lambda *a, **k: pytest.fail('subprocess must not run'))
    (inputs[2] / 'vulkan_headers/include/vulkan/vulkan.h').unlink()
    with pytest.raises(ValueError, match='Vulkan headers'):
        entry.build(*inputs)
    monkeypatch.setattr(entry.sys, 'platform', 'win32')
    with pytest.raises(ValueError, match='Linux x86_64'):
        entry.build(*inputs)


def test_qsb_outside_venv_refuses_before_configure(inputs, monkeypatch, tmp_path, capsys):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(stdout=str(tmp_path / 'outside' / 'qsb'))
    monkeypatch.setattr(entry.subprocess, 'run', run)
    code = entry.main(['--build-dir', str(inputs[0]), '--venv', str(inputs[1]), '--sdk-root', str(inputs[2])])
    assert code == 1 and len(calls) == 1
    assert 'outside requested venv' in capsys.readouterr().err


def test_qsb_discovery_failure_propagates_before_configure(inputs, monkeypatch, capsys):
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        raise subprocess.CalledProcessError(23, argv, stderr='PySide unavailable')
    monkeypatch.setattr(entry.subprocess, 'run', run)
    code = entry.main(['--build-dir', str(inputs[0]), '--venv', str(inputs[1]), '--sdk-root', str(inputs[2])])
    assert code == 23 and len(calls) == 1
    error = capsys.readouterr().err
    assert 'FAILED' in error and 'PySide unavailable' in error
