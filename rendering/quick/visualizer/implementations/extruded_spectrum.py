"""Extruded Spectrum's scene terms: Spectrum's bars as lit 3D boxes, as the native route draws them.

The native generic mode draws the bars (``rendering/native/extruded_spectrum_*``); this module holds the terms both
the route and the engine read: the activation's quality, the bar records, the hue phase, and the scene (layout,
field, view and fit) with the frame the scene target covers. With overflow allowed (3D + frameless: not contained to
its frame) that frame is everything the bars can draw for the view (``extruded_reach``), up to the whole window.
"""

from __future__ import annotations

import struct
from types import SimpleNamespace

from core.settings.visualizer_mode_registry import EXTRUDED_CAST_SHADOW_AVAILABLE

from rendering.gl_programs.spectrum_options import SPECTRUM_MAX_BARS
from rendering.gl_programs.extruded_spectrum_program import (
    EXTRUDED_HUE_DRIFT_RATE,
    EXTRUDED_MAX_DEPTH,
    EXTRUDED_MAX_TILT,
    EXTRUDED_MAX_TURN,
    EXTRUDED_SHADOW_LOOKS,
    extruded_fit,
    extruded_fullscreen_fit,
    extruded_reach,
    extruded_shadow_kept,
    extruded_shadow_length,
)
from rendering.gl_programs.scene3d import scene3d_detail, scene_samples
from rendering.quick.scene3d.frame import reach_item_frame

from ..implementation_values import parameter
from .spectrum import compute_quick_spectrum_layout

_MAX_BARS = SPECTRUM_MAX_BARS


def extruded_quality(parameters) -> tuple[int, float]:
    """(samples, Mirror Faces strength) for the activation's 3D Detail tier: the tier's overlay
    multisampling with Smooth Edges on, single-sampled with it off (8 Dec 2026: at most 2x, so a factor had no effect); Mirror Faces off where the tier has no reflections or
    no wallpaper is there to reflect (the ``backdrop`` parameter)."""
    detail = scene3d_detail(parameter(parameters, "scene3d_detail"))
    smooth = bool(parameter(parameters, "extruded_spectrum_smooth_edges"))
    mirror = float(parameter(parameters, "extruded_spectrum_face_mirror")) if detail.reflections else 0.0
    if parameter(parameters, "backdrop") is None:
        mirror = 0.0
    samples = scene_samples(detail)
    return (samples if smooth else min(1, samples)), mirror


def extruded_shadow(parameters) -> tuple[float, float]:
    """The cast shadow's (length in bar heights as the view asks, strength): (0, 0) where none is drawn."""
    strength = max(0.0, min(1.0, float(parameter(parameters, "extruded_spectrum_shadow_strength"))))
    if not EXTRUDED_CAST_SHADOW_AVAILABLE or strength <= 0.0 or not bool(
            parameter(parameters, "extruded_spectrum_shadow_enabled")):
        return 0.0, 0.0
    return extruded_shadow_length(EXTRUDED_SHADOW_LOOKS[str(parameter(parameters, "extruded_spectrum_shadow_reach"))],
                                  EXTRUDED_MAX_TILT * float(parameter(parameters, "extruded_spectrum_tilt")),
                                  EXTRUDED_MAX_TURN * float(parameter(parameters, "extruded_spectrum_turn"))), strength


def extruded_bar_records(levels, peaks, count: int, order=None) -> bytes:
    """One (level, peak, bar index) std430 record per bar in draw ``order`` (default: by index),
    levels already carrying Spectrum's upload transfer."""
    values = []
    for index in (range(count) if order is None else order):
        values.extend((levels[index], peaks[index], float(index)))
    return struct.pack(f"<{3 * count}f", *values)


def extruded_hue_shift(animation_time: float, hue_drift: float) -> float:
    """Resolve the authored spectral hue phase without render-state side effects."""
    return (float(animation_time) * EXTRUDED_HUE_DRIFT_RATE * float(hue_drift)) % 1.0


