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
  counted, then what the program and the tools reach from their starts. Five cuts followed it: everything nobody calls,
  state written and never read, the event bus down to what is used, the background lane, the child floor of Edit and the
  count of display pictures, signals nobody hears, the Reddit helper's old shutdown message, fields of the mode specs,
  the drawn range slider, Edit's north marker and six ways into the settings with the import's preview (5,700 lines,
  tests included). What is left, by what it costs whoever builds the player:
  - **The shaders' maths a second time, in Python, for tests alone** (about 900 lines: `scene3d*.py`, `slide.py`,
    `heightfield.py`, several `*_program.py` in `rendering/gl_programs/`). What a test needs moves to the tests, the
    rest goes. Last, and with `pixel_keys.py check`.
  - **`VisualizerSettings.from_settings` and `to_dict`** (`core/settings/models/visualizer/composite.py`): only tests
    ask them since the fifth cut, some forty places; a helper of the tests can do both.
  - Not dead, though named once in QML: a `ShaderEffect`'s properties (`TextLegibilityPlate.qml`) are its shader's
    uniforms.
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
  [Hygiene](Hygiene.md)). Read first: [Settings architecture](../Architecture/Settings_Architecture.md) and [what is
  still read of older versions](../Architecture/Persisted_Input_Compatibility.md). They leave the way every earlier key
  left: `RETIRED_VISUALIZER_KEYS` in `core/settings/visualizer_retired_modes.py`, saved values dropped quietly, presets
  through `tools/visualizer_preset_repair.py --repair-all --mode`. Each is shown to steer nothing before it goes. Four
  commits:
  - **Spline Curve's three [ghost controls](SideDefects.md#spline-ghost)** (`devcurve_ghosting_enabled`,
    `_ghost_alpha`, `_ghost_decay`), which a user can see and which do nothing: `visualizer_mode_settings.py` with its
    folder "ghost", `visualizer_settings_contract.py`, `rendering/widget_descriptors.py`, `tick_pipeline.py`,
    `ui/studio/devcurve_adapter.py`; then `ghost_curves` in `devcurve_frame_runtime.py`, `logical_frame_capture.py` and
    `render_state.py`.
  - **`devcurve_active_layer`:** the model `devcurve.py`, the mode settings, the default, `NO_ROW` in
    `tests/test_visualizer_studio_parity.py`.
  - **Bubble's and Spline Curve's bar colours:** `shared_bar_appearance` is off for both in the registry.
  - **79 of the 83 folder states** in `ui.visualizer_bucket_states`: only those that begin with `fullscreen:` are read.
  - What it meets on the way: stored proofs that name the keys (`tools/baselines/pixels/devcurve.json` and
    `bubble.json`, `tools/baselines/reactivity/settings*`). The pictures of both modes stay the same to the bit, and a
    store is renewed only for a name that went.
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
