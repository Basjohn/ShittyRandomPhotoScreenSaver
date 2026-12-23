"""Extruded Spectrum: shaders and CPU mirrors (loaded only when the mode renders).

Spectrum's bars, extruded into lit boxes standing on a floor and seen from slightly above.
Bar placement, widths and heights are exactly Spectrum's (``compute_quick_spectrum_layout``
and the same level transfer: ``0.55`` upload, ``pow 1.15``, the height scale, the 0.95
ceiling), so the mode keeps Spectrum's authored response; only the presentation is 3D.

World units are the bar field's height: x across from the bar row's centre, y up from the
floor, z toward the viewer (a bar's front face lies at z = 0 and it extends back by its
depth). The row turns about the vertical axis by ``turn`` (at most ``EXTRUDED_MAX_TURN``
either way), then the camera tilts down by ``tilt`` (at most ``EXTRUDED_MAX_TILT``) about
the floor line and looks from ``EXTRUDED_CAMERA`` away. A uniform fit (``extruded_fit``)
keeps the tallest possible scene inside the bar field for the current settings and shape,
so nothing moves with the music but the bars; with overflow allowed the bars keep
Spectrum's own size and the 3D (tilted tops, the turn, the reflection) may leave the
rectangle.

Bars are instances of the shared unit box reading one std430 record each (level, peak)
from the stream ring, lit by the shared physically based material. Colouring
(``extruded_spectrum_options``): spectral bodies, spectral glowing edges on Spectrum's
bar body (the Organs look) or Spectrum's bar colours; spectral hues may drift on the
frame's authored animation time. Ghost peaks are translucent columns from the bar's top
to its peak, as in Spectrum; the reflection is the row mirrored under the floor, fading to
nothing at the bar field's bottom. The cast shadow (optional) lies flat on the floor behind the
bars as the viewer sees them: each bar's own strip, from its foot straight away, as long as its live height asks.

Edge lines are drawn by the shader along each face's border, sized as if seen head-on. Smooth
Edges measures them in screen pixels (``fwidth`` of the face coordinates) and keeps each at
least 1.2 smoothed pixels wide, so a face seen at an angle keeps a ramped line instead of one
foreshortened below a pixel; head-on nothing changes.

Mirror Faces gives the faces (never the edge lines) a polished
mirror surface reflecting the wallpaper: the displayed photograph, downsampled once per image change
(``widgets/spotify_visualizer/backdrop.py``) into a small mipmapped texture (``BackdropEnvironment``).
A face shows the wallpaper
around it displaced by its reflected ray (taken toward a near virtual eye, so it varies across
the row), sharper with Gloss, so the picture slides across the bars as the view turns.

The view turns a full circle (``turn`` -1..1 is -180..180 degrees and wraps when orbiting) and
tilts from level to straight down (``tilt`` 0..1 is 0..90 degrees).
"""

from __future__ import annotations

import math

from rendering.gl_programs.conventions import SRPSS_CONVENTIONS_FRAGMENT_GLSL
from rendering.gl_programs.portable import portable_program
from rendering.gl_programs.scene3d import (
    SCENE3D_GLSL,
    SCENE3D_ORBIT_GLSL,
    Scene3DStorageLayout,
    scene3d_orbit_eye,
    scene3d_orbit_project,
)

