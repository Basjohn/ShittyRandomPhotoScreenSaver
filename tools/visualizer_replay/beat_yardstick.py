"""Beat yardstick: does something move with the beat? A measuring tool, never a mark and never a gate.

You give it a line of movement (what a Visualizer mode did, or any values over time) and the places of the beats. It says:
  answered   of the beats, how many have a movement right after them that stands out from the movement between the beats;
  late       how long after the beat that movement comes (the mean, and the middle half);
  between    how large the largest movement between two beats is, as a share of the largest at a beat.
Beside every figure: how many beats and seconds were counted, how sure the beat places are, what chance alone gives, and
a 95% interval. Where nothing may be said it gives no figure and says what was seen instead. It lists no preset, passes
and fails nothing and ranks nothing.

  make the made songs:   python -m tools.visualizer_replay.beat_yardstick songs --out <evidence dir>
  record a mode's move:  ... record --mode bubble --song steady120 --out <evidence dir>   (or --clip <recording.jsonl>)
  measure a line:        ... measure <line.npz> --beats <beats.json>
  compare two lines:     ... compare <earlier.npz> <now.npz> --beats <beats.json>
  bass or kick:          ... bass --out <evidence dir>

A line is an .npz with ``t`` (seconds, rising), ``values`` (one number a frame, or a row of them, each meaning the same in
every frame) and, if you like, ``what`` it is, in words. Beats are JSON: {"beats": [seconds], "confidence": 0..1 or one per
beat, "source": "where they come from"}. Nobody knows where the beats are: leave the list empty. A map with a hole in it
is refused until single stretches can be measured.

What "visible" means comes from the data. A beat is answered when the movement in its window peaks at 1.5 times what the
calmer of the eight stretches between beats before it and of the eight after it reach, and above what moved in the 30 ms
before the window: an answer rises, the tail of an earlier movement is none. Nor is a speck: what stays below a tenth of
the largest movement in the 16 beats before, or in the 16 after. So a line may move between the beats as well,
even in half of the stretches, and a loud passage is compared with itself. Where more than one beat in ten moves like an
answer and still does not stand out there is no share. The window is 100 ms wide around the delay the line shows on the
whole, looked for from -40 ms to 200 ms (never past 0.4 of a beat: later than that is another beat's); an answer up to
60 ms outside is hinted at. Chance is the same measurement, delay search and all, against as many beats at random places.

How far it can be trusted is counted by ``beat_yardstick_odds`` on made lines. The intervals hold the truth about 95 times
in 100 when each beat is answered or not by itself. When the answers come in long stretches they are wider and still hold
it less often (45 to 99); wherever the line shows such stretches, or has too few beats to show them, a sentence says so.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

MIN_BEATS = 16
CLOSEST_S = 0.24          # beats nearer than this leave no time between them to compare with
HOLE = 1.8                # a step between beats this many times the steps around it is a hole in the map
GRID_S = 0.005
EARLY_S, LATE_S = -0.04, 0.20
JUST_PAST_S = 0.06        # how far outside those limits an answer is still hinted at
HALF_WINDOW_S, HALF_POINTS = 0.05, 10
LEAD = 6                  # grid points (30 ms) before the window that an answer must stand above
FADES, GATHERS = 20, 10   # grid points (100 and 50 ms) after a window and before the next that count as neither: an
                          # answer also dies away, and a swelling one gathers; at most half of a short stretch
NEAR = 8                  # with how many stretches between beats a beat is compared, before it and after it
STANDS_OUT = 1.5          # an answer is this many times what the calmer of those stretches reach
FAINT = 0.1               # and at least this share of the largest movement in the 16 beats on either side
DOUBT = 0.10              # no share when more beats than this move like an answer and still do not stand out
STEADY = 0.5              # the tempo is called steady when an even clock can stand at this share of the beats
SURE_FROM = 25            # fewer beats than this of their own, and the intervals are too narrow (measured)
FEW = 40                  # fewer beats than this cannot show whether the answers come in stretches (measured)
TURNS = 10                # nor can a line that changes between answered and not fewer times than this (measured)
DRAWS = 300


def movement(t, values) -> np.ndarray:
    """How fast the line changes at each frame: the mean over its columns of the change a second (0 at the first)."""
    values = np.asarray(values, np.float64)
    if values.ndim == 1:
        values = values[:, None]
    return np.concatenate(([0.0], np.abs(np.diff(values, axis=0)).mean(1) / np.diff(np.asarray(t, np.float64))))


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
        # the movement where it rises above all of the 30 ms before; what only dies away is no movement of its own
        before = sliding_window_view(np.concatenate((np.full(LEAD, self.g[0]), self.g[:-1])), LEAD).max(1)
        self.rises = np.where(self.g > before, self.g, 0.0)
        self.smooth = np.convolve(self.g, np.bartlett(2 * HALF_POINTS + 1), "same")

    def index(self, seconds) -> np.ndarray:
        return np.rint((np.asarray(seconds) - self.start) / GRID_S).astype(int)


def _latest(beats) -> float:
    return min(LATE_S, 0.4 * float(np.median(np.diff(beats))))


def _large(peaks: np.ndarray) -> np.ndarray:
    """For each beat the largest of ``peaks`` in the 16 beats before it or in the 16 after it, whichever is smaller."""
    large = sliding_window_view(peaks, min(2 * NEAR, len(peaks))).max(1)
    after = np.minimum(np.arange(len(peaks)), len(large) - 1)
    return np.minimum(large[after], large[np.maximum(after - 2 * NEAR, 0)])


def _score(line: _Line, beats: np.ndarray, early: float, late: float) -> dict:
    """One measurement of ``line`` against ``beats`` (all inside it), the answer looked for from ``early`` to ``late``."""
    last = len(line.g) - 1
    lags = np.arange(early, late + 1e-9, GRID_S)
    at = line.index(beats)[:, None] + line.index(line.start + lags)[None, :]
    seen = line.smooth[np.clip(at, 0, last)]           # each beat has one vote, however loud it is
    lag = float(lags[np.argmax((seen / (seen.mean(1, keepdims=True) + 1e-12)).sum(0))])
    low, high = max(early, lag - HALF_WINDOW_S), min(late, lag + HALF_WINDOW_S)
    width = int(round((high - low) / GRID_S)) + 1
    starts = np.clip(line.index(beats) + int(round(low / GRID_S)), 0, last)
    windows = np.minimum(starts[:, None] + np.arange(width)[None, :], last)
    peaks = line.g[windows].max(1)
    # what each stretch between two beats reaches, and what the calmer of them do before and after each beat (the second
    # calmest of eight): a movement in half of them does not hide the answers. The side that moves more counts, so
    # where a loud passage begins its restlessness is no answer
    room = np.maximum(0, np.diff(starts) - width)
    opens = np.minimum(starts[:-1] + width + np.minimum(FADES, room // 3), last - 1)
    closes = np.clip(starts[1:] - np.minimum(GATHERS, room // 6), opens + 1, last)
    rests = np.maximum.reduceat(line.rises, np.stack((opens, closes), 1).ravel())[::2]
    near = min(NEAR, len(rests))
    calm = np.sort(sliding_window_view(rests, near), axis=1)[:, 1]
    after = np.minimum(np.arange(len(beats)), len(calm) - 1)
    level = STANDS_OUT * np.maximum(calm[after], calm[np.maximum(after - near, 0)])
    # an answer rises: what only dies away from a movement just before the window is not one
    lead = line.g[np.maximum(starts[:, None] - np.arange(1, LEAD + 1)[None, :], 0)].max(1)
    # where a line is almost still anything stands out: an answer is no speck beside the line's large movements either
    level = np.maximum(level, FAINT * _large(np.maximum.reduceat(line.g, starts)))
    stands_out = peaks > level + 1e-9 * (1.0 + level)
    return {"answered": stands_out & (peaks > lead), "stands_out": stands_out, "peaks": peaks, "rests": rests,
            "low": low, "high": high}


def _chance(line: _Line, beats: np.ndarray, seed: int) -> np.ndarray:
    """The shares the same measurement gives, delay search and all, against as many beats at random places."""
    rng = np.random.default_rng(seed)
    gap = 0.6 * float(np.median(np.diff(beats)))
    room = max(0.0, float(beats[-1] - beats[0]) - gap * (len(beats) - 1))
    places = (beats[0] + np.sort(rng.uniform(0.0, room, len(beats))) + gap * np.arange(len(beats)) for _ in range(DRAWS))
    return np.array([_score(line, at, EARLY_S, _latest(at))["answered"].mean() for at in places])


def _missed(real: dict) -> np.ndarray:
    """Beats that do not stand out although they move at least half as much as the answers nearest to them."""
    yes, peaks = np.flatnonzero(real["answered"]), real["peaks"]
    size = [np.median(peaks[yes[np.argsort(np.abs(yes - i), kind="stable")[:8]]]) for i in range(len(peaks))]
    return ~real["stands_out"] & (peaks >= 0.5 * np.array(size))


def _even_clock(beats: np.ndarray) -> float:
    """The largest share of the beats that an even clock at about their pace can stand within 50 ms of."""
    paces = float(np.median(np.diff(beats))) * np.linspace(0.98, 1.02, 2 * len(beats) + 1)[:, None]
    turns = beats[None, :] / paces
    return float(max((np.abs((turns - phase + 0.5) % 1.0 - 0.5) * paces <= HALF_WINDOW_S).mean(1).max()
                     for phase in np.arange(0.0, 1.0, 0.05)))


# ------------------------------------------------------------------------------------------------ the intervals

def _alike(values) -> float:
    """How many beats in a row may say no more than one alone: 1 when each is its own, more when they come in stretches."""
    x, n = np.asarray(values, np.float64) - np.mean(values), len(values)
    if n < 3 or not (x * x).sum() > 1e-20:
        return 1.0
    step = float((x[1:] * x[:-1]).sum() / (x * x).sum())
    # few beats hide some of it (the first part), and how much of it is there is itself uncertain (the second)
    step = float(np.clip(step + (1.0 + 3.0 * step) / n + np.sqrt(max(0.0, 1.0 - step * step) / n), 0.0, 0.95))
    return (1.0 + step) / (1.0 - step)


def _share_interval(answered) -> tuple:
    """Wilson's interval, counting only as many beats as say something of their own."""
    n, p = len(answered) / _alike(answered), float(np.mean(answered))
    middle, half = p + 1.96 ** 2 / (2 * n), 1.96 * np.sqrt(p * (1 - p) / n + 1.96 ** 2 / (4 * n * n))
    return float((middle - half) / (1 + 1.96 ** 2 / n)), float((middle + half) / (1 + 1.96 ** 2 / n))


