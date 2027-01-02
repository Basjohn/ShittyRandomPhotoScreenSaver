"""The shared decode rules (``Docs/Reference/Image_Quality.md``, Decoding): cap, oversized JPEG reduction and
orientation."""
from __future__ import annotations

import math
from pathlib import Path

import pytest
from PIL import Image

import rendering.image_decode as image_decode
from rendering.image_decode import (
    DecodeRefused,
    decode_cover,
    decode_pil,
    decode_qimage,
    normalized_cover_targets,
    reduction_factor,
)
from rendering.image_quality import process_image


def _jpeg(path: Path, size: tuple[int, int], *, orientation: int = 1) -> Path:
    width, height = size
    image = Image.new("RGB", size)
    image.putdata([((x * 7) % 256, (y * 5) % 256, ((x + y) * 3) % 256) for y in range(height) for x in range(width)])
    exif = Image.Exif()
    if orientation != 1:
        exif[0x0112] = orientation
    image.save(path, quality=90, exif=exif.tobytes())
    return path


@pytest.mark.parametrize(
    ("source", "targets", "factor"),
    [
        # Under the 512 MB cap a source decodes whole, whatever the displays: reductions soften (13 Dec).
        ((9919, 6985), [(3840, 2160, "fill")], 1),
        ((9919, 6985), [(1920, 1080, "fill")], 1),
        # The 13 Dec soak's 15000x10800 (618 MB whole): half fits and still covers a 4K fill.
        ((15000, 10800), [(3840, 2160, "fill")], 2),
        ((20000, 15000), [(1920, 1080, "fill")], 2),
        # Half (572 MB) is still over the cap; a quarter fits and covers.
        ((30000, 20000), [(3840, 2160, "fill")], 4),
        ((16000, 9000), [(1920, 1080, "shrink")], 2),
        ((16000, 9000), [(1920, 1080, "fill"), (3840, 2160, "fill")], 2),
        # A reduction that would have to be enlarged for a display is refused, as is an over-cap source without
        # the selected displays.
        ((60000, 3000), [(3840, 2160, "fill")], 0),
        ((15000, 10800), [], 0),
    ],
)
def test_reduction_factor(source, targets, factor) -> None:
    assert reduction_factor(source, targets) == factor


