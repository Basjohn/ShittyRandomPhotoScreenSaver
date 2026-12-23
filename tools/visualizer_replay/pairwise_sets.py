"""Pairwise covering sets for the branch runs of Neon Lake and Extruded Spectrum (Fast_Reactivity_Baselines 1.2).

Pure data and arithmetic, no Qt, native or settings imports: the store names its sentinels from here without loading the
settings layer, and ``reactivity_settings`` builds each run's setting edge from the same rows."""
from __future__ import annotations

from itertools import combinations, product


def pairs_of(rows) -> set[tuple]:
    """Every (switch i, value, switch j, value) pair that some row holds."""
    return {(i, row[i], j, row[j]) for row in rows for i, j in combinations(range(len(row)), 2)}


def pairwise_rows(levels, allowed=None) -> list[tuple]:
    """A deterministic greedy pairwise covering array: rows of one value per switch (``levels``: each switch's values)
    such that every value of every switch and every pair of values of any two switches appears in some row. ``allowed``
    drops combinations that cannot be drawn (their pairs only count where another allowed row holds them). Each pick
    takes the first row, in product order, that covers the most pairs not yet covered, so the same levels always give
    the same rows."""
    rows = [row for row in product(*levels) if allowed is None or allowed(row)]
    held = {row: pairs_of([row]) for row in rows}
    uncovered = set().union(*held.values()) if rows else set()
    chosen = []
    while uncovered:
        best = max(rows, key=lambda row: len(held[row] & uncovered))
        chosen.append(best)
        uncovered -= held[best]
    for row in list(chosen):          # a later pick can make an earlier one redundant: drop those, each row earns its place
        rest = [other for other in chosen if other is not row]
        if pairs_of(rest) >= held[row]:
            chosen = rest
    return chosen


def uncovered_pairs(rows, required_rows) -> list[tuple]:
    """The pairs some row of ``required_rows`` (the drawable combinations) holds that no row of ``rows`` does."""
    return sorted(pairs_of(required_rows) - pairs_of(rows), key=repr)


#: Extruded Spectrum: smooth edges, bar fill, reflection, ghost, cast shadow.
ES_LEVELS = ((False, True), ('opaque', 'translucent', 'none'), (False, True), (False, True), (False, True))
#: Neon Lake: glow, sky, celestial (body, rays), marks, water lines, reflection, terrain origin, rain.
NEON_LEVELS = ((False, True), (False, True), ('off', 'body', 'rays'), (False, True), (False, True), (False, True),
               ('stored', 'whole'), (False, True))


def es_reachable(row) -> bool:
    """Not a cast shadow of bars that do not show: the program casts none, so no settings reach it."""
    return not (row[1] == 'none' and row[4])


def es_drawn(row) -> bool:
    """A reachable class that is not one of ES's two skipped ones (no bar fill, no reflection, no ghost: nothing is drawn)."""
    return es_reachable(row) and not (row[1] == 'none' and not row[2] and not row[3])


def es_rows(full: bool = False) -> list[tuple]:
    """The branch rows; ``full`` is every class settings reach, 40 (reachability proof only)."""
    return [row for row in product(*ES_LEVELS) if es_reachable(row)] if full else pairwise_rows(ES_LEVELS, es_drawn)


def neon_rows(full: bool = False) -> list[tuple]:
    """The branch rows; ``full`` is the whole product of 384 (reachability proof only)."""
    return list(product(*NEON_LEVELS)) if full else pairwise_rows(NEON_LEVELS)


def es_name(row) -> str:
    smooth, bars, reflection, ghost, shadow = row        # without a shadow the name its stored proof has
    return f':es_smooth{int(smooth)}_{bars}_reflection{int(reflection)}_ghost{int(ghost)}' + ('_shadow1' if shadow else '')


def neon_name(row) -> str:
    glow, sky, celestial, marks, lines, reflection, origin, rain = row
    return (f':neon_glow{int(glow)}_sky{int(sky)}_{celestial}_marks{int(marks)}'
            f'_lines{int(lines)}_reflection{int(reflection)}_origin_{origin}_rain{int(rain)}')
