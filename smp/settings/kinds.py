"""The kinds of value only the player has, beside everybody's (``core/settings/controls.py``): a device of the system's, and the
equalizer and the speakers, each one value as the audio core takes it. Their limits are the core's own
(``curve.cpp``, ``staging.cpp``; ``tests/test_player_settings.py`` asks it).

``admit`` makes the best of what a file holds, as every kind does. ``refusal`` is for what a window sends: both sides have the same
table, so a value beyond it is a fault, and it is refused with the reason and never bent."""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from core.settings.controls import EnabledWhen

SLIDERS = (0, 10, 15, 31)
SLIDER_DB, BAND_DB, PREGAIN_DB, BANDS_MOST = 15.0, 24.0, 24.0, 64
BAND_HZ, BAND_OCTAVES = (10.0, 24000.0), (0.1, 6.0)
BAND_KINDS = ("bell", "low_shelf", "high_shelf")
ARRANGEMENTS = ("", "headphones", "stereo", "2.1", "4.0", "5.1", "7.1")
UPMIXES = ("off", "everywhere", "surround")
FRONT = ("front_left", "front_right")
PLACES = (*FRONT, "center", "bass", "back_left", "back_right", "left_of_center", "right_of_center", "back_center", "side_left",
          "side_right")
PLACE_DB, PLACE_M, CROSSOVER_HZ = 24.0, 10.0, (40.0, 200.0)


class Refused(ValueError):
    """Why a value is not taken, for whoever sent it."""


