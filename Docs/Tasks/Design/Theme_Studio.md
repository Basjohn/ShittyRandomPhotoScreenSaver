# Theme Studio · Current-product appearance authoring

## Summary

The sheet for Theme Studio (step 14, after M4): a Qt Quick editor opened from Settings, Themes, OPEN STUDIO, over the M4
loader and projections. It covers launch and return through the existing session, a reversible draft with
inherited-versus-override display, previews proved against the real product surfaces, and save, cancel and exchange
through the production IO.

## Index

- [Scope and status](#scope-and-status)
- [1. Launch and return through the existing session](#1-launch-and-return-through-the-existing-session)
- [2. Author a reversible draft](#2-author-a-reversible-draft)
- [3. Prove production previews](#3-prove-production-previews)
- [4. Save, cancel and exchange](#4-save-cancel-and-exchange)
- [5. What is left](#5-what-is-left)

## Scope and status

**After [M4](M4_Appearance.md).** Opened from **Settings → Themes → OPEN STUDIO**; in main, `[~]` until the Visual
Auditor and the lead have closed it. One Qt Quick editor over the M4 loader, resolver and two projections; player skins
are outside this work. How it works, and why, is in [Settings Theme
Architecture](../../Architecture/Settings_Theme_Architecture.md#theme-studio); this sheet holds what is proved and what
is left.

## 1. Launch and return through the existing session

- [~] Built: the shared editor chrome and lifecycle (`ui/studio/editor_controller.py`, `editor_bridge.py`,
  `EditorShell.qml`, `settings_entry.py`) with the Theme Studio's own parts in `ui/studio/appearance/`. Proved by the
  `test_theme_studio_*` files and `tools/theme_studio_live.py` on a private desktop.
- [~] The first opening holds Settings for 0.6 s and later ones for 0.2 s; what is left is the window's creation and
  `vkCreateDevice` ([side defects](../SideDefects.md)).

## 2. Author a reversible draft

- [~] A private baseline, an editable draft and a resolved preview; typed editors from the role descriptors; inherited,
  authored and masking values side by side with one-click revert; one undo step a gesture; nothing written by opening or
  browsing, and a personal Style Override never baked into a theme.
- [~] **Whole colour sets at once** (operator, 22 Dec: "Every colour that is XYZ can be changed to YXZ in one go if
  wanted"). Built (`colour_sets.py`).

## 3. Prove production previews

- [~] The stage draws the real Settings window, popups and every card family; `tests/test_theme_studio_parity.py`
  compares every page with a second process or a window started with that theme, dark at 100 % and light at 150 %.
- [~] Cost (stage 1148 x 650 at 100 %, wall time): an edit reaches the screen in 36 to 51 ms on display pages and 64 to
  103 ms on Settings pages (p50); an untouched stage takes no processor time; memory grows with the first look at each
  page to 0.68 GB in use and then stays.

## 4. Save, cancel and exchange

| The draft is of | Save | Save As New Theme |
|---|---|---|
| a shipped or the built-in theme, or a file just imported | asks for a name, becomes a theme of the user's own | the same |
| the working copy (`custom`) | the same, and the working copy it was made from is no longer kept | the working copy stays |
| a theme of the user's own | the new version takes its place in the list, its name and its star | asks for a name; the old one stays |

After a save the Studio goes on with what was saved: Modified and Revert measure from there, the history stays.

- [~] Save through the startup loader, with a refused file, a refused settings write, restart, Undo and Revert Changes
  proved (`tests/test_theme_studio_saving.py`).
- [~] Cancel and discard: every named case tested, a quit while the question is up too.
- [~] Export and import through the production loader; seven kinds of file that are no theme are refused with reasons.
- [~] Real windows: `tools/theme_studio_live.py` (private desktop) and `tools/studio_harness.py --hidden --theme-studio`
  (over the running saver).
- [~] The Visual Auditor's findings on the Studio (22 and 23 Dec) are fixed
  (`.artifacts/evidence/settings/theme_studio/20261222_auditor_fixes/`, `20261223_last_list/`;
  `tests/test_theme_studio_questions.py`, `_locate.py`, `_lifecycle.py`). Left for later: [QoL](../QoL.md) and [Visual
  Improvements](../VisualImprovements.md), box 12.

## 5. What is left

- [ ] Compare Windows' own blur behind the real Settings window with the one the stage draws, once, on a real desktop.
- [ ] Compare the cards on the stage with a running saver's window under the same theme.
- [ ] Measure the Studio's GPU time (p50 and p90) at an edit and at rest, and find out what the memory is for that it
  commits and does not use.
- [ ] `tools/live_check_settings_session.py` refuses a Studio window: let it open the Theme Studio, change a colour,
  save and leave.
