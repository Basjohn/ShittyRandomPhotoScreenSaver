"""The native Spectrum's Python face (N2.5; ``native/core/src/spectrum.h``).

Spectrum drawn by the core into a composite's surface (D5.2), from a frame stream the core's packet reader reads at the
item's sync on the render thread (N2.3: D1, D2; the reader's first user). Python never touches a frame here: it binds
the stream by its mapping name, hands over the card as shown, asks for frames, raises the drop edge and reads the
stream's head (D2's non-consuming read). The fragment shader is the product's own ``spectrum.frag``; the values it
gets are the Python renderer's arithmetic ported to C++ (``spectrum_block`` returns them, GPU-free, for the test that
compares the two byte for byte).

``spectrum_presentation`` resolves the card on the GUI thread from the ``ResolvedVisualizerPresentation`` and the
composite's geometry (``rendering.native.composite.composite_geometry``): the Python renderer's presentation inputs
(the item's oriented size, ``logical_content_rect``, the viewport extent, the visual scale, the content fade, the
expanded record, the device pixel ratio) and the map from the target's pixel to the item's oriented logical coordinate
(``u_item_from_frag_x`` and ``_y``: the target is the card's drawn rect on whole device pixels, already in the content's
orientation, its texel (0, 0) at the top-left on every backend, N0.3 F1).

The product creates one through the Visualizer's native route (``rendering.quick.visualizer.native_route``).
"""
from __future__ import annotations

import json
from functools import lru_cache
from types import ModuleType
from typing import Any, Mapping

from rendering.native.composite import CompositeGeometry, CompositeItem, coming_window_pixels
from rendering.native.packet_reader import reader_config

#: The card's keys (``SpectrumPresentation::fromJson`` in ``spectrum.cpp``).
SPECTRUM_PRESENTATION_KEYS = ("quarters", "item_size", "oriented_size", "content_rect", "viewport_extent",
                              "visual_scale", "dpr", "content_fade", "expanded", "window_from_target",
                              "item_from_window", "target_size")


def _ortho_item_matrix(window_size: tuple[float, float], origin: tuple[float, float], *, single: bool) -> tuple:
    """The Python node's ``projectionMatrix() * matrix()`` for an item translated to ``origin`` in a window of
    ``window_size`` (logical) on OpenGL, column-major: Qt's own float32 product (``single``), or the same in double."""
    width, height = (float(v) for v in window_size)
    x, y = (float(v) for v in origin)
    if single:
        from PySide6.QtGui import QMatrix4x4

        projection = QMatrix4x4()
        projection.ortho(0.0, width, height, 0.0, 1.0, -1.0)     # QSGAbstractRenderer::setProjectionMatrixToRect
        item = QMatrix4x4()
        item.translate(x, y)
        return tuple(float(v) for v in (projection * item).data())
    m = [0.0] * 16
    m[0], m[5], m[10], m[15] = 2.0 / width, -2.0 / height, 1.0, 1.0
    m[12], m[13] = 2.0 * x / width - 1.0, 1.0 - 2.0 * y / height
    return tuple(m)


@lru_cache(maxsize=8)
def _window_projection(window_size: tuple[float, float], origin: tuple[float, float],
                       viewport: tuple[int, int, int, int], item_size: tuple[float, float],
                       quarters: int, oriented_size: tuple[float, float]) -> tuple:
    """Reuse only the numeric window map, in both original precisions, across stable frames/displays.

    Every matrix/inverse input is part of the key. Results are tuples; no presentation, geometry, scene or
    mutable card is retained. Target/reach and drawn content fields are still resolved on each call.
    """
    from rendering.quick.visualizer.implementations.spectrum import item_from_fragment

    single_matrix = _ortho_item_matrix(window_size, origin, single=True)
    double_matrix = _ortho_item_matrix(window_size, origin, single=False)
    rows = []
    for matrix in (single_matrix, double_matrix):
        mapping = item_from_fragment(matrix, viewport, item_size, quarters, oriented_size)
        if mapping is None:
            raise ValueError("the card's window map is degenerate")
        rows.append(mapping)  # item_from_fragment returns a pair of immutable tuples
    return single_matrix, rows[0], rows[1]


