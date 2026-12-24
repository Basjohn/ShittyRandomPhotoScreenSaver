"""How a visualizer mode hears a song, as one still page of curves with the drums marked under them.

    python tools/song_look.py --mode concrete_rain --clip thisisstan --from 26 --to 44 --signal Windows --out PAGE.png
        [--clip samesea ...] [--preset 2 ...] [--set KEY=VALUE ...] [--keep CURVES.npz] [--against CURVES.npz]

A recorded song goes through the production analysis and the mode's own step, frame by frame, as in its Studio; what the
Studio measures of the frame (its Signals) is drawn over time, one lane each:

- the **yellow** curve is the signal, the lane is as high as 0 to 1 (or as the signal's own highest, when that is more);
- the **grey** curve behind it is an earlier run's (``--keep`` writes one, ``--against`` lays it under this one), so a
  change of the code or of a setting is seen before and after;
- the ticks below are the drums: **orange** a kick, **blue** a snare, as tall as the hit is strong (``heard_music``);
- the numbers: lowest, middle and highest value, how far it usually moves within two seconds, and how much of the time it
  stands at the top of its lane (a signal that is pinned).

It judges nothing and has no thresholds. No window, no device, no sound: the songs are the recordings of
``tools/music_recorder.py`` (``logs/visualizer_recordings``) and the clips the app ships.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import artifact_paths, evidence_media  # noqa: E402

WIDTH, LANE, FOOT, RATE = 1600, 120, 22, 60.0
GROUND, LINE, CURVE, BEFORE, KICK, SNARE = (18, 18, 22), (60, 60, 64), (255, 226, 150), (120, 128, 146), (255, 120, 60), (90, 170, 255)
#: How near the top of its lane a signal counts as standing there.
TOP = 0.98


def clips(wanted: Sequence[str]) -> list[Any]:
    """The Studios' recorded songs whose name holds one of ``wanted``."""
    from tools.visualizer_replay.vocal_tracking import recordings_folder
    from ui.studio.waveform_recorded_inputs import studio_clips

    every, found = studio_clips(recordings_folder()), []
    for name in wanted:
        plain = "".join(c for c in name.lower() if c.isalnum())
        hits = [one for one in every if plain in "".join(c for c in (one.id + one.label).lower() if c.isalnum())]
        if not hits:
            raise SystemExit(f"no recorded song is called {name!r}; there are: {', '.join(one.label for one in every)}")
        found.append(hits[-1])
    return found


def settings_of(mode: str, preset: int, changes: Mapping[str, Any]) -> dict[str, Any]:
    """The product's defaults with ``mode`` on its ``preset`` (1 is the first) and ``changes`` over it."""
    from core.settings.default_contract import require_canonical_default
    from core.settings.stored_values import thaw
    from core.settings.visualizer_preset_indices import preset_choice
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload

    base = {**thaw(require_canonical_default("widgets.spotify_visualizer")), "mode": mode}
    base.update(preset_choice(base, mode, preset - 1))
    unknown = [key for key in changes if key not in base]
    if unknown:
        raise SystemExit(f"no such setting: {', '.join(unknown)}")
    return {**base, **thaw(resolve_visualizer_activation_payload(base, mode=mode).resolved_config), **changes}


def drums(clip: Any, begin: float, end: float) -> list[tuple[float, str, float]]:
    """(seconds, kick or snare, strength) of each hit, on the fixed scale the modes share."""
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.compact_clip import load_feature_clip
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine
    from widgets.spotify_visualizer.heard_music import HIT_SCALE, HIT_SPAN, hit_strength

    parts, found = [], []

    class Listening(ProductionLaneEngine):
        last = 0

        def accept_feature_frame(self, frame):
            taken, bands, now = super().accept_feature_frame(frame), self.get_waveform_ribbon_body_bands(), frame.timestamp_us / 1e6
            parts.append((now, bands.bass, bands.mid, bands.high))
            near = [one for one in parts[-32:] if now - one[0] <= HIT_SPAN]
            for one in self.get_onset_events(self.last):
                self.last = one.serial
                if one.kind in HIT_SCALE:
                    jump = max(parts[-1][n] - min(p[n] for p in near) for n in ((1,) if one.kind == "kick" else (2, 3)))
                    found.append((now, one.kind, hit_strength(one.kind, jump, self.get_musical_intensity())))
            return taken

    replay_clip(cut(load_feature_clip(clip.description), end), "concrete_rain", engine_class=Listening)
    return [(when - parts[0][0], kind, strength) for when, kind, strength in found
            if strength > 0.0 and begin <= when - parts[0][0] <= end]


