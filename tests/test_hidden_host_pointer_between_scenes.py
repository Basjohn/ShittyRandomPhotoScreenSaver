"""The kept hidden host forgets the pointer between resident scenes (SideDefects 19 Dec, closed in settings step 3).

The process's hidden host keeps its window for the next display (``native_capture.claim_hidden_host``). Its last scene's
pointer stayed with it: ``test_the_blocks_lock_exposes_its_parts_while_another_overlay_is_selected`` ends with the
pointer resting on Now Playing's block, and the next display's Show On Hover region found itself under that position at
its first frame, so the entering reveal never retired and three ``test_show_on_hover_*`` tests failed whenever the two
files ran in that order in one process. The release now sends the window a Leave (``native_capture._forget_pointer``).
The guard runs the two files in that order in one process, narrowed to the test that leaves the pointer there and the
Show On Hover tests (without the release's Leave it fails: the same pair failed before the fix).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
_LEAVES_THE_POINTER = "test_the_blocks_lock_exposes_its_parts_while_another_overlay_is_selected"


def test_show_on_hover_passes_after_the_fullscreen_edit_file_in_one_process(qt_app):
    if qt_app.platformName().strip().lower() != "windows":
        pytest.skip("the hidden production scene needs the Windows QPA GL")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "-rA",
         "tests/test_visualizer_expansion_fullscreen_edit.py", "tests/test_visualizer_expansion_overlays.py",
         "-k", f"{_LEAVES_THE_POINTER} or show_on_hover"],
        cwd=REPO, capture_output=True, text=True, timeout=600,
    )
    output = result.stdout + result.stderr
    passed = [line for line in output.splitlines() if line.startswith("PASSED")]
    assert result.returncode == 0, output[-4000:]
    assert any(_LEAVES_THE_POINTER in line for line in passed), output[-4000:]
    assert sum("test_show_on_hover_" in line for line in passed) >= 3, output[-4000:]
