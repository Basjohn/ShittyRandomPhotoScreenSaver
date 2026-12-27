"""Activation-fenced authored state for Extruded Bubble: its own simulation, advanced in the mode's logical capture.

Each capture passes the logical time, the activation and source identities, the body bands and the onsets the engine published since ``onset_serial`` (each ``MusicalOnset`` is taken exactly once, by
serial, however the analysis and logical cadences relate). dt is the logical time since the previous capture; a new
activation, a source that is not ready, or a clock that goes back starts the simulation over or holds it silent.
Nothing here touches Qt or GL.
"""
from __future__ import annotations

import math
from dataclasses import replace
from operator import is_, itemgetter

from core.abyssal_lanterns import LanternClock, LanternControls
from core.extruded_ice import IceClock, IceControls
from core.constants.extruded_bubble_world import WATER_SURFACE_Y, WORLD_CENTER, WORLD_HALF
from core.settings.visualizer_paths import admit_path, direction_of
from widgets.spotify_visualizer.extruded_bubble_geometry import scene_track_length
from widgets.spotify_visualizer.extruded_bubble_lens import Eye
from widgets.spotify_visualizer.extruded_bubble_simulation import (
    ExtrudedBubbleControls,
    ExtrudedBubbleSimulation,
    ExtrudedBubbleSnapshot,
    MusicInput,
)
from widgets.spotify_visualizer.frame_runtime_lifecycle import RetirableFrameRuntime, retirement_fenced
from widgets.spotify_visualizer.render_state import FrozenFieldsMemo, strictly_equal_render_value
from widgets.spotify_visualizer.transient_bus import musical_weight

# The largest step one capture may take (a stalled clock never leaps the population).
MAX_STEP_SECONDS = 0.1
# Settings units -> simulation units: speed (authored normalized length/s; simulation converts once to physical world units); breathing/pulse are authored reaction strengths.
# EB's existing fixed-scale body feed supplies both breathing and passage; no new DSP.
STREAM_SPEED_FULL = 0.25
# How far below the surface a bubble goes is a share of the water's depth.
WATER_DEPTH = WATER_SURFACE_Y - (WORLD_CENTER[1] - WORLD_HALF[1])
_SCOPES = {"All": "all", "Big": "big", "Small": "small", "Off": "off"}
_DRIFT_DIRECTIONS = {"Wander": "wander", "Left": "left", "Right": "right", "Diagonal": "diagonal",
                     "Swish (Across)": "swish_across", "Swish (Depth)": "swish_depth", "Random": "random",
                     "Clockwise": "swirl_cw", "Counter-Clockwise": "swirl_ccw"}


def passage_intensity_from_body_bands(body_bands: tuple[float, float, float]) -> float:
    """Fixed EB passage scale from its admitted body feed, independent of the shared bar loudness.

    The existing body weights .46/.34/.20 and a fixed .7 power map overall body
    0/.25/.5/.8/1 to passage 0/.379/.616/.855/1. There is no silence threshold,
    nonzero floor or learned track reference. Simulation owns passage shaping/following.
    """
    bass, mid, high = body_bands
    overall = .46 * bass + .34 * mid + .20 * high
    return max(0.0, min(1.0, overall)) ** .7


