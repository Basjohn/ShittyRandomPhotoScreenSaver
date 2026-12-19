# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: GUI stalls left from the operator's 18-19 Dec run, the reactivity stores blind
to the Vulkan-only controls, lab and tooling follow-ups, Studio replay stalls for three modes that should take the frame
budget, and several lead reviews of the expanded Visualizer card.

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
- [ ] **Two GUI stalls the trace cannot attribute (the operator's run, 18 Dec 17:28:22-24, D1).** 260 and 298 ms, the
  GUI thread inside `app.exec()` (native) with the silence between the native draw and its swap, so a present held
  outside Python; no slow callback, no usage sample, none of the lead's runs then (the GitHub build was downloading
  and import-checking native modules at 17:28:04-10). Next: `tools/gpu_present_trace.py` beside a D1 run with a build
  download and import check running, to see whether that reproduces it.
- [ ] **The reactivity stores never see a Vulkan-only control (found 19 Dec, timing the clear glass).**
      `native_record_identity.py` (L, and the deliveries P plays) never starts the Qt Quick backend, so
      `graphics_abilities._run_abilities` reports no Vulkan and `visualizer_drawable.drawn_settings` draws all seven
      `Needs(VULKAN)` controls at their off values: Extruded Bubble's Kelp Habitat, Atmosphere, Murk and the others, and
      Neon Lake's. Every stored L and P run of those modes holds them off; Extruded Bubble's variant-b sentinel asks for
      Atmosphere 0.71 and is drawn and stored at 0. The fix starts the backend owner in the identity run
      (`bootstrap.start_quick_backend` with the run's module, as `native_stream_cost.py` now does), but it moves every
      stored run that sets one of them (variant b at least), so it lands with the re-baseline (Small_Changes box 4.5),
      and the pairwise branch sets then include those controls.
- [ ] **The OpenGL parity process built Extruded Bubble's Vulkan-only kelp compute pass (found 19 Dec, one
  `owner_render_parity --native --native-only --modes spectrum` run, hidden).** The hidden host's frame driver ended
  with "surface: compute entry 'kelp_shade_sweep': its pipeline could not be created", on OpenGL. Kelp Habitat
  `Needs(VULKAN)`, so it should be drawn off there. Next: find which input asked for it (the run's non-default
  variants switch every Toggle on) and whether the OpenGL run's abilities withheld it.
- [ ] **`expanded_display_styles_evidence` reads before the fades end (found 19 Dec, the settings batch).** It reads
  after a fixed 150 frames, but the preset toast's reveal and the first style's Extruded Bubble fade-in run on the wall
  clock, so how far they had got depends on how fast the frames drew. On Vulkan the toast read dimmer and the first
  style's Extruded Bubble darker than on OpenGL. The expanded looks' probe saw the same (`preset_label_probe.json`:
  the Preset slot at presence 0.20 over Spectrum, 0.94 over Extruded Bubble, both 1.0 once settled). Next: settle each
  style (the overlay slots' opacity and the native item's fade) before the read, and set the photo through
  `HiddenDisplayHost.set_photo`, which waits for its fade.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **`expanded_visualizer_evidence.render_views` cannot draw Extruded Bubble natively (found 19 Dec, Vulkan tool
  migration Phase 1; the same on the old GL host).** Its offline controller has no `LatestStateMailbox`, so the first
  stream logs "has no geometry arena: its drift families are not named", a second pass or call finds the arena "owned by
  another in-process stream", and the route then fails about 150 times a call ("drift serial went backwards within an
  activation"; the native item fades out). The tool's `renders()` stills of Extruded Bubble after its first display are
  near black (lit 0.005-0.014 at 1280 x 720 at 150 %, both hosts). Cause found 19 Dec: with no engine worker nothing
  opens the drift arena, so the route names no drift family. `owner_render_parity.in_process_drift_arena()` is the
  harness's stand-in for it, and the Extruded Bubble preset looks rendered cleanly inside it. Next: run `render_views`
  inside it (one arena per call) and add a check that an EB still is lit.

#### Active or paused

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
  `tools/expanded_visualizer_evidence.py`'s hidden host, which is now on the Vulkan hidden host (Phase 1 of
  [Vulkan_Tool_Migration](../Guides/Vulkan_Tool_Migration.md)). The frames for the three looks are rendered, not judged:
  3x sheets and full frames over the operator's three wallpapers are in
  `.artifacts/evidence/architecture/vulkan_tool_migration/20261219_phase1/looks/`. (The glyph test's port landed in
  4258354f6, on a never-shown render-control window.)