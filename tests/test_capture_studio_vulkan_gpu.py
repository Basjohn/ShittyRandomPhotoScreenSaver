"""The Visualizer Capture Studio captures a Vulkan-only mode (operator, 18 Dec: "seems to fail on Vulkan only captures").
Its renderer (``tools/release_media.py``, a child process) starts on the product default, Vulkan, and draws through the
native core, so Extruded Bubble (a mode only Vulkan draws) captures through the Studio's own path
(``visualizer_capture_core.capture_webp``) as a moving picture. The mode's first catalogued look is taken, whatever it
is (looks are mutable): the subject is that the capture runs on Vulkan, not any look's values. Two capture defects
found here (20 Dec): a capture width whose stage inset fell on a half pixel (480 wide) and a first snapshot seconds
into the clip (the drift window) each failed the native route; 480 wide, 10 s in, holds both."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
import pytest

MODE = "extruded_bubble"


@pytest.mark.parametrize("fills", [False, True], ids=["framed", "a-scene-fills"])
def test_the_capture_studio_captures_a_mode_only_vulkan_draws(tmp_path: Path, fills: bool):
    """Framed, the wallpaper stands round the mode; told to let scenes fill the picture, the water reaches every edge."""
    from tools.visualizer_capture_core import CaptureOptions, available_recordings, capture_webp, list_visualizer_cases

    variants = [case["variant"] for case in list_visualizer_cases() if case["identity"] == MODE]
    recordings = available_recordings()
    assert variants, f"the catalogue lists no {MODE} look"
    if not recordings:
        pytest.skip("no canonical recording in logs/visualizer_recordings (they are local and never in Git)")
    wallpaper = tmp_path / "wallpaper.png"
    Image.new("RGB", (640, 360), (255, 0, 255)).save(wallpaper)          # a colour no look draws at its edge
    result = capture_webp(CaptureOptions(MODE, variants[0], recordings[0], start_seconds=10.0, duration_seconds=1.0,
                                         fps=12, capture_width=480, output_width=320, destination=tmp_path / "out",
                                         wallpaper=wallpaper, fill_scenes=fills))
    output = Path(result["output_path"])
    assert output.is_file() and output.parent == tmp_path / "out"
    with Image.open(output) as image:
        assert image.size == (320, 180)                                   # the picture keeps its shape round the mode
        frames = []
        for index in range(image.n_frames):
            image.seek(index)
            frames.append(np.asarray(image.convert("RGB"), dtype=np.int16))
    assert len(frames) >= 10
    assert frames[0].std() > 4.0                                          # a scene, not the empty stage
    edge = np.concatenate([frames[0][0], frames[0][-1], frames[0][:, 0], frames[0][:, -1]])
    walled = float((np.abs(edge - (255, 0, 255)).max(axis=1) < 40).mean())
    assert result["edge_to_edge"] is fills and walled == pytest.approx(0.0 if fills else 1.0, abs=0.02)
    assert np.abs(frames[0] - frames[-1]).max() > 24                      # and it moves with the music


def test_a_sparse_capture_hands_at_most_the_renderers_drift_window():
    """The capture above starts 10 s into its clip: before its first snapshot the replay saw about 900 drift steps,
    and the native record takes the renderer's window (``STEP_HISTORY``); a longer gap restarts drift, as the product's
    renderer restarts it. The newest steps are the ones kept."""
    from tools.visualizer_replay.driver import _drift_history
    from widgets.spotify_visualizer.extruded_bubble_drift_log import STEP_HISTORY

    history = _drift_history()
    for serial in range(3 * STEP_HISTORY):
        history.append((serial.to_bytes(4, "little"), b""))
    assert len(history) == STEP_HISTORY
    assert int.from_bytes(history[0][0], "little") == 2 * STEP_HISTORY
    assert int.from_bytes(history[-1][0], "little") == 3 * STEP_HISTORY - 1
