# R-311: Settings' combo boxes took every precise timer of the process (2026-12-23)

**Status:** fixed in `ui/widgets/styled_combo_box.py` (`FollowsEntries`) and `ui/widgets/styled_font_combo_box.py`.
Regression: `tests/test_precise_timer_slots.py` (every Settings page and Guided Setup built with all 16 timers taken;
its control puts `AdjustToContents` back and must be refused) and `tests/test_control_alignment.py` (a combo is as wide
as Qt itself would make it).

## What was seen

The operator (23 Dec, 01:49): a click on Widgets in Settings, opened over the running saver, wrote 80 warnings in
0.35 s, "Failed to create a precise timer with interval 20 ms, downgrading to a coarse one": 78 of 20 ms, one of 16 ms,
one of 5 ms. Seen before, and believed solved.

## Cause

Windows gives a process 16 precise (multimedia) timers. Qt makes every timer of 20 ms or less one of them and falls
back to a coarse one when they are used up. `follow_model_width` gave each styled combo Qt's `AdjustToContents`; with
it, `QComboBox` starts a 20 ms timer on its list when the policy is set and at every row inserted. The timer ends at
the next turn of the event loop, but a page is built in one go: each combo held one until the page was done, and past
16 combos every further one failed. The lines of 16 ms and 5 ms were the victims: SRPSS's animation clock, which keeps
the coarse timer for as long as it runs, and Qt Quick's window update. The saver shares the process.

## The wrong turns

- **7 December.** The same warnings (20 ms twice, 5 ms) were put down to "Qt Widgets' own timers inside the dialog ...
  nothing changed". They are Qt's timers, but SRPSS's own style asked for them, and a warning that names no caller was
  taken as proof that there is none.
- **19 December** (`12567df13`). Recurring timers of minutes had each held a precise timer and were made coarse. Right,
  and it freed slots, so the warnings became rarer; the combos stayed.

## How it was found

The lead filled all 16 slots first, so that the very next request fails, and caught the native call stack of each
warning: every one of 20 ms came from `QComboBox`.

## The fix

The styled combos measure their longest entry themselves, with the style's own measure (`sizeFromContents`), when a
layout asks, and forget it when rows, font or style change. No timer. 2,089 combos over every page, mode and Guided
Setup, in Default Dark and in Olive Orchard 2001, at rest and after rows were added, renamed, given icons, removed and
refilled: the same width as before, to the pixel.

With all 16 taken, no page of Settings, Guided Setup or Arrange asks for one any more. What still asks is meant to:
SRPSS's animation clock (one, 16 ms, only while something moves) and Qt Quick's window update and animation driver. The
page builder's pause between two steps was 16 ms and is 24 ms, an ordinary timer.

Held in a running saver (hidden run on Display 1): none at rest beyond the performance recorder's, one with Settings
open, up to three or four with a Studio open or something moving. The Theme Studio's preview has a process, and so 16,
of its own.

The Qt log now names who asked, once per burst, and counts the rest
([Observability](../Guides/Qt_QML_Observability.md#record-schema)).

## Lesson

"Qt's own" is not an answer to who asked: Qt's timers run because a call of ours started them. For a resource with a
fixed number per process, take all of it first and see who comes. A page built without the event loop holds everything
that a 0 ms or 20 ms timer would have given back.