def compose_window_from_target(window_rows, target_origin: tuple[float, float],
                               ratio: float | tuple[float, float]) -> list[float]:
    """The target's pixel -> the window's, as rows x, y: the target's axes are the oriented item's (1 / ratio per
    pixel on each oriented axis, its origin at ``target_origin`` in the oriented item), composed with the exact (double)
    inverse of the window map ``window_rows`` (window pixel -> oriented item). ``ratio``: the window's
    logical-to-framebuffer ratio along the oriented item's x and y (the device pixel ratio only where the window's
    logical size times it is its framebuffer; audit 14 Nov, H1). A signed permutation with whole offsets; anything
    else raises."""
    sx, sy = (float(ratio), float(ratio)) if isinstance(ratio, (int, float)) else (float(ratio[0]), float(ratio[1]))
    (a, b, c), (d, e, f) = window_rows
    det = a * e - b * d
    inverse = ((e / det, -b / det), (-d / det, a / det))
    target_map = ((1.0 / sx, 0.0, float(target_origin[0])), (0.0, 1.0 / sy, float(target_origin[1])))
    composed: list[float] = []
    for row in inverse:
        coefficients = [row[0] * target_map[0][k] + row[1] * target_map[1][k] for k in range(3)]
        coefficients[2] -= row[0] * c + row[1] * f
        rounded = [float(round(value)) for value in coefficients]
        if max(abs(x - y) for x, y in zip(coefficients, rounded)) > 1e-3:
            raise ValueError(f"the target's pixel is not a whole-pixel image of the window's: {coefficients}")
        composed.extend(rounded)
    return composed


def item_target_rect(matrix: tuple, item_size: tuple[float, float], window_pixels: tuple[int, int],
                     window_from_target) -> list[float]:
    """The Python renderer's ``item_pixel_rect`` (its SceneTarget's rect: the item quad's outward cover of whole window
    pixels, from Qt's float32 item ``matrix``) in the target's pixels (left, top, width, height; top-first rows): the
    card's ``scene_item``, the core's one source of the item's rect (ABI 28; checkpoint audit 10, M2).
    ``window_from_target`` maps the target's pixel to the window's exactly (whole pixels), so its inverse is exact."""
    from types import SimpleNamespace

    from rendering.quick.scene3d.frame import item_pixel_rect

    frame = SimpleNamespace(matrix_values=tuple(float(v) for v in matrix),
                            logical_size=(float(item_size[0]), float(item_size[1])),
                            viewport=(0, 0, int(window_pixels[0]), int(window_pixels[1])))
    return window_rect_in_target(item_pixel_rect(frame), window_from_target)


def window_rect_in_target(rect, window_from_target) -> list[float]:
    """A rect of whole window pixels (left, bottom, width, height; y up: ``item_pixel_rect``'s) in the target's pixels
    (left, top, width, height; top-first rows), through the exact inverse of ``window_from_target``."""
    left, bottom, width, height = (float(v) for v in rect)
    a, b, c, d, e, f = (float(v) for v in window_from_target)
    det = a * e - b * d
    xs, ys = [], []
    for wx, wy in ((left, bottom), (left + width, bottom + height)):
        u, v = wx - c, wy - f
        xs.append((e * u - b * v) / det)
        ys.append((a * v - d * u) / det)
    x0, y0 = round(min(xs)), round(min(ys))
    return [float(x0), float(y0), float(round(max(xs)) - x0), float(round(max(ys)) - y0)]


def oriented_scene_card(matrix: tuple, item_size: tuple[float, float], oriented_size: tuple[float, float],
                        viewport: tuple[int, int, int, int], quarters: int) -> dict:
    """ABI 35: the card's Python oriented scene frame under a turned card (``orient_visualizer_scene_frame``, the frame
    Waveform's scene draws in): ``scene_oriented``, ``item_pixel_rect`` of the oriented frame (left, bottom, width,
    height in the oriented virtual viewport, y up: its SceneTarget's rect and the composite's ``uOrigin``), and
    ``scene_from_window``, the window's pixel to that viewport's (the oriented composite's ``sceneTexel``)."""
    from types import SimpleNamespace

    from rendering.quick.scene3d.frame import item_pixel_rect, oriented_scene_geometry, scene_from_window

    turned, oriented_viewport = oriented_scene_geometry(tuple(float(v) for v in matrix),
                                                        (float(item_size[0]), float(item_size[1])), viewport, quarters)
    rect = item_pixel_rect(SimpleNamespace(matrix_values=tuple(turned),
                                           logical_size=(float(oriented_size[0]), float(oriented_size[1])),
                                           viewport=oriented_viewport))
    return {"scene_oriented": [float(v) for v in rect], "scene_from_window": scene_from_window(quarters, viewport)}


