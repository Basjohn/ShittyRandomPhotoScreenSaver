"""Pictures of the Visualizer presets at a moment of a recording, for the showcase's choosing page and its colour matching.

A preset's settings do not say how it looks (a scene, a material or a gradient decides), so its colours are measured on a
picture of it: one frame of recorded music through ``tools/release_media.py``'s own offscreen capture, ``SECONDS`` into
``DEFAULT_RECORDING``. "Try another moment" on the page draws the seconds round a slide's own the same way (``moments``).
A picture is made once and kept under ``.artifacts/scratch/showcase_cache/previews`` until the preset file or its mode's
shaders change; wiping that folder only costs the time to draw it again.

``PY tools/showcase_previews.py [--only MODE ...]`` draws what is missing;
``PY tools/showcase_previews.py --moments MODE/PRESET [--recording NAME] [--seconds N]`` draws one preset's moments;
``--at N ...`` draws exactly those seconds.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, NamedTuple, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import artifact_paths  # noqa: E402

SHADERS = ROOT / "widgets" / "spotify_visualizer" / "shaders"
SIZE = (640, 360)
#: What stands behind a picture (``release_media.VISUALIZER_BACKGROUND``).
GROUND = (28, 28, 30)
#: The moment every slide starts with: late enough that a scene has filled and a history is primed.
SECONDS = 20.0
DEFAULT_RECORDING = "anything_mixed2"
#: The music of a moment begins at least this long before it, on a mark every ``MARK_S`` seconds of the recording.
RUN_IN_S, MARK_S = 14.0, 10.0
#: A preset's whole way through a recording is looked at this often, this small.
LOOK_S, LOOK_SIZE = 0.25, (320, 180)
#: Before this second no film begins: a history is still being filled.
LOOK_FROM_S = 4.0
#: Drawn shapes less wide than this for their height are figures, not bars or lines.
FIGURE = 1.5
#: A moment is blown out when more than this share of it is nearly white, empty when it is this much duller than the others.
BLOWN, BLOWN_SHARE, EMPTY = 235.0, 0.18, 0.5
#: It is covered when one thing that the other moments have not (this far off their colours, of 255) reaches over more than
#: this share of the picture both ways: the bubble that spoilt a slide reached 0.47, nothing in 100 good moments over 0.35
#: that was not also there at the others.
STRANGE, COVERS = 24.0, 0.4
#: The moments offered round a slide's own.
STEPS = (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0)


def music_start(seconds: float) -> float:
    """Where in its recording the music of that moment begins, for a slide and for the pictures of its moments alike:
    a ribbon has travelled since the music began, so another beginning shows its light in another place."""
    return max(0.0, (seconds - RUN_IN_S) // MARK_S * MARK_S)


def cache_folder() -> Path:
    return artifact_paths.scratch_root("showcase_cache") / "previews"


# -- recordings --------------------------------------------------------------------------------------------------------

def recordings() -> dict[str, Path]:
    """The operator's recordings by name (``release_media.load_recording`` accepts exactly these)."""
    from tools.visualizer_replay.record import OUTPUT

    return {path.stem: path.resolve() for path in sorted(OUTPUT.glob("*.jsonl"))
            if not re.search(r"_(noevents|v\d+)$", path.stem)}


def recording_path(name: str = "") -> Path:
    """The recording called ``name``, the default one for ""; a ``ValueError`` names those there are."""
    found = recordings()
    if not found:
        raise ValueError("no recording under logs/visualizer_recordings (in a worktree: python tools/worktree_prepare.py)")
    if name and name not in found:
        raise ValueError(f"no recording {name}; there are {', '.join(found)}")
    return found[name or (DEFAULT_RECORDING if DEFAULT_RECORDING in found else next(iter(found)))]


@lru_cache(maxsize=64)
def recording_seconds(path: Path) -> float:
    """How long a recording plays, from its first and last line."""
    with Path(path).open("rb") as stream:
        first = json.loads(stream.readline())["timestamp_us"]
        stream.seek(0, 2)
        size, reach = stream.tell(), 1 << 18
        while True:
            stream.seek(max(0, size - reach))
            lines = [line for line in stream.read().splitlines() if line.strip()]
            if len(lines) > 1 or reach >= size:
                return (json.loads(lines[-1])["timestamp_us"] - first) / 1e6
            reach *= 4