EXTRUDED_MAX_TILT = math.radians(90.0)
EXTRUDED_MAX_TURN = math.radians(180.0)
# Farther than the transitions' camera: a row of bars spans the whole width, and a near
# camera makes the outer bars lean out like a wide-angle lens.
EXTRUDED_CAMERA = 6.0
EXTRUDED_MAX_DEPTH = 0.6          # a bar's depth never exceeds this many bar-field heights
EXTRUDED_CEILING = 0.95           # Spectrum's tallest bar, in bar-field heights
EXTRUDED_REFLECTION_SPACE = 0.22  # floor lift (bar-field heights) a full reflection reserves
#: The cast shadow lies on the floor the bars stand on, square to them: a strip as wide as its bar, from the bar's foot
#: straight away from the viewer (operator, 22 and 23 Dec 2026: "|___", "behind the bars not facing us"; R-125 to R-128: the
#: swept screen-space casts before it read as slabs stuck to the bars). Its length, by Shadow Reach, in heights of what
#: throws it (the operator's word, 23 Dec 2026). From a low view in front even the long one ends below the bars' tops.
EXTRUDED_SHADOW_LENGTHS = {"Nearby": 1.0, "Distant": 1.9}
#: Its edges are sharp at the foot and soften evenly on the way, by this share of the way to either side. Twice as much, and
#: the steps between neighbouring bars melted into one brush at its end.
EXTRUDED_SHADOW_SOFT = 0.016
#: The gap between two bars is dark this many gap widths behind them: no light is so small that it would shine on through.
EXTRUDED_SHADOW_CLOSES = 9.0
#: How much of its strength it loses by the end of the longest one: by the distance alone, so neighbours match.
EXTRUDED_SHADOW_FADE = 0.2
#: A ghost lets most light through: its column, on top of its bar, takes this share of what it hides of the picture.
EXTRUDED_SHADOW_GHOST = 0.6
#: Kept to the card, the row gives up this much of its size at most for its shadow's room; a longer shadow is shortened.
EXTRUDED_SHADOW_ROOM = 0.15
#: The expanded view has stepped back all the way once the shadow stands this share of the bars' height beyond them.
EXTRUDED_SHADOW_BACK = 0.35
# The view tilts about the bars' mid-height, so orbiting circles the middle of the scene (level
# views are unchanged; looking straight down keeps the tops where the bars' middle was).
EXTRUDED_PIVOT = 0.5 * EXTRUDED_CEILING
EXTRUDED_HUE_DRIFT_RATE = 0.15    # hue turns per authored second at full drift
# One record per bar, in draw order (``extruded_draw_order``); ``bar`` is the bar's own index.
EXTRUDED_BARS = Scene3DStorageLayout.of("ExtrudedBars", "ExtrudedBar",
                                        (("level", "float"), ("peak", "float"), ("bar", "float")), array="bars")


def extruded_project(point: tuple[float, float, float], tilt: float,
                     turn: float = 0.0) -> tuple[float, float, float]:
    """CPU mirror of ``extrudedProject``: (screen x, screen y up, view depth) of a world point."""
    pivot = (0.0, EXTRUDED_PIVOT, 0.0)
    return scene3d_orbit_project(point, tilt, turn, camera=EXTRUDED_CAMERA, pivot=pivot, anchor=pivot)


def extruded_shadow_length(length: float, turn: float) -> float:
    """The cast shadow's length in heights of what throws it, for a view turned by ``turn`` (radians): ``length`` behind the
    row (above 0: the world's far side) as seen from the front, on its other side (below 0) as seen from behind. The light
    stands with the viewer; as the view comes to look along the row the shadow draws in to nothing and grows out again."""
    facing = math.cos(turn)
    return length * facing * (1.5 - 0.5 * facing * facing)


def extruded_shadow_corners(left: float, right: float, height: float, depth: float,
                            length: float) -> list[tuple[float, float, float]]:
    """The floor points round the cast shadow of what stands ``height`` high between ``left`` and ``right``, soft edges
    included; ``length``: its length in heights (``extruded_shadow_length``; 0: no shadow, no points)."""
    if length == 0.0:
        return []
    soft = EXTRUDED_SHADOW_SOFT * abs(length) * height
    past = abs(length) * height * (1.0 + EXTRUDED_SHADOW_SOFT)
    return [(x, 0.0, z) for x in (left - soft, right + soft)
            for z in ((-(depth + past), 0.0) if length > 0.0 else (-depth, past))]


def extruded_draw_order(first: float, step: float, count: int, tilt: float, turn: float) -> list[int]:
    """The bars' indices in a painter's order for the translucent passes (ghost columns, the floor
    reflection): farthest from the eye along the row first. The boxes occupy disjoint x intervals,
    so a plane of constant x separates any two; of two bars on the same side of the eye the
    farther draws first, and two on opposite sides cannot cover each other. ``first`` and ``step``
    are the first bar's centre x and the bar step in world units (``uBarGeometry``)."""
    pivot = (0.0, EXTRUDED_PIVOT, 0.0)
    eye_x = scene3d_orbit_eye(tilt, turn, camera=EXTRUDED_CAMERA, pivot=pivot, anchor=pivot)[0]
    return sorted(range(count), key=lambda index: (-abs(first + index * step - eye_x), index))


