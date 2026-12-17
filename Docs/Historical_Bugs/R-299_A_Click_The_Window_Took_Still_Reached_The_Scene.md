# R-299: A click the window took still reached the scene (2026-12-17)

**Status:** fixed. Guard: `tests/test_waking_input.py` (the scene's clicks).

## What was seen

The first real click that ended a pause by Auto-Resume, on the Pause glyph, paused the saver again at once. The log said
the press and its release "only ended the pause", and the next line said the glyph was clicked.

The same was true since 16 Dec of the click that wakes the displays. It was true far longer of the 700 ms pointer guard
(`suppress_runtime_pointer_input`), armed after a context-menu action, a corner glyph, a click on PAUSED, Settings' or
Edit's close and a rebuild, whose whole purpose is that the next press reaches nothing: a double click on the Pause
glyph paused and resumed.

## Cause

`QuickDisplayWindow`'s handlers accepted the event and returned, as if that ended it. In Qt 6 `QQuickWindow::event`
calls the window's handler first and then delivers the same event to the scene. It stops in between only when the
handler turned a refused event into an accepted one, and a mouse event arrives already accepted. So accepting changes
nothing, by real input, posted input or `sendEvent` alike.

The tests had asked the guard itself and the window's own gestures, never a control in the scene.

## Fix

The window still decides, by both guards (`runtime_input.waking_input`, `runtime_pointer_input_is_suppressed`), and for
a press or wheel it takes it raises the scene's topmost `takenInputShield` just before Qt delivers the event there. The
shield takes that one event and stands down at its release: no timer, nothing per frame. A release always reaches the
scene, so a press from before the guard can end.

## Lesson

A handler that overrides `QQuickWindow` can watch or add, but it cannot keep an event from the scene: only the scene's
stacking order can. A test of "reaches nothing" needs real input and a real control under it.
