"""Wallpaper source decoding under one memory cap (``Docs/Reference/Image_Quality.md``, Decoding).

One owner for the rules both image workers and both quality paths share:

- the cap (operator, 13 Dec: refuse an image whose decode would take more than 512 MB);
- the reduced decode of an oversized JPEG: a source whose whole decode fits the cap decodes whole, exactly as
  before, because measured reductions soften the result (13 Dec). An over-cap JPEG decodes at the smallest libjpeg
  scale (1/2, 1/4, 1/8) that both fits the cap and still covers every selected display, from ``cover_targets``,
  the same set in the foreground and speculative workers, so their bytes stay identical;
- EXIF orientation.

No settings, cache, worker or process ownership lives here; callers pass the resolved targets.
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

#: The decode cap in MB (operator, 13 Dec). Qt's allocation limit uses the same value.
DECODE_CAP_MB = 512
_BYTES_PER_PIXEL = 4
_JPEG_FACTORS = (2, 4, 8)
_MODES = frozenset(("fill", "fit", "shrink"))
#: More selected display targets than this turn the reduction off (``cover_targets`` stays a small payload).
MAX_COVER_TARGETS = 16

#: EXIF orientation -> the Pillow transpose that shows it upright (ImageOps.exif_transpose's table).
_PIL_TRANSPOSE = {2: "FLIP_LEFT_RIGHT", 3: "ROTATE_180", 4: "FLIP_TOP_BOTTOM", 5: "TRANSPOSE",
                  6: "ROTATE_270", 7: "TRANSVERSE", 8: "ROTATE_90"}


class DecodeRefused(ValueError):
    """The source cannot be decoded: corrupt, or over the cap with no reduction that fits. Not worth retrying."""


def configure_qt_decode_cap() -> None:
    """Set Qt's per-decode allocation limit to the cap. Every program calls it at its start and ``decode_qimage`` before
    every decode, so an image worker loads Qt's GUI library only when it first decodes with Qt, never while idle."""
    from PySide6.QtGui import QImageReader

    QImageReader.setAllocationLimit(DECODE_CAP_MB)


def decoded_bytes(width: int, height: int) -> int:
    return int(width) * int(height) * _BYTES_PER_PIXEL


def fits_decode_cap(width: int, height: int) -> bool:
    return decoded_bytes(width, height) <= DECODE_CAP_MB * 1024 * 1024


def check_decode_cap(width: int, height: int, path: str) -> None:
    if not fits_decode_cap(width, height):
        raise DecodeRefused(
            f"{path}: decoding {width}x{height} would take "
            f"{decoded_bytes(width, height) / 2**20:.0f} MB, over the {DECODE_CAP_MB} MB cap"
        )


def _required_scale(source: tuple[int, int], target: tuple[int, int], mode: str) -> float:
    """The scale the source is resized by for one derivative: fill covers, fit contains, shrink never enlarges."""
    sw, sh = source
    tw, th = target
    if mode == "fill":
        return max(tw / sw, th / sh)
    contain = min(tw / sw, th / sh)
    return min(1.0, contain) if mode == "shrink" else contain


def normalized_cover_targets(raw: Any) -> tuple[tuple[int, int, str], ...]:
    """Validate a ``cover_targets`` payload: a sequence of ``(width, height, mode)``. Raises ValueError."""
    if raw is None:
        return ()
    if not isinstance(raw, (list, tuple)) or len(raw) > MAX_COVER_TARGETS:
        raise ValueError(f"cover_targets must be a list of at most {MAX_COVER_TARGETS} [width, height, mode] entries")
    targets = []
    for entry in raw:
        if not isinstance(entry, (list, tuple)) or len(entry) != 3:
            raise ValueError(f"invalid cover target: {entry!r}")
        width, height, mode = entry
        if (not isinstance(width, int) or not isinstance(height, int) or isinstance(width, bool)
                or isinstance(height, bool) or width <= 0 or height <= 0 or mode not in _MODES):
            raise ValueError(f"invalid cover target: {entry!r}")
        targets.append((width, height, mode))
    return tuple(targets)


def decode_cover(
    cover_targets: Sequence[tuple[int, int, str]],
    requested: Iterable[tuple[int, int, str]],
) -> tuple[tuple[int, int, str], ...]:
    """What one decode must cover: every selected display's target plus the requested derivatives (a safety net
    that never enlarges). Without ``cover_targets`` nothing: an over-cap source is then refused."""
    return tuple(cover_targets) + tuple(requested) if cover_targets else ()


