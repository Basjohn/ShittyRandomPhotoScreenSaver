# R-321: a slow first start left Concrete Rain's street black (2026-12-29)

**Status:** [~] Fixed 29 Dec 2026 (`core/kept_street.py`, `rendering/quick/visualizer/native_route.py`). Since Concrete
Rain came (24 Dec); 5.2.1 has it. Regression: `tests/test_kept_street.py`,
`tests/test_concrete_rain_mode.py::test_the_route_tells_the_kept_street_what_the_core_has_drawn`.

## What was seen

The trial of the built 5.2.2 on empty caches: the card drew 90 pictures a second, with rain and splashes, and no street
behind them. It stayed so until the view changes. Every start before had drawn it.

## Cause

The street's picture is made once, a step a record. The interface's side counted a step for every record it handed over
and allowed 900 more than the view wants, for the records that come while the core still prepares its programs. At 90 a
second that is ten seconds. On this start the programs took 17.6: every step was used up before the first frame was
drawn, and then nothing asked for the street any more.

A card that is hidden would have come to the same end, and so could a paused Studio: a step was counted for what was
offered, not for what was drawn.

## The fix

The core says how many records it has drawn (`content_status().draws`). A step is used up only when that number moved
since the record before. The 900 stay as slack for a draw that is seen late; past its end a view costs nothing.

Proof: the same start with every shader new to the driver, old and new side by side, 24.3 and 23.1 s of preparing
(`.artifacts/evidence/display/d1_run/20261229_cold_street_old` and `_new`): black, and whole.

## Lesson

An allowance in records is a bet on time, and a first start on a slower or busier machine loses it. What is made over
many frames counts the frames that were drawn. The tools' runs had warm caches and never saw it; the built program's
trial on empty ones did. A trial's report was clean as well: only looking at its picture showed it.
