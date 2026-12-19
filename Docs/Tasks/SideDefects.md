# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: tooling and lab follow-ups, a display that keeps the last 3D mode's content
after the Visualizer moves away, Waveform tick-cut findings, the Settings dialog heap per open and close, Studio replay
stalls for three modes that should take the frame budget, and several lead reviews
of the expanded Visualizer card.

## Index

- [3. Side defects](#3-side-defects)
  - [Active or paused](#active-or-paused)
  - [Side defects (Studio stall / clip selection)](#side-defects-studio-stall--clip-selection)
  - [Expanded Visualizer: the lead's looks and one test](#expanded-visualizer-the-leads-looks-and-one-test)

## 3. Side defects

- [ ] **GUI stalls in the operator's run of 18-19 Dec (23:41-00:34, Dashboard, D1) that are not preset or mode clicks.**
  One stack is sampled ~40 ms into each stall, so the leaf is where the GUI had got to: measure each before cutting
  (map: `.artifacts/evidence/settings/preset_click_cost/20261219/stall_map.py logs/gui_stall_stacks.log`). Open: (1)
  about ten 45-83 ms stalls with no Python frame. Not reproduced hidden (19 Dec: `native_stall_hunt` 3 min cached and
  `native_stall_hunt_live` 4 min with `--updates`, D1, frame trace: no gap over 40 ms between startup and exit), so they
  live in the visible present path (DWM, the driver) or in other programs' load: next, a visible D1 run of a few minutes
  beside `tools/gpu_present_trace.py` at a quiet time (it takes the operator's TV). (2) An Arrange save that closed a
  Feeds widget, 148 ms, sampled at `custom_layout_scene.retire` line 90 (a plain dict clear, so a GC pass or the Feeds
  lease's deactivate rescheduling the family's deadline, the 159 ms `feed_runtime._default_schedule` sample): measure a
  save that closes a Feeds widget (`d1_run --step AT:rdblclick:X,Y`, then a click on `@customLayoutClose-<id>` and
  `key:RETURN`). The frozen profile places no Feeds widget in its Custom layout, and enabling one by `--setting` does
  not place it (19 Dec, `arrange_close_feeds*`: Arrange still held 6 items), so this needs a frozen profile copy with a
  Feeds widget placed. (3) Feeds committing new stories (`feeds.py replace_rows`, 77 ms, twice in 90 min): QML building
  the new delegates at `endInsertRows`; the artwork is already asynchronous. Settled, not defects: entering Arrange (a
  mode switch with no lasting latency, in Performance's click box); the heightfield during a GC heap census (the opt-in
  `--life` diagnostic's); Ctrl+\'s grab (the release-capture key, operator 19 Dec); Settings opening at 00:34:03 (paused
  by design).
- [ ] **Extruded Bubble: a hard-edged dark sliver on some bubbles' inner top rim (Kelp Cathedral, 18 Dec).** A short
      dark crescent cut off by a horizontal edge, seen at 3x on orbiting Kelp stills
      (`extruded_bubble/live_check/20261218_ebvrs_kelp_orbit/orbit_pairs_3x.png`, the 23 s pair) and on the VRS-off
      still (`20261218_ebvrs_kelp_stills_off`, top crop): not VRS. Suspect the reflection probe (a cube face seam or the
      probe backdrop's edge) or the reflected surface window; compare with
      `Docs/Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png` before touching anything (strict
      parity).
  Investigated 18 Dec (no code yet). At 6x (`20261218_ebvrs_kelp_orbit/rim_sliver_6x.png`) a dark band in the rim's
  reflected and refracted content ends at a hard straight line. Not the screen-edge fallback (`behindAt` fades over 60
  px) and not per-face blurring (`native/core/shaders/cube_prefilter.frag` filters by direction across faces). Lead: a
  probe face stored or read in the wrong row order on Vulkan (the prefilter keeps OpenGL's cube rows, read through
  `fragPixel`), a mismatched seam where a reflection crosses a face edge. Steps: (1) the same frozen Kelp frame through
  the EB Studio adapter on Vulkan and on OpenGL: clean on OpenGL means Vulkan's probe; (2) a probe debug view, the six
  faces as a cross at level 0 and the blurred levels, on both APIs, to name the flipped face; (3) fix at the owner (the
  probe capture's face rotation or the prefilter's row read), prove with `native_stream_player --against` the OpenGL
  frame and judge against `Kelp_Cathedral_DarkerGoal.png`.
- [ ] **Extruded Bubble Lit Glass: the rim's hot points all reshuffle each time a shell's cell count steps (18 Dec,
  Sonnet audit of 6a75c49bf; pre-existing).** `litGlassLight` places the rim points in `floor(count)` cells round the
  rim, and `count` follows the shell's radius in pixels, so as a shell breathes or moves in depth every rim point jumps
  at each integer step: every 1.43 px of radius before 6a75c49bf, every 3.3 px past 30 px after it (rarer, not gone).
  Fix: key the rim cells to something a breathing shell keeps (the shell's seed and world radius, or a count
  quantised with hysteresis), then judge a breathing large shell at 3x before and after.
- [ ] **Two GUI stalls the trace cannot attribute (the operator's run, 18 Dec 17:28:22-24, D1).** 260 and 298 ms, the
  GUI thread inside `app.exec()` (native) with the silence between the native draw and its swap, so a present held
  outside Python; no slow callback, no usage sample, none of the lead's runs then (the GitHub build was downloading
  and import-checking native modules at 17:28:04-10). Next: `tools/gpu_present_trace.py` beside a D1 run with a build
  download and import check running, to see whether that reproduces it.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.

#### Active or paused

- [ ] **The Studio's native heap per open and close (R-175 left item; record `Docs/Historical_Bugs/R-175_*`):** the
  Settings dialog's own round trip is fixed (re-measured 7 Dec: +0.02 MB of native heap offscreen). Measured 19 Dec on
  the Studio itself, in process and hidden (the `tools/waveform_studio_capture.py` route: a `StudioController` over a
  `HiddenStudioSurface` and the native hidden host, opened, settled on a live viewport, closed, 3 collections,
  `tools/win_memory_map.py` after each; `live_check_settings_session.py` refuses a Studio and `d1_run`'s Studio session
  is the lead's): not 1-2 MB, a linear climb of the default heap's large blocks (`heap_large`) with no plateau in 8
  cycles, on both modes tried. Waveform Ribbon: `heap_large` +3.77 MB a cycle (exactly), `heap` +2.1, `python_arena`
  +0.4, working set +7.1 (`private_other` swings by tens of MB with the driver and is no reading); Spectrum:
  `heap_large` +4.47, `heap` +0.95, `python_arena` +0.2, working set +6.1, `private_other` flat. A constant block per
  cycle across modes points at the Studio shell or the hidden host, not a mode. Open: attribute it (the same loop
  with the hidden host claim alone, then the controller without its surface; `tools/heap_block_census.py` names the
  module that keeps the blocks) and say whether the real window route (`d1_run --studio-session`, the lead's) leaves
  the same block before any change.
  `QuickSceneFactory`'s docstring is corrected (per display generation, its unparented `QQmlComponent`s outlive their
  engine).

#### Side defects (Studio stall / clip selection)

- [ ] Bubble, Sphere and Extruded Bubble replay a Studio edit made while paused in one GUI-thread evaluation (no frame
  budget): 6 s into Human it costs about 1.5 s (Bubble), 0.3 s (Sphere) or 0.2 s (Extruded Bubble), measured 7 Nov
  without load. Decided 7 Dec: give them the frame budget (`ExactReplay`) as Waveform has. The 2 s analysis lead-in
  replay under the 8 ms budget (about 0.7 s on Waveform, 1 s on DevCurve, "Updating...") stays as it is. Investigated 18
  Dec (no code yet). `ui/studio/exact_replay.py:94` (`ExactReplay`) is Waveform's; route the three modes' paused-edit
  replay through it from their Studio adapters, then re-measure the 6 s Human edit (1.5, 0.3, 0.2 s before).

#### Expanded Visualizer: the lead's looks and one test

- [~] Lead review of a rendered expanded-card frame (hidden host, then D1 grab): the expanded card shows the theme's
  surface material (`visualizerCardSurfaceMaterial`).
- [~] Lead review on rendered stills (Glass over Extruded Bubble, then other modes): a Card on a material shows the
  blurred wallpaper, not the Visualizer, which the Visualizer hides everywhere else (surfaces over the Visualizer stay
  Normal: D7 point 7 was rejected, operator 29 Nov). Is it acceptable?
- [~] Lead review on rendered expanded-card frames: the right-hand corners sit further in than the left ones (they keep
  clear of the hover-revealed controls); revisit if the gap reads odd. The three looks wait on
  `tools/expanded_visualizer_evidence.py`'s hidden host, which is OpenGL only: its move to the Vulkan hidden host is
  Phase 1 of [Vulkan_Tool_Migration](../Guides/Vulkan_Tool_Migration.md). (The glyph test's port landed in 4258354f6, on
  a never-shown render-control window.)