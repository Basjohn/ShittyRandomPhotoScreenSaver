"""Bubble's world on a card of any shape: one isotropic unit, and density that follows area.

Bubble is authored on the canonical 420x280 card. Its simulation works in that card's units: one
unit across is the canonical width and one unit down is the canonical height, so every authored
speed, drift, swirl, margin, collision gap and radius is a literal from that card. A card of any
other extent simply has more (or fewer) of those units: the world is ``extent / canonical`` units
wide and tall. Nothing is a fraction of the current card, so a tall card does not stream faster and
a wide one does not stream slower; at equal uniform visual scale every shape moves and sizes exactly
like the canonical card. Only the population follows the card's area.

An ordinary card holds at most :data:`BUBBLE_CARD_CAPACITY` heroes, and that includes bubbles whose
heads have left the card while their trails drain (measured at up to ~1.5x the live population on
the curated presets). A card larger than the canonical one therefore grows its live population only
up to :data:`BUBBLE_LIVE_CAPACITY` (or the authored population, if that is already larger); past
that the whole world zooms by ``world_scale`` instead (bubbles, speeds and distances together,
exactly like a larger uniform scale), so density and look stay those of the canonical card. On the
canonical card and anything no larger, ``world_scale`` is exactly 1. The display-wide card (its drawn
world, ``display_wide``) zooms less and holds more heroes, up to :data:`BUBBLE_RENDER_CAPACITY`.

The world is pure geometry: resolved only when the committed extent or the authored population
changes, never per tick, and it owns no clock, audio state or polling.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from widgets.spotify_visualizer.render_state import (
    CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE,
)

# Uniform arrays in the Bubble shader (u_bubbles_pos[192] ...): the most heroes any world holds, live and draining.
BUBBLE_RENDER_CAPACITY = 192
# An ordinary card's hero cap (live and draining) and the live heroes a larger-than-canonical card may grow to: the
# card's capacity less room for draining trails (110 / 1.52, the largest drained-to-live ratio measured on the
# curated presets). The card's look is fixed by these two; only the display-wide card holds more.
BUBBLE_CARD_CAPACITY = 110
BUBBLE_LIVE_CAPACITY = 72
# The display-wide card zooms out (operator, 22 Nov: fullscreen bubbles smaller than the card's zoom gave them, with
# room to breathe): its capacity zoom is the overflow (needed / live capacity) to this power instead of its square
# root, and its live population is halfway between the card's capped count and the zoomed world's density by area,
# never more than the render capacity's live share (192 / 1.52).
DISPLAY_WIDE_ZOOM_EXPONENT = 0.26
DISPLAY_WIDE_LIVE_CAPACITY = 126
# The share of the screen gain's extra the breathing swing takes (movement takes all of it): operator, 22 Nov, the full
# gain on breathing was a little too much; 70 % of it, still above the swing before the gain.
DISPLAY_WIDE_BREATH_GAIN_SHARE = 0.7

# Stroke tuning is expressed in *physical half-stroke pixels*.  The shader owns
# the final SDF conversion.
BUBBLE_BASE_HALF_STROKE_PX = 0.80
BUBBLE_MAX_HALF_STROKE_PX = 2.35
BUBBLE_MAX_EXTRA_HALF_STROKE_PX = 1.25
# Big heroes' outline is this much firmer per side, base and ceiling alike (bubble.frag; operator, 22 Nov).
BUBBLE_BIG_EXTRA_HALF_STROKE_PX = 0.25

# The outline firms gently as heroes grow larger than the canonical card's (only the capacity zoom
# can do that now); a canonical-size hero keeps the canonical stroke on every shape.
_ZOOM_FIRMNESS_START = 1.15
_ZOOM_FIRMNESS_FULL = 2.35


def _smoothstep01(value: float) -> float:
    x = max(0.0, min(1.0, float(value)))
    return x * x * (3.0 - 2.0 * x)


# The shell's settings (bubble.frag): per-class thickness (Big / Small Bubble Border) and how much of its growth on larger
# viewports is kept (Border Scaling); 1 is the standard shell. The hero reject and the tile pass reach this far past a
# radius: HERO_REACH_PX at the standard shell, more as the settings thicken it.
BUBBLE_BORDER_SCALE_RANGE = (0.25, 3.0)
BUBBLE_BORDER_SCALING_RANGE = (0.0, 2.0)
BUBBLE_HERO_REACH_PX = 4.0
# The thinnest card-standard shell (0.80 px per side plus the big heroes' 0.25 px): the most growth Border Scaling
# can multiply is the ceiling less this.
_CARD_MIN_HALF_STROKE_PX = BUBBLE_BASE_HALF_STROKE_PX + BUBBLE_BIG_EXTRA_HALF_STROKE_PX


def bubble_border_values(big_scale: float, small_scale: float, scaling: float) -> dict[str, float]:
    """The shell's members of bubble.frag (and its tile pass) from the three Settings, clamped to their ranges: each
    class's thickness, the growth kept, the reach past a radius (px) and the thicker class's scale."""
    lo, hi = BUBBLE_BORDER_SCALE_RANGE
    big = min(hi, max(lo, float(big_scale)))
    small = min(hi, max(lo, float(small_scale)))
    keep = min(BUBBLE_BORDER_SCALING_RANGE[1], max(BUBBLE_BORDER_SCALING_RANGE[0], float(scaling)))
    ceiling = BUBBLE_MAX_HALF_STROKE_PX + BUBBLE_BIG_EXTRA_HALF_STROKE_PX
    widest = ceiling + (ceiling - _CARD_MIN_HALF_STROKE_PX) * max(0.0, keep - 1.0)
    # The outer edge is the half stroke plus 0.5 px of antialiasing; 0.4 px more of margin.
    reach = max(BUBBLE_HERO_REACH_PX, widest * max(big, small) + 0.9)
    return {"u_big_border_scale": big, "u_small_border_scale": small, "u_border_scaling": keep,
            "u_border_reach_px": reach, "u_border_scale_max": max(big, small)}


def bubble_stroke_extra_half_px(world_scale: float) -> float:
    """Extra physical half-stroke for heroes drawn ``world_scale`` times the canonical size."""

    scale = float(world_scale)
    if not math.isfinite(scale) or scale <= 0.0:
        raise ValueError("Bubble world scale must be finite and positive")
    firmness = _smoothstep01(
        (scale - _ZOOM_FIRMNESS_START) / (_ZOOM_FIRMNESS_FULL - _ZOOM_FIRMNESS_START)
    )
    return BUBBLE_MAX_EXTRA_HALF_STROKE_PX * firmness


@dataclass(frozen=True, slots=True)
class BubbleWorld:
    """One resolved card world, cached by the simulation and carried to the renderer."""

    width: float
    height: float
    # World size in canonical-card units (zoomed by ``world_scale``): 1x1 on the canonical card.
    domain_w: float
    domain_h: float
    world_scale: float
    # Canonical cards' worth of area: authored counts are multiplied by this.
    population_scale: float
    # The most heroes this world holds, live and draining (the simulation's cap).
    hero_capacity: int = BUBBLE_CARD_CAPACITY
    # What the zoom-out took from the screen, given back: 1 on every card; on the display-wide card the card rule's
    # square-root zoom over its own smaller zoom (overflow ** (0.5 - 0.26)). Movement per step and the breathing swing
    # (render size about the base radius, and the size clamp's headroom) are multiplied by it, so fullscreen bubbles
    # cross and breathe on screen as before the zoom-out (operator, 22 Nov: both ~20 % weak).
    screen_gain: float = 1.0


def _extent(viewport_extent: Sequence[object] | None, baseline: tuple[float, float]) -> tuple[float, float]:
    if viewport_extent is None:
        return baseline
    try:
        width = float(viewport_extent[0])  # type: ignore[index]
        height = float(viewport_extent[1])  # type: ignore[index]
    except (TypeError, ValueError, IndexError):
        return baseline
    if not (math.isfinite(width) and math.isfinite(height) and width > 0.0 and height > 0.0):
        return baseline
    return width, height


def resolve_bubble_world(
    viewport_extent: Sequence[object] | None,
    *,
    authored_population: int,
    baseline_viewport_size: Sequence[object] = CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE,
    display_wide: bool = False,
) -> BubbleWorld:
    """Resolve the world for a committed extent and the authored hero population (big + small).

    ``display_wide``: the extent is the display-wide card's drawn world. A world that overflows the live capacity
    then zooms by ``overflow ** DISPLAY_WIDE_ZOOM_EXPONENT`` (smaller heroes than the card's square-root zoom) and holds
    the population halfway between the card's capped count and the zoomed world's density by area (at most
    ``DISPLAY_WIDE_LIVE_CAPACITY``), in the render capacity. Any other world is the ordinary card's, unchanged."""

    baseline_w = float(baseline_viewport_size[0])
    baseline_h = float(baseline_viewport_size[1])
    if not (math.isfinite(baseline_w) and math.isfinite(baseline_h) and baseline_w > 0.0 and baseline_h > 0.0):
        raise ValueError("Bubble baseline viewport geometry must be positive")
    width, height = _extent(viewport_extent, (baseline_w, baseline_h))
    cards_w = width / baseline_w
    cards_h = height / baseline_h
    population = max(0, int(authored_population))
    needed = population * cards_w * cards_h
    capacity = max(population, BUBBLE_LIVE_CAPACITY)
    world_scale = 1.0
    if cards_w * cards_h > 1.0 and needed > capacity:
        world_scale = math.sqrt(needed / capacity)
    if display_wide and world_scale > 1.0:
        overflow = needed / capacity
        card_scale = cards_w * cards_h / (world_scale * world_scale)    # the card rule's capped count, per author
        card_zoom = world_scale
        world_scale = overflow ** DISPLAY_WIDE_ZOOM_EXPONENT
        domain_w = cards_w / world_scale
        domain_h = cards_h / world_scale
        population_scale = 0.5 * (card_scale + domain_w * domain_h)
        if population:
            population_scale = min(population_scale, DISPLAY_WIDE_LIVE_CAPACITY / population)
        return BubbleWorld(width=width, height=height, domain_w=domain_w, domain_h=domain_h, world_scale=world_scale,
                           population_scale=population_scale, hero_capacity=BUBBLE_RENDER_CAPACITY,
                           screen_gain=card_zoom / world_scale)
    domain_w = cards_w / world_scale
    domain_h = cards_h / world_scale
    return BubbleWorld(
        width=width,
        height=height,
        domain_w=domain_w,
        domain_h=domain_h,
        world_scale=world_scale,
        population_scale=domain_w * domain_h,
    )


def scale_bubble_population(big: int, small: int, population_scale: float,
                            hero_capacity: int = BUBBLE_CARD_CAPACITY) -> tuple[int, int]:
    """Authored big/small counts at this world's density (exact on a canonical-area world), within the world's
    ``hero_capacity`` (``BubbleWorld.hero_capacity``)."""

    big = max(0, int(big))
    small = max(0, int(small))
    if population_scale == 1.0:
        return big, small
    scaled_big = min(hero_capacity, int(math.floor(big * population_scale + 0.5)))
    scaled_small = int(math.floor(small * population_scale + 0.5))
    return scaled_big, min(scaled_small, hero_capacity - scaled_big)


__all__ = [
    "BUBBLE_BIG_EXTRA_HALF_STROKE_PX",
    "BUBBLE_BORDER_SCALE_RANGE",
    "BUBBLE_BORDER_SCALING_RANGE",
    "BUBBLE_HERO_REACH_PX",
    "bubble_border_values",
    "BUBBLE_CARD_CAPACITY",
    "DISPLAY_WIDE_LIVE_CAPACITY",
    "DISPLAY_WIDE_BREATH_GAIN_SHARE",
    "DISPLAY_WIDE_ZOOM_EXPONENT",
    "BUBBLE_BASE_HALF_STROKE_PX",
    "BUBBLE_MAX_HALF_STROKE_PX",
    "BUBBLE_MAX_EXTRA_HALF_STROKE_PX",
    "BUBBLE_LIVE_CAPACITY",
    "BUBBLE_RENDER_CAPACITY",
    "BubbleWorld",
    "bubble_stroke_extra_half_px",
    "resolve_bubble_world",
    "scale_bubble_population",
]
