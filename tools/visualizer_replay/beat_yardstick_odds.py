"""How far the beat yardstick can be trusted: counts over many made lines whose truth is known. Nothing here is a test.

  python -m tools.visualizer_replay.beat_yardstick_odds cases      what it says of each kind of line (ten tries each)
  ... chance     lines that answer nothing: how often it gives a figure all the same
  ... intervals  how often a 95% interval holds the truth, with few beats, with many, and in long stretches
  ... equal      how often ``compare`` calls two equal lines different, and how small a change it finds

Run it again when a rule of the yardstick changes, and keep the figures (``--tries`` fewer for a quick look). ``--yard
FILE`` counts for another version of the tool, for a table of before and after. A minute or two each on four processes.
"""
from __future__ import annotations

import argparse
import importlib.util
from multiprocessing import Pool
from pathlib import Path

import numpy as np

FPS, LONG = 90.0, 30.0
LATE = 0.08               # the planted delay of the counts
yard = None


def _load(path: str, draws: int) -> None:
    global yard
    spec = importlib.util.spec_from_file_location("counted_yard", path)
    yard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(yard)
    yard.DRAWS = draws


def times(seconds=LONG, phase=0.0):
    return phase + np.arange(0.0, seconds, 1.0 / FPS)


def beats_at(bpm=120.0, seconds=LONG):
    return np.arange(0.5, seconds - 0.4, 60.0 / bpm)


def jumps(t, places, rng, size=1.0, noise=0.01, rise=0.0, decay=0.08):
    """A jump (or a swell of ``rise`` seconds) at each place that dies away, over noise. ``size``: one, or one each."""
    line = noise * rng.random(len(t))
    for place, height in zip(places, np.broadcast_to(size, (len(places),))):
        if rise:
            up = (t >= place) & (t < place + rise)
            line[up] += height * 0.5 * (1 - np.cos(np.pi * (t[up] - place) / rise))
        on = t >= place + rise
        line[on] += height * np.exp(-(t[on] - place - rise) / decay)
    return line


T, B = times(), beats_at()


def off_beats(r, share, size=1.0, vary=0.1):
    """Every beat answered, and ``share`` of the half beats too, ``size`` times as large."""
    half = B[r.random(len(B)) < share] + 0.25
    sizes = np.r_[np.ones(len(B)), np.full(len(half), size)] * r.normal(1, vary, len(B) + len(half)).clip(0.2)
    return jumps(T, np.r_[B, half] + 0.05, r, size=sizes)


def loud_half(r, loud, off):
    """Every beat answered, the second half ``loud`` times as large, and a movement ``off`` as large half a beat later."""
    size = np.where(B < 15, 1.0, loud)
    return jumps(T, np.r_[B + 0.05, B + 0.3], r, size=np.r_[size, off * size])


def waves(r, lives):
    """A list of waves as a mode's record holds it: one is born 50 ms after each beat and leaves ``lives`` seconds later."""
    size = r.uniform(0.4, 1.0, len(B))
    rows = [[s for b, s in zip(B, size) if b + 0.05 <= t < b + 0.05 + lives] for t in T]
    out = np.full((len(T), max(map(len, rows))), np.nan)
    for i, row in enumerate(rows):
        out[i, :len(row)] = row
    return out


def hole(r, share, loud):
    """Every beat answered, the middle ``share`` of the map unknown and ``loud`` times as large there."""
    unknown = np.abs(B - 15) < 15 * share
    return jumps(T, B + 0.05, r, size=np.where(unknown, loud, 1.0)), B, np.where(unknown, 0.0, 1.0)


def same_spectrum(line, rng):
    spectrum = np.fft.rfft(line)
    turn = np.exp(2j * np.pi * rng.random(len(spectrum)))
    turn[0] = 1
    return np.fft.irfft(spectrum * turn, len(line))