def controls_from_parameters(parameters) -> ExtrudedBubbleControls:
    """The simulation's controls from the mode's Settings values (``extruded_bubble_*``, as the spec admits them).
    Every value is read without a fallback: an installed frame carries every key, and the defaults are the canonical
    authority's alone, so a missing key fails here rather than drawing with a value no setting holds."""
    def pair(key, scale=1.0):
        low, high = parameters[key]
        return float(low) * scale, float(high) * scale

    from rendering.native.extruded_bubble_shelf import ledge, open_water
    from rendering.native.extruded_bubble_values import ice_leads

    stream_path = admit_path(parameters["extruded_bubble_stream_direction"], [0., 0.], "stream")
    vector = direction_of(stream_path)
    stream_angles = (math.degrees(math.atan2(vector[0], vector[1])),
                     math.degrees(math.atan2(-vector[2], math.hypot(vector[0], vector[1]))))
    return ExtrudedBubbleControls(
        large_count=pair("extruded_bubble_large_bubbles"),
        mid_count=pair("extruded_bubble_mid_bubbles"),
        large_size=float(parameters["extruded_bubble_large_size"]),
        small_size=float(parameters["extruded_bubble_small_size"]),
        size_variety=float(parameters["extruded_bubble_size_variety"]),
        doublets=float(parameters["extruded_bubble_doublets"]),
        wake_trails=float(parameters["extruded_bubble_wake_trails"]),
        soft_tails=float(parameters["extruded_bubble_soft_tails"]),
        columns=float(parameters["extruded_bubble_columns"]),
        stream_lanes=float(parameters["extruded_bubble_stream_lanes"]),
        bubble_spread=float(parameters["extruded_bubble_bubble_spread"]),
        emission_geometry=str(parameters["extruded_bubble_emission_geometry"]),
        surface_scene=str(parameters["extruded_bubble_light_type"]) == "Sunlit Surface",
        floor=ledge(parameters),
        open_water=open_water(parameters),
        stream_direction=stream_angles,
        stream_path=stream_path,
        stream_speed=pair("extruded_bubble_stream_speed", STREAM_SPEED_FULL),
        # Each layer's quiet-to-loud multiple of the stream's speed (1x: the stream's own travel, exactly).
        particle_reactivity=pair("extruded_bubble_particle_reactivity"),
        microbubble_reactivity=pair("extruded_bubble_microbubble_reactivity"),
        drift=pair("extruded_bubble_drift"),
        drift_direction=_DRIFT_DIRECTIONS[str(parameters["extruded_bubble_drift_direction"])],
        drift_large=pair("extruded_bubble_drift_large"),
        drift_small=pair("extruded_bubble_drift_small"),
        drift_fused=pair("extruded_bubble_drift_fused"),
        drift_chains=pair("extruded_bubble_drift_chains"),
        drift_snow=pair("extruded_bubble_drift_snow"),
        drift_specks=pair("extruded_bubble_drift_specks"),
        particle_spread=float(parameters["extruded_bubble_particle_spread"]),
        bead_chains=pair("extruded_bubble_bead_chains"),
        sway=float(parameters["extruded_bubble_sway"]),
        emission=pair("extruded_bubble_particles"),
        idle=float(parameters["extruded_bubble_idle"]),
        breathing=pair("extruded_bubble_breathing"),
        small_pulse=pair("extruded_bubble_small_pulse"),
        sustained=float(parameters["extruded_bubble_sustained"]),
        smoothing=float(parameters["extruded_bubble_smoothing"]),
        extra_calm=float(parameters["extruded_bubble_extra_calm"]),
        decay=float(parameters["extruded_bubble_decay"]),
        collision=tuple(float(v) for v in parameters["extruded_bubble_collision"]),
        collision_scope=_SCOPES[str(parameters["extruded_bubble_collision_scope"])],
        lanterns=LanternControls(float(parameters["extruded_bubble_lanterns_speed"]), float(parameters["extruded_bubble_idle"]))
        if parameters["extruded_bubble_lanterns"] else None,
        ice=IceControls(float(parameters["extruded_bubble_freeze_speed"]), float(parameters["extruded_bubble_chunk_rotation"]),
                        max(*pair("extruded_bubble_frost"), *pair("extruded_bubble_ice_chunks"), float(parameters["extruded_bubble_ice_sheet"]),
                            float(parameters["extruded_bubble_ice_dust"])) > 0.0)
        if parameters["extruded_bubble_ice"] else None,
        led=ice_leads(parameters),
        drift_ice=pair("extruded_bubble_drift_ice") if parameters["extruded_bubble_ice"] and max(
            *pair("extruded_bubble_ice_chunks"), float(parameters["extruded_bubble_ice_dust"])) > 0.0 else None,
        soft_fall=float(parameters["extruded_bubble_soft_fall"]),
        swell_push=float(parameters["extruded_bubble_swell_push"]),
        swell_pace=float(parameters["extruded_bubble_swell_pace"]),
        dissolves=bool(parameters["extruded_bubble_dissolve"]),
        fades_down=bool(parameters["extruded_bubble_fade_down"]),
        leaves_below=float(parameters["extruded_bubble_surface_below"]) * WATER_DEPTH,
        surface_seconds=float(parameters["extruded_bubble_surface_seconds"]),
        leans=float(parameters["extruded_bubble_soft_tails"]) > 0.0 or bool(
            parameters["extruded_bubble_ice"] and float(parameters["extruded_bubble_ice_dust"]) > 0.0),
        lumps=max(pair("extruded_bubble_ice_chunks")) if parameters["extruded_bubble_ice"] else 0.0,
    )


class _ReadRecorder:
    """The parameters as ``controls_from_parameters`` reads them, noting every key it reads and what it found."""

    __slots__ = ("_values", "reads")

    def __init__(self, values) -> None:
        self._values = values
        self.reads: dict[str, object] = {}

    def __getitem__(self, key):
        value = self._values[key]
        self.reads[key] = value
        return value


def onset_weight(onset) -> float:
    """How much an onset moves the bubbles, 0..1: its musical weight (near-silent passages barely count) times how far
    it stood above threshold (``magnitude`` 0..3: a big hit from a medium one)."""
    return musical_weight(float(onset.loudness), float(onset.presence)) * min(1.0, float(onset.magnitude) / 1.5)


