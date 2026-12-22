"""Concrete Rain from the music to its record and its picture: what the street hears, what the camera may do, what the
program is told, and that a still shows a whole street."""
from __future__ import annotations

import math
import re
from types import SimpleNamespace

import pytest

from core.settings.concrete_rain_streets import NAMES, STREETS
from tests._visualizer_frozen_settings import frozen_visualizer_settings

MODE = "concrete_rain"
IDENTITY = {"identity": (1, 1, 1), "source_identity": (1, 1)}


def _runtime(seed=5):
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import ConcreteRainFrameRuntime

    return ConcreteRainFrameRuntime(seed)


def _hit(serial, at, kind="kick"):
    from widgets.spotify_visualizer.transient_bus import MUSICAL_USUAL_LOUDNESS, MusicalOnset

    return MusicalOnset(serial=serial, timestamp=at, kind=kind, strength=1.0, magnitude=2.0,
                        loudness=MUSICAL_USUAL_LOUDNESS, presence=1.5)


def _step(runtime, now, *, onsets=(), playing=True, intensity=0.8, bands=None, voice=0.5, street=NAMES[0],
          **identity):
    """One capture. In the frame a hit falls in, bass, middle and top stand well above what they are without one."""
    struck = any(abs(now - onset.timestamp) < 0.005 for onset in onsets)
    bands = bands or ((0.6, 0.5, 0.4) if struck else (0.3, 0.2, 0.1))
    return runtime.advance(onsets=onsets, now_ts=now, playing=playing, intensity=intensity, body_bands=bands, voice=voice,
                           street=street, **{**IDENTITY, **identity})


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
            last = _step(runtime, now, intensity=0.9 if now < change else 0.1,
                         onsets=(_hit(1, 1.0),) if now >= 1.0 else ())
        return last

    slow, fast = after(30, 2.0), after(90, 2.0)
    for name in ("time", "heard", "passage", "stir", "voice", "runoff", "surge", "glitter", "kick", "snare"):
        assert getattr(slow, name) == pytest.approx(getattr(fast, name), abs=0.02), name
    assert slow.strikes == pytest.approx(fast.strikes)
    assert abs(after(90, 1.0).passage - fast.passage) > 0.05                    # control: another song is another rain


def test_a_lamp_answers_every_beat_and_never_strobes():
    """At the Settings' highest a lamp plainly answers each beat of ordinary music; what comes more than three times a second
    sways it and never switches it on and off, for some viewers are photosensitive."""
    from rendering.native.concrete_rain_values import water_values

    most = {name: _parameters(**{f"{MODE}_voice_light": 1.0, f"{MODE}_kick_light": 1.0, f"{MODE}_snare_light": 1.0, f"{MODE}_street": name}) for name in NAMES}
    lamps = {mover: [(name, 4 * n) for name in NAMES for n, one in enumerate(STREETS[name].lamps) if one.mover == mover]
             for mover in ("voice", "kick", "snare")}

    def swing(mover, rate):
        runtime, light, serial = _runtime(), [], 0
        for frame in range(9 * 90):
            now, onsets = frame / 90.0, ()
            if mover != "voice" and int(now * rate) != int((now - 1 / 90.0) * rate):
                serial += 1
                onsets = (_hit(serial, now, mover),)
            sung = 0.45 - 0.35 * math.cos(2.0 * math.pi * rate * now) if mover == "voice" else 0.0
            state = _step(runtime, now, onsets=onsets, voice=sung, bands=(0.95, 0.95, 0.9) if onsets else None)
            if now > 5.0:
                heard = {name: getattr(state, name) for name in state.__slots__}
                shown = {name: water_values(_state(parameters, **heard))["u_lamp_light"] for name, parameters in most.items()}
                light.append([shown[name][at] for name, at in lamps[mover]])
        return [(max(one) - min(one)) / max(one) for one in zip(*light)]

    for mover in lamps:
        assert max(max(swing(mover, rate)) for rate in (3.5, 4.0, 5.0, 6.0, 8.0)) < 0.35, mover
        assert min(swing(mover, 2.0)) > 0.30, f"{mover} answers a beat"


