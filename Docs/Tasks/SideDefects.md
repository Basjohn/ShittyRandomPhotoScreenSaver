# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: what was found in passing and is not mended yet, each with its cause, its cure
and its owner. Grouped by nobody's plan but their own: Extruded Bubble's glass and its stored check, Waveform's edges
and water, Settings by keyboard and screen reader, the audio core's odd files, and the tests that fail on main. What is
closed leaves this page; watches with no work owed are in the [Watchlist](Watchlist.md).

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **Spline Curve's ghosting is a switch that does nothing (27 Dec, the lead, found by its pixel key).** Settings
      offers "Enable Ghosting", "Ghost Opacity" and "Ghost Decay", and no picture changes with them:
      `devcurve_frame_runtime.py` says that the old renderer never drew a ghost either and that none is drawn on
      purpose. Decided by the lead, 27 Dec: the three controls go, as the mode was accepted without a ghost. A saved
      value of theirs is read and dropped without a word. Owner: the next side-defect task.
- [ ] **The check that a mode switch shows no old frame proves nothing any more (27 Dec, the Workhorse).**
      [R-184](../Historical_Bugs/R-184_Engine_Worker_Mode_Switch_Kept_Drawing_The_Outgoing_Frame_After_Its_Fade_Out.md)'s
      mend taken out, Sphere, Extruded Spectrum and Waveform Ribbon pass `test_visualizer_owner_render_parity.py` all
      the same. Either the native route drops that frame by itself now, and the mend in the owner can go, or the test no
      longer reaches the moment. Only the item's own test still holds it. To find out which, then mend one of them.