def strong_passage(levels: Sequence[float], length: float, *, lead: float = LOOK_FROM_S) -> float:
    """Where the ``length`` seconds begin that suit a film played round and round: lively all the way, and as lively at the
    end as at the beginning. ``levels``: 0 to 1 every ``LOOK_S`` seconds; those of the first ``lead`` do not count."""
    from statistics import fmean

    whole, before, edge = (round(seconds / LOOK_S) for seconds in (length, lead, 1.5))
    best = (-9.0, 0.0)
    for start in range(before, len(levels) - whole + 1):
        inside = levels[start:start + whole]
        weakest = min(fmean(inside[at:at + edge]) for at in range(len(inside) - edge + 1))
        falls = max(0.0, fmean(inside[:edge]) - fmean(inside[-edge:]))
        best = max(best, (fmean(inside) + weakest - 2.0 * falls, -start * LOOK_S))
    return -best[1]


def moments_round(seconds: float, length: float) -> list[float]:
    """``seconds`` and the moments round it that the recording has; near an end the row moves inwards."""
    low, high = 1.0, max(1.0, length - 1.5)
    middle = min(max(seconds, low - STEPS[0]), max(low, high - STEPS[-1]))
    found = {round(min(max(middle + step, low), high), 1) for step in STEPS} | {round(min(max(seconds, low), high), 1)}
    return sorted(found)


# -- pictures ----------------------------------------------------------------------------------------------------------

@lru_cache(maxsize=1024)
def _digest(preset_file: str, _stamp: int, mode: str) -> str:
    return hashlib.sha256(Path(preset_file).read_bytes() + _shaders(mode).encode()).hexdigest()[:16]


@lru_cache(maxsize=None)
def _shaders(mode: str) -> str:
    """What the mode's own shaders say: a preset looks different when they change, and its file does not tell."""
    names = {mode, mode.split("_")[0]}
    made = hashlib.sha256()
    for path in sorted(path for path in SHADERS.rglob("*") if path.is_file()):
        if path.relative_to(SHADERS).parts[0].startswith(tuple(names)):
            made.update(path.name.encode() + path.read_bytes())
    return made.hexdigest()


def visualizer_cases() -> list:
    """Every curated preset, as the release media catalogue lists them."""
    from tools import release_media

    return [case for case in release_media.catalogue() if case.kind == "visualizer"]


class World(NamedTuple):
    """What a saved card shows of a mode: its extent, how many quarters it turns the mode by, and how wide it stands on
    the display. A picture is drawn at that size and then made small: a glow is so many pixels wide in any card."""

    width: float
    height: float
    turns: int
    drawn: int

    def __str__(self) -> str:
        return f"{self.width:.0f}x{self.height:.0f}@{self.turns}-{self.drawn}"

    @classmethod
    def parse(cls, text: str) -> World:
        width, height, turns, drawn = re.split("[x@-]", text)
        return cls(float(width), float(height), int(turns), int(drawn))

    def size(self) -> tuple[int, int]:
        """The card on the display, in whole even pixels."""
        return round(self.drawn / 2) * 2, round(self.drawn * self.height / self.width / 2) * 2


def picture_size(size: tuple[int, int]) -> tuple[int, int]:
    """That shape with about as many pixels as ``SIZE``."""
    small = min(1.0, (SIZE[0] * SIZE[1] / (size[0] * size[1])) ** 0.5)
    return max(1, round(size[0] * small)), max(1, round(size[1] * small))


def picture_path(case, recording: str = "", seconds: float = SECONDS, world: World | None = None) -> Path:
    """Where the picture of ``case`` at that moment is or will be; a card of another extent shows another picture."""
    digest = _digest(str(case.preset_file), Path(case.preset_file).stat().st_mtime_ns, case.identity)
    return cache_folder() / (f"{case.identity}__{case.variant}__{digest}__{recording or DEFAULT_RECORDING}"
                             f"__{seconds:.1f}{'' if world is None else f'__{world}'}.png")


def stands_free(mode: str) -> bool:
    """Whether a mode stands on the wallpaper itself, without a card behind it (Sphere, Extruded Spectrum)."""
    from core.settings.visualizer_mode_registry import VisualizerShellPolicy, get_visualizer_presentation_policy

    return get_visualizer_presentation_policy(mode).shell_policy is VisualizerShellPolicy.FRAMELESS


