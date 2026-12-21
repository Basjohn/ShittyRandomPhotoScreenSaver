"""Tools and tests keep their pipeline caches in scratch and small: the shared one had grown to 84 MB, written to the system
drive again by every process (21 Dec 2026)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from tools import artifact_paths, tool_backend

ROOT = Path(__file__).resolve().parents[1]


def _starts_it_alone(source: str) -> bool:
    return re.search(r"^[^#\n]*(?<!`)\bstart_quick_backend\b(?!`)", source, flags=re.M) is not None


def test_every_tool_starts_the_backend_through_the_one_that_moves_its_caches():
    tracked = subprocess.run(["git", "ls-files", "tools/*.py"], cwd=ROOT, capture_output=True, text=True, check=True)
    alone = [name for name in tracked.stdout.split() if name != "tools/tool_backend.py"
             and _starts_it_alone((ROOT / name).read_text(encoding="utf-8"))]
    assert alone == []
    assert _starts_it_alone("    backend = bootstrap.start_quick_backend()\n")


def test_a_cache_that_has_outgrown_its_limit_starts_afresh(tmp_path, monkeypatch):
    monkeypatch.setattr(tool_backend, "MOST_BYTES", 10)
    with artifact_paths.use_root(tmp_path / ".artifacts"):
        home = tool_backend.pipeline_cache_home()
        (home / "small").write_bytes(b"x" * 10)
        (home / "big").write_bytes(b"x" * 11)
        assert tool_backend.pipeline_cache_home() == home
        assert [file.name for file in home.iterdir()] == ["small"]
        assert (tmp_path / ".artifacts") in home.parents


def test_this_process_keeps_its_own_in_scratch():
    from rendering.quick import bootstrap

    core = bootstrap.native_core()
    if core is None:
        pytest.skip("no native core in this process")
    assert Path(core.pipeline_cache_directory()) == artifact_paths.scratch_root("pipeline_cache")
