# Clear the ground before the player

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Dead code goes before the music player is built (operator, 27 Dec: it makes the player easier to build, brings hidden
faults out, and is worth far more than the plan had it). It is the lead's own work, this one's and the next one's; the
builders go on with theirs, and no file is changed while a builder has it. One subject to a merge. What is left of the
fresh look at the whole repository (27 Dec) stands below.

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
- **What stays on purpose after the old OpenGL stage** (28 Dec, audited): `tools/baselines/reactivity/recordings.json`
  to the letter, `"P"` in it and in `reactivity_store.py` included, because its own sum is part of every stored proof;
  everything of layer L; `gl_resources`, `offscreen_target` and `heightfield`, on which the `game60` load, a lab and the
  shader tests stand, with two small rigs (`tests/_gl_draw_rig.py`, `tests/_gl_compute_rig.py`); and the fog march
  (`rendering/gl_programs/fog_volume.py`: `fog_march_source`, `FOG_MARCH_*`, `FOG_COMPOSITE_*`, `fog_detail_noise`),
  for which [the fine fog](Design/N4_Ports.md#fine-fog-and-veil-study) waits.
- `ui/tabs/page_values.py` and the loader and saver fields of `WidgetSettingsSectionDescriptor` stay: the General page
  and the Visualizers use them.
- **A second copy of a shader's maths in Python stands in the test that holds the shader to it,** never in the product.
- Deleted, never parked. No change to behaviour, reaction, cadence or picture, and no guard loosened. A stored setting
  leaves only by its retirement way ([Settings architecture](../Architecture/Settings_Architecture.md)), and only where
  a box says so.

## Order of work

- [ ] **The old stored pictures on D:** nothing reads them any more (28 Dec). The operator is asked what becomes of
  them.
- [ ] **5. The largest owners get smaller** ([B5](../Audits/Code_Audit_Python_2026-12-24.md)). The display manager is
  done (999 lines after 7,840; [Contracts](../Contracts.md#the-displays-of-a-run-and-their-parts)). The [player's
  plan](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) wants the largest owners cut
  before its first window.
- [ ] <a id="visualizer-owner"></a>**5, second half: the Visualizer's owner**
  (`widgets/spotify_visualizer/quick_display_visualizer_owner.py`, 3,427 lines and 73 fields before this work; its pause
  already stands in `visualizer_park.py`). First what is needless goes, then the rest is cut by who owns the state.
  1. [ ] **Needless, and goes with its part below:** a sent commit (`_worker_commit`) copies the request it belongs to;
     `_worker_identity` says what the link was answered; `_recovery_stage`, `_renewing`, `_worker_failures` and
     `_worker_recovery` are one recovery; `_preparing_activation` repeats the bound identity; the first activation's
     inputs reach `configure` in four forms, and `bind` is handed what `engine_identity` just said.
  2. [ ] **The parts,** each finished before the next begins. Out already: the full display and moves
     (`visualizer_full_display.py`), and the place (`visualizer_place.py`): the stored rectangle, the authored origin,
     the card's look, the home display, the ordinary record.

     | Part | What it owns | Its fields | Who asks it |
     | --- | --- | --- | --- |
     | The change of mode | one request from the click to the last frame of its fade, its deadline, what is prepared for it | `_mode_transition_*`, `_pending_mode_activation`, `_worker_commit`, `_preparing_*`, `_transition_*` | the clicks, Settings |
     | The engine's process | the link, its identity, recovery, falling back | `_worker*`, `_recovery_*`, `_activation_inputs`, `_frame_completion`, `_renewing` | the owner, the pause |
     | What stays | the host, the controller, the sync, start and end | `_host`, `_controller`, `_sync`, `_publication_wake`, `_render_identity`, `_started`, `_retired` | everybody |
- [ ] <a id="never-placed"></a>**A Visualizer never placed in Custom stands beside Media** (found by the second audit of
  "The place", 2 Jan; no dead code, but the same file). Three ways lead to such a card, and they disagree:
  - a start puts it on Media's authored slot; once Media is stored itself that slot is only the default corner, (30, 30),
    where the card can cover Media;
  - a change of mode puts it where it was planned when the layout was still authored, beside Media: (30, 360);
  - after a hop to another display it keeps the place planned for the first one: Center at (430, 220) for (330, 820).

  Decided (lead, 2 Jan), because a card that covers Media is the worst of the three: wherever Media is shown, such a card
  stands beside it, at Media's place of now on that display (`resolve_visualizer_media_origin`); without Media, on
  Media's slot as today. It is planned when it is needed (`activate_committed_layout_profile`, for `ordinary_host`), so
  the three agree. It still follows nobody and reserves nothing in Custom, and a place that is stored is never touched.
  Settings Arrange shows the same through the one function (`rendering/visualizer_placement.py`), and `Spec.md`'s two
  sentences on Media's plain slot change with it. Probes: `.artifacts/evidence/visualizers/place_audit_2/`.
- [ ] <a id="alt-controls"></a>**The Alt controls of the 3D Visualizers go** (operator, 28 Dec: they may go as long as
  holding the left and the right button stays; no priority of its own). They did not go with the owner's part "The
  place", which left them as they were: they are the next step after it, a task of its own before "The change of mode"
  ([plan](../../Current_Plan.md#1-order-of-work-strict)): Alt and left drag, right drag and wheel in
  `rendering/runtime_input.py`, the direct move and resize they start (`custom_layout_owner.py`,
  `engine/visualizer_view.py`, `scene_controller.py`), their half of `CustomLayoutOverlay.qml`, and the pages. Holding
  left (turn) and right (pan) stay as they are. Two things only Alt does today: *in Edit* the left drag moves the card,
  so the view is turned there by dragging with the right button; *zoom*, which the framed scenes have on W and S, and
  the others by their size in Edit.
- [ ] <a id="only-tests"></a>**What only tests ask for, left after the cut of 28 Dec:**
  - The numbers in `RibbonSparks` (`core/ribbon_style.py`): made every frame and carried to the drawing, which only asks
    whether they are there. A yes or no does it; with the frame codec's next new schema, whose list of types is never
    renumbered.
  - `create_widget` of the cards' host (`rendering/quick/widgets/host.py`), a plain card that 18 test files make, with
    the factory's `create_overlay_widget` that 40 fixtures hand in: they make a card of a family instead.
- [ ] <a id="shape-lists"></a>**What the shape guards still list** (`LARGE` and `REACHES_UP` in
  `tests/test_product_shape.py`), each with the next real change to its file, never for the number's sake. Box 5 has the
  large owners. Of the 46 times that `core` asks something above it, 12 are `core/visualizer_engine`: it is the engine
  worker's program and stands in the wrong folder; before it moves, find out which stored proof names its path.
- [ ] <a id="test-audit"></a>**After the audit of the display manager, once: the tests and the tools** (operator, 28
  Dec: with so much dead code gone, much of the suite may only have held dead code up). One usual auditor, high effort,
  which only reports. In this order: tests that hold nothing a user or the code depends on (what is gone, a file's
  wording, a second copy of the code they test); tests that break when nothing is wrong; tests that say the same as
  another, or take far more machinery than what they guard; the slowest, with their times out of the kept logs, beside
  [Hygiene's list](Hygiene.md). The tools in the same sweep: which no page, build, test or workflow names, which cannot
  start any more, which do what another does. Each finding with its proof: what still catches the fault when the test is
  gone. The lead checks each and cuts in batches; a guard with a story behind it (`Docs/Historical_Bugs/`) stays.
  Already suspected: `test_startup_desktop_qpixmap_exception_has_one_production_callsite`,
  `test_runtime_is_a_narrow_qobject_owner_with_queued_window_retirement` (both read source text),
  `test_native_record_identity.py` (3.5 minutes alone), `tools/ordinary_widget_resize_capture.py`,
  `test_a_worker_paced_session_in_the_worker_process_for_every_mode` (28 Dec: two modes missed its pace beside other
  runs, none alone).
- [ ] <a id="widget-specs"></a>**5b. The ordinary widgets get a settings spec, and a tick writes one value.** Every
  widget now [declares its settings once](../Guides/10_WIDGET_GUIDELINES.md#its-settings-declared-once) (guarded, see
  [shape](../Guardrails.md#shape)); what is left is acceptance. Stored names never change, nothing migrates, no page
  looks different, and the card's running look follows an edit as before. The player [waits for it in three
  places](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates):
  the spec and the Media page before its step 5, the table for the player's own settings before step 6, every page
  before step 7.
  1. [~] The other pages, one at a time: each has its spec, and these wait to be accepted.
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
  2. [~] The transitions' spec (`rendering/transition_settings.py`) takes `controls.py`'s kinds (29 Dec); its own set
     and its own reading of stored values are gone. The page is the old one to the pixel, and of 7,155 stored values
     tried, 7,047 are read as before, on the page and by the run. The others only a hand edit can store: a whole number
     written as text with a fraction or an exponent ("24.7") counts as that number and no longer as the default; a
     number too large for any float gives the default (it stopped the page and the run); a colour's fractions are
     rounded, its numbers written as text count, as they did for the run, and one with a broken fourth channel shows
     the default. The words "enabled" and "disabled" came with it: every switch reads them now.

  Clocks 2 and 3 store a margin that has no row on the page.
- [~] **7. Harness code out of the drawing core's product files** (28 Dec, ABI 101;
  [finding 13](../Audits/Code_Audit_Native_Core_2026-12-24.md)): where it stands is said in [the core's
  page](../../native/core/README.md). It stays in the shipped module, so that what ships is the file the checks ran.
  - [ ] `post_stage_check.py` still runs on OpenGL as well, with a round of its own for OpenGL's error log
    (`gl_errors`, asked by `test_native_core_module.py`). OpenGL is the fallback of a
    start without Vulkan: how much proof it still needs is to be weighed first.

## When a part is done

- The named tests of what it touched, `pixel_keys.py check` where something drawn was near, and for a change of the
  native core [what every such change owes](../Guides/Orchestrator_Handbook.md#core-changes).
- `tools/lost_names.py` says 0: nothing asks for a name that is gone, not even code Windows never runs.
- Lines before and after in the commit; no new file that only holds what was cut.
- An audit before the merge that searches for a caller the builder missed.
