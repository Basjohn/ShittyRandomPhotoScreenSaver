"""Beat yardstick: does something move with the beat? A measuring tool, never a mark and never a gate.

You give it a line of movement (what a Visualizer mode did, or any values over time) and the places of the beats. It says:
  answered   of the beats, how many have a movement right after them that stands out from the movement where no beat is;
  late       how long after the beat that movement comes (middle value, and the middle half);
  between    how much it moves away from the beats, as a share of what it moves at them.
Beside every figure: how many beats and seconds were counted, how sure the beat places are, what chance alone gives, and
a 95% interval. With fewer than 16 beats, no known beats, or a result that chance alone explains, it says so and gives
no figure. It lists no preset, passes and fails nothing and ranks nothing.

  make the made songs:   python -m tools.visualizer_replay.beat_yardstick songs --out <evidence dir>
  record a mode's move:  ... record --mode bubble --song steady120 --out <evidence dir>   (or --clip <recording.jsonl>)
  measure a line:        ... measure <line.npz> --beats <beats.json>
  compare two lines:     ... compare <earlier.npz> <now.npz> --beats <beats.json>
  bass or kick:          ... bass --out <evidence dir>

A line is an .npz with ``t`` (seconds, rising) and ``values`` (one number a frame, or a row of them). Beats are JSON:
{"beats": [seconds], "confidence": 0..1 or one per beat, "source": "where they come from"}. Nobody knows where the
beats are: leave the list empty.

What "visible" means comes from the data: a beat is answered when the movement in its window peaks above what nine in ten
windows of the same width reach where no beat is, and above what moved in the 30 ms before the window (an answer rises;
the tail of an earlier movement is not one). The window is 100 ms wide around the delay the line shows on the whole,
looked for from -40 ms to 200 ms (never past 0.4 of a beat: later than that is another beat's). Chance is the same
measurement, delay search and all, against as many beats put at random places; the second chance figure slides the real
beats along the song, which on a steady tempo lands in step by luck about as often as the delay window is of a beat.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

MIN_BEATS = 16
GRID_S = 0.005
EARLY_S, LATE_S = -0.04, 0.20
HALF_WINDOW_S = 0.05
LEAD = 6                  # grid points (30 ms) before the window that an answer must stand above
QUIET_SHARE = 90          # a peak "stands out" above this percentile of the windows with no beat
DRAWS = 300
RESAMPLES = 1000


def movement(t, values) -> np.ndarray:
    """How fast the line changes at each frame: the mean over its columns of the change a second (0 at the first)."""
    values = np.asarray(values, np.float64)
    if values.ndim == 1:
        values = values[:, None]
    step = np.abs(np.diff(values, axis=0))
    known = np.isfinite(step)
    mean = np.where(known, step, 0.0).sum(1) / np.maximum(1, known.sum(1))
    return np.concatenate(([0.0], mean / np.maximum(1e-6, np.diff(np.asarray(t, np.float64)))))


class _Line:
    """A line of movement, also laid on an even 5 ms grid (each point takes the nearest frame's)."""

    def __init__(self, t, values) -> None:
        self.t = np.asarray(t, np.float64)
        self.m = movement(self.t, values)
        self.start = float(self.t[0])
        grid = np.arange(self.start, float(self.t[-1]) + 1e-9, GRID_S)
        right = np.clip(np.searchsorted(self.t, grid), 1, len(self.t) - 1)
        nearest = np.where(grid - self.t[right - 1] <= self.t[right] - grid, right - 1, right)
        self.g = self.m[nearest]
        self.smooth = np.convolve(self.g, np.array((1, 2, 3, 2, 1)) / 9.0, "same")

    def index(self, seconds) -> np.ndarray:
        return np.rint((np.asarray(seconds) - self.start) / GRID_S).astype(int)


def _score(line: _Line, beats: np.ndarray) -> dict | None:
    """One measurement of ``line`` against ``beats`` (all inside it), or None when too little is left away from them."""
    gap = float(np.median(np.diff(beats)))
    late = min(LATE_S, 0.4 * gap)
    lags = np.arange(EARLY_S, late + 1e-9, GRID_S)
    at = line.index(beats)[:, None] + line.index(line.start + lags)[None, :]
    lag = float(lags[np.argmax(line.smooth[np.clip(at, 0, len(line.g) - 1)].mean(0))])
    low, high = max(EARLY_S, lag - HALF_WINDOW_S), min(late, lag + HALF_WINDOW_S)
    first, width = int(round(low / GRID_S)), int(round((high - low) / GRID_S)) + 1
    starts = line.index(beats) + first
    windows = np.clip(starts[:, None] + np.arange(width)[None, :], 0, len(line.g) - 1)
    taken = np.zeros(len(line.g), bool)
    taken[windows] = True
    stretch = slice(max(0, line.index(beats[0])), min(len(line.g), line.index(beats[-1] + late) + 1))
    # windows of the same width, half overlapping, that touch no beat's window
    starts_away = np.arange(stretch.start, stretch.stop - width, max(1, width // 2))
    free = starts_away[~sliding_window_view(taken, width)[starts_away].any(1)] if len(starts_away) else starts_away
    quiet_peaks = sliding_window_view(line.g, width)[free].max(1) if len(free) else ()
    away = line.g[stretch][~taken[stretch]]
    if len(away) < 8 * width or not len(quiet_peaks):
        return None
    level = float(np.percentile(quiet_peaks, QUIET_SHARE))
    peaks = line.g[windows].max(1)
    # an answer rises: what only dies away from a movement just before the window is not one
    lead = line.g[np.clip(starts[:, None] - np.arange(1, LEAD + 1)[None, :], 0, len(line.g) - 1)].max(1)
    answered = (peaks > level + 1e-9 * (1.0 + level)) & (peaks > lead)
    at_beats = line.g[windows].mean(1)
    frames = (np.searchsorted(line.t, beats + low - GRID_S), np.searchsorted(line.t, beats + high + GRID_S, "right"))
    delays = np.array([line.t[a + int(np.argmax(line.m[a:b]))] - beat for a, b, beat, yes
                       in zip(*frames, beats, answered) if yes and b > a])
    whole = at_beats.mean()
    return {"share": float(answered.mean()), "answered": answered, "delays": delays, "at_beats": at_beats,
            "away": away, "between": float(away.mean() / whole) if whole > 0 else float("nan"),
            "window_ms": (round(low * 1000), round(high * 1000)), "seconds": (stretch.stop - stretch.start) * GRID_S}


def _chance(line: _Line, beats: np.ndarray, seed: int) -> dict:
    """The same measurement against beats at random places, and against the real ones slid along the song."""
    rng = np.random.default_rng(seed)
    first, last = float(beats[0]), float(beats[-1])
    gap = 0.6 * float(np.median(np.diff(beats)))
    room = max(0.0, last - first - gap * (len(beats) - 1))
    span = last - first + float(np.median(np.diff(beats)))
    out = {"random": [], "random_between": [], "slid": []}
    for _ in range(DRAWS):
        random = first + np.sort(rng.uniform(0.0, room, len(beats))) + gap * np.arange(len(beats))
        slid = np.sort(first + (beats - first + rng.uniform(0.0, span)) % span)
        scored, moved = _score(line, random), _score(line, slid)
        if scored is not None:
            out["random"].append(scored["share"])
            out["random_between"].append(scored["between"])
        if moved is not None:
            out["slid"].append(moved["share"])
    return {key: np.array(value) for key, value in out.items()}


def _interval(values) -> tuple:
    return tuple(float(v) for v in np.percentile(values, (2.5, 97.5)))


def read_beats(path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {"beats": data.get("beats") or [], "confidence": data.get("confidence"), "source": data.get("source", "")}


def _known(beats, confidence):
    """The beats anybody knows (confidence above 0) and their confidences (None: not stated)."""
    beats = np.asarray(beats, np.float64)
    if confidence is None:
        return np.sort(beats), None
    sure = np.broadcast_to(np.asarray(confidence, np.float64), beats.shape)
    order = np.argsort(beats[sure > 0])
    return beats[sure > 0][order], sure[sure > 0][order]


def measure(t, values, beats, confidence=None, *, seed: int = 1) -> dict:
    """The figures for one line, or ``{"figures": False, "why": ...}`` when none may be given."""
    line = _Line(t, values)
    beats, sure = _known(beats, confidence)
    out = {"figures": False, "beats": 0, "seconds": 0.0,
           "confidence": None if sure is None or not len(sure) else float(sure.mean())}
    if not len(beats):
        return out | {"why": "no known beats"}
    inside = (beats + EARLY_S >= line.t[0]) & (beats + LATE_S <= line.t[-1])
    beats = beats[inside]
    out["beats"] = len(beats)
    if sure is not None:
        out["confidence"] = float(sure[inside].mean()) if len(beats) else None
    if len(beats) < MIN_BEATS:
        return out | {"why": f"too few beats ({len(beats)}; it takes {MIN_BEATS})"}
    real = _score(line, beats)
    if real is None:
        return out | {"why": "too little time away from the beats to compare with"}
    out["seconds"] = round(real["seconds"], 1)
    chance = _chance(line, beats, seed)
    if len(chance["random"]) < DRAWS // 2:
        return out | {"why": "chance cannot be worked out on this stretch"}
    out["chance_share"] = float(chance["random"].mean())
    out["chance_share_high"] = float(np.percentile(chance["random"], 95))
    out["slid_share"] = float(chance["slid"].mean())
    out["slid_as_high"] = float(np.mean(chance["slid"] >= real["share"] - 1e-9))
    if real["share"] <= out["chance_share_high"] + 1e-9:
        return out | {"why": "inside chance: as many beats put at random places score as high"}
    rng = np.random.default_rng(seed + 1)
    picks = rng.integers(0, len(beats), (RESAMPLES, len(beats)))
    delays = real["delays"]
    out.update(
        figures=True, why="", window_ms=real["window_ms"], share=real["share"],
        share_interval=_interval(real["answered"][picks].mean(1)),
        delay_ms=float(np.median(delays) * 1000),
        delay_middle_half_ms=tuple(float(v) * 1000 for v in np.percentile(delays, (25, 75))),
        delay_interval_ms=_interval(np.median(delays[rng.integers(0, len(delays), (RESAMPLES, len(delays)))], 1) * 1000),
        between=real["between"],
        between_interval=_interval(real["away"].mean() / np.maximum(1e-12, real["at_beats"][picks].mean(1))),
        chance_between=float(np.nanmean(chance["random_between"])),
        answered_beats={float(b): bool(a) for b, a in zip(beats, real["answered"])},
    )
    return out


def describe(result: dict, source: str = "") -> str:
    confidence = result["confidence"]
    head = (f"beats counted {result['beats']}, seconds {result['seconds']}, confidence of the beat places "
            f"{'not stated' if confidence is None else format(confidence, '.2f')}{' (' + source + ')' if source else ''}")
    if not result["figures"]:
        reach = (f" (chance alone answers {result['chance_share']:.0%} on the whole and reaches "
                 f"{result['chance_share_high']:.0%})" if "chance_share" in result else "")
        return f"{head}\nNo figure: {result['why']}{reach}."
    low, high = result["share_interval"]
    d_low, d_high = result["delay_interval_ms"]
    half = result["delay_middle_half_ms"]
    b_low, b_high = result["between_interval"]
    return "\n".join((
        head,
        f"answered {result['share']:.0%} of beats (95% interval {low:.0%} to {high:.0%}); by chance "
        f"{result['chance_share']:.0%}, up to {result['chance_share_high']:.0%}; beats slid along the song "
        f"{result['slid_share']:.0%}, as high as this in {result['slid_as_high']:.0%} of slides",
        f"late by {result['delay_ms']:.0f} ms (95% interval {d_low:.0f} to {d_high:.0f}), middle half "
        f"{half[0]:.0f} to {half[1]:.0f} ms; looked for in {result['window_ms'][0]} to {result['window_ms'][1]} ms",
        f"between beats it moves {result['between']:.2f} times what it moves at them (95% interval {b_low:.2f} to "
        f"{b_high:.2f}); by chance {result['chance_between']:.2f}"))


def compare(earlier: tuple, now: tuple, beats, confidence=None, *, seed: int = 1) -> dict:
    """``now`` less ``earlier`` (each ``(t, values)``) on the same beats: differences with paired 95% intervals."""
    a, b = measure(*earlier, beats, confidence, seed=seed), measure(*now, beats, confidence, seed=seed)
    out = {"earlier": a, "now": b, "figures": False}
    if not (a["figures"] and b["figures"]):
        return out
    shared = sorted(set(a["answered_beats"]) & set(b["answered_beats"]))
    if len(shared) < MIN_BEATS:
        return out
    x = np.array([a["answered_beats"][k] for k in shared], float)
    y = np.array([b["answered_beats"][k] for k in shared], float)
    picks = np.random.default_rng(seed).integers(0, len(shared), (RESAMPLES, len(shared)))
    # the intervals of delay and of the movement between are each line's own: they overlap or they do not
    out.update(figures=True, beats=len(shared), share=float(y.mean() - x.mean()),
               share_interval=_interval((y - x)[picks].mean(1)), delay_ms=b["delay_ms"] - a["delay_ms"],
               between=b["between"] - a["between"])
    return out


def _apart(a: tuple, b: tuple) -> bool:
    return a[1] < b[0] or b[1] < a[0]


def describe_comparison(result: dict, source: str = "") -> str:
    a, b = result["earlier"], result["now"]
    text = f"EARLIER\n{describe(a, source)}\n\nNOW\n{describe(b, source)}\n\nNOW LESS EARLIER\n"
    if not result["figures"]:
        return text + "No figure: a difference needs figures on both sides."
    low, high = result["share_interval"]
    told = "cannot be told apart" if low <= 0.0 <= high else "a real difference on these beats"
    delay = "a real difference" if _apart(a["delay_interval_ms"], b["delay_interval_ms"]) else "cannot be told apart"
    moves = "a real difference" if _apart(a["between_interval"], b["between_interval"]) else "cannot be told apart"
    return text + "\n".join((
        f"on {result['beats']} beats",
        f"answered {result['share'] * 100:+.0f} points (95% interval {low * 100:+.0f} to {high * 100:+.0f}): {told}",
        f"late by {result['delay_ms']:+.0f} ms: {delay}",
        f"movement between beats {result['between']:+.2f}: {moves}"))


# ------------------------------------------------------------------------------------------------- recordings

def record_mode(clip, mode: str, preset: int | None = None):
    """``(t, values)``: what ``mode`` did on ``clip``, every lane from production analysis of the clip's sound. At the
    mode's default settings, or its curated ``preset`` (1-based). Bubble is read by the area all its bubbles cover (it
    travels all the time; the beat shows in their size), other modes by their whole output."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay.driver import mode_output, replay_clip
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

    section = {"mode": mode} if preset is None else {"mode": mode, f"preset_{mode}": preset - 1}
    settings = resolve_visualizer_activation_payload(section, mode=mode).resolved_config
    series = replay_clip(clip, mode, settings=settings, engine_class=ProductionLaneEngine)["logical_series"]
    if mode == "bubble":
        # one figure a frame, the area of all bubbles: their places in the record move as bubbles are born and burst
        rows = [(sum(r * r * a for r, a in zip(f.mode_state.positions[2::4], f.mode_state.positions[3::4])),)
                for f in series]
    else:
        rows = [tuple(mode_output(frame)) for frame in series]
    values = np.full((len(rows), max(1, max(len(r) for r in rows))), np.nan)
    for i, row in enumerate(rows):
        values[i, :len(row)] = row
    first = clip.frames[0].timestamp_us
    return np.array([(f.timestamp_us - first) / 1e6 for f in clip.frames][:len(rows)]), values


def onsets_of(clip, mode: str) -> list:
    """``(seconds, kind)`` of every onset the analysis found in ``clip`` with ``mode``'s default settings."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

    found, seen = [], [0]
    first = clip.frames[0].timestamp_us / 1e6

    class Listening(ProductionLaneEngine):
        def accept_feature_frame(self, frame) -> bool:
            accepted = super().accept_feature_frame(frame)
            for onset in self.get_onset_events(seen[0]):
                seen[0] = max(seen[0], onset.serial)
                found.append((onset.timestamp - first, onset.kind))
            return accepted

    settings = resolve_visualizer_activation_payload({"mode": mode}, mode=mode).resolved_config
    replay_clip(clip, mode, settings=settings, engine_class=Listening)
    return found


def sort_onsets(onsets, kicks, bass, *, reach: float = 0.12) -> dict:
    """For each kind of onset: how many fell within ``reach`` seconds after a placed kick, after a placed bass note, or
    neither; and how many of the placed kicks and notes drew one."""
    out = {}
    for kind in sorted({kind for _, kind in onsets}):
        times = np.array([t for t, k in onsets if k == kind])
        row = {"events": len(times)}
        taken = np.zeros(len(times), bool)
        for name, plural, places in (("kick", "kicks", kicks), ("bass", "notes", bass)):
            places = np.asarray(places, np.float64)
            hit = ((times[:, None] - places >= -0.01) & (times[:, None] - places <= reach)) if len(places) \
                else np.zeros((len(times), 0), bool)
            row[f"on_{name}"] = int(hit.any(1).sum())
            row[f"{plural}_with_one"] = int(hit.any(0).sum())
            row[plural] = len(places)
            taken |= hit.any(1)
        row["elsewhere"] = int((~taken).sum())
        out[kind] = row
    return out


# ------------------------------------------------------------------------------------------------------ command

def save_line(path: Path, t, values) -> None:
    np.savez_compressed(path, t=t, values=values)


def load_line(path) -> tuple:
    with np.load(path) as data:
        return data["t"], data["values"]


def beats_of(song) -> dict:
    return {"beats": list(song.beats), "confidence": 1.0, "source": f"placed in the made song {song.name}"}


def main() -> None:
    import sys

    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tools import artifact_paths
    from tools.visualizer_replay.beat_songs import SONGS, clip_of, make_song

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    songs = commands.add_parser("songs", help="write every made song's beats (.json) and recording (.jsonl)")
    record = commands.add_parser("record", help="write what a mode did as a line (.npz)")
    record.add_argument("--mode", required=True)
    record.add_argument("--preset", type=int, help="a curated preset, 1-based (default: the mode's defaults)")
    source = record.add_mutually_exclusive_group(required=True)
    source.add_argument("--song", choices=sorted(SONGS))
    source.add_argument("--clip", type=Path)
    one = commands.add_parser("measure", help="the figures for one line")
    one.add_argument("line", type=Path)
    two = commands.add_parser("compare", help="a line beside its earlier self")
    two.add_argument("earlier", type=Path)
    two.add_argument("now", type=Path)
    for command in (one, two):
        command.add_argument("--beats", type=Path, required=True)
    bass = commands.add_parser("bass", help="do bass notes count as kicks, on the made songs")
    for command in (songs, record, bass):
        command.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    for command in (songs, record, bass):
        command.add_argument("--seconds", type=float, default=30.0, help="length of a made song")
    args = parser.parse_args()

    if args.command == "measure":
        known = read_beats(args.beats)
        print(describe(measure(*load_line(args.line), known["beats"], known["confidence"]), known["source"]))
        return
    if args.command == "compare":
        known = read_beats(args.beats)
        print(describe_comparison(compare(load_line(args.earlier), load_line(args.now), known["beats"],
                                          known["confidence"]), known["source"]))
        return

    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841  (the replay's Qt objects need one)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.command == "songs":
        for name in SONGS:
            song = make_song(name, args.seconds)
            (args.out / f"{name}.beats.json").write_text(json.dumps(beats_of(song)), encoding="utf-8")
            (args.out / f"{name}.jsonl").write_bytes(clip_of(song).to_jsonl_bytes())
            print(f"{name}: {len(song.beats)} beats, {song.seconds:.0f} s", flush=True)
    elif args.command == "record":
        if args.song:
            song = make_song(args.song, args.seconds)
            clip = clip_of(song)
            (args.out / f"{song.name}.beats.json").write_text(json.dumps(beats_of(song)), encoding="utf-8")
        else:
            from widgets.spotify_visualizer.feature_frame import load_jsonl

            clip = load_jsonl(args.clip)
        path = args.out / f"{args.mode}__{clip.name}.npz"
        save_line(path, *record_mode(clip, args.mode, args.preset))
        print(path)
    else:
        lines = ["made songs; onsets the analysis found, by kind: events, on a placed kick, on a bass note, elsewhere"]
        for mode in ("bubble", "concrete_rain"):
            for name in ("bass_between", "kicks_only", "bass_only"):
                song = make_song(name, args.seconds)
                sorted_ = sort_onsets(onsets_of(clip_of(song), mode), song.kicks, song.bass)
                lines.append(f"{mode} settings, {name} ({len(song.kicks)} kicks, {len(song.bass)} bass notes)")
                lines += [f"  {kind:12} {r['events']:4}  on kick {r['on_kick']:4}  on bass {r['on_bass']:4}  "
                          f"elsewhere {r['elsewhere']:4}  (kicks with one {r['kicks_with_one']}, notes with one "
                          f"{r['notes_with_one']})" for kind, r in sorted_.items()]
        text = "\n".join(lines)
        (args.out / "bass_and_kicks.txt").write_text(text + "\n", encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()
