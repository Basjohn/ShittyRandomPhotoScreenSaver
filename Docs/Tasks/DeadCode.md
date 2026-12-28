# Clear the ground before the player

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

Dead code goes before the music player is built (operator, 27 Dec: "especially to help make SMP's implementation easier
and route out worms and distractions, it is much more valuable than the plan had it"). It is the lead's own work, this
one's and the next one's; the builders go on with theirs, and no file is changed while a builder has it. One
subject to a merge. The fresh look at the whole repository (27 Dec) and its eight cuts are done; what is left stands
below.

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

- [ ] **3. The native checks' halves that compare with the old stage** (about 1,500 lines), with the old stage's classes
  in `tools/gl_reference/`, their tests, and what stored whole takes of pixels: **only layer P**, in
  `native_stream_player.py` (`--store`), `native_record_identity.py`, `reactivity_plan.py`, `reactivity_store.py`,
  `record.py` and the [guide's](../Guides/Visualizer_Proofs.md#13-special-tools) section 13.
  - **What stays:** `recordings.json` to the letter, because its own sum is part of every stored proof; those files with
    everything of layer L and its stores; the frozen settings, from which the pixel keys are drawn too; `gl_resources`,
    `gl_query` and `offscreen_target`, on which the `game60` load, labs and 33 GPU test files stand.
  - With it the record mode of `backdrop_pyramid_check.py`, `fullscreen_pass_check.py` and `transition_route_check.py`:
    it imports the old classes (`surface_backdrop`, `TransitionCapture`), which are gone, so it can only fail.
  - `native/core/python/transition_references.py` and its pictures stay until these halves end ([finding
    12](../Audits/Code_Audit_Native_Core_2026-12-24.md#12-the-checks-reference-halves)).
  - In the product's own files only the old stage still draws `RIBBON_SPARK_*` (`rendering/gl_programs/ribbon.py`),
    `fog_march_source`, `fog_detail_noise` and `FOG_MARCH_*` (`fog_volume.py`, about 150 lines) and `FLAT`
    (`waveform_ribbon.py`): they go with it.
  - After it: `pixel_keys.py check`, one L compare, and `visualizer_live_check.py --load game60` starts.
  - `tools/labs/extruded_bubble_lab.py` goes too: the core draws its scenes now, and it feeds the bubbles' programs
    neither opacity nor lens radii, so it no longer shows what the product draws.
- [ ] **5. The largest owners get smaller** ([B5](../Audits/Code_Audit_Python_2026-12-24.md)). The display manager is
  done: 999 lines after 7,840. It holds the list of displays, their birth, their end and the pictures handed to them.
  Every other part is a module of `engine/` whose first lines say what it owns, and `display_connections.py` ties what a
  display asks for to the part that does it. The [player's
  plan](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) wants the largest owners cut
  before its first window.
- [ ] <a id="visualizer-owner"></a>**5, second half: the Visualizer's owner**
  (`widgets/spotify_visualizer/quick_display_visualizer_owner.py`, 3,427 lines, 73 fields; its pause already stands in
  `visualizer_park.py`). First what is needless goes, then the rest is cut by who owns the state.
  1. [ ] **Needless and certain,** by what it saves:
     - 22 fields declared twice, in the class and in `__init__`, and the `getattr` fallbacks beside them: only for tests
       that build an owner without its `__init__`. A shared double builds a real one.
     - `request_mode_change`, `request_preset_change` and what they call: one list of eight arguments, three times.
     - The list of names a card's look must have: the function that draws it asks for the same ones.
     - A failed session's replacement and a renewed one: the same four steps written twice. So are the binding of a
       hidden target and the late first bind, in process and with the engine's own process.
     - `_configure_services` and `_thread_manager`: the controller holds both.
     - `_engine_released_for_park`: started without holding the engine says it.
     - `_bound`: the presentation's sync is there. `_bind_deferred`: it is there and no identity is bound.
     - `_expanded_overlays_drawn` and `_drawn_world_published`: the display's scene and the controller remember them.
     - `_apply_configuration`, `_forward_view`, two second names of one constant and one function, `outgoing` in a
       request, a fade of no length, and what `retire` empties though nobody reads it afterwards.
  2. [ ] **Needless, and goes with its part below:** a sent commit (`_worker_commit`) copies the request it belongs to;
     `_worker_identity` says what the link was answered; `_recovery_stage`, `_renewing`, `_worker_failures` and
     `_worker_recovery` are one recovery; `_preparing_activation` repeats the bound identity; the first activation's
     inputs reach `configure` in four forms, and `bind` is handed what `engine_identity` just said; only tests pass a
     `presentation_resolver`.
  3. [ ] **The parts,** each finished before the next begins:

     | Part | What it owns | Its fields | Who asks it |
     | --- | --- | --- | --- |
     | The full display and moves | the way to the display-wide card and back, a move between displays, the neighbour kept ready | `_takeover`, `_expanded_*`, `_neighbour_prewarm` | full-screen coordinator, Edit, transfer arrows |
     | The place | the stored rectangle, Edit's live one, the card's look: the ordinary record | `_committed_layout_*`, `_legacy_*`, `_authored_outer_origin`, `_card_shadow_kwargs`, `_ordinary_host` | host binding, Edit, the part above |
     | The change of mode | one request from the click to the last frame of its fade, its deadline, what is prepared for it | `_mode_transition_*`, `_pending_mode_activation`, `_worker_commit`, `_preparing_*`, `_transition_*` | the clicks, Settings |
     | The engine's process | the link, its identity, recovery, falling back | `_worker*`, `_recovery_*`, `_activation_inputs`, `_frame_completion`, `_renewing` | the owner, the pause |
     | What stays | the host, the controller, the sync, start and end | `_host`, `_controller`, `_sync`, `_publication_wake`, `_render_identity`, `_started`, `_retired` | everybody |
- [ ] **The bridge for old Media Center Feeds snapshots** (`core/feeds/mc_snapshot_bridge.py`, 111 lines and its tests):
  [its page](../Architecture/Persisted_Input_Compatibility.md) gave it until one release after 5.0.8, and 5.2.1 is out.
  Only the operator closes such a horizon, so it goes on their word.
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
  - `anchored_allocation` (`rendering/native/scene_targets.py`): R-271's test holds this copy to itself, so it would
    miss the bug's return. The core offers its rule beside `scene_target_next_allocation`, the test asks that, and the
    copy moves into the test. With a build that is due anyway.
  - `MaterialDriftReference`, `MaterialPaths` and `ProceduralOffsets` (`extruded_bubble_drift_log.py`,
    `extruded_bubble_material_paths.py`): the CPU reference of the drift solver, asked by six test files. It moves to
    them; `KnotDecisions` beside it is alive. `tools/eb_logical_cost_probe.py` times it as if the product ran it, and is
    mended or goes.
  - `settings_prefixes` (`rendering/widget_descriptors.py`), read by nobody, and `ensure_all_sections_built`
    (`ui/tabs/widgets_tab.py`), asked by two tests: with [the widgets' specs](#widget-specs).
- [ ] <a id="dead-names-guard"></a>**Then the fourth guard rail** (operator's yes, 28 Dec), once the list above is
  empty: a test that fails when a product function, class or constant is named nowhere but where it is made and in
  tests. A first count takes 6 seconds and finds 78 names, 51 of them in tests (`asked.py` in
  `.artifacts/handover/only_tests_20261228/`). A method that Qt or Python calls by itself is known by the class it
  overrides, never by a list of names. **Unfinished work is never its target** (the operator asked, 28 Dec): a scaffold,
  a stub or a deferred half feature stands in a short list of allowed names, each with the open plan item it waits for.
  A red guard means "name its plan item", never "delete it"; an entry whose item is closed is told as stale.
- [ ] <a id="shape-lists"></a>**What the shape guards still list** (`LARGE` and `REACHES_UP` in
  `tests/test_product_shape.py`), each with the next real change to its file, never for the number's sake. Box 5 has the
  large owners. Of the 46 times that `core` asks something above it, 12 are `core/visualizer_engine`: it is the engine
  worker's program and stands in the wrong folder; before it moves, find out which stored proof names its path.
- [ ] <a id="test-audit"></a>**After that audit, once: the tests and the tools** (operator, 28 Dec: "given how much dead
  code you've removed I am suspicious much of it probably just kept dead code asserted"). One usual auditor, high
  effort, which only reports. In this order: tests that hold nothing a user or the code depends on (what is gone, a
  file's wording, a second copy of the code they test); tests that break when nothing is wrong; tests that say the same
  as another, or take far more machinery than what they guard; the slowest, with their times out of the kept logs,
  beside [Hygiene's list](Hygiene.md). The tools in the same sweep: which no page, build, test or workflow names, which
  cannot start any more, which do what another does. Each finding with its proof: what still catches the fault when the
  test is gone. The lead checks each and cuts in batches; a guard with a story behind it (`Docs/Historical_Bugs/`)
  stays. Already suspected: `test_startup_desktop_qpixmap_exception_has_one_production_callsite`,
  `test_runtime_is_a_narrow_qobject_owner_with_queued_window_retirement` (both read source text),
  `test_native_record_identity.py` (3.5 minutes alone), `tools/ordinary_widget_resize_capture.py`.
- [ ] <a id="widget-specs"></a>**5b. The ordinary widgets get a settings spec, and a tick writes one value.** The chain,
  the frozen values and the one writer serve every setting; the one declaration (rule 6 of the [Settings
  architecture](../Architecture/Settings_Architecture.md)) covers only the Visualizer (996 of 2,030 defaults) and 3D
  Quality. The widgets' about 600 still have the shape that page was written against, in two ways:
  - *By hand.* The Media card's mute switch stands in its default, its model (three times), its reader, its descriptor,
    a list of leaves for the exit, and its page (built, loaded, saved). A key forgotten in one of them stays unseen:
    `media_controls_surface_mode` has no default to this day ([SideDefects](SideDefects.md)).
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
       (`Place(stacks=True)`), a switch that stays greyed while the widget is off (`WhileOff`). Eight stored settings of
       five widgets that no card reads go with it, [by their own step at the
       load](../Architecture/Persisted_Input_Compatibility.md).
     - [ ] Then Media (its bar's surface gets its missing default with it), the small ones, Gmail and Steam last. Each
       deletes its page file and its lines in `engine/settings_live_apply.py`. What they still need of the spec, each
       with the first page that has it: a row that another one hides or greys; colours, sliders in percent and with a
       decimal place, text and buttons (the page refuses them until then); the margin's row; more than one section on a
       page, as Clock, Reddit, Steam and Feeds have. With the last one go `ui/tabs/page_values.py` and the loader and
       saver fields of `WidgetSettingsSectionDescriptor`.
     - **Media, by the audit of 28 Dec,** has all of these: colour swatches, and sliders in percent beside one; a number
       with decimals; rows that hide or grey, in chains (bar on, then its shadow or glow); the margin's row; a tick
       beside a number or a material. Its provider's parts are its own: a button, two notes, words that differ by
       system, a volume switch greyed by what the player can do, and a stored player this system does not have, which is
       kept and named, never shown as the default. `widgets_tab_media.py` also loads and saves the Visualizers page:
       that moves out first. The surface material's list and its tooltip stand twice, in the spec and in the shared row,
       until every page has moved.
  4. [ ] The transitions' spec has a second set of the same kinds (`rendering/transition_settings.py`): it takes
     `controls.py`'s.

  Stored names never change, nothing migrates, no page looks different, and the card's running look follows an edit as
  before. After the display manager. The player [waits for it in three
  places](../Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md#0a3-phase-ladder-with-entry-and-exit-gates):
  the spec and the Media page before its step 5, the table for the player's own settings before step 6, every page
  before step 7.
- [ ] **6. With the next build of the drawing core, not alone.** `u_ghost_alpha` in Spline Curve's shader
  (`devcurve.frag`, `DEVCURVE_UNWRITTEN_MEMBERS` in `rendering/quick/visualizer/implementations/devcurve.py`): nobody
  writes it; the mode's pixel keys are taken anew with it. And eight comments that name pages which have moved.
  `native/core/src/abi.h`, notes 82 (`Vulkan_Waste_Audit.md`) and 89 to 93 (`NativeCoreOneBuild.md`): both lie in
  `Docs/Historical_Work/` now. `scene_upscale.h` ("Steps 3," is "What the core's step does") and `upscalers.h` ("stage
  2" is gone from that page). Line 1 of `pipeline_door.h`, `pipeline_prepare.h` and `pipeline_recipe.h` names the task
  sheet, and means `Docs/Architecture/Shader_Preparation.md`. And two Python copies of the core's maths that only their
  own tests ask, with the comments that name them: `resample_levels` (`spectrum.cpp`) and `logical_uv_from_physical_uv`
  (`composite.h`, `composite.frag`, `composite_analysis.py`). A comment there changes the module's identity, so it waits
  for a build that is due anyway.
- [ ] **7. Harness code in the drawing core's product module,** about 2,700 lines and 40 entries that no product path
  reaches ([finding 13](../Audits/Code_Audit_Native_Core_2026-12-24.md)). First step, with a build that is due anyway:
  they move into files of their own. Whether the frozen build leaves them out is weighed then, for what ships would no
  longer be the very file the checks ran.

## When a part is done

- The named tests of what it touched, `pixel_keys.py check` where something drawn was near, and for a change of the
  native core [what every such change owes](../Guides/Orchestrator_Handbook.md#core-changes).
- `tools/lost_names.py` says 0: nothing asks for a name that is gone, not even code Windows never runs.
- Lines before and after in the commit; no new file that only holds what was cut.
- An audit before the merge that searches for a caller the builder missed.
