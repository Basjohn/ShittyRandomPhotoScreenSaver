"""Close-ups of the Visualizer presets that are new since the last release: one WebP each, by the Capture Studio's path.

What is new is read from git: a curated preset whose file (whatever its number) the last version tag does not hold. Each
goes through ``visualizer_capture_core.capture_webp`` (the native core offscreen, recorded music, no window, no sound).
All have one size and no frame: a mode that draws a whole scene is the whole picture; any other stands on a wallpaper of
the operator's folders whose colours go with it (or all of them on one picture, or on plain grey) and is closed in on
until it fills the picture. A mode whose camera circles by itself can do so.

A film plays round and round: its end is faded into its beginning, a circling camera swings out and back, and what its
last picture differs from its first by is measured in the finished file beside its largest ordinary step. It shows the
preset's strongest seconds of the recording (``showcase_previews.strong_passage``) or those that were asked for.
Everything of one go lands in ``.artifacts/evidence/media/showcase_closeups/<date>_<label>/`` with a ready ``<img>``
line each; nothing is uploaded.

``PY tools/showcase_closeups.py list [--tag TAG]`` names what is new; ``make [--only MODE/PRESET ...] [--behind matching |
lab | grey | PICTURE] [--recording NAME] [--seconds N (default: each one's strongest)] [--orbit [DEGREES_PER_SECOND]] [--border] [--label NAME]`` makes
them, a failed one never costing the others.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Sequence

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths, showcase_core, showcase_match, showcase_previews, showcase_subjects  # noqa: E402
from tools import visualizer_capture_core as capture  # noqa: E402

#: As the operator's own close-ups: 960 wide, six seconds. Drawn at least twice as wide, so that every edge is smooth,
#: and wider still where only a part of the picture is kept.
SECONDS, FPS, WIDTH, DRAWN, DRAWN_ROUND = 6.0, 24, 960, 1920, 2560
#: How long the end fades into the beginning.
LOOP_MS = 700
#: A mode on a wallpaper reaches clearly over the picture's edge in its usual size: near, not cut off by accident.
CLOSE_IN = 1.12
#: Degrees a second. A mode's own speed is made for minutes of standing by: in six seconds nobody would see the camera move.
ORBIT = 15.0
BEHIND = ("matching", "lab", "grey")


def matching_wallpapers(library: showcase_core.Library, presets: Sequence[showcase_core.Preset],
                        subjects: showcase_subjects.Subjects | None = None) -> list[Path]:
    """For each preset the wallpaper whose colours agree with it best, none twice while there are others. The mode stands
    in the middle, so one whose face or figure (``showcase_subjects``) is there is left out, as is one nobody looked at."""
    subjects = showcase_subjects.Subjects() if subjects is None else subjects
    if not library.wallpapers:
        library.read_wallpapers()
    walls = [row for row in library.wallpapers.values() if row.shape_ok]
    if not walls:
        raise showcase_core.ShowcaseError("none of the wallpaper folders holds a picture to stand behind a close-up")
    walls = [row for row in walls if _middle_is_free(subjects.of(row.path))] or walls
    taken: list[Path] = []
    for preset in presets:
        ranked = walls if not preset.colours else sorted(
            walls, key=lambda wall: -showcase_match.agreement(wall.colours, preset.colours))
        path = next((Path(wall.path) for wall in ranked if Path(wall.path) not in taken), Path(ranked[0].path))
        taken.append(path)
    return taken


def _middle_is_free(boxes: Sequence[showcase_subjects.Box] | None) -> bool:
    return boxes is not None and not any(box.left < 0.8 and box.right > 0.2 and box.top < 0.9 and box.bottom > 0.1
                                         for box in boxes)


def behind_each(library: showcase_core.Library, presets: Sequence[showcase_core.Preset], behind: str) -> list[Path | None]:
    if behind == "matching":
        beside = [preset for preset in presets if not preset.scene]
        found = dict(zip(map(id, beside), matching_wallpapers(library, beside) if beside else ()))
        return [found.get(id(preset)) for preset in presets]
    if behind == "grey":
        return [None] * len(presets)
    picture = capture.DEFAULT_WALLPAPER if behind == "lab" else Path(behind)
    if not picture.is_file():
        raise showcase_core.ShowcaseError(f"the picture behind the close-ups is not there: {picture}")
    return [picture] * len(presets)


def orbiting_modes() -> set[str]:
    from core.settings.visualizer_mode_registry import iter_visualizer_mode_descriptors

    return {descriptor.mode_id for descriptor in iter_visualizer_mode_descriptors() if descriptor.view_auto_rotate_settings}


def toward_the_light(preset: showcase_core.Preset) -> int:
    """To which side the camera swings (1 or -1): a sun beside the middle comes into it instead of leaving the picture."""
    if preset.picture is None:
        return 1
    with Image.open(preset.picture) as picture:
        light = (np.asarray(picture.convert("L"), dtype=np.float64) ** 2).sum(axis=0)
    middle = (light * np.arange(len(light))).sum() / max(light.sum(), 1.0) / len(light)
    return -1 if middle < 0.5 else 1


def strongest(preset: showcase_core.Preset, recording: Path) -> float:
    """Where in ``recording`` this preset's best six seconds begin."""
    try:
        levels = showcase_previews.liveliness(preset.case, recording.stem)
    except (OSError, RuntimeError, ValueError) as exc:
        raise showcase_core.ShowcaseError(f"its strongest passage could not be measured: {exc}") from exc
    return showcase_previews.strong_passage(levels, SECONDS + LOOP_MS / 1000)


