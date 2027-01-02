"""The composite's Python face (D5.2; N2.4).

What the core draws reaches the window as a scene-graph texture node carrying the card's coverage
(``native/core/src/composite.h``). Python owns its geometry, from the one record every consumer derives from
(``widgets/spotify_visualizer/presentation_geometry.py``); the C++ item only applies it:

- where the target lies: the card's drawn rect (``resolve_card_drawn_rect``, on whole device pixels, 1C.4); a frameless
  shell, drawn where it is, gets the smallest rect on whole device pixels around it, so the core always renders at a
  device-pixel rectangle and the composite maps texels one to one;
- the coverage: the card's clip path (``resolve_card_clip_path``: nothing outside the card, nothing under the border's
  anti-aliased edge), relative to that rect, in every display style (1D.2: the record carries the style's frame);
- the one admitted exception, a renderer's declared overflow (Sphere's, Extruded Spectrum's): the coverage is skipped
  and the target covers the rect the overflow may reach, unless the record holds the overflow
  (``renderer_overflow_held``: a non-Default display-wide card is the whole display), when the card's coverage stays;
- the content's quarter turns.

Nothing in the product places a composite yet: its first user is a native mode's surface (N2.5, Spectrum), in a window
the backend owner hosted (``rendering.quick.bootstrap``, N2.7).
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from types import ModuleType
from typing import Any, NamedTuple, Sequence

from core.windows.client_area import client_pixels

#: The composite's options (``CompositeConfig`` in ``composite.h``).
COMPOSITE_OPTIONS = ("rect", "coverage", "quarters", "pattern", "visible", "opacity", "surface_format", "pixel_ratio",
                     "fade_ms", "layer", "opaque", "resume_mix")
#: Where a composite's surface lies in the frame's dependency order (``SurfaceLayer`` in ``surfaces.h``, D5.2; N5.7a): a
#: card's content, or the display's background layer (recorded before every other surface of its window).
SURFACE_LAYERS = ("content", "background")
#: The surface's texel formats (``surface_format``): rgba8 (the product's), or rgba16f (translucent content not rounded
#: to 8 bits before the composite blends it). A harness switch: N2.5 round 5 measured no parity gain from rgba16f.
SURFACE_FORMATS = ("rgba8", "rgba16f")
#: The harness's surface content (``SurfacePattern`` in ``surfaces.h``): each texel's own index, or opaque white.
SURFACE_PATTERNS = ("texel_id", "white")
#: Device pixels a window's framebuffer may differ per axis from its logical size times its ratio (``kFramebufferSlack``
#: in ``composite.cpp``).
FRAMEBUFFER_SLACK = 1.5
_GRID_TOLERANCE = 1e-6   # device pixels: a coordinate this close to a whole pixel is on it

Rect = tuple[float, float, float, float]


class ContentStatus(NamedTuple):
    """A composite's content health (``composite_content_status``; N29 round 2, M4 and M5)."""

    draws: int          # records that drew a frame
    failures: int       # build failures
    refused_run: int    # frames refused since the last drawn one
    failing: bool       # a build failed and nothing has recorded since
    # ABI 53 (step 6): the drawn edge and the warm-up. ``binds``: the streams bound to the content so far;
    # ``drawn_bind``: the bind whose frame the last drawn record drew (equal to ``binds`` once the bound stream's
    # frame has been drawn: a native mode's reveal fade starts there). The warm units (one pipeline create each) run
    # at the records after a build, which draw nothing until the last. ``warm_done`` is the content's lifetime count
    # (the reveal's progress); the creates are the CURRENT build's (audit M2: never cumulative): a create under 2 ms
    # counts as a fast one (a pipeline cache's hit). ``warm_build`` is the build's ordinal, ``build_units`` the units
    # it queued, ``warm_records`` the records it spent warming; ``total_*`` the lifetime creates. A module before M2
    # returns the first twelve (the rest read 0; its creates then were lifetime totals).
    # ABI 59 (step 6, "First pipeline creates off the render thread"): the CURRENT build's units primed on the job
    # thread before the render thread's create, the job thread's compile ns for them, the units the render thread
    # waited on, those it created in-frame after the wait's bound, and those no twin was made for; then the source's
    # lifetime prime edges (each take and end of a unit: preparation progress) and its units not ended yet, queued or
    # priming (a prime that runs for seconds, or waits behind another display's, keeps the activation alive).
    binds: int = 0
    drawn_bind: int = 0
    warm_done: int = 0
    warm_pending: int = 0
    pipelines_created: int = 0
    create_ns: int = 0
    max_create_ns: int = 0
    fast_creates: int = 0
    warm_build: int = 0
    build_units: int = 0
    warm_records: int = 0
    total_created: int = 0
    total_create_ns: int = 0
    primed: int = 0
    prime_ns: int = 0
    prime_waits: int = 0
    prime_fallbacks: int = 0
    prime_skipped: int = 0
    prime_edges: int = 0
    prime_unfinished: int = 0
    # ABI 98: whether the last drawn record drew the program the content was last given (a transition's first frame).
    program_drawn: bool = False


