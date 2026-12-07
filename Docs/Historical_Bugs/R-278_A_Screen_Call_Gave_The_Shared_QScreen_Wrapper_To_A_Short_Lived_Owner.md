# R-278 | A `.screen()` call gave the shared QScreen wrapper to a short-lived owner

**Status:** fixed 7 Dec 2026 (this entry's commit). Owner: `ui/widget_screen.py` (`screen_for_rect`, `widget_screen`,
`window_screen`). Regression bars: `tests/test_widget_screen.py` (the helper takes nothing; a child-process pin of the
PySide behaviour) and `tests/test_lifecycle_hygiene_guards.py::test_no_screen_call_on_a_settings_side_owner` (no
`.screen()` in `ui/`; it finds the three old call sites in the previous tree).

## Symptom

In the 7 Dec full run, `tests/test_visualizer_edit_native_input.py` failed only after another test: its Edit session
raised "Internal C++ object (QScreen) already deleted" at its first move.

## Cause

PySide hands the `QScreen` wrapper that `QWidget.screen()` or `QWindow.screen()` returns to the object the call was made
on (its return-value parent heuristic). There is one Python wrapper per screen, shared by every holder: one taken
earlier from `QGuiApplication.screens()` is the same object, and the call moves it under the caller. When the caller
is deleted, the wrapper dies for every holder; a fresh lookup returns a new, valid wrapper. Offscreen probes showed it
for a `QWidget`, a `QWindow` and a `QQuickWindow`; a static lookup (`QGuiApplication.screenAt`, `screens()`) moves
nothing.

In the test, the previous test's window had asked for its screen and its deferred deletion landed during the next
test. In the product, Settings, a combo popup and the Studio asked for theirs: the Studio link
(`self._tab.window().screen()`), the combo popup's width fit (`container.screen()`) and the Studio's maximize
(`self.window.screen()`).

## Why it mattered now

Since the Settings exit renews in place (7 Dec), the display windows and the display manager outlive Settings and the
Studio. A display window keeps its bound screen (`QuickDisplayWindow._bound_screen`), and the manager keeps its monitor
list (`_monitor_detection_screens`). After such a close, the bound screen was a dead wrapper. A screen metric change
then raised inside `_on_screen_metrics_changed`. The wake repair, `revalidate_bound_screen_geometry`, compares
`self.screen() is not screen`; against a dead wrapper that is always true, so it would take the repair for a
screen-change rebind. Before the renewal, the stop-and-restart route built new windows after every Settings close, and
they got fresh wrappers.

## Fix

Settings, its popups and the Studio find their screen by geometry from the application's list (`ui/widget_screen.py`;
the Settings dialog's `_placement_screen` now uses the same helper). The display windows' own `.screen()` calls stay:
they are generation-scoped, and the destruction barrier destroys a generation's windows before the next is built. The
guard keeps `.screen()` out of `ui/`.

## Lessons

- A PySide getter that returns a `QObject` may move a shared wrapper under its caller. R-270 (`findChildren`) and this
  entry are the same class: before calling one on a short-lived object, ask who else holds what it returns.
- The renewal changed which objects outlive which. Every long-lived holder of a Qt wrapper (a screen, a window, a
  model) is now a candidate for this kind of defect.
