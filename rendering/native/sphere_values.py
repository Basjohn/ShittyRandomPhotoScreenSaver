"""Sphere's native values (Current_Plan.md N5.3, "Sphere's port": worker record and settings): every member of the
frame block (``sphere_voxel._SPHERE_FRAME_BLOCK``, read by both Python programs, the hero and the shadow) as the Python
renderer sets it at each draw (``QuickSphereVoxelRenderer.render`` and ``_draw_scene_shadow``), split by what decides
it:

- ``state_values``: what follows the frame (the size pulse, rotation, tracer, section drives, the voice's places, the hits' light, the particle
  cohorts, the content fade, the rainbow's phase, Mirror Cubes' strength and crossfade, and the shadow layers' colour
  and offset, which follow the size pulse), the route's record (``core.visualizer_engine.sphere_native_schema``), plus
  the record's own field ``outtake`` (an admitted cohort departs: the second draw of each layer);
- ``settings_values``: what the Settings and the card decide (every other member), the route's settings.

Python's renderer patches five members between the layers it draws with one block (``LAYERED_MEMBERS``: the shadow's
colour, offset and scale, the cubes' scale and the layer's alpha); natively each is a member of its layer's name
(``layer_member_name``: ``hero_u_voxel_scale``, ``soft_u_voxel_scale``, ``shadow_u_voxel_scale``), and every other
member is the program's (``member_name``: ``sphere_u_fill_color``). ``uRenderPass`` (the outtake draw's flip) is each
native pass's constant, ``uTargetSize`` the core's ``u_target_px`` and ``uBackdropMap`` the window's viewport the
wallpaper spans, as Extruded Spectrum's (``extruded_spectrum_values``); the wallpaper history is that module's
``Reflection`` (the same slots and crossfade).

The arithmetic is the renderer's own: its module's helpers are called, never copied, and where it computes inline
(the light, the shadow's offset and alpha, the soft layer) the expression is its, line for line.
"""
from __future__ import annotations

import math
from typing import Any

from widgets.spotify_visualizer.sphere_blocks import BLOCKS, TRACER_BLOCK_FLOATS, VOICE_BLOCK_FLOATS
from widgets.spotify_visualizer.sphere_zones import VOICE_PLACES, ZONE_COUNT

#: The Python programs' one block, named for the native text.
PROGRAM = "sphere"
#: The layers a frame draws with the one block (``_draw_scene_shadow``'s two, then the hero).
LAYERS = ("soft", "shadow", "hero")
#: The members Python patches between the layers (``_draw_scene_shadow.draw_layer``): one name per layer natively.
LAYERED_MEMBERS = ("uShadowColor", "uProjectionOffset", "uProjectionScale", "uVoxelScale", "uLayerAlpha")
#: The per-draw flip, a compile-time constant of each native pass (never a record or settings value).
VARIANT_MEMBERS = frozenset({"uRenderPass"})
#: Python's members the native block does not hold: the scene target's allocation is the core's ``u_target_px``.
DROPPED_MEMBERS = frozenset({"uTargetSize"})
#: Members the core fills from the card, by its member: the content fade with the scene's opacity folded in (the
#: route's drawn snapshot, ``scene_faded_snapshot``, as the Python node folds it): Python's ``uFade``. The record's
#: snapshot is the published one, without the reveal's opacity; the composite then draws at a fade of 1 (ABI 49).
CORE_FILLED = {"uFade": "u_fade"}
#: The program's members the frame decides (the record's); every other one is a setting.
STATE_MEMBERS = frozenset({
    "uSectionDrives", "uRotationPhase", "uSizePulse", "uTracerDrive", "uTracerBlocks", "uVoicePlaces", "uVoiceBlocks",
    "uZoneLights",
    "uCohortCount",
    "uCohortProgress", "uCohortStrength", "uCohortDensity", "uCohortVelocity", "uCohortBounce", "uCohortSection",
    "uCohortLane", "uCohortOuttake", "uRainbowPhase", "uMirror", "uBackdropBlend"})
