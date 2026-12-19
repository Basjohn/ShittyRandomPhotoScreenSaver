# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: one unreproduced 18 Dec stall pair kept as a watch, the reactivity stores blind
to the Vulkan-only controls, a first preset step's extra Custom-snapshot pass, a red lazy-catalogue test, lab and
tooling follow-ups, Studio replay stalls for three modes that should take the frame budget, and several lead reviews of
the expanded Visualizer card.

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
- [ ] **A mode's first preset step on a profile with no Custom snapshot for it pays one whole pass on the GUI thread
      (found 19 Dec, building the cost contracts).** The step seeds the snapshot from the stored section
      (`resolve_visualizer_runtime_preset` -> `build_normalized_custom_snapshot`, already normalised, on the worker when
      prepared). The completion (`SettingsManager._normalized_runtime_preset_state` ->
      `normalize_visualizer_custom_snapshot_cache`) normalises it again because the stored cache does not hold it yet:
      one pass and one model build at the click's write, once per mode per profile. Fix with proposal 3 (immutable
      stored values let the completion trust the step's own snapshot) or by carrying the step's canonical snapshot as
      the section's write pair carries its section. The contracts warm each mode first, so they do not count it.
- [ ] **Red, standing before 19 Dec: the first normalisation reads every mode's preset catalogue (found 19 Dec, proposal
      8).**
      `tests/test_visualizer_lazy_presets_and_stale_configure.py::test_the_first_configure_builds_only_the_configured_mode`
      fails on HEAD before the proposal 8 change too: the engine worker's first configure builds every mode. The
      canonicaliser's memo key (`visualizer_settings_snapshot._catalogue_or_none` -> `catalogue_state` ->
      `get_preset_names`) asks every mode's identities, which reads each unread mode (about 0.7 s for nine). The
      settings load in the GUI process does the same at startup, before any window, which is why no later GUI path reads
      a catalogue for the first time. One way to fix it: key the memo on the catalogue lists already loaded
      (`catalogue_token`) instead of reading the identities, then restore the test's bar (at most the configured mode).
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.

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
  `tools/expanded_visualizer_evidence.py`'s hidden host, which is OpenGL only: its move to the Vulkan hidden host is
  Phase 1 of [Vulkan_Tool_Migration](../Guides/Vulkan_Tool_Migration.md). (The glyph test's port landed in 4258354f6, on
  a never-shown render-control window.)