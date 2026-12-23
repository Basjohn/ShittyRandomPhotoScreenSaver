"""Neon Lake's Studio adapter (mode id ``shockwave_grid``): schema, evaluator, fixtures, camera and renderer.

Truthfulness: the Studio changes no Neon Lake simulation, timing, engine or render code and re-implements none of it.

* **Spectrum's step under the Neon Lake identity.** Neon Lake's capture (``logical_frame_capture._capture_shockwave_grid``)
  is Spectrum's (``_capture_spectrum_family``) plus the transient bus's onsets (admitted and aged into waves by the
  mode's frame runtime), the musical level and intensity, and the pre-AGC analysis spectrum Terrain Reaction reads:
  all the beat engine's processing on the process clock. It therefore uses the Spectrum family's recorded engine
  answers (``ui.studio.engine_answers``): the worker ``ui.studio.shockwave_grid_recorded_inputs`` replays the source
  through the production offline replay out of process and records every answer the engine gave the step; the
  Studio runs the production step in process from those answers. Engine-owned values (the Frequency Response shape,
  Reactivity / Response Floor / Falloff and the audio analysis: what the production source projection hands the
  engine) re-run the worker; everything else (terrain, water, Terrain Reaction, surface, sky, Sun & Moon, glow,
  camera, smoothing) is the mode's own and replays exactly at once.
* **Camera.** Neon Lake uses the shared framed physical camera (``core.settings.framed_camera``, spec
  ``core.settings.neon_lake_camera``; Extruded Bubble's camera is the standard): navigation is
  ``framed.camera_navigation`` (orbit = turn / tilt, wheel = lens, Shift+wheel = dolly, pan). A finished
  orbit is saved under the store's camera policy; Save Camera saves the whole view.
* **Environment.** Neon Lake draws its own scene (sky, Sun / Moon, terrain, lake) and its descriptor declares no
  backdrop setting: the renderer reads no wallpaper, so the Studio hands it none (``set_environment`` is inert).
* **Terrain.** The authored heightfield is painted on the preview with the Studio's shared brush instrument
  (``ui.studio.brush``: Raise, Lower, Flatten, Smooth, Water; radius, strength, falloff, flatten height), its strokes painted
  by the one brush owner (``rendering.gl_programs.heightfield_brush``). A pointer lands on the drawn ground through
  the frame's production framed camera (``basin_view``: the ray from the eye through the point, met with the scene's
  land, ``rendering.gl_programs.neon_terrain_surface``). The session carries the record (Undo, saving, Save To
  <Preset>) and the whole-record edits (Reset Terrain, Extend Toward Horizon) are structural actions.
* **Sun / Moon.** In Sky & Light the body is dragged itself (``body_handles``, ``place_body``): the camera's ray through
  the pointer names its direction, and Position X / Y / Z follow, in one edit.
* The screensaver's native route draws the resulting ``VisualizerLogicalFrame`` at the live card's
  presentation (Fill by default).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cache
from typing import Any, Callable, Mapping

from core.settings.visualizer_mode_settings import Custom, SceneCameraPosition, require_mode_settings
from ui.studio import engine_answers, framed, spectrum_shape
from ui.studio.registry import studio_title
from ui.studio.adapter import StudioCapabilities, StudioFixture, StudioModeAdapter
from ui.studio.engine_answers import EngineAnswerEvaluator
from ui.studio.shockwave_grid_recorded_inputs import NEON_LAKE
from ui.studio.pages import CURVE, Group, Layout, Page, Panel
from ui.studio.schema import (
    SCALAR, SHAPE_BANDS, SWITCH, ShapeLayout, ShapeSpec, StudioAction, StudioProperty, StudioSchema,
)
from ui.studio.schema import SHAPE as SHAPE_INSTRUMENT       # ``SHAPE`` here names the Frequency Response keys
from ui.studio.spectrum_shape import ShapeKeys
from ui.studio.technical import TECHNICAL_GROUP, admit_technical, technical_properties

MODE = "shockwave_grid"
PREFIX = "shockwave_grid_"
SHAPE = ShapeKeys(PREFIX)                       # the Frequency Response shape (Spectrum's keys under this prefix)
TERRAIN = PREFIX + "terrain"
SHAPER = PREFIX + "terrain_shaper"
REACTION_ON = ((PREFIX + "terrain_reaction_enabled", (True,)),)
VIEW_GROUP = "View"
BODY = "body"                                   # the Sun / Moon's handle on the preview
BODY_AXES = tuple(PREFIX + "sun_" + axis for axis in "xyz")
BODY_SIZE = PREFIX + "sun_size"
_AXES = ("X", "Y", "Z")

TERRAIN_GROUP, REACTION_GROUP, SHAPER_GROUP, RESPONSE_GROUP = ("Terrain", "Terrain Reaction", "Reaction Shaper",
                                                               "Frequency Response")
LAYOUT = Layout(PREFIX, (
    Page("land", "Land", "height",
         "The authored terrain's height, detail and fill, and how its surface is drawn: vertices or glass, density, "
         "depth and the horizon line.", (
        Panel(TERRAIN_GROUP, "height", "Height, detail and fill", (
            "terrain_height", "terrain_detail", "terrain_fill_color")),
        Panel("Surface", "material", "Vertices or glass", (
            "wire_display", "glass_tint", "glass_strength", "glass_roughness", "vertex_color", "vertex_accent_color",
            "vertex_outline_color")),
        Panel("Detail & Lines", "grid", "Density, contours and horizon", (
            "density", "depth_scale", "contour_lines", "floor", "horizon_thickness")))),
    Page("water", "Water", "drop",
         "The lake's colours, waves, flow and reflection, and the glow on the surface, ridges, water lines and "
         "shore.", (
        Panel("Colour & Mirror", "colour", "Water, crests and what it mirrors", groups=(
            Group("Water Colour", ("water_color", "line_color", "crest_color"), "colour"),
            Group("Reflections", ("water_reflection", "water_shine", "water_glint"), "floor"))),
        Panel("Waves", "wave", "Height, speed and flow", (
            "wave_height", "wave_speed", "water_swell", "water_reaction", "scroll", "idle", "water_detail", "water_lines")),
        Panel("Rain", "drop", "Rain, its rings and splashes", (
            "rain", "rain_drop", "rain_reaction", "rain_splashes")),
        Panel("Glow", "sparkle", "Surface, ridge and shore glow", (
            "glow", "horizon", "water_line_glow", "water_line_glow_color", "shore_glow", "shore_glow_color")))),
    Page("sky", "Sky", "cloud",
         "The sky's colours, its clouds and nebula, and the stars and their beat.", (
        Panel("Sky", "gradient", "Colour, strength and horizon", (
            "sky_enabled", "sky_color", "sky_strength", "horizon_color")),
        Panel("Clouds", "cloud", "Colour, cover and drift", (
            "cloud_color", "volumetric_clouds", "cloud_coverage", "cloud_opacity", "cloud_softness", "cloud_threads",
            "cloud_scale", "cloud_drift")),
        Panel("Stars", "sparkle", "Colour, size and beat", (
            "star_color", "starscape_beat", "star_glow_strength", "star_glow_reactivity", "star_glow_color",
            "star_size")),
        Panel("Nebula", "palette", "Colours, detail and drift", (
            "nebula_enabled", "nebula_intensity", "nebula_color_a", "nebula_color_b", "nebula_scale",
            "nebula_filaments", "nebula_dust", "nebula_position", "nebula_drift")))),
    Page("celestial", "Sun & Moon", "sun",
         "The Sun or Moon: how it looks, where it stands and whether it orbits, its halo and its light rays.", (
        Panel("Body", "sun", "Sun or Moon", (
            "sun_enabled", "sun_mode", "sun_color", "moon_color", "moon_style", "moon_phase", "moon_tilt",
            "celestial_rim_vertices")),
        Panel("Place", "move", "Size, position and orbit", (
            "sun_size", "sun_x", "sun_y", "sun_z", "sun_orbit_enabled", "sun_orbit_speed")),
        Panel("Halo & Rays", "sparkle", "Glow and shafts of light", groups=(
            Group("Halo", ("celestial_glow_enabled", "celestial_glow_strength", "celestial_glow_reactivity"),
                  "sparkle"),
            Group("Light Rays", ("sun_rays_enabled", "sun_rays_strength", "sun_rays_color", "sun_rays_length",
                                 "sun_rays_spread", "sun_rays_beams"), "sun"))))),
    Page("music", "Reaction", "bolt",
         "How the music reshapes the land: its pulses, the spires it grows, the light that traces the vertices, and "
         "the shaper that says how much each height moves.", (
        Panel(REACTION_GROUP, "bolt", "Pulses, peaks and swell", (
            "terrain_reaction_enabled", "terrain_reaction_strength", "terrain_pulses", "terrain_peaks", "terrain_swell",
            "terrain_indents", "terrain_motion_speed", "terrain_growth_attack", "terrain_growth_release")),
        Panel("Growth & Trace", "height", "Spires, and light along the vertices", groups=(
            Group("Growth", (
                "terrain_growth", "terrain_growth_shape", "terrain_growth_density", "terrain_growth_region",
                "terrain_spire_glow", "terrain_spire_glow_color"), "height"),
            Group("Vertex Trace", (
                "vertex_trace", "vertex_trace_color", "vertex_trace_start", "vertex_trace_length"), "strand"))),
        Panel(SHAPER_GROUP, "wave", "How much each height moves", weight=CURVE))),
    Page("response", "Response", "bars",
         "Which frequencies the waves and the land answer, how strongly, and the audio analysis feeding them.", (
        Panel(RESPONSE_GROUP, "bars", "The curve and its lanes", weight=CURVE),
        Panel("Reactivity", "bolt", "Strength, falloff and smoothing", (
            "wave_amplitude", "profile_floor", "drop_speed", "visual_smoothing_enabled", "visual_smoothing",
            "solid_bar_hysteresis_enabled")),
        Panel(TECHNICAL_GROUP, "bars", "Live analysis feeding the waves"))),
    Page("camera", "Camera", "camera",
         "The framed camera's lens and position, the view you drag in the preview, and its own rotation.", (
        Panel("Camera", "camera", "Lens and place", ("camera_fov", "camera_position")),
        Panel(VIEW_GROUP, "view", "What dragging the preview sets"),
        Panel("Auto Rotate", "loop", "On its own", ("auto_rotate", "auto_rotate_speed", "auto_rotate_after")))),
), fallback="land")
_ROW_ICONS = {"terrain_height": "height", "terrain_fill_color": "colour", "water_color": "drop",
              "wave_height": "wave", "scroll": "flow", "water_reflection": "floor", "wire_display": "material",
              "terrain_reaction_enabled": "bolt", "sky_enabled": "cloud", "volumetric_clouds": "cloud",
              "starscape_beat": "sparkle", "sun_enabled": "sun", "sun_rays_enabled": "sparkle", "glow": "sparkle",
              "camera_fov": "lens", "auto_rotate": "roll", "wave_amplitude": "bolt"}
_SMOOTHING = (
    ("visual_smoothing_enabled", "Smooth Sudden Bar Changes", SWITCH,
     "Interpolate the analysed levels on the existing visualizer tick. Audio analysis remains unchanged."),
    ("visual_smoothing", "Smoothing Strength", SCALAR,
     "Higher values soften one-tick spikes and drops more strongly."),
    ("solid_bar_hysteresis_enabled", "Stabilize Levels", SWITCH,
     "Use the shared bar evaluator's hysteresis to suppress tiny level fluctuations."),
)
# The terrain shaper's structural edits (the shared shape instrument's rules along the land's height).
SHAPER_ADD = "terrain_shaper.add_node"
SHAPER_REMOVE = "terrain_shaper.remove_node."           # + node index
SHAPER_PREVIOUS = "terrain_shaper.lane_previous."       # + boundary index
SHAPER_NEXT = "terrain_shaper.lane_next."
SHAPER_NODES = (2, 5)                                  # ``normalize_terrain_shaper``'s node count
TERRAIN_RESET = "terrain.reset"
TERRAIN_EXTEND = "terrain.extend"


def canonical(key: str):
    from core.settings.default_contract import require_canonical_default
    return require_canonical_default("widgets.spotify_visualizer")[key]


@cache
def owned_keys() -> frozenset[str]:
    """Settings Neon Lake's own step, capture or renderer reads (``EngineAnswerMode.owned_keys``)."""
    return NEON_LAKE.owned_keys()


