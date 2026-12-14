# R-267 | Feed rows on their way out built their content

**Status:** fixed 29 Nov 2026 (operator's 28 Nov 23:40 Vulkan run). Present since the feed delegates gated their
content on the active view's capacity (3fa9bb0d1, 28 Nov 21:31). Owner: `rendering/quick/qml/FeedPresentation.qml`
(the List row and Grid card delegates' `visible` and `contentAdmitted`). Regression bar:
`tests/test_qtquick_feed_component_load.py::test_feed_rows_on_their_way_out_never_build_content` (the old QML fails
it: every removed row past capacity built its content). Evidence: the operator's `logs/gui_stall_stacks.log` entry
`gui_stall wall=2026-11-28 23:41:21` (total 156.4 ms).

## Symptom

At 23:41:21.53 every frame-trace event (GUI wakes, Qt frames, native draws and swaps) stopped for about 141 ms and a
swap gap of 168 ms followed. The out-of-process publisher kept producing (revisions 5023 to 5036). The stall sampler
caught the GUI thread in `FeedPresentationModel.commitPendingContent` -> `FeedRowsModel.replace_rows` ->
`endInsertRows`. That is an article commit, landing at the feed body fade's opacity zero, after a feeds refresh at
23:41:20.

## Cause

1. A row the model removes gets `index` -1 before Qt releases its delegate.
2. The delegates gated `visible` and `contentAdmitted` on `index < capacity`, which holds for -1. Every removed story
   therefore turned visible, activated its content Loader and built its artwork, mask effect and three text items,
   only to be destroyed in the same call.
3. An article refresh that replaces the whole set removes every story. Headless, removing 40 rows took about 38 ms and
   80 rows about 83 ms, against 1 to 3 ms with the guard. Building the new rows' shells and visible content is the
   rest of the commit (about 25 ms for 40 stories headless; the product has a scene graph on top).

## Fix

Both delegates require `index >= 0` before they are visible or admit content. A replaced 40-story feed now commits in
about 28 ms headless instead of about 50 ms.

## Why it hid

- The capacity gate was added to stop a 250 ms commit that built every story twice, and it did. The remaining stall
  looked like the cost of that gate's own insertions, and the stack sampler shows the insert, not the removal before it.
- Nothing observable survives: the dying rows' content is destroyed in the same call, so no test that inspects the
  tree afterwards sees it.

## Lessons

1. A delegate's `index` is -1 while it is being removed. Any `index < n` gate needs `index >= 0`.
2. To check what a model change builds, count the builds during the change (Loader `loaded`), not what exists after
   it.

## Follow-up (14 Dec)

Each delegate shell outside capacity cost about 0.2 to 0.4 ms to build headless, in both views: the hidden view kept a
shell for every row too. The hidden view now builds none. Each view's `Repeater` has the row model only while that
view is active, so a 12-story card (the default item limit) no longer builds 12 hidden twins on every article commit
(about 2.4 to 4.8 ms headless). A view switch builds the new view's shells once and releases the old view's. Regression
bars: `test_feed_builds_content_only_for_rows_the_active_view_shows` counts both views' shells, and
`test_a_view_switch_moves_the_shells_to_the_new_view`.

Still built: the active view's shells past its capacity (12 stories against the 4 to 8 a card shows, about 0.2 to
0.4 ms each). Removing them needs a row window inside `FeedRowsModel`, whose narrow identity-keeping diff would then
have to re-check the window's edge on every insert and move. That risk outweighs the 1 to 2 ms it would save. Revisit
only if article commits show on the frame path.