def cases() -> dict:
    """name -> (the true share in words, the line). A line is ``values`` on T and B, or (values, beats, confidence)."""
    out = {}
    for share in (0, 20, 30, 40, 50, 60, 70, 80, 100):
        out[f"all beats and {share}% of the half beats"] = (
            "100%" if share < 100 else "none to give", lambda r, s=share / 100: off_beats(r, s))
    for size in (0.5, 0.7, 0.9):
        out[f"all beats, every half beat {size:.0%} as large"] = ("100%", lambda r, s=size: off_beats(r, 1.0, s, 0.0))
    out["all beats and half beats, sizes vary by 30%"] = ("none to give", lambda r: off_beats(r, 1.0, 1.0, 0.3))
    for loud, off in ((3, 0.5), (5, 0.3), (10, 0.2)):
        out[f"all beats, loud half x{loud}, half beats {off}"] = ("100%", lambda r, x=loud, o=off: loud_half(r, x, o))
    for noise in (0.3, 0.5, 0.7, 1.0, 1.5):
        out[f"all beats, in noise {noise} as large"] = ("100%", lambda r, n=noise: jumps(T, B + 0.05, r, noise=n))
    out["beats 2 and 4"] = ("49%", lambda r: jumps(T, B[1::2] + 0.05, r))
    for every in (4, 6, 8, 10):
        out[f"every {every}th beat"] = (f"{len(B[::every]) / len(B):.0%}", lambda r, e=every: jumps(T, B[::e] + 0.05, r))
    out["every 4th beat, in noise 0.3"] = ("25%", lambda r: jumps(T, B[::4] + 0.05, r, noise=0.3))
    out["every 4th beat, over a slow sway"] = (
        "25%", lambda r: np.sin(2 * np.pi * T / r.uniform(4, 9)) + jumps(T, B[::4] + 0.05, r, size=0.3, noise=0.0))
    for rise in (100, 200, 300):
        out[f"all beats, swelling for {rise} ms"] = (
            "100%", lambda r, s=rise / 1000: jumps(T, B, r, rise=s, noise=0.002, decay=0.15))
    for ms in (-60, -40, 0, 195, 205, 220, 250):
        out[f"all beats at {ms} ms"] = ("100%" if -41 < ms < 201 else "outside", lambda r, s=ms / 1000: jumps(T, B + s, r))
    for ms in (30, 50):
        out[f"all beats at 80 ms, wandering by {ms} ms"] = (
            "100%", lambda r, s=ms / 1000: jumps(T, B + (LATE + r.normal(0, s, len(B))).clip(-0.04, 0.2), r))
    out["map at double tempo"] = ("50%", lambda r: (jumps(T, B + 0.05, r), beats_at(240), 1.0))
    for lives in (1.6, 1.75):
        out[f"a list of waves, each living {lives} s"] = ("100% at 50 ms", lambda r, s=lives: waves(r, s))
    for share, loud in ((0.02, 1), (0.2, 3), (0.5, 1), (0.5, 3)):
        out[f"all beats, hole of {share:.0%} in the map, x{loud} in it"] = ("100%", lambda r, s=share, x=loud: hole(r, s, x))
    return out


def said(rows) -> str:
    told = [r for r in rows if r["figures"]]
    if not told:
        why = sorted({r["why"].split(":")[0].split(", whose")[0] for r in rows})
        past = [r["past_ms"] for r in rows if "past_ms" in r]
        return f"0/{len(rows)}  {why}" + (f"; hint at {np.median(past):.0f} ms in {len(past)}" if past else "")

    def middle(key, i=None):
        return float(np.median([r[key] if i is None else r[key][i] for r in told]))
    return (f"{len(told)}/{len(rows)}  {middle('share'):.0%} ({middle('share_interval', 0):.0%} to "
            f"{middle('share_interval', 1):.0%}), from {min(r['share'] for r in told):.0%}; late {middle('delay_ms'):.0f} "
            f"({middle('delay_interval_ms', 0):.0f} to {middle('delay_interval_ms', 1):.0f}); between {middle('between'):.2f}")


def case(job):
    name, seed = job
    line = cases()[name][1](np.random.default_rng(seed + 300))
    values, beats, sure = line if isinstance(line, tuple) else (line, B, 1.0)
    return name, yard.measure(T, values, beats, sure, seed=seed)


# ---------------------------------------------------------------------------------------------- nothing answered

SILENT = ("white noise", "smooth noise", "random jumps", "a quarter as many jumps", "the jumps' spectrum",
          "busy in one third", "follows slow loudness", "own clock at 120", "own clock at 121")