def engine_values(values: Mapping[str, Any]) -> dict:
    """The engine-owned subset of ``values`` (``tests/test_neon_lake_studio.py`` proves both directions)."""
    return NEON_LAKE.engine_values(values)


def engine_key(values: Mapping[str, Any]) -> str:
    return NEON_LAKE.engine_key(values)


# ------------------------------------------------------------------------------- terrain shaper
@cache
def _shaper_default() -> dict:
    """The canonical shaper record (read only: a drag admits and previews against it every frame)."""
    return canonical(SHAPER)


def admit_shaper(candidate: Any, previous: Any) -> dict:
    """Settings' shaper rules (``normalize_terrain_shaper``) with the shape editor's moves: a moved node or boundary
    stops at its neighbours, the lanes and their set never change, two to five nodes."""
    from rendering.gl_programs.neon_terrain_reaction import normalize_terrain_shaper
    default = _shaper_default()
    old = normalize_terrain_shaper(previous, default)
    if not isinstance(candidate, Mapping):
        return old
    nodes = old["nodes"]
    try:
        wanted = [[float(x), float(y)] for x, y in candidate.get("nodes", nodes)]
    except (TypeError, ValueError):
        wanted = nodes
    if SHAPER_NODES[0] <= len(wanted) <= SHAPER_NODES[1]:
        nodes = spectrum_shape.admit_nodes(wanted, old["nodes"])
    notches = spectrum_shape.admit_notches(candidate.get("notches", old["notches"]), old["notches"])
    lanes = spectrum_shape.admit_lanes(candidate.get("lanes", old["lanes"]), old["lanes"])
    return normalize_terrain_shaper({"nodes": nodes, "notches": notches, "lanes": lanes}, default)


