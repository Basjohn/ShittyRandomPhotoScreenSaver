# Visualizer Change Checklist

Use this before changing visualizer runtime, geometry, rendering, CUSTOM behavior or presentation.

- [ ] Find the mode's owners through `Docs/Reference/Naming.md` (generated from the registries): the product name users
      see is not the mode id the code and settings use (Neon Lake is `shockwave_grid`, Spline Curve is `devcurve`), and
      several owners use a third spelling. User-facing names come only from the registry's `display_name`; never add a
      second copy (the Studio derives its titles from it). After changing a registry, run
      `tools/naming_reference.py --write`.

- [ ] New work is placed by the native-core-first rule (`Docs/Guardrails.md`): what draws, places or derives the picture
      is a pack or compute entry in the core, what only Settings decide runs once a change, and Python sends the record.

- [ ] A changed shader text is baked (`tools/regen_qrc.py --shaders`) and its packs committed with it: without that the
      picture stays the old one, in every check and in the build.

- [ ] **A mode is judged in motion and while it is handled.** Before a new or reworked look is accepted, film
      neighbouring frames of a loud passage, a quiet one and the start and stop of the music, and of what a user does
      with it: turn the camera slowly, fast and to both ends, zoom, drag the card's edge, change the preset. Look at
      each film's page from `tools/motion_look.py` ([Tooling](../Reference/Tooling.md)); an agent sees only the first
      frame of a WebP. Concrete Rain went black at every turn and passed all its films, because every one of them stood
      still (operator, 23 Dec).

- [ ] A change of what a mode hears is looked at as curves over real songs before it is filmed: `tools/song_look.py`
      draws every Signal of its Studio with the kicks and snares under it, and an earlier run behind it.

## Preset and settings schema coherence (historical regression consolidation)

- [ ] Per-mode curated slot label, editable filename, embedded slot metadata, persisted CUSTOM snapshot and runtime
      cycle refer to the same canonical slot identity; authored payloads remain freely editable.
- [ ] Adding/renaming a Visualizer Settings bucket changes its builder, canonical defaults/schema, selected-mode state
      map and reset/save consumers coherently. No consumer constructs guessed family keys for a mode without that
      capability. A bucket missing from `ui.visualizer_bucket_states` makes the lazy body raise `KeyError` on first open
      (the Bubble `Particles` bucket, 3 Nov 2026); `tests/test_visualizer_bucket_spec_schema.py` covers every spec'd
      bucket at once, and `VisualizersTab._select_mode_page` removes a half-built body and restores the last valid mode
      when construction fails, then re-raises.
- [ ] A control a renderer reads from the immutable frame is presentation-owned: `logical=True` keeps it out of
      `spec_mode_parameters(...)` and the frame then lacks it (Bubble `Glow Spread`, 4 Nov 2026). The renderer's
      missing-parameter `KeyError` is correct; never default it there. A genuinely logical control needs its entry in
      the mode's tick-dispatch mapping (`tick_pipeline.py`), or its simulation silently runs on a fallback (Bubble
      `Glow Release`, direction and columns controls were unforwarded).
- [ ] A spec'd mode's Settings (membership from `iter_mode_settings()`) are declared once in
      `core/settings/visualizer_mode_settings.py`: a new setting is its canonical default plus one control there (a
      `Slider` reads as decimals + suffix or as a whole percent, may be a whole number, carry ticks or show signed
      offsets; grouped `Toggle` controls share one aligned row; a `Choice` persists its label or, `indexed`, its
      position; `when` shows a control only while a toggle holds a value). The model field, clamp, serializer, appliers,
      renderer parameter and the body come from it; only parts no control describes are `Custom`. New Visualizers start
      there. `tests/test_visualizer_mode_settings_spec.py` covers every spec'd mode at once.
- [ ] No shader is handed the time, or how far something has come, as one float: after a day it moves in jumps. It gets
      a clock and a pace (`rendering/gl_programs/steady_clock.py` says how; `tests/test_steady_clock.py` reads the
      texts).
