"""Voxel Sphere's zones: where on the shell each part of the music moves the voxels.

The one owner of the zone map. ``sphere_frame_runtime`` authors one drive per zone, the vertex shader
(``sphere_voxel.moundField``, its table written by ``zone_table_glsl``) raises them as small hills on the shell, and the
measuring tool (``tools/visualizer_replay/sphere_zones.py``) mirrors that shape.

``SHELL_ZONES`` patches lie evenly over the shell, three to seven blocks each with a falloff over their neighbours
(``PATCH_REACH``): no seam or uncovered stretch exists, and where two meet the higher one leads. Each belongs to one
*lane* (a part of the spectrum, by frequency) and there to a band of its own, and a lane's patches lie far apart: a sound
moves many small places all over the ball, never one large one.

The voice has places of its own (guide section 2C: vocals lead). A phrase opens one on the side of the ball that faces
the viewer, away from the last phrase's (``open_voice_place``); it then belongs to the ball and turns with it. Up to
``VOICE_PLACES`` stand at a time: the one that sings and those still easing home.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import lru_cache
import math

#: The patches on the shell, and after them the voice's places.
SHELL_ZONES = 28
VOICE_PLACES = 4
ZONE_COUNT = SHELL_ZONES + VOICE_PLACES
VOICE_ZONES = tuple(range(SHELL_ZONES, ZONE_COUNT))
#: A patch reaches this far from its middle (the chord between the directions, about an angle) and falls off smoothly:
#: about nine blocks carry it, the ones around them a little of it. Where patches meet the
#: higher one leads (a 4-norm: no seam, and two of them never add up to a peak of their own).
PATCH_REACH = 0.54
#: Its top is flat for this share of that way: a cluster of blocks stands up together, never one on a stalk.
PATCH_TOP = 0.12
#: A patch's height is its drive to this power, and at a full drive this many shell radii (a block is about 0.2 wide).
PATCH_RISE = 0.80
PATCH_HEIGHT = 0.60
#: Every place has a light of its own beside its height (``zone_lights``): each hit brightens it at once, and it lingers a
#: little after the height has gone home. A patch's goes by the hit's drive to this power, and spills this share of itself
#: onto its neighbours, as far as this from its middle.
LIGHT_BY_STRENGTH = 1.5
HIT_SPILL = 0.26
HIT_REACH = 0.76
#: The ball at rest is this bright and a patch lit in full this bright, in its own hue, brighter but never paler: pale is
#: the voice's alone. Its rims take this much of that hue.
REST_LIGHT = 0.70
HIT_LIGHT = 2.70
HIT_RIM = 0.85
#: The voice's: about nine blocks, round, wider and higher as it sings louder.
VOICE_REACH = (0.44, 0.52)
VOICE_HEIGHT = 0.60
#: Fragment Strength scales both, at this value as they stand here; beyond it they grow ever less, by this share at
#: most, so the blocks under a raised one always close the ball (``FILL_BLOCKS``).
STRENGTH_WHOLE = 3.6
STRENGTH_ROOM = 0.11
#: A block is the voice's own between these heights of its place's hill, and is seen as such while its light comes from the
#: first of these to the second: a soft voice shows, too.
VOICE_RIM = (0.30, 0.60)
VOICE_SHOWN = (0.0, 0.22)
#: Its blocks stand as high as its hill, all of them (``MOUND_FOLLOW``), once the place itself stands this high.
VOICE_WHOLE = (0.03, 0.14)
#: A patch raised where the voice opens gives way as the voice's own hill rises to this drive, never at once.
VOICE_QUIETS = 0.60
#: The share of its patch's height a block of the shell's calmer patches rises (the rest rise all of it).
MOUND_FOLLOW = 0.90
#: Under every block stand this many more: one halfway down a raised column, one at its foot on the ball. A raised place
#: is a solid heap of blocks, closed from every side at every height a place can have; where nothing is raised they
#: are not drawn. They fill their share of the ball to this much of its width (no slit between two columns).
FILL_BLOCKS = 2
#: How far up a raised block each of them stands (nearest first): that way they close the longest column, and the lowest
#: still stands behind the blocks beside it.
FILL_STANDS = (0.58, 0.18)
FILL_WIDTH = 0.99
#: A block grows by this share per shell radius of its lift: a hill's blocks spread as it rises, and stay beside one
#: another.
MOUND_GROWTH = 0.75
#: The voice is the ball's own colour where it sings, lighter by this share (as seen, not in linear light; at
#: its softest and at its loudest), its hue turned by at most this many degrees towards this
#: warm one, paler by this share at its blocks' edges and by this one on their faces; a grey ball has no hue to turn and takes this white instead.
VOICE_LIGHTER = (0.05, 1.70)
VOICE_TURN = 34.0
VOICE_WARM = 38.0
VOICE_PALE_EDGE = 0.62
VOICE_PALE_FACE = 0.36
#: On a ball that shows the whole rainbow no hue is its own: there the voice is all but this white.
VOICE_PALE_RAINBOW = 0.92
#: Where the rainbow under it is warm it is clear white, and this much nearer to full brightness: warm on warm is not seen.
VOICE_CLEARER = 0.36
VOICE_WHITE = (1.0, 0.93, 0.80)
#: A block of the voice is to look lighter than it was by this much (as seen, 0..1). What a soft or a pale one lacks of
#: that turns it towards the warm white, by this share at most, and it shows as the voice's the sooner.
VOICE_STANDS = 0.60
VOICE_SURE = 0.92
#: A cool colour's white is a plain one (a warm white would drag its hue round the wheel), from the first of these
#: (how far across from the warm hue, 1: opposite) to the second, and the dimmer the softer it sings. Straight across (blue) a hue has no way to turn: from the first of these to the second
#: the voice goes to that white instead, by this share.
VOICE_COOL = (-0.60, 0.60)
VOICE_ACROSS = (0.60, 0.95)
VOICE_PALE_ACROSS = 0.74

#: The lanes: (name, lowest Hz, highest Hz, zones). The analysis spectrum's lowest bands carry the kick and the bass
#: (mean r 0.84 with the recordings' own 30-150 Hz band, 0.46 with their 300-3400 Hz one), 281-2700 Hz the voice (0.59
#: to 0.83 with the voice, 0.27 to 0.64 with the bass; 820-2700 Hz follows it with the least bass).
LANES = (("low", 0.0, 240.0, 7), ("mid", 240.0, 820.0, 7), ("vowel", 820.0, 2700.0, VOICE_PLACES),
         ("snap", 2700.0, 6200.0, 7), ("air", 6200.0, 1.0e9, 7))
#: The analysis block the lanes' fixed sizes were read at (its magnitude bins: a 512-sample block, Sphere's own).
REFERENCE_BINS = 256
LOW, MID, VOWEL, SNAP, AIR = range(5)
#: Where a voice is heard to begin: its own lane and the one of its lowest notes, whose places are the instruments'.
SUNG_LANES = (MID, VOWEL)

#: Fragments: single blocks of the shell that break off round a place, or come home to it, for the slightest cohort and
#: the fullest one: how far from the place (a chord), and which share of the blocks there goes. The ball under them stays
#: whole.
FLOW_REACH = (0.46, 0.84)
FLOW_SHARE = (0.45, 0.90)
#: A cohort's last block sets off this share of the cohort's time after its first.
FLOW_LATE = 0.30
#: A block's own share of the way out (the nearest and the farthest), how far beside its own place it strays, and how far
#: it tumbles on its way (radians, the calmest and the liveliest block). It comes home the way it sits there.
FLOW_OWN = (0.65, 1.50)
FLOW_STRAY = 0.50
FLOW_TUMBLE = (1.4, 4.4)
#: One that comes home comes from this many times as far, or the ball's own turning hides its way in.
FLOW_HOMEWARD = 1.6
#: It breaks off its own place and flies out for this share of its time, then comes home: a piece is seen leaving the ball.
FLOW_OUT = 0.28
#: One that leaves for good is whole for most of its way and shrinks from this share of it on. It is there from this much
#: of its size on, and gone below it: smaller ones read as dust.
FLOW_SHRINKS = 0.50
FLOW_CRUMB = 0.5
#: How far a tumbling block's corner is from its middle, in its own half widths.
FLOW_CORNER = 1.7321
#: The smallest share of its way to the picture's edge a flying block turns back after (its own, by its seed), and how far
#: from that edge the farthest one stays, in shell radii: a burst stays a cloud and never gathers as if under glass.
FLOW_TURNS = 0.30
FLOW_CLEAR = 0.14
#: While its block is away the one under it sinks this far (shell radii) into the gap, and stands again as it lands.
FLOW_HOLE = 0.17
#: How much of its light the darkest side of a flying block keeps of what the block's face had on the ball.
FLOW_SHADE = 0.62
#: The ball's light on a block on its way home, on the sides turned to the ball and on the others: a share of the block's
#: own hue at its brightest.
FLOW_LIT = (0.95, 0.42)

#: How much a block grows with the body (the ball itself by all of it): a loud ball stays a ball.
BLOCK_GROWTH = 0.95

#: Outward travel eases off before the picture ends (the shader's ``easedTravel``), in shell radii: what a block and
#: its perspective need beside its centre, and the least it may still move.
ROOM_MARGIN = 0.30
ROOM_LEAST = 0.15
#: The smallest share of the way to the edge one block may take (its own, by its seed): they never line up there.
ROOM_OWN = 0.85
#: The travel left to a block that comes straight at the camera, eased in between these alignments with it.
ROOM_NEAR = 0.90
ROOM_FACING = (0.25, 0.85)
#: The share of its room a block travels freely; the rest it nears and never passes.
ROOM_FREE = 0.65


def _directions() -> tuple[tuple[float, float, float], ...]:
    golden = math.pi * (3.0 - math.sqrt(5.0))
    out = []
    for index in range(SHELL_ZONES):
        y = 1.0 - 2.0 * (index + 0.5) / SHELL_ZONES
        ring = math.sqrt(1.0 - y * y)
        out.append((ring * math.cos(golden * index), y, ring * math.sin(golden * index)))
    return tuple(out)


#: Every shell zone's direction on the shell.
ZONE_DIRECTIONS = _directions()
#: Sphere's spin, radians about x, y and z per unit of its rotation phase, by ``sphere_spin_direction``.
SPIN_AXES = {"Reverse": (-0.21, -0.57, -0.29), "Y Clockwise": (0.0, 0.57, 0.0), "Y Counterclockwise": (0.0, -0.57, 0.0)}
SPIN_DEFAULT = (0.21, 0.57, 0.29)


def alignment(first: int, second: int) -> float:
    """The cosine of the angle between two zones."""
    return sum(a * b for a, b in zip(ZONE_DIRECTIONS[first], ZONE_DIRECTIONS[second]))


@lru_cache(maxsize=SHELL_ZONES)
def alignment_row(zone: int) -> tuple[float, ...]:
    """A shell zone's alignment with every shell zone."""
    return tuple(alignment(zone, other) for other in range(SHELL_ZONES))