def _shaper_edit(action_id: str, shaper: Mapping) -> tuple[str, dict] | None:
    record = {"nodes": [list(n) for n in shaper["nodes"]], "notches": [list(n) for n in shaper["notches"]],
              "lanes": dict(shaper["lanes"])}
    nodes = record["nodes"]
    if action_id == SHAPER_ADD:
        if len(nodes) >= SHAPER_NODES[1]:
            return None
        record["nodes"] = spectrum_shape.added_node(nodes)
        return "Add Reaction Node", record
    if action_id.startswith(SHAPER_REMOVE):
        index = int(action_id[len(SHAPER_REMOVE):])
        if len(nodes) <= SHAPER_NODES[0] or not 0 <= index < len(nodes):
            return None
        record["nodes"] = nodes[:index] + nodes[index + 1:]
        return f"Remove Reaction Node {index + 1}", record
    for prefix, step in ((SHAPER_PREVIOUS, -1), (SHAPER_NEXT, 1)):
        if action_id.startswith(prefix):
            index = int(action_id[len(prefix):])
            notches, other = record["notches"], index + step
            if not (0 <= index < len(notches) and 0 <= other < len(notches)):
                return None
            notches[index][1], notches[other][1] = notches[other][1], notches[index][1]
            return f"Swap {notches[other][1]} And {notches[index][1]} Reaction Lanes", record
    return None


