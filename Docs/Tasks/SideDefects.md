# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: what was found in passing and is not mended yet, each with its cause, its cure
and its owner. Grouped by nobody's plan but their own: Extruded Bubble's glass and its stored check, Waveform's edges
and water, Settings by keyboard and screen reader, the audio core's odd files, the shader file that only grows, two slow
test files, and seven tests that fail on main (five from 22 Dec, two from 23 Dec). What is closed leaves this page;
watches with no work owed are in the [Watchlist](Watchlist.md).

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **Onboarding media disagree with their generator (20 Dec, box 4 batch 4).** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
- [ ] **A bubble before the lens may cover half the view on a loud beat (23 Dec, slide 8 of the first full show).**
      R-219 lets the solo shell nearest to the lens fade once it takes more than 0.30 of the view (gone at 0.52), but
      `ebLens` (`rendering/gl_programs/extruded_bubble_shade_glsl.py`) measures the steady radius while the shell is
      drawn with its breath on it (`bubble_instances`, `rendering/gl_programs/extruded_bubble_scene.py`; on purpose
      since 24 Oct: a breath must not refocus the lens). With a wide breathing range the drawn radius is up to 3.3 times
      the steady one (Indie Gogo over 14 seconds of the showcase's recording: median 1.45, one frame in twenty 2.9), so
      a shell drawn over half of the view counts as a small one and stands there whole. Fused groups already go by the
      drawn radius. Cure to weigh: judge the fade by the radius at the top of the preset's breath, which is as steady
      over a beat as today's. Owner: Extruded Bubble's builder.
- [ ] **Hidden solids may be shaded all the same (23 Dec, found on Waveform's stones, worth 9 of 17 ms there at 4K).** A
      fragment drawn into the scene's shared target ends in `srpssItemOnly`, which may throw the pixel away; with a
      depth write the driver then tests depth after shading, so drawing front to back saves nothing. Extruded Bubble's
      leaves, stems, rock and shelf solids (`extruded_bubble_program.py`, `extruded_bubble_shelf.py`) are drawn that
      way. Cure: `layout(early_fragment_tests) in;` in each such fragment that neither writes its own depth nor cuts a
      shape out by throwing pixels away; measure before and after. Owner: Extruded Bubble's builder.
- [ ] **A dark hole edged in magenta in Rain Slick's water (23 Dec, Visual Auditor).** Left of the ribbon's foot at
      (1430-1530, 975-990) at 1080p, 22.0 s of `1985_loud1`: a ripple's flank throws those pixels past the end of the
      ribbon's mirror image, so the hole has the image's own edge. Smaller since `cdf8146e8`, not gone. Owner:
      Waveform's water (`mirrorDrawn` in `waveform_cloth_mirror.py`), with its next pass.
- [ ] **Stair-stepped sheet edges on Waveform's ribbons (22 Dec, Visual Auditor, seen on Bead Me Up at 1600x900).** The
      lower edge of a steep sheet shows steps under the rim where a bright strand crosses it. Old and new builds alike.
      Checked 23 Dec: the threads and rims beside it are clean now, the body's own cut edge still steps (the same
      preset, 1920x1080, 22.0 s of `1985_loud1` at 1700, 730 and 940, 560): its Filament Body of 0.7 fades only partly
      at its end. Owner: Waveform's ribbon shader (`weaveOutline`), with the bead's next pass.
- [ ] **The lit glass's small points are short dashes on single shells far off the axis (22 Dec).** They are laid out by
      the view-space normal's x and y, and there that place all but stands still from one pixel to the next one way
      (fused formations were cured the same day by `glassRoundness`);
      it is not the lanterns' light: `litGlassLight` in
      `extruded_bubble_shade_glsl.py` (`embers`, `glimmer`), which a single shell draws with `glassRound` at 1. Left
      alone, for its cure moves every lit preset's points: lay them out across the view ray, as `clearGlass` does
      its glints. Owner: Extruded Bubble's glass, with its next pass.
- [ ] **Extruded Bubble's stored reactivity check refuses before it replays (23 Dec, found on main).**
      `native_record_identity --mode extruded_bubble --store compare --layers L` stops with "missing or stale material
      provenance" for all 13 stored runs: their `settings_sha256` is no longer the mode's. The recordings and the
      fixture are the same. The mode has gained settings since the capture (`5ffbe8489`), Abyssal Lanterns' thirteen
      among them, which is likely the cause and not proven. Until it is mended the store can neither pass nor fail a
      change to this mode. Fix: `--readmit-provenance` if every judged value is unchanged, else a capture
      ([the rule](../Guides/Fast_Reactivity_Baselines.md)). Owner: the lead, before Extruded Bubble's next acceptance.
- [ ] **Five more tests fail on main (22 Dec, the same on an untouched copy).** Extruded Bubble's paced worker session
      drops 0.05 to 0.11 s of audio (`test_visualizer_engine_paced.py`, cause not looked for). The habitat's sources do
      not bake as Vulkan GLSL and `neon_rain.py:47` calls `step_text` with an argument the checker cannot resolve
      (`test_vulkan_shader_readiness.py`, two tests). (`native_lab.py`'s output past `artifact_paths`, two tests more:
      closed 22 Dec.)
- [ ] **Neon Lake and Concrete Rain load each other's frame runtime (23 Dec).** In
      `tests/test_visualizer_mode_dormancy.py` `test_real_sole_enabled_tick_imports_only_active_frame_runtime` fails for
      `[concrete_rain]` (since 22 Dec) and `[shockwave_grid]` (since Crescent Gap came in). `concrete_rain_capture.py`
      line 11 takes `music_drive_target` from `shockwave_frame_runtime`, which brings Spectrum's too;
      `neon_swell_runtime.py` line 25 takes `HIT_SCALE`, `HIT_SPAN`, `follow`, `hit_strength` and `unit` from
      `concrete_rain_frame_runtime`. No picture is affected; a mode that is off costs its import. Cure: what both read
      goes into one small module of its own (the hit's strength, the voice's drive), and the four files import from
      there. Owner: Concrete Rain's next builder.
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
- [ ] **Two measuring tools outlived the Python renderers (22 Dec, the [doc
  sweep](../Audits/Docs_Sweep_2026-12-22.md#found-in-the-tools-and-the-code)).** `tools/preflip_pack.py` reads load
  figures nobody writes, so its control is always None; `tools/frame_trace_report.py` warns of missing background events
  on every trace. (The third, `tools/overhead_baseline.py`, is mended since 23 Dec.) Owner: the full code audit, step
  14b of the live plan, with the core's own count of passes, draws, dispatches and uploads per frame, which replaces the
  lost call counts as the proof that an addition costs other modes nothing. The sweep also lists unused code and
  comments that describe the old path.
- [ ] **The audio core gives up on odd files other players play (23 Dec, the lead, FLAC testbench and MPEG conformance
      streams through the core in memory).** Every whole FLAC is right by its own checksum, and every MPEG layer III
      stream is within half a step of 16 bit, once a stored gain keeps the loud ones away from the limiter. Left: a FLAC
      whose header names too few samples stops there without a word (`faulty/05`); one whose header names too small a
      block ends after two blocks (`faulty/01`); one whose first block is not the description is refused (`faulty/07`);
      a FLAC that changes its rate, channels or width on the way is called damaged (`uncommon/01` to `04`), which it is
      not: say so, or play on; an MP3 that changes from mono to stereo plays on as mono without a word (`l3-he_mode`).
      The files lie in `D:/SRPSS_Keep/Audio Test Sets` with their hashes and origin (operator's yes, 23 Dec: tests on D:
      and on GitHub's machines, never in Git); both sets belong into `native/audio/judge.py`, the MPEG one with its own
      `.pcm` files as the judge. Owner: the SMP slot, a short task after APE and before the equalizer.
- [ ] **The bars hear other frequencies on a device that does not run at 48 kHz (23 Dec, SMP audio core, read in the
      code, not measured).** The capture opens at the device's own rate (`utils/audio_capture.py`), but
      `widgets/spotify_visualizer/bar_computation.py` spreads the bars over the transform's bins by number, so for one
      block size a bar lies about 8 % lower at 44.1 kHz and twice as high at 96 kHz. Neon Lake
      (`shockwave_frame_runtime.py`) and the Sphere (`sphere_zones.py`) read bars as frequencies and assume 48 kHz
      (`raw_audio_scale.ANALYSIS_SAMPLE_RATE`). A cure changes reactivity, so nothing is touched without the operator.
      Owner: the lead, with SMP step 4, which measures it ([what was
      found](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#5-the-ring-for-the-visualizers)).
- [ ] **A first start of Concrete Rain freezes the whole saver twice, 4 to 11 s each (23 Dec, the built Dashboard and
      Diagnostic of `b4df0f279`, both streets, four first starts of four, on a shared machine).** The render thread
      waits 15 s for a shader the job thread compiles, then makes it itself (`native/core/src/mode_content.cpp`
      `primeHolds`, `kPrimeWaitNs`, set when the heaviest took 3.8 s), and the GUI thread waits with it: no wallpaper,
      no clock, no key. Concrete Rain's two take 16 s each on a quiet machine, so any slower one always meets it. Cure:
      the bound only for a shader the job thread has not begun; one it is compiling is waited for, as its end always
      wakes the mode. Evidence: `.artifacts/evidence/build/built_product_run/20261223_dashboard_all_165726`
      (`logs_mode_concrete_rain`, 17:02:27 and 17:02:46). Owner: Concrete Rain's builder with 6e.
- [ ] **The saved shader file only grows, and is written whole at every close (found 23 Dec).** The core's
      `srpss_core_vulkan` and Qt Quick's `qqpc_vulkan` load the old contents, add the new and write everything back,
      changed or not (`native/core/src/job_service.cpp` `tearDown`, `pipeline_cache.cpp`). Nothing drops a shader that
      no longer exists. In source runs the core's file reached 166 MB in under 20 hours of changing shaders (1,177
      entries; the installed copy's 13 MB, 276), and Qt's is as large. Users see the slow form: Qt's file grows with
      every update until the driver changes. The operator (23 Dec): shaders on the SSD are "not a problem if they do not
      accumulate". Cure: a new file when the core or the shader packs change, the old one deleted; no write when nothing
      new was compiled. Only SRPSS's own files: the driver's store (`NVIDIA/DXCache`) holds other apps' shaders and is
      never touched (operator, 23 Dec: "Don't mess with my other app shaders"). Owner: Concrete Rain's builder with 6e,
      before [shaders prepare themselves](QoL.md).
- [ ] **Two test files take minutes (found 23 Dec).** `test_appearance_conversion.py` 416 s and
      `test_settings_dialog.py` 176 to 205 s (32 s when the runner's times were recorded), on either desktop and with
      other runs beside them. Much of it is setup and teardown, 4 to 7 s for one test: a whole Settings dialog or set of
      themes built and thrown away each time. Cure to look at: one shared dialog and one prepared profile per file where
      a test changes nothing, no test dropped. Owner: the full code audit (plan step 14b), measured alone on a quiet
      machine first.
- [ ] **Concrete Rain's clocks grow coarse after a day (23 Dec, read in the code, not seen).** The record holds the
      weather's and the drops' clocks as 32-bit floats of seconds since the start: after 24 hours a step is .008 s,
      after 48 hours .016, so slow water would move in small jumps. Cure: let the runtime take them round at a whole
      number of turns of whatever reads them, or carry a fraction beside the count. Owner: Concrete Rain, with 6e.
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
