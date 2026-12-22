"""Voxel Sphere's zones: where on the shell each part of the music moves the voxels.

The one owner of the zone map. ``sphere_frame_runtime`` authors one drive per zone, the vertex shader
(``sphere_voxel.moundField``, its table written by ``zone_table_glsl``) raises them as domes on the shell, and the
measuring tool (``tools/visualizer_replay/sphere_zones.py``) mirrors that shape.

``ZONE_COUNT`` points spread evenly over the shell, about nine voxels each, whose domes (``MOUND_REACH``) reach
into one another: no seam or uncovered patch exists, and where they meet the higher one leads. Every zone belongs to one
*lane* (a part of the spectrum, by frequency), and a lane's zones lie far apart: wherever the shell has turned, some of
each lane's places face the viewer. Half of the zones are the voice's (guide section 2C: vocals lead).
"""
from __future__ import annotations

from functools import lru_cache
import math

ZONE_COUNT = 32
#: A struck place is a dome standing on the ball: highest in its middle, down to nothing this far from it (the chord
#: between the directions, about an angle), its flank raised to this power: the ring of blocks beside its middle stands
#: about 60 % as high, the next one about 30 %. Where domes meet the higher one leads (a 4-norm: no seam, and two of
#: them never add up to a peak of their own).
MOUND_REACH = 0.60
MOUND_POWER = 1.1
#: A place's height is its drive to this power, and at a full drive this many shell radii per unit of Fragment Strength.
#: Below 1 the middle of the voice's range, where singing lives, travels as visibly as its peaks.
MOUND_RISE = 0.70
MOUND_HEIGHT = 0.44
#: The share of its dome's height a block of the shell's calmer patches rises (the rest rise all of it).
MOUND_FOLLOW = 0.90
#: A lifted block reaches back towards its foot by this share of its lift, at most this share of its own width: always
#: a block, never a rod (its dome's height is its travel).
MOUND_ROOT = 0.80
MOUND_ROOT_MOST = 0.50
#: A block grows by this share per shell radius of its lift (one at most): a dome's blocks spread as it rises, and stay
#: beside one another.
MOUND_GROWTH = 0.45
#: Only the hardest hits throw blocks clear: from this height of a dome that is not the voice's, this share of its
#: blocks, this much farther (shell radii per unit of Fragment Strength).
THROW_FROM = 0.70
THROW_FULL = 0.90
THROW_SHARE = 0.25
THROW_FAR = 0.18
#: A dome brightens towards its crest in its own hue, deeper by this share and lighter by this one, never paler. The
#: voice's domes take the voice's own hue, the opposite of the preset's body colour, by at most this share, eased in
#: between these heights (a murmur leaves the ball its own colour).
CREST_DEEPER = 0.60
CREST_LIGHT = 0.20
CREST_VOICE = 0.90
CREST_VOICE_FROM = 0.28
CREST_VOICE_FULL = 0.48
#: The voice's hue leans from that opposite towards this warm one (amber), by at most this much of the colour circle.
VOICE_WARM = 0.08
VOICE_LEAN = 0.10

#: The lanes: (name, lowest Hz, highest Hz, zones). The analysis spectrum's lowest bands carry the kick and the bass
#: (mean r 0.84 with the recordings' own 30-150 Hz band, 0.46 with their 300-3400 Hz one), 281-2700 Hz the voice (0.59
#: to 0.83 with the voice, 0.27 to 0.64 with the bass; 820-2700 Hz follows it with the least bass).
LANES = (("low", 0.0, 240.0, 5), ("voice", 240.0, 820.0, 8), ("vowel", 820.0, 2700.0, 8),
         ("snap", 2700.0, 6200.0, 6), ("air", 6200.0, 1.0e9, 5))
#: The analysis block the lanes' fixed sizes were read at (its magnitude bins: a 512-sample block, Sphere's own).
REFERENCE_BINS = 256
LOW, VOICE, VOWEL, SNAP, AIR = range(5)
VOICE_LANES = (VOICE, VOWEL)

