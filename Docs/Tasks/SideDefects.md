# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch and stepped edges on
Waveform's ribbons and dashes on Extruded Bubble's single shells are open, and so are five tests that fail on main (22
Dec); two of the native core await their proof on a build (hosting a window held the GUI thread, a process ending with
the core's objects open hung); its spikes on fused shells and glow that shone through its glass are closed. The watches
with no work owed (a Studio tooltip failure, a rehearsal probe failure, an Extruded Bubble P repeat frame, an 18 Dec
stall pair) are in the [Watchlist](Watchlist.md).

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
- [ ] **Stair-stepped sheet edges on Waveform's ribbons (22 Dec, Visual Auditor, seen on Bead Me Up at 1600x900).** The
      lower edge of a steep sheet shows steps under the rim where a bright strand crosses it. Old and new builds alike.
      Owner: Waveform's ribbon shader, with the bead's next pass.
- [x] **Thin bright spikes on fused Extruded Bubbles near the eye (closed 22 Dec).** They are the lit glass's own small
      points (`litGlassLight`: the rim's embers and the face's glimmer), laid out by the view-space normal's x and y. On
      a large shell far off the axis, and in the neck between two, that place all but stands still from one pixel to the
      next one way, and a round point is drawn out into a line. A fused formation whose shell is over about 90 pixels in
      radius now asks how far the normal moves on (`glassRoundness`, `extruded_bubble_glass_glsl.py`) and shows no point
      where it would be a spike. Presets 1 to 11 at three moments of 1920x1080: 27 of 33 pictures the same to the bit,
      the other six (3, 6 and 10, a formation close by) changed only there.
- [ ] **The same points on single shells far off the axis are short dashes (found 22 Dec with the spikes).** Same cause;
      it is not the lanterns' light: `litGlassLight` in
      `extruded_bubble_shade_glsl.py` (`embers`, `glimmer`), which a single shell draws with `glassRound` at 1. Left
      alone, for its cure moves every lit preset's points: lay them out across the view ray, as `clearGlass` does
      its glints. Owner: Extruded Bubble's glass, with its next pass.
- [x] **What glows behind an Extruded Bubble shone through it unbent (found and closed 22 Dec).** The glass only added
      its own glow to the scene's, so nothing it covered was dimmed: the bloom of a glint or ember straight behind a
      bubble lay over it as a soft blue or orange patch, where the glass itself shows that glint bent and elsewhere. It
      was older than the lens change of 21 Dec, which took away the sharp glint that hid it. Every glass pass and the
      near layer now cover the glow by the share they cover of the scene, in whatever order the bubbles are drawn; the
      glass's own glow stays whole (`rendering/native/extruded_bubble_shaders.py`, `_glow_files`). No core change. Ember
      Drift changes most, then Abyss, Deep Water and Deep Red Ocean; Kelp Cathedral and Canopy Cut hardly at all. Test
      `tests/test_native_eb_glow_behind_glass.py`; evidence
      `visualizers/extruded_bubble/glow_behind_glass/20261222_fix/`, the cause in
      `visualizers/extruded_bubble/reactivity_rebaseline/20261222_pixels_cause/`.
- [ ] **Sphere loads the GUI stack into the engine worker (22 Dec, found on main).** `sphere_zones._blocks` imports
      `sphere_voxel_geometry` through the package `rendering.quick.visualizer`, whose `__init__` imports `item.py` and
      with it QtQuick, QtQml and QtGui.
      `test_visualizer_engine_worker.py::test_the_worker_loads_no_gui_stack_in_a_production_spawn` fails. Fix: hold the
      block geometry where importing it loads no Quick item. Owner: Sphere's zones, still in work.
- [x] **Colour rows' labels did not line up with their neighbours (found and closed 22 Dec).** "Text Colour:" was 13 px
      beside 14 px labels and started 3 px left of them on Clocks, Weather, Media, Reddit, Gmail and Transitions: six
      copies of a colour row with a label style of its own. The copies and the style are gone, a colour row is the
      shared row (`add_aligned_row`), as the Steam pages' always were. Guard: the whole-dialog test in
      `tests/test_control_alignment.py`. Evidence `settings/qol_20261222/colour_row_labels/`.
- [ ] **Five more tests fail on main (22 Dec, the same on an untouched copy).** Extruded Bubble's paced worker session
      drops 0.05 to 0.11 s of audio (`test_visualizer_engine_paced.py`, cause not looked for). The habitat's sources do
      not bake as Vulkan GLSL and `neon_rain.py:47` calls `step_text` with an argument the checker cannot resolve
      (`test_vulkan_shader_readiness.py`, two tests). (`native_lab.py`'s output past `artifact_paths`, two tests more:
      closed 22 Dec.)
- [x] **Waveform Ribbon with smoke failed in the engine worker (found and closed 22 Dec).** `SmokeLook`, `SmokeFrame`
      and `SmokeAir` were not in the frame codec, so every such frame was refused at the worker's publish.
- [x] **`run_chunked.py --chunks 1` left files out and reported a pass (found and closed 22 Dec).** With files of both
      lanes one batch held the GPU lane's alone. Results of such runs before this date prove only that lane.
- [ ] **Settings labels wrap and two Guided Setup details are off (22 Dec, Visual Auditor).** The label column
      (`shared_styles.LABEL_WIDTH` 140, copied in `widgets_tab_clock.py` and others) is some 45 px too narrow: "Text
      Shadow Extra Offset:" and "Text Shadow Darkness:" take two lines, "Background Opacity:" in the light theme. Guided
      Setup's last page shows a full scroll bar for a page that fits, and its sample menu is cut above and below with
      hard white side lines, worst on light. Owner: the lead, right after the Theme Studio's branch is merged (it
      changes the same files); one width in one place.
