"""Concrete Rain from the music to its record and its picture: what the street hears, what the camera may do, what the
program is told, and that a still shows a whole street."""
from __future__ import annotations

import math
import re
from types import SimpleNamespace

import pytest

from core.settings.concrete_rain_streets import FLARE_BANDS, HEARD_SAMPLES, HEARD_STEP, LAMPS, NAMES, STREETS
from tests._visualizer_frozen_settings import frozen_visualizer_settings

MODE = "concrete_rain"
IDENTITY = {"identity": (1, 1, 1), "source_identity": (1, 1)}
TOPS = len(FLARE_BANDS) - 1


def _runtime(seed=5):
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import ConcreteRainFrameRuntime

    return ConcreteRainFrameRuntime(seed)


def _hit(serial, at, kind="kick"):
    from widgets.spotify_visualizer.transient_bus import MUSICAL_USUAL_LOUDNESS, MusicalOnset

    return MusicalOnset(serial=serial, timestamp=at, kind=kind, strength=1.0, magnitude=2.0,
                        loudness=MUSICAL_USUAL_LOUDNESS, presence=1.5)


def _step(runtime, now, *, onsets=(), playing=True, intensity=0.8, level=6.5, bands=None, voice=0.5, tops=(0.0,) * TOPS, street=NAMES[0],
          **identity):
    """One capture. In the frame a hit falls in, bass, middle and top stand well above what they are without one."""
    struck = any(abs(now - onset.timestamp) < 0.005 for onset in onsets)
    bands = bands or ((0.6, 0.5, 0.4) if struck else (0.3, 0.2, 0.1))
    return runtime.advance(onsets=onsets, now_ts=now, playing=playing, intensity=intensity, level=level, body_bands=bands,
                           voice=voice, tops=tops, street=street, **{**IDENTITY, **identity})


def _parameters(**changed):
    settings = frozen_visualizer_settings(MODE)
    return {**{k: v for k, v in settings.items() if k.startswith(MODE + "_")}, "scene3d_detail": "High", **changed}


def _state(parameters=None, **values):
    from widgets.spotify_visualizer.render_state import ConcreteRainFrame, freeze_render_fields

    return ConcreteRainFrame(parameters=freeze_render_fields(parameters or _parameters()), **values)


def _snapshot(parameters=None, size=(640.0, 360.0), **values):
    from ui.studio.native_viewport import studio_presentation, studio_snapshot

    return studio_snapshot(_state(parameters, **values), studio_presentation(MODE, size, None, (), dpr=1.0), 1)


# ------------------------------------------------------------------------------------------------- what it hears

def test_the_weather_does_not_depend_on_the_frame_rate():
    def after(rate, change):
        runtime = _runtime()
        for frame in range(4 * rate + 1):
            now = frame / rate
            last = _step(runtime, now, intensity=0.9 if now < change else 0.1, level=8.0 if now < change else 3.0,
                         onsets=(_hit(1, 1.0),) if now >= 1.0 else ())
        return last

    slow, fast = after(30, 3.6), after(90, 3.6)
    for name in ("time", "weather", "fall", "heard", "loud", "stir", "voice", "window", "runoff", "surge", "glitter"):
        assert getattr(slow, name) == pytest.approx(getattr(fast, name), abs=0.02), name
    assert slow.past_age == pytest.approx(fast.past_age) and slow.past == pytest.approx(fast.past, abs=0.12)
    assert slow.strikes == pytest.approx(fast.strikes)
    assert abs(after(90, 3.2).loud - fast.loud) > 0.05                    # control: another song is another rain


def test_a_lamp_gives_its_whole_light_whatever_plays_and_sparks_only_come_on_top():
    """A lamp never gives less than on a street nobody plays to: one that dims and comes back reads as blinking eyes, and
    half the lamps light the whole scene (operator, 23 Dec)."""
    from rendering.native.concrete_rain_values import water_values

    for name in NAMES:
        read = _parameters(**{f"{MODE}_street": name})

        def light(**heard):
            values = water_values(_state(read, **heard))
            return [v for n, v in enumerate(values["u_lamp_light"]) if n % 4 != 3], values["u_flare"]

        steady, dark = light(heard=0.0)
        assert min(steady) > 0.0 and set(dark) == {0.0}
        for heard in (dict(loud=0.0), dict(loud=0.4, voice=1.0, window=1.0, surge=1.0, stir=1.0), dict(loud=1.0, glitter=1.0, flares=(0.5,) * LAMPS)):
            now, sparks = light(heard=1.0, **heard)
            assert now == steady and min(sparks) >= 0.0, (name, heard)
        assert set(light(heard=1.0, flares=(0.5,) * LAMPS)[1]) == {0.5}                    # control: a spark does get there


def test_the_rain_and_the_windows_hear_only_what_plays_now():
    """The operator, 23 Dec: "literally against our fucking rules to rely on dynamic/adaptive instead of absolutes". The same
    music is the same rain, pipe, air and window light after silence and after a loud song, and a held sound stays held."""
    def after(level, voice):
        runtime, seen = _runtime(), []
        for frame in range(90 * 14):
            now = frame / 90.0
            first = now < 8.0
            wave = 0.5 + 0.5 * math.sin(4.0 * now)
            last = _step(runtime, now, level=level if first else 4.0 + 5.0 * wave, voice=voice if first else 0.3 + 0.4 * wave)
            if now >= 12.0:
                seen.append((last.loud, last.runoff, last.window))
        return seen

    quiet, loud = after(0.0, 0.0), after(12.0, 1.0)
    assert max(abs(a - b) for one, other in zip(quiet, loud) for a, b in zip(one, other)) < 0.01
    assert max(one[0] for one in quiet) - min(one[0] for one in quiet) > 0.3                 # control: it does move

    runtime, held = _runtime(), []
    for frame in range(90 * 12):
        last = _step(runtime, frame / 90.0, level=7.0, voice=0.6)
        held.append((last.loud, last.window))
    assert held[180] == pytest.approx(held[-1], abs=0.01)


def test_the_rain_has_its_whole_range_from_soft_to_loud_and_never_stands_at_the_top():
    """The operator, 23 Dec: "it feels like idle->100. Not granular ... we should be 0.1-1.0"."""
    from rendering.native.concrete_rain_values import water_values
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import rain_level

    def rain(level):
        return water_values(_state(_parameters(concrete_rain_rain=0.15, concrete_rain_rain_reactivity=0.85), heard=1.0,
                                   loud=rain_level(level)))["u_water"][1]

    steps = [rain(level) for level in (0.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 12.0)]
    assert steps[0] < 0.12 and steps[3] < 0.45 and steps[-3] > 0.75 and 0.9 < steps[-1] < 1.0
    assert all(b > a for a, b in zip(steps, steps[1:]))


def test_at_rest_a_light_drizzle_falls_slowly_and_music_brings_more():
    from rendering.native.concrete_rain_values import water_values

    def rain(rests, **heard):
        return water_values(_state(_parameters(concrete_rain_rain=rests), **heard))["u_water"][1]

    assert rain(0.0) == 0.0 < rain(0.12)
    assert rain(0.12) < 0.6 * rain(0.12, heard=1.0) < 0.6 * rain(0.12, heard=1.0, loud=0.5) < 0.6 * rain(0.12, heard=1.0, loud=1.0)

    def pace(playing):
        runtime = _runtime()
        for frame in range(90 * 8):
            before = _step(runtime, frame / 90.0, playing=playing)
        after = _step(runtime, 90 * 8 / 90.0, playing=playing)
        return [(getattr(after, name) - getattr(before, name)) * 90.0 for name in ("time", "weather", "fall")]

    at_rest, in_music = pace(False), pace(True)
    assert at_rest[0] == pytest.approx(1.0) and max(at_rest[1:]) < 0.5                      # what a hit throws is real, the weather slow
    assert in_music == pytest.approx([1.0] * 3, abs=0.01)


def test_what_was_heard_before_does_not_change_how_a_hit_shows():
    """A hit is as strong as its own part of the music jumps. What the bus says of it against the song so far says
    nothing: cold or after a loud stretch, the same sound is the same water."""
    from dataclasses import replace

    def shown(bands=None, **heard):
        runtime = _runtime()
        _step(runtime, 1.0)
        landed = _step(runtime, 1.02, onsets=(replace(_hit(1, 1.02), **heard),), bands=bands)
        return landed.strikes, max(_step(runtime, 1.06).past[0::3])                          # its drop, and the wave it sends

    cold, hot = shown(presence=1.2, magnitude=2.0, strength=1.0), shown(presence=0.3, magnitude=0.1, strength=0.1)
    assert cold[1] > 0.1 and cold == hot
    softer = shown(bands=(0.5, 0.5, 0.4))
    assert 0.0 < softer[0][2] < cold[0][2] and 0.0 < softer[1] < cold[1]                    # control: a softer hit is less
    unheard = shown(loudness=0.0)
    assert unheard[0] == () and unheard[1] < 0.5 * cold[1]                                  # near-silence throws nothing; its bass is a swell, no beat


