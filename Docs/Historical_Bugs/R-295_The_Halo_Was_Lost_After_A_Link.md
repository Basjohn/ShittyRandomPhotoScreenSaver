# R-295: the Halo was lost after the pointer had been over a link

Status: fixed 16 Dec; reproduced and proven with Qt's own event delivery on a never-shown window.

## Symptom

- Operator: in the Dashboard, clicking a link "completely kills the cursor halo".
- Side finding (11 Nov): when a hovered item was left or destroyed, the window kept the hand or arrow instead of the
  Halo until the Halo next re-applied itself.

## Cause

A link shows its hand through a `HoverHandler`'s `cursorShape`. Qt Quick sets that on the window while the pointer is
over the link, and calls `unsetCursor()` on the window when no item under the pointer has a cursor any more. The Halo is
set on the window by `QuickCursorController`, which re-applies it only when it appears or fades. While the pointer kept
moving it was "already shown", so the arrow stayed until two seconds of rest. SRPSS's own profile exits on a link, so
only the Dashboard showed it.

## Fix

`QuickCursorController._apply_cursor` sets the same cursor on the window's root item. Qt looks for the topmost item
under the pointer that has a cursor, so it now falls back to the Halo by itself. No timer, no check per motion. At
retirement the root item's cursor is unset, and the retiring window still forces the arrow (R-183).

## Proof

`tests/test_qtquick_auxiliary.py::test_the_halo_returns_when_the_pointer_leaves_a_link`: the link left, and the link
destroyed under the pointer. Both failed before the fix.