def reach_covers(reached: Any, quarters: int, window_pixels: tuple[int, int]) -> dict:
    """The covers of a renderer's reached scene target frame (``reached``: its ``SceneTarget`` frame, in the oriented
    frame under a turned card, ``orient_visualizer_scene_frame``): ``window``, its whole window pixels (left, bottom,
    width, height; y up), and under a turned card ``oriented``, Python's own ``item_pixel_rect`` of it in the oriented
    viewport (the card's ``scene_oriented``), the window's rect its image through the exact inverse of
    ``scene_from_window`` (a signed permutation)."""
    from rendering.quick.scene3d.frame import item_pixel_rect, scene_from_window

    rect = tuple(float(v) for v in item_pixel_rect(reached))
    if not quarters % 4:
        return {"window": rect, "oriented": None}
    s0, s1, s2, s3, s4, s5 = scene_from_window(quarters, (0, 0, int(window_pixels[0]), int(window_pixels[1])))
    det = s0 * s4 - s1 * s3
    xs, ys = [], []
    for sx, sy in ((rect[0], rect[1]), (rect[0] + rect[2], rect[1] + rect[3])):
        u, v = sx - s2, sy - s5
        xs.append(round((s4 * u - s1 * v) / det))
        ys.append(round((s0 * v - s3 * u) / det))
    return {"window": (float(min(xs)), float(min(ys)), float(max(xs) - min(xs)), float(max(ys) - min(ys))),
            "oriented": rect}


def overflow_geometry(presentation: Any, snapshot: Any, reach: Any, *, window_size: tuple[float, float],
                      window_pixels: tuple[int, int], host_origin: tuple[float, float],
                      item_origin: tuple[float, float] | None, quad_aligned: bool = True) -> tuple[Any, dict | None]:
    """The composite of a mode whose content may reach past its card (``reach``: the render node's frame -> the
    renderer's reached scene target frame, or None to keep it to the card), and the reach's covers (``reach_covers``;
    None when the card keeps it: no reach, or a record that holds the overflow, ``renderer_overflow_held``). The node's
    frame is the card's own (Qt's float32 item matrix in the window, the snapshot drawn on it); the target covers the
    reach's window pixels, display-logical."""
    from rendering.native.composite import composite_geometry, window_pixel_ratio
    from rendering.quick.visualizer.render_contract import QuickVisualizerRenderFrame

    ratio = window_pixel_ratio(window_size, window_pixels)
    host_x, host_y = (float(v) for v in host_origin)
    window_x, window_y = (host_x, host_y) if item_origin is None else (float(item_origin[0]), float(item_origin[1]))
    frame = QuickVisualizerRenderFrame(
        snapshot=snapshot, viewport=(0, 0, int(window_pixels[0]), int(window_pixels[1])),
        logical_size=(float(presentation.outer_rect[2]), float(presentation.outer_rect[3])),
        matrix_values=_ortho_item_matrix(window_size, (window_x, window_y), single=True), quad_vao=1)
    reached = reach(frame)
    if reached is None:
        return composite_geometry(presentation, quad_aligned=quad_aligned, pixel_ratio=ratio), None
    covers = reach_covers(reached, int(presentation.content_rotation_quarters) % 4, window_pixels)
    left, bottom, width, height = covers["window"]
    top = float(window_pixels[1]) - bottom - height
    rect = (left / ratio[0] - (window_x - host_x), top / ratio[1] - (window_y - host_y), width / ratio[0],
            height / ratio[1])
    geometry = composite_geometry(presentation, overflow_requested=True, overflow_rect=rect,
                                  quad_aligned=quad_aligned, pixel_ratio=ratio)
    return geometry, (covers if geometry.overflow_admitted else None)