def shaper_profile(values: Mapping[str, Any]) -> dict:
    """What the shaper does along the land's height, for the instrument's preview: per elevation sample of the
    baked tables the height shader reads (``bake_terrain_shaper``), the curve and the curve at its lane's strength;
    and each lane's strength over the span it owns (from its boundary up to the next one, as the bake assigns it)."""
    from rendering.gl_programs.neon_terrain_reaction import bake_terrain_shaper
    shaper = admit_shaper(values.get(SHAPER), values.get(SHAPER))
    baked = bake_terrain_shaper(shaper)
    notches, lanes = shaper["notches"], []
    for index, (position, label) in enumerate(notches):
        top = notches[index + 1][0] if index + 1 < len(notches) else 1.0
        lanes += [[position, shaper["lanes"][label]], [top, shaper["lanes"][label]]]
    # The bake holds one weight table per lane (the lanes cross-fade along the height, their shares summing to 1):
    # a sample's drawn weight is the sum over the lanes, the curve at the blended lane strength.
    bias = baked["bias"]
    samples = len(bias)
    per_lane = baked["lanes"]
    weights = [sum(per_lane[start + index] for start in range(0, len(per_lane), samples)) for index in range(samples)]
    return {"bars": [[height, weight] for height, weight in zip(bias, weights)], "lanes": lanes}


def _shaper_properties(add: Callable[..., None], workspace: str, group: str) -> ShapeSpec:
    """The shaper as ONE shape instrument (its nodes, the lane boundaries and the five lane strengths, all in the
    one stored record), shown with React to Music (Settings showed the shaper only then)."""
    add(SHAPER, (SHAPER, "nodes"), "Reaction Shaper", workspace, group, SHAPE_INSTRUMENT, priority=200,
        when=REACTION_ON,
        tooltip=f"How strongly each height of the land deforms, shoreline to summit ({SHAPER_NODES[0]} to "
                f"{SHAPER_NODES[1]} nodes), and which part of the spectrum moves it.")
    # The first boundary is pinned at the shoreline by the canonical shaper rule; the others move.
    layout = ShapeLayout((SHAPER, "notches"), (SHAPER, "lanes"), low="Shoreline", high="Summit",
                         previous=SHAPER_PREVIOUS, next=SHAPER_NEXT)
    return ShapeSpec(SHAPER, (layout,), node_limits=SHAPER_NODES, lane_mode=SHAPE_BANDS, pinned_lanes=1,
                     value_label="Amount", node_noun="Reaction Node", lane_noun="Reaction Lane", add=SHAPER_ADD,
                     remove=SHAPER_REMOVE, profile=shaper_profile)


# ------------------------------------------------------------------------------------ terrain
def admit_terrain(candidate: Any, previous: Any) -> dict:
    """The canonical heightfield admission (``normalize_heightfield``); a malformed record keeps the previous."""
    from rendering.gl_programs.heightfield import normalize_heightfield
    try:
        return normalize_heightfield(candidate)
    except ValueError:
        return normalize_heightfield(previous)


def _terrain_edit(action_id: str, terrain: Mapping) -> tuple[str, dict] | None:
    """The terrain editor's whole-record edits: Reset (the canonical basin) and Extend Toward Horizon."""
    from rendering.gl_programs.heightfield import normalize_heightfield
    from rendering.gl_programs.neon_terrain_extent import extend_heightfield, horizon_extension_cells
    if action_id == TERRAIN_RESET:
        default = normalize_heightfield(canonical(TERRAIN))
        return None if normalize_heightfield(terrain) == default else ("Reset Terrain", default)
    if action_id == TERRAIN_EXTEND:
        cells = horizon_extension_cells(terrain)
        return None if cells is None else ("Extend Toward Horizon", extend_heightfield(terrain, *cells))
    return None


def structure_edit(action_id: str, values: Mapping[str, Any]):
    """(undo label, {path: value}) for a structural edit, or None while it is not admissible."""
    if action_id.startswith("terrain_shaper."):
        if not values.get(REACTION_ON[0][0]):
            return None                    # Settings shows the shaper only with React to Music
        edit = _shaper_edit(action_id, admit_shaper(values.get(SHAPER), values.get(SHAPER)))
        return None if edit is None else (edit[0], {(SHAPER,): edit[1]})
    if action_id.startswith("terrain."):
        edit = _terrain_edit(action_id, values[TERRAIN])
        return None if edit is None else (edit[0], {(TERRAIN,): edit[1]})
    return spectrum_shape.structure_edit(SHAPE, action_id, values)


def camera_position_bounds() -> tuple[tuple[float, float], ...]:
    """Camera Position's per-axis reach in its stored (normalized) units: the framed camera's eye box spanned in
    offset units (``offset_scale``); the eye itself is bounded by the box and the terrain floor."""
    from core.settings.framed_camera import spec_for_mode
    spec = spec_for_mode(MODE)
    return tuple((-2.0 * h / s, 2.0 * h / s) for h, s in zip(spec.eye_half, spec.offset_scale))


def _camera_position_rows(control, _label: str, common: dict) -> list[StudioProperty]:
    """Camera Position as one row per axis, over the framed camera's reach (``camera_position_bounds``)."""
    tooltip = common["tooltip"] or ("Camera Position: the eye's offset from its orbit pose; the framed camera keeps "
                                    "it above the land.")
    return [StudioProperty(id=f"{control.key}.{index}", path=(control.key, index), label=f"Camera {axis}",
                           instrument=SCALAR, minimum=low, maximum=high, decimals=3,
                           **{**common, "tooltip": tooltip, "priority": common["priority"] + index, "icon": ""})
            for index, ((low, high), axis) in enumerate(zip(camera_position_bounds(), _AXES))]


