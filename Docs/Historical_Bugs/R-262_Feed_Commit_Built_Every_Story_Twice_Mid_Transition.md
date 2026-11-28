# R-262: A feed article commit built every story twice on the GUI thread mid-transition (fixed 28 Nov 2026)

## Failure

A quiet D1 OpenGL transition session (N5.2h switch fix 7, `n52h_switch_quiet_stacks_opengl`) showed one 260 ms
render gap inside a Volumetric Dissolve run. The frame trace showed a 251 ms GUI-thread silence with no render cycle
inside it, and the next sync took only 5 ms. So the cost was GUI work, not glyph or texture upload. The GUI stall
stack (`--gui-stall-stacks`) ended in `FeedRowsModel.replace_rows` → `endInsertRows()`, called from
`commitPendingContent`. That is the feed body's fade ScriptAction at opacity zero. It runs about 900 ms after the
refresh is published, so it falls outside the refresh/transition gate and can land in a run.

`FeedPresentation.qml` has two Repeaters on the same row model: the List column and the Grid. Every retained story
(up to the item limit, 12 for the NEWS feed in that session) built a full delegate in both views, whether or not the
view was shown and whether or not the row fitted the view's capacity. Each delegate held three ShadowedTexts (each
with two Text items, a Loader and a surface-ink binding), ArtworkFadeImage behind a MultiEffect mask, and a
LegibilityRow. On the frosted surface material every ink binding solves contrast. An all-new commit therefore built
about 24 heavy delegates, of which the screen showed 4 (a 2 × 2 Grid).

Offscreen, with the real QML, 12 rows and no material: 593 items, all-new commit 26.9 ms, one new story 8.8 ms.

## Fix

Each delegate keeps a light shell: geometry, hover, tap and, in the Grid, the LegibilityRow. Row identity and
reconciliation are unchanged. Artwork and text sit in a Loader that is active only while the row is inside the
active view's capacity (`listCapacity` for List, `visibleCapacity` for Grid). A row entering capacity on a resize
builds its content then. Content still changes only at the body fade's opacity zero, so nothing pops.

Offscreen after: Grid 249 items, all-new 15.8 ms, one new 4.2 ms; List 305 items, 16.6 / 4.2 ms.

Same D1 OpenGL session after the fix (`n52h_feedcommit_after_opengl`, 5ee249a91): no run gap over 38 ms (worst is
Glass Shatter at 37.4, a render-thread gap). The feeds' startup first paints, the same delegate build, dropped from
52-92 ms to 18-23 ms (`FEED_GUI_DELIVERY`). The session did not prove that a mid-run article commit happened.

## Related finds

- Every run end read as a ~45 ms "stall": a transition session's wakes are the native run's ticks. They stop when the
  run ends, and the idle GUI after them crossed the sampler's 40 ms threshold. The session driver now rests the
  sampler at `set_transition_run(None)` (`GuiStallSampler.note_rest`).
- The sampler signalled its observer thread on every wake, a GIL hand-off each frame, while the admitted hook ran
  about 64 fps against 164 without it. While it is watching, the observer now times its own wait from the last wake.
  After the fix, the admitted session ran at 164.4-164.9 fps with 1 stall (49.8 ms, GUI in `app.exec`, not at a
  run end), against 12 run-end stalls before. The before session's swap gap was locked at 15.5 ms, though, so a
  display refresh difference may account for part of that fps change.

## Guards

- `tests/test_qtquick_feed_component_load.py::test_feed_builds_content_only_for_rows_the_active_view_shows`. Control:
  the previous QML builds rows 0-11 against a capacity of 4 (Grid) or 6 (List).
- `tests/test_gui_stall_sampler.py::test_a_watching_sampler_is_not_signalled_by_every_wake` (control: 61 signals for
  61 wakes) and `::test_wakes_that_end_on_purpose_are_not_a_stall` (the unrested variant reports the quiet).
