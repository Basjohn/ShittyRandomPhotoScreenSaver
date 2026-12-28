# Visualizer Change Checklist

The page a builder reads first before changing a Visualizer: its runtime, settings, geometry, drawing, CUSTOM
behaviour or presentation. It alone says what else is read.

## Read order

1. This page.
2. [Visualizer Presentation Guardrails](../Guardrails/Visualizer_Presentation.md): the binding rules. "Guardrail §N"
   below is a section of it.
3. [Proving a Visualizer Change](Visualizer_Proofs.md), when you prove the change.

Everything else is looked up when the change needs it, never read through:

| Question | Page |
| --- | --- |
| Which product name is which id, and each owner's spelling | `Docs/Reference/Naming.md` (generated) |
| How a mode or a shared part works today | [Visualizer Reference](../Reference/Visualizer_Reference.md), by section |
| Reactivity work the operator asked for | [Reactivity Authoring](Visualizer_Reactivity_Authoring.md) |
| Judging or tuning a look | [Visual Tuning](Visualizer_Visual_Tuning.md) |
| A hitch, cadence or tail optimisation | [Performance contract](../Guardrails/Performance_Optimization_Contract.md) |
| Whether a fault has happened before | `Docs/Historical_Bugs/` |

If the source contradicts a contract here or in the guardrail, find out whether the source is missing implementation
before weakening the contract.

## Before you start

- [ ] Find the mode's owners through `Docs/Reference/Naming.md`: the name users see is not the id that code and settings
      use (Neon Lake is `shockwave_grid`, Spline Curve is `devcurve`), and several owners use a third spelling. Names
      users see come only from the registry's `display_name`; never add a second copy. After changing a registry, run
      `tools/naming_reference.py --write`.