def test_a_reduction_fits_the_cap_and_covers_every_target() -> None:
    """After a reduced decode the final resize is a downscale or identity, as after a whole decode."""
    for source in ((15000, 10800), (12000, 12000), (30000, 20000), (40000, 6000), (9001, 16001)):
        for target in ((3840, 2160), (2560, 1440), (1920, 1080), (1080, 1920), (1366, 768)):
            for mode in ("fill", "fit", "shrink"):
                factor = reduction_factor(source, [(target[0], target[1], mode)])
                if factor < 2:
                    continue
                reduced = (math.ceil(source[0] / factor), math.ceil(source[1] / factor))
                assert image_decode.fits_decode_cap(*reduced)
                scale = image_decode._required_scale(source, target, mode)
                assert reduced[0] >= math.ceil(source[0] * scale - 1e-9)
                assert reduced[1] >= math.ceil(source[1] * scale - 1e-9)
                if factor > 2:
                    # The smallest reduction that fits was chosen: half of this factor would not have fitted.
                    half = (math.ceil(source[0] / (factor // 2)), math.ceil(source[1] / (factor // 2)))
                    assert not image_decode.fits_decode_cap(*half)


def test_cover_validation_and_combination() -> None:
    assert normalized_cover_targets(None) == ()
    assert normalized_cover_targets([[3840, 2160, "fill"]]) == ((3840, 2160, "fill"),)
    for bad in ([[0, 10, "fill"]], [[10, 10, "stretch"]], [[True, 10, "fill"]], [[10, 10]], "x", [[1, 1, "fit"]] * 17):
        with pytest.raises(ValueError):
            normalized_cover_targets(bad)
    assert decode_cover((), [(10, 10, "fill")]) == ()
    assert decode_cover([(20, 20, "fit")], [(10, 10, "fill")]) == ((20, 20, "fit"), (10, 10, "fill"))


def test_a_source_under_the_cap_decodes_whole_whatever_the_displays(tmp_path: Path) -> None:
    source = _jpeg(tmp_path / "wide.jpg", (801, 601))
    cover = ((100, 75, "fill"),)
    qimage, q_full = decode_qimage(str(source), cover)
    pil, p_full = decode_pil(str(source), cover)
    assert (qimage.width(), qimage.height()) == pil.size == q_full == p_full == (801, 601)


def test_both_decoders_reduce_an_over_cap_jpeg_to_the_same_size(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _jpeg(tmp_path / "wide.jpg", (801, 601))
    monkeypatch.setattr(image_decode, "DECODE_CAP_MB", 1)  # 801x601 whole is 1.84 MB
    cover = ((300, 100, "fill"),)
    assert reduction_factor((801, 601), cover) == 2
    qimage, q_full = decode_qimage(str(source), cover)
    pil, p_full = decode_pil(str(source), cover)
    assert (qimage.width(), qimage.height()) == pil.size == (401, 301)
    assert q_full == p_full == (801, 601)
    for decode in (decode_qimage, decode_pil):
        with pytest.raises(DecodeRefused, match="no JPEG reduction"):
            decode(str(source))


def test_an_over_cap_png_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "wide.png"
    Image.new("RGB", (800, 600), (10, 20, 30)).save(source)
    qimage, _ = decode_qimage(str(source), ((100, 75, "fill"),))
    assert (qimage.width(), qimage.height()) == (800, 600)
    monkeypatch.setattr(image_decode, "DECODE_CAP_MB", 1)  # 800x600 whole is 1.83 MB; a PNG cannot reduce
    for decode in (decode_qimage, decode_pil):
        with pytest.raises(DecodeRefused):
            decode(str(source), ((100, 75, "fill"),))


@pytest.mark.parametrize("orientation", [6, 8])
def test_orientation_is_applied_and_drives_the_factor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    orientation: int,
) -> None:
    source = _jpeg(tmp_path / "portrait.jpg", (800, 400), orientation=orientation)
    whole_q, q_full = decode_qimage(str(source))
    whole_p, p_full = decode_pil(str(source))
    assert (whole_q.width(), whole_q.height()) == whole_p.size == q_full == p_full == (400, 800)

    monkeypatch.setattr(image_decode, "DECODE_CAP_MB", 0.5)  # 1.22 MB whole, 0.31 MB at half
    reduced_q, _ = decode_qimage(str(source), ((100, 200, "fill"),))
    reduced_p, _ = decode_pil(str(source), ((100, 200, "fill"),))
    assert (reduced_q.width(), reduced_q.height()) == reduced_p.size == (200, 400)
    # Upright 400x800 must give 300x600 for a 300x100 fill, which half (200x400) cannot: the stored 800x400 would
    # wrongly have allowed it.
    for decode in (decode_qimage, decode_pil):
        with pytest.raises(DecodeRefused):
            decode(str(source), ((300, 100, "fill"),))


def test_orientation_matches_between_decoders(tmp_path: Path) -> None:
    """Both quality paths show the same corner at the top left."""
    from PySide6.QtGui import QColor

    source = tmp_path / "marked.jpg"
    image = Image.new("RGB", (64, 32), (0, 0, 255))
    image.paste((255, 0, 0), (0, 0, 16, 16))
    exif = Image.Exif()
    exif[0x0112] = 6
    image.save(source, quality=95, exif=exif.tobytes())
    qimage, _ = decode_qimage(str(source))
    pil, _ = decode_pil(str(source))
    for x, y in ((2, 2), (29, 2), (2, 61), (29, 61)):
        q = QColor(qimage.pixel(x, y))
        p = pil.getpixel((x, y))
        assert abs(q.red() - p[0]) < 24 and abs(q.blue() - p[2]) < 24


def test_unreadable_sources_are_refused_and_missing_ones_are_not(tmp_path: Path) -> None:
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"\xff\xd8\xff not really a jpeg")
    for decode in (decode_qimage, decode_pil):
        with pytest.raises(DecodeRefused):
            decode(str(broken))
        # A missing file may come back (a drive reconnects): not remembered as undecodable.
        with pytest.raises(OSError) as raised:
            decode(str(tmp_path / "missing.jpg"))
        assert not isinstance(raised.value, DecodeRefused)


def test_sharpening_decides_from_the_true_source_size() -> None:
    """A reduced decode passes the whole size so sharpening chooses as the whole decode did."""
    reduced = Image.new("RGB", (400, 300), (128, 128, 128))
    reduced.putpixel((200, 150), (255, 255, 255))
    # 400->200 alone is a 0.5 reduction (mild SHARPEN); from the true 1600-wide source it is 0.125 (unsharp mask).
    plain = process_image(reduced, (200, 150), "fit", "lanczos", True)
    true_size = process_image(reduced, (200, 150), "fit", "lanczos", True, source_size=(1600, 1200))
    assert plain.size == true_size.size == (200, 150)
    assert plain.tobytes() != true_size.tobytes()


def test_every_qt_decode_runs_under_the_cap(tmp_path: Path) -> None:
    """A Qt decode sets the cap itself (the 13 Dec soak's worker kept Qt's 256 MB default), so the worker entry needs
    no Qt and an idle worker loads none of Qt's GUI library (``tests/test_visualizer_engine_frozen_spawn.py``)."""
    from PySide6.QtGui import QImageReader

    path = tmp_path / "small.jpg"
    Image.new("RGB", (64, 48), (90, 120, 150)).save(path, quality=90)
    previous = QImageReader.allocationLimit()
    QImageReader.setAllocationLimit(256)
    try:
        image, size = image_decode.decode_qimage(str(path))
        seen = QImageReader.allocationLimit()
    finally:
        QImageReader.setAllocationLimit(previous)
    assert not image.isNull() and size == (64, 48)
    assert seen == image_decode.DECODE_CAP_MB
    worker_source = (Path(__file__).resolve().parents[1] / "core/process/workers/image_worker.py").read_text(
        encoding="utf-8")
    entry = worker_source[worker_source.index("def _run_image_worker("):]
    assert "configure_qt_decode_cap" not in worker_source and "PySide6" not in entry


def test_the_cap_has_one_owner() -> None:
    """Only ``rendering/image_decode.py`` sets Qt's limit; every start calls it."""
    root = Path(__file__).resolve().parents[1]
    owners = []
    for folder in ("core", "engine", "rendering", "ui", "widgets", "sources", "utils", "smp"):
        for path in [*(root / folder).rglob("*.py"), *(root.glob("main*.py") if folder == "core" else ())]:
            if "setAllocationLimit(" in path.read_text(encoding="utf-8", errors="ignore"):
                owners.append(path.relative_to(root).as_posix())
    assert owners == ["rendering/image_decode.py"]
    assert "configure_qt_decode_cap()" in (root / "engine" / "app_start.py").read_text(encoding="utf-8")
