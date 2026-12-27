# Foundry UX Audit (14 Nov 2026)

## Summary

What still slows or misleads the person who runs the Build Foundry and the Godzip Foundry many times a day. This work,
and the Build Foundry's move from Tkinter to PySide6, is one box in the Product checklist.

## Index

- [Build Foundry](#build-foundry)
- [Godzip Foundry](#godzip-foundry)
- [Across both](#across-both)
- [Not verified](#not-verified)

## Build Foundry

Tkinter (`tools/build_runner.py`), with a headless twin (`--mode github --run`). The common GitHub flow is already
cheap; the weaknesses are feedback during the long wait and a few opaque moments.

High:

- **Concurrent jobs share one progress line.** A row shows only the first part of the status (`split(" · ")[0]`), and
  the step goes to the one `_progress_detail` label, overwritten by whichever job polled last. Show "Building · step"
  per row and make the line a summary ("2 of 4 done, 1 building, 1 queued").
- **No "usually takes N".** Rows have an elapsed clock, but the last successful duration per job is not kept or shown,
  so a long queue cannot be told from normal.

Medium:

- **Pre-flight text is cut to five items** (one note, two errors, two warnings, joined on one line). List every item,
  one per line.
- **The commit being built is buried** in the first pre-flight note. Show a fixed chip row: branch, short HEAD, clean or
  dirty, pushed or ahead, amber when HEAD is not on origin.
- **Pre-flight re-runs on every mode switch**, with its audits and `gh` calls; show a "Checking" state and cache per
  mode for about a minute.
- The selected mode is only a darker amber (no border or underline).

Low: Emergency Stop sits beside Start at the same weight with no confirmation; the subtitle is four lines of static
text; headings ask for `Jost`, which the file does not register, so Windows may substitute; no Ctrl+Enter for Start and
no Ctrl+A for All.

CLI: add `--list-jobs` (keys are only in the `--select` help); `--select` without `--run` is silently ignored; headless
`[FOUNDRY]` lines carry no time.

## Godzip Foundry

PySide6 (`tools/godzip_foundry.py`), a dense and capable frameless shell.

High:

- **Long operations show only an indeterminate bar**: no elapsed time, no count, no cancel. Add a
  `progress(done, total)` callback from the core, elapsed seconds, and Cancel for read phases; say what a fenced
  mutation is doing.

Medium:

- Faint hint and status text is low contrast on the panel grey.
- ALL CAPS tabs and main actions beside Title Case buttons; Title Case everywhere except short tags, and shorten "MOVE
  CHECKED TO /DELETEME".
- A new zip defaults to the repository's parent folder, which in a worktree is inside `.claude`; default to the last
  output folder, else Downloads.

Low: the Apply tab's empty table has no "drop a GODZIP here"; Create remembers no selection; the Cmd tab's second
section is cut at small heights (window minimum 900 x 680); "DPI: per-monitor-v2" debug text is always shown.

## Across both

Every fix exists twice: the Build Foundry draws its own titlebar, scroll track and checkbutton in Tk (about 600 lines of
window plumbing). A PySide6 port reusing `foundry_chrome.py`, the popup dialog and the thread bridge removes that and
gives it the Godzip look and keyboard handling. Both should share status colours, the elapsed display and one failure
dialog with "Copy Details".

## Not verified

No finding was judged on a shown window (the grabs of the audit were offscreen), so colours, contrast and 150 % scaling
rest on the code.
