# Clear the ground before the player

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Dead code goes before the music player is built (operator, 27 Dec: "especially to help make SMP's implementation easier
and route out worms and distractions, it is much more valuable than the plan had it"). It is the lead's own work, this
one's and the next one's; the builders go on with theirs, and no file is changed while a builder has it. First a fresh
look at what the player will touch, then what is already known, one subject to a merge.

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
- Deleted, never parked. No change to behaviour, reaction, cadence or picture, and no guard loosened. A stored setting
  leaves only by its retirement way ([Settings architecture](../Architecture/Settings_Architecture.md)), and only where
  a box says so.

## Order of work

- [ ] **1. What the fresh look found and is not cut yet** (27 Dec). The look covered the whole repository: every name
  counted, then what the program and the tools reach from their starts. Two cuts followed it: everything nobody calls,
  state written and never read, the event bus down to what is used, the background lane, the child floor of Edit and the
  count of display pictures (4,400 lines, tests included). What is left, by what it costs whoever builds the player:
  - **Said into the air:** signals sent and never heard. In the Settings tabs `transitions_changed`, `display_changed`,
    `accessibility_changed`, and `widgets_changed`, which is not even sent; `ScreensaverEngine.image_changed`;
    `item_closed` (Edit), `visibility_changed` (a display's runtime), `run_started` and `run_finalized` (transitions),
    `volumeTargetChanged` (Media), `auth_started` (Gmail), `frameCopied` and `modeSwitched` (the Studio).
    `frameStarted` and `renderError` are heard, through a list of pairs.
  - **Ways into the settings nobody takes:** `SettingsManager.set_spotify_visualizer_settings`, `get_...` of the same,
    `reset_visualizers_to_defaults`, `preview_import_from_sst`, `get_organization_name`, `get_all_keys`. A test may hold
    one: the test goes over to the way in use.
  - **The helper's old shutdown message, both sides:** `request_session_helper_shutdown` (no caller since April) and the
    helper's `_consume_shutdown_request`. The session's ticket ends the helper: renewed every 10 s, taken away at the
    stop, run out by itself 25 s after a crash; the helper then leaves once its queue was empty for 20 s, and its log
    shows it doing so after every run. The helper's half takes effect with its next build.
  - **Fields of the mode specs nobody reads:** `swatch_row`, `row_group`, `bottom_padding`, `auto_switch`, `midline`,
    `editor_references_hook`. They laid out the old Settings bodies. Look at each first for something a user lost with
    the Studio, as the recommended mark on a slider was (back since 27 Dec).
  - **Two seams nobody uses:** `resize_visualizer_presentation_uniformly`, `compose_semantic_double_click_hit_tests`.
    Then `RedditRateLimiter.wait_if_needed` and `can_make_request`, and Steam's `redact_mapping`.
  - **The shaders' maths a second time, in Python, for tests alone** (about 900 lines: `scene3d*.py`, `slide.py`,
    `heightfield.py`, several `*_program.py` in `rendering/gl_programs/`). What a test needs moves to the tests, the
    rest goes. Last, and with `pixel_keys.py check`.
  - QML members named once (`canonicalMetricY`, `contentNorthFace`, `naturalTextHeight`, `rosterCapacity`, `tileGap` and
    a dozen more), log tags and values of `core/constants/timing.py` nobody names.
- [ ] **2. The leftovers the document audit found** ([side defects](SideDefects.md), "Leftovers of what is gone"): the
  backdrop's refresh spacing, the `[GL CACHE]` word, "GL" and "NoStage" in the idle warm-up, the drift geometry's share
  of the frame slot.
- [ ] **3. The native checks' halves that compare with the old stage** (about 1,500 lines), with the old stage's classes
  in `tools/gl_reference/`, their tests, and what stored whole takes of pixels: **only layer P**, in
  `native_stream_player.py` (`--store`), `native_record_identity.py`, `reactivity_plan.py`, `reactivity_store.py`,
  `record.py` and the [guide's](../Guides/Visualizer_Proofs.md#13-special-tools) section 13.
  - **What stays:** `recordings.json` to the letter, because its own sum is part of every stored proof; those files with
    everything of layer L and its stores; the frozen settings, from which the pixel keys are drawn too; `gl_resources`,
    `gl_query` and `offscreen_target`, on which the `game60` load, labs and 33 GPU test files stand.
  - With it the record mode of `backdrop_pyramid_check.py`, `fullscreen_pass_check.py` and `transition_route_check.py`:
    it imports the old classes (`surface_backdrop`, `TransitionCapture`), which are gone, so it can only fail.
  - After it: `pixel_keys.py check`, one L compare, and `visualizer_live_check.py --load game60` starts.
  - `tools/labs/extruded_bubble_lab.py` goes too: the core draws its scenes now, and it feeds the bubbles' programs
    neither opacity nor lens radii, so it no longer shows what the product draws.
- [ ] **4. Stored settings that steer nothing** ([C5](../Audits/Code_Audit_Python_2026-12-24.md) and
  [Hygiene](Hygiene.md)): 79 of the 83 folder states, Bubble's and Spline Curve's bar colours, `devcurve_active_layer`,
  and with them the three [ghost controls of Spline Curve](SideDefects.md#spline-ghost), which a user can see and which
  do nothing. They leave the way every earlier key left, saved values dropped quietly, presets through their repair
  tool.
- [ ] **5. The display manager gets smaller** (`engine/display_manager.py`, 7,458 lines;
  [B5](../Audits/Code_Audit_Python_2026-12-24.md)): the pause look, then the start-up reveal, each into an owner the
  manager holds, as `engine/pause_owner.py` is. The [player's
  plan](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) wants the largest owners cut
  before its first window. The Visualizer's owner (3,427 lines) is looked at in 1.
- [ ] **6. With the next build of the drawing core, not alone:** eight comments that name pages which have moved.
  `native/core/src/abi.h`, notes 82 (`Vulkan_Waste_Audit.md`) and 89 to 93 (`NativeCoreOneBuild.md`): both lie in
  `Docs/Historical_Work/` now. `scene_upscale.h` ("Steps 3," is "What the core's step does") and `upscalers.h` ("stage
  2" is gone from that page). A comment there changes the module's identity, so it waits for a build that is due anyway.

## When a part is done

- The named tests of what it touched, `pixel_keys.py check` where something drawn was near, and for a change of the
  native core [what every such change owes](../Guides/Orchestrator_Handbook.md#core-changes).
- Lines before and after in the commit; no new file that only holds what was cut.
- An audit before the merge that searches for a caller the builder missed.