def _mean_reach(values) -> float:
    """How far a mean may lie from the truth, to either side."""
    n = len(values) / _alike(values)
    return float((1.96 + 2.4 / n) * np.std(values) / np.sqrt(n))


def _hidden(stamps: np.ndarray) -> float:
    """How far a mean delay may be off because frames are all there is: half a frame when the delay is always the same,
    next to nothing when it wanders by a frame or more (it then falls on every part of one)."""
    frame = float(np.median(stamps[1] - stamps[0]))
    wander = max(0.0, float(np.var(stamps.mean(0))) - frame ** 2 / 12)
    return 0.5 * frame * float(np.exp(-2 * np.pi ** 2 * wander / frame ** 2))


def _between(real: dict) -> tuple:
    """The largest movement between two beats as a share of the largest at a beat, and what each beat adds to its error."""
    at, rests = real["peaks"][:-1], real["rests"]
    share = float(rests.mean() / at.mean())
    return share, (rests - share * at) / at.mean()


# ---------------------------------------------------------------------------------------------- the measurement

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


def _wrong_line(t, values) -> str:
    if not np.isfinite(np.asarray(values, np.float64)).all():
        return "the line has figures that come and go; each must mean the same in every frame"
    return "" if (np.diff(np.asarray(t, np.float64)) > 0).all() else "the line's time does not rise from frame to frame"


