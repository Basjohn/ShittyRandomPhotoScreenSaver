"""What the Theme Studio's preview draws behind the Settings window in place of Windows' own blur."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage
import pytest

from ui.studio.appearance.preview_material import behind_window

SIGMA = 24.0
WINDOW = QRect(60, 40, 500, 330)


def picture(pixels: np.ndarray) -> QImage:
    height, width, _ = pixels.shape
    whole = np.dstack([pixels, np.full((height, width), 255)]).astype(np.uint8)
    return QImage(whole.tobytes(), width, height, width * 4, QImage.Format.Format_RGBA8888).copy()


def levels(image: QImage) -> np.ndarray:
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[:, :, :3].astype(float)


def test_what_lies_beside_the_window_never_shines_in():
    scene = np.zeros((420, 640, 3))
    scene[WINDOW.top():WINDOW.bottom() + 1, WINDOW.left():WINDOW.right() + 1] = 200
    behind = levels(behind_window(picture(scene), WINDOW, SIGMA))
    assert behind.shape == (WINDOW.height(), WINDOW.width(), 3) and np.ptp(behind) == 0


@pytest.mark.parametrize("sigma", [4.0, SIGMA, 60.0])
def test_an_edge_is_as_soft_as_asked_for_at_any_scale(sigma):
    scene = np.zeros((420, 640, 3))
    scene[:, 310:] = 255
    row = levels(behind_window(picture(scene), WINDOW, sigma))[150, :, 0]
    share = (row - row[0]) / (row[-1] - row[0])
    width = np.interp(0.8413, share, np.arange(len(row))) - np.interp(0.1587, share, np.arange(len(row)))
    assert width == pytest.approx(2 * sigma, rel=0.08)
    assert np.interp(0.5, share, np.arange(len(row))) == pytest.approx(310 - WINDOW.left() - 0.5, abs=1.0)


def test_it_is_darker_and_keeps_the_hue():
    scene = np.empty((420, 640, 3))
    scene[:] = (220, 120, 40)
    red, green, blue = levels(behind_window(picture(scene), WINDOW, SIGMA))[100, 100]
    assert red < 220 and red > green > blue and red - blue > 0.8 * 180