def test_a_hit_lands_when_it_is_heard_newest_first_and_in_the_same_place_every_time():
    def run():
        runtime, seen = _runtime(), []
        for frame in range(108):
            now = frame / 90.0
            heard = [_hit(n + 1, at) for n, at in enumerate((0.2, 0.6, 1.0)) if at <= now]
            seen.append(_step(runtime, now, onsets=heard))
        return seen

    seen = run()
    counts = [len(s.strikes) // 4 for s in seen]
    assert counts[:17] == [0] * 17 and counts[-1] >= 3 and counts == sorted(counts)      # nothing before the music
    for snapshot, before in zip(seen[1:], seen):
        ages = snapshot.strikes[3::4]
        assert list(ages) == sorted(ages)
        if len(snapshot.strikes) > len(before.strikes):
            assert ages[0] < 1.0 / 90.0                                   # shown in the frame it lands in
    assert [s.strikes for s in run()] == [s.strikes for s in seen]
    places = set(zip(seen[-1].strikes[0::4], seen[-1].strikes[1::4]))
    assert len(places) == counts[-1]                                                      # each drop its own place
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import KICK_THROWS, strike_life

    runtime = _runtime()
    _step(runtime, 0.0, onsets=(_hit(1, 0.0),))
    for frame in range(1, int(90 * (strike_life(KICK_THROWS[1]) + 0.5))):                    # its last drops land a little later
        last = _step(runtime, frame / 90.0)
    assert last.strikes == ()


def test_kicks_and_snares_land_in_places_of_their_own():
    def after(kind):
        runtime = _runtime()
        _step(runtime, 0.0)
        _step(runtime, 0.1, onsets=(_hit(1, 0.1, kind),))
        return _step(runtime, 0.2)

    kick, snare = after("kick"), after("snare")
    assert kick.surge > 0.0 == snare.surge
    assert max(kick.past[0::3]) > max(snare.past[0::3]) > 0.0                              # both go down the road, the beat higher
    assert 1 <= len(kick.strikes) // 4 < len(snare.strikes) // 4                          # one heavy drop; a row
    assert not set(kick.strikes[0::4]) & set(snare.strikes[0::4])


def _beat(times, rate, seconds, step=None):
    """The snapshots of kicks at ``times`` whose bass is up for one tick and gone in the next few, ``rate`` ticks a second."""
    runtime, seen, told = _runtime(), [], 0
    for frame in range(int(seconds * rate) + 1):
        now = frame / rate
        fresh = tuple(_hit(n + 1, at) for n, at in enumerate(times) if n >= told and at <= now)
        told += len(fresh)
        since = min((now - at for at in times if at <= now), default=9.0)
        bass = 0.25 + 0.5 * math.exp(-since / 0.03)
        seen.append((step or _step)(runtime, now, onsets=fresh, bands=(bass, 0.2, 0.1), voice=0.0))
    return seen


def _landed(seen):
    """When each drop landed, and how large."""
    return {round(s.time - s.strikes[n + 3], 3): s.strikes[n + 2] for s in seen for n in range(0, len(s.strikes), 4)}


def test_every_kick_heard_at_the_engines_own_pace_lands_and_goes_down_the_road():
    """The engine answers 90 times a second. No kick between two of the others may be lost, however they lie to the ticks,
    also two close together: a beat with holes in it is another rhythm."""
    times = [0.301 + 0.237 * n for n in range(12)] + [3.2, 3.31]
    seen = _beat(times, 90, 3.6)
    landed = _landed(seen)
    assert all(any(0.0 <= at - time <= 1.5 / 90.0 for at in landed) for time in times), landed
    firsts = [next(size for at, size in sorted(landed.items()) if at >= time) for time in times]
    assert min(firsts) > 0.8 * max(firsts)                                                # as hard, as large
    crests = set()
    for snapshot in seen:                                                                 # settled samples alone: the two newest are still being heard
        high = snapshot.past[6::3]
        for n, (newer, top, older) in enumerate(zip(high, high[1:], high[2:])):
            if newer < top >= older and top > 0.2:                                            # its place between the samples, by the two beside it
                crests.add(round(snapshot.time - snapshot.past_age - HEARD_STEP * (n + 3 + 0.5 * (newer - older) / (newer - 2.0 * top + older)), 4))
    after = [min((crest - time for crest in crests if crest > time), default=9.0) for time in times]      # the water follows a hit by some twentieth of a second
    assert max(after) < 0.1 and max(after) - min(after) < 0.75 * HEARD_STEP, after             # and by the same for each, closer than two samples lie: the rhythm stays


def test_the_lab_hears_every_tick_of_a_recording_however_few_frames_are_asked_for():
    """What the mode is judged on is the app's own feed: at 60 frames a second a third of the kicks was lost once."""
    import numpy as np

    from tools.labs.concrete_rain.songs import Heard, play

    when = np.arange(0.0, 4.0, 1.0 / 90.0)
    struck = {int(tick): (SimpleNamespace(serial=n + 1, kind="kick", magnitude=2.0, loudness=60.0, presence=1.5),)
              for n, tick in enumerate(range(40, len(when) - 30, 17))}
    bass = np.full(len(when), 0.25)
    for tick in struck:                                                                   # up for two ticks only
        bass[tick:tick + 2] = 0.75
    song = Heard("made", when, np.full(len(when), 0.8), np.zeros(len(when)), np.stack([bass, bass * 0.0 + 0.2, bass * 0.0 + 0.1], 1),
                 np.full(len(when), 2048), np.zeros((len(when), 0), np.float32), struck)

    def drops(rate):
        return len({place for _at, s in play(song, NAMES[0], rate=rate) for place in zip(s.strikes[0::4], s.strikes[1::4], s.strikes[2::4]) if place[2] > 0.4 * max(s.strikes[2::4])})

    assert drops(60.0) == drops(90.0) >= len(struck)
    assert drops(45.0) >= len(struck)


def test_more_hits_than_the_record_holds_keep_the_newest():
    from widgets.spotify_visualizer.render_state import CONCRETE_RAIN_STRIKES

    runtime = _runtime()
    for frame in range(6 * CONCRETE_RAIN_STRIKES):                       # a hit every other frame: each one a rise
        now = frame / 180.0
        last = _step(runtime, now, onsets=(_hit(frame + 1, now),) if frame % 2 else ())
    ages = last.strikes[3::4]                                  # those about to land have their place already
    assert CONCRETE_RAIN_STRIKES - 8 <= len(ages) <= CONCRETE_RAIN_STRIKES and ages[0] == 0.0 and max(ages) < 0.5


def test_the_clock_neither_jumps_nor_starts_again():
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import MAX_STEP_SECONDS

    runtime, times = _runtime(), []
    for now in (0.0, 0.01, 0.02):
        times.append(_step(runtime, now).time)
    times.append(_step(runtime, 60.0).time)                                              # a gap no one drew
    times.append(_step(runtime, 60.01, playing=False).time)
    times.append(_step(runtime, 60.02, identity=(1, 2, 3), source_identity=(2, 3)).time)  # another activation
    steps = [b - a for a, b in zip(times, times[1:])]
    assert all(0.0 < step <= MAX_STEP_SECONDS + 1e-9 for step in steps), steps


def _heard_at(snapshot, seconds_ago, signal=0):
    """What the road's record says of a moment ``seconds_ago``: 0 how high, 1 how far bent, 2 how stirred."""
    at = (seconds_ago - snapshot.past_age) / HEARD_STEP
    low = max(0, min(HEARD_SAMPLES - 2, int(at)))
    rows, share = snapshot.past[signal::3], at - low
    return rows[low] * (1.0 - share) + rows[low + 1] * share


def test_the_road_holds_what_was_heard_in_its_order_and_only_moves_it_on():
    """A record: what the bass did a second ago stands where a second's way down the road is, as it was, until it is past."""
    def bass(now):
        return 0.8 if 1.0 <= now < 1.4 or 1.8 <= now < 1.9 else 0.0

    runtime, seen = _runtime(), []
    for frame in range(90 * 5):
        now = frame / 90.0
        seen.append(_step(runtime, now, bands=(bass(now), 0.0, 0.0), voice=0.0))
    at_two = seen[180]
    assert _heard_at(at_two, 0.8) > 0.3 and _heard_at(at_two, 0.15) > 0.2                  # the held note, and the short one after it
    assert _heard_at(at_two, 1.2) == pytest.approx(0.0, abs=0.01) and _heard_at(at_two, 0.35) < 0.5 * _heard_at(at_two, 0.8)
    later = seen[225]                                                                      # half a second on: the same, half a second farther
    for ago in (0.3, 0.5, 0.8, 1.0):
        assert _heard_at(later, ago + 0.5) == pytest.approx(_heard_at(at_two, ago), abs=0.03), ago
    assert max(seen[-1].past[0::3]) < 0.01                                                 # silence is flat water


def test_a_wave_keeps_how_strong_its_hit_was_all_the_way_down_the_road():
    runtime, seen = _runtime(), []
    for frame in range(90 * 3):
        now = frame / 90.0
        onsets, bands = ((_hit(1, 1.0),), None) if frame == 90 else ((_hit(2, 2.0),), (0.42, 0.3, 0.2)) if frame == 180 else ((), None)
        seen.append(_step(runtime, now, onsets=onsets, bands=bands or ((0.3, 0.2, 0.1) if not onsets else None)))

    def strong(snapshot, heard_at):
        return snapshot.waves[round((snapshot.time - heard_at - snapshot.past_age) / HEARD_STEP)]

    start = seen[90].time
    first, second = strong(seen[225], start), strong(seen[225], start + 1.0)
    assert first > second + 0.1 > strong(seen[225], start + 0.9) + 0.1                      # the hard hit's, the soft one's, and what lies between
    assert (strong(seen[260], start), strong(seen[260], start + 1.0)) == pytest.approx((first, second))


def test_a_voice_bends_the_road_and_each_syllable_the_other_way():
    def bends(voice, seconds=2.0, **silent):
        runtime = _runtime()
        for frame in range(int(seconds * 90)):
            last = _step(runtime, frame / 90.0, bands=(0.0, 0.0, 0.0), voice=voice(frame / 90.0), **silent)
        return last.past[1::3]

    held = bends(lambda t: 0.7 if t >= 0.4 else 0.0)
    assert max(map(abs, held)) > 0.3 and (min(held) > -0.05 or max(held) < 0.05)            # one note, one side
    spoken = bends(lambda t: 0.7 if t % 0.5 < 0.3 else 0.05)
    assert min(spoken) < -0.2 and max(spoken) > 0.2
    assert max(map(abs, bends(lambda t: 0.3 if t >= 0.4 else 0.0))) < max(map(abs, held))   # softer, less
    assert set(bends(lambda t: 0.7, playing=False)) == {0.0} == set(bends(lambda t: 0.0))


def test_the_windows_pulse_with_the_drums_and_sink_gently_and_a_voice_only_carries_them():
    """The operator, 24 Dec: the beat "should be what primarily drives the window light but have a gentle decay"."""
    def windows(hits=(), voice=0.0, seconds=4.0, kind="kick", jump=0.6, **silent):
        runtime, seen, serial = _runtime(), [], 0
        for frame in range(int(seconds * 90)):
            now, struck = frame / 90.0, ()
            if any(abs(now - when) < 1.0 / 180.0 for when in hits):
                serial += 1
                struck = (_hit(serial, now, kind),)
            loud = 0.2 + (jump if struck else 0.0)
            seen.append(_step(runtime, now, onsets=struck, bands=(loud, loud, loud), voice=voice(now) if callable(voice) else voice, **silent).window)
        return seen

    for kind in ("kick", "snare"):
        one = windows((1.0,), kind=kind)
        top = one.index(max(one))
        assert set(one[:90]) == {0.0} and max(one) > 0.6 and top - 90 <= 14                 # there with the hit
        assert one[top + 27] > 0.5 * max(one) and one[top + 54] > 0.15 * max(one)           # and gently down, not gone in a blink
        assert one[-1] < 0.05 and all(b <= a for a, b in zip(one[top:], one[top + 1:]))
        assert max(windows((1.0,), kind=kind, jump=0.12)) < 0.1 < max(windows((1.0,), kind=kind, jump=0.4)) < max(one) + 0.05   # what comes between the beats stays out
    # A snare is heard in the middle and at the top at once; a sung syllable and a hat, each in one of them, turn nothing up.
    def snare(mid, high):
        runtime, seen = _runtime(), []
        for frame in range(180):
            struck = (_hit(1, frame / 90.0, "snare"),) if frame == 90 else ()
            seen.append(_step(runtime, frame / 90.0, onsets=struck, bands=(0.2, 0.2 + mid * bool(struck), 0.2 + high * bool(struck)), voice=0.0).window)
        return max(seen)

    assert max(snare(0.6, 0.05), snare(0.05, 0.6)) < 0.02 < 0.5 < snare(0.35, 0.6)
    # A drum the analysis names no hit has its click at the top over a jump of the bass: it lights them by both. A hat's click, or
    # a swell of the bass alone, does not.
    def click(bass, top):
        runtime = _runtime()
        return max(_step(runtime, frame / 90.0, bands=(0.2 + bass * (90 <= frame < 93), 0.2, 0.2), voice=0.0,
                         tops=(top * (90 <= frame < 93),) * TOPS).window for frame in range(180))

    assert max(click(0.0, 0.8), click(0.5, 0.0)) == 0.0 < click(0.15, 0.8) < click(0.5, 0.8) and click(0.5, 0.8) > 0.4
    # The beat of a song, two hits a second: each stands clear of the light before it, and none is held at the top.
    beat = windows(tuple(0.5 * n for n in range(1, 16)), seconds=8.0)[270:]
    assert max(beat) - min(beat) > 0.25 and max(beat) < 0.98
    rises = sum(b > a and not c > b for a, b, c in zip(beat, beat[1:], beat[2:]))
    assert rises <= 2 * len(beat) / 90.0 + 1
    # A voice alone moves them a little; over a beat it hides nothing.
    sung = windows(voice=lambda t: 0.8 if 1.0 <= t < 2.0 else 0.0)
    assert set(sung[:90]) == {0.0} and 0.1 < max(sung) < 0.25 and sung[-1] < 0.02
    assert max(windows((1.0,), voice=0.8)) == pytest.approx(max(windows((1.0,))), abs=0.05)
    assert max(windows(voice=lambda t: 0.9 if 0.2 <= t % 0.4 < 0.24 else 0.2)[90:]) < 0.02    # a drum in the voice's range is no voice
    assert set(windows((1.0,), voice=0.8, playing=False)) == {0.0}


def test_the_grass_is_the_streets_and_a_change_of_it_marches_the_street_anew():
    """Its number reaches the scene whole, none as well; only what the kept street shows starts it over."""
    from core.kept_street import KeptStreet
    from rendering.native.concrete_rain_values import street_values

    presentation, held, seen = _snapshot().presentation, KeptStreet(), []
    for grass in (0, 0, 3, 3, 0):
        values = street_values(_parameters(concrete_rain_grass=grass), presentation, held)
        seen.append((values["u_street_ground"][1], values["u_street_plan"][0]))
    assert [tufts for tufts, _view in seen] == [0.0, 0.0, 3.0, 3.0, 0.0]
    views = [view for _tufts, view in seen]
    assert views[0] == views[1] != views[2] == views[3] != views[4]


@pytest.mark.parametrize("street", NAMES)
def test_the_highest_notes_spark_each_in_lamps_of_their_own_and_never_fast(street):
    """A light that blinks faster than three times a second is a danger to some eyes, however fast the hats go."""
    lamps, together = STREETS[street].lamps, STREETS[street].together

    def flares(tops, seconds=6.0, **silent):
        runtime = _runtime()
        return [_step(runtime, frame / 90.0, tops=tops(frame / 90.0), street=street, **silent).flares for frame in range(int(seconds * 90))]

    def notes(band, every, long=0.04, level=0.9):
        return lambda t: tuple(level if n == band and t >= 0.5 and (t - 0.5) % every < long else 0.05 for n in range(TOPS))

    for band in range(TOPS):
        seen = flares(notes(band, 9.0))
        lit = {n for n in range(LAMPS) if max(one[n] for one in seen) > 0.3}
        assert lit == {n for n, lamp in enumerate(lamps) if band in lamp.sparks} != set(), band
        assert max(seen[-1]) < 0.02 and max(seen[int(0.5 * 90) + 54]) < 0.1, band            # small and quick: gone within the note
    for every in (0.09, 0.13, 0.21):
        seen = flares(lambda t: tuple(notes(n, every)(t + 0.031 * n)[n] for n in range(TOPS)))

        def rises(which):
            firsts = []
            for n in which:                                                                 # a spark is a climb by a fifth, from whatever is left of the last one
                least = seen[0][n]
                for frame in range(1, len(seen)):
                    before, now = seen[frame - 1][n], seen[frame][n]
                    if now < before:
                        least = now
                    elif now > least + 0.2 >= before:
                        firsts.append(frame / 90.0)
            kept = []
            for one in sorted(firsts):                                                    # lamps that spark at once are one light
                if not kept or one - kept[-1] > 0.12:
                    kept.append(one)
            return kept

        for which in (*((n,) for n in range(LAMPS)), together):
            times = rises(which)
            assert all(sum(start <= one < start + 1.0 for one in times) <= 3 for start in times), (every, which)
        assert len(rises(together)) >= 6                                                    # control: it does go on sparking
    assert not any(map(any, flares(notes(1, 0.3), playing=False)))


def test_paused_or_foreign_music_brings_no_hits_and_lets_the_rain_ease():
    for silent in ({"playing": False}, {"source_identity": (9, 9)}):
        runtime = _runtime()
        for frame in range(180):
            wet = _step(runtime, frame / 90.0)
        for frame in range(180, 900):
            dry = _step(runtime, frame / 90.0, onsets=(_hit(frame, frame / 90.0),), **silent)
        assert dry.strikes == () and dry.loud < 0.3 * wet.loud
        after = _step(runtime, 10.0, onsets=(_hit(899, 9.9),))                           # taken while silent: gone
        assert after.strikes == ()


def _seen_from_home(street, x, z):
    """Where the ground at (x, z) shows from the street's home on a wide card: (across, down) of the half-card."""
    from core.settings.concrete_rain_camera import HOME_FOCAL

    across, down, ahead = x - street.eye[0], street.eye[1], z - street.eye[2]
    c, s = math.cos(street.yaw), math.sin(street.yaw)
    across, ahead = across * c - ahead * s, across * s + ahead * c
    c, s = math.cos(street.pitch), math.sin(street.pitch)
    down, ahead = down * c - ahead * s, down * s + ahead * c
    return across / ahead * HOME_FOCAL * 2.0, down / ahead * HOME_FOCAL * 2.0 * 16.0 / 9.0


@pytest.mark.parametrize("name", NAMES)
def test_every_hit_lands_where_the_home_view_shows_it(name):
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import kick_drops, snare_drops

    street = STREETS[name]
    kicks = [kick_drops(street, number, 1.0)[0] for number in range(200)]
    rows = [snare_drops(street, 5, number, 1.0) for number in range(60)]
    for x, z, _strength, _after in [*kicks, *(drop for row in rows for drop in row)]:
        across, down = _seen_from_home(street, x, z)
        assert abs(across) < 1.0 and 0.0 < down < 1.0, (x, z)
    narrow = (16.0 / 9.0) / 1.5                                                          # a card of 3:2 shows less at its sides
    for x, z, _strength, _after in kicks:                                                # and the whole crown stands in it, .2 m to each side
        assert max(abs(_seen_from_home(street, x + side, z)[0]) for side in (-0.2, 0.2)) * narrow < 1.0, (x, z)
    for x, z, _strength, _after in (drop for row in rows for drop in row):
        assert abs(_seen_from_home(street, x, z)[0]) * narrow < 1.0, (x, z)
    assert max(k[0] for k in kicks) - min(k[0] for k in kicks) > 1.0                    # spread, not one spot
    from rendering.gl_programs.concrete_rain import KICK_LEAST

    assert max(drop[2] for row in rows for drop in row) < KICK_LEAST < min(kick[2] for kick in kicks)      # the hardest snare is no kick
    for strength in (0.0, 0.3, 0.6, 1.0):                                                 # and as hard a kick always throws more
        largest = max(drop[2] for number in range(60) for drop in snare_drops(street, 5, number, strength))
        assert min(kick_drops(street, number, strength)[0][2] for number in range(60)) > largest
    assert len({tuple(round(v, 1) for v in row[0][:2]) for row in rows}) > 3


# --------------------------------------------------------------------------------------------- what the camera may do

def test_the_camera_stands_at_the_streets_home_and_turns_only_as_far_as_the_street_holds():
    from core.settings import concrete_rain_camera as camera

    aspect = 16.0 / 9.0
    moved = {}
    for name, street in STREETS.items():
        home, aim = camera.street_view(_parameters(concrete_rain_street=name), aspect)
        assert home[:3] == pytest.approx(street.eye) and home[3] == pytest.approx(camera.HOME_FOCAL, abs=0.002)
        assert aim == pytest.approx((street.yaw, street.pitch), abs=1e-6)
        yaws, pitches = [], []
        for turn in (-9.0, 9.0):
            for tilt in (-9.0, 9.0):
                eye, (yaw, pitch) = camera.street_view(
                    _parameters(concrete_rain_street=name,
                                concrete_rain_turn=max(camera.TURN_RANGE[0], min(camera.TURN_RANGE[1], turn)),
                                concrete_rain_tilt=max(camera.TILT_RANGE[0], min(camera.TILT_RANGE[1], tilt))), aspect)
                yaws.append(math.degrees(yaw - street.yaw))
                pitches.append(math.degrees(pitch - street.pitch))
                across, away = eye[0] - street.eye[0], eye[2] - street.eye[2]              # in the home view's own axes
                c, s = math.cos(street.yaw), math.sin(street.yaw)
                moved.setdefault((turn, tilt), []).append((across * c - away * s, eye[1] - street.eye[1], across * s + away * c))
        assert max(yaws) == pytest.approx(camera.YAW_LIMIT_DEG) and min(yaws) == pytest.approx(-camera.YAW_LIMIT_DEG)
        assert max(map(abs, pitches)) <= camera.PITCH_LIMIT_DEG + 1e-6 and max(pitches) > 0.0 > min(pitches)
    for places in moved.values():                                                          # the same turn is the same step
        assert all(place == pytest.approx(places[0]) for place in places)


def test_the_settings_admit_exactly_the_cameras_range():
    from core.settings import concrete_rain_camera as camera
    from core.settings.visualizer_mode_settings import require_mode_settings

    spec = require_mode_settings(MODE)
    for name, (low, high) in (("turn", camera.TURN_RANGE), ("tilt", camera.TILT_RANGE),
                              ("scene_scale", camera.DOLLY_RANGE), ("camera_fov", camera.FOV_RANGE)):
        control = spec.control(f"{MODE}_{name}")
        assert (control.low, control.high) == pytest.approx((low, high)), name


# --------------------------------------------------------------------------------------------- what the program is told

def _read_by_the_program():
    """Every block member the program's texts read, and every count and trigger its entries run on."""
    from rendering.native import concrete_rain_program as program
    from rendering.native.concrete_rain_shaders import packs

    texts = "\n".join(text for name in NAMES for text in program.texts(name).values())
    members = set(re.findall(r"vec4\s+(u_[a-z_]+)\s*(?:\[[^\]]*\])?\s*;", texts))
    passes = program.program(packs(NAMES[0]), (640, 360), 192)["passes"]
    entries = [p for p in passes if hasattr(p, "trigger")]
    fields = {value for p in entries for value in (p.trigger, *(getattr(p, "groups", None) or ())) if isinstance(value, str)}
    return {m for m in members if not m.startswith("u_srpss_")}, fields - {"once"}      # the core's own aside


def test_the_record_holds_exactly_what_the_program_reads():
    from core.visualizer_engine import concrete_rain_native_schema as schema

    members, fields = _read_by_the_program()
    assert members and fields
    assert set(schema.FIELD_NAMES) == members | fields
    from core.kept_street import KeptStreet
    from rendering.gl_programs.concrete_water import STRIKES

    assert {name: count for name, _kind, count in schema.MEMBERS if name in ("u_strikes", "u_heard", "u_flare")} == {
        "u_strikes": 4 * STRIKES, "u_heard": 4 * HEARD_SAMPLES, "u_flare": LAMPS}
    record = schema.decode(schema.encode_held(_snapshot(strikes=(1.0, 3.0, 0.5, 0.2)), KeptStreet()))
    assert set(record) == set(schema.FIELD_NAMES)
    assert list(record["u_strikes"])[:4] == pytest.approx([1.0, 3.0, 0.5, 0.2])


def test_an_upscaler_gets_the_street_alone_and_what_moves_by_itself_is_drawn_after_it():
    from rendering.native import concrete_rain_program as program
    from rendering.native.concrete_rain_shaders import packs

    built = packs(NAMES[0])
    plain = program.program(built, (640, 360), 192)
    names = [p.name for p in plain["passes"]]
    assert not {"motion", "upscale", "open"} & set(names)                                  # Native: nothing of it
    assert not any(t.scale for t in plain["targets"])
    for method in ("dlss", "fsr"):
        made = program.program(built, (640, 360), 192, method)
        passes, targets = {p.name: p for p in made["passes"]}, {t.name: t for t in made["targets"]}
        order = list(passes)
        assert [n for n in order if n not in ("motion", "upscale", "open")] == names
        step = passes["upscale"]
        assert (step.method, step.camera) == (method, "motion.u_street_lens")
        assert targets["wet"].scale == targets["motion"].scale == program.SCALE and targets["under"].scale is None
        assert (step.colour, step.depth, step.motion) == ("motion.colour", "motion.depth", "motion.motion") and passes["motion"].depth_write
        for own in ("leaves", "liquid", "body", "pour", "splashes", "streaks"):
            assert order.index(own) > order.index("upscale") and targets[passes[own].target].scale is None, own


def test_the_render_method_reaches_the_program_from_the_presentation_and_changes_no_record():
    from core.kept_street import KeptStreet
    from rendering.native.concrete_rain_values import record_values, settings, variant_of
    from widgets.spotify_visualizer import config_applier

    def parameters(method):
        host = SimpleNamespace(_scene3d_detail="High", _scene3d_render_method=method)
        config_applier._apply_spec_controls(host, frozen_visualizer_settings(MODE), logical=False)
        return config_applier.concrete_rain_parameters(host)

    native = _snapshot(parameters("Native"))
    assert "scene3d_render_method" not in parameters("Native")
    assert variant_of(native) == (NAMES[0], None, False) and settings(native, {}) == {}
    for method, step in (("DLSS", "dlss"), ("FSR", "fsr")):
        seen = _snapshot(parameters(method))
        assert variant_of(seen) == (NAMES[0], step, False)
        lens = settings(seen, {})["u_street_lens"]
        assert len(lens) == 16 and lens[15] == 0.0 and lens[5] > 0.0                       # a perspective, rows up
        assert record_values(seen, KeptStreet()) == record_values(native, KeptStreet())


@pytest.mark.parametrize("method", ("Native", "DLSS", "FSR"))
def test_vrs_on_shades_the_street_and_its_water_coarser_whatever_the_render_method_is(method):
    """From the switch as the display hands it over to the program that is drawn: the water has its rate and nothing else has
    one, so what an upscaler reads (its colour, depth and motion) is still written pixel by pixel."""
    from rendering.native.concrete_rain_program import WATER_SHADING_RATE
    from rendering.native.concrete_rain_values import program, variant_of
    from widgets.spotify_visualizer import config_applier

    def drawn(vrs):
        host = SimpleNamespace(_scene3d_detail="High", _scene3d_render_method=method, _scene3d_vrs=vrs)
        config_applier._apply_spec_controls(host, frozen_visualizer_settings(MODE), logical=False)
        return program(variant_of(_snapshot(config_applier.concrete_rain_parameters(host))))["passes"]

    def coarse(passes):
        return {one.name: one.shading_rate for one in passes if getattr(one, "shading_rate", None)}

    assert coarse(drawn(False)) == {}
    passes = {one.name: one for one in drawn(True)}
    assert coarse(passes.values()) == {"water": WATER_SHADING_RATE}
    if method != "Native":
        step, wrote = passes["upscale"], {}
        for one in list(passes.values())[:list(passes).index("upscale")]:
            wrote.setdefault(getattr(one, "target", None), []).append(one)
        for read in (step.colour, step.depth, step.motion):
            assert not coarse(wrote[read.split(".")[0]]), read


def test_a_record_with_a_member_missing_or_of_the_wrong_size_is_refused():
    from core.kept_street import KeptStreet
    from core.visualizer_engine import concrete_rain_native_schema as schema
    from core.visualizer_engine.native_schema import NativeSchemaError
    from rendering.native.concrete_rain_values import record_values

    values = record_values(_snapshot(), KeptStreet())
    schema.project(values)                                                                # control
    for broken in ({k: v for k, v in values.items() if k != "u_pour"}, {**values, "u_haze": (0.0,) * 4},
                   {**values, "u_water": (0.0,) * 3}, {**values, "u_water": (math.nan,) * 4}):
        with pytest.raises(NativeSchemaError):
            schema.project(broken)


def test_the_street_starts_over_for_what_its_images_show_and_for_nothing_else():
    from core.kept_street import KeptStreet
    from rendering.native.concrete_rain_values import record_values

    held = KeptStreet()

    def view(snapshot):
        return record_values(snapshot, held)["u_street_plan"][0]

    home = view(_snapshot())
    for unseen in (_snapshot(time=9.0, loud=1.0, voice=1.0, strikes=(1.0, 3.0, 0.5, 0.2)),
                   _snapshot(_parameters(concrete_rain_rain=1.0, concrete_rain_stir=1.0, concrete_rain_haze=1.0))):
        assert view(unseen) == home
    for seen in (_snapshot(_parameters(concrete_rain_turn=0.5)), _snapshot(_parameters(concrete_rain_wetness=0.3)),
                 _snapshot(_parameters(concrete_rain_camera_fov=50.0)), _snapshot(size=(480.0, 320.0)),
                 _snapshot(_parameters(scene3d_detail="Performance")), _snapshot(_parameters(concrete_rain_street=NAMES[1]))):
        assert view(_snapshot()) == home and view(seen) != home


def test_a_street_is_a_program_of_its_own_and_only_the_same_texts_share_a_pack():
    from rendering.native import concrete_rain_program as program
    from rendering.native.concrete_rain_shaders import packs, shader_files, source_name
    from rendering.native.concrete_rain_values import variant_of

    assert [variant_of(_snapshot(_parameters(concrete_rain_street=name))) for name in NAMES] == [(name, None, False) for name in NAMES]
    texts = {name: program.texts(name) for name in NAMES}
    for pack in program.PACKS:
        drawn = [name for name in NAMES if pack in program.pack_names(name)]
        same, shared = len({texts[name][pack] for name in drawn}) == 1, len({source_name(pack, name) for name in drawn}) == 1
        assert same == shared or len(drawn) == 1, pack                   # a shared pack is every street's; no pack twice
    assert set(shader_files()) == {source_name(pack, name) for name in NAMES for pack in program.pack_names(name)}
    for name in NAMES:                                                   # only a street with a pipe draws thick water and keeps an image for it
        made = program.program(packs(name), (640, 360), 192)
        assert ("liquid" in {one.name for one in made["passes"]}) == (program.FIELD in {one.name for one in made["targets"]}) == STREETS[name].pours


@pytest.mark.parametrize("street", NAMES)
def test_each_setting_moves_its_own_part_of_the_water(street):
    from rendering.native.concrete_rain_values import water_values

    street_lamps, pours = STREETS[street].lamps, STREETS[street].pours

    playing = dict(time=5.0, heard=1.0, loud=0.5, stir=0.5, voice=0.9, window=0.8, runoff=0.4, surge=0.5, flares=(0.6,) * LAMPS,
                   strikes=(1.0, 3.0, 0.5, 0.2, 2.0, 4.0, -0.4, 0.1), past=(0.8, -0.5, 0.4) * 5, waves=(0.6,) * 5, past_age=0.01, glitter=0.7)

    def values(**changed):
        return water_values(_state(_parameters(**{f"{MODE}_street": street, **{f"{MODE}_{k}": v for k, v in changed.items()}}), **playing))

    def rain(**changed):
        return values(**changed)["u_water"][1]

    assert rain(rain=0.0, rain_reactivity=0.0) == 0.0 < rain(rain=0.2, rain_reactivity=0.0) < rain(rain=0.2, rain_reactivity=1.0)
    assert rain(rain=1.0, rain_reactivity=1.0) == pytest.approx(1.0)
    assert values(stir=0.0)["u_water"][2] == 0.0 < values(stir=1.0)["u_water"][2]
    assert values(haze=0.0)["u_water"][3] == 0.0 < values(haze=1.0)["u_water"][3]
    hits = {(kick, snare): values(kick_size=kick, snare_size=snare)["u_strikes"][2:8:4] for kick in (0.0, 1.0) for snare in (0.0, 1.0)}
    assert {key: (kick, abs(snare)) for key, (kick, snare) in hits.items()} == {
        (0.0, 0.0): (0.0, 0.0), (0.0, 1.0): (0.0, 0.4), (1.0, 0.0): (0.5, 0.0), (1.0, 1.0): (0.5, 0.4)}
    assert values(kick_size=2.0, snare_size=0.5)["u_lamp_light"][3:8:4] == (2.0, 0.5)       # what tells a large hit from an enlarged one
    road = {(waves, voice, stirred): values(waves=waves, voice_ripples=voice, stir=stirred)["u_heard"][16:20] for waves in (0.0, 1.0) for voice in (0.0, 1.0) for stirred in (0.0, 1.0)}
    for (waves, voice, stirred), row in road.items():
        assert row[:2] == (0.8 * waves, -0.5 * voice) and (row[2] > 0.0) == (stirred > 0.0) and row[3] == 0.6
    assert set(values()["u_heard"][20:]) == {0.0}                                             # nothing heard yet, nothing on the road
    wide = dict(lamp_brightness=[1.0, 3.0])
    assert values(flares=0.0, **wide)["u_flare"] == (0.0,) * LAMPS and values(flares=1.0, **wide)["u_flare"] == (0.6,) * LAMPS
    assert values(flares=2.0, **wide)["u_flare"] == (1.2,) * LAMPS
    assert values(flares=2.0, lamp_brightness=[1.0, 1.5])["u_flare"] == (0.5,) * LAMPS          # no brighter than the highest
    assert values(flares=2.0, lamp_brightness=[1.5, 1.5])["u_flare"] == (0.0,) * LAMPS
    assert [values(splashes=size)["u_lamp_light"][15] for size in (0.0, 0.5, 2.0)] == [0.0, 0.5, 2.0]
    assert values(splashes=2.0)["u_strikes"] == values(splashes=0.0)["u_strikes"]                # the rain's own, never a hit's
    own, others = values(window_beat=1.0)["u_windows"][:2]
    assert own > others > 0.0 and values(window_beat=0.5)["u_windows"][:2] == pytest.approx((0.5 * own, 0.5 * others))
    assert values(window_beat=0.0)["u_windows"] == (0.0,) * 4
    assert values(glitter=0.0)["u_pour"][2] == 0.0 < values(glitter=1.0)["u_pour"][2]
    assert (values(surge=0.0)["u_pour"][0] < values(surge=1.0)["u_pour"][0]) == pours

    def lamps(**changed):
        light = values(**changed)["u_lamp_light"]
        return [light[4 * n:4 * n + 3] for n in range(len(street_lamps))]

    whole, dim = lamps(lamp_brightness=[1.0, 2.0]), lamps(lamp_brightness=[0.5, 2.0])
    assert all(b == pytest.approx([0.5 * v for v in a]) for a, b in zip(whole, dim))
    still = lamps()
    for name in {lamp.colour for lamp in street_lamps}:
        other = lamps(**{f"{name}_color": [90, 255, 90, 255]})
        assert {n for n, (a, b) in enumerate(zip(other, still)) if a != b} == {
            n for n, lamp in enumerate(street_lamps) if lamp.colour == name}
    dry, wet = (values(rain=r, rain_reactivity=0.0)["u_pour"] for r in (0.1, 0.9))
    if pours:
        assert wet[0] > dry[0] and wet[1] < dry[1]                                        # the pipe up, the steam down
    else:
        assert wet[:2] == dry[:2] == (0.0, 0.0)                                           # nothing pours, nothing steams


@pytest.mark.parametrize("street", NAMES)
def test_window_brightness_scales_the_lit_windows_whole_light_and_nothing_else(street):
    """All the window gives, its own light and the beat's, is that much of what it is at 100%, and so is what it throws on the wall."""
    from rendering.native.concrete_rain_values import water_values

    def sent(level, window, beat=1.0):
        return water_values(_state(_parameters(concrete_rain_street=street, concrete_rain_window_brightness=level, concrete_rain_window_beat=beat), window=window))

    def gives(values):                                                                        # of the window's own light at 100%
        more, _others, less, _ = values["u_windows"]
        return (1.0 + less) * (1.0 + more)

    whole, thrown = STREETS[street].window, STREETS[street].window_lamp
    for window in (0.0, 0.4, 1.0):
        neutral = sent(1.0, window)
        assert neutral["u_windows"][0] == whole * window and neutral["u_windows"][2:] == (0.0, 0.0)      # the beat alone, as ever
        for level in (0.3, 0.6, 1.5, 2.0):
            other = sent(level, window)
            assert gives(other) == pytest.approx(level * gives(neutral))
            assert gives(other) - gives(sent(level, 0.0)) == pytest.approx(level * (gives(neutral) - 1.0))      # half as bright, half the beat
            assert other["u_windows"][1] == neutral["u_windows"][1]                           # the windows far off
            lamps = [(other["u_lamp_light"][4 * n:4 * n + 3], neutral["u_lamp_light"][4 * n:4 * n + 3]) for n in range(LAMPS)]
            assert all(now == before for n, (now, before) in enumerate(lamps) if n != thrown)
            if thrown is not None:
                assert lamps[thrown][0] == pytest.approx([min(1.0, level) * v for v in lamps[thrown][1]])
            assert {k: v for k, v in other.items() if k not in ("u_windows", "u_lamp_light")} == {k: v for k, v in neutral.items() if k not in ("u_windows", "u_lamp_light")}


def _window(silhouette, rock, seconds):
    from rendering.native.concrete_rain_values import window_values

    return window_values(SimpleNamespace(time=seconds, parameters={"concrete_rain_silhouette": silhouette, "concrete_rain_silhouette_rock": rock}))


def test_the_lamps_lowest_never_stands_above_their_highest_and_older_settings_keep_what_they_held():
    """A saved pair in the wrong order is put right, and settings from before the new rows give a lamp the light it had."""
    from core.settings.visualizer_migrations import migrate_preset_section
    from core.settings.visualizer_mode_settings import require_mode_settings
    from core.settings.visualizer_presets import resolve_preset_payload_settings
    from rendering.native.concrete_rain_values import water_values

    row = next(one for one in require_mode_settings(MODE).controls if one.key == f"{MODE}_lamp_brightness")
    low, high = row.admit([2.5, 0.5], [1.0, 2.0])
    assert low == 0.5 and high == 2.5
    old = {key: value for key, value in _parameters().items() if key.startswith(MODE) and key not in (row.key, f"{MODE}_splashes")}
    old[f"{MODE}_flares"] = 0.7
    assert migrate_preset_section(MODE, {"mode": MODE, **old})[f"{MODE}_flares"] == 0.7
    payload = {"name": "Preset 1 (Old)", "preset_index": 0, "snapshot": {"widgets": {"spotify_visualizer": {"mode": MODE, **old}}}}
    read = {**resolve_preset_payload_settings(MODE, payload), "scene3d_detail": "High"}
    flares = (0.0, 0.3, 1.0, 0.0, 0.0, 0.0, 0.5, 0.0)
    got = water_values(_state(read, flares=flares))
    rests, most = read[row.key]                                                             # the default's, whatever it is
    assert got["u_flare"] == tuple(min(most - rests, 0.7 * v) for v in flares) and max(got["u_flare"]) > 0.0


def test_the_shadow_in_the_window_rocks_slowly_by_the_clock_alone():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from rendering.gl_programs.concrete_window import SILHOUETTES
    from rendering.native.concrete_rain_values import ROCK_RADIANS, ROCK_SECONDS

    choice = next(one for one in require_mode_settings("concrete_rain").controls if one.key == "concrete_rain_silhouette")
    assert choice.choices == SILHOUETTES, "the setting and the drawing name the same figures in the same order"
    assert [_window(name, 1.0, 1.0)[0] for name in SILHOUETTES] == [0.0, 1.0, 2.0]
    leans = [_window("SBR", 1.0, n / 30.0)[1] for n in range(int(30 * ROCK_SECONDS) + 1)]
    assert max(leans) == pytest.approx(ROCK_RADIANS, rel=1e-3) and min(leans) == pytest.approx(-ROCK_RADIANS, rel=1e-3)
    assert max(abs(b - a) for a, b in zip(leans, leans[1:])) < 0.02 * ROCK_RADIANS, "no frame jumps"
    assert leans[0] == pytest.approx(leans[-1], abs=1e-6), "it comes back to where it was"
    assert {_window("SBR", 0.0, n / 3.0)[1] for n in range(40)} <= {0.0, -0.0}, "0% keeps it still"


def test_every_street_has_a_place_for_every_figure():
    from rendering.gl_programs.concrete_alley import ALLEY_GLSL
    from rendering.gl_programs.concrete_street import STREET_GLSL
    from rendering.gl_programs.concrete_window import SILHOUETTES

    for street in (STREET_GLSL, ALLEY_GLSL):
        found = re.search(r"const vec4 FIGURE\[(\d+)\] = vec4\[\d+\]\((.*?)\);", street)
        assert found and int(found[1]) == len(SILHOUETTES) - 1 == found[2].count("vec4(")
        assert "vec3 atWindow(vec3 eye, vec3 v, float behind)" in street and "WINDOW_HALF" in street and "REVEAL" in street


def test_the_frame_holds_whole_rows_and_no_more_than_the_record():
    with pytest.raises(ValueError):
        _state(strikes=(1.0, 2.0, 3.0))
    for broken in ({"past": (0.1,) * 4}, {"past": (0.1,) * 3 * (HEARD_SAMPLES + 1)}, {"flares": (0.1,) * (LAMPS + 1)}, {"past": (math.nan,) * 3}):
        with pytest.raises(ValueError):
            _state(**broken)


# ----------------------------------------------------------------------------------------------- where it is drawn

def test_the_mode_is_vulkans_and_named_with_its_reason_elsewhere():
    from core.settings.visualizer_mode_registry import (
        get_visualizer_mode_descriptor, is_mode_available_on_backend)

    assert get_visualizer_mode_descriptor(MODE).renderer_backends == ("vulkan",)
    assert is_mode_available_on_backend(MODE, "vulkan") and not is_mode_available_on_backend(MODE, "opengl")


def test_a_display_move_starts_the_street_afresh_and_carries_every_other_held_state():
    from core.kept_street import KeptStreet
    from rendering.quick.visualizer.native_route import _ModeContent

    def moved(state):
        content = object.__new__(_ModeContent)
        content._held, content._held_carried = (MODE, state), False
        return content.take_history(MODE)

    assert moved(KeptStreet()) is None
    other = SimpleNamespace()
    assert moved(other) is other


def test_the_studio_keeps_the_screensavers_street_and_its_own_reflection():
    from core.kept_street import KeptStreet
    from ui.studio.native_viewport import StudioReflection, StudioVisualizerRoute

    assert isinstance(StudioVisualizerRoute.held_factories[MODE](), KeptStreet)
    assert StudioVisualizerRoute.held_factories["extruded_spectrum"] is StudioReflection


def test_the_studio_edits_every_setting_and_shows_every_trace_it_names():
    from core.settings.visualizer_mode_settings import require_mode_settings
    from ui.studio.concrete_rain_adapter import ConcreteRainStudioEvaluator, build_schema

    schema = build_schema()
    edited = {prop.path[0] for prop in schema.properties}
    assert {control.key for control in require_mode_settings(MODE).controls} <= edited
    evaluator = ConcreteRainStudioEvaluator()

    def traces(**values):
        evaluator._last = SimpleNamespace(mode_state=_state(**values))
        return evaluator.measurements()["signals"]

    heard = traces(heard=1.0, loud=0.5, stir=0.5, voice=0.5, window=0.5, runoff=0.5, surge=0.5, glitter=0.5, flares=(0.0, 0.5),
                   strikes=(1.0, 3.0, 0.5, 0.2), past=(0.5, 0.5, 0.5))
    silent = traces()
    for name in (name for _group, names in schema.group_traces for name in names):
        assert silent[name] == 0.0 < heard[name] <= 1.0, name


def test_a_paused_studio_offers_its_frame_again_until_the_street_is_whole():
    from ui.studio.native_viewport import NativeStudioViewport

    def frames(short, *, serial=1, seen=1):
        offered, asked = [], []
        route = SimpleNamespace(records_short=short)
        viewport = SimpleNamespace(_frame=object(), _route=route, _serial=serial, _seen_serial=seen, _offered="drawn",
                                   _request_window_frame=lambda: asked.append(True))

        def sync():
            offered.append(viewport._offered)
            route.records_short -= 1
        viewport._sync = sync
        for _ in range(10):
            NativeStudioViewport._finish_kept_picture(viewport)
        return offered, asked

    assert [len(v) for v in frames(4)] == [4, 4]
    assert [len(v) for v in frames(0)] == [0, 0]                       # a whole street asks for nothing
    offered, asked = frames(4, serial=2, seen=1)                      # playing: its own frames bring it along
    assert offered == [] and len(asked) == 10


def test_a_still_waits_for_a_drivers_first_compile_but_not_for_a_record_that_never_draws(monkeypatch):
    """A driver new to the street compiles it for half a minute: that time is the core's, never the still's limit."""
    from rendering.quick.visualizer import native_capture

    monkeypatch.setattr(native_capture, "CAPTURE_FRAMES", 5)

    def steps(building):
        """How many steps a still that never draws gets while the core builds for ``building`` of them."""
        left, taken = [building], [0]
        capture = object.__new__(native_capture.NativeFrameCapture)
        capture._pending_begin, capture._short, capture._building = None, None, 0
        capture._frames = SimpleNamespace(identity=lambda one: one, offer=lambda _snapshot: None)
        capture._watch = SimpleNamespace(drew=lambda _route: False, armed=False)
        capture._host = SimpleNamespace(frames=lambda _count: left.__setitem__(0, left[0] - 1))
        capture._route = SimpleNamespace(published=1, failed=False, sync=lambda **_kwargs: None,
                                         renderer_preparation_running=lambda _identity: left[0] > 0)
        capture._end = lambda: None
        capture._job = (SimpleNamespace(presentation=None), SimpleNamespace(mode_id=MODE), 8, 8, None, 0, True, 0)
        with pytest.raises(RuntimeError, match="did not draw"):
            while taken[0] < 200:
                capture.step()
                taken[0] += 1
        return taken[0]

    assert steps(0) == 5
    assert steps(60) == 65


def test_the_record_asks_for_every_picture_a_view_is_made_of():
    from rendering.gl_programs.concrete_past import FIRST, LATE, SETTLES
    from rendering.native.concrete_rain_program import SAMPLES, band_rows, steps_wanted

    for size in ((320, 180), (1920, 1080), (3840, 2160)):
        rows = band_rows(size, 0.125)                                 # its small pictures, and the rounds in which late places catch up
        assert steps_wanted(size, rows) >= max(FIRST, SETTLES) + math.ceil(size[1] / rows) * SAMPLES * LATE[0] / LATE[1]


def test_every_ray_of_a_step_has_its_place_in_the_image_it_is_handed_on_in():
    """The eye's rays, what they met and its light are entries of their own, and a kept image lies between them. A place past
    its edge is lost without a word: that part of the street would never be lit."""
    from core.kept_street import KeptStreet
    from rendering.gl_programs.concrete_street import HITS, HITS_LAYERS
    from rendering.native.concrete_rain_program import BOTH_GROUPS, MIRROR_GROUPS, STREET_GROUPS
    from rendering.native.concrete_rain_values import DETAIL, record_values, target_sizes

    for size in ((64, 64), (97, 1500), (333, 241), (480, 270), (1080, 1920), (1920, 1080), (3840, 2160), (7680, 2160)):
        for name in DETAIL:
            snapshot = _snapshot(_parameters(scene3d_detail=name), tuple(map(float, size)))
            record, (width, height) = record_values(snapshot, KeptStreet()), target_sizes(snapshot)[HITS]
            layer, rows = height // HITS_LAYERS, int(record["u_street_plan"][1])
            assert max(width, height) <= 16384                                                # as large as the core takes one
            assert 8 * record[f"{STREET_GROUPS}_x"] <= width and 8 * record[STREET_GROUPS] == rows, (size, name)
            assert 8 * record[f"{MIRROR_GROUPS}_x"] <= width and rows + 8 * record[MIRROR_GROUPS] <= layer, (size, name)
            assert 8 * record[BOTH_GROUPS] == layer == rows + rows // 2, (size, name)        # as ``concrete_street``'s ``hit`` lays them out


@pytest.mark.parametrize("street", NAMES)
def test_no_place_of_a_whole_street_stays_behind(native_core, street):
    """A ray may look at the street only so often in one record; one that is not done goes on in the next round, and its place is a
    sample behind until it has caught up. A place left behind for good would stand grainy, or half lit, in the finished picture."""
    import numpy as np

    from rendering.native.concrete_rain_values import DETAIL
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, wanted, capture = (640, 360), DETAIL["Performance"][1], NativeFrameCapture()
    snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street), tuple(map(float, size)), time=5.0)

    def picture():
        return capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)

    try:
        picture()
        mode, kept = capture.route._content.item, None
        mode.read_storage()
        for _ in range(100):
            picture()
            kept = kept or mode.storage_data()
            if kept:
                break
        left = {one["name"]: np.frombuffer(bytes(one["data"]), np.uint32) for one in kept if one["name"] in ("left", "left_mirror")}
    finally:
        capture.close()
    assert set(left) == {"left", "left_mirror"}
    for name, held in left.items():
        own = (held - (64 << 23)) >> 22                               # as ``concrete_street``'s ``leftOf`` packs it
        assert own.max() == wanted and own.min() > wanted // 6, (name, own.min(), own.max())
    short = float((((left["left"] - (64 << 23)) >> 22) < wanted).mean())
    assert short < 0.09, short                                        # .02 and .07; without the rounds past the last .12 and .26