def _wrong_map(beats) -> str:
    if len(beats) < MIN_BEATS:
        return f"too few beats ({len(beats)}; it takes {MIN_BEATS})"
    steps = np.diff(beats)
    if np.median(steps) < CLOSEST_S:
        return f"the beats stand too close together (it takes {CLOSEST_S * 1000:.0f} ms) to see what moves between them"
    for i, step in enumerate(steps):
        if step > HOLE * np.median(np.concatenate((steps[max(0, i - 4):i], steps[i + 1:i + 5]))):
            return (f"the beat map has a hole, {beats[i]:.1f} to {beats[i + 1]:.1f} s: what moves there would count as movement "
                    "between beats. Whole maps only, until single stretches can be measured")
    return ""


def measure(t, values, beats, confidence=None, *, seed: int = 1) -> dict:
    """The figures for one line, or ``{"figures": False, "why": ...}`` when none may be given."""
    beats, sure = _known(beats, confidence)
    out = {"figures": False, "beats": 0, "seconds": 0.0,
           "confidence": None if sure is None or not len(sure) else float(sure.mean())}
    if not len(beats):
        return out | {"why": "no known beats"}
    wrong = _wrong_line(t, values)
    if wrong:
        return out | {"why": wrong}
    line = _Line(t, values)
    inside = (beats + EARLY_S >= line.t[0]) & (beats + LATE_S <= line.t[-1])
    beats = beats[inside]
    out["beats"] = len(beats)
    if sure is not None:
        out["confidence"] = float(sure[inside].mean()) if len(beats) else None
    wrong = _wrong_map(beats)
    if wrong:
        return out | {"why": wrong}
    late = _latest(beats)
    real = _score(line, beats, EARLY_S, late)
    answered, share = real["answered"], float(real["answered"].mean())
    chance = _chance(line, beats, seed)
    out |= {"seconds": round(float(beats[-1] - beats[0]), 1), "looked_ms": (round(EARLY_S * 1000), round(late * 1000)),
            "chance_share": float(chance.mean()), "chance_share_high": float(np.percentile(chance, 95))}
    if share <= out["chance_share_high"] + 1e-9:
        for near in ((late, late + JUST_PAST_S), (EARLY_S - JUST_PAST_S, EARLY_S)):
            past = _score(line, beats, *near)
            if past["answered"].mean() > out["chance_share_high"] + 1e-9:
                out |= {"past_share": float(past["answered"].mean()),
                        "past_ms": float(_delays(line, beats, past).mean() * 1000)}
                break
        why = "no answer between {} and {} ms stands out from the movement between the beats".format(*out["looked_ms"])
        if real["peaks"][:-1].any():
            why += f", whose largest is {_between(real)[0]:.2f} times the largest at a beat"
        return out | {"why": why}
    missed = _missed(real)
    if missed.mean() > DOUBT:
        return out | {"why": f"the line moves about as much between the beats as at them: {missed.mean():.0%} of the beats "
                             "move like an answer and do not stand out, so a share would be wrong"}
    stamps = _delays(line, beats, real)
    delays = stamps.mean(0) * 1000
    delay_reach = _mean_reach(delays) + 1000 * _hidden(stamps)
    between, errors = _between(real)
    return out | {
        "figures": True, "why": "", "counted_ms": (round(real["low"] * 1000), round(real["high"] * 1000)), "share": share,
        "share_interval": (_share_interval(answered)[0], _share_interval(answered | missed)[1]),
        "own_beats": len(answered) / _alike(answered), "turns": int(np.count_nonzero(np.diff(answered))),
        "answered": answered, "stamps": stamps,
        "delay_ms": float(delays.mean()),
        "delay_middle_half_ms": tuple(float(v) for v in np.percentile(delays, (25, 75))),
        "delay_interval_ms": (float(delays.mean()) - delay_reach, float(delays.mean()) + delay_reach),
        "between": between, "between_errors": errors, "even_clock": _even_clock(beats),
        "between_interval": (max(0.0, between - _mean_reach(errors)), between + _mean_reach(errors))}