#: The layered members the frame decides, by layer: the shadow layers' colour (its alpha follows the size pulse) and
#: offset (likewise); the hero's are constants (settings).
STATE_LAYERED = frozenset({("soft", "uShadowColor"), ("soft", "uProjectionOffset"),
                           ("shadow", "uShadowColor"), ("shadow", "uProjectionOffset")})
#: The block's int arrays the native packs declare ``float[4]`` (``sphere_shaders``: the core fills no int array from
#: the record), their record fields f64 sequences; the values are small integers, exact in a float.
FLOAT_ARRAYS = frozenset({"uCohortSection", "uCohortLane", "uCohortOuttake"})
_NUMBERS = {"float": 1, "int": 1, "uint": 1, "bool": 1, "vec2": 2, "vec3": 3, "vec4": 4, "mat3": 9, "mat4": 16}
_SPIN = {"Default": 0, "Reverse": 1, "Y Clockwise": 2, "Y Counterclockwise": 3}


def block_layout():
    """The frame block (``SphereFrameBlock``) of both Python programs."""
    from rendering.quick.visualizer.implementations.sphere_voxel import _SPHERE_FRAME_BLOCK

    return _SPHERE_FRAME_BLOCK


def member_name(member: str) -> str:
    """A shared block member's native name, the record or settings field that fills it (``uFillColor`` ->
    ``sphere_u_fill_color``; the rule's owner is Waveform's, as Extruded Bubble's and Extruded Spectrum's)."""
    from rendering.native.extruded_bubble_shaders import member_name as named

    return named(PROGRAM, member)


def layer_member_name(layer: str, member: str) -> str:
    """A layered member's native name in ``layer`` (``soft_u_voxel_scale``)."""
    from rendering.native.extruded_bubble_shaders import member_name as named

    if layer not in LAYERS or member not in LAYERED_MEMBERS:
        raise ValueError(f"{member} has no {layer!r} layer")
    return named(layer, member)


def pass_member_name(layer: str, member: str) -> str:
    """A block member's native name in a pass of ``layer``: its layer's when layered, else the program's."""
    if member in CORE_FILLED:
        return CORE_FILLED[member]
    return layer_member_name(layer, member) if member in LAYERED_MEMBERS else member_name(member)


def member_type(glsl_type: str) -> tuple[str, int]:
    """(element type, elements) of a block member's GLSL type."""
    if "[" in glsl_type:
        base, count = glsl_type[:-1].split("[")
        return base, int(count)
    return glsl_type, 1


def native_type(member: str, glsl_type: str) -> str:
    """A block member's GLSL type in the native packs: an int array of ``FLOAT_ARRAYS`` a float one."""
    return glsl_type.replace("int[", "float[") if member in FLOAT_ARRAYS else glsl_type


def member_numbers(glsl_type: str) -> int:
    base, count = member_type(glsl_type)
    return _NUMBERS[base] * count


def block_members() -> dict[str, str]:
    """The block's members (unprefixed) -> GLSL type: the core's own, the variant and the dropped left out."""
    from rendering.native.mode import MODE_CORE_MEMBERS

    return {name: kind for name, kind in block_layout().fields
            if name not in MODE_CORE_MEMBERS and name not in VARIANT_MEMBERS and name not in DROPPED_MEMBERS
            and name not in CORE_FILLED}


def native_fields() -> dict[str, str]:
    """Every native name the packs read -> GLSL type: the program's members once, each layered member per layer."""
    fields: dict[str, str] = {}
    for member, kind in block_members().items():
        if member in LAYERED_MEMBERS:
            for layer in LAYERS:
                fields[layer_member_name(layer, member)] = kind
        else:
            fields[member_name(member)] = kind
    return fields


def state_fields() -> tuple[tuple[str, str], ...]:
    """(record field, GLSL type) of every state member, in block order (layered ones by layer)."""
    out = []
    for member, kind in block_members().items():
        if member in LAYERED_MEMBERS:
            out += [(layer_member_name(layer, member), kind) for layer in LAYERS if (layer, member) in STATE_LAYERED]
        elif member in STATE_MEMBERS:
            out.append((member_name(member), native_type(member, kind)))
    return tuple(out)


# ------------------------------------------------------------------------------------------------- the card

