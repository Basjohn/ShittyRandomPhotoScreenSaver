# R-278 | A `.screen()` call gave the shared QScreen wrapper to a short-lived owner

**Status:** fixed 7 Dec 2026 (this entry's commit). Owner: `ui/widget_screen.py` (`screen_for_rect`, `widget_screen`,
`window_screen`). Regression bars: `tests/test_widget_screen.py` (the helper takes nothing; a child-process pin of the
PySide behaviour) and `tests/test_lifecycle_hygiene_guards.py::test_no_screen_call_anywhere` (no `.screen()` in any
product folder since 14 Dec; it was `ui/` only). Residual fixed 14 Dec (see Residual below):
`QuickDisplayWindow.bound_screen` and `qt_screen`, bar
`tests/test_qtquick_visualizer_roundtrip_lifetime.py::test_a_retired_display_windows_deletion_leaves_the_shared_screen_wrapper_valid`
(its control makes the old call).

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
the Settings dialog's `_placement_screen` now uses the same helper). The display windows' own `.screen()` calls stayed,
judged generation-scoped (superseded 14 Dec: see Residual). The guard kept `.screen()` out of `ui/`.

## Lessons

- A PySide getter that returns a `QObject` may move a shared wrapper under its caller. R-270 (`findChildren`) and this
  entry are the same class: before calling one on a short-lived object, ask who else holds what it returns.
- The renewal changed which objects outlive which. Every long-lived holder of a Qt wrapper (a screen, a window, a
  model) is now a candidate for this kind of defect.

## Residual (14 Dec)

A related-set run failed in `test_visualizer_custom_transfer_retargets_same_owner_publication` only after
`test_first_edit_entry_preserves_visible_visualizer_origin`: the earlier test's retired display window, awaiting its
deferred deletion, owned the screen wrapper, and its deletion killed the wrapper the next test's unit held. A dump
showed the wrapper's parent was that `QuickDisplayWindow`; a probe showed `screen()` parents it while `setScreen` and
the static lookups do not. "Generation-scoped" covered only holders built after the old windows died. A display window
that asked kept the wrapper under itself, so any holder that outlives it lost the screen at its deletion: the display
manager's monitor list and the other windows on that screen when one display retires, and the next generation if an old
window's deletion runs after it binds. Fourteen calls remained, in the display manager, the Settings session's window
choice, Edit's hydration and commit, the diagnostic capture, the scene controller, the Visualizer's host binding and the
window's own show and wake checks.

The fix makes the display window the authority. `bound_screen` is the screen it is bound to, from the application's
list. `qt_screen` is the screen Qt has it on, recorded at its own `setScreen` and from each `screenChanged`, whose
argument is never parented. The show and wake checks compare those, every caller reads `bound_screen`, and the guard
covers every product folder. The in-process tools that read display windows (`tools/d1_run.py`,
`tools/qtquick_render_node_smoke.py`) moved too, so a measurement run cannot plant the defect. The test-side flush in
the transfer test stays, since a test may still call `screen()`.

The rest of it (16 Dec) was in the tests, not the product. Their shared helper `keep_on_own_screen`
(`tests/_invisible_windows.py`) and five test sites still asked `window.screen()`, so a hidden window's deletion killed
the wrapper for a later test in the same process (`test_qtquick_runtime_reality.py` before
`test_qtquick_custom_layout_owner.py` failed, in a different test each time). They read `bound_screen` or
`ui/widget_screen.py` now, and the guard covers tests and tools as well.