def cut(clip: Any, seconds: float) -> Any:
    """``clip`` up to ``seconds`` from its start."""
    limit = clip.frames[0].timestamp_us + seconds * 1e6
    return dataclasses.replace(clip, frames=tuple(one for one in clip.frames if one.timestamp_us <= limit))


def curves(mode: str, clip: Any, values: Mapping[str, Any], begin: float, end: float) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """The times and, by its name, each Signal the mode's Studio measures of its frames from ``begin`` to ``end``."""
    from importlib import import_module

    from ui.studio import engine_answers
    from ui.studio.registry import create_adapter

    worker = import_module(f"ui.studio.{'waveform' if mode == 'waveform_ribbon' else mode}_recorded_inputs")
    heard = worker.extract(clip.description, values, seconds=end)
    inputs = getattr(worker, "to_inputs", engine_answers.to_inputs)(heard, dataclasses.replace(clip, duration=float(heard["duration"])))
    adapter = create_adapter(mode)
    evaluator = adapter.create_evaluator()
    evaluator.add_recorded(inputs)
    evaluator.select(inputs.fixture.id)
    times, rows = np.arange(begin, min(end, inputs.fixture.duration), 1.0 / RATE), []
    for at in times:
        evaluator.evaluate(float(at), values)
        if getattr(evaluator, "analysing", False):
            raise RuntimeError(f"{mode} asks for another analysis than the one it was given")
        rows.append(dict(evaluator.measurements()["signals"]))
    names = list(dict.fromkeys(name for row in rows for name in row))
    return times, {name: np.array([float(row.get(name, 0.0)) for row in rows]) for name in names}


