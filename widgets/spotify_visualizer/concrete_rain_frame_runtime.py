"""Activation-fenced state of Concrete Rain on the Visualizer's logical capture clock.

The music as the street hears it, kept plain on purpose (the mapping proper is step 6 of
``Docs/Tasks/Design/Concrete_Rain.md``): how loud the passage is over seconds (the rain), the same faster (the water's
stir), the voice (the warm light), what still runs off (the pipe's pour, behind the rain), and a kick or a snare as
drops that land now, at seeded places on the near road, a kick with a surge in the pipe. A syllable (the voice rising
past where it was) sends a wave down the lamp's light, and the top of the music glitters in the falling rain.
Nothing waits and nothing is foreseen. What the Settings make of it is ``rendering.native.concrete_rain_values``'.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass

from widgets.spotify_visualizer.frame_runtime_lifecycle import RetirableFrameRuntime, retirement_fenced
from widgets.spotify_visualizer.render_state import CONCRETE_RAIN_STRIKES, CONCRETE_RAIN_WAVES, FrozenFieldsMemo
from widgets.spotify_visualizer.transient_bus import musical_weight
from widgets.spotify_visualizer.view_orbit import CameraAdmissionMemo

#: The largest step one capture may take.
MAX_STEP_SECONDS = 0.1
#: Seconds to come most of the way up and down: the passage, what of it still runs off, the stir, the voice.
PASSAGE_FOLLOW = (2.5, 4.0)
RUNOFF_FOLLOW = (3.0, 7.0)
STIR_FOLLOW = (0.35, 1.1)
VOICE_FOLLOW = (0.04, 0.22)
GLITTER_FOLLOW = (0.03, 0.12)
#: Where the voice was: seconds for that to come up to a voice that holds, and down to one that falls.
VOICE_REST_FOLLOW = (0.5, 0.08)
#: A wave is born when the voice stands this far above where it was, and is at its strongest this far above it.
WAVE_RISES, WAVE_WHOLE = 0.08, 0.4
#: Seconds between two waves at the least; while they last, the newest grows with a voice still rising.
WAVE_APART = 0.14
#: A wave is spent after this many seconds.
WAVE_SECONDS = 1.7
#: Waves are numbered round this many.
WAVE_NUMBERS = 64
#: What of the bass, the middle and the top stirs the water.
STIR_SHARES = (0.5, 0.3, 0.2)
#: A kick's surge in the pipe is most of the way gone after this many seconds.
SURGE_SECONDS = 0.45
#: A strike's rings are gone after this many seconds.
STRIKE_SECONDS = 3.0
#: The kerb's edge on the near road: x at the eye's feet, and metres to the right for one away.
KERB = (0.457, 0.176)
#: A kind's drops: (how many, their strength, metres right of the kerb from and to, metres away from and to).
DROPS = {"kick": (1, 1.0, (0.2, 1.7), (2.1, 4.2)), "snare": (2, 0.55, (0.06, 0.6), (2.6, 6.5))}


@dataclass(frozen=True, slots=True)
class ConcreteRainSnapshot:
    time: float = 0.0
    passage: float = 0.0
    stir: float = 0.0
    voice: float = 0.0
    runoff: float = 0.0
    surge: float = 0.0
    glitter: float = 0.0
    strikes: tuple[float, ...] = ()
    waves: tuple[float, ...] = ()


def follow(value: float, target: float, seconds: tuple[float, float], dt: float) -> float:
    """``value`` after ``dt`` on its way to ``target``: the same however the time is cut into frames."""
    return target + (value - target) * math.exp(-dt / (seconds[0] if target > value else seconds[1]))


def places(seed: int, hit: int, kind: str) -> tuple[tuple[float, float], ...]:
    """Where the ``hit``-th hit's drops land (x, z), the same for the same seed and hit."""
    count, _strength, across, away = DROPS[kind]
    out = []
    for index in range(count):
        mixed = zlib.crc32(f"{seed}:{hit}:{kind}:{index}".encode("ascii"))
        z = away[0] + (away[1] - away[0]) * (mixed & 0xFFFF) / 0xFFFF
        x = KERB[0] + KERB[1] * z + across[0] + (across[1] - across[0]) * (mixed >> 16) / 0xFFFF
        out.append((x, z))
    return tuple(out)