def extruded_fit_memo() -> SimpleNamespace:
    """A fresh fit memo for ``extruded_scene``: the fit is recomputed only when the view or the card's shape changes."""
    return SimpleNamespace(fit_key=None, fit=(1.0, 0.0), xoffset=0.0, shadow=0.0)


def extruded_scene(frame, memo: SimpleNamespace):
    """(layout, field, centre, depth, tilt, turn, reflection, overflow, fit) for this frame's view
    and shape, or None when there is nothing to draw; the fit is recomputed only when they change
    (kept on ``memo``, an ``extruded_fit_memo``, with ``memo.shadow``: the cast shadow's drawn length)."""
    snapshot = frame.snapshot
    presentation = snapshot.presentation
    parameters = snapshot.logical.mode_state.parameters
    count = min(_MAX_BARS, int(snapshot.logical.common.bar_count))
    if count <= 0:
        return None
    layout = compute_quick_spectrum_layout(
        local_content_rect=frame.logical_content_rect,
        viewport_extent=presentation.logical_viewport_extent,
        visual_scale=presentation.uniform_visual_scale,
        bar_count=count,
    )
    content_x, content_y, content_width, content_height = layout.content_rect
    margin_y = 6.0 * presentation.uniform_visual_scale
    field = (content_x, content_y + margin_y, content_width, content_height - 2.0 * margin_y)
    height = field[3]
    if height <= 0.0:
        return None
    centre = layout.bars_left + 0.5 * layout.bar_span
    depth = min(EXTRUDED_MAX_DEPTH, layout.bar_width / height * float(parameter(parameters,
                                                                                 "extruded_spectrum_depth")))
    tilt = EXTRUDED_MAX_TILT * float(parameter(parameters, "extruded_spectrum_tilt"))
    turn = EXTRUDED_MAX_TURN * float(parameter(parameters, "extruded_spectrum_turn"))
    reflection = float(parameter(parameters, "extruded_spectrum_reflection"))
    overflow = bool(parameter(parameters, "extruded_spectrum_allow_overflow"))
    expanded = bool(getattr(presentation, "expanded_display", False))
    shadow = extruded_shadow(parameters)[0]
    key = (round(layout.bar_span / height, 6), round(depth, 6), round(tilt, 6), round(turn, 6),
           round(reflection, 6), round(content_width / height, 6), overflow, expanded, shadow)
    if key != memo.fit_key:
        if expanded:
            scale, floor, memo.xoffset = extruded_fullscreen_fit(
                0.5 * layout.bar_span / height, depth, tilt, reflection, content_width / height, turn)
            memo.fit, memo.shadow = (scale, floor), shadow
        else:
            view = (0.5 * layout.bar_span / height, depth, tilt, reflection, content_width / height, turn, overflow)
            memo.shadow = extruded_shadow_kept(*view, shadow)
            memo.fit = extruded_fit(*view, memo.shadow)
            memo.xoffset = 0.0
        memo.fit_key = key
    if expanded:
        centre = content_x + 0.5 * content_width + memo.xoffset * height
    return layout, field, centre, depth, tilt, turn, reflection, overflow, memo.fit


def extruded_target_frame(frame, scene):
    """The frame the scene target covers: the item, or with overflow everything the bars can
    draw, up to the whole window (3D + frameless: not contained to its frame)."""
    if scene is None or not scene[7]:
        return frame
    layout, field, centre, depth, tilt, turn, reflection, _overflow, fit = scene
    return reach_item_frame(frame, extruded_reach(
        field, centre, 0.5 * layout.bar_span / field[3], depth, tilt, turn, fit, reflection,
        extruded_shadow(frame.snapshot.logical.mode_state.parameters)[0]))


__all__ = ["extruded_bar_records", "extruded_fit_memo", "extruded_hue_shift", "extruded_quality", "extruded_scene",
           "extruded_shadow", "extruded_target_frame"]