# ---------------------------------------------------------------------------------- schema
def build_schema() -> StudioSchema:
    spec = require_mode_settings(MODE)
    customs = {entry.name: entry for entry in spec.entries if isinstance(entry, Custom) and entry.bucket}
    view = framed.view_rows(framed.camera_navigation(MODE, PREFIX), "camera", VIEW_GROUP)
    props = LAYOUT.rows(spec, icons=_ROW_ICONS, own={row.id for row in view},
                        expand={SceneCameraPosition: _camera_position_rows})
    props.extend(view)

    def add(key_id: str, path: tuple, label: str, workspace: str, group: str, instrument: str, **extra) -> None:
        root = path[0]
        extra.setdefault("priority", LAYOUT.priority.get(root, 100))
        extra.setdefault("icon", _ROW_ICONS.get(root[len(PREFIX):], "") if len(path) == 1 else "")
        props.append(StudioProperty(id=key_id, path=path, label=label, workspace=workspace, group=group,
                                    instrument=instrument, **extra))

    # Terrain (Custom: painted with the viewport's brush instrument, ``brush_target``). The record is carried by the
    # session (undo, save, Save To <Preset>) through this schema-only marker; its whole-record edits are the group's
    # actions.
    add(f"{TERRAIN}.size", (TERRAIN, "size"), "Terrain Grid", LAYOUT.workspace_of(TERRAIN_GROUP), TERRAIN_GROUP, SCALAR,
        minimum=2.0, maximum=float(_max_grid()), decimals=0, integer=True,
        instrument_only=True, tooltip="The authored heightfield (painted with the viewport's terrain brush).")

    # Terrain Reaction's shaper (Custom).
    shaper_spec = _shaper_properties(add, LAYOUT.workspace_of(SHAPER_GROUP), SHAPER_GROUP)

    # Frequency Response (Custom): the smoothing rows and the Spectrum family's shape instrument.
    smoothing = customs["smoothing"]
    for suffix, label, instrument, tooltip in _SMOOTHING:
        key = PREFIX + suffix
        if key not in smoothing.keys:
            raise KeyError(f"{key} is no longer a smoothing row key")
        extra = (dict(minimum=0.0, maximum=1.0, decimals=2, when=((PREFIX + "visual_smoothing_enabled", (True,)),))
                 if instrument == SCALAR else {})
        add(key, (key,), label, *LAYOUT.places[key], instrument, tooltip=tooltip, **extra)
    response_spec = spectrum_shape.shape_properties(SHAPE, add, LAYOUT.workspace_of(RESPONSE_GROUP), RESPONSE_GROUP,
                                                    label="Response Shape")
    technical = technical_properties(MODE, workspace=LAYOUT.workspace_of(TECHNICAL_GROUP))
    props.extend(prop for prop, _defn in technical.values())

    controls = {control.key: control for control in spec.controls}
    switches = {PREFIX + suffix for suffix, _l, instrument, _t in _SMOOTHING if instrument == SWITCH}

    def admit(key: str, candidate: Any, previous: Any) -> Any:
        if key in technical:
            return admit_technical(technical[key], candidate, previous)
        if key in controls:
            return controls[key].admit(candidate, previous)
        if key == TERRAIN:
            return admit_terrain(candidate, previous)
        if key == SHAPER:
            return admit_shaper(candidate, previous)
        shaped = spectrum_shape.admit_shape(SHAPE, key, candidate, previous)
        if shaped is not NotImplemented:
            return shaped
        if key == PREFIX + "visual_smoothing":
            return spectrum_shape.percent(candidate, previous)
        if key in switches:
            return bool(candidate)
        raise KeyError(f"{key} is not a Neon Lake Studio value")

    terrain_actions = (StudioAction(TERRAIN_EXTEND, "Extend Toward Horizon", "expand",
                                    "Grow the authored grid back and to the sides by whole cells; the basin's cells "
                                    "are kept exactly and the new ones follow the land's continuation."),
                       StudioAction(TERRAIN_RESET, "Reset Terrain", "reset",
                                    "Replace the painted terrain with the canonical basin (one undoable edit)."))
    return StudioSchema(MODE, studio_title(MODE), LAYOUT.workspaces(props), tuple(props), admit,
                        group_traces=(("Waves", ("Waves",)), (REACTION_GROUP, ("Land", "Level")),
                                      ("Reactivity", ("Level", "Peak"))),
                        group_icons=tuple(LAYOUT.group_icons.items()), object_noun="Layer",
                        group_actions=((TERRAIN_GROUP, terrain_actions),),
                        shapes=(shaper_spec, response_spec))


# ------------------------------------------------------------------------------- terrain brush
_PICK_SAMPLES = 512          # samples along a pick ray, spaced geometrically from the eye to the far plane
_PICK_REFINE = 24            # bisection steps on the first crossing
_RING_POINTS = 72