class ContentTraceIdentity(NamedTuple):
    """Trace-only identity retained with the record and latched with its actual native draw."""

    draws: int
    bind: int
    valid: bool
    sequence: int
    runtime_generation: int
    engine_generation: int
    activation_id: int
    mode_code: int


def _on_device_grid(rect: Sequence[float], ratio: float | tuple[float, float], *, quad_aligned: bool = False) -> Rect:
    """The smallest rect on whole device pixels containing ``rect`` (display-logical); ``ratio``: the window's
    logical-to-framebuffer ratio (one for both axes, or per axis); ``quad_aligned``: every edge on an even device
    pixel, so the target's 2x2 derivative quads are the window's own whichever way it rasters."""
    rx, ry = (float(ratio), float(ratio)) if isinstance(ratio, (int, float)) else (float(ratio[0]), float(ratio[1]))
    x, y, width, height = (float(v) for v in rect)
    left = math.floor(x * rx + _GRID_TOLERANCE)
    top = math.floor(y * ry + _GRID_TOLERANCE)
    right = math.ceil((x + width) * rx - _GRID_TOLERANCE)
    bottom = math.ceil((y + height) * ry - _GRID_TOLERANCE)
    if quad_aligned:
        left, top, right, bottom = left - left % 2, top - top % 2, right + right % 2, bottom + bottom % 2
    return (left / rx, top / ry, max(1, right - left) / rx, max(1, bottom - top) / ry)


def window_pixel_ratio(window_size: Sequence[float], window_pixels: Sequence[int]) -> tuple[float, float]:
    """The ratio Qt's projection draws a window with, per axis: its framebuffer's pixels over its logical size (Qt maps
    ``QRectF(0, 0, window.size())`` onto the framebuffer). Not the device pixel ratio where the logical size is rounded:
    2560x1440 at 150 % is a 1707x960 window, so x is 2560 / 1707 (audit 14 Nov, H1)."""
    return (float(window_pixels[0]) / float(window_size[0]), float(window_pixels[1]) / float(window_size[1]))


def reckoned_window_pixels(window_size: Sequence[float], ratio: float) -> tuple[int, int]:
    """The framebuffer of a window of ``window_size`` (logical) at ``ratio`` as Qt reckons it: each side times the ratio,
    rounded half up (``QSize * qreal``)."""
    return (math.floor(float(window_size[0]) * ratio + 0.5), math.floor(float(window_size[1]) * ratio + 0.5))


def is_windows_framebuffer(pixels: Sequence[int], window_size: Sequence[float], ratio: float) -> bool:
    """Whether ``pixels`` can be the framebuffer of a window of ``window_size`` (logical) at ``ratio``: the core's own
    rule for it (``CompositeItem::windowPixels``), to ``FRAMEBUFFER_SLACK``. One read before a resize is not."""
    return min(pixels) >= 1 and all(abs(have - float(side) * ratio) <= FRAMEBUFFER_SLACK
                                    for have, side in zip(pixels, window_size))


def coming_window_pixels(window: Any) -> tuple[int, int] | None:
    """GUI thread: the framebuffer the next frame of ``window`` will have, for a window whose size has changed since its
    last one. On Windows the client area, which is what the swap chain is made for; where there is none to ask (Linux,
    the hidden host's window) Qt's size times its ratio, which is up to a pixel off where the window's own pixels are not
    a whole number of logical ones. Whoever uses it compares it with what the frame then had.

    None when it cannot be known: a side of nothing, or the two contradict each other (a minimised window keeps its size
    for Qt)."""
    size, ratio = (float(window.width()), float(window.height())), float(window.effectiveDevicePixelRatio())
    # Only a shown window is asked: winId() would make a native window for one that has none.
    pixels = client_pixels(window.winId()) if window.isVisible() else None
    if pixels is None:
        pixels = reckoned_window_pixels(size, ratio)
    return pixels if is_windows_framebuffer(pixels, size, ratio) else None