- [ ] **The real app's share of the card reads too high for a light scene (27 Dec, the lead).**
      `tools/scene_load.py --app` counts the core's clock and not the memory's, which sleeps under a light scene, and
      goes by Windows' count of a process, which said 50 to 69 % of a card that was full. A clip's reading is mended
      ([Benchmarks](../Reference/Benchmarks.md#how-much-of-the-computer-a-scene-takes)): until this one is, scenes are
      weighed by clips and `--app` is for the processor and the pictures a second.
- [ ] **Onboarding media disagree with their generator (20 Dec, box 4 batch 4).** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
- [~] **Back Alley's cables stood in steps while the view moved: mended 27 Dec, to be seen by the operator, who had
      called the stills jagged.** Each cable is now drawn where it hangs, by its own numbers ([a moving
      view](Design/Concrete_Rain_Handover.md#a-moving-view)), by Native, DLSS and FSR; the finished picture is the same
      to the bit. Left as it was: the lit window behind them is a blot until the view stands still. Evidence
      `.artifacts/evidence/visualizers/concrete_rain/turning_cables/20261227_assessment/`.
- [ ] **Porcelain Cobalt shows two chosen things too faintly (24 Dec, seen on the wallpaper sources' page).** The dot of
      a combo box is nearly invisible, and the chosen tab of the pool window is only a shade lighter than the others.
      Both come from the theme's own colour roles, not from the page. Cure: measure the two roles against their ground
      in all light themes and give them the contrast the other themes have. Owner: the next theme round.
- [ ] **A bubble before the lens may cover half the view on a loud beat (23 Dec, slide 8 of the first full show).**
      R-219 lets the solo shell nearest to the lens fade once it takes more than 0.30 of the view (gone at 0.52), but
      `ebLens` (`rendering/gl_programs/extruded_bubble_shade_glsl.py`) measures the steady radius while the shell is
      drawn with its breath on it (`bubble_instances`, `rendering/gl_programs/extruded_bubble_scene.py`; on purpose
      since 24 Oct: a breath must not refocus the lens). With a wide breathing range the drawn radius is up to 3.3 times
      the steady one (Indie Gogo over 14 seconds of the showcase's recording: median 1.45, one frame in twenty 2.9), so
      a shell drawn over half of the view counts as a small one and stands there whole. Fused groups already go by the
      drawn radius. Cure to weigh: judge the fade by the radius at the top of the preset's breath, which is as steady
      over a beat as today's. Beside it (26 Dec, both looks on the ice's orbit): a bubble that eases out before the lens
      leaves its brightest highlight behind as a loose pale smudge, because that light is many times brighter than white
      and still shows at a twentieth of its strength; ice on it turns into a dark veil. Cure to weigh: the highlight
      fades with the square of the glass's share. Owner: Extruded Bubble's builder, together with the
      [dissolve](VisualImprovements.md) (box 13): the same glass, one film for the operator.
- [ ] **Hidden solids may be shaded all the same (23 Dec, found on Waveform's stones, worth 9 of 17 ms there at 4K).** A
      fragment drawn into the scene's shared target ends in `srpssItemOnly`, which may throw the pixel away; with a
      depth write the driver then tests depth after shading, so drawing front to back saves nothing. Extruded Bubble's
      leaves, stems, rock and shelf solids (`extruded_bubble_program.py`, `extruded_bubble_shelf.py`) are drawn that
      way. Cure: `layout(early_fragment_tests) in;` in each such fragment that neither writes its own depth nor cuts a
      shape out by throwing pixels away; measure before and after. Owner: Extruded Bubble's builder.
- [ ] **The inner ring of a big, out-of-focus bubble near the eye is stepped (27 Dec, the lead, Night Water at 4K,
      native): to be smoothed (decided by the lead, 27 Dec)** ([the
      rule](../Guardrails.md#accepted-looks)). Looked at in normal size: the steps show there too, on the bubble at the
      upper right of picture 2168 of `cindarellaman_heavy2`, and the glass of before the cuts has them as well. The
      picture is `near_bubble_stepped_ring.png` in
      `.artifacts/evidence/visualizers/shared/held_faults/20261227_lead_look/for_operator/`. Likely cause, not proven:
      the near layer's blur is read from a smaller copy, chosen by the widest blur of the layer (`DefocusStep`,
      `u_defocus_level`), so a bubble that is only a little out of focus comes back up in blocks. Owner: Extruded
      Bubble's glass.
- [ ] **Stair-stepped sheet edges on Waveform's ribbons (22 Dec, Visual Auditor, seen on Bead Me Up at 1600x900): to be
      smoothed (decided by the lead, 27 Dec)** ([the rule](../Guardrails.md#accepted-looks)). The lead looked: visible
      in normal size at 1920x1080, hard to see at 4K; the picture is in
      `.artifacts/evidence/visualizers/shared/held_faults/20261227_lead_look/for_operator/`. The other seven faults on
      hold were light, water or gone, and are off the list (`AUDIT.md` there). The lower edge of a steep sheet shows
      steps under the rim where a bright strand crosses it. Old and new builds alike. Checked 23 Dec: the threads and
      rims beside it are clean now, the body's own cut edge still steps (the same preset, 1920x1080, 22.0 s of
      `1985_loud1` at 1700, 730 and 940, 560): its Filament Body of 0.7 fades only partly at its end. Owner: Waveform's
      ribbon shader (`weaveOutline`), with the bead's next pass.
- [ ] <a id="documents"></a>**The documents have outgrown their readers** (460 files, 100,600 lines; 244 of the files
      are historical records). The operator asked on 27 Dec whether a consolidation pass and a general audit are needed,
      and chose: the proof guides first, then the read-only audit of the rest (the lead's own work; no builder gets new
      work for now). Seen the same day in the [proof guide](../Guides/Fast_Reactivity_Baselines.md) alone:
      - about half of its 1,900 lines are finished checklists, old build numbers and evidence paths (17, 18.3 to 18.12);
      - 4.1, 4.2, 10, 14.2 and 18 still order picture proofs of whole takes, which went on 26 Dec;
      - [the parity guide](../Guides/Native_Parity_And_Timing_Proof.md) repeats its layers, its triggers and its
        before-and-after method in other words;
      - the lead wrote a third page beside the two before reading them to the end (folded back in as its section 0).

      The order: (1) the proof guides become one short guide, as the pattern for the rest; (2) a read-only audit of
      every other document but the historical records, one verdict each: keep, merge, shorten, out of date; (3) then one
      area after the other, each rule kept in one place, finished history out (git keeps it).
- [ ] <a id="stored-proofs"></a>**One of the eight stored reactivity checks can judge nothing yet: Extruded Bubble's
      (four on 25 Dec, each mode's 60 s take `nightsolong_acousticsoft1`, layer L, on main).** Bubble, Spectrum,
      Oscilloscope and Spline Curve were the same as their stores; Extruded Spectrum, Neon Lake and Waveform are taken
      again. Sphere and Concrete Rain have none. Its thirteen stored runs differ from today in the settings identity
      only. Owner: the lead, **once, before the merge of the glass builder's last piece (Ice Passage), which closes the
      mode's pass** ([the guide's rule for a full set](../Guides/Fast_Reactivity_Baselines.md)); about 19 minutes on one
      processor thread:
      `python tools/visualizer_replay/native_record_identity.py --mode extruded_bubble --store compare --stored --readmit-provenance --full --milestone-reason "..." --out .artifacts/evidence/visualizers/extruded_bubble/reactivity/<date>_readmission`.
      - *Ruling (operator, 25 Dec):* no mode reacts otherwise than expected now; what lies outside the reactivity proofs
        is most likely something to add, and if not, these states are good ones. No long, bloated captures: the proofs
        are small, tight and additive for a reason. So today's states may be captured, one
        mode at a time, as small as the guide admits.
      - [x] *Neon Lake:* traced 25 Dec. The tree of 22 Dec (`36e94f3da`) with today's core is the same as the store; of
        the 5,455 inputs' stored values only clocks and drifts moved. The steady clock (`4d27b8d59`, `83a8f28a6`) sends
        ticks where seconds stood (3.289754 s are 842.177 ticks of 256 a second), and Crescent Gap took over the rays'
        fixed values. Bars, reaction, bands, beats, events: none among them. Captured again 26 Dec, layer L: 13 runs in
        130 s, and the same on a second replay.
      - [x] *Waveform:* traced the same way. One value of 256 in the record moved, `ribbon_u_surface`: a ribbon is
        divided in 16 across instead of 8, for the finer bowed ribbons of 23 Dec. Pulse, width, glow and bursts did not
        move. Captured again 26 Dec, layer L: 6 runs in 188 s, and the same on a second replay.
      - [ ] *Extruded Bubble* refuses before it replays ("missing or stale material provenance", all 13 runs): the mode
        has gained settings since the capture (`5ffbe8489`), and since 24 Dec its record is version 12. Capture again
        once the ice film is merged, so that it is done once.
      - [x] *Extruded Spectrum* refused too ([why](../Guides/Fast_Reactivity_Baselines.md)). Captured again 25 Dec,
            layer L: 11 runs in 41 s, and the same on a second replay. The three branch runs without the cast shadow are
            gone from it, because their runs draw the shadow now.
- [x] **Extruded Bubble's paced session lost 0.05 to 0.17 s of audio (22 Dec, cured 24 Dec).** Its first step loaded 33
      modules, shader texts among them, in .23 to .27 s while the music played on; the app's own sessions take the same
      way. Bubble (30 ms) and Waveform (43 ms) did it too. Each mode's registry entry now names what its steps import
      (`first_step_modules`), and it is loaded before the cadence starts: 17 ms, nothing lost. (The two of
      `test_vulkan_shader_readiness.py` pass again, 24 Dec; `native_lab.py`'s two were closed 22 Dec.)
- [x] **No fault of the product: the owner refuses to leave Concrete Rain in the identity gate where the native core is
      missing (24 Dec).**
      `test_visualizer_owner_engine_worker.py::test_the_owner_on_the_worker_presents_the_in_process_owners_frames[concrete_rain]`
      stops on the worker's side with "the owner refused the switch to spectrum"; in the engine's process the same
      script switches, and the other nine modes pass. With the native core installed (`tools/worktree_prepare.py`) all
      ten modes pass, so prepare the worktree first.
- [~] **Eight product faults the Theme Studio's coverage found are mended (22 Dec), each with its test:** roles a theme
  sets and a surface did not show, and things unreadable in some themes (the list: this file at `491ebdec6`). Close with
  the Studio's acceptance.
- [ ] **The Media bar's surface choice has no default of its own (23 Dec, Theme Studio).**
      `widgets.global.media_controls_surface_mode` is missing in `default_settings.py`:
      `resolve_media_controls_surface_mode` (`rendering/quick/widgets/surface_material.py`) lets the older
      `widgets.media.controls_surface_material` speak while the new key is absent, so it migrates at every read.
      Proposed: move the old value once at load, declare the default `inherit` beside the header's and the border's,
      read one key. Harmless today: both spellings give the same look.
- [ ] **Roles a theme can hold and nothing draws (22 Dec, Theme Studio).** The list is `WITHOUT_EFFECT` in
      `ui/studio/appearance/parts.py`. In Settings: the size grip, disabled helper text, group title text, the slider's
      recommended mark, the ghost action's own colours, the check box's four edge colours twice, the popup's own
      container, button and input colours, two popup icons, the context submenu and the colour dialog's own palette. In
      the widgets: `gmail.action.hover`, `media.mute.border`, `media.mute.inner_border`, `media.transport.separator`,
      `steam.panel.alt_surface`, `steam.artwork.surface`, `steam.artwork.stripe`, `system_audio_osd.icon`,
      `context.menu.disabled_text`, `context.submenu.checked_surface` (since 23 Dec the lit bar is the pointer's alone,
      and a ring marks the chosen row). Each control takes another role today (the mute button the transport bar's
      border, the Volume display's speaker the accent). They stay in the format because shipped themes author them.
      Owner: the format's next version drops them, with the themes rewritten by the converter.
- [x] **The live matrix has a control nobody writes (22 Dec, the [doc
  sweep](../Audits/Docs_Sweep_2026-12-22.md#found-in-the-tools-and-the-code)).** Gone on 26 Dec with what it read:
  each row of `tools/preflip_pack.py` holds the core's own count of its work a frame (`Host.work_counts()`, ABI 94)
  and a comparison says "the same work" or what differs. That count replaces the lost call counts as the proof that
  an addition costs other modes nothing. The tool goes with [the table after the flip](NativeModes.md), which it
  measures.
- [ ] **What is left of the odd files other players play (23 Dec, SMP slot).** The FLAC testbench and the MPEG vectors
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
- [ ] **A test of the audio core that a busy machine can upset (26 Dec, once).**
      `volume_mute_and_pause_act_at_once_however_long_the_system_takes_to_answer` failed at "no longer muted"
      (`native/audio/tests/device_test.cpp`) while eight test programs ran side by side, and passed five times in a row
      alone. Whether it waits by the clock was not looked at. Owner: whoever touches that file next.
- [ ] **An AIFF file whose program never came to fill in its length (26 Dec, read in the code).** A WAV of that kind
      plays to its end since 26 December; an AIFF is called damaged, or plays nothing and counts as played
      (`native/audio/src/containers/pcm_file.cpp`, `AiffFile::open`). Rare: such programs mostly write WAV. Owner:
      whoever touches that reader next.
- [ ] **The module's workflow builds any commit that GitHub finds by its number (26 Dec, read).** That is also one of a
      stranger's copy of the repository, if its number is given by mistake (`audio-module.yml`, "Validate inputs", and
      the product workflows). `audio-search.yml` asks since 26 December whether the commit lies on a branch of ours;
      the same four lines would do there. Only the lead starts them. Owner: whoever touches those workflows next.
- [ ] **The audio core's tests do not compile with GCC 13 and newer (26 Dec, found in WSL).** Two of its new warnings
      are wrong about older lines (`Writer::text` in `native/audio/tests/support.h`, called by `makeWav`: "writing 1
      byte into a region of size 0"; `loudness_test.cpp` 94 and 198: "possibly dangling reference"), and warnings are
      errors there. The runner has Ubuntu 22.04 with GCC 11, so nothing is broken today. Owner: whoever moves the audio
      module to a newer Ubuntu.
- [ ] **The bars hear other frequencies on a device that does not run at 48 kHz (23 Dec, SMP audio core, read in the
      code, not measured).** The capture opens at the device's own rate (`utils/audio_capture.py`), but
      `widgets/spotify_visualizer/bar_computation.py` spreads the bars over the transform's bins by number, so for one
      block size a bar lies about 8 % lower at 44.1 kHz and twice as high at 96 kHz. Neon Lake
      (`shockwave_frame_runtime.py`) and the Sphere (`sphere_zones.py`) read bars as frequencies and assume 48 kHz
      (`raw_audio_scale.ANALYSIS_SAMPLE_RATE`). A cure changes reactivity, so nothing is touched without the operator.
      Owner: the lead, with SMP step 4, which measures it ([what was
      found](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#5-the-ring-for-the-visualizers)).
- [ ] **A graphics chip with one queue in all still compiles in the frame (23 Dec).** ABI 88 needs a second queue for
      its background compiles; some old integrated chips have none. Owner: the lead, with [shaders that prepare
      themselves](QoL.md), whose separate process covers those chips too.
- [x] **The pipeline of the Waveform's stones is compiled in the window's frame (24 Dec, found with R-314).** A mesh
      pipeline was no recipe for the core's compile threads. With a shader the driver had never seen, one frame took
      378 ms; with a known one, 1.5 ms. So the first start of the Waveform with stones after a new driver or a new
      version could hold its window that long once. Mended with [step
      7](NativeCoreOneBuild.md#step-7-mesh-pipelines-are-made-ahead-and-the-core-notes-and-remakes-its-pipelines) of the
      core's small changes (ABI 92): it is made ahead like the others. In main since 26 Dec: a cold first
      start holds the window 49 ms instead of 335.
- [ ] **The replay tools still ask for a whole build in one record (24 Dec, found with R-314).** They want it, so that
      their hashes do not follow the cache (`tools/visualizer_replay/native_stream_adapters.py`, `prepare`;
      `owner_render_parity.py`, `_ParityRoute`), but with shaders new to the driver that one frame compiles all of them
      and can pass its 60 s, as the captures did. Cure: play the first frame until nothing is left to compile, then ask.
      Owner: the lead, with the stores' next capture.
- [ ] **Qt Quick's own shader file is still written whole at each close (23 Dec).** `qqpc_vulkan`, capped at 64 MB since
      ABI 88, and 54 MB large on 25 Dec from source runs: past the cap it is not read at the next start, so it has to be
      trimmed or begun anew before that; the core's own files are written only when something new was compiled. Owner:
      with [shaders that prepare themselves](QoL.md).
- [x] **A Visualizer's motion grows coarse after a day (23 Dec).** The shaders work out every movement from one count of
      seconds since the start, a 32-bit float: after 24 hours its step is .008 s, after 48 hours .016, longer than a
      frame. Starting the count over now and then only hides it: everything jumps in that frame (operator, 24 Dec: "Is
      that really a root cause solution?"). Cure: `rendering/gl_programs/steady_clock.py`. The record carries whole
      ticks, a shader asks how far something of a fixed pace has come, and that whole-number multiplication goes round
      by itself exactly where the picture repeats. In main, 24 Dec.
      - [x] Concrete Rain: every reader (`tests/test_steady_clock.py`).
      - [x] Neon Lake: every reader of its two clocks (`uTime`, `uWaterTime`), with the water lines' Scroll and Separate
        Beams, which had the same fault (`tests/test_steady_clock.py`).
      - [x] Neon Lake's clouds, their threads and the nebula: each octave of the shared sky's noise asks the clock for
        its own share of the way (`scene3d_sky.py`, `tests/test_scene3d_sky.py`). About 0.04 ms a frame for a nebula
        at 1920x1080.
      - [x] The struck water's count of steps (Neon Lake's rain; no other mode has it) left whole numbers' range after
        207 days, and the record was then refused. It goes round after 194 days with the clock, and shader and
        processor compare two counts over that seam (`tests/test_surface_field.py`,
        `native/core/python/surface_field_check.py --rounds seam`).
      - [x] Extruded Bubble's climbing beads, snow and specks: how far each has come (`uBeadTravel`, `uSnowDrift`,
        `uSpeckTravel`) is a clock too, which every path asks for its own share (`tests/test_steady_clock.py`).
      - [x] Extruded Bubble's surface, its nets of light and the kelp (`uSurfaceTravel`, `uKelpSway`), in every scene
        and on the shelf; every speed and the lean they share as before (`tests/test_steady_clock.py`).
      - [x] Extruded Bubble's time, its wakes' and its rays' shimmer (`uTime`, `uTrailTime`, `uShimmer`): dust, embers,
        haze, veils, the floor's light, beams, murk, the shelf's glare (`tests/test_steady_clock.py`).
      - [x] Extruded Bubble's lanterns: how far their chains have swum, which path each is on and the colour it drifts
        through (`tests/test_extruded_bubble_lanterns.py`).
      - Looked at and sound: Waveform (its counts start over with each sweep; only a slow fog drift uses the time),
        Sphere, Spectrum, Oscilloscope, DevCurve and Bubble (worked out in Python's 64-bit numbers).
- [ ] **On OpenGL, Waveform's very first start stands for half a minute (24 Dec, built Dashboard).** With no shaders of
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
- [ ] **Two tests of `tests/test_qtquick_runtime.py` can never run on this PC (24 Dec).** They want two displays beside
      the primary, three in all, so that nothing shows on the operator's own. Tests stand on a hidden desktop today,
      where nothing shows on any display: there the primary may count, and two displays are enough.
- [ ] **A Studio slider that sets a pace throws the pattern once after a long run (24 Dec, as before the clocks).**
      Where a pace comes from a setting (Extruded Bubble's surface way, light width, path length), a new value applies
      to the whole way gone so far, so the pattern jumps while the slider moves. Cure: keep the way gone at a change and
      count from there. Owner: Extruded Bubble's next builder.
- [ ] **Every step of a resize is dear with Concrete Rain, whatever the Render Method (24 Dec, seen while R-315 was
      proved).** In a drag at 1440 x 810 a frame takes 23 to 31 ms at Native (95th percentile 74 to 77), 20 to 32 with
      DLSS and 20 to 28 with FSR; Extruded Bubble takes 3 to 4 at Native in the same drag. The cause was not looked for;
      first suspect: the wet street, which is marched again for each new size (`core/kept_street.py`). Owner: Concrete
      Rain, with its next pass.
- [~] **Neon Lake's rain, after a frame longer than 33 ms** (found with the clocks): the steps left out kept the
      splashes of two seconds before in their places, which stood up a second time, after a longer gap all at once in
      the middle of their lives. The places are emptied (`surface_field.strike_text`; round `gap`).
- [ ] **A few hard orange specks beside the corner's smeared far lamps (23 Dec, in main too).** At 1920x1080 about x
      1480 to 1720, y 150 to 330: the smear of what is far (`SMEAR`, `concrete_water.py`) picks up single bright pixels
      of the lamps' cores. Owner: Concrete Rain, with its next picture pass.
- [~] **The settings tree's rail strikes through labels (23 Dec; built with the alignment, to be accepted with it).**
  Guided Setup's Clocks, Gmail and Steam pages and Cache Maintenance: `ui/widgets/bucket_tree.py` skips a row's own
  label when it has a description style, so the rail runs through it to the control. Fix and picture:
  [Settings_Alignment.md](Settings_Alignment.md) 2.1. Owner: its step 1.
- [~] **"Conflicts with ..." makes a widget's Layout page wider than the window (23 Dec; built with the alignment).**
  The line never wraps and its end is cut (24 to 97 px): `ui/tabs/widgets_tab.py::_update_stack_status`.
  [Settings_Alignment.md](Settings_Alignment.md) 2.2. Owner: its step 1.
- [ ] **Settings by keyboard and screen reader (23 Dec, found on the alignment's Tab walk; older than it).** (1) One
  control in nine has no name a screen reader can say: a box or slider behind a label (Position, Margin, Monitor, a
  transition's duration) is announced as its kind alone. Cure to look at: the one place that already visits every field
  of a page with its column (`ui/settings_control_columns.py`) gives a nameless one the words of its row's label. (2)
  Tab passes the headers of all buckets before it enters the open one, because the headers are built first
  (`build_bucket_toggle`'s callers); it should go from a header into its own body. Owner: the lead; nothing owed now.
- [ ] **Usage Ratio on the Sources page is hard to read in some themes (23 Dec, seen on the alignment's pictures; older
  than it).** Its frame takes the theme's accent fill and its two figures keep the page's text colour: 2.6 to 1 in
  Alpine Observatory, where text needs 4.5. The frame also stays as bright while the control is off. Fix: the figures
  take a text role checked on the frame's own fill (`ui/tabs/sources_tab.py`, `ratioFrame`). Owner: the lead.
- [x] **In half the dark themes the pills, fields and buckets cast no shadow one can see (operator, 26 Dec, on the
  Visualizers' pills in Alpine Observatory: "Why is there no shadow in the dark version there?").** It is drawn, but the
  theme gives it a colour as pale as the panel it falls on: 25, 41, 58 on 19, 35, 53 there, so a shade lighter. Of the
  104 dark themes shipped 47 stay under 1.10 to 1 and 37 of them cast a paler patch instead; the 14 light ones are all
  sound (at least 1.27 to 1 in the middle, every token). The colours stand in the documents (`shadows` in
  `themes/*.srappearance`: `button.pill`, `input.spin_combo`, `navigation.tab`, `bucket.closed`, `bucket.open`), older
  than the pills' dot. Cure: those documents get a shadow darker than their own panel, in the theme's own hue, at the
  strength they have (black would give 1.19 to 1 in the middle), and the check of the shipped themes refuses a shadow
  that is not darker than its panel, so no new one comes in. Not a patch in the renderer: the theme owns the colour. It
  changes how half the themes look, so pictures first. Owner: the lead. **Done 26 Dec, both looks agreeing:** the first
  try changed only the colour in 47 documents and stayed invisible in half of them. Now all 103 dark documents have
  every shadow as many steps of L* darker than its panel as the light themes have in the median, or what a very dark
  panel allows at a strength of 235 (then 1 or 2 px more offset), and `tools/ship_theme.py` (`shadow_faults`) refuses
  less. **Finished the same day after two looks:** on clear glass (55 documents, and the compiled Default Dark by the
  same rule) a hard shadow is at most 18 steps over a bright desktop, which leaves 6 to 8 under a pill over a dark one;
  the check holds both limits. Eight near-black themes (Smoked Neon Orchard, Smoked Violet Jade, Smoked Absinthe,
  Magenta Ash, Electric Violet Gold, Obsidian Orchid, CRT Amber Terminal, Nocturne Split) had panels no shadow can be
  seen on; they are lifted to about L* 12 in their own hue, and the check no longer excuses a dark panel. The operator
  sees before and after when they are back.
- [x] **A closed bucket on the Fullscreen Mode page had no shadow below it, in every theme (26 Dec, mended).** Each
  bucket stood in a widget only as high as itself, and Qt cuts what a widget draws at its parent's edge. The rows now
  stand in the group itself (`build_collapsible_bucket`, `ui/tabs/media/builder_scaffold.py`); nothing else moved.
- [x] **A group's fill lay under the lower edge of its title and began above its border at the top left (26 Dec,
  mended).** The title's box reached into the frame, and Qt leaves the border out there but not the fill. The title now
  stands above the frame, 11 px higher, and the frame is whole (`QGroupBox::title` in `ui/settings_theme.py` and
  `ui/tabs/shared_styles.py`).
- [ ] **Ghost's own window buttons vanish over a bright wallpaper (26 Dec, seen beside the strip in Settings' title
      bar).** Minimise, maximise and close are white strokes on clear glass with nothing behind them. Cure: the surface
      the mode buttons have there. Pictures: `.artifacts/evidence/settings/shader_strip/20261226_strip`. Owner: the next
      theme round.
- [ ] **Words in Ghost's sidebar look smeared over a bright wallpaper (26 Dec, the Visual Auditor's find, older than the
  shadows' change).** The shadow of the words, not of the buttons, is strong there against a pale panel. Look at the
  text shadows of the clear-glass themes over a bright desktop (`text.*` in `SETTINGS_SHADOW_STACKS`). Owner: the lead.
- [ ] **The quiet words of Settings and Guided Setup vanish when something plain white lies behind clear glass (26 Dec,
  seen in Idle or Pause's pictures, older than it).** The panel covers a third, so over white it is 178 and the words
  (`text.secondary`, 170) stand at about 1.1 to 1, white words at about 2 to 1. Over real wallpapers both read well.
  First a look at the real window over a white one, because what Windows adds to the glass is not in the pictures; then
  the panel's cover follows how bright it is behind it, never the words' colour alone. Owner: the lead, with the entry
  above.
- [x] **Most native check scripts, and the harness the new ones share, ended with 0 also after a failed round (26 Dec,
  mended the same night).** A chain of them could not be trusted. All of `native/core/python/*_check.py` now end with 1
  for FAIL.
- [~] **The lowest 10 px of a Studio panel took no clicks (23 Dec, found and mended with the alignment).** The scroll
  view's horizontal bar, unseen and with nothing to scroll, lay over them; a row scrolled to the panel's lower edge
  could be missed. `C.ScrollBar.horizontal.policy` is off in every scroll view of the Studio (`StudioShell.qml`,
  `ThemeEditor.qml`, `HelpOverlay.qml`).
- [~] **The Studio's Response Editor scrolls sideways in a 1280 window (23 Dec; built with the alignment).** It asks for
  820 px and gets 808 (`ui/studio/qml/StudioShell.qml`, `dockFlick`); not at the default 1500. Owner: the same list,
  step 4.
- [ ] **Loading a layout slot shows no new frame for about 0.6 to 0.75 s (measured 23 Dec; the same before the slots'
      previews).** A load replaces the whole display generation (the fenced rebuild), so the old windows end and the new
      ones are built and revealed. Four loads each on one 4K display with recorded music: 662, 663, 760 and 555 ms on
      main (`6c777f769`), 595, 735, 729 and 612 ms with the previews. It is black in between. Cure to look at: keep the
      last frame on screen until the new generation is revealed, or change only what differs between the two layouts.
      Owner: the lead; nothing owed now.
- [ ] **Two test files cannot share a process in this order (24 Dec, found on the application kernel; older than it).**
  `tests/test_logging_config.py` before `tests/test_visualizer_engine_worker_lifetime.py`: the CUSTOM reload test there
  reaches the real `QCoreApplication.exit(1)`, because the old display generation is never released and its barrier
  times out. Alone, and after other files, it passes. Likely what the logging tests leave set up keeps a record that
  refers to the generation. Cure: find what holds it (`gc.get_referrers` at the timeout) and have the logging tests put
  it back. Owner: the lead; until then a chunk that draws this order fails there.
- [~] **Reindex in Preset Repair wrote a preset's whole file anew (24 Dec, found on the operator's swap in Neon Lake;
  mended the same day).** No setting ever changed, but Git showed all 13,167 lines of Crescent Gap as new. Three causes:
  Reindex and Swap both wrote two spaces deep whatever the file had (Crescent Gap has four), Reindex sorted the keys,
  and both wrote Windows line endings (operator: "Isn't that likely a line ending issue?"; Git hides those, an editor
  does not). Both now write through `format_like_source`, as the Studio's save does: all 79 presets shuffled with gaps
  on a copy differ from before in two lines each at most.
- [ ] **About lists five keys and leaves out the rest (24 Dec).** Missing: Z and X (image), C (transition), P (pause)
  and the number keys (layout slots), which the menu's own rows name (`core/settings/context_menu_rows.py`,
  `ui/settings_about_tab.py`). Cure: one table both read. Owner: the lead.
- [x] **`WidgetRuntimeManager` still carries the old presentation host's life cycle (24 Dec).** The bound host and
      `initialize_widget`, `activate_widget`, `deactivate_widget`, `cleanup_widget` with their `_all` forms and the
      state queries (`rendering/widget_runtime_manager.py`, about 190 lines) are called only by
      `tests/test_widget_runtime_manager.py` and test hosts; the product only writes `has_bound_host`, always false,
      into the runtime's diagnostics (`rendering/quick/runtime.py`). Deleted with their tests the same day.
- [ ] **The Reddit helper is packed with 918 of our own files (24 Dec).** The packer's analysis follows a late import
      out of what the helper needs into most of the product, so its exe is 14 MB; it also carried PyOpenGL's DLLs until
      that left the product. Cure: find the import that leads out and name it as excluded, or move what the helper needs
      out of its module. Owner: the lead.
- [ ] **An old folder stays on disk (24 Dec).** Nothing writes or clears `<LOCALAPPDATA>/SRPSS/gl_program_cache/` since
      the product compiles no OpenGL program of its own; it holds up to 64 MB. Cure: one removal at a start or by the
      installer. Owner: the lead.
- [~] **Tests reached the operator's own link queue (24 Dec, found on A5's controls; closed the same day, to be
      accepted).** Nothing kept a test from the link helper's folder in `%ProgramData%\SRPSS` or from its scheduled
      task. `tests/test_reddit_helper_runtime.py` wrote the real launch record on every run (for 15 s the saver then
      wakes no helper), and a control that put a fault back queued a made-up Steam page, which was taken out again
      before any helper ran. `%ProgramData%` is the tests' own folder now, from the first line of `tests/conftest.py`
      like the two profile folders, so a process that a test starts keeps to it too; each test process has one of its
      own that begins empty and goes with it, so nothing carries over; and no test starts a helper (bar:
      `tests/test_storage_root_isolation.py`).
- [ ] **A screen reader hears a segmented choice's name and never which one is chosen (26 Dec).** `SegmentedChoice`
      (`ui/widgets/segmented_choice.py`) is one painted widget without a value for assistive tools: every quality row in
      Settings, and Guided Setup's picture fit and 3D Quality since. Cure: an accessible interface with one radio button
      per segment. Owner: the lead.
- [ ] **A System Stats card with nothing to show is an empty card (26 Dec).** With CPU, memory, uptime and network off
  and the GPU's row off too, or on where no card can be read, the header stands over an empty box of full height
  (`SystemStatsPresentation.qml`, `rowsHeight` holds four rows whatever is shown). Older than the GPU row, which only
  adds the second way there. Cure to choose: the page keeps the last box ticked, or the card says in one line that
  nothing is chosen. Owner: the lead.
- [x] **One test file spoiled a class for the next one (26 Dec, cured the same day).**
  `tests/test_settings_live_apply_l2b_coverage.py` before `tests/test_light_theme_text_shadows.py` failed the Feed's
  and the System Stats card's question there ("Internal C++ object (QMetaObject) already deleted"). In PySide, the
  answer of `model.metaObject()` ends with a model that its C++ parent deletes, and the class's own `staticMetaObject`
  with it, for the rest of the process. The two helpers ask the class now. No product code does this.
- [x] **Preparing a worktree again kept the native module of an older core (26 Dec, mended the same day).** After a
  merge that brought another `native/core`, `tools/worktree_prepare.py` said "native module present" and every test
  that opens the core failed on its number. It compares the module's own manifest now and replaces what does not fit.
- [x] **A 33rd shape of a field in the middle of its record freed pipelines the record still used (26 Dec, read, never
  seen).** `FieldRecorder::pipelineFor` dropped all 32 while `record` held pointers to those of its earlier dispatches.
  Room is made before a record now, never inside it (ABI 93, in main since 26 Dec).
- [ ] **One timing check of the job thread fails now and then on an idle card (26 Dec).** `job_service_check.py --rounds
  swap`, `image_change_frames_cheaper_than_in_frame`: medians of 5 and 10 frames jump between 0.7 and 3.7 ms with the
  card's clock (ABI 92 and 93 alike, 1 of 17 runs failed). Fix: more frames of each kind in turn. Owner: the next core
  builder.
- [x] <a id="qt-ends-on-a-worker"></a>**A Qt object could be ended by a background thread, and the program dies of it
  (26 Dec, seen once, in a test process; mended the same day).** Python's garbage collection runs on whichever thread
  allocates, and it destroys a Qt object that has no owner right there. A census of the real owners found such objects
  in the product at every replaced display generation, every closed Studio, every retired Visualizer route and every
  ended session of the engine worker; each has an owner now, and a test counts what is left over. What was found and how
  each was mended: [R-318](../Historical_Bugs/R-318_A_Qt_Object_Could_End_On_A_Background_Thread.md).
- [x] **Concrete Rain's Variable Rate Shading switch did nothing (26 Dec, mended the same day).** `config_applier` never
      passed it on. Found beside it and mended: a scene that was already drawing ignored a change of VRS or Render
      Method until it started anew, in both modes ([box](Performance.md#upscalers-that-do-not-save)).
- [ ] **Light Veils costs about 3 ms at 4K (26 Dec, measured beside the ice).** Owner: the core's item 5, the exact
      cuts.
- [ ] **Two small losses while a paused Visualizer wakes (26 Dec).** A Save that still waits when another pause comes is
  dropped, because that pause cancels Edit; and a layout slot saved from an open Edit in the first second answers "Not
  saved". Fix: the Save is done before the pause takes the card, and the slot waits for the card. Owner: the lead.
- [ ] **Letters show through Guided Setup's picture of Spectrum (26 Dec, Visual Auditor).** The preview has another
  text's lettering behind it. Owner: whoever takes those pictures next.
- [ ] **One step of the Studio's warm-up holds Settings for 0.15 to 0.2 s (26 Dec).** `ui/studio/warm_up.py` imports
  `rendering.quick.visualizer.native_route` with 47 modules in one idle slice, some 0.8 s after the window is there: a
  fade that runs then jumps to its middle. Cure: its larger imports as steps of their own before it
  (`rendering.native.extruded_spectrum_values`, 70 to 100 ms, likewise). Owner: the lead.
- [~] **The start's own transition holds one long frame where the Visualizer joins: 48 ms since 27 Dec, 65 to 78 in the
  same hour without the last step, 185 to 198 at first** (a 4 s start with Extruded Bubble, so that the join falls
  inside it). The interface's thread held it: at its first draw the Visualizer imported its modules, read its shader
  files and unpacked them. All three are done ahead on the pool now (`native_route.prepare_mode`; the unpacking since
  ABI 99, `mode_shaders_ahead`), and taking the program costs that thread 8.5 ms where it cost 25 to 29. What is left is
  spread: some 24 ms of that thread's other first work and 10 of the render thread's first records. The frame of 300 to
  480 ms at the transition's end lies on a still picture and is seen by nobody. Evidence:
  `.artifacts/evidence/native_core/transition_start/20261227_n_ahead1` to `3` (1 and 3 without the step).
- [ ] **On a display where nothing moves the next transition is not prepared (27 Dec).** The idle warm-up takes its
  steps after frames that are rendered anyway. With only a clock it goes on about once a second, so its last step, the
  run drawn ahead, came 3 to 7 s after a change (two of nine not within 9 s); without a clock or a Visualizer it stands
  still. Such a run begins at its beginning, but the standing photo waits 30 to 240 ms for it, by whether the driver has
  its pipelines. Fix: let the idle step ask for its one frame where none comes; that widens `Spec.md`'s exception to "no
  repaint-for-warmup", so the lead decides. Owner: the lead.
- [ ] **Page Curl's start drawn ahead holds the GUI thread for 18 to 25 ms (27 Dec).** The others take 2 to 9. About
  half of it are modules that its scene imports only there, the other half its page's grid, made in one go (9 ms the
  first time, 4 later). It falls into the still time between two photos, and a playing Visualizer may lose a frame or
  two to it. Fix: name those modules in its warm units (`next_quick_transition_warm_unit`) and make the grid on the
  pool. Owner: whoever takes Page Curl next.
- [ ] **The pictures of the last window stay on the card until another window draws (27 Dec, seen by a test).** A closed
  window's device rests for the next one (`keepWindowDevice`), and its last photos and fields with it (two to four
  pictures, 33 MB each at 4K); they go at the next window's first frame, so they never add up. Seen with hidden
  windows (`composite_live`, `job_images`); whether a closed Dashboard page does it too was not looked at. Fix (C++):
  free what waits when a device goes to rest. Owner: the builder of the cores.
- [ ] **`shadow_map_check.py` fails on a soft edge since 22 Dec (found 26 Dec).** Round `through`,
  `no_step_in_the_soft_edge`: the largest step from pixel to pixel is 0.062 where 0.06 is allowed. The core is not the
  cause: the same build with the shadow's text of before `65c8caf98` (the levels read as a smooth curve) gives 0.045,
  as ABI 84 did. Look at the edge first; then mend the text, or say why this step is right. Owner: whoever holds
  Shadow Theatre.
- [ ] **Our runs share NVIDIA's store of compiled shaders with the screensaver (26 Dec).** It is one for all programs
  (`%LOCALAPPDATA%\NVIDIA\GLCache`) and ends at 1 GB here. While it stood there it kept nothing new, and
  `pipeline_door_check.py --rounds prepare` failed three times on a sound core; later that day the driver had made room
  (889 MB) and the same check passed. In that state a program compiles anew at each start what it could not store, a
  mesh pipeline about 0.75 s; what the app's own preparation does then was not looked at. That round has a store of its
  own now. Fix: `tools/run_turn.py` gives every run one on D: (`__GL_SHADER_DISK_CACHE_PATH`, beside its `TEMP`), which
  also makes the first runs in it slow. Owner: the lead.
- [ ] **Some tests of the core never run on Linux (26 Dec).** They name the Windows folder and the `.pyd` themselves
  (`test_neon_*`, `test_waveform_cloth_mirror`, `_puddles`, `_smoke`, `test_extruded_bubble_ice`, `_lanterns` and a few
  more: search `tests` for `"native_module"`), where `tests/_native_module.py` knows the platform's own.
  `test_native_gl_warm.py` is mended; its nine live tests pass in Debian at the first try. Owner: the next builder with
  a Linux run.
- [ ] **Statements on visualizers nobody has held against the code yet (26 Dec).** An audit read the visualizer pages
  against the code; 13 passages were wrong and are mended. Not settled: `Target.md` of Extruded Bubble, the rays at 3 %
  at zero drive, the beads' ±10 % and a radiance of 2.4; `Spec.md` on Extruded Bubble, which mixes demands with what is
  built; `Concrete_Rain.md`, whether the alley's air still breathes with lamps that are constant now;
  `Sphere_Visualizer.md` ("three times as bright"); Bubble's runtime caps in `Visualizer_Reference.md`. Searched but not
  read line by line: the rest of that page, the later parts of the reactivity guide, the dated parts of `Target.md`.
  Until then nobody briefs from these without reading the code. Owner: whoever next works on the mode.
