"""Concrete Rain's engine answers, per production tick, recorded through the production replay (out of process).

Concrete Rain's capture (``widgets.spotify_visualizer.concrete_rain_capture``) reads the beat engine every tick: the
body bands, the musical intensity and level, the analysis spectrum and the onsets after the runtime's serial. It uses the shared recorded engine answers
(``ui.studio.engine_answers``): this module is its worker (``python -m ui.studio.concrete_rain_recorded_inputs``, or the
frozen app's ``--studio-clip-worker`` path), run through the shared ``ClipLoadJob``.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Mapping

from ui.studio import engine_answers
from ui.studio.engine_answers import frame_digest, to_inputs  # noqa: F401  (re-exported)

MODE = "concrete_rain"
# The transport overview reads the musical level every tick, the mode's own step only while music plays.
CONCRETE_RAIN = engine_answers.EngineAnswerMode(MODE, conditional_reads=("get_musical_level",), production_lanes=True)


def extract(source: str | Path, settings: Mapping[str, Any], **options) -> dict:
    """``engine_answers.extract`` for Concrete Rain (``seconds``, ``features``, ``frames_out``)."""
    return engine_answers.extract(CONCRETE_RAIN, source, settings, **options)


def main(argv: list[str]) -> int:
    return engine_answers.worker_main(CONCRETE_RAIN, argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