@dataclass(frozen=True)
class CompositeGeometry:
    """One record's composite: ``rect`` (display-logical, on whole device pixels) is where the target lies and
    ``pixel_size`` its device pixels as the window shows them (before the quarter turn); ``coverage`` is the card's
    clip path relative to ``rect`` (logical rect, corner radius), or None when an admitted overflow skips it."""

    rect: Rect
    pixel_size: tuple[int, int]
    coverage: tuple[Rect, float] | None
    quarters: int
    dpr: float
    overflow_admitted: bool = False
    #: The window's logical-to-framebuffer ratio per axis the rect is on (None: ``dpr`` on both axes).
    pixel_ratio: tuple[float, float] | None = None

    @property
    def ratio(self) -> tuple[float, float]:
        """The ratio per axis (window orientation) the rect's device pixels are counted with."""
        return self.pixel_ratio if self.pixel_ratio is not None else (float(self.dpr), float(self.dpr))

    @property
    def texture_size(self) -> tuple[int, int]:
        """The surface's own size: the content's orientation (the item's, turned by an odd quarter turn)."""
        width, height = self.pixel_size
        return (height, width) if self.quarters % 2 else (width, height)

    def item_config(self, parent_origin: Sequence[float] = (0.0, 0.0)) -> dict:
        """``CompositeItem.set``'s options for an item whose parent's top-left is ``parent_origin`` (display-logical)."""
        x, y, width, height = self.rect
        coverage = None
        if self.coverage is not None:
            (cx, cy, cw, ch), radius = self.coverage
            coverage = {"rect": [cx, cy, cw, ch], "radius": radius}
        config = {"rect": [x - float(parent_origin[0]), y - float(parent_origin[1]), width, height],
                  "coverage": coverage, "quarters": self.quarters}
        if self.pixel_ratio is not None:
            config["pixel_ratio"] = [float(self.pixel_ratio[0]), float(self.pixel_ratio[1])]
        return config


def composite_geometry(presentation: Any, *, overflow_requested: bool = False,
                       overflow_rect: Sequence[float] | None = None, quad_aligned: bool = False,
                       pixel_ratio: Sequence[float] | None = None) -> CompositeGeometry:
    """The composite of one ``ResolvedVisualizerPresentation``. ``overflow_requested``: the mode's own overflow
    choice (its ``renderer_overflow_setting`` on); ``overflow_rect`` (display-logical) is what such a renderer may
    reach when the record does not hold it. ``pixel_ratio``: the window's logical-to-framebuffer ratio per axis
    (``window_pixel_ratio``), which places the rect on the window's own device pixels; None: the record's dpr."""
    from widgets.spotify_visualizer.presentation_geometry import (
        renderer_overflow_held,
        resolve_card_clip_path,
        resolve_card_drawn_rect,
    )

    dpr = float(presentation.dpr)
    ratio = None if pixel_ratio is None else (float(pixel_ratio[0]), float(pixel_ratio[1]))
    grid = ratio if ratio is not None else (dpr, dpr)
    quarters = int(presentation.content_rotation_quarters) % 4
    if overflow_requested and not renderer_overflow_held(presentation):
        if overflow_rect is None:
            raise ValueError("an admitted overflow names the rect it may reach (overflow_rect)")
        rect = _on_device_grid(overflow_rect, grid, quad_aligned=quad_aligned)
        return CompositeGeometry(rect, _pixels(rect, grid), None, quarters, dpr, overflow_admitted=True,
                                 pixel_ratio=ratio)
    rect = _on_device_grid(resolve_card_drawn_rect(presentation), grid, quad_aligned=quad_aligned)
    (cx, cy, cw, ch), radius = resolve_card_clip_path(presentation)
    coverage = ((cx - rect[0], cy - rect[1], float(cw), float(ch)), float(radius))
    return CompositeGeometry(rect, _pixels(rect, grid), coverage, quarters, dpr, pixel_ratio=ratio)


def _pixels(rect: Rect, ratio: tuple[float, float]) -> tuple[int, int]:
    return (int(round(rect[2] * ratio[0])), int(round(rect[3] * ratio[1])))


