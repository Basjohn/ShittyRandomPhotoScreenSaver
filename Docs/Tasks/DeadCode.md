# Clear the ground before the player

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Dead code goes before the music player is built (operator, 27 Dec: it makes the player easier to build, brings hidden
faults out, and is worth far more than the plan had it). It is the lead's own work, this one's and the next one's; the
builders go on with theirs, and no file is changed while a builder has it. One subject to a merge. The fresh look at the
whole repository (27 Dec) and its eight cuts are done; what is left stands below.

## Index

- [What counts](#what-counts)
- [Order of work](#order-of-work)
- [When a part is done](#when-a-part-is-done)

## What counts

- Code nobody calls; a second way beside the one in use; a setting, switch or log word that steers nothing; a test or
  tool that only keeps such a thing alive; a name, comment or page that sends a reader to something gone.
- **Proof before deletion:** no caller by name, by a name put together at run time, from QML, from a hook, a workflow or
  a stored profile. What looks dead and is not stands in the [Python
  audit](../Audits/Code_Audit_Python_2026-12-24.md#checked-and-alive), and so does [what needs no
  change](../Audits/Code_Audit_Python_2026-12-24.md#looked-at-and-nothing-to-build): the OpenGL last resort and the
  Visualizer without its own process are alive.
- **Looked at on 28 Dec and alive:** a `ShaderEffect`'s properties, named once in QML (`TextLegibilityPlate.qml`), are
  its shader's uniforms. `VisualizerSettings.from_settings` and `to_dict` are asked by some forty tests alone, and stay:
  they are thirteen lines over parts the program uses. So do the small ways in that only tests ask (`*_for_tests`,
  `*_owner_count`), and what only a tool or a build step runs (`tests/test_every_product_module_is_loaded.py` names it).
- **A second copy of a shader's maths in Python stands in the test that holds the shader to it,** never in the product.
- Deleted, never parked. No change to behaviour, reaction, cadence or picture, and no guard loosened. A stored setting
  leaves only by its retirement way ([Settings architecture](../Architecture/Settings_Architecture.md)), and only where
  a box says so.

## Order of work

- [x] **3. What only the old OpenGL stage needs** is gone (28 Dec, audited): the native checks' halves that compared
  with it, its classes in `tools/gl_reference/`, both labs, layer P, the stored transition pictures' comparison, and
  their tests. Lines out and in, stored data apart: product 155 and 43, tools and checks 12,626 and 1,125, tests 6,574
  and 799; stored data 8,143 and 842. What to know:
  - **The pictures are what they were:** every pixel key of the ten modes and every transition key, before the last cuts
    and after them; one stored stretch each of Neon Lake and Waveform, IDENTICAL.
  - **What holds the looks now:** the modes' keys, the transitions' (`transition_keys.py`) and the backdrop pyramid's
    (`backdrop_keys.py`), all in `tools/visualizer_replay/`. Nothing reads the old pictures on D: any more; the operator
    is asked. The audit's gaps have their keys: a Waveform picture of a large display, whose reflection is drawn
    smaller first, and the options of five transitions with a path of their own. A ceiling on light is held by the keys
    alone, so a key is never taken anew without its cause.
  - **What stays:** `recordings.json` to the letter, `"P"` in it and in `reactivity_store.py` included, because its own
    sum is part of every stored proof; everything of layer L; `gl_resources`, `offscreen_target` and `heightfield`, on
    which the `game60` load, a lab and the shader tests stand, with two small rigs (`tests/_gl_draw_rig.py`,
    `tests/_gl_compute_rig.py`).
  - **The fog march stays** (`rendering/gl_programs/fog_volume.py`: `fog_march_source`, `FOG_MARCH_*`,
    `FOG_COMPOSITE_*`, `fog_detail_noise`): [the fine fog](Design/N4_Ports.md#fine-fog-and-veil-study) waits for it.
- [ ] **5. The largest owners get smaller** ([B5](../Audits/Code_Audit_Python_2026-12-24.md)). The display manager is
  done: 999 lines after 7,840. It holds the list of displays, their birth, their end and the pictures handed to them.
  Every other part is a module of `engine/` whose first lines say what it owns, and `display_connections.py` ties what a
  display asks for to the part that does it. The [player's
  plan](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) wants the largest owners cut
  before its first window.
- [ ] <a id="visualizer-owner"></a>**5, second half: the Visualizer's owner**
  (`widgets/spotify_visualizer/quick_display_visualizer_owner.py`, 3,427 lines, 73 fields; its pause already stands in
  `visualizer_park.py`). First what is needless goes, then the rest is cut by who owns the state.
  1. [x] **Needless and certain** (28 Dec, audited: old and new side by side over 700 random sequences; one fault found
     and mended, a change asked before the worker's first answer): 3,230 lines, and one record of each fact. Gone are 22
     fields declared twice and the fallbacks beside them, for tests that built an owner without its `__init__`
     (`bare_visualizer_owner` builds a real one); six second records (what the controller, the display's scene, the
     presentation's sync or the engine's hold already say); one list of eight arguments written three times; the steps
     that replaced a failed session and renewed one, and the ways to bind a hidden target, each written twice. A lease
     had read the owner's private `_thread_manager`: it is handed over now.
  2. [ ] **Needless, and goes with its part below:** a sent commit (`_worker_commit`) copies the request it belongs to;
     `_worker_identity` says what the link was answered; `_recovery_stage`, `_renewing`, `_worker_failures` and
     `_worker_recovery` are one recovery; `_preparing_activation` repeats the bound identity; the first activation's
     inputs reach `configure` in four forms, and `bind` is handed what `engine_identity` just said; only tests pass a
     `presentation_resolver`.
  3. [ ] **The parts,** each finished before the next begins. Done: *the full display and moves* (28 Dec, audited):
     `visualizer_full_display.py`; old and new told the same over 3,000 random sequences. The owner has 2,613 lines.

     | Part | What it owns | Its fields | Who asks it |
     | --- | --- | --- | --- |
     | The full display and moves | the way to the display-wide card and back, a move between displays, the neighbour kept ready | `_takeover`, `_expanded_*`, `_neighbour_prewarm` | full-screen coordinator, Edit, transfer arrows |
     | The place | the stored rectangle, Edit's live one, the card's look: the ordinary record | `_committed_layout_*`, `_legacy_*`, `_authored_outer_origin`, `_card_shadow_kwargs`, `_ordinary_host` | host binding, Edit, the part above |
     | The change of mode | one request from the click to the last frame of its fade, its deadline, what is prepared for it | `_mode_transition_*`, `_pending_mode_activation`, `_worker_commit`, `_preparing_*`, `_transition_*` | the clicks, Settings |
     | The engine's process | the link, its identity, recovery, falling back | `_worker*`, `_recovery_*`, `_activation_inputs`, `_frame_completion`, `_renewing` | the owner, the pause |
     | What stays | the host, the controller, the sync, start and end | `_host`, `_controller`, `_sync`, `_publication_wake`, `_render_identity`, `_started`, `_retired` | everybody |
- [ ] <a id="alt-controls"></a>**The Alt controls of the 3D Visualizers go** (operator, 28 Dec: they may go as long as
  holding the left and the right button stays; no priority of its own). With the owner's part "The full display and
  moves", whose lines they share: Alt and left drag, right drag and wheel in `rendering/runtime_input.py`, the direct
  move and resize they start (`custom_layout_owner.py`, `engine/visualizer_view.py`, `scene_controller.py`), their half
  of `CustomLayoutOverlay.qml`, and the pages. Holding left (turn) and right (pan) stay as they are. Two things only Alt
  does today: *in Edit* the left drag moves the card, so the view is turned there by dragging with the right button;
  *zoom*, which the framed scenes have on W and S, and the others by their size in Edit.
- [x] <a id="manager-audit"></a>**After box 5, once: `engine/display_manager.py` read whole** by the auditor of complex
  work (operator, 28 Dec). It found six faults that one display of several brings on the others, or that need three
  displays; all are mended (`tests/test_display_faults.py`, each broken once to see its test fail). The displays' end
  was right.
- [x] <a id="after-the-manager"></a>**What that audit found needless** (28 Dec, audited):
  1. [x] The Visualizer's record is `engine/visualizer_admission.py`'s, its only writer: one record, read as
     `visualizer` and `display`. The player's hand-over [builds on it](../Future_Work/ShittyMusicPlayer/Hosts.md).
  2. [x] The widgets the displays show are [the store's frozen
     root](../Architecture/Settings_Architecture.md#the-chain); an older one is held for two reasons, by one owner. It
     cured a turn saved in Fullscreen Edit that a change of the mode took back.
  3. [x] The displays' power stands in `pause.state` alone, and which screens have had a wallpaper in `current_images`;
     the three `getattr` guards are gone, and so is the coordinator's own end (`owner_retired` says it).
  4. [x] 171 near files, 30 breaks, two hidden runs. The manager has 999 lines.
- [ ] <a id="only-tests"></a>**What only tests ask for, left after the cut of 28 Dec:**
  - The numbers in `RibbonSparks` (`core/ribbon_style.py`): made every frame and carried to the drawing, which only asks
    whether they are there. A yes or no does it; with the frame codec's next new schema, whose list of types is never
    renumbered.
  - `settings_prefixes` and `ensure_all_sections_built` went with [the widgets' specs](#widget-specs) (29 Dec); the
    three tests that asked for the second build the pages as the search box has them built.
  - `create_widget` of the cards' host (`rendering/quick/widgets/host.py`), a plain card that 18 test files make, with
    the factory's `create_overlay_widget` that 40 fixtures hand in: they make a card of a family instead.
- [x] <a id="dead-names-guard"></a>**The fourth guard rail** (operator's yes, 28 Dec): `tests/test_product_names.py`. A
  name that stands nowhere but where it is made is a fault, and one that only tests name when it is longer than 8 lines;
  what Qt, Windows or Python calls by itself is known by the class it overrides. **Unfinished work is never its target**
  (the operator asked, 28 Dec): it stands in a short list with the open plan item it waits for, and an entry whose item
  is closed is told. With it went the Visualizers' unread list of past hits, written on every one, and its three askers.
- [ ] <a id="shape-lists"></a>**What the shape guards still list** (`LARGE` and `REACHES_UP` in
  `tests/test_product_shape.py`), each with the next real change to its file, never for the number's sake. Box 5 has the
  large owners. Of the 46 times that `core` asks something above it, 12 are `core/visualizer_engine`: it is the engine
  worker's program and stands in the wrong folder; before it moves, find out which stored proof names its path.
- [ ] <a id="test-audit"></a>**After that audit, once: the tests and the tools** (operator, 28 Dec: with so much dead
  code gone, much of the suite may only have held dead code up). One usual auditor, high effort, which only reports. In
  this order: tests that hold nothing a user or the code depends on (what is gone, a file's wording, a second copy of
  the code they test); tests that break when nothing is wrong; tests that say the same as another, or take far more
  machinery than what they guard; the slowest, with their times out of the kept logs, beside [Hygiene's
  list](Hygiene.md). The tools in the same sweep: which no page, build, test or workflow names, which cannot start any
  more, which do what another does. Each finding with its proof: what still catches the fault when the test is gone. The
  lead checks each and cuts in batches; a guard with a story behind it (`Docs/Historical_Bugs/`) stays. Already
  suspected: `test_startup_desktop_qpixmap_exception_has_one_production_callsite`,
  `test_runtime_is_a_narrow_qobject_owner_with_queued_window_retirement` (both read source text),
  `test_native_record_identity.py` (3.5 minutes alone), `tools/ordinary_widget_resize_capture.py`,
  `test_a_worker_paced_session_in_the_worker_process_for_every_mode` (28 Dec: two modes missed its pace beside other
  runs, none alone).
- [ ] <a id="widget-specs"></a>**5b. The ordinary widgets get a settings spec, and a tick writes one value.** The chain,
  the frozen values and the one writer serve every setting; the one declaration (rule 6 of the [Settings
  architecture](../Architecture/Settings_Architecture.md)) covers only the Visualizer (996 of 2,030 defaults) and 3D
  Quality. The widgets' about 600 still have the shape that page was written against, in two ways:
  - *By hand.* The Media card's mute switch stands in its default, its model (three times), its reader, its descriptor,
    a list of leaves for the exit, and its page (built, loaded, saved). A key forgotten in one of them stays unseen:
    `media_controls_surface_mode` had no default until Media's page moved.
  - *The whole for one:* gone with step 1. A tick made 4 to 5 copies of the whole widgets section and one normalisation,
    and dropped every stored value its page had no control for.

  In this order, each step merged and audited by itself:
  1. [x] The save first, without any spec (28 Dec): a page remembers what its controls said and stores what differs,
     each value under its own key, in one `change_set()`. No copy (`widget_tick` and `widget_place` in `CONTRACTS`); a
     tick with every page visited takes 4 ms on the GUI thread instead of 9. Chosen over binding 220 controls to their
     keys by hand, which steps 2 and 3 would have done again. Until its page has a spec the tab still reads the controls
     of the pages it has built (about 1 ms); that and `save_*_settings` go page by page.
  2. [x] One spec for a widget (28 Dec, audited), first System Audio OSD's 17 keys: `core/settings/widget_settings.py`.
     The control kinds moved out of `visualizer_mode_settings.py` into `core/settings/controls.py`, for both to use.
     From the spec come the page (`ui/tabs/spec_page.py`; the widget's own page file is gone), the values its card
     reads, the note while Edit owns its size, and what the close of Settings renews. A control stores its own key. The
     page is the old one to the pixel.
  3. [ ] The other pages, one at a time.
     - [x] System Stats (28 Dec, audited), the old page to the pixel. It brought what most pages have: headings that
       fold (`Folded`), ticks in columns (`Checks`), the surface material, the line that says what the card runs into
       (`Place(stacks=...)` names the keys that change its size), a switch that stays greyed while the widget is off
       (`WhileOff`). Eight stored settings of five widgets that no card reads go with it, [by their own step at the
       load](../Architecture/Persisted_Input_Compatibility.md).
     - [x] Media (28 Dec), the old page to the pixel, but for what only a hand edit can store: an opacity beyond 100 %
       reads 100 %, a fraction where a whole number belongs is rounded (19.6 draws 20), and what is no value of its kind
       (a colour as a word, a tick that is neither, a player or a place of the icon that no page offers) gives the
       default, on the page and on the card alike. It brought colours, percents and decimals, the margin's row, rows
       that another one hides or greys (`Rows`), and a place for the widget's own code (`Own`). Its card, player, logo,
       name and size in the corner's line read the spec, and its bar's surface has one key with a default ([the
       move](../Architecture/Persisted_Input_Compatibility.md)).
     - [x] Weather (28 Dec), the old page to the pixel, but for its margin: the old page never read the stored one and
       showed the default. It brought a line of text (`Text`, which `helped_by` gives its completer) and words that
       stand on the page (`Note`). `detail_icon_size` went by its step at the load: no page, Edit or layout ever wrote
       another value than its default, and the card draws 30 px at least.
     - [x] Clock (28 Dec, audited), the first page of three stored sections: a section can stand among another one's
       rows (`WidgetSettings.sections`) and stays one of its own. It brought a section in one line (`Line`), names whose
       list the system gives (`Kept.offered_by`), a word for each display (`ByDisplay`) and a rule on any of several
       keys. Clocks 2 and 3 stored eight settings of a look that no card read; they went by the step at the load. Their
       `position` and `margin` do count: the card stands there while Clock 1 is not on Custom. Their position has its
       box since Reddit's step, and with Clock 1 off the page keeps "Additional Clocks", and what the clocks share while
       any of them is on (`Folded.while_on`). While Edit has placed the clocks their boxes say Custom and are grey, and
       Clock 1's stays there as the way back, its clock on or off. Their margin still has no row.
     - [x] Reddit (28 Dec, audited), the old page to the pixel; Reddit 2's boxes have Reddit 1's tooltips. It brought a
       control with its words behind it (`Explained`), how a note looks, tooltips on `Place`. Each card is on by its own
       tick alone and the shared rows stay while either is, as the clocks'; Reddit 2 has Reddit 1's whole look, and the
       colours it stored went at the load.
     - [~] Feeds (28 Dec), ten cards and the section they share, the old page to the pixel, but for two faults that
       went: the percent beside an opacity says the stored one (it said the default's until the slider was moved), and
       the line under the place is told anew for the size, the font, the address and the publishers and no longer for
       the number of items. It brought headings under headings, a section without a switch, `Several`, `Text(wide,
       longest)` and `is_widget_shown`. The two rows with a Test button are the page's own (`ui/tabs/feed_rows.py`).
     - [~] Gmail (29 Dec), the old page to the pixel. Its account is a module of its own that no setting names (`Own`
       without a control), its sound's row and the text balance the page's own (`ui/tabs/gmail_rows.py`). It brought
       `lowest` (Off), a whole number on a slider, a margin beside another control and a heading's own words. Two faults
       went: the line under the place is told anew for the size, the width and the number of mails, and "numerical"
       written by hand as the date's style no longer reads one way on the page and another on the card. The headings are
       remembered where every page's are.
     - [~] Steam's page (29 Dec), the old one to the pixel but for the words behind its closed headings. Its account is
       `ui/tabs/steam_account.py`, which Guided Setup shows too: what is under way outlives the page and ends with the
       Widgets tab. Its games by name and the refresh are `ui/tabs/steam_rows.py`. It brought `Game`,
       `or_enabled_when`, the columns of `Checks`, `markers` and a card in line whose size no key moves (`stacks=()`).
     - [~] Steam's cards, their runtimes and the close of Settings (29 Dec): they read the spec, and the normalizers,
       ranges, defaults and lists that each kept beside it are gone. The cards draw what they drew; what only a hand
       edit can store reads as on the page ([what changed](../Architecture/Persisted_Input_Compatibility.md)). Kept by
       hand: that Friend Pulse and Games You Follow ask at least every four hours, and that the close renews Steam's
       shared switch, which is no card's.
     `ui/tabs/page_values.py` and the loader and saver fields of `WidgetSettingsSectionDescriptor` stay: the General
     page and the Visualizers use them.
  4. [~] The transitions' spec (`rendering/transition_settings.py`) takes `controls.py`'s kinds (29 Dec); its own set
     and its own reading of stored values are gone. The page is the old one to the pixel, and of 7,155 stored values
     tried, 7,047 are read as before, on the page and by the run. The others only a hand edit can store: a whole number
     written as text with a fraction or an exponent ("24.7") counts as that number and no longer as the default; a
     number too large for any float gives the default (it stopped the page and the run); a colour's fractions are
     rounded, its numbers written as text count, as they did for the run, and one with a broken fourth channel shows
     the default. The words "enabled" and "disabled" came with it: every switch reads them now.

  Stored names never change, nothing migrates, no page looks different, and the card's running look follows an edit as
  before. After the display manager. The player [waits for it in three
  places](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates):
  the spec and the Media page before its step 5, the table for the player's own settings before step 6, every page
  before step 7.
- [x] **6. What the drawing core kept of the deleted compositor and of dead values** (28 Dec, ABI 100): the old
  compositor's branch in four shaders, Oscilloscope's unused shader, the members and values nobody wrote or read, the
  Python copies of its maths and the comments that named moved pages. 52 files, 1,316 lines less; every mode's pictures
  are the same.
- [~] **7. Harness code out of the drawing core's product files** (28 Dec, ABI 101;
  [finding 13](../Audits/Code_Audit_Native_Core_2026-12-24.md)): `module.cpp` has 2,355 lines in place of 4,843,
  `upscalers.cpp` 927 of 1,915, and thirteen others are smaller ([where it stands now](../../native/core/README.md)).
  It stays in the shipped module, so that what ships is the file the checks ran.
  - [ ] `post_stage_check.py` still runs on OpenGL as well, with a round of its own for OpenGL's error log
    (`gl_errors`, asked by `test_native_core_module.py`). OpenGL is the fallback of a
    start without Vulkan: how much proof it still needs is to be weighed first.

## When a part is done

- The named tests of what it touched, `pixel_keys.py check` where something drawn was near, and for a change of the
  native core [what every such change owes](../Guides/Orchestrator_Handbook.md#core-changes).
- `tools/lost_names.py` says 0: nothing asks for a name that is gone, not even code Windows never runs.
- Lines before and after in the commit; no new file that only holds what was cut.
- An audit before the merge that searches for a caller the builder missed.