def test_a_view_that_moves_keeps_its_light_from_its_first_record_on(native_core, monkeypatch):
    """What the operator saw and may never see again: the scene black while the camera turns, and slowly lit after it. The
    very first draw of a turned, a zoomed and a resized view, against the same view finished; control: a street nobody has
    drawn yet has no light to keep."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    def light(capture, size, early, **changed):
        with monkeypatch.context() as hasty:
            if early:
                hasty.setattr(NativeVisualizerRoute, "records_short", 0)
            snapshot = _snapshot(_parameters(scene3d_detail="Performance", **changed), tuple(map(float, size)), time=5.0)
            rows = np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32) / 255.0
        rows = np.where(rows <= 0.04045, rows / 12.92, ((rows + 0.055) / 1.055) ** 2.4).mean(2)
        return rows[:size[1] // 3 * 3, :size[0] // 3 * 3].reshape(3, size[1] // 3, 3, size[0] // 3).mean(axis=(1, 3))

    capture, new, size = NativeFrameCapture(), NativeFrameCapture(), (480, 270)
    try:
        for name in NAMES:
            home = {f"{MODE}_street": name}
            for moved, to in ((dict(concrete_rain_turn=0.8), size), (dict(scene_scale=1.2), size), ({}, (432, 243))):
                light(capture, size, False, **home)
                first, whole = light(capture, to, True, **home, **moved), light(capture, to, False, **home, **moved)
                assert first.mean() > 0.85 * whole.mean() and (first / whole).min() > 0.5, (name, moved, to, first / whole)
        assert light(new, size, True).mean() < 0.3 * light(new, size, False).mean()          # control
    finally:
        capture.close()
        new.close()


@pytest.mark.parametrize("street", NAMES)
def test_a_view_in_motion_shows_every_place_as_the_finished_one_does(native_core, monkeypatch, street):
    """A camera that turns on and on, one draw for each view: every part of the picture as light as the same view finished, none
    dark and none glaring with the few samples it had time for. And no part goes black for a single view: one place that holds
    no number is a black square in the glow."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    size, moves, stands = (480, 270), NativeFrameCapture(), NativeFrameCapture()

    def blocks(capture, turn, early):
        with monkeypatch.context() as hasty:
            if early:
                hasty.setattr(NativeVisualizerRoute, "records_short", 0)
            snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street, concrete_rain_turn=turn), tuple(map(float, size)), time=5.0)
            rows = np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32).mean(2)
        return rows.reshape(size[1] // 15, 15, size[0] // 15, 15).mean(axis=(1, 3))

    try:
        last = blocks(moves, 0.0, False)
        for n in range(1, 41):
            turn = 0.02 * n
            moving = blocks(moves, turn, True)
            gone = moving < 0.15 * last
            assert not gone.any(), (turn, np.argwhere(gone).tolist())
            last = moving
            if n % 10 == 0:
                whole = blocks(stands, turn, False)
                apart = moving - whole
                assert abs(moving.mean() / whole.mean() - 1.0) < 0.03, (turn, moving.mean(), whole.mean())
                assert np.abs(apart).max() < 24.0, (turn, apart.min(), apart.max(), np.unravel_index(np.abs(apart).argmax(), apart.shape))
    finally:
        moves.close()
        stands.close()


def test_a_turning_view_shows_the_alleys_cables_where_they_hang(native_core, monkeypatch):
    """Thin things are lost between the small picture's places: the cables stood in steps and the thinnest fell apart while
    the view turned. In every column a cable's middle is where it is once the same view is finished: a pixel off in one column of
    ten at most (1.0 with the steps, 0.75 without)."""
    import re

    import numpy as np

    from core.settings.concrete_rain_camera import street_view
    from rendering.gl_programs.concrete_alley import CABLES
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from rendering.quick.visualizer.native_route import NativeVisualizerRoute

    size, capture = (2560, 1440), NativeFrameCapture()

    def drawn(turn, early):
        parameters = _parameters(scene3d_detail="High", concrete_rain_street=NAMES[1], concrete_rain_turn=turn)
        with monkeypatch.context() as hasty:
            if early:
                hasty.setattr(NativeVisualizerRoute, "records_short", 0)
            snapshot = _snapshot(parameters, tuple(map(float, size)), time=5.0)
            return parameters, np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32).mean(2)

    def line(cable, parameters):
        """The pixels its middle runs through (``concrete_view``'s ``viewPlace``)."""
        start, end = (np.array([float(v) for v in re.findall(r"-?[\d.]+", one[4:])]) for one in cable[:2])
        (*eye, focal), (yaw, pitch) = street_view(parameters, size[0] / size[1])
        along = np.linspace(0.03, 0.97, 4000)[:, None]
        way = start + (end - start) * along - np.array(eye)
        way[:, 1] -= 4.0 * float(cable[2]) * (along * (1.0 - along))[:, 0]
        share = min(max((abs(pitch) - 0.22) / 0.33, 0.0), 1.0)
        tip = pitch * share * share * (3.0 - 2.0 * share)
        x, z = way[:, 0] * math.cos(yaw) - way[:, 2] * math.sin(yaw), way[:, 2] * math.cos(yaw) + way[:, 0] * math.sin(yaw)
        y, z = way[:, 1] * math.cos(tip) + z * math.sin(tip), z * math.cos(tip) - way[:, 1] * math.sin(tip)
        across, down = x / z * focal, (-y / z - math.tan(pitch - tip)) * focal
        across, down = (across + 0.5) * size[0], (down + 0.5 * size[1] / size[0]) * size[0]
        order = np.argsort(across)
        columns = np.arange(max(int(across.min()) + 1, 0), min(int(across.max()), size[0]))
        rows = np.interp(columns, across[order], down[order])
        inside = (rows > 8) & (rows < size[1] - 9)
        return columns[inside], rows[inside]

    def middles(picture, columns, rows, reach=6):
        """Where the dark of the cable has its middle in each column, NaN where nothing dark is."""
        middle = np.full(len(columns), np.nan)
        for n, (column, row) in enumerate(zip(columns, rows)):
            first = int(round(row)) - reach
            strip = picture[first:first + 2 * reach + 1, column]
            dark = np.clip(np.median(strip[[0, 1, -2, -1]]) - strip, 0.0, None)
            if dark.max() > 6.0:
                middle[n] = (dark * np.arange(first, first + 2 * reach + 1)).sum() / dark.sum()
        return middle

    try:
        drawn(1.05, False)
        for n in range(1, 9):
            parameters, moving = drawn(1.05 - 0.02 * n, True)
        _same, whole = drawn(1.05 - 0.02 * 8, False)
    finally:
        capture.close()
    off = []
    for cable in CABLES:
        at = line(cable, parameters)
        assert len(at[0]) > 200, cable
        off.append(float(np.nanpercentile(np.abs(middles(moving, *at) - middles(whole, *at)), 90)))
    assert sum(off) / len(off) < 0.9, off


