"""Spectrum's layout, decor, shader levels and settings values, as the native route draws them (``spectrum.frag``)."""

from __future__ import annotations

import operator
from dataclasses import dataclass
from typing import Sequence

from widgets.spotify_visualizer.spectrum_frame_inputs import DEFAULT_BAR_GAP, MAX_LEVELS, input_names, read_style
from widgets.spotify_visualizer.spectrum_solid_hysteresis import (
    SPECTRUM_SHADER_INPUT_SCALE,
    compute_spectrum_height_scale,
)

from ..implementation_values import parameter, rgba, shader_block
from rendering.gl_programs.spectrum_options import SPECTRUM_PATTERN_ANCHORS, SPECTRUM_PATTERNS


_MAX_BARS = MAX_LEVELS
#: The block's layout from ``spectrum.frag``'s own declaration (``shader_block``).
SPECTRUM_BLOCK = shader_block("spectrum.frag", "SpectrumDraw")
# The space between bars in px at scale 1: the long-standing fixed value (``DEFAULT_BAR_GAP``, declared with the
# frame inputs), and the most Bar Gap admits.
MAX_BAR_GAP = 4.0


def resolve_spectrum_decor_uniforms(
    parameters, visual_scale: float,
) -> tuple[tuple[str, str, tuple], ...]:
    """(uniform, kind, values) for Spectrum's optional decoration from its frame parameters.

    Every value is already resolved by the presentation owner (``spectrum_decor``): this only maps it to the
    shader's units. Mixes are the owner's fade envelopes; a strength rides on its mix.
    """

    def unit(name: str) -> float:
        return max(0.0, min(1.0, float(parameter(parameters, name))))

    pattern = str(parameter(parameters, "spectrum_pattern_shown"))
    pattern_index = SPECTRUM_PATTERNS.index(pattern) if pattern in SPECTRUM_PATTERNS else 0
    return (
        ("u_ghost_custom_mix", "1f", (unit("spectrum_ghost_custom_mix"),)),
        ("u_ghost_color", "4f", rgba(parameter(parameters, "spectrum_ghost_color"))),
        ("u_ghost_fill_mix", "1f", (unit("spectrum_ghost_fill_mix"),)),
        ("u_ghost_gradient_mix", "1f", (unit("spectrum_ghost_gradient_mix"),)),
        ("u_ghost_tip_color", "4f", rgba(parameter(parameters, "spectrum_ghost_tip_color"))),
        ("u_gloss", "1f", (unit("spectrum_gloss"),)),
        ("u_fill_gradient_mix", "1f", (unit("spectrum_fill_gradient_mix"),)),
        ("u_fill_tip_color", "4f", rgba(parameter(parameters, "spectrum_fill_tip_color"))),
        ("u_peak_cap_mix", "1f", (unit("spectrum_peak_caps_mix"),)),
        ("u_peak_cap_color", "4f", rgba(parameter(parameters, "spectrum_peak_cap_color"))),
        ("u_peak_cap_thickness", "1f", (
            max(1.0, min(6.0, float(parameter(parameters, "spectrum_peak_cap_thickness"))))
            * max(0.01, float(visual_scale)),)),
        ("u_pattern", "1i", (pattern_index,)),
        ("u_pattern_shared", "1i", (
            1 if str(parameter(parameters, "spectrum_pattern_anchor_shown")) == SPECTRUM_PATTERN_ANCHORS[1] else 0,)),
        ("u_pattern_mix", "1f", (
            unit("spectrum_pattern_mix") * unit("spectrum_pattern_strength") if pattern_index else 0.0,)),
        ("u_pattern_color", "4f", rgba(parameter(parameters, "spectrum_pattern_color"))),
        ("u_pattern_scale", "1f", (
            max(0.25, min(4.0, float(parameter(parameters, "spectrum_pattern_scale")))),)),
    )


# Every frame parameter ``resolve_spectrum_decor_uniforms`` reads, fetched in ONE C call so a frame whose decoration
# did not change costs no per-option Python work (the options are default-off; at rest they must cost nothing).
# The names are the frame-input declaration's (``spectrum_frame_inputs``), the one list the native schema is built
# from (N2.3).
_DECOR_SOURCES = input_names(source="parameters", decor=True)
_decor_sources = operator.itemgetter(*_DECOR_SOURCES)
# The parameters read on every frame, likewise fetched in one call and only through the declaration.
_PER_FRAME_PARAMETERS = input_names(source="parameters", per_frame=True)
_per_frame_parameters = operator.itemgetter(*_PER_FRAME_PARAMETERS)


