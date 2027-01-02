"""The player's canonical defaults, one for each key of ``table.py``, section by section. They are the operator's, as all
defaults are. What nobody has changed is not stored, so another number here reaches everyone who never touched it: in Sound
people hear that, and the release notes name it."""
from __future__ import annotations

from core.music_link.words import OURS

DEFAULTS = {
    "playback": {
        "player": OURS,
        "device": "",                           # wherever the system plays
        "volume": 5 / 6,                        # the slider's place; 10 dB below the file's own numbers
        "raw": False,
        "alone": False,
        "later": 0,
    },
    "sound": {
        "gain": "track",
        "preamp": 0.0,
        "join": "gapless",
        "crossfade_s": 4.0,
        "equalizer_on": False,
        "equalizer": {"sliders": [], "bands": [], "pregain": None},
        "speakers": {"kind": "", "places": {}, "crossover": 0.0, "boosted": False, "upmix": "off", "balance": 0.0,
                     "crossfeed": 0.0, "mono": False, "swapped": False},
        "night": False,
        "voice": False,
    },
}