def drawn_presentation_values(presentation: Any) -> dict:
    """Only the drawn content fields, in the drawn record's own outer rect and quarter-turn basis.

    The committed item's geometry may have been rebased since this snapshot was published. None of its window
    projection is needed to resolve these six fields; keeping their arithmetic here avoids projecting it twice.
    """
    from widgets.spotify_visualizer.presentation_orientation import logical_rect_from_physical_rect

    quarters = int(presentation.content_rotation_quarters) % 4
    outer_x, outer_y, width, height = (float(v) for v in presentation.outer_rect)
    if width <= 0.0 or height <= 0.0:
        raise ValueError("the card's window map is degenerate")
    x, y, content_width, content_height = (float(v) for v in presentation.content_rect)
    content = (x - outer_x, y - outer_y, content_width, content_height)
    if quarters:
        content = logical_rect_from_physical_rect(content, physical_size=(width, height),
                                                 content_rotation_quarters=quarters)
    return {
        "content_rect": [float(v) for v in content],
        "viewport_extent": [float(v) for v in presentation.logical_viewport_extent],
        "visual_scale": float(presentation.uniform_visual_scale),
        "dpr": float(presentation.dpr),
        "content_fade": float(presentation.content_fade),
        "expanded": bool(presentation.expanded_display),
    }


def spectrum_presentation(presentation: Any, geometry: CompositeGeometry, *, window_size: tuple[float, float],
                          window_pixels: tuple[int, int], host_origin: tuple[float, float] | None = None,
                          item_origin: tuple[float, float] | None = None, scene_item: bool = False,
                          reach: dict | None = None, drawn_presentation: Any | None = None) -> dict:
    """The card as the native Spectrum draws it: ``presentation`` (a ``ResolvedVisualizerPresentation``) through its
    composite ``geometry``, in a window of ``window_size`` (logical) and ``window_pixels`` (its framebuffer). The item
    is the Python renderer's: the card's outer size, its content placed against the outer rect, the item itself lying
    at ``host_origin`` (display-logical: the content host, where the scene draws the card, ``native_route.
    content_host_origin``; None: the outer rect's origin) and at ``item_origin`` in the window (window-logical: the
    display's own place in the window added, an R-63 overscan above it; None: ``host_origin``, the display at the
    window's origin). R-217: an item taken at the outer origin while the host lies at the drawn card put the native
    content half a device pixel off the Python renderer's.

    The pixel arithmetic is the Python renderer's own (N2.5 rule (a), lead 14 Nov): ``window_from_target`` rebuilds the
    window's pixel (x right, y up from the window's bottom: the Python renderer's ``gl_FragCoord``) from the target's
    (top-left origin, the content's orientation) by whole-pixel offsets and signs, exactly; ``item_from_window`` is
    the Python renderer's ``item_from_fragment`` of Qt's float32 item matrix, row for row. ``reach``: an admitted
    overflow's covers (``overflow_geometry``): Python's SceneTarget is then the reached frame's, so ``scene_item`` (and
    a turned card's ``scene_oriented``) are its covers, not the item's. ``drawn_presentation`` supplies only the six
    drawn content fields when the committed item and snapshot have different presentation records."""
    from widgets.spotify_visualizer.presentation_orientation import logical_rect_from_physical_rect

    quarters = int(presentation.content_rotation_quarters) % 4
    outer_x, outer_y, outer_width, outer_height = (float(v) for v in presentation.outer_rect)
    item_size = (outer_width, outer_height)
    oriented_size = (outer_height, outer_width) if quarters & 1 else (outer_width, outer_height)

    def oriented(rect) -> tuple[float, float, float, float]:
        if quarters == 0:
            return tuple(float(v) for v in rect)            # type: ignore[return-value]
        return tuple(float(v) for v in logical_rect_from_physical_rect(
            rect, physical_size=item_size, content_rotation_quarters=quarters))   # type: ignore[return-value]

    host_x, host_y = (outer_x, outer_y) if host_origin is None else (float(host_origin[0]), float(host_origin[1]))
    window_x, window_y = (host_x, host_y) if item_origin is None else (float(item_origin[0]), float(item_origin[1]))
    target_x, target_y, target_width, target_height = geometry.rect
    target = oriented((target_x - host_x, target_y - host_y, target_width, target_height))
    # The rect's device pixels are counted with the window's own ratio per window axis; the oriented item's x is the
    # window's y under an odd quarter turn.
    ratio_x, ratio_y = geometry.ratio
    oriented_ratio = (ratio_y, ratio_x) if quarters & 1 else (ratio_x, ratio_y)
    texture_width, texture_height = geometry.texture_size
    viewport = (0, 0, int(window_pixels[0]), int(window_pixels[1]))
    single_matrix, single_rows, double_rows = _window_projection(
        (float(window_size[0]), float(window_size[1])), (window_x, window_y), viewport,
        item_size, quarters, oriented_size)
    window_from_target = compose_window_from_target(double_rows, (target[0], target[1]), oriented_ratio)
    extra = {}
    if scene_item:
        # ABI 28 (the generic item's card): Python's SceneTarget rect, from the same float32 matrix as the rows above.
        extra["scene_item"] = item_target_rect(single_matrix, item_size, window_pixels, window_from_target)
        # Python's only (never the core's: ``shown_card`` keeps the core's keys): the window's framebuffer, the
        # viewport a generic mode's settings read where the Python renderer reads ``frame.viewport`` (Extruded
        # Spectrum's Mirror Faces wallpaper map, ``extruded_spectrum_values.settings``).
        extra["window_pixels"] = [int(window_pixels[0]), int(window_pixels[1])]
        if quarters:
            extra.update(oriented_scene_card(single_matrix, item_size, oriented_size, viewport, quarters))
        if reach is not None:
            extra["scene_item"] = window_rect_in_target(reach["window"], window_from_target)
            if quarters:
                extra["scene_oriented"] = [float(v) for v in reach["oriented"]]
    return extra | {
        "quarters": quarters,
        "item_size": [outer_width, outer_height],
        "oriented_size": list(oriented_size),
        # fragPixel (the target's pixel centre, top-left origin) -> the window's pixel (y up), exact.
        "window_from_target": window_from_target,
        # The window's pixel -> the item's oriented logical coordinate: the Python renderer's own float32 rows.
        "item_from_window": [*single_rows[0], *single_rows[1]],
        "target_size": [float(texture_width), float(texture_height)],
    } | drawn_presentation_values(presentation if drawn_presentation is None else drawn_presentation)