def cut_path(picture: Path) -> Path:
    """Beside the picture of a mode that stands free: the same without anything behind it, to be laid on a wallpaper."""
    return Path(picture).with_suffix(".cut.png")


def is_drawn(case, picture: Path) -> bool:
    """Whether a slide's picture is there, and for a mode that stands free the one without a ground as well."""
    return picture.is_file() and (not stands_free(case.identity) or cut_path(picture).is_file())


def _save(image, path: Path) -> None:
    """Whole or not at all: whoever draws may be stopped at any time."""
    part = path.with_suffix(f".{os.getpid()}.part")
    image.save(part, format="PNG")
    os.replace(part, path)


def cut_out(black, white, size: tuple[int, int]):
    """What is drawn alike over black and over white, by itself: its colours and how much it hides, made ``size``."""
    import numpy as np
    from PIL import Image

    dark, light = (np.asarray(image.convert("RGB"), dtype=np.float32) for image in (black, white))
    hides = np.clip(np.maximum(255.0 - (light - dark).mean(axis=2), dark.max(axis=2)), 0.0, 255.0)
    layers = [np.asarray(Image.fromarray(layer).resize(size, Image.Resampling.BOX))
              for layer in (*(dark[..., number] for number in range(3)), hides)]
    colours = np.stack(layers[:3], axis=2) * 255.0 / np.maximum(layers[3], 1.0)[..., None]
    return Image.fromarray(np.dstack((colours, layers[3])).clip(0, 255).round().astype(np.uint8), "RGBA")


def missing(cases) -> list:
    return [case for case in cases if not picture_path(case).is_file()]


def liveliness(case, recording: str = "") -> list[float]:
    """How full and how lively ``case`` is all through a recording, 0 to 1 every ``LOOK_S`` seconds; drawn once, small."""
    import numpy as np
    from PIL import Image

    from tools import release_media

    path = recording_path(recording)
    kept = picture_path(case, path.stem).with_suffix(".lively.json")
    if kept.is_file():
        return json.loads(kept.read_text(encoding="utf-8"))
    seconds = int((recording_seconds(path) - LOOK_FROM_S - 0.5) / LOOK_S) * LOOK_S
    clip = release_media.load_recording(path, start_seconds=LOOK_FROM_S, duration_seconds=seconds)
    with artifact_paths.scratch("showcase_previews") as work:
        frames = release_media.capture_frames(
            case, work / "look", size=LOOK_SIZE, fps=round(1 / LOOK_S), duration_ms=round(seconds * 1000), clip=clip,
            start_seconds=LOOK_FROM_S, world=release_media.whole_picture(LOOK_SIZE))
        shown = []
        for frame in frames:
            with Image.open(frame) as image:
                shown.append(np.asarray(image.convert("RGB"), dtype=np.float32))
    full = [float(pixels.std() + 0.25 * pixels.max(axis=2).mean()) for pixels in shown]
    moved = [float(np.abs(after - before).mean()) for before, after in zip(shown, shown[1:])]

    def spread(values):
        low, high = np.percentile(values, (5, 95))
        return np.clip((np.asarray(values) - low) / max(high - low, 1e-6), 0.0, 1.0)

    levels = (0.5 * spread(full) + 0.5 * spread([moved[0], *moved])).round(3).tolist()
    levels = [0.0] * round(LOOK_FROM_S / LOOK_S) + levels
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(levels), encoding="utf-8")
    return levels


