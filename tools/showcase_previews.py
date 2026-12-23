"""One small picture of every Visualizer preset, for the showcase's choosing page and its colour matching.

A preset's settings do not say how it looks (a scene, a material or a gradient decides), so its colours are measured on a
picture of it: one frame of recorded music through ``tools/release_media.py``'s own offscreen capture. A picture is made
once and kept under ``.artifacts/scratch/showcase_cache/previews`` until the preset file changes; wiping that folder only
costs the time to draw it again.

``PY tools/showcase_previews.py [--clip RECORDING] [--start SECONDS] [--only MODE ...]`` draws what is missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths  # noqa: E402

SIZE = (640, 360)
#: Late enough that a scene has filled and a history is primed.
START_S = 14.0
INDEX = "previews.json"


def cache_folder() -> Path:
    return artifact_paths.scratch_root("showcase_cache") / "previews"


def preset_digest(preset_file: str | Path) -> str:
    return hashlib.sha256(Path(preset_file).read_bytes()).hexdigest()[:16]


def visualizer_cases() -> list:
    """Every curated preset, as the release media catalogue lists them."""
    from tools import release_media

    return [case for case in release_media.catalogue() if case.kind == "visualizer"]


def preview_path(case) -> Path:
    return cache_folder() / f"{case.identity}__{case.variant}__{preset_digest(case.preset_file)}.png"


def missing(cases) -> list:
    return [case for case in cases if not preview_path(case).is_file()]


def draw(cases, *, clip_path: Path, start_s: float = START_S, notify=print) -> list[str]:
    """Draw each case's picture; returns what could not be drawn (the page then shows that preset without one)."""
    from PIL import Image

    from tools import release_media

    clip = release_media.load_recording(clip_path, start_seconds=start_s, duration_seconds=2.5)
    folder = cache_folder()
    folder.mkdir(parents=True, exist_ok=True)
    failed = []
    with artifact_paths.scratch("showcase_previews") as work:
        for number, case in enumerate(cases, 1):
            began = time.monotonic()
            try:
                frames = release_media.capture_frames(case, work / f"{number:03d}", size=SIZE, fps=1, duration_ms=2000,
                                                      clip=clip, start_seconds=start_s)
                with Image.open(frames[-1]) as image:
                    image.convert("RGB").save(preview_path(case))
            except Exception as exc:                          # one preset's failure never costs the others
                failed.append(f"{case.key}: {exc!r}")
                notify(f"FAILED {failed[-1]}")
                continue
            notify(f"{number}/{len(cases)} {case.key} {time.monotonic() - began:.1f} s")
    return failed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clip", type=Path, help="a recording under logs/visualizer_recordings (default: the first)")
    parser.add_argument("--start", type=float, default=START_S)
    parser.add_argument("--only", nargs="*", default=None, metavar="MODE")
    args = parser.parse_args(argv)
    from tools.visualizer_replay.record import OUTPUT

    clip = args.clip or next(iter(sorted(OUTPUT.glob("*.jsonl"))), None)
    if clip is None:
        print(f"no recording under {OUTPUT}: python tools/worktree_prepare.py brings them into a worktree")
        return 2
    cases = [case for case in visualizer_cases() if args.only is None or case.identity in args.only]
    todo = missing(cases)
    failed = draw(todo, clip_path=clip.resolve(), start_s=args.start)
    print(json.dumps({"presets": len(cases), "drawn": len(todo) - len(failed), "failed": failed}, indent=1))
    return 3 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
