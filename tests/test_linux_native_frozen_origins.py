"""Explicit measured Nuitka layout selection; actual frozen execution is a separate gate."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.native import linux_runtime as runtime
from rendering.native.elf_check import ElfFormatError


@pytest.mark.parametrize('mismatch', [None, 'executable', 'pyside'])
def test_nuitka_qt_roots_must_agree(tmp_path, monkeypatch, mismatch):
    import PySide6

    dist = tmp_path / 'dist'
    monkeypatch.setattr(runtime, '__compiled__', object(), raising=False)
    monkeypatch.setattr(runtime, '__file__', str(dist / 'rendering/native/linux_runtime.py'))
    executable = tmp_path / 'outside/app' if mismatch == 'executable' else dist / 'app'
    package = tmp_path / 'other/PySide6' if mismatch == 'pyside' else dist / 'PySide6'
    monkeypatch.setattr(runtime, 'sys', SimpleNamespace(executable=str(executable)))
    monkeypatch.setattr(PySide6, '__file__', str(package / '__init__.py'))
    if mismatch:
        with pytest.raises(ElfFormatError, match='frozen Qt roots disagree'):
            runtime.bound_pyside_origins()
    else:
        assert runtime.bound_pyside_origins() == {
            f'libQt6{name}.so.6': dist / f'libQt6{name}.so.6' for name in ('Core', 'Gui', 'Qml', 'Quick')}


def test_wheel_layout_remains_explicit():
    import PySide6

    prefix = Path(PySide6.__file__).resolve().parent / 'Qt/lib'
    assert all(path.parent == prefix for path in runtime.bound_pyside_origins().values())