def test_a_still_shows_a_whole_street_and_the_same_one_again(native_core, monkeypatch):
    import numpy as np

    from rendering.quick.bootstrap import quick_backend_api
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    assert quick_backend_api() == "vulkan"
    capture = NativeFrameCapture()

    def still(**changed):
        snapshot = _snapshot(_parameters(scene3d_detail="Performance", **changed), (320.0, 180.0), time=5.0, loud=0.5)
        return capture.capture(snapshot, CaptureIdentity(MODE), (320, 180), dpr=1.0)[..., :3].astype(np.int16)

    def apart(a, b):
        return float(np.abs(a - b).mean())

    try:
        home = still()
        assert home.mean() > 4.0
        assert apart(home, still()) < 0.2                                 # nothing more to march
        assert apart(home, still(concrete_rain_turn=0.8)) > 2.0
        assert apart(home, still()) < 0.2                                 # the way back is whole again
        with monkeypatch.context() as hasty:                              # control: taken at its first draw
            hasty.setattr(type(capture.route), "records_short", 0)
            early = still(concrete_rain_turn=-0.8)
        assert apart(early, still(concrete_rain_turn=-0.8)) > 5.0 * apart(home, still())      # lit, but not yet it
    finally:
        capture.close()


def test_music_never_darkens_the_street_and_its_waves_end_at_the_stone(native_core):
    """What the operator saw and may never see again: the street dimmer while music plays than at rest, and the road's water
    over the pavement. Real frames of the corner: at rest, in a loud passage, and with nothing but the road's waves changed."""
    from dataclasses import replace

    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, street, capture = (480, 270), STREETS["Corner"], NativeFrameCapture()
    crests = tuple(v for n in range(HEARD_SAMPLES) for v in (0.5 + 0.5 * math.sin(1.1 * n), 0.8 * math.sin(0.4 * n), 0.4))
    loud = dict(heard=1.0, loud=0.8, stir=0.6, voice=0.7, runoff=0.6, surge=0.5)

    def light(**values):
        snapshot = _snapshot(_parameters(scene3d_detail="Performance"), tuple(map(float, size)), time=5.0, weather=5.0, fall=5.0, **values)
        rows = np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32) / 255.0
        return np.where(rows <= 0.04045, rows / 12.92, ((rows + 0.055) / 1.055) ** 2.4)

    def ninths(picture):
        return picture.mean(2).reshape(3, size[1] // 3, 3, size[0] // 3).mean(axis=(1, 3))

    def pixel(x, z, height):
        """Where a place of the street shows: as ``_seen_from_home``, on a ground this high."""
        across, down = _seen_from_home(replace(street, eye=(street.eye[0], street.eye[1] - height, street.eye[2])), x, z)
        return int((0.5 + 0.5 * across) * size[0]), int((0.5 + 0.5 * down) * size[1])

    try:
        rests, flat = light(), light(**loud, past=(0.0,) * (3 * HEARD_SAMPLES))
        waves = light(**loud, past=crests)
    finally:
        capture.close()
    for name, playing in (("flat", flat), ("waves", waves)):
        assert (ninths(playing) / ninths(rests)).min() > 0.93, (name, ninths(playing) / ninths(rests))
    apart = np.abs(waves - flat).mean(2)

    def changed(places, height):
        cuts = [apart[y - 2:y + 3, x - 2:x + 3] for x, y in (pixel(x, z, height) for x, z in places)]
        assert all(cut.shape == (5, 5) for cut in cuts)                                     # every place is in the picture
        return max(float(cut.mean()) for cut in cuts)

    stone = [*((x, z) for z in (2.8, 3.2, 3.6) for x in (-0.3, 0.1, 0.4)), (0.7, 2.8), (0.8, 3.4)]      # on the pavement and on the kerb's top
    road = [(x, z) for z in (3.4, 4.2, 5.5) for x in (1.9, 2.3, 2.8)]
    assert changed(road, 0.0) > 0.004                                                      # control: the waves are there
    assert changed(stone, 0.16) < 0.1 * changed(road, 0.0)


@pytest.mark.parametrize("street", NAMES)
def test_at_the_corner_no_two_waves_run_in_the_same_line(native_core, street):
    """One music heard at three moments ("always following a uniform shape? They feel a little forced", 23 Dec): at the corner
    its fronts lie in other lines each time and move the road as much; the alley's narrow deep water keeps the one line."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (960, 540), NativeFrameCapture()
    beats = tuple(v for n in range(HEARD_SAMPLES) for v in (max(0.0, math.sin(0.7 * n)) ** 2, 0.0, 0.4))

    def light(at, past):
        snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street), tuple(map(float, size)), time=at, weather=5.0, fall=5.0,
                             heard=1.0, loud=0.4, stir=0.5, past=past, waves=(0.9,) * HEARD_SAMPLES)
        rows = np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32) / 255.0
        return np.where(rows <= 0.04045, rows / 12.92, ((rows + 0.055) / 1.055) ** 2.4).mean(2)

    try:
        moved = [(light(at, beats) - light(at, (0.0,) * len(beats)))[280:428, 520:].reshape(37, 4, 55, 8).mean(axis=(1, 3)) for at in (5.0, 6.3, 17.0)]
    finally:
        capture.close()
    much = [float(np.abs(one).mean()) for one in moved]
    alike = [float(np.corrcoef(moved[a].ravel(), moved[b].ravel())[0, 1]) for a, b in ((0, 1), (0, 2), (1, 2))]
    assert min(much) > 0.0001 and max(much) < 1.4 * min(much), much
    if STREETS[street].pours:
        assert max(alike) < 0.75, alike
    else:
        assert min(alike) > 0.95, alike                                                     # control: the same line is told as the same


#: What a real song had put into the road at two moments at which its waves cut the alley's door into black slabs: the height
#: and the bend of each sample, newest first, in hundredths.
_CUT_THE_DOOR = (
    ("40 44 48 38 25 31 38 46 54 63 69 57 44 54 64 74 85 95 100 100 81 63 65 58 40 40 44 49 51 50 26 14 14 17 21 25 29 34 39 43 41 23 18 23 27 32 38 44 52 62 72 81 84 63 50 55 59 57 56 35 28 31 34 34",
     "1 1 1 0 0 -1 -1 -2 -3 -5 -9 -12 -7 17 60 82 91 94 93 88 80 69 49 15 -33 -56 -58 -55 -43 -23 5 23 38 56 68 73 75 73 66 50 27 4 -6 -11 -18 -30 -44 -59 -73 -86 -92 -91 -86 -78 -68 -52 -23 15 47 56 62 64 57 39"),
    ("47 47 38 32 36 42 42 41 48 54 56 47 34 31 27 28 31 35 34 32 39 47 53 61 69 78 87 90 84 51 41 34 38 42 47 44 31 32 38 44 48 38 25 31 38 46 54 63 69 57 44 54 64 74 85 95 100 100 81 63 65 58 40 40",
     "-89 -87 -81 -73 -58 -32 9 44 55 55 46 31 8 -7 0 3 6 10 17 27 39 44 45 49 53 52 42 20 -7 -37 -53 -64 -65 -57 -39 -13 -1 0 1 1 1 0 0 -1 -1 -2 -3 -5 -9 -12 -7 17 60 82 91 94 93 88 80 69 49 15 -33 -56"),
)


def test_in_the_alley_a_wave_bends_the_doors_light_and_never_cuts_it(native_core):
    """The lit doorway's reflection broke into black slabs while music played (23 Dec): its light is low, soft and far, and a
    wave that leaned past it found nothing. Real frames at two moments of a song, with the road's waves and without."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, street, capture = (1920, 1080), next(name for name in NAMES if name != "Corner"), NativeFrameCapture()

    def column(at, past):
        """The door's light down its water in the home view, wherever it leans to: the brightest of each row, some rows together."""
        snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street), tuple(map(float, size)), time=at, weather=at, fall=at,
                             heard=1.0, loud=0.55, stir=0.55, voice=0.5, runoff=0.5, past=past)
        rows = np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[790:985, 1012:1145, :3], np.float32) / 255.0
        light = np.where(rows <= 0.04045, rows / 12.92, ((rows + 0.055) / 1.055) ** 2.4).mean(2)
        return np.convolve(np.sort(light, axis=1)[:, -40:].mean(1), np.ones(7) / 7.0, "valid")

    try:
        for n, (heights, bends) in enumerate(_CUT_THE_DOOR):
            past = tuple(v for height, bend in zip(heights.split(), bends.split()) for v in (int(height) / 100.0, int(bend) / 100.0, 0.55))
            seen = column(5.0 + n, past) / column(5.0 + n, (0.0,) * len(past))
            of = [seen[k] / np.percentile(seen[max(0, k - 30):k + 31], 75) for k in range(len(seen))]
            assert min(of) < 0.9, n                                                         # control: the waves are there
            assert min(of) > 0.32, (n, min(of))
    finally:
        capture.close()