def swing(values: np.ndarray, seconds: float = 2.0) -> float:
    """How far ``values`` usually move within ``seconds``: the middle one of its stretches."""
    span = max(2, int(seconds * RATE))
    ends = range(span, len(values) + 1, max(1, span // 4)) if len(values) >= span else (len(values),)
    return float(np.median([np.ptp(values[end - min(span, len(values)):end]) for end in ends]))


def page(lanes: Sequence[Mapping[str, Any]]) -> Any:
    """Each lane: ``title``, ``span`` (from, to), ``times``, ``values``, ``hits`` and by choice ``before`` (times, values)."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=13)
    picture = Image.new("RGB", (WIDTH, LANE * len(lanes) + 20), GROUND)
    draw = ImageDraw.Draw(picture)
    for n, lane in enumerate(lanes):
        top, (begin, end), values = n * LANE, lane["span"], lane["values"]
        before = lane.get("before")
        whole = max(1.0, float(values.max(initial=0.0)), float(before[1].max(initial=0.0)) if before else 0.0)
        low = min(0.0, float(values.min(initial=0.0)))

        def across(at: float) -> float:
            return (at - begin) / (end - begin) * (WIDTH - 1)

        def line(times: np.ndarray, some: np.ndarray, colour: tuple[int, int, int], wide: int) -> None:
            floor, height = top + LANE - FOOT, LANE - FOOT - 20
            points = [(across(t), floor - (float(v) - low) / (whole - low) * height) for t, v in zip(times, some)]
            if len(points) > 1:
                draw.line(points, fill=colour, width=wide)

        for second in range(int(np.ceil(begin)), int(end) + 1):
            draw.line([(across(second), top), (across(second), top + LANE)], fill=(30, 30, 36))
        for at, kind, strength in lane["hits"]:
            draw.line([(across(at), top + LANE - 3), (across(at), top + LANE - 3 - (FOOT - 5) * strength)],
                      fill=KICK if kind == "kick" else SNARE, width=2)
        if before:
            line(*before, BEFORE, 1)
        line(lane["times"], values, CURVE, 2)
        draw.line([(0, top), (WIDTH, top)], fill=LINE)
        draw.text((6, top + 3), lane["title"], font=font, fill=(235, 235, 235))
        at_top = float((values >= TOP * whole).mean()) if len(values) else 0.0
        said = (f"low {values.min():.2f}  middle {np.median(values):.2f}  high {values.max():.2f}   "
                f"moves {swing(values):.2f} in 2 s   at the top {at_top:.0%}") if len(values) else "nothing"
        if before:
            said += f"   (before: middle {np.median(before[1]):.2f}, moves {swing(before[1]):.2f})"
        draw.text((WIDTH - 6 - draw.textlength(said, font=font), top + 3), said, font=font, fill=(170, 170, 176))
    begin, end = lanes[-1]["span"] if lanes else (0.0, 1.0)
    for second in range(int(np.ceil(begin)), int(end) + 1, max(1, int((end - begin) / 20))):
        draw.text(((second - begin) / (end - begin) * (WIDTH - 1) + 3, LANE * len(lanes) + 2), f"{second} s", font=font, fill=(140, 140, 146))
    return picture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--mode", required=True, help="the mode's id, such as concrete_rain or shockwave_grid")
    parser.add_argument("--clip", action="append", required=True, help="part of a recorded song's name; again for more")
    parser.add_argument("--from", dest="begin", type=float, default=0.0, help="seconds into the song")
    parser.add_argument("--to", dest="end", type=float, default=30.0)
    parser.add_argument("--preset", type=int, action="append", help="1 is the first; again for more (default: 1)")
    parser.add_argument("--signal", action="append", help="a Signal by its name; again for more (default: every one)")
    parser.add_argument("--set", dest="changes", action="append", default=[], metavar="KEY=VALUE", help="a setting over the preset, its value as JSON")
    parser.add_argument("--keep", type=artifact_paths.evidence_arg, help="write the curves here, for a later --against")
    parser.add_argument("--against", type=Path, help="an earlier run's curves, drawn in grey behind these")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True, help="the page, in the evidence layout or scratch")
    args = parser.parse_args(argv)
    evidence_media.redirect_output(args, "out", "song_look")
    if args.end <= args.begin:
        parser.error("--to lies behind --from")
    from PySide6.QtGui import QGuiApplication

    _app = QGuiApplication.instance() or QGuiApplication([])
    changes = {key: json.loads(value) for key, value in (one.split("=", 1) for one in args.changes)}
    earlier = np.load(args.against) if args.against else {}
    lanes, kept = [], {}
    for clip in clips(args.clip):
        hits = drums(clip, args.begin, args.end)
        for preset in args.preset or [1]:
            times, found = curves(args.mode, clip, settings_of(args.mode, preset, changes), args.begin, args.end)
            missing = [name for name in args.signal or () if name not in found]
            if missing:
                parser.error(f"{args.mode} has no signal {', '.join(missing)}; it has: {', '.join(found)}")
            for name in args.signal or found:
                key = f"{clip.id}|{preset}|{name}"
                kept[key] = np.stack([times, found[name]])
                lanes.append({"title": f"{clip.label}   preset {preset}   {name}", "span": (args.begin, args.end), "times": times,
                              "values": found[name], "hits": hits, "before": tuple(earlier[key]) if key in earlier else None})
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    page(lanes).save(out)
    if args.keep:
        Path(args.keep).parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.keep, **kept)
    return 0


if __name__ == "__main__":
    raise SystemExit(evidence_media.finish(main()))
