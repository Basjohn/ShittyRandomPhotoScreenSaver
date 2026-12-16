# R-292: A retired generation's queued timer never gave its count back, and the saver ended on black

Status: [~] fixed in source 16 Dec, proven by tests and one real display loss on private desktops; a frozen build on the
real locked desktop is a Watchlist entry.

## Symptom

Operator, 15 Dec, the installed Diagnostic saver, locked: the LG TV off and on ended in a black screen with a cursor.
Log (`logs/evidence_chest/12_15_PowerrecoverycrashSS/`, 15:54:00): the display left, the rebuild waited for generation 4
to drain, and 8 s later the destruction barrier timed out on one `scheduled_single_shot` and ended the process with code
1, as its fail-closed policy says. Nothing was left to draw on the saver's own desktop.

## Cause

`ThreadManager.single_shot` called off the GUI thread counts the timer at the call and creates it in a queued GUI turn.
That turn carried the caller's generation, so when the generation was retired first, the turn was thrown away unrun, and
with it the only code that gave the count back. The barrier then waited for work that no longer existed. Same exit as
R-169, R-175 and R-178, another cause.

The caller is inferred, not logged: the prefetcher's step between sources (`image_pipeline._defer_next_source_batch`,
from the image worker's thread), as a photo change had just finished.

## Fix

- The creation turn carries no generation. It always runs, refuses a retired generation itself, settles the handle,
  releases the payload and gives the count back. A turn that could not be queued, and a timer that could not be made, do
  the same.
- The timeout line names what it waited for: `scheduled_single_shot` carries its callbacks' names (`owners`).

## Ruled out beside it

A saver left with no window did not hear its TV return in a private-desktop run. Not a product fault. Qt rereads its
screens on two messages: `WM_DISPLAYCHANGE`, to its own hidden window, and `WM_SETTINGCHANGE`, to any Qt window. One
display loss with a windowless process and one with a never-shown window, on each desktop: on the active desktop both
heard it, on an inactive one `WM_DISPLAYCHANGE` never came and only the window's process heard. A secure saver's desktop
is the active one. `d1_run.py --private-desktop` now holds such a window.

## Evidence

One real TV loss and return (8 s, `tools/display_control.py lose 8`) beside two savers, evidence
`.artifacts/evidence/display/d1_run/20261216_o3a_{only_display_lost,two_displays_one_lost}/`: the saver on the TV alone
waited and came back; the saver on both displays rebuilt for one and then for two, each drained and revealed. Its
`d0_alone` frame is black because the grab fell 0.5 s before the second rebuild's reveal.

## Tests

`tests/test_single_shot_handle.py` (the four orders of a worker's call and the retirement; an owner already gone),
`tests/test_runtime_destruction.py` (a real barrier completes with a worker's call queued at the teardown, and names
it). On the old code the three orders that retire first and the barrier test fail.