def test_a_hits_water_in_the_alley_is_grey_however_dim_the_lamps(native_core):
    """Deep water throws up clear water: its light turned mint green when the lamps stopped reaching the level it was cut at."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from widgets.spotify_visualizer.render_state import CONCRETE_RAIN_STRIKES

    size, street, capture = (960, 540), next(name for name in NAMES if name != "Corner"), NativeFrameCapture()
    x, z = -0.6, STREETS[street].eye[2] + 5.0

    def shown(colour, strike):
        parameters = _parameters(scene3d_detail="Performance", concrete_rain_street=street, **{f"concrete_rain_{key}_color": colour for key in STREETS[street].marched})
        snapshot = _snapshot(parameters, tuple(map(float, size)), time=5.0, weather=5.0, fall=5.0, heard=1.0, loud=0.5, strikes=(*strike, *(0.0,) * (4 * (CONCRETE_RAIN_STRIKES - 1))))
        return capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3].astype(np.float32)

    across, down = _seen_from_home(STREETS[street], x, z)
    at, foot = int((0.5 + 0.5 * across) * size[0]), int((0.5 + 0.5 * down) * size[1])
    box = (slice(foot - 50, foot + 8), slice(at - 40, at + 41))
    try:
        for level in (255, 180, 130):
            colour = (level, level, level, 255)
            more = shown(colour, (x, z, 1.4, 0.10))[box] - shown(colour, (0.0,) * 4)[box]
            lit = more[more.mean(2) > 0.5 * more.mean(2).max()].mean(0)
            assert lit.mean() > 8.0, (level, lit)                                          # it is seen
            assert lit[1] < 1.12 * lit[0] and lit[2] < 1.25 * lit[0], (level, lit)
    finally:
        capture.close()


def test_a_leaf_the_wind_keeps_crosses_the_picture_and_never_lands_and_about_every_third_is_one(qt_app):
    """The leaves' own vertex text while a song plays: every leaf in the air, eight times a second for four minutes."""
    import numpy as np

    from core.kept_street import KeptStreet
    from core.visualizer_engine import concrete_rain_native_schema as schema
    from rendering.gl_programs import concrete_leaves as leaves
    from tests.test_scene3d_glsl_mirrors import _GlslProbe

    snapshot = _snapshot(_parameters(concrete_rain_leaf_drift=1.0), time=5.0, weather=5.0, heard=1.0, loud=0.5)
    record = schema.decode(schema.encode_held(snapshot, KeptStreet()))

    def told(member):                                                                       # the record's numbers in the block's place
        name, values = member[1], record[member[1]]
        rows = ", ".join("vec4(%.9e, %.9e, %.9e, %.9e)" % tuple(values[n:n + 4]) for n in range(0, len(values), 4))
        return f"vec4 {name}[{len(values) // 4}] = vec4[]({rows});" if member[2] else f"vec4 {name} = {rows};"

    text = re.sub(r"layout\(std140, binding = 0\) uniform \w+ \{(.*?)\};", lambda block: re.sub(r"vec4 (u_\w+)(\[\w+\])?;", told, block[1]),
                  leaves.vertex_text().partition("\n")[2], count=1, flags=re.S)
    text = re.sub(r"layout\(location = \d+\) (?:flat )?out ", "", text).replace("void main()", "void leaf()")
    for own, here in (("gl_InstanceIndex", "which_"), ("gl_VertexIndex", "0"), ("gl_Position", "place_")):
        text = text.replace(own, here)
    probe, first, lands, passes = _GlslProbe(), leaves.LYING + leaves.FLOATING, 0, 0
    try:
        for n in range(first, first + leaves.FLYING):
            seen = probe.run("which_ = int(arg(0).x); u_waves.zw = vec2(floor(arg(0).y / 256.0), mod(arg(0).y, 256.0) * 256.0); leaf(); FragColor = vec4(vAt.y, vOwn.w, vShown, vPixel.x / u_street_size.x);",
                             [[(n, at)] for at in np.arange(0.0, 240.0, 0.125)], "int which_; vec4 place_;\n" + text)
            begins = np.flatnonzero((seen[1:, 0] - seen[:-1, 0] > 1.0) | (seen[1:, 2] < 0.05) & (seen[:-1, 2] >= 0.05)) + 1
            for flight in np.split(seen, begins)[1:-1]:                                     # whole ones: neither the first nor the last
                height, lies, _shown, across = flight[flight[:, 2] > 0.05].T if (flight[:, 2] > 0.05).sum() > 12 else np.zeros((4, 0))
                if not len(height):
                    continue
                if lies.max() > 0.0:
                    lands += 1
                    assert height[-1] < 0.25 and lies[-1] == 1.0                            # it came down, and lies there before it goes
                else:
                    passes += 1
                    assert height.min() > 0.25 and not 0.02 < across[-1] < 0.98             # out at the side, never near the ground
    finally:
        probe.close()
    assert lands + passes > 1000 and 0.27 < passes / (lands + passes) < 0.43, (lands, passes)