def test_what_was_heard_before_does_not_change_how_a_hit_shows():
    """A hit is as strong as its own part of the music jumps. What the bus says of it against the song so far says
    nothing: cold or after a loud stretch, the same sound is the same water."""
    from dataclasses import replace

    def shown(bands=None, **heard):
        runtime = _runtime()
        _step(runtime, 1.0)
        landed = _step(runtime, 1.02, onsets=(replace(_hit(1, 1.02), **heard),), bands=bands)
        return replace(landed, kick=_step(runtime, 1.12).kick)                 # its light has swelled by then

    cold, hot = shown(presence=1.2, magnitude=2.0, strength=1.0), shown(presence=0.3, magnitude=0.1, strength=0.1)
    assert cold.kick > 0.1 and (cold.kick, cold.strikes) == (hot.kick, hot.strikes)
    assert 0.0 < shown(bands=(0.5, 0.5, 0.4)).kick < cold.kick                  # control: a softer hit is less
    assert shown(loudness=0.0).kick == 0.0                                      # and near-silence none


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


def test_kicks_and_snares_land_in_places_and_light_lamps_of_their_own():
    def after(kind):
        runtime = _runtime()
        _step(runtime, 0.0)
        _step(runtime, 0.1, onsets=(_hit(1, 0.1, kind),))
        return _step(runtime, 0.2)

    kick, snare = after("kick"), after("snare")
    assert kick.kick > 0.0 == kick.snare and snare.snare > 0.0 == snare.kick
    assert kick.surge > 0.0 == snare.surge
    assert 1 <= len(kick.strikes) // 4 < len(snare.strikes) // 4                          # one heavy drop; a row
    assert not set(kick.strikes[0::4]) & set(snare.strikes[0::4])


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


def _sing(voice, seconds=2.0, rate=90, **silent):
    """The snapshots of a voice whose level at a time is ``voice(time)``, the rest of the music silent."""
    runtime = _runtime()
    return [_step(runtime, frame / rate, bands=(0.0, 0.0, 0.0), voice=voice(frame / rate), **silent)
            for frame in range(int(seconds * rate) + 1)]


def _born(snapshots):
    """When each wave was born and the strongest it got, by its number."""
    waves = {}
    for snapshot in snapshots:
        for n in range(0, len(snapshot.waves), 4):
            age, strength, number, spare = snapshot.waves[n:n + 4]
            assert spare == 0.0 and 0.0 < strength <= 1.0
            waves[number] = (snapshot.time - age, max(strength, waves.get(number, (0, 0))[1]))
    return waves


def test_a_syllable_sends_one_wave_and_a_held_note_no_more():
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import WAVE_SECONDS

    held = _sing(lambda t: 0.6 if t >= 0.5 else 0.0, seconds=0.6 + WAVE_SECONDS)
    assert [at for at, _strength in _born(held).values()] == [pytest.approx(0.5, abs=0.02)]
    assert held[-1].waves == ()                                                           # spent
    spoken = _born(_sing(lambda t: 0.6 if t % 0.5 < 0.2 else 0.05))
    assert len(spoken) == 5 and len(set(spoken)) == 5
    assert _born(_sing(lambda t: 0.6 if t >= 0.5 else 0.0, playing=False)) == {}
    loud, soft = (max(_born(_sing(lambda t: level if t >= 0.5 else 0.0)).values())[1] for level in (0.45, 0.25))
    assert loud > soft


def test_waves_keep_apart_and_do_not_depend_on_the_frame_rate():
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import WAVE_APART

    births = sorted(at for at, _s in _born(_sing(lambda t: 0.8 if t % 0.05 < 0.02 else 0.0)).values())
    assert len(births) > 3 and all(b - a >= WAVE_APART - 1e-9 for a, b in zip(births, births[1:]))

    def ramp(t):
        return min(0.5, max(0.0, t - 0.5) * 5.0)
    slow, fast = (_born(_sing(ramp, rate=rate)) for rate in (45, 90))
    assert list(slow) == list(fast)
    assert [s for _at, s in slow.values()] == pytest.approx([s for _at, s in fast.values()], abs=0.02)


