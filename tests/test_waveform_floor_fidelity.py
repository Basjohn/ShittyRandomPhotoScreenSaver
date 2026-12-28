"""The pictures Waveform's wet floor is laid with."""
import numpy as np
import pytest


@pytest.mark.parametrize('name', ['albedo', 'roughness', 'height'])
def test_the_floor_pictures_repeat_without_a_step(name):
    """The floor repeats each picture, and one of its joins falls on the middle of the frame: texels across a join differ
    no more than neighbours inside do (they once differed up to three times as much, an upright line on the floor)."""
    from pathlib import Path
    from PIL import Image
    from core.waveform_ribbon_scene import Floor

    root = Path(__file__).resolve().parents[1]
    picture = np.asarray(Image.open(root / getattr(Floor(), name)).convert('RGB')).astype(float)
    for axis in (0, 1):
        inside = np.abs(np.diff(picture, axis=axis)).mean()
        assert np.abs(picture.take(0, axis) - picture.take(-1, axis)).mean() <= inside