def _delays(line: _Line, beats: np.ndarray, real: dict) -> np.ndarray:
    """For each answered beat the delay of its largest movement: of the frame before it, and of the frame that shows it."""
    low, high = beats + real["low"] - GRID_S, beats + real["high"] + GRID_S
    first, end = np.searchsorted(line.t, low), np.searchsorted(line.t, high, "right")
    out = []
    for a, b, beat, yes in zip(first, end, beats, real["answered"]):
        if yes:
            shown = max(1, a + int(np.argmax(line.m[a:b])) if b > a else a)
            out.append((line.t[shown - 1] - beat, line.t[shown] - beat))
    return np.array(out).T


def describe(result: dict, source: str = "", what: str = "") -> str:
    confidence = result["confidence"]
    head = (f"{'line: ' + what + chr(10) if what else ''}beats counted {result['beats']}, seconds {result['seconds']}, "
            f"confidence of the beat places {'not stated' if confidence is None else format(confidence, '.2f')}"
            f"{' (' + source + ')' if source else ''}")
    chance = (f"by chance {result['chance_share']:.0%}, up to {result['chance_share_high']:.0%}"
              if "chance_share" in result else "")
    if not result["figures"]:
        text = f"{head}\nNo figure: {result['why']}{' (' + chance + ')' if chance else ''}."
        if "past_ms" in result:
            text += (f"\nBut {result['past_share']:.0%} of the beats have one about {result['past_ms']:.0f} ms from them, just "
                     "outside what is looked at: an answer that comes too late or too early, or another beat's.")
        return text
    low, high = result["share_interval"]
    d_low, d_high = result["delay_interval_ms"]
    half = result["delay_middle_half_ms"]
    b_low, b_high = result["between_interval"]
    lines = [
        head,
        f"answered {result['share']:.0%} of beats (95% interval {low:.0%} to {high:.0%}); {chance}",
        f"late by {result['delay_ms']:.0f} ms (95% interval {d_low:.0f} to {d_high:.0f}), middle half {half[0]:.0f} to "
        f"{half[1]:.0f} ms; counted from {result['counted_ms'][0]} to {result['counted_ms'][1]} ms",
        f"the largest movement between two beats is {result['between']:.2f} times the largest at a beat (95% interval "
        f"{b_low:.2f} to {b_high:.2f})"]
    if result["beats"] < FEW:
        lines.append("So few beats cannot show whether the answers come in long stretches. If they do, the intervals hold "
                     "the truth only 45 to 90 times in 100.")
    elif result["own_beats"] < SURE_FROM:
        lines.append(f"The answers come in long stretches: these {result['beats']} beats say no more than about "
                     f"{result['own_beats']:.0f} would that are each answered or not by themselves. The intervals allow for it, "
                     "and still hold the truth only 70 to 95 times in 100.")
    elif result["turns"] < TURNS:
        rare = "un" if result["share"] > 0.5 else ""
        lines.append(f"Too few beats are {rare}answered to show whether those come in long stretches. If they do, the intervals hold "
                     "the truth only about 70 times in 100.")
    if result["even_clock"] >= STEADY:
        lines.append(f"The tempo is steady: something that hears nothing and runs on its own clock at this pace can stand at "
                     f"{result['even_clock']:.0%} of these beats. Only a song whose tempo changes tells the two apart.")
    return "\n".join(lines)


