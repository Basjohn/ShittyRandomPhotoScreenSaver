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


@pytest.mark.parametrize("in_flight", (2, 0))
def test_the_app_waits_for_no_compile_at_its_end(monkeypatch, in_flight):
    from core import process_end
    from rendering.quick import bootstrap

    ends: list = []
    pipelines = SimpleNamespace(in_flight=lambda: in_flight)
    monkeypatch.setattr(bootstrap._owner, "core", SimpleNamespace(pipelines=pipelines))
    monkeypatch.setattr(process_end, "end_without_unloading", lambda why, code: ends.append(code))
    bootstrap.leave_compiles_behind(0)
    assert ends == ([0] if in_flight else [])


def test_the_saver_ends_the_preparer_of_its_own_lists(monkeypatch, tmp_path):
    from core.shader_preparation import ending
    from rendering.quick import bootstrap, shader_notes

    told: list = []
    monkeypatch.setattr(ending, "end_preparer", lambda folder: told.append(folder) or True)
    monkeypatch.setattr(bootstrap._owner, "core", SimpleNamespace(pipeline_cache_directory=lambda: str(tmp_path)))
    shader_notes.end_the_preparer()
    assert told == [tmp_path / shader_notes.FOLDER]
    monkeypatch.setattr(bootstrap._owner, "core", None)         # the degraded display has none
    shader_notes.end_the_preparer()
    assert len(told) == 1