def seen_on_shell(seen: tuple[float, float, float], phase: float, spin: str, turn: float,
                  tilt: float) -> tuple[float, float, float]:
    """The shell's direction that stands at ``seen`` in the picture now: the shader's ``rotation`` and camera pose
    undone (``turn`` and ``tilt`` as the settings store them)."""
    (a, b, c), (d, e, f), (g, h, i) = picture_on_shell(phase, spin, turn, tilt)
    x, y, z = seen
    return x * a + y * d + z * g, x * b + y * e + z * h, x * c + y * f + z * i


@lru_cache(maxsize=2)
def picture_on_shell(phase: float, spin: str, turn: float, tilt: float) -> tuple[tuple[float, float, float], ...]:
    """The shell's directions that are the picture's right, its up and towards the viewer now (``seen_on_shell``)."""
    about_x, about_y, about_z = SPIN_AXES.get(spin, SPIN_DEFAULT)
    c, s = math.cos(turn * math.pi), math.sin(turn * math.pi)
    # The camera's turn, then its tilt, of the three axes.
    ct, st = math.cos(tilt * math.pi / 2.0), math.sin(tilt * math.pi / 2.0)
    cz, sz = math.cos(phase * about_z), math.sin(phase * about_z)
    cy, sy = math.cos(phase * about_y), math.sin(phase * about_y)
    cx, sx = math.cos(phase * about_x), math.sin(phase * about_x)
    axes = []
    for x, y, z in ((c, s * st, s * ct), (0.0, ct, -st), (-s, c * st, c * ct)):
        x, y = x * cz + y * sz, y * cz - x * sz
        z, x = z * cy + x * sy, x * cy - z * sy
        axes.append((x, y * cx + z * sx, z * cx - y * sx))
    return tuple(axes)