def compare(earlier: tuple, now: tuple, beats, confidence=None, *, seed: int = 1) -> dict:
    """``now`` less ``earlier`` (each ``(t, values)``) on the beats both lines hold: paired differences, 95% intervals."""
    beats = np.asarray(beats, np.float64)
    both = (beats + EARLY_S >= max(earlier[0][0], now[0][0])) & (beats + LATE_S <= min(earlier[0][-1], now[0][-1]))
    sure = None if confidence is None else np.broadcast_to(np.asarray(confidence, np.float64), beats.shape)[both]
    a, b = (measure(*line[:2], beats[both], sure, seed=seed) for line in (earlier, now))
    out = {"earlier": a, "now": b, "figures": a["figures"] and b["figures"]}
    if not out["figures"]:
        return out
    step = b["answered"].astype(float) - a["answered"]
    # two beats more, one for each side (Bonett and Price), so that few changed beats do not look certain
    n = len(step) + 2
    reach = 1.96 * np.sqrt(((step ** 2).sum() + 2 - step.sum() ** 2 / n) / n * _alike(step) / n)
    errors = b["between_errors"] - a["between_errors"]
    out |= {"beats": len(step), "share": float(step.mean()),
            "share_interval": (float(step.sum() / n - reach), float(step.sum() / n + reach)),
            "between": b["between"] - a["between"], "delay_ms": None}
    # frames that stand elsewhere catch a jump at another height (measured); two replays of one recording share theirs
    reach = _mean_reach(errors) + (0.0 if np.array_equal(earlier[0], now[0]) else 0.02)
    out["between_interval"] = (out["between"] - reach, out["between"] + reach)
    known = a["answered"] & b["answered"]
    if known.sum() >= 6:
        first, second = a["stamps"][:, known[a["answered"]]], b["stamps"][:, known[b["answered"]]]
        later = (second - first).mean(0) * 1000
        reach = _mean_reach(later) + 1000 * (_hidden(first) + _hidden(second))
        out |= {"delay_ms": float(later.mean()), "delay_interval_ms": (float(later.mean()) - reach, float(later.mean()) + reach)}
    return out


