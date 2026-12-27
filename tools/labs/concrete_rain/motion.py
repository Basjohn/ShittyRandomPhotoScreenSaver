"""Concrete Rain in motion: a preset over a recorded song, frame after frame, through the product's own native route,
offscreen. This is what the mode is judged on (``Docs/Tasks/Design/Concrete_Rain.md`` 6g); a still hides what moves.

  python tools/labs/concrete_rain/motion.py film --preset 1 verse=human_heavy1:30:3 comes_in=thisisstan:0:3:2 rests=idle:8:3
  python tools/labs/concrete_rain/motion.py sheet --name verse --crop 300,600,480,270 --every 2 --count 18 --out <evidence>.png
  python tools/labs/concrete_rain/motion.py light --preset 1 --songs human_heavy1 thisisstan --out <evidence folder>
  python tools/labs/concrete_rain/motion.py film --rate 90 --moves '{"turn": [[0.2, 0], [0.7, 1.2]]}' --finished 40 80 turned=idle:9:3

``film`` keeps every frame in this lab's scratch on the scratch drive (6 MB a frame at 1080p) with what the runtime said at
each. With ``--moves`` the view (or ``card``, the share of the picture's width and height the card fills) follows
those points in time, each [seconds from the film's first frame, value], and every frame is one record, as in the app: the
street is waited for before the first frame only (``--fresh``: not even then). ``--finished`` draws those frames once more
with their street whole and says how light each frame was against that. ``sheet`` cuts runs of neighbouring frames out of a film, and how each differs from the one before; ``light`` keeps no
frame, only how bright each ninth of the picture is over whole songs, idle and pause, and draws that over idle's own.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Any
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
from songs import OWNER, SONGS, heard, play  # noqa: E402

MODE = "concrete_rain"
#: Each of the 256 values of a picture as light.
LINEAR = np.where(np.arange(256) / 255.0 <= 0.04045, np.arange(256) / 255.0 / 12.92, ((np.arange(256) / 255.0 + 0.055) / 1.055) ** 2.4).astype(np.float32)


def parameters_of(preset: int, changes: dict[str, Any] | None = None) -> dict[str, Any]:
    """Preset ``preset`` (from 1) as the renderer gets it."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    got = resolve_visualizer_activation_payload({"mode": MODE, f"preset_{MODE}": preset - 1}, mode=MODE)
    read = {key: value for key, value in got.resolved_config.items() if key.startswith(MODE + "_")}
    return {**read, "scene3d_detail": "High", **{f"{MODE}_{key}": value for key, value in (changes or {}).items()}}


class Camera:
    """The product's route in a hidden host: a snapshot of the runtime in, the picture out. The street is marched once."""

    def __init__(self, parameters: dict[str, Any], size: tuple[int, int], fills: bool = True) -> None:
        from widgets.spotify_visualizer.presentation_geometry import CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE as card
        from rendering.quick.visualizer import native_capture
        from rendering.quick.visualizer.native_route import NativeVisualizerRoute
        from tools import _native_snapshot_capture as native
        from widgets.spotify_visualizer.render_state import freeze_render_fields

        native_capture.CAPTURE_SECONDS = 240.0
        self.size, self._native, self._fields, self._serial = size, native, freeze_render_fields(parameters), 0
        self._extent = (card[1] * size[0] / size[1], card[1]) if fills else None      # a card of the frame's shape, or the baseline card in it
        self._capture = native.open_capture(*size)
        self._route = NativeVisualizerRoute      # its class: the capture makes the route itself with its first picture

    def take(self, snapshot: Any, moved: dict[str, float] | None = None, whole: bool = True) -> np.ndarray:
        """The picture of ``snapshot``, with the street whole or as far as this one record brings it. ``moved``: settings that
        are other than the camera's own now, and ``card``."""
        from ui.studio.native_viewport import studio_presentation, studio_snapshot
        from widgets.spotify_visualizer.render_state import ConcreteRainFrame, freeze_render_fields

        self._serial += 1
        moved = dict(moved or {})
        share = moved.pop("card", 1.0)
        size = tuple(int(round(v * share)) for v in self.size)
        extent = None if self._extent is None else (self._extent[1] * size[0] / size[1], self._extent[1])
        fields = freeze_render_fields({**self._fields, **{f"{MODE}_{key}": value for key, value in moved.items()}}) if moved else self._fields
        frame = ConcreteRainFrame(parameters=fields, **{name: getattr(snapshot, name) for name in snapshot.__slots__})
        shown = studio_snapshot(frame, studio_presentation(MODE, tuple(map(float, size)), extent, (), dpr=1.0), self._serial)
        with nullcontext() if whole else patch.object(self._route, "records_short", 0):
            got = np.asarray(self._native.draw(self._capture, shown, size))[..., :3]
        if size == self.size:
            return got
        picture = np.zeros((self.size[1], self.size[0], 3), np.uint8)
        picture[:size[1], :size[0]] = got
        return picture

    def close(self) -> None:
        self._capture.close()