def test_paused_or_foreign_music_brings_no_hits_and_lets_the_rain_ease():
    for silent in ({"playing": False}, {"source_identity": (9, 9)}):
        runtime = _runtime()
        for frame in range(180):
            wet = _step(runtime, frame / 90.0)
        for frame in range(180, 900):
            dry = _step(runtime, frame / 90.0, onsets=(_hit(frame, frame / 90.0),), **silent)
        assert dry.strikes == () and dry.passage < 0.3 * wet.passage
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
    passes = program.program(packs(NAMES[0]), (640, 360))["passes"]
    entries = [p for p in passes if hasattr(p, "trigger")]
    fields = {value for p in entries for value in (p.trigger, *(getattr(p, "groups", None) or ())) if isinstance(value, str)}
    return {m for m in members if not m.startswith("u_srpss_")}, fields - {"once"}      # the core's own aside


def test_the_record_holds_exactly_what_the_program_reads():
    from core.visualizer_engine import concrete_rain_native_schema as schema

    members, fields = _read_by_the_program()
    assert members and fields
    assert set(schema.FIELD_NAMES) == members | fields
    from core.kept_street import KeptStreet
    from rendering.gl_programs.concrete_water import STRIKES, WAVES

    assert {name: count for name, _kind, count in schema.MEMBERS if name in ("u_strikes", "u_waves")} == {
        "u_strikes": 4 * STRIKES, "u_waves": 4 * WAVES}
    record = schema.decode(schema.encode_held(_snapshot(strikes=(1.0, 3.0, 0.5, 0.2)), KeptStreet()))
    assert set(record) == set(schema.FIELD_NAMES)
    assert list(record["u_strikes"])[:4] == pytest.approx([1.0, 3.0, 0.5, 0.2])


def test_an_upscaler_gets_the_street_alone_and_what_moves_by_itself_is_drawn_after_it():
    from rendering.native import concrete_rain_program as program
    from rendering.native.concrete_rain_shaders import packs

    built = packs(NAMES[0])
    plain = program.program(built, (640, 360))
    names = [p.name for p in plain["passes"]]
    assert not {"motion", "lift", "upscale", "open"} & set(names)                                  # Native: nothing of it
    assert not any(t.scale for t in plain["targets"])
    for method in ("dlss", "fsr"):
        made = program.program(built, (640, 360), method)
        passes, targets = {p.name: p for p in made["passes"]}, {t.name: t for t in made["targets"]}
        order = list(passes)
        assert [n for n in order if n not in ("motion", "lift", "upscale", "open")] == names
        step = passes["upscale"]
        assert (step.method, step.camera) == (method, "motion.u_street_lens")
        assert targets["wet"].scale == targets["motion"].scale == program.SCALE and targets["wet"].depth
        assert passes["water"].depth_write and targets["under"].scale is None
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


