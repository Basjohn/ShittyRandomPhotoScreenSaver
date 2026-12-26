"""Voxel Sphere's surface on recorded music, voxel by voxel: python -m tools.visualizer_replay.sphere_zones --clip X.jsonl

Replays whole songs through Sphere's production capture without a reset and asks of the *surface* (each of the shell's
voxels, moved by the CPU mirror of the vertex stage: ``fragment_radial``, ``cohort_flow``) what a viewer would:

* how much of it one reaction moves, and in how many separate places (``area``, ``places``);
* how soon it answers the song's own onsets, and how many of them (``lag``, ``answered``; ``by_chance`` is the share
  answered at the same onsets moved 0.37 s, so a surface that always moves cannot look attentive);
* how large the largest single place of a reaction is (``largest``), and how the surface falls as the song's loudness
  falls (``ebbs``) and where its crest stands against the loudness' (``fall``);
* the share of time any zone sits near the highest drive the song reached, the body or the tracer near its ceiling, the
  longest such stretch, and the share of time the body is parked at any one size (a ceiling in all but name);
* how far out the shell reaches in the song's quieter and louder moments and how closely that follows the loudness
  (``reach``), and the longest any place stays out (``held``);
* how alike its distant places move (``alike``, lower is more distinct) and how well a place keeps to its own part of
  the spectrum (``own_band``);
* how the light of the hits swells after the onsets and the most a block gains in one frame (``lit``; every light in
  drawn pixels: ``light_flicker``), and how the tracer travels as the viewer sees it (``tracer``);
* its contrast in the last third of the song against the first (``late``), beside the song's own (``song_late``);
* the largest voxel step, jerk and opacity step between two frames (``step``, ``jerk``, ``pop``).

Every lane comes from today's production DSP on the recording's own PCM (``ProductionLaneEngine``).
The onsets are found from the analysis spectrum with hindsight (a centred smoothing), never by Sphere's own detector.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from functools import lru_cache

import numpy as np

FRAME_S = 1.0 / 90.0
#: The song's onsets are looked for in three parts of the 33-band analysis spectrum (shares of it), each with the rise
#: that counts as one on the analysis scale.
PARTS = (("low", 0.0, 0.30, 0.55), ("mid", 0.30, 0.62, 0.45), ("high", 0.62, 1.0, 0.25))
MOVED = 0.10            # a voxel has moved: this many shell radii
ANSWER = 0.05           # a voxel answers an onset: this many radii beyond where it stood
CEILING = 0.90
HELD = 0.30             # a place whose drive stays above this has not come home
PARKED = 0.0105         # one size of the body: a fortieth of its former range


# ------------------------------------------------------------------------------------------- the vertex stage's mirror

def shell():
    """(centres, unit directions, seeds, polarity) of the shell's voxels."""
    from widgets.spotify_visualizer.sphere_voxel_geometry import (
        VOXEL_INSTANCE_STRIDE_FLOATS, build_voxel_shell_instances)

    rows = build_voxel_shell_instances().reshape(-1, VOXEL_INSTANCE_STRIDE_FLOATS).astype(np.float64)
    centres = rows[:, :3]
    return centres, centres / np.linalg.norm(centres, axis=1, keepdims=True), rows[:, 3], rows[:, 4]


