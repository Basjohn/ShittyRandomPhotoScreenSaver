"""Voxel Sphere's zones: where on the shell each part of the music moves the voxels.

The one owner of the zone map. ``sphere_frame_runtime`` authors one drive per zone, the vertex shader
(``sphere_voxel.moundField``, its table written by ``zone_table_glsl``) raises them as domes on the shell, and the
measuring tool (``tools/visualizer_replay/sphere_zones.py``) mirrors that shape.

``SHELL_ZONES`` points spread evenly over the shell, about nine voxels each, whose domes (``MOUND_REACH``) reach
into one another: no seam or uncovered patch exists, and where they meet the higher one leads. Each belongs to one
*lane* (a part of the spectrum, by frequency), and a lane's zones lie far apart: wherever the shell has turned, some of
each lane's places face the viewer.

The voice does not live on the shell. It has one home that stays where it is *in the picture* (``HOME_SEEN``) while the
ball turns under it: a dome that grows wider and higher with the singing, so the blocks at its edge join and leave and
it never goes anywhere (guide section 2C: vocals lead). A second place opens beside it for a rare second voice.
"""
from __future__ import annotations

from functools import lru_cache
import math

#: The zones on the shell, and after them the voice's two places in the picture: its home and the rare second one.
SHELL_ZONES = 30
HOME, SECOND = 30, 31
ZONE_COUNT = 32
#: A struck place is a dome standing on the ball: highest in its middle, down to nothing this far from it (the chord
#: between the directions, about an angle), its flank raised to this power: the ring of blocks beside its middle stands
#: about 60 % as high, the next one about 30 %. Where domes meet the higher one leads (a 4-norm: no seam, and two of
#: them never add up to a peak of their own).
MOUND_REACH = 0.60
MOUND_POWER = 1.1
#: A place's height is its drive to this power, and at a full drive this many shell radii per unit of Fragment Strength.
MOUND_RISE = 0.85
MOUND_HEIGHT = 0.44
#: Where the voice's home and its second place lie as the viewer sees them (right, up, towards the viewer): beside the
#: middle, so that a dome coming at the viewer shows its side.
HOME_SEEN = ((0.36, 0.30, 0.883), (-0.56, -0.40, 0.725))
#: The home reaches this far (chord) as the voice begins and at its fullest, stands this high (as MOUND_HEIGHT) at its
#: drive to this power, and is round: it falls off with the square of the way to its edge.
HOME_REACH = (0.32, 0.70)
#: The second place is this much smaller, in width and height.
SECOND_SIZE = 0.72
HOME_RISE = 1.15
HOME_HEIGHT = 0.34
#: The share of its dome's height a block of the shell's calmer patches rises (the rest rise all of it).
MOUND_FOLLOW = 0.90
#: Under every block stand this many more, one below the other (this many shell radii apart; in a tall column farther
#: apart towards its top, as the blocks grow, so the lowest reaches its foot on the ball): a raised place is a solid heap
#: of blocks, closed from every side. They fill their share of the ball to this much of its width (no slit between two
#: columns); on a calm ball they stand this far (shell radii, of the ball at rest) behind their block.
FILL_BLOCKS = 6
FILL_STEP = 0.205
FILL_WIDTH = 0.99
FILL_INSET = 0.05
#: A block grows by this share per shell radius of its lift: a dome's blocks spread as it rises, and stay beside one
#: another.
MOUND_GROWTH = 0.75
#: A dome brightens towards its crest in its own hue, deeper by this share and lighter by this one, never paler.
CREST_DEEPER = 0.60
CREST_LIGHT = 0.20
#: The voice's home glows in one warm family (linear light), from amber where it begins over gold to nearly white at its
#: strongest. It takes a block over between these heights of the home, and is never darker than this share of itself.
VOICE_AMBER = (1.0, 0.42, 0.045)
VOICE_GOLD = (1.0, 0.66, 0.13)
VOICE_WHITE = (1.0, 0.90, 0.60)
VOICE_FROM = 0.03
VOICE_FULL = 0.20
VOICE_LEAST = 0.66

#: The lanes: (name, lowest Hz, highest Hz, zones). The analysis spectrum's lowest bands carry the kick and the bass
#: (mean r 0.84 with the recordings' own 30-150 Hz band, 0.46 with their 300-3400 Hz one), 281-2700 Hz the voice (0.59
#: to 0.83 with the voice, 0.27 to 0.64 with the bass; 820-2700 Hz follows it with the least bass).
LANES = (("low", 0.0, 240.0, 7), ("mid", 240.0, 820.0, 8), ("vowel", 820.0, 2700.0, 2),
         ("snap", 2700.0, 6200.0, 8), ("air", 6200.0, 1.0e9, 7))