def card_frame(presentation: Any, viewport: tuple[int, int, int, int] | None = None):
    """The render node's frame for ``presentation`` (``drawn_card_frame``; Sphere never orients its frame)."""
    from rendering.quick.visualizer.framed_view import drawn_card_frame

    return drawn_card_frame(presentation, viewport=viewport)


def light_terms(parameters) -> tuple[tuple[float, float, float], tuple[float, float]]:
    """The renderer's light vector and its direction signs (``render``'s ``parameters != self._parameters`` branch)."""
    from core.settings.shadow_direction import ShadowDirection, shadow_direction_signs

    direction = ShadowDirection(parameters["sphere_light_direction"])
    x, y = shadow_direction_signs(direction)
    length = math.sqrt(x * x + y * y + 2.25)
    return (x / length, -y / length, 1.5 / length), (float(x), float(y))


def shadow_shown(presentation: Any, parameters) -> bool:
    """Whether the renderer draws its shadow layers (``_draw_scene_shadow``: on, and an alpha above 0; the alpha's
    size-pulse factor is at least 0.28, so only the colour's alpha and the opacity can zero it)."""
    if not bool(parameters["sphere_shadow_enabled"]):
        return False
    rgba = _shadow_rgba(presentation)
    return rgba[3] * 0.28 * float(parameters["sphere_shadow_opacity"]) > 0.0


def softness_norm(parameters) -> float:
    return max(0.0, min(1.0, float(parameters["sphere_shadow_softness"]) / 0.45))


def soft_shown(presentation: Any, parameters) -> bool:
    """Whether the shadow's soft layer is drawn (``softness_norm > 0.001``)."""
    return shadow_shown(presentation, parameters) and softness_norm(parameters) > 0.001


def _shadow_rgba(presentation: Any) -> tuple[float, ...]:
    raw = presentation.shell_style["shadow_color"]
    return tuple(max(0.0, min(1.0, float(channel) / 255.0)) for channel in raw)


# ------------------------------------------------------------------------------------------------- the frame

def has_outtake(state: Any) -> bool:
    """The renderer's ``has_outtake``: Fade Incoming Blocks on and any cohort departing."""
    return bool(state.parameters["sphere_fade_incoming_blocks"]) and any(
        cohort.outtake for cohort in state.particle_cohorts)


def _f32(value: float) -> float:
    import numpy as np

    return float(np.float32(value))


