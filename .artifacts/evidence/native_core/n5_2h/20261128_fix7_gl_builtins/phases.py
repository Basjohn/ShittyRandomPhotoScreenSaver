"""Per run: the longest render-thread frame in its first 300 ms, split by Quick's phases (ms)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools import live_check_transition_session as s  # noqa: E402
from tools.frame_trace_report import EVENT_NAMES  # noqa: E402

PHASES = ["quick_before_frame_begin", "quick_before_synchronizing", "quick_after_synchronizing",
          "quick_before_rendering", "quick_before_render_pass_recording", "quick_after_render_pass_recording",
          "quick_after_rendering"]
ids = {v: k for k, v in EVENT_NAMES.items()}
events = s.read_trace_events(Path(sys.argv[1]))
for run_id, w in sorted(s.cut_windows(events).items()):
    begin, screen = w["begin_ns"], w["screen"]
    frames, cur, prev_end = [], {}, begin
    for ts, event, scr, rev, aux in events:
        if scr != screen or ts < begin - 1_000_000 or ts > begin + 300_000_000:
            continue
        name = EVENT_NAMES.get(event)
        if name == PHASES[0]:
            cur = {name: ts}
        elif name in PHASES and cur:
            cur[name] = ts
            if name == PHASES[-1]:
                frames.append((prev_end, cur))
                prev_end, cur = ts, {}
    if not frames:
        print(run_id, "no frames")
        continue
    gap_start, worst = max(frames, key=lambda f: f[1][PHASES[-1]] - f[0])
    gap = (worst[PHASES[-1]] - gap_start) / 1e6
    parts = [f"idle {(worst[PHASES[0]] - gap_start) / 1e6:.1f}"]
    for a, b in zip(PHASES, PHASES[1:]):
        if a in worst and b in worst:
            parts.append(f"{a.replace('quick_', '')}->{(worst[b] - worst[a]) / 1e6:.1f}")
    at = (gap_start - begin) / 1e6
    print(f"run {run_id:3d} worst frame {gap:6.1f} ms (from {at:6.1f} ms after open): " + ", ".join(parts))
