# Code audit, the Python side (24 December 2026)

Step 14b of the [live plan](../../Current_Plan.md), read at `ae59f66c7`. It looks at `core/`, `engine/`, `rendering/`,
`sources/`, `ui/`, `utils/`, `weather/`, `widgets/` and their tests. The native cores have their own reader. Reading
only: nothing was drawn, built or changed. It is evidence, not authority; what is built is decided by the lead.

**How a proof was made.** Three scripts over the whole tree (names used nowhere else, modules no entry point reaches,
functions with the same body under other names), then every finding by hand in the source, with names that travel as
strings searched too. "Product" means reachable from `main.py`, `main_dashboard.py`, `main_diagnostic.py` or the Reddit
helper, late imports and module names in strings included.

**Sizes:** S up to half a day, M one to two days, L more. **Collides** names work under way in the same files.

## Decided by the lead (24 December 2026)

Checked against the source before deciding: the modules of C3 by name, every PyOpenGL import, the tab fade.

| Batch | What | Why here |
| --- | --- | --- |
| 1, built 24 Dec ([below](#batch-1-built)) | D2, D1; the wait at each tab click ([section 5](#5-found-on-the-way): the page changes at once); C3 with its guard; C4 without `move_visualizer_to_display`; C1's start line; A6, A7; D4's fifteen; D6 | Small, safe, and every later proof gets cheaper |
| 2, in main 24 Dec | C2 steps 1 and 2, with C1's build line; the nine cases of `move_visualizer_to_display` on the living route | No product path draws the old stage |
| 3, before SMP's cards | B4, B1, B2, B3, B6, in that order | Each new card would be one more copy |
| 4, A1 and A2 in main since 24 Dec, audited by someone who did not build them ([Application_Kernel.md](../Architecture/Application_Kernel.md)); the rest before SMP steps 5 to 11, by its own builder and with such an auditor | A1 and A2 (application kernel), A3, A5, A4 | What must outlive the displays; the order of the ends must stay |
| Player's builders | A8 with step 4, A9 | Audio modules |
| Later, each on its own | C5 (stored settings, through the retired-keys way and the presets' repair tool), C2 steps 3 and 4 with the ice's builder and the native reader, D3, B5, B7 | Touches stored values, other builders or little gain |

### Batch 1, built

- [x] **The tab click (section 5):** a page changes before the click returns; the fade Qt never drew, its .15 s and its
      late write to a closed dialog are gone (24 Dec).
- [x] **D2, the slow tests:** `tests/conftest.py` ends a test's Settings dialogs before it resets the theme, and
      `os.fsync` only checks the descriptor unless a test is marked `real_fsync` (24 Dec). `test_settings_dialog.py` 166
      to 16 s, `test_appearance_conversion.py` 210 to 35 s; eight files 471 to 124 s. With the settings file's flush
      taken out, `test_settings_slice4_audit.py` turns red.
- [x] **D1, the five Arrange tests:** the test lays the saver's cards out before it reads them, as the meter does; 16
      pass (24 Dec). With Weather 20 px higher in the meter alone, all five are red again, and the shown card's test
      with them.
- [x] **C3, the modules nobody loads:** 21 modules with eleven test files, two tests and one fixture are deleted, and
      `rendering/native/streams.py` stands in `tests/_native_arena_layout.py` (24 Dec). Besides the table,
      `ui/tabs/settings_binding.py` and `core/steam/mock_backend.py` helped only their own tests.
      `tests/test_every_product_module_is_loaded.py` names a new one (5 s; a planted module turns it red).
- [x] **C4, the dead members:** about 3,250 lines (24 Dec): the table's members with the tests that called only them,
      and what they left behind (`rendering/gl_programs/lighting.py` and `core/animation/frame_interpolator.py` whole).
      `DisplayManager.move_visualizer_to_display` stays, as decided; `SteamCardViewModel.content_fingerprint`,
      `request_session_helper_shutdown` and three members of `settings_manager.py` stay because their use is not
      settled. Found beside the table and not touched: thirteen `WidgetsTab._choose_*_color` methods and
      `widgets_changed`, `shared_styles.render_circle_checkbox_style`, five memory delegates of the engine and the
      display manager, `REDDIT_FLUSH_LOGGING`, `OpenMeteoProvider.clear_cache`, and `AnimationManager` itself: since the
      tab click nothing in the product animates with it, it is only handed from `main.py` through the engine to Settings
      and about 60 tests.
- [x] **C1, the start line only:** `main.py` loads no PyOpenGL any more; the switch for its error checks stands in
      `tools/gl_error_policy.py` (24 Dec). The gain is not there: `import main` took 1,459 ms before and 1,462 ms after
      (median of 15 fresh processes each, warm), though PyOpenGL alone takes 74 ms, most of it modules the start loads
      anyway. The build line stays for batch 2.
- [x] **A6, the Dashboard's write at every start:** gone (24 Dec). The tray asks `effective_interaction_mode`, as every
      other reader did, and `main.py` hands its settings manager to the engine: one manager a start instead of three.
- [x] **A7, the tabs' imports:** each tab is imported when it is built (24 Dec). Importing the registry loads one of our
      modules instead of 271, 52 ms instead of 1,335 (median of 7 fresh processes, warm). The order of the background
      warm-up is unchanged.
- [x] **D4, tests that prove nothing:** fourteen of the fifteen are gone (24 Dec);
      `test_pytest_never_pins_a_shared_basetemp` stays, for it guards a fault that can come back. In
      `test_settings_dialog.py` two more of the kind went, and the four that read the source for warming, closing,
      import and reset now act: with the call taken out of the show event, the queue left standing at close, or the
      import building its tab, each turns red.
- [x] **D6, what no longer measures:** events 19 to 23, 66 and 67 are gone from the trace, its report, the cadence tool
      and the transition session, whose windows and transition column now follow the native layer's ticks; the format
      guard reads `widgets/` too, with a planted shader in each folder; 56 stored baselines nobody cites are deleted (24
      Dec).
- [x] **D6, left:** `tools/preflip_pack.py` and its three tests stay. The audit overlooked that [the table after the
      flip](../Tasks/NativeModes.md) is still open and is measured with it; the tool goes with that table. Its empty
      control went on 26 Dec: a row holds the [core's own count of its
      work](Code_Audit_Native_Core_2026-12-24.md#6-a-count-of-what-a-frame-does-a-design) instead.

### Batch 2, built

- [x] **C2, step 1, the split:** `rendering/quick/scene3d/` keeps the shader texts, layouts, sizes and values; the
      classes that draw stand in `tools/gl_reference/` with the link helper, the state reads and the offscreen target
      (24 Dec). `lazy_gl`, the program cache, `grid` and `shadows` are deleted. No shader text and no value changed.
      `tests/test_product_imports_no_pyopengl.py` holds it, in place of the two guards that watched the lazy binding.
- [x] **C2, step 2, what had no user left:** `tools/compute_pass_identity.py`, the two ribbon probes and the reference
      owners of the edge field, the propagation field, the population and the trails are deleted (24 Dec), with the
      tests of those owners. Still to run on a graphics card: the tests on the new rig. The table of section C2 was
      wrong in one row: `floor_give`, `fog_volume` and `waveform_field` have a second user, `waveform`, so they and
      `ribbon` go with the Waveform lab in step 3. What became of each test that runs a shader text the core draws too:

      | Tests | Does a native test prove the same? | So |
      | --- | --- | --- |
      | `test_propagation_field`, `test_scene3d_population` | No: the core's checks compare it with the reference, no test reads the values back | Stay, on the small rig (`tests/_gl_compute_rig.py`) with the product's own dispatch lists; the owners' cases are gone |
      | `test_scene3d_trails`, one ghost one set of values | Yes: `test_native_scene_transitions` | Gone |
      | `test_ribbon_material`, the edge-on slivers | No | Stays; it holds the probe's scene itself |
      | The other `test_ribbon_*` that draw; `test_waveform_*` that draw; `test_scene3d_fog_volume` | No: the native tests hold structure, admission and values, no pixel of one text | Stay; their owners go in step 3, and these texts then need the rig |
      | `test_heightfield_volume`, `test_scene3d_heightfield`, `test_neon_lake_reaction`, `test_neon_terrain_extent` | No | Stay until `neon_lake_music_response` reads the core |
      | `test_scene3d_probe`, `_defocus`, `_reflection`, `_compute`, `_stream`, `_uniforms`, `_resources`, `_dsa_targets`, `_target`, `_foundation`, `_camera` | They prove the owners, which the labs and the native checks still draw with | Go with their owners in steps 3 and 4 |

- [x] **`move_visualizer_to_display`:** gone, with the cases that only proved it (24 Dec). What still says something
      stands on the arrow's route: the move both ways keeps the live owner and rebuilds nothing, a refused move leaves
      the source as it was and writes nothing, the way back carries the GPU history too, and a card returns to its new
      display after 3D fullscreen. Save's own reload request is held by `test_qtquick_retained_lifecycle_integrity.py`.
- [x] **`AnimationManager`:** gone, with its hand-through in the engine, `main.py`, Settings, the Studio's theme preview
      and 57 test files (24 Dec). Settings only stored it. `ease` and `EasingCurve` stay: the transitions use them.
- [x] **The ways out nobody took:** `ScreensaverEngine.cleanup`, `engine_lifecycle.cleanup`,
      `ApplicationKernel.cleanup` and `stop_listening`, and `AutoPause.close` (24 Dec). A run ends by `stop` and the
      kernel's `end`; so does a test now (`tests/_engine_end.py`). With them went the old presentation host in
      `WidgetRuntimeManager`: the bound host and its life cycle for the widgets.
- [x] **C1, the build line:** no build includes PyOpenGL and the start check no longer asks for it, on Windows and on
      Linux, which reads the Windows lists (24 Dec). It stays in `requirements.txt` for tools and tests. Still owed: a
      frozen run on OpenGL and one on Vulkan with the next build worth making.

- [x] **B7, the small copies:** joined, each pair read first (24 Dec). What the copies hid, and what stays:
      - the log filters stand on one class. The image cache's list of logger names decided nothing: with or without a
        name on it only the tag in the text counted, so the list is gone.
      - `build_profile.is_installed_runtime` answers for presets and themes. It is wider than `is_compiled_runtime` (it
        also believes the launched file's name) and stays its own question.
      - `file_locks.path_lock` is the one lock of a file for Gmail, Reddit and Weather. How each writes its cache stays
        its own: only Gmail's flushes to the disk.
      - the two hard shadows of the Settings pages follow different changes (a font; a new parent), named in each.
      - the older theme files write and list through `ui/appearance_theme.py`. Their two loaders that fell back to
        Default Dark, and `activate_settings_theme_file`, had no caller in the app and are gone.
      - `ui/studio/fixture_inputs.py` holds the beats and the recorded steps of the Studio adapters, and
        `engine_answers.load_clip_once` the kept analysis. Extruded Bubble's adapter keeps its copies until its own
        builder is done with these files; `rendering/native/` as before.

### Batch 3, built

- [x] **B4, one route for links:** `engine/link_routes.py` decides for every card; the display manager keeps one line a
      card and is 439 lines shorter, a new card with links writes one line instead of about 55 (24 Dec). Two faults
      were found between the copies and mended first: a Reddit row could open any scheme on the Dashboard, for only the
      feeds checked the address, and Gmail's inbox alone did not try the browser on the Linux saver. The audit was wrong
      about the queue: nothing had filled it since 30 August, so it is deleted and not moved.
- [x] **B1, one lease for the widget services:** `widgets/runtime_lease.py` holds the lease, the owner's bookkeeping and
      the registry of owners by display generation; the six services stand on it, and the eight runtime files are 1,196
      lines shorter for its 282 (24 Dec). Feeds and Games You Follow share only the registry: their leases find the
      owner at the start and let go of a card without leaving it. A new service writes its owner's work and a lease of
      about 20 lines. Faults found between the copies and mended first: a Friend Pulse card that joined a running one
      was not shown the friends, one failing card ended the refresh of Friend Pulse, System Stats and Games You Follow
      on every display, and the System Stats sampler outlived its last card after a refused delivery. The lease without
      a shared owner served only tests and is gone.
- [x] **B2, one scaffold for the cards:** `rendering/quick/widgets/card_scaffold.py` holds the editable children
      (`CustomChildren`) and the card on its display (`RetainedCard`, and `InteractiveCard` for one that takes clicks);
      `card_values.py` reads stored numbers, switches and colours. Eleven models and twelve wrappers stand on them,
      1,789 lines fewer in all (24 Dec). A new card writes three lines for its children and one call that places it.
      The audit was wrong about the base class: PySide drops the notify of a Property whose signal belongs to a base, so
      each card declares those two lines itself. Kept by name: Achievement Pulse applies its children before its box,
      the Clock has no box and remembers its places, Reddit and Gmail add their columns, Media and the volume display go
      on under cover, and Feeds takes an unknown word or a colour's name for a damaged value.
- [x] **B3, one adapter for the card families:** `FamilyAdapter` in `family_binder.py` switches, builds and gives up a
      card; a family says what it is and names its four classes, about 15 lines where it wrote about 100 (24 Dec). In
      `rendering/widget_runtime_services.py` a service is its build function and the name of the method that takes it. A
      fault between the copies, mended first: in nine families a card that could not be built left a service or a model
      behind. The check whether a service can be used again went with its twelve copies: nothing had asked it since the
      old presentation host went. Kept by name: the Clock's place and time, the feeds' need of an address, the styles of
      Games You Follow and the volume display, and Media's own build on three leases with its trace. The Steam
      switch, which only Friend Pulse asked for, governs all four Steam cards since the same day.
- [x] **B6, a mode says it on its registry entry:** what it does while paused, whether it keeps presenting without a
      source, whether it draws the waveform's samples, which source its frame answers for, and the sentence of its
      Settings page (24 Dec). Five sets of names in `mode_capabilities.py` and `logical_frame_capture.py`, a sixth
      question that every mode answered with yes, and the ten builder files are gone. Kept, each for its reason: the
      packet and native tables (the wire format), the Studio's list (its order is what the switcher shows, and tests
      add a mode to it), the recorded clips' modes in `feature_frame.py` (a file format), and the branches of the
      edit envelope, the config applier and the display manager, which hold one mode's own code.

### Batch 4, the rest

- [x] **A3, the first step** (24 Dec): the Visualizer holds a lease on the Media runtime itself and hears the state, not
      a card's text; the route through the card's model is gone. It moves without a Media card too, which was the one
      fault. Before and after with the same recorded states: the same edges and the same calls to the capture. An edge
      comes 0.025 ms after the state is accepted, where it took 1.2 to 2.5 ms (medians of 200), for the Visualizer is
      told before the cards and had waited for one or two of them. Two faults of the full display's Now Playing went
      with it: a Save in Edit that closed its Media card left it on the closed one, and any display that could not be
      shown took the card off it. What the second step needs is written where it will be built: [Hosts
      8.0](../Future_Work/ShittyMusicPlayer/Hosts.md#80-what-sleeps-what-goes-and-what-a-profile-decides-lead-23-dec-2026).
- [x] **A3, what its audit found** (in main since 24 Dec, audited: land): a Visualizer that asked before the Media
      runtime could start stood still for good; now every lease of the six services that waits joins when its owner
      starts for another. Without a Media card the cover was read and decoded at every track change for nobody; now a
      lease says whether it shows the cover (`shows_artwork`), and the first that does gets it at once. A Visualizer
      whose thread does not join yet holds no Media runtime: that was so, and has its test now.
- [x] **A5, each product described once** (in main since 24 Dec, audited: land; its four small findings are mended):
      `core/product.py`, with every question of the table below as a field without a default, and one way of telling
      which product runs. `core/dashboard.py`, `detect_current_profile` and the five tables are gone. The answers for
      496 pairs of program name and main file and for 11 profile names were recorded before and after: the same but for
      two. A main file `main_dashboard` without `.py` gave the Dashboard's windows on the Screensaver's settings, and is
      the Dashboard throughout; a `main_*.py` no product lists is refused, where it ran as the Screensaver. The link
      helper loads two modules fewer.
- [x] **A4, the Visualizer's owner holds a host** (in main since 24 Dec; audited, its corrections made; seen in a hidden
  run with a pause and the layout editor; a move between two real monitors is still to be seen): `VisualizerHost`, as
      [written](#the-visualizer-host-as-written-before-building-24-dec) before it was built; the display's runtime is
      the one host there is. The owner's second reference to the same display and the private call are gone, and with
      them every guess whether a scene has a method. Recorded before and after in 556 tests of owner, move, Edit, park
      and layout loads: the same calls on the scene in the same order with the same records, but for how many frames the
      clock gives. Three things differ on purpose: the listener for the picture behind comes with the other sinks,
      before a Spectrum record is resolved; the owner's end takes the volume wheel back with the clicks; a refused move
      cannot fail any more on ending what a display that has gone had prepared. The owner knows what it has bound
      before the call, so a beginning that fails half way is released like any other. Before A4 the display kept the
      controller's sinks then; with the listener bound first it would have kept the retired owner.

## Index

- [1. What the player needs of the app first](#1-what-the-player-needs-of-the-app-first)
- [2. Duplicates and layers](#2-duplicates-and-layers)
- [3. Dead code](#3-dead-code)
- [4. Tests that cost or lie](#4-tests-that-cost-or-lie)
- [5. Found on the way](#5-found-on-the-way)

## 1. What the player needs of the app first

### A1. Everything that outlives the displays is made and ended by the screensaver engine

- **Where.** `engine/screensaver_engine.py`: `_initialize_core_systems` (636) makes the event system, resources,
  threads, settings, theme, image bans and the worker supervisor in one method; `_initialize_display_power` (1031),
  `_initialize_running_apps` (1044) and `_initialize_application_services` (1068) the rest; `__init__` (253) the pause
  owner and AUTO-PAUSE. They end in `engine/engine_lifecycle.py::retire_terminal_resources` (363).
- **Proof.** No other place in the product makes any of them. `teardown_display_runtime` (98) already leaves all of them
  alone and takes only what belongs to a display generation, so the line between the two halves exists in behaviour, but
  not in the code: both halves are fields of one object with about 110 methods. Importing that module costs 1.1 s and
  297 of our own modules (measured from source, warm), because it imports the display manager, the picture queue, the
  sources and the transitions at its top.
- **What changes.** A plain object, the *application kernel*, holds what outlives displays, and makes and ends it in
  today's order. The engine gets it and keeps its fields as read-through properties, so 43 test files and the tools go
  on unchanged. `RandomTransitionHistory`, the image bans, the slots' pictures, rotation and RSS stay with the engine:
  they belong to the pictures.
- **Gain.** The precondition of [Hosts 8.0 and 8.1](../Future_Work/ShittyMusicPlayer/Hosts.md): SMP Mode and a player
  that starts by itself. Parked Minimize needs it too.
- **Risk.** Medium. The order of the ends matters: the network fence before the services, the services before the thread
  pool. The settings bridge's slot reads the engine's event system late. The kernel must take both over as they are.
- **Size** L, in four commits: the object; the making; the ending; `main.py` (A2). **Collides** with nothing now.

### A2. The start of a run is one function of 290 lines that only knows the screensaver

- **Where.** `main.py::run_screensaver` (592): missing sources, engine, two failure dialogs, event-loop recorder, usage
  telemetry, tray icon and its four routes, the Reddit helper, the memory policy, `--exit-after`, the backstop after the
  event loop.
- **Proof.** `main()` calls it for RUN and nothing else can start. Telemetry and the memory policy are written into the
  engine from outside (`engine._usage_telemetry`, `engine._gc_policy`) and ended inside it.
- **What changes.** Tray, telemetry, memory policy, `--exit-after` and the backstop move to the kernel's start; the
  picture half stays. Without it a player's entry point would copy about 200 of these lines.
- **Gain** SMP. **Risk** low to medium: few tests cover the function as a whole. **Size** M, with A1.

### A3. The Visualizers learn that music plays from a card on a display

- **Where.** `engine/display_manager.py::_resolve_quick_visualizer_media_model` (5388) looks through the displays for a
  Media card and takes its Qt Quick model; `_sync_quick_visualizer_playback` (5427) compares the model's *text*
  `playbackState` with `"playing"`; `widgets/spotify_visualizer/visualizer_host_binding.py` (492) does the same once
  more.
- **Proof.** These are the only two callers of the owner's `set_playing` in the product. The truth itself has an owner
  without any card, `widgets/media_runtime.py::_SharedMediaRuntimeOwner` (294), which already serves several consumers
  with one snapshot. It lives under a key of the display generation (`_shared_owner_key`, 248), so it goes with the
  displays.
- **Consequence.** With the player in SMP Mode there is no Media card, so the Visualizer would stand still. It also
  stands still today when the Media card is off while the Media family is on; nothing says so in Settings.
- **What changes.** Two steps. First the Visualizer listens to the media runtime itself, on the condition that holds
  today (a Media card is admitted), so nothing changes for the user. Then the runtime's owner moves from the display
  generation to the application services, when SMP Mode is built.
- **Gain.** The "one seam for who plays the music" of the plan. After it, the player's own state is one more source
  behind the same snapshot. **Risk** medium: the moment of the play edge decides when capture opens, so the edge must
  arrive no later than today. **Size** M. **Collides** with nothing now.

### A4. The Visualizer's owner reaches into a display's scene

- **Where.** `widgets/spotify_visualizer/quick_display_visualizer_owner.py`, about 40 places.
- **Proof.** What it asks of a display is small, about twenty names: the item, the viewport's configuration and its
  sink, present, apply a presentation, the picture behind and its listener, prepare/feed/end a second place, history
  out, drop the held frame, screen index, pixel ratio, geometry, generation, and four input admissions. One of them is
  private: `scene_controller._resolve_visualizer_framed_view` (called at 588, 748 and 785). The other direction is
  clean: `VisualizerHostServices` already lists in one record what the owner's builder needs of the display manager.
- **What changes.** The twenty names become one written interface, *Visualizer host*, implemented by the display's
  runtime; the owner holds a host, not a display. The private call gets a public name. Nothing moves in the drawing.
- **Gain.** [Hosts 8.5](../Future_Work/ShittyMusicPlayer/Hosts.md): the player's panel implements the same interface and
  the Visualizer moves into it alive. **Risk** medium: fades, moves between displays and recovery run through these
  lines. **Size** M. **Collides** with any work in that file; none is known.

#### The Visualizer host, as written before building (24 Dec)

`widgets/spotify_visualizer/visualizer_host.py` holds the interface, `VisualizerHost`; `QuickDisplayRuntime` is the only
host there is. The owner keeps one reference, `host`, where it kept two that were always the same display
(`_runtime`, `_presentation_runtime`), and `ordinary_host` beside it: the display whose bounds hold the ordinary card
while the full-display view stands on another. Neither the owner nor its binding names a display's scene any more.

**Who owns what.** The host owns the place: the rectangle, the window, the surface item with its life, the picture
behind it and the input. The owner owns the Visualizer: engine, mode, fades, every record and the moment it is shown. A
host never asks the owner for anything. It calls only what it was given: three sinks, one listener, three input
handlers.

| What | Names | A player's panel later |
| --- | --- | --- |
| The place, read anew for every record | `visualizer_screen` (the monitor it stands on; a committed layout is kept for one), `visualizer_area`, `visualizer_exact_area` (to the device pixel; the same as the first until the window says it), `visualizer_pixel_ratio`, `screen_index` (log and trace), `runtime_generation` (whose end cancels the owner's delayed work) | its window's monitor and ratio, the panel's rectangle |
| The surface | `visualizer_item`: the production item, which answers for its renderer itself (prepared, how far, still at it, whether it shows from its first drawn frame); there is none, and asking raises, until the first source is bound or the first record applied | the same item; the panel places it |
| Whose frames it draws | `bind_visualizer_render_source` | the same |
| What it tells the owner | `bind_visualizer_view` (Edit's temporary size and turn, the framed view, the motion span, "the picture behind changed") and `release_visualizer_view`; `resolve_visualizer_framed_view` (was private) | no Edit of its own at first: it reports the framed view and its picture |
| The picture behind | `visualizer_environment`: the picture and, while it is coming in, over how many seconds | [8.6](../Future_Work/ShittyMusicPlayer/Hosts.md)'s environment source |
| A frame | `apply_visualizer_presentation`, `request_visualizer_present`, `drop_visualizer_retained_frame` | the same |
| A move | on the target `begin_visualizer_prewarm`, `feed_visualizer_prewarm`, `visualizer_prewarm_prepared`, `end_visualizer_prewarm`; on the source `capture_visualizer_history`, `visualizer_history_captured` | the same, so it is warmed while a display still draws |
| Input | `admit_visualizer_input` (double click, middle click, wheel), `clear_visualizer_input`, `visualizer_contains_scene_position` | its own clicks through the same three |
| The full display's overlays | `set_visualizer_expanded_overlays_drawn` | nothing to do |
| The end | `discard_unowned_visualizer_admission` | the same |

**Begin.** `bind_visualizer_render_source` (on the engine worker only once its session has answered), then
`bind_visualizer_view`; for Spectrum `resolve_visualizer_framed_view` with the record that will be drawn, before its
first step; then the picture behind is read. `start` follows, and only an admitted owner gets the input.

**A frame.** The owner resolves the record from the place, applies it, and asks for one present. Nobody polls and the
host sends no clock.

**Move.** One host is live at any time; the second is only ever warmed.

1. The target is warmed with the record the view will arrive in, invisible and deaf to input, and fed with each
   published frame until it is prepared.
2. The source fades out and captures the history its graphics card holds.
3. At zero opacity the caller's `hop` moves the admission: the source's item gives up the source and its history, the
   target's item takes both, with the input.
4. `set_host`: the old host is released first, then the new one is bound as at the beginning, and the engine worker
   hears of its view. If the new one fails, it is released and the old one is bound again.
5. The view fades in. If the hop was refused, the warmed target is ended and the view fades in where it was.

A host that has gone meanwhile answers "not prepared", and there is nothing to end on it.

**End.** `clear_visualizer_input`, the overlays, `release_visualizer_view`; then the session or the thread ends, and the
owner lets go of its host. Only then the unit drops what the item still draws (`discard_unowned_visualizer_admission`).

**What the panel's builder still has to do**, and why it is not built here: nobody would use it yet.

- `hop` between a display and the panel. The interface has no name for it: `set_host` moves what the owner is told, and
  the source, the history it holds and the input are moved by `QuickSceneController.transfer_visualizer_to`, which only
  another display's scene can receive. The record that travels (`VisualizerSceneTransfer`) names no display, so its two
  halves, give and take, need public names on the host, no new drawing.
- The item before its first frame. `visualizer_item` raises until the first source is bound or the first record
  applied (or a move warmed). On the engine worker the source is bound only when its session has answered, so there it
  is the first record that makes it. Whoever asks earlier gets the error, `ordinary_presentation` included, which
  says None for "nothing shown yet"; a panel that has its item from the start is free of it.
- What a hand does on the surface beyond the three gestures. `admit_visualizer_input` carries double click, middle
  click and wheel. The rest are signals of the display's scene and runtime that
  `DisplayManager._connect_quick_runtime` wires, and neither the owner nor the interface knows them: turn, flight, pan,
  move and scale (`view_orbit_*`, `view_framed_flight_rates_changed`, `scene_pan_*`, `visualizer_move_*`,
  `visualizer_scale_requested`, `view_camera_reset_requested`, `view_auto_rotate_toggle_requested`), the preset step
  (`visualizer_preset_step_requested`), the full display (`visualizer_expand_requested`,
  `visualizer_expand_to_side_requested`, `visualizer_expand_toggle_requested`) and its transport
  (`visualizer_overlay_transport_requested`, `visualizer_overlay_seek_requested`). A panel that shows the same item is
  deaf to all of them until its own window wires those it wants.
- A size that changes while nothing plays. The owner reads the place with each record, so a playing Visualizer follows
  by itself; a still one needs one call to redraw its record. A display that gets another resolution places its cards
  anew and so redraws the ordinary Visualizer; a still full-display one looks to be left out today (read, not tried).
- What the display manager puts on a scene around the Visualizer (glyphs, control hints, preset toast, Edit) is not
  asked by the owner. It stays the display's, and the panel brings its own.

### A5. "Which product is this?" is answered in two ways, and asked where a capability is meant

- **Where.** Two answers: `core/dashboard.py::is_dashboard_build` (9) looks at the main file and then asks
  `core/settings/storage_paths.py::detect_current_profile` (67), which looks at the main file and the program's name.
  The profile's facts lie in five tables: `storage_paths._CANONICAL_PROFILES` (59), `json_store.determine_storage_path`
  (726), `default_contract._resolve_profile` (30, a third name silently becomes the Screensaver, and its cache holds
  two), `render_backend.read_render_backend_setting` (57) and `owner_files._LEGACY_PROFILE_NAMES` (72).
- **The questions, and what each means** (all of them; the `interaction_mode_forced` ones are right already):

  | Place | What it means |
  | --- | --- |
  | `engine/display_manager.py` 104, 7797; `core/windows/secure_url_launcher.py` 59 | links open here and we stay |
  | `engine/display_manager.py` 1282 | the displays are tool windows, on top by choice |
  | `engine/screensaver_engine.py` 1065 | this app pauses while a saver runs |
  | `main.py` 465; `core/windows/reddit_helper_runtime.py` 559 | this app needs no helper for links |
  | `ui/settings_tabs.py` 43 | which tabs there are (built for it, no tab uses it yet) |

- **What changes.** One small module describes each product once: name, settings folder, defaults, and these five
  answers. The two resolvers become one. The callers ask for the capability. A test refuses a product's name in a
  comparison outside that module, as [Hosts 8.0](../Future_Work/ShittyMusicPlayer/Hosts.md) asks.
- **Gain.** A third product is one entry, not a search. **Risk** low: every answer stays what it is. The Reddit helper
  is frozen into a program of its own, so its module may only gain an import that is as light as today's. **Size** M.

### A6. The Dashboard writes a setting at every start because one reader asks the wrong question

- **Where.** `main_dashboard.py` 50: a settings manager is made only to write `input.interaction_mode = True`. `main.py`
  632 reads the raw value for the tray icon; every other reader goes through `core/dashboard.py`
  `effective_interaction_mode`, which is True there whatever is stored.
- **Proof.** Dashboard defaults hold True too (`default_profile_overrides.py` 13). Three managers are made per Dashboard
  start (`main_dashboard.py`, `main.py` 615, `engine/screensaver_engine.py` 657). They share one store, so the second
  and third cost 8 to 22 ms each on an empty profile, for the same migrations and repairs again.
- **What changes.** The tray asks `effective_interaction_mode`; the write goes; the manager `main.py` made is handed to
  the engine, whose field already accepts one. **Gain** small: clarity, some milliseconds, one writer less before the
  kernel. **Risk** low. **Size** S.

### A7. A player's window could not open Settings without loading the saver's

- **Where.** `ui/settings_tabs.py` 22 to 28 imports all seven tab modules at its top.
- **Proof.** Importing it loads 273 of our modules in 1.1 s (from source, warm, Qt's widgets included). The descriptors
  build late already; only the imports are early. `available` and `SettingsProfile` exist and no tab uses them.
- **What changes.** Each `build` imports its tab when called, as `_create_layout_tab` and its siblings do. The field for
  the window's two sides comes with [Settings 14.0](../Future_Work/ShittyMusicPlayer/Settings.md), not before.
- **Gain.** SMP's rule "nothing of a side is loaded before its first visit" becomes testable; the first Settings window
  opens sooner by what a tab not visited would have loaded. **Risk** low; the background warm-up order must stay.
  **Size** S. The Settings builder touched the same pages on 23 December.

### A8. A source of sound cannot change while the Visualizer runs

- **Where.** `widgets/spotify_visualizer/audio_worker.py::set_capture_backend_factory` (371) refuses once capture has
  opened; `core/visualizer_engine/engine_worker.py::_watch_device_delivery` (377) reopens a silent device for any
  session that is not a recording.
- **Proof.** The one seam is right and is used for recordings today. Two things are missing for the player: a change of
  source on the capture lane (stop, swap, start: the lane is serial, and `restart_stale_capture` already does the outer
  two), and a source that says itself whether silence means a dead device.
- **Gain** SMP step 4. **Risk** medium. **Size** M. These are audio modules: for the player's builder, not for this
  audit.
- **Built** 24 December `[~]`: `set_sound_source` in the place of `set_capture_backend_factory`, and a source's own
  `delivers` ([how](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#what-the-visualizers-hear)).

### A9. The player's names among the media providers

- **Where.** `core/media/provider_registry.py`; the factory `create_media_controller` in `media_controller.py` (1639).
- **Proof.** The seam is good: one registry, one factory, one shared owner per generation, one base class
  (`BaseMediaController`) with a second implementation for Linux. The Screensaver needs exactly one entry for SMP. What
  would be in the way of a source *inside* the app is that `"spotify_browser"` is compared by name in seven places of
  four files (`pulse_volume.py` 258, `spotify_volume.py` 208, `media_volume_runtime.py` 289, 456 and 465, the registry
  itself twice), where the meaning is "its volume belongs to the program that plays, not to the provider".
- **What changes.** One field on the descriptor says it. **Gain** clarity, before a sixth provider copies the habit.
  **Risk** low. **Size** S.

### Panels that move, resize and swap: what to share

`rendering/custom_layout_contract.py` holds the snapping, the guides and the resize arithmetic without any widget in it;
the player's panels can use it as it is. `rendering/quick/custom_layout_owner.py` (4187 lines) is tied to displays,
widgets and the Visualizer in nearly every method. I found no part of it worth cutting out for SMP: the section tree of
[Hosts 16](../Future_Work/ShittyMusicPlayer/Hosts.md) has another model (sections with slots, no free rectangles), and a
shared base would tie the two together. Undo is a list of snapshots in 60 lines there; the player writes its own.

### What a second product would copy today

A1 and A2 (start and end), A3's text comparison, the card scaffolding of [section 2](#2-duplicates-and-layers), and the
Settings window's opening (`run_config_session` in `main.py`, `settings_session.py` for a running display). Nothing else
was found: threads, timers, network, credentials, caches, themes and the settings store have one owner each and take no
display. `engine/settings_session.py` needs a running display generation (`engine.display_manager` in 8 places); the
player's window needs a session without one, which is SMP's own step and not a clean-up.

## 2. Duplicates and layers

### B1. Six widget services copy the same lease, about 150 lines each

- **Where.** `GmailRuntimeService` (`widgets/gmail_runtime.py` 1261), `MediaRuntimeService` (`media_runtime.py` 1688),
  `MediaVolumeRuntimeService` (`media_volume_runtime.py` 692), `SystemMuteRuntimeService` (`system_mute_runtime.py`
  304), `FriendPulseRuntimeService` (`friend_pulse_runtime.py` 695), `SystemStatsRuntimeService`
  (`system_stats_runtime.py` 397).
- **Proof.** Each is one display's lease on an owner shared by all displays, and each writes the same members again:
  `attach_consumer` (the owner looked up or made by a key that holds the generation), `detach_consumer`, `_consumer`,
  `is_running`, `start`, `stop`, `retire`, `set_thread_manager`; on the owner's side attach, detach, the key and the
  drop when the last one leaves. Volume and mute differ in about 100 lines of diff. Two more pairs share pieces: the
  two Steam runtimes and the two feed runtimes.
- **What changes.** One generic lease and one shared-owner registry; a service keeps its own commands and values.
- **Gain.** SMP first: its Library and Playlist cards are two more of these. About 700 lines (an estimate), and one
  place for the generation rule.
- **Risk.** Medium: each copy has its own small differences in the order of stop and retire. One service per commit,
  its own tests beside it, the smallest (mute) first. **Size** M.

### B2. The same card scaffolding in every card's Python

- **Where.** `rendering/quick/widgets/`: `clock`, `gmail`, `media`, `reddit`, `weather`, `feeds`, `system_stats`,
  `games_you_follow`, `abandonment_issues`, `achievement_pulse`.
- **Proof.** Equal bodies: `set_custom_child_geometry` (24 lines) and `customChildGeometry` in six files (clock 698,
  gmail 814, media 821, reddit 772, system_stats 467, weather 582), nearly so in two more; `apply_input_state` in five
  (abandonment 1279, achievement 1487, feeds 1196, gmail 1207, reddit 1057). `_bounded_int`, `_bounded_float`,
  `_as_bool`, `_rgba` and `_with_alpha` stand in six files although `steam_common.py` (27 to 84) has public versions.
  Reddit's `from_widgets_mapping` (241) and Gmail's and the feeds' twins run the same three colour resolvers in the same
  order.
- **What changes.** A mixin for the child geometry and one for the input state; the coercers move from `steam_common`
  to a neutral file and the copies go. A `Property` with its signal cannot come from a plain Python mixin without care:
  the class that declares it must be a `QObject` base, so the geometry goes into a small base class, not a mixin.
- **Gain.** About 400 lines and the scaffold SMP's two cards need. **Risk** low to medium (QML reads the names).
  **Size** M. **Collides** with whoever changes a card at that time.

### B3. Twelve family adapters of one shape

- **Where.** `rendering/quick/widgets/family_binder.py` 705 to 1832.
- **Proof.** Twelve classes of about 100 lines. `family_id`, `INSTANCE_IDS`, `enabled_instance_ids`,
  `presentation_component`, `presentation_card_style` and a 22-line `presentation_model` repeat; what differs is the
  names, the classes made in `build`, and a few extra ports (Gmail, Media, Reddit).
- **What changes.** One adapter that takes a descriptor; the three with extra ports subclass it.
- **Gain.** About 400 lines (an estimate); a new card is one entry instead of a class. **Risk** medium. **Size** M.
  Best after B1 and B2, before SMP's cards.

### B4. Opening a link is written four times in the display manager

- **Where.** `engine/display_manager.py` `_open_quick_reddit_url` (5858), `_open_quick_feed_url` (5915),
  `_open_quick_steam_target` (5964, 146 lines), Gmail's route, `flush_deferred_reddit_urls` (7778),
  `take_deferred_reddit_urls` (7773), `_links_open_in_place` (104), and seven closures in
  `_quick_ordinary_family_adapters` (5564) that each ask "is the manager alive and of this generation".
- **Proof.** The Reddit and the feed opener are the same function with other names. `_links_open_in_place` is the same
  expression as `core/windows/secure_url_launcher._runs_on_user_desktop` (48) but for its Linux branch. The queue called
  "reddit" holds links of every card.
- **What changes.** `engine/link_routes.py` owns the queue, the choice (open now, open after the exit) and one helper
  for the generation check; the display manager keeps one line per card.
- **Gain.** About 250 lines out of the largest file, and SMP's cards need no fifth copy. **Risk** low to medium: exit
  on click, the secure desktop and the Reddit helper all meet here, but `test_reddit_exit_logic.py` and its neighbours
  hold the behaviour. **Size** S to M.

### B5. The display manager has eleven owners in one class

- **Where.** `engine/display_manager.py`, 7,840 lines.
- **Proof.** Methods by subject: the Visualizer 57 (1,320 lines), Custom Layout and Edit 27 (807), the pause look 47
  (594), monitors 26 (482), transitions and warm-up 22 (470), start-up reveal 14 (408), links 5 (317, B4), the context
  menu 5 (235), live settings 18 (227), Expanded 17 (226), the rest 53 (1,842).
- **What changes.** The pattern exists: `engine/renewal_fades.py`, `pause_owner.py` and `settings_session.py` are owners
  the manager holds. Next, in this order: links (B4); the pause look (its fade, pulse, dim and lift touch the rest only
  through live units, the generation and the input hold); the start-up reveal. The Visualizer's part follows A4.
- **State, 28 Dec:** the pause look (`engine/paused_overlay.py`), the start-up reveal (`engine/startup_reveal.py`), the
  change of the wallpaper (`engine/image_batch.py`), its warm-up (`engine/transition_warmup.py`), the watch over the
  monitors (`engine/monitor_watch.py`), the Visualizer's view (`engine/visualizer_view.py`), Edit's frame around it
  (`engine/visualizer_edit_frame.py`) and the edit glyphs under the pointer (`engine/hover_edit_glyphs.py`) are owners
  now; what Edit and the expanded view are doing is asked in `engine/edit_state.py`.
- **Gain** clarity; no speed. **Risk** medium: timers and generation checks. **Size** L in all, M for the pause look.
  Not urgent. SMP needs only B4.

### B6. A mode's name stands in ten lists

- **Where.** `core/settings/visualizer_mode_registry.py` is the registry, yet a mode is also listed by hand in
  `mode_capabilities.py` (six sets), `feature_frame.py` 36, `render_state.py` 582, `logical_frame_capture.py` 99,
  `packet_abi.py` 91, `native_schema.py` 56, `native_route.py` (the `GENERIC_MODE_*` tables), `ui/studio/registry.py`,
  `edit_content_envelope.py` 344 and 375, `config_applier.py` 173, `display_manager.py` 1565.
- **Proof.** `_IDLE_REVEAL` lists every mode, so `allows_idle_reveal` always answers yes; its one caller
  (`tick_pipeline.py` 1125) tests nothing. The docstring there argues with `startup_staging` and `media_bridge`, two
  files that no longer exist. Ten files `ui/tabs/media/*_builder.py` of 11 lines each hold only a mode's id and its
  introduction.
- **What changes.** The capability sets become fields of the registry's descriptor, `mode_capabilities.py` keeps its
  functions and reads them; `allows_idle_reveal` goes; the ten builders become one function that reads the introduction
  from the registry. The packet and native tables stay where they are: they are the wire format.
- **Gain.** A new mode is one entry instead of ten; about 150 lines. **Risk** low (answers compared for every mode
  before and after). **Size** S. **Collides** with Concrete Rain only by one word per list.

### B7. Small copies

One or two hours each; together S. No behaviour changes.

- `core/logging/logger.py`: four filters with one body (2220, 2278, 2306, 2331) and two with another (2154, 2182).
- `_is_frozen_build` (`visualizer_presets.py` 447) and `_is_frozen_runtime` (`settings_theme_paths.py` 22).
- `_qobject_is_alive` twice, `_freeze_snapshot_value` twice, `_cache_lock` in the three preparation modules.
- `ui/widgets/control_shadow.py` 588 and 765, 599 and 776; the read and write halves of `ui/settings_theme_io.py` and
  `ui/widget_theme_io.py`.
- The Studio adapters' `steps`, `remember` and `_beats`, three to five times.
- `rendering/native/`: `_plain` in four `*_values.py`, `_numbers` in three schemas, `decode` in three. One of each pair
  is Concrete Rain's, so not now.

### Looked at, and nothing to build

- **Fades.** Reveal, renewal, Settings' PAUSED and the Visualizer's gate all run through one coordinator
  (`QuickStartupRevealCoordinator`); `test_qtquick_visualizer_fade_authority.py` holds it. Settings' own window motion
  and the Studio's are other windows, not copies.
- **Quality and upscaler.** One owner each: `core/settings/scene3d_quality.py` (tiers), `scene3d_quality_features.py`
  (features), `graphics_abilities.py` (what the card can do). A mode's own table (`MAP_SIDES`, `_PROBE_SIZE`, `DETAIL`)
  says what a tier means there. No second decision was found.
- **Colours and roles.** One resolver module; what repeats is only its call (B2).
- **Per-mode frame runtimes.** What they share already stands in `frame_runtime_lifecycle.py`. The scan for equal
  bodies found one 6-line helper in two of the eleven files. A larger base would tie one mode's reaction to another's.
- **The in-process Visualizer path** beside the worker is the fallback and a tested switch. Not dead.
- **Settings reads.** 26 dotted reads in the engine, 15 in Sources, all of the one manager; the only read that decides
  something twice is A6's, and the Media bar's surface choice (`resolve_media_controls_surface_mode`), already in
  [Side defects](../Tasks/SideDefects.md).

## 3. Dead code

### C1. The product still loads and ships PyOpenGL and never calls it

- **Where.** `main.py` 39 to 41 and `rendering/gl_error_policy.py`; `tools/build_layout.ps1` 1050
  (`--include-package=OpenGL`) and 1228 (the start check's list); `requirements.txt` 19.
- **Proof.** Every import of PyOpenGL in the product packages: `gl_error_policy.py` (switches off a check per call),
  `gl_programs/mip_chain.py` 129 (one function, called only by `PhotoEnvironment`), and `scene3d/`. No product file
  makes any of the classes there that draw (`MeshResources`, `PhotoEnvironment`, `EdgeField`, `PropagationField`,
  `CompactedPopulation`, `MotionTrails`, `UniformBlock`): searched by name in `rendering`, `engine`, `widgets`, `ui`,
  `core`. The OpenGL fallback is the native core's and uses Qt's own binding. Measured: `import OpenGL` takes 60 ms and
  58 modules, at each start of the app.
- **What changes.** `gl_error_policy.py` moves to the tools' side and the two lines in `main.py` go; the build no longer
  names the package. PyOpenGL stays in the development environment for tools.
- **Gain.** 60 ms at each start; 14 MB of package source less to compile and ship.
- **Risk.** Low, but a build shows it: a frozen run on OpenGL and one on Vulkan join the next build worth making.
  **Size** S for the start line alone; the build line needs C2's first step (a value module may not pull it in).

### C2. The old Python OpenGL stage

Drawn by no product path. In `rendering/quick/scene3d/`: fifteen files nothing in the product reaches (4,050 lines) and
the drawing half of thirteen others (about 1,600 lines), beside them `quick/gl_query.py`, `lazy_gl.py`,
`quick/render/gl_resources.py`, `gl_program_cache.py`, `offscreen_target.py` (885 lines). The product reads constants,
shader texts and sizes from the thirteen.

| File | Who still needs it, outside the stage and its tests | Can go |
| --- | --- | --- |
| `grid`, `shadows`, `pulse_rim` | nobody (`pulse_rim` through `waveform`) | now |
| `floor_give`, `fog_volume`, `waveform_field` | `compute_pass_identity`, `vulkan_shader_readiness` | with the first tool |
| `reflection`, `ribbon_bursts` | nobody but `waveform` | with `waveform` |
| `waveform` | `waveform_ribbon_lab`, `compute_pass_identity`, one patch in `owner_render_parity` 216 | with the lab |
| `ribbon` | `ribbon_material_probe`, `ribbon_strip_probe`, `compute_pass_identity` | with the two probes |
| `defocus` | `extruded_bubble_lab`, `native/core/python/post_stage_check` | with that lab and the check's reference half |
| `probe` | `extruded_bubble_lab`, `native/core/python/eb_core_check` | the same |
| `heightfield` | `neon_lake_music_response` 318, `float_texture_check` | after that tool reads the core |
| `shafts` | one constant in `native_record_identity` 219, `shafts_composite_check` | constant moved, then with `target` |
| `target` | both labs, `ribbon_material_probe`, three native checks, a patch in `owner_render_parity` | last |

- **What the tools are for.** `compute_pass_identity` compares a compute pass before and after a change of its Python
  owner: with the owners gone it has no subject. The two ribbon probes were last changed on 7 November and their gates
  are closed. `waveform_ribbon_lab` and `extruded_bubble_lab` draw a composition the native core draws by itself now;
  Concrete Rain already has the follower's shape (`tools/labs/concrete_rain/native_lab.py`). The native checks compare
  the core with the old stage; they did their work at the port, and their reference half is the native reader's to judge
  (`native/core` is not mine).
- **Tests.** 41 files (12,700 lines, 400 tests) name a stage file; about 13 of them only for a constant or to forbid
  the import, and those stay. The rest fall into two groups. *The owners' own behaviour* (state given back, context
  affinity, release, buffers): goes with the owner. *Shader text the core draws too, run on an OpenGL context*
  (`test_ribbon_gpu`, `test_ribbon_material`, `test_scene3d_fog_volume` and the like): each needs one look, whether a
  native test proves the same; where none does, the shader text is tested through the small rig below. Another 33 files
  use only the compile helper and a context (Extruded Bubble's GPU tests); they stay.
- **Order, each a commit of its own.** (1) Split: values stay in the thirteen files, their drawing halves go to
  `tools/gl_reference/` with `gl_resources`, `gl_query`, `offscreen_target`; `lazy_gl` and the program cache go; the
  idle warm-up's list (`implementation_registry.py` 178) shrinks to what is left. This ends the product's part and lets
  C1 finish. (2) Delete the "now" and "first tool" rows, the probes and their tests. (3) The two labs, when their
  builders agree. (4) `target` and the native checks' reference halves, with the native reader.
- **Gain.** About 6,500 lines out of the product packages in step 1, and most of them for good in 2 to 4 with some
  5,000 lines of tests; fewer units in the idle warm-up; no more work to keep two renderers' texts alike. No speed.
- **Risk.** Step 1 low (moves; `test_native_path_gl_free.py` and `test_transition_gl_free_imports.py` hold it, and
  the shader hashes must stay the same). Later steps lose a reference picture for good, so they wait for a word from the
  lead. **Size** M for steps 1 and 2. **Collides** with Extruded Bubble's builder in step 3.

### C3. Whole modules nobody loads

- **Proof.** The reachability script, then each by hand (names in strings, `python -m`, `getattr`). It confirms the
  list of [AC-14](../Tasks/Hygiene.md) and adds `render_failure_log.py` and `streams.py`.

| Module | Lines | Goes with |
| --- | --- | --- |
| `core/lifecycle.py`, `core/threading/thread_stall_detector.py`, `utils/image_loader.py`, `utils/profiler.py`, `ui/widgets/edit_history.py` | 344 | nothing |
| `core/process/tuning.py`, `core/utils/decorators.py`, `core/presentation_image_coherence.py`, `startup_contract.py`, `rendering/dwm_timing.py`, `core/steam/events.py`, `ui/settings_dialog_cache.py`; `rendering/quick/render_failure_log.py`, `gl_programs/photo_surface.py`, `gl_programs/vortex_flow.py` | 1,119 | their own tests (about 750 lines), a branch of `tools/flicker_test.py`, two lines in `Transitions.md` |
| `core/performance/frame_budget.py`, `core/constants/sizes.py`, `rendering/gl_programs/slide_program.py`, and `core/constants/__init__.py`'s re-exports | 611 | `test_frame_budget.py`; only their package's `__init__` names them, which hid them from the first scan |
| `core/steam/mock_backend.py`, `rendering/native/streams.py`, `ui/tabs/settings_binding.py` | 311 | nothing: they are helpers of tests, so they move to `tests/` |

- **Stay:** `spectrum_display_bar_count.py` (the core's rule in Python, held equal by a test), the three
  `ui/studio/*_recorded_inputs.py` (run as `python -m`), the build and defaults tools, `core/smoke_flow.py` with
  `gl_programs/smoke_flow.py` (parked work for Extruded Bubble's builder) and all of `smp/`.
- **Gain** 2,400 lines, and the frozen build stops shipping them (it takes whole packages). **Risk** very low.
  **Size** S. AC-14's guard (a test that runs the scan) belongs to it, or the list grows again.

### C4. Dead members of living modules

In the product 370 names are used by nothing at all (3,080 lines with the modules above and constants) and 408 only by
tests (4,020). Counted by the script; the ones below were read by hand and are safe. Mirrors of shader arithmetic in
`gl_programs/` are not in this list: a test uses them to hold the shader to the arithmetic, which is worth something.

| Where | What | Lines |
| --- | --- | --- |
| `core/resources/manager.py` 454 to 640, 962 to 1031 | GL handles, temporary files, a picture pool | 185 |
| `ui/widgets/visual_controls.py` 309, 431 | `TriangleMapper`, `GradientMapper` (the Studio has its own) | 303 |
| `ui/tabs/shared_styles.py` 829; `ui/tabs/widgets_tab.py` 119 | `RecommendedMarkSlider`, `_RainbowGlowLabel` | 135 |
| `core/process/` | `IMAGE_DECODE` and its handler (`image_worker.py` 107), `poll_responses`, `log_all_health_diagnostics` | 110 |
| `core/animation/` | `animate_custom`, pause and resume, tick listeners, `set_target_fps`, `resolve_easing` | 150 |
| `weather/open_meteo_provider.py` 204, 452 | two entry points nobody calls | 85 |
| `rendering/quick/custom_layout_owner.py` 1647, 3792 | `move_visualizer_to_display`, an old commit check | 97 |
| `rendering/custom_layout_contract.py` 512, 523, 726, 891, 1259 | five helpers | 90 |
| `engine/` | `_cleanup_excess_displays` 6288, `set_same_image_mode` 7328, `_get_primary_display_size` 2297, `_get_distinct_display_sizes` 2315, `image_pipeline.py` 368, 402, 622 | 150 |
| `core/windows/reddit_helper_bridge.py` 193; `utils/text_utils.py` 5; `ui/widget_visual_roles.py` 336 | one function each | 108 |
| `utils/monitors.py` | most of it; `log_screen_configuration` | 120 |
| `rendering/gl_programs/` | `PLANAR_REFLECTION_GLSL` (`reflection.py` 45), `SOFT_LIGHT_GLSL` (`lighting.py` 10), `SHEET_FOLD_GLSL` (`sheet_fold.py` 31) | 102 |

- **One warning.** `move_visualizer_to_display` has nine tests: they prove a route the product no longer takes. Before
  it goes, the same nine cases must be shown on the route it does take.
- **Unsure, left out:** `SteamCardViewModel.content_fingerprint`, `request_session_helper_shutdown` (an installer or an
  older helper may call it), `core/settings/settings_manager.py` 388, 1860 and 2361.
- **Gain** 1,600 lines. **Risk** low, in commits of one area each. **Size** S to M. Do not touch `core/animation` and
  `core/process` while a player step works there.

### C5. Stored settings that steer nothing

- **79 of the 83 `ui.visualizer_bucket_states`.** Each mode's page in Settings is a button to the Studio
  (`spec_mode_builder.build_studio_owned_mode_ui` 80), so there is nothing to fold. Line 86 reads each state only to
  see that the key exists. The four `fullscreen:*` are used.
- **Bubble's and Spline Curve's bar colours** (`bubble_bar_fill_color`, `_border_color`, `_border_opacity`, the same
  three for `devcurve`). They come from `shared_bar_appearance`, which is on unless a mode says no
  (`visualizer_mode_registry.py` 113). Only Spectrum and Extruded Spectrum read the two colours
  (`spectrum.py` 275, `extruded_spectrum_values.py` 327), and no Studio page shows them for the other two. They are in
  the defaults and in 20 presets.
- **`devcurve_active_layer`**, known in [Hygiene](../Tasks/Hygiene.md).
- **Theme roles nothing draws**: two, known in Side defects; the format's next version drops them.
- The other keys are read, or declared by a control or a mode's specification.
- **What changes.** The keys join `visualizer_retired_modes.py`, the way every earlier key left; presets through their
  repair tool; the registry's flag turns off for the two modes. **Gain** clarity. **Risk** medium for its size: stored
  profiles and the operator's own presets are touched, so this is the lead's decision and not part of a clean-up that
  promises to leave stored settings alone. **Size** S.

### Checked, and alive

`transitions_tab.py` and `setup_page.py` (`_build_*`, `_save_*` called by composed names),
`core/feeds/mc_snapshot_bridge` (a migration still needed), the Visualizer's switch experiment (an opt-in driver),
Minimize (parked on purpose), `core/build_qml_contract.py` and the defaults tools.

## 4. Tests that cost or lie

### D1. Five Arrange tests compare a card Qt has not laid out

- **Where.** `tests/test_arrange_saver_geometry_parity.py`, `_make_runtime` (56) and the readers of
  `presenter.geometry_for` (172, 520, 622, 688, 399).
- **Proof.** Arrange's meter polishes its window (`preferred_size_measurement.py` 236, `polishItems`), the test's saver
  side has a window that never draws, so its `Column` keeps the first, narrow height: 185 against 119. The file's last
  test (795) compares with a card in a drawn window and agrees. So the product is right and the test reads too early.
- **What changes.** After `bind_families` the test polishes every retained card (`QQuickItem.ensurePolished`, present in
  our PySide6) until the preferred size stands still, as the meter does, then lets the presenter settle.
- **Gain.** Five true tests instead of five red ones. **Risk** none for the product. **Size** S. Not built, so not
  proven: the cure is read, not run.

### D2. The two slow files

- **Where.** `tests/test_settings_dialog.py` (52 tests) and `tests/test_appearance_conversion.py` (97), and
  `tests/conftest.py` `_forget_active_theme` (699).
- **Proof, measured** (whole files, one at a time, other builders' work beside them): 233 and 218 s. The profiles name
  two causes, neither of them the building of a dialog or a set of themes.
  - *Dialogs pile up.* A test closes nothing, so its dialog lives on. The next dialog activates the theme, which
    restyles every living dialog (`shared_styles._restyle_live_widgets`), and the fixture above does it again at the
    end: 50,000 `setStyleSheet` calls, about 210 of 258 profiled seconds. The first tests take 1 s, the last 12.
  - *Waiting for the disk.* `os.fsync` takes 62 ms here. 1,000 of them in the preparing and 1,960 in the tests are
    192 of 236 profiled seconds of the conversion file. Each `SettingsManager` on an empty folder pays 0.4 s so.
- **The cure, tried** (a plugin beside the repository, nothing changed in it): `os.fsync` does nothing, and a test's
  `SettingsDialog`s are deleted before the theme is reset. Both files together: **39 s instead of 451**, 148 pass.
  The one failure is a find: `ui/settings_dialog.py` 1680, the tab fade's end, writes to a dialog that is gone. The
  test's animation manager outlives its dialog; in the product the manager is retired with the dialog
  (`settings_session.py` 613), so I read it as the test's fault, but the slot should ask whether its dialog lives.
- **What changes.** Both go into `tests/conftest.py` for every test. A test that judges the flushing itself brings its
  own `os.fsync` already (`test_settings_slice4_audit.py`); a marker keeps the real one for any other that needs it.
- **Gain.** Seven minutes in these two files. 47 files build a Settings dialog and 179 make a settings manager, so the
  whole run gains more; not measured. **Risk** none for the product. **Size** S.

### D3. The runner's lane and its times

*Settled 27 Dec:* a whole run remembers its files' times; the lane stays by name, because sorting by what is drawn made
a run longer, not shorter ([Hygiene](../Tasks/Hygiene.md)). The gain is in the slowest tests, at work since then.

- **Where.** `tests/run_chunked.py` `_gpu_exclusive` (words in the name), `_load_durations` (511),
  `tests/chunk_duration_baseline.json`.
- **Proof.** Hygiene has the lane: 151 of 259 files in the one-at-a-time lane draw nothing, 95 that draw run beside
  others. Beside it: 470 of 1,589 files have no time in the baseline and count as 4, 12 or 45 seconds by name, 42 listed
  files no longer exist. Only the isolated runner writes what it learned (554); a balanced run writes `durations.json`
  into its own folder (837) and nobody reads it, so the usual whole run never learns.
- **What changes.** `tests/conftest.py` notes per file whether a window was hosted, the hidden host opened or a GL
  context made; the balanced run merges times and lanes into the learned file, which the next run reads; the name rule
  is left for a file never run. The tracked baseline is written again once, by a switch.
- **Gain.** The whole run gets shorter by an amount I did not measure: the one-at-a-time lane loses more than half its
  files. And 95 drawing files stop disturbing each other. **Risk** low for the product, medium for the first run
  (hidden contention shows). **Size** M.

### D4. Tests that prove nothing

- **Proof.** Counted over 14,500 tests: 1,197 judge a source file's text. In 53 of them every check is "this text is
  not there", and 420 single checks in 132 files forbid a name that exists nowhere in the repository any more. Fifteen
  whole tests consist only of those, for example `test_settings_dialog.py` 293 and 410, `test_weather_runtime.py` 102,
  `test_tendril_retirement.py` 39, `test_settings_callers_slice4b.py` 161, `test_gmail_settings_roundtrip.py` 233.
- **Judgement.** They cost almost no time. They mislead in another way: `test_settings_dialog.py` 444, 450 and 464 prove
  by text that work is cancelled at close, and would stay green if the cancelling broke. A guard over all files
  (no environment reads, no preset names) is worth its place; a check that a retired method has not come back is not.
- **What changes.** The fifteen go. The text tests of behaviour in `test_settings_dialog.py` (293 to 299, 444 to 475,
  538 to 550) become tests that act, or go where one exists (305 and 339 already act). The
  rest go when their file is touched. **Gain** small. **Risk** very low. **Size** S.

### D5. Tests that only keep dead code alive

Named with their subjects in C2 to C4: ten files with C3 (about 750 lines), the owners' tests with C2, and single tests
of dead members with C4. `test_worker_latency_tuning.py` (208 lines) and `test_decorators.py` (292) are the largest.

### D6. Three tools and one guard that no longer measure

- `tools/preflip_pack.py` compares "before the flip" with "after"; the flip is done, its Python side is gone, and its
  control figure is always empty. It goes with its three tests; the stored baselines under `tools/baselines/preflip/`
  (79 files) stay only where `Docs/Reference/Benchmarks.md` cites them. `live_check_transition_session.py` is used by
  the live check and stays.
- `tools/frame_trace_report.py` expects events 19 to 23, 66 and 67. Only `test_preflip_session.py` still makes any of
  them, so it warns on every trace. The events leave the report and `core/performance/frame_trace.py` 52. Its other
  figures are in daily use.
- The replacement the plan asks for, a count of passes, draws, dispatches and uploads per frame from the core itself,
  is `native/core` work and goes to the native reader.
- `tests/test_qrhi_texture_formats.py` reads `rendering/` only; `widgets/` with its shaders joins it, with a planted
  control. One hour.

### Looked at besides

- 19 tests have no assertion of their own. Read one by one: seven are fixtures or fakes whose name starts with `test_`,
  the others prove that a call does not raise, or that forbidden work is not done. Good.
- `test_visualizer_presets.py` 1561 compares the operator's presets with a built Dashboard and is skipped wherever none
  is built. Presets are not tested, so it can go.
- Many tests of the native core and the Studio skip themselves, or run on the degraded display, in a worktree without
  `release/native_module/`. They say why, but a green run there proves less than it seems. The runner could print how
  many it skipped for that reason. One hour.
- Nothing was found that reads the operator's own profile (`tests/conftest.py` 18 to 25 moves it away for every test).

## 5. Found on the way

- **Each tab click in Settings waits 0.15 s for a fade nobody sees.** `ui/settings_dialog.py` 1683 and 1693 animate
  `windowOpacity` of the old page, and only at its end change to the new one. Qt applies that property to windows, and a
  page is a child, so the picture stands still and then jumps. Read in the code, not looked at. Cure: change the page at
  once, or fade with what the rest of Settings uses. It also removes the late write to a closed dialog (D2). It changes
  behaviour, so it is the lead's word. **Size** S.
