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
- [The change of mode as it was](#the-change-of-mode-as-it-was)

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
  2. [ ] **The parts,** each finished before the next begins. The change of mode is next; what it does today, stage by
     stage, stands [below](#the-change-of-mode-as-it-was). Out already: the full display and moves
     (`visualizer_full_display.py`), and the place (`visualizer_place.py`): the stored rectangle, the authored origin,
     the card's look, the home display, the ordinary record.

     | Part | What it owns | Its fields | Who asks it |
     | --- | --- | --- | --- |
     | The change of mode | one request from the click to the last frame of its fade, its deadline, what is prepared for it | `_mode_transition_*`, `_pending_mode_activation`, `_worker_commit`, `_preparing_*`, `_transition_*` | the clicks, Settings |
     | The engine's process | the link, its identity, recovery, falling back | `_worker*`, `_recovery_*`, `_activation_inputs`, `_frame_completion`, `_renewing` | the owner, the pause |
     | What stays | the host, the controller, the sync, start and end | `_host`, `_controller`, `_sync`, `_publication_wake`, `_render_identity`, `_started`, `_retired` | everybody |
- [ ] <a id="only-tests"></a>**What only tests ask for, left after the cut of 28 Dec:**
  - The numbers in `RibbonSparks` (`core/ribbon_style.py`): made every frame and carried to the drawing, which only asks
    whether they are there. A yes or no does it; with the frame codec's next new schema, whose list of types is never
    renumbered.
  - `create_widget` of the cards' host (`rendering/quick/widgets/host.py`), a plain card that 18 test files make, with
    the factory's `create_overlay_widget` that 40 fixtures hand in: they make a card of a family instead.
  - Arrange's second way to an authored place (`_authored_placement` in `ui/onboarding/arrange_model.py`, behind
    `if placement is None`): every widget has one form on each display, and a place is asked for only where the widget
    is routed and nothing is stored, so the first way always has it (audit of 2 Jan). Prove it with the Arrange tests,
    then take it out.
- [ ] **After the look at the whole program on 2 January 2027** (all 30,666 definitions by name, all QML, all assets;
  `.artifacts/evidence/audits/code/20270102_dead_and_shared/`): **nothing large is dead any more.** `peek_many` and the
  Visualizers' old enum are out. Left, with the next change to its file:
  - `engine/image_queue.py` keeps a third, mixed order beside the local and the online one. With both kinds of pictures
    nothing is taken from it, and "remaining" in the log is wrong. One order for each pool answers all three questions.
  - About 600 lines that ship and only tools or tests run (`HiddenEditorSurface` and its two kin 140,
    `frame_phases.py` and `frame_work.py` 80, `single_sampled` 40, two of `recorded_capture.py` 40). No start runs them.
  - `scripts/cutover_python314.ps1` is done with and deletes the `.venv` without asking: the operator is asked whether
    it goes.
  - Not looked at: dead C++, stored settings that steer nothing, branches inside living functions.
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
  Already suspected: `test_startup_desktop_qpixmap_exception_has_one_production_callsite` (reads source text),
  `test_native_record_identity.py` (3.5 minutes alone), `tools/ordinary_widget_resize_capture.py`,
  `test_a_worker_paced_session_in_the_worker_process_for_every_mode` (28 Dec: two modes missed its pace beside other
  runs, none alone).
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

## The change of mode as it was

Written down from the code before a line was moved (2 Jan, `6c02e6f35`), so that the move can be held to it. "Here" is
the Visualizer in this process, "the engine" its own process. `O` is `quick_display_visualizer_owner.py`, `P`
`visualizer_park.py`; the number is the line. "No test" stands where none held the row; what became of it is in the last
column after the arrow: the tests are written and hold the code before the move
(`tests/test_visualizer_mode_change.py`).

**The stages of a request.** One picture is there at any time, so one phase says where it is, and a failed session's
replacement and a renewal after a pause use the same one (`recovering`, `waiting_target`, `fading_in`).

| Stage | Phase | What else says so | How long |
| --- | --- | --- | --- |
| none | `idle` | no request | |
| 1 asked while nothing plays | `recovering` | `kept` in the request | until the renewed session stands hidden |
| 2 the old picture fades out | `fading_out` | a request, not sent | a quarter of a second, and its last frame drawn |
| 3 sent to the engine | `waiting_target` | `_worker_commit` | until its answer; here the stage does not exist |
| 4 hidden | `waiting_target` | bound to its own identity | until its first frame, and its renderer is ready |
| 5 the new picture fades in | `fading_in` | a request | a quarter of a second, and its last frame drawn |
| carried | `recovering` and after | a request that is neither kept nor sent | a pause, dark displays or a lost session in 4 or 5 |
| failed | `failed` | the reload was asked for, or will be at the deadline | until the displays are built again |

**What can meet it.**

| Stage | What comes | What happens | Where | Test |
| --- | --- | --- | --- | --- |
| none | a click | taken: 2 begins at the fade drawn now, the deadline of 6 s runs, the mode's files are read on the pool and in the engine | O 1147 | `test_display_manager_admits_exactly_one_configured_quick_visualizer_owner` |
| none | a click while it stands still because nothing plays, or wakes from that | taken as 1 | O 1177 | `test_a_request_while_it_stands_still_is_shown_with_one_fade_then_it_stands_still_again` |
| none | the same mode as "another mode", a mode this run cannot draw, a deadline that cannot be armed | refused, nothing changes | O 1172, 1179, 1206 | `test_a_mode_asks_for_another_mode_and_a_preset_for_the_one_that_is_shown`, `test_backend_availability.py`; the deadline: no test, cannot happen with Qt running |
| 1 to 5, carried, failed | a second click | refused, the first goes on | O 1177 | 1: the test above; 2 to 5: no test -> `test_a_second_click_never_overtakes_the_first` |
| 2 | the fade's end | Edit takes up the target's place, then the change is made: here at once (4), in the engine by a message (3) | O 998, 1258 | `test_display_manager_admits_...` |
| 2 | Edit cannot take up the target's place | the request is gone, the old mode is fully there again | O 1283 | `test_hidden_mode_preflight_failure_preserves_running_outgoing_logical_owner` |
| 2 | the deadline | the request is gone, the old picture is back at once | O 782 | `test_stalled_outgoing_fade_cancels_uncommitted_switch_without_reconstruction` |
| 2 | the engine never answered its first question | the owner falls back to this process and the request goes on there | O 2020 | `test_a_change_asked_before_the_workers_first_answer_is_shown_when_it_is_reported_done` |
| 2 | the session is lost | the request is gone; the old mode fades out from where it is and in again | O 1890 | `test_a_crossfade_deadline_armed_before_a_failure_cannot_fire_into_its_recovery` |
| 2 | the change fails here | the old mode starts again and is fully there; a preset's or an unjoined runtime's ends `failed` | O 1313, 1367 | `test_the_owner_names_each_failed_activation_step_and_restores_the_outgoing_mode` |
| 3 | an old frame, paused, the old mode Spectrum | **fault 1:** it counts as the new mode's resting picture: the old one fades in again, and if the engine is slower than that fade, the old mode is told and stored as the new one. Mended 2 Jan | O 1016, 1120 | no test -> `test_a_slow_engine_never_brings_the_old_picture_back` (its control: red before) |
| 3 | the engine's answer | bound, 4 | O 1739 | `test_a_preset_change_on_the_worker_reactivates_the_session_with_the_binding_inputs` |
| 3 | the engine refuses, or is lost | places and Edit's draft as before, the request is gone, the old mode comes back from hidden | O 1785, 1800 | `test_a_failed_commit_never_flashes_the_outgoing_frame_back` |
| 4 | the first frame, its renderer ready | 5 | O 1003 | `test_the_reveal_waits_for_the_prepared_renderer` |
| 4 | a renderer that makes nothing for 1.5 s | 5 all the same | O 1091 | `test_the_reveal_proceeds_at_the_deadline` |
| 3, 4, 5 | the deadline, the target still at work (Concrete Rain's first time) | put off, four times at most | O 794, 853 | `test_a_slow_but_alive_target_extends_the_activation_deadline_instead_of_reloading` and its neighbours |
| 3, 4, 5 | the deadline, nothing moved | `failed`; the displays are built again once, with the stored mode | O 718 | `test_visualizer_mode_deadline_is_one_shot_and_never_resurrects_a_retired_owner` |
| 5 | the last frame of the fade | `idle`, then told as done: only now the mode is stored | O 1028 | `test_display_manager_admits_...` |
| 5 | storing it fails | `failed`, one reload | O 1061 | `test_mode_completion_persistence_exception_never_reports_idle_success` |
| 2 to 5 | an error while a frame is shown | `failed`, one reload | O 943 | `test_mode_activation_sync_exception_requests_one_reload_not_repeating_wake_errors` |
| 2 | a pause by the user | the request is gone, the old picture stands at the fade it has | P 472 | no test -> `test_a_pause_drops_what_has_not_begun_and_lets_the_rest_be_shown_first` |
| 3, 4, 5 | a pause by the user | the change is shown and told first, then it stands still | P 361 | no test -> the same |
| 2 to 5 | nothing plays any more | the change is shown and told first | P 373 | `test_a_request_in_the_middle_of_its_own_fade_is_never_cut_short_by_the_silence` (2) |
| 2, 3 | dark displays | the request is gone, the old mode comes back with them. **Fault 2:** in 3 what was read for the new mode is kept all the dark time; mended 2 Jan | P 444, 472 | no test -> `test_dark_displays_drop_what_the_engine_has_not_taken_and_carry_the_rest` |
| 4, 5 | dark displays, or the session is lost | carried: the new mode comes with them, then it is told | P 430, O 1871 | no test -> the same, and `test_a_session_lost_on_the_way_costs_only_what_it_had_not_taken` |
| 1 | the music starts, a pause, dark displays | it waits and is made when the renewed session stands hidden | O 2070 | music: `test_a_song_starting_in_the_middle_of_a_request_wins`; the others: no test -> `test_a_request_of_a_resting_visualizer_waits_through_a_pause` |
| 2 to 5 | Settings opens | everything stands still where it is; the close builds the Visualizer anew with what is stored, so this request is never told | P 389 | no test -> `test_settings_opened_on_the_way_and_closed_again_leave_nothing_of_the_request` |
| 2 to 5 | the full display, or back | both fades run, each ends by itself | F `_resolve_fade` | no test -> `test_the_full_display_and_a_change_end_in_one_picture` |
| 2 to 5 | a move to another display | the same; the answer in 3 binds the display it is on by then | O 638 | no test -> `test_a_move_to_another_display_during_a_change` |
| 2 to 5 | Edit's Save or Cancel | refused until it is over | `custom_layout_owner.py` 771, 891 | `test_edit_save_refuses_inflight_or_failed_visualizer_activation_before_persisting` |
| any | retirement | the request is never told | O 2232 | the Settings row |
| after 5 | its deadline | **fault 3:** it was never taken back, so a timer of a finished change stays for up to six seconds (Spec, "cancel, never only fence"). Mended 2 Jan; a recovery's own and the first answer's deadline still only fence, and go with the engine's process | O 756 | no test -> `test_a_finished_change_leaves_no_deadline` |