def _read_per_frame_parameters(parameters) -> dict[str, object]:
    try:
        return dict(zip(_PER_FRAME_PARAMETERS, _per_frame_parameters(parameters)))
    except KeyError:
        # The required-parameter contract names the missing one.
        return {name: parameter(parameters, name) for name in _PER_FRAME_PARAMETERS}


_DECOR_UNIFORMS = (
    "u_ghost_custom_mix", "u_ghost_color", "u_ghost_fill_mix", "u_ghost_gradient_mix", "u_ghost_tip_color",
    "u_gloss", "u_fill_gradient_mix", "u_fill_tip_color", "u_peak_cap_mix", "u_peak_cap_color", "u_peak_cap_thickness",
    "u_pattern", "u_pattern_shared", "u_pattern_mix", "u_pattern_color", "u_pattern_scale",
)


_RIM_UNIFORMS = ("u_spectrum_glow_sharpness", "u_spectrum_glow_left", "u_spectrum_glow_right")


def _rim_values(inputs) -> dict[str, float]:
    """The rim glow's shape and side envelopes (Rim Sharpness; Rim Placement as the presentation owner fades it)."""
    def unit(name: str) -> float:
        return max(0.0, min(1.0, float(inputs[name])))
    return {"u_spectrum_glow_sharpness": unit("spectrum_glow_sharpness"),
            "u_spectrum_glow_left": unit("spectrum_glow_left_mix"),
            "u_spectrum_glow_right": unit("spectrum_glow_right_mix")}


def prepare_spectrum_shader_levels(
    bars: Sequence[object],
    peaks: Sequence[object],
    *,
    bar_count: int,
) -> tuple[list[float], list[float]]:
    """Return fixed-width shader arrays with the historical final transfer.

    Authored Spectrum bars stay in their canonical logical domain.  The old GL
    renderer applied ``0.55`` only at upload time; retained Quick presentation
    must do the same rather than weakening the BeatEngine or frame runtime.
    """

    count = min(_MAX_BARS, max(0, int(bar_count)))
    resolved_bars = [float(value) for value in bars[:count]]
    if len(resolved_bars) < count:
        resolved_bars.extend([0.0] * (count - len(resolved_bars)))

    resolved_peaks = [float(value) for value in peaks[:count]]
    if len(resolved_peaks) < count:
        resolved_peaks.extend(resolved_bars[len(resolved_peaks):count])

    for index in range(count):
        resolved_bars[index] *= SPECTRUM_SHADER_INPUT_SCALE
        resolved_peaks[index] *= SPECTRUM_SHADER_INPUT_SCALE

    resolved_bars.extend([0.0] * (_MAX_BARS - len(resolved_bars)))
    resolved_peaks.extend([0.0] * (_MAX_BARS - len(resolved_peaks)))
    return resolved_bars, resolved_peaks