def terrain_view(frame, geometry):
    """The frame's production framed camera at the presented frame (the native route's view: the card's
    content field and its aperture), for the brush's picks and footprint."""
    from rendering.gl_programs.neon_lake_basin_program import basin_view
    from widgets.spotify_visualizer.presentation_geometry import framed_aperture_scale
    size, extent, style = geometry
    resolved = framed.presentation(MODE, (float(size[0]), float(size[1])), extent, style)
    outer_x, outer_y, _w, _h = resolved.outer_rect
    x, y, width, height = resolved.content_rect
    return basin_view(frame.mode_state.parameters, (x - outer_x, y - outer_y, width, height),
                      aperture_scale=framed_aperture_scale(resolved, content=True))


@dataclass(frozen=True)
class _Terrain:
    """The values' authored terrain as the brush reads it: the stored grid, where the basin and the authored origin
    sit in it, a grown grid's overlay on the generated land and the scene's Terrain Height."""
    size: int
    grid: Any
    basin: tuple[int, int, int]
    origin: tuple[int, int, int]
    delta: Any
    height: float


_SURFACE: list = [None, None]      # the newest record (by identity) and its arrays: a stroke picks on one record


def _terrain_surface(values: Mapping[str, Any]) -> _Terrain:
    import numpy as np
    from rendering.gl_programs.heightfield import heightfield_basin, heightfield_origin
    from rendering.gl_programs.neon_terrain_surface import terrain_delta
    source = values[TERRAIN]
    if _SURFACE[0] is not source:
        record = admit_terrain(source, source)
        size = int(record["size"])
        grid = np.asarray(record["heights"], dtype=np.float64).reshape(size, size)
        basin, origin = heightfield_basin(record), heightfield_origin(record)
        _SURFACE[:] = [source, (size, grid, basin, origin, terrain_delta(grid, basin, origin))]
    return _Terrain(*_SURFACE[1], float(values[PREFIX + "terrain_height"]))


def _ground(terrain: _Terrain, gu, gv):
    """The drawn ground's world height at grid uv, on the stored grid or past it (land scaled by Terrain Height,
    water at the scene's level)."""
    import numpy as np
    from rendering.gl_programs.neon_terrain_surface import scene_surface
    land, water = scene_surface(terrain.grid, terrain.basin, gu, gv, terrain.origin, terrain.delta)
    return np.where(water, land, land * terrain.height)


def _grid_uv(size: int, basin, x, z):
    """World x / z -> grid uv (the inverse of ``neon_terrain_surface.world_points``)."""
    from core.constants.neon_lake_world import DEPTH, NOMINAL_HALF_WIDTH
    x0, y0, cells = basin
    n1 = size - 1
    return (((x / (2.0 * NOMINAL_HALF_WIDTH) + 0.5) * cells + x0) / n1, ((-z / DEPTH) * cells + y0) / n1)


def pick_terrain(frame, values: Mapping[str, Any], point, geometry):
    """The grid uv under ``point`` (presented-frame pixels): the first place the camera's ray through it meets the
    drawn ground, on the stored grid (0..1) or on the generated land past it (outside 0..1: the brush grows the grid
    to paint there); None on the sky or outside the card's field."""
    import numpy as np
    from core.constants.neon_lake_world import FAR_PLANE
    if frame is None or getattr(frame, "mode_state", None) is None:
        return None
    view = terrain_view(frame, geometry)
    fx, fy, fw, fh = view.field
    u, v = (float(point[0]) - fx) / fw, (float(point[1]) - fy) / fh
    if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
        return None
    terrain = _terrain_surface(values)
    size, basin = terrain.size, terrain.basin
    eye, direction = np.asarray(view.eye, dtype=np.float64), np.asarray(view.ray(u, v), dtype=np.float64)

    def above(t):
        p = eye + np.multiply.outer(t, direction)
        gu, gv = _grid_uv(size, basin, p[..., 0], p[..., 2])
        return p[..., 1] - _ground(terrain, gu, gv)

    t = np.geomspace(0.01, FAR_PLANE, _PICK_SAMPLES)
    crossing = np.flatnonzero(above(t) <= 0.0)
    if crossing.size == 0:
        return None
    index = int(crossing[0])
    near, far = (0.0, float(t[0])) if index == 0 else (float(t[index - 1]), float(t[index]))
    for _ in range(_PICK_REFINE):
        middle = 0.5 * (near + far)
        if float(above(np.array([middle]))[0]) > 0.0:
            near = middle
        else:
            far = middle
    hit = eye + far * direction
    gu, gv = _grid_uv(size, basin, float(hit[0]), float(hit[2]))
    return float(gu), float(gv)


def terrain_footprint(frame, values: Mapping[str, Any], uv, rings, geometry) -> list:
    """Each ring (a brush radius, as a share of the basin's side, round grid uv ``uv``) on the drawn ground, on the
    stored grid or past it, in presented-frame pixels; parts behind the eye are left out."""
    import numpy as np
    from rendering.gl_programs.neon_terrain_surface import world_points
    if frame is None or getattr(frame, "mode_state", None) is None:
        return []
    view = terrain_view(frame, geometry)
    terrain = _terrain_surface(values)
    size, basin = terrain.size, terrain.basin
    angle = np.linspace(0.0, 2.0 * math.pi, _RING_POINTS + 1)
    out = []
    for radius in rings:
        radius = radius * basin[2] / (size - 1)             # the basin's share -> this grid's uv
        gu, gv = uv[0] + radius * np.cos(angle), uv[1] + radius * np.sin(angle)
        world = world_points(size, basin, gu, gv, _ground(terrain, gu, gv))
        line = []
        for point in world:
            if view.depth(tuple(point)) > 1e-3:
                x, y = view.item_point(tuple(point))
                line.append([round(float(x), 1), round(float(y), 1)])
        if len(line) > 1:
            out.append(line)
    return out


