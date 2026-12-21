"""The standard physical camera for framed 3D Visualizer modes (operator 2026-10-24).

Extruded Bubble's camera is the standard; every framed 3D mode declares a ``FramedCameraSpec`` (its pivot, orbit
distance, pitch/yaw mapping, admitted eye box and optional floor/ceiling) through its descriptor's
``framed_camera`` and shares everything else: orbit axes, the orbit/pan/dolly baseline, the editable eye offset,
bounds, flight, reset and the GLSL projection (``rendering.gl_programs.scene3d``).

The world stays fixed. Orbit turns the eye around the pivot; Scene Scale dollies it toward the pivot without
changing the focal angle; Scene Pan translates the eye in the image plane; Camera Position is an extra
translation, normalized by the spec's ``offset_scale``. Bounds act on the actual eye, never on a slider, so a
view may approach a flat horizon while the eye itself never enters the scene's solid geometry.

Pure and Qt-free: admission, flight on the capture clock, Settings editors and renderers all call it.
"""
from __future__ import annotations

import functools
import importlib
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

Vec3 = tuple[float, float, float]
Floor = Callable[[float, float], float]
CAMERA_SUFFIXES = ('turn', 'tilt', 'scene_scale', 'scene_pan_x', 'scene_pan_y', 'camera_fov', 'camera_position')
# The standard (Extruded Bubble's) lens range; a spec may declare its own. 20 degrees is the long-lens end
# (operator 2026-11-08: narrower, more telephoto, less perspective).
FOV_RANGE = (20.0, 62.0)
# The widest horizontal view any framed card shows (operator 2026-11-08). The lens keeps the vertical field of view;
# a card whose aspect (and edge-resize aperture) would push the horizontal view wider has its vertical view reduced
# until the horizontal view is exactly this, so edge content is never stretched into ellipses. Below it, nothing changes.
FRAMED_MAX_HORIZONTAL_FOV_DEG = 90.0
MAX_TAN_X = math.tan(math.radians(FRAMED_MAX_HORIZONTAL_FOV_DEG) / 2.0)


@dataclass(frozen=True, slots=True)
class GroundedOrbitSpec:
    """Focus-preserving orbit at one authored fixed world height, all the way round.

    Radius bounds apply on the ground plane; how far the turn may go is its setting's own range.
    Tilt moves the focus vertically through the body, never the physical eye.
    """
    radius_range: tuple[float, float]
    eye_height: float
    focus_height_span: float = 1.0
    minimum_downward_pitch_degrees: float | None = None


@dataclass(frozen=True, slots=True)
class FramedCameraSpec:
    prefix: str                     # the mode's settings prefix, e.g. 'extruded_bubble_'
    pivot: Vec3                     # orbit pivot in world units
    orbit_distance: float           # eye distance at Scene Scale 1
    pitch_base_degrees: float       # pitch at tilt 0; positive pitch puts the eye below the pivot, looking up
    pitch_span_degrees: float       # pitch change per unit of tilt
    yaw_span: float                 # radians of yaw per unit of turn
    tilt_range: tuple[float, float]
    eye_center: Vec3                # admitted eye box (the clearance is kept inside it)
    eye_half: Vec3
    clearance: float
    offset_scale: Vec3              # Camera Position units per world unit, per axis
    travel_speed: float             # keyboard flight, world units per second
    fov_range: tuple[float, float] = FOV_RANGE
    surface_ceiling: float | None = None   # orbit/pan baseline ceiling while the mode's surface bound applies
    # Optional mode hooks, as "module:function" (lazy, so the spec stays importable from Qt-free code):
    # surface_bound(values) -> bool, floor(values) -> Floor | None, context_suffixes extra settings they read.
    surface_bound_hook: str = ''
    floor_hook: str = ''
    context_suffixes: tuple[str, ...] = ()
    # Optional "module:function"(get) -> {role: six normalized coords}: faint scene guides for the Settings editor.
    editor_references_hook: str = ''
    grounded_orbit: GroundedOrbitSpec | None = None

    def key(self, suffix: str) -> str:
        return self.prefix + suffix

    @property
    def input_keys(self) -> tuple[str, ...]:
        return tuple(self.prefix + s for s in (*CAMERA_SUFFIXES, *self.context_suffixes))

    def surface_bound(self, values: Mapping[str, object]) -> bool:
        return bool(_hook(self.surface_bound_hook)(values)) if self.surface_bound_hook else False

    def floor(self, values: Mapping[str, object]) -> Floor | None:
        return _hook(self.floor_hook)(values) if self.floor_hook else None