#: Where a phrase may open, as the viewer sees it: how far a block faces them (a cosine), from well inside the ball's
#: outline to a little off its middle, where a place still shows its sides.
_VOICE_FACES = (0.32, 0.86)
#: Two phrases that follow one another lie at least this far apart (the cosine of the angle, sixty degrees).
VOICE_APART = 0.5


def open_voice_place(last: tuple[float, float, float] | None, standing: Sequence[tuple[float, float, float]],
                     now: Callable, later: Callable) -> tuple[float, float, float]:
    """The direction on the shell where a phrase opens: where the viewer sees it best, away from the ``last`` phrase's
    and from the ones still ``standing``, and there for the phrase's length though the ball turns. ``now`` and ``later``
    take a direction in the picture to the shell's (``seen_on_shell``) at this moment and some way into the phrase. The
    place is a surface block's own (``leading_blocks``): nothing beside it stands over the voice."""
    near, ahead, blocks = now((0.0, 0.0, 1.0)), later((0.0, 0.0, 1.0)), shell_blocks()

    def cost(block: tuple[float, float, float]) -> float:
        crowd = max((max(0.0, _dot(block, other)) for other in standing), default=0.0)
        return 0.4 * crowd - 0.8 * _dot(block, ahead) - _dot(block, near)

    return min((blocks[at] for at in leading_blocks() if _VOICE_FACES[0] <= _dot(blocks[at], near) <= _VOICE_FACES[1]
                and (last is None or _dot(blocks[at], last) <= VOICE_APART)), key=cost)


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@lru_cache(maxsize=1)
def _shell_centres() -> tuple[tuple[float, float, float], ...]:
    from widgets.spotify_visualizer.sphere_voxel_geometry import (
        VOXEL_INSTANCE_STRIDE_FLOATS, build_voxel_shell_instances,
    )

    rows = build_voxel_shell_instances().reshape(-1, VOXEL_INSTANCE_STRIDE_FLOATS)[:, :3].tolist()
    return tuple((x, y, z) for x, y, z in rows if x or y or z)