- [ ] Place new work by the native-core-first rule ([Guardrails](../Guardrails.md#non-negotiable-boundaries)): what
      draws, places or derives the picture is a pack or compute entry in the core, what only Settings decide runs once a
      change, and Python sends the record.
- [ ] A changed shader text is baked (`tools/regen_qrc.py --shaders`) and its packs committed with it. Without that the
      picture stays the old one, in every check and in the build.
- [ ] No shader is handed the time, or how far something has come, as one float: after a day it moves in jumps. It gets
      a clock and a pace (`rendering/gl_programs/steady_clock.py`; `tests/test_steady_clock.py` reads the texts).
- [ ] A number that steps and shaders share lives in a module without shader text (`core/steady_clock.py` is one), which
      both import: no step loads a `*_glsl` module or turns shader text into its portable form
      (`tests/test_steps_load_no_shaders.py`).
- [ ] **A mode is judged in motion and while it is handled.** Before a new or reworked look is accepted, film
      neighbouring frames of a loud passage, a quiet one and the start and stop of the music, and of what a user does
      with it: turn the camera slowly, fast and to both ends, zoom, drag the card's edge, change the preset. Look at
      each film's page from `tools/motion_look.py` ([Tooling](../Reference/Tooling.md)); an agent sees only the first
      frame of a WebP. A film that stands still misses what breaks on a turn (operator, 23 Dec).
- [ ] A change of what a mode hears is looked at as curves over real songs before it is filmed: `tools/song_look.py`
      draws every Signal of its Studio with the kicks and snares under it, and an earlier run behind it.

## Settings, presets and the Studio

Recipes and guards: [Settings architecture](../Architecture/Settings_Architecture.md).

- [ ] A mode with a spec (`iter_mode_settings()`) declares each setting once in
      `core/settings/visualizer_mode_settings.py`: its canonical default plus one control. Model field, clamp,
      serializer, appliers, renderer parameter and Settings body come from it; only what no control describes is
      `Custom`. New modes start there (`tests/test_visualizer_mode_settings_spec.py`).
- [ ] A control the renderer reads from the frame is presentation-owned: `logical=True` keeps it out of the frame, and
      the renderer then raises a missing-parameter `KeyError`, which is right; never default it there. A logical control
      needs its entry in the tick-dispatch mapping (`tick_pipeline.py`), or the simulation silently runs on a fallback.
- [ ] A mode's buckets (`Bucket` in its spec) name its Studio's pages and store no open or shut state: a mode page in
      Settings has no folders. Only Fullscreen Mode's do; a new one there joins `FULLSCREEN_BUCKETS` and
      `ui.visualizer_bucket_states` together, or the first open raises `KeyError`
      (`tests/test_settings_bucket_single_open_contract.py`).
- [ ] Audio-analysis controls are spec entries too: `audio_analysis_entries(mode, ...)` adds one per key the registry
      says the mode owns. The registry holds the membership, `technical_hidden_suffixes` is the only way to hide one,
      and a key the mode's frame never reads is retired (`visualizer_retired_modes`), not hidden. No surface restates a
      range; a worker's wider domain is `runtime_low/high`. A new technical control goes into every curated preset
      (`--repair-all`), and values in range are admitted byte for byte as before
      (`tests/test_audio_analysis_spec_fold.py`).
- [ ] `source=True` descriptor-projected controls create no unused private attributes. An unavailable control stays
      disabled on build, load and reset and keeps the saved value. A persisted key whose runtime spelling or value
      differs declares that translation and its input resolver; prove one owner write. Recommended slider marks never
      supply defaults.
- [ ] A mode with a registered Studio adapter (`ui/studio/registry.py`) exposes every new or renamed control in its
      adapter schema and gives it a place in `LAYOUT` (`ui/studio/pages.py`), beside what it acts with and under its
      feature's switch. The Studio previews through the production owner and renderer, so a runtime change re-runs that
      adapter's parity test ([Studio](../Reference/Visualizer_Studio.md)).
- [ ] A new mode says on its registry entry what it does while paused, which source its frame answers for and the
      sentence of its Settings page (`core/settings/visualizer_mode_registry.py`); no list of mode names is kept
      elsewhere. It also lists its slice model (`core/settings/models/visualizer/`). A new click, edit or activation
      path that touches settings gets its cost contract.
- [ ] A curated slot's label, editable filename, embedded slot metadata, stored CUSTOM snapshot and runtime cycle name
      the same slot. CUSTOM and preset rules: guardrail, first section.
- [ ] **No automated test reads, pins, counts or asserts anything about a shipped or operator-authored preset**, not
      its schema, presence, slot, name or pixels (operator, 23 Nov). Tests make their own throw-away preset-shaped data
      in their own storage.

## New optional features (operator, 23 Nov)

- [ ] The feature is Vulkan only: its switch or amount names what it needs (`needs` in
      `visualizer_mode_settings.py`), its other controls wait on it (`enabled_when` greys, `when` hides), and where it
      cannot draw it is off, greyed and skipped ([What this run can draw](../Contracts.md#what-this-run-can-draw)). With
      it off the mode draws as before; what is checked on OpenGL is said in [Guardrails](../Guardrails.md) alone.
- [ ] It has a switch and its key in `tools/visualizer_replay/pixel_keys.py`. A change of a look takes that feature's
      keys again in the same commit, and no other key may move.
- [ ] Its Studio offers real, separately useful controls for appearance, shape, material and placement, and for musical
      reaction, attack and decay, quiet-to-peak strength and timing, with tooltips, ranges and save, undo and reload.
      One toggle or one strength slider is not enough. No second Studio, no private render pass.
- [ ] Prove it with test-owned settings: off against the accepted original, each control's effect, bounded population,
      continuity of the response, cost at card size and 4K, dormancy, availability and device loss or host retirement.
- [ ] Only then ADD a new, freely mutable demonstration preset through the production authoring. No test reads it.
      Stills and films help a person judge; the moving, music-driven picture is what is accepted.

## 1A. Mode registry and enablement

When the registry, mode enablement, mode cycling or the Visualizers tab change:

- [ ] **Registered** and **enabled** modes are different sets. Migration may need all registered modes; selection,
      cycling, render imports and Settings pills use enabled modes only.
- [ ] With the Visualizer family on, at least one mode stays enabled and any one mode may be the only one.
- [ ] Disabling a mode keeps its settings, presets and Custom state and builds no renderer, runtime or Settings body.
      Disabling the selected mode selects another enabled one first; a stale stored request resolves to one and logs it.
- [ ] No polling, timer, worker, thread, analysis lane or second clock comes with a mode; registry imports stay light
      and a disabled mode's modules stay unimported (guardrail §1A).
- [ ] Mode-specific branches that carry real physics or drawing meaning stay; do not make them generic for looks.
- [ ] Mode-preset Custom and the global layout CUSTOM are different things. Under CUSTOM and live Edit Layout, authored
      stacking and Media docking stay dormant.
- [ ] Media admits the Visualizer one way: with Media off the tab greys out with `Enable Media In Widgets` and never
      turns Media on.
- [ ] Before and after for every affected mode at canonical, wide and tall shape. A refactor never retunes scaling or
      reactivity.

## 1B. A reported freeze, jump or flicker

- [ ] Bubble and very tall Spectrum show a delivery stall first; they are not presumed to cause it. Do not damp their
      response to hide it.
- [ ] Line up logical `dt`, source age, analysis handoff, sync and presentation age, pacer skips, GC, usage telemetry,
      UI callbacks and diagnostics by timestamp before changing any smoothing. Keep steady hitches apart from
      first-frame age after start or recreation.
- [ ] A diagnostics task that correlates with hitches is redesigned, not excused. A GC hitch is an allocation or
      lifetime problem to find, never a reason to switch GC off.
- [ ] R-69 and R-76 (guardrail §9A, §14) stay.

## 1C. Live-shape performance (new or reworked modes)

Offline figures understate the running saver: its logical, GUI, audio and render threads share one interpreter lock,
and Qt's threaded loop couples the GUI and render threads. How to run and read a check:
[Proofs §7](Visualizer_Proofs.md#7-smoothness-and-cost).

- [ ] **Live check before acceptance:** `tools/visualizer_live_check.py` with recorded music, the invisible window, once
      for each configuration that differs materially in population or effects. A check of one preset names it
      (`--preset`); an automated test uses settings of its own. No `FLAG` lines, or each one explained with the run's
      `summary.json`.
- [ ] **Logical tick:** median 2.5 ms or less live at about 90 Hz. Under a game the tick runs about 1.4 times its
      offline time, and meanwhile the GUI thread waits for the interpreter up to 5 ms at a time.
- [ ] **No per-object Python over hundreds of objects a tick.** Populations are the core's to make and move; Python
      sends the record or a step log.
- [ ] **No Python on the render thread** in normal drawing; a change that puts a Python slot there is refused. Python
      still costs the record it encodes on the GUI thread: count its fields. GPU cost is the core's per-pass timers
      against the design's ceiling, at card size and 4K.
- [ ] Hand the renderer bytes or arrays, not long tuples of Python floats that each boundary converts again.
- [ ] **Freshness is infrastructure:** the sync admits the newest logical revision itself. Never shrink frame age with a
      shorter interpreter switch interval (R-87), thread priority, a pacer, a timer or polling.
- [ ] **Source freshness before smoothing:** `[AUDIO_LANE]` published per second tracks the tick rate. A regular 11 or
      22 ms analysis gap means ticks without new audio (R-171): measure that before touching any filter.
- [ ] If two smoothing strengths draw the same bars, the reset edge (`first_frame`) is stuck: restore its writer, never
      retune the filter (R-55). When retiring code, check every reader of the state it wrote.
- [ ] A tool that asks for OpenGL shows nothing the core draws only on Vulkan ([Vulkan tool
      migration](../Historical_Work/Vulkan_Tool_Migration.md)). A harness that imports OpenGL turns PyOpenGL's error
      checking off first (`tools/gl_error_policy.py`), and each result records its conditions.

## 2 to 4. Clock, surface and render boundary

One authored clock (`VisualizerLogicalRuntime`), one surface in the display's `QQuickWindow`, and a detached,
latest-state snapshot across the render boundary: guardrail §2 to §5.

- [ ] Every timestamp on the Visualizer path comes from `core.authored_clock.authored_now()`, never `time.time()`
      (replays pin it; `tests/test_visualizer_authored_clock.py`).
- [ ] Random draws come from the mode's own generator, never `random` or `random.seed`: replays seed it per controller
      (`VisualizerRuntimeController.seed_mode_generators`; `tests/test_bubble_own_generator.py`).

## 4A. Configuration follows its consumer

Guardrail §1 has the rule. For each changed setting:

- [ ] Name its consumer. What logical evolution or a mode's frame runtime reads is available without
      `SpotifyVisualizerWidget`; renderer and chrome values stay with presentation; DSP values go to the one shared
      engine boundary.
- [ ] Bar-count changes keep the controller's count, the engine's reconfiguration and the logical bar mirror together.
- [ ] Every key still read by engine, tick or renderer has a current route. A plausible default is not proof. Check the
      translations where a preset key differs from the runtime field (Spectrum `spectrum_render_mode`).
- [ ] Nothing copies the legacy widget's attributes into the controller to hide a missing owner.

## 4B. Snapshot publication

Guardrail §4. Identity (runtime and engine generation, activation, mode) is fenced before publication, and the
presentation record the snapshot was composed with is the one committed to the item. A direct
`bridge.take_for_render()` call proves nothing about delivery: the retained item's sync must admit the snapshot.

## 4C. A reported loss of reactivity

The music response changes only when the operator asks. When they report a loss:

- [ ] Smooth authored idle motion is not proof that live audio arrived. If `playing && !reactive_source_ready`, find why
      the source identity was refused or late before changing any gain.
- [ ] Follow one signal through: engine state, mode runtime input, resolved mode state, snapshot, renderer input,
      picture. Renderer-side transfers that are part of the look stay, and the logical state stays unaltered.
- [ ] A Spectrum fix stays Spectrum's unless shared source evidence says otherwise. Bubble's physics and sensitivity are
      not tuned before source, configuration and publication match.
- [ ] Tell the historical cold-start ramp apart from a new delay. The retired `*_growth` controls stay retired.
- Archaeology only: the older known-good commit `5640ef37c9821545b7593803ec8ea87ebde12bbd`.

## 5 and 6. Shell, clip and geometry

- [ ] Card modes are CARD + CARD_INTERIOR; Voxel Sphere and Extruded Spectrum are FRAMELESS + VIEWPORT_RECT. The clip
      is the core's, never a scene-graph clip node, and content is never shrunk to hide bleed (guardrail §6, §7).
- [ ] One geometry record feeds shell, clip, item, DPR and CUSTOM. Keep baseline aspect (1.5, reference extent 420x280),
      `uniform_visual_scale` and `viewport_extent` apart (guardrail §8, §9).

## 7. CUSTOM resize

Guardrail §9 and §9A: wheel and corner handles change the uniform scale; side handles change the viewport's width, top
and bottom handles its height; nothing is stretched per axis. Every registered mode stays resizable through its
declared policy.

- [ ] The committed extent holds outside CUSTOM, the working extent only while editing; Save keeps it, Cancel restores
      the old one. Scale and extent survive Save, Cancel, geometry variants and layout slots separately.
- [ ] Spectrum reflows its bars; Oscilloscope and Spline Curve adapt their domains with stroke scale coherent; Bubble
      gains or loses room while circles stay circles.

## 7A. Geometry kind / layout-profile changes

When a mode change may select another CUSTOM layout profile:

- [ ] Reuse the `(widget_id, display_identity, geometry_variant)` persistence axis and the one
      `CustomLayoutSession`. No second geometry service and no per-mode rect settings.
- [ ] `geometry_kind` picks mechanics; `layout_profile` names which modes share stored stage geometry. Never derive one
      from the other. A mode shares a profile only by saying so in its descriptor.
- [ ] Bordered 3D modes declare `geometry_kind="planar"` and `layout_profile="planar"`, reuse the framed card rectangle
      and use the shared framed camera (`core/settings/framed_camera.py`; Extruded Bubble's is the standard, operator,
      24 Oct): one spec per mode with its own limits, never copied input, controllers or pose stores. Check near-plane
      clipping and visibility at every extreme. Sphere and Extruded Spectrum keep their own orbit and profiles.
- [ ] Same profile: the committed rectangle stays exactly. Another profile: apply its rectangle only while the target is
      hidden during the activation transaction; a missing one starts from the authored baseline, never the outgoing one.
- [ ] Edit, Arrange and Alt move or resize write only the active profile. A profile switch never retargets a gesture in
      flight. Turn, tilt, orbit, camera and material are mode state, never layout; a saved view pose is apart from mode
      presets and the card never rotates or scales with its scene.
- [ ] Layout slots keep the whole variant map and restore the mode before geometry chooses a profile. Legacy `default`
      and `freeform_3d` geometry is read once: at most one claimant takes it.
- [ ] A hidden profile switch may drop one unread outgoing snapshot only after logical production stopped. The bridge
      keeps rejecting and counting mismatched geometry otherwise.
- [ ] Prove repeated same-profile and cross-profile switches: exact preservation, no drift, no owner rebuilt only for
      geometry, no visible old pose and no new `viz_geometry_mismatches`.
- [ ] For `freeform_3d`, Edit keeps the stored stage apart from the projected scene data and reuses the production
      projection. A projected cage is eight read-only vertices, twelve edges and an orientation mark, takes no part in
      snap, collision, resize or persistence, and is published only on view or shape changes. Orbit never changes the
      saved CUSTOM rect.

## 8. Bubble

The stored Bubble references bind ([Proofs](Visualizer_Proofs.md)). Geometry is configuration, never another clock, and
simulation is never retuned to hide a presentation or configuration fault. Guardrail §9, §9A and §14 hold.

- [ ] `bubble_group_drift`, `bubble_collision_pop_mode`, `bubble_big_visual_smoothing` and
      `bubble_small_visual_smoothing` reach the controller's logical state from resolved settings.
- [ ] Visual smoothing is display-only (`_apply_display_radius_smoothing`) and never holds a swell back; at 0 the drawn
      radius is the target.
- [ ] Extra Calm (`bubble_extra_calm`, `extruded_bubble_extra_calm`, default 0) only widens that deadband by the recent
      wobble; a retune keeps p90 rise and fall within one 90 Hz tick of Extra Calm 0 on two takes. Extruded Bubble
      applies it to small bubbles only.
- [ ] Decay (`bubble_decay`, `extruded_bubble_decay`, `display_radius_filter.decay_step`) slows falls only, after the
      filter; at 0 it draws the filter's output exactly and a retune keeps p90 rise.
- [ ] Border width and `bubble_border_scaling` are presentation-only; a thicker shell widens `u_border_reach_px`, which
      bounds both the hero reject in `bubble.frag` and the tile pass.
- [ ] Oscilloscope, beside it: the trigger searches back over more than one capture block (`TRIGGER_SEARCH`), or each
      frame draws an unrelated slice. Trace Calm blends shape only, never the drawn loudness, and opens for a louder
      trace; at Calm 0 the newest window is drawn exactly.

## 9. Fade, admission, retirement and playback

- [ ] One authored fade derives the layer values; a card that may be shown is not one whose music has arrived
      (`reactive_source_ready`; guardrail §10,
      §11).
- [ ] One Visualizer owner across displays. Construction, bind, transfer, retirement and input admission stay in
      `VisualizerHostBinding`; placement and Media docking come only from `resolve_visualizer_authored_placement` and
      the descriptor's `docked_to`. An in-card control consumes its own double-clicks (guardrail §14A).
- [ ] Teardown closes publication first and counts a display retired only after the logical runtime stopped and joined;
      a failed join blocks it, and a retry duplicates no owner (guardrail §14B).
- [ ] What Pause, the saver's own pause, displays off and a Settings session each keep and end: guardrail §13. A new
      state that integrates `dt` from its own last step implements `rebase_clock()` (`tests/test_display_power.py`).
- [ ] A delay at Play or Pause is traced from Media truth through owner, engine, first current source, readiness,
      publication and snapshot to the drawn picture; the engine's cold ramp is not changed to hide it.

## 11. Proof for a geometry change

- every registered mode, taken from the registry, from its settings through logical publication to the retained item's
  consumption;
- baseline, wide and tall extents, with no per-axis stretch of final pixels;
- scale and extent round-trips, CUSTOM Save and Cancel, layout slots, cross-display and DPR;
- where spatial behaviour changes, the stored Bubble reference and films you have looked at.
