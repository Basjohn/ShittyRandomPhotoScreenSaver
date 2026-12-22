"""The music player's gate (``core/smp.py``) and the audio core's one importer (``smp/audio/loader.py``)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from core import smp as gate
from smp.audio import loader

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = ROOT / loader._FOLDER


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    monkeypatch.setattr(gate, "is_compiled_runtime", lambda: False)


def test_only_a_source_run_with_the_flag_opens_the_gate(monkeypatch):
    monkeypatch.setattr(gate, "is_compiled_runtime", lambda: False)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    assert not gate.is_smp_enabled()
    monkeypatch.setattr(sys, "argv", ["main.py", "--debug", "--smp"])
    assert gate.is_smp_enabled()
    monkeypatch.setattr(gate, "is_compiled_runtime", lambda: True)          # a Screensaver or Dashboard build
    assert not gate.is_smp_enabled()


def test_the_flag_changes_no_launch_mode(monkeypatch):
    import main

    for argv in ([], ["/s"], ["/c"]):
        monkeypatch.setattr(sys, "argv", ["main.py", *argv])
        plain = main.parse_screensaver_args()
        monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG, *argv])
        assert main.parse_screensaver_args() == plain


def test_nothing_outside_the_player_imports_it():
    """A product source that imported ``smp`` would carry the player into both products and load it with the gate
    shut. ``core.smp`` is the gate alone. Control: the same search finds the player's own imports."""
    from tools import frozen_build_audit as audit

    def importers(*where: str) -> list[str]:
        found = subprocess.run(["git", "grep", "--untracked", "-l", "-E",
                                r"^\s*(from|import) smp(\.|\s|$)|_srpss_audio_core", "--", *where],
                               cwd=ROOT, capture_output=True, text=True)
        assert found.returncode in (0, 1), found.stderr
        return found.stdout.split()

    product = [*audit._SOURCE_ROOTS, *(name for name in audit._ROOT_SOURCES if name.endswith(".py"))]
    assert "smp" not in audit._SOURCE_ROOTS and importers(*product) == []
    assert "smp/audio/loader.py" in importers("smp")


def test_a_closed_gate_loads_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["main.py"])
    (tmp_path / f"{loader.MODULE_NAME}{loader._SUFFIX}").write_bytes(b"never read")
    with pytest.raises(loader.AudioCoreUnavailable, match=gate.SMP_FLAG):
        loader.load(tmp_path)


def test_a_missing_doubled_or_broken_file_is_one_reason(opened, monkeypatch, tmp_path):
    monkeypatch.delitem(sys.modules, loader.MODULE_NAME, raising=False)
    with pytest.raises(loader.AudioCoreUnavailable, match="there is no"):
        loader.load(tmp_path)
    file = tmp_path / f"{loader.MODULE_NAME}{loader._SUFFIX}"
    file.write_bytes(b"not a library")
    with pytest.raises(loader.AudioCoreUnavailable, match="cannot be loaded"):
        loader.load(tmp_path)
    assert loader.MODULE_NAME not in sys.modules
    (tmp_path / f"{loader.MODULE_NAME}.other{loader._SUFFIX}").write_bytes(b"")
    with pytest.raises(loader.AudioCoreUnavailable, match="more than one"):
        loader.load(tmp_path)


def _info(file: Path, **changes) -> dict:
    return {"module": loader.MODULE_NAME, "version": "0", "abi": loader.EXPECTED_ABI, "py_limited_api": 0x030A0000,
            "module_path": str(file), **changes}


def test_only_the_asked_for_module_of_this_abi_is_used(opened, monkeypatch, tmp_path):
    file = tmp_path / f"{loader.MODULE_NAME}{loader._SUFFIX}"
    other = tmp_path / "other"
    other.mkdir()
    for path in (file, other / file.name):
        path.write_bytes(b"")
    module = ModuleType(loader.MODULE_NAME)
    module.runtime_info = lambda: _info(file)
    monkeypatch.setitem(sys.modules, loader.MODULE_NAME, module)
    core = loader.load(tmp_path)
    assert core.module is module and core.abi == loader.EXPECTED_ABI and core.path == file
    for changes, reason in (({"abi": loader.EXPECTED_ABI + 1}, "ABI"), ({"abi": None}, "ABI"),
                            ({"module": "_srpss_native_core"}, "not the audio core"),
                            ({"py_limited_api": 0x7F000000}, "newer Python")):
        module.runtime_info = lambda changes=changes: _info(file, **changes)
        with pytest.raises(loader.AudioCoreUnavailable, match=reason):
            loader.load(tmp_path)
    module.runtime_info = lambda: _info(file)
    with pytest.raises(loader.AudioCoreUnavailable, match="another audio core already"):
        loader.load(other)


@pytest.mark.skipif(not INSTALLED.is_dir(), reason="this checkout has no audio core (release/audio_module)")
def test_the_installed_module_passes_its_own_check(tmp_path):
    """In a process of its own: the check looks for a module that is not loaded yet."""
    done = subprocess.run([sys.executable, str(ROOT / "native/audio/check.py"), "--smp", "--module-dir", str(INSTALLED),
                           "--json", str(tmp_path / "check.json")], cwd=ROOT, capture_output=True, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stdout + done.stderr