class ExtrudedBubbleFrameRuntime(RetirableFrameRuntime):
    def __init__(self, seed: int = 0x5EB0) -> None:
        super().__init__()
        self._simulation = ExtrudedBubbleSimulation(seed)
        self._lanterns = LanternClock()        # its own memory beside the bubbles': neither reads the other
        self._ice = IceClock()                 # the same
        self._onset_serial = 0
        self._identity: tuple | None = None
        self._last_ts: float | None = None
        self._latest = ExtrudedBubbleSnapshot()
        self._resolved: dict[str, tuple] = {}      # ``_kept``: what else it is of, what it read of the parameters, and what it gave
        # The capture's renderer parameters, frozen on the logical thread (unchanged fields are not refrozen).
        self.parameter_fields = FrozenFieldsMemo()

    def controls_for(self, parameters) -> ExtrudedBubbleControls:
        """``controls_from_parameters(parameters)``, resolved again only when a value it reads has changed.

        The Settings values reach every capture as a fresh mapping, but they change only with an edit (or a live
        orbit, which no control reads), so the same controls are kept while every value the last resolution read
        is strictly the same (``strictly_equal_render_value``); a key it read now missing counts as a change (and
        resolving afresh then fails on it). A pure function of what it read, so the result is always what resolving
        afresh returns.
        """
        return self._kept("controls", controls_from_parameters, parameters)

    def eye_for(self, parameters, view) -> Eye:
        """The camera the card is drawn with (``extruded_bubble_values.eye_of``), kept as the controls are. ``view``: the drawn
        card's ``FramedView``; None before one is drawn, which is then taken to be a wide one."""
        from rendering.native.extruded_bubble_values import eye_of

        aspect, aperture = (16.0 / 9.0, 1.0) if view is None else (view.pixel_aspect, view.extent_aperture_scale)
        return self._kept("eye", eye_of, parameters, aspect, aperture)

    def _kept(self, name: str, resolve, parameters, *rest):
        cached = self._resolved.get(name)
        if cached is not None and cached[0] == rest:
            _rest, pick, read, fixed, found = cached
            now = pick(parameters)
            if fixed and all(map(is_, now, read)) or all(map(strictly_equal_render_value, now, read)):
                return found
        recorder = _ReadRecorder(parameters)
        found, read = resolve(recorder, *rest), tuple(recorder.reads.values())
        self._resolved[name] = (rest, itemgetter(*recorder.reads), read, all(map(strictly_equal_render_value, read, read)), found)
        return found

    def reset(self) -> None:
        self._simulation.reset()
        self._lanterns.reset()
        self._ice.reset()
        self._identity = None
        self._last_ts = None
        self._latest = ExtrudedBubbleSnapshot()

    @retirement_fenced
    def rebase_clock(self) -> None:
        """Display power resumed after a park: the next step integrates no parked gap (state stays warm)."""
        self._last_ts = None

    @property
    def onset_serial(self) -> int:
        """The last onset serial taken: ask the engine only for the onsets after it."""
        return self._onset_serial

    @property
    def latest(self) -> ExtrudedBubbleSnapshot:
        return self._latest

    @retirement_fenced
    def advance(self, *, onsets, now_ts: float, playing: bool,
                identity: tuple[int, int, int], source_identity: tuple[int, int],
                controls: ExtrudedBubbleControls,
                body_bands: tuple[float, float, float],
                play_ramping: bool = False, eye: Eye | None = None) -> ExtrudedBubbleSnapshot | None:
        now = float(now_ts)
        if not math.isfinite(now):
            raise ValueError("Extruded Bubble capture time must be finite")
        token = (tuple(identity), tuple(source_identity))
        if token != self._identity or (self._last_ts is not None and now < self._last_ts):
            self._simulation.reset()
            self._lanterns.reset()
            self._ice.reset()
            self._identity = token
            self._last_ts = None
        source_ready = tuple(source_identity) == tuple(identity)[1:] and all(v >= 0 for v in identity)
        taken = []
        for onset in onsets:
            if onset.serial <= self._onset_serial:
                continue
            self._onset_serial = onset.serial
            weight = onset_weight(onset)
            if weight > 0.0:
                taken.append((str(onset.kind), weight))
        live = bool(playing) and source_ready
        dt = 0.0 if self._last_ts is None else min(MAX_STEP_SECONDS, max(0.0, now - self._last_ts))
        self._last_ts = now
        music = MusicInput(dt, live, passage_intensity_from_body_bands(body_bands) if live else 0.0, tuple(taken) if live else (),
                           tuple(body_bands) if live else (0.0, 0.0, 0.0),
                           bool(play_ramping) if live else False)
        self._latest = self._simulation.advance(music, controls, eye)
        if controls.lanterns is not None:
            self._latest = replace(self._latest, lanterns=self._lanterns.advance(
                dt, controls.lanterns, live, music.body_bands, music.onsets))
        if controls.ice is not None:
            latest = self._latest
            numbers = self._ice.advance(dt, controls.ice, live, latest.passage, music.body_bands, music.onsets)
            ways, joins = self._ice.shells(latest.bubbles, latest.clusters, latest.stream, scene_track_length)
            self._latest = replace(latest, ice=numbers, ice_ways=ways, ice_joins=joins)
        else:
            self._ice.off()
        return self._latest


__all__ = ["ExtrudedBubbleFrameRuntime", "MAX_STEP_SECONDS", "controls_from_parameters", "onset_weight",
           "passage_intensity_from_body_bands"]