@pytest.mark.parametrize("method", ("Native", "DLSS", "FSR"))
@pytest.mark.parametrize("street, walls", (("Alley", (0.02, 0.44, 0.235, 0.80)), ("Corner", (0.0, 0.05, 0.14, 0.75))))
def test_vrs_leaves_what_is_dry_and_near_its_own_light_pixel_by_pixel(native_core, street, walls, method):
    """The street and its water are shaded two pixels wide, and a thin bright line on a bag or a lid became a staircase. The
    pass after it gives each pixel its own light back, at the card's size and in the picture an upscaler reads: beside its
    neighbour it is as at full width, in each colour (laid on in white, what is gold got grey and red seams)."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (480, 270), NativeFrameCapture()
    left, top, right, foot = (int(v * n) for v, n in zip(walls, (*size, *size)))

    def steps(vrs):
        """From the left to the right pixel of every pair, near and dry, in each colour."""
        for step in range(1 if method == "Native" else 18):                                 # an upscaler gathers a picture from its frames
            snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street, scene3d_vrs=vrs, scene3d_render_method=method),
                                 tuple(map(float, size)), time=5.0 + step / 90.0)
            drawn = capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)
        state = capture.route._content.item.state()
        assert not state.get("last_reason") and ("motion" in {t["name"] for t in state["scene_targets"]["targets"]}) is (method != "Native"), state.get("last_reason")
        rows = np.asarray(drawn[..., :3], np.float32)[top:foot]
        return (rows[:, 1::2] - rows[:, ::2])[:, left // 2:right // 2]

    native_core.module.stage_control("upscale_wait_ready", True)
    try:
        full, coarse = steps(False), steps(True)
    finally:
        native_core.module.stage_control("upscale_wait_ready", False)
        capture.close()
    lines = np.abs(full) > 6.0
    assert lines.sum() > 60, lines.sum()                                                    # there are lines to lose
    lost = float(np.abs(coarse - full)[lines].mean() / np.abs(full)[lines].mean())
    assert 0.0 < lost < 0.35, lost                                                          # 0: the item that stood never took the switch; in white half and more, without it .8


@pytest.mark.parametrize("method", ("DLSS", "FSR"))
def test_no_pair_an_upscaler_was_fed_stands_as_a_column_in_the_water(native_core, method):
    """Two pixels shaded as one are three of the card's: their sides stood one under the other as a grid in the glitter. What
    lies between the pairs is on a curve, so what changes there is not all in one column of three."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (960, 540), NativeFrameCapture()

    def grid(vrs):
        """How much more the picture changes across one of three columns than across another, in the open water."""
        for step in range(6):
            snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street="Corner", scene3d_vrs=vrs, scene3d_render_method=method),
                                 tuple(map(float, size)), time=5.0 + step / 90.0, loud=0.5)
            drawn = capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)
        water = np.asarray(drawn[..., :3], np.float32).mean(2)[290:520, 540:930]
        steps = np.abs(np.diff(water, axis=1)).mean(0)
        columns = [float(steps[n::3].mean()) for n in range(3)]
        return max(columns) / min(columns)

    native_core.module.stage_control("upscale_wait_ready", True)
    try:
        full, coarse = grid(False), grid(True)
    finally:
        native_core.module.stage_control("upscale_wait_ready", False)
        capture.close()
    assert coarse != full and coarse < 2.2, (full, coarse)                                       # as blocks it is 3


