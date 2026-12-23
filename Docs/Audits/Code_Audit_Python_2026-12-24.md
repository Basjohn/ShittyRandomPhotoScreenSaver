# Code audit, the Python side (24 December 2026)

Step 14b of the [live plan](../../Current_Plan.md), read at `ae59f66c7`. It looks at `core/`, `engine/`, `rendering/`,
`sources/`, `ui/`, `utils/`, `weather/`, `widgets/` and their tests. The native cores have their own reader. Reading
only: nothing was drawn, built or changed. It is evidence, not authority; what is built is decided by the lead.

**How a proof was made.** Three scripts over the whole tree (names used nowhere else, modules no entry point reaches,
functions with the same body under other names), then every finding by hand in the source, with names that travel as
strings searched too. "Product" means reachable from `main.py`, `main_dashboard.py`, `main_diagnostic.py` or the Reddit
helper, late imports and module names in strings included.

**Sizes:** S up to half a day, M one to two days, L more. **Collides** names work under way in the same files.

## Index

- [1. What the player needs of the app first](#1-what-the-player-needs-of-the-app-first)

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