def _captured(case, folder: Path, clip_path: Path, seconds: Sequence[float], world: World | None) -> None:
    """Draw ``case`` at every one of ``seconds``: those a whole number of seconds apart, with one beginning, in one capture."""
    from PIL import Image

    from tools import release_media

    left = sorted(seconds)
    while left:
        begin = music_start(left[0])
        run = [second for second in left
               if abs((second - left[0]) - round(second - left[0])) < 1e-6 and music_start(second) == begin]
        left = [second for second in left if second not in run]
        count = max(2, round(run[-1] - run[0]) + 1)
        clip = release_media.load_recording(clip_path, start_seconds=run[0], duration_seconds=count - 0.9)
        first = clip.frames[0].timestamp_us + begin * 1e6
        clip = replace(clip, frames=tuple(frame for frame in clip.frames if frame.timestamp_us >= first))
        size = SIZE if world is None else world.size()
        free = world is not None and stands_free(case.identity)
        grounds = [release_media.capture_frames(
            case, folder / f"{run[0]:.1f}_{number}", size=size, fps=1, duration_ms=count * 1000, clip=clip,
            start_seconds=run[0] - begin,
            world=None if world is None else (world.height * size[0] / size[1], world.height),
            quarter_turns=0 if world is None else world.turns, background=ground)
            for number, ground in enumerate(((0, 0, 0), (255, 255, 255)) if free else (GROUND,))]
        for second in run:
            path = picture_path(case, clip_path.stem, second, world)
            shown = [Image.open(frames[round(second - run[0])]) for frames in grounds]
            if free:
                cut = cut_out(*shown, picture_size(size))
                _save(cut, cut_path(path))
                small = Image.alpha_composite(Image.new("RGBA", cut.size, (*GROUND, 255)), cut).convert("RGB")
            else:
                small = shown[0].convert("RGB")
                if world is not None:
                    small = small.resize(picture_size(size), Image.Resampling.LANCZOS)
            for image in shown:
                image.close()
            _save(small, path)


def draw(cases, *, recording: str = "", seconds: Sequence[float] = (SECONDS,), world: World | None = None,
         notify=print) -> list[str]:
    """Draw each case at those moments; returns what could not be drawn (the page then shows that preset without one)."""
    clip_path = recording_path(recording)
    cache_folder().mkdir(parents=True, exist_ok=True)
    failed = []
    with artifact_paths.scratch("showcase_previews") as work:
        for number, case in enumerate(cases, 1):
            began = time.monotonic()
            try:
                _captured(case, work / f"{number:03d}", clip_path, seconds, world)
            except Exception as exc:                          # one preset's failure never costs the others
                failed.append(f"{case.key}: {exc!r}")
                notify(f"FAILED {failed[-1]}")
                continue
            notify(f"{number}/{len(cases)} {case.key} {time.monotonic() - began:.1f} s")
    return failed


def moments(case, recording: str, seconds: float, world: World | None = None) -> list[tuple[float, Path]]:
    """The moments round ``seconds`` with where their pictures are or will be."""
    path = recording_path(recording)
    return [(second, picture_path(case, path.stem, second, world))
            for second in moments_round(seconds, recording_seconds(path))]


#: How far from ``GROUND`` something counts as drawn.
DRAWN = 20


@lru_cache(maxsize=4096)
def _box(picture: str, _stamp: int) -> tuple[float, float, float]:
    """The shares of the picture that what is drawn spans across and down, and its width by its height."""
    import numpy as np
    from PIL import Image

    with Image.open(picture) as image:
        pixels = np.asarray(image.convert("RGB"), dtype=np.int16)
    drawn = np.abs(pixels - np.array(GROUND, dtype=np.int16)).max(axis=2) > DRAWN
    if drawn.sum() < 20:
        return 0.0, 0.0, 0.0

    def span(along) -> int:
        reached = np.cumsum(along) / along.sum()              # a few stray sparks at the rim are not the figure
        return int(np.searchsorted(reached, 0.99) - np.searchsorted(reached, 0.01)) + 1

    across, down = span(drawn.sum(axis=0)), span(drawn.sum(axis=1))
    return across / drawn.shape[1], down / drawn.shape[0], across / down


def figure_box(picture: Path) -> tuple[float, float]:
    """The shares of its card that the Visualizer spans, across and down."""
    return _box(str(picture), Path(picture).stat().st_mtime_ns)[:2]


def figure_shape(picture: Path) -> float:
    """The width by the height of a figure that stands alone in its card (a sphere, a Lissajous curve); 0 for bars, lines
    and scenes, which reach from edge to edge."""
    shape = _box(str(picture), Path(picture).stat().st_mtime_ns)[2]
    return shape if 0.0 < shape < FIGURE else 0.0


def fullness(picture: Path) -> float:
    """How much light and colour stands in a picture: the liveliest moment of a row is the fullest."""
    import numpy as np
    from PIL import Image

    with Image.open(picture) as image:
        pixels = np.asarray(image.convert("RGB").resize((160, 90)), dtype=np.float64)
    return float(pixels.std() + pixels.max(axis=2).mean() * 0.25)