- [ ] A feature with a switch gets its key in `tools/visualizer_replay/pixel_keys.py`; a change of a look takes that
      feature's keys again in the same commit, and no other key may move
      ([the guide's 9](Fast_Reactivity_Baselines.md#9-pixels-a-few-keyed-sums-and-before-against-after)).
- [ ] A new mode says on its registry entry what it does while paused, which source its frame answers for and the
      sentence of its Settings page (`core/settings/visualizer_mode_registry.py`); `mode_capabilities.py` reads them,
      and no list of mode names is kept elsewhere for it. It also lists its slice model
      (`core/settings/models/visualizer/`), and a key no control describes is that model's own rule. A new click, edit
      or activation path that touches settings gets its cost contract. Recipes and guards: [Settings
      architecture](../Architecture/Settings_Architecture.md).
- [ ] Audio-analysis (technical) controls are spec entries too: `audio_analysis_entries(mode, block_size=..., agc=...)`
      appends one control per key the registry says the mode owns (suffix map plus transient mixes) in the non-body
      `technical` bucket, with its range and recommended marks. The registry keeps membership and
      `technical_hidden_suffixes` is the only offered/hidden mechanism; a mode with its own `technical_setting_suffixes`
      subset owns only what its frame reads, so an inert key there is retired (`visualizer_retired_modes`), not hidden
      (Waveform's sensitivity and floor keys, 8 Nov 2026). The model, the Settings value cache (`spec_mode_builder`),
      the Studio (`ui/studio/technical.py`, `control.admit`) and `preset_artwork_keys` all read them from the spec; no
      surface restates a range, and a worker's wider domain is declared with `runtime_low/high`. A new technical control
      is a suffix in the contract plus a candidate in that helper, filled into every curated preset (`--repair-all`).
      In-range values must admit byte-identically across the change (`tests/test_audio_analysis_spec_fold.py`).
- [ ] A mode with a registered Studio adapter (`ui/studio/registry.py`) exposes every new or renamed control in its
      adapter schema; the adapter's registry-derived coverage test fails otherwise. Give it its place in the adapter's
      page table (`LAYOUT`, `ui/studio/pages.py`): beside what it acts with, under its feature's switch. The Studio
      previews through the production logical owner and renderer, so a runtime change also re-runs that adapter's parity
      test (`Docs/Reference/Visualizer_Studio.md`).
- [ ] **Absolute preset-test ban (operator, 23 Nov):** NEVER load, read, pin, hash, inspect, count or assert anything
      about **any actual shipped/operator-authored preset** in automated tests, including its schema, file presence,
      slot number, names, exact JSON, round-trip, persistence, response pixels or values. This extends to newly authored
      demonstration presets. All schema/IO/round-trip/migration tests must create **ephemeral, fully synthetic
      test-owned preset-shaped data** with distinct invented settings, seeds and storage roots.
      Response/performance/parity tests use synthetic mode configs and synthetic/recorded test-controlled musical
      inputs, not curated preset contents. Presets are editable artwork; no test must require updating when an operator
      changes one.
- [ ] Descriptor-projected source controls use `source=True` and create no unused private logical/presentation
      attributes; aliases still reach their existing consumers once. Availability metadata keeps unavailable controls
      disabled on build/load/reset without discarding saved intent. Bucketless typed orbit fields retain their
      body/preset exclusions.
- [ ] A persisted key with a different runtime spelling/value declares that translation and its canonical input
      resolver; remove the old setter/read path when promoted, and prove one owner write. Preserve any established
      difference between UI position/range and saved/runtime admission. Silent hydration restores pre-existing signal
      blockers.
- [ ] Authoring-only metadata creates no runtime attribute. Distinguish persisted-input repair from trusted runtime
      validation; retain explicit failure contracts. `enabled_when` keeps latent controls visible, and availability is
      still an absolute gate. Derived declaration membership is immutable/cached; configuration-owned bundles stay off
      per-frame rebuild paths. Recommended slider marks never supply defaults.

## New optional features and demonstration presets (operator, 23 Nov)

- [ ] Declare the feature Vulkan only: its switch or amount names what it needs (`needs` in
  `core/settings/visualizer_mode_settings.py`), and its other controls wait on it (`enabled_when` greys them, `when`
  hides them; a feature of many rows hides them and leaves its switch). It is then off, greyed and skipped wherever it
  cannot draw ([What this run can draw](../Contracts.md#what-this-run-can-draw)).
- [ ] Deliver a mode-local **optional feature** through canonical typed settings and
  the SAME production-renderer Studio. Its Studio exposes real, independently useful
  appearance/shape/material/placement parameters AND musical reactivity, attack/decay,
  quiet-to-peak intensity and temporal response controls appropriate to its elements,
  with tooltips, admission ranges and save/undo/reload. One toggle or general reactive
  strength slider is not sufficient. Don't create a shadow Studio or private render pass.
- [ ] Compare feature OFF with the accepted original mode using **synthetic test-owned
  settings**, not an operator preset. Test each control's effect, bounded population,
  response continuity to test-controlled music, performance at 4K/card, dormancy,
  backend availability and device-loss/host retirement. A Vulkan only option must
  never make a mode OpenGL draws today unavailable there: with the option off, that mode draws as before.
- [ ] Only after independent proof, use actual production authoring to ADD a new
  **freely mutable** demonstration preset. It is an operator-editable artistic
  example and must **never** be read, depended on, snapshotted, pinned, restored
  or asserted against in automated tests. Supplementary stills/WebPs are for
  human judgment of fidelity; moving music-driven production output is the
  visual acceptance, not a fixed image.
  


- [ ] Bordered/`CARD_INTERIOR` 3D modes declare `geometry_kind="planar"` and `layout_profile="planar"`; they
  reuse the exact framed-Visualizer CUSTOM rectangle/viewport and never gain special per-mode layout positions.
- [ ] Bordered/`CARD_INTERIOR` 3D modes use the **shared framed camera** (`core/settings/framed_camera.py`; Extruded
  Bubble's camera is the standard for every framed mode, operator, 24 Oct): one camera spec per mode with its own
  limits, never copied camera input, controllers or pose stores. Validate homogeneous near-plane clipping and scene
  visibility at all admitted extremes.
- [ ] Saved view pose stays in canonical presentation settings, isolated from mode presets and CUSTOM geometry;
  the physical widget card/frame never rotates, pans or scales with its internal scene.
- [ ] Unframed Sphere/Extruded Spectrum retain their existing orbit semantics and mode-local layout profiles.
- [ ] Framed glass/translucent objects use shared G3A order-independent composite; G2 shadow and G3B optics
  are reused where warranted, never re-created locally. All additional resources are lazily acquired/retired.
- [ ] Small card and large card tests include DPR-aware vertex/marker density, bloom footprint, overlap,
  opacity/occlusion, dual-display and accepted existing mode behavior. Shader compilation alone is not proof.

## 1. Read first

- `Docs/Guardrails/Visualizer_Presentation.md`
- `Docs/Reference/Visualizer_Reference.md`
- `Docs/Guides/Visualizer_Reactivity_Authoring.md`
- `Docs/Guides/Visualizer_Visual_Tuning.md` before judging or tuning any look
- `Current_Plan.md`
- `Docs/Guardrails/Performance_Optimization_Contract.md` for any hitch/cadence/tail optimization

If source contradicts these durable destination contracts, determine whether source is missing implementation before
weakening the contract.

## 1A. Mode modularization / enable-disable preflight

When changing mode registry, mode enablement, mode cycling or the current Visualizers Settings tab:

- [ ] Treat **all registered canonical modes** and **currently enabled modes** as different sets. Schema/default/preset
      migration may need all registered modes; runtime selection/cycling/render imports/Settings pills use enabled modes
      only.
- [ ] If the Visualizer family is ON, at least one mode remains enabled, but any mode may be the sole enabled mode. Zero
      enabled modes is not a second family-disable mechanism.
- [ ] Disabling a mode preserves its settings/presets/Custom state and prevents renderer/frame-runtime/Settings-body
      construction.
- [ ] Disabling the currently selected mode transactionally selects another enabled mode before retirement; stale
      persisted requests resolve deterministically and log substitution rather than silently re-enabling the disabled
      mode.
- [ ] No activation polling, per-mode timer, worker, thread, new analysis lane or second authored clock was introduced.
- [ ] Common registry imports remain light; disabled heavy implementation modules are fresh-process dormant.
- [ ] Existing mode-specific branches that encode real physics/render semantics were not generified merely to make the
      registry look uniform.
- [ ] The existing preset slider and mode-level `Custom` system are preserved. Do not confuse mode preset Custom with
      global layout CUSTOM.
- [ ] Treat **every** actual preset as operator-authored, freely editable demonstration artwork, regardless of slot
      number or visual acceptance. Never use an actual preset as **any** test input/oracle, even just
      schema/round-trip/preservation, never freeze or re-create its contents, and never silently overwrite one during
      feature admission. Use invented test-owned ephemeral fixtures for **all** test assertions.
- [ ] The global CUSTOM contract remains untouched: persisted/effective Custom (also when a layout slot brings it) and
      live Edit Layout both keep authored stacking/Media↔Visualizer adjacency dormant.
- [ ] Media dependency remains one-way admission. If Media is disabled, the Visualizers tab greys out with
      `Enable Media In Widgets`; it must not auto-enable or own Media.
- [ ] Before/after evidence covers canonical + wide + tall geometry for every affected mode. Registry/UI refactoring is
      never permission to retune scaling/reactivity.

## 1B. Hitch / delivery optimization preflight

When a visible freeze, jump or flicker is reported:

- [ ] Treat Bubble and extreme-tall Spectrum as sensitive **oracles**, not presumed owners. Do not damp their authored
      response to hide a global delivery stall.
- [ ] Correlate logical `dt`, source age, analysis handoff, Quick sync/presentation age, frame-pacer skips, GC, usage
      telemetry, UI callbacks and diagnostics by timestamp before changing smoothing.
- [ ] Separate steady-state periodic hitches from startup/recreation first-frame age.
- [ ] Keep R-76 Spectrum height-aware temporal scaling intact while global delivery is unhealthy; retest renderer
      quantization/pixel pitch only after deterministic hitches are removed.
- [ ] Keep Bubble R-69 and the stored Bubble references intact; no viewport compensation, radius/motion compression or
      lower cadence as a hitch workaround.
- [ ] Preserve the current modularization boundary: centralized lazy wiring, persisted enabled-mode admission, dormant
      disabled runtimes/renderers/Settings bodies, dedicated Visualizers tab, and Media dependency UX. Do not
      reconstruct retired cutover sequencing as implementation authority.
- [ ] A periodic diagnostics task that correlates with hitches is not exempt because it is "only diagnostics"; redesign
      it without losing needed observability.
- [ ] A GC hitch is an allocation/lifetime/scheduling problem to attribute, not permission to globally disable GC or
      accept unbounded retention.

## 1C. Live-shape performance (new or reworked modes)

Offline costs understate the live process. There the logical, GUI, audio and render threads share one GIL, and Qt's
threaded loop couples the GUI and render threads. Extruded Bubble passed every offline benchmark and still drew under a
game at ~40 ms frame age (2026-10-31, the closed EB performance investigation;
`Docs/Reference/Extruded_Bubble/README.md`, `Future_Work.md`). Design against these traps from the first slice, not
after:

- [ ] **Live check before acceptance:** `tools/visualizer_live_check.py` with a mode-specific **test-owned synthetic
      configuration** (adapt/create a harness option for this where necessary; never use `--preset N` to load
      operator-authored presets) (the lead adds `--load game60` only after the operator's yes) (recorded music,
      invisible window, game-shaped load) for each **synthetic test configuration** that differs materially in
      population or effects. No `FLAG` lines, or each one explained in the mode's own doc with the run's `summary.json`.
      Never iterate through or load real preset files for these tests.
- [ ] **Logical tick budget:** median 2.5 ms or less live at the ~90 Hz cadence (about a quarter of the GIL). Under a
      game the live tick runs ~1.4x its offline single-thread time, and while it runs the GUI thread waits for the
      interpreter up to a 5 ms switch interval at a time.
- [ ] **No per-object Python over hundreds of objects per tick.** Populations are the core's to make and move
      (`Docs/Guardrails.md`, native core first): Python sends the record or a step log and the core integrates (EB's
      free drift had to be rebuilt that way after the fact). Vectorize only what must stay in the logical tick.
      Pure-Python per-bubble motion, collision and wake loops are what remain of EB's tick.
- [ ] **Render thread:** no Python on it in normal drawing (the native core records the frame); a change that puts a
      Python slot there is refused. What Python still costs a frame is the record it encodes on the GUI thread: count
      its fields. GPU cost is the core's per-pass timers against the design note's ceiling, at card size and 4K.
- [ ] **Payloads:** hand the renderer bytes or arrays, not long Python float tuples that each boundary converts and
      validates again (EB's ~6,000-float wake tuple was converted three times per tick).
- [ ] **Freshness is infrastructure:** the Quick sync admits the newest logical revision itself
      (`QuickVisualizerPresentationSync.admit_latest_at_sync`). Never shrink frame age with a shorter GIL switch
      interval (R-87 CHK18), thread priority, a pacer, a timer or polling.
- [ ] **Source freshness before smoothing:** `[AUDIO_LANE]` published/s should track the logical tick rate (~86–90 at
      90 Hz). A regular 11/22 ms analysis gap means ticks without new audio (R-171: the capture TripleBuffer lost
      every third callback at block 128); measure it before blaming or retuning any temporal filter.
- [ ] **Smoothing that does nothing (repeat bug, R-55):** if smoothing strengths draw identical bars, the reset edge
      (`first_frame`) is stuck. Restore its writer; never retune the filter. When retiring code, check every reader of
      the state it wrote.
- [ ] **Tools draw on Vulkan:** a tool or harness that names no backend gets the product's default, Vulkan. One that
      asks for OpenGL (`tools/preflip_pack.py`'s old rows, `tools/card_surface_capture.py`, an `--api opengl`) shows
      nothing built after 17 Dec 2026; the few that do so on purpose are listed in
      [Vulkan tool migration](Vulkan_Tool_Migration.md).
- [ ] **Measurement hygiene:** a tool that runs the saver must apply `main.py`'s preamble before importing OpenGL
      (`tools/eb_live_phases.production_startup`), or PyOpenGL's per-call error checking inflates every render timing.
      Record conditions with every result and change one variable per A/B.

## 2. One authored clock

`VisualizerLogicalRuntime` remains sole mode-general authored cadence. No QML/render-thread/per-mode replacement clock,
paint acknowledgement, catch-up queue or display-rate divisor.

- [ ] **Authored time is monotonic (AC-12, 7 Nov 2026).** Every timestamp on the visualizer path comes from
      `core.authored_clock.authored_now()` (`perf_counter`; `logical_runtime` re-exports it). This covers the tick, the
      beat engine, the onset bus, the audio capture stamp, the view motion stamps, and the renderer's logical-age reads.
      - Never use `time.time()` there: a wall-clock step (time sync, manual change) would reach the published frames.
      - Replays pin it through `deterministic_clock`.
      - Wall time remains only for log epoch stamps that tools line up across files.
      - Regression bar: `tests/test_visualizer_authored_clock.py` replays every mode with −5 s / +60 s wall jumps; the
        frames must equal the steady replay.
- [ ] **Random draws come from the mode's own generator (native core P2b 5.6).** Bubble's simulation owns a
      `random.Random` (OS-seeded in production); gates and replays seed it per controller
      (`VisualizerRuntimeController.seed_mode_generators`, `configure_offline_controller`'s `REPLAY_SEED`), never with
      `random.seed`. A process-RNG draw on the tick is unseeded in every gate and fails them
      (`tests/test_visualizer_engine_live.py`, `tests/test_bubble_own_generator.py`).

## 3. One presentation surface

Visualizer content stays inside the owning display's single retained `QQuickWindow`/scene. No separate native overlay,
`QQuickWidget`, second accelerated surface or old-presenter fallback.

## 4. Immutable/latest render boundary

Render-thread state is detached, generation/activation fenced and latest-state oriented. Do not pass live
`SpotifyVisualizerWidget`, provider, SettingsManager or mutable heavy arrays to the render thread.

## 4A. Consumer-driven configuration ownership

- [ ] For every changed setting, identify its actual consumer.
- [ ] Anything read by authored logical evolution or a mode-owned Spectrum/Oscilloscope/Bubble/DevCurve frame runtime is
      available without `SpotifyVisualizerWidget`.
- [ ] Pure renderer/style/chrome values remain presentation-owned.
- [ ] A resolved "technical" value is routed by actual consumer rather than treated as one monolithic technical bucket:
      BeatEngine/audio-worker input -> the one shared engine boundary; authored-logical input -> controller-owned
      logical state.
- [ ] Bar-count changes keep controller authority, shared-engine reconfiguration/generation and logical bar-mirror
      freshness coherent.
- [ ] Legacy overlay-only technical mirrors were not recreated without an exact retained consumer.
- [ ] No broad copy of legacy widget attributes into `VisualizerRuntimeController` was used to hide missing ownership.
- [ ] Historical canonicalization/translation steps were audited when a preset key differs from the current runtime
      field name (for example Spectrum `spectrum_render_mode` -> continuous/segmented runtime topology).
- [ ] Every key still read by BeatEngine/audio worker, authored tick/frame runtime, or retained Quick renderer has a
      current configuration route; plausible defaults/fallbacks do not count as proof.
- [ ] Engine-facing per-mode configuration removed from the old mixed applier has a narrow current controller/engine
      seam rather than silently remaining at defaults.

## 4B. Quick snapshot publication

- [ ] One GUI/Quick synchronization owner consumes the freshest logical publication.
- [ ] Runtime generation, engine generation, activation and mode identity are fenced before publication.
- [ ] Current presentation geometry/policy/fade/style is resolved into `ResolvedVisualizerPresentation`.
- [ ] A complete `VisualizerRenderSnapshot` is published into the existing bridge and reaches the retained Quick
      consumer.
- [ ] The same resolved presentation record used for snapshot composition is committed to the retained item at
      synchronization; presentation is not independently re-resolved into conflicting geometry/policy.
- [ ] A direct test call to `bridge.take_for_render()` is not treated as retained-consumer proof; the real retained
      item's synchronization (`VisualizerRenderItem`) admits the exact snapshot identity.
- [ ] Bridge binding alone is never treated as proof.
- [ ] No second timer/cadence, FIFO, catch-up, paint acknowledgement or legacy `present_tick()` call was introduced.

## 4C. Reactivity parity audit

For reactivity regressions, use the durable Bubble/Visualizer contracts and Historical Bug records before tuning. The
older known-good `5640ef37c9821545b7593803ec8ea87ebde12bbd` remains a regression-archeology reference, not current
architecture authority.

- [ ] Separate intentional idle energy/motion from real music reactivity; smooth authored idle motion at ~90 Hz is not
      proof that live source energy arrived.
- [ ] Compare source identity/readiness before changing gain. If `playing && !reactive_source_ready`, determine why
      current source identity was rejected/delayed.
- [ ] Compare raw engine state -> mode-runtime input -> resolved mode state -> snapshot -> Quick renderer input ->
      visible output.
- [ ] Preserve historical renderer-side numerical transfers when they are part of visible semantics; keep canonical
      logical state unmolested.
- [ ] Spectrum changes remain Spectrum-specific unless shared source evidence proves a common cause.
- [ ] Bubble physics/sensitivity are not tuned until source/configuration/publication parity is proven.
- [ ] Play/Pause timing distinguishes historical cold-start shaping from newly introduced
      warm/source/publication/presentation delay.
- [ ] Retired `*_growth` sizing controls stay retired.

## 5. Shell / clip

Card modes are CARD + CARD_INTERIOR: their drawing stays above card fill, below border and inside the rounded inner
path. Voxel Sphere and Extruded Spectrum are FRAMELESS + VIEWPORT_RECT (`core/settings/visualizer_mode_registry.py`).
Use the native core's clip; do not revive the failed QSGClipNode handoff or shrink authored content geometry to hide
bleed.

## 6. Geometry authority

One presentation-neutral geometry record feeds retained shell, clip, the native item, DPR and CUSTOM.

Keep distinct:

```text
baseline aspect / reference extent
uniform_visual_scale
viewport_extent
```

The 420x280 value is a reference coordinate extent, not a required visible size. Default/baseline aspect is 1.5.

## 7. Required CUSTOM resize semantics

```text
scroll wheel   -> uniform scale; extent unchanged
corner handles -> uniform scale; extent unchanged
left/right     -> viewport width; scale unchanged
top/bottom     -> viewport height; scale unchanged
```

Viewport expansion changes available world/layout and current aspect; it never stretches final pixels independently on
X/Y.

**Every registered mode must remain viewport-resize-capable through its declared policy.** CARD + CARD_INTERIOR modes
share the card geometry contract; FRAMELESS + VIEWPORT_RECT modes use the frameless viewport contract. The capability
policy is registry-wide; do not reintroduce a false Bubble gate to mask a resize/reflow bug.

For viewport changes also verify ownership precedence: ordinary committed extent remains truth outside CUSTOM, the
working CUSTOM extent overrides only while editing, Save preserves the new committed extent, and Cancel restores the
pre-edit committed extent. Inactive CUSTOM is not an implicit reset to canonical.

Expected adaptation:

- Spectrum redistributes/reflows bars;
- Oscilloscope/DevCurve adapt domains while stroke scale stays coherent;
- Bubble changes spatial bounds while circles stay circles and velocity/radius/collision semantics (the stored Bubble
  references) remain coherent.

Persist and restore uniform scale and viewport extent separately through Save/Cancel, geometry variants and layout
slots.

## 7A. Geometry kind / layout-profile changes

When a mode change may select a different CUSTOM layout profile:

- [ ] Reuse the existing `(widget_id, display_identity, geometry_variant)` persistence axis and the one
      `CustomLayoutSession`/commit/hydration owner. Do not add parallel 2D/3D maps, per-mode rect Settings or a second
      geometry service.
- [ ] Keep descriptor `geometry_kind` and `layout_profile` separate. `geometry_kind` selects mechanics; `layout_profile`
      is a compatibility-group ID for persisted stage geometry. Never infer one from the other or from renderer class
      names.
- [ ] A future mode may share a `layout_profile` only by explicit descriptor choice because its authored stage pose is
      actually compatible. Merely being `freeform_3d` never grants geometry sharing.
- [ ] If source and target share a `layout_profile`, keep the committed rectangle/viewport exactly as-is: no
      sibling-profile lookup, copy or default reset. This is the normal framed 2D ↔ framed 3D `planar` hot-swap path.
- [ ] True cross-profile changes apply the target rect/viewport only while the target is hidden during the existing
      activation transaction. Missing targets start from authored baseline; they never clone the outgoing profile.
- [ ] Edit, Arrange and direct Alt move/resize write only the active profile and preserve dormant siblings. A
      cross-profile activation does not retarget an in-flight `CustomLayoutSessionItem` halfway through a gesture.
- [ ] Turn/tilt/orbit/camera/material/response/preset fields remain mode-presentation state. Layout profiles own only
      outer placement/size/viewport intent and must neither serialize nor restore those presentation fields.
- [ ] Layout slots retain the complete variant map and restore active Visualizer mode before geometry hydration chooses
      a profile. Cross-display moves preserve inactive siblings and display-signature canonicalization.
- [ ] Legacy `default` / `freeform_3d` Visualizer geometry is one-way compatibility input. At most one explicit/current
      claimant may promote it; sibling 3D modes must not clone the ambiguous record.
- [ ] Hidden profile switching may discard one unread outgoing snapshot only after logical production is stopped. Edit
      Save may rebase one unread newest logical snapshot onto the exact committed presentation being promoted.
      Everywhere else the render bridge must continue rejecting mismatched presentation geometry and counting it.
- [ ] Repeated same-profile framed switches and true planar↔freeform / freeform↔freeform switches prove exact geometry
      preservation/restoration with no viewport/scale drift, no owner rebuild solely for geometry, no visible
      outgoing-pose frame and no new `viz_geometry_mismatches` at transaction edges.
- [ ] For `freeform_3d`, Edit distinguishes persisted stage/viewport from derivative projected scene data. Reuse
      production projection/reach authorities; do not duplicate projection math in QML or persist the derived
      envelope/cage.
- [ ] A projected 3D cage, if shown, is eight read-only projected vertices + twelve edges + orientation marker only. It
      must not participate in snap, collision, movement, resize, Fit Scene or persistence. QML only paints the published
      projection.
- [ ] Orbit alone leaves the saved CUSTOM rect unchanged. Envelope/cage publication happens only on relevant authored
      view/shape edges, never as a per-audio-frame geometry feed or automatic layout mutation.
- [ ] Alt-left orbit, Alt-right move and Alt-wheel resize work while Edit is active without weakening CUSTOM's
      product-input block. Orbit routes to the existing view resolver; move/scale route to the active
      `CustomLayoutSession`.
- [ ] Geometry Save/Cancel/undo continues to own Edit move/scale. Orbit remains mode/preset state even when the gesture
      happens while Edit is visible.


## 8. Bubble

The stored Bubble references (`Docs/Guides/Fast_Reactivity_Baselines.md`) are what binds. Geometry changes are
configuration, never another clock. Do not retune Bubble simulation to hide presentation, configuration-ownership or
resize defects. Preserve continuous positional evolution, collisions, trails, ghosts/pop/transients, protected
renderer-visible consequences and source freshness.

- [ ] `bubble_group_drift`, `bubble_collision_pop_mode`, `bubble_big_visual_smoothing` and
      `bubble_small_visual_smoothing` reach controller-owned logical state from resolved settings/presets.
- [ ] Visual smoothing is display-only (`_apply_display_radius_smoothing`: a reversal deadband, then a speed-adaptive
      low-pass); a swell is never held back (most of it drawn on its first frame). At 0 the drawn radius is the target.
- [ ] Oscilloscope's trigger must search back over more than one capture block (`TRIGGER_SEARCH`), or every frame draws
      an unrelated slice of the music (static); Trace Calm (`osc_calm`, `calm_trace`) blends shape only, never the drawn
      loudness, and opens for a louder trace. Phase (`calm_phase`) gives both axes one blend and each axis the newest
      window's own size, starts afresh when the delay changes, and at Calm 0 draws the newest window exactly.
- [ ] Extra Calm (`bubble_extra_calm`, `extruded_bubble_extra_calm`, default 0) only widens that deadband by the recent
      wobble (`display_radius_filter.wobble_step` / `calm_band`); at 0 the filter is unchanged, and Extruded Bubble
      applies it to small bubbles only. A retune keeps p90 rise and fall within one 90 Hz tick of Extra Calm 0 on
      samesea and a second take.
- [ ] Decay (`bubble_decay`, `extruded_bubble_decay`, `display_radius_filter.decay_step`) comes after the filter and
      never holds a rise back: the filter keeps running on its own output (`display_filtered`), Decay 0 draws that
      output exactly, and a retune keeps p90 rise unchanged; only falls slow down.
- [ ] Border width (`bubble_big_border_width`, `bubble_small_border_width`) and `bubble_border_scaling` are
      presentation-only; a thicker shell widens `u_border_reach_px`, which bounds both the hero reject in `bubble.frag`
      and the tile pass.
- [ ] Active music magnitude is traced before/after `reactive_source_ready`; intentional idle-energy motion is not
      mistaken for healthy live response.

## 9. Fade / readiness

One authored fade progress may derive scene/content layer values; it must not create a second fade clock. Keep
`presentation_ready` distinct from `reactive_source_ready`; paused Spectrum may reveal idle presentation without a fake
source identity.

## 9A. Product display admission / semantic input

- [ ] Exactly one visualizer owner is admitted across participating displays for the current product instance.
- [ ] Owner construction, bind, transfer, retirement, input admissions and authored placement stay in
      `VisualizerHostBinding` (`widgets/spotify_visualizer/visualizer_host_binding.py`); a new host binds through it,
      `DisplayManager` only picks the unit and never imports the owner. No second construction site.
- [ ] Authored placement and Media docking resolve only through `resolve_visualizer_authored_placement` and the
      descriptor's `docked_to`; Arrange and the saver never grow separate adjacency rules.
- [ ] Requested-monitor/fallback and committed/CUSTOM geometry semantics are preserved.
- [ ] Non-owning displays do not construct duplicate controller/source/logical runtime ownership.
- [ ] Retained visualizer double-click cycles mode before display-level next-image fallback.
- [ ] A new in-card control's MouseArea declares `consumesDoubleClick: true` and accepts `onDoubleClicked`, so a
  double-click on it never cycles the mode (`Docs/Guardrails/Visualizer_Presentation.md` §14A).

## 9B. Retirement barrier

- [ ] Visualizer publication closes before display teardown.
- [ ] Sole authored logical runtime stop/join succeeds before owner/display retirement is reported complete.
- [ ] A deliberately failed join leaves the generation unresolved and blocks terminal teardown.
- [ ] Retry/success path is idempotent and does not duplicate owners.

## 10. Playback / lifecycle

Pause/Play preserves runtime identity and warm-source semantics. Generation zero is valid. Stale snapshots are rejected.
GPU resources retire on the legal render owner.

- [ ] Visible Play/Pause edge can be decomposed Media truth -> owner -> BeatEngine -> first current source -> mode
      readiness -> logical publication -> Quick snapshot -> retained draw.
- [ ] Historical BeatEngine cold ramp is not changed to hide a new delay; warm resumes are tested separately.
- [ ] A new mode state that integrates dt from its own last-step timestamp implements `rebase_clock()`, so a
  display-power resume integrates no parked gap (`tests/test_display_power.py` lists the covered states).

## 11. Required proof for geometry changes

- every registered mode, discovered from the canonical registry, through its declared settings/preset, logical/capture
  and presentation ownership path, logical publication and complete retained Quick snapshot consumption;
- baseline + wide + tall extents;
- no anisotropic final-pixel stretch;
- separate scale/extent round-trip;
- retained item/model/render identity where required;
- CUSTOM Save/Cancel and layout-slot replay;
- cross-display/DPR projection;
- Bubble deterministic (stored L reference) + eyes-on evidence when spatial behavior changes.