class _Strict:
    """Takes a value as it is, or refuses it."""

    def record(self, value: object, known: tuple[str, ...], says: str) -> Mapping[str, Any]:
        if not isinstance(value, Mapping) or not set(value) <= set(known):
            raise Refused(says)
        return value

    def many(self, value: object, says: str, most: int | None = None) -> list:
        if not isinstance(value, (list, tuple)) or most is not None and len(value) > most:
            raise Refused(says)
        return list(value)

    def number(self, value: object, low: float, high: float, otherwise: float, says: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise Refused(says)
        return float(value)

    def one_of(self, value: object, choices: tuple, otherwise: Any, says: str) -> Any:
        if isinstance(value, bool) is not isinstance(otherwise, bool) or value not in choices:
            raise Refused(says)
        return value


class _Kindly(_Strict):
    """Makes the best of it: a number is brought within its limits, what is no such value is as if nobody had said it."""

    def record(self, value: object, known: tuple[str, ...], says: str) -> Mapping[str, Any]:
        return {name: one for name, one in value.items() if name in known} if isinstance(value, Mapping) else {}

    def many(self, value: object, says: str, most: int | None = None) -> list:
        return list(value)[:most] if isinstance(value, (list, tuple)) else []

    def number(self, value: object, low: float, high: float, otherwise: float, says: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(value):
            return otherwise
        return float(min(max(value, low), high))

    def one_of(self, value: object, choices: tuple, otherwise: Any, says: str) -> Any:
        try:
            return super().one_of(value, choices, otherwise, says)
        except Refused:
            return otherwise


class _Record:
    """A value of several fields, taken as a whole. Whatever is left out is as if nobody had said it."""

    taken: Callable[[object, _Strict], dict[str, Any]]

    def admit(self, value: object, default: object) -> dict[str, Any]:
        return self.taken(value if isinstance(value, Mapping) else default, _Kindly())

    def refusal(self, value: object) -> str:
        try:
            self.taken(value, _Strict())
        except Refused as why:
            return str(why)
        return ""


@dataclass(frozen=True)
class Device:
    """One of the system's devices by the system's own name for it, '' for wherever the system plays. The list is the
    process's to offer. The name is nobody's text: it is kept to the letter, and one that is not there just now stays
    chosen."""

    key: str
    label: str
    tooltip: str = ""

    def admit(self, value: object, default: object) -> str:
        return value if isinstance(value, str) else str(default)

    def refusal(self, value: object) -> str:
        return "" if isinstance(value, str) else "A device is known by its name."


@dataclass(frozen=True)
class Equalizer(_Record):
    """The sliders, the bands of one's own and the gain before them (None: as much less as the curve's highest point is
    more). That all of it together changes no place of the sound by more than 60 dB the core alone can tell."""

    key: str
    label: str
    tooltip: str = ""
    enabled_when: EnabledWhen = ()

    def taken(self, value: object, by: _Strict) -> dict[str, Any]:
        said = by.record(value, ("sliders", "bands", "pregain"), "An equalizer has sliders, bands and a gain before them.")
        sliders = by.many(said.get("sliders", []), "An equalizer has 10, 15 or 31 sliders, or none.")
        if by.one_of(len(sliders), SLIDERS, -1, "An equalizer has 10, 15 or 31 sliders, or none.") < 0:
            sliders = []
        pregain = said.get("pregain")
        return {
            "sliders": [by.number(one, -SLIDER_DB, SLIDER_DB, 0.0, "A slider goes at most 15 dB up or down.") for one in sliders],
            "bands": [self._band(one, by) for one in by.many(said.get("bands", []), "An equalizer has at most 64 bands.", BANDS_MOST)],
            "pregain": None if pregain is None else
            by.number(pregain, -PREGAIN_DB, PREGAIN_DB, 0.0, "The gain before an equalizer is at most 24 dB."),
        }

    @staticmethod
    def _band(value: object, by: _Strict) -> dict[str, Any]:
        says = "A band lies between 10 and 24000 Hz, is 0.1 to 6 octaves wide and goes at most 24 dB up or down."
        said = by.record(value, ("kind", "frequency", "gain", "width"), says)
        return {"kind": by.one_of(said.get("kind"), BAND_KINDS, "bell", "A band is a bell, a low shelf or a high shelf."),
                "frequency": by.number(said.get("frequency"), *BAND_HZ, 1000.0, says),
                "gain": by.number(said.get("gain"), -BAND_DB, BAND_DB, 0.0, says),
                "width": by.number(said.get("width"), *BAND_OCTAVES, 1.0, says)}


@dataclass(frozen=True)
class Speakers(_Record):
    """Which speakers stand there and what is done for them. ``kind`` '' is what the device says; ``places``: for each
    speaker that somebody has said something of, its level in dB, its distance in metres (0: nobody has measured it) and
    whether it is there; ``crossover``: what lies below it, in Hz, goes to the bass speaker, 0 for none."""

    key: str
    label: str
    tooltip: str = ""

    def taken(self, value: object, by: _Strict) -> dict[str, Any]:
        said = by.record(value, ("kind", "places", "crossover", "boosted", "upmix", "balance", "crossfeed", "mono", "swapped"),
                         "There is no such thing to say of speakers.")
        places = by.record(said.get("places", {}), PLACES, "There is no such speaker.")
        crossover = said.get("crossover", 0.0)
        if by.number(crossover, 0.0, CROSSOVER_HZ[1], 0.0, _BASS) < CROSSOVER_HZ[0] / 2:      # none, or nearer to none
            crossover = by.number(crossover, 0.0, 0.0, 0.0, _BASS)
        else:
            crossover = by.number(crossover, *CROSSOVER_HZ, 0.0, _BASS)
        return {
            "kind": by.one_of(said.get("kind", ""), ARRANGEMENTS, "", "There is no such arrangement of speakers."),
            "places": {name: self._place(name, one, by) for name, one in places.items()},
            "crossover": crossover,
            "upmix": by.one_of(said.get("upmix", "off"), UPMIXES, "off", "A song in stereo is not spread like that."),
            "balance": by.number(said.get("balance", 0.0), -1.0, 1.0, 0.0, "A balance lies between -1, all to the left, and 1."),
            "crossfeed": by.number(said.get("crossfeed", 0.0), 0.0, 1.0, 0.0, "A crossfeed lies between 0 and 1."),
            **{name: by.one_of(said.get(name, False), (False, True), False, "It is on or off.")
               for name in ("boosted", "mono", "swapped")},
        }

    @staticmethod
    def _place(name: str, value: object, by: _Strict) -> dict[str, Any]:
        said = by.record(value, ("level", "distance", "there"), "Of a speaker one says its level, its distance and whether it is there.")
        return {"level": by.number(said.get("level", 0.0), -PLACE_DB, PLACE_DB, 0.0, "A speaker is made at most 24 dB louder or quieter."),
                "distance": by.number(said.get("distance", 0.0), 0.0, PLACE_M, 0.0, "A speaker stands at most 10 metres away."),
                "there": by.one_of(said.get("there", True), (True,) if name in FRONT else (False, True), True,
                                   "The two speakers in front are always there." if name in FRONT else "It is there or not.")}


_BASS = "Bass is what lies below a frequency between 40 and 200 Hz."

__all__ = ["Device", "Equalizer", "Refused", "Speakers"]