def window_metrics(item: Any, composite: Any, *,
                   coming: bool = False) -> tuple[tuple[float, float], tuple[int, int]]:
    """``item``'s window: its logical size and its framebuffer's pixels, the target Qt's projection maps
    ``QRectF(0, 0, window.size())`` onto, as Qt's own swapchain or redirect target reports it through the native item
    (``CompositeItem.window_pixels``; audit N29 L1: no platform call, no rounding of the logical size). Raises
    ``WindowNotReady`` with no window, and ``FramebufferNotReady`` while the native item has not synchronised with the
    window as it is now (not exposed yet, or resized since: round 2, M3). ``coming``: for a window resized since, the
    pixels its next frame will have (``composite.coming_window_pixels``) in place of that refusal, where they can be
    known; what the item then reads wins."""
    window = item.window()
    if window is None:
        raise WindowNotReady("the native item has no window")
    pixels = composite.window_pixels()
    if pixels is None and coming:
        pixels = coming_window_pixels(window)
    if pixels is None:
        raise FramebufferNotReady("the native item has not synchronised with its window's framebuffer yet")
    return (float(window.width()), float(window.height())), pixels


class WindowNotReady(RuntimeError):
    """The native item's window is not there yet, or has no framebuffer yet (an ordinary startup state)."""


class FramebufferNotReady(WindowNotReady):
    """The window is there, but the native item has not synchronised with its framebuffer as it is now (before the
    window's first frame, or after a resize): the window's next frame brings it."""