def good_moment(pictures: Mapping[float, Path], usual: float) -> tuple[float, str, bool]:
    """The second a proposal takes, what was wrong with the usual one, and whether the one taken is good.

    The usual one unless it is blown out, empty or covered beside the others; then the nearest that is none of these.
    When all are, it stays the usual one."""
    usual = min(pictures, key=lambda second: abs(second - usual))
    wrong = faults(pictures)
    if not wrong[usual]:
        return usual, "", True
    good = [second for second in pictures if not wrong[second]]
    if not good:
        return usual, "", False
    return min(good, key=lambda second: (abs(second - usual), second)), wrong[usual], True


def faults(pictures: Mapping[float, Path]) -> dict[float, str]:
    """What is wrong with each moment, "" for a good one."""
    import numpy as np
    from PIL import Image

    shown = {}
    for second, path in pictures.items():
        with Image.open(path) as image:
            shown[second] = np.asarray(image.convert("RGB").resize((160, 90), Image.Resampling.BOX), dtype=np.float32)
    reach = {second: _reach(pixels, [other for at, other in shown.items() if at != second]) for second, pixels in shown.items()}
    light = {second: float((pixels.min(axis=2) > BLOWN).mean()) for second, pixels in shown.items()}
    full = {second: float(pixels.std() + pixels.max(axis=2).mean() * 0.25) for second, pixels in shown.items()}
    usual_light, usual_full, usual_reach = (float(np.median(list(row.values()))) for row in (light, full, reach))
    return {second: "blown out" if light[second] > BLOWN_SHARE and light[second] > 1.6 * usual_light
            else "nearly empty" if full[second] < EMPTY * usual_full
            else "covered" if reach[second] > COVERS and reach[second] > 2.0 * usual_reach else "" for second in pictures}


def _reach(pixels, others: Sequence[Any]) -> float:
    """How far the largest thing in ``pixels`` that the ``others`` have not reaches, across and down, as a share of the
    picture: a bubble before the lens shows at one moment only, while a curve that moves is somewhere else at each."""
    import numpy as np

    if not others:
        return 0.0
    strange = np.abs(pixels - np.median(others, axis=0)).max(axis=2) > STRANGE
    rows, columns = strange.shape
    reach, left = 0.0, set(zip(*(axis.tolist() for axis in np.nonzero(strange))))
    while left:
        edge = [left.pop()]
        top, bottom, first, last = edge[0][0], edge[0][0], edge[0][1], edge[0][1]
        while edge:
            row, column = edge.pop()
            top, bottom, first, last = min(top, row), max(bottom, row), min(first, column), max(last, column)
            for near in ((row + down, column + across) for down in (-1, 0, 1) for across in (-1, 0, 1)):
                if near in left:
                    left.remove(near)
                    edge.append(near)
        reach = max(reach, min((bottom - top + 1) / rows, (last - first + 1) / columns))
    return reach


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="*", default=None, metavar="MODE")
    parser.add_argument("--moments", metavar="MODE/PRESET")
    parser.add_argument("--recording", default="", help="a recording's name (default: the showcase's own)")
    parser.add_argument("--seconds", type=float, default=SECONDS)
    parser.add_argument("--at", type=float, nargs="+", metavar="SECOND", help="moments: these and no others")
    parser.add_argument("--world", type=World.parse, metavar="WxH@TURNS-DRAWN", help="moments: the card they are drawn for")
    args = parser.parse_args(argv)
    try:
        if args.moments:
            case = next((case for case in visualizer_cases() if f"{case.identity}/{case.variant}" == args.moments), None)
            if case is None:
                raise ValueError(f"no preset {args.moments}")
            row = ([(second, picture_path(case, recording_path(args.recording).stem, second, args.world)) for second in args.at]
                   if args.at else moments(case, args.recording, args.seconds, args.world))
            todo = [second for second, path in row if not (path.is_file() if args.world is None else is_drawn(case, path))]
            failed = draw([case], recording=args.recording, seconds=todo, world=args.world) if todo else []
        else:
            cases = [case for case in visualizer_cases() if args.only is None or case.identity in args.only]
            todo = missing(cases)
            failed = draw(todo)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    for name in failed:
        print(f"could not be drawn: {name}")
    print(f"pictures drawn: {len(todo) - len(failed)} of {len(todo)}")
    return 3 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