def state_values(logical: Any, presentation: Any, reflection: Any) -> tuple[dict[tuple[str, str] | str, Any],
                                                                             dict[str, Any]]:
    """The frame's state members (by unprefixed name, layered ones by (layer, name)) and the record's own fields
    ``outtake`` and ``drawn`` (the renderer draws: the content fade above 0; every pass's ``when``). ``reflection``
    (``extruded_spectrum_values.Reflection``) is stepped as the renderer's environment is: every drawn frame Mirror
    Cubes shows (``sphere_mirror`` above 0), reset on a drawn frame it does not."""
    from rendering.quick.visualizer.implementation_values import parameter
    from rendering.quick.visualizer.implementations.sphere_voxel import (
        sphere_mirror, sphere_particle_cohort_values, sphere_pixel_geometry)

    state = logical.mode_state
    parameters = state.parameters
    drives = [0.0] * ZONE_COUNT
    for index in range(min(ZONE_COUNT, len(state.section_drives))):
        drives[index] = _f32(max(0.0, min(1.0, float(state.section_drives[index]))))   # Python's float32 array
    # The renderer draws only while the content shows: at a content fade of 0 its host prepares instead
    # (``QuickVisualizerRenderHost.render``), so its wallpaper environment is not stepped there either.
    drawn = float(presentation.content_fade) > 0.0
    mirror, blend_member = (sphere_mirror(parameters) if drawn else 0.0), 1.0
    if mirror > 0.0:
        blend, previous = reflection.step(parameter(parameters, "backdrop"), logical.logical_timestamp,
                                          parameter(parameters, "backdrop_blend_s"))
        if previous is None:
            mirror *= blend                          # the first wallpaper fades in from no reflection
        else:
            blend_member = blend
    elif drawn and reflection.current is not None:
        reflection.reset()                           # Mirror Cubes off: hold nothing
    members: dict[Any, Any] = {
        "uSectionDrives": tuple(drives),
        "uRotationPhase": float(state.rotation_phase),
        "uSizePulse": float(state.size_pulse),
        "uTracerDrive": float(state.tracer_drive),
        "uTracerBlocks": tuple(state.tracer_blocks) or (0.0,) * (TRACER_BLOCK_FLOATS * BLOCKS),
        "uVoicePlaces": tuple(state.voice_places) or (0.0,) * (3 * VOICE_PLACES),
        "uVoiceBlocks": tuple(state.voice_blocks) or (0.0,) * (VOICE_BLOCK_FLOATS * BLOCKS),
        "uZoneLights": tuple(state.zone_lights) or tuple(drives),
        "uRainbowPhase": math.fmod(max(0.0, float(logical.logical_timestamp))
                                   * float(parameters["sphere_taste_the_rainbow_speed"]), 1.0),
        "uMirror": float(mirror),
        "uBackdropBlend": float(blend_member),
    }
    members.update(sphere_particle_cohort_values(state.particle_cohorts))
    # The shadow layers' colour and offset (``_draw_scene_shadow``), their expressions the renderer's.
    _cx, _cy, radius = sphere_pixel_geometry(presentation)
    _light, (light_x, light_y) = light_terms(parameters)
    distance = float(parameters["sphere_shadow_distance"])
    offset = (-light_x * radius * (0.34 + float(state.size_pulse) * 0.55) * distance,
              -light_y * radius * (0.34 + float(state.size_pulse) * 0.55) * distance)
    rgba = _shadow_rgba(presentation)
    alpha = rgba[3] * (0.28 + min(0.16, float(state.size_pulse) * 1.6))
    alpha *= float(parameters["sphere_shadow_opacity"])
    alpha = max(0.0, min(1.0, alpha))
    # A layer the variant does not draw reads neither: they hold zero (layer L's Python side has no value for them).
    shown = {"soft": soft_shown(presentation, parameters), "shadow": shadow_shown(presentation, parameters)}
    for layer in ("soft", "shadow"):
        members[(layer, "uShadowColor")] = (rgba[0], rgba[1], rgba[2], alpha) if shown[layer] else (0.0,) * 4
        members[(layer, "uProjectionOffset")] = offset if shown[layer] else (0.0, 0.0)
    return members, {"outtake": 1 if drawn and has_outtake(state) else 0, "drawn": int(drawn)}


# ----------------------------------------------------------------------------------------------- the settings

