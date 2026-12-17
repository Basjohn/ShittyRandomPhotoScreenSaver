# R-304: An empty shield held the pointer's shape (2026-12-17)

**Status:** fixed. Guard: `tests/test_cursor_shapes_over_controls.py`.

## What was seen

Operator: "mouse cursor/halo shapes are dead when hovering links or resizable areas in edit and clickables during live".
No hand over a link or glyph and no resize arrows in Edit: the pointer was a plain arrow from its first motion, and the
Halo, without any control's shape, once it had rested and moved again.

## Cause

Two, both in who holds the window's cursor. Hover, clicks and the Halo's drawing were sound.

1. **The shield of R-299 (b45d44e18, 17 Dec).** Qt Quick shows the cursor of the topmost item under the pointer that has
   one. A `MouseArea` has an arrow from birth, whether or not it names a `cursorShape`, and its `enabled: false` stops
   its presses but not its cursor. `takenInputShield` is a full-scene `MouseArea` above everything, so its arrow won
   over every control and the Halo, at rest as well as raised. `pausedShield` (24df6a00d, 16 Dec) did the same to the
   Halo while PAUSED is up.
2. **The Halo's own rest, since the native Halo (R-64).** After two seconds without motion the Halo's owner faded and
   hid the pointer by setting the window's cursor, over a control too. Qt sets a control's shape only when the pointer
   comes to that control, so moving on over the same link or resize edge showed the Halo until the pointer had left it.

## Fix

- Both shields unset their cursor (`cursorShape: undefined`, the property's reset).
- `QuickCursorController` holds the fading and hidden cursor on one empty, topmost item. When it lets go, Qt looks under
  the pointer again and gives the control its shape back. No timer, no check per motion. At retirement the arrow is set
  after it lets go, so a hovered link's hand cannot return (R-183).

## Lesson

A `MouseArea` laid over others to take input also takes their cursor. Unset it, and prove a new layer with the pointer
over a control beneath it. The R-299 tests clicked through the shield and never looked at the pointer.
