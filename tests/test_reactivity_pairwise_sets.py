"""The generic pairwise helper behind Neon Lake's and Extruded Spectrum's branch sets (Fast_Reactivity_Baselines 1.2)."""
from itertools import combinations, product

import pytest

from tools.visualizer_replay import reactivity_settings as settings


def _held(rows):
    return {(i, row[i], j, row[j]) for row in rows for i, j in combinations(range(len(row)), 2)}


def _required(rows):
    return _held(rows)


@pytest.mark.parametrize('levels', [((0, 1), (0, 1, 2)), ((0, 1),) * 4, ((False, True), ('a', 'b', 'c'), (1, 2, 3, 4))])
def test_every_pair_of_values_of_any_two_switches_is_in_some_row(levels):
    rows = settings.pairwise_rows(levels)
    assert _held(rows) == _held(product(*levels))
    assert len(rows) <= len(list(product(*levels)))
    assert rows == settings.pairwise_rows(levels)                      # deterministic: the same rows every time
    assert len(set(rows)) == len(rows)


def test_a_dropped_row_leaves_a_pair_uncovered_which_the_checker_reports():
    levels = ((False, True), ('x', 'y', 'z'), (False, True))
    rows = settings.pairwise_rows(levels)
    every = list(product(*levels))
    assert settings.uncovered_pairs(rows, every) == []
    for drop in range(len(rows)):                                     # mutation control: each row earns its place
        assert settings.uncovered_pairs(rows[:drop] + rows[drop + 1:], every)


def test_every_row_of_the_real_neon_and_es_sets_covers_a_pair_no_other_row_does():
    from tools.visualizer_replay import pairwise_sets as sets

    drawable = {'neon': list(product(*sets.NEON_LEVELS)),
                'es': [row for row in product(*sets.ES_LEVELS) if sets.es_drawn(row)]}
    for name, rows in (('neon', sets.neon_rows()), ('es', sets.es_rows())):
        assert not sets.uncovered_pairs(rows, drawable[name])
        for i, row in enumerate(rows):
            others = rows[:i] + rows[i + 1:]
            assert sets.pairs_of([row]) - sets.pairs_of(others), (name, row)   # no row is redundant
            assert sets.uncovered_pairs(others, drawable[name])               # mutation: dropping it loses coverage


def test_impossible_combinations_are_never_chosen_and_their_pairs_are_only_the_drawable_ones():
    levels = ((False, True), ('a', 'b'), (False, True))
    banned = lambda row: not (row[1] == 'b' and not row[2])            # noqa: E731
    rows = settings.pairwise_rows(levels, banned)
    drawable = [row for row in product(*levels) if banned(row)]
    assert all(banned(row) for row in rows)
    assert settings.uncovered_pairs(rows, drawable) == []


def test_the_declared_branch_sets_have_their_sizes_and_cover_every_switch_pair():
    neon = settings._neon_edges()
    es = settings._es_edges()
    assert len(neon) <= 12 and len(es) <= 9
    assert len(settings._neon_edges(True)) == 384 and len(settings._es_edges(True)) == 40
    assert set(neon) <= set(settings._neon_edges(True)) and set(es) <= set(settings._es_edges(True))
    assert not settings.uncovered_pairs(settings.pairwise_rows(settings._NEON_LEVELS), list(product(*settings._NEON_LEVELS)))
    drawn = [row for row in product(*settings._ES_LEVELS) if settings._es_drawn(row)]
    assert len(drawn) == 38
    assert not settings.uncovered_pairs(settings.pairwise_rows(settings._ES_LEVELS, settings._es_drawn), drawn)