def grow_terrain(record: Mapping[str, Any], uv, reach: float):
    """The record grown (invisibly: ``neon_terrain_extent.grow_heightfield``) to hold a brush touching ``reach`` round
    grid uv ``uv``, with the columns and rows added before its first: ``(record, left, front)``. The same record and
    zeros when the brush already fits or the grid is at its largest; None when ``uv`` is out of its reach."""
    from rendering.gl_programs.neon_terrain_extent import grow_heightfield, growth_cells
    cells = growth_cells(record, float(uv[0]), float(uv[1]), float(reach))
    if cells is None:
        return None
    if not any(cells):
        return record, 0, 0
    return grow_heightfield(record, *cells), cells[0], cells[2]


def terrain_reachable(size: int, uv) -> bool:
    """Whether a grid of ``size`` cells a side can still grow to hold grid uv ``uv``."""
    from rendering.gl_programs.neon_terrain_extent import growth_cells
    return growth_cells({"size": int(size)}, float(uv[0]), float(uv[1]), 0.0) is not None


def brush_target():
    """The terrain brush's target: the authored heightfield, picked and drawn on the preview's ground. Land the scene
    draws past the stored grid is paintable too: a stroke there grows the grid under it (invisibly) up to the
    largest grid; beyond that the brush refuses."""
    from ui.studio.brush import BrushTarget
    return BrushTarget(TERRAIN, "Terrain", pick_terrain, terrain_footprint, grow=grow_terrain,
                       reachable=terrain_reachable,
                       refusal=f"The terrain grid is at its largest ({_max_grid()} cells a side): this land is out of "
                               "the brush's reach.")


# ------------------------------------------------------------------------------------ the Sun / Moon
_BODY_INSET = 18.0           # px a handle keeps inside the field while the body is out of view
_BODY_REACH = (14.0, 0.25)   # the grab radius: at least this many px, at most this share of the field's height


def _body_orbit(frame, values: Mapping[str, Any]) -> tuple:
    """What places the authored body in the scene now: the basin's half width, the scene's clock and the orbit."""
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_HALF_WIDTH
    return (SHOCKWAVE_HALF_WIDTH, float(frame.mode_state.animation_time),
            bool(values[PREFIX + "sun_orbit_enabled"]), float(values[PREFIX + "sun_orbit_speed"]))


def body_handles(frame, values: Mapping[str, Any], geometry) -> dict:
    """The Sun / Moon as a "free" handle over its disc; at the field's edge while it is out of view."""
    from rendering.gl_programs.neon_celestial import basin_body_position, celestial_placement
    empty = {"outline": [], "handles": []}
    if getattr(frame, "mode_state", None) is None or not values[PREFIX + "sun_enabled"]:
        return empty
    view = terrain_view(frame, geometry)
    world = basin_body_position(*(values[key] for key in BODY_AXES), *_body_orbit(frame, values))
    centre, radius = celestial_placement(world, values[BODY_SIZE], view.eye)
    depth = view.depth(centre)
    x, y = view.item_point(centre)
    fx, fy, fw, fh = view.field
    away = depth <= 0.0 or not (fx <= x <= fx + fw and fy <= y <= fy + fh)
    reach = _BODY_REACH[0] if away else min(max(_BODY_REACH[0], 0.5 * fh * radius / (depth * view.tan[1])),
                                            _BODY_REACH[1] * fh)
    if away:
        x = min(max(x, fx + _BODY_INSET), fx + fw - _BODY_INSET)
        y = min(max(y, fy + _BODY_INSET), fy + fh - _BODY_INSET)
    name = str(values[PREFIX + "sun_mode"])
    return {"outline": [], "handles": [{
        "id": BODY, "property": BODY_AXES[0], "endpoint": 0, "axis": "free", "x": float(x), "y": float(y),
        "radius": float(reach), "away": away, "label": name,
        "tooltip": f"Drag the {name} to place it (Position X, Y and Z follow; Undo reverts)"
                   + (f". The {name} is out of view: drag this into the picture" if away else "")}]}