def extruded_height(level: float, height_scale: float) -> float:
    """CPU mirror of ``extrudedHeight``: an uploaded level (Spectrum's x0.55 already applied)
    in bar-field heights, by Spectrum's own transfer."""
    curved = max(0.0, min(1.0, float(level))) ** 1.15
    return min(EXTRUDED_CEILING, curved * max(1.0, min(1.85, float(height_scale))))


EXTRUDED_FULLSCREEN_GROUND_HEIGHT = 0.3125  # normalized from the field's bottom


def extruded_fullscreen_fit(half_span: float, depth: float, tilt: float, reflection: float,
                            aspect: float, turn: float = 0.0, shadow: float = 0.0) -> tuple[float, float, float]:
    """Centre and enlarge the static maximum scene, including an enabled reflection. As far as the cast shadow (``shadow``
    heights long) stands out beyond the bars, the view steps back to where the picture holds all of it."""
    heights = (-EXTRUDED_CEILING, 0.0, EXTRUDED_CEILING) if reflection > 0 else (0.0, EXTRUDED_CEILING)
    points = [extruded_project((x, y, z), tilt, turn) for x in (-half_span, half_span)
              for y in heights for z in (-depth, 0.0)]
    left, right = min(p[0] for p in points), max(p[0] for p in points)
    bottom, top = min(p[1] for p in points), max(p[1] for p in points)
    scale = (1.2 * 1.3) * min(0.96 * aspect / max(right - left, 1e-6), 0.96 / max(top - bottom, 1e-6))
    if reflection > 0.0:
        ground = extruded_project((0.0, 0.0, 0.0), tilt, turn)
        floor = EXTRUDED_FULLSCREEN_GROUND_HEIGHT - ground[1] * scale
    else:
        floor = 0.5 - 0.5 * (top + bottom) * scale
    across = -0.5 * (left + right) * scale
    cast = [extruded_project(point, tilt, turn)
            for point in extruded_shadow_corners(-half_span, half_span, EXTRUDED_CEILING, depth, shadow)]
    if cast:
        points = [p for p in points if reflection <= 0.0 or p[1] >= ground[1]] + cast     # its mirror image may leave it
        beyond = (left - min(p[0] for p in points), max(p[0] for p in points) - right, max(p[1] for p in points) - top)
        left, right, high = left - beyond[0], right + beyond[1], top + beyond[2]
        low = min(p[1] for p in points)
        edge = 1.5 * EXTRUDED_SHADOW_SOFT * abs(shadow) * EXTRUDED_CEILING     # its soft edge alone is no reason to
        out = max(0.0, max(beyond) - edge) / max(top - low, 1e-6)
        base = EXTRUDED_FULLSCREEN_GROUND_HEIGHT if reflection > 0.0 else 0.02
        held = min(0.96 * aspect / max(right - left, 1e-6), (0.98 - base) / max(high - low, 1e-6), scale)
        way = min(1.0, out / EXTRUDED_SHADOW_BACK)
        back = way * way * (3.0 - 2.0 * way)
        rests = base - low * held if reflection > 0.0 else 0.5 - 0.5 * (high + low) * held
        scale, floor, across = (a + back * (b - a) for a, b in (
            (scale, held), (floor, rests), (across, -0.5 * (left + right) * held)))
    return scale, floor, across


def extruded_fit(half_span: float, depth: float, tilt: float, reflection: float, aspect: float,
                 turn: float = 0.0, overflow: bool = False, shadow: float = 0.0) -> tuple[float, float]:
    """(scale, floor) mapping projected world units to the bar field: the largest scene the
    settings allow (every bar at the ceiling, its full depth, its reflection, its cast shadow ``shadow``
    heights long) fits inside a field ``aspect`` times wider than tall, centred; ``floor`` is the floor line's height in
    the field (0 at its bottom, 1 at its top). Fixed per settings and shape, never per frame
    of music. With ``overflow`` the bars keep Spectrum's size and the 3D may leave the field."""
    lift = EXTRUDED_REFLECTION_SPACE * max(0.0, min(1.0, reflection))
    if overflow:
        return 1.0, lift
    corners = [extruded_project((x, y, z), tilt, turn) for x in (-half_span, half_span)
               for y in (0.0, EXTRUDED_CEILING) for z in (-depth, 0.0)]
    corners += [extruded_project(point, tilt, turn)
                for point in extruded_shadow_corners(-half_span, half_span, EXTRUDED_CEILING, depth, shadow)]
    half_width = max(abs(p[0]) for p in corners)
    top = max(p[1] for p in corners)
    bottom = min(p[1] for p in corners)
    scale = min(0.5 * aspect / max(half_width, 1e-6), (1.0 - lift) / max(top - bottom, 1e-6), 1.0)
    return scale, lift - bottom * scale


