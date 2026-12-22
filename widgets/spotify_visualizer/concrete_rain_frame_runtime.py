"""Activation-fenced state of Concrete Rain on the Visualizer's logical capture clock: the music as the street hears it.

Each part of the music has a place of its own in the picture (``Docs/Tasks/Design/Concrete_Rain.md`` step 6):

* the voice (``shockwave_frame_runtime.music_drive_target``) is the warm lamps' light, and each syllable, the voice
  rising out of where it was, sends a wave down their reflections;
* a kick is a heavy drop on the near road, a surge in the pipe and the lamps down the road;
* a snare is a row of drops along one of the street's lines (its kerb, its stripes), and the cold lamps;
* the hats, what of the top stands above its own mean, glitter in the falling rain;
* the bass stirs the water, and how loud the passage is over seconds is how hard it rains, which the pipe runs off later.

Nothing waits and nothing is foreseen. Where the drops land is the street's (``core.settings.concrete_rain_streets``); what
the Settings make of it all is ``rendering.native.concrete_rain_values``'.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass

from core.settings.concrete_rain_streets import STREETS, STRIKE_LIFE, Street
from widgets.spotify_visualizer.frame_runtime_lifecycle import RetirableFrameRuntime, retirement_fenced
from widgets.spotify_visualizer.render_state import CONCRETE_RAIN_STRIKES, CONCRETE_RAIN_WAVES, FrozenFieldsMemo
from widgets.spotify_visualizer.transient_bus import audible
from widgets.spotify_visualizer.view_orbit import CameraAdmissionMemo

#: The largest step one capture may take.
MAX_STEP_SECONDS = 0.1
#: The musical intensity of the softest passage that brings rain, and how much more brings all of it.
PASSAGE_SCALE = (0.30, 0.42)
#: Seconds to come most of the way up and down: the passage, what of it still runs off, the stir, the voice, whether
#: anything plays at all.
PASSAGE_FOLLOW = (2.0, 3.5)
RUNOFF_FOLLOW = (3.0, 7.0)
STIR_FOLLOW = (0.08, 0.5)
VOICE_FOLLOW = ((0.015, 0.08), (0.015, 0.20))
HEARD_FOLLOW = (0.6, 1.5)
#: What of the bass and the middle stirs the water.
STIR_SHARES = (0.75, 0.35)
#: The hats: seconds over which the top has its own mean, how much of what stands above it and of the top itself
#: glitters, and the glitter's follow.
TOP_MEAN_SECONDS = 0.4
GLITTER_SHARES = (2.2, 0.5)
GLITTER_FOLLOW = (0.02, 0.12)
#: A syllable: the voice followed closely, and what it rises from (up to a held voice, down to a falling one).
SYLLABLE_FOLLOW = (0.015, 0.05)
TROUGH_FOLLOW = (0.45, 0.02)
#: A wave is born when the voice stands this far above what it rose from, and this much more is most of its strength.
WAVE_RISES, WAVE_WHOLE = 0.16, 0.30
#: Seconds between two waves at the least; while they last, the newest grows with a voice still rising.
WAVE_APART = 0.16
#: A wave is spent after this many seconds.
WAVE_SECONDS = 1.7
#: Waves are numbered round this many.
WAVE_NUMBERS = 64
#: A hit is as strong as its own part of the music jumps in it: how far the bass (kick), or the middle or the top (snare),
#: stands above the lowest it was within ``HIT_SPAN`` seconds, on the fixed scale. ``1 - exp(-(jump / whole) ** steep)``;
#: weaker ones than ``HIT_LEAST`` are not shown. Never the onset's own ``magnitude``, ``strength`` or ``presence``: those
#: weigh it against what was heard before (``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2B), so one kick would
#: differ from the next. The bus only says that something was struck.
#: In a passage no louder than the first of ``HIT_PASSAGE`` a hit counts for ``HIT_SOFTEST`` of itself, from the second on for
#: all of it (``transient_bus.PassageIntensity``: a fixed scale too, up within .4 s), so a soft intro stays soft and the
#: beat's coming is seen. A single soft note is as loud as a drum for a moment, so its own loudness tells nothing.
HIT_SPAN, HIT_LEAST = 0.05, 0.12
HIT_SCALE = {"kick": (0.27, 2.9), "snare": (0.31, 2.5)}
HIT_PASSAGE = (0.36, 0.46)
HIT_SOFTEST = 0.2
#: Seconds in which what a hit gives its lamps, and the pipe, is most of the way spent.
KICK_SECONDS, SNARE_SECONDS, SURGE_SECONDS = 0.24, 0.22, 0.35
#: A lamp answers a hit within two frames and ebbs from it in these seconds; the voice moves its lamps through the two
#: stages of ``VOICE_FOLLOW``. At two hits a second its light swings by half; what comes more than three times a second only
#: sways it by a quarter and less, so no lamp strobes (some viewers are photosensitive; songs strike four times a second
#: and more). ``test_a_lamp_answers_every_beat_and_never_strobes`` holds both.
LAMP_FOLLOW = (0.020, 0.22)
#: A snare's row is swept in this many seconds.
ROW_SECONDS = 0.07
#: A kick above this strength throws a second, smaller drop beside the first.
HEAVY_KICK = 0.7
#: The water a drop throws, for a hit that just shows and for the strongest. A kick is one drop and always the road's
#: largest a hit as strong throws; a snare's are many and small. A soft kick is a small drop too: only a real one stands tall
#: (``concrete_rain.KICK_LEAST``). The splash's text makes one that lands farther off throw more, so it looks no smaller.
#: The strongest hits are the beat, and what comes between them is weaker: ``THROW_CURVE`` keeps those small, so the beat is
#: seen as regular as it is.
KICK_THROWS = (0.40, 1.75)
SNARE_THROWS = (0.24, 0.60)
THROW_CURVE = 1.5
#: How many drops a snare's row has, softest and strongest.
SNARE_DROPS = (3, 6)


@dataclass(frozen=True, slots=True)
class ConcreteRainSnapshot:
    time: float = 0.0
    heard: float = 0.0
    passage: float = 0.0
    stir: float = 0.0
    voice: float = 0.0
    runoff: float = 0.0
    surge: float = 0.0
    glitter: float = 0.0
    kick: float = 0.0
    snare: float = 0.0
    strikes: tuple[float, ...] = ()
    waves: tuple[float, ...] = ()


def follow(value: float, target: float, seconds: tuple[float, float], dt: float) -> float:
    """``value`` after ``dt`` on its way to ``target``: the same however the time is cut into frames."""
    return target + (value - target) * math.exp(-dt / (seconds[0] if target > value else seconds[1]))


def unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def strike_life(size: float) -> float:
    """Seconds until a drop of ``size`` has left the water."""
    least, more, most = STRIKE_LIFE
    return least + more * min(size, most)


def hit_strength(kind: str, jump: float, intensity: float) -> float:
    """How strong a hit of ``kind`` is whose part of the music jumps by ``jump`` in a passage of ``intensity``, 0 for one too
    weak to show."""
    (whole, steep), (soft, loud) = HIT_SCALE[kind], HIT_PASSAGE
    strength = 1.0 - math.exp(-((max(0.0, jump) / whole) ** steep))
    strength *= HIT_SOFTEST + (1.0 - HIT_SOFTEST) * unit((intensity - soft) / (loud - soft))
    return strength if strength >= HIT_LEAST else 0.0


def _thrown(water: tuple[float, float], strength: float) -> float:
    return water[0] + (water[1] - water[0]) * strength ** THROW_CURVE


def kick_drops(street: Street, number: int, strength: float) -> tuple[tuple[float, float, float, float], ...]:
    """The drops of the ``number``-th kick: (x, z, strength, seconds after the hit). Its places fill the street's dark
    lanes evenly, never two in a row at one spot."""
    across, away = (0.5 + number * 0.7548777) % 1.0, (0.5 + number * 0.5698403) % 1.0
    z = street.kick_near + (street.kick_far - street.kick_near) * away
    left = across * sum(high - low for low, high in street.kick_lanes)
    for low, high in street.kick_lanes:
        if left <= high - low:
            break
        left -= high - low
    x = street.eye[0] + (low + left) * (z - street.eye[2])
    thrown = _thrown(KICK_THROWS, strength)
    first = (x, z, thrown, 0.0)
    if strength <= HEAVY_KICK:
        return (first,)
    return (first, (x + (0.35 if across < 0.5 else -0.35), z + 0.3 * (away - 0.5) + 0.2, 0.35 * thrown, 0.035))


def snare_drops(street: Street, seed: int, number: int, strength: float) -> tuple[tuple[float, float, float, float], ...]:
    """The drops of the ``number``-th snare, a row swept one way and then the other: as ``kick_drops``."""
    from_x, from_z, to_x, to_z, bow = street.snare_rows[number % len(street.snare_rows)]
    fewest, most = SNARE_DROPS
    many, out = fewest + int((most - fewest + 0.99) * strength ** THROW_CURVE), []
    for index in range(many):
        mixed = zlib.crc32(f"{seed}:{number}:{index}".encode("ascii"))
        near, side = (mixed & 255) / 255.0 - 0.5, (mixed >> 8 & 255) / 255.0 - 0.5
        along = (index + 0.5 + 0.4 * near) / many
        along = along if number & 1 else 1.0 - along
        z = from_z + (to_z - from_z) * along + 4.0 * bow * along * (1.0 - along) + 0.24 * side
        out.append((from_x + (to_x - from_x) * along, z, _thrown(SNARE_THROWS, strength) * (1.0 + 0.4 * near), ROW_SECONDS * index / many))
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
        self._time = self._heard = self._passage = self._runoff = self._stir = 0.0
        self._voice = self._voice_near = 0.0
        self._glitter = self._top = self._surge = 0.0
        self._struck = {"kick": 0.0, "snare": 0.0}                              # what the last hits left for the lamps
        self._kick = self._snare = 0.0                                          # and the light that follows it
        self._sung = self._trough = self._rose_from = 0.0
        self._waves: tuple[tuple[float, float, int], ...] = ()                # when it was born, strength, its number
        self._born = self._kicks = self._snares = 0
        self._parts = ()
        self._strikes: tuple[tuple[float, float, float, float], ...] = ()      # x, z, size (a snare's below 0), when it lands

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
                source_identity: tuple[int, int], intensity: float, body_bands: tuple[float, float, float],
                voice: float, street: str) -> ConcreteRainSnapshot | None:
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
        bass, mid, high = (unit(v) if live else 0.0 for v in body_bands)
        voice = unit(voice) if live else 0.0
        low, span = PASSAGE_SCALE
        self._heard = follow(self._heard, 1.0 if live else 0.0, HEARD_FOLLOW, dt)
        self._passage = follow(self._passage, unit((float(intensity) - low) / span) if live else 0.0, PASSAGE_FOLLOW, dt)
        self._runoff = follow(self._runoff, self._passage, RUNOFF_FOLLOW, dt)
        self._stir = follow(self._stir, unit(STIR_SHARES[0] * bass + STIR_SHARES[1] * mid), STIR_FOLLOW, dt)
        self._voice_near = follow(self._voice_near, voice, VOICE_FOLLOW[0], dt)
        self._voice = follow(self._voice, self._voice_near, VOICE_FOLLOW[1], dt)
        self._top = follow(self._top, high, (TOP_MEAN_SECONDS, TOP_MEAN_SECONDS), dt)
        above = unit(GLITTER_SHARES[0] * (high - self._top) + GLITTER_SHARES[1] * high)
        self._glitter = follow(self._glitter, above, GLITTER_FOLLOW, dt)
        self._sing(voice, dt, live)
        self._kick = follow(self._kick, self._struck["kick"], LAMP_FOLLOW, dt)
        self._snare = follow(self._snare, self._struck["snare"], LAMP_FOLLOW, dt)
        self._struck["kick"] *= math.exp(-dt / KICK_SECONDS)
        self._struck["snare"] *= math.exp(-dt / SNARE_SECONDS)
        self._surge *= math.exp(-dt / SURGE_SECONDS)
        # The frame before always counts: after one longer than the span a hit would have nothing to stand above.
        recent = tuple(one for one in self._parts if 0.0 <= self._time - one[0] <= HIT_SPAN) or self._parts[-1:]
        self._parts = (*recent, (self._time, bass, mid, high))
        for onset in onsets:
            if onset.serial > self._onset_serial:
                self._onset_serial = onset.serial
                if live:
                    self._hit(onset, STREETS[street], float(intensity))
        self._strikes = tuple(one for one in self._strikes
                              if self._time - one[3] < strike_life(abs(one[2])))[:CONCRETE_RAIN_STRIKES]
        strikes = tuple(v for x, z, strength, when in self._strikes if when <= self._time
                        for v in (x, z, strength, self._time - when))
        waves = tuple(v for born, strength, number in self._waves
                      for v in (self._time - born, strength, float(number), 0.0))
        return ConcreteRainSnapshot(self._time, self._heard, self._passage, self._stir, self._voice, self._runoff,
                                    self._surge, self._glitter, self._kick, self._snare, strikes, waves)

    def _hit(self, onset, street: Street, intensity: float) -> None:
        """A kick or a snare just heard: its light, and its drops newest first."""
        if onset.kind not in HIT_SCALE:
            return
        now = self._parts[-1]
        jumps = [now[part] - min(one[part] for one in self._parts) for part in (1, 2, 3)]
        strength = hit_strength(onset.kind, (jumps[0] if onset.kind == "kick" else max(jumps[1:]))
                                * audible(float(onset.loudness)), intensity)
        if strength <= 0.0:
            return
        self._struck[onset.kind] = max(self._struck[onset.kind], strength)
        if onset.kind == "kick":
            self._kicks += 1
            self._surge = max(self._surge, strength)
            drops = kick_drops(street, self._kicks, strength)
        else:
            self._snares += 1
            drops = snare_drops(street, self._seed, self._snares, strength)
        landing = [(x, z, size if onset.kind == "kick" else -size, self._time + after) for x, z, size, after in drops]
        self._strikes = tuple(sorted((*landing, *self._strikes), key=lambda one: -one[3]))

    def _sing(self, voice: float, dt: float, live: bool) -> None:
        """The voice's waves after ``dt`` at ``voice``, newest first."""
        waves = [one for one in self._waves if self._time - one[0] < WAVE_SECONDS]
        self._sung = follow(self._sung, voice, SYLLABLE_FOLLOW, dt)
        self._trough = min(self._sung, follow(self._trough, self._sung, TROUGH_FOLLOW, dt))
        if waves and self._time - waves[0][0] < WAVE_APART:
            born, strength, number = waves[0]
            waves[0] = (born, max(strength, self._wave_strength()), number)
            self._trough = max(self._trough, self._sung)
        elif live and self._sung - self._trough >= WAVE_RISES:
            self._rose_from, self._trough = self._trough, self._sung
            waves.insert(0, (self._time, self._wave_strength(), self._born % WAVE_NUMBERS))
            self._born += 1
        self._waves = tuple(waves[:CONCRETE_RAIN_WAVES])

    def _wave_strength(self) -> float:
        return 1.0 - math.exp(-max(0.0, self._sung - self._rose_from) / WAVE_WHOLE)


__all__ = ["ConcreteRainFrameRuntime", "ConcreteRainSnapshot", "MAX_STEP_SECONDS", "follow",
           "hit_strength", "kick_drops", "snare_drops", "strike_life"]