def test_only_the_street_and_its_water_are_shaded_coarser_and_only_at_full_size_with_vrs_on():
    from rendering.native.concrete_rain_values import program, variant_of

    def coarse(**changed):
        made = program(variant_of(_snapshot(_parameters(**changed))))
        return {one.name: one.shading_rate for one in made["passes"] if getattr(one, "shading_rate", None)}

    assert coarse() == coarse(scene3d_vrs=False) == {}
    assert coarse(scene3d_vrs=True) == {"water": "2x1"}
    assert coarse(scene3d_vrs=True, scene3d_render_method="FSR") == {}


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
    for unseen in (_snapshot(time=9.0, passage=1.0, voice=1.0, strikes=(1.0, 3.0, 0.5, 0.2)),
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
        made = program.program(packs(name), (640, 360))
        assert ("liquid" in {one.name for one in made["passes"]}) == (program.FIELD in {one.name for one in made["targets"]}) == STREETS[name].pours


@pytest.mark.parametrize("street", NAMES)
def test_each_setting_moves_its_own_part_of_the_water(street):
    from rendering.native.concrete_rain_values import water_values

    street_lamps, pours = STREETS[street].lamps, STREETS[street].pours

    playing = dict(time=5.0, heard=1.0, passage=0.5, stir=0.5, voice=0.9, runoff=0.4, surge=0.5, kick=0.9, snare=0.9,
                   strikes=(1.0, 3.0, 0.5, 0.2, 2.0, 4.0, -0.4, 0.1), waves=(0.3, 0.6, 2.0, 0.0), glitter=0.7)

    def values(**changed):
        return water_values(_state(_parameters(**{f"{MODE}_street": street, **{f"{MODE}_{k}": v for k, v in changed.items()}}), **playing))

    def rain(**changed):
        return values(**changed)["u_water"][1]

    assert rain(rain=0.2, rain_reactivity=0.0) == pytest.approx(0.2) and rain(rain=0.2, rain_reactivity=1.0) > 0.2
    assert rain(rain=1.0, rain_reactivity=1.0) == pytest.approx(1.0)
    assert values(stir=0.0)["u_water"][2] == 0.0 < values(stir=1.0)["u_water"][2]
    assert values(haze=0.0)["u_water"][3] == 0.0 < values(haze=1.0)["u_water"][3]
    hits = {(kick, snare): values(kick_size=kick, snare_size=snare)["u_strikes"][2:8:4] for kick in (0.0, 1.0) for snare in (0.0, 1.0)}
    assert {key: (kick, abs(snare)) for key, (kick, snare) in hits.items()} == {
        (0.0, 0.0): (0.0, 0.0), (0.0, 1.0): (0.0, 0.4), (1.0, 0.0): (0.5, 0.0), (1.0, 1.0): (0.5, 0.4)}
    assert values(kick_size=2.0, snare_size=0.5)["u_lamp_light"][3:8:4] == (2.0, 0.5)       # what tells a large hit from an enlarged one
    assert values(voice_ripples=0.0)["u_waves"][:4] == (0.3, 0.0, 2.0, 0.0) and values(voice_ripples=1.0)["u_waves"][1] == 0.6
    assert values(glitter=0.0)["u_pour"][2] == 0.0 < values(glitter=1.0)["u_pour"][2]
    assert (values(surge=0.0)["u_pour"][0] < values(surge=1.0)["u_pour"][0]) == pours

    def lamps(**changed):
        light = values(**changed)["u_lamp_light"]
        return [light[4 * n:4 * n + 3] for n in range(len(street_lamps))]

    dark = dict(voice_light=0.0, kick_light=0.0, snare_light=0.0)
    still = lamps(**dark)
    for mover in ("voice", "kick", "snare"):
        moved = {n for n, (a, b) in enumerate(zip(lamps(**{**dark, f"{mover}_light": 1.0}), still)) if a != b}
        assert moved == {n for n, lamp in enumerate(street_lamps) if lamp.mover == mover} != set()
    for name in {lamp.colour for lamp in street_lamps}:
        other = lamps(**dark, **{f"{name}_color": [90, 255, 90, 255]})
        assert {n for n, (a, b) in enumerate(zip(other, still)) if a != b} == {
            n for n, lamp in enumerate(street_lamps) if lamp.colour == name}
    dry, wet = (values(rain=r, rain_reactivity=0.0)["u_pour"] for r in (0.1, 0.9))
    if pours:
        assert wet[0] > dry[0] and wet[1] < dry[1]                                        # the pipe up, the steam down
    else:
        assert wet[:2] == dry[:2] == (0.0, 0.0)                                           # nothing pours, nothing steams


def _window(silhouette, rock, seconds):
    from rendering.native.concrete_rain_values import window_values

    return window_values(SimpleNamespace(time=seconds, parameters={"concrete_rain_silhouette": silhouette, "concrete_rain_silhouette_rock": rock}))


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
    with pytest.raises(ValueError):
        _state(waves=(0.1,) * 4 * 9)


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


def test_a_still_shows_a_whole_street_and_the_same_one_again(native_core, monkeypatch):
    import numpy as np

    from rendering.quick.bootstrap import quick_backend_api
    from rendering.quick.visualizer.native_capture import CaptureIdentity, NativeFrameCapture

    assert quick_backend_api() == "vulkan"
    capture = NativeFrameCapture()

    def still(**changed):
        snapshot = _snapshot(_parameters(scene3d_detail="Performance", **changed), (320.0, 180.0), time=5.0, passage=0.5)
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
        assert apart(early, still(concrete_rain_turn=-0.8)) > 2.0
    finally:
        capture.close()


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
                state = _state(_parameters(scene3d_detail="Performance", **carried), time=5.0 + step / 90.0, passage=0.5)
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
