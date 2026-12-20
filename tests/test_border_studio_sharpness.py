"""The Border Studio keeps a picture sharp (operator, 20 Dec: "border studio webps always come out significantly blurred
even at 98 Quality"). Two causes, both measured on a UI capture: every output started at 90 % (a resample that softens
every edge, whatever the quality) and lossy WebP keeps colour at half resolution (fringes on thin coloured text). A
picture that fits the cap at full size keeps it, exactly when lossless fits; a tighter cap gives lossy at full size
before any shrink."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import srpss_border_core as core  # noqa: E402


def _ui_picture(path: Path) -> Path:
    """Thin coloured lines and text on a dark ground with a gradient: the detail a resample or 4:2:0 colour blurs."""
    rng = np.random.default_rng(7)
    ground = (np.linspace(10, 60, 720)[None, :, None] + rng.integers(0, 10, (450, 720, 3))).astype(np.uint8)
    image = Image.fromarray(ground, "RGB")
    draw = ImageDraw.Draw(image)
    for row in range(18):
        y = 12 + row * 24
        draw.line((10, y, 710, y), fill=(30 + 18 * row, 200, 255 - 15 * row), width=1)
        draw.text((14, y + 4), f"SPOTIFY {row} Kelp Cathedral", fill=(255, 80 + 10 * row, 40))
    image.save(path)
    return path


def _content(report: dict, destination: Path) -> np.ndarray:
    with Image.open(destination / report["output_file"]) as output:
        decoded = np.asarray(output.convert("RGB"), dtype=np.int16)
    offset = 4                                                    # padding and outline (``_new_border``)
    return decoded[offset:-offset, offset:-offset]


def test_a_picture_that_fits_keeps_full_size_and_exact_pixels(tmp_path):
    source = _ui_picture(tmp_path / "ui.png")
    out = tmp_path / "out"
    out.mkdir()
    report = core.process_asset(source, out, core.Settings(still_format="WEBP", make_zip=False))
    assert report["scale_percent"] == 100 and report["content_size"] == [720, 450]
    original = np.asarray(Image.open(source).convert("RGB"), dtype=np.int16)
    content = _content(report, out)
    corners = np.ones(original.shape[:2], bool)                   # the rounded corner mask clips a few pixels
    corners[:3, :3] = corners[:3, -3:] = corners[-3:, :3] = corners[-3:, -3:] = False
    assert np.abs(content - original)[corners].max() == 0       # exact: lossless fit the cap


def test_a_tight_cap_takes_lossy_at_full_size_before_any_shrink(tmp_path):
    source = _ui_picture(tmp_path / "ui.png")
    out = tmp_path / "out"
    out.mkdir()
    probe = core.process_asset(source, out, core.Settings(still_format="WEBP", make_zip=False))
    lossless_bytes = probe["output_size_bytes"]
    assert lossless_bytes > 200_000                               # half of it is still above the cap's 100 kB floor
    tight = tmp_path / "tight"
    tight.mkdir()
    report = core.process_asset(source, tight, core.Settings(still_format="WEBP", make_zip=False,
                                                             max_bytes=lossless_bytes // 2))
    assert report["scale_percent"] == 100 and report["quality"] != core.LOSSLESS
    assert report["attempts"][0]["quality"] == core.LOSSLESS                # tried first, over the cap