class CompositeItem:
    """A composite item in a Qt Quick item of the caller's (``NativeCore.composite``); destroyed explicitly or with
    its parent. Its surface is drawn by the frame driver of a host attached to its window."""

    def __init__(self, module: ModuleType, handle: int) -> None:
        self._module = module
        self._handle = int(handle)
        self._destroyed = False

    @property
    def handle(self) -> int:
        return self._handle

    def _live(self) -> int:
        if self._destroyed:
            raise RuntimeError(f"the composite {self._handle} is destroyed")
        return self._handle

    def set(self, **config: Any) -> None:
        """Updates the item (``COMPOSITE_OPTIONS``; missing ones keep their values): ``rect`` [x, y, w, h] in its
        parent, ``coverage`` {rect, radius} item-local or None (skipped), ``quarters``, ``pattern``
        (``SURFACE_PATTERNS``), ``visible``, ``opacity``, ``fade_ms`` (a change of ``visible`` fades over it), ``layer``
        (``SURFACE_LAYERS``), ``opaque`` (N5.7a: a content that covers every texel opaquely is drawn in Qt's opaque
        pass, as the retained image node it stands for), Vulkan ``resume_mix`` (1 releases the frozen image)."""
        unknown = sorted(set(config) - set(COMPOSITE_OPTIONS))
        if unknown:
            raise ValueError(f"unknown composite option(s) {', '.join(unknown)} "
                             f"(the options are {', '.join(COMPOSITE_OPTIONS)})")
        surface_format = config.get("surface_format")
        if surface_format is not None and surface_format not in SURFACE_FORMATS:
            raise ValueError(f"unknown surface_format {surface_format!r} (the formats are {', '.join(SURFACE_FORMATS)})")
        pattern = config.get("pattern")
        if pattern is not None and pattern not in SURFACE_PATTERNS:
            raise ValueError(f"unknown pattern {pattern!r} (the patterns are {', '.join(SURFACE_PATTERNS)})")
        layer = config.get("layer")
        if layer is not None and layer not in SURFACE_LAYERS:
            raise ValueError(f"unknown layer {layer!r} (the layers are {', '.join(SURFACE_LAYERS)})")
        if "opaque" in config and not isinstance(config["opaque"], bool):
            raise ValueError("opaque is True or False")
        self._module.composite_set(self._live(), json.dumps(config))

    def place(self, geometry: CompositeGeometry, parent_origin: Sequence[float] = (0.0, 0.0), **config: Any) -> None:
        """The record's composite (``composite_geometry``), plus any other options."""
        self.set(**geometry.item_config(parent_origin), **config)

    def label(self, label: str) -> None:
        """What the app calls whatever it hands the item from here on (a mode, a preset, a transition), given just before
        its settings, program or fields: the pipelines it draws with are noted under this name, the ones that stood
        before among them (``rendering.native.pipelines``)."""
        self._module.composite_label(self._live(), str(label))

    def state(self) -> dict:
        """The item's configuration, its node's last sync (device pixel ratio, sizes, coverage in device pixels),
        its draws, and its surface (passes recorded, live QRhi objects)."""
        return json.loads(self._module.composite_state(self._live()))

    def window_pixels(self) -> tuple[int, int] | None:
        """The item's window's framebuffer in device pixels, from Qt's own swapchain or redirect target (audit N29 L1:
        what Qt's projection maps the window's logical rect onto), as the render thread read it at the item's last
        synchronisation; None before that, or while it is stale (the window resized since: round 2, L1 and M3)."""
        pixels = self._module.composite_window_pixels(self._live())
        return None if pixels is None else (int(pixels[0]), int(pixels[1]))

    def update(self) -> None:
        """Asks Qt for a synchronisation of the item (its node then reads the window's framebuffer)."""
        self._module.composite_update(self._live())

    def content_status(self) -> ContentStatus | None:
        """The item's content health, read without JSON (round 2, M4 and M5): records that drew, build failures, frames
        refused since the last drawn one, and whether a build failed with nothing recorded since. None when the item
        draws no mode."""
        status = self._module.composite_content_status(self._live())
        if status is None:
            return None
        return ContentStatus(int(status[0]), int(status[1]), int(status[2]), bool(status[3]),
                             *(int(value) for value in status[4:24]), *(bool(value) for value in status[24:25]))

    def enable_trace_identity(self, enabled: bool) -> None:
        """Explicit frame trace only: track this source's next admitted packets, without requesting a frame."""
        self._module.composite_trace_identity_enable(self._live(), bool(enabled))

    def trace_identity(self) -> ContentTraceIdentity | None:
        """Trace-only coherent draw counter/packet stamp; unavailable when tracking has not been enabled."""
        stamp = self._module.composite_trace_identity(self._live())
        if stamp is None:
            return None
        return ContentTraceIdentity(int(stamp[0]), int(stamp[1]), bool(stamp[2]), *(int(v) for v in stamp[3:]))

    def destroy(self) -> bool:
        """Deletes the item (Qt Quick releases its node on the render thread at the next sync). Idempotent; False
        when its parent deleted it first."""
        if self._destroyed:
            return False
        self._destroyed = True
        return bool(self._module.composite_destroy(self._handle))


__all__ = ["COMPOSITE_OPTIONS", "CompositeGeometry", "CompositeItem", "ContentStatus", "SURFACE_FORMATS", "SURFACE_LAYERS",
           "SURFACE_PATTERNS", "coming_window_pixels", "composite_geometry", "is_windows_framebuffer",
           "reckoned_window_pixels", "window_pixel_ratio"]
