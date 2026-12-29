# Deliver the quality of life round

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The quality of life round, which comes before the new modes. First the order of work: the open items a user would
feel most. Then the rules of the round, what is built and waits to be accepted, and what is still to be built. A closed
box leaves this page. New ideas are collected in [QoL Suggestions](../QoLSuggestions.md) until the operator marks them.

## Index

- [Order of work](#order-of-work)
- [Rules of this round](#rules-of-this-round)
- [Built, to be accepted](#built-to-be-accepted)
- [To build](#to-build)

## Order of work

What a user would feel most, first. Each line leads to its box.

1. [Find a setting](#find-a-setting).
2. [Presets by picture, in one's own order](#presets-by-picture).
3. [A run on OpenGL says so where one sees it](#opengl-says-so).
4. [Steam: last seen, players now, release and discount](#steam-lines).

## Rules of this round

- **Control alignment in Settings.** Every combo box and spin box sits left-aligned in its row. A combo box is as wide
  as its longest item plus a small padding, never clipped, never oversized. One rule in the shared styled controls: no
  width constant in a tab, no pinned minimum width in a test, no timer or poll. Checked on every tab and the Studio at
  100 % and 150 % DPI on full-resolution crops (`tools/settings_border_experiment.py --controls`;
  `tests/test_control_alignment.py`, `test_spin_columns.py`, `test_studio_control_alignment.py`). An offscreen capture
  cannot judge the Studio (QML) or a popup's own width.
- **Backgrounds of captures** (operator): "Varied backgrounds for tests should use one of my wallpapers or two for light
  and dark". Every capture, probe and brief that needs a backdrop uses a dark and a bright PERSONALSET wallpaper
  (`Usu_Underwater_Lab_1440p.png`, `656207.jpg`; `--wallpapers` names others), never a generated pattern.
- **Material previews** (operator): "should always have a varied background to judge value properly". Before and after
  sit over several hues with light and dark regions, on at least one light and one dark theme, and the text contrast on
  cards and controls is measured.
- **Studio material density** (operator: "about 30% less dense"): `MATERIAL_DENSITY = 0.70` in `ui/studio/theme.py` for
  cards, controls, toolbar and title bar; the window surface and opaque themes are untouched.
- **A changed Studio commit route** runs the Studio's drag, lifecycle and view tests before merge. A brief for them says
  that the tests keep their own windows off screen and the environment is not changed (Qt's offscreen platform puts the
  native path on the software renderer and fails hundreds of tests). The sphere test needs the compiled core, so it runs
  in the main checkout.

## Built, to be accepted

- [~] **Overlay control glyphs** (operator): Pause (Resume while paused), Settings and Exit at the top right with
  tooltips, the role `overlay.control.glyph` ([design](../Future_Work/Pause_Controls_and_Hidden_Work.md), decisions
  6-8). Minimize is built and not drawn until SMP needs it ([Minimize options](../Future_Work/Minimize_Options.md)).
  Left, last and optional: a background-aware colour, once per image on the decode path, left out if it costs anything
  recurring.
- [~] "Colour" everywhere in Settings and the Studios (words only, keys unchanged;
  `tests/test_colour_label_spelling.py`). Colour rows' labels line up with the rows around them, in one size.
- [~] The General page's shadow amounts are ordinary form rows.
- [~] **Studio leftovers:** the "Preparing the production scene" chip takes the panel's colour, so a light theme's text
  can be read; fixed widths hold their words in the widest interface font.
- [~] **Context Menu settings** (operator), Layout, Context Menu: each row can be turned off, with a live preview built
  from the production menu's own entries. Contract: [Spec](../../Spec.md), "What the right-click menu holds"; tests
  `tests/test_context_menu_rows.py`; pictures `.artifacts/evidence/settings/context_menu_pill/20261222_first/`. No
  further row (slideshow pause, a fullscreen shortcut, source choice) is added without the operator's choice.
- [~] **The Capture Studio draws over a real wallpaper** (operator)
  ([Release Media](../Reference/Release_Media.md), "A wallpaper behind a capture"); release showcases keep their grey.
  - [ ] Unproven: a capture drawn over the picture (needs the native core;
    `tests/test_capture_studio_vulkan_gpu.py`).
- [~] **An orbit option in the Capture Studio:** "Let the camera circle", where a mode has Auto Rotate, at the mode's
  own speed or a chosen one (`release_media.py --orbit`).
- [~] **Release showcases that make themselves** (operator: "The tool sounds like a good idea"): Border Studio's
  Showcase and Close-ups pages, ten slides in about five minutes. How it works and its rules: [Release
  Media](../Reference/Release_Media.md), "The showcase that makes itself". To accept, on the operator's words and the
  lead's look: the chosen moment of a Visualizer on every slide; public-safe headlines; real friend names and avatars
  ("fine"); a calm System Stats example; no card over a face or a clock over a figure; no film that jumps when it begins
  again; no two slides alike; a proposed show that opens with its strongest slide; the latest cards' fixes
  (`.artifacts/evidence/media/showcase/20261223_round_five/before_after.png`).
  - Nothing is uploaded without the operator's yes. Whether `gh` can attach a picture to release notes needs one test.
- [~] **A layout load keeps the windows** (operator): the widgets and the Visualizer fade out, are renewed and fade in;
  windows, wallpaper and data stay (`engine/layout_load.py`, [Spec](../../Spec.md), [Contracts](../Contracts.md)). The
  renewal holds the GUI thread once for 340 to 500 ms behind the faded layer (measured on the operator's nine slots).
  - [ ] **Step 2:** a widget shown before and after is not renewed; it keeps its data and moves to its new place (328 of
    the 728 widgets of those loads), so the block falls to about 280 ms; the Visualizer stays when mode, preset and
    display do. If a running photo change must not stand still at all: admit the rest a widget a turn, behind the closed
    gates, with the request pending until the last.
  - [ ] **To prove:** every slot pair from test-made slots ends equal to a fresh start (owners, places, z-order), with a
    control; loads in quick succession, during a transition, with an Expanded Visualizer, in Edit, with Settings open;
    no wallpaper change and no black frame; the time from the key to the last fade.
- [~] **A layout slot shows itself before it loads** (operator: "duplicates occur by accident"): a digit shows the
  slot's preview and the same digit loads it; saving over a used slot takes two presses. Rules: [Spec](../../Spec.md),
  slots; owner `engine/layout_slot_previews.py`. The operator's words that shape it: "say a 4s grace period before
  sliding back away"; both loading and saving over take two presses ("Yes, both"). The scene behind a preview is never
  darkened. To accept: the preview on a dark and a bright wallpaper, on two themes, and the README's key table.
- [~] **Our apps know of each other, and the Dashboard pauses while our screensaver is on the screen** (operator: "we
  only ever want one visualizer and one audio core going at once"): `core/running_apps.py`, `PAUSE_SAVER` in
  `engine/pause_owner.py`; rules in [Contracts](../Contracts.md), "Which of our apps run", and [pause decision
  21](../Future_Work/Pause_Controls_and_Hidden_Work.md#3-decisions-lead-11-dec).
  - [ ] Linux: a socket file left by a crash is cleared at the next start (`QLocalServer.removeServer`,
    `core/running_apps.py`): kill the app there once and start it again.
- [~] **Shaders prepare themselves ahead** (operator: it may run beside Settings, but must survive being interrupted):
  `rendering/quick/shaders_ahead.py`, the strip in Settings and the line on the card; the operator has not seen them.
  Design and what was measured: [Shader preparation](../Architecture/Shader_Preparation.md). Left: [its
  sheet](Design/Shader_Preparation.md), the list before the next public release (not before the operator's own builds).
- [~] **Wallpaper sources** (operator: "the higher in the panel the more likely ... a little less stagnation"): one
  order for feeds and pools, drawn by chance with row i weighted 1 / (i + 2); more varied listings; retired pictures
  remembered 60 days; new Wallhaven themes (Gaming, Anime and others); one list page where rows are dragged. Owner:
  [Wallpaper pool selection](../Reference/Wallpaper_Pool_Selection.md). To accept: the page and what it shows over days.
- [~] **System Stats over the fullscreen Visualizer, by choice** (asked for twice by the operator): top right, off until
  switched on ([System Stats](../Reference/System_Stats_Widget.md), 9.1).
- [~] A shipped preset added, moved or removed never loses a stored choice, and a mode's default is its first preset,
  whichever stands there ([Persisted Input Compatibility](../Architecture/Persisted_Input_Compatibility.md), "Visualizer
  preset references").
- [~] Guided Setup: the Ready summary lists the Borderless choice, and the step label names both choices of its page.
- [~] No reader of the theme catalogue runs after the Settings dialog is destroyed
  (`tests/test_settings_session_l2d_revert.py`).

## To build

- [~] <a id="numbers-without-shaders"></a>**The engine moves Extruded Bubble without reading its shaders.** Asked for
  that mode, the engine's process loads 18 ms (it was 140), so the fading picture's longest stand is 19 ms, not 68,
  beside 13 in ordinary running. The numbers its steps need live in modules without shader text
  (`core/extruded_shelf.py`, `extruded_ice.py`, `steady_clock.py`, `sky_lattice.py`, `water_sun.py`;
  `widgets/spotify_visualizer/extruded_bubble_ice_lumps.py`), and the registry's `first_step_modules` name those.
  `tests/test_steps_load_no_shaders.py` runs real steps of every mode and refuses `portable` and any shader text but the
  few pieces it names (Neon Lake's steps still hold its sky's).
  - *Measured* 28 Dec, before and after in turn, medians of 8 clicks and 6 loads, each a new process, compiled modules,
    beside other runs, the engine's process alone; not in the running saver. Neon Lake's step load went from 8.9 to
    11.4 ms.
  - *The records,* which the interface's process loads once a mode, in ms with Bubble drawn already, and in brackets
    from a bare process: Waveform 36 (94), it was 69 (125). Unchanged, since their field lists are read out of the
    shader text: Extruded Bubble 117 (348), 78 of it the text; Neon Lake 48 (271), 23; Sphere 12 (238), 3; Extruded
    Spectrum 10 (98), 3. **They stay so (28 Dec):** a click pays it only where the modes were not loaded ahead yet, and
    a generated table of fields would be one more file to keep in step.
- [~] <a id="find-a-setting"></a>**Find a setting.** One box above the sidebar finds a setting by its words, goes to the
  control and marks it ([how](../Architecture/Settings_Architecture.md#find-a-setting)). A Visualizer's setting leads to
  the button of its Studio, not into it. Built, audited and mended (29 Dec); to be accepted.
- [~] <a id="one-switch"></a>**One switch for the Visualizer, not two.** `enabled` stays, "Enable Visualizers"
  (`visualizers_enabled`) is gone: one tick at the head of the Visualizers page, the same in Guided Setup, a loaded
  layout and an imported file; the family's own on the Widgets page stays. On only where both were
  ([what older files become](../Architecture/Persisted_Input_Compatibility.md)). With it off the page's lines stay in
  place. Guided Setup's list still scrolls after six modes ([side defects](SideDefects.md)). Audited; not tried in a
  live saver.
- [ ] <a id="presets-by-picture"></a>**Presets by picture, in the order one likes.** Small pictures in place of the
  names on the slider, dragged into order; Preset Repair's Reindex is then not needed for that. A shipped preset's order
  is the operator's to set, a user's own order is a setting. Area: `ui/tabs/media/preset_slider.py`, the menu's Select
  Preset.
- [ ] <a id="opengl-says-so"></a>**A run on OpenGL says so where one sees it.** The operator wants OpenGL as the last
  resort and never silently. Today the only words are "This Start Runs On OpenGL" under Settings, Display, Quality, and
  the log. Settings names it once at the top when it opens, with a way to that row. Never on the photos.
- [ ] <a id="steam-lines"></a>**Steam, public data on the cards.** Abandonment Issues says how many play the game now
  (operator: "a solid idea"), Games You Follow says "Out in 12 days", "35 % off until 3 January" and the review score,
  Achievement Pulse how rare each achievement is. Game numbers only, no key, no account:
  `ISteamUserStats/GetNumberOfCurrentPlayers`, `GetGlobalAchievementPercentagesForApp`, and
  `IStoreBrowseService/GetItems` (already asked for artwork; add `include_release`, `include_reviews`,
  `include_basic_info`; undocumented, so without an answer the line is left out). A price needs a two-letter country:
  the user's choice, never guessed. Area: `core/steam/assets.py`, the three cards.
- [ ] **Steam, what the linked key already gives.** Friend Pulse says when an offline friend was last seen (operator:
  "last seen is good as well") and since when they are a friend: `lastlogoff` and `friend_since` are fetched and
  dropped. Then a card of the last two weeks' hours (`playtime_2weeks`) with level and badges
  (`IPlayerService/GetSteamLevel`, `GetBadges`). No new permission or key. Area: `core/steam/friend_pulse.py`.
- [ ] **A GPU figure that can be trusted at any clock** (operator: high usage "is sometimes at a low clock").
  - [~] The performance text and the usage log give GPU ms a frame of the mode shown, clock, load at full clock (the
    System Stats card's number) and watts; nothing is read while the text is off. The ms are the mode's alone, the rest
    is the whole card's. AMD and Intel show what their drivers tell.
  - [ ] Check: one mode at the clocks the card picks itself, quiet and busy. Ms times clock stays about the same; the
    plain % does not. The card's clock and power limits are never set without the operator's yes for that run.
- [ ] **GPU load on the System Stats card, other makers** (operator: "it could just gently fail and not show a
  section"). NVIDIA is built ([System Stats](../Reference/System_Stats_Widget.md) 4.5; hardly any reading near full load
  yet).
  - [ ] AMD and Intel. The row shows only while load, clock and highest clock all read well (watts may be missing);
    anything else takes the row away with one log line, never a zero, a guess or Windows' counters. First find, for each
    maker, whether a low clock is idle or held back (NVIDIA says so: `clock_to_spare`, `clock_unheld`); without that the
    number jumps, and the lead decides that maker's form before a reader is written. No such card here, so the log and
    the page say "not tried on real hardware". Sources, from the makers' pages:
    - AMD, Windows, ADLX: `GetCurrentGPUMetrics` (`GPUUsage`, `GPUClockSpeed`, `GPUTotalBoardPower`), highest clock from
      `GetGPUClockSpeedRange`; library name `ADLX_DLL_NAME`.
    - AMD, Linux, `amdgpu`: `gpu_busy_percent`, `freq1_input` (Hz), `power1_average` or `power1_input`, highest clock
      from the last line of `pp_dpm_sclk`.
    - Intel, Windows, IGCL (64-bit only): telemetry call and fields not confirmed; look at `ctlPowerTelemetryGet` first.
    - Intel, Linux: the clock is in the kernel's files; no cheap load figure was found.
  - [ ] Tests with a made-up library for AMD and Intel: good, absent, failing halfway, nonsense, failing for good after
    a good start (NVIDIA's are in `tests/test_gpu_load.py`).
  - **The lowest cost, as a rule** (operator: "we must use the lowest cost way yes?"): the driver's library in our own
    process, never a started program or Windows' counters; a whole reading under 0.1 ms, its start off the GUI thread
    after the first picture; nothing loaded or read unless a GPU figure is on screen; a picture item changes only with
    its number. A library that costs more, measured, is not used.
- [ ] **Extruded Bubble's presets as whole scenes** (operator: "their default positions must not lose
  fidelity/activity/busyness"): each curated preset is checked from the default view, four sides, above, below and a
  travelled position against [Target](../Reference/Extruded_Bubble/Target.md) section 8, and gaps are filled where the
  default view loses nothing (stills and a 10 s WebP before and after, full resolution, judged by the lead). Where it
  cannot be done, the preset stays and the record says so. Authored through the spec's controls and
  `tools/visualizer_preset_author.py`; no test on preset values.
- [ ] <a id="free-pan"></a>**Panning feels unnatural, and is held back where it need not be, as in Ice Passage**
      (operator, 28 Dec). **Decided by the operator, 29 Dec: the picture follows the pointer.** Drag right and it goes
      right, the same for the held right button, Alt and the Studio; this ends the direction of 11 Nov in
      [Contracts](../Contracts.md). Measured 29 Dec (`.artifacts/handover/retired/agent-a9b2ad1a00682d5a9/REPORT.md`,
      with its script): sideways everything runs against the pointer and only some 170 of 300 pixels far, up and down
      with it; from home Ice Passage answers neither right nor up, Night Water not up; after flying 10 units the same
      drag moves things three to four times as far; and past an end nothing answers until the way back is made up. To
      build: what lies under the pointer stays there, by one distance taken at the press; in scenes that go on a drag
      moves the stored `camera_position`, which only `bound_eye` ends; Neon Lake and Concrete Rain keep Pan X and Y with
      their ends; Waveform Ribbon stays as it is but for the direction. Old views and presets load to the bit.

      **The limits of a pan, before and after** (Pan X and Y are parts of the card's width and height, 0 in the middle;
      `bounded_scene_pan` widens or narrows them with the zoom):

      | Scene | Until 29 Dec | To be built |
      | --- | --- | --- |
      | Extruded Bubble, every look (it goes on) | the point one turns about stays between 15 and 85 % of the card: Pan at most 0.35 to each side at zoom 1, its sliders 0.5 | only the room of the eye, `bound_eye`: the world's box less its clearance, 15 to each side, 5 up and down (`core/settings/extruded_bubble_camera.py`), above the ground; Pan X and Y keep what is stored |
      | Neon Lake (a middle) | the anchor between -50 and 150 %: 1.0 to each side at zoom 1, the sliders 2.0; the eye's box ends a pan up | the same ends |
      | Concrete Rain (a middle) | 0.1 to each side, `concrete_rain_camera.PAN_LIMIT` (40 to 60 %) | the same end |
      | Waveform Ribbon | 15 to 85 %: 0.35 to each side | the same end |
      | Sphere, Extruded Spectrum, the flat modes | no pan | no pan |

      At every end the pan stops, and dragging back answers at once. The distance taken at the press is held within
      bounds, so that a drag over far water does not throw the camera.
- [ ] **Border Studio's Showcase page** (operator: audit and care; the failures it had are cured and held by
  `test_showcase_core.py`).
  - [ ] The number of slides means what it says: number and ticks never disagree, and the button says how many are made.
  - [ ] Output folder as the Borders page has it, one control for both pages.
  - [ ] Output size in percent beside the MB limit, with the pixels written out.
  - [ ] While it works and after: which slide of how many, time left, the pictures as taken; a failed slide with its
    reason and a button to make that one again.
  - [ ] A UI and UX pass, whole picture first, to the operator before it is finished.
  - [ ] An audit by someone who did not build it: every wait, every way a slide can fail, a run cut off halfway,
    leftovers in scratch, and time (42 s allowed for a slide that takes about 20).
- [ ] **The Reddit card** ([all five sources](../Reference/Reddit.md) are down, three for good). **Decided by the
  operator: nothing changes until Arctic Shift's maintainer is back** or gives it up ([its
  issue](https://github.com/ArthurHeitmann/arctic_shift/issues/99)). The lead's proposal for then: dead sources leave
  Settings and code, a stored choice becomes Arctic Shift, the card says how old its posts are and why in plain words,
  Guided Setup does not offer it without a source, and Feeds offers a few communities (Lemmy, Hacker News).
- [ ] **One look for on and off** on every page: most switches are round dots that look like a choice of one. And a page
  whose folders are all shut opens its first. Area: `ui/settings_theme_spec.py`, the buckets' start state.
- [ ] **A beat map per song** in our own player: [the audio core's
  design](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#a-beat-map-per-song), after the player's own process.
- [ ] **Say why a build is needed, and how far a package is** (Build Foundry): a short reason beside each optional
  build, and compiled, packed and checked-when-installed kept apart, linking the existing receipts.
- [ ] **Keep real build failures apart from notices** (Build Foundry): cache, network and visibility notices in their
  own group, the full logs a click away; when unsure whether a run was started, it offers to find it.
