"""The table of the player's settings (``smp/settings``): declared once, one default for each key, no Qt and nothing of a widget;
what a value may be, asked of the kinds and of the audio core itself. Behaviour and limits, never a default."""
from __future__ import annotations

import itertools
import math
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core import smp as gate
from core.settings.controls import Choice, Slider, Toggle
from smp.audio import loader
from smp.settings import kinds
from smp.settings.defaults import DEFAULTS
from smp.settings.table import TABLE
from tests._audio_core import skip_where_it_is_older

ROOT = Path(__file__).resolve().parents[1]
ODD = [None, True, 7, -3.5, 1e9, math.nan, math.inf, "", " x ", "nonsense", [], [1, "a", None], {}, {"device": 1}, {"sliders": 3},
       {"sliders": [99] * 10, "bands": [{}, 5, {"kind": "bell", "frequency": 1, "gain": -99, "width": 9}], "pregain": "loud"},
       {"sliders": [0] * 11}, {"kind": "9.1", "places": {"center": {"level": 99}, "attic": {}, "front_left": {"there": False}},
                               "crossover": 30, "upmix": 5, "balance": -7, "mono": "yes"}]


def _faults(table) -> list[str]:
    """What is not declared once, or names a key that is not there."""
    faults = []
    for section in table.sections:
        keys = section.keys
        faults += [f"{section.section_id}: {key} twice" for key in set(keys) if keys.count(key) > 1]
        faults += [f"{section.section_id}.{key}: no default" for key in set(keys) - set(DEFAULTS[section.section_id])]
        faults += [f"{section.section_id}.{key}: a default of nothing" for key in set(DEFAULTS[section.section_id]) - set(keys)]
        faults += [f"{name}: a name with a dot" for name in (section.section_id, *keys) if "." in name]
        for what in ("of_device", "of_device_alone", "untried", "next_song", "rests"):
            faults += [f"{section.section_id}.{key}: no key, but {what}" for key in set(getattr(section, what)) - set(keys)]
    return faults


def test_every_key_is_declared_once_and_has_one_default(monkeypatch):
    assert not _faults(TABLE) and {section.section_id for section in TABLE.sections} == set(DEFAULTS)
    assert not TABLE.of_device_alone - TABLE.of_device
    monkeypatch.setitem(DEFAULTS["sound"], "nobodys", 1)                    # the control
    assert _faults(TABLE) == ["sound.nobodys: a default of nothing"]


@pytest.mark.parametrize("key", TABLE.controls)
def test_a_default_is_a_value_like_any_other_and_what_a_file_can_hold_becomes_one(key):
    default = TABLE.defaults[key]
    assert TABLE.refusal(key, default) == "" and TABLE.admit(key, default) == default
    for odd in ODD:
        made = TABLE.admit(key, odd)
        assert TABLE.refusal(key, made) == "" and TABLE.admit(key, made) == made, odd
        if TABLE.refusal(key, odd) == "":                   # what is taken is taken as it is, and only says more
            assert made == odd or isinstance(odd, dict) and odd.items() <= made.items(), odd


def test_what_a_window_sends_is_refused_with_the_reason_and_never_bent():
    for key, control in TABLE.controls.items():
        if isinstance(control, Slider):
            beyond = [control.low - 1, control.high + 1, math.nan, "1", None, True]
            assert not TABLE.refusal(key, control.low) and not TABLE.refusal(key, control.high)
        elif isinstance(control, Toggle):
            beyond = [1, 0, "on", None]
        elif isinstance(control, Choice):
            beyond = ["what a newer version has", 1, None, control.choices[0].upper() + " "]
        else:
            beyond = [7, None, [1]]
        for value in beyond:
            assert TABLE.refusal(key, value), (key, value)
    assert TABLE.refusal("sound.nobodys", 1)


def test_the_table_is_loaded_without_qt_the_visualizers_or_anything_of_a_widget():
    def loaded(asked: str) -> set[str]:
        code = f"import sys\nsys.path.insert(0, {str(ROOT)!r})\nimport {asked}\nprint(*sys.modules)"
        return set(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=60).stdout.split())

    def foreign(modules: set[str]) -> set[str]:
        return {name for name in modules if name.partition(".")[0] in ("PySide6", "numpy", "rendering", "ui", "widgets", "engine")
                or name.startswith(("core.feeds", "core.settings.widget", "core.settings.settings_manager", "core.settings.json_store"))}

    assert not foreign(loaded("smp.settings.table")) and not foreign(loaded("smp.host.settings_store"))
    assert foreign(loaded("smp.settings.table, core.settings.widget_settings"))         # the control


# the audio core's own limits ---------------------------------------------------------------------------------------------------
def _speakers(**said) -> dict:
    return {"kind": "", "places": {}, **said}


def _band(**said) -> dict:
    return {"kind": "bell", "frequency": 1000.0, "gain": 1.0, "width": 1.0, **said}