class ConcreteRainFrameRuntime(RetirableFrameRuntime):
    def __init__(self, seed: int = 0xC04C) -> None:
        super().__init__()
        self._seed = int(seed)
        self._onset_serial = 0
        self._identity: tuple | None = None
        self.parameter_fields = FrozenFieldsMemo()
        self.camera_admission = CameraAdmissionMemo()
        self.reset()

    def reset(self) -> None:
        self._last_ts: float | None = None
        self._time = self._passage = self._stir = self._voice = self._runoff = self._surge = 0.0
        self._glitter = self._voice_rest = self._voice_from = 0.0
        self._waves: tuple[tuple[float, float, int], ...] = ()                # when it was born, strength, its number
        self._born = 0
        self._hits = 0          # its own count: an engine's onset serials go on from whatever it heard before
        self._strikes: tuple[tuple[float, float, float, float], ...] = ()      # x, z, strength, when it landed

    @retirement_fenced
    def rebase_clock(self) -> None:
        """Display power resumed after a park: the next step integrates no parked gap (state stays warm)."""
        self._last_ts = None

    @property
    def onset_serial(self) -> int:
        """The last onset serial taken: ask the engine only for the onsets after it."""
        return self._onset_serial

    @retirement_fenced
    def advance(self, *, onsets, now_ts: float, playing: bool, identity: tuple[int, int, int],
                source_identity: tuple[int, int], intensity: float,
                body_bands: tuple[float, float, float]) -> ConcreteRainSnapshot | None:
        now = float(now_ts)
        if not math.isfinite(now):
            raise ValueError("Concrete Rain capture time must be finite")
        if tuple(identity) != self._identity:
            # The weather goes on; another engine counts its onsets from its own start.
            self._identity, self._onset_serial = tuple(identity), 0
        dt = 0.0 if self._last_ts is None else min(MAX_STEP_SECONDS, max(0.0, now - self._last_ts))
        self._last_ts = now
        self._time += dt
        live = bool(playing) and tuple(source_identity) == tuple(identity)[1:] and all(v >= 0 for v in identity)
        bass, mid, high = (max(0.0, min(1.0, float(v))) if live else 0.0 for v in body_bands)
        self._passage = follow(self._passage, max(0.0, min(1.0, float(intensity))) if live else 0.0, PASSAGE_FOLLOW, dt)
        self._runoff = follow(self._runoff, self._passage, RUNOFF_FOLLOW, dt)
        self._surge *= math.exp(-dt / SURGE_SECONDS)
        self._stir = follow(self._stir, sum(v * s for v, s in zip((bass, mid, high), STIR_SHARES)), STIR_FOLLOW, dt)
        self._voice = follow(self._voice, mid, VOICE_FOLLOW, dt)
        self._glitter = follow(self._glitter, high, GLITTER_FOLLOW, dt)
        self._sing(mid, dt, live)
        landed = []
        for onset in onsets:
            if onset.serial <= self._onset_serial:
                continue
            self._onset_serial = onset.serial
            kind = str(onset.kind)
            weight = musical_weight(float(onset.loudness), float(onset.presence)) * min(1.0, float(onset.magnitude) / 1.5)
            if live and kind in DROPS and weight > 0.0:
                landed += [(x, z, DROPS[kind][1] * weight, self._time) for x, z in places(self._seed, self._hits, kind)]
                self._hits += 1
                if kind == "kick":
                    self._surge = max(self._surge, weight)
        kept = tuple(one for one in self._strikes if self._time - one[3] < STRIKE_SECONDS)
        self._strikes = (*reversed(landed), *kept)[:CONCRETE_RAIN_STRIKES]
        strikes = tuple(v for x, z, strength, when in self._strikes for v in (x, z, strength, self._time - when))
        waves = tuple(v for born, strength, number in self._waves
                      for v in (self._time - born, strength, float(number), 0.0))
        return ConcreteRainSnapshot(self._time, self._passage, self._stir, self._voice, self._runoff, self._surge,
                                    self._glitter, strikes, waves)

    def _sing(self, voice: float, dt: float, live: bool) -> None:
        """The voice's waves after ``dt`` at ``voice``, newest first."""
        waves = [one for one in self._waves if self._time - one[0] < WAVE_SECONDS]
        if waves and self._time - waves[0][0] < WAVE_APART:
            born, strength, number = waves[0]
            waves[0] = (born, max(strength, min(1.0, (voice - self._voice_from) / WAVE_WHOLE)), number)
            self._voice_rest = max(self._voice_rest, voice)
        elif live and voice - self._voice_rest >= WAVE_RISES:
            waves.insert(0, (self._time, min(1.0, (voice - self._voice_rest) / WAVE_WHOLE), self._born % WAVE_NUMBERS))
            self._born += 1
            self._voice_from, self._voice_rest = self._voice_rest, voice
        else:
            self._voice_rest = follow(self._voice_rest, voice, VOICE_REST_FOLLOW, dt)
        self._waves = tuple(waves[:CONCRETE_RAIN_WAVES])


__all__ = ["ConcreteRainFrameRuntime", "ConcreteRainSnapshot", "DROPS", "KERB", "MAX_STEP_SECONDS", "STRIKE_SECONDS",
           "follow", "places"]
