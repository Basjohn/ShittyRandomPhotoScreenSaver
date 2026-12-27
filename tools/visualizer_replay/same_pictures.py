"""Whether two trees draw the same pictures of a preset, piece by piece (Docs/Guides/Fast_Reactivity_Baselines.md 0.3).

    same_pictures.py draw OUT --mode MODE --preset N --passage FROM:TO:PICTURES .. [--set KEY=JSON ..] [--tree DIR]
    same_pictures.py compare BEFORE AFTER

``draw`` plays recorded music through the mode with no window and no sound, and keeps so many pictures of each passage, evenly
spread, with the sum of every piece of 32 by 32 pixels, and ``sheet.jpg``, all of them small: look at it, for a comparison
proves only what is in the picture. ``--tree`` draws another checkout, such as a worktree of the commit before the change.
``compare`` names every piece that is not the same to the bit and by how much. Views are settings: ``<mode>_turn``, ``_tilt``,
``_camera_fov``, ``_camera_position``; the automatic turning does nothing here. Its output is scratch."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PIECE = 32


def piece_sums(rows: np.ndarray) -> list[list[int]]:
    """A sum for each piece of ``PIECE`` by ``PIECE`` pixels, row by row."""
    high, wide = rows.shape[:2]
    return [[zlib.crc32(np.ascontiguousarray(rows[y:y + PIECE, x:x + PIECE])) for x in range(0, wide, PIECE)]
            for y in range(0, high, PIECE)]


def spread(times: list[float], passages: list[str]) -> tuple[set[int], float, float]:
    """(the frames to draw, from second, to second) of ``FROM:TO:PICTURES`` passages."""
    wanted, spans = set(), []
    for passage in passages:
        low, high, count = (float(part) for part in passage.split(":"))
        inside = [i for i, at in enumerate(times) if low <= at < high]
        if not inside:
            raise SystemExit(f"the recording has nothing between {low} and {high} s")
        spans.append((low, high))
        wanted |= {inside[int(k)] for k in np.linspace(0, len(inside) - 1, int(count))}
    return wanted, min(low for low, _ in spans), max(high for _, high in spans)


def draw(args) -> int:
    out, recordings = Path(args.out).resolve(), Path(args.recordings).resolve()
    tree = Path(args.tree).resolve()
    sys.path.insert(0, str(tree))
    os.chdir(tree)
    from PIL import Image

    from tools.visualizer_live_check import isolate_profile_paths

    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="srpss_same_pictures_", ignore_cleanup_errors=True) as profile:
        isolate_profile_paths(Path(profile))
        from rendering.quick import bootstrap
        from tools import _native_snapshot_capture as capture
        from tools.visualizer_replay.light_flicker import draw_clip, resolved_settings
        from widgets.spotify_visualizer.feature_frame import load_jsonl

        drew = Path(capture.__file__).resolve().parents[1]
        if drew != tree:
            raise SystemExit(f"the pictures would come from {drew}, not from {tree}")
        settings, own = resolved_settings(args.mode, args.preset, {}), {}
        for item in args.set:
            key, value = item.split("=", 1)
            if key not in settings:
                raise SystemExit(f"{args.mode} has no setting {key}")
            own[key] = json.loads(value)
        quality = {"scene3d_detail": "High", "scene3d_vrs": True}
        if args.method != "Native":                    # ready before the first picture, or two runs begin with other histories
            quality["scene3d_render_method"], real = args.method, capture.draw

            def draw_ready(*a, **k):
                bootstrap.native_core().module.stage_control("upscale_wait_ready", True)
                return real(*a, **k)

            capture.draw = draw_ready
        clip = load_jsonl(recordings / f"{args.recording}.jsonl")
        origin = clip.frames[0].timestamp_us
        wanted, low, high = spread([(f.timestamp_us - origin) / 1e6 for f in clip.frames], args.passage)
        sums, small = {}, []

        def keep(index, seconds, rows):
            picture = np.ascontiguousarray(np.asarray(rows)[..., :3])
            sums[str(index)] = [f"{seconds:.3f}", piece_sums(picture)]
            image = Image.fromarray(picture)
            image.save(out / f"{index:06d}.png", compress_level=1)
            small.append(image.resize((480, 480 * picture.shape[0] // picture.shape[1])))

        size = tuple(int(n) for n in args.size.split("x"))
        draw_clip(clip, args.mode, {**settings, **own}, start=low, seconds=high - low, size=size, on_frame=keep, wanted=wanted,
                  quality=quality)
    if not small:
        raise SystemExit("nothing was drawn")
    wide, tall = small[0].size
    sheet = Image.new("RGB", (4 * wide, -(-len(small) // 4) * tall))
    for i, image in enumerate(small):
        sheet.paste(image, (i % 4 * wide, i // 4 * tall))
    sheet.save(out / "sheet.jpg", quality=88)
    (out / "sums.json").write_text(json.dumps(sums), encoding="utf-8")
    print(f"DREW {len(sums)} pictures of {args.mode} preset {args.preset}, {args.recording}, {args.method}, from {tree}; look at {out / 'sheet.jpg'}")
    return 0


def compare(args) -> int:
    from PIL import Image

    before, after = (json.loads((Path(p) / "sums.json").read_text(encoding="utf-8")) for p in (args.before, args.after))
    if before.keys() != after.keys() or not before:
        raise SystemExit(f"not the same passages: {len(before)} and {len(after)} pictures")
    moved = pieces = 0
    for key, (seconds, sums) in before.items():
        one, two = np.array(sums, np.uint32), np.array(after[key][1], np.uint32)
        if one.shape != two.shape:
            raise SystemExit("not the same size")
        pieces += one.size
        off = np.argwhere(one != two)
        if not len(off):
            continue
        moved += 1
        a, b = (np.asarray(Image.open(Path(p) / f"{int(key):06d}.png")).astype(int) for p in (args.before, args.after))
        by = np.abs(a - b).max(2)
        print(f"DIFFERS picture {key} at {seconds} s: {len(off)} pieces, {int((by > 0).sum())} pixels, at most {by.max()} of 255; "
              f"first pieces at (x, y) {[(int(x) * PIECE, int(y) * PIECE) for y, x in off[:4]]}")
    print("NOT THE SAME" if moved else "SAME", f"{len(before) - moved} of {len(before)} pictures to the bit, {pieces} pieces compared")
    return int(bool(moved))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    does = parser.add_subparsers(dest="do", required=True)
    one = does.add_parser("draw")
    one.add_argument("out")
    one.add_argument("--mode", required=True)
    one.add_argument("--preset", type=int, required=True, help="a curated preset, 1-based")
    one.add_argument("--passage", nargs="+", required=True, metavar="FROM:TO:PICTURES", help="seconds of the recording")
    one.add_argument("--recording", default="anything_mixed2")
    one.add_argument("--recordings", default=str(ROOT / "logs" / "visualizer_recordings"), help="their folder")
    one.add_argument("--method", default="Native", choices=("Native", "DLSS", "FSR"))
    one.add_argument("--size", default="3840x2160")
    one.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a setting other than the preset's")
    one.add_argument("--tree", default=str(ROOT), help="the checkout that is drawn (default: this one)")
    two = does.add_parser("compare")
    two.add_argument("before")
    two.add_argument("after")
    args = parser.parse_args()
    return draw(args) if args.do == "draw" else compare(args)


if __name__ == "__main__":
    raise SystemExit(main())
