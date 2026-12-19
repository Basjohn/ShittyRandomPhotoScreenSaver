"""The expanded card's display styles (Current_Plan 1D.2; plan 01 M3c "Display styles of the expanded card").

A style changes only two inputs of the display-wide resolver (``resolve_expanded_visualizer_presentation``): the
margin (the card's inset from the display's visible rect) and the frame (border width, corner radius, and the card
shadow, which nothing of can reach the display once the card meets its edges). Everything else is the existing path.

* Default reproduces, field for field and bit for bit, the record the resolver returned before display styles existed
  (``tests/fixtures/expanded_default_style_geometry.json``, recorded from the pre-1D.2 resolver; 420 cases: a carded
  2D mode, a framed 3D mode and a frameless mode, five ordinary cards, four chromes, seven displays). Negative
  control: a margin one logical pixel larger misses it.
* Borders To Edge: margin 0, the ordinary border width and colour, square outer corners (lead, 12 Nov), no shadow.
* Fullscreen (Hide Borders): margin 0, no border, square corners, no shadow; the content rect is the display.
* Every style keeps the world rule (contained, never cropped or stretched; the long axis grows) and the drawn card on
  whole device pixels inside the display at 100 %, 125 % and 150 %, on both axes.

All inputs are test-owned (``tests/_expanded_display_style_cases.py``); nothing reads Settings or authored presets.
"""
from __future__ import annotations

import math

import pytest

from core.settings.fullscreen_overlays import (
    DISPLAY_STYLE_BORDERS_TO_EDGE,
    DISPLAY_STYLE_DEFAULT,
    DISPLAY_STYLE_HIDE_BORDERS,
    DISPLAY_STYLES,
)
from core.settings.visualizer_mode_registry import VisualizerShellPolicy
from tests._expanded_display_style_cases import (
    CARDS,
    CHROMES,
    DISPLAYS,
    MODES,
    cases,
    load_baseline,
    ordinary,
    record_fields,
)
from widgets.spotify_visualizer import presentation_geometry
from widgets.spotify_visualizer.presentation_geometry import (
    expanded_card_inset,
    framed_aperture_scale,
    resolve_card_clip_path,
    resolve_card_drawn_rect,
    resolve_expanded_visualizer_presentation,
    resolve_visualizer_presentation,
)
from widgets.spotify_visualizer.render_state import ResolvedVisualizerPresentation

NEW_STYLES = (DISPLAY_STYLE_BORDERS_TO_EDGE, DISPLAY_STYLE_HIDE_BORDERS)


def _mismatches(baseline, *, display_style=None):
    """Labels whose Default record differs from the pre-1D.2 baseline (any baseline field, bit for bit)."""
    defaults = {field: getattr(ResolvedVisualizerPresentation.__dataclass_fields__[field], "default", None)
                for field in ResolvedVisualizerPresentation.__dataclass_fields__}
    wrong = []
    for label, record, size, dpr in cases():
        kwargs = {} if display_style is None else {"display_style": display_style}
        expanded = resolve_expanded_visualizer_presentation(record, display_size=size, dpr=dpr, **kwargs)
        fields = record_fields(expanded)
        expected = baseline[label]
        if any(fields[name] != value for name, value in expected.items()):
            wrong.append(label)
            continue
        # A field added since (the style's own record facts) holds its dataclass default: the record is the same.
        # The one exception draws no frame pixel: a frameless shell carries the widget cards' chrome for the
        # overlays' own cards (``overlay_chrome``, 19 Dec), its ordinary record's.
        for name in set(fields) - set(expected):
            default = (record.overlay_chrome if name == "overlay_chrome"
                       and record.shell_policy is not VisualizerShellPolicy.CARD else defaults[name])
            if getattr(expanded, name) != default:
                wrong.append(label)
                break
    return wrong