def _told(interval: tuple) -> str:
    return "cannot be told apart" if interval[0] <= 1e-9 and interval[1] >= -1e-9 else "a real difference on these beats"


def describe_comparison(result: dict, source: str = "", what: tuple = ("", "")) -> str:
    a, b = result["earlier"], result["now"]
    text = f"EARLIER\n{describe(a, source, what[0])}\n\nNOW\n{describe(b, source, what[1])}\n\nNOW LESS EARLIER\n"
    if not result["figures"]:
        if a["figures"]:
            return text + f"EARLIER {a['share']:.0%} of the beats were answered, NOW there is no figure: {b['why']}."
        if b["figures"]:
            return text + f"EARLIER there was no figure: {a['why']}. NOW {b['share']:.0%} of the beats are answered."
        return text + "No figure on either side."
    low, high = result["share_interval"]
    m_low, m_high = result["between_interval"]
    delay = "too few beats are answered in both"
    if result["delay_ms"] is not None:
        d_low, d_high = result["delay_interval_ms"]
        delay = (f"{result['delay_ms']:+.0f} ms (95% interval {d_low:+.0f} to {d_high:+.0f}): "
                 f"{_told(result['delay_interval_ms'])}")
    return text + "\n".join((
        f"on {result['beats']} beats",
        f"answered {result['share'] * 100:+.0f} points (95% interval {low * 100:+.0f} to {high * 100:+.0f}): "
        f"{_told(result['share_interval'])}",
        f"late by {delay}",
        f"movement between beats {result['between']:+.2f} (95% interval {m_low:+.2f} to {m_high:+.2f}): "
        f"{_told(result['between_interval'])}"))


# ------------------------------------------------------------------------------------------------- recordings

def _covered(records, stride: int, radius: int, alpha: int) -> tuple:
    return (sum(r * r * a for r, a in zip(records[radius::stride], records[alpha::stride])),)


def _whole(frame) -> tuple:
    from tools.visualizer_replay.driver import mode_output

    return tuple(mode_output(frame))


def _sphere(frame) -> tuple:
    s = frame.mode_state
    return (*s.section_drives, s.size_pulse, s.rotation_drive, s.tracer_drive, s.incoming_drive, s.incoming_density)


def _neon_lake(frame) -> tuple:
    from rendering.gl_programs.shockwave_grid_program import SHOCKWAVE_DECAY

    return (sum(strength * np.exp(-age / SHOCKWAVE_DECAY) for age, _x, _z, strength in frame.mode_state.events),)


def _concrete_rain(frame) -> tuple:
    from widgets.spotify_visualizer.concrete_rain_frame_runtime import strike_life

    s = frame.mode_state
    hits = sum(abs(size) * max(0.0, 1.0 - age / strike_life(abs(size)))
               for size, age in zip(s.strikes[2::4], s.strikes[3::4]))
    return (s.loud, s.runoff, s.stir, s.voice, s.window, s.surge, s.glitter, *s.flares, *s.past[:2], hits)


