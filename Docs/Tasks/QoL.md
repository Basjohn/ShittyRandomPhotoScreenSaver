# Deliver the quality of life round

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for the quality of life round that precedes the new modes. It has overlay control glyphs (built,
with a background-aware colour left), Extruded Bubble preset whole-scene checks, the accepted suggestions with their
alignment, backdrop and Studio material rules, and the Context Menu pill for configuring the context menu. It also lists
Guided Setup follow-ups and a theme catalogue release question.

## Index

- [The QoL round (operator, 23 Nov; placed before the new modes 29 Nov, section 1's
  Order…](#the-qol-round-operator-23-nov-placed-before-the-new-modes-29-nov-section-1s-order-step-11)
- [QoL round, accepted suggestions (operator, 29 Nov; from
  `Docs/QoLSuggestions.md`):](#qol-round-accepted-suggestions-operator-29-nov-from-docsqolsuggestionsmd)
- [Accepted 24 Dec (operator: "I accept all those new QoL Suggestions from
  you")](#accepted-24-dec-operator-i-accept-all-those-new-qol-suggestions-from-you)

#### The QoL round (operator, 23 Nov; placed before the new modes 29 Nov, section 1's Order step 11)

**Context**

- A substantial round of product QoL improvements from the remaining current-plan defects and operator priorities.
  M4 and Theme Studio follow it as section 1's step 14 (operator, 11 Dec).

**Checklist**

- [~] **Overlay control glyphs (operator, 11 Dec; design `Docs/Future_Work/Pause_Controls_and_Hidden_Work.md`, decisions
      6-8).** Built 14 Dec: Pause (Resume while paused), Settings and Exit top right
  with tooltips, the role `overlay.control.glyph` (the button role comes with M4). Minimize is parked, built but not
  drawn, deferred until SMP needs it (`Docs/Future_Work/Minimize_Options.md`). Left: background-aware colour, last and
  optional (decision 8: once per image on the decode path; omitted if it costs anything recurring).

- [~] One spelling for colour labels: "Colour" everywhere in Settings and the Studios (22 Dec; labels, picker titles and
  tooltips only, keys unchanged; held by `tests/test_colour_label_spelling.py`).
- [ ] Extruded Bubble's existing presets as whole scenes (operator, 8 Dec: "Yes for the box but their default positions
  must not lose fidelity/activity/busyness"): each curated EB preset is checked from the default view, the four sides,
  above, below and a travelled position against `Extruded_Bubble/Target.md` section 8's whole-scene rule, and the ones
  whose lighting or bubble bands are hyper-focused on the default view get their gaps filled. The default view must
  not lose fidelity, activity or busyness: its stills and a 10 s WebP before and after, side by side at full resolution
  (density, motion, light and shafts at least as rich), judged by the lead; a preset whose gaps cannot be filled
  without that loss stays as it is, with the record. Authored through the spec's controls and
  `tools/visualizer_preset_author.py`, never a test on preset values.
#### QoL round, accepted suggestions (operator, 29 Nov; from `Docs/QoLSuggestions.md`):

**Context**

- Settings control alignment rule (landed 5 Dec): every combo box and spin box sits left-aligned in its row, and each
  combo box is as wide as its longest item plus a small style padding, never clipped, never oversized. One rule in the
  shared styled controls, not per tab (no per-tab width constants, no minimum widths pinned in tests); the width follows
  the model, with no timer or poll. Check every tab and the Studio at 100 % and 150 % DPI on full-resolution crops.
  Reference: `tools/settings_border_experiment.py --controls` (evidence
  `.artifacts/evidence/settings/control_alignment/`); tests `tests/test_control_alignment.py`,
  `tests/test_spin_columns.py`, `tests/test_studio_control_alignment.py`. The offscreen capture cannot judge the Studio
  (QML) or a popup's own width.

- Backdrop rule (operator, 5 Dec): "Varied backgrounds for tests should use one of my wallpapers or two for light and
  dark, this is the same request made about the visualizer recording tool". Captures use a dark and a bright
  PERSONALSET wallpaper (`Usu_Underwater_Lab_1440p.png`, `656207.jpg`; `--wallpapers` names others). Every later
  capture, probe and brief that needs a backdrop uses those wallpapers, never a generated pattern.
- Proof rule for material previews (operator, 5 Dec): "Material previews should always have a varied background to
  judge value properly." Before/after captures sit over a varied backdrop (several hues and light and dark regions
  behind the window), never a flat colour, on at least one light and one dark theme; text contrast on the cards and
  controls is measured before and after so legibility is shown, not asserted.
- Studio material density (operator, 5 Dec: "make the materialed areas about 30% less dense in material."):
  `MATERIAL_DENSITY = 0.70` in `ui/studio/theme.py` for cards, controls, toolbar and title bar; the window surface and
  opaque themes are untouched and the readable-alpha checks still run after it. Rerun with
  `tools/studio_material_capture.py` offscreen (`.artifacts/evidence/studio/material_density/`; lowest text contrast
  5.9).
- Studio test rules: a change to a Studio commit route runs the Studio drag, lifecycle and view files before merge,
  not only the new route's own tests. A run brief for the Studio test set must say the tests keep their own windows
  off screen and the environment is not to be changed (Qt's offscreen platform puts the native path on the software
  renderer and fails hundreds of tests that pass normally). The sphere test needs the compiled core, so it is checked
  in the main checkout, not a worktree.

**Open work**

- [~] The General page's shadow amounts are ordinary form rows (22 Dec): no fixed 220 px, the column gets its width from
  the shared rule (`ui/settings_control_columns.py`), and `tests/test_spin_columns.py` now refuses a spin box whose
  width a tab fixes.
- [~] **Alignment and wasted space in Settings** (operator, 23 Dec: "should also check for alignment issues and wasted
  space (where two related settings could sit side by side instead of making the boxes even longer)"; together with the
  Studio leftovers below). **Built ([Settings_Alignment.md](Settings_Alignment.md): the list, what the lead decided and
  how far it is; 23 Dec).** Left over: a column is not re-measured when a number box's range or unit changes without a
  style pass. No page does that; the box itself always grows with its text, only the shared edge would be off. From the
  Visual Auditor (23 Dec):
  - [~] Widgets → Setup: a dot that was on turned grey under the pointer and nothing said what grey means. It stays
    white now and its ring gets stronger, on every check box.
  - [~] The same page: Enable All stands under the dots.
  - [~] The theme list and Guided Setup's lists in columns end at a whole row at every height
    (`OutlinedListWidget.whole_rows`).

- [~] Studio leftovers (23 Dec). The "Preparing the production scene" chip takes the panel's colour, so a light theme's
  dark text can be read. The fixed widths hold their words with room to spare in the widest interface font: the colour
  picker's hex field 56 of 68 px, the brush panel's longest label 82 of 92, its values 32 of 44; chips take their width
  from their text. The visible window on a real exit has its test since: `tests/test_studio_exit_vulkan.py` ends the
  process with the Studio's own window open, with an unwired control.

- [~] **Layout → Context Menu pill (operator, 4 Dec; QoL):** add a
  `Context Menu` pill to the existing Layout tab/pill registry, never a parallel navigation/state owner. It edits a
  canonical ordered set of stable context-menu row IDs with circular checkboxes so users can slim the menu down or
  bulk it back up; migration/defaults reproduce today's menu exactly. Separators collapse around hidden sections,
  no empty submenu remains, and disabling a row means no hidden action/hit target remains. The setting changes only
  menu composition, not the action owners, admission rules or display-generation routing.
  Built 22 Dec, waiting for the lead (Spec, "What the right-click menu holds"; tests
  `tests/test_context_menu_rows.py`; pictures `.artifacts/evidence/settings/context_menu_pill/20261222_first/`).
  - [~] Put a live preview beside the controls where the available width permits. Build the preview from the **same
    immutable `QuickContextMenuEntry` descriptors / production composition function** used by
    `QuickContextMenuModel`, with a preview action sink, rather than copying labels or inventing a mock menu model.
    It updates immediately as combinations change, demonstrates separator/submenu collapse and remains inert.
  - [~] A **Pause** row (operator, 12 Dec): it toggles the `user` reason and reads Resume while a user or auto pause
    holds; resuming uses `PauseOwner.manual_resume` (13.6, landed), never clearing the Settings pause (pause design
    decision 11).
  - [~] Add **Select Preset** and **Select Layout Slot** as new production dropdown/submenu rows and include them in the
    configurable list by default. (Select Preset itself landed ahead of the pill, Small Changes box 3:
    `QuickPresetMenuRows` and Visualizer Reference §14A; the pill still owns its configurable-list row.) `Select Preset`
    reads the current Visualizer/preset catalogue through its existing mutable preset owner and capability/current-mode
    guards; it never pins shipped preset names/counts in tests. `Select Layout Slot` routes through the existing
    layout/CUSTOM slot owner and profile/display guards; it never writes layout files directly. Both use the same
    retained-menu lazy publication, generation/admission, pointer/hover corridor, unavailable/disabled-state and
    action-dispatch protections as the existing Change Transition/Change Visualizer dropdowns. No second selector
    controller.
  - [~] Inventory the present menu first (Images, transition/Visualizer choice, Settings, layout edit/save/cancel/
    reset, dimming, Interaction Mode, Exit) so configuration cannot create duplicates. **Optional candidates require
    a later operator choice before admission**: only propose functions that already have a canonical action owner,
    such as Pause/Resume slideshow, a fullscreen-Visualizer/Now-Playing visibility shortcut, or source selection if
    those authorities are cleanly reusable. The two rows above are the only new actions pre-approved here.
    None of the candidates was added.
  - [~] Proof: default composition is descriptor-for-descriptor today's menu plus the two approved new selectors; a
    handful of representative subsets plus all-off and all-on give stable ordering and separator collapse; preview
    descriptors equal production descriptors; hidden menus still rebuild lazily only on next open while an open menu
    updates immediately; profile/capability/generation guards refuse stale or unavailable selector actions; no-op
    Settings changes move no revision; repeated open/change/close creates no recurring model/timer work. Use synthetic
    test-owned presets/layout slots, never mutable operator content as a regression fixture.
- [~] **Visualizer Capture Studio uses a real SRPSS wallpaper (operator, 4 Dec; QoL):** built 22 Dec
  ([Release Media](../Reference/Release_Media.md), "A wallpaper behind a capture"). The default is
  `assets/usu/Usu_Underwater_Lab_1440p.png`, fitted through the product's wallpaper Fill crop, with a Wallpaper row to
  choose another picture or the plain grey; release showcases keep their grey (operator, 17 Oct).
  - [x] The picture is there (23 Dec, `assets/usu/Usu_Underwater_Lab_1440p.png` in the main checkout; private, never
        committed).
  - [ ] Unproven: a capture drawn over the picture (needs the native core; `tests/test_capture_studio_vulkan_gpu.py`).
- [ ] **Border Studio's Showcase page: an audit and some care (operator, 24 Dec; early).** Most shows timed out or came
      out empty; the best had two pictures.
  - **Why (25 Dec, cured; the operator's failed show of eight then came whole, in 3.2 minutes).** Since 23 December a
    layout load keeps its windows and is done within a second. The tool still counted on the old rebuild, three times:
    it took a slide before its music's first sound (the error was swallowed by the app's reveal, and 75 seconds later
    the whole show was thrown away); it wrote a slide's settings before it asked for the load, so the app saw nothing to
    change where two display-wide slides followed each other; and nothing changed the wallpaper any more. A slide now
    waits for its music and for its own wallpaper standing still, and a failed slide costs itself only; two in a row end
    the run (`showcase_session.py`, tests in `test_showcase_core.py`).
  - [x] **Real songs with their covers (25 Dec).** The operator played 27 songs of 25 artists for
    `tools/showcase_songs.py` (reads only; kept in `D:/SRPSS_Keep/Showcase Songs`, never in Git). A show uses them
    whenever there is one for each slide: a cover whose colours suit the slide, no song twice, another artist first;
    with too few it says how to collect more. Looked at for eight slides, all eight real; a whole show with them was not
    drawn, on the operator's word.
  - [ ] **The number of slides means what it says.** Lowering it takes the tick from the last slides over the number,
    raising it ticks the next ones; a slide ticked by hand beyond it raises the number. The number and the ticks never
    disagree, and the button says how many will be made.
  - [ ] **Output folder** as the Borders page has it (choose, open, remembered), one control shared by both pages. The
    show's own folder with its stills stays where it is; the finished picture goes where one chose.
  - [ ] **Output size in percent** beside the size limit in MB, with the resulting pixels written out; the shrinking to
    fit the limit starts from there. The same control as on the Borders page.
  - [ ] **What happens while it works, and after:** which slide of how many, time left, the pictures as they are taken;
    a slide that failed is shown with its reason and a button to make that one again, without the whole show.
  - [ ] **A UI and UX pass** over the page, whole picture first, to the operator before it is finished: one clear way
    from proposal to finished picture, fewer buttons at once, the look of the Borders page. The lead judges the
    pictures.
  - [ ] **Audit by someone who did not build it:** every wait in the run against the app as it is now, every way a slide
    can fail, a run cut off halfway, leftovers in scratch, and time (42 s are allowed for a slide that takes about 20).
- [~] **Release showcases that make themselves (operator, 23 Dec: "The tool sounds like a good idea"; under way):** the
      slideshow at the top of a release (9 to 11 stills, held 2 to 3.5 s, cross-faded, under 10 MB) and close-ups of new
      visualizer presets, without capturing, arranging and cycling by hand. A tool, not a workflow: it costs nothing to
      run again.
  - The stills: the saver itself on a private desktop (`tools/d1_run.py`, read from its own window). Trial, 23 Dec: one
    4K slide in 42 s, no overlay, nothing on screen (`.artifacts/evidence/release/showcase/20261223_trial_slide/`).
  - [~] Built 23 Dec ([Release Media](../Reference/Release_Media.md), "The showcase that makes itself"): Border Studio's
    Showcase and Close-ups pages over `tools/showcase_core.py` and `showcase_closeups.py`. One saver run for all slides,
    the operator's real data from copies ("use real data for all the others since feeds and reddit benefit a LOT from
    them"), mail made up, no network; the operator's saved layout slots, straight or mirrored; wallpaper, theme and
    preset matched by colour. First four slides audited 23 Dec: 7, 8, 5.5 and 8.5 (the operator's own 8, 7, 8, 8);
    colours and arrangements stay as they are.
  - [~] **The operator chooses the Visualizer's moment** (operator, 23 Dec: "Perhaps the tool should allow me to select
    which visualizer and preset a frame is from for the fullscreen shots and then take a snapshot from 20 seconds in to
    our recorded sample?"), on card slides too: a visualizer list and a preset picker with pictures ("Other preset"
    stays the quick way); each slide its own recording and "Seconds in" (20 by default), kept in its recipe so a show
    can be made again; the song starts some seconds earlier, so water, bubbles and ribbons have their run-in, and
    restarts for every slide; "Try another moment" shows about six pictures from round that second and one click takes
    one, the liveliest marked but never chosen over the operator. Proposals: 20 s in, no plain Spectrum bars where
    another mode matches. Close-ups: the same recording and second.
  - [~] **Text fit for a public page, by default:** no torrent feed, no r/SubredditDrama, no politics, no headline that
    is only an address or a site's name; gaming, anime and tech news and r/games instead, a tick brings a left-out card
    back. "Fetch fresh headlines" reads the chosen public feeds once, through the
    app's own feed reader, into the tool's folder on D: (never the app's caches, never by itself).
  - [~] **Friends stay real** (operator: "And real friend names are fine, and their avatars."). The Friend Pulse name
    that broke with one letter on its own line was the card's fault: a name now breaks inside a word only when that word
    alone is too long for a line.
  - [~] **System Stats shows a calm example** (processor 6 to 20 %, memory 35 to 50 %, uptime 1 to 6 h), not the load of
    the machine that makes the show.
  - [~] **The subject stays free:** a box per wallpaper round face and figure, drawn with the mouse on the page, kept
    beside the tool's data (local, never committed). No card or clock over a face, no clock over a figure, no stray head
    or feet between cards. 180 are marked beforehand.
  - [~] The display-wide slide's toast gets a thin edge in the theme's accent, as the operator's has. The theme has the
    colour (its card border); the operator's present profile draws cards borderless, so these slides turn borders on in
    the run's own copy.
  - [~] **No film jumps when it begins again** (audit of the second set, 23 Dec: slides 6.5, 8.5, 8.5; films 5.5 to 6.5
    for this one reason): the last 0.7 s fade into the first, the circling camera swings out and back toward the
    picture's light, and the jump is measured in the finished file against its largest ordinary step. All close-ups have
    one size and no frame; a figure is closed in on until it fills the picture; each shows its preset's strongest six
    seconds; the megabytes go into dark skies (every frame whole, a little grain).
  - [~] **No two slides alike:** Achievement Pulse and the forgotten-games card tell of another game on every slide,
    Friend Pulse of other friends, those online first. The time zone under the day is off in the run's copy.
  - [~] **A proposed show reads:** it never opens with its fullest arrangement, and those that still read at 1000 px
    come first; the operator's own order stands. Display-wide, the toast's edge counts in the colour match. Give-aways,
    deals, polls and adverts are used only where a card would stay empty.
  - [~] **The page says what it does:** "Never this wallpaper", apart from the others and undone beside it; a mode's
    button unlike the final answer; a switched-off "Make the show" is grey; spacing, scroll bars, centred labels, filled
    rows, the modes' own names, a log only when there is something to say.
  - [~] **The first full show** (23 Dec): ten slides in 4.9 minutes from start to finished file, 9.84 MB, 1544x872 (the
    operator's newest: nine slides, 1352x764), fades of two pictures as in the published ones; the last slide fades into
    the first like any other. `.artifacts/evidence/media/showcase/20261223_ten_slides/`.
  - [~] **Better choices** (the lead's look at the ten slides, 23 Dec: 1, 3, 4 and 7 are release pictures, the others
    not): a card is full first, at least 85 % of the rows that fit and without the network: headlines and followed games
    no slide has yet, then those that stood at least two slides away, never one twice on a slide (this takes the place
    of "no headline on two slides"). A proposal draws the slide's Visualizer in its own card at its own second and goes
    by what it sees: its colours, and whether the figure fills its card; a figure wants a square place, and colours that
    wander with the clock are not proposed. A moment that is covered, blown out or empty moves to another between 16 and
    26 s, and the page says so; a second the operator chose never moves. A proposed show begins with its strongest
    slide, ends display-wide and puts no two of one kind side by side. Wallpapers with writing at the edge are not
    proposed (by hand they can be chosen), and a crowded arrangement leaves cards out until the subject is free; the
    page brings them back. Sales and free weekends count as adverts, and no advert is taken to reach the 85 %. The ten
    stills after these rules: `.artifacts/evidence/media/showcase/20261223_round_four/` (stills only; the real show is
    made with the build).
  - [~] Round five, 23 Dec, what the slides showed in the cards themselves (product, no new setting): Achievement
    Pulse's title and list keep to the free side of a cover that was moved into their rows, and its placed icon stays
    inside a smaller card; Media's progress line never passes the card's margin; press pictures are cut from below their
    faces; a Gmail column that is switched off gives its room to the others. The tool: at most two slides of one mode,
    and games whose name fits. Before and after:
    `.artifacts/evidence/media/showcase/20261223_round_five/before_after.png`. Gmail's "..." after three and four words
    is the card's own setting (Max Sender Words, Max Subject Words; 0 is Off), so only the invented mails were
    shortened.
  - The slideshow and its size: Border Studio's own `process_slideshow`. Close-ups: the Visualizer Capture Studio, for
    every preset that is new since the last release's tag.
  - Upload: `gh` 2.99 attaches a picture to an issue or pull request, not to a release; whether that address works in
    release notes needs one test. Nothing is uploaded without the operator's yes.
- [~] **A layout load keeps the windows (operator, 23 Dec):** "do our layout loads require full rebuilds or are partial
      rebuilds vaible like we do for many other things (the fade out and fade in)?" and "Go for it if it seems viable
      but after your current more important work". Owner: the lead.
  - **Before:** a load was the full rebuild: every window, the wallpaper and every widget went and came again.
  - **Viable, measured on the operator's own nine slots (a backup of 23 Dec, read only):** the rules that judge a
    Settings close (`engine/settings_live_apply.py::classify_changes`) accept every change in 70 of the 72 switches from
    one slot to another, in both profiles; the other two change nothing. Widgets that turn on or off are named there
    already (`family_presence`), as are places, sizes and the Visualizer's mode.
  - **Step 1:** the load takes the Settings exit's renewal (`renew_live_presentation`, then `apply_live_geometry`) in
    its order: widgets fade out, are renewed from the store, fade in. No PAUSED dim, no Settings session: what both
    share becomes one owner, never a copy. The windows, the wallpaper, a running transition and the data services stay.
    What the classifier refuses, or a renewal that fails, takes today's full rebuild, logged with its reason.
  - **Step 1's shape (lead, 23 Dec):**
    - `engine/renewal_fades.py`, `RenewalFades`: the one owner of the fades around a renewal, moved out of
      `DisplayManager` (`_settings_exit_*`, `fade_out_for_settings_exit`, `_close_gates_for_renewal`,
      `call_after_settings_exit_reveal`). `SETTINGS_EXIT` keeps its lengths; `LAYOUT_LOAD` is 350 ms out, 60 ms hold,
      600 ms in, no PAUSED and no input hold. A further load, or one during the start-up reveal, fades on from where
      the gates stand. A pause ends only the renewal PAUSED covers.
    - `engine/presentation_renewal.py`: collector thaw, `apply_live_appearance(renew=<fade>)`, the one collection, the
      freeze after the reveal: moved out of `settings_session.py`, used by both.
    - `engine/layout_load.py`, called from `engine_handlers._admit_custom_layout_reload` for `slot_load`,
      `save_continue` and `reset_authored` only. What changed is what the load's own write changed: the stored `widgets`
      root is remembered before the write, and a section the write kept is the same object after it: nothing is copied,
      and only a section that was written is compared. `classify_changes`; fade out; judge again at its end (the newest
      slot wins); renew; the slot's picture and a kept Settings request after it. A slot already on screen fades
      nothing. A refusal or a failure is the full rebuild, logged.
    - `_load_layout_slot` no longer moves cards back to authored places before the fade (that path is gone);
      `ensure_widget_monitor_bindings` runs before the snapshot, as at a start; a Settings request during the fade-out
      is kept and replayed; Edit cannot start in it; `engine.stop` clears it.
    - A line in `CONTRACTS` (`test_settings_visualizer_route_write_cost.py`) for the load, and an audit by someone who
      did not build it (`Settings_Architecture.md`, "Proving a change"). The audit (23 Dec) found three faults, cured
      with a test each: a load in the hold after a Settings close left PAUSED standing over the running saver; a kept
      Settings request outlived the generation and could open Settings by itself later; a second load within 2.5 s of
      the first, or a frame that arrived just after a load, lost the slot's picture. A stalled fade no longer ends in
      one step, whichever clock the driver keeps.
  - **Live** (23 Dec, a copy of those nine layouts, Display 1's private desktop): every load renewed in place, about
    1.5 s from the key to the last fade. The renewal is one block on the GUI thread of 340 to 500 ms: nine widgets at 25
    to 40 ms each, the collection 60 ms, the Visualizer 60 ms, no single cause. Nothing shows it (the layer is out)
    unless a photo change is running, which stands still that long. A second pause of 1.2 to 1.4 s behind one load was
    Extruded Bubble's first picture, cured for every way into the mode
    ([R-313](../Historical_Bugs/R-313_Extruded_Bubbles_First_Picture_Made_Every_Shader_Text_On_The_GUI_Thread.md)).
  - **Step 2:** a widget shown before and after is not renewed: it stays with its data and moves to its new place. Over
    all pairs of the nine slots 328 of the 728 widgets a load shows stay as they are, or change only their place: the
    block falls to about 280 ms. The Visualizer stays when its mode, preset and display do (6 of the 72 pairs). If a
    photo change must not stand still at all: admit the rest a widget a turn of the GUI thread, behind the closed gates
    (the longest block is then one widget), with the request pending until the last.
  - **To prove:** every slot pair from test-made slots ends equal to a fresh start's result (owners, places, z-order),
    with a control; loads in quick succession, during a transition, with an Expanded Visualizer, in Edit, with Settings
    open; no wallpaper change and no black frame; the time from the key to the last fade before and after.
- [~] **A layout slot shows itself before it loads (operator, 23 Dec):** "duplicates occur by accident because I haven't
      figured out a good preview layout load solution yet and lose track. ... could we take a screenshot (just one per
      slot!) when a slot is saved and loading is now a double tap. Pushing 1 slides in a nice styled preview with that
      screen shot at a modest size from the top. Pressing it again (it will have text saying this) loads?" Starts when
      one of the running builders is done; holds no build.
  - **Keys** (`rendering/runtime_input.py`, `DisplayManager._load_layout_slot`): a digit slides the slot's preview in
    from the top of the display it was pressed on; the same digit again loads, at once, without waiting for the slide;
    another digit changes the preview; it slides back out after 4 seconds (operator: "say a 4s grace period before
    sliding back away"; counted anew when another slot is shown) or on Esc, and the digit after that shows it again
    instead of loading. An empty slot says so and how to fill it. **Saving over a used slot takes two presses as well**
    (operator: "Yes, both"): the first Shift+digit shows what would be replaced ("Press Shift+3 again to replace") in
    the theme's warning colour so that it cannot be taken for a load, and what becomes of it: "The saved layout will be
    lost", or, when another slot holds the same one, "A copy stays in slot 5" in the ordinary colour. "This layout" is
    only ever the one on screen; the slot's is "the saved layout". The second saves; an empty slot saves at the first. A
    press of the other kind (digit after Shift+digit) starts its own preview and never completes this one. The context
    menu's Select Layout Slot, which already names each slot's widgets, still loads directly. Refusals (Fullscreen Edit)
    stay as they are. A held digit repeats: only its first press counts, or holding 3 would load it. Each display has
    its own preview and its own digits; Esc closes every preview showing and does nothing else, and the next Esc is Esc
    again.
  - **Picture:** one a slot, a quarter of its display wide (640 px at 1440p, 960 at 4K; never under 640) and shown one
    to one, a small JPEG beside the settings (`layout_slots/`), never inside them and never exported; replaced when the
    slot is saved, removed with it. Its name carries a fingerprint of the slot's stored layout, so a slot changed any
    other way (Settings' Arrange, Quick Start, an import, a reset) never shows an old picture: it shows the sketch. It
    is the scene's own frame, never the screen (other windows and private content would be in it, and
    `QScreen.grabWindow` reads the real screen even from a hidden desktop). `QQuickWindow.grabWindow` deadlocks against
    the render nodes: read back on the render thread as `tools/d1_run.py` does, scaled and written off the GUI thread,
    once a key press, with no late frame at the save. A whole 4K frame costs the render thread 5 to 18 ms when Qt hands
    it over (measured 23 Dec), so it is read 272 rows a frame, 0.6 ms each, from the top down: the rows a preview slides
    over are read before it reaches them, and it never waits for them. The display read is the one that shows the most
    of the layout's cards, whichever display had the key: a slot of twelve cards on the TV must not show the other
    display's bare wallpaper. A scene that does not show the layout as it loads (the display-wide Visualizer, Edit's
    frames, an open menu, PAUSED) is not read: the slot keeps its sketch until its preview has gone or it is loaded
    once.
  - **Slots saved before this:** a sketch, until they are saved again or loaded once: their cards in miniature at their
    saved places, in the theme's own card on a quiet ground, each with the logo and title of its header ("R/ALL",
    "SPOTIFY"), the Clock, the Weather and the Visualizer drawn in the shapes the app gives them, and the words "No
    picture yet, positions only". Built a few milliseconds a frame, so a press costs no frame; a load without a picture
    takes one when the new layout has settled. A layout nobody edited has no rectangles: its cards' places follow from
    their live sizes, so the preview names them and draws nothing (a guess from their corners put Gmail and Reddit in
    the wrong ones, 23 Dec). Such a low card, and the empty slot's, has a wide soft shadow of its own, or it reads as
    the header of the widget it covers. The scene behind a preview never changes: a first build darkened it, and a whole
    picture going dark and light again at a key press is the last thing this operator's screen needs.
  - **Duplicates:** the note after a save, and the preview, say when another slot holds the same layout ("Same as slot
    5"), compared by what a load would apply. (Slots 1 and 5 of the operator's are alike.)
  - **Look:** the theme's own card material and border, the context menu's face (Jost); slide and fade as the other
    overlays do; reads on a dark and a bright wallpaper. Top to bottom: the slot's number as a key beside "Slot 3", how
    many widgets and which ("7 widgets: Clock, Weather, Spotify ... +2", named as their headers are; the volume display
    is no card of the layout), the picture with an edge in the theme's accent, and what the next press does, always in
    the same large line with its keys drawn as keys.
  - **Proof:** the first press changes no setting and rebuilds nothing; the second loads through the existing owner; a
    hidden run with a picture of the preview on two themes; frame times across a save; the README's key table and the
    Spec's slot section.
- [~] **An orbit option in the Visualizer Capture Studio (operator, 18 Dec: "very nice ... when appropriate"; lower
  priority):** built 23 Dec: "Let the camera circle", offered where a mode has Auto Rotate, starts it at the capture's
  first frame as the O key does, at the mode's own speed or a chosen one (`release_media.py --orbit`).
- [~] **Our apps know of each other, without a timer, and the Dashboard pauses while our screensaver is on the screen
  (operator, 23 Dec):** "for each app to know if the other is launched cheaply without timers and polling.....would
  perhaps a small api be the method?" and "we only ever want one visualizer and one audio core going at once. If the
  screensaver overlaps with the dashboard, the dashboard enters our pause mode."
  - Built 23 December: `core/running_apps.py`, `PAUSE_SAVER` in `engine/pause_owner.py`, the rules in [the
    contract](../Contracts.md), "Which of our apps run", and [decision
    21](../Future_Work/Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec). The player takes part with one role
    more when it exists.
  - [ ] The real saver with a password: it reaches the Dashboard on the other desktop, and an unlock sets it going.
  - [ ] One of the two started as administrator, the other not.
  - [ ] The next built products: the packed Screensaver holds `QtNetwork`. Linux: a socket file left by a crash is
    cleared at the next start.
- [ ] **Wallpaper sources: priority, variety, and a page that is easier to use (operator, 24 Dec; the lead builds it):**
  "RSS feed priority for images ... especially just make it work image sources, the higher in the panel the more likely
  (but still chance, say 60% at most) we are to pull from them ... a little less stagnation in the choice ...
  investigate why anime and gaming are gone ... any other UX/UI improvements to that section and subsections to make it
  more user friendly without losing features."
  - **Found, 24 Dec.** *The same sources every time:* `WallpaperPoolRotation` begins at the first source in every
    process, and with a full pool one start asks only two sources, so the first two of the list (custom feeds before
    pools, pools in the catalogue's order) feed everything. *The same pictures:* (a) nothing remembers a retired
    picture, so it can come back; (b) every order but Random reads the same first pages; (c) Wallhaven is not told how
    large the displays are: of 24 rows 1 to 8 are 4K, the rest is thrown away; (d) stale pictures are replaced once per
    process, so a Dashboard that runs for days shows the same thirty. *Anime and gaming:* Wallhaven still has them
    (anime 165,687 pictures rated safe, video games 74,937). They came through the one broad feed until 26 Oct
    (`a202ba757`), when that became ten themes; no theme was made for gaming, and for anime only "Anime Scenery".
  - [~] **Priority.** One order for custom feeds and pools together (`sources.online_order`; a new feed without a place
    comes first, a new pool last). Every picture's source is drawn by chance, row i with the weight 1 / (i + 2) counted
    from 0: two sources share 60 and 40 %, ten 25 down to 4.5 %. The draws are one long row: the one a pass cannot pay
    for opens the next, so cutting it favours nobody (`sources/rss/pools.py`, `WallpaperSourceDraw`).
  - [~] **Variety.** Up to six listings a pass, at most three pictures from one page; what is left of a session's
    replacing goes on in the background passes, and again after a day; pictures of a source no longer chosen leave
    first; a retired picture is remembered for 60 days and comes back only to fill a hole; listings begin at a page
    drawn by chance and are asked for pictures as large as the displays (an empty page leads to a nearer one, then to a
    longer time). *Fault fixed with it:* a full queue refused new pictures and then dropped the ones they replaced
    (`engine/engine_rss.py`).
  - [~] **Catalogue.** New Wallhaven themes: Gaming, Anime, Animals, Cars, Oceans & Beaches, Rain, Digital Art.
  - [~] **The page.** One list: rows of both kinds are chosen, dragged, moved (Move Up, Move Down, Alt+Up, Alt+Down) and
    removed (a removed pool is unticked), each says how likely it is in percent; the heading says the first is used
    most; the tag reads `JMIW POOL`; Just Make It Work stands above the list, Remove All Feeds says what it removes. The
    pool window: Select All and Select None per page, *Which Pictures* in place of *Order*, all themes on one page
    without scrolling, Enter applies. Guided Setup shows the same list with the same buttons.
  - Docs with it: [the pools' page](../Reference/Wallpaper_Pool_Selection.md), Feeds, Spec, Guided Setup.
- [ ] **The first visualizer of a run loads only its own mode (lead, 23 Dec):** `native_schema.schema_for_mode` imports
      every mode's record schema and, through them, its modules: 275 ms on the GUI thread at the first admission of a
      start, and once more in the engine's process. Load the asked mode's alone; a later mode's then load on the pool
      with its preparation (`native_route.prepare_mode`: 160 ms Extruded Bubble, 85 Neon Lake, 10 to 50 the others; none
      of them lies on an import cycle). Measure a start before and after. Since 27 Dec `prepare_mode` loads on the pool
      what a first draw imports, for every mode; the record schemas above are still to do.
- [x] **Guided Setup says how heavy each Visualizer is (operator, 25 Dec; in main, 26 Dec):** a small themed pill, five
      capsules wide, shows how hard each mode works the system, in place of the blanket warnings, so that people can
      choose better. Code only; no picture of a mode is made anew.
  - [x] *The pill:* five small capsules in one pill beside the previewed mode's name, filled from the left, in the
    theme's own roles, with a tooltip in words ("Light on your system" to "Very heavy"). Shape tells it, not colour
    alone. The line "Resource intensive, but high fidelity." goes, with whatever decides who gets it. As built:
    `ui/widgets/load_pill.py`; also in every row of the list, and the words stand beside the name's pill.
  - [x] *Its value* (`system_load`) is one field of the mode's registry entry, 1 to 5, from a measurement and not a
    guess: the column Load of [what each Visualizer costs](../Reference/Benchmarks.md#what-each-visualizer-costs),
    measured by the lead 25 and 26 Dec. A new mode without a value fails a test; a preset swapped by the operator does
    not.
  - [x] *It follows the savings that are on* (operator, 26 Dec): one capsule less with Variable Rate Shading, one less
        with FSR, where this run draws with them; so a five shows four or three. DLSS counted too until the same
        evening: measured, it spares nothing in most scenes, and the bars should not mislead (operator). Its lighter
        model will count when it is offered. An estimate for people who choose, by the operator's word without further
        measuring. `estimated_system_load`; the pills change the moment a switch is turned. The quality tier does not
        move it: High, Balanced and Performance lie within a fifth of each other in the heavy modes, less than a
        capsule.
  - [x] *The same pill where Settings lets one choose a Visualizer* (lead, 25 Dec), the same component and field: the
    question comes up there too, and long after setup. It stands beside each mode on the Visualizers page's Setup and on
    the mode's own page.
  - [x] *"Hide This From Now On" leaves Guided Setup and Quick Start* (operator: people should use it when they need
    it). Then nobody can turn it back on, so the stored `sources.guided_setup_silenced` is retired with it, by the
    settings architecture's way of retiring a key: with no picture source Settings always opens Guided Setup. The guard
    at closing without a source stays.
  - [x] *Four choices it did not ask* (the operator leaves the pick to the lead; each writes an existing setting,
    one row, no new default): how a picture fits the screen (`display.mode`); with more than one display, the same
    picture on all (`display.same_image_all_monitors`); on the same page, protection for an OLED screen
    (`accessibility.pixel_shift`), said in those words; beside the pill, 3D Quality (`scene3d.detail`), only for a mode
    that has it.
  - *Before it is sent off* (the lead's gate): named onboarding tests, minutes; pictures of the Visualizer and Displays
    pages in a light and a dark theme at the narrowest window. The likeliest waste is a second preview renderer or a
    pill of its own style: the house's pill is reused.
- [~] **Shaders prepare themselves ahead (operator, 23 Dec):** either in the background or as a small, themed, visible
      step of compiling shaders, as is ever more common; it could even run in the Settings menu, but must then survive
      being interrupted and go on where it was. Before the next public release (5.2.1 went out on 24 Dec without it);
      does not hold the operator's own builds. Built in the code-only slot after the core's one build, which carries
      what it needs of the core; the lead's design comes first. Concrete Rain's 6e ([page](Design/Concrete_Rain.md)) has
      split its two compiles of 20 s (24 Dec; the longest now takes about 5): one shader is the smallest piece that can
      be stopped or resumed.
  - **[The design](Design/Shader_Preparation.md)** (the lead, 25 Dec) holds what was measured, how it works, what the
    core gives, the steps and the proof. In short: the app notes every pipeline it asks the driver for, a finished list
    ships with it, and a small process compiles both ahead while Settings is open; it can be killed at any moment and
    goes on where it was. If the saver must wait, its card says so.
  - **In main since 26 Dec** (`rendering/quick/shaders_ahead.py`): both parts, the strip in Settings and the line on the
    card; the operator has yet to see them. Left: the whole list of pipelines, and its check in the release build ([the
    design](Design/Shader_Preparation.md)). Before: Concrete Rain's first start took about 40 s on this PC with other
    work beside it.

- [~] A shipped preset more moves a stored Custom choice (side defect, 17 Dec). The choice is stored by the preset's
  name since 12 Nov (R-190), so on 5.1.4 and later Custom and every preset already survive presets added, moved or
  removed; the box was written from the slot alone. Fixed 22 Dec: the two ways left to lose it, a slot written
  without its name, and a profile from 5.1.3 or older that was on Custom
  ([Persisted Input Compatibility](../Architecture/Persisted_Input_Compatibility.md), "Visualizer preset references").
- [~] A mode's default is its first preset, whichever stands there (operator, 24 Dec; named one by one since 22 Dec): a
  swap changes what a new profile, a reset or a mode new to a profile starts on, and never a choice already made
  ([Persisted Input Compatibility](../Architecture/Persisted_Input_Compatibility.md), "Visualizer preset references").
- [~] Colour rows' labels line up with the rows around them, in one size, on every Settings page (22 Dec): a colour row
  is the shared row now.
- [~] Guided Setup: the Ready summary lists the Borderless choice beside the other choices (22 Dec, "Widget borders").
- [~] Guided Setup: the step label names both choices on its page: "Interaction and Borders" (22 Dec).
- [~] No reader of the published theme catalogue runs after the Settings dialog is destroyed (proven 22 Dec, no code
  changed). Guided Setup's Theme page, the Themes and General pages, Reset, Import and Undo are the dialog's own
  widgets and calls. The session settles a theme written to the store alone before it deletes the dialog, and refuses
  a revert from the moment the dialog finishes. What stays published is the active theme, which is then the stored
  one. Bar: `test_a_close_settles_the_stored_theme_while_the_dialog_lives_and_no_revert_runs_after`
  (`tests/test_settings_session_l2d_revert.py`, the real dialog; it fails without either step).

- [ ] **A GPU figure that can be trusted at any clock (operator, 24 Dec).** "Whenever I'm testing the application and I
      see sometimes absurdly high gpu usage I cannot genuinely say "This mode is too heavy" because that usage is
      sometimes at a low clock."
      - [~] One more line in the performance text on the picture (`scene_controller.py`, beside `draw … fps`): GPU ms a
        frame of the mode shown, the clock, the load at full clock (the System Stats card's number, one owner) and the
        watts. The same four go in the log's usage line.
      - The parts exist: the core's timer (`native/core/src/gpu_timer.cpp`), clock, use and power
        (`core/gpu_load/`). Diagnostics only: nothing is read or timed while the performance text is
        off.
      - Say which are ours alone: the ms are the mode's; %, clock and watts are the whole card's, other programs
        included. On AMD and Intel show the ms, and leave out what the driver does not tell.
      - Check: one mode at the clocks the card picks by itself, quiet and busy. Ms x clock stays about the same; the
        plain % does not. The card's clock and power limits are never set by us or by a test without the operator's yes
        for that one run (24 Dec).
- [ ] **The System Stats card shows the GPU (operator, 24 Dec; first asked long ago and turned down as too costly).**
      The refusal of September was right about the way tried (Windows' own counters: a query error and 363 ms to set up)
      and wrong as a last word. Measured 24 Dec on the operator's RTX 4090 through the driver's own library
      (`core/gpu_load/nvml.py`): 23 ms once, then 0.04 ms a reading of clock, load and power (60 readings,
      longest 0.47 ms), less than the card's processor and memory reading costs.
      - **Order (lead, 25 Dec), each slice merged by itself:** the reader, the number and the card's row for NVIDIA; the
        line in the performance text (the box above, same reader); the fullscreen overlay; AMD and Intel.
      - **What the number is divided by (lead, 25 Dec).** Not the highest clock the driver names: the operator's card
        names 3135 MHz and runs a full load at about 2775, so a card with nothing left would read 88 %. A card that is
        busy all the time and cannot clock higher reads 100 %; the same work at a low clock reads low. The rule that
        gives this comes from measured readings, not from a guess, and stands in one place.
      - [x] NVIDIA first, Windows and Linux (in main, 26 Dec): one row that reads "GPU LOAD 22%" in the style of the
        card's other entries (operator, 26 Dec), with a small line under its name as they have; clock, watts and how the
        number comes about, and why it is truer than the Task Manager's, stand in its tooltip. Same sampler pulse, off
        the GUI thread, dormant without a card, 0.08 ms a reading. The rule of the number and its readings: [System
        Stats Widget](../Reference/System_Stats_Widget.md), 4.5. Open: hardly any reading near full load yet.
      - [ ] AMD and Intel, best effort (operator, 24 Dec: "it could just gently fail and not show a section then for
        that hardware if something goes wrong"). **One rule for all makers:** the row shows only while load, clock and
        highest clock all read well; watts may be missing. Anything else (no library, a call that fails, a number out of
        range) takes the row away, with one line in the log, and the card closes up. Never a zero, a guess or Windows'
        counters. **Found first** (plan audit, 27 Dec): our number also asks whether a low clock has nothing to do or is
        held back (NVIDIA says so itself, `clock_to_spare` and `clock_unheld`), and none of the sources below is known
        to say it. Without it the number jumps at low clocks or stays under 90 % at full load; if a maker has no such
        source, the lead decides that maker's form before the reader is written. We have no such card, so the log line
        and the page say "not tried on real hardware" until a user's log shows one. What the makers' own pages say (read
        24 Dec):
        - AMD on Windows, ADLX (C is supported): `IADLXPerformanceMonitoringServices::GetCurrentGPUMetrics`, then
          `GPUUsage`, `GPUClockSpeed` in MHz, `GPUTotalBoardPower` in W; highest clock from
          `IADLXGPUMetricsSupport::GetGPUClockSpeedRange`. The library's name is `ADLX_DLL_NAME` in the SDK's header.
        - AMD on Linux, files of the kernel's `amdgpu`: `gpu_busy_percent`, `freq1_input` in Hz, `power1_average` or
          `power1_input` in microwatts, highest clock from the last line of `pp_dpm_sclk`.
        - Intel on Windows, IGCL: comes with the driver, 64-bit programs only. Its telemetry call and fields are **not
          confirmed yet** (the header is too long for one reading): look at `ctlPowerTelemetryGet` first.
        - Intel on Linux: the clock is in the kernel's files, a cheap load figure was not found.
      - [ ] Tests with a made-up library for each maker: good, absent, failing halfway, nonsense numbers; and one that
        fails for good after a good start.
      - [~] **Over the fullscreen Visualizer too, by choice** (asked for on 24 Dec and again on 26 Dec; built 26 Dec,
        waits for acceptance): System Stats can appear over the fullscreen Visualizer, top right by default, off until
        switched on in System Stats and only together with the widget. One more overlay of the kind that is there
        (`core/settings/fullscreen_overlays.py`, beside Preset top left and Now Playing bottom left): `system_stats`.
        Its switch stands on the System Stats page; corner, card and size stand with the others on the Fullscreen page
        and in Fullscreen Edit. It shows the card's rows in a narrower shape and takes the card's own snapshot: no
        second reader. GPU LOAD stands second, on the card too, and without the card each row keeps its own section.
        In a layout slot and in Reset it is kept as the other overlays are. The contract:
        [System Stats](../Reference/System_Stats_Widget.md) 9.1.
      - **The lowest cost there is, as a rule** (operator, 24 Dec: "we must use the lowest cost way yes?"): the driver's
        library in our own process, never a started program (`nvidia-smi`) or Windows' counters; a whole GPU reading
        stays under 0.1 ms and its start (23 ms) runs off the GUI thread after the first picture; nothing is loaded or
        read unless a GPU figure is on screen; a picture item changes only when its number does. A maker's library that
        costs more than this, measured, is not used. One reading every ten seconds is a snapshot: see first whether the
        driver gives the average since the last one in one call as cheap (NVIDIA: `nvmlDeviceGetSamples`).
      - Settings as the card's other rows have them ([Settings architecture](../Architecture/Settings_Architecture.md)).
- [x] **Looking at a Visualizer's page in Settings does not choose it (operator, 24 Dec; early):** one looked at
  Visualizers, changed other things, left, and came back to another mode than one had. Nothing runs or is kept because
  of this: while Settings is open the Visualizer is parked as before, and there is one stored choice, as before. Decided
  by the lead from the operator's two ways: the chosen one changes **only when Settings closes while a Visualizer's own
  page is showing**, and then to that one; so one tunes a mode, closes and sees it.
  - [x] Cause, read in the source: `VisualizersTab._select_mode_page` ends in `_save_settings_now()`, and each save of
    the section writes `mode` from the page that is showing (`collect_visualizer_mode_selection`,
    `_active_visualizer_mode_id`). One name stands for two things: the page one edits and the Visualizer that runs.
  - [x] Two owners: the page's mode stays with the tab; `widgets.spotify_visualizer.mode` is written once, at the close,
    by one place, and not when nothing changed. **Trap:** the save path takes the mode whose preset and Custom it stores
    from that same key (`visualizer_settings_context.py`, `current_vis_mode`), so it has to be given the page's mode, or
    edits land in the wrong mode's Custom.
  - [x] Every other way stays as it is: double click on the card, the context menu, Guided Setup, a disabled mode's
    substitute, a layout slot. Leaving from another tab, from Setup or from the Fullscreen page changes nothing, and a
    dialog that is not closed in order (crash, logoff) changes nothing either.
  - [x] Within one visit to Settings the tab comes back to the page one left; a fresh visit opens on the chosen
        Visualizer (`entry_view_state`). The pill of the chosen one says so, quietly, in the house's style; never with
        the word "open", which reads as running.
  - [ ] Read [Settings architecture](../Architecture/Settings_Architecture.md) first; its guards and cost contracts
    stay. Test with a control that puts the fault back; audit by someone who did not build it.
  - Built 26 Dec; its audit found two faults that lost settings (a visited page filled with stored values instead of
    its preset's; a layout slot's Visualizer undone at the close), both mended. The rule and its owners stand in the
    [Settings contract](../Architecture/Settings_Bucket_Persistence_Contract.md) ("The page looked at and the chosen
    Visualizer"); proof `tests/test_settings_chosen_visualizer_two_owners.py`.
  - *Before it is sent off* (the lead's gate, 25 Dec): named test files only, minutes; no picture, no 3D. The likeliest
    waste is a second store of the open mode, or edits landing in the wrong mode's Custom: the trap above is tested
    first.

- [ ] **A run on OpenGL says so where one sees it (lead, 26 Dec).** The operator wants OpenGL as the last resort and
  never silently. A failure no longer costs a second start on OpenGL, and the setting is never written. But the only
  words on screen are the line "This Start Runs On OpenGL" with its reason in Settings, Display, Quality, which nobody
  opens by chance; the rest is in the log. To build: Settings names it once at the top when it opens, in plain words
  and with a way to that row. Never on the photos.

- [ ] **The Reddit card after Reddit closed its doors (found 26 Dec, the operator asked).** [All five
  sources](../Reference/Reddit.md) are down, three of them for good. **Decided (operator, 26 Dec): nothing is changed
  until Arctic Shift's maintainer is back.** Looked at again when it answers, or when its maintainer gives it up ([its
  issue](https://github.com/ArthurHeitmann/arctic_shift/issues/99)). The lead's proposal, kept for then: the sources
  that can never answer again leave Settings and the code, and a stored choice of one becomes Arctic Shift; the card
  says in plain words how old its posts are and why, never a technical error; Guided Setup does not offer the card while
  no source answers; the Feeds card offers a few communities elsewhere (Lemmy, Hacker News) beside its publishers. If
  Arctic Shift comes back, the card fills again by itself.

#### Accepted 24 Dec (operator: "I accept all those new QoL Suggestions from you")

- [ ] **Steam, public data on the cards.** Abandonment Issues says how many people play the game right now (operator:
  "a solid idea"); Games You Follow says "Out in 12 days", "35 % off until 3 January" and the review score; Achievement
  Pulse how rare each achievement is. Game numbers only, no key, no account (tried 24 Dec). Players now and rarity:
  `ISteamUserStats/GetNumberOfCurrentPlayers` and `GetGlobalAchievementPercentagesForApp`. Dates, discounts and reviews:
  `IStoreBrowseService/GetItems`, already asked for artwork, with `include_release`, `include_reviews` and
  `include_basic_info`; it is undocumented, so a card without an answer simply leaves the line out. A price needs a
  two-letter country: a choice of the user's, never guessed. Area: `core/steam/assets.py`, the three cards.
- [ ] **Steam, what the linked key already gives.** Friend Pulse says when an offline friend was last seen (operator:
  "last seen is good as well") and since when they are a friend: `lastlogoff` and `friend_since` are in answers we fetch
  and drop. Then a card of the last two weeks' hours (`playtime_2weeks`) with level and badges
  (`IPlayerService/GetSteamLevel`, `GetBadges`). No new permission, key or account. Area: `core/steam/friend_pulse.py`,
  a possible fifth card.
- [ ] **Presets by picture, and in the order one likes.** A row of small pictures in place of the names on the slider,
  as the layout slots' previews are, dragged into order; Preset Repair's Reindex is then no longer needed for that. A
  shipped preset's order is the operator's to set, a user's own order is a setting. Area:
  `ui/tabs/media/preset_slider.py`, the menu's Select Preset.
- [ ] **Right-click a card, open its settings.** The way to one page exists (`settings_target_requested`); only
  Abandonment Issues uses it. Area: `rendering/quick/context_menu.py`, `engine/display_manager.py`.
- [ ] **Find a setting.** One box at the top of Settings that jumps to the control and marks it; well over a hundred
  pages and folders have none today. Area: `ui/settings_dialog.py`; the labels are known (`visualizer_mode_settings.py`,
  the widgets' specs).
- [ ] **One look for on and off,** on every page: most switches are round dots that look like a choice of one, Variable
  Rate Shading is a real switch. And a page whose folders are all shut opens its first one. Area:
  `ui/settings_theme_spec.py`, the buckets' start state.
- [ ] **One switch for the Visualizer, not two (26 Dec, the Visual Auditor's find; the lead agrees).** "Enable
  Visualizers" (`visualizers_enabled`) stands above "Enable Beat Visualizer" (`enabled`) in Setup; the second's words
  say nothing a user could tell apart, and the family's own switch on the Widgets page is a third. Find out who reads
  which, keep one with the family's, carry the stored value over by a migration (either one off today keeps the
  Visualizer off, so the kept one is on only where both were, in saved layouts too: nobody's Visualizer comes back by an
  update) ([Settings architecture](../Architecture/Settings_Architecture.md)), and give Setup the free line. With it
  Guided Setup's list of modes, which scrolls after six although there is room below. Area:
  `ui/tabs/visualizers_tab.py`, `core/settings/capability_activation.py`, `ui/onboarding/selection_pages.py`.
- [ ] **A beat map per song** in our own player: [the audio core's
  design](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#a-beat-map-per-song) has it, after the player's own
  process.
- [ ] **Say why a build is needed, and how far a package is.** Beside each optional build a short reason (a shared input
  changed, only this system's, unchanged), and three states kept apart: compiled, packed as an installer, checked when
  installed. It links the receipts that exist and starts no second record of readiness. Area: Build Foundry's summary
  and the existing artifact receipts.
- [ ] **Keep real build failures apart from notices.** Cache, network and "visibility" notices stand in a group of their
  own, away from compiler, dependency and start-check failures, the full logs still a click away; when it is unsure
  whether a run was started, it offers the existing way to find that run, so nobody starts a second. Area: Build
  Foundry's result page; the existing dispatch identity stays the owner.
