"""Extruded Bubble's ice on bubbles put where they show it, in one still moment of a song's water, through the product's own
native route, offscreen. This is what the ice is judged on (``Docs/Tasks/Design/N6_8_Frost.md``); a song's own bubbles are
rarely where a question needs them.

  python tools/labs/extruded_bubble_ice_stage.py sheet group small levels sun views --out <evidence folder>
  python tools/labs/extruded_bubble_ice_stage.py fuse:both fuse:third --out <folder> [--frames 0,30,60,90] [--film]
  python tools/labs/extruded_bubble_ice_stage.py group --set ice=false --out <folder>

``sheet``: sixty bubbles by their number, each with its own rime; ``group``: nine of all sizes; ``small``: twelve of 40 to
150 pixels; ``levels``: the group from quiet to loud; ``sun``: the group with the light left, middle and right; ``views``: it
from the front, the side, below, above and behind. ``fuse:both|one|far|third``: two bubbles meet half a second in, much frost
on both, on one, or none near the join; or a third comes to a pair. They are stepped 60 times a second through the ice's own
clock, and rise slowly, so that what slides on the glass is seen; ``--film`` makes an animated WebP of it.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import artifact_paths, evidence_media  # noqa: E402

MODE, P = "extruded_bubble", "extruded_bubble_"
#: A sunlit water with the light up on the right, over the mode's defaults.
WATER: dict[str, Any] = {
    "ice": True, "frost": [0.05, 0.75], "atmosphere": 0.5, "lit_glass": 0.4, "iridescence": 0.15, "camera_fov": 62, "exposure": 0.9, "haze": 0.25, "murk": 0.55,
    "depth_colour": [5, 20, 32, 255], "water_colour": [10, 46, 60, 255], "surface_style": "Wavelets", "surface_brightness": 0.45,
    "light_fixed": True, "light_direction": [0.55, 1.0, 0.3, -0.55, -1.0, -0.3], "light_colour": [214, 236, 240, 255], "light_tint": 0.5, "light_width": 2.4,
    "lighting_coverage": "SCENE", "emission_geometry": "SCENE", "rays": [0.15, 0.3], "ray_reach": 0.65, "ray_shimmer": 0.7, "ray_softness": 0.4, "particles": [0.02, 0.04],
}
#: (x, y, z, radius, who): who a bubble is decides its rime.
GROUP = ((-4.6, 0.8, 6.2, 1.25, 241), (-1.4, -2.2, 6.8, 1.1, 68), (1.6, 0.9, 6.0, 1.3, 45), (4.6, -1.4, 6.6, 1.15, 283), (-6.6, -3.0, 5.0, 0.8, 7),
         (7.2, 1.6, 4.5, 0.9, 212), (1.9, -4.2, 5.5, 0.7, 29), (-1.6, 2.6, 3.0, 0.6, 107), (5.8, -4.4, 3.5, 0.5, 100))
#: How loud the passage is; the first bubble; (radius, who) of those that come to it, and from which way.
FUSES: dict[str, dict[str, Any]] = {
    "both": {"music": 0.8, "first": (-1.0, 1.1, 3.0, 0.95, 45), "next": ((0.75, 68, (0.85, -0.5, 0.0)),)},
    "one": {"music": 0.5, "first": (-0.9, 0.6, 3.0, 0.95, 5), "next": ((0.75, 15, (0.95, 0.2, 0.0)),)},
    "far": {"music": 0.42, "first": (0.6, 0.5, 3.0, 0.95, 10), "next": ((0.75, 19, (-0.85, 0.45, 0.1)),)},
    "third": {"music": 0.8, "first": (-1.4, 0.9, 3.0, 0.85, 45), "next": ((0.72, 68, (0.95, -0.25, 0.1)), (0.62, 29, (0.25, 0.95, 0.45)))},
}
FPS, CONTACT = 60, 0.5
FINISHED = 42.0                                 # the steps in which the frost's map is made


def _frames_of(song: str) -> Path:
    path = Path(song)
    return path if path.is_file() else ROOT / "logs" / "visualizer_recordings" / f"{song}.jsonl"


class Stage:
    """One moment of a song's water; bubbles of one's own in it."""

    def __init__(self, scope: ExitStack, size: tuple[int, int], song: str, second: float, changes: dict[str, Any]) -> None:
        from core.settings.default_contract import require_canonical_default
        from core.settings.visualizer_mode_settings import mode_settings
        from tools._native_snapshot_capture import open_capture
        from tools.release_media import showcase_presentation, showcase_snapshot
        from tools.visualizer_replay.driver import replay_clip
        from tools.visualizer_replay.owner_render_parity import in_process_drift_arena
        from widgets.spotify_visualizer.feature_frame import FeatureClip, load_jsonl
        from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

        self.size = size
        settings = {**dict(require_canonical_default("widgets.spotify_visualizer")), "mode": MODE, **{P + key: value for key, value in {**WATER, **changes}.items()}}
        admit = {control.key: control for control in mode_settings(MODE).controls}
        settings = {key: admit[key].admit(value, value) if key in admit else value for key, value in settings.items()}
        clip = load_jsonl(_frames_of(song))
        frames, held = tuple(clip.frames)[:max(2, round(second * FPS))], []
        scope.enter_context(in_process_drift_arena())
        self._capture = open_capture(*size)
        scope.callback(self._capture.close)
        presentation = showcase_presentation(MODE, size, stage_fraction=1.0)
        replay_clip(FeatureClip(clip.name, frames), MODE, settings=settings, snapshots_at=(len(frames) - 1,),
                    on_snapshot=lambda _i, snapshot: held.append(showcase_snapshot(snapshot, presentation)), engine_class=ProductionLaneEngine)
        self._base = held[0]
        self.stream = self._base.logical.mode_state.stream

    def shot(self, bubbles, clusters=(), ice=None, ways=(), joins=(), music: float = 0.8, **changes):
        """``bubbles``: (x, y, z, radius, who) or a record's eight numbers each; ``ice``: the clock's, or as loud as ``music``."""
        from PIL import Image
        from tools._native_snapshot_capture import draw
        from widgets.spotify_visualizer.render_state import freeze_render_fields

        state = self._base.logical.mode_state
        if changes:
            state = replace(state, parameters=freeze_render_fields({**dict(state.parameters), **{P + key: value for key, value in changes.items()}}))
        rows = [row if len(row) == 8 else (*row[:4], 1.0, 0.0, row[4], -1.0) for row in bubbles]
        state = replace(state, bubbles=tuple(float(v) for row in rows for v in row), clusters=tuple(map(float, clusters)), wakes=b"",
                        ice=tuple(ice or (music, 0.3, 2.0, 1.0, FINISHED, 0.0)), ice_ways=tuple(ways), ice_joins=tuple(joins))
        shown = replace(self._base, logical=replace(self._base.logical, mode_state=state))
        return Image.fromarray(np.ascontiguousarray(draw(self._capture, shown, self.size, mode=MODE)[..., :3]))


def _unit(way) -> np.ndarray:
    way = np.asarray(way, float)
    return way / np.linalg.norm(way)


def fused(kind: str, seconds: float):
    """Each step of a meeting: its bubbles, its formation, the ice's numbers for both."""
    from core.extruded_ice import IceClock, IceControls

    told = FUSES[kind]
    clock, controls, music = IceClock(), IceControls(), told["music"]
    step = lambda n: clock.advance(1 / FPS, controls, True, music, (0.5, 0.5, 0.4), (("kick", 0.6),) if n % 30 == 0 else ())
    for n in range(FPS * 25):                                               # the passage has gone on for a while
        step(n)
    first, coming = told["first"], told["next"]
    for n in range(round(seconds * FPS)):
        now, numbers = n / FPS - CONTACT, step(n)
        places = [np.asarray(first[:3], float) + np.array([0.015, 0.05, 0.0]) * now]
        radii, who = [first[3]], [first[4]]
        for i, (radius, identity, way) in enumerate(coming):
            # The last of them comes, touches and draws in; those before have done so.
            near = 0.72 if i < len(coming) - 1 else 1.0 - 0.45 * now / (radii[-1] + radius) if now < 0 else 0.72 + 0.28 * math.exp(-now / 0.35)
            places.append(places[-1] + _unit(way) * (radii[-1] + radius) * near)
            radii.append(radius)
            who.append(identity)
        whole = len(who) if now >= 0 else len(who) - 1
        rows = [(*place, radius, 1.0, 0.0, identity, 1.0 if whole > 1 and i < whole else -1.0) for i, (place, radius, identity) in enumerate(zip(places, radii, who))]
        clusters = (whole, *(i if i < whole else -1 for i in range(3))) if whole > 1 else ()
        yield n, rows, clusters, numbers, clock


