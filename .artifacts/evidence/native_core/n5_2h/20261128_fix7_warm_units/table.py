"""Before/after max warm unit per transition (the after: the worse of two runs), markdown.

Usage: python table.py before.json after_a.json after_b.json
"""
import json
import sys


def load(path):
    return {row["id"]: row for row in json.load(open(path))}


def worst(row):
    unit = max(row["units"], key=lambda u: u["ms"])
    first = unit["first"]
    return unit["ms"], (first if isinstance(first, str) else "piece"), sum(u["ms"] for u in row["units"])


before, a, b = load(sys.argv[1]), load(sys.argv[2]), load(sys.argv[3])
print("| Transition | Before max unit (ms), unit | Before total | After max unit (ms, worse of 2 runs), unit | After total"
      " | Units before/after | OpenGL loaded before/after | Run start after (ms) |")
print("|---|---|---|---|---|---|---|---|")
over = []
for tid in sorted(before):
    ms0, u0, t0 = worst(before[tid])
    runs = [worst(a[tid]), worst(b[tid])]
    ms1, u1, t1 = max(runs)
    if ms1 > 8.0:
        over.append(tid)
    start = max(a[tid]["start_ms"], b[tid]["start_ms"])
    print(f"| {tid} | {ms0:.1f} {u0.replace('rendering.', '')} | {t0:.0f} | {ms1:.1f} {u1.replace('rendering.', '')} | "
          f"{t1:.0f} | {len(before[tid]['units'])}/{len(a[tid]['units'])} | {before[tid]['gl_end']}/{a[tid]['gl_end'] or b[tid]['gl_end']}"
          f" | {start:.1f} |")
print()
print("over 8 ms after:", over)
