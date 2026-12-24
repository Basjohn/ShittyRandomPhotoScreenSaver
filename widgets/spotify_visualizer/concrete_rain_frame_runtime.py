"""Activation-fenced state of Concrete Rain on the Visualizer's logical capture clock: the music as the street hears it.

Each part of the music has a place of its own in the picture (``Docs/Tasks/Design/Concrete_Rain.md`` step 6):

* the road is a record of the last seconds, running from the lamps to the eye: how high the water stands is what the bass
  and the beat did, how it bends the lamps' columns to the side is what the voice sang (``_remember``). Silence is flat;
* a kick is also a heavy drop on the near road and a surge in the pipe, a snare a row of drops along one of the street's
  lines (its kerb, its stripes);
* the highest notes, each what of its band stands above its own mean, spark in lamps of their own, and the hats glitter
  in the falling rain;
* the beat is also the light in the windows where somebody is still up: up at once with a strong hit, and gently down again;
* how loud the passage is over seconds is how hard it rains, which the pipe runs off a little later.

What moves by itself (drizzle, gusts, leaves, the water's skin) runs on the weather's clock, which is slow while nothing
plays. What a hit throws, and all that falls, runs in real seconds.

Nothing waits and nothing is foreseen. Where the drops land is the street's (``core.settings.concrete_rain_streets``); what
the Settings make of it all is ``rendering.native.concrete_rain_values``'.
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass
from functools import lru_cache

from core.settings.concrete_rain_streets import FLARE_BANDS, HEARD_SAMPLES, HEARD_STEP, LAMPS, STREETS, STRIKE_LIFE, Street
from widgets.spotify_visualizer.frame_runtime_lifecycle import RetirableFrameRuntime, retirement_fenced
from widgets.spotify_visualizer.heard_music import HIT_SCALE, HIT_SPAN, follow, hit_strength, unit
from widgets.spotify_visualizer.render_state import CONCRETE_RAIN_STRIKES, FrozenFieldsMemo
from widgets.spotify_visualizer.transient_bus import audible
from widgets.spotify_visualizer.view_orbit import CameraAdmissionMemo

#: The largest step one capture may take.
MAX_STEP_SECONDS = 0.1
#: How loud the music is now (``get_musical_level``: absolute, never weighed against what came before), and what of the rain
#: that brings: none at the first, all of it at the second, by a power. From ``RAIN_BENDS`` of the way on ever slower, up to
#: a little past all of it: the loudest moments of the loudest songs still differ. The same sound is the same rain, whatever
#: played before it (``Docs/Guides/Visualizer_Reactivity_Authoring.md`` 2B).
RAIN_SCALE, RAIN_POWER, RAIN_BENDS = (3.4, 8.9), 1.6, (0.75, 0.30)
#: Seconds to come most of the way up and down: how loud it is, what of that still runs off (the pipe and the air), the stir,
#: the voice, whether anything plays at all.
LOUD_FOLLOW = (0.10, 0.30)
RUNOFF_FOLLOW = (0.32, 1.0)
STIR_FOLLOW = (0.08, 0.5)
VOICE_FOLLOW = (0.03, 0.10)
HEARD_FOLLOW = (0.6, 1.5)
#: How fast the weather and the falling streaks go while nothing plays, of their pace in music.
WEATHER_RESTS, FALL_RESTS = 0.35, 0.36
#: How high the road stands: what of the bass is none of it and what is all of it, seconds it rises and sinks in, and its
#: share. Then what a hit adds: seconds it rises and falls in, how much more a strong one is than a soft one, a snare's share.
SWELL_SCALE, SWELL_FOLLOW, SWELL_SHARE = (0.30, 0.85), (0.04, 0.16), 0.45
BEAT_FOLLOW, BEAT_CURVE, BEAT_SNARE = (0.020, 0.10), 1.3, 0.5
#: How strong what the road just took up is, by which its wave is wide or narrow: the last hits, gone in about this many seconds,
#: or a held bass.
WAVE_STAYS = 0.25
#: The water follows a hit that is already fading: this makes up for what it never reaches.
BEAT_LIFTS = 1.25
#: How far the voice bends a column: from no voice to a full one, and the seconds it takes to swing over.
BEND_SCALE, BEND_FOLLOW = (0.22, 0.85), 0.07
#: The lit windows pulse with the drums: a kick or a snare stronger than ``WINDOW_LEAST`` is the beat, what is weaker comes
#: between its hits and stays out. A hit's light is most of the way gone in ``WINDOW_STAYS`` seconds and the window follows it
#: up at once and slowly down (``WINDOW_FOLLOW``), so it swells and sinks and never blinks.
WINDOW_LEAST, WINDOW_STAYS, WINDOW_FOLLOW = 0.42, 0.26, (0.045, 0.17)
#: Most beats of a dense song are no hit of their own to the analysis, yet each has the click the lamps spark with. A click
#: over a jump of the bass is a drum and lights the windows too: from the first of these jumps on, whole at the second, by a power
#: of the click (the strong ones stand out) and up to this much; a click without one is a hat or a voice's hiss. No rest between them as the lamps have: a weak click would take
#: the place of the beat behind it, and the windows rise fewer than three times a second as it is.
WINDOW_BASS, WINDOW_CLICKS, CLICK_POWER = (0.05, 0.30), 0.95, 2.0
#: A snare sounds in the middle and at the top at once, a sung syllable in the middle alone and a hat at the top alone, and the
#: analysis hears all three as snares. The windows take the weaker of the two parts, this many times over (the scale of
#: ``heard_music.HIT_SCALE`` is the stronger one's).
WINDOW_BOTH = 1.6
#: Where no drum plays a voice carries them, this much of a hit's light at most. What counts of it is its middle over the last
#: ``VOICE_HEARS`` seconds, or a drum in the voice's range would count twice; from where a voice begins to a strong one
#: (``VOICE_SCALE``), by a power, on that fixed scale alone.
WINDOW_SINGS, VOICE_HEARS, VOICE_SCALE, VOICE_POWER = 0.20, 0.12, (0.25, 0.80), 1.3
#: The highest notes: seconds over which each band has its own mean, what of a band above that is a whole spark (the bands
#: grow quieter upwards), and the seconds a spark comes and goes in. One band's note leaves the others dark: each counts for
#: how it stands against the strongest of the moment.
FLARE_MEAN_SECONDS, FLARE_FOLLOW, FLARE_APART = 0.25, (0.015, 0.192), 6.0
FLARE_WHOLE = (0.80, 0.55, 0.42, 0.34, 0.26, 0.24)
FLARE_LEAST = 0.18
#: A lamp's spark may rise for the first of these seconds, and its next one begins no sooner than the second after: at most three
#: a second at every lamp, however fast the hats go. A light that blinks faster is a danger to some eyes. Lamps that stand
#: together (``Street.together``) are one light: notes within the third of these seconds spark in them at once, later ones wait.
FLARE_RISES, FLARE_RESTS, FLARE_JOINS = 0.07, 0.36, 0.03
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
#: A syllable begins when the voice stands this far above what it rose from, this many seconds after the last at the least.
SYLLABLE_RISES, SYLLABLE_APART = 0.16, 0.16
#: Seconds in which what a hit gives the pipe is most of the way spent.
SURGE_SECONDS = 0.35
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
    weather: float = 0.0
    fall: float = 0.0
    heard: float = 0.0
    loud: float = 0.0
    stir: float = 0.0
    voice: float = 0.0
    window: float = 0.0
    runoff: float = 0.0
    surge: float = 0.0
    glitter: float = 0.0
    flares: tuple[float, ...] = ()
    strikes: tuple[float, ...] = ()
    past: tuple[float, ...] = ()
    waves: tuple[float, ...] = ()
    past_age: float = 0.0


def eased(value: float, scale: tuple[float, float]) -> float:
    """How far ``value`` is from the first of ``scale`` to the second, flat at both ends."""
    t = unit((value - scale[0]) / (scale[1] - scale[0]))
    return t * t * (3.0 - 2.0 * t)


def _bent(way: float, straight: float, left: float) -> float:
    """``way`` as it is up to ``straight``, and what is above it ever nearer ``left`` more."""
    return way if way <= straight else straight + left * (1.0 - math.exp(-(way - straight) / left))


def window_hit(strength: float) -> float:
    """How far a hit of ``strength`` turns the lit windows up, 0..1."""
    return unit((strength - WINDOW_LEAST) / (1.0 - WINDOW_LEAST))


def window_voice(voice: float) -> float:
    """How far a voice as loud as ``voice`` carries the lit windows where no drum plays."""
    low, high = VOICE_SCALE
    return WINDOW_SINGS * unit((voice - low) / (high - low)) ** VOICE_POWER


def rain_level(level: float) -> float:
    """What of the rain music as loud as ``level`` brings: 0 for the softest, 1 for a loud song's loud part, a little more at most."""
    low, high = RAIN_SCALE
    return _bent(max(0.0, (level - low) / (high - low)) ** RAIN_POWER, *RAIN_BENDS)