def reduction_factor(source: tuple[int, int], targets: Iterable[tuple[int, int, str]]) -> int:
    """The libjpeg scale denominator for one JPEG: 1 when its whole decode fits the cap, else the smallest of
    2, 4 and 8 whose output fits the cap and still covers every target, else 0 (refuse).

    ``source`` is the upright (orientation-applied) size. Covering means every derivative's final resize stays a
    downscale or identity, as from the whole source.
    """
    sw, sh = source
    if sw <= 0 or sh <= 0 or fits_decode_cap(sw, sh):
        return 1
    targets = tuple(targets)
    if not targets:
        return 0
    needed = [(math.ceil(sw * scale - 1e-9), math.ceil(sh * scale - 1e-9))
              for scale in (_required_scale(source, (tw, th), mode) for tw, th, mode in targets)]
    for factor in _JPEG_FACTORS:
        reduced = (math.ceil(sw / factor), math.ceil(sh / factor))
        if not all(reduced[0] >= nw and reduced[1] >= nh for nw, nh in needed):
            return 0  # each larger factor is smaller still
        if fits_decode_cap(*reduced):
            return factor
    return 0


def _refuse_over_cap(path: str, width: int, height: int) -> DecodeRefused:
    return DecodeRefused(
        f"{path}: decoding {width}x{height} would take {decoded_bytes(width, height) / 2**20:.0f} MB, over the "
        f"{DECODE_CAP_MB} MB cap, and no JPEG reduction both fits the cap and covers the selected displays"
    )


def _qt_swaps_axes(transformation: Any) -> bool:
    from PySide6.QtGui import QImageIOHandler

    return bool(transformation & QImageIOHandler.Transformation.TransformationRotate90)


def decode_qimage(path: str, cover_targets: Sequence[tuple[int, int, str]] = ()) -> tuple[Any, tuple[int, int]]:
    """Decode one source as an upright QImage, whole when it fits the cap (see the module docstring).

    Returns the image and the source's full upright size. Raises ``DecodeRefused``; a missing or locked file
    raises ``OSError`` instead (it may come back).
    """
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImageReader

    configure_qt_decode_cap()          # per process, and a static store: the workers kept Qt's 256 MB default (13 Dec)
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    shown: tuple[int, int] | None = None
    if size.isValid() and size.width() > 0 and size.height() > 0:
        width, height = size.width(), size.height()
        shown = (height, width) if _qt_swaps_axes(reader.transformation()) else (width, height)
        if not fits_decode_cap(width, height):
            jpeg = bytes(reader.format()).lower() in (b"jpeg", b"jpg")
            factor = reduction_factor(shown, cover_targets) if jpeg else 0
            if factor < 2:
                raise _refuse_over_cap(path, width, height)
            # Exactly libjpeg's scaled output size, so the plugin adds no second resize. Qt applies the size before
            # the orientation transform, so it is in stored orientation.
            reader.setScaledSize(QSize(math.ceil(width / factor), math.ceil(height / factor)))
    image = reader.read()
    if image.isNull():
        error = reader.error()
        if error in (QImageReader.ImageReaderError.FileNotFoundError, QImageReader.ImageReaderError.DeviceError):
            raise OSError(f"Qt could not read {path}: {reader.errorString()}")
        raise DecodeRefused(f"Qt could not decode {path}: {reader.errorString()}")
    if shown is None:
        shown = (image.width(), image.height())
    return image, shown


def decode_pil(path: str, cover_targets: Sequence[tuple[int, int, str]] = ()) -> tuple[Any, tuple[int, int]]:
    """Decode one source as an upright opaque RGB Pillow image, whole when it fits the cap (see the module
    docstring).

    Returns the image and the source's full upright size. Raises ``DecodeRefused``; a missing or locked file
    raises ``OSError`` instead (it may come back). Sources above Pillow's own bomb guard (about 179 MP) are refused.
    """
    from PIL import Image

    from rendering.image_quality import opaque_rgb

    try:
        with Image.open(path) as opened:
            width, height = opened.size
            orientation = 1
            if opened.format in ("JPEG", "MPO", "TIFF", "WEBP", "PNG"):
                orientation = int(opened.getexif().get(0x0112, 1) or 1)
            shown = (height, width) if orientation in (5, 6, 7, 8) else (width, height)
            if not fits_decode_cap(width, height):
                factor = reduction_factor(shown, cover_targets) if opened.format == "JPEG" else 0
                if factor < 2:
                    raise _refuse_over_cap(path, width, height)
                # Pillow picks the largest scale whose output is at least this size: floor keeps it at ``factor``.
                opened.draft(opened.mode, (width // factor, height // factor))
                check_decode_cap(opened.size[0], opened.size[1], path)
            opened.load()
            image = opaque_rgb(opened)
    except (FileNotFoundError, PermissionError):
        raise
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        # UnidentifiedImageError and truncated data are OSErrors; Pillow raises SyntaxError for broken chunks.
        raise DecodeRefused(f"Pillow could not decode {path}: {exc}") from exc
    transpose = _PIL_TRANSPOSE.get(orientation)
    if transpose is not None:
        image = image.transpose(getattr(Image.Transpose, transpose))
    return image, shown