#: What each mode is read by, in words and as figures of one frame. Each figure means the same in every frame: a record
#: that lists what is alive (bubbles, waves, hits) is read by all of it together, for its places change hands.
READ_BY = {
    "bubble": ("the area all its bubbles cover", lambda f: _covered(f.mode_state.positions, 4, 2, 3)),
    "extruded_bubble": ("the area all its bubbles cover", lambda f: _covered(f.mode_state.bubbles, 8, 3, 4)),
    "shockwave_grid": ("the strength of all its waves together, each dying away as the water lets it", _neon_lake),
    "concrete_rain": ("its weather, voice, windows, lamps and road, and all hits on the road together, each less as it ages",
                      _concrete_rain),
    "sphere": ("its zones, size, spin, tracer and what flies in, without the blocks in flight", _sphere),
    **{mode: ("its whole output", _whole)
       for mode in ("spectrum", "extruded_spectrum", "oscilloscope", "devcurve", "waveform_ribbon")},
}


def figures_of(series, mode: str) -> tuple:
    """``(first, rows)``: the figures ``mode`` is read by, from the first frame on that has them all."""
    if mode not in READ_BY:
        raise ValueError(f"{mode} names no figures that mean the same in every frame (READ_BY), so its record cannot be measured")
    rows = [READ_BY[mode][1](frame) for frame in series]
    first = next((i for i, row in enumerate(rows) if len(row) == len(rows[-1])), 0)
    if first > 90 or any(len(row) != len(rows[-1]) for row in rows[first:]):
        raise ValueError(f"{mode}'s figures come and go in this recording; each must mean the same in every frame (READ_BY)")
    return first, np.array(rows[first:], np.float64)


def record_mode(clip, mode: str, preset: int | None = None) -> tuple:
    """``(t, values)``: what ``mode`` did on ``clip`` (``READ_BY``), every lane from production analysis of the clip's
    sound. At the mode's default settings, or its curated ``preset`` (1-based)."""
    from core.settings.visualizer_presets import resolve_visualizer_activation_payload
    from tools.visualizer_replay.driver import replay_clip
    from widgets.spotify_visualizer.feature_replay import ProductionLaneEngine

    section = {"mode": mode} if preset is None else {"mode": mode, f"preset_{mode}": preset - 1}
    settings = resolve_visualizer_activation_payload(section, mode=mode).resolved_config
    series = replay_clip(clip, mode, settings=settings, engine_class=ProductionLaneEngine)["logical_series"]
    first, values = figures_of(series, mode)
    start = clip.frames[0].timestamp_us
    return np.array([(f.timestamp_us - start) / 1e6 for f in clip.frames][first:len(series)]), values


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

def save_line(path: Path, t, values, what: str = "") -> None:
    np.savez_compressed(path, t=t, values=values, what=what)


def load_line(path) -> tuple:
    """``(t, values, what the line is)``."""
    with np.load(path) as data:
        return data["t"], data["values"], str(data["what"]) if "what" in data else ""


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
    record.add_argument("--mode", required=True, choices=sorted(READ_BY))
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
        t, values, what = load_line(args.line)
        print(describe(measure(t, values, known["beats"], known["confidence"]), known["source"], what))
        return
    if args.command == "compare":
        known = read_beats(args.beats)
        earlier, now = load_line(args.earlier), load_line(args.now)
        print(describe_comparison(compare(earlier, now, known["beats"], known["confidence"]), known["source"],
                                  (earlier[2], now[2])))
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
        save_line(path, *record_mode(clip, args.mode, args.preset),
                  f"{args.mode}, {f'preset {args.preset}' if args.preset else 'default settings'}, on {clip.name}, read by "
                  f"{READ_BY[args.mode][0]}")
        print(path)
    else:
        lines = ["made songs, a snare on every second kick; onsets the analysis found, by kind: events, on a placed kick, on a "
                 "bass note, elsewhere"]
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
