# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: one unreproduced 18 Dec stall pair kept as a watch, the reactivity stores blind
to the Vulkan-only controls, lab and tooling follow-ups, Studio replay stalls for three modes that should take the frame
budget, and several lead reviews of the expanded Visualizer card.

## Index

- [3. Side defects](#3-side-defects)
  - [Active or paused](#active-or-paused)
  - [Side defects (Studio stall / clip selection)](#side-defects-studio-stall--clip-selection)
  - [Expanded Visualizer: the lead's looks and one test](#expanded-visualizer-the-leads-looks-and-one-test)

## 3. Side defects

- [ ] **Watch, no work owed: two GUI stalls the trace could not attribute (the operator's run, 18 Dec 17:28:22-24,
      D1).** 260 and 298 ms inside `app.exec()`, while a GitHub build was downloading and import-checking native
      modules. Not reproduced twice with that trigger (19 Dec, visible D1 with a native build re-download and import
      check mid-run: quiet, `20261219_visible_d1_recover`, and under `--game60` with Extruded Bubble display-wide,
      `20261219_visible_d1_eb_game60`: no frame gap over 43 ms). If it recurs, that run's frame trace and stall stacks
      name it; the Extruded Bubble load box in Performance owns the 45-64 ms stalls.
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