@lru_cache(maxsize=16)
def flare_bands(count: int, fft_bins: int) -> tuple[tuple[int, ...], ...]:
    """Which of the analysis spectrum's ``count`` bands lie in each of ``FLARE_BANDS``; the nearest one where none does."""
    from widgets.spotify_visualizer.raw_audio_scale import analysis_band_centres

    centres = analysis_band_centres(count, fft_bins)
    held = []
    for low, high in zip(FLARE_BANDS, FLARE_BANDS[1:]):
        inside = tuple(n for n, centre in enumerate(centres) if low <= centre < high)
        held.append(inside or (min(range(count), key=lambda n: abs(centres[n] - math.sqrt(low * high))),))
    return tuple(held)


def flare_levels(spectrum, fft_bins: int) -> tuple[float, ...]:
    """How loud each of the highest bands is now, on the analysis' own fixed scale."""
    if not spectrum:
        return (0.0,) * (len(FLARE_BANDS) - 1)
    return tuple(max(float(spectrum[n]) for n in inside) for inside in flare_bands(len(spectrum), int(fft_bins)))


def strike_life(size: float) -> float:
    """Seconds until a drop of ``size`` has left the water."""
    least, more, most = STRIKE_LIFE
    return least + more * min(size, most)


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
        self._time = self._weather = self._fall = self._heard = self._loud = self._runoff = self._stir = 0.0
        self._glitter = self._top = self._surge = self._swell = 0.0
        self._struck = self._beat = 0.0                                         # what the last hits left, and the water that follows it
        self._voice = self._sung = self._trough = self._bend = 0.0
        self._click = 0.0                                                       # the strongest of the highest notes now
        self._window = self._lights = 0.0                                       # the windows' light, and what the last hits left of it
        self._voices = ()                                                       # the last moment of voice
        self._syllable, self._side = -SYLLABLE_APART, 1.0                      # when the last one began, which way it bends
        self._means = (0.0,) * (len(FLARE_BANDS) - 1)
        self._flares, self._sparks = (0.0,) * LAMPS, ((-FLARE_RESTS, 0.0),) * LAMPS      # each lamp's spark; when it began and how far it rises
        self._lit = -FLARE_RESTS                                                # when the last spark in the lamps that stand together began
        self._row = 1                                                           # the newest sample's place on the clock's own grid
        self._filling = [[0.0] * 4, [0.0] * 4]                                  # it and the one before, still being heard
        self._settled = (0.0,) * (3 * (HEARD_SAMPLES - 2))
        self._strong, self._waves = 0.0, (0.0,) * HEARD_SAMPLES                 # how strong the last hit was, and the one each sample is of
        self._kicks = self._snares = 0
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
                source_identity: tuple[int, int], intensity: float, level: float, body_bands: tuple[float, float, float],
                voice: float, tops: tuple[float, ...], street: str) -> ConcreteRainSnapshot | None:
        """``intensity``: how loud the passage is, for a hit's weight; ``level``: how loud it is now; ``tops``: the highest
        bands' levels (``flare_levels``)."""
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
        self._heard = follow(self._heard, 1.0 if live else 0.0, HEARD_FOLLOW, dt)
        self._weather += dt * (WEATHER_RESTS + (1.0 - WEATHER_RESTS) * self._heard)
        self._fall += dt * (FALL_RESTS + (1.0 - FALL_RESTS) * self._heard)
        self._loud = follow(self._loud, rain_level(float(level)) if live else 0.0, LOUD_FOLLOW, dt)
        self._runoff = follow(self._runoff, self._loud, RUNOFF_FOLLOW, dt)
        self._stir = follow(self._stir, unit(STIR_SHARES[0] * bass + STIR_SHARES[1] * mid), STIR_FOLLOW, dt)
        self._voice = follow(self._voice, voice, VOICE_FOLLOW, dt)
        self._swell = follow(self._swell, eased(bass, SWELL_SCALE), SWELL_FOLLOW, dt)
        self._top = follow(self._top, high, (TOP_MEAN_SECONDS, TOP_MEAN_SECONDS), dt)
        above = unit(GLITTER_SHARES[0] * (high - self._top) + GLITTER_SHARES[1] * high)
        self._glitter = follow(self._glitter, above, GLITTER_FOLLOW, dt)
        self._sing(voice, dt, live)
        self._spark(tuple(float(v) for v in tops) if live else (0.0,) * len(self._means), STREETS[street], dt)
        self._beat = follow(self._beat, self._struck, BEAT_FOLLOW, dt)
        self._struck *= math.exp(-dt / BEAT_FOLLOW[1])
        self._lights *= math.exp(-dt / WINDOW_STAYS)
        self._strong = max(self._strong * math.exp(-dt / WAVE_STAYS), self._swell)
        self._surge *= math.exp(-dt / SURGE_SECONDS)
        # The frame before always counts: after one longer than the span a hit would have nothing to stand above.
        recent = tuple(one for one in self._parts if 0.0 <= self._time - one[0] <= HIT_SPAN) or self._parts[-1:]
        self._parts = (*recent, (self._time, bass, mid, high))
        for onset in onsets:
            if onset.serial > self._onset_serial:
                self._onset_serial = onset.serial
                if live:
                    self._hit(onset, STREETS[street], float(intensity))
        self._light(voice, dt)
        self._strikes = tuple(one for one in self._strikes
                              if self._time - one[3] < strike_life(abs(one[2])))[:CONCRETE_RAIN_STRIKES]
        strikes = tuple(v for x, z, strength, when in self._strikes if when <= self._time
                        for v in (x, z, strength, self._time - when))
        past = self._remember((unit(SWELL_SHARE * self._swell * (1.0 - 0.5 * self._beat) + self._beat), self._bend, self._stir), dt)
        return ConcreteRainSnapshot(self._time, self._weather, self._fall, self._heard, self._loud, self._stir, self._voice, self._window,
                                    self._runoff, self._surge, self._glitter, self._flares, strikes, past, self._waves, self._time - self._row * HEARD_STEP)

    def _hit(self, onset, street: Street, intensity: float) -> None:
        """A kick or a snare just heard: what it does to the road, and its drops newest first."""
        if onset.kind not in HIT_SCALE:
            return
        now = self._parts[-1]
        jumps = [now[part] - min(one[part] for one in self._parts) for part in (1, 2, 3)]
        heard = audible(float(onset.loudness))
        strength = hit_strength(onset.kind, (jumps[0] if onset.kind == "kick" else max(jumps[1:])) * heard, intensity)
        if strength <= 0.0:
            return
        high = BEAT_LIFTS * strength ** BEAT_CURVE * (1.0 if onset.kind == "kick" else BEAT_SNARE)
        self._struck, self._strong = max(self._struck, high), max(self._strong, unit(high))
        beat = strength if onset.kind == "kick" else hit_strength("snare", WINDOW_BOTH * min(jumps[1:]) * heard, intensity)
        self._lights = max(self._lights, window_hit(min(beat, strength)))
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
        """How the voice bends the columns after ``dt`` at ``voice``: as far as it is loud, each syllable to the other side, and
        not at all where nobody sings."""
        self._sung = follow(self._sung, voice, SYLLABLE_FOLLOW, dt)
        self._trough = min(self._sung, follow(self._trough, self._sung, TROUGH_FOLLOW, dt))
        if self._time - self._syllable < SYLLABLE_APART:
            self._trough = max(self._trough, self._sung)
        elif live and self._sung - self._trough >= SYLLABLE_RISES:
            self._trough, self._syllable, self._side = self._sung, self._time, -self._side
        self._bend = follow(self._bend, self._side * eased(self._voice, BEND_SCALE), (BEND_FOLLOW, BEND_FOLLOW), dt)

    def _light(self, voice: float, dt: float) -> None:
        """How far the beat, or a voice without one, has turned the lit windows up after ``dt`` at ``voice``."""
        self._voices = (*(one for one in self._voices if self._time - one[0] <= VOICE_HEARS), (self._time, voice))
        middle = sorted(level for _when, level in self._voices)[len(self._voices) // 2]
        low, high = WINDOW_BASS
        drum = unit((self._parts[-1][1] - min(one[1] for one in self._parts) - low) / (high - low))
        self._lights = max(self._lights, WINDOW_CLICKS * drum * self._click ** CLICK_POWER)
        self._window = follow(self._window, max(self._lights, window_voice(middle)), WINDOW_FOLLOW, dt)

    def _spark(self, tops: tuple[float, ...], street: Street, dt: float) -> None:
        """What the highest notes give the lamps after ``dt``: to each its own bands', up at once and gone within the note."""
        self._means = tuple(follow(mean, top, (FLARE_MEAN_SECONDS, FLARE_MEAN_SECONDS), dt) for mean, top in zip(self._means, tops))
        above = tuple(max(0.0, top - mean) / whole for top, mean, whole in zip(tops, self._means, FLARE_WHOLE))
        most = max(above)
        self._click = unit((most - FLARE_LEAST) / (1.0 - FLARE_LEAST))
        strong = tuple(unit((one - FLARE_LEAST) / (1.0 - FLARE_LEAST)) * (one / most) ** FLARE_APART if one > FLARE_LEAST else 0.0 for one in above)
        flares, sparks = list(self._flares), list(self._sparks)
        for n, lamp in enumerate(street.lamps):
            wants, (began, aim) = max((strong[band] for band in lamp.sparks), default=0.0), sparks[n]
            since = self._time - self._lit if n in street.together else FLARE_RESTS
            if wants > flares[n] + 0.1 and self._time - began >= FLARE_RESTS and (since >= FLARE_RESTS or since <= FLARE_JOINS):
                began, aim = self._time, 0.0
                if n in street.together and since > FLARE_JOINS:
                    self._lit = self._time
            rises = self._time - began <= FLARE_RISES
            sparks[n] = (began, max(aim, wants) if rises else 0.0)
            flares[n] = follow(flares[n], sparks[n][1] if rises else min(wants, flares[n]), FLARE_FOLLOW, dt)
        self._flares, self._sparks = tuple(flares), tuple(sparks)

    def _remember(self, now: tuple[float, float, float], dt: float) -> tuple[float, ...]:
        """The road's record after ``dt`` of ``now`` (how high, how far bent, how stirred), newest first, three numbers a sample.

        The samples keep to the clock's own grid, and what is heard between two goes to both by how near it lies: a beat
        keeps its place between them, and its crest runs down the road without a jump."""
        row = int(self._time / HEARD_STEP) + 1
        while self._row < row:
            weight, *sums = self._filling.pop()
            self._settled = (*((v / weight for v in sums) if weight > 0.0 else now), *self._settled[:-3])
            self._filling.insert(0, [0.0] * 4)
            self._waves = (self._strong, *self._waves[:-1])
            self._row += 1
        if self._strong > self._waves[0]:      # a wave's foot lies in the two that are still being heard
            self._waves = (self._strong, max(self._strong, self._waves[1]), *self._waves[2:])
        part = self._time / HEARD_STEP - (row - 1)
        for sample, share in zip(self._filling, (part, 1.0 - part)):
            for n, v in enumerate((1.0, *now)):
                sample[n] += dt * share * v
        return (*(v for weight, *sums in self._filling for v in (now if weight <= 0.0 else (s / weight for s in sums))), *self._settled)


__all__ = ["ConcreteRainFrameRuntime", "ConcreteRainSnapshot", "MAX_STEP_SECONDS", "flare_levels", "kick_drops", "snare_drops", "strike_life"]