#: Incoming blocks come home mostly where their sound struck: the share of a cohort's voxels admitted at its zone and
#: far from it, eased between these alignments.
FLOW_NEAR = 0.50
FLOW_FAR = 0.18
FLOW_REACH = (0.10, 0.80)
#: The first share of an intake's travel, in which its voxel fades out of its slot before it arrives from outside.
INTAKE_LEAVE = 0.10
#: A fading block's size where nothing of it is left to see: it shrinks with its fade, and is solid again from this
#: share of it on (a small block, never a dark one).
FADED_SIZE = 0.25
FADED_SOLID = 0.40

#: How much a block grows with the body (the ball itself by all of it): a loud ball stays a ball.
BLOCK_GROWTH = 0.55

#: Outward travel eases off before the picture ends (the shader's ``easedTravel``), in shell radii: what a block and
#: its perspective need beside its centre, and the least it may still move.
ROOM_MARGIN = 0.30
ROOM_LEAST = 0.15
#: The smallest share of the way to the edge one block may take (its own, by its seed): they never line up there.
ROOM_OWN = 0.85
#: The travel left to a block that comes straight at the camera, eased in between these alignments with it.
ROOM_NEAR = 0.60
ROOM_FACING = (0.25, 0.85)
#: The share of its room a block travels freely; the rest it nears and never passes.
ROOM_FREE = 0.65


def _directions() -> tuple[tuple[float, float, float], ...]:
    golden = math.pi * (3.0 - math.sqrt(5.0))
    out = []
    for index in range(ZONE_COUNT):
        y = 1.0 - 2.0 * (index + 0.5) / ZONE_COUNT
        ring = math.sqrt(1.0 - y * y)
        out.append((ring * math.cos(golden * index), y, ring * math.sin(golden * index)))
    return tuple(out)


ZONE_DIRECTIONS = _directions()


def alignment(first: int, second: int) -> float:
    """The cosine of the angle between two zones."""
    return sum(a * b for a, b in zip(ZONE_DIRECTIONS[first], ZONE_DIRECTIONS[second]))


@lru_cache(maxsize=ZONE_COUNT)
def alignment_row(zone: int) -> tuple[float, ...]:
    """``zone``'s alignment with every zone."""
    return tuple(alignment(zone, other) for other in range(ZONE_COUNT))


def _lane_zones() -> tuple[tuple[int, ...], ...]:
    """Each lane's zones in the order its onsets visit them: every next one the free zone farthest from the lane's
    others (dealt lane by lane in turn, so no lane is left a corner), so one step is always a leap across the shell."""
    free = set(range(ZONE_COUNT))
    picked: list[list[int]] = [[] for _ in LANES]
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
VOICE_ZONES = sum(lane in VOICE_LANES for lane in ZONE_LANES)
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
    light = ",\n    ".join(f"vec2({float(lane in VOICE_LANES):.1f}, {float(lane in GLINT_LANES):.1f})"
                           for lane in ZONE_LANES)
    return (f"const vec3 zoneDirections[{ZONE_COUNT}] = vec3[{ZONE_COUNT}](\n    {rows}\n);\n"
            f"// What a zone lights beside its motion: the voice's the core, the highs' the glints.\n"
            f"const vec2 zoneLight[{ZONE_COUNT}] = vec2[{ZONE_COUNT}](\n    {light}\n);")


__all__ = ["AIR", "BLOCK_GROWTH", "CREST_LIGHT", "CREST_VOICE", "FADED_SIZE", "FADED_SOLID", "FLOW_FAR", "FLOW_NEAR",
           "FLOW_REACH", "INTAKE_LEAVE", "LANES", "LANE_ZONES", "LOW", "MOUND_FOLLOW", "MOUND_HALF", "MOUND_HEIGHT",
           "MOUND_POWER", "MOUND_REACH", "MOUND_RISE", "MOUND_ROOT", "MOUND_ROOT_MOST", "SNAP", "THROW_FAR", "THROW_FROM",
           "THROW_FULL", "THROW_SHARE", "VOICE", "VOICE_LANES", "VOWEL", "ZONE_COUNT", "ZONE_DIRECTIONS", "ZONE_LANES",
           "alignment", "alignment_row", "lane_bands", "zone_table_glsl"]
