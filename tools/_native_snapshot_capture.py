"""A tool's Visualizer stills and frames drawn by the screensaver's own native route (``native_capture``), read back
from the process's hidden host: the one renderer, as the product draws it. Shared by the authoring tools that drew
through the Python render host before it went (the Guided Setup previews, Neon Lake's captures, Sphere's goldens).
"""
from __future__ import annotations

from typing import Any

#: The two backgrounds a straight-alpha still is drawn over (``straight_rgba``).
_MATTES = ((0, 0, 0), (255, 255, 255))


def open_capture(width: int, height: int, *, background: tuple[int, int, int] = (0, 0, 0)) -> Any:
    """A ``NativeFrameCapture`` in a hidden host of at least ``width`` x ``height`` device pixels, the application
    made with the Quick graphics bootstrap when there is none yet. The caller closes it."""
    from rendering.quick.visualizer.native_capture import NativeFrameCapture, reserve_hidden_host
    from tools.native_transition_capture import _close_host_at_exit, ensure_application

    ensure_application()
    _close_host_at_exit()                   # a tool runs no event loop: its kept host would hold the exit
    reserve_hidden_host(int(width), int(height))
    return NativeFrameCapture(background=background)


def snapshot_identity(snapshot: Any, mode: str | None = None) -> Any:
    """The stream identity of ``snapshot``'s logical frame (the route binds by it)."""
    from rendering.quick.visualizer.native_capture import CaptureIdentity

    logical = snapshot.logical
    return CaptureIdentity(str(mode or logical.mode_id), int(logical.runtime_generation),
                           int(logical.engine_generation), int(logical.activation_id))


def draw(capture: Any, snapshot: Any, size: tuple[int, int], *, mode: str | None = None,
         item_rect: tuple | None = None, dpr: float = 1.0) -> Any:
    """``snapshot`` drawn into ``size`` device pixels: top-down RGBA rows (numpy, opaque over the capture's
    background). ``item_rect``: the card's logical rect in the frame (the whole frame when None)."""
    return capture.capture(snapshot, snapshot_identity(snapshot, mode), (int(size[0]), int(size[1])),
                           item_rect=item_rect, dpr=float(dpr), authority=True)


def straight_rgba(snapshot: Any, size: tuple[int, int], *, mode: str | None = None, item_rect: tuple | None = None,
                  dpr: float = 1.0, prime: tuple = ()) -> Any:
    """``snapshot`` on transparency, straight alpha (numpy RGBA rows): drawn over black and over white by two fresh
    routes, the coverage is what the white shows through (a = 1 - (white - black) / 255, the brightest channel's) and
    the colour the black frame's over that coverage. Additive light with no coverage of its own (a glow) reads as
    white at its own strength here: draw those over an opaque backdrop instead. ``prime``: snapshots each route draws
    first (an earlier frame, so a fade the route holds has settled)."""
    import numpy

    frames = []
    for background in _MATTES:
        capture = open_capture(*size, background=background)
        try:
            for earlier in prime:
                draw(capture, earlier, size, mode=mode, item_rect=item_rect, dpr=dpr)
            frames.append(draw(capture, snapshot, size, mode=mode, item_rect=item_rect, dpr=dpr)
                          .astype(numpy.float32))
        finally:
            capture.close()
    black, white = frames
    alpha = numpy.clip(255.0 - (white[..., :3] - black[..., :3]).max(axis=-1, keepdims=True), 0.0, 255.0)
    rgb = numpy.where(alpha > 0.0, black[..., :3] * 255.0 / numpy.maximum(alpha, 1.0), 0.0)
    return numpy.concatenate((numpy.clip(rgb, 0.0, 255.0), alpha), axis=-1).round().astype(numpy.uint8)
