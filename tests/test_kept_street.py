"""How far Concrete Rain's kept street has been asked for (``core.kept_street``): a view is marched to its end and then
nothing more is asked, another view starts over, and every step asked for is one the core sees."""
from __future__ import annotations

import pytest

from core.kept_street import STEPS, WARMING_STEPS, KeptStreet, StreetStep, next_step, view_number


def _walk(before, key, wanted, records, build=None):
    out = []
    for _ in range(records):
        before = next_step(before, key, wanted, build)
        out.append(before)
    return out


def test_a_view_is_asked_for_a_bounded_number_of_steps_and_then_stands_still():
    wanted = 40
    walked = _walk(None, "view", wanted, 3 * (wanted + WARMING_STEPS))
    steps = [step.step for step in walked]
    moving = wanted + WARMING_STEPS
    assert len(set(steps)) == moving and steps[:moving] == sorted(set(steps))
    assert set(steps[moving - 1:]) == {steps[moving - 1]}
    assert [step.rests for step in walked].index(True) == moving - 1
    assert {step.view for step in walked} == {walked[0].view}
    # What a still picture must be offered again for ends when the view has its own steps, not the warming ones.
    assert [step.short for step in walked[:wanted]] == list(range(wanted - 1, -1, -1))


@pytest.mark.parametrize("after", [1, 7, WARMING_STEPS + 60])
def test_another_view_starts_over_under_another_number(after):
    before = _walk(None, "home", 20, after)[-1]
    turned = _walk(before, "turned", 30, 30 + WARMING_STEPS + 5)
    assert turned[0].view != before.view and turned[0].step != before.step
    assert turned[0].left == 30 + WARMING_STEPS - 1 and turned[-1].rests
    back = next_step(turned[-1], "home", 20)
    assert back.view != turned[-1].view and not back.rests


def test_two_views_of_one_number_still_differ():
    number = view_number("a")
    assert view_number("a", before=number) != number
    assert view_number("a", before=number + 1) == number


def test_a_new_build_of_the_same_view_is_counted_again():
    held = KeptStreet()
    for draws in range(20 + WARMING_STEPS):
        held.follow_build(3, draws)
        done = held.advance("view", 20)
    assert done.rests and held.records_short == 0 and held.advance("view", 20) == done
    held.follow_build(4, draws + 1)
    again = held.advance("view", 20)
    assert (again.view, again.rests) == (done.view, False) and again.step != done.step
    assert held.records_short == 19


def test_the_trigger_changes_where_it_wraps():
    before = StreetStep("view", None, 5, STEPS - 1, 10)
    assert next_step(before, "view", 20).step == 0
    assert next_step(before, "other", 20).step == 0


def test_a_view_that_wants_nothing_is_refused():
    with pytest.raises(ValueError):
        next_step(None, "view", 0)


def test_records_the_item_does_not_draw_use_up_nothing():
    """A first start prepared its programs for 17.6 s: every step was gone before the first frame was drawn, and the
    street stayed black (29 Dec). The same where the item is hidden."""
    held, wanted, draws = KeptStreet(), 20, 0
    for _ in range(3 * WARMING_STEPS):                      # the core still builds: records come and none is drawn
        held.follow_build(1, draws)
        held.advance("view", wanted)
    assert not held.last.rests and held.records_short == wanted - 1
    steps = set()
    for _ in range(wanted + WARMING_STEPS):                 # now each is drawn before the next one comes
        draws += 1
        held.follow_build(1, draws)
        steps.add(held.advance("view", wanted).step)
    assert held.last.rests and held.records_short == 0 and len(steps) >= wanted
    held.follow_build(1, draws + 1)
    assert held.advance("view", wanted) == held.last        # and nothing more is asked


def test_a_view_that_changes_while_the_item_is_hidden_waits_for_its_draws():
    held = KeptStreet()
    for draws in range(20 + WARMING_STEPS):
        held.follow_build(1, draws)
        held.advance("home", 20)
    for _ in range(2 * WARMING_STEPS):
        held.follow_build(1, draws)
        held.advance("turned", 20)
    assert not held.last.rests and held.records_short == 19