def _hook(path: str):
    module, _, name = path.partition(':')
    return getattr(importlib.import_module(module), name)


@functools.lru_cache(maxsize=None)
def spec_for_mode(mode_id: str) -> FramedCameraSpec | None:
    """The mode's declared framed camera, or None when it has none (descriptors are static)."""
    from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
    try:
        path = get_visualizer_mode_descriptor(mode_id).framed_camera
    except (KeyError, ValueError):
        return None
    return _hook(path) if path else None


@functools.lru_cache(maxsize=1)
def FRAMED_CAMERA_SPECS() -> tuple[FramedCameraSpec, ...]:
    """Every registered mode's framed camera."""
    from core.settings.visualizer_mode_registry import iter_all_visualizer_mode_descriptors
    return tuple(_hook(d.framed_camera) for d in iter_all_visualizer_mode_descriptors() if d.framed_camera)


LENS_SUFFIXES = ('camera_fov', 'camera_position')


def home_view(mode_id: str, preset_index: int, *, custom: Mapping[str, object] | None = None) -> dict[str, object]:
    """The ONE camera home of a mode's preset slot: what Reset Camera returns to and what selecting the preset seeds.

    A curated preset's home is the record its save wrote (Studio Save To Preset, Save Preset As): the pose from its
    ``starting_view`` and, for a framed camera, the lens (``camera_fov``) and eye offset (``camera_position``) from
    the same preset's authored settings, canonical where the preset leaves one out. A missing slot and a preset
    without a starting view use the canonical home. Custom's is the camera last saved for it in Settings or the Studio
    (``custom``: its cache entry, or ``custom_slot_camera``'s part of it), with Custom's own lens; canonical until one
    is saved. Read-only: no preset or Custom snapshot is touched.
    Before this owner Reset took the pose from the preset and the lens from the canonical defaults, so a saved
    camera came back somewhere else (operator, 22 Nov)."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.visualizer_presets import custom_slot_home, get_custom_preset_index, get_presets
    from core.settings.visualizer_view_orbit import get_visualizer_view_pose_keys, starting_camera_pose
    home: dict[str, object] = dict(starting_camera_pose(mode_id, preset_index))
    is_custom = preset_index == get_custom_preset_index(mode_id)
    saved = custom_slot_home(mode_id, custom) if is_custom else None
    if saved is not None:
        home.update({key: saved[key] for key in get_visualizer_view_pose_keys(mode_id)})
    spec = spec_for_mode(mode_id)
    if spec is None:
        return home
    presets = get_presets(mode_id)
    curated = 0 <= preset_index < len(presets) and not is_custom
    authored = presets[preset_index].settings if curated else {**(custom or {}), **(saved or {})} if is_custom else {}
    has_view = saved is not None or curated and presets[preset_index].starting_view is not None
    for suffix in LENS_SUFFIXES:
        key = spec.key(suffix)
        # The eye offset is relative to the pose, so it belongs to the saved view: a preset saved without its
        # camera view ("Include current camera view" off) has the canonical pose AND offset; its lens stays.
        value = authored.get(key) if suffix == 'camera_fov' or has_view else None
        if value is None:
            value = require_canonical_default('widgets.spotify_visualizer.' + key)
        home[key] = float(value) if suffix == 'camera_fov' else [float(v) for v in value]
    return home


def custom_slot_camera(mode_id: str, read: Callable[[str], object]) -> dict[str, object]:
    """What ``home_view`` needs of the Custom slot while Custom is the running preset, read key by key
    (``SettingsManager.get``: the slot's cache entry holds the whole artwork): its saved camera and its own lens."""
    from core.settings.visualizer_presets import CUSTOM_HOME_KEY, VISUALIZER_CUSTOM_STORAGE_KEY
    slot = {CUSTOM_HOME_KEY: read(f'{VISUALIZER_CUSTOM_STORAGE_KEY}.{mode_id}.{CUSTOM_HOME_KEY}')}
    spec = spec_for_mode(mode_id)
    if spec is not None:
        key = spec.key('camera_fov')
        slot[key] = read('widgets.spotify_visualizer.' + key)
    return {key: value for key, value in slot.items() if value is not None}


def pitch_radians(spec: FramedCameraSpec, tilt: float) -> float:
    low, high = spec.tilt_range
    return math.radians(spec.pitch_base_degrees + spec.pitch_span_degrees * max(low, min(high, float(tilt))))


def camera_axes(spec: FramedCameraSpec, turn: float, tilt: float, *, eye=None) -> tuple[float, ...]:
    """(right, up, back) world axes, column order; the eye looks along -back."""
    if spec.grounded_orbit is not None:
        if eye is None:eye=grounded_orbit_eye(spec,spec.orbit_distance,turn)
        target=(spec.pivot[0],grounded_focus_height(spec,tilt,eye),spec.pivot[2])
        back=tuple(float(a-b) for a,b in zip(eye,target))
        length=math.hypot(*back);back=tuple(v/length for v in back)
        radial=math.hypot(back[0],back[2]);right=(back[2]/radial,0.,-back[0]/radial)
        up=(back[1]*right[2],back[2]*right[0]-back[0]*right[2],-back[1]*right[0])
        return (*right,*up,*back)
    pitch = pitch_radians(spec, tilt)
    yaw = spec.yaw_span * float(turn)
    cp, sp, cy, sy = math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
    right = (cy, 0.0, -sy)
    back = (sy * cp, -sp, cy * cp)
    up = (back[1] * right[2] - back[2] * right[1], back[2] * right[0] - back[0] * right[2],
          back[0] * right[1] - back[1] * right[0])
    return (*right, *up, *back)


def grounded_orbit_eye(spec: FramedCameraSpec, radius: float, turn: float) -> Vec3:
    """Admitted eye of an optional grounded policy, retaining the authored fixed height."""
    low,high=spec.grounded_orbit.radius_range
    radius=max(low,min(high,float(radius)))
    yaw=spec.yaw_span*float(turn)
    return (spec.pivot[0]+radius*math.sin(yaw),spec.grounded_orbit.eye_height,spec.pivot[2]+radius*math.cos(yaw))


def _grounded_focus_bounds(spec: FramedCameraSpec, eye):
    policy=spec.grounded_orbit
    low,high=spec.tilt_range
    bottom=spec.pivot[1]+policy.focus_height_span*low
    top=spec.pivot[1]+policy.focus_height_span*high
    if policy.minimum_downward_pitch_degrees is not None:
        radius=math.hypot(eye[0]-spec.pivot[0],eye[2]-spec.pivot[2])
        top=eye[1]-radius*math.tan(math.radians(policy.minimum_downward_pitch_degrees))
    return bottom,top


def grounded_focus_height(spec: FramedCameraSpec, tilt: float, eye) -> float:
    """Physical body-focus height; an optional near-level endpoint follows the actual admitted radius."""
    low,high=spec.tilt_range
    bottom,top=_grounded_focus_bounds(spec,eye)
    fraction=(max(low,min(high,float(tilt)))-low)/(high-low)
    return bottom+(top-bottom)*fraction


def grounded_tilt_from_focus_height(spec: FramedCameraSpec, focus_height: float, eye) -> float:
    """Inverse of the very same body-focus mapping for the existing Settings aim editor."""
    low,high=spec.tilt_range
    bottom,top=_grounded_focus_bounds(spec,eye)
    return max(low,min(high,low+(float(focus_height)-bottom)/(top-bottom)*(high-low)))


def tan_half_fov(fov_y_degrees: float, fov_range: tuple[float, float] = FOV_RANGE) -> float:
    return math.tan(math.radians(max(fov_range[0], min(fov_range[1], float(fov_y_degrees)))) / 2.0)


def camera_baseline(spec: FramedCameraSpec, turn: float, tilt: float, scale: float = 1., pan_x: float = 0.,
                    pan_y: float = 0., fov_y_degrees: float = 45., ceiling: float | None = None, *, axes=None):
    """Orbit/pan reference before the independent position offset; never a second eye.

    Pan is pose, not projection: its world length is calibrated on the authored lens, never on a card's projected
    (aperture- or horizontal-cap-limited) view, so the eye stays independent of the card it is drawn on."""
    if spec.grounded_orbit is not None:
        base=grounded_orbit_eye(spec,spec.orbit_distance/max(float(scale),1e-3),turn)
        basis=camera_axes(spec,turn,tilt,eye=base)
        distance=math.hypot(base[0]-spec.pivot[0],base[2]-spec.pivot[2])
        # The eye keeps its height here, so a vertical pan is the mode's to draw (Waveform's Frame Shift).
        dx=-2.*distance*tan_half_fov(fov_y_degrees,spec.fov_range)*float(pan_x)
        return tuple(base[i]+dx*basis[i] for i in range(3))
    axes = camera_axes(spec, turn, tilt) if axes is None else axes
    right, up, back = axes[:3], axes[3:6], axes[6:9]
    pivot = spec.pivot
    distance = spec.orbit_distance / max(float(scale), 1e-3)
    if ceiling is not None and back[1] > 1e-9:
        distance = min(distance, max(1., (ceiling - pivot[1]) / back[1]))
    tan_y = tan_half_fov(fov_y_degrees, spec.fov_range)
    dx, dy = -2. * distance * tan_y * float(pan_x), 2. * distance * tan_y * float(pan_y)
    y = pivot[1] + distance * back[1] + dx * right[1] + dy * up[1]
    if ceiling is not None and y > ceiling and up[1] > 1e-9:
        dy -= (y - ceiling) / up[1]
    return tuple(pivot[i] + distance * back[i] + dx * right[i] + dy * up[i] for i in range(3))


def bound_eye(spec: FramedCameraSpec, eye, floor: Floor | None = None) -> Vec3:
    """The eye inside the admitted box (clearance kept) and, with a floor, at least ``clearance`` above it."""
    x, y, z = (max(c - h + spec.clearance, min(c + h - spec.clearance, float(p)))
               for p, c, h in zip(eye, spec.eye_center, spec.eye_half))
    if floor is not None:
        y = min(spec.eye_center[1] + spec.eye_half[1] - spec.clearance, max(y, floor(x, z) + spec.clearance))
    if spec.grounded_orbit is not None:
        dx,dz=x-spec.pivot[0],z-spec.pivot[2]
        yaw=math.atan2(dx,dz)
        return grounded_orbit_eye(spec,math.hypot(dx,dz),yaw/spec.yaw_span)
    return x, y, z


def resolve_camera_position(spec: FramedCameraSpec, turn: float, tilt: float, scale: float = 1.,
                            pan_x: float = 0., pan_y: float = 0., fov_y_degrees: float = 45.,
                            position_offset=(0., 0., 0.), ceiling: float | None = None,
                            floor: Floor | None = None, *, axes=None):
    """The bounded world eye AND its effective normalized offset."""
    base = camera_baseline(spec, turn, tilt, scale, pan_x, pan_y, fov_y_degrees, ceiling, axes=axes)
    scale_xyz = spec.offset_scale
    requested = tuple(base[i] + float(position_offset[i]) * scale_xyz[i] for i in range(3))
    eye = bound_eye(spec, requested, floor)
    # Preserve exact legal input values, avoiding repeated normalize/round-trip churn.
    offset = (tuple(position_offset) if eye == requested
              else tuple((eye[i] - base[i]) / scale_xyz[i] for i in range(3)))
    return eye, offset


def ceiling_for(spec: FramedCameraSpec, values: Mapping[str, object]) -> float | None:
    return spec.surface_ceiling if spec.surface_ceiling is not None and spec.surface_bound(values) else None


def resolve_from_values(spec: FramedCameraSpec, values: Mapping[str, object], *, axes=None):
    """(eye, offset) from the mode's complete camera settings."""
    def get(name):
        return values[spec.key(name)]
    return resolve_camera_position(spec, get('turn'), get('tilt'), get('scene_scale'), get('scene_pan_x'),
                                   get('scene_pan_y'), get('camera_fov'), get('camera_position'),
                                   ceiling_for(spec, values), spec.floor(values), axes=axes)


def admit_camera_parameters(spec: FramedCameraSpec, values: Mapping[str, object]) -> Vec3:
    """Joint admission of the Camera Position offset; the caller supplies the complete camera settings."""
    return resolve_from_values(spec, values)[1]


def held_flight_rates(held, shifted: bool) -> tuple[float, float, float, float]:
    """(turn, tilt, strafe, travel) of the held keys, named "w" "a" "s" "d" "q" "e": the saver's and the Studio's one
    rule. W/A/S/D fly and with Shift look round; Q and E always turn, Q left and E right."""
    def axis(up, down):
        return float((up in held) - (down in held))
    if shifted:
        return axis("q", "e") + axis("a", "d"), axis("w", "s"), 0., 0.
    return axis("q", "e"), 0., axis("d", "a"), axis("w", "s")


def resolve_camera_frame(spec: FramedCameraSpec, values: Mapping[str, object]):
    """One admitted physical eye/basis for renderers and other camera consumers."""
    turn,tilt=values[spec.key('turn')],values[spec.key('tilt')]
    if spec.grounded_orbit is None:
        axes=camera_axes(spec,turn,tilt)
        eye,offset=resolve_from_values(spec,values,axes=axes)
    else:
        eye,offset=resolve_from_values(spec,values)
        axes=camera_axes(spec,turn,tilt,eye=eye)
    return axes,eye,offset


def viewport_tangents(fov_y_degrees: float, aspect: float, aperture_scale: float = 1.,
                      fov_range: tuple[float, float] = FOV_RANGE) -> tuple[float, float]:
    """Centred aperture through the authored lens; aspect always matches the real target.

    The one lens every framed consumer projects with (renderers, Studio, edit envelopes, the Expanded Visualizer,
    ``project_point``). The horizontal view is capped at ``FRAMED_MAX_HORIZONTAL_FOV_DEG``: past it the vertical
    tangent is solved from the capped horizontal one, so the target's pixel aspect still holds exactly."""
    if not math.isfinite(aspect) or aspect <= 0 or not math.isfinite(aperture_scale) or aperture_scale <= 0:
        raise ValueError('Framed aperture dimensions must be finite and positive')
    tan_y = tan_half_fov(fov_y_degrees, fov_range) * aperture_scale
    tan_x = tan_y * aspect
    if tan_x > MAX_TAN_X:
        return MAX_TAN_X, MAX_TAN_X / aspect
    return tan_x, tan_y


def effective_aperture_scale(fov_y_degrees: float, aspect: float, aperture_scale: float = 1.,
                             fov_range: tuple[float, float] = FOV_RANGE) -> float:
    """The aperture the projected lens really has: ``aperture_scale`` itself below the horizontal cap, and the capped
    vertical tangent over the authored one above it. Pixel-scale consumers (EB's near-field blur reference height)
    divide by this so they follow the very lens ``viewport_tangents`` projects with."""
    tan_x, tan_y = viewport_tangents(fov_y_degrees, aspect, aperture_scale, fov_range)
    if tan_x < MAX_TAN_X:
        return float(aperture_scale)
    return tan_y / tan_half_fov(fov_y_degrees, fov_range)


def perspective_matrix(tan: tuple[float, float], near: float, far: float):
    """Projection from the very same aperture used by ray, optical and landmark consumers."""
    return (1. / tan[0], 0., 0., 0., 0., 1. / tan[1], 0., 0., 0., 0.,
            (far + near) / (near - far), -1., 0., 0., 2. * far * near / (near - far), 0.)


def view_matrices(spec: FramedCameraSpec, turn: float, tilt: float, aspect: float, fov_y_degrees: float,
                  near: float, far: float, *, aperture_scale: float = 1.):
    """(view_to_world, world_to_view) column-major mat3s, (tan x, tan y), and the GL mat4 projection."""
    view_to_world = camera_axes(spec, turn, tilt)
    right, up, back = view_to_world[:3], view_to_world[3:6], view_to_world[6:9]
    world_to_view = (right[0], up[0], back[0], right[1], up[1], back[1], right[2], up[2], back[2])
    tan = viewport_tangents(fov_y_degrees, aspect, aperture_scale, spec.fov_range)
    return view_to_world, world_to_view, tan, perspective_matrix(tan, near, far)


def project_point(spec: FramedCameraSpec, point, eye, turn: float, tilt: float, aspect: float,
                  fov_y_degrees: float, *, axes=None, aperture_scale: float = 1.) -> tuple[float, float, float] | None:
    """Normalized device x, y (y up) and view depth of a world point; None behind the eye."""
    axes = camera_axes(spec, turn, tilt,eye=eye) if axes is None else axes
    right, up, back = axes[:3], axes[3:6], axes[6:9]
    rel = tuple(p - e for p, e in zip(point, eye))
    depth = -sum(a * b for a, b in zip(rel, back))
    if depth <= 1e-6:
        return None
    tan_x, tan_y = viewport_tangents(fov_y_degrees, aspect, aperture_scale, spec.fov_range)
    x = sum(a * b for a, b in zip(rel, right)) / (depth * tan_x)
    y = sum(a * b for a, b in zip(rel, up)) / (depth * tan_y)
    return x, y, depth
