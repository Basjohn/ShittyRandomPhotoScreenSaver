"""Extruded Bubble's scene terms: an underwater scene of traced glass bubbles in its card, as the native route draws it.

The native generic mode draws the scene (``rendering/native/extruded_bubble_*``, its packs baked from the lab's own
programs in ``rendering/gl_programs/extruded_bubble_program.py``; the scene mapping from Settings is
``extruded_bubble_scene``). This module holds the terms the route's values read: the probe size and bloom per tier,
the lens shift, the near layer's spread, the capacities, the procedural fill (bead chains, marine snow, fizz wakes),
the card's multisampling, and the values every scene program and the traced glass read (``_common``, ``_glass``).

The simulation (``ExtrudedBubbleFrame``) owns all ordinary bubbles; none attach to the lens.
"""
from __future__ import annotations

from core.constants.extruded_bubble_world import SNOW_FULL
from core.settings.framed_camera import effective_aperture_scale
from rendering.gl_programs.extruded_bubble_scene import SURFACE_Y
from rendering.gl_programs.scene3d import scene3d_detail, scene_samples
from rendering.gl_programs.steady_clock import steady
from widgets.spotify_visualizer.extruded_bubble_simulation import MAX_BUBBLES, idle_activity as _idle_activity
from widgets.spotify_visualizer.extruded_bubble_material_paths import CHAINS_PER_STEP
from widgets.spotify_visualizer.extruded_bubble_geometry import WORLD_CENTER, WORLD_HALF, WORLD_UNIT

from ..implementation_values import parameter

# ``_idle_activity`` (the simulation's) is read through this module by the route's values (``extruded_bubble_values``).
__all__ = ["LENS_SHIFT", "chain_drive"]

# The probe's cube face size per 3D Detail tier (what bubbles mirror; smaller is softer and cheaper).
_PROBE_SIZE = {"High": 256, "Balanced": 256, "Performance": 128, "KAK": 64}
_BLOOM = 0.55
# The shafts' and the backdrop's lens shift (uLensShift). The physical camera has none (Pan translates the camera),
# so the product draws at zero; it is the one owner both routes read (``extruded_bubble_values.settings_values``),
# set only by the parity proof's nonzero-shift run (``owner_render_parity --lens-shift``, N5.6's odd-target bullet).
LENS_SHIFT: tuple[float, float] = (0.0, 0.0)
_NEAR_SPREAD = 22.0 * 1.6       # the widest circle the near layer spreads a giant over (pixels)
_SHELL_CAPACITY = MAX_BUBBLES   # the simulation's bubbles
_CLUSTER_CAPACITY = MAX_BUBBLES // 2
# Procedural small bubbles: chains per step of the Bead Chains range, beads a chain, and marine snow motes (both
# scaled by the tier's particle share). Beads climb by the stream's travel only, with integrated energy response.
_CHAINS_PER_STEP, _BEADS_PER_CHAIN, _SNOW = CHAINS_PER_STEP, 160, SNOW_FULL
_FIZZ_PER_BUBBLE = 64                           # wake motes behind stable logical emitters
_BEAD_CLIMB, _SNOW_CARRY, _SPECK_CARRY = 5.0 / WORLD_UNIT, 8.0 / WORLD_UNIT, 0.30  # specks inherit 30% of integrated stream velocity


def _near_spread(height: int) -> float:
    """Resolution-scaled lens budget; camera gestures do not reallocate its read level."""
    return _NEAR_SPREAD * height / 941.0


def _optical_height(parameters, aperture_scale: float, width: int, height: int) -> float:
    """Pixel height of the authored (canonical) aperture: the card height over the aperture the projected lens really
    has (``effective_aperture_scale``: the edge-resize aperture ``aperture_scale``, narrowed only past the framed
    horizontal cap)."""
    aperture = effective_aperture_scale(float(parameter(parameters, "extruded_bubble_camera_fov")), width / height,
                                        aperture_scale)
    return height / aperture


def chain_drive(state) -> float:
    """Where the Bead Chains Range sits: the simulation's slow, rate-capped chain drive (never the beat follower here)."""
    return float(state.chain_drive)


def _procedural_fill(parameters, level: float, emission: float) -> tuple[float, float, float]:
    """Continuous (chains, snow, fizz per owner), each authored Range resolved once.

    Level is the simulation's normalized band-driven follower, not the engine's
    passage-presence scalar. Particles-resolved emission must not remap Bead Chains.
    """
    share = scene3d_detail(parameter(parameters, "scene3d_detail")).particles
    low, high = (float(v) for v in parameter(parameters, "extruded_bubble_bead_chains"))
    chains = max(0.0, (low + (high - low) * max(0.0, min(1.0, float(level)))) * _CHAINS_PER_STEP * share)
    amount = max(0.0, min(1.0, float(emission))) * share
    return chains, _SNOW * amount, _FIZZ_PER_BUBBLE * amount


def _scene_samples(parameters) -> int:
    """The card's multisampling: the tier's overlay samples (one sample when it has none)."""
    return scene_samples(scene3d_detail(parameter(parameters, "scene3d_detail")), at_least=1)


