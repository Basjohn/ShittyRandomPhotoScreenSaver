# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: what was found in passing and is not mended yet, each with its cause, its cure
and its owner, grouped by where it lives. `[~]` is mended and waits to be accepted. What is closed leaves this page;
watches with no work owed are in the [Watchlist](Watchlist.md).

## Index

- [Extruded Bubble](#extruded-bubble)
- [Other Visualizers](#other-visualizers)
- [Settings, themes and widgets](#settings-themes-and-widgets)
- [Start, transitions and shaders](#start-transitions-and-shaders)
- [Music player's core](#music-players-core)
- [Tests, tools and packaging](#tests-tools-and-packaging)

## Extruded Bubble

<a id="ice-passage-breath"></a>
- [ ] **Ice Passage's bubbles react worse than Preset 1's** (operator, 27 Dec, after setting many of its controls anew:
      "do not react as well as Preset 1's bubbles, when the newly added push triggers it is too fast to decay and the
      breathing that does occur judders on the way down. I must stress No other preset has these issues"). Three faults,
      asked for in the operator's own words, so the reaction may change here, and here only: the weaker reaction, the
      push that is over too soon, the judder while a bubble shrinks. Preset 1 and every other preset stay to the bit.
      Known so far, from the code and the two presets; none of it is proven to be the cause:
      - Same in both: Sensitivity, audio block (512), Decay .8, Sustained .6, Extra Calm 1. So the music reaches both
        alike; look at what is made of it.
      - Swell Push and Swell Pace (27 Dec) are above 0 in no other preset. The push is handed out with a time constant
        of a tenth of a second (`_PUSH_EASES`) and has no slower way out. The pace follows the drawn radius at once, so
        a bubble that shrinks also slows down, by the same steps.
      - A drawn radius turns back only after .35 x Smoothing of the bubble's radius: .21 at Ice Passage's .60, .19 at
        Preset 1's .55, on bubbles 1.6 times as large, so each held step and its release is wider on screen.
      - Ice Passage alone has Leader off, collisions between small ones only, 21 to 27 small bubbles (Preset 1: 110 to
        150), Breathing .14 to .67 (.3 to .6), a steered Diagonal drift with a wandering stream, and frost, chunks and
        dust that grow with the passage.
      First step: both presets through the simulation on the recorded songs, the drawn radius, its speed and the way
      gone of each big bubble frame by frame; then one difference at a time from Ice Passage's value to Preset 1's until
      the judder goes, Swell Push and Pace at 0 first. Reversals and uneven steps are counted on the way down only.
      Then in motion on the operator's settings, beside Preset 1. Owner: the lead.
- [ ] **A bubble before the lens may cover half the view on a loud beat.**
      R-219 fades a bubble that takes more than 0.30 of the view (gone at 0.52), but by its steady radius (on purpose: a
      breath must not refocus the lens), while it is drawn with its breath on it: up to 3.3 times as large with a wide
      breathing range (Indie Gogo over 14 seconds of the showcase's recording: median 1.45, one frame in twenty 2.9).
      Cure to weigh: judge the fade by the radius at the top of the preset's breath, which is as steady over a beat as
      today's. Tried and taken out on 27 Dec: letting such a bubble go on the beat itself, since a loud hit then decides
      which bubbles there are. Owner: as the next one's.
- [ ] **A bubble that eases out before the lens leaves its brightest highlight behind** as a loose pale smudge (26 Dec,
      both looks on the ice's orbit), because that light is many times brighter than white and still shows at a
      twentieth of its strength; ice on it turns into a dark veil. Rarer since 27 Dec, when such a bubble is let go for
      good. Cure to weigh: the highlight fades with the square of the glass's share. Owner: Extruded Bubble's builder,
      together with the [dissolve](VisualImprovements.md) (box 13): the same glass, one film for the operator.
- [ ] **Hidden solids may be shaded all the same.** A
      fragment drawn into the scene's shared target ends in `srpssItemOnly`, which may throw the pixel away; with a
      depth write the driver then tests depth after shading, so drawing front to back saves nothing. Extruded Bubble's
      leaves, stems, rock and shelf solids (`extruded_bubble_program.py`, `extruded_bubble_shelf.py`) are drawn that
      way. Cure: `layout(early_fragment_tests) in;` in each such fragment that neither writes its own depth nor cuts a
      shape out by throwing pixels away; measure before and after. Owner: Extruded Bubble's builder.
- [ ] **The inner ring of a big, out-of-focus bubble near the eye is stepped: to be smoothed (decided by the lead, 27
      Dec)** ([the rule](../Guardrails.md#accepted-looks)). Looked at in normal size: the steps show there too, on the
      bubble at the upper right of picture 2168 of `cindarellaman_heavy2`, and the glass of before the cuts has them as
      well. The picture is `near_bubble_stepped_ring.png` in
      `.artifacts/evidence/visualizers/shared/held_faults/20261227_lead_look/for_operator/`. Likely cause, not proven:
      the near layer's blur is read from a smaller copy, chosen by the widest blur of the layer (`DefocusStep`,
      `u_defocus_level`), so a bubble that is only a little out of focus comes back up in blocks. Where: the gather in
      `native/core/shaders/defocus_gather.frag` (its fine taps, which read the full size, and the share of the wide ones
      from the smaller copy). First prove which of the two, by switching each off. Owner: the builder of the cores, with
      a build of the core that is due anyway.
- [ ] **Light Veils costs about 3 ms at 4K.** Owner: the core's item 5, the exact
      cuts.
- [ ] **A Studio slider that sets a pace throws the pattern once after a long run.**
      Where a pace comes from a setting (Extruded Bubble's surface way, light width, path length), a new value applies
      to the whole way gone so far, so the pattern jumps while the slider moves. Cure: keep the way gone at a change and
      count from there. Owner: Extruded Bubble's next builder.
- [ ] **Ice Sheet leaving 0 changes the shafts and Light Veils in one step,** from the open water's to the ice's (45 of
      255 apart on average); the water, the sun and the floes change smoothly.
- [ ] **One ice lump grows a stretched, glassy neck** (back view at 28 s of the test song, pixels 1470-1540 x 760-835
      of the 1080p picture).

## Other Visualizers

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] <a id="spline-ghost"></a>**Spline Curve's ghosting is a switch that does nothing.** Settings
      offers "Enable Ghosting", "Ghost Opacity" and "Ghost Decay", and no picture changes with them:
      `devcurve_frame_runtime.py` says that the old renderer never drew a ghost either and that none is drawn on
      purpose. Decided by the lead, 27 Dec: the three controls go, as
      the mode was accepted without a ghost. A saved value of theirs is read and dropped without a word. Owner: the
      lead, with the [stored settings that steer nothing](DeadCode.md#order-of-work) (box 4): the same way out.
- [~] **Back Alley's cables stood in steps while the view moved: mended 27 Dec, to be seen by the operator, who had
      called the stills jagged.** Each cable is now drawn where it hangs, by its own numbers ([a moving
      view](Design/Concrete_Rain_Handover.md#a-moving-view)), by Native, DLSS and FSR; the finished picture is the same
      to the bit. Left as it was: the lit window behind them is a blot until the view stands still. Evidence
      `.artifacts/evidence/visualizers/concrete_rain/turning_cables/20261227_assessment/`.
- [ ] **Stair-stepped sheet edges on Waveform's ribbons: to be
      smoothed (decided by the lead, 27 Dec)** ([the rule](../Guardrails.md#accepted-looks)). The lead looked: visible
      in normal size at 1920x1080, hard to see at 4K; the picture is in
      `.artifacts/evidence/visualizers/shared/held_faults/20261227_lead_look/for_operator/`. The other seven faults on
      hold were light, water or gone, and are off the list (`AUDIT.md` there). The lower edge of a steep sheet shows
      steps under the rim where a bright strand crosses it. Old and new builds alike. Checked 23 Dec: the threads and
      rims beside it are clean now, the body's own cut edge still steps (the same preset, 1920x1080, 22.0 s of
      `1985_loud1` at 1700, 730 and 940, 560): its
      Filament Body of 0.7 fades only partly at its end. Read in the code: `weaveOutline` and `weaveLightOutline`
      (`rendering/gl_programs/ribbon.py`) multiply the edge's fade by that same Filament Body, so 0.7 leaves about a
      third of the sheet standing at its last pixel; at 1 the edge is whole. Owner: the lead.
- [ ] **The bars hear other frequencies on a device that does not run at 48 kHz.** The capture opens at the device's own
      rate (`utils/audio_capture.py`), but `widgets/spotify_visualizer/bar_computation.py` spreads the bars over the
      transform's bins by number, so for one block size a bar lies about 8 % lower at 44.1 kHz and twice as high at 96
      kHz. Neon Lake (`shockwave_frame_runtime.py`) and the Sphere (`sphere_zones.py`) read bars as frequencies and
      assume 48 kHz (`raw_audio_scale.ANALYSIS_SAMPLE_RATE`). A cure changes reactivity, so nothing is touched without
      the operator. Owner: the lead, with SMP step 4, which measures it ([what was
      found](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#5-the-ring-for-the-visualizers)).
- [ ] **On OpenGL, Waveform's very first start stands for half a minute.** With no shaders of
      the driver's kept yet it drew after 31 s, and the clock's timer had gaps of 2 to 4 s meanwhile, so the window
      stands with it; the next start drew after 6 s. OpenGL is only the fallback. Owner: shaders that prepare themselves
      ([QoL](QoL.md)), which should cover OpenGL's programs too.
- [ ] **Neon Lake under an orbit (operator, 24 Dec; low priority: "It can be addressed when another primitive needs to
      be proven on neon lake").**
      - [ ] Crescent Gap: "if you orbit the camera at all the light source detaches from the moon". In the operator's
        picture the rays meet in a point in the empty sky beside the lit edge, about half the Moon's radius away.
        First suspect, read and not proven: the two are placed apart. The Moon is drawn by `basinBodyRay`
        (`neon_lake_basin_program.py`), the rays' middle is worked out in Python (`_shaft` and `_eclipse_light` in
        `rendering/native/shockwave_grid_values.py`) from the body's point and radius. Give both one place. Guard: the
        rays' middle stays on the lit edge at several orbit angles.
      - [ ] The land and the water do not reach on where an orbit looks past them.
- [ ] **Every step of a resize is dear with Concrete Rain, whatever the Render Method.** In a drag at 1440 x 810 a frame
      takes 23 to 31 ms at Native (95th percentile 74 to 77), 20 to 32 with DLSS and 20 to 28 with FSR; Extruded Bubble
      takes 3 to 4 at Native in the same drag. The cause was not looked for; first suspect: the wet street, which is
      marched again for each new size (`core/kept_street.py`). Owner: Concrete Rain, with its next pass.
- [~] **Neon Lake's rain, after a frame longer than 33 ms** (found with the clocks): the steps left out kept the
      splashes of two seconds before in their places, which stood up a second time, after a longer gap all at once in
      the middle of their lives. The places are emptied (`surface_field.strike_text`; round `gap`).
- [ ] **A few hard orange specks beside the corner's smeared far lamps.** At 1920x1080 about x
      1480 to 1720, y 150 to 330: the smear of what is far (`SMEAR`, `concrete_water.py`) picks up single bright pixels
      of the lamps' cores. Owner: Concrete Rain, with its next picture pass.
- [ ] **Statements on visualizers nobody has held against the code yet.** An audit read the visualizer pages
  against the code; 13 passages were wrong and are mended. Not settled: `Target.md` of Extruded Bubble, the rays at 3 %
  at zero drive, the beads' ±10 % and a radiance of 2.4; `Spec.md` on Extruded Bubble, which mixes demands with what is
  built; `Concrete_Rain.md`, whether the alley's air still breathes with lamps that are constant now;
  `Sphere_Visualizer.md` ("three times as bright"); Bubble's runtime caps in `Visualizer_Reference.md`. Searched but not
  read line by line: the rest of that page, the later parts of the reactivity guide, the dated parts of `Target.md`.
  Until then nobody briefs from these without reading the code. Owner: whoever next works on the mode.
- [ ] Spectrum Extra Calm is not monotonic: at strength 1 a tiny alternating input makes a latch cycle before the
  solid-bar hysteresis (about 0.66 px at Calm 1 against 0.13 at Calm 0), and small-event travel after it can rise over
  Calm 0. Do not retune the shared Bubble filter or the hysteresis to hide it
  ([history](../Historical_Work/Spectrum_Filter_Reproduction.md)).

## Settings, themes and widgets

<a id="stats-hover"></a>
- [ ] **System Stats over the fullscreen Visualizer does not come back on hover** (operator, 27 Dec: "only fade in on
      changing modes/presets and not if you hover over where it was which is not the fucking now playing parity I asked
      for"). Cause: only Now Playing has a hover region and a Show On Hover option (`now_playing.hover_reveal`);
      `ExpandedVisualizerOverlays.qml` gives System Stats an event from the others alone. Cure: the same region, the
      same hold while the pointer rests and the same fade after it leaves, from one shared piece and not a second copy;
      the same option on System Stats' own part of Visualizers → Fullscreen Mode, on by default, because it was asked
      for. Nothing runs at rest, no click or wheel is taken, and in Edit it does nothing. The file's head and [System
      Stats](../Reference/System_Stats_Widget.md) 9.1 say otherwise today. Owner: the next free builder.
- [ ] **Porcelain Cobalt shows two chosen things too faintly.** The dot of
      a combo box is nearly invisible, and the chosen tab of the pool window is only a shade lighter than the others.
      Both come from the theme's own colour roles, not from the page. Cure: measure the two roles against their ground
      in all light themes and give them the contrast the other themes have. Owner: the next theme round.
- [ ] <a id="clear-glass"></a>**Ghost's own window buttons vanish over a bright wallpaper.** Minimise, maximise and
      close are white strokes on clear glass with nothing behind them. Cure: the surface the mode buttons have there.
      Pictures: `.artifacts/evidence/settings/shader_strip/20261226_strip`. Owner: the next theme round.
- [ ] **Words in Ghost's sidebar look smeared over a bright wallpaper.** The shadow of the words, not of the buttons, is
  strong there against a pale panel. Look at the text shadows of the clear-glass themes over a bright desktop (`text.*`
  in `SETTINGS_SHADOW_STACKS`). Owner: the lead.
- [ ] **The quiet words of Settings and Guided Setup vanish when something plain white lies behind clear glass.** The
  panel covers a third, so over white it is 178 and the words (`text.secondary`, 170) stand at about 1.1 to 1, white
  words at about 2 to 1. Over real wallpapers both read well. First a look at the real window over a white one, because
  what Windows adds to the glass is not in the pictures; then the panel's cover follows how bright it is behind it,
  never the words' colour alone. Owner: the lead, with the entry above.
- [ ] **Usage Ratio on the Sources page is hard to read in some themes.** Its frame takes the theme's accent fill and
  its two figures keep the page's text colour: 2.6 to 1 in Alpine Observatory, where text needs 4.5. The frame also
  stays as bright while the control is off. Fix: the figures take a text role checked on the frame's own fill
  (`ui/tabs/sources_tab.py`, `ratioFrame`). Owner: the lead.
- [ ] **The Media bar's surface choice has no default of its own.**
      `widgets.global.media_controls_surface_mode` is missing in `default_settings.py`:
      `resolve_media_controls_surface_mode` (`rendering/quick/widgets/surface_material.py`) lets the older
      `widgets.media.controls_surface_material` speak while the new key is absent, so it migrates at every read.
      Proposed: move the old value once at load, declare the default `inherit` beside the header's and the border's,
      read one key. Harmless today: both spellings give the same look.
- [ ] **Roles a theme can hold and nothing draws.** The list is `WITHOUT_EFFECT` in
      `ui/studio/appearance/parts.py`. In Settings: the size grip, disabled helper text, group title text, the slider's
      recommended mark, the ghost action's own colours, the check box's four edge colours twice, the popup's own
      container, button and input colours, two popup icons, the context submenu and the colour dialog's own palette. In
      the widgets: `gmail.action.hover`, `media.mute.border`, `media.mute.inner_border`, `media.transport.separator`,
      `steam.panel.alt_surface`, `steam.artwork.surface`, `steam.artwork.stripe`, `system_audio_osd.icon`,
      `context.menu.disabled_text`, `context.submenu.checked_surface` (since 23 Dec the lit bar is the pointer's alone,
      and a ring marks the chosen row). Each control takes another role today (the mute button the transport bar's
      border, the Volume display's speaker the accent). They stay in the format because shipped themes author them.
      Owner: the format's next version drops them, with the themes rewritten by the converter.
- [~] **Eight product faults the Theme Studio's coverage found are mended, each with its test:** roles a theme
  sets and a surface did not show, and things unreadable in some themes (the list: this file at `491ebdec6`). Close with
  the Studio's acceptance.
- [~] **The settings tree's rail strikes through labels.**
  Guided Setup's Clocks, Gmail and Steam pages and Cache Maintenance: `ui/widgets/bucket_tree.py` skips a row's own
  label when it has a description style, so the rail runs through it to the control. Built, waiting for the look:
  [Settings alignment](Settings_Alignment.md).
- [~] **"Conflicts with ..." makes a widget's Layout page wider than the window.**
  The line never wraps and its end is cut (24 to 97 px): `ui/tabs/widgets_tab.py::_update_stack_status`.
  Built, waiting for the look: [Settings alignment](Settings_Alignment.md).
- [ ] **Settings by keyboard and screen reader.** (1) One
  control in nine has no name a screen reader can say: a box or slider behind a label (Position, Margin, Monitor, a
  transition's duration) is announced as its kind alone. Cure to look at: the one place that already visits every field
  of a page with its column (`ui/settings_control_columns.py`) gives a nameless one the words of its row's label. (2)
  Tab passes the headers of all buckets before it enters the open one, because the headers are built first
  (`build_bucket_toggle`'s callers); it should go from a header into its own body. Owner: the lead; nothing owed now.
- [ ] **A screen reader hears a segmented choice's name and never which one is chosen.** `SegmentedChoice`
      (`ui/widgets/segmented_choice.py`) is one painted widget without a value for assistive tools: every quality row in
      Settings, and Guided Setup's picture fit and 3D Quality since. Cure: an accessible interface with one radio button
      per segment. Owner: the lead.
- [ ] <a id="about-keys"></a>**About lists five keys and leaves out the rest.** Missing: Z and X (image), C
  (transition), P (pause) and the number keys (layout slots), which the menu's own rows name
  (`core/settings/context_menu_rows.py`, `ui/settings_about_tab.py`). Cure: one table both read. Owner: the lead.
- [ ] **A System Stats card with nothing to show is an empty card.** With CPU, memory, uptime and network off
  and the GPU's row off too, or on where no card can be read, the header stands over an empty box of full height
  (`SystemStatsPresentation.qml`, `rowsHeight` holds four rows whatever is shown). Older than the GPU row, which only
  adds the second way there. Cure to choose: the page keeps the last box ticked, or the card says in one line that
  nothing is chosen. Owner: the lead.
- [~] **Reindex in Preset Repair wrote a preset's whole file anew.** No setting ever changed, but Git showed all 13,167
  lines of Crescent Gap as new. Three causes: Reindex and Swap both wrote two spaces deep whatever the file had
  (Crescent Gap has four), Reindex sorted the keys, and both wrote Windows line endings (operator: "Isn't that likely a
  line ending issue?"; Git hides those, an editor does not). Both now write through `format_like_source`, as the
  Studio's save does: all 79 presets shuffled with gaps on a copy differ from before in two lines each at most.
- [~] **The lowest 10 px of a Studio panel took no clicks.** The scroll
  view's horizontal bar, unseen and with nothing to scroll, lay over them; a row scrolled to the panel's lower edge
  could be missed. `C.ScrollBar.horizontal.policy` is off in every scroll view of the Studio (`StudioShell.qml`,
  `ThemeEditor.qml`, `HelpOverlay.qml`).
- [~] **The Studio's Response Editor scrolls sideways in a 1280 window.** It asks for
  820 px and gets 808 (`ui/studio/qml/StudioShell.qml`, `dockFlick`); not at the default 1500. Owner: the same list,
  step 4.
- [ ] **Onboarding media disagree with their generator.** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
- [ ] **Letters show through Guided Setup's picture of Spectrum.** The preview has another
  text's lettering behind it. Owner: whoever takes those pictures next.
- [ ] **One step of the Studio's warm-up holds Settings for 0.15 to 0.2 s.** `ui/studio/warm_up.py` imports
  `rendering.quick.visualizer.native_route` with 47 modules in one idle slice, some 0.8 s after the window is there: a
  fade that runs then jumps to its middle. Cure: its larger imports as steps of their own before it
  (`rendering.native.extruded_spectrum_values`, 70 to 100 ms, likewise). Owner: the lead.
- [ ] **Two small losses while a paused Visualizer wakes.** A Save that still waits when another pause comes is
  dropped, because that pause cancels Edit; and a layout slot saved from an open Edit in the first second answers "Not
  saved". Fix: the Save is done before the pause takes the card, and the slot waits for the card. Owner: the lead.
- [ ] **Reddit cards show the raw `requests` error to the user** (proxy and connection errors; seen in Linux suite runs,
  not rechecked).

## Start, transitions and shaders

- [~] **The start's own transition holds one long frame where the Visualizer joins: 48 ms since 27 Dec, 65 to 78 in the
  same hour without the last step, 185 to 198 at first** (a 4 s start with Extruded Bubble, so that the join falls
  inside it). The interface's thread held it: at its first draw the Visualizer imported its modules, read its shader
  files and unpacked them. All three are done ahead on the pool now (`native_route.prepare_mode`; the unpacking since
  ABI 99, `mode_shaders_ahead`), and taking the program costs that thread 8.5 ms where it cost 25 to 29. What is left is
  spread: some 24 ms of that thread's other first work and 10 of the render thread's first records. The frame of 300 to
  480 ms at the transition's end lies on a still picture and is seen by nobody. Evidence:
  `.artifacts/evidence/native_core/transition_start/20261227_n_ahead1` to `3` (1 and 3 without the step).
- [ ] **On a display where nothing moves the next transition is not prepared.** The idle warm-up takes its
  steps after frames that are rendered anyway. With only a clock it goes on about once a second, so its last step, the
  run drawn ahead, came 3 to 7 s after a change (two of nine not within 9 s); without a clock or a Visualizer it stands
  still. Such a run begins at its beginning, but the standing photo waits 30 to 240 ms for it, by whether the driver has
  its pipelines. Fix: let the idle step ask for its one frame where none comes; that widens `Spec.md`'s exception to "no
  repaint-for-warmup", so the lead decides. Owner: the lead.
- [ ] **Page Curl's start drawn ahead holds the GUI thread for 18 to 25 ms.** The others take 2 to 9. About
  half of it are modules that its scene imports only there, the other half its page's grid, made in one go (9 ms the
  first time, 4 later). It falls into the still time between two photos, and a playing Visualizer may lose a frame or
  two to it. Fix: name those modules in its warm units (`next_quick_transition_warm_unit`) and make the grid on the
  pool. Owner: whoever takes Page Curl next.
- [ ] **The pictures of the last window stay on the card until another window draws.** A closed
  window's device rests for the next one (`keepWindowDevice`), and its last photos and fields with it (two to four
  pictures, 33 MB each at 4K); they go at the next window's first frame, so they never add up. Seen with hidden
  windows (`composite_live`, `job_images`); whether a closed Dashboard page does it too was not looked at. Fix (C++):
  free what waits when a device goes to rest. Owner: the builder of the cores.
- [ ] **A graphics chip with one queue in all still compiles in the frame.** ABI 88 needs a second queue for
      its background compiles; some old integrated chips have none. Owner: the lead, with [shaders that prepare
      themselves](QoL.md), whose separate process covers those chips too.
- [ ] **Qt Quick's own shader file is still written whole at each close.** `qqpc_vulkan`, capped at 64 MB since
      ABI 88, and 54 MB large on 25 Dec from source runs: past the cap it is not read at the next start, so it has to be
      trimmed or begun anew before that; the core's own files are written only when something new was compiled. Owner:
      with [shaders that prepare themselves](QoL.md).
- [ ] **The replay tools still ask for a whole build in one record.** They want it, so that
      their hashes do not follow the cache (`tools/visualizer_replay/native_stream_adapters.py`, `prepare`;
      `owner_render_parity.py`, `_ParityRoute`), but with shaders new to the driver that one frame compiles all of them
      and can pass its 60 s, as the captures did. Cure: play the first frame until nothing is left to compile, then ask.
      Owner: the lead, with the stores' next capture.
- [ ] **Our runs share NVIDIA's store of compiled shaders with the screensaver.** It is one for all programs
  (`%LOCALAPPDATA%\NVIDIA\GLCache`) and ends at 1 GB here. While it stood there it kept nothing new, and
  `pipeline_door_check.py --rounds prepare` failed three times on a sound core; later that day the driver had made room
  (889 MB) and the same check passed. In that state a program compiles anew at each start what it could not store, a
  mesh pipeline about 0.75 s; what the app's own preparation does then was not looked at. That round has a store of its
  own now. Fix: `tools/run_turn.py` gives every run one on D: (`__GL_SHADER_DISK_CACHE_PATH`, beside its `TEMP`), which
  also makes the first runs in it slow. Owner: the lead.
- [ ] **The main process grows over display hotplugs on a headless Linux** (about 490 to 780 MB over three generations
  under llvmpipe; not investigated).
- [ ] Headless monitor churn: the main process's RSS went from about 490 to 780 MB over three hotplug generations under
  llvmpipe (Linux, early November; not investigated).

## Music player's core

- [ ] **What is left of the odd files other players play.** The FLAC testbench and the MPEG vectors
      play and stand in `native/audio/judge.py`
      ([how](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#a-song-of-several-parts)). Left, all small: MPEG
      layers I and II are called "not a sound file the player knows", which is not the whole truth (owner: whoever adds
      the layers, or a sentence of its own); an MP3 with a correct note that begins with one channel and has two later
      plays those mixed down, because nobody reads it through; FLAC without any description of its sound (`faulty/06`)
      is refused although its frames could say all of it (the lead's decision, 23 Dec). A change of rate inside one song
      leaves a small tick (22 dB below the music from 44.1 to 48 kHz, louder where the rate halves or triples). Read in
      the code, not met in a file: a FLAC cut off exactly behind a whole frame ends without a word; two FLACs without
      lengths put together, the longer one first, end too early; an odd FLAC is read through once when it is opened; in
      two Ogg recordings that carry the same number, when the second is over 128 KB, a jump before the first one has
      been played through may land in the second. That it could in two FLACs of one kind and exactly the same length is
      mended `[~]` since 26 December, but for a second one that fills more than twice as many bytes as the first. Of two
      WavPack files put together only the first one plays; their jumps, which landed in the second, are mended `[~]`
      like FLAC's (26 Dec).
- [ ] **A test of the audio core that a busy machine can upset.**
      `volume_mute_and_pause_act_at_once_however_long_the_system_takes_to_answer` failed at "no longer muted"
      (`native/audio/tests/device_test.cpp`) while eight test programs ran side by side, and passed five times in a row
      alone. Whether it waits by the clock was not looked at. Owner: whoever touches that file next.
- [ ] **An AIFF file whose program never came to fill in its length.** A WAV of that kind
      plays to its end since 26 December; an AIFF is called damaged, or plays nothing and counts as played
      (`native/audio/src/containers/pcm_file.cpp`, `AiffFile::open`). Rare: such programs mostly write WAV. Owner:
      whoever touches that reader next.
- [ ] **The module's workflow builds any commit that GitHub finds by its number.** That is also one of a
      stranger's copy of the repository, if its number is given by mistake (`audio-module.yml`, "Validate inputs", and
      the product workflows). `audio-search.yml` asks since 26 December whether the commit lies on a branch of ours;
      the same four lines would do there. Only the lead starts them. Owner: whoever touches those workflows next.
- [ ] **The audio core's tests do not compile with GCC 13 and newer.** Two of its new warnings
      are wrong about older lines (`Writer::text` in `native/audio/tests/support.h`, called by `makeWav`: "writing 1
      byte into a region of size 0"; `loudness_test.cpp` 94 and 198: "possibly dangling reference"), and warnings are
      errors there. The runner has Ubuntu 22.04 with GCC 11, so nothing is broken today. Owner: whoever moves the audio
      module to a newer Ubuntu.

## Tests, tools and packaging

- [ ] **The check that a mode switch shows no old frame proves nothing any more.**
      [R-184](../Historical_Bugs/R-184_Engine_Worker_Mode_Switch_Kept_Drawing_The_Outgoing_Frame_After_Its_Fade_Out.md)'s
      mend taken out, Sphere, Extruded Spectrum and Waveform Ribbon pass `test_visualizer_owner_render_parity.py` all
      the same. Either the native route drops that frame by itself now, and the mend in the owner can go, or the test no
      longer reaches the moment. Only the item's own test still holds it. To find out which, then mend one of them.
- [ ] **The real app's share of the card reads too high for a light scene.**
      `tools/scene_load.py --app` counts the core's clock and not the memory's, which sleeps under a light scene, and
      goes by Windows' count of a process, which said 50 to 69 % of a card that was full. A clip's reading is mended
      ([Benchmarks](../Reference/Benchmarks.md#how-much-of-the-computer-a-scene-takes)): until this one is, scenes are
      weighed by clips and `--app` is for the processor and the pictures a second.
- [ ] **Two tests of `tests/test_qtquick_runtime.py` can never run on this PC.** They want two displays beside
      the primary, three in all, so that nothing shows on the operator's own. Tests stand on a hidden desktop today,
      where nothing shows on any display: there the primary may count, and two displays are enough.
- [ ] **Two test files cannot share a process in this order.**
  `tests/test_logging_config.py` before `tests/test_visualizer_engine_worker_lifetime.py`: the CUSTOM reload test there
  reaches the real `QCoreApplication.exit(1)`, because the old display generation is never released and its barrier
  times out. Alone, and after other files, it passes. Likely what the logging tests leave set up keeps a record that
  refers to the generation. Cure: find what holds it (`gc.get_referrers` at the timeout) and have the logging tests put
  it back. Owner: the lead; until then a chunk that draws this order fails there.
- [~] **Tests reached the operator's own link queue.** Nothing kept a test from the link helper's folder in
      `%ProgramData%\SRPSS` or from its scheduled task. `tests/test_reddit_helper_runtime.py` wrote the real launch
      record on every run (for 15 s the saver then wakes no helper), and a control that put a fault back queued a
      made-up Steam page, which was taken out again before any helper ran. `%ProgramData%` is the tests' own folder now,
      from the first line of `tests/conftest.py` like the two profile folders, so a process that a test starts keeps to
      it too; each test process has one of its own that begins empty and goes with it, so nothing carries over; and no
      test starts a helper (bar: `tests/test_storage_root_isolation.py`).
- [ ] **One timing check of the job thread fails now and then on an idle card.** `job_service_check.py --rounds
  swap`, `image_change_frames_cheaper_than_in_frame`: medians of 5 and 10 frames jump between 0.7 and 3.7 ms with the
  card's clock (ABI 92 and 93 alike, 1 of 17 runs failed). Fix: more frames of each kind in turn. Owner: the next core
  builder.
- [ ] **`shadow_map_check.py` fails on a soft edge since 22 Dec (found 26 Dec).** Round `through`,
  `no_step_in_the_soft_edge`: the largest step from pixel to pixel is 0.062 where 0.06 is allowed. The core is not the
  cause: the same build with the shadow's text of before `65c8caf98` (the levels read as a smooth curve) gives 0.045,
  as ABI 84 did. Look at the edge first; then mend the text, or say why this step is right. Owner: whoever holds
  Shadow Theatre.
- [ ] **Some tests of the core never run on Linux.** They name the Windows folder and the `.pyd` themselves
  (`test_neon_*`, `test_waveform_cloth_mirror`, `_puddles`, `_smoke`, `test_extruded_bubble_ice`, `_lanterns` and a few
  more: search `tests` for `"native_module"`), where `tests/_native_module.py` knows the platform's own.
  `test_native_gl_warm.py` is mended; its nine live tests pass in Debian at the first try. Owner: the next builder with
  a Linux run.
- [ ] **The Reddit helper is packed with 918 of our own files.** The packer's analysis follows a late import
      out of what the helper needs into most of the product, so its exe is 14 MB; it also carried PyOpenGL's DLLs until
      that left the product. Cure: find the import that leads out and name it as excluded, or move what the helper needs
      out of its module. Owner: the lead.
- [ ] **An old folder stays on disk.** Nothing writes or clears `<LOCALAPPDATA>/SRPSS/gl_program_cache/` since
      the product compiles no OpenGL program of its own; it holds up to 64 MB. Cure: one removal at a start or by the
      installer. Owner: the lead.
- [ ] <a id="documents"></a>**The documents have outgrown their readers.** The operator chose a read-only audit of
  every document but the historical records, then one area after the other: each rule kept in one place,
  finished history out. The audit is being carried out (27 Dec). Owner: the lead.
- [ ] The small core changes of 24-26 Dec were merged without their closing gate: run the native core build, module,
  host, timer, upscale-step and run-drawable test files on the current module, draw one frame of each mode and look, and
  mark the core audit findings 1, 8, 9, 16, 17 and 18 built.
- [ ] Leftovers of what is gone (goes with [Dead code](DeadCode.md), 2): the backdrop's refresh spacing
      for each material (`TRANSITION_REFRESH_INTERVAL_S` in `rendering/quick/widgets/surface_material.py`, handed on by
      `surface_backdrop_owner.py`), which the core's backdrop does not keep; the `[GL CACHE]` log token nothing writes
      (`core/logging/logger.py`, its three test lines); "GL" and "NoStage" in the idle warm-up's log lines and comments
      (`engine/display_manager.py`); the drift geometry's share of the frame slot
      (`core/visualizer_engine/frame_capacity.py`).
- [ ] `tools/ordinary_widget_resize_capture.py` shows a real window on the main screen and writes "OpenGL" into its
      ledger whatever drew: it takes a hidden host and records the backend in use. Until then only the lead runs it.
- [ ] `native/core/python/transition_references.py` finds its references only in a scratch folder on D:. They move to
      the kept evidence, or the tool says plainly how to take them again.