def make(presets: Sequence[showcase_core.Preset], wallpapers: Sequence[Path | None], folder: Path, *, recording: Path,
         seconds: float | None = None, orbit: float | None = None, border: bool = False,
         notify: Callable[[str], None] = print) -> tuple[list[Path], list[str]]:
    """The close-ups made and what failed, each told as it happens. They begin ``seconds`` into ``recording``, or each at
    its own strongest passage; ``orbit`` counts only where a mode has one."""
    made, failed, circling = [], [], orbiting_modes()
    for number, (preset, wallpaper) in enumerate(zip(presets, wallpapers), 1):
        whole = preset.scene
        wallpaper = None if whole else wallpaper
        turn = orbit if preset.mode in circling else None
        behind = "the whole picture" if whole else f"on {wallpaper.name if wallpaper else 'plain grey'}"
        try:
            if turn:                                         # 0 is the mode's own speed, to its own side
                turn *= toward_the_light(preset)
            begin = strongest(preset, recording) if seconds is None else seconds
            notify(f"{number}/{len(presets)} {preset.label} ({preset.mode}), {behind}, from {begin:g} s of {recording.stem}")
            options = capture.CaptureOptions(
                preset.mode, preset.variant, recording, start_seconds=begin, duration_seconds=SECONDS, fps=FPS,
                capture_width=DRAWN if whole else DRAWN_ROUND, output_width=WIDTH, max_bytes=showcase_core.WEBP_LIMIT,
                destination=folder, accept_reduced_fps=True, wallpaper=wallpaper, edge_to_edge=whole, loop_ms=LOOP_MS,
                close_in=None if whole else CLOSE_IN, orbit=turn)
            result = capture.capture_webp(options, notify=lambda _line: None)
            picture = Path(result["output_path"])
            if border:
                picture = _bordered(picture)
        except (capture.CaptureError, showcase_core.ShowcaseError) as exc:
            failed.append(f"{preset.mode}/{preset.variant}: {exc}")
            notify(f"FAILED {failed[-1]}")
            continue
        made.append(picture)
        notify(f"{picture} ({picture.stat().st_size:,} bytes)")
        if "loop_jump" in result:
            closed = result["loop_jump"] <= result["largest_step"]
            notify(f"the loop {'closes' if closed else 'JUMPS'}: last to first {result['loop_jump']:g}, "
                   f"steps {result['usual_step']:g} on average and {result['largest_step']:g} at most")
        notify(showcase_core.image_line(picture, preset.label))
    return made, failed