def item_from_fragment(
    matrix_values: Sequence[float],
    viewport: Sequence[float],
    item_size: Sequence[float],
    content_rotation_quarters: int,
    resolution: Sequence[float],
) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """The affine map from window pixels (``gl_FragCoord.xy``) to the item-local logical coordinates the quad's
    interpolated ``v_uv * u_resolution`` stands for, as two rows (x, y) of a 2 x 3 matrix; None when the item's
    matrix is not affine (a 3D transform) or degenerate.

    It inverts exactly what the rasteriser does (viewport, the item matrix, the quad's ``aPosition * uItemSize``, the
    content rotation of ``logicalUvFromPhysicalUv``), so every fragment of the full-field quad gets its coordinate from
    one continuous function: the quad's two triangles, which each interpolate ``v_uv`` with their own rounding, no
    longer disagree about which side of a bar edge lying on a pixel centre a column falls (1B.10's diagonal seam)."""
    m = [float(value) for value in matrix_values]
    # Column-major: m[col * 4 + row]. The w row must be (0, 0, *, 1) for the item plane (z = 0).
    if abs(m[3]) > 1e-12 or abs(m[7]) > 1e-12 or abs(m[15] - 1.0) > 1e-12:
        return None
    a00, a01, a10, a11 = m[0], m[4], m[1], m[5]
    det = a00 * a11 - a01 * a10
    vx, vy, vw, vh = (float(value) for value in viewport)
    width, height = (float(value) for value in item_size)
    if abs(det) < 1e-18 or vw <= 0.0 or vh <= 0.0 or width <= 0.0 or height <= 0.0:
        return None
    i00, i01, i10, i11 = a11 / det, -a01 / det, -a10 / det, a00 / det
    # ndc = (2 / vw, 2 / vh) * window + (-2 vx / vw - 1, -2 vy / vh - 1); position = A^-1 (ndc - translation).
    ox, oy = -2.0 * vx / vw - 1.0 - m[12], -2.0 * vy / vh - 1.0 - m[13]
    sx, sy = 2.0 / vw, 2.0 / vh
    ux = (i00 * sx / width, i01 * sy / width, (i00 * ox + i01 * oy) / width)      # physical uv (aPosition)
    uy = (i10 * sx / height, i11 * sy / height, (i10 * ox + i11 * oy) / height)

    def one_minus(row):
        return (-row[0], -row[1], 1.0 - row[2])
    quarters = int(content_rotation_quarters) & 3
    lx, ly = {0: (ux, uy), 1: (uy, one_minus(ux)), 2: (one_minus(ux), one_minus(uy)), 3: (one_minus(uy), ux)}[quarters]
    rx, ry = (float(value) for value in resolution)
    return (tuple(rx * value for value in lx), tuple(ry * value for value in ly))


@dataclass(frozen=True, slots=True)
class QuickSpectrumLayout:
    content_rect: tuple[float, float, float, float]
    bars_left: float
    bar_width: float
    bar_gap: float
    bar_span: float
    segment_count: int
    height_scale: float