def place_body(frame, values: Mapping[str, Any], point, geometry) -> dict:
    """Position X / Y / Z that put the Sun / Moon under ``point``, through the preview's own camera.

    The body stands at infinity: its position names a direction from a fixed viewpoint, and its distance from there
    only how large it looks. So the pointer's ray is the new direction and the distance is kept; where the sliders'
    ranges end first, the nearest distance inside them is taken and Size keeps the body as large as it was."""
    from rendering.gl_programs.neon_celestial import (
        CELESTIAL_REFERENCE, basin_body_authored, basin_body_position,
    )
    view = terrain_view(frame, geometry)
    fx, fy, fw, fh = view.field
    direction = view.ray(min(1.0, max(0.0, (float(point[0]) - fx) / fw)),
                         min(1.0, max(0.0, (float(point[1]) - fy) / fh)))
    orbit = _body_orbit(frame, values)
    distance = max(0.5, math.dist(basin_body_position(*(values[key] for key in BODY_AXES), *orbit),
                                  CELESTIAL_REFERENCE))
    spec = require_mode_settings(MODE)
    ranges = [(spec.control(key).low, spec.control(key).high) for key in BODY_AXES]
    # The ray in authored coordinates is a straight line too: start + step * distance.
    start = basin_body_authored(CELESTIAL_REFERENCE, *orbit)
    ahead = basin_body_authored(tuple(c + d for c, d in zip(CELESTIAL_REFERENCE, direction)), *orbit)
    steps = [b - a for a, b in zip(start, ahead)]
    near, far = 0.5, math.inf
    for at, step, (low, high) in zip(start, steps, ranges):
        if abs(step) > 1e-9:
            ends = sorted(((low - at) / step, (high - at) / step))
            near, far = max(near, ends[0]), min(far, ends[1])
    reach = min(far, max(near, distance)) if near <= far else distance
    out = {key: min(high, max(low, at + step * reach))
           for key, at, step, (low, high) in zip(BODY_AXES, start, steps, ranges)}
    # Size is always said, its own value where the distance is kept: a drag past the ranges and back leaves none behind.
    size = spec.control(BODY_SIZE)
    out[BODY_SIZE] = (float(values[BODY_SIZE]) if abs(reach - distance) <= 1e-6 else
                      min(size.high, max(size.low, float(values[BODY_SIZE]) * reach / distance)))
    return out


def _max_grid() -> int:
    from rendering.gl_programs.heightfield import HEIGHTFIELD_MAX_SIZE
    return int(HEIGHTFIELD_MAX_SIZE)


# ------------------------------------------------------------------------------- evaluator
class NeonLakeStudioEvaluator(EngineAnswerEvaluator):
    """Neon Lake's production step and capture, run in process from recorded engine answers
    (``engine_answers.EngineAnswerEvaluator``)."""

    def __init__(self, loader: Callable | None = None) -> None:
        super().__init__(NEON_LAKE, loader)

    def measurements(self) -> dict[str, dict[str, float]]:
        """The shared Level / Peak, plus the waves (the newest wave's decaying strength, as the renderer's beat pulse
        reads the onset ring) and the land (the strongest Terrain Reaction lane drive) of the frame on screen."""
        out = super().measurements()
        frame = self._last
        if frame is not None:
            state = frame.mode_state
            out["signals"]["Waves"] = max((min(1.0, float(s)) * math.exp(-float(age) * 2.8)
                                           for age, _x, _z, s in state.events if age >= 0.0), default=0.0)
            out["signals"]["Land"] = max((float(v) for v in state.terrain_bands), default=0.0)
        return out


# --------------------------------------------------------------------------------- adapter
class NeonLakeStudioAdapter(StudioModeAdapter):
    mode_id = MODE
    title = studio_title(MODE)

    def __init__(self) -> None:
        self._schema: StudioSchema | None = None

    def capabilities(self) -> StudioCapabilities:
        return StudioCapabilities(
            viewport=True, camera=True, handles=True, objects=False, brush=True, handle_workspace="celestial",
            handle_help=("Sun / Moon (Sky & Light)", "Drag the Sun or Moon itself to place it; its position sliders "
                                                     "follow"))

    def scene_handles(self, frame, values, object_id, size, extent, style):
        return body_handles(frame, values, (size, extent, style))

    def place_handle(self, frame, values, handle_id, point, geometry):
        return place_body(frame, values, point, geometry) if handle_id == BODY else {}

    def brush_target(self):
        """The terrain brush: paints the authored heightfield on the preview's drawn ground."""
        return brush_target()

    def schema(self) -> StudioSchema:
        if self._schema is None:
            self._schema = build_schema()
        return self._schema

    def scene_objects(self, values: Mapping[str, Any]):
        return ()

    def structure_edit(self, action_id: str, values: Mapping[str, Any]):
        return structure_edit(action_id, values)

    def create_evaluator(self) -> NeonLakeStudioEvaluator:
        return NeonLakeStudioEvaluator()

    def navigation(self):
        return framed.camera_navigation(MODE, PREFIX)

    def framings(self, card_extent, card_style=None):
        return framed.card_framings(card_extent, card_style)

    def default_framing(self) -> str:
        return "fill"           # the live card's world and scale, filling the viewport; Live Card is exact

    def default_fixture(self, evaluator) -> str | None:
        return "mid"

    def recorded_clips(self) -> tuple[StudioFixture, ...]:
        """The Studios' shared recorded music (the shipped clips first, then a checkout's recordings)."""
        from ui.studio.waveform_adapter import recordings_directory
        from ui.studio.waveform_recorded_inputs import studio_clips
        return studio_clips(recordings_directory())

    def start_clip_load(self, clip: StudioFixture, values: Mapping[str, Any], finished):
        """Analyse ``clip`` under ``values``' engine-owned settings out of process (cached per engine values)."""
        return engine_answers.start_clip_load(NEON_LAKE, clip, values, finished)


__all__ = [
    "NEON_LAKE", "NeonLakeStudioAdapter", "NeonLakeStudioEvaluator", "SHAPE", "SHAPER", "TERRAIN", "admit_shaper",
    "admit_terrain", "body_handles", "brush_target", "build_schema", "camera_position_bounds", "pick_terrain", "place_body", "terrain_footprint",
    "terrain_view", "engine_key", "engine_values", "owned_keys",
    "shaper_profile", "structure_edit",
]
