"""Freeze the one settings profile saver runs use: python tools/freeze_saver_profile.py

Saver runs (``tools/visualizer_live_check.py`` and every ``live_check_*`` driver, ``tools/d1_run.py``) run on one
frozen settings set, never the operator's profile (operator, 12 Dec: "The live checks should use frozen settings like
our reactivity proofs do but just one set"). The operator's profile, curated presets and canonical defaults are all
changed at will, so a figure taken on them moves with them (a Custom preset in the profile drew Waveform at 70 a second
where the same code drew 87). This tool writes ``tests/fixtures/saver_frozen_profile/`` (``SRPSS`` and
``SRPSS_Dashboard``, the v3 owner files) from the canonical defaults as the tree resolves them now, with the run
sources fixed: the Usu wallpaper folder only, no RSS feeds, no wallpaper pools. A run's Visualizer comes from the
reactivity proofs' frozen set (``tests/fixtures/visualizer_frozen_settings``), written by the run as the mode's Custom
snapshot (``visualizer_live_check._prepare_profile``). Run it only to deliberately move the fixture, and say why in the
commit.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUTPUT = ROOT / "tests" / "fixtures" / "saver_frozen_profile"
#: The run's only image source (the D1 runs' Usu wallpaper); a run refuses to start when it is missing.
WALLPAPER_FOLDER = "D:/Temp/Scratch/SRPSS/wallpaper_usu"
#: Settings the frozen set fixes beyond the canonical defaults: what a measurement run needs to be repeatable.
FIXED = (("sources.folders", [WALLPAPER_FOLDER]), ("sources.rss_feeds", []),
         ("sources.wallpaper_pools.enabled", False))
#: Application name -> its profile folder (the shared data root ``SRPSS`` and Dashboard's own).
APPLICATIONS = (("Screensaver", "SRPSS"), ("Dashboard", "SRPSS_Dashboard"))


def write_profile(destination: Path) -> list[Path]:
    """Write the frozen profile into ``destination`` (replaced) through the real ``SettingsManager``."""
    from core.settings import SettingsManager
    from tools.profile_copy import PROFILE_FILES

    with tempfile.TemporaryDirectory(prefix="srpss_frozen_profile_", dir=ROOT / ".artifacts") as scratch:
        base = Path(scratch)
        for application, _folder in APPLICATIONS:
            manager = SettingsManager(application=application, storage_base_dir=base)
            for key, value in FIXED:
                manager.set(key, value)
            if not manager.flush(timeout=10.0):
                raise RuntimeError(f"the {application} profile did not reach disk")
        if destination.exists():
            shutil.rmtree(destination)
        written = []
        for _application, folder in APPLICATIONS:
            (destination / folder).mkdir(parents=True)
            for name in PROFILE_FILES:
                source = base / folder / name
                if source.is_file():
                    shutil.copyfile(source, destination / folder / name)
                    written.append(destination / folder / name)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT, help="destination folder (default: the fixture)")
    args = parser.parse_args()
    for path in write_profile(args.output):
        print(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


if __name__ == "__main__":
    main()