def compute_quick_spectrum_layout(
    *,
    local_content_rect: Sequence[object],
    viewport_extent: Sequence[object],
    visual_scale: float,
    bar_count: int,
    bar_gap: float = DEFAULT_BAR_GAP,
) -> QuickSpectrumLayout:
    """``bar_gap``: the authored space between bars (``spectrum_bar_gap``, px at scale 1, 0 to ``MAX_BAR_GAP``);
    the bars always fill the same span, so a narrower gap widens them and 0 joins them into one field."""
    if len(local_content_rect) != 4 or len(viewport_extent) != 2:
        raise ValueError("Spectrum layout geometry is incomplete")
    content_x, content_y, content_width, content_height = (
        float(value) for value in local_content_rect
    )
    extent_height = float(viewport_extent[1])
    scale = float(visual_scale)
    count = int(bar_count)
    if min(content_width, content_height, extent_height, scale) <= 0.0:
        raise ValueError("Spectrum layout geometry must be positive")
    if count <= 0 or count > _MAX_BARS:
        raise ValueError(f"Spectrum bar count must be in [1, {_MAX_BARS}]")

    margin = 8.0 * scale
    left_inset = 1.0 * scale
    right_inset = 3.0 * scale
    gap = max(0.0, min(MAX_BAR_GAP, float(bar_gap))) * scale
    bar_region_width = (
        content_width - (2.0 * margin) - left_inset - right_inset
    )
    total_gap = gap * max(0, count - 1)
    usable_width = bar_region_width - total_gap
    if usable_width <= 0.0:
        raise ValueError("Spectrum viewport is too narrow for its bars")
    bar_width = usable_width / count
    span = (bar_width * count) + total_gap
    inner_height = max(0.0, extent_height - 12.0)
    segments = max(8, min(64, int(inner_height // 5.0)))
    return QuickSpectrumLayout(
        content_rect=(content_x, content_y, content_width, content_height),
        bars_left=content_x + margin + left_inset,
        bar_width=bar_width,
        bar_gap=gap,
        bar_span=span,
        segment_count=segments,
        height_scale=compute_spectrum_height_scale(extent_height),
    )



#: The members the native core computes per frame from the record (``kSpectrumFrameMembers`` in
#: ``native/core/src/spectrum.cpp``); every other member of SpectrumDraw is a setting (``spectrum_settings_values``).
SPECTRUM_FRAME_MEMBERS = ("u_bars", "u_peaks", "u_bar_count", "u_bars_left", "u_bar_width_px", "u_bar_gap_px",
                          "u_bar_span_px", "u_rainbow_hue_offset", "u_ghost_hue_offset", "u_time", "u_playing")


def spectrum_settings_values(logical, presentation, *, item_size: Sequence[float], oriented_size: Sequence[float],
                             content_rotation_quarters: int, content_rect: Sequence[float],
                             item_from_window: Sequence[float], window_from_target: Sequence[float],
                             target_px: Sequence[float]) -> dict[str, object]:
    """Every SpectrumDraw member that comes from Settings or the card, by name, as ``QuickSpectrumRenderer.render``
    writes it (the same helpers, the same arithmetic): the values the native core packs by reflected name (N2.5's
    standing port rule; ``native/core/src/program_blocks.h``). ``presentation`` is the drawn one (the snapshot's);
    the placement (``item_from_window`` rows x then y, ``window_from_target``, ``target_px``) and the item's sizes
    are the card's. uMatrix is the Python quad's (zeros: the core draws its own triangle)."""
    mode_state = logical.mode_state
    style = read_style(logical.common.style)
    inputs = _read_per_frame_parameters(mode_state.parameters)
    scale = presentation.uniform_visual_scale
    layout = compute_quick_spectrum_layout(local_content_rect=content_rect,
                                           viewport_extent=presentation.logical_viewport_extent,
                                           visual_scale=scale, bar_count=1, bar_gap=style["bar_gap"])
    values: dict[str, object] = {
        "uMatrix": (0.0,) * 16,
        "uItemSize": tuple(float(v) for v in item_size),
        "uContentRotationQuarters": int(content_rotation_quarters),
        "u_resolution": tuple(float(v) for v in oriented_size),
        "u_dpr": presentation.dpr,
        "u_viewport_origin_px": (0.0, 0.0),
        "u_quick_item_coords": 1,
        "u_item_from_frag": 1,
        "u_item_from_frag_x": tuple(item_from_window[:3]),
        "u_item_from_frag_y": tuple(item_from_window[3:6]),
        "u_window_from_target_x": tuple(window_from_target[:3]),
        "u_window_from_target_y": tuple(window_from_target[3:6]),
        "u_target_px": tuple(float(v) for v in target_px),
        "u_content_rect": tuple(layout.content_rect),
        "u_visual_scale": scale,
        "u_segments": layout.segment_count,
        "u_fill_color": tuple(rgba(style["fill_color"])),
        "u_border_color": tuple(rgba(style["border_color"])),
        "u_fade": presentation.content_fade,
        "u_bar_height_scale": layout.height_scale,
        "u_single_piece": 1 if bool(style["single_piece"]) else 0,
        "u_border_radius": max(0.0, float(style["border_radius"])) * scale,
        "u_ghost_alpha": (max(0.0, min(1.0, float(inputs["spectrum_ghost_alpha"])))
                          if bool(inputs["spectrum_ghosting_enabled"]) else 0.0),
        "u_spectrum_glow_enabled": 1 if bool(inputs["spectrum_glow_enabled"]) else 0,
        "u_spectrum_glow_intensity": max(0.0, min(1.5, float(inputs["spectrum_glow_intensity"]))),
        "u_spectrum_glow_color": tuple(rgba(inputs["spectrum_glow_color"])),
        **_rim_values(inputs),
        "u_rainbow_ghost": 1 if bool(inputs["spectrum_rainbow_ghost"]) else 0,
        "u_rainbow_per_bar": 1 if bool(inputs["rainbow_per_bar"]) else 0,
        "u_rainbow_fill": 1 if bool(inputs["spectrum_rainbow_fill"]) else 0,
        "u_rainbow_border": 1 if bool(inputs["spectrum_rainbow_border"]) else 0,
    }
    for name, _kind, decor_values in resolve_spectrum_decor_uniforms(mode_state.parameters, scale):
        values[name] = decor_values if len(decor_values) > 1 else decor_values[0]
    return values


__all__ = [
    "item_from_fragment",
    "resolve_spectrum_decor_uniforms",
    "QuickSpectrumLayout",
    "SPECTRUM_BLOCK",
    "SPECTRUM_FRAME_MEMBERS",
    "compute_quick_spectrum_layout",
    "prepare_spectrum_shader_levels",
    "spectrum_settings_values",
]