def test_default_reproduces_todays_record_bit_for_bit():
    baseline = load_baseline()
    assert len(baseline) == sum(1 for _case in cases()) == 420
    assert _mismatches(baseline) == []                                   # the owner's call shape: no style passed
    assert _mismatches(baseline, display_style=DISPLAY_STYLE_DEFAULT) == []


def test_negative_control_a_one_pixel_margin_misses_todays_record(monkeypatch):
    baseline = load_baseline()
    monkeypatch.setattr(presentation_geometry, "EXPANDED_CARD_EDGE_GAP", presentation_geometry.EXPANDED_CARD_EDGE_GAP
                        + 1.0)
    wrong = _mismatches(baseline, display_style=DISPLAY_STYLE_DEFAULT)
    # Every case misses but some on the tiny display, whose quarter cap binds before the gap does.
    assert {label for label in baseline if not label.endswith("|tiny")} <= set(wrong)


def _expected_frame(style: str, ordinary_record):
    border = float(ordinary_record.shell_style["authored_border_width"])
    return {DISPLAY_STYLE_BORDERS_TO_EDGE: (border, 0.0), DISPLAY_STYLE_HIDE_BORDERS: (0.0, 0.0)}[style]


@pytest.mark.parametrize("style", NEW_STYLES)
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("chrome", list(CHROMES))
@pytest.mark.parametrize("card", list(CARDS))
@pytest.mark.parametrize("display", [name for name in DISPLAYS if name != "tiny"])
def test_a_style_changes_only_the_margin_and_the_frame(style, mode, chrome, card, display):
    """The new styles are the canonical resolver with margin 0 and the style's frame; the world, extent and scale
    rule is the Default's, applied to the whole display."""
    size, dpr = DISPLAYS[display]
    base = ordinary(mode, card, chrome, display)
    expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
    border, radius = _expected_frame(style, base)
    width, height = size
    carded = base.shell_policy is VisualizerShellPolicy.CARD
    assert expanded.outer_rect == (0.0, 0.0, width, height)
    assert expanded.border_width == (border if carded else 0.0)
    assert expanded.shell_style["corner_radius"] == 0.0 and expanded.shell_style["inner_corner_radius"] == 0.0
    assert expanded.shell_style["shadow_enabled"] is False
    # The rest of the chrome (colours, surface) is the card's.
    for key in ("background_color", "border_color", "shadow_color"):
        assert expanded.shell_style[key] == base.shell_style[key], key
    # Same world rule as Default: contained (the long axis grows), one uniform scale onto the whole display.
    (ew, eh), (xw, xh) = base.viewport_extent, expanded.viewport_extent
    assert xw >= ew - 1e-9 and xh >= eh - 1e-9
    assert math.isclose(xw, ew, rel_tol=1e-12) or math.isclose(xh, eh, rel_tol=1e-12)
    assert math.isclose(xw / xh, width / height, rel_tol=1e-12)
    assert math.isclose(xw * expanded.uniform_visual_scale, width, rel_tol=1e-12)
    # Shell, clip policy, orientation, fades and DPR are the ordinary record's (only the target DPR may differ).
    assert (expanded.shell_policy, expanded.clip_policy, expanded.content_rotation_quarters) == (
        base.shell_policy, base.clip_policy, base.content_rotation_quarters)
    assert expanded.expanded_display is True and expanded.dpr == dpr
    assert expanded.display_style == style
    # Exactly the canonical resolver handed margin 0 and the style's frame (no style-specific geometry).
    direct = resolve_visualizer_presentation(
        policy=presentation_geometry.VisualizerModePresentationPolicy(
            shell_policy=base.shell_policy, clip_policy=base.clip_policy,
            viewport_resize_capable=base.viewport_resize_capable),
        display_size=size, outer_origin=(0.0, 0.0), dpr=dpr, uniform_visual_scale=expanded.uniform_visual_scale,
        viewport_extent=expanded.viewport_extent, committed_outer_size=(width, height),
        content_rotation_quarters=base.content_rotation_quarters, expanded_display=True,
        scene_fade=base.scene_fade, content_fade=base.content_fade, border_width=border, corner_radius=radius,
        content_inset=float(base.shell_style["content_inset"]) / base.uniform_visual_scale,
        background_color=base.shell_style["background_color"], border_color=base.shell_style["border_color"],
        shadow_enabled=False, shadow_color=base.shell_style["shadow_color"], shadow_blur=0.0,
        shadow_offset=(0.0, 0.0), shadow_spread=0.0, shadow_extensions=(0.0, 0.0, 0.0, 0.0))
    for name in ("outer_rect", "content_rect", "viewport_extent", "uniform_visual_scale", "border_width",
                 "current_aspect_ratio"):
        assert getattr(expanded, name) == getattr(direct, name), name
    assert expanded.shell_style["corner_radius"] == direct.shell_style["corner_radius"]