@lru_cache(maxsize=1)
def shell_blocks() -> tuple[tuple[float, float, float], ...]:
    """Every shell block's direction."""
    return tuple((x / length, y / length, z / length) for x, y, z in _shell_centres()
                 if (length := math.sqrt(x * x + y * y + z * z)))


@lru_cache(maxsize=1)
def _shell_cells() -> tuple[tuple[int, ...], ...]:
    """Every shell block's place in the lattice, counted in blocks from the ball's middle."""
    centres = _shell_centres()
    size = min(math.dist(centres[0], other) for other in centres[1:])
    return tuple(tuple(round(value / size) for value in centre) for centre in centres)


@lru_cache(maxsize=1)
def surface_blocks() -> frozenset[int]:
    """The blocks of the shell that lie outermost: on the side they face none of the blocks around them stands farther
    out, so none of them sits at the foot of a step of the ball, half behind its neighbours."""
    cells = _shell_cells()

    def is_open(cell: tuple[int, ...], axis: int) -> bool:
        out = 1 if cell[axis] > 0 else -1
        beside = [at for at in range(3) if at != axis]
        return not any((other[axis] - cell[axis]) * out > 0 and all(abs(other[at] - cell[at]) <= 1 for at in beside)
                       for other in cells)

    # On the ball's diagonals a block faces two sides or three alike: one of them open is enough.
    return frozenset(at for at, cell in enumerate(cells)
                     if any(abs(cell[axis]) == max(map(abs, cell)) and is_open(cell, axis) for axis in range(3)))


@lru_cache(maxsize=1)
def leading_blocks() -> dict[int, tuple[int, ...]]:
    """The surface blocks the voice can lead from, and for each the surface blocks that share a whole face with it: two at
    least, so its group stands side by side and does not come apart over an edge of the ball."""
    cells, surface = _shell_cells(), sorted(surface_blocks())
    faces = {at: tuple(other for other in surface if math.dist(cells[at], cells[other]) == 1.0) for at in surface}
    return {at: others for at, others in faces.items() if len(others) >= 2}


@lru_cache(maxsize=1)
def patch_blocks() -> tuple[int, ...]:
    """How many blocks of each patch stand at more than half of its height (``moundField``'s flank): four where its
    middle lies between them, up to eight."""
    half = PATCH_REACH * (1.0 - 0.5 * (1.0 - PATCH_TOP))
    return tuple(sum(math.dist(block, zone) < half for block in shell_blocks()) for zone in ZONE_DIRECTIONS)


def _lane_zones() -> tuple[tuple[int, ...], ...]:
    """Each lane's zones: every next one the free zone farthest from the lane's others (dealt lane by lane in turn, so
    no lane is left a corner): a lane's sound is all over the ball, and so is every second one of its zones."""
    free = set(range(SHELL_ZONES))
    picked: list[list[int]] = [[] for _ in LANES]
    picked[VOWEL] = list(VOICE_ZONES)
    while free:
        for lane, (_name, _low, _high, count) in enumerate(LANES):
            if len(picked[lane]) >= count or not free:
                continue
            chosen = min(sorted(free), key=lambda zone: (
                round(max((alignment(zone, other) for other in picked[lane]), default=0.0), 6), zone))
            picked[lane].append(chosen)
            free.discard(chosen)
    return tuple(tuple(zones) for zones in picked)


