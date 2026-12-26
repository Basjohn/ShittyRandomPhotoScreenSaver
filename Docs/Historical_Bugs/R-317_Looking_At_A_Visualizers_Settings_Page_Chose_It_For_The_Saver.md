# R-317: Looking at a Visualizer's Settings page chose it for the saver (2026-12-26)

**Status:** fixed; its audit found two more faults, mended below. The rule:
`Docs/Architecture/Settings_Bucket_Persistence_Contract.md`, "The page looked at and the chosen Visualizer". Bar:
`tests/test_settings_chosen_visualizer_two_owners.py`.

## What was seen

One looked through a few Visualizers in Settings, went on to other tabs, closed, and the saver ran another Visualizer
than before (operator, 24 Dec). Nothing had said that a pill's click chooses.

## Cause

One name stood for two things. `VisualizersTab._select_mode_page` ended in a save, and every save of the page wrote the
page's mode as `widgets.spotify_visualizer.mode`, which is the Visualizer the saver shows. The merge relied on it: it
read back from that same key whose preset and Custom slot the save was for.

## Fix

The page's mode stays with the Visualizers tab, and the merge takes it from there. A save of the page no longer states
`mode`, nor the shared Rainbow keys that mirror the chosen Visualizer's. `VisualizersTab.choose_shown_visualizer` writes
`mode` once, when the user closes Settings on another Visualizer's own page. A Custom entry's `mode` is its own mode
(`extract_visualizer_snapshot` copied the section's).

The click's save had one more reader: a Custom slot chosen in the saver and never edited got its first entry from it.
Without the entry the Studio's Save Camera lost Custom's home at the next edit. The two narrow camera writes make the
entry themselves now, from the section's values (`_custom_entry_of`).

## What the audit found (26 Dec)

- **A visited page changed its values.** Moving a preset on one page fills every built page again, all from one section
  with only that page's preset laid over it. The click's save had hidden it: it stored the preset's values of each page
  one opened. Without it a page came back with the stored values beside the preset's name, and Move To Custom kept them
  (Extruded Bubble: 47 of 136). Each page is filled with its own mode's preset now (`visualizer_page_config`).
- **A layout slot's Visualizer was undone at the close.** The page left on Visualizers, clicked or not, chose itself
  over what the slot had just brought. A page chooses only over the choice it was opened over now
  (`_stand_over_choice`, `entry_outdated`).

## Lesson

Dropping `mode` from the save alone sent every edit into the chosen Visualizer's Custom slot: all 34 cases of the test
written first failed on it. Before a key loses a writer, find who reads it back to mean something else, and who lived
on what the write did beside it: here three did (the save, the first Custom entry, the pages filled again).