def extruded_shadow_kept(half_span: float, depth: float, tilt: float, reflection: float, aspect: float,
                         turn: float, overflow: bool, shadow: float) -> float:
    """The shadow's length in heights as it is drawn: ``shadow``, or, kept to the card, the most of it the card holds
    while the row keeps its size (``EXTRUDED_SHADOW_ROOM``): from straight above the row is a thin strip and its shadow
    most of the picture."""
    if overflow or shadow == 0.0:
        return shadow
    view = (half_span, depth, tilt, reflection, aspect, turn, False)
    least = (1.0 - EXTRUDED_SHADOW_ROOM) * extruded_fit(*view)[0]
    if extruded_fit(*view, shadow)[0] >= least:
        return shadow
    low, high = 0.0, shadow
    for _ in range(12):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if extruded_fit(*view, middle)[0] >= least else (low, middle)
    return low


def extruded_reach(field, centre: float, half_span: float, depth: float, tilt: float, turn: float,
                   fit: tuple[float, float], reflection: float,
                   shadow: float = 0.0) -> tuple[float, float, float, float]:
    """The item-local (left, top, right, bottom) extent of everything the bars can draw for this
    view: every bar at the ceiling over its full depth, its floor reflection and its cast shadow
    (``shadow`` heights long). Fixed per view and shape, never per frame of music."""
    scale, floor = fit
    top, height = float(field[1]), float(field[3])
    low = -EXTRUDED_CEILING if reflection > 0.0 else 0.0
    points = [extruded_project((x, y, z), tilt, turn) for x in (-half_span, half_span)
              for y in (low, 1.05 * EXTRUDED_CEILING) for z in (-depth, 0.0)]
    points += [extruded_project(point, tilt, turn)
               for point in extruded_shadow_corners(-half_span, half_span, EXTRUDED_CEILING, depth, shadow)]
    xs = [centre + p[0] * scale * height for p in points]
    ys = [top + height - (floor + p[1] * scale) * height for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def extruded_footprint(field, centre: float, first: float, step: float, half_width: float,
                       depth: float, tilt: float, turn: float, fit: tuple[float, float],
                       levels, peaks, height_scale: float, *, body_visible: bool,
                       ghost_alpha: float, reflection: float, shadow: float = 0.0):
    """Item-local bounds of the admitted boxes in one accepted rendered frame.

    Inputs are the renderer's *uploaded* levels, not logical Spectrum levels.
    Unlike target-allocation ``extruded_reach``, this projects actual bar/peak
    heights and exactly the enabled pass geometry. It runs only on Edit edges.
    """
    scale, floor = fit
    height = float(field[3])
    projected = []

    def include(x, y, z):
        px, py, _ = extruded_project((x, y, z), tilt, turn)
        projected.append((centre + px * scale * height,
                          field[1] + height - (floor + py * scale) * height))

    for index, level in enumerate(levels):
        bar_height = extruded_height(level, height_scale)
        peak_height = extruded_height(peaks[index], height_scale)
        xs = (first + index * step - half_width, first + index * step + half_width)
        zs = (-depth, 0.0)
        if bar_height * height >= 0.5:
            for x in xs:
                for z in zs:
                    if body_visible:
                        include(x, 0.0, z)
                        include(x, bar_height, z)
                    if reflection > 0.0:
                        include(x, 0.0, z)
                        include(x, -bar_height, z)
            casts = max(bar_height, peak_height) if ghost_alpha > 0.0 else bar_height
            for point in extruded_shadow_corners(*xs, casts, depth, shadow):
                include(*point)
        if ghost_alpha > 0.0 and peak_height * height > bar_height * height + 1.0:
            for x in xs:
                for z in zs:
                    include(x, bar_height, z)
                    include(x, peak_height, z)
    if not projected:
        return None
    return (min(p[0] for p in projected), min(p[1] for p in projected),
            max(p[0] for p in projected), max(p[1] for p in projected))


_COMMON_UNIFORMS = """
uniform mat4 uMatrix;
uniform vec4 uField;        // bar field in item coordinates: left, top, width, height
uniform vec2 uCentre;       // bar row centre x and floor's height, item coordinates
uniform vec4 uBarGeometry;  // first bar's centre x, bar step, bar half width, bar depth (world units)
uniform vec2 uFit;          // fit scale, floor height in the field (0 bottom .. 1 top)
uniform vec2 uView;         // tilt, turn (radians)
uniform float uHeightScale;
"""

_PROJECTION_GLSL = SCENE3D_ORBIT_GLSL + f"""
const float EXTRUDED_CEILING = {EXTRUDED_CEILING:.6f};
const float EXTRUDED_CAMERA = {EXTRUDED_CAMERA:.6f};
const float EXTRUDED_SHADOW_SOFT = {EXTRUDED_SHADOW_SOFT:.6f};
const float EXTRUDED_PIVOT = {EXTRUDED_PIVOT:.6f};
// The shared orbit (scene3d.py), the tilt pivoting about the bars' mid-height, which stays put.
vec3 extrudedView(vec3 p, vec2 view) {{ return sceneOrbitView(p, view); }}
vec3 extrudedViewPoint(vec3 p, vec2 view) {{
    vec3 pivot = vec3(0.0, EXTRUDED_PIVOT, 0.0);
    return sceneOrbitPoint(p, view, pivot, pivot);
}}
vec3 extrudedProject(vec3 p, vec2 view) {{
    vec3 pivot = vec3(0.0, EXTRUDED_PIVOT, 0.0);
    return sceneOrbitProject(p, view, pivot, pivot, EXTRUDED_CAMERA);
}}
// Spectrum's level transfer: the uploaded level (already x0.55) to bar-field heights.
float extrudedHeight(float level) {{
    return min(EXTRUDED_CEILING, pow(clamp(level, 0.0, 1.0), 1.15) * clamp(max(1.0, uHeightScale), 1.0, 1.85));
}}
vec4 extrudedClip(vec3 world, out float itemY) {{
    vec3 screen = extrudedProject(world, uView);
    float h = uField.w;
    vec2 item = vec2(uCentre.x + screen.x * uFit.x * h,
                     uField.y + uField.w - (uFit.y + screen.y * uFit.x) * h);
    itemY = item.y;
    vec4 clip = uMatrix * vec4(item, 0.0, 1.0);
    clip.z = clamp(-screen.z / EXTRUDED_CAMERA, -1.0, 1.0) * clip.w;   // nearer than the camera, so inside
    return clip;
}}
"""

EXTRUDED_VERTEX_SOURCE = (
    "#version 460 core\nlayout(location = 0) in vec3 aPosition;\nlayout(location = 1) in vec3 aNormal;\n"
    + _COMMON_UNIFORMS
    + "uniform int uPass;       // 0 opaque bars, 1 ghost columns, 2 reflection, 3 translucent bars, 4 shadow\nuniform int uBarCount;\n"
    + "uniform vec2 uShadow;     // the cast shadow: its length in bar heights (below 0: before the bars), its strength\n"
    + "uniform float uGhostAlpha;\n"
    + "uniform float uHueShift;\n"
    + "flat out vec3 vHue;\nout vec3 vWorld;\nout vec3 vNormal;\nout vec3 vLocal;\nout vec3 vSize;\nout float vItemY;\n"
    + SCENE3D_GLSL + EXTRUDED_BARS.glsl(3) + _PROJECTION_GLSL
    + """
void main() {
    ExtrudedBar bar = bars[gl_InstanceID];        // records come in draw order (extruded_draw_order)
    int index = int(bar.bar + 0.5);
    float height = extrudedHeight(bar.level);
    float peak = extrudedHeight(bar.peak);
    float bottom = 0.0, top = height;
    if (uPass == 1) {
        // Spectrum's ghost: the column between the bar's top and its falling peak.
        if (peak * uField.w <= height * uField.w + 1.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
        bottom = height; top = peak;
    } else if (height * uField.w < 0.5) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);    // a silent bar draws nothing, as in Spectrum
        return;
    }
    vec3 local = aPosition + 0.5;                 // 0..1 across, up and back to front
    vec3 world = vec3(uBarGeometry.x + float(index) * uBarGeometry.y + (local.x - 0.5) * 2.0 * uBarGeometry.z,
                      mix(bottom, top, local.y), (local.z - 1.0) * uBarGeometry.w);
    vec3 normal = aNormal;
    if (uPass == 2) {                             // the reflection: mirrored under the floor
        world.y = -world.y;
        normal.y = -normal.y;
    }
    if (uPass == 4) {
        // The cast shadow: this bar's strip of the floor, from its foot straight away from the viewer, as long as the bar
        // and the ghost on it stand high now. One face of the box is the strip.
        if (aNormal.y < 0.5) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
        float casts = uGhostAlpha > 0.0 ? max(peak, height) : height, stretch = max(abs(uShadow.x), 1e-4);
        float reach = casts * stretch, gap = max(0.5 * uBarGeometry.y - uBarGeometry.z, 0.0);     // half of one
        float away = local.z * (uBarGeometry.w + reach * (1.0 + EXTRUDED_SHADOW_SOFT));     // from its near foot
        float aside = (local.x - 0.5) * 2.0
                    * (uBarGeometry.z + gap + EXTRUDED_SHADOW_SOFT * reach + 2.0 / (uField.w * uFit.x));
        world = vec3(uBarGeometry.x + float(index) * uBarGeometry.y + aside, 0.0,
                     uShadow.x < 0.0 ? away - uBarGeometry.w : -away);
        vWorld = vec3(aside, away - uBarGeometry.w, reach);         // beside the bar's middle, past its far foot
        vSize = vec3(uBarGeometry.z, height * stretch, 0.0);
        vNormal = vec3(0.0, 1.0, 0.0);
        vLocal = local;
        vHue = vec3(index > 0 ? gap : 0.0, index < uBarCount - 1 ? gap : 0.0, 2.0 * gap);     // where a neighbour stands
        gl_Position = extrudedClip(world, vItemY);
        // The strip runs far into the picture: its place on the floor has to follow the perspective.
        gl_Position *= 1.0 - extrudedViewPoint(world, uView).z / EXTRUDED_CAMERA;
        return;
    }
    vWorld = extrudedViewPoint(world, uView);     // lit in the frame the camera sees
    vNormal = extrudedView(normal, uView);
    vLocal = local;
    vSize = vec3(2.0 * uBarGeometry.z, top - bottom, uBarGeometry.w) * uField.w * uFit.x;   // box size in pixels
    // Spectral hues: red at the bass end through to violet at the treble end, drifting.
    float hue = fract(0.8 * float(index) / max(1.0, float(uBarCount - 1)) + uHueShift);
    vHue = mix(vec3(1.0), clamp(abs(mod(hue * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0), 0.85);
    gl_Position = extrudedClip(world, vItemY);
    if (uPass == 1 || uPass == 2 || uPass == 3) {
        // Translucent passes keep only the faces turned toward the eye (at the view frame's
        // (0, 0, camera)), so a box never blends over itself; in painter's order that is exact.
        // (A plane faces the eye at all its points or none, so per-vertex agrees across a face.)
        if (dot(vNormal, vec3(0.0, 0.0, EXTRUDED_CAMERA) - vWorld) <= 0.0) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    }
}
"""
)

EXTRUDED_FRAGMENT_SOURCE = (
    "#version 460 core\nflat in vec3 vHue;\nin vec3 vWorld;\nin vec3 vNormal;\nin vec3 vLocal;\nin vec3 vSize;\n"
    "in float vItemY;\nout vec4 FragColor;\n"
    "uniform vec4 uFill;\nuniform vec4 uBorder;\nuniform float uGloss;\nuniform float uEdgePx;\n"
    "uniform int uPass;\nuniform float uGhostAlpha;\nuniform int uRainbowGhost;\nuniform float uReflection;\nuniform int uColouring;\n"
    "uniform vec2 uFloorSpan;   // item y of the floor line and of the bar field's bottom\n"
    "uniform float uSmooth;     // 1: edge lines measured in screen pixels (anti-aliased at any angle)\n"
    "uniform float uMirror;     // polished, reflective faces (never the edge lines)\n"
    "uniform sampler2D uBackdrop;   // what Quick drew under the Visualizer, mipmapped\n"
    "uniform vec4 uBackdropMap;     // (fragPixel(uTargetSize) + xy) / zw is the backdrop's uv\n"
    "uniform vec2 uTargetSize;      // the scene target's pixels (fragPixel's target, N1.4)\n"
    "uniform sampler2D uBackdropPrevious; // the wallpaper before a change, faded out by uBackdropBlend\n"
    "uniform float uBackdropBlend;\n"
    "uniform vec2 uShadow;      // the cast shadow: its length in bar heights (its sign: the side), its strength\n"
    f"const float EXTRUDED_SHADOW_SOFT = {EXTRUDED_SHADOW_SOFT:.6f}, EXTRUDED_SHADOW_CLOSES = {EXTRUDED_SHADOW_CLOSES:.6f};\n"
    f"const float EXTRUDED_CEILING = {EXTRUDED_CEILING:.6f};\n"
    f"const float EXTRUDED_SHADOW_FADE = {EXTRUDED_SHADOW_FADE:.6f}, EXTRUDED_SHADOW_GHOST = {EXTRUDED_SHADOW_GHOST:.6f};\n"
    + SCENE3D_GLSL + SCENE3D_ORBIT_GLSL + SRPSS_CONVENTIONS_FRAGMENT_GLSL
    + """
void main() {
    if (uPass == 4) {
        // How much of the light the bar takes from this point of the floor: sharp at the foot, softer with the way from
        // it. A little behind the bars two neighbours' shadows meet in the middle of the gap between them, and their soft
        // edges there add up to one whole: even dark, and only a missing or a low bar leaves a hole.
        float behind = max(vWorld.y, 0.0), reach = max(vWorld.z, 1e-5);
        float soft = max(EXTRUDED_SHADOW_SOFT * min(behind, reach), 0.5 * fwidth(vWorld.x));
        float meets = smoothstep(0.0, max(EXTRUDED_SHADOW_CLOSES * vHue.z, 1e-5), behind);
        float beside = smoothstep(-soft, soft, vWorld.x + vSize.x + vHue.x * meets)
                     - smoothstep(-soft, soft, vWorld.x - vSize.x - vHue.y * meets);
        float tip = max(EXTRUDED_SHADOW_SOFT * reach, 0.5 * fwidth(vWorld.y));
        float along = 1.0 - smoothstep(reach - tip, reach + tip, behind);
        // Past the bar's own height only its ghost stands in the light, and that is see-through.
        float past = max(EXTRUDED_SHADOW_SOFT * vSize.y, 0.5 * fwidth(vWorld.y));
        if (reach > vSize.y) along *= mix(1.0, EXTRUDED_SHADOW_GHOST * uGhostAlpha, smoothstep(vSize.y - past, vSize.y + past, behind));
        float shade = beside * along * (1.0 - EXTRUDED_SHADOW_FADE * min(behind / max(abs(uShadow.x) * EXTRUDED_CEILING, 1e-4), 1.0));
        FragColor = vec4(0.0, 0.0, 0.0, clamp(uShadow.y * shade, 0.0, 1.0));
        return;
    }
    vec3 n = normalize(vNormal);
    // Distance to the nearest edge of this face, per face axis. The face is the box axis whose
    // local coordinate sits at 0 or 1 (the normal is in the turned, tilted frame). Off, lines are
    // sized in pixels of the face seen head-on, so foreshortening thins them below a pixel. Smooth
    // Edges measures in screen pixels: each line keeps its head-on width (converted to screen
    // pixels along that axis) but never narrower than SMOOTH_MIN_PX, so head-on nothing changes and
    // at an angle a line stays a smooth ramp instead of breaking up.
    const float SMOOTH_MIN_PX = 1.2;
    vec3 perPixel = max(fwidth(vLocal), vec3(1e-6));
    vec3 lo = min(vLocal, 1.0 - vLocal);
    vec3 onFace = step(lo, vec3(1e-3));
    float width = (uColouring == 1 ? 1.6 : 1.0) * uEdgePx;
    vec3 px = lo * vSize;
    vec3 widths = vec3(width);
    if (uSmooth > 0.5) {
        px = lo / perPixel;
        widths = max(width / max(vSize * perPixel, vec3(1e-6)), vec3(SMOOTH_MIN_PX));
    }
    vec2 edge = onFace.x > 0.5 ? px.zy : (onFace.y > 0.5 ? px.xz : px.xy);
    vec2 edgeWidth = onFace.x > 0.5 ? widths.zy : (onFace.y > 0.5 ? widths.xz : widths.xy);
    float rim = sceneLineCoverage(edge, edgeWidth);
    // 0 spectral bodies with Spectrum's border edges; 1 Spectrum's body with glowing spectral
    // edges; 2 Spectrum's fill and border.
    vec3 body = (uPass == 1 && uRainbowGhost == 1) || uColouring == 0 ? vHue : uFill.rgb;
    vec3 trim = (uPass == 1 && uRainbowGhost == 1) || uColouring == 1 ? vHue : uBorder.rgb;
    float trimAlpha = uColouring == 1 ? 1.0 : uBorder.a;
    float edgeAlpha = rim * trimAlpha;
    float surfaceAlpha = uFill.a + (1.0 - uFill.a) * edgeAlpha;
    float trimMix = surfaceAlpha > 0.0 ? edgeAlpha / surfaceAlpha : 0.0;
    SceneMaterial bar = SceneMaterial(mix(body, trim, trimMix), mix(0.75, 0.18, uGloss), 0.0, 0.5,
                                      uColouring == 1 ? trim * rim * 0.8 : vec3(0.0));
    vec3 lit = sceneMaterialLit(bar, n, vWorld, vec3(2.3), vec3(0.45));
    if (uMirror > 0.0) {
        // Polished faces reflecting the wallpaper around them: the backdrop where this pixel
        // sits, displaced by the reflected ray toward a near virtual eye at mid-bar height (the
        // real camera is far, so a flat face would mirror one patch), mirrored past the screen's
        // edges, sharper with Gloss. The picture slides across the bars as the view turns.
        // Lightly tinted by the face's colour, stronger at grazing angles.
        // Edge lines stay as they are.
        vec3 v = normalize(vec3(0.0, 0.4, 1.6) - vWorld);
        vec3 r = reflect(-v, n);
        vec2 uv = (fragPixel(uTargetSize) + uBackdropMap.xy) / uBackdropMap.zw + vec2(r.x, r.y) * 0.35;
        uv = 1.0 - abs(1.0 - mod(uv, 2.0));
        float lod = mix(3.0, 0.4, uGloss);
        vec3 seen = mix(textureLod(uBackdropPrevious, uv, lod).rgb, textureLod(uBackdrop, uv, lod).rgb,
                        uBackdropBlend);
        vec3 tint = mix(vec3(1.0), body * 1.35, 0.25);
        vec3 mirror = seen * tint + lit * 0.15;
        float fresnel = 0.8 + 0.2 * pow(max(1.0 - max(dot(n, v), 0.0), 0.0), 5.0);
        lit = mix(lit, mirror, uMirror * fresnel * (1.0 - rim * trimAlpha));
    }
    float alpha = uPass == 3 ? surfaceAlpha : 1.0;
    if (uPass == 1) alpha = uGhostAlpha * mix(0.45, 1.0, rim);
    if (uPass == 2) {
        // The reflection fades with distance below the floor, to nothing at the field's bottom.
        float below = (vItemY - uFloorSpan.x) / max(uFloorSpan.y - uFloorSpan.x, 1.0);
        if (below >= 1.0) discard;
        alpha = uReflection * 0.7 * (1.0 - below) * (1.0 - below);
    }
    // A translucent box now blends once (its far faces are culled); give that one layer the
    // opacity its front and back faces used to add up to, so Ghost and Reflection keep their look.
    if (uPass == 1 || uPass == 2) { alpha = clamp(alpha, 0.0, 1.0); alpha = alpha * (2.0 - alpha); }
    FragColor = vec4(lit, alpha);
}
"""
)

# N1.6: the bar program's loose uniforms are one std140 pass block (``EXTRUDED_BLOCK``), packed per draw by the
# renderer; the wallpaper samplers keep the units the renderer bound them to (1 and 2).
EXTRUDED_VERTEX_SOURCE, (EXTRUDED_FRAGMENT_SOURCE,), EXTRUDED_BLOCK = portable_program(
    EXTRUDED_VERTEX_SOURCE, (EXTRUDED_FRAGMENT_SOURCE,), block="ExtrudedSpectrum",
    samplers={"uBackdrop": 1, "uBackdropPrevious": 2})