def smoothstep(low, high, x):
    t = np.clip((np.asarray(x, float) - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def zone_weights(directions):
    """(voxels, shell zones): how high each voxel stands on every patch's hill (1: its peak), the shader's ``moundField``."""
    from widgets.spotify_visualizer.sphere_zones import PATCH_REACH, PATCH_TOP, ZONE_DIRECTIONS

    chord = np.sqrt(np.maximum(0.0, 2.0 - 2.0 * directions @ np.array(ZONE_DIRECTIONS).T))
    return smoothstep(0.0, 1.0 - PATCH_TOP, 1.0 - chord / PATCH_REACH)


#: The voice's blocks while no phrase has opened yet (``voice_blocks``).
NO_VOICE = (0.0,) * 15


def voice_share(blocks, directions):
    """(frames, voxels): how much of the voice's colour each block has (the shader's ``voiceShare``)."""
    from rendering.quick.visualizer.implementations.sphere_voxel import SAME_BLOCK, VOICE_SHARE_SHOWN
    from widgets.spotify_visualizer.sphere_blocks import BLOCKS, VOICE_BLOCK_FLOATS

    blocks = np.asarray(blocks, float).reshape(-1, BLOCKS, VOICE_BLOCK_FLOATS)
    here = np.einsum("fbx,vx->fbv", blocks[..., :3], directions) > SAME_BLOCK
    return (here * blocks[..., 3, None]).max(1) ** VOICE_SHARE_SHOWN


def settled_blocks(drives, places):
    """(frames, 15): the voice's blocks as they stand once they have formed at each frame's loudest place."""
    from widgets.spotify_visualizer.sphere_zones import VOICE_ZONES

    loudest = np.asarray(drives, float)[:, list(VOICE_ZONES)].argmax(1)
    return np.array([_formed_at(tuple(place[slot])) for place, slot in
                     zip(np.asarray(places, float).reshape(len(loudest), -1, 3), loudest)])


@lru_cache(maxsize=512)
def _formed_at(place):
    from widgets.spotify_visualizer.sphere_blocks import BLOCKS, VOICE_BLOCK_FLOATS, VoiceBlocks

    if place == (0.0, 0.0, 0.0):
        return (0.0,) * (BLOCKS * VOICE_BLOCK_FLOATS)
    voice = VoiceBlocks()
    voice.go_to(place)
    return voice.step(1.0)


def voice_hills(drives, places, directions, lights=None, blocks=None):
    """(frames, voxels) four times: how high the voice's blocks stand (1: a full one's peak), how much of each voxel is
    seen as the voice's, how far a patch there gives way to it, and how much of it the voice raises. ``places``: (frames,
    3 x places), where its phrases stand on the shell. ``lights``: every place's own light (``zone_lights``) where it is
    not its drive. ``blocks``: the blocks it is on (``voice_blocks``) where they are not the ones formed there."""
    from widgets.spotify_visualizer.sphere_blocks import BLOCKS, VOICE_BLOCK_FLOATS
    from widgets.spotify_visualizer.sphere_zones import (
        VOICE_PLACES, VOICE_QUIETS, VOICE_REACH, VOICE_RIM, VOICE_SHOWN, VOICE_WHOLE, VOICE_ZONES)

    drives = np.clip(np.asarray(drives, float), 0.0, 1.0)
    lights = drives if lights is None else np.clip(np.asarray(lights, float), 0.0, 1.0)
    places = np.asarray(places, float).reshape(len(drives), VOICE_PLACES, 3)
    quiets = np.zeros((len(drives), len(directions)))
    for index, zone in enumerate(VOICE_ZONES):
        drive = drives[:, zone, None]
        reach = VOICE_REACH[0] + (VOICE_REACH[1] - VOICE_REACH[0]) * drive
        apart = 1.0 + (places[:, index] ** 2).sum(1, keepdims=True) - 2.0 * places[:, index] @ directions.T
        dome = np.where(drive > 0.0, np.maximum(0.0, 1.0 - apart / reach ** 2), 0.0)
        quiets = np.maximum(quiets, smoothstep(*VOICE_RIM, dome) * smoothstep(0.0, VOICE_QUIETS, drive))
    blocks = settled_blocks(drives, places) if blocks is None else np.asarray(blocks, float)
    blocks = blocks.reshape(len(drives), BLOCKS, VOICE_BLOCK_FLOATS)
    here = np.einsum("fbx,vx->fbv", blocks[..., :3], directions) > 0.9995
    share, tall = (here * blocks[..., 3, None]).max(1), (here * blocks[..., 4, None]).max(1)
    voice = list(VOICE_ZONES)
    drive, light = drives[:, voice].max(1, keepdims=True), lights[:, voice].max(1, keepdims=True)
    whole = np.minimum(1.0, 2.0 * tall) * smoothstep(*VOICE_WHOLE, drive)
    return tall * drive, share * smoothstep(*VOICE_SHOWN, light), quiets, whole


def mounds(drives, places, directions, weights, blocks=None):
    """(frames, voxels) twice: how high the shell stands, in shell radii at the accepted Fragment Strength, and how much
    of each voxel the voice's hill raises (``moundField``)."""
    from widgets.spotify_visualizer.sphere_zones import PATCH_HEIGHT, PATCH_RISE, SHELL_ZONES, VOICE_HEIGHT

    stands = np.clip(np.asarray(drives, float)[:, :SHELL_ZONES], 0.0, 1.0) ** (4.0 * PATCH_RISE)
    voice, _own, quiets, whole = voice_hills(drives, places, directions, blocks=blocks)
    patches = stands @ weights.T ** 4 * (1.0 - quiets) ** 4 * PATCH_HEIGHT ** 4
    return (patches + (voice * VOICE_HEIGHT) ** 4) ** 0.25, whole


def hit_light(drives, places, directions, lights=None, blocks=None):
    """(frames, voxels): how much a hit lights each voxel, its own or a neighbour's (``moundField``'s third).
    ``lights``: every place's own light (``zone_lights``) where it is not its drive."""
    from widgets.spotify_visualizer.sphere_zones import HIT_REACH, HIT_SPILL, SHELL_ZONES, ZONE_DIRECTIONS

    drives = np.clip(np.asarray(drives, float), 0.0, 1.0)
    chord = np.sqrt(np.maximum(0.0, 2.0 - 2.0 * directions @ np.array(ZONE_DIRECTIONS).T))
    spill = HIT_SPILL * np.maximum(0.0, 1.0 - chord / HIT_REACH)
    share = spill + (1.0 - spill) * smoothstep(0.10, 0.55, zone_weights(directions))
    lights = drives if lights is None else np.clip(np.asarray(lights, float), 0.0, 1.0)
    lit = (lights[:, None, :SHELL_ZONES] * share).max(2)
    return lit * (1.0 - voice_hills(drives, places, directions, lights, blocks)[1])


def fragment_radial(drives, places, directions, weights, polarity, strength, growth=0.0, blocks=None):
    """(frames, voxels) radial travel of the fragmentation, in shell radii: the hills, on a ball grown by ``growth``."""
    from rendering.quick.visualizer.implementations.sphere_voxel import raises
    from widgets.spotify_visualizer.sphere_zones import MOUND_FOLLOW

    height, sung = mounds(drives, places, directions, weights, blocks)
    follow = np.where(polarity > 0.0, 1.0, MOUND_FOLLOW + (1.0 - MOUND_FOLLOW) * sung)
    return raises(strength) * (1.0 + np.reshape(growth, (-1, 1))) * height * follow


def sung_colour(seen, edge=0.0, sings=0.5, every=0.0, shown=1.0):
    """The colour of a block of the voice whose own is ``seen`` in the picture, ``sings`` how loud it sings there,
    ``every`` how much of the rainbow the ball shows at once, ``shown`` how far the block is the voice's (the shader's
    ``sungColour``)."""
    from widgets.spotify_visualizer.sphere_zones import (
        VOICE_ACROSS, VOICE_CLEARER, VOICE_COOL, VOICE_LIGHTER, VOICE_PALE_ACROSS, VOICE_PALE_EDGE, VOICE_PALE_FACE,
        VOICE_PALE_RAINBOW, VOICE_STANDS, VOICE_SURE, VOICE_TURN, VOICE_WARM, VOICE_WHITE,
    )

    seen, white = np.asarray(seen, float), np.array(VOICE_WHITE)
    lit = seen.max()
    hue = np.arctan2(np.sqrt(3.0) * (seen[1] - seen[2]), 2.0 * seen[0] - seen[1] - seen[2])
    turn = np.radians(VOICE_TURN) * np.clip(1.5 * np.sin(np.radians(VOICE_WARM) - hue), -1.0, 1.0)
    axis = np.full(3, 1.0 / np.sqrt(3.0))
    turned_to = seen * np.cos(turn) + np.cross(axis, seen) * np.sin(turn) + axis * (axis @ seen) * (1.0 - np.cos(turn))
    turned_to = np.maximum(turned_to, 0.0)
    turned_to *= lit / max(turned_to.max(), 0.001)
    out = lit * white + (turned_to - lit * white) * smoothstep(0.06, 0.24, (lit - seen.min()) / max(lit, 0.001))
    out *= 1.0 + VOICE_LIGHTER[0] + (VOICE_LIGHTER[1] - VOICE_LIGHTER[0]) * sings
    over = out.max()
    if over > 1.0:
        out = out / over + (1.0 - out / over) * 0.8 * (1.0 - 1.0 / over)
    pale = VOICE_PALE_FACE * (0.3 + 0.7 * sings)
    pale += (VOICE_PALE_RAINBOW - pale) * every
    hued = smoothstep(0.06, 0.24, (lit - seen.min()) / max(lit, 0.001))
    across = (1.0 - every) * hued * smoothstep(*VOICE_ACROSS, -np.cos(np.radians(VOICE_WARM) - hue))
    pale = max(pale, VOICE_PALE_ACROSS * across)
    cool = (1.0 - every) * hued * smoothstep(*VOICE_COOL, -np.cos(np.radians(VOICE_WARM) - hue))
    white = (white + (1.0 - white) * cool) * (1.0 - 0.22 * cool * (1.0 - sings) * (1.0 - edge))
    shade = min(1.0, 0.42 + 0.78 * lit) * (0.86 + 0.14 * sings)
    shade += (1.0 - shade) * 0.75 * edge
    warm = every * smoothstep(0.10, 0.70, np.cos(np.radians(VOICE_WARM) - hue)) * hued
    shade += (1.0 - shade) * VOICE_CLEARER * warm
    pale = max(pale, warm)
    tint = out / max(out.max(), 0.001)
    tint = tint + (white - tint) * max(0.72, VOICE_PALE_ACROSS * across)
    white = (white + (1.0 - white) * 0.8 * warm) * (1.0 + (shade - 1.0) * every)
    to = np.maximum(out, white) + (white - np.maximum(out, white)) * max(every, cool)
    voice = out + (to - out) * min(1.0, pale + VOICE_PALE_EDGE * edge)
    lacks = (1.0 - every) * np.clip(1.0 - (voice - seen) @ (0.2126, 0.7152, 0.0722) / VOICE_STANDS, 0.0, 1.0)
    bright = 0.74 + 0.2 * lit + 0.06 * sings
    sure = tint * (bright + (1.0 - bright) * edge)
    voice = voice + (np.maximum(voice, sure) - voice) * VOICE_SURE * lacks
    return seen + (voice - seen) * (shown + (1.0 - (1.0 - shown) ** 6 - shown) * max(warm, lacks, across))


def heap(lift, body, variation=0.0):
    """(ranks,) twice: how far out each block of one column stands and half its width, the block itself first and the
    ones under it after it (the shader's ``stands`` and ``halfExtent``), lifted ``lift`` radii on a ball grown to
    ``body``."""
    from widgets.spotify_visualizer.sphere_voxel_geometry import VOXEL_HALF_EXTENT, VOXEL_SHELL_RADIUS
    from widgets.spotify_visualizer.sphere_zones import BLOCK_GROWTH, FILL_BLOCKS, FILL_STANDS, FILL_WIDTH, MOUND_GROWTH

    rank = np.arange(FILL_BLOCKS + 1)
    stands = lift * np.array((1.0, *FILL_STANDS))
    half = VOXEL_HALF_EXTENT * (1.0 + variation) * (1.0 + BLOCK_GROWTH * (body - 1.0) + MOUND_GROWTH * stands)
    whole = FILL_WIDTH * 0.5 / VOXEL_SHELL_RADIUS * (body + stands)
    behind = 0.05 * np.clip(1.0 - 10.0 * lift, 0.0, 1.0) * (rank > 0)
    return body + stands - behind * body, np.where(rank > 0, whole, half)


def music_light(drives, places, directions, seeds, lights=None, blocks=None):
    """What the shader's lights read, (frames, voxels) each: the voice at a block's place, the voice everywhere (the
    core, the same for all), the highs' glint. ``lights``: as ``hit_light``."""
    from widgets.spotify_visualizer.sphere_zones import GLINT_BLOCKS, GLINT_LANES, SHELL_ZONES, ZONE_LANES

    lights = np.clip(np.asarray(drives if lights is None else lights, float), 0.0, 1.0)
    highs = np.clip(np.asarray(drives, float), 0.0, 1.0)[:, :SHELL_ZONES] * np.isin(np.array(ZONE_LANES[:SHELL_ZONES]), GLINT_LANES)
    own = np.mod(np.asarray(seeds)[:, None] * 91.7 + np.arange(SHELL_ZONES) * 0.618034, 1.0) >= 1.0 - GLINT_BLOCKS
    core = np.repeat(0.5 * lights[:, SHELL_ZONES:].max(1, keepdims=True), len(own), 1)
    return voice_hills(drives, places, directions, lights, blocks)[1], core, (highs[:, None] * own).max(2)


def own_share(seeds, salt):
    """A block's own number between 0 and 1 (the shader's ``ownShare``)."""
    return np.mod(np.asarray(seeds, float) * salt + salt * 0.137, 1.0)


def in_cohort(directions, seeds, cohort, amount):
    """The blocks a cohort breaks off or brings home (the shader's ``inCohort``)."""
    from widgets.spotify_visualizer.sphere_zones import FLOW_REACH, FLOW_SHARE, ZONE_DIRECTIONS

    fullness = float(np.clip(np.clip(cohort.density, 0.0, 1.0) * np.clip(amount, 0.25, 1.75), 0.0, 1.0))
    off = np.linalg.norm(directions - np.array(ZONE_DIRECTIONS[cohort.section]), axis=1)
    off = off / (FLOW_REACH[0] + (FLOW_REACH[1] - FLOW_REACH[0]) * fullness)
    drawn = np.mod(np.asarray(seeds, float) * 57.31 + cohort.lane * 0.618034, 1.0)
    return (off < 1.0) & (drawn < (FLOW_SHARE[0] + (FLOW_SHARE[1] - FLOW_SHARE[0]) * fullness) * (1.0 - 0.55 * off * off))


def cohort_flow(cohort, seeds):
    """(how far out each block is, how large it is there) of one cohort (the shader's ``particleFlow``); (0, 1) before a
    block sets off and once it is home, and for a copy that has gone (0, 0)."""
    from widgets.spotify_visualizer.sphere_zones import (
        FLOW_CRUMB, FLOW_HOMEWARD, FLOW_LATE, FLOW_OUT, FLOW_OWN, FLOW_SHRINKS)

    velocity = cohort.velocity_accent
    progress = np.clip(cohort.progress * (1.0 + FLOW_LATE) - FLOW_LATE * own_share(seeds, 131.7), 0.0, 1.0)
    far = cohort.strength * (FLOW_OWN[0] + (FLOW_OWN[1] - FLOW_OWN[0]) * own_share(seeds, 73.9))
    under_way = (progress > 0.0) & (progress < 1.0)
    if cohort.outtake:
        far = far * (1.0 - (1.0 - progress) ** (1.7 + 0.7 * velocity))
        size = smoothstep(0.0, 0.06, progress) * (1.0 - (np.maximum(progress - FLOW_SHRINKS, 0.0) / (1.0 - FLOW_SHRINKS)) ** 3)
        return np.where(under_way, far, 0.0), np.where(under_way & (size >= FLOW_CRUMB), size, 0.0)
    home = np.maximum(progress - FLOW_OUT, 0.0) / (1.0 - FLOW_OUT)
    gentle = home * home * (3.0 - 2.0 * home)
    travel = gentle + (1.0 - (1.0 - home) ** 1.7 - gentle) * 0.18 * velocity
    bounce = 0.15 * cohort.vocal_bounce * np.exp(-((home - 0.70) / 0.115) ** 2)
    far = far * FLOW_HOMEWARD * smoothstep(0.0, FLOW_OUT, progress) * np.clip(1.0 - travel + bounce, 0.0, 1.0)
    return np.where(under_way, np.maximum(far, 1.0e-5), 0.0), np.ones_like(progress)


def turned(phases, directions, parameters):
    """(frames, voxels, 3): the shell's directions as the camera sees them (the shader's ``rotation`` and view pose)."""
    from widgets.spotify_visualizer.sphere_zones import SPIN_AXES, SPIN_DEFAULT

    angles = np.asarray(phases, float)[:, None] * np.array(SPIN_AXES.get(parameters["sphere_spin_direction"], SPIN_DEFAULT))
    x, y, z = np.broadcast_to(directions.T[:, None], (3, len(angles), len(directions)))

    def spin(first, second, angle):
        c, s = np.cos(angle)[:, None], np.sin(angle)[:, None]
        return first * c - second * s, first * s + second * c
    y, z = spin(y, z, angles[:, 0])
    z, x = spin(z, x, angles[:, 1])
    x, y = spin(x, y, angles[:, 2])
    turn = np.full(len(angles), float(parameters.get("sphere_turn", 0.0)) * np.pi)
    tilt = np.full(len(angles), float(parameters.get("sphere_tilt", 0.0)) * np.pi / 2.0)
    y, z = spin(y, z, tilt)
    z, x = spin(z, x, turn)
    return np.stack((x, y, z), -1)


def tracer_head(states):
    """(frames, 3): where on the shell the first of the tracer's blocks is (the last one while it is out)."""
    out, last = [], (0.0, 0.0, 1.0)
    for state in states:
        last = state.tracer_blocks[:3] or last
        out.append(last)
    return np.array(out, float)


def tracer_measures(states, heads=None) -> dict:
    """The tracer's travel while it is lit: its speed in the picture (degrees a second), the longest it stays within 20
    degrees of one place of the picture, usual and at worst, and the share of the ball its head passes over."""
    heads = tracer_head(states) if heads is None else heads
    seen = np.array([turned([state.rotation_phase], head[None], state.parameters)[0, 0] for state, head in zip(states, heads)])
    lit = np.array([state.tracer_drive for state in states]) > 0.12
    if lit.sum() < 20:
        return {"tracer_speed": 0.0, "tracer_stay": 0.0, "tracer_stay_max": 0.0, "tracer_blocks": 0.0}
    speed = np.degrees(np.arccos(np.clip((seen[9:] * seen[:-9]).sum(1), -1.0, 1.0))) / (9 * FRAME_S)
    stays, index = [], 0
    while index < len(seen):
        last = index
        while last < len(seen) and lit[last] and seen[last] @ seen[index] > np.cos(np.radians(20.0)):
            last += 1
        if last > index:
            stays.append((last - index) * FRAME_S)
        index = max(last, index + 1)
    _centres, directions, _seeds, _polarity = shell()
    passed = (directions @ heads[lit][::4].T > np.cos(0.17)).any(1)
    return {"tracer_speed": float(np.median(speed[lit[9:]])), "tracer_stay": float(np.median(stays)),
            "tracer_stay_max": max(stays), "tracer_blocks": float(passed.mean())}


def eased_travel(travel, body, toward, seeds, room, perspective):
    """The shader's ``easedTravel``: ``room`` (left, top, right, bottom) in shell radii."""
    from rendering.gl_programs.scene3d import SCENE3D_SPHERE_CAMERA_DISTANCE
    from widgets.spotify_visualizer.sphere_zones import (
        ROOM_FACING, ROOM_LEAST, ROOM_MARGIN, ROOM_NEAR, ROOM_OWN)

    side = np.stack((np.where(toward[..., 0] > 0.0, room[2], room[0]),
                     np.where(toward[..., 1] > 0.0, room[1], room[3])), -1) - ROOM_MARGIN
    edge = 1.0 / np.maximum(np.linalg.norm(toward[..., :2] / np.maximum(side, 1.0e-3), axis=-1)
                            + toward[..., 2] * perspective / SCENE3D_SPHERE_CAMERA_DISTANCE, 1.0e-3)
    facing = perspective * smoothstep(*ROOM_FACING, toward[..., 2])
    left = np.maximum(np.minimum((ROOM_OWN + (1.0 - ROOM_OWN) * seeds) * edge - body, 8.0 + (ROOM_NEAR - 8.0) * facing), ROOM_LEAST)
    return _eased_into(travel, left)


def _eased_into(travel, room):
    from widgets.spotify_visualizer.sphere_zones import ROOM_FREE

    free = ROOM_FREE * room
    beyond = free + (room - free) * (1.0 - np.exp(np.minimum(0.0, free - travel) / (room - free)))
    return np.where(travel <= free, travel, beyond)


def flight_travel(travel, start, way, corner, seeds, room, perspective):
    """The shader's ``flightTravel``: how far a block that wants ``travel`` flies from ``start`` along ``way`` (camera
    space), its corners ``corner`` from its middle, in a picture that ends at ``room`` (as for ``eased_travel``)."""
    from rendering.gl_programs.scene3d import SCENE3D_SPHERE_CAMERA_DISTANCE
    from widgets.spotify_visualizer.sphere_zones import FLOW_CLEAR, FLOW_TURNS, ROOM_FACING, ROOM_NEAR

    near, left, top, right, bottom = perspective / SCENE3D_SPHERE_CAMERA_DISTANCE, *room
    ahead = start[..., :2] + way[..., :2]
    side = np.array((left, bottom)) + (np.array((right, top)) - np.array((left, bottom))) * smoothstep(-0.3, 0.3, ahead)
    side = np.maximum(side - FLOW_CLEAR, 1.0e-3)
    length = np.maximum(np.linalg.norm(ahead, axis=-1, keepdims=True), 1.0e-3)
    opened = 1.0 - start[..., 2] * near - corner * np.sqrt(((ahead / (length * side)) ** 2).sum(-1) + near * near)
    at, goes, closes = start[..., :2] / side, way[..., :2] / side, way[..., 2] * near
    a, b = (goes * goes).sum(-1) - closes ** 2, (at * goes).sum(-1) + opened * closes
    c = np.minimum((at * at).sum(-1) - opened ** 2, 0.0)
    edge = np.where(opened <= 0.0, 0.0, -c / np.maximum(b + np.sqrt(np.maximum(b * b - a * c, 0.0)), 1.0e-3))
    facing = perspective * smoothstep(*ROOM_FACING, way[..., 2])
    return _eased_into(travel, np.maximum(np.minimum((FLOW_TURNS + (1.0 - FLOW_TURNS) * seeds) * edge,
                                                     8.0 + (ROOM_NEAR - 8.0) * facing), 0.02))


def projected(distance, toward, perspective):
    """(x and y in shell radii as drawn, the camera's w): a block at ``distance`` along ``toward``."""
    from rendering.gl_programs.scene3d import SCENE3D_SPHERE_CAMERA_DISTANCE

    w = 1.0 - distance * toward[..., 2] * perspective / SCENE3D_SPHERE_CAMERA_DISTANCE
    return distance[..., None] * toward[..., :2] / w[..., None], w


#: The room around the ball: the card with Scene Overflow (the scene target's end), the card alone, Expanded.
ROOMS = {"overflow": 3.67, "card": 0.5 / 0.215, "expanded": 0.5 / 0.171}


class Surface:
    """The shell's motion over a run of frames: ``radial`` (fragmentation plus intake) and ``alpha``, (frames, voxels).
    ``fragments`` is what the zones ask for; ``radial`` what is drawn, eased before the picture's edge (``eased``)."""

    def __init__(self, states, *, body_ceiling=None, eased=True):
        from widgets.spotify_visualizer.sphere_frame_runtime import body_top

        self.centres, self.directions, seeds, polarity = shell()
        parameters = states[0].parameters
        strength = float(parameters["sphere_fragment_strength"])
        scale = 0.88 + 0.42 * float(np.clip(parameters["sphere_particle_distance"], 0.0, 4.5))
        amount = float(parameters["sphere_particle_amount"])
        weights = zone_weights(self.directions)
        self.drives = np.array([state.section_drives for state in states])
        self.toward = turned([state.rotation_phase for state in states], self.directions, parameters)
        self.places = np.array([state.voice_places for state in states])
        self.blocks = np.array([state.voice_blocks or NO_VOICE for state in states])
        self.zone_lights = np.array([state.zone_lights or state.section_drives for state in states])
        self.fragments = fragment_radial(self.drives, self.places, self.directions, weights, polarity, strength,
                                         [state.size_pulse for state in states], self.blocks)
        self.lights = music_light(self.drives, self.places, self.directions, seeds, self.zone_lights, self.blocks)
        self.flow = np.zeros_like(self.fragments)
        self.alpha = np.ones_like(self.fragments)
        if bool(parameters["sphere_fade_incoming_blocks"]):
            for index, state in enumerate(states):
                for cohort in state.particle_cohorts:
                    if cohort.outtake:                       # copies: the ball under them is whole and stands still
                        continue
                    travel, size = cohort_flow(cohort, seeds)
                    mine = in_cohort(self.directions, seeds, cohort, amount) & (travel > 0.0)
                    mine &= (self.flow[index] == 0.0) | (travel * scale < self.flow[index])
                    self.flow[index][mine], self.alpha[index][mine] = (travel * scale)[mine], size[mine]
            self.flow *= np.maximum(0.0, 1.0 - 2.0 * voice_share(self.blocks, self.directions))     # the voice's are at home
        self.size = np.array([state.size_pulse for state in states])
        self.body = np.linalg.norm(self.centres, axis=1) * (1.0 + self.size[:, None])
        self.perspective = float(parameters["sphere_perspective_strength"])
        asked = self.fragments + self.flow
        self.by_room = {name: asked if not eased else
                        eased_travel(asked, self.body, self.toward, seeds, (room,) * 4, self.perspective)
                        for name, room in ROOMS.items()}
        self.radial = self.by_room["overflow"]
        self.size_ceiling = body_top(parameters["sphere_size_response"]) if body_ceiling is None else body_ceiling
        self.tracer = np.array([state.tracer_drive for state in states])
        self.tracer_travel = tracer_measures(states)
        self.hits_light = hit_light(self.drives, self.places, self.directions, self.zone_lights, self.blocks)


# ------------------------------------------------------------------------------------------------- the song's own facts

def smooth(values, sigma):
    reach = int(np.ceil(3 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.pad(np.asarray(values, float), reach, mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def onsets(level, threshold):
    """Frames where ``level`` starts a rise of at least ``threshold`` (found with hindsight)."""
    eased = smooth(level, 1.2)
    found, index, count = [], 1, len(eased)
    while index < count - 1:
        if eased[index + 1] > eased[index]:
            start = index
            while index < count - 1 and eased[index + 1] > eased[index]:
                index += 1
            rise = eased[index] - eased[start]
            if rise >= threshold and index - start <= 14:
                begun = start + int(np.argmax(eased[start:index + 1] - eased[start] >= 0.15 * rise))
                if not found or begun - found[-1] >= 9:
                    found.append(begun)
        index += 1
    return np.array(found, int)


def pcm_bands(history) -> tuple[float, float]:
    """(voice 300-3400 Hz over the newest 1024 samples, bass 30-150 Hz over the newest 2048) of a frame's own PCM,
    log1p of the energy (guide section 2C's reference, on a shorter window: 21 ms of delay less)."""
    if history is None:
        return 0.0, 0.0
    pcm = np.frombuffer(history.pcm_f32le, dtype="<f4")
    if len(pcm) < 2048:
        return 0.0, 0.0
    out = []
    for low, high, count in ((300.0, 3400.0, 1024), (30.0, 150.0, 2048)):
        power = np.abs(np.fft.rfft(pcm[-count:] * np.hanning(count))) ** 2
        freqs = np.fft.rfftfreq(count, 1.0 / history.sample_rate)
        out.append(float(np.log1p(power[(freqs >= low) & (freqs <= high)].sum())))
    return tuple(out)


def song_facts(ticks, pcm=None):
    """``ticks``: one (spectrum, loudness) per frame; ``pcm``: one ``pcm_bands`` per frame (the vocal score)."""
    width = max(len(spectrum) for spectrum, _loud in ticks)
    spectrum = np.array([s if len(s) == width else (0.0,) * width for s, _loud in ticks])
    loud = np.array([loud for _s, loud in ticks])
    parts = {}
    for name, low, high, threshold in PARTS:
        level = spectrum[:, int(low * width):max(int(low * width) + 1, int(high * width))].mean(1)
        parts[name] = (level, onsets(level, threshold))
    return {"loud": loud, "envelope": smooth(loud, 4.0), "parts": parts, "pcm": None if pcm is None else np.array(pcm)}


# ---------------------------------------------------------------------------------------------------------- the measures

def _groups(moved, adjacency):
    """The sizes of the separate places (two voxels or more) the moved voxels form."""
    left, sizes = set(np.flatnonzero(moved)), []
    while left:
        stack, size = [left.pop()], 0
        while stack:
            size += 1
            near = adjacency[stack.pop()] & left
            left -= near
            stack.extend(near)
        if size >= 2:
            sizes.append(size)
    return sizes


def _runs(mask):
    longest = current = 0
    for value in mask:
        current = current + 1 if value else 0
        longest = max(longest, current)
    return longest * FRAME_S


def _lags(marks, radial, shift=0, reach=18):
    """Frames from each onset until the surface answers it (None: not within 0.2 s)."""
    out = []
    for mark in marks + shift:
        if mark < 1 or mark + reach >= len(radial):
            continue
        risen = (np.abs(radial[mark:mark + reach]) - np.abs(radial[mark - 1])).max(1) > ANSWER
        out.append(int(np.argmax(risen)) if risen.any() else None)
    return out


def _locked(marks, rise, reach=27):
    """(reaction, ms to half of it): the surface's outward motion averaged over every onset, its peak over the
    motion's own mean (1: moves no more at an onset than at any other time)."""
    marks = [m for m in marks if 9 <= m < len(rise) - reach]
    if not marks or rise.mean() <= 0.0:
        return 0.0, float("nan")
    trace = np.mean([rise[m - 9:m + reach] for m in marks], axis=0) / rise.mean()
    rest, after = float(np.median(trace[:9])), trace[9:]
    peak = int(np.argmax(after))
    level = rest + 0.5 * (after[peak] - rest)
    return float(after[peak]), int(np.argmax(after >= level)) * 1000.0 * FRAME_S


def _follow_lag(signal, motion, reach=27):
    """(best correlation, its lag in ms) of a surface motion behind a signal."""
    fits = [np.corrcoef(signal[:len(signal) - k], motion[k:])[0, 1] for k in range(reach)]
    return float(np.max(fits)), int(np.argmax(fits)) * 1000.0 * FRAME_S


def vocal_measures(size, pcm) -> dict:
    """The voice's own places: the quarter of the ball as the viewer sees it (``in_the_picture``) that follows the PCM voice best (found per song with
    hindsight, the same way whatever the zones are), scored on the voice and while the bass is loud."""
    voice, bass = smooth(pcm[:, 0], 4.0), smooth(pcm[:, 1], 4.0)
    moved = np.array([smooth(column, 4.0) for column in size.T])
    lagged = 4
    fit = np.array([np.corrcoef(voice[:-lagged], column[lagged:])[0, 1] if column.std() > 1e-6 else -1.0
                    for column in moved])
    own = np.argsort(fit)[-(size.shape[1] // 4):]
    place = moved[own].mean(0)
    out = {}
    out["voice_r"], out["voice_ms"] = _follow_lag(voice, place)
    onset = onsets(pcm[:, 0], 0.9)
    out["voice_onset"], out["voice_onset_ms"] = _locked(onset, np.maximum(0.0, np.gradient(size[:, own].mean(1))))
    loud = bass >= np.percentile(bass, 67)
    out["voice_r_bass"] = float(np.corrcoef(voice[:-lagged][loud[:-lagged]], place[lagged:][loud[:-lagged]])[0, 1])
    out["voice_move_bass"] = _contrast(place[loud])
    clean = place[lagged:] - np.polyval(np.polyfit(bass[:-lagged], place[lagged:], 1), bass[:-lagged])
    rest = voice[:-lagged] - np.polyval(np.polyfit(bass[:-lagged], voice[:-lagged], 1), bass[:-lagged])
    out["voice_r_free"] = float(np.corrcoef(rest, clean)[0, 1])
    return out


def in_the_picture(values, toward):
    """(frames, voxels) of the shell -> the same at places that stand still in the picture: the shell's own directions
    held against the camera, each taking the voxel nearest to it in that frame."""
    held = toward[0]
    return np.array([row[np.argmax(held @ seen.T, axis=1)] for row, seen in zip(values, toward)])


def _contrast(values):
    return float(np.percentile(values, 90) - np.percentile(values, 10))


def measure(surface: Surface, facts) -> dict:
    radial = surface.fragments
    size = np.abs(radial)
    frames = len(radial)
    centres = surface.centres * 5.0
    distance = np.linalg.norm(centres[:, None] - centres[None], axis=2)
    adjacency = [set(np.flatnonzero((row > 0) & (row < 1.8))) for row in distance]
    # Reactions: the moments the most voxels are on their way out (their travel over the next 0.1 s).
    ahead = size[9:] - size[:-9]
    rising = (ahead > MOVED).sum(1)
    peaks = [i for i in range(2, len(rising) - 2) if rising[i] >= 2 and rising[i] == rising[max(0, i - 7):i + 8].max()
             and rising[i] > rising[i - 1]]
    area = [rising[i] / size.shape[1] for i in peaks]
    places = [_groups(ahead[i] > MOVED, adjacency) for i in peaks]
    largest = [max(sizes, default=0) / size.shape[1] for sizes in places]
    seconds = frames * FRAME_S
    out = {"reactions_per_s": len(peaks) / seconds,
           "area_median": float(np.median(area)) if area else 0.0,
           "area_p95": float(np.percentile(area, 95)) if area else 0.0,
           "places": float(np.mean([len(sizes) for sizes in places])) if places else 0.0,
           "largest_median": float(np.median(largest)) if places else 0.0,
           "largest_p95": float(np.percentile(largest, 95)) if places else 0.0,
           "surface_in_motion": float((size > MOVED).mean()),
           "surface_visited": float(((size > 2 * MOVED).mean(0) > 0.02).mean())}
    # The song's onsets.
    lags, chance, by_part = [], [], {}
    for name, (_level, marks) in facts["parts"].items():
        mine = _lags(marks, surface.radial)
        lags += mine
        chance += _lags(marks, surface.radial, shift=33)
        got = [v for v in mine if v is not None]
        by_part[name] = [len(mine), len(got) / max(1, len(mine)), float(np.median(got)) * 1000 * FRAME_S if got else None]
    got = [v for v in lags if v is not None]
    out.update(onsets=len(lags), answered=len(got) / max(1, len(lags)),
               by_chance=sum(v is not None for v in chance) / max(1, len(chance)),
               lag_ms=float(np.median(got)) * 1000 * FRAME_S if got else float("nan"),
               lag_p90_ms=float(np.percentile(got, 90)) * 1000 * FRAME_S if got else float("nan"), parts=by_part)
    rise = np.maximum(0.0, np.gradient(size.mean(1)))
    marks = np.sort(np.concatenate([marks for _level, marks in facts["parts"].values()]))
    out["locked"], out["locked_ms"] = _locked(marks, rise)
    if facts.get("pcm") is not None:
        out.update(vocal_measures(in_the_picture(size, surface.toward), facts["pcm"]))
    # The light of the hits: how it swells after the song's onsets, and the most a block gains in a frame.
    out["lit_x"], out["lit_ms"] = _locked(marks, np.maximum(0.0, np.gradient(surface.hits_light.mean(1))), reach=36)
    out["lit_step"] = float(np.diff(surface.hits_light, axis=0).max())
    out.update(surface.tracer_travel)
    # The lights (Inner Glow, Edge Glints): the core against the song's voice, the glints against its highs.
    if facts.get("pcm") is not None:
        core, glint = surface.lights[1][:, 0], surface.lights[2].mean(1)
        out["core_r"], out["core_ms"] = _follow_lag(smooth(np.array(facts["pcm"])[:, 0], 4.0), smooth(core, 4.0))
        highs = facts["parts"]["high"][1]
        out["glint_x"], out["glint_ms"] = _locked(highs, np.maximum(0.0, np.gradient(glint)))
        out["glint_step"], out["core_step"] = float(np.diff(glint).max()), float(np.abs(np.diff(core)).max())
    # The falls: after a loudness crest, when the surface's own crest passes.
    mean = smooth(size.mean(1), 1.0)
    whole = smooth(np.maximum(size, 0.0).mean(1) + surface.size, 1.0)       # the body with them: what is seen
    envelope, falls, seen_falls = facts["envelope"], [], []
    for i in range(20, frames - 40):
        if envelope[i] == envelope[i - 12:i + 13].max() and envelope[i] - envelope[i:i + 36].min() > 0.3 * envelope[i]:
            window = mean[i - 9:i + 28]
            if window.max() > 0.01:
                falls.append(int(np.argmax(window)) - 9)
            seen_falls.append(int(np.argmax(whole[i - 9:i + 28])) - 9)
    out["falls"] = len(falls)
    out["seen_fall_ms"] = float(np.median(seen_falls)) * 1000 * FRAME_S if seen_falls else float("nan")
    # Crests met: the seen one within a tenth of a second of the song's.
    out["crests_met"] = float(np.mean([abs(lag) <= 9 for lag in seen_falls])) if seen_falls else float("nan")
    out["fall_ms"] = float(np.median(falls)) * 1000 * FRAME_S if falls else float("nan")
    flux = np.maximum(0.0, np.gradient(envelope))
    motion = np.maximum(0.0, np.gradient(mean))
    lead = [np.corrcoef(flux[:frames - k], motion[k:])[0, 1] for k in range(0, 23)]
    out["follows"], out["follows_ms"] = float(np.max(lead)), float(np.argmax(lead)) * 1000 * FRAME_S
    ebb, sink = np.maximum(0.0, -np.gradient(envelope)), np.maximum(0.0, -np.gradient(mean))
    out["ebbs"], out["ebbs_ms"] = _follow_lag(ebb, sink)
    # Ceilings.
    # A zone is held high within 10% of the highest drive this song reached, wherever its limit lies; the body
    # is parked where it spends the most time (``PARKED`` wide), ceiling or not.
    pinned = surface.drives >= CEILING * surface.drives.max()
    parked = np.histogram(surface.size, bins=np.arange(0.0, surface.size_ceiling + PARKED, PARKED))[0].max() / frames
    # At the song's crests (its loudest twentieth) against its quietest fifth.
    crest, calm = envelope >= np.percentile(envelope, 95), envelope <= np.percentile(envelope, 20)
    out.update(body_crest=float(surface.size[crest].mean()), body_calm=float(surface.size[calm].mean()),
               travel_crest=float(size[crest].mean()), travel_calm=float(size[calm].mean()))
    out["body_follows"], out["body_follows_ms"] = _follow_lag(envelope, surface.size, reach=90)
    # The shell's outline: how far its outermost twentieth stands, the body with it.
    outline = smooth(np.percentile(surface.body + surface.radial, 95, axis=1), 2.0)
    # A block in sight whose middle the picture's edge has reached, and how large the nearest one is drawn.
    seen = surface.alpha > 0.15
    for name, room in ROOMS.items():
        place, w = projected(surface.body + surface.by_room[name], surface.toward, surface.perspective)
        out[f"cut_{name}"] = float(((np.abs(place).max(-1) > room - 0.1) & seen).any(1).mean())
        if name == "overflow":
            out["near_p99"] = float(np.percentile(np.where(seen, 1.0 / w, 1.0).max(1), 99))
    out["reach_follows"], out["reach_follows_ms"] = _follow_lag(envelope, outline)
    out["reach_calm"] = float(outline[envelope <= np.percentile(envelope, 33)].mean())
    out["reach_crest"] = float(outline[envelope >= np.percentile(envelope, 90)].mean())
    held = [_runs(column > HELD) for column in surface.drives.T]
    out["held_s"], out["held_places"] = max(held), float((surface.drives > HELD).sum(1).mean())
    out.update(body_parked=float(parked), zone_max=float(surface.drives.max()), zone_pinned=float(pinned.any(1).mean()),
               zone_pinned_run_s=max(_runs(column) for column in pinned.T),
               body_pinned=float((surface.size >= CEILING * surface.size_ceiling).mean()),
               body_pinned_run_s=_runs(surface.size >= CEILING * surface.size_ceiling),
               body_p10=float(np.percentile(surface.size, 10)), body_p90=float(np.percentile(surface.size, 90)),
               tracer_pinned=float((surface.tracer >= CEILING).mean()))
    # Distinctness: fixed probe patches (the lattice's 26 principal directions), whatever the zones are.
    probes = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if x or y or z], float)
    probes /= np.linalg.norm(probes, axis=1, keepdims=True)
    near = (surface.directions @ probes.T) > 0.94
    patches = np.array([size[:, column].mean(1) for column in near.T])
    live = patches.std(1) > 1e-6
    together = np.corrcoef(patches[live]) if live.sum() > 1 else np.ones((1, 1))
    apart = (probes[live] @ probes[live].T) < 0.3
    out["alike"] = float(together[apart].mean()) if apart.any() else 1.0
    rises = [np.maximum(0.0, np.gradient(smooth(level, 1.5))) for level, _marks in facts["parts"].values()]
    own = []
    for patch in patches[live]:
        moving = np.maximum(0.0, np.gradient(patch))
        fits = sorted(max(np.corrcoef(rise[:frames - k], moving[k:])[0, 1] for k in range(1, 12)) for rise in rises)
        own.append(fits[-1] - np.mean(fits[:-1]))
    out["own_band"] = float(np.mean(own)) if own else 0.0
    # Late against early.
    third = frames // 3
    out["late"] = _contrast(mean[-third:]) / max(1e-9, _contrast(mean[:third]))
    out["song_late"] = _contrast(envelope[-third:]) / max(1e-9, _contrast(envelope[:third]))
    # Smoothness: what is seen. A piece on its way home appears out there anew, while its place on the ball stays filled.
    launched = (surface.flow[1:] > 0.2) & (surface.flow[:-1] < 0.1)
    seen = (np.minimum(surface.alpha[1:], surface.alpha[:-1]) > 0.10) & ~launched
    steps = np.abs(np.diff(surface.radial, axis=0)) * seen
    jerk = np.abs(np.diff(surface.fragments, n=3, axis=0))
    out.update(step_max=float(steps.max()), step_p999=float(np.percentile(steps, 99.9)),
               jerk_p999=float(np.percentile(jerk, 99.9)), pop_max=float((np.abs(np.diff(surface.alpha, axis=0)) * ~launched).max()),
               travel_p99=float(np.percentile(size, 99)), travel_mean=float(size.mean()))
    return out


ROWS = (("reactions_per_s", "reactions/s", "{:.1f}"), ("area_median", "area per reaction, median", "{:.1%}"),
        ("area_p95", "area per reaction, p95", "{:.1%}"), ("places", "separate places", "{:.1f}"),
        ("largest_median", "largest single place, median", "{:.1%}"), ("largest_p95", "  its p95", "{:.1%}"),
        ("surface_in_motion", "surface in motion", "{:.1%}"), ("surface_visited", "surface visited", "{:.0%}"),
        ("answered", "onsets answered", "{:.0%}"), ("by_chance", "  answered by chance", "{:.0%}"),
        ("lag_ms", "onset lag, median ms", "{:.0f}"), ("lag_p90_ms", "onset lag, p90 ms", "{:.0f}"),
        ("locked", "reaction at an onset (x mean)", "{:.2f}"), ("locked_ms", "  ms to half of it", "{:.0f}"),
        ("voice_r", "voice places follow voice (r)", "{:.2f}"), ("voice_ms", "  at a lag of ms", "{:.0f}"),
        ("voice_onset", "voice places at its onsets (x)", "{:.2f}"), ("voice_onset_ms", "  ms to half of it", "{:.0f}"),
        ("voice_r_bass", "  r while the bass is loud", "{:.2f}"), ("voice_r_free", "  r with the bass removed", "{:.2f}"),
        ("voice_move_bass", "  their motion then (radii)", "{:.3f}"),
        ("follows", "follows the loudness (r)", "{:.2f}"), ("follows_ms", "  at a lag of ms", "{:.0f}"),
        ("ebbs", "falls as the loudness falls (r)", "{:.2f}"), ("ebbs_ms", "  at a lag of ms", "{:.0f}"),
        ("fall_ms", "crest behind the song's, ms", "{:.0f}"),
        ("seen_fall_ms", "  with the body, ms", "{:.0f}"), ("crests_met", "  within 0.1 s of it", "{:.0%}"),
        ("zone_max", "highest zone drive", "{:.2f}"),
        ("zone_pinned", "a zone near that height", "{:.1%}"),
        ("zone_pinned_run_s", "  longest stretch of one s", "{:.2f}"),
        ("body_pinned", "body at its ceiling", "{:.1%}"), ("body_pinned_run_s", "  longest stretch s", "{:.2f}"),
        ("body_parked", "body parked at one size", "{:.1%}"),
        ("body_p10", "body growth p10", "{:.3f}"), ("body_p90", "body growth p90", "{:.3f}"),
        ("body_calm", "  in the quietest fifth", "{:.3f}"), ("body_crest", "  at the loudest twentieth", "{:.3f}"),
        ("body_follows", "body follows the loudness (r)", "{:.2f}"), ("body_follows_ms", "  at a lag of ms", "{:.0f}"),
        ("travel_calm", "travel in the quietest fifth", "{:.3f}"),
        ("travel_crest", "  at the loudest twentieth", "{:.3f}"),
        ("reach_calm", "outline in the quieter third", "{:.2f}"), ("reach_crest", "  in the loudest tenth", "{:.2f}"),
        ("reach_follows", "outline follows loudness (r)", "{:.2f}"), ("reach_follows_ms", "  at a lag of ms", "{:.0f}"),
        ("held_s", "a place out without a rest, s", "{:.1f}"), ("held_places", "places out at a time", "{:.1f}"),
        ("cut_overflow", "a block cut, Scene Overflow", "{:.1%}"), ("cut_card", "  kept to the card", "{:.1%}"),
        ("cut_expanded", "  Expanded", "{:.1%}"), ("near_p99", "nearest block's size, p99 (x)", "{:.2f}"),
        ("core_r", "core light follows voice (r)", "{:.2f}"), ("core_ms", "  at a lag of ms", "{:.0f}"),
        ("core_step", "  largest change in a frame", "{:.3f}"),
        ("glint_x", "glints at the highs' onsets (x)", "{:.2f}"), ("glint_ms", "  ms to half of it", "{:.0f}"),
        ("lit_x", "hits' light at an onset (x mean)", "{:.2f}"), ("lit_ms", "  ms to half of it", "{:.0f}"),
        ("lit_step", "  most a block gains in a frame", "{:.3f}"),
        ("tracer_pinned", "tracer at its ceiling", "{:.1%}"),
        ("tracer_speed", "tracer in the picture, deg/s", "{:.0f}"),
        ("tracer_stay", "  s within 20 deg of a place", "{:.2f}"), ("tracer_stay_max", "  the longest", "{:.2f}"),
        ("tracer_blocks", "  share of the ball it passes", "{:.0%}"),
        ("alike", "distant places alike (r)", "{:.2f}"), ("own_band", "keeps to its own band (dr)", "{:.3f}"),
        ("late", "late/early contrast", "{:.2f}"), ("song_late", "  the song's own", "{:.2f}"),
        ("step_max", "largest voxel step", "{:.3f}"), ("step_p999", "voxel step p99.9", "{:.3f}"),
        ("jerk_p999", "jerk p99.9", "{:.3f}"), ("pop_max", "largest opacity step", "{:.2f}"),
        ("travel_mean", "mean travel (radii)", "{:.3f}"), ("travel_p99", "travel p99 (radii)", "{:.2f}"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clip", type=Path, nargs="+", required=True, help="schema 2 recordings (.jsonl)")
    parser.add_argument("--preset", type=int, default=1, help="the curated preset's index")
    parser.add_argument("--recorded-lanes", action="store_true",
                        help="the lanes as they were recorded, not today's production DSP on the recording's PCM")
    parser.add_argument("--json", type=Path, help="write the measures here (under .artifacts/evidence)")
    args = parser.parse_args()
    from PySide6.QtCore import QCoreApplication

    QCoreApplication.instance() or QCoreApplication([])
    from tools import artifact_paths
    from widgets.spotify_visualizer.feature_frame import load_jsonl
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine, ReplayBeatEngine

    from .driver import replay_clip

    output = None if args.json is None else artifact_paths.checked_output(args.json)
    found = {}
    for path in args.clip:
        clip = load_jsonl(path)
        heard: list = []

        class Engine(ReplayBeatEngine if args.recorded_lanes else ProductionLaneEngine):
            def accept_feature_frame(self, feature):
                accepted = super().accept_feature_frame(feature)
                heard.append((tuple(self.get_pre_agc_analysis_spectrum()), self.get_musical_level()[0]))
                return accepted

        series = replay_clip(clip, "sphere", preset=args.preset, engine_class=Engine)["logical_series"]
        facts = song_facts(heard,
                           [pcm_bands(frame.capture_history) for frame in clip.frames])
        found[path.stem] = measure(Surface([logical.mode_state for logical in series]), facts)
        print(f"== {path.stem}")
        for key, label, form in ROWS:
            print(f"  {label:30s} {form.format(found[path.stem][key])}")
    if output is not None:
        output.write_text(json.dumps(found, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
