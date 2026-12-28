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
- [Said once, not enough to start](#said-once-not-enough-to-start)

## Extruded Bubble

<a id="ice-passage-breath"></a>
- [~] **Ice Passage's bubbles react worse than Preset 1's** (operator, 27 Dec: "when the newly added push triggers it is
      too fast to decay and the breathing that does occur judders on the way down"; Preset 1 "has the ideal smooth yet
      very reactive motion"). Built, waits for the operator's eye on their own music. Big bubbles on two recorded songs,
      Preset 1, Ice Passage before, Ice Passage now:
      - *How far a swell goes:* 2.4 to 2.5 times the size at rest, 1.9 to 2.1, 2.4 to 2.5. Its Breathing rested at .14;
        it rests at .30 now, as Preset 1's.
      - *The jolt as the push runs out:* 44 to 53 px/s², 127 to 152, 47 to 63. It was spent in a tenth of a second; it
        now lasts about as long as the bubble shrinks and carries on by the shrinking too. Swell Push .30x (it was .18x,
        of the old kind).
      - *The jerk as a bubble begins to shrink:* 30, 32, 7 px/s a step. **Soft Fall**, a control of its own beside
        Decay, 30 % there and 0 everywhere else.
      - *What one sees beat:* the small kind kicks with the drums, the big kind breathes with the passage. Of the ten
        bubbles that look largest 60 to 80 % are small ones in Preset 1 and 40 to 60 % here, by the scene's own
        mix, which is the operator's. Its Small Bubble Pulse is Preset 1's now (.20 to .55, it was .12 to .42).
      - Presets 1 to 12 give the same snapshots to the bit.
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
- [ ] **A Studio slider that sets a pace throws the pattern once after a long run.**
      Where a pace comes from a setting (Extruded Bubble's surface way, light width, path length), a new value applies
      to the whole way gone so far, so the pattern jumps while the slider moves. Cure: keep the way gone at a change and
      count from there. Owner: Extruded Bubble's next builder.
- [ ] **Ice Sheet leaving 0 changes the shafts and Light Veils in one step,** from the open water's to the ice's (45 of
      255 apart on average); the water, the sun and the floes change smoothly.

## Other Visualizers

- [ ] **A Visualizer that stands still over the whole display may not follow a change of the resolution** (read in [the
      Python audit](../Audits/Code_Audit_Python_2026-12-24.md), not tried). A playing one follows by itself, an ordinary
      card is placed anew. To see it: full display, music paused, change the display's resolution; the picture must be
      drawn anew at the new size.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [~] **Back Alley's cables stood in steps while the view moved: mended 27 Dec, to be seen by the operator, who had
      called the stills jagged.** Each cable is now drawn where it hangs, by its own numbers ([a moving
      view](Design/Concrete_Rain_Handover.md#a-moving-view)), by Native, DLSS and FSR; the finished picture is the same
      to the bit. Left as it was: the lit window behind them is a blot until the view stands still. Evidence
      `.artifacts/evidence/visualizers/concrete_rain/turning_cables/20261227_assessment/`.
- [ ] **The bars hear other frequencies on a device that does not run at 48 kHz.** The capture opens at the device's own
      rate (`utils/audio_capture.py`), but `widgets/spotify_visualizer/bar_computation.py` spreads the bars over the
      transform's bins by number, so for one block size a bar lies about 8 % lower at 44.1 kHz and twice as high at 96
      kHz. Neon Lake (`shockwave_frame_runtime.py`) and the Sphere (`sphere_zones.py`) read bars as frequencies and
      assume 48 kHz (`raw_audio_scale.ANALYSIS_SAMPLE_RATE`). A cure changes reactivity, so nothing is touched without
      the operator. Owner: the lead, with SMP step 4, which measures it ([what was
      found](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#5-the-ring-for-the-visualizers)).
- [ ] **Neon Lake under an orbit (operator, 24 Dec; low priority: "It can be addressed when another primitive needs to
      be proven on neon lake").**
      - [ ] Crescent Gap: "if you orbit the camera at all the light source detaches from the moon". In the operator's
        picture the rays meet in a point in the empty sky beside the lit edge, about half the Moon's radius away.
        First suspect, read and not proven: the two are placed apart. The Moon is drawn by `basinBodyRay`
        (`neon_lake_basin_program.py`), the rays' middle is worked out in Python (`_shaft` and `_eclipse_light` in
        `rendering/native/shockwave_grid_values.py`) from the body's point and radius. Give both one place. Guard: the
        rays' middle stays on the lit edge at several orbit angles.
      - [ ] The land and the water do not reach on where an orbit looks past them.
- [~] **Neon Lake's rain, after a frame longer than 33 ms** (found with the clocks): the steps left out kept the
      splashes of two seconds before in their places, which stood up a second time, after a longer gap all at once in
      the middle of their lives. The places are emptied (`surface_field.strike_text`; round `gap`).
- [ ] <a id="orange-dashes"></a>**A few hard orange specks beside the corner's smeared far lamps**, dashes of 1 to 4
      pixels in fixed places; the upper lamp's core has stepped edges. At 1920x1080 about x 1480 to 1720, y 150 to 330:
      the smear of what is far (`SMEAR`, `concrete_water.py`) picks up single bright pixels of the lamps' cores. Owner:
      Concrete Rain, with its next picture pass.
- [ ] **Statements on visualizers nobody has held against the code yet.** An audit read the visualizer pages
  against the code; 13 passages were wrong and are mended. Not settled: `Target.md` of Extruded Bubble, the rays at 3 %
  at zero drive, the beads' ±10 % and a radiance of 2.4; `Spec.md` on Extruded Bubble, which mixes demands with what is
  built; `Concrete_Rain.md`, whether the alley's air still breathes with lamps that are constant now;
  `Sphere_Visualizer.md` ("three times as bright"); Bubble's runtime caps in `Visualizer_Reference.md`. Searched but not
  read line by line: the rest of that page, the later parts of the reactivity guide, the dated parts of `Target.md`.
  Until then nobody briefs from these without reading the code. Owner: whoever next works on the mode.
- [ ] **Spectrum's Extra Calm is not monotonic** (an option, off by default): at strength 1 a tiny alternating input
  makes a latch cycle before the solid-bar hysteresis (about 0.66 px at Calm 1 against 0.13 at Calm 0), and small-event
  travel after it can rise over Calm 0. Do not retune the shared Bubble filter or the hysteresis to hide it; keep the
  counterexample ([history](../Historical_Work/Spectrum_Filter_Reproduction.md)). It is reactivity: it goes with 8.19
  ([Performance](Performance.md#conditional-and-side-investigations)), on the operator's word.

## Settings, themes and widgets

<a id="stats-hover"></a>
- [~] **System Stats over the fullscreen Visualizer comes back on hover,** as Now Playing does (operator, 27 Dec).
      Built, waiting for the operator's eye: [System Stats](../Reference/System_Stats_Widget.md) 9.1, "When it shows".
- [ ] **Three overlays in one corner of the fullscreen Visualizer may lie over each other when the text is very large.**
      Each is stacked beyond the one before (`takePlace` in `ExpandedVisualizerOverlays.qml`) and then clamped to the
      screen, so one that no longer fits is pushed back onto its neighbour (read in the code by the auditor, 27 Dec, not
      seen). Cure: what does not fit goes to the free side of the corner, or the rows get smaller. Owner: the next free
      builder.
- [ ] **Porcelain Cobalt shows two chosen things too faintly.** The dot of
      a combo box is nearly invisible, and the chosen tab of the pool window is only a shade lighter than the others.
      Both come from the theme's own colour roles, not from the page. Cure: measure the two roles against their ground
      in all light themes and give them the contrast the other themes have. Owner: the next theme round.
- [ ] <a id="clear-glass"></a>**Words on clear glass smear or vanish over something bright.** Today's shadow is a hard,
  offset copy of the words: over a dark wallpaper it does no harm, over a bright one the sidebar, the headings and the
  window's title look smeared, and the small quiet words vanish over white (1.3 to 1 in Ghost). In 32 of the 34 Glass
  themes and 23 of the 28 Acrylic ones the page's own panel has no cover at all. Decided by the lead on the pictures
  (`.artifacts/evidence/settings/readable/20261228_second/`, "clear_glass"):
  - the tighter, lighter shadow (variant 1) for the window's title, the headings, the titles of groups and the sidebar's
    words; the window's buttons have it since 28 Dec;
  - for the small words neither a shadow (they clot, and tick boxes paint their own words) nor more cover behind the
    whole page (it turns 55 themes grey), but more cover in the *panels* they stand on, until the quiet words hold 3 to
    1 over any desktop: the page around them stays clear, over a dark wallpaper hardly anything changes. Drawn and shown
    to the operator on 28 Dec; it is built on their yes.
  Windows' own blur is only imitated in the pictures: look at the real window over a white one before this closes.
  Owner: the lead.
- [ ] **Going from page to page in Settings writes the settings file every time.** Only to remember the page
      (`ui.tab_state`, `_save_tab_state_cache` in `ui/settings_dialog.py`): 42 KB by the writer thread, never the GUI
      thread, so nothing is felt; but it wakes the disk for each click. Cure: it is set in memory as now and saved when
      Settings closes or hides. Owner: the lead, with [the widgets' save](DeadCode.md#widget-specs).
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
- [ ] **Settings by keyboard and screen reader.** (1) One
  control in nine has no name a screen reader can say: a box or slider behind a label (Position, Margin, Monitor, a
  transition's duration) is announced as its kind alone. Cure to look at: the one place that already visits every field
  of a page with its column (`ui/settings_control_columns.py`) gives a nameless one the words of its row's label. (2)
  Tab passes the headers of all buckets before it enters the open one, because the headers are built first
  (`build_bucket_toggle`'s callers); it should go from a header into its own body. (3) The pages' and the sidebar's push
  buttons have no `:focus` rule either, so Tab is lost to the eye on them: only segmented choices, switches and, since
  28 Dec, the window's buttons show it. Cure: the window buttons' focus edge for all. Owner: the lead.
- [ ] **A screen reader hears a segmented choice's name and never which one is chosen.** `SegmentedChoice`
      (`ui/widgets/segmented_choice.py`) is one painted widget without a value for assistive tools: every quality row in
      Settings, and Guided Setup's picture fit and 3D Quality since. Cure: an accessible interface with one radio button
      per segment. Owner: the lead.
- [ ] **Onboarding media disagree with their generator.** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
- [ ] **A settings file brings six cards on ALL displays back on display 1 alone** (28 Dec, seen in an import): Media,
  and with it the Visualizer, Weather, Clock 2, Gmail and both Reddit cards. Their `monitor` default is the number 1, so
  `SettingsManager._coerce_import_value` turns "ALL" into a number, fails and takes the default; the other cards'
  default is the text "1" and they keep it. Cure: every `monitor` default is the text the pages write, and a test
  imports "ALL" for each card. Owner: the lead.
- [ ] **Guided Setup's list of Visualizers scrolls after six of ten at every window size** (28 Dec), with free room
  below it. The list (`VisualizerPage`, `ui/onboarding/selection_pages.py`) asks for 290 px and stands at the top of its
  column, so it never grows; the line One Switch freed is on another page. Cure: the list grows with its column up to
  its last row: all ten fit from about 150 px above the smallest window, nearly seven there. Owner: the lead.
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
- [ ] **With only online sources and nothing to fetch, the saver shows no picture and never says why** (27 Dec, read in
  the code, not yet seen). `DisplayManager.show_error("No images available")` writes a line into the log and draws
  nothing, so a first start without a network is a dark screen with cards on it. Local folders without a picture are
  told by a message since 27 Dec, and Settings opens on Sources. Cure: one quiet line on the display while no picture
  is there ("Waiting for the first picture", and after a failed fetch "No connection to the picture sources"), in the
  cards' own style, gone with the first picture; no timer. First step: start with one online source and the network
  off, look. Owner: the next free builder.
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
- [ ] **A graphics chip with one queue in all still compiles in the frame.** ABI 88 needs a second queue for its
      background compiles; some old integrated chips have none. Since 26 Dec [a process of its
      own](../Architecture/Shader_Preparation.md) prepares the shaders ahead, for those chips too; what is left is a
      mode or transition shown before that is done. Owner: the lead; no such chip here.
- [ ] **Qt Quick's own shader file is still written whole at each close.** `qqpc_vulkan`, capped at 64 MB since ABI 88,
      and 54 MB large on 25 Dec from source runs: past the cap it is not read at the next start, so it has to be trimmed
      or begun anew before that; the core's own files are written only when something new was compiled. Whether the
      preparation ahead helps here is said nowhere. Owner: the builder of the cores.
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
- [ ] **The main process grows over display hotplugs on a headless Linux:** from about 490 to 780 MB over three
  generations under llvmpipe (early November), not investigated. First repeat it over ten generations: a step that ends
  is the renderer's own memory, one that goes on is a display generation that is kept; then find what holds it. Done
  when the last generations add nothing.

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
- [ ] **The thread checker has not seen the newer half of the audio core, and one damaged Monkey's Audio file is
      believed.** Both are described where they were found ([the audio core's
      audit](../Audits/Code_Audit_Audio_Core_2026-12-24.md), "What is left, as boxes"). Owner: whoever touches
      `native/audio` next.
- [ ] **A read that hangs inside the system cannot be stopped** (a song on a network drive that is gone): the deck's
      thread waits for the system, and closing waits for the deck. On Windows `CancelSynchronousIo` on that thread ends
      it. Found by reading (the same audit, C1 point 6), not tried. It must be settled before the player has a window
      that closes.
- [ ] **A damaged MP3 frame can still be up to 16 times too loud** (the same audit, A3 point 1): one wrong bit lies
      below the bound. The limiter holds the burst at full scale. MP3's own checksum covers just these bits and nobody
      reads it: where a file has one it proves the damage without any bound.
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
  host, timer, upscale-step and run-drawable test files on the current module, draw one frame of each mode and look.
- [ ] Importing a settings file saves its theme before the settings themselves are known to fit
      (`ui/appearance_transport.py`, called in `core/settings/sst_io.py`). If that then fails, the import says so but
      the theme stays in the user's list. Cure: save and admit it once the settings are in.
- [ ] `tools/ordinary_widget_resize_capture.py` shows a real window on the main screen and writes "OpenGL" into its
      ledger whatever drew: it takes a hidden host and records the backend in use. Until then only the lead runs it.
- [ ] `native/core/python/transition_references.py` finds its references only in a scratch folder on D:. They move to
      the kept evidence, or the tool says plainly how to take them again.

## Said once, not enough to start

For the lead to settle; none of them says enough to begin.

- Light Veils (Extruded Bubble's water) costs about 3 ms at 4K (December): which preset, step and take is not said.
- One ice lump grows a stretched, glassy neck (December; back view, 28 s into "the test song", pixels 1470-1540 x
  760-835 of the 1080p picture): the song and the preset are not said.