def silent(job):
    kind, n, seed = job
    r = np.random.default_rng([7, seed])
    seconds = 0.5 * n + 0.9
    t, b = times(seconds), beats_at(120, seconds)
    if kind.startswith("own"):
        pace = 60 / float(kind.split()[-1])
        v = jumps(t, np.arange(r.random() * pace, seconds, pace), r)
    else:
        v = {"white noise": lambda: r.random(len(t)),
             "smooth noise": lambda: np.convolve(r.standard_normal(len(t) + 40), np.hanning(20), "same")[20:-20],
             "random jumps": lambda: jumps(t, np.sort(r.uniform(0, seconds, n)), r),
             "a quarter as many jumps": lambda: jumps(t, np.sort(r.uniform(0, seconds, n // 4)), r),
             "the jumps' spectrum": lambda: same_spectrum(jumps(t, np.sort(r.uniform(0, seconds, n)), r), r),
             "busy in one third": lambda: (1 + 9 * (np.abs(t - seconds / 2) < seconds / 6)) * r.random(len(t)),
             "follows slow loudness": lambda: np.sin(2 * np.pi * t / 4.1 + 6 * r.random()) + 0.01 * r.random(len(t)),
             }[kind]()
    out = yard.measure(t, v, b, 1.0, seed=seed)
    return (kind, n), (out["figures"], out.get("share", np.nan))


# ------------------------------------------------------------------------------------------------- the intervals

def who_answers(r, n, p, run, drop=0.0):
    """Which beats are answered: each by itself (``run`` 1), or in stretches of that many on average."""
    yes = np.empty(n, bool)
    yes[0] = r.random() < p
    for i in range(1, n):
        yes[i] = yes[i - 1] if r.random() > 1 / run else r.random() < p
    return yes & (r.random(n) >= drop)


def answering(r, n, p, run=1, late=LATE, sd=0.015, noise=0.05, off=0.0, phase=0.0, yes=None, bpm=120):
    seconds = 60 / bpm * n + 0.9
    t, b = times(seconds, phase), beats_at(bpm, seconds)[:n]
    yes = who_answers(r, n, p, run) if yes is None else yes
    v = jumps(t, b[yes] + late + r.normal(0, sd, yes.sum()).clip(-0.06, 0.06), r, noise=noise)
    if off:
        v += off * jumps(t, b + 30 / bpm + 0.05 + r.normal(0, 0.02, n), r, noise=0)
    return t, v, b, yes


SETS = ([(n, p, run, 120) for n in (17, 59, 239) for p in (0.5, 0.8, 0.95) for run in (1, 4, 8)]
        + [(59, 1.0, 1, 120), (239, 1.0, 1, 120), (59, 0.8, 1, 90), (59, 0.8, 1, 170)])


def holds(job):
    (n, p, run, bpm), seed = job
    t, v, b, _yes = answering(np.random.default_rng([11, seed]), n, p, run, bpm=bpm)
    out = yard.measure(t, v, b, 1.0, seed=seed)
    if not out["figures"]:
        return job[0], None
    low, high = out["share_interval"]
    d, m = out["delay_interval_ms"], out["between_interval"]
    return job[0], (low - 0.005 <= p <= high + 0.005, high - low, d[0] <= 1000 * LATE <= d[1], d[1] - d[0], m,
                    "stretches" in yard.describe(out))


def true_between(one) -> float:
    """What a line twenty times as long moves between the beats stands for the truth."""
    t, v, b, _yes = answering(np.random.default_rng(5), 2400, *one[1:3], bpm=one[3])
    yard.DRAWS = 20
    return yard.measure(t, v, b, 1.0)["between"]


# ---------------------------------------------------------------------------------------------------- two lines

def pairs() -> list:
    base, out = dict(p=0.8), []
    for n in (59, 239):
        out += [("EQUAL: all beats, exact", n, dict(p=1.0, sd=0.0), {}, False),
                ("EQUAL: all beats, wandering", n, dict(p=1.0), {}, False),
                ("EQUAL: all, frames 5 ms apart", n, dict(p=1.0, sd=0.0), dict(phase=0.005), False),
                ("EQUAL: 80%, the same beats", n, base, {}, True), ("EQUAL: 80%, each its own beats", n, base, {}, False),
                ("EQUAL: 80%, in stretches of 8", n, dict(p=0.8, run=8), {}, False),
                ("EQUAL: 80%, half beats .2", n, dict(p=0.8, off=0.2), {}, False)]
        out += [(f"share 80% to {80 - d}%", n, base, dict(p=0.8 - d / 100), False) for d in (10, 15, 20, 30)]
        out += [(f"delay +{d} ms", n, base, dict(late=LATE + d / 1000), False) for d in (10, 15, 20, 25)]
        out += [(f"half beats .2 to {o}", n, dict(p=0.8, off=0.2), dict(off=o), False) for o in (0.25, 0.3, 0.4)]
    return out


def pair(job):
    (label, n, one, change, same_beats), seed = job
    r = np.random.default_rng([13, seed])
    first = answering(r, n, **one)
    second = answering(r, n, **(one | change), yes=first[3] if same_beats else None)
    out = yard.compare(first[:2], second[:2], first[2], 1.0, seed=seed)
    if not out["figures"]:
        return (label, n), None
    return (label, n), tuple("a real difference" in line for line in yard.describe_comparison(out).splitlines()[-3:])


def group(got) -> dict:
    out = {}
    for key, row in got:
        out.setdefault(key, []).append(row)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("cases", "chance", "intervals", "equal"))
    parser.add_argument("--tries", type=int)
    parser.add_argument("--yard", type=Path, default=Path(__file__).with_name("beat_yardstick.py"))
    args = parser.parse_args()
    tries = args.tries or {"cases": 10, "chance": 200, "intervals": 200, "equal": 200}[args.what]
    # the chance draws only decide whether there is a figure; lines far above chance need few
    with Pool(4, _load, (str(args.yard), {"cases": 100, "chance": 300}.get(args.what, 20))) as pool:
        if args.what == "cases":
            rows = group(pool.map(case, [(name, s) for name in cases() for s in range(tries)], chunksize=4))
            print("line | true share | figures given, share (interval), least share; late ms (interval); between")
            for name, (truth, _line) in cases().items():
                print(f"{name:52} | {truth:13} | {said(rows[name])}")
        elif args.what == "chance":
            jobs = [(k, 59, s) for k in SILENT for s in range(tries)] + [(k, 17, s) for k in SILENT[:3] for s in range(tries)]
            for (kind, n), rows in group(pool.map(silent, jobs, chunksize=10)).items():
                told = [r[1] for r in rows if r[0]]
                print(f"{kind:26} {n:4} beats  a figure in {len(told):3} of {len(rows)}"
                      + (f"  share {np.median(told):.0%}, at most {max(told):.0%}" if told else ""))
        elif args.what == "intervals":
            truth = dict(zip(SETS, pool.map(true_between, SETS)))
            rows = group(pool.map(holds, [(one, s) for one in SETS for s in range(tries)], chunksize=10))
            print("beats share stretch tempo | figures | share: holds, width | delay: holds, width | between: holds | warned")
            for (n, p, run, bpm), all_ in rows.items():
                some = [r for r in all_ if r is not None]
                between = np.mean([r[4][0] <= truth[n, p, run, bpm] <= r[4][1] for r in some])
                print(f"{n:5} {p:5.0%} {run:7} {bpm:5} | {len(some) / len(all_):6.0%}  | {np.mean([r[0] for r in some]):6.1%} "
                      f"{np.mean([r[1] for r in some]):6.0%}    | {np.mean([r[2] for r in some]):6.1%} "
                      f"{np.mean([r[3] for r in some]):5.0f} ms  | {between:6.1%}  | {np.mean([r[5] for r in some]):4.0%}")
        else:
            rows = group(pool.map(pair, [(p, s) for p in pairs() for s in range(tries)], chunksize=5))
            print("called a real difference: share, delay, between")
            for (label, n), all_ in rows.items():
                some = np.array([r for r in all_ if r is not None], float)
                print(f"{label:34} {n:4} beats ({len(some)} of {len(all_)})  " + "  ".join(f"{v:5.1%}" for v in some.mean(0)))


if __name__ == "__main__":
    main()
