"""Concrete Rain's streets: all that differs between them outside their drawing, one line a street in ``STREETS``.

A street is chosen by the setting ``concrete_rain_street``. What stands in it is its texts' own
(``rendering.gl_programs.concrete_street``, ``concrete_alley``); this says where the camera's home is, where the music's
drops land, which notes spark in each of its lamps and which setting colours it, and what weather it has. A new street
is an entry here, its texts, and its name among the setting's choices. Pure numbers: the camera, the runtime and the
record's values all read it.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

#: A row a snare sweeps: from (x, z) to (x, z), and how far its middle bows away from the straight line (metres).
Row = tuple[float, float, float, float, float]
#: A stretch of dark water between two lamps' streaks: metres to the right for one away, as the home eye sees it, from and to.
Lane = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Lamp:
    """One lamp of a street, in the order of its text's ``LAMP``: the setting that colours it, the light it gives, as a
    multiple of what it was marched with, and which of the music's highest bands (``FLARE_BANDS``) spark in it (none: no eye
    sees it). ``gives`` is what the lamp gave on average in ordinary music when the look was approved and a twentieth more,
    for what the voice and the hits once added, and it gives that always: a street that dims while music plays reads as
    blinking eyes (operator, 23 Dec)."""

    colour: str
    gives: float
    sparks: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Street:
    """``eye`` (metres), ``yaw`` and ``pitch`` (radians, down) are the home view. A kick lands between ``kick_near`` and
    ``kick_far`` metres away in one of ``kick_lanes``, where its crown stands before dark water and not in a streak of its
    own colour. ``marched``: the light each colour setting was marched with, so a lamp's light is a multiple of it.
    ``window``: what the strongest hit adds to the light of the street's own lit window, so that the picture shows two fifths
    more of it: of a bright pane's light the picture's curve takes a part.
    ``together``: lamps that stand so close that their sparks are one light to the eye (places in ``lamps``).
    ``pours``: whether a pipe gives and a grate steams. ``window_lamp``: which lamp is what the lit window throws, if one is."""

    eye: tuple[float, float, float]
    yaw: float
    pitch: float
    kick_near: float
    kick_far: float
    kick_lanes: tuple[Lane, ...]
    snare_rows: tuple[Row, ...]
    lamps: tuple[Lamp, ...]
    marched: Mapping[str, tuple[float, float, float]]
    together: tuple[int, ...]
    window: float
    pours: bool = True
    window_lamp: int | None = None


_AMBER = (1.0, 0.27, 0.036)
#: What the warm lamps, the ones down the road and the cold ones give.
_WARM, _FAR, _COLD = 1.26, 1.57, 1.52

STREETS: Mapping[str, Street] = MappingProxyType({
    # The kerb runs (0.457, 0.176), and the grate lies between 2.5 and 3.4 metres, left of (1.13, 0.176): nothing splashes
    # there. A snare's rows cross the near road from the kerb out.
    "Corner": Street(
        eye=(1.1, 1.04, 0.0), yaw=0.0, pitch=0.128,
        kick_near=2.2, kick_far=4.8, kick_lanes=((0.24, 0.305), (0.385, 0.45)),      # further right a crown is cut by the picture's edge
        snare_rows=((1.55, 5.10, 3.08, 3.70, 0.25), (1.45, 4.30, 3.55, 4.80, -0.35), (1.95, 3.35, 3.90, 5.50, 0.20)),
        lamps=(Lamp("street_lamp", _WARM, (0,)), Lamp("far_lamp", _FAR, (2, 4)), Lamp("side_lamp", _WARM, (1,)), Lamp("signal_light", _COLD, (3,)),
               Lamp("far_lamp", _FAR), Lamp("side_lamp", _WARM), Lamp("signal_light", _COLD, (5,)), Lamp("street_lamp", _WARM)),
        marched=MappingProxyType({"street_lamp": _AMBER, "far_lamp": _AMBER, "side_lamp": _AMBER, "signal_light": (0.07, 0.46, 1.0)}),
        together=(1, 3, 6), window=4.20),
    # The skip's front stands along (-2.52, 4.35) to (-2.03, 5.77); all the ground is one water.
    "Alley": Street(
        eye=(0.0, 0.9, 0.0), yaw=-0.114, pitch=-0.136,
        kick_near=4.0, kick_far=5.8, kick_lanes=((-0.33, -0.17), (0.075, 0.165), (0.265, 0.315)),
        snare_rows=((-1.70, 5.30, 1.50, 4.60, 0.40), (-1.45, 4.50, 1.80, 5.60, -0.30), (-1.20, 6.10, 1.60, 4.70, 0.30)),
        lamps=(Lamp("street_lamp", _WARM, (0, 4)), Lamp("far_lamp", _FAR, (1, 3)), Lamp("side_lamp", _WARM), Lamp("signal_light", _COLD, (2, 5)),
               Lamp("far_lamp", _FAR), Lamp("street_lamp", _WARM), Lamp("signal_light", _COLD), Lamp("street_lamp", _WARM)),      # the seventh only fills: a spark there hung in the empty air
        marched=MappingProxyType({"street_lamp": (1.0, 0.95, 0.86), "far_lamp": (0.80, 0.94, 1.0), "side_lamp": (1.0, 0.56, 0.21),
                                  "signal_light": (0.62, 0.84, 1.0)}),
        together=(1, 3), window=1.85, pours=False, window_lamp=2),
})
#: A strike's rings have faded away after the first of these seconds, and the second for each of its size up to the third.
#: The runtime forgets a strike then, and the water fades it by the same rule: a busy song's drops all fit the record, and
#: none is cut off while it is seen.
STRIKE_LIFE = (0.55, 1.10, 1.5)
#: How many lamps each street has: the length of its text's ``LAMP`` and of what the record says of them.
LAMPS = 8
#: The road's record of the music: how many samples of what was heard it holds, and the seconds between two.
HEARD_SAMPLES, HEARD_STEP = 64, 0.036
#: The line the road's waves run in: how many times a second it is another one, and after how many it begins again.
WAVE_LINES, WAVE_ROUND = 1.7, 8192
#: The music's highest bands, each from one to the next (Hz): what lies above every voice.
FLARE_BANDS = (4000.0, 5200.0, 6800.0, 8900.0, 11600.0, 15000.0, 20000.0)
#: The setting's values, in the order they are offered.
NAMES = tuple(STREETS)


__all__ = ["FLARE_BANDS", "HEARD_SAMPLES", "HEARD_STEP", "LAMPS", "Lamp", "NAMES", "Row", "STREETS", "STRIKE_LIFE", "Street", "WAVE_LINES", "WAVE_ROUND"]