@pytest.mark.parametrize("street", NAMES)
def test_a_spark_is_small_bright_soft_and_at_its_lamp_and_takes_no_light_away(native_core, street):
    """The highest notes light a glow in a lamp ("flare/spark a little"), never the street, and never a star ("the glints
    [are] very sharp"): real frames with it and without."""
    import numpy as np

    from rendering.gl_programs.concrete_sparks import REACH
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (960, 540), NativeFrameCapture()
    lamp = next(n for n, one in enumerate(STREETS[street].lamps) if one.sparks)

    def shown(spark):
        snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street), tuple(map(float, size)), time=5.0, weather=5.0, fall=5.0, heard=1.0,
                             loud=0.55, flares=tuple(spark if n == lamp else 0.0 for n in range(LAMPS)))
        return capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3].astype(np.int16)

    try:
        dark, lit = shown(0.0), shown(1.0)
    finally:
        capture.close()
    eye = STREETS[street].eye
    air = slice(0, int((0.5 + 0.5 * _seen_from_home(STREETS[street], eye[0], eye[2] + 500.0)[1]) * size[1]))      # above the water, where its column glitters too
    more = (lit - dark)[air].sum(axis=2).astype(float)
    y, x = np.unravel_index(np.argmax(more), more.shape)
    rows, columns = np.indices(more.shape)
    near = np.hypot(rows - y, columns - x) < REACH * size[0]
    assert (more > 0.5 * more.max()).sum() > 32                                             # soft: its light is wide; the star it was held half its strength in 23 places at most
    assert more.max() > 60.0                                                                # it is seen
    assert more[near].sum() > 0.9 * more.clip(0.0).sum() and (more > 0.3 * more.max()).sum() < 0.002 * size[0] * size[1]      # at the lamp, and small
    assert dark.mean() <= lit.mean() < 1.05 * dark.mean()