def _floats(values) -> tuple[float, ...]:
    return tuple(float(v) for v in values)


def _common(knobs, *, view_to_world, tan, time, surface_travel, rays, streak, eye=(0.0, 0.0, 0.0)) -> dict[str, object]:
    """What every scene program reads (``COMMON``), as the lab sets it from a scene's knobs."""
    exposure = float(knobs["exposure"])
    values = {
        "uViewToWorld": _floats(view_to_world), "uEye": _floats(eye), "uTan": _floats(tan), "uTime": steady(time),
        "uSurfaceTravel": steady(surface_travel),
        "uSun": _floats(knobs["sun"]), "uSunBelow": _floats(knobs["sun_below"]),
        "uLightSource": _floats(knobs["light_source"]), "uLightEnd": _floats(knobs["light_end"]),
        "uWisps": 0.0, "uVeils": float(knobs.get("veils", 0.0)),
        "uSurfaceY": float(knobs.get("surface", SURFACE_Y)), "uShaftY": float(knobs.get("shaft_y", SURFACE_Y)),
        "uLightStrength": float(knobs["light_strength"]),
        "uPositionalLight": 1.0 if knobs["mode"] == "deep" else 0.0,
        "uGlow": float(knobs.get("glow", 1.0)), "uRays": float(rays) * float(knobs["light_strength"]),
        "uMist": float(knobs.get("mist", 0.0)),
        "uSurfaceGain": float(knobs.get("surface_gain", 1.0)), "uSurfaceSky": float(knobs.get("surface_sky", 1.0)),
        "uDust": float(knobs.get("dust", 0.0)), "uEmberGrain": float(knobs.get("ember_grain", 0.0)),
        "uLitGlass": float(knobs.get("lit_glass", 0.0)), "uWakeTint": float(knobs.get("wake_tint", 0.0)),"uFloor": (float(knobs.get("floor", 0.0)), float(WORLD_CENTER[1] - WORLD_HALF[1] - 4.0)), "uShaftWhite": float(knobs.get("shaft_white", 0.35)), "uRayFocus": float(knobs.get("ray_focus", 0.0)), "uRayCut": float(knobs.get("ray_cut", 0.25)),
        "uShaftScale": float(knobs.get("shaft_scale", 1.0)), "uShaftSoft": float(knobs.get("shaft_soft", 0.0)),
        "uSurfaceShaft": float(knobs["surface_shaft"]),
        "uShaftFan": float(knobs.get("shaft_fan",0.0)), "uFanRays": float(knobs["fan_rays"]),
        "uFanMix": (float(knobs["fan_contrast"]),float(knobs["fan_march"])),
        "uLightingScene": float(knobs["lighting_scene"]), "uBeamWidth": float(knobs["beam_width"]),
        "uWorldCenter": WORLD_CENTER, "uWorldHalf": WORLD_HALF,
        "uFanReach": float(knobs.get("fan_reach", 0.6)),
        "uLightPower": float(knobs.get("light_power", 0.0)),
        "uGlintPower": float(knobs.get("glint_power", 0.0)), "uProbeFill": float(knobs.get("probe_fill", 0.0)),
        "uGlintSharp": float(knobs.get("glint_sharp", 6000.0)), "uStreak": _floats(streak),
        "uSparkle": float(knobs.get("sparkle", 0.0)), "uLightColour": _floats(knobs["light"]),
        "uFilm": float(knobs.get("film", 0.0)), "uFilmRange": _floats(knobs.get("film_range", (250.0, 600.0))),
        "uCrisp": float(knobs.get("crisp", 0.0)), "uAbsorb": _floats(knobs["absorb"]),
    }
    for name, key in (("uDeep", "deep"), ("uWater", "water"), ("uSkyTint", "sky"), ("uShaftColour", "shaft")):
        values[name] = tuple(float(v) * exposure for v in knobs[key])
    return values


def _glass(knobs, near: bool) -> dict[str, object]:
    """The traced glass's own knobs (shells, clusters; the near layer's lens and reflection differ)."""
    return {
        "uEta": 1.33, "uBehind": 8.0, "uShell": float(knobs.get("shell", 0.1)),
        "uLens": float(knobs.get("lens", 0.85)),
        "uIors": _floats(knobs.get("iors", (1.33, 1.5, 1.0))), "uRough": float(knobs.get("rough", 0.0)),
        "uShellMin": 0.0, "uDiag": 0, "uLightDir": _floats(knobs["spec_dir"]),
        "uSpecColour": _floats(knobs["specular_light"]), "uSpecThrough": 0.4, "uSpecShape": (0.05, 0.25, 0.012),
        "uInnerBlur": float(knobs.get("inner_blur", 0.25)),
        "uReflect": float(knobs.get("face_reflect", 1.0)),
        "uSpeckGlow": 0.6 * float(knobs["light_strength"]), "uFrameShare": 1.0,
        "uNearCoc": 22.0, "uNearGain": 1.0,
        "uFocus": float(knobs.get("focus", 4.2)), "uAperture": float(knobs.get("aperture", 3.0)),
        "uNearLayer": 1.0 if near else 0.0,
    }


