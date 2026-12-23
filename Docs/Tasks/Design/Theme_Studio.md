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

## Scope and status

**Step 14, after [M4](M4_Appearance.md).** Enter from **Settings → Themes → OPEN STUDIO** beside the
unified selector. Use one Qt Quick editor with the interaction quality of Visualizer Studio. The M4 loader,
resolver and two production projections remain authoritative. Keep future player skins outside this work.

## 1. Launch and return through the existing session

- [~] In `ui/tabs/themes_tab.py`, follow the launcher treatment in `ui/tabs/media/spec_mode_builder.py`.
  Reuse the Settings-owned Studio opening and retirement path, `ui/studio/presence.py::WindowPresence`
  and the nested-session boundary in `engine/settings_session.py`. Separate reusable editor chrome and
  lifecycle from Visualizer-specific audio, camera, worker and preset machinery in `ui/studio/controller.py`.
  **Built 22 Dec:** `ui/studio/editor_controller.py`, `editor_bridge.py`, `EditorShell.qml` and `settings_entry.py`
  carry both Studios; the Theme Studio's own parts are in `ui/studio/appearance/`.
- [~] First prove a minimal editor with the selected theme in a real hosted preview. Guard re-entry. Keep
  Settings visible until the first presented Studio frame, then concealed and non-interactive. Return once to
  the same QWidget, selected pill, scroll and focus. Handle failure before first frame, surface loss, repeated
  close, quit and Settings destruction. Verify no stale callbacks, hidden animation, duplicate sessions or
  focus bounce using [A2/A3](../../Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md).
  **Built 22 Dec** ([how it works](../../Architecture/Settings_Theme_Architecture.md#theme-studio)); proved by the three
  `test_theme_studio_*` files and `tools/theme_studio_live.py` on a private desktop. Windows' own blur is not captured
  there and is not verified.
- [~] **The first opening held Settings for about 1.3 s (22 Dec).** Measured on the click: 0.8 s is the native core
  attaching to the window (`rendering/native/loader.py::attach_host`), 0.27 s the window's own creation; the second
  opening takes 0.6 s, later ones 0.15 s. The Visualizer Studio attaches the same way. The attach's 0.6 s are NVIDIA's
  NGX asked on the GUI thread; the core now asks it once, off that thread ([Side defects](../SideDefects.md)). With its
  build the first opening holds Settings for 0.6 s and every later one for 0.2 s; what is left is the window's own
  creation and `vkCreateDevice`.

## 2. Author a reversible draft

- [~] Begin from the selected **authored** M4 document. Keep a private immutable baseline, editable draft
  and separate resolved preview. Validate through the production schema. Never bake a personal Style Override
  into a theme by reading back the effective colour. Ensure opening or browsing performs no writes.
- [~] Derive the role browser and typed editors from M4 descriptors. Cover both scopes, all roles and admitted
  sub-semantics, including material, face/border colour and bias, width, four radii, presentation preference,
  typography, contrast and guards. Let the operator locate the affected component from the role and vice versa. **Built
  22 Dec:** the side panel (Parts and Colours, one editor below), Pick a Part on the stage and Show in the editor ([how
  they work](../../Architecture/Settings_Theme_Architecture.md#theme-studio)). Every part the list shows is on a page of
  the stage since section 3's first box, or the Studio says where it is.
- [~] Show inherited source, authored override and final effective value, including any masking user override.
  Provide one-click revert to inheritance or the original value as appropriate. Test an inherited role, explicit
  zero, a masked child and a parent edit with two differently overridden children. Revert must remain undoable.
- [~] **Whole colour sets at once (operator, 22 Dec).** "Every colour that is XYZ can be changed to YXZ in one go if
  wanted." The editor lists the distinct colours the theme itself authors, each with its number of uses and where they
  are; choosing one and picking another colour changes every use together, live on the stage and as one undo step. A set
  is every authored value with the same red, green and blue, whichever scope or kind it is in (colour roles, shadow
  colours, gradient stops, the backdrop tint); each keeps its own transparency. Uses can be left out one by one or by
  scope (Settings only, Widgets only). Inherited roles are not uses: they follow their parent. Test: two roles of one
  colour with different transparencies, a left-out use, a shadow and a gradient stop, one undo back, and a new colour
  that already exists in the theme (the sets join, undo parts them again).
- [~] Coalesce one continuous gesture into one undo step. Exercise undo/redo, redo invalidation on branching,
  dirty state, invalid input and scope changes. Check that edits invalidate only the affected views and that
  an unchanged draft performs no repeated parsing, catalogue scans or frame work.

## 3. Prove production previews

- [~] Route resolved drafts to the real Settings surface/QSS and native material projection, plus actual
  Quick ordinary widgets, Media with controls and volume, Context Menu and fullscreen overlays. Use test-owned
  content and preview-scoped state. Keep the concealed Settings editor isolated. Establish a supported native
  preview host for the HWND material first. A recreated QML imitation or static swatch cannot verify it.
  **Built 22 Dec** ([how it works](../../Architecture/Settings_Theme_Architecture.md#theme-studio)): eleven pages of the
  real Settings window with its own popups and menus, each at rest, under the pointer, pressed and disabled, and eight
  of the display (every card family, the cards' own menus, the context menu and its submenu, PAUSED and the corner
  controls). Two tests hold it: every listed part is on a page, and what is not listed changes no page. Parts nothing
  SRPSS draws takes are left out of the list and keep their values ([Side defects](../SideDefects.md)).
- [~] Compare each preview with its corresponding product surface under the same geometry, DPI, backdrop and resolved
  theme. Use real light/dark backgrounds at 100% and 150%, move between DPRs and resize. Check material edges, opacity,
  corner rings, text, contrast, control states and guard inheritance. Deliberately stale one projection in a test to
  prove the comparison detects it. **Built 22 Dec** (`tests/test_theme_studio_parity.py`): every page of both views,
  edited into a theme, against a second preview process started with that theme, dark at 100% over the bright backdrop
  and light at 150% over the dark one; the Settings pages also against the window built with the theme chosen in its
  profile. An edit of only one half that is held back is seen on that half's pages and on no other. It found six
  differences, all fixed. Not covered: the cards against a running saver's window (the stage is the same display unit,
  never its own window).
- [~] Trace input to first changed preview pixels, CPU/GPU p50 and p90, allocations, underlay captures and idle
  activity. Rapidly drag, switch targets, undo and close. Fence queued preview work by draft/session revision. Check
  that hidden targets retire and that repeated entry does not grow resources. **Measured 22 Dec** (stage 1148 x 650 at
  100%, wall time; no GPU timers): one edit to its first changed pixels takes 36 to 51 ms on the display's pages and 64
  to 103 ms on Settings' (p50; the longest of nine 117 ms). A drag draws 20 to 29 pictures a second on the display's
  pages and 7 to 12 on Settings'; the control under the pointer follows at once, and of the values in between only those
  that are drawn are built. Settings' share is Qt's own `setStyleSheet` on the shown page's widgets, already only on
  those whose text changed. A stage nobody touches draws nothing and takes no processor time (0 to 16 ms in 3 s). Its
  memory grows with the first look at each page, to 0.68 GB in use of 1.83 GB committed (0.13 of 0.84 GB before the
  first page), and five more rounds of every page change neither that nor its handles or threads. Open: GPU p50 and p90;
  what the committed but unused memory is for.

## 4. Save, cancel and exchange

**What each does (22 Dec).** A user document's ID is the hash of its content, so a saved theme is never written over: a
save is a new file and a new selection, which the outer Undo, Revert Changes and the saver's own renewal already follow.

| The draft is of | Save | Save As New Theme |
|---|---|---|
| a shipped or the built-in theme, or a file just imported | asks for a name, becomes a theme of the user's own | the same |
| the working copy (`custom`) | the same, and the working copy it was made from is no longer kept | the working copy stays |
| a theme of the user's own | the new version takes its place in the list, its name and its star | asks for a name; the old one stays |

- The version a save replaces is **set aside**, not deleted: `themes/set_aside/` keeps it, because Undo and Revert
  Changes in Settings, the other product (saver and Dashboard share the folder, each with its own selection) and an
  older snapshot may still name it. It resolves by its ID, is listed only while it is the selection, and an Undo or a
  revert that selects it puts it back in the list.
- File, selection and rollback are one: the file is written and read back, then the choice is stored in one write (one
  Undo step in Settings), then the old version is set aside. A failure before the last step removes the new file again,
  leaves the selection and the active theme as they were, and the draft stays open and modified.
- After a save the Studio goes on with what was saved: Modified and Revert measure from there, the edit history stays.
- **Close with unsaved changes** asks: Save, Discard or Keep Editing. When nobody can be asked (quit, Settings gone, a
  lost window) the draft is kept as a theme of its own, "<name> (unsaved)", and nothing is selected.
- **Export** writes the draft as it stands, never into SRPSS's own theme folders. **Import** reads a file through the
  production loader into the draft as one undoable edit: nothing is selected or saved until the user saves, and a save
  then always asks for a name.

- [~] Validate and serialize through the same M4 IO used at startup. Protect built-ins and personal files. Stage an
  editable user result through the existing Settings transaction. Define file publication, selection and rollback
  together so failed Save leaves the draft recoverable and outer Settings revert restores the prior effective selection.
  Exercise successful Save, reopen, restart and outer undo/revert. **Built 22 Dec** (`ui/appearance_user_files.py`,
  `ui/studio/appearance/theme_files.py`), tested with a refused file and a refused settings write, a restart, one Undo
  and Redo in Settings, Revert Changes on a live session and the other product's choice
  (`tests/test_theme_studio_saving.py`).
- [~] Cancel and discard must remove preview effects and preserve unrelated Settings edits. Test close while
  dirty, save failure, lost preview, cancelled chooser and duplicate close events. Keep the original files and
  active theme unchanged on refusal.
  **Built 22 Dec,** every named case tested. A quit while the question is up, too: the edits are kept.
- [~] Export a validated draft and import into a draft through the production loader. Test round-trip,
  malformed and future versions, ID collisions and denied writes with private fixtures. Report precise errors.
  Verify importing cannot silently select a theme, overwrite a file or bypass validation.
  **Built 22 Dec.** Seven kinds of file that are no theme are each refused with their reason.
- [~] Extend the real Settings session Studio round-trip and theme transaction tests. Run the relevant cases in
  `tools/live_check_settings_session.py` for first-present, paint, focus and retirement. Independently inspect usability
  at both DPRs and parity of every preview family before retiring this checklist. **22 Dec:** proved by
  `tools/theme_studio_live.py` instead, which opens the real Settings and Studio windows on a private desktop (names
  typed, keys pressed, buttons clicked): save 0.2 to 0.4 s, back in Settings 0.4 s after a save at the close, nothing
  left after a quit with edits. Over the running saver, `tools/studio_harness.py --hidden --theme-studio` (hidden on
  Display 1, the frozen profile) opens Settings from the saver's own menu, edits the card colour, saves a new theme and
  closes: the theme the profile chose is the one the saver draws, and every card behind has the new colour
  (`20261222_stage5_over_saver/frames/before.png` and `after.png`). `tools/live_check_settings_session.py` itself still
  refuses a Studio. Usability and parity wait for the lead's audit.
- [~] **The Visual Auditor's findings on the Studio itself (22 Dec).** The saved notice goes with the next edit; Save is
      the filled button while there are changes; questions stand in the Studio's own dimmed window with Discard apart;
      what is edited is outlined, or the stage offers the page that has it; the Studio keeps fixed colours. "Open
      Studio" on the Themes page did not change with Buttons, Surface because it is drawn from the Mode Buttons' colours
      like the two choices beside it: no missing role, no stale preview. On the themes themselves: light cards are as
      solid as their text needs ([why](../../Architecture/Card_Surface_Materials.md#33-legibility)), a submenu casts its
      menu's shadow, an open list is its own colour with a visible chosen row, the selected page and pill stand out in
      every dark theme, and the colour dialog has every popup's body and no black bar. Before and after, each view and
      theme beside itself: `.artifacts/evidence/settings/theme_studio/20261222_auditor_fixes/`. Tests:
      `tests/test_theme_studio_questions.py`, `tests/test_theme_studio_locate.py`,
      `tests/test_theme_studio_lifecycle.py`.
- [~] **The auditor's second list (23 Dec).** The auditor chose the new version in all 21 pairs; these were left. In the
      Studio: every piece of the edited part has its own line in the Studio's own blue, pieces of two cards never join,
      and the part list starts and ends with the search box. In the product: a submenu's lit bar is the pointer's and
      evenly inset, the row whose submenu is open stays lit, disabled menu rows read at 3:1 in all shipped themes, light
      text on the wallpaper keeps its full shadow, popups mark their main button, the colour dialog and Guided Setup's
      last page. Pictures: `.artifacts/evidence/settings/theme_studio/20261223_last_list/`. What was left for later is
      in [QoL](../QoL.md) and [Visual Improvements](../VisualImprovements.md), box 12.
