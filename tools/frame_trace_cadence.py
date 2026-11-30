"""Visualizer presentation cadence from an SRPSS ``--frame-trace``: python tools/frame_trace_cadence.py <trace>

Two views, both from the binary trace (read through ``tools/frame_trace_report.py``):

* per second and screen: Visualizer publications, draws, repeated draws of an already drawn revision, and
  background (transition) renders on that screen and the other, then the repeat rate by transition state;
* gaps: publication gaps and swap gaps above a threshold, how often they come and how periodic they are,
  plus the logical dt the simulation integrated. Gaps of a second or more are left out of those statistics and
  listed one by one instead, each with when it started and a label (``long_gaps``): a 3.9 s render-thread hold
  must show, not vanish as an outlier.

A draw is the Python node's (``RENDER_DRAW``) or the native core's (``NATIVE_VISUALIZER_DRAW``: the bound composite's
draw count moved in that Qt frame, Vulkan and OpenGL's native modes), and a swap is either's (``FRAME_SWAP``,
``NATIVE_VISUALIZER_SWAP``). Native logical companion events resolve the actual admitted packet in the same Qt
cycle. Missing or ambiguous companions leave revision metrics explicitly unavailable; cycle counts remain useful.
Native logical metrics describe observed samples only. A validated close receipt can establish sink/chain health;
source emission and production Qt coverage remain independent, so matching companions cannot establish acceptance.

Current_Plan "Next up" N1 (Bubble micro-flicker, DevCurve travel jerk) starts here.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.performance.frame_trace import FrameTraceEvent  # noqa: E402
from tools.frame_trace_report import (HEADER, RECORD, _read_trace_chain, _read_trace_capture,
                                     _capture_health_line)  # noqa: E402

LOGICAL_PUBLISH, RENDER_DRAW, FRAME_SWAP, BACKGROUND_RENDER_BEGIN = 1, 5, 6, 19
NATIVE_DRAW = int(FrameTraceEvent.NATIVE_VISUALIZER_DRAW)
NATIVE_SWAP = int(FrameTraceEvent.NATIVE_VISUALIZER_SWAP)
NATIVE_LOGICAL_DRAW = int(FrameTraceEvent.NATIVE_VISUALIZER_LOGICAL_DRAW)
NATIVE_LOGICAL_SWAP = int(FrameTraceEvent.NATIVE_VISUALIZER_LOGICAL_SWAP)
DRAWS, SWAPS = (RENDER_DRAW, NATIVE_DRAW), (FRAME_SWAP, NATIVE_SWAP)


def _native_identities(rows):
    """Raw row index -> logical companion, requiring an unambiguous same-stamp pair and same-cycle draw/swap.

    A dropped companion cannot borrow the next event's revision. Runtime and screen scope both joins; duplicate
    cycles or conflicting draw/swap identities are unavailable rather than resolved by event ordering.
    """
    stamps, cycles = defaultdict(list), defaultdict(list)
    for i, row in enumerate(rows):
        ts, event, screen, cycle, _logical, runtime = row
        if event in (NATIVE_DRAW, NATIVE_SWAP, NATIVE_LOGICAL_DRAW, NATIVE_LOGICAL_SWAP):
            stamps[(ts, screen, runtime)].append(i)
        if event in (NATIVE_DRAW, NATIVE_SWAP):
            cycles[(screen, runtime, cycle, event)].append(i)
    resolved = {}
    for raw_event, logical_event in ((NATIVE_DRAW, NATIVE_LOGICAL_DRAW), (NATIVE_SWAP, NATIVE_LOGICAL_SWAP)):
        for indices in stamps.values():
            raw = [i for i in indices if rows[i][1] == raw_event]
            logical = [i for i in indices if rows[i][1] == logical_event]
            if len(raw) != 1 or len(logical) != 1:
                continue
            i, j = raw[0], logical[0]
            row = rows[i]
            if len(cycles[(row[2], row[5], row[3], raw_event)]) == 1 and rows[j][3] > 0:
                resolved[i] = rows[j]
    for i in list(resolved):
        row = rows[i]
        if row[1] != NATIVE_SWAP:
            continue
        draw = cycles.get((row[2], row[5], row[3], NATIVE_DRAW), ())
        if (len(draw) != 1 or draw[0] not in resolved or rows[draw[0]][0] > row[0]
                or resolved[draw[0]][3:] != resolved[i][3:]):
            del resolved[i]
    return resolved


def _records(path: Path):
    raw, _segments = _read_trace_chain(path)
    yield from _records_from_raw(raw)


def _records_from_raw(raw):
    for offset in range(HEADER.size, len(raw) - RECORD.size + 1, RECORD.size):
        ts, event, screen, revision, logical_ns, aux = RECORD.unpack_from(raw, offset)
        if ts and event != 88:
            yield ts, event, screen, revision, logical_ns, aux


def _ambiguous_publications(rows):
    """Mailbox replacement can restart revisions inside a runtime; binary events cannot recover that full identity."""
    seen, ambiguous = {}, set()
    for ts, event, screen, revision, logical_ns, runtime in rows:
        if event != LOGICAL_PUBLISH:
            continue
        key, value = (screen, runtime, revision), (ts, logical_ns)
        if key in seen and seen[key] != value:
            ambiguous.add(key)
        seen.setdefault(key, value)
    return ambiguous


def per_second(rows, *, verbose: bool) -> None:
    t0 = rows[0][0]
    windows = defaultdict(lambda: defaultdict(int))
    seen = defaultdict(set)
    native_identities = _native_identities(rows)
    unresolved_screens = {row[2] for i, row in enumerate(rows) if row[1] == NATIVE_DRAW and i not in native_identities}
    unresolved_screens.update(key[0] for key in _ambiguous_publications(rows))
    for i, (ts, event, screen, revision, _logical, aux) in enumerate(rows):
        key = (int((ts - t0) / 1e9), screen)
        if event == LOGICAL_PUBLISH:
            windows[key]["pub"] += 1
        elif event == RENDER_DRAW:
            windows[key]["draw"] += 1
            # Revisions restart with each runtime generation (aux), as frame_trace_report keys them.
            if (aux, revision) in seen[screen]:
                windows[key]["repeat"] += 1
            seen[screen].add((aux, revision))
        elif event == NATIVE_DRAW:
            windows[key]["draw"] += 1
            windows[key]["native"] += 1
            identity = native_identities.get(i)
            if screen in unresolved_screens:
                # A missing earlier draw can also make a later revision look falsely fresh in repeat statistics.
                windows[key]["native_unresolved"] += 1
            if identity is not None:
                revision = identity[3]
                if (aux, revision) in seen[screen]:
                    windows[key]["repeat"] += 1
                seen[screen].add((aux, revision))
        elif event == BACKGROUND_RENDER_BEGIN:
            windows[key]["bg"] += 1
    screens = sorted({screen for _second, screen in windows})
    seconds = sorted({second for second, _screen in windows})
    if verbose:
        print("sec | " + " | ".join(f"s{s} pub draw rep bg" for s in screens))
    by_state = defaultdict(lambda: [0, 0, 0, 0, 0])
    for second in seconds:
        cells = [windows[(second, screen)] for screen in screens]
        if verbose:
            print(f"{second:4d} | " + " | ".join(
                f"{c['pub']:4d} {c['draw']:4d} {str(c['repeat']) if not c['native_unresolved'] else 'n/a':>4} {c['bg']:4d}"
                for c in cells))
        for screen, cell in zip(screens, cells):
            if cell["pub"] < 50:
                continue
            other = any(windows[(second, s)]["bg"] for s in screens if s != screen)
            state = by_state[(screen, cell["bg"] > 0, other)]
            state[0] += 1
            state[1] += cell["draw"]
            state[2] += cell["repeat"]
            state[3] += cell["native_unresolved"]
            state[4] += cell["native"]
    print("repeats by (screen, own transition, other transition): seconds, draws/s, repeats/s")
    for (screen, own, other), (n, draws, repeats, unresolved, native) in sorted(by_state.items()):
        repeat_rate = f"{repeats / n:6.1f}" if not unresolved else "unavailable(native revision missing)"
        draw_label = "observed_draws/s" if native else "draws/s"
        repeat_label = "observed_repeats/s" if native else "repeats/s"
        coverage = " native_capture_coverage=unknown" if native else ""
        print(f"  screen={screen} own={own!s:5} other={other!s:5} seconds={n:4d} "
              f"{draw_label}={draws / n:6.1f} {repeat_label}={repeat_rate}{coverage}")


LONG_GAP_MS = 1000.0


def long_gaps(rows, *, min_ms: float = LONG_GAP_MS) -> list[tuple[str, int, float, float, str]]:
    """Every publication or swap gap of ``min_ms`` or more: (series, screen, start s from the trace's first record,
    gap ms, label), in start order.

    Labels, first match wins:

    * ``new_runtime_generation``: the runtime generation (a publication's or Qt frame's aux) differs on the gap's two
      sides: the runtime was replaced inside it (Settings, a restart), so nothing was there to present;
    * ``render_thread_held``: Qt's frame events (frame begin, sync, render) stopped too, for nine tenths or more of
      the publication silence (a pipeline build, a held sync: the 3.9 s first Waveform Ribbon activation of the 28
      Nov run, whose next Qt frame began a millisecond before its next publication);
    * ``publisher_stopped``: a publication gap with Qt frames going on;
    * ``visualizer_idle``: a swap gap whose longest publication silence is ``min_ms`` or more with Qt frames going
      on (nothing to present);
    * ``published_not_swapped``: a swap gap with publications and Qt frames going on.
    """
    if not rows:
        return []
    t0 = rows[0][0]
    publications, swaps = defaultdict(list), defaultdict(list)
    frame_events, generations = defaultdict(list), defaultdict(list)
    for ts, event, screen, _revision, _logical, aux in rows:
        if event == LOGICAL_PUBLISH:
            publications[screen].append(ts)
            generations[screen].append((ts, aux))
        elif event in SWAPS:
            swaps[screen].append(ts)
        elif QUICK_BEFORE_FRAME <= event <= QUICK_AFTER_RENDERING:
            frame_events[screen].append(ts)
            generations[screen].append((ts, aux))
    for series in (*publications.values(), *swaps.values(), *frame_events.values(), *generations.values()):
        series.sort()

    def new_generation(screen, a, b):
        stamps = generations.get(screen, ())
        before = [aux for ts, aux in stamps if ts <= a][-1:]
        after = next((aux for ts, aux in stamps if ts >= b), None)
        return bool(before) and after is not None and before[0] != after

    def qt_frames(screen, a, b):
        """Whether Qt frames went on between ``a`` and ``b`` (not one silence over nine tenths of it)."""
        edges = [a, *(t for t in frame_events.get(screen, ()) if a < t < b), b]
        return max(y - x for x, y in zip(edges, edges[1:])) < 0.9 * (b - a)

    found = []
    for screen, stamps in publications.items():
        for a, b in zip(stamps, stamps[1:]):
            gap = (b - a) / 1e6
            if gap >= min_ms:
                label = ("new_runtime_generation" if new_generation(screen, a, b) else
                         "publisher_stopped" if qt_frames(screen, a, b) else "render_thread_held")
                found.append(("publish", screen, (a - t0) / 1e9, gap, label))
    for screen, stamps in swaps.items():
        published = publications.get(screen, ())
        for a, b in zip(stamps, stamps[1:]):
            gap = (b - a) / 1e6
            if gap < min_ms:
                continue
            edges = [a, *(t for t in published if a < t < b), b]
            x, y = max(zip(edges, edges[1:]), key=lambda pair: pair[1] - pair[0])
            label = ("new_runtime_generation" if new_generation(screen, a, b) else
                     "render_thread_held" if not qt_frames(screen, x, y) else
                     "visualizer_idle" if (y - x) / 1e6 >= min_ms else "published_not_swapped")
            found.append(("swap", screen, (a - t0) / 1e9, gap, label))
    return sorted(found, key=lambda item: (item[2], item[0], item[1]))


def _gap_report(name: str, series, threshold_ms: float) -> None:
    for screen, stamps in sorted(series.items()):
        stamps.sort()
        gaps = [((b - a) / 1e6, b) for a, b in zip(stamps, stamps[1:]) if 0 < (b - a) / 1e6 < LONG_GAP_MS]
        if not gaps:
            continue
        big = [(gap, at) for gap, at in gaps if gap > threshold_ms]
        spacing = sorted((b[1] - a[1]) / 1e9 for a, b in zip(big, big[1:]) if (b[1] - a[1]) / 1e9 < 20)
        duration = max(1e-9, (stamps[-1] - stamps[0]) / 1e9)
        line = (f"{name} screen={screen} n={len(gaps)} median={statistics.median(g for g, _ in gaps):.2f}ms "
                f">{threshold_ms:g}ms={len(big)} ({len(big) / duration:.2f}/s) max={max(g for g, _ in gaps):.1f}ms")
        if spacing:
            line += (f" spacing median={statistics.median(spacing):.2f}s "
                     f"p25/p75={spacing[len(spacing) // 4]:.2f}/{spacing[3 * len(spacing) // 4]:.2f}s")
        print(line)
        if big:
            print("   largest ms: " + ", ".join(f"{g:.1f}" for g, _ in sorted(big, reverse=True)[:8]))


def gaps(rows, *, publish_ms: float, swap_ms: float) -> None:
    publications, swaps, logical = defaultdict(list), defaultdict(list), defaultdict(list)
    for ts, event, screen, _revision, logical_ns, _aux in rows:
        if event == LOGICAL_PUBLISH:
            publications[screen].append(ts)
            logical[screen].append(logical_ns)
        elif event in SWAPS:
            swaps[screen].append(ts)
    _gap_report("publish", publications, publish_ms)
    for screen, stamps in sorted(logical.items()):
        dts = sorted((b - a) / 1e6 for a, b in zip(stamps, stamps[1:]) if 0 < (b - a) / 1e6 < 1000)
        if dts:
            print(f"logical dt screen={screen} median={statistics.median(dts):.2f}ms "
                  f"p99={dts[int(0.99 * (len(dts) - 1))]:.2f}ms >16ms={sum(d > 16 for d in dts)} "
                  f">25ms={sum(d > 25 for d in dts)}")
    _gap_report("swap", swaps, swap_ms)
    for series, screen, start, gap, label in long_gaps(rows):
        print(f"long gap {series} screen={screen} at={start:.2f}s gap={gap / 1000:.2f}s {label}")


def fresh_presentation(rows, refresh_hz: dict[int, float], *, capture_health: dict | None = None) -> None:
    """For each revision's first corresponding Qt swap: publish -> swap age, the spacing of fresh swaps
    against the spacing of their logical times, and (given the display refresh) how many refreshes each
    state spans. Native results are observed samples only: capture coverage and native freshness acceptance remain
    unavailable without source/Qt emission proof even with a clean sink receipt. This is not input-to-photon proof."""
    if capture_health is not None:
        print(_capture_health_line(capture_health))
    identities = _native_identities(rows)
    native_swaps = defaultdict(list)
    for i, row in enumerate(rows):
        if row[1] == NATIVE_DRAW:
            native_swaps.setdefault(row[2], [])
        if row[1] == NATIVE_SWAP:
            native_swaps[row[2]].append(i)
    covered = set()
    for screen, indices in sorted(native_swaps.items()):
        count = sum(i in identities for i in indices)
        if indices and count == len(indices):
            covered.add(screen)
        print(f"fresh native screen={screen} unavailable: capture coverage unknown; "
              f"observed logical companions={count}/{len(indices)}")
    published, first_swap, logical = {}, {}, {}
    ambiguous = _ambiguous_publications(rows)
    for ts, event, screen, revision, logical_ns, aux in rows:
        key = (screen, aux, revision)
        if event == LOGICAL_PUBLISH:
            published.setdefault(key, ts)
            logical[key] = logical_ns
    for i, row in enumerate(rows):
        ts, event, screen, revision, logical_ns, aux = row
        if event == NATIVE_SWAP and screen in covered and i in identities:
            ts, _event, screen, revision, logical_ns, aux = identities[i]
        elif event != FRAME_SWAP:
            continue
        key = (screen, aux, revision)
        swap_key = (*key, event == NATIVE_SWAP)
        if (key in published and key not in ambiguous and ts >= published[key]
                and (event == FRAME_SWAP or logical_ns == logical[key]) and swap_key not in first_swap):
            first_swap[swap_key] = ts
    by_screen = defaultdict(list)
    for key, swap in first_swap.items():
        by_screen[(key[0], key[3])].append((swap, published[key[:3]], logical[key[:3]]))
    for (screen, native), items in sorted(by_screen.items()):
        items.sort()
        ages = sorted((swap - pub) / 1e6 for swap, pub, _ in items)
        errors = []
        for (s0, _p0, l0), (s1, _p1, l1) in zip(items, items[1:]):
            swap_gap, logical_gap = (s1 - s0) / 1e6, (l1 - l0) / 1e6
            if 0 < logical_gap < 40 and 0 < swap_gap < 60:
                errors.append(abs(swap_gap - logical_gap))
        errors.sort()
        label = "observed native" if native else "fresh"
        line = (f"{label} screen={screen} n={len(items)} publish->swap median={statistics.median(ages):.2f}ms "
                f"p95={ages[int(0.95 * (len(ages) - 1))]:.2f}ms | spacing error vs logical "
                + (f"median={statistics.median(errors):.2f}ms p95={errors[int(0.95 * (len(errors) - 1))]:.2f}ms"
                   if errors else "unavailable(no comparable intervals)"))
        hz = refresh_hz.get(screen)
        if hz:
            period = 1000.0 / hz
            vsyncs = [int(((s - items[0][0]) / 1e6) // period) for s, _p, _l in items]
            holds = defaultdict(int)
            for a, b in zip(vsyncs, vsyncs[1:]):
                holds[min(4, b - a)] += 1
            total = max(1, sum(holds.values()))
            line += " | held refreshes " + " ".join(
                f"{k if k < 4 else '4+'}:{holds[k] / total:.0%}" for k in sorted(holds))
        print(line)


GUI_WAKE_DELIVER, PREFETCH_BEGIN, PREFETCH_END = 2, 64, 65
QUICK_BEFORE_FRAME, QUICK_BEFORE_SYNC, QUICK_AFTER_SYNC, QUICK_BEFORE_RENDERING, QUICK_AFTER_RENDERING = 48, 49, 50, 51, 54
EVENT_LABELS = {5: "draw", 6: "swap", NATIVE_DRAW: "native_draw", NATIVE_SWAP: "native_swap", 19: "bg_render", 48: "frame_begin", 49: "before_sync", 50: "after_sync",
                51: "before_render", 52: "before_pass", 53: "after_pass", 54: "after_render"}


def stalls(rows, threshold_ms: float, limit: int = 25) -> None:
    """Each swap gap above ``threshold_ms``: what overlapped it. GUI-thread starvation shows as a long gap
    between Visualizer GUI wakes; a prefetch handoff (image upload) or a transition start (background
    render begin after none) inside it; and the longest Qt sync / render phase in it."""
    by_screen = defaultdict(lambda: defaultdict(list))
    for ts, event, screen, _revision, _logical, _aux in rows:
        by_screen[screen][event].append(ts)
    prefetch = sorted(zip(sorted(t for s in by_screen.values() for t in s.get(PREFETCH_BEGIN, [])),
                          sorted(t for s in by_screen.values() for t in s.get(PREFETCH_END, []))))
    causes = defaultdict(int)
    for screen, events in sorted(by_screen.items()):
        swaps = sorted(t for e in SWAPS for t in events.get(e, []))
        wakes = sorted(events.get(GUI_WAKE_DELIVER, []))
        backgrounds = sorted(events.get(BACKGROUND_RENDER_BEGIN, []))
        syncs = list(zip(sorted(events.get(QUICK_BEFORE_SYNC, [])), sorted(events.get(QUICK_AFTER_SYNC, []))))
        renders = list(zip(sorted(events.get(QUICK_BEFORE_RENDERING, [])),
                           sorted(events.get(QUICK_AFTER_RENDERING, []))))
        printed = 0
        for a, b in zip(swaps, swaps[1:]):
            gap = (b - a) / 1e6
            if gap <= threshold_ms or gap > 1000:
                continue
            inside = [w for w in wakes if a <= w <= b]
            edges = [a, *inside, b]
            wake_gap = max((y - x) / 1e6 for x, y in zip(edges, edges[1:]))
            handoff = any(begin <= b and end >= a for begin, end in prefetch)
            started = any(a <= t <= b for t in backgrounds) and not any(a - 50e6 <= t < a for t in backgrounds)
            # Longest silence between consecutive render-thread/Qt-frame events, and the pair around it.
            frame_events = sorted((t, e) for e in (*range(QUICK_BEFORE_FRAME, QUICK_AFTER_RENDERING + 1),
                                                   *DRAWS, *SWAPS, BACKGROUND_RENDER_BEGIN)
                                  for t in events.get(e, []) if a <= t <= b)
            silence, pair = 0.0, ""
            for (t0, e0), (t1, e1) in zip(frame_events, frame_events[1:]):
                if (t1 - t0) / 1e6 > silence:
                    silence, pair = (t1 - t0) / 1e6, f"{EVENT_LABELS.get(e0, e0)}->{EVENT_LABELS.get(e1, e1)}"
            sync = max(((y - x) / 1e6 for x, y in syncs if a <= x <= b), default=0.0)
            render = max(((y - x) / 1e6 for x, y in renders if a <= x <= b), default=0.0)
            cause = ("prefetch_handoff" if handoff else "transition_start" if started else
                     "gui_starved" if wake_gap > threshold_ms else "render" if render > threshold_ms / 2 else
                     "sync" if sync > threshold_ms / 2 else "unattributed")
            causes[(screen, cause)] += 1
            if printed < limit:
                printed += 1
                print(f"stall screen={screen} gap={gap:.1f}ms longest_gui_wake_gap={wake_gap:.1f}ms "
                      f"handoff={handoff} transition_start={started} max_sync={sync:.1f}ms "
                      f"max_render={render:.1f}ms silence={silence:.1f}ms {pair} -> {cause}")
    for (screen, cause), n in sorted(causes.items()):
        print(f"stalls screen={screen} {cause}={n}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("trace", type=Path)
    parser.add_argument("--seconds", action="store_true", help="print every second's row")
    parser.add_argument("--publish-gap-ms", type=float, default=16.0)
    parser.add_argument("--swap-gap-ms", type=float, default=25.0)
    parser.add_argument("--refresh", action="append", default=[], metavar="SCREEN=HZ",
                        help="display refresh per screen for the held-refresh histogram, e.g. 0=164.835")
    args = parser.parse_args()
    raw, _segments, capture_health = _read_trace_capture(args.trace)
    rows = sorted(_records_from_raw(raw))
    if not rows:
        raise SystemExit("empty trace")
    per_second(rows, verbose=args.seconds)
    gaps(rows, publish_ms=args.publish_gap_ms, swap_ms=args.swap_gap_ms)
    refresh = {int(k): float(v) for k, v in (item.split("=", 1) for item in args.refresh)}
    fresh_presentation(rows, refresh, capture_health=capture_health)
    stalls(rows, args.swap_gap_ms)


if __name__ == "__main__":
    main()
