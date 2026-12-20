"""The OpenGL fallback's own test files (``tests/opengl_process.py``) run in OpenGL processes of their own; every other
process runs the product default, Vulkan (``tests/conftest.py`` names no backend)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from tests import opengl_process

TESTS = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("run_chunked_backend_under_test", TESTS / "run_chunked.py")
run_chunked = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = run_chunked
_SPEC.loader.exec_module(run_chunked)


def test_every_declared_file_exists_and_names_why_its_subject_is_the_fallback():
    for name, reason in opengl_process.OPENGL_PROCESS_FILES.items():
        assert (TESTS / name).is_file(), name
        assert reason.strip(), name


def test_this_process_runs_the_product_default_unless_the_switch_named_opengl(request):
    from rendering.quick import bootstrap

    asked = request.config.getoption("--graphics-backend")
    assert bootstrap.active_quick_backend().requested == (asked or "vulkan")
    assert bootstrap.native_core() is not None                       # the core started with the process


def test_the_runner_gives_the_fallbacks_files_opengl_processes_of_their_own(monkeypatch):
    files = [TESTS / f"test_{name}.py" for name in ("a", "b", "c", "d", "e")]
    monkeypatch.setattr(opengl_process, "OPENGL_PROCESS_FILES", {"test_b.py": "subject", "test_d.py": "subject"})
    batches = run_chunked._make_balanced_batches(files, 4, {})
    opengl = [b for b in batches if b.opengl]
    assert {f.name for b in opengl for f in b.files} == {"test_b.py", "test_d.py"}
    assert all(b.gpu_exclusive for b in opengl)
    assert not any(f.name in ("test_b.py", "test_d.py") for b in batches if not b.opengl for f in b.files)
    assert sorted(b.number for b in batches) == list(range(1, len(batches) + 1))
    assert run_chunked._backend_args([TESTS / "test_b.py"]) == list(run_chunked.OPENGL_PROCESS_ARGS)
    assert run_chunked._backend_args([TESTS / "test_a.py"]) == []
    with pytest.raises(ValueError, match="cannot hold both"):
        run_chunked._backend_args([TESTS / "test_a.py", TESTS / "test_b.py"])
    # Control: with nothing declared every file runs on the product default.
    monkeypatch.setattr(opengl_process, "OPENGL_PROCESS_FILES", {})
    assert not any(b.opengl for b in run_chunked._make_balanced_batches(files, 4, {}))