def _edges(key: str):
    """Values at each limit of a key, and just beyond it."""
    control = TABLE.controls[key]
    if isinstance(control, Slider):
        step = 1 if control.integer else 0.001
        return [control.low, control.high], [control.low - step, control.high + step]
    if isinstance(control, Choice):
        return list(control.choices), ["what nobody has"]
    if isinstance(control, kinds.Equalizer):
        at, beyond = [], []
        for field, low, high in (("frequency", *kinds.BAND_HZ), ("gain", -kinds.BAND_DB, kinds.BAND_DB), ("width", *kinds.BAND_OCTAVES)):
            at += [{"bands": [_band(**{field: edge})]} for edge in (low, high)]
            beyond += [{"bands": [_band(**{field: edge})]} for edge in (low - 0.01, high + 0.01)]
        for count in range(33):
            (at if count in kinds.SLIDERS else beyond).append({"sliders": [1.0] * count})
        for sign in (-1, 1):
            at += [{"sliders": [sign * kinds.SLIDER_DB] + [0.0] * 9}, {"pregain": sign * kinds.PREGAIN_DB}]
            beyond += [{"sliders": [sign * (kinds.SLIDER_DB + 0.01)] + [0.0] * 9}, {"pregain": sign * (kinds.PREGAIN_DB + 0.01)}]
        at += [{"bands": [_band(kind=kind)]} for kind in kinds.BAND_KINDS] + [{"bands": [_band(gain=0.1)] * kinds.BANDS_MOST}, {}]
        return at, [*beyond, {"bands": [_band(gain=0.1)] * (kinds.BANDS_MOST + 1)}, {"bands": [_band(kind="notch")]}, {"more": 1}]
    if isinstance(control, kinds.Speakers):
        at = [_speakers(kind=kind) for kind in kinds.ARRANGEMENTS] + [_speakers(upmix=upmix) for upmix in kinds.UPMIXES]
        at += [_speakers(crossover=hz) for hz in (0.0, *kinds.CROSSOVER_HZ)] + [_speakers(balance=one) for one in (-1.0, 1.0)]
        at += [_speakers(crossfeed=one) for one in (0.0, 1.0)]
        at += [_speakers(places={name: {"level": level, "distance": metres, "there": True}})
               for name in kinds.PLACES for level, metres in ((-kinds.PLACE_DB, 0.0), (kinds.PLACE_DB, kinds.PLACE_M))]
        at += [_speakers(places={name: {"there": False}}) for name in kinds.PLACES if name not in kinds.FRONT]
        beyond = [_speakers(kind="9.1"), _speakers(upmix="up"), _speakers(crossover=kinds.CROSSOVER_HZ[0] - 1),
                  _speakers(crossover=kinds.CROSSOVER_HZ[1] + 1), _speakers(balance=-1.01), _speakers(balance=1.01),
                  _speakers(crossfeed=-0.01), _speakers(crossfeed=1.01), _speakers(places={"attic": {}}), _speakers(more=1)]
        beyond += [_speakers(places={"center": {field: value}}) for field, value in
                   (("level", -kinds.PLACE_DB - 0.1), ("level", kinds.PLACE_DB + 0.1), ("distance", -0.1), ("distance", kinds.PLACE_M + 0.1))]
        return at, beyond + [_speakers(places={name: {"there": False}}) for name in kinds.FRONT]
    return ([False, True], []) if isinstance(control, Toggle) else ([], [])


#: What a key is called in the audio core's commands, where it goes there at all.
OF_SOUND = {"sound.gain": "gain", "sound.preamp": "preamp", "sound.join": "join", "sound.crossfade_s": "seconds",
            "sound.equalizer": "equalizer", "sound.night": "night", "sound.voice": "voice"}
OF_ROW = {"playback.volume": "volume", "playback.raw": "raw", "playback.alone": "alone", "playback.later": "later",
          "sound.speakers": "speakers"}


@pytest.mark.parametrize("key", [*OF_SOUND, *OF_ROW])
def test_the_audio_core_takes_what_the_table_takes_and_refuses_what_it_refuses(monkeypatch, key):
    """Into memory: nothing sounds. The table's word and the core's are asked side by side, at each limit and just beyond."""
    monkeypatch.setattr(sys, "argv", ["main.py", gate.SMP_FLAG])
    skip_where_it_is_older()
    engine, numbers = loader.load().module.Engine(rate=48000), itertools.count(1)

    def core_takes(value) -> bool:
        number = next(numbers)
        try:
            if key in OF_SOUND:
                engine.command(number, "sound", **{OF_SOUND[key]: value})
            else:
                engine.command(number, "devices", devices=[{"device": "one", "volume": 1.0, OF_ROW[key]: value}], other={"volume": 1.0})
        except (ValueError, TypeError):                     # a word it does not know
            return False
        end = time.monotonic() + 5
        while time.monotonic() < end:
            for result in engine.state()["results"]:
                if result["of"] == number:
                    return result["kind"] == "done"
            time.sleep(0.001)
        raise AssertionError("no answer")

    try:
        at, beyond = _edges(key)
        for value in at:
            assert TABLE.refusal(key, value) == "" and core_takes(value), value
            assert core_takes(TABLE.admit(key, value)), value
        for value in beyond:
            assert TABLE.refusal(key, value) and not core_takes(value), value
            assert core_takes(TABLE.admit(key, value)), value
    finally:
        engine.close()