LANE_ZONES = _lane_zones()
#: Every zone's lane.
ZONE_LANES = tuple(next(lane for lane, zones in enumerate(LANE_ZONES) if zone in zones) for zone in range(ZONE_COUNT))


#: The lights' lanes (Inner Glow: the voice's; Edge Glints: the highs'), and the share of all blocks one of the highs'
#: places makes glint.
GLINT_LANES = (SNAP, AIR)
GLINT_BLOCKS = 0.04


@lru_cache(maxsize=16)
def lane_bands(count: int, fft_bins: int) -> tuple[tuple[int, int], ...]:
    """Each lane's (first, last + 1) bands of a ``count``-band analysis spectrum over ``fft_bins`` magnitude bins
    (0: unknown, read as ``REFERENCE_BINS``), by frequency: a lane keeps its music when the block changes. The lowest
    lane always has the lowest bands (a 128- or 256-sample block's first bin already lies above its limit); a lane
    such a block cannot tell apart has none, and stays still."""
    from widgets.spotify_visualizer.raw_audio_scale import analysis_band_centres

    centres = analysis_band_centres(count, fft_bins if fft_bins > 0 else REFERENCE_BINS)
    owner = [LOW if centre == centres[0] else
             next(lane for lane, (_name, low, high, _zones) in enumerate(LANES) if low <= centre < high)
             for centre in centres]
    out = []
    for lane in range(len(LANES)):
        inside = [band for band, mine in enumerate(owner) if mine == lane]
        out.append((inside[0], inside[-1] + 1) if inside else (0, 0))
    return tuple(out)


@lru_cache(maxsize=16)
def zone_bands(count: int, fft_bins: int) -> tuple[int, ...]:
    """Every patch's own band of the analysis spectrum (-1: its lane has none): a lane's patches share its bands out from
    its lowest to its highest, in the order of ``LANE_ZONES``."""
    out = [-1] * SHELL_ZONES
    for lane, (first, stop) in enumerate(lane_bands(count, fft_bins)):
        if lane != VOWEL and stop > first:
            zones = LANE_ZONES[lane]
            for index, zone in enumerate(zones):
                out[zone] = first + index * (stop - first) // len(zones)
    return tuple(out)


def zone_table_glsl() -> str:
    """The zones' directions as the shader's constant table."""
    rows = ",\n    ".join(f"vec3({x:.9f}, {y:.9f}, {z:.9f})" for x, y, z in ZONE_DIRECTIONS)
    glint = ", ".join(f"{float(lane in GLINT_LANES):.1f}" for lane in ZONE_LANES[:SHELL_ZONES])
    return (f"const vec3 zoneDirections[{SHELL_ZONES}] = vec3[{SHELL_ZONES}](\n    {rows}\n);\n"
            f"// The highs' zones light the glints beside their motion.\n"
            f"const float zoneGlint[{SHELL_ZONES}] = float[{SHELL_ZONES}]({glint});")


__all__ = ["AIR", "BLOCK_GROWTH", "FILL_BLOCKS", "FILL_STANDS", "FLOW_CLEAR", "FLOW_CORNER", "FLOW_CRUMB", "FLOW_HOLE", "FLOW_HOMEWARD", "FLOW_LATE", "FLOW_LIT", "FLOW_OUT", "FLOW_OWN", "FLOW_REACH",
           "FLOW_SHADE", "FLOW_SHARE", "FLOW_SHRINKS", "FLOW_STRAY", "FLOW_TUMBLE", "FLOW_TURNS", "LANES", "LANE_ZONES", "LOW", "MID",
           "MOUND_FOLLOW", "PATCH_HEIGHT", "PATCH_REACH", "PATCH_RISE", "PATCH_TOP", "SHELL_ZONES", "SNAP",
           "SUNG_LANES", "VOICE_PLACES", "VOICE_ZONES", "VOWEL", "ZONE_COUNT", "ZONE_DIRECTIONS",
           "ZONE_LANES", "alignment", "alignment_row", "lane_bands", "open_voice_place", "seen_on_shell",
           "zone_bands", "zone_table_glsl"]
