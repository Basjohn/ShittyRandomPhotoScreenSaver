"""Vocal tracking: how well a mode's drives follow the voice, on recorded music through the production DSP.

The method of ``Docs/Guides/Visualizer_Reactivity_Authoring.md`` §2C as a tool, kept for every mode and for later
diagnostics (operator, 18 Dec). Each recording (``logs/visualizer_recordings``) is replayed through the mode on
``feature_replay.ProductionLaneEngine``, so every lane comes from production DSP on the recording's own PCM, and every
logical frame records:

  vocal           the reference: the recording's own PCM vocal band, log1p of the 300-3400 Hz energy over the newest
                  2048 samples of the frame's capture history;
  engine signals  passage intensity and loudness, the fixed-scale body bands (``get_waveform_ribbon_body_bands``: mid,
                  bass, high), the analysis spectrum's five lanes (``neon_terrain_reaction.reaction_band_energies``:
                  bass, low-mid, vocal, hi-mid, treble; a lane is a share of the bands, so its frequencies move with the
                  block) and its voice band (``shockwave_frame_runtime.VOICE_BAND``, by frequency) as the engine serves
                  them;
  mode drives     the mode's own drives (``DRIVES``; a mode without an entry reports the engine signals alone).

The report gives, per recording and pooled over music frames (playing, loudness above 0.5): each signal's correlation
with the vocal band in 1 s means, and its spread: p5/25/50/75/95 and the shares above 0.7 and below 0.2 (big swings
without pinning, operator 18 Dec). Read a correlation beside the music trace (``waveform_music_response``,
``neon_lake_music_response``): a drive can follow the voice and still be too small to see.

    python -m tools.visualizer_replay.vocal_tracking --mode shockwave_grid --preset 6 --out <evidence dir>
        [--clips 1985_loud1,human_heavy1] [--set shockwave_grid_vertex_trace=0.7 ...]
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VOCAL_BAND = (300.0, 3400.0)
VOCAL_WINDOW = 2048
MUSIC_LOUDNESS = 0.5
ENGINE_SIGNALS = ("intensity", "loudness", "body_mid", "body_bass", "body_high",
                  "lane_bass", "lane_low_mid", "lane_vocal", "lane_hi_mid", "lane_treble", "voice_band")


def recordings_folder() -> Path:
    """The working corpus: this checkout's ``logs/visualizer_recordings``, else the main checkout's (a worktree)."""
    own = ROOT / "logs" / "visualizer_recordings"
    if own.is_dir():
        return own
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout.strip()
    return Path(common).parent / "logs" / "visualizer_recordings"


def vocal_band(history) -> float:
    """log1p of the PCM energy in ``VOCAL_BAND`` over the newest ``VOCAL_WINDOW`` samples; 0 without history."""
    import numpy as np

    if history is None:
        return 0.0
    pcm = np.frombuffer(history.pcm_f32le, dtype="<f4")[-VOCAL_WINDOW:]
    if len(pcm) < VOCAL_WINDOW:
        return 0.0
    power = np.abs(np.fft.rfft(pcm * np.hanning(VOCAL_WINDOW))) ** 2
    freqs = np.fft.rfftfreq(VOCAL_WINDOW, 1.0 / history.sample_rate)
    return float(np.log1p(power[(freqs >= VOCAL_BAND[0]) & (freqs <= VOCAL_BAND[1])].sum()))


def _recording_engine(rows: list):
    """A ``ProductionLaneEngine`` that appends (playing, vocal, *ENGINE_SIGNALS) for every frame it accepts."""
    from rendering.gl_programs.neon_terrain_reaction import reaction_band_energies
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine
    from widgets.spotify_visualizer.shockwave_frame_runtime import _voice_bands

    class RecordingEngine(ProductionLaneEngine):
        def accept_feature_frame(self, frame) -> bool:
            accepted = super().accept_feature_frame(frame)
            body = self.get_waveform_ribbon_body_bands()
            spectrum = self.get_pre_agc_analysis_spectrum()
            lanes = reaction_band_energies(spectrum) if spectrum else (0.0,) * 5
            bins = self.get_analysis_fft_bins()
            voice = _voice_bands(len(spectrum), bins) if spectrum and bins > 0 else ()
            loudness = self.get_musical_level()[0]
            rows.append((float(frame.playing), vocal_band(frame.capture_history), self.get_musical_intensity(),
                         loudness, body.mid, body.bass, body.high, *lanes,
                         sum(spectrum[band] for band in voice) / len(voice) if voice else 0.0))
            return accepted

    return RecordingEngine


def _front_speed(previous, current, dt: float) -> float:
    """Vertex Trace's pace (order a second): each front now matched to the nearest one behind it a frame ago."""
    steps = []
    for head, _depth in current:
        behind = [head - before for before, _ in previous if 0.0 <= head - before < 0.5]
        if behind:
            steps.append(min(behind))
    return sorted(steps)[len(steps) // 2] / dt if steps and dt > 0.0 else math.nan


def _neon_lake(frames, times):
    out = {"trace_speed": [math.nan], "sky_drift_rate": [math.nan]}
    for i in range(1, len(frames)):
        previous, current, dt = frames[i - 1].mode_state, frames[i].mode_state, times[i] - times[i - 1]
        out["trace_speed"].append(_front_speed(previous.terrain_trace, current.terrain_trace, dt))
        clock = current.animation_time - previous.animation_time
        sky = getattr(current, "sky_drift_time", None)
        out["sky_drift_rate"].append((sky - previous.sky_drift_time) / clock if sky is not None and clock > 0.0
                                     else math.nan)
    out["terrain_lanes"] = [sum(f.mode_state.terrain_bands) / 5.0 for f in frames]
    out["growth"] = [f.mode_state.terrain_forms[0] for f in frames]
    out["indents"] = [f.mode_state.terrain_forms[1] for f in frames]
    return out


def _fields(*names):
    def drives(frames, _times):
        return {name: [float(getattr(f.mode_state, name)) for f in frames] for name in names}
    return drives


#: mode -> drives(logical frames, their times in seconds) -> {name: one value per frame (nan: none that frame)}.
DRIVES = {
    "shockwave_grid": _neon_lake,
    "extruded_bubble": _fields("level", "drift", "emission", "stream_speed"),
    "sphere": _fields("size_pulse", "rotation_drive", "tracer_drive", "incoming_drive"),
    "waveform_ribbon": _fields("rotation_speed"),
    "concrete_rain": _fields("passage", "stir", "voice", "runoff"),
}


def track(mode: str, preset: int, clip_names, overrides: dict, recordings: Path):
    """{recording: {signal: array per frame}} (also ``t``, ``playing`` and ``vocal``) for ``mode``'s curated
    ``preset`` (1-based) with ``overrides``."""
    import numpy as np
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_frame import load_jsonl

    activation = resolve_visualizer_activation_payload({"mode": mode, f"preset_{mode}": preset - 1}, mode=mode)
    settings = {**activation.resolved_config, **overrides}
    result = {}
    for name in clip_names:
        clip = load_jsonl(recordings / f"{name}.jsonl")
        rows: list = []
        replayed = replay_clip(clip, mode, settings=settings, engine_class=_recording_engine(rows))
        frames = replayed["logical_series"]
        times = [(f.timestamp_us - clip.frames[0].timestamp_us) / 1e6 for f in clip.frames][:len(frames)]
        table = np.asarray(rows[:len(frames)], np.float64)
        signals = {"t": np.asarray(times), "playing": table[:, 0], "vocal": table[:, 1]}
        signals.update({key: table[:, 2 + i] for i, key in enumerate(ENGINE_SIGNALS)})
        signals.update({key: np.asarray(values, np.float64)
                        for key, values in DRIVES.get(mode, lambda *_: {})(frames, times).items()})
        result[name] = signals
        print(f"{name}: {len(frames)} frames, {times[-1]:.0f} s", flush=True)
    return result


def _seconds(t, values):
    import numpy as np

    out = []
    for start in np.arange(t[0], t[-1], 1.0):
        window = values[(t >= start) & (t < start + 1.0)]
        window = window[np.isfinite(window)]
        if len(window):
            out.append(window.mean())
        else:
            out.append(np.nan)
    return np.asarray(out)


def report(result: dict) -> str:
    """Per recording: each signal's r against the vocal band (1 s means, music only); pooled: spread and shares."""
    import numpy as np

    names = [key for key in next(iter(result.values())) if key not in ("t", "playing", "vocal")]
    lines = ["r against the vocal band (1 s means over music seconds)",
             f"{'recording':32}" + "".join(f"{name[:13]:>14}" for name in names)]
    pooled = {name: [] for name in names}
    rs = {name: [] for name in names}
    for clip, signals in result.items():
        music = (signals["playing"] > 0) & (signals["loudness"] > MUSIC_LOUDNESS)
        if music.sum() < 3:
            lines.append(f"{clip[:32]:32} (no music to score)")
            continue
        t = signals["t"][music]
        vocal = _seconds(t, signals["vocal"][music])
        row = f"{clip[:32]:32}"
        for name in names:
            values = signals[name][music]
            pooled[name].append(values[np.isfinite(values)])
            per_second = _seconds(t, values)
            keep = np.isfinite(per_second) & np.isfinite(vocal)
            r = (np.corrcoef(vocal[keep], per_second[keep])[0, 1]
                 if keep.sum() > 2 and np.std(per_second[keep]) > 0 else np.nan)
            rs[name].append(r)
            row += f"{r:+14.2f}"
        lines.append(row)
    lines.append(f"{'median':32}" + "".join(f"{np.nanmedian(rs[name]):+14.2f}" for name in names))
    lines.append(f"{'least':32}" + "".join(f"{np.nanmin(rs[name]):+14.2f}" for name in names))
    lines += ["", "spread over music frames, pooled: p5/p25/p50/p75/p95, share above 0.7, share below 0.2"]
    for name in names:
        values = np.concatenate(pooled[name]) if pooled[name] else np.array([])
        if not len(values):
            continue
        spread = "/".join(f"{np.percentile(values, p):.2f}" for p in (5, 25, 50, 75, 95))
        lines.append(f"{name:16} {spread:>32}  >0.7 {np.mean(values > 0.7):.2f}  <0.2 {np.mean(values < 0.2):.2f}")
    return "\n".join(lines)


def main() -> None:
    from tools import artifact_paths

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mode", required=True)
    parser.add_argument("--preset", type=int, default=1, help="curated preset, 1-based")
    parser.add_argument("--clips", help="recording names, comma separated (default: every recording)")
    parser.add_argument("--recordings", type=Path, help="the recordings folder (default: the working corpus)")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a setting override")
    parser.add_argument("--out", type=artifact_paths.evidence_arg, required=True)
    args = parser.parse_args()
    recordings = args.recordings or recordings_folder()
    names = (args.clips.split(",") if args.clips else sorted(path.stem for path in recordings.glob("*.jsonl")))
    overrides = {key: json.loads(value) for key, value in (item.split("=", 1) for item in args.set)}

    import numpy as np
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841  (the replay's Qt objects need one)
    result = track(args.mode, args.preset, names, overrides, recordings)
    text = report(result)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "vocal_tracking.txt").write_text(
        f"mode {args.mode} preset {args.preset} overrides {json.dumps(overrides, sort_keys=True)}\n\n{text}\n",
        encoding="utf-8")
    np.savez_compressed(args.out / "vocal_tracking.npz",
                        **{f"{clip}__{key}": values for clip, signals in result.items()
                           for key, values in signals.items()})
    print(text)


if __name__ == "__main__":
    main()
