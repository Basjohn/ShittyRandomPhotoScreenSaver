"""What Windows puts behind the Settings window, for a preview that stands on a photograph instead of the desktop.

Every material of a theme asks Windows for the same untinted blur (``core/windows/dwm_blur.py``, state 3); its colour is
the window's own paint. A window that is not on the screen gets none, and a theme's see-through surfaces judged over a
sharp picture would be tuned for something nobody sees. Measured on real windows over two wallpapers at 150 % (22 Dec
2026, ``Docs/Architecture/Settings_Theme_Architecture.md``): a Gaussian of 30 device pixels, that is 20 logical ones,
over the window's own rectangle, mirrored at its edge (what lies beside the window never shines in), then a little
darker and a little more colourful. Windows' faint grain on top (about one and a half levels) is left out.
"""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

BLUR_SIGMA = 20.0           # logical px
_GAIN, _SATURATION, _LIFT = 0.835, 1.10, 7.0
_LUMA = np.array((0.2126, 0.7152, 0.0722), np.float32)


def _smoothed(rows: np.ndarray, sigma: float) -> np.ndarray:
    """``rows`` under a Gaussian along its first axis, mirrored at both ends."""
    reach = max(1, int(np.ceil(3.5 * sigma)))
    weights = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    weights = (weights / weights.sum()).astype(np.float32)
    held = np.pad(rows, ((reach, reach), (0, 0), (0, 0)), mode="symmetric")
    found = np.zeros_like(rows)
    for at, weight in enumerate(weights):
        found += weight * held[at:at + len(rows)]
    return found


def _spread(cells: np.ndarray, size: int, step: int) -> np.ndarray:
    """``size`` lines from ``cells``, each the mean of ``step`` of them, straight between their middles."""
    at = np.clip((np.arange(size, dtype=np.float32) + 0.5) / step - 0.5, 0, len(cells) - 1)
    low = np.minimum(at.astype(int), max(0, len(cells) - 2))
    share = (at - low).astype(np.float32)[:, None, None]
    return cells[low] * (1 - share) + cells[np.minimum(low + 1, len(cells) - 1)] * share


def behind_window(picture: QImage, rect: QRect, sigma: float) -> QImage:
    """What shows through a window over the part of ``picture`` in ``rect``, its blur ``sigma`` pixels wide (opaque
    ``RGBA8888``)."""
    part = picture.copy(rect).convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = part.width(), part.height()
    pixels = np.frombuffer(part.constBits(), np.uint8).reshape(height, part.bytesPerLine())[:, :width * 4]
    pixels = pixels.reshape(height, width, 4)[:, :, :3].astype(np.float32)
    step = max(1, int(sigma // 5))                  # a wide blur needs no more than every fifth of its width
    held = np.pad(pixels, ((0, -height % step), (0, -width % step), (0, 0)), mode="symmetric")
    cells = held.reshape(held.shape[0] // step, step, held.shape[1] // step, step, 3).mean(axis=(1, 3))
    # The means and the straight lines between them blur a little themselves.
    left = max(0.3, (sigma ** 2 - step ** 2 / 4) ** 0.5 / step)
    cells = _smoothed(_smoothed(cells, left).transpose(1, 0, 2), left)
    cells = _GAIN * (_SATURATION * cells + (1 - _SATURATION) * (cells @ _LUMA)[..., None]) + _LIFT
    found = _spread(_spread(cells, width, step).transpose(1, 0, 2), height, step)
    result = np.full((height, width, 4), 255, np.uint8)
    result[:, :, :3] = np.clip(found + 0.5, 0, 255)
    return QImage(result.tobytes(), width, height, width * 4, QImage.Format.Format_RGBA8888).copy()


__all__ = ["BLUR_SIGMA", "behind_window"]