@pytest.mark.parametrize("style", NEW_STYLES)
def test_hide_borders_content_is_the_whole_display_and_borders_to_edge_frames_it(style):
    size, dpr = DISPLAYS["3840x2160_150"]
    base = ordinary("devcurve", "canonical", "no_shadow", "3840x2160_150")
    expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
    clip, clip_radius = resolve_card_clip_path(expanded)
    border = expanded.border_width
    edge = math.floor(border * dpr + 0.5) / dpr          # the frame's inner edge as Qt draws its pen (R-191)
    assert clip == (edge, edge, size[0] - 2 * edge, size[1] - 2 * edge) and clip_radius == 0.0
    if style == DISPLAY_STYLE_HIDE_BORDERS:
        assert border == 0.0 and expanded.content_rect == (0.0, 0.0, *size)
    else:
        assert border == float(base.shell_style["authored_border_width"]) > 0.0


def test_an_unknown_style_is_refused_by_the_resolver():
    base = ordinary("devcurve", "canonical", "no_shadow", "1920x1080_100")
    with pytest.raises(ValueError):
        resolve_expanded_visualizer_presentation(base, display_size=(1920.0, 1080.0), display_style="edge")


@pytest.mark.parametrize("style", DISPLAY_STYLES)
@pytest.mark.parametrize("display", [name for name in DISPLAYS if name != "tiny"])
def test_each_styles_drawn_card_is_on_whole_device_pixels_inside_the_display(style, display):
    """At 100 %, 125 % and 150 % on both axes: the drawn card's every edge is a whole device pixel and lies inside
    the display's visible rect (the margin-0 styles' outer edges are exactly the display's)."""
    size, dpr = DISPLAYS[display]
    for card in CARDS:
        base = ordinary("extruded_bubble", card, "shadow_se", display)
        expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
        x, y, width, height = resolve_card_drawn_rect(expanded)
        device = [value * dpr for value in (x, y, x + width, y + height)]
        assert all(abs(value - round(value)) < 1e-6 for value in device), (card, device)
        assert device[0] >= -1e-6 and device[1] >= -1e-6
        assert device[2] <= round(size[0] * dpr) + 1e-6 and device[3] <= round(size[1] * dpr) + 1e-6
        if style != DISPLAY_STYLE_DEFAULT:
            assert [round(value) for value in device] == [0, 0, round(size[0] * dpr), round(size[1] * dpr)]


@pytest.mark.parametrize("style", DISPLAY_STYLES)
def test_the_framed_camera_aperture_follows_each_styles_extent(style):
    """The framed camera standard: the lens and pose stay; the aperture follows the extent's height (a margin-0
    card on a display wider than the world keeps its aperture; on a narrower one it opens)."""
    for display in ("1920x1080_100", "portrait_100"):
        size, dpr = DISPLAYS[display]
        base = ordinary("extruded_bubble", "canonical", "shadow_se", display)
        expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
        assert framed_aperture_scale(expanded) == expanded.viewport_extent[1] / expanded.baseline_viewport_size[1]
        if size[0] / size[1] >= base.viewport_extent[0] / base.viewport_extent[1]:
            assert framed_aperture_scale(expanded) == framed_aperture_scale(base)
        else:
            assert framed_aperture_scale(expanded) > framed_aperture_scale(base)