def ninths(picture: np.ndarray) -> np.ndarray:
    """The mean light of each ninth of the picture, three rows of three, then the whole's."""
    light = LINEAR[picture] @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    height, width = light.shape
    parts = light[:height // 3 * 3, :width // 3 * 3].reshape(3, height // 3, 3, width // 3).mean(axis=(1, 3))
    return np.append(parts.ravel(), light.mean())


def films() -> Path:
    from tools import artifact_paths

    return artifact_paths.scratch_root(OWNER) / "films"


def told(snapshot: Any) -> dict[str, Any]:
    """The runtime's snapshot as plain numbers."""
    return {name: getattr(snapshot, name) for name in snapshot.__slots__}


def moved_at(moves: dict[str, list], seconds: float) -> dict[str, float]:
    """Each moved setting's value ``seconds`` after the first frame, straight from point to point."""
    return {key: float(np.interp(seconds, [at for at, _v in points], [v for _at, v in points])) for key, points in moves.items()}


def size_of(text: str) -> tuple[int, int]:
    width, height = text.split("x")
    return int(width), int(height)


def film(args: argparse.Namespace) -> int:
    """Each take is name=song:start:seconds[:idle[:begins]]; idle seconds stand before a song that starts at 0, or with
    ``begins`` before the second it starts at."""
    parameters, size = parameters_of(args.preset, json.loads(args.set)), size_of(args.size)
    camera, moves = Camera(parameters, size), json.loads(args.moves)
    try:
        for take in args.takes:
            name, _is, what = take.partition("=")
            which, start, seconds, *before = what.split(":")
            start, seconds, idle = float(start), float(seconds), float(before[0]) if before else 0.0
            song = None if which == "idle" else heard(which)
            shot = [(at, one) for at, one in (play(None, parameters["concrete_rain_street"], rate=args.rate, idle=start + seconds) if song is None else
                                              play(song, parameters["concrete_rain_street"], start=start if before[1:] else 0.0,
                                                   seconds=seconds if before[1:] else start + seconds, rate=args.rate, idle=idle))]
            shot, began, folder = shot[-int(round((seconds + idle) * args.rate)):], time.monotonic(), films() / name
            folder.mkdir(parents=True, exist_ok=True)
            kept = np.lib.format.open_memmap(folder / "frames.npy", "w+", np.uint8, (len(shot), size[1], size[0], 3))
            for n, (_at, snapshot) in enumerate(shot):
                kept[n] = camera.take(snapshot, moved_at(moves, n / args.rate), not moves or (n == 0 and not args.fresh))
            kept.flush()
            if moves:
                lights = [ninths(one) for one in kept]
                np.save(folder / "light.npy", np.array(lights))
                for n in args.finished:
                    whole = camera.take(shot[n][1], moved_at(moves, n / args.rate))
                    np.save(folder / f"finished_{n}.npy", whole)
                    ratio = lights[n] / np.maximum(ninths(whole), 1e-5)
                    print(f"{name}: frame {n}, {n / args.rate:.2f} s: {ratio[9]:.2f} of the finished picture's light, its darkest ninth {ratio[:9].min():.2f}", flush=True)
            del kept
            (folder / "told.json").write_text(json.dumps({"preset": args.preset, "moves": moves, "song": which, "rate": args.rate, "size": size,
                                                          "at": [at for at, _one in shot], "told": [told(one) for _at, one in shot]}), encoding="utf-8")
            print(f"{name}: {len(shot)} frames in {time.monotonic() - began:.0f} s", flush=True)
    finally:
        camera.close()
    return 0


def opened(name: str) -> tuple[np.ndarray, dict[str, Any]]:
    folder = films() / name
    return np.load(folder / "frames.npy", mmap_mode="r"), json.loads((folder / "told.json").read_text(encoding="utf-8"))


def tiled(tiles: list[np.ndarray], columns: int, labels: list[str]) -> Any:
    from PIL import Image, ImageDraw

    height, width = tiles[0].shape[:2]
    rows = -(-len(tiles) // columns)
    sheet = Image.new("RGB", (columns * (width + 4) - 4, rows * (height + 18) - 2), (60, 60, 60))
    draw = ImageDraw.Draw(sheet)
    for n, (tile, label) in enumerate(zip(tiles, labels)):
        at = (n % columns * (width + 4), n // columns * (height + 18))
        draw.text((at[0] + 3, at[1] + 2), label, fill=(255, 255, 255))
        sheet.paste(Image.fromarray(tile), (at[0], at[1] + 15))
    return sheet


def sheet(args: argparse.Namespace) -> int:
    frames, meta = opened(args.name)
    left, top, width, height = (int(v) for v in args.crop.split(",")) if args.crop else (0, 0, frames.shape[2], frames.shape[1])
    first = args.first if args.at is None else int(np.argmin(np.abs(np.array(meta["at"]) - args.at)))
    numbers = [first + n * args.every for n in range(args.count) if first + n * args.every < len(frames)]
    cut = [np.asarray(frames[n, top:top + height, left:left + width]) for n in numbers]
    if args.differs:      # what changed since the frame before in the run, grey: none; brighter or darker as the light went
        cut = [np.clip(128 + args.differs * (now.astype(np.int16) - was.astype(np.int16)), 0, 255).astype(np.uint8)
               for was, now in zip([cut[0], *cut], cut)]
    if args.shrink > 1:
        s = args.shrink
        cut = [one[:one.shape[0] // s * s, :one.shape[1] // s * s].reshape(one.shape[0] // s, s, one.shape[1] // s, s, 3).mean(axis=(1, 3)).astype(np.uint8) for one in cut]
    if args.grow > 1:
        cut = [one.repeat(args.grow, 0).repeat(args.grow, 1) for one in cut]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tiled(cut, args.columns, [f"{n}  {meta['at'][n]:.3f} s" for n in numbers]).save(out)
    print(out)
    return 0


def light(args: argparse.Namespace) -> int:
    """Every song, idle and a pause: each ninth's light, kept as numbers and drawn over idle's level."""
    out, size = Path(args.out), size_of(args.size)
    out.mkdir(parents=True, exist_ok=True)
    parameters = parameters_of(args.preset, json.loads(args.set))
    street, camera = parameters["concrete_rain_street"], Camera(parameters, size)
    try:
        rests = np.array([ninths(camera.take(one)) for _at, one in play(None, street, rate=args.rate, idle=args.idle)])
        rests = rests[len(rests) // 4:]      # the first moments of a runtime are not idle's middle
        np.save(out / f"preset{args.preset}_idle.npy", rests)
        print(f"idle: whole {rests[:, 9].mean():.5f}, lowest {rests[:, 9].min() / rests[:, 9].mean():.3f} of it", flush=True)
        for name in args.songs:
            began, song = time.monotonic(), heard(name)
            seconds = args.seconds or song.seconds
            when, rows = [], []
            for at, one in play(song, street, start=args.start, seconds=seconds, rate=args.rate, idle=2.0,
                                pauses=((args.start + 0.6 * min(seconds, song.seconds), args.pause),) if args.pause else ()):
                when.append(at)
                rows.append(ninths(camera.take(one)))
            rows = np.array(rows)
            np.savez(out / f"preset{args.preset}_{name}.npz", at=when, light=rows)
            ratio = rows / rests.mean(axis=0)
            print(f"{name}: whole {ratio[:, 9].min():.3f} .. {np.median(ratio[:, 9]):.3f} .. {ratio[:, 9].max():.3f} of idle; lowest ninth "
                  f"{ratio[:, :9].min():.3f}; {time.monotonic() - began:.0f} s", flush=True)
    finally:
        camera.close()
    return 0


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    doing = ask.add_subparsers(dest="doing", required=True)
    one = doing.add_parser("film")
    one.add_argument("takes", nargs="+", help=f"name=song:start:seconds[:idle before it[:begins]]; songs: idle, {', '.join(SONGS)}")
    two = doing.add_parser("sheet")
    two.add_argument("--name", required=True)
    two.add_argument("--crop", default="", help="x,y,w,h")
    two.add_argument("--first", type=int, default=0)
    two.add_argument("--at", type=float, help="the first frame by its second instead")
    two.add_argument("--every", type=int, default=1)
    two.add_argument("--count", type=int, default=18)
    two.add_argument("--columns", type=int, default=6)
    two.add_argument("--grow", type=int, default=1)
    two.add_argument("--shrink", type=int, default=1)
    two.add_argument("--differs", type=float, default=0.0, help="show the difference to the frame before, this many times")
    two.add_argument("--out", required=True)
    three = doing.add_parser("light")
    three.add_argument("--songs", nargs="+", default=list(SONGS))
    three.add_argument("--start", type=float, default=0.0)
    three.add_argument("--seconds", type=float, default=0.0, help="of each song (0: all of it)")
    three.add_argument("--idle", type=float, default=20.0)
    three.add_argument("--pause", type=float, default=0.0, help="a pause of so many seconds at three fifths of each song")
    three.add_argument("--out", required=True)
    one.add_argument("--moves", default="{}", help='the view over time, as JSON without the mode\'s prefix: {"turn": [[0, 0], [1, 1.2]], "card": [[0, 1], [1, 0.6]]}')
    one.add_argument("--finished", type=int, nargs="*", default=[], help="with --moves: frames drawn once more with their street whole")
    one.add_argument("--fresh", action="store_true", help="with --moves: the first frame's street is not waited for either")
    for some in (one, three):
        some.add_argument("--preset", type=int, default=1)
        some.add_argument("--size", default="1920x1080")
        some.add_argument("--rate", type=float, default=60.0)
        some.add_argument("--set", default="{}", help='settings changed, as JSON without the mode\'s prefix: {"haze": 0}')
    args = ask.parse_args()
    return {"film": film, "sheet": sheet, "light": light}[args.doing](args)


if __name__ == "__main__":
    raise SystemExit(main())
