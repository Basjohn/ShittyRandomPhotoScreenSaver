# SRPSS Documentation Index

## Start here

- [Live order and temporary task checklists](Current_Plan.md) route all [task documents](Docs/Tasks/). [Primitive
  dependency map](Docs/Tasks/Design/README.md) · [M4](Docs/Tasks/Design/M4_Appearance.md) · [Theme
  Studio](Docs/Tasks/Design/Theme_Studio.md). Read only the relevant checklist. [Live plan
  policy](Docs/Guides/Documentation_Maintenance.md#live-plan-and-task-checklists) covers splitting, dispatch and
  retirement.
- **Old plan numbers:** `Current_Plan.md` holds only the run order now. A doc that still cites one of its former items
  (§1A, §4, §5, §7.1, item 8b, 8.x, R38, "Resume here") means the matching [task document](Docs/Tasks/); an item not
  found there is closed.

- **How the agents are run:** [Orchestrator
  Handbook](Docs/Guides/Orchestrator_Handbook.md): roles and roster, plan-first dispatch, the audit checklist, merging,
  and what to do after a usage cut-off or a session change (`tools/agent_handover.py`, agents' progress journals). The
  agents' side: [Agent Worktree Rules](Docs/Guardrails/Agent_Worktree_Rules.md).

- **Settings architecture:** read [the contract](Docs/Architecture/Settings_Architecture.md) before touching how
  settings are stored, read, changed or added: its rules, their owners, the test that holds each, and the recipes for a
  new setting. [Files on disk and editing-path memory](Docs/Architecture/Settings_Bucket_Persistence_Contract.md). [Live
  Settings design](Docs/Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md) distinguishes implemented routes
  from open proof. [Current route
  inventory](Docs/Future_Work/Live_Settings_L2_Readiness.md#current-route-inventory-6-dec-source-audit) maps profiles,
  Studios and nested editors to their existing owners. [Paused commit architecture
  assessment](Docs/Future_Work/Live_Settings_L2_Readiness.md#paused-commit-architecture-assessment-6-dec) separates the
  proposed pause presentation from widget replacement and records the viewport-regression evidence. [Pause, overlay
  controls and hidden work](Docs/Future_Work/Pause_Controls_and_Hidden_Work.md) (operator, 11 Dec) owns the one pause
  owner, PAUSED's resource work, the overlay control glyphs, the PAUSED indicator's look, Accessibility PAUSE with
  AUTO-PAUSE and the widget work under the fullscreen Visualizer (built; the glyphs' remainder is in
  [QoL](Docs/Tasks/QoL.md)); [Minimize's
  options](Docs/Future_Work/Minimize_Options.md) hold the parked Minimize glyph until SMP needs it. [Widget theme/card
  boundary](Docs/Future_Work/Live_Settings_L2_Readiness.md#current-fade-ownership-and-widget-theme-boundary-6-dec) maps
  retained theme inputs and their remaining fade proof. [Remaining D1 validation](Docs/Tasks/Validation.md) and [release
  gates](Docs/Tasks/Watchlist.md) cover residual proof.

- **Credential protection:** `core/windows/dpapi.py` owns Windows DPAPI and Linux Secret Service AES-GCM;
  `core/gmail/imap_credentials.py` owns IMAP worker persistence and Linux plaintext adoption/removal.
  [input compatibility](Docs/Architecture/Persisted_Input_Compatibility.md) owns legacy-token admission,
  and [Linux Plan](Linux_Plan.md) records remaining native keyring validation. The Linux credential port's open
  leftovers are boxes in [Audit](Docs/Tasks/Audit.md).

- **Names:** [Naming Reference](Docs/Reference/Naming.md) (generated, `tools/naming_reference.py --write`) maps every
  product name to its persisted id and every other spelling in code, with the grep hazards. Read it before searching for
  a mode, transition or widget by name: Neon Lake is `shockwave_grid`, Spline Curve is `devcurve`.

- **Tools and harnesses:** [Tooling](Docs/Reference/Tooling.md) lists scripts under `tools/`, `scripts/` and
  `native/core/python/`, plus historical P1 evidence, with their flags, owners and outputs; [Harness
  Index](Docs/Reference/Harness_Index.md) routes recurring acceptance commands and the core's bounded translucent proof.
  [Scoped reactivity commands](Docs/Guides/Fast_Reactivity_Baselines.md#181-select-the-work-explicitly) plan or compare
  one affected case; the same guide owns when each proof runs (1.1), durable reference compatibility across driver,
  Windows and ABI updates, and re-baselining (9.2). [Spectrum filter
  reproduction](Docs/Diagnostics/Spectrum_Filter_Reproduction.md) separates frozen-input response, native visual
  diagnostics and outstanding perceived-latency acceptance.

- **Test suite:** [Test Suite Guide](Docs/TestSuite.md) owns commands and gates
  (focused files per slice; batched runs `tests/run_chunked.py --chunks 32 --jobs 3 --log`; `--isolated` only to find a
  hang or a contaminating file, never the whole suite: it takes hours).

```text
exact current source
-> Current_Plan.md and the relevant linked checklist
-> Spec.md / Docs/Contracts.md
-> relevant Architecture / Guardrail / Guide / Reference / Future Work document
-> tests + physical evidence for the claim
```

`Current_Plan.md` owns current work admission and sequence. `Spec.md` owns durable product/architecture.
`Docs/Historical_Bugs.md` is the sole historical index; incident narratives live in `Docs/Historical_Bugs/` (older audit
snapshots elsewhere are not current authority) (the legacy `Docs/Fossils/` described outdated architecture and is
retired; source control keeps it). Ordinary chronology and retired decompositions belong in source control rather than
the live docs tree.

## Current product and regression references

- `Current_Plan.md` contains the next actionable checklist; accepted Voxel Sphere (`sphere`) / Neon Lake
  (`shockwave_grid`) DSP and R151 cache/Settings work are not implementation queues.
- `Docs/Reference/Steam_Games_You_Follow.md` and `Docs/Reference/System_Volume_OSD.md` describe the current product
  contracts. `Future_Work.md` routes deferred feature ideas, not completed products.
- `Docs/Historical_Bugs/R-88_QtQuick_Custom_Edit_Paint_Role_Churn_And_False_Test_Oracles.md` records durable Edit
  paint/role and test-oracle failures; use the live source and targeted tests for any new defect.



## Directory roles

| Location | Role |
| --- | --- |
| `Docs/Architecture/` | durable architecture and subsystem ownership |
| `Docs/Guardrails/` | binding invariants and preflight contracts |
| `Docs/Guides/` | maintained authoring/change procedures |
| `Docs/Reference/` | current lookup/reference material and harness routing |
| `Docs/Historical_Bugs/` | permanent regression/root-cause/failed-method evidence |
| `Docs/Historical_Work/` | completed plans with likely follow-ups or lasting figures: what was done, measured and rejected, and the commits; never current authority |
| `Docs/Audits/` | dated audit/decision snapshots and design packs; evidence only, never current authority (durable rules move to their owner; a routing row may cite one as the evidence behind a rule, never as the rule) |
| `Docs/Future_Work/` | deferred concept briefs and packages routed from `Future_Work.md` |

Keep the small routing authorities at `Docs/` root: project overview, current owner map, guardrail router, Historical
Bugs router and TestSuite.

GODZIP archives serve outside workflows only (`.godzip/workflow.md` and `.godzip/manifest.json` own them). They never
dictate how the lead or agents work here: the guardrails, `Docs/Guardrails/Agent_Worktree_Rules.md` and the orchestrator
handbook do.

## Current authority routing

| Need | Read |
| --- | --- |
| current work / next sequence | `Current_Plan.md` |
| GitHub Remote builds: Windows products/installers and isolated Windows/Linux native module jobs, validation and recovery | `Docs/Guides/GitHub_Remote_Build.md`; `tools/github_remote_build.py`, `.github/workflows/windows-build.yml`, `.github/workflows/native-module-linux.yml` |
| Third-party notices in every frozen product (where they land, how they are traced from the Nuitka report, what refuses a build) | `Docs/Guides/Third_Party_Notices.md`; `tools/third_party_notices.py`, `resources/licenses/` |
| DLSS and FSR (the Render Method): current versions, placement, proof, the frozen runtimes and the Linux FSR build from AMD's source | `Docs/Guides/Upscalers_DLSS_FSR.md`; `tools/upscaler_facts.py`; `core/settings/scene3d_quality_features.py` |
| Moving tools and the in-process suite onto the Vulkan hidden host (recipe, rules, done means) | `Docs/Guides/Vulkan_Tool_Migration.md` |
| Linux: run/install/build/test, profile install identities/migration, shared-payload DEB/AppImage assembly and Debian WSL2 how-to / live native port, package checklist and gaps / Windows continuity and isolation rules | `Docs/Guides/Linux_Guide.md` (install §2, build §7, private media services §8, package staging and format verification, WSL §10) / `Linux_Plan.md` §2 / `Docs/Guardrails/Linux_Compatibility.md`; global sequence: none (Linux is no global gate); `core/platform_paths.py`; source/environment findings: `Docs/Future_Work/Linux_Native_Core_Investigation.md` |
| R151 Steam cache publication and Settings UTC: focused Windows gate accepted, full rerun not requested | `Docs/Historical_Bugs/R-151_Steam_Cache_Windows_Publication_Race_And_Python314_Timestamps.md` |
| R149 Python 3.14 full-test failures (its diary is retired; the lasting mechanisms are R-150 and R-151) | [Python 3.14 cutover](Docs/Guides/Python314_Cutover.md), [Historical Bugs](Docs/Historical_Bugs.md) |
| R134–R145 dual-display collapse, reboot-dependent recovery and pre/post performance/cache/handles investigation | `Docs/Historical_Bugs/R-134_to_R-145_Dual_Display_Reboot_Recovery.md` |
| Python 3.14 toolchain and the frozen-product workers (builds run through the GitHub workflows) | `Docs/Guides/Python314_Cutover.md`; `Docs/Guides/GitHub_Remote_Build.md` |
| durable product / architecture | `Spec.md` |
| fast current owner map | `Docs/Contracts.md` |
| architecture checklist (SSOT, dormancy, lifecycle, 2D/3D consistency, performance; SMP / full-display prerequisites AC-01..03) | `Docs/Reference/Architecture_Checklist.md` (live) |
| project overview | `Docs/00_PROJECT_OVERVIEW.md` |
| what our products are, how one is told from another, and what each does | `Docs/Contracts.md` → Products; `core/product.py`; `tests/test_product.py` |
| what a run makes once and ends once, and in which order (threads, settings bridge, services, display power, tray, telemetry) | `Docs/Architecture/Application_Kernel.md`; `tests/test_application_life_order.py` |
| runtime presentation architecture | `Docs/Architecture/Compositor_Architecture.md` |
| card surface materials (Acrylic, Glass, Frosted, Mica, Smoked; shared per-display backdrop) | `Docs/Architecture/Card_Surface_Materials.md` |
| Qt/OpenGL production floor | `Spec.md` → Accepted runtime presentation; `rendering/quick/bootstrap.py` |
| Settings theme / Acrylic / Glass / palette previews / favourites / shipping a theme (`tools/ship_theme.py`) | `Docs/Architecture/Settings_Theme_Architecture.md` |
| Fixed UI colours, alpha, tints and independent surfaces (static source evidence for unification) | [Theme colour inventory](Docs/Audits/Theme_Hardcoded_Colour_Inventory_2026-12-05.md) |
| Settings native outer-corner bleed/clipping evidence and four-case desktop gate | `Docs/Architecture/Settings_Theme_Architecture.md` → native Settings corner acceptance; `tools/settings_native_corners.py` |
| light-theme font/shadow ownership, native comparisons and accepted rendering cost | `Docs/Contracts.md` → Shadow authority |
| Settings hierarchy connector rails and semantic annotations | `ui/widgets/bucket_tree.py`; `Docs/Architecture/Settings_Theme_Architecture.md` → bucket children |
| runtime Widget Theme / style override ownership | `Docs/Guides/Custom_Style_Implementation.md` |
| what a theme may hold (every role that is not a colour, its default and parent), whole-document loading, the two flat projections, the one catalogue and choice, the conversion of older themes, themes in a snapshot | `ui/appearance_roles.py`; `ui/appearance_theme.py`; `ui/appearance_projection.py`; `ui/appearance_active.py`; `ui/appearance_catalog.py`; `ui/appearance_selection.py`; `ui/appearance_user_files.py`; `ui/appearance_conversion.py`; `ui/appearance_older_files.py`; `core/settings/older_theme_input_compat.py`; `ui/appearance_transport.py`; [design](Docs/Tasks/Design/M4_Appearance.md#the-design) |
| Settings/Widget Opacity Adjust, combined surface density and cached semantic ink | `core/settings/surface_opacity.py`; `ui/settings_surface_composition.py`; `Docs/Architecture/Settings_Theme_Architecture.md` |
| what the Visualizer's owner may ask of the place it is shown in, and the order of beginning, frame, move and end | `widgets/spotify_visualizer/visualizer_host.py`; [design](Docs/Audits/Code_Audit_Python_2026-12-24.md#the-visualizer-host-as-written-before-building-24-dec) |
| ordered visualizer controls, synchronous admission and transferred wake-handle ownership | `core/process/control_messages.py`; `Docs/Contracts.md` → Process path |
| engine worker wake pipe per platform (a handle on Windows, a name on POSIX), cadence liveness, worker-versus-in-process drawn parity | `core/visualizer_engine/wake_channel.py`; `core/visualizer_engine/engine_worker.py` → `watch_cadence_liveness`; `tools/visualizer_replay/owner_render_parity.py` |
| safety / guardrail router | `Docs/Guardrails.md` |
| performance admission / reopen rules; Vulkan upscaling eligibility | `Docs/Guardrails/Performance_Optimization_Contract.md` |
| wallpaper cache, speculative source batches and image-worker ownership | `Docs/Contracts.md` → Wallpaper image cache and prefetch |
| Just Make It Work pool selection, the order of online sources, provider admission and legacy feed migration | `Docs/Reference/Wallpaper_Pool_Selection.md`; `sources/rss/pools.py`; `ui/tabs/online_source_rows.py` |
| Sources' pool/feed rows and their stored validity marks | `Docs/Reference/Feeds.md` § Wallpaper feeds; `sources/rss/source_health.py`; `ui/tabs/online_source_rows.py` |
| Visualizer preset directory authority, repair/import/export and explicit replacement | `Docs/Reference/Visualizer_Preset_Repair.md`; `core/visualizer_preset_tree.py` |
| accepted Screensaver and Dashboard Ban Image and matching-run frozen-build evidence | `Docs/Guides/Python314_Cutover.md` |
| persisted Ban Image identity, zero-ban cost and explicit Clear | `Spec.md` → Persistent Ban Image admission; `Docs/Contracts.md` → Actions / images |
| image filters, Lanczos cost, quality migration and measurements | `Docs/Reference/Image_Quality.md` |
| Build Runner cancellation and supported products | `Spec.md` → Build control and products |
| build execution owners / canonical Python 3.14 workers | `Spec.md` → Build control and products; `Docs/Guides/Python314_Cutover.md`; `Docs/Guides/GitHub_Remote_Build.md` |
| immutable Qt resources, editable assets and automatic regeneration | `Spec.md` → Settings themes / native backdrop; `Docs/Guides/10_WIDGET_GUIDELINES.md` → asset ownership |
| rules every dispatched agent follows (worktree environment, tests, forbidden actions, report shape) | `Docs/Guardrails/Agent_Worktree_Rules.md` |
| native core P3 contracts and proofs (D1–D17): transport, ownership, Parity+, async jobs, rollout, generic programs, targets, meshes/buffers, compute and post stages; scoped progress estimate | `Docs/Future_Work/Native_Core_P3_Decisions.md` |
| native Bubble replay, fade and component diagnostics / optimization evidence limits | `Docs/Guides/Native_Bubble_Diagnostics.md`; `Docs/Guides/Native_Parity_And_Timing_Proof.md` |
| native Bubble owner parity: reproduced residual, component controls, statistics and eliminated explanations | `Docs/Future_Work/Native_Bubble_Parity_Investigation.md` |
| native core history (not instructions): the P1 spike, the P3 decisions' evidence and rejected alternatives, the Vulkan audit's figures | `Docs/Historical_Work/Native_Core_P1_Spike.md`, `Native_Core_P3_Decisions_History.md`, `Native_Core_Vulkan_Audit.md` |
| the native core module `_srpss_native_core` (what it holds, its ABI (`EXPECTED_ABI` in `rendering/native/loader.py`), mesh shaders where the device has them, device-loss recovery and its rounds in `native/core/python/device_loss_check.py`, its proofs, how the lead builds it) | `native/core/README.md`; `rendering/native/` (the one Python importer, plus each ported mode's program, shader and value modules); `Docs/Tasks/NativeCore.md` |
| shaders that prepare themselves ahead: the app's list of pipelines and the user's, what a driver has ready, who takes the core's notes and when, the labels, the index from a shader to its pack, who compiles while Settings is open and who may judge what is ready, the process that compiles ahead (`--prepare-shaders`) and how it is told to end | `Docs/Tasks/Design/Shader_Preparation.md`; `core/shader_preparation/`; `rendering/native/prepare_shaders.py`; `rendering/quick/shader_notes.py`; `rendering/quick/shaders_ahead.py` (who compiles); `ui/settings_preparation.py` and `ui/widgets/shader_strip.py` (what Settings says of it), `core/settings/prepare_ahead.py` (the one setting), `core/power_source.py` (the battery); `rendering/quick/qml/VisualizerPreparingNotice.qml` (what a Visualizer's card says); `tools/shader_recipes.py` (makes the app's list, says when it is stale), `tools/shader_preparation_proof.py`; `tests/test_shader_lists.py`, `tests/test_shader_preparer.py`, `tests/test_shaders_ahead.py`, `tests/test_settings_preparation.py`, `tests/test_visualizer_preparing_notice.py`, `tests/test_shader_recipes.py` |
| the Visualizer's native route (every mode draws through it: per-mode settings, program variants, resources, held history and overflow), and its offscreen capture (`NativeFrameCapture`) | `rendering/quick/visualizer/native_route.py`; `rendering/quick/visualizer/native_capture.py`; `Docs/Guides/Native_Port_Playbook.md` |
| per-mode native record schemas and shader packs (Extruded Bubble, Extruded Spectrum, Neon Lake, Sphere, Concrete Rain; bake or check the packs) | `core/visualizer_engine/*_native_schema.py`; `tools/eb_native_shaders.py`, `tools/es_native_shaders.py`, `tools/neon_native_shaders.py`, `tools/sphere_native_shaders.py`, `tools/concrete_rain_native_shaders.py`; `Docs/Reference/Tooling.md` |
| graphics backend: the start-up fallback (Vulkan start fails, OpenGL next start, never mid-run), the Settings → Display → Graphics Backend row on `display.render_backend_mode` | `rendering/quick/bootstrap.py`; `core/settings/render_backend.py`; `ui/tabs/display_tab.py`; `Spec.md` → Accepted runtime presentation; `Docs/Tasks/NativeModes.md` |
| presentation/cadence renderer preflight | `Docs/Guardrails/Presentation_Change_Preflight.md` |
| Visualizer presentation invariants | `Docs/Guardrails/Visualizer_Presentation.md` |
| Fullscreen controls, return placement, metadata fitting and overlay editing | `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` M3c and §G; `core/settings/fullscreen_overlays.py`; Sphere/Extruded Spectrum composition: `Docs/Contracts.md`, Visualizer geometry |
| Bubble drawn-radius release and remaining judder evidence | `Docs/Tasks/Bubble.md`; `Docs/Historical_Bugs/R-105_Bubble_Remaining_Small_Radius_Judder.md`; `Docs/Reference/Harness_Index.md` |
| ordinary widget authoring | `Docs/Guides/10_WIDGET_GUIDELINES.md` |
| Reddit providers, Arctic Shift default, shared Settings and independent member / feed guided setup | `Docs/Reference/Reddit.md`; `Docs/Reference/Guided_Setup.md`; `core/reddit_post_provider.py` |
| ordinary CUSTOM geometry, Gmail/Reddit column endpoints/reorder, Edit-only keyboard controls and reset | `Docs/Guides/Custom_Child_Geometry.md` and `Docs/Guides/Custom_Child_Placement_And_Headers.md` |
| R154 display-owner retirement callback; historical diagnostic preset collision, superseded by R155 unified runtime root | `Docs/Historical_Bugs/R-154_Quick_Display_Terminal_Callback_And_Sphere_Slot_Collision.md` |
| R156 missing Diagnostic frame-trace evidence; native Windows CLI admission and writer-failure receipts | `Docs/Guides/Qt_QML_Observability.md` |
| R155 cross-display Media shortcuts and compiled Diagnostic shared preset authority | `Docs/Guardrails/Visualizer_Presentation.md`; `Spec.md` → Media transport / Visualizer preset catalogue |
| current-screen Settings rows, physical saver/widget selection, absent-display lifecycle, monitor power/wake and saved CUSTOM replay | `Spec.md` → Visualizer display routing; `Docs/Contracts.md` → Saver display selection / Geometry / CUSTOM; `Docs/Architecture/Persisted_Input_Compatibility.md`; `Docs/Tasks/Display.md` |
| current source/Qt/physical proof for CUSTOM changes | `Docs/TestSuite.md` → Shared paint/Edit parity acceptance; `Current_Plan.md` for newly opened gates |
| Visualizer planar/freeform CUSTOM geometry split and hot-swap contract | `Docs/Contracts.md`; `Spec.md` → Visualizer geometry; `Docs/Guides/Visualizer_Change_Checklist.md` §7A |
| Visualizer content Rotate (every mode except Sphere), per-mode CUSTOM persistence and Scene3D output mapping | `Docs/Reference/Visualizer_Reference.md` → Scene3D content orientation; `Docs/Reference/Scene3D_Resources.md`; `widgets/spotify_visualizer/presentation_orientation.py` |
| Visualizer change preflight | `Docs/Guides/Visualizer_Change_Checklist.md` |
| Visualizer reactivity authoring | `Docs/Guides/Visualizer_Reactivity_Authoring.md` |
| Whether any mode's light flickers (epilepsy limits, WCAG 2.3.1 and ITU-R BT.1702-3), measured in drawn pixels on the recordings | `tools/visualizer_replay/light_flicker.py`; `tests/test_light_flicker.py` |
| How well any mode's drives follow the voice, on the recordings through production DSP (scores against each song's own PCM vocal band, spreads and pinning) | `tools/visualizer_replay/vocal_tracking.py`; `Docs/Guides/Visualizer_Reactivity_Authoring.md` §2C |
| Fast reactivity hashes, protected recording corpus, warm windows, native timing identity/coverage and proof budgets | `Docs/Guides/Fast_Reactivity_Baselines.md`; each mode's store compare runs once its boxes in `Docs/Tasks/NativeModes.md` pass |
| Whether a mode still draws the picture it drew: the small stored proofs, one key per feature (`tools/visualizer_replay/pixel_keys.py`, all modes in a minute and a half), what to do when a look changes on purpose, and when two trees are compared instead | [Fast_Reactivity_Baselines.md section 9](Docs/Guides/Fast_Reactivity_Baselines.md#9-pixels-a-few-keyed-sums-and-before-against-after) |
| Spectrum display-filter boundary reproduction and measured viewport limits | `Docs/Diagnostics/Spectrum_Filter_Reproduction.md`; `tools/visualizer_replay/spectrum_filter_diagnostic.py`; no fix is open in the task documents |
| Visualizer visual tuning: offscreen preview, side-by-side sheets, measurement, pixel-identity proof | `Docs/Guides/Visualizer_Visual_Tuning.md` |
| Shared lab context/target, production-host input experiments, bounded capture and retirement | `Docs/Guides/Visualizer_Labs.md`; `tools/labs/render_target.py` |
| Shared ribbon history/width frames, oriented GPU prototype and open admission gates | `Docs/Reference/Ribbon_Path.md`; `core/ribbon_geometry.py` |
| Shared planar reflection ownership, mirrored camera and rough receiver filtering | `Docs/Reference/Scene3D_Resources.md` → Planar reflections; `tools/gl_reference/reflection.py` |
| Settings: what is out of line, which rows belong side by side, wasted space, and how much shorter each page gets (23 Dec list) | [Settings_Alignment.md](Docs/Tasks/Settings_Alignment.md) |
| The 21 Dec waste audit of the Vulkan path and the native core: work that never reaches the picture, per pass, and what a new primitive must know to stay cheap | [Vulkan_Waste_Audit.md](Docs/Tasks/Vulkan_Waste_Audit.md); tool `tools/visualizer_replay/native_pass_waste.py` |
| Waveform native performance (closed): accepted savings, cost per part, disproved causes | `Docs/Historical_Work/Waveform_Performance_Investigation.md`; latest figures in `Docs/Tasks/Performance.md` 8.W |
| Waveform Ribbon lab, current visual gaps (§0B), preferred checkpoint, mock custody and generated floor maps | `Docs/Reference/Waveform_Ribbon_Lab_Plan.md`; `tools/labs/waveform_ribbon_targets.py`; `Docs/Future_Work/Waveform_Ribbon.md` |
| Waveform Ribbon rejected mist image, failure analysis and full-scene night-fog replacement proposals | `Docs/Reference/Waveform_Ribbon_Mist_Failure_and_Replacement.md` |
| Waveform Ribbon's 3 Nov visual authority: reference priority, accepted direction and negative examples | `Docs/Reference/Waveform_Ribbon_Visual_Authority_20261103.md` |
| Waveform Ribbon latest Preset 3/four-ribbon, paired peak range and unified mist/floor targets | `Docs/Reference/Waveform_Ribbon_Lab_Plan.md` section 1.1; `references/Preset3Goal1.png`; `references/Preset3ReactivityGoalExample.png`; `references/Mist Goal.png` |
| Waveform unified atmosphere and infinite floor coverage contracts | `Docs/Reference/Waveform_Ribbon_Migration_Plan.md` Mist / Floor / Camera; `rendering/gl_programs/waveform_atmosphere.py` |
| Waveform four-ribbon Teal/Ember candidate, long-lens primary view and gentle reactivatable strand EoL | `Docs/Reference/Waveform_Ribbon_Migration_Plan.md`; `presets/visualizer_modes/waveform_ribbon/preset_3_teal_and_ember.json`; `core/ribbon_strand_cohorts.py` |
| Waveform operator-selected recovery image, brightness constraints and reproducible material settings | `Docs/Reference/Waveform_Ribbon_Migration_Plan.md` §6; `Docs/Reference/Images/Waveform_Ribbon_Material_Baseline_20261103.png`; companion `.capture.json` |
| Waveform Ribbon recorded-audio motion bake-off and full Visualizer controls/migration | `Docs/Reference/Waveform_Ribbon_Lab_Plan.md` §5.1; `tools/labs/waveform_ribbon_music_bakeoff.py`; `Docs/Reference/Waveform_Ribbon_Migration_Plan.md` |
| The operator's visual improvements of 22 Dec 2026 (Sphere's flicker, tracer and fragments, the Pause glyph, Extruded Spectrum's cast shadow, Shadow Theatre, Rain Slick, Smoke Signals, Crescent Gap) | `Docs/Tasks/VisualImprovements.md` |
| Shared retained Waveform scene, neutral appearance inputs and shaders | `rendering/quick/scene3d/waveform_plan.py`; `core/waveform_ribbon_scene.py`; `core/ribbon_style.py`; `rendering/gl_programs/waveform_ribbon.py` |
| Waveform reaction model: travelling energy pulse, Reaction Modes, flow rule, fixed response (Adaptive Response opt-in), Kick Accent, whole-ribbon floor lift (floor first), no-twitch rules, Auto-Zoom (Follow Loudness, Follow Pulse) | `Docs/Reference/Waveform_Ribbon_Migration_Plan.md` → Current reaction model; `core/waveform_ribbon_dynamics.py`; `Docs/TestSuite.md` → Waveform reaction gates |
| Theme Studio: opening from the Themes page, its preview process and the stage; the draft; save, export, import | `Docs/Architecture/Settings_Theme_Architecture.md` (Theme Studio); `Docs/Tasks/Design/Theme_Studio.md`; `ui/studio/appearance/`; `ui/studio/editor_controller.py` |
| Visualizer Studio: adapter contract, the one spec-to-Studio translator (`spec_properties`), framings, preview Rotate, Save / Save Camera, canonical preset writes and restore guarantee; the preview and window drawn through the native route on OpenGL and Vulkan (the Studio does not open where the core refuses a window) | `Docs/Reference/Visualizer_Studio.md`; `ui/studio/registry.py`; `ui/studio/adapter.py`; `ui/studio/schema.py`; `ui/studio/pages.py`; `ui/studio/native_viewport.py` |
| Waveform production mode, canonical controls/editors, event sparks and recorded PCM capture | `core/waveform_ribbon_dynamics.py`; `core/ribbon_bursts.py`; `core/ribbon_strand_cohorts.py`; `widgets/spotify_visualizer/waveform_ribbon_parameters.py`; `ui/widgets/waveform_ribbon_editors.py`; `tools/waveform_studio_capture.py` |
| Waveform's Bead: its motion, its glass and glow, and the breathing it shares with Extruded Bubble's large bubbles | `core/waveform_ribbon_beads.py`; `rendering/gl_programs/waveform_beads.py`; `widgets/spotify_visualizer/large_body_breathing.py`; [its contract](Docs/Reference/Waveform_Ribbon_Migration_Plan.md#bead) |
| Visualizer current reference | `Docs/Reference/Visualizer_Reference.md` |
| Visualizer engine worker: the default on every platform (Linux runtime proof: `Linux_Plan.md` §2 C / Phase 4), explicit process choices, frame capacity/ABI, child diagnostic log and final STOP reports | `Docs/Future_Work/Native_Core_P2_Engine_Design.md`; `Docs/Tasks/NativeCore.md` |
| Visualizer Previous/Next preset glyphs and default selection | `Docs/Reference/Visualizer_Reference.md` → Preset navigation glyphs |
| The one preset switch (Settings' slider, the saver's preset step, the context menu's Select Preset) | `core/settings/visualizer_presets.py::select_visualizer_preset`; `core/settings/visualizer_runtime_preset_cycle.py`; `rendering/quick/context_menu.py::QuickPresetMenuRows`; `Docs/Reference/Visualizer_Reference.md` → 14A |
| Visualizer hover display transfer, native glyph admission and existing CUSTOM transaction | `Docs/Reference/Visualizer_Reference.md` → Preset navigation glyphs |
| Visualizer Settings declarations, consumer/authoring boundaries, validation, availability and bespoke editors | `core/settings/visualizer_mode_settings.py`; `Docs/Reference/Visualizer_Reference.md` → Settings declarations; `Docs/Guides/Visualizer_Change_Checklist.md` |
| Expanded Visualizer (full display) implementation plan: phase ladder, gates, 4K budgets, backend triggers | `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` (live; prerequisites in `Docs/Reference/Architecture_Checklist.md`) |
| ShittyMusicPlayer (audio core in work, rest after the other steps; behind its gate) | [Decisions, order and chapters](Docs/Future_Work/ShittyMusicPlayer/02_ShittyMusicPlayer_Implementation_Plan.md) · [Current owners and M0](Docs/Future_Work/ShittyMusicPlayer/Reentry.md) · [Library sorting lessons and tools: names, duplicates, artwork](Docs/Future_Work/ShittyMusicPlayer/Library_Sorting/Library_Sorting_Lessons.md) |
| SMP plan checked against the code (22 Dec 2026): findings, proposals, recommended build order, mode switching, one owner per cost, the operator's questions; its questions were answered on 23 Dec in plan 02 | [Audit](Docs/Audits/SMP_Plan_Audit_2026-12-22.md) (evidence and proposals; the plan is the authority) |
| Sweep of the living documents (22 Dec 2026): what was stale or contradictory, what was corrected, the decisions it leaves, tool and comment drift | [Sweep](Docs/Audits/Docs_Sweep_2026-12-22.md) (evidence; each corrected rule lives in its own document) |
| Full code audit, the Python side (24 Dec 2026, plan step 14b): what the player needs of the app first, duplicates and layers, dead code with the old OpenGL stage file by file, tests that cost or prove nothing | [Audit](Docs/Audits/Code_Audit_Python_2026-12-24.md) (evidence and proposals; the lead decides what is built) |
| Full code audit, the native drawing core (24 Dec 2026, plan step 14b): resizing with DLSS on, the shader packs, a transition's start, what the player needs of the core, a count of what a frame does, what can go | [Audit](Docs/Audits/Code_Audit_Native_Core_2026-12-24.md) (evidence, with the lead's order of building); the core's next build: [one change, one ABI step](Docs/Tasks/NativeCoreOneBuild.md) |
| Full code audit, the player's own audio core (24 Dec 2026, plan step 14b): what one damaged place may do to loudness, time and memory, what waits behind what, what the music's process needs of the core, tests that are missing | [Audit](Docs/Audits/Code_Audit_Audio_Core_2026-12-24.md) (evidence, with what is built) |
| SMP audio and appearance | [Native media core (MC), PCM, output and analysis](Docs/Future_Work/ShittyMusicPlayer/03_PCM_Source_and_Native_Core_Seams_2026-11-09.md) · [The audio core's design: process, decoders, formats, clocks, ring, threads, devices, failures](Docs/Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md) (`native/audio`, `smp/audio`, gate `core/smp.py`; [its GitHub build](Docs/Guides/GitHub_Remote_Build.md#the-players-audio-core)) · [Optional skins and M10](Docs/Future_Work/ShittyMusicPlayer/05_Theme_Skin_Studio.md) |
| ShittyMusicPlayer full-player mock (operator, 11 Nov 2026): the layout, every annotation as a requirement, where each lands in plan 02, the lead's UX proposals, material direction | [Full-player brief](Docs/Future_Work/ShittyMusicPlayer/04_Full_Player_Mock_2026-11-11.md) (the images are in `references/`, ignored by git) |
| Neon Lake (`shockwave_grid`) framing, terrain authoring, editable experiments, Custom selection migration and renderer | `Docs/Reference/Neon_Lake_Basin.md`; `Docs/Reference/Naming.md` (its `shockwave_grid_*`, `shockwave_*` and `neon_*` owners); concrete recurrences only enter `Docs/Tasks/Lake.md` |
| Spline Curve (`devcurve`; classes are named `DevCurve*`): solver, frame runtime, renderer, Studio and Settings | `Docs/Reference/Visualizer_Reference.md`; `widgets/spotify_visualizer/devcurve_runtime.py`, `widgets/spotify_visualizer/devcurve_frame_runtime.py`, `ui/studio/devcurve_adapter.py`; owner map in `Docs/Reference/Naming.md` |
| Waveform Ribbon's cloth, folds, key light, full orbit and reflected cloth: controls and owners | `Docs/Reference/Visualizer_Reference.md` → 16D; `Docs/Tasks/Design/N4_h_Shadows.md` |
| Concrete Rain (`concrete_rain`): kept street, record, camera, Studio; what it must be and the order of its work | `Docs/Reference/Visualizer_Reference.md` → 16F; `Docs/Tasks/Design/Concrete_Rain.md`; wiring, lab, traps and open points: `Docs/Tasks/Design/Concrete_Rain_Handover.md` |
| Oscilloscope (`oscilloscope`; keys `osc_` and `oscilloscope_`): captured-PCM line, reaction, Studio and Settings | `Docs/Reference/Visualizer_Reference.md`; `widgets/spotify_visualizer/oscilloscope_frame_runtime.py`, `ui/studio/oscilloscope_adapter.py`; owner map in `Docs/Reference/Naming.md` |
| transitions and material surfaces (accepted work; new graphics decomposition) | `Docs/Reference/Transitions.md`; `Docs/Guides/Transition_Change_Checklist.md` |
| Accepted original Bubble Settings/replay and musical response reference | `Docs/Reference/Visualizer_Reference.md` → Settings declarations; `Docs/Reference/Harness_Index.md`; `Spec.md` |
| Original Bubble two-node gradient, named recipe compatibility and gesture undo | `Docs/Reference/Bubble_Gradient.md`; `core/gradient_geometry.py`; `ui/widgets/visual_controls.py` |
| EB shader programs: the assembler and where each GLSL body lives | `rendering/gl_programs/extruded_bubble_program.py` (assembler, final texts); bodies in `extruded_bubble_water_glsl.py` (scene block, backdrop, shafts), `extruded_bubble_shade_glsl.py` (lens, glass shading), `extruded_bubble_glass_glsl.py` (shells, clusters), `extruded_bubble_populations_glsl.py` (inlet, wake, drift, beads, specks, trails) |
| EB Abyssal Lanterns: chains of lights, what the music does to them, their light on glass, rock and kelp | `Docs/Reference/Visualizer_Reference.md` → 16E; `Docs/Tasks/Design/N4_m_Lights.md`; `core/abyssal_lanterns.py`, `rendering/gl_programs/extruded_bubble_lanterns.py` |
| EB ice: rime on the glass (sheet, chunks and dust to come), what the music does to it | `Docs/Tasks/Design/N6_8_Frost.md`; `core/extruded_ice.py`, `rendering/gl_programs/extruded_bubble_frost.py` |
| EB Kelp Habitat: rock, rooted kelp, current, the sunlit shelf (Ground), controls and who does what | `Docs/Reference/Extruded_Bubble/Kelp_Habitat.md`; `rendering/gl_programs/extruded_bubble_habitat.py`, `rendering/gl_programs/extruded_bubble_shelf.py` |
| EB accepted baseline, targets and historical recovery | `Docs/Reference/Extruded_Bubble/README.md`; `Current_Plan.md` Accepted baseline |
| Hover-glyph first-click recovery and themed tooltip feasibility (R40, unaccepted) | `Docs/Reference/R40_Glyph_Lock_And_Tooltip_Feasibility.md` |
| EB screenshot geometry, range transport and glyph presentation audit (R41) | `Docs/Reference/R41_EB_Geometry_Motion_Glyph_Audit.md` |
| Dated record: the operator's 23 Oct EB, Neon Lake and Settings reconciliation (`[~]` items, not live work) | `Docs/Reference/2026-10-23_Operator_EB_Neon_Settings_Reconciliation.md` |
| EB drift/stream, framed viewport, Perspective camera, pause/resume and rays | `Docs/Reference/Extruded_Bubble/Motion_Reactivity_Viewport_Plan.md` (accepted reference; reopen only on a concrete defect) |
| EB R42 surface retirement, birth clustering and Bounce next repair; glyph native test audit | retired EB-R42 history; `Docs/Reference/R42_EB_Surface_Birth_Glyph_Test_Audit.md` |
| EB architectural work order and visual acceptance falsifiers | retired recovery sequence (see `git show 9f1f1434:Current_Plan.md`); [`Docs/Reference/Extruded_Bubble/Acceptance_Runbook.md`](Docs/Reference/Extruded_Bubble/Acceptance_Runbook.md) |
| EB viewport-sized near-shell blur/fade, off-axis continuity and native diagnostic evidence | historical G11 evidence; `rendering/gl_programs/extruded_bubble_shade_glsl.py` → `EB_LENS_GLSL`; `Docs/TestSuite.md` → Extruded Bubble recovery gates |
| EB lighting physical authority, independent Lighting Coverage BEAM/SCENE, Beam Width and persistent SCENE emission clustering | [`Docs/Reference/Extruded_Bubble/Lighting_Authority_Repair.md`](Docs/Reference/Extruded_Bubble/Lighting_Authority_Repair.md); historical recovery evidence, not a live queue |
| EB **22 Oct additional source-level reproductions**, per-mode exit leakage, emission-mode transitions, slider-endpoint coupling, GPU visibility and disabled-ray cost hypothesis | [`Docs/Reference/Extruded_Bubble/Additional_Source_Audit_2026-10-22.md`](Docs/Reference/Extruded_Bubble/Additional_Source_Audit_2026-10-22.md); historical source findings, not a current task queue |
| Extruded Bubble recorded-audio forensics, paired 2D response, count/emission candidates and fixed-world geometry | `Docs/Reference/Extruded_Bubble/Investigation.md` §6–18; `Docs/Reference/Harness_Index.md` → Extruded Bubble forensic tools |
| EB idle visibility versus 2D, saved-pose rejection, class-rest transfer and native layer evidence | `Docs/Reference/Extruded_Bubble/Investigation.md` §41/§49/§52/§57; historical recovery evidence |
| EB BEAM restoration candidate, SCENE-only experiments and remaining parity/attenuation gaps | `Docs/Reference/Extruded_Bubble/Lighting_Authority_Repair.md`; `Docs/Reference/Extruded_Bubble/Investigation.md` §63; historical candidate, not current scope |
| EB finite-world camera bounds shared by flight, saved poses and all special 3D controls | `core/settings/extruded_bubble_camera.py`; `Docs/Reference/Extruded_Bubble/Investigation.md` §51; historical G03/G07 evidence |
| Reusable framed 3D internal camera, held-left orbit and per-mode view-pose contract | `Docs/Reference/Visualizer_Reference.md` → Live view pose; `Docs/Reference/Scene3D_Resources.md` → Shared framed-camera |
| Framed 3D control hints, hover visit, global glyph/hint preferences and RCC artwork | `Docs/Reference/Visualizer_Reference.md` → framed hints; `ui/assets/widgets/visualizer/control_hint.png` |
| Framed preset starting views, Save Preset As and camera validation | `Docs/Reference/Visualizer_Reference.md` → Framed preset starting views; `core/settings/visualizer_view_orbit.py` |
| Preset Repair control coverage, migrations, atomic replacement and safe Undo | `Docs/Reference/Visualizer_Preset_Repair.md`; `tools/visualizer_preset_repair.py` |
| Shared G1 attachments, G3A transparent layering, G2 shadow-map and selective G3B optics proof | `Docs/Reference/Scene3D_Resources.md`; `Docs/Reference/Primitives.md`; `Docs/Tasks/Design/README.md` (N4, N6); `Docs/Tasks/NativeCore.md` (N3) |
| Usu character authoring source and static review renders | local checkout `assets/usu/README.md` (excluded from normal Godzip) |
| shared 3D resource ownership, DSA, immutable storage and state restoration | `Docs/Reference/Scene3D_Resources.md` |
| rendering primitives and shared services catalogue (existing, native-core services, planned N6; consumers, harnesses, potential class, portability, native status per entry) | `Docs/Reference/Primitives.md`; `Docs/Tasks/Design/README.md` (step 10) |
| native port playbook (the port checklist, the standard proof, and per primitive its native contract, audit-found traps and proof; port briefs cite its sections) | `Docs/Guides/Native_Port_Playbook.md`; catalogue `Docs/Reference/Primitives.md` |
| runtime audit 2026-09-22 outcomes and rejected ideas (closed) | `Docs/Guardrails/Performance_Optimization_Contract.md` |
| FEEDS architecture, terminal failure/queued settlement, bundle admission and open physical acceptance | `Docs/Reference/Feeds.md`; `Docs/TestSuite.md` → FEEDS |
| settings: storage, slices, frozen values, migrations, cost contracts, adding or retiring a key | `Docs/Architecture/Settings_Architecture.md`; how it was built, measured and what was rejected: `Docs/Historical_Work/Settings_Architecture_For_Growth.md` |
| defaults | `Docs/Guides/Defaults_Guide.md` |
| The saver's right-click menu: its rows and order, what each is composed from, Settings → Layout → Context Menu and its preview | `core/settings/context_menu_rows.py`; `rendering/quick/context_menu.py`; `rendering/quick/context_menu_facts.py`; `ui/onboarding/context_menu_section.py`; `ui/widgets/context_menu_preview.py`; Spec, "What the right-click menu holds" |
| Guided Setup / Quick Start / Settings Layout tab (Arrange, Layout Slots, Reset Widget Layouts) | `Docs/Reference/Guided_Setup.md` (open physical acceptance at its end) |
| logging / bounded Dashboard CLI capture / Qt-QML observability | `Docs/Guides/Logging_Guide.md` + `Docs/Guides/Qt_QML_Observability.md` |
| documentation maintenance | `Docs/Guides/Documentation_Maintenance.md` |
| test inventory / acceptance authority | `Docs/TestSuite.md` |
| durable test authoring / mutable-authority hygiene | `Docs/Guides/Test_Durability.md` |
| harness commands | `Docs/Reference/Harness_Index.md` |
| release/README animated media (`tools/release_media.py`, ignored output; drawn through the native route by `NativeFrameCapture`) | `Docs/Reference/Release_Media.md`; `rendering/quick/visualizer/native_capture.py` |
| ordinary widget resize/stack capture harness (maintained tooling, never imported by production) | `Docs/Guides/Ordinary_Widget_Resize_Capture.md` |

| GODZIP Foundry quick-launch Foundries / GUI tools | `Docs/Reference/Harness_Index.md` → GODZIP Foundry operator commands |
| friendly 60-second music capture / full waveform replay | `tools/music_recorder.py`; `Docs/Reference/Harness_Index.md` |
| benchmarks: cost baselines, the lifecycle contract, reading results, expected results | `Docs/Reference/Benchmarks.md` |
| bounded self-terminating RUN / repeated startup-teardown acceptance | `Docs/Reference/Harness_Index.md` → Bounded self-terminating RUN sessions (`main_dashboard.py`, `tools/run_matrix.py`, `--exit-after`, `--only-display`) |
| the lead's bounded run on Display 1: frames, posted input, logs | `tools/d1_run.py`; `Docs/Reference/Harness_Index.md` → Display 1 run harness |
| Steam source/auth/privacy contract | `Docs/Reference/Steam_Source_Contracts.md` |
| Friend Pulse current contract | `Docs/Reference/Steam_Friend_Pulse.md` |
| System Stats current contract | `Docs/Reference/System_Stats_Widget.md` |
| Voxel Sphere (`sphere`) standard-mode contract, analysis-only DSP and accepted horizon shaped like Neon Lake's (`shockwave_grid`); its native route, packs and settings | `Docs/Reference/Sphere_Visualizer.md`; `Docs/Historical_Bugs/R-150_Sphere_Analysis_Only_Shockwave_Shaper_Audit.md`; `rendering/native/sphere_program.py`, `rendering/native/sphere_values.py`, `core/visualizer_engine/sphere_native_schema.py`, `widgets/spotify_visualizer/shaders/sphere/`; musical zones `widgets/spotify_visualizer/sphere_zones.py` |
| historical bug / rejected-method routing | `Docs/Historical_Bugs.md` (sole index) |
| compatibility / schema-migration bridges | `Docs/Architecture/Persisted_Input_Compatibility.md` |
| deferred features / long-horizon graphics and Visualizer ideas | `Future_Work.md` |
| graphics backend decision (Vulkan vs SMP & Full Display), triggers and port-readiness rules for new GPU code | `Docs/Future_Work/Graphics_Backend_Decision_2026-11-05.md` |
| Usu Moonscape vertical: behaviour, reactivity, required 3D architecture (S19–S27), asset gates | `Docs/Future_Work/Usu_Moonscape.md` |
| Usu Blender work: previewing Usu, rig/clip fixes, missing clips, bake/export preparation | `Docs/Future_Work/Usu_Blender_Work.md` |
| Games You Follow product/source/CUSTOM | `Docs/Reference/Steam_Games_You_Follow.md` |
| system master-volume OSD | `Docs/Reference/System_Volume_OSD.md` |

- [Native parity and timing proof](Docs/Guides/Native_Parity_And_Timing_Proof.md): the four layers (logic, pixels,
  timing, cost) every native port and optimisation passes, how much to run, the remaining ports and the long-term
  control.

## Performance/freshness baseline

There is no standing golden any more: the one of September (CHK26, `985b9d5306`) measured the Python OpenGL renderers,
which are gone. A change is measured against its own parent commit, in one sitting, on Vulkan
([Benchmarks](Docs/Reference/Benchmarks.md), [the performance
contract](Docs/Guardrails/Performance_Optimization_Contract.md)); freshness by the frame trace.

The generic headroom campaign of that time is closed; it left the `--frame-trace` observability. Reopen performance work
only from a concrete reproduced symptom. The complete chronology and false trails live in
`Docs/Historical_Bugs/R-87_QtQuick_HighRefresh_Freshness_And_Scheduler_Regression.md`.

## Visualizer read order

For a new mode or meaningful reactivity change, read:

1. `Docs/Reference/Naming.md` (which product name is which id, and every owner's spelling);
2. `Docs/Guides/Visualizer_Reactivity_Authoring.md`;
3. `Docs/Guides/Visualizer_Change_Checklist.md`;
4. `Docs/Guardrails/Visualizer_Presentation.md`;
5. `Docs/Guides/Fast_Reactivity_Baselines.md` and `Docs/Guides/Native_Parity_And_Timing_Proof.md` when Bubble/shared
   timing could be affected;
6. `Docs/Reference/Visualizer_Reference.md`;
7. relevant Historical Bug negative controls.

Any production change that touches Bubble reaction/timing requires active-music physical acceptance; idle-only evidence
is not sufficient.

## Documentation hygiene

Do not add another inventory/changelog/history layer. Closed decompositions are consolidated into current contracts or
Historical Bugs and then deleted from the live docs tree. Extensible catalogs are registry-owned: live docs and
harnesses say "every registered mode" / "canonical transition registry" rather than freezing today's membership count
into prose. Persisted-input compatibility bridges are documented as architecture in
`Docs/Architecture/Persisted_Input_Compatibility.md` (user-data protection, horizon-gated — not a backlog); caller-dead
residue is deleted outright, not tracked in a register. When paths move, update this router and all live
cross-references in the same change.
