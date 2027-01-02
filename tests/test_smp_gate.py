"""The music player's gate (``core/smp.py``) and how a module of the audio core is found, refused and loaded, the player's two
behind it (``core/audio/core_module.py``, ``smp/audio/loader.py``)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from core import smp as gate
from core.audio import core_module
from smp.audio import loader

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = {**{name: ROOT / folder for name, folder in loader.FOLDERS.items()}, core_module.APP_SOUND: core_module.app_sound_folder()}
SUFFIX, ABI = core_module.SUFFIX, core_module.EXPECTED_ABI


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
    shut. ``core.smp`` is the gate and the one door behind it, by a name that no build follows. Control: the same search
    finds the player's own imports."""
    from tools import frozen_build_audit as audit

    def importers(*where: str, named: str = r"^\s*(from|import) smp(\.|\s|$)|_srpss_audio_(core|listener)") -> list[str]:
        found = subprocess.run(["git", "grep", "--untracked", "-l", "-E", named, "--", *where],
                               cwd=ROOT, capture_output=True, text=True)
        assert found.returncode in (0, 1), found.stderr
        return found.stdout.split()

    product = [*audit._SOURCE_ROOTS, *(name for name in audit._ROOT_SOURCES if name.endswith(".py"))]
    assert "smp" not in audit._SOURCE_ROOTS and importers(*product) == []
    assert importers(*product, named=r"[\"']smp(\.|[\"'])") == ["core/music_link/words.py", "core/smp.py"]     # the first is the chosen player's name
    assert "smp/audio/loader.py" in importers("smp")


@pytest.mark.parametrize("flag", (False, True), ids=("ordinary", "control: --smp"))
def test_an_ordinary_run_has_nothing_of_the_player_in_it(flag):
    """In a process of its own: the Visualizers' engine, its worker's session and the owner's side are loaded, and the door is
    asked. With the gate shut it refuses and no module of the player was touched."""
    code = """
import sys
from core import smp
from core.visualizer_engine import engine_worker
from widgets.spotify_visualizer import audio_worker, beat_engine, engine_worker_link, logical_edges, quick_display_visualizer_owner
try:
    said = smp.player_sound("srpss_audio_x").name
except RuntimeError as refused:
    said = str(refused)
print(said, [name for name in sys.modules if name == "smp" or name.startswith("smp.")])
"""
    done = subprocess.run([sys.executable, "-c", code, *[gate.SMP_FLAG] * flag], cwd=ROOT, capture_output=True, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    said, loaded = done.stdout.strip().splitlines()[-1].split(" [")
    assert ("smp.audio.visualizer_sound" in loaded) is flag and (loaded == "]") is not flag and (gate.SMP_FLAG in said) is not flag


def test_a_closed_gate_loads_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["main.py"])
    (tmp_path / f"{loader.MODULE_NAME}{SUFFIX}").write_bytes(b"never read")
    with pytest.raises(loader.AudioCoreUnavailable, match=gate.SMP_FLAG):
        loader.load(tmp_path)


@pytest.mark.parametrize("name", INSTALLED)
def test_a_missing_doubled_or_broken_file_is_one_reason(monkeypatch, tmp_path, name):
    monkeypatch.delitem(sys.modules, name, raising=False)
    for other in INSTALLED:                            # the one is never taken for the other
        if other != name:
            (tmp_path / f"{other}{SUFFIX}").write_bytes(b"")
    with pytest.raises(core_module.AudioCoreUnavailable, match="there is no"):
        core_module.load(name, tmp_path)
    file = tmp_path / f"{name}{SUFFIX}"
    file.write_bytes(b"not a library")
    with pytest.raises(core_module.AudioCoreUnavailable, match="cannot be loaded"):
        core_module.load(name, tmp_path)
    assert name not in sys.modules
    (tmp_path / f"{name}.other{SUFFIX}").write_bytes(b"")
    with pytest.raises(core_module.AudioCoreUnavailable, match="more than one"):
        core_module.load(name, tmp_path)


def test_a_product_has_the_apps_own_module_beside_the_package_and_a_checkout_where_it_was_built(monkeypatch):
    monkeypatch.setattr(core_module, "is_compiled_runtime", lambda: True)
    assert core_module.app_sound_folder() == ROOT / "core" / "audio"
    monkeypatch.setattr(core_module, "is_compiled_runtime", lambda: False)
    assert core_module.app_sound_folder() == ROOT / core_module.RELEASE / "app_sound"


def _info(file: Path, **changes) -> dict:
    return {"module": loader.MODULE_NAME, "version": "0", "abi": ABI, "py_limited_api": 0x030A0000,
            "module_path": str(file), **changes}


def test_only_the_asked_for_module_of_this_abi_is_used(opened, monkeypatch, tmp_path):
    file = tmp_path / f"{loader.MODULE_NAME}{SUFFIX}"
    other = tmp_path / "other"
    other.mkdir()
    for path in (file, other / file.name):
        path.write_bytes(b"")
    module = ModuleType(loader.MODULE_NAME)
    module.runtime_info = lambda: _info(file)
    monkeypatch.setitem(sys.modules, loader.MODULE_NAME, module)
    core = loader.load(tmp_path)
    assert core.module is module and core.abi == ABI and core.path == file
    for changes, reason in (({"abi": ABI + 1}, "ABI"), ({"abi": None}, "ABI"),
                            ({"module": "_srpss_native_core"}, "not the audio core"),
                            ({"module": loader.LISTENER_NAME}, "not the audio core"),
                            ({"py_limited_api": 0x7F000000}, "newer Python")):
        module.runtime_info = lambda changes=changes: _info(file, **changes)
        with pytest.raises(loader.AudioCoreUnavailable, match=reason):
            loader.load(tmp_path)
    module.runtime_info = lambda: _info(file)
    with pytest.raises(loader.AudioCoreUnavailable, match="another audio core already"):
        loader.load(other)


@pytest.mark.parametrize("name", INSTALLED)
def test_the_installed_modules_pass_their_own_check(tmp_path, name):
    """In a process of its own: the check looks for a module that is not loaded yet."""
    if not INSTALLED[name].is_dir():
        pytest.skip(f"this checkout has no {name} ({INSTALLED[name]})")
    done = subprocess.run([sys.executable, str(ROOT / "native/audio/check.py"), *[gate.SMP_FLAG] * (name in loader.FOLDERS), "--module",
                           name, "--module-dir", str(INSTALLED[name]), "--json", str(tmp_path / "check.json")], cwd=ROOT, capture_output=True, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stdout + done.stderr