def test_the_overlay_cards_keep_the_ordinary_chrome_in_every_style():
    """Now Playing's and the preset toast's optional Card draw the widget cards' own chrome (the ordinary record's
    border, radius and shadow), whatever frame the expanded card is handed; Default carries nothing extra."""
    size, dpr = DISPLAYS["1920x1080_125"]
    base = ordinary("devcurve", "canonical", "shadow_se", "1920x1080_125")
    default = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr)
    assert len(default.overlay_chrome) == 0
    for style in NEW_STYLES:
        expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
        chrome = expanded.overlay_chrome
        assert chrome["border_width"] == default.border_width
        assert chrome["corner_radius"] == default.shell_style["corner_radius"]
        for key in ("shadow_enabled", "shadow_color"):
            assert chrome[key] == default.shell_style[key], key
        for key in ("shadow_blur", "shadow_offset"):
            assert chrome[key] == pytest.approx(default.shell_style[key], abs=1e-9), key
        assert chrome["shadow_enabled"] is True and chrome["border_width"] > 0.0      # the case is discriminating


def test_the_inset_helper_is_unchanged_and_default_only():
    base = ordinary("devcurve", "canonical", "shadow_se", "1920x1080_100")
    default = resolve_expanded_visualizer_presentation(base, display_size=(1920.0, 1080.0))
    assert default.outer_rect[0] == expanded_card_inset(base)


# ------------------------------------------------- multi-display layouts: the window, the overscan, the neighbour

#: (name, monitors in device pixels (left, top, right, bottom), the subject's index). The development machine's pair
#: (2560 x 1440 beside 3840 x 2160), two 1366 x 768 side by side (neither axis whole at 125 %), and the middle of
#: three 1366 x 768 (R-192's enclosed axis: no exterior edge left or right).
LAYOUTS = (
    ("pair_left", ((0, 0, 2560, 1440), (2560, -720, 6400, 1440)), 0),
    ("pair_right", ((0, 0, 2560, 1440), (2560, -720, 6400, 1440)), 1),
    ("1366_pair", ((0, 0, 1366, 768), (1366, 0, 2732, 768)), 1),
    ("middle_of_three", ((0, 0, 1366, 768), (1366, 0, 2732, 768), (2732, 0, 4098, 768)), 1),
)
LAYOUT_DPRS = (1.0, 1.25, 1.5)
#: Layouts whose subject has an axis with no exterior edge whose extent is not whole at some DPR: R-192's "Still
#: open", a Watchlist entry (lead, 12 Nov). The test records Qt Quick's stretch there; it never hides it.
ENCLOSED_AXIS_LAYOUTS = {"middle_of_three"}


def _virtual(monitors):
    return (min(m[0] for m in monitors), min(m[1] for m in monitors),
            max(m[2] for m in monitors), max(m[3] for m in monitors))