def settings_values(parameters, presentation: Any, frame: Any) -> dict[str, Any]:
    """The route's settings by native name: every member no frame state decides, as the renderer draws it, on the
    render node's ``frame`` (``card_frame`` in the window's viewport: the wallpaper map spans it)."""
    from rendering.quick.visualizer.implementations.sphere_voxel import (
        sphere_pixel_geometry, sphere_room, sphere_tracer_color_rgba)

    light, _xy = light_terms(parameters)
    rainbow = bool(parameters["sphere_taste_the_rainbow_enabled"])
    shadow_size = float(parameters["sphere_shadow_size"])
    soft = softness_norm(parameters)
    shared = {
        "uGeometry": sphere_pixel_geometry(presentation),
        "uViewPose": (float(parameters.get("sphere_turn", 0.0)) * math.pi,
                      float(parameters.get("sphere_tilt", 0.0)) * (math.pi / 2.0)),
        "uFragmentStrength": float(parameters["sphere_fragment_strength"]),
        "uParticleDistance": float(parameters["sphere_particle_distance"]),
        "uParticleAmount": float(parameters["sphere_particle_amount"]),
        "uPerspectiveStrength": float(parameters["sphere_perspective_strength"]),
        "uRoom": sphere_room(presentation, parameters, frame),
        "uSpinMode": _SPIN[str(parameters["sphere_spin_direction"])],
        "uVoxelSizeVariation": float(parameters["sphere_voxel_size_variation"]),
        "uFadeIncoming": 1 if bool(parameters["sphere_fade_incoming_blocks"]) else 0,
        "uLight": light,
        "uGloss": float(parameters["sphere_gloss"]),
        "uSpecular": float(parameters["sphere_specular"]),
        "uFillColor": tuple(float(v) / 255.0 for v in parameters["sphere_fill_color"]),
        "uEdgeColor": tuple(float(v) / 255.0 for v in parameters["sphere_edge_color"]),
        "uTracerColor": sphere_tracer_color_rgba(parameters["sphere_tracer_color"]),
        "uEdgeWeight": float(parameters["sphere_edge_weight"]),
        "uInnerGlow": float(parameters["sphere_inner_glow"]),
        "uEdgeGlints": float(parameters["sphere_edge_glints"]),
        "uBodyLight": float(parameters["sphere_body_light"]),
        "uDepthShading": (float(parameters["sphere_depth_shading_strength"])
                          if bool(parameters["sphere_depth_shading_enabled"]) else 0.0),
        "uCelShading": 1 if bool(parameters["sphere_cel_shading"]) else 0,
        "uRainbowSurfaces": 1 if rainbow and bool(parameters["sphere_taste_the_rainbow_surfaces"]) else 0,
        "uRainbowEdges": 1 if rainbow and bool(parameters["sphere_taste_the_rainbow_edges"]) else 0,
        "uRainbowExtent": float(parameters["sphere_taste_the_rainbow_extent"]),
        "uBackdropMap": tuple(float(v) for v in frame.viewport),
    }
    layered = {
        "hero": {"uShadowColor": (0.0, 0.0, 0.0, 0.0), "uProjectionOffset": (0.0, 0.0), "uProjectionScale": 1.0,
                 "uVoxelScale": 1.0, "uLayerAlpha": 1.0},
        "soft": {"uProjectionScale": shadow_size, "uVoxelScale": 1.0 + 0.12 * soft, "uLayerAlpha": 0.32 * soft},
        "shadow": {"uProjectionScale": shadow_size, "uVoxelScale": 1.0, "uLayerAlpha": 1.0},
    }
    members = block_members()
    out = {member_name(m): _plain(v) for m, v in shared.items() if m in members and m not in STATE_MEMBERS}
    for layer, values in layered.items():
        for m, v in values.items():
            if (layer, m) not in STATE_LAYERED:
                out[layer_member_name(layer, m)] = _plain(v)
    return out


def _settings_of(parameters, presentation: Any, window: tuple[int, int], variant: tuple) -> dict:
    from rendering.native.sphere_program import reads

    read = reads(variant)
    frame = card_frame(presentation, viewport=(0, 0, *window))
    return {name: value for name, value in settings_values(parameters, presentation, frame).items() if name in read}


def settings(snapshot: Any, card: dict) -> dict:
    """The route's settings function (``GENERIC_MODE_SETTINGS``), read once per change of the Settings or the card
    (never per frame). ``card``: the route's whole card, whose ``window_pixels`` (the window's framebuffer) is the
    viewport Python's frame holds: Mirror Cubes' wallpaper spans the window (Extruded Spectrum's finding)."""
    from rendering.native.sphere_program import variant_of

    window = (int(card["window_pixels"][0]), int(card["window_pixels"][1]))
    return _settings(snapshot.logical.mode_state.parameters, snapshot.presentation, window, variant_of(snapshot))


def _memos():
    from rendering.native.extruded_bubble_values import _ReadMemo

    return (_ReadMemo(_settings_of),)


(_settings,) = _memos()


def _plain(value: Any) -> Any:
    """A value as JSON numbers (tuples of floats, ints kept)."""
    if isinstance(value, (bool, int)):
        return int(value)
    if isinstance(value, float) or hasattr(value, "__float__") and not hasattr(value, "__len__"):
        return float(value)
    return tuple(_plain(v) for v in value)


__all__ = ["CORE_FILLED", "DROPPED_MEMBERS", "FLOAT_ARRAYS", "LAYERED_MEMBERS", "LAYERS", "PROGRAM", "STATE_LAYERED", "STATE_MEMBERS",
           "VARIANT_MEMBERS", "block_layout", "block_members", "card_frame", "has_outtake", "layer_member_name",
           "light_terms", "member_name", "member_numbers", "member_type", "native_fields", "native_type", "pass_member_name",
           "settings", "settings_values", "shadow_shown", "soft_shown", "softness_norm", "state_fields",
           "state_values"]