def film(pictures: list, path: Path, fps: int) -> None:
    pictures[0].save(path, format="WEBP", save_all=True, append_images=pictures[1:], duration=round(1000 / fps), loop=0, quality=80, method=2)


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("what", nargs="+", help="sheet, group, small, levels, sun, views, fuse:both, fuse:one, fuse:far, fuse:third")
    ask.add_argument("--out", type=artifact_paths.evidence_arg, required=True, help="under .artifacts/evidence, or .artifacts/scratch/<owner>")
    ask.add_argument("--song", default="1985_loud1", help="a recording's name or path")
    ask.add_argument("--at", type=float, default=4.5, help="which second of it the water is taken from")
    ask.add_argument("--size", default="3840x2160")
    ask.add_argument("--music", type=float, default=0.8, help="how loud the passage is for sheet, small, sun and views")
    ask.add_argument("--seconds", type=float, default=3.5, help="how long a fuse is followed")
    ask.add_argument("--frames", default="", help="the steps of a fuse to keep, 60 a second (default all)")
    ask.add_argument("--box", default="1200,420,1200,1080", help="the part of the picture a fuse is cut to: x,y,width,height at 3840x2160")
    ask.add_argument("--film", action="store_true", help="an animated WebP of a fuse, 30 a second at half size, and no stills")
    ask.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a setting of the mode without its prefix")
    told = ask.parse_args()
    from PIL import Image
    from tools.visualizer_live_check import isolate_profile_paths

    known = {"sheet", "group", "small", "levels", "sun", "views", *(f"fuse:{kind}" for kind in FUSES)}
    if set(told.what) - known:
        ask.error(f"unknown: {', '.join(sorted(set(told.what) - known))}")
    evidence_media.redirect_output(told, "out", "extruded_bubble_ice_stage")
    told.out.mkdir(parents=True, exist_ok=True)
    isolate_profile_paths(artifact_paths.run_scratch("extruded_bubble_ice_profile", "profile"))
    size = tuple(map(int, told.size.split("x")))
    with ExitStack() as scope:
        stage = Stage(scope, size, told.song, told.at, {key: json.loads(value) for key, _, value in (pair.partition("=") for pair in told.set)})
        save = lambda name, picture: picture.save(told.out / f"{name}.png")
        if "sheet" in told.what:
            save("sheet", stage.shot([((k % 12 - 5.5) * 1.95, (2 - k // 12) * 2.35, -2.0, (0.42, 0.62, 0.80, 0.95, 0.52)[k % 5], 3 + k) for k in range(60)], music=told.music))
        if "group" in told.what:
            save("group", stage.shot(GROUP, music=1.0))
        if "small" in told.what:
            save("small", stage.shot([((k % 6 - 2.5) * 3.4, 1.6 - 3.4 * (k // 6), -6.0, (0.36, 0.52, 0.7, 0.88, 1.05, 1.25)[(k * 5 + k // 6) % 6], 20 + k) for k in range(12)], music=told.music))
        for music in (0.0, 0.25, 0.5, 0.75, 1.0) if "levels" in told.what else ():
            save(f"level_{music:g}", stage.shot(GROUP, music=music))
        for name, x in (("left", -1.0), ("middle", 0.0), ("right", 1.0)) if "sun" in told.what else ():
            save(f"sun_{name}", stage.shot(GROUP, music=told.music, light_direction=[x, 1.0, 0.3, -x, -1.0, -0.3]))
        for name, view in (("front", {}), ("side", {"turn": 0.25}), ("below", {"tilt": -0.18}), ("above", {"tilt": 0.18}), ("behind", {"turn": 0.5})) if "views" in told.what else ():
            save(f"view_{name}", stage.shot([(x * 0.55, y * 0.6, (z - 5.5) * 0.9, r * 1.1, who) for x, y, z, r, who in GROUP], music=told.music, **view))
        for kind in [name.partition(":")[2] for name in told.what if name.startswith("fuse:")]:
            x, y, w, h = (round(int(v) * size[0] / 3840) for v in told.box.split(","))
            keep, pictures = {int(n) for n in told.frames.split(",") if n}, []
            for n, rows, clusters, numbers, clock in fused(kind, told.seconds):
                ways, joins = clock.shells(tuple(float(v) for row in rows for v in row), tuple(map(float, clusters)), stage.stream)
                if (told.film and n % 2) or (keep and n not in keep):
                    continue
                picture = stage.shot(rows, clusters, numbers, ways, joins).crop((x, y, x + w, y + h))
                if told.film:
                    pictures.append(picture.resize((w // 2, h // 2), Image.Resampling.LANCZOS))
                else:
                    save(f"fuse_{kind}_{n:03d}", picture)
            if pictures:
                film(pictures, told.out / f"fuse_{kind}.webp", FPS // 2)
    artifact_paths.discard_run_scratch("extruded_bubble_ice_profile")
    return 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