class NativeSpectrum:
    """Spectrum on one composite item (``NativeCore.spectrum``): bound to a stream, given the card, destroyed with its
    composite. Every call is the GUI thread's and returns at once (a retire never waits, D1)."""

    def __init__(self, module: ModuleType, composite: CompositeItem) -> None:
        self._module = module
        self.composite = composite

    def _handle(self) -> int:
        return self.composite._live()

    def bind(self, mapping_name: str, *, expect: Mapping[str, int] | None = None, controls: tuple[str, ...] = ()) -> None:
        """Draw from this frame stream (the previous one retires); ``expect``: its identity; ``controls``: a harness's
        reader controls (``READER_CONTROLS``)."""
        self._module.composite_spectrum_bind(self._handle(), str(mapping_name), reader_config(expect, tuple(controls)))

    def unbind(self) -> None:
        self._module.composite_spectrum_unbind(self._handle())

    def retire(self) -> None:
        """Any thread: the bound stream stores Retiring at once (D1); :meth:`unbind` then releases it."""
        self._module.composite_spectrum_retire(self._handle())

    def present(self, presentation: Any, geometry: CompositeGeometry, *, window_size: tuple[float, float],
                window_pixels: tuple[int, int]) -> dict:
        """The card as shown; returns what was handed over."""
        card = spectrum_presentation(presentation, geometry, window_size=window_size, window_pixels=window_pixels)
        self.present_raw(card)
        return card

    def present_raw(self, card: Mapping[str, Any]) -> None:
        missing = [key for key in SPECTRUM_PRESENTATION_KEYS if key not in card]
        if missing:
            raise ValueError(f"the Spectrum card misses {', '.join(missing)}")
        self._module.composite_spectrum_present(self._handle(), json.dumps(dict(card)))

    def program(self, pack: bytes | None) -> None:
        """The fragment pack the item draws (``rendering.native.program_values.mode_fragment_pack``; None: the
        module's compiled-in copy, a harness control only). A new pack rebuilds the pipeline at the next record."""
        self._module.composite_spectrum_program(self._handle(), None if pack is None else bytes(pack))

    def settings(self, values: Mapping[str, Any]) -> None:
        """The Settings- and card-derived members by name (``spectrum_settings_values``); refused (ValueError) on an
        unknown name, a wrong size or a per-frame member. Unchanged settings record nothing."""
        from rendering.native.program_values import settings_json

        self._module.composite_spectrum_settings(self._handle(), settings_json(values))

    def update(self) -> None:
        """A frame of the item (the wake's present request)."""
        self._module.composite_update(self._handle())

    def drop_retained_frame(self) -> None:
        self._module.composite_spectrum_drop(self._handle())

    def head(self) -> dict | None:
        """The bound stream's newest whole slot head; consumes nothing (D2)."""
        return self._module.composite_spectrum_head(self._handle())

    def state(self) -> dict:
        return json.loads(self._module.composite_spectrum_state(self._handle()))

    def wait_paused(self, timeout_ms: int) -> bool:
        """The ``pause_in_copy`` hook: the bound reader is paused inside a copy."""
        return bool(self._module.composite_spectrum_wait_paused(self._handle(), int(timeout_ms)))

    def resume(self) -> None:
        self._module.composite_spectrum_resume(self._handle())


def spectrum_block(module: ModuleType, record: bytes, card: Mapping[str, Any], pack: bytes | None,
                   settings: Mapping[str, Any]) -> tuple[bytes | None, dict]:
    """The SpectrumDraw block the native Spectrum uploads for ``record`` (a version-1 Spectrum record) under ``card``,
    drawn by ``pack`` with ``settings`` by name (GPU-free), and its facts (``reason`` when nothing is drawn;
    ``unfilled``: the members neither side filled)."""
    from rendering.native.program_values import settings_json

    block, facts = module.spectrum_block(bytes(record), json.dumps(dict(card)),
                                         None if pack is None else bytes(pack), settings_json(settings))
    return block, json.loads(facts)


__all__ = ["FramebufferNotReady", "NativeSpectrum", "SPECTRUM_PRESENTATION_KEYS", "WindowNotReady", "spectrum_block", "spectrum_presentation",
           "window_metrics"]