#: The analysis block the lanes' fixed sizes were read at (its magnitude bins: a 512-sample block, Sphere's own).
REFERENCE_BINS = 256
LOW, MID, VOWEL, SNAP, AIR = range(5)
#: Where a voice is heard to begin: its own lane and the one of its lowest notes, whose places are the instruments'.
SUNG_LANES = (MID, VOWEL)

#: Incoming blocks come home as one piece of the shell, packed as it sits there: everything within this chord of their
#: zone, for the slightest cohort and the fullest one.
FLOW_REACH = (0.24, 0.44)
#: It has grown to nearly its whole size after this share of its way.
FLOW_GROWN = 0.14
#: A travelling piece grows from nothing in the first of its fade (what is left to fade, to this power, is what it lacks)
#: and is solid from this share of the fade on: never a chain of specks, nor a dark ghost that hides the ball behind it.
#: What it left on the ball shows whole all the while.
FADED_GROWS = 5.0
FADED_SOLID = 0.03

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
    x, y, z = seen
    about_x, about_y, about_z = SPIN_AXES.get(spin, SPIN_DEFAULT)
    c, s = math.cos(turn * math.pi), math.sin(turn * math.pi)
    z, x = z * c + x * s, x * c - z * s
    c, s = math.cos(tilt * math.pi / 2.0), math.sin(tilt * math.pi / 2.0)
    y, z = y * c + z * s, z * c - y * s
    c, s = math.cos(phase * about_z), math.sin(phase * about_z)
    x, y = x * c + y * s, y * c - x * s
    c, s = math.cos(phase * about_y), math.sin(phase * about_y)
    z, x = z * c + x * s, x * c - z * s
    c, s = math.cos(phase * about_x), math.sin(phase * about_x)
    y, z = y * c + z * s, z * c - y * s
    return x, y, z


def _lane_zones() -> tuple[tuple[int, ...], ...]:
    """Each lane's zones in the order its onsets visit them: every next one the free zone farthest from the lane's
    others (dealt lane by lane in turn, so no lane is left a corner), so one step is always a leap across the shell."""
    free = set(range(SHELL_ZONES))
    picked: list[list[int]] = [[] for _ in LANES]
    picked[VOWEL] = [HOME, SECOND]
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
GLINT_BLOCKS = 0.10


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


def zone_table_glsl() -> str:
    """The zones' directions as the shader's constant table."""
    rows = ",\n    ".join(f"vec3({x:.9f}, {y:.9f}, {z:.9f})" for x, y, z in ZONE_DIRECTIONS)
    seen = ", ".join(f"vec3({x:.9f}, {y:.9f}, {z:.9f})" for x, y, z in HOME_SEEN)
    glint = ", ".join(f"{float(lane in GLINT_LANES):.1f}" for lane in ZONE_LANES[:SHELL_ZONES])
    return (f"const vec3 zoneDirections[{SHELL_ZONES}] = vec3[{SHELL_ZONES}](\n    {rows}\n);\n"
            f"// Where the voice's home and its second place lie in the picture.\n"
            f"const vec3 homeSeen[{len(HOME_SEEN)}] = vec3[{len(HOME_SEEN)}]({seen});\n"
            f"// The highs' zones light the glints beside their motion.\n"
            f"const float zoneGlint[{SHELL_ZONES}] = float[{SHELL_ZONES}]({glint});")


__all__ = ["AIR", "BLOCK_GROWTH", "CREST_LIGHT", "FADED_GROWS", "FADED_SOLID", "FILL_BLOCKS", "FILL_STEP", "FLOW_GROWN",
           "FLOW_REACH", "HOME",
           "HOME_SEEN", "LANES", "LANE_ZONES", "LOW", "MID", "MOUND_FOLLOW", "MOUND_HEIGHT", "MOUND_POWER",
           "MOUND_REACH", "MOUND_RISE", "SECOND", "SHELL_ZONES", "SNAP", "SUNG_LANES", "VOWEL", "ZONE_COUNT",
           "ZONE_DIRECTIONS", "ZONE_LANES", "alignment", "alignment_row", "lane_bands", "seen_on_shell",
           "zone_table_glsl"]