@pytest.mark.parametrize("street", NAMES)
def test_the_rains_own_splashes_grow_with_their_setting_and_go_at_none(native_core, street):
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (960, 540), NativeFrameCapture()

    def shown(splashes):
        snapshot = _snapshot(_parameters(scene3d_detail="Performance", concrete_rain_street=street, concrete_rain_splashes=splashes),
                             tuple(map(float, size)), time=5.0, weather=5.0, fall=5.0, heard=1.0, loud=1.0)
        return capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3].astype(np.int16)

    try:
        none, one, two = (shown(splashes) for splashes in (0.0, 1.0, 2.0))
    finally:
        capture.close()
    small, large = (int((np.abs(picture - none).max(axis=2) > 6).sum()) for picture in (one, two))
    assert 0 < 1.5 * small < large


@pytest.mark.parametrize("street", NAMES)
def test_a_voice_lights_the_windows_and_not_the_street_and_who_stands_in_one_stays_dark(native_core, street):
    """Real frames at rest and at the voice's top, with nobody and with a person in the street's own window."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (960, 540), NativeFrameCapture()

    def shown(window, who="None"):
        parameters = _parameters(scene3d_detail="Performance", concrete_rain_street=street, concrete_rain_silhouette=who, concrete_rain_silhouette_rock=0.0,
                                 concrete_rain_camera_fov=55.0)                             # wide enough for the whole of the alley's window
        snapshot = _snapshot(parameters, tuple(map(float, size)), time=5.0, weather=5.0, fall=5.0, heard=1.0, loud=0.3, window=window)
        return np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32) / 255.0

    def light(rows):
        return np.where(rows <= 0.04045, rows / 12.92, ((rows + 0.055) / 1.055) ** 2.4).mean(2)

    def pieces(picture):
        return picture.reshape(size[1] // 6, 6, size[0] // 6, 6).mean(axis=(1, 3))

    try:
        pictures = shown(0.0), shown(1.0), shown(0.0, "Human"), shown(1.0, "Human")
    finally:
        capture.close()
    rests, sings, stands, stands_lit = map(light, pictures)
    gains = np.where(pieces(rests) > 0.01, pieces(sings) / np.maximum(pieces(rests), 1e-3), 1.0)
    lit = gains > 1.03
    assert gains.min() > 0.98 and 0.001 < lit.mean() < 0.12                                 # the windows and what they throw, never the street; nothing pays for it
    person = (rests > 0.05) & (stands < 0.4 * rests)                                        # where somebody stands is glass
    assert person.sum() > 30 and stands_lit[person].mean() < 0.4 * sings[person].mean()     # a shadow still
    assert 1.25 < pictures[1][person].mean() / pictures[0][person].mean() < 1.60            # the glass by two fifths, as the eye has it: in the picture's own values
    assert (pictures[1].min(2) > 0.9).sum() <= (pictures[0].min(2) > 0.9).sum() + 10        # and no pane turns white


@pytest.mark.parametrize("street", NAMES)
def test_window_brightness_turns_one_window_up_and_down_and_leaves_the_street(native_core, street):
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (960, 540), NativeFrameCapture()

    def shown(level, who="None"):
        parameters = _parameters(scene3d_detail="Performance", concrete_rain_street=street, concrete_rain_window_brightness=level, concrete_rain_silhouette=who,
                                 concrete_rain_silhouette_rock=0.0, concrete_rain_camera_fov=55.0)
        snapshot = _snapshot(parameters, tuple(map(float, size)), time=5.0, weather=5.0, fall=5.0)
        return np.asarray(capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)[..., :3], np.float32).mean(2)

    try:
        dim, own, bright, stands, stands_dim = shown(0.3), shown(1.0), shown(2.0), shown(1.0, "Human"), shown(0.3, "Human")
    finally:
        capture.close()
    person = (own > 40.0) & (stands < 0.5 * own)
    assert person.sum() > 30 and dim[person].mean() < 0.8 * own[person].mean() < 0.95 * bright[person].mean()
    assert dim[person].mean() > 12.0 and stands_dim[person].mean() < 0.5 * dim[person].mean()      # still a lit room, and a shadow in it
    dim, own, bright = (one.reshape(size[1] // 6, 6, size[0] // 6, 6).mean(axis=(1, 3)) for one in (dim, own, bright))      # in pieces: a cold drop on the pane takes its colour
    moved = np.maximum(own - dim, bright - own) > 3.0
    assert 0.0 < moved.mean() < 0.15 and (dim - own).max() < 1.0 and (own - bright).max() < 1.0      # one window with what it throws, one way


def test_each_upscaler_draws_the_same_street(native_core):
    """Real frames through the route at a size whose two thirds is no multiple of 64: the step refuses nothing, runs, and
    the card shows what Native shows."""
    import json

    import numpy as np

    from rendering.native.concrete_rain_program import SCALE
    from rendering.native.scene_targets import scaled_scene_pixels
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture
    from ui.studio.adapter import fill_extent
    from ui.studio.native_viewport import studio_presentation, studio_snapshot
    from widgets.spotify_visualizer.presentation_geometry import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE

    size, module = (500, 300), native_core.module
    extent = fill_extent(CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE, size[0] / size[1])
    presentation = studio_presentation(MODE, tuple(map(float, size)), extent, (), dpr=1.0)
    capture, shown = NativeFrameCapture(), {}
    module.stage_control("upscale_wait_ready", True)
    try:
        for method in ("Native", "DLSS", "FSR"):
            carried = {} if method == "Native" else {"scene3d_render_method": method}
            for step in range(4):                                  # an upscaler's first frames gather its history
                state = _state(_parameters(scene3d_detail="Performance", **carried), time=5.0 + step / 90.0, loud=0.5)
                snapshot = studio_snapshot(state, presentation, 1)
                rows = capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)
            shown[method] = np.asarray(rows[..., :3], np.float32).copy()
            state = capture.route._content.item.state()
            assert not state.get("last_reason"), (method, state["last_reason"])
            targets = {t["name"]: t for t in state["scene_targets"]["targets"]}
            assert ("motion" in targets) is (method != "Native")
            if method != "Native":
                assert tuple(targets["wet"]["allocation"]) == scaled_scene_pixels(*size, SCALE), method
        assert json.loads(module.upscale_state())["evaluated"] > 0
    finally:
        module.stage_control("upscale_wait_ready", False)
        capture.close()
    level = shown["Native"].mean()
    assert level > 4.0
    for method in ("DLSS", "FSR"):
        assert abs(shown[method].mean() - level) < 0.1 * level, method
        assert np.abs(shown[method] - shown["Native"]).mean() < 0.3 * level, method


@pytest.mark.parametrize("method", ("DLSS", "FSR"))
def test_the_upscaled_street_goes_on_past_the_card_as_its_own_edge(native_core, method):
    """An upscaler writes the card's pixels and no more, and the picture it writes to is larger, made in whole steps of 64. The
    glow is spread from all of it: with nothing beyond the card the first rows of the street lost up to 22 levels of theirs."""
    import numpy as np

    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    size, capture = (500, 300), NativeFrameCapture()
    native_core.module.stage_control("upscale_wait_ready", True)
    try:
        def drawn(step):
            snapshot = _snapshot(_parameters(scene3d_detail="Performance", scene3d_render_method=method), tuple(map(float, size)), time=5.0 + step / 90.0, loud=0.5)
            capture.capture(snapshot, CaptureIdentity(MODE), size, dpr=1.0)
            return capture.route._content.item

        for step in range(4):
            drawn(step).read_targets()
        held = next(p for p in (drawn(step).target_pixels() for step in range(4, 12)) if p is not None)
        under = next(p for p in held if p["name"] == "under.colour")
    finally:
        native_core.module.stage_control("upscale_wait_ready", False)
        capture.close()
    wide, high = under["size"]
    picture = np.frombuffer(under["data"], np.float16).reshape(high, -1, 4)[:, :wide].astype(np.float32)
    assert (wide, high) == (512, 320)
    beside, beyond = picture[-size[1]:, size[0]:], picture[:-size[1]]                        # the card stands at the left, at the last rows
    assert beside.shape[1] == 12 and beyond.shape[0] == 20
    assert (beside[..., 3] == 1.0).all() and (beyond[..., 3] == 1.0).all()                   # cleared alone it is 0
    assert (beyond[..., :3] == beyond[-1:, :, :3]).all() and (beside[..., :3] == beside[:, :1, :3]).all()
    edge = picture[-size[1], :size[0], :3]
    assert 0.8 < beyond[-1, :size[0], :3].mean() / edge.mean() < 1.25                       # as bright as the row it goes on from


def test_a_spectrum_whose_block_is_not_known_yet_is_read_as_the_reference_block():
    """The worker forgets its block when it starts over, while the engine's last spectrum still stands: the glints' bands
    and the band centres every mode asks for are then the reference block's, and nothing divides by zero."""
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import flare_levels
    from widgets.spotify_visualizer.raw_audio_scale import WAVEFORM_REFERENCE_FFT, analysis_band_centres

    spectrum, block = tuple(1.0 / (1.0 + n) for n in range(32)), WAVEFORM_REFERENCE_FFT // 2
    assert analysis_band_centres(32, 0) == analysis_band_centres(32, block) != analysis_band_centres(32, 2 * block)
    assert flare_levels(spectrum, 0) == flare_levels(spectrum, block) and max(flare_levels(spectrum, 0)) > 0.0


def test_the_route_tells_the_kept_street_what_the_core_has_drawn():
    """Records the core cannot draw yet use up no step of the street, however many come (29 Dec: black for good)."""
    from core.kept_street import WARMING_STEPS
    from rendering.quick.visualizer import native_route

    content = object.__new__(native_route._ModeContent)
    content._held, content._held_factories = None, None
    status = SimpleNamespace(warm_build=1, draws=0)
    content.composite = SimpleNamespace(content_status=lambda: status)
    snapshot = _snapshot()
    for _ in range(WARMING_STEPS + 300):
        content.encode(snapshot)
    street = content._held[1]
    wanted = street.records_short
    assert wanted > 100
    for status.draws in range(1, 11):
        content.encode(snapshot)
    assert street.records_short == wanted - 10
