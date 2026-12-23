"""Lines over time as a picture, for this lab: rows of plots drawn with Pillow (the venv has no plotting library)."""
from __future__ import annotations

from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INK, PAPER, GRID, SOFT = (32, 32, 34), (250, 250, 248), (222, 222, 218), (110, 110, 112)


def _font(size: int) -> Any:
    try:
        return ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", size)
    except OSError:
        return ImageFont.load_default()


def rows(plots: Sequence[dict[str, Any]], *, width: int = 1600, height: int = 190, title: str = "") -> Image.Image:
    """Each plot: ``title``, ``x`` (from, to), ``y`` (from, to), ``lines`` as (times, values, colour, label), and by choice
    ``levels`` as (value, colour, label), ``marks`` as (time, value from 0, colour) and ``bands`` as (from, to, colour)."""
    left, right, top, gap = 64, 16, 34 if title else 8, 40
    picture = Image.new("RGB", (width, top + len(plots) * (height + gap)), PAPER)
    draw, small, big = ImageDraw.Draw(picture), _font(13), _font(17)
    if title:
        draw.text((left, 7), title, fill=INK, font=big)
    for n, plot in enumerate(plots):
        y0 = top + n * (height + gap) + 20
        (xa, xb), (ya, yb) = plot["x"], plot["y"]

        def at(x: Any, y: Any) -> tuple[Any, Any]:
            return left + (np.asarray(x) - xa) / (xb - xa) * (width - left - right), y0 + height - (np.clip(y, ya, yb) - ya) / (yb - ya) * height

        for a, b, colour in plot.get("bands", ()):
            draw.rectangle((float(at(a, 0)[0]), y0, float(at(b, 0)[0]), y0 + height), fill=colour)
        for value in np.linspace(ya, yb, 5):
            y = float(at(xa, value)[1])
            draw.line((left, y, width - right, y), fill=GRID)
            draw.text((8, y - 8), f"{value:.3g}", fill=SOFT, font=small)
        step = max(1, int(round((xb - xa) / 12)))
        for second in range(int(np.ceil(xa)), int(xb) + 1, step):
            draw.text((float(at(second, ya)[0]) - 6, y0 + height + 1), f"{second}", fill=SOFT, font=small)
        for when, value, colour in plot.get("marks", ()):
            x, y = at(when, value)
            draw.line((float(x), y0 + height, float(x), float(y)), fill=colour, width=3)
        for value, colour, label in plot.get("levels", ()):
            y = float(at(xa, value)[1])
            draw.line((left, y, width - right, y), fill=colour, width=2)
            draw.text((width - right - 8 - 7 * len(label), y - 17), label, fill=colour, font=small)
        x = left + 8 * len(plot["title"]) + 24
        draw.text((left, y0 - 18), plot["title"], fill=INK, font=small)
        for times, values, colour, label in plot["lines"]:
            xs, ys = at(times, values)
            draw.line(list(zip(np.asarray(xs, float).tolist(), np.asarray(ys, float).tolist())), fill=colour, width=2)
            if label:
                draw.line((x, y0 - 9, x + 16, y0 - 9), fill=colour, width=3)
                draw.text((x + 20, y0 - 18), label, fill=INK, font=small)
                x += 34 + 8 * len(label)
    return picture


__all__ = ["rows"]