def _bordered(picture: Path) -> Path:
    """The same close-up inside the SRPSS border, in its place."""
    from tools import srpss_border_core as border_core

    settings = border_core.Settings(min_scale_percent=25, max_bytes=showcase_core.WEBP_LIMIT, make_zip=False)
    try:
        report = border_core.process_asset(picture, picture.parent, settings)
    except border_core.AssetError as exc:
        raise showcase_core.ShowcaseError(str(exc)) from exc
    picture.unlink()
    return Path(report["output_path"])


def _choose(library: showcase_core.Library, only: Sequence[str] | None, tag: str | None) -> list[showcase_core.Preset]:
    if not only:
        return showcase_core.new_presets(library, tag)
    unknown = [name for name in only if tuple(name.split("/", 1)) not in library.presets]
    if unknown:
        raise showcase_core.ShowcaseError(f"no such preset: {', '.join(unknown)}")
    return [library.presets[tuple(name.split("/", 1))] for name in only]


def _with_pictures(library: showcase_core.Library, presets: list[showcase_core.Preset]) -> list[showcase_core.Preset]:
    """A preset's own picture says whether it is a whole scene and what its colours are: one that has none yet gets it."""
    without = [preset for preset in presets if preset.picture is None and preset.case is not None]
    if not without:
        return presets
    showcase_previews.draw([preset.case for preset in without], notify=library.notify)
    library.presets = library._read_presets()
    return [library.presets[preset.mode, preset.variant] for preset in presets]


def main(argv=None) -> int:
    showcase_core.speak_plainly()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("list", "make"))
    parser.add_argument("--tag", help="the release to compare with (default: the newest version tag)")
    parser.add_argument("--only", nargs="*", metavar="MODE/PRESET", help="these presets, new or not")
    parser.add_argument("--behind", default="matching", help=f"{' | '.join(BEHIND)} | a picture's path")
    parser.add_argument("--orbit", type=float, nargs="?", const=ORBIT, metavar="DEGREES_PER_SECOND",
                        help="the camera swings out and back where a mode can (default speed: %(const)g; 0: the mode's own)")
    parser.add_argument("--border", action="store_true")
    parser.add_argument("--recording", default="", help="a recording's name (default: the showcase's own)")
    parser.add_argument("--seconds", type=float, help="where in it they begin (default: each at its strongest passage)")
    parser.add_argument("--label", default="closeups")
    args = parser.parse_args(argv)
    library = showcase_core.Library(notify=lambda text: print(text, file=sys.stderr))
    try:
        presets = _choose(library, args.only, args.tag)
        if args.action == "list":
            print(json.dumps([f"{preset.mode}/{preset.variant}" for preset in presets], indent=1))
            return 0
        try:
            recording = showcase_previews.recording_path(args.recording)
        except ValueError as exc:
            raise showcase_core.ShowcaseError(str(exc)) from exc
        if args.seconds is not None and args.seconds + SECONDS + LOOP_MS / 1000 > showcase_previews.recording_seconds(recording):
            raise showcase_core.ShowcaseError(f"{recording.stem} has no {SECONDS:g} seconds from {args.seconds:g} s on")
        presets = _with_pictures(library, presets)
        folder = showcase_core.new_folder("showcase_closeups", artifact_paths.slug(args.label))
        made, failed = make(presets, behind_each(library, presets, args.behind), folder, recording=recording,
                            seconds=args.seconds, orbit=args.orbit, border=args.border)
    except (showcase_core.ShowcaseError, capture.CaptureError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    print(f"{len(made)} of {len(presets)} close-ups: {folder}")
    return 3 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
