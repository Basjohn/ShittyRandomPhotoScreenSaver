"""A process that must not unload its libraries ends itself, with the exit code it would have had (``core/process_end.py``)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]

ENDS_ITSELF = r'''
import atexit, sys
sys.path.insert(0, sys.argv[1])
from core import process_end
atexit.register(lambda: print("the last thing it had to do"))
process_end.end_without_unloading("a compile still runs", int(sys.argv[2]))
raise SystemExit(99)                    # what any other process would end with
'''


@pytest.mark.parametrize("code", (0, 1, 3))
def test_it_ends_with_its_true_exit_code_after_everything_else(code):
    """0 and 1 among them: ``os.kill`` made Ctrl events of those on Windows, so they were refused before."""
    ended = subprocess.run([sys.executable, "-c", ENDS_ITSELF, str(ROOT), str(code)], cwd=ROOT, text=True,
                           capture_output=True, timeout=60)
    assert ended.returncode == code and ended.stdout.strip() == "the last thing it had to do", ended.stderr


@pytest.mark.parametrize("in_flight, waiting", ((2, 0), (0, 1), (0, 0)))
def test_the_app_waits_for_no_compile_at_its_end(monkeypatch, in_flight, waiting):
    """One that waits counts as well: between two of them a compile thread has none."""
    from core import process_end
    from rendering.quick import bootstrap

    ends: list = []
    pipelines = SimpleNamespace(in_flight=lambda: in_flight)
    monkeypatch.setattr(bootstrap._owner, "core", SimpleNamespace(pipelines=pipelines,
                                                                  compiles_waiting=lambda: waiting))
    monkeypatch.setattr(process_end, "end_without_unloading", lambda why, code: ends.append(code))
    bootstrap.leave_compiles_behind(0)
    assert ends == ([0] if in_flight or waiting else [])


def test_the_preparer_is_gone_before_the_app_takes_its_instance(monkeypatch, tmp_path, qapp):
    """The driver's store is one process's at a time, from its Vulkan instance on: a later end leaves the whole run without
    what was prepared."""
    from core.shader_preparation import ending, holding
    from rendering.quick import bootstrap, shader_notes

    order: list = []
    monkeypatch.setattr(ending, "end_preparer", lambda folder: order.append(folder) or True)
    monkeypatch.setattr(holding, "hold", lambda folder, program, **_how: order.append("name") or True)

    def vulkan_instance():
        order.append("instance")
        return {"ok": False, "error": "far enough"}

    core = SimpleNamespace(pipeline_cache_directory=lambda: str(tmp_path), vulkan_instance=vulkan_instance)
    owner = SimpleNamespace(**vars(bootstrap._owner))
    owner.backend, owner.started, owner.quit_edge_connected = bootstrap.QuickBackend("vulkan", "vulkan", ""), False, True
    monkeypatch.setattr(bootstrap, "_owner", owner)
    monkeypatch.setattr(bootstrap, "_fall_back_before_any_window", lambda reason: None)
    monkeypatch.setattr(bootstrap, "_refuse_linux_start", lambda *args: None)
    bootstrap.start_quick_backend(load_core=lambda: core, before_instance=shader_notes.take_the_name)
    assert order == [tmp_path / shader_notes.FOLDER, "name", "instance"]


def test_a_preparer_that_was_not_listening_yet_and_took_the_name_first_is_ended_after_all(monkeypatch, tmp_path):
    """The app calls a moment before it listens, and it takes the name a moment before the app does."""
    import subprocess
    import sys
    from pathlib import Path

    from core.shader_preparation import ending, holding
    from rendering.quick import shader_notes

    root, folder = Path(__file__).resolve().parents[1], tmp_path / shader_notes.FOLDER
    monkeypatch.setattr("core.shader_preparation.program.program_name", lambda: "python.exe")
    preparers: list = []
    end_preparer = ending.end_preparer

    def too_early(where):
        if preparers:
            return end_preparer(where)
        preparers.append(subprocess.Popen(
            [sys.executable, str(root / "tests" / "shader_preparer_child.py"), str(folder), "compile", "60000", "1"],
            cwd=root, stdout=subprocess.PIPE, text=True))
        while "recipe" not in preparers[0].stdout.readline():                    # it has the name and compiles
            assert preparers[0].poll() is None
        return False

    monkeypatch.setattr(ending, "end_preparer", too_early)
    try:
        shader_notes.take_the_name(SimpleNamespace(pipeline_cache_directory=lambda: str(tmp_path)))
        assert holding.holds(folder, "python.exe") and preparers[0].wait(5.0) is not None
    finally:
        preparers[0].kill()


def test_a_preparer_that_cannot_be_told_never_costs_the_start(monkeypatch, tmp_path):
    from core.shader_preparation import ending
    from rendering.quick import shader_notes

    def refuses(_folder):
        raise PermissionError

    monkeypatch.setattr(ending, "end_preparer", refuses)
    shader_notes.take_the_name(SimpleNamespace(pipeline_cache_directory=lambda: str(tmp_path)))