def _overlaps(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@pytest.mark.parametrize("style", DISPLAY_STYLES)
@pytest.mark.parametrize("dpr", LAYOUT_DPRS)
@pytest.mark.parametrize("layout", [layout[0] for layout in LAYOUTS])
def test_each_style_stays_on_its_display_and_never_reaches_a_neighbour(layout, dpr, style):
    """R-63 / R-192 are kept by construction: the window comes only from ``compat_native_rect`` (never read by the
    style), the card from the visible rect. In every style the drawn card lies inside the subject monitor on whole
    device pixels, nothing of the window or the card covers a neighbour, and every axis with an exterior edge is a
    whole number of logical pixels."""
    from rendering.quick.device_geometry import compat_native_rect, is_whole_logical, visible_rect_in_window

    _name, monitors, subject = next(entry for entry in LAYOUTS if entry[0] == layout)
    monitor, virtual = monitors[subject], _virtual(monitors)
    window = compat_native_rect(monitor, virtual, dpr)
    neighbours = [m for i, m in enumerate(monitors) if i != subject]
    assert not any(_overlaps(window, other) for other in neighbours)
    vx, vy, vw, vh = visible_rect_in_window(window, virtual, dpr)
    base = ordinary("devcurve", "canonical", "no_shadow", "1920x1080_100")
    expanded = resolve_expanded_visualizer_presentation(base, display_size=(vw, vh), dpr=dpr, display_style=style)
    x, y, w, h = resolve_card_drawn_rect(expanded)
    device = (window[0] + (vx + x) * dpr, window[1] + (vy + y) * dpr,
              window[0] + (vx + x + w) * dpr, window[1] + (vy + y + h) * dpr)
    assert all(abs(v - round(v)) < 1e-6 for v in device), device
    device = tuple(round(v) for v in device)
    assert monitor[0] <= device[0] and monitor[1] <= device[1] and device[2] <= monitor[2] and device[3] <= monitor[3]
    assert not any(_overlaps(device, other) for other in neighbours)
    if style != DISPLAY_STYLE_DEFAULT:
        assert device == monitor                         # the card is the display, nothing past it
    exterior = {"left": monitor[0] <= virtual[0], "right": monitor[2] >= virtual[2],
                "top": monitor[1] <= virtual[1], "bottom": monitor[3] >= virtual[3]}
    for axis, extent, edges in (("x", window[2] - window[0], ("left", "right")),
                                ("y", window[3] - window[1], ("top", "bottom"))):
        if any(exterior[edge] for edge in edges):
            assert is_whole_logical(extent, dpr), (axis, extent, dpr)


def test_the_enclosed_axis_stretch_is_recorded_not_hidden():
    """R-192 "Still open" (Watchlist, lead's decision 4): the middle of three 1366 x 768 at 125 % has no exterior
    edge left or right, so its window keeps 1366 device pixels across = 1092.8 logical, which Qt holds as 1093: Qt
    Quick draws the scene at 1366 / 1093 device pixels per logical pixel horizontally, not 1.25. Borders To Edge puts a
    frame on that edge; the stretch softens it as it softens every edge there today. Recorded here (the exact
    factor), so a change to it is seen; never asserted away."""
    from rendering.quick.device_geometry import compat_native_rect, is_whole_logical

    _name, monitors, subject = next(entry for entry in LAYOUTS if entry[0] == "middle_of_three")
    window = compat_native_rect(monitors[subject], _virtual(monitors), 1.25)
    width = window[2] - window[0]
    assert width == 1366 and not is_whole_logical(width, 1.25)
    stretch = width / round(width / 1.25)
    assert stretch == pytest.approx(1366 / 1093) and stretch != 1.25
    # The vertical axis has exterior edges (top and bottom) and is whole after its overscan.
    assert is_whole_logical(window[3] - window[1], 1.25)
    # Every other layout in the sweep has no such axis at any DPR.
    for name, layout_monitors, layout_subject in LAYOUTS:
        if name in ENCLOSED_AXIS_LAYOUTS:
            continue
        for dpr in LAYOUT_DPRS:
            rect = compat_native_rect(layout_monitors[layout_subject], _virtual(layout_monitors), dpr)
            assert is_whole_logical(rect[2] - rect[0], dpr) or is_whole_logical(rect[3] - rect[1], dpr), name


def test_negative_control_a_card_sized_from_the_window_leaves_the_monitor():
    """The bars above see the mistake the note forbids: a margin-0 card sized from the R-63 window (overscan
    included) instead of the visible rect lies partly off the monitor, in the overscan."""
    from rendering.quick.device_geometry import compat_native_rect

    escaped = []
    for name, monitors, subject in LAYOUTS:
        for dpr in LAYOUT_DPRS:
            monitor = monitors[subject]
            window = compat_native_rect(monitor, _virtual(monitors), dpr)
            size = ((window[2] - window[0]) / dpr, (window[3] - window[1]) / dpr)
            base = ordinary("devcurve", "canonical", "no_shadow", "1920x1080_100")
            expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr,
                                                                display_style=DISPLAY_STYLE_HIDE_BORDERS)
            x, y, w, h = resolve_card_drawn_rect(expanded)
            device = (round(window[0] + x * dpr), round(window[1] + y * dpr), round(window[0] + (x + w) * dpr),
                      round(window[1] + (y + h) * dpr))
            if device != monitor:
                escaped.append((name, dpr))
    assert len(escaped) == len(LAYOUTS) * len(LAYOUT_DPRS), escaped