- [~] **Hosting a window on the native core held the GUI thread for about 0.7 s (22 Dec, Theme Studio).** On the click
      of OPEN STUDIO the first opening held Settings for 1.3 s, 0.8 s of it in `attach_host`; the second took 0.6 s,
      later ones 0.15 s. Every hosted window goes the same way. The parts, on the RTX 4090 with nothing else in the
      process: of the first window's 734 ms, 630 are NVIDIA's NGX loading itself to say which device extensions DLSS
      needs, 99 are `vkCreateDevice`, 4 the rest; the second window's 719 ms are 634 and 79, because the DLSS
      availability check that starts with the first device makes NGX load again; from the third on the question takes 1
      ms and a window 80 ms. The answer never changes for a graphics card. The core now asks once, on a thread of its
      own from the start of the Vulkan instance, and keeps it ([how](../Guides/Upscalers_DLSS_FSR.md)); it also held no
      NGX lock while it asked, so it could run into the availability check, which NGX does not allow. What stays is
      `vkCreateDevice` (75 to 100 ms a window, the driver's). Same source on Linux; cards that are not NVIDIA's are
      never asked. Test `tests/test_native_core_process_gpu.py`. Owed: the figures of the next build.
- [~] **A process that ended with the core's objects open hung or crashed (22 Dec, Theme Studio).** `os._exit(0)` with a
      hidden host open never ended; with a hosted window open it crashed (0xC0000005). Both are the module's static
      destructors: Windows ends every other thread first and then runs them inside the module's `DllMain` detach, where
      the host's close waited for its render thread and the window's device was destroyed in a driver without its
      threads. With the module's static destructors skipped, the same two processes end in 76 and 71 ms with code 0. The
      core's module state is now never destroyed (`native/core/README.md`), on Linux too, where `exit()` would run the
      destructors while those threads still work. No wait was added. Stack:
      `settings/theme_studio/20261222_exit_hang/stack_of_the_last_thread.txt`. Tests:
      `tests/test_native_core_process_gpu.py`, the source guard in `tests/test_native_core_host.py`. Owed: the same
      tests on the next build.
- [x] **A profile's default preset was named by its slot (found and closed 22 Dec).** Every mode's default names its
      preset now, so presets can be added or moved without touching the defaults ([Persisted Input
      Compatibility](../Architecture/Persisted_Input_Compatibility.md), "Visualizer preset references"). Waveform's is
      Night Drive, its first preset (operator, 22 Dec: new profiles start on Preset 1); it was Teal And Ember.
- [x] **The next Guided Setup rebuild would have drawn another Extruded Bubble preset than was chosen (found and closed
      22 Dec).** The recorded run said preset 9: Deep Red Ocean when it was recorded (12 Nov), Kelp Cathedral since 17
      Dec. The recorded runs name their preset now. The committed picture is still the chosen one, never redrawn since.
- [ ] **Three measuring tools outlived the Python renderers (22 Dec, the [doc
  sweep](../Audits/Docs_Sweep_2026-12-22.md#found-in-the-tools-and-the-code)).** `tools/overhead_baseline.py --compare`
  stops with `KeyError: 'gpu_median'` against a stored baseline and `--match` with a mode's name writes an empty one;
  `tools/preflip_pack.py` reads load figures nobody writes, so its control is always None; `tools/frame_trace_report.py`
  warns of missing background events on every trace. Owner: lead, with the core's own count of passes, draws,
  dispatches and uploads per frame, which replaces the lost call counts as the proof that an addition costs other modes
  nothing. The sweep also lists unused code and comments that describe the old path.
- [ ] **`tests/test_naming_reference.py` fails without the native module (22 Dec, doc sweep):** the process falls back
  to OpenGL, where Concrete Rain has no Studio. Owner: lead; the test should ask for the module and skip without it.
- [x] **Spectrum's bars pass three flashes a second in one preset (measured 22 Dec; left as it is).** On 1985_loud1, 15
  to 35 s, preset 5's worst second has 3.5 pairs of swings over a quarter of a 10 degree field, presets 4 and 8 have 3.0
  (`tools/visualizer_replay/light_flicker.py`, WCAG 2.3.1's ceiling is three). The bars keep one brightness and rise
  together: movement of a shape, which the operator exempts from the limit on light (22 Dec), not a lamp. No work owed.
