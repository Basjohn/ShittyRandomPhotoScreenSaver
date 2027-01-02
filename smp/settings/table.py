"""The player's settings, each declared once: one section for each subject, one control for each key. The music's process learns
from it what a value may be and what it belongs to, the pages and panels what it is called and how far it goes.

A key's full name is its section's and its own, ``sound.crossfade_s``. That is a name and no path: nothing ever cuts it. Adding
a setting is its default (``defaults.py``) and one control here; a subject gets its section with its first key.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import Any

from core.settings.controls import Choice, Slider, Toggle, name_of
from core.settings.section_spec import Control, Folded, Kept, Section
from core.settings.stored_values import freeze
from smp.settings.defaults import DEFAULTS
from smp.settings.kinds import Device, Equalizer, Speakers


@dataclass(frozen=True)
class PlayerSection(Section):
    """A section of the player's. Every key is heard at once, can be tried while a hand moves it, and is one for the whole
    player, unless it stands here. ``of_device``: it is the device's own, and the general value is for one that nobody has
    said it of. ``of_device_alone``: that, and there is no general value. ``untried``: trying it would close and open the
    device again and again. ``next_song``: it is heard from the next song on. ``rests``: wheels and keys change it dozens of
    times in a second, so it is stored when it has come to rest."""

    of_device: tuple[str, ...] = ()
    of_device_alone: tuple[str, ...] = ()
    untried: tuple[str, ...] = ()
    next_song: tuple[str, ...] = ()
    rests: tuple[str, ...] = ()


PLAYBACK = PlayerSection(
    "playback",
    "Playback",
    None,
    rows=(
        Folded("device", "Sound Device", (
            Device("device", "Device:", "Where the music goes. System Default goes along when you choose another one in the system."),
            Slider("volume", "Volume:", 0.0, 1.0, "Each device remembers its own.", percent=True),
            Toggle("raw", "", "Skip the PC's Sound Effects",
                   "The music goes past what the system or its driver adds to the sound, where this device allows it. Other "
                   "programs are heard as before."),
            Toggle("alone", "", "Exclusive Mode",
                   "This device plays the music alone, at the song's own rate. Every other program is silent on it meanwhile."),
            Slider("later", "Correction:", -500, 500, "For a loudspeaker that is heard later than it says, as many wireless "
                   "ones are: what you see goes by it. The sound stays as it is.", scale=1, decimals=0, suffix=" ms",
                   integer=True, signed=True),
        )),
    ),
    offpage=(Kept("player", "Player"),),                    # chosen where it is shown, with the other players
    of_device=("volume", "raw", "later"),
    of_device_alone=("alone",),
    untried=("device", "raw", "alone"),
    rests=("volume",),
)

_LEVELED, _JOINED = ("gain", ("track", "album")), ("join", ("fade", "crossfade"))

SOUND = PlayerSection(
    "sound",
    "Sound",
    None,
    rows=(
        Folded("loudness", "Loudness", (
            Choice("gain", "ReplayGain:", ("off", "track", "album"), "Songs are brought to one loudness. By Album keeps what an album's "
                   "songs are to each other.", labels=("Off", "By Song", "By Album")),
            Slider("preamp", "Preamp:", -24.0, 24.0, "On top of ReplayGain.", scale=10, decimals=1, suffix=" dB", signed=True,
                   enabled_when=_LEVELED),
        )),
        Folded("joins", "Between Songs", (
            Choice("join", "Change of Song:", ("gapless", "fade", "crossfade"), labels=("Gapless", "Fade Out", "Crossfade")),
            Slider("crossfade_s", "Length:", 0.0, 12.0, scale=10, decimals=1, suffix=" s", enabled_when=_JOINED),
        )),
        Folded("equalizer", "Equalizer", (
            Toggle("equalizer_on", "", "Use the Equalizer", "Off leaves the curve as it is, for the next time."),
            Equalizer("equalizer", "Equalizer", enabled_when=("equalizer_on", True)),
        )),
        Folded("speakers", "Speakers", (Speakers("speakers", "Speakers"),)),
        Folded("aids", "Listening Aids", (
            Toggle("night", "", "Night Mode", "Inside a song loud places are turned down and quiet ones up, for low volume."),
            Toggle("voice", "", "Voice Boost", "The leading voice stands further forward."),
        )),
    ),
    of_device=("speakers",),
    next_song=("join", "crossfade_s"),
)


class Table:
    """All sections together, by the full names of their keys."""

    def __init__(self, sections: tuple[PlayerSection, ...], defaults: Mapping[str, Mapping[str, Any]]) -> None:
        self.sections = sections
        self.controls: Mapping[str, Control] = MappingProxyType(
            {f"{section.section_id}.{control.key}": control for section in sections for control in section.controls})
        self.defaults: Mapping[str, Any] = freeze(
            {f"{section.section_id}.{key}": value for section in sections for key, value in defaults[section.section_id].items()})

    def _named(self, what: str) -> frozenset[str]:
        return frozenset(f"{section.section_id}.{key}" for section in self.sections for key in getattr(section, what))

    @cached_property
    def of_device(self) -> frozenset[str]:
        return self._named("of_device") | self.of_device_alone

    @cached_property
    def of_device_alone(self) -> frozenset[str]:
        return self._named("of_device_alone")

    @cached_property
    def rests(self) -> frozenset[str]:
        return self._named("rests")

    def admit(self, key: str, stored: object) -> Any:
        """What is made of a stored value, whoever wrote it."""
        return freeze(self.controls[key].admit(stored, self.defaults[key]))

    def refusal(self, key: str, value: object) -> str:
        """Why this is no value of ``key``, or ''. Its own kind knows; of everybody's kinds it is what ``admit`` would have to
        change."""
        control = self.controls.get(key)
        if control is None:
            return f"There is no setting {key}."
        if hasattr(control, "refusal"):
            return control.refusal(value)
        taken = control.admit(value, self.defaults[key])
        if isinstance(taken, bool) is isinstance(value, bool) and taken == value:
            return ""
        called = name_of(control).rstrip(":")
        if isinstance(control, Slider):
            return f"{called} lies between {control.low:g} and {control.high:g}{control.suffix}."
        return f"{called} cannot be that."


TABLE = Table((PLAYBACK, SOUND), DEFAULTS)

__all__ = ["PLAYBACK", "PlayerSection", "SOUND", "TABLE", "Table"]