@pytest.mark.parametrize("mode", ["sphere", "extruded_spectrum"])
def test_a_frameless_shell_carries_the_widget_chrome_for_the_overlay_cards_through_resize_and_every_style(mode):
    """Side defect 19 Dec: a frameless shell draws no frame, but the overlays' own cards still draw the widget cards'
    chrome. The ordinary record carries it (not its frame's zeros), a resize keeps it, and every display style's
    record hands it on; the frame itself stays frameless."""
    from core.settings.visualizer_mode_registry import get_visualizer_presentation_policy
    from widgets.spotify_visualizer.presentation_geometry import resize_visualizer_presentation
    from tests._visualizer_presentation import resolve_presentation

    size, dpr = DISPLAYS["1920x1080_125"]
    chrome = CHROMES["shadow_se"]
    base = resolve_presentation(policy=get_visualizer_presentation_policy(mode), display_size=size, dpr=dpr,
                                outer_origin=(32.0, 400.0), **chrome)
    assert base.shell_policy is VisualizerShellPolicy.FRAMELESS and base.border_width == 0.0
    carried = base.overlay_chrome
    assert carried["border_width"] == chrome["border_width"] > 0.0
    assert carried["corner_radius"] > 0.0 and carried["shadow_enabled"] is True
    resized = resize_visualizer_presentation(base, display_size=size, outer_origin=(32.0, 400.0), relative_scale=1.4)
    assert resized.overlay_chrome == carried and resized.border_width == 0.0
    for style in DISPLAY_STYLES:
        expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
        assert expanded.overlay_chrome == carried, style
        assert expanded.border_width == 0.0 and expanded.shell_style["shadow_enabled"] is False, style
    # Control: a card shell's frame is the widget chrome; its ordinary record carries nothing extra.
    card = resolve_presentation(policy=get_visualizer_presentation_policy("devcurve"), display_size=size, dpr=dpr,
                                outer_origin=(32.0, 400.0), **chrome)
    assert len(card.overlay_chrome) == 0


@pytest.mark.parametrize("style", DISPLAY_STYLES)
def test_a_resized_expanded_record_keeps_its_display_style_and_chrome(style):
    """Side defect 19 Dec: ``resize_visualizer_presentation`` rebuilt the record from the canonical resolver and so
    dropped the style an expanded record was resolved for (a resized Hide Borders card fell back to Default). The
    widget theme's border colour rides with the chrome the overlays' cards draw."""
    from widgets.spotify_visualizer.presentation_geometry import resize_visualizer_presentation

    size, dpr = DISPLAYS["1920x1080_125"]
    base = ordinary("devcurve", "canonical", "shadow_se", "1920x1080_125")
    expanded = resolve_expanded_visualizer_presentation(base, display_size=size, dpr=dpr, display_style=style)
    resized = resize_visualizer_presentation(expanded, display_size=size, outer_origin=(0.0, 0.0), relative_scale=1.0)
    assert resized.display_style == expanded.display_style == style
    assert resized.overlay_chrome == expanded.overlay_chrome
    if style != "default":
        assert tuple(expanded.overlay_chrome["border_color"]) == tuple(base.shell_style["border_color"])
