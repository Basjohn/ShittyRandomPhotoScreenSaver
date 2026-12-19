# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: one unreproduced 18 Dec stall pair kept as a watch, the reactivity stores blind
to the Vulkan-only controls, lab and tooling follow-ups (a worktree's Studio tests among them), Studio replay stalls for
three modes that should take the frame budget, and several lead reviews of the expanded Visualizer card.

## Index

- [3. Side defects](#3-side-defects)
  - [Active or paused](#active-or-paused)
  - [Side defects (Studio stall / clip selection)](#side-defects-studio-stall--clip-selection)
  - [Expanded Visualizer: the lead's looks and one test](#expanded-visualizer-the-leads-looks-and-one-test)

## 3. Side defects

- [~] **A profile load dropped stored values the rename bridges exist to keep (found 19 Dec, settings proposal 5).**
      `SettingsManager` merged the Visualizer defaults before the rename bridges ran (they ran in the normaliser
      afterwards), so a stored `sphere_material`, the old Sphere response controls, the shared bar colours and, on a
      profile at schema 13 or later, `extruded_bubble_ray_flicker` met a defaulted current key and were discarded: an
      old profile's Chrome Sphere loaded Neutral and its Flicker 0.72 loaded 0.3 (the pre-change checkout, by
      `control_old_vs_new.py`, evidence `settings/migrations_at_load`). Fixed on the proposal 5 branch: every migration
      runs before the merge (`_migrate_visualizer_inputs_before_defaults`); awaiting the lead's audit.
- [~] **Startup migration failures were logged at debug only (found 19 Dec, settings proposal 5).**
      `SettingsManager.__init__` wrapped `_run_persisted_visualizer_schema_migrations`, the alias migration, the widget
      capability migration, its dependency repair and `validate_and_repair` in `except Exception: logger.debug(...)`,
      so a failed migration of user data left no trace in a normal log (a refused malformed Custom cache too). Fixed on
      the proposal 5 branch: they log with `logger.exception`, as the visualizer load migration does; startup still
      continues. Awaiting the lead's audit.
- [ ] **Five spec tests are red on main since the settings epoch landed (found 19 Dec, settings proposal 5).**
      `tests/test_visualizer_mode_settings_spec.py::test_devcurve_production_applier_writes_each_logical_control_once`,
      `tests/test_bubble_spec_runtime.py::test_each_bubble_control_is_applied_once_per_actual_consumer`,
      `tests/test_sphere_settings_spec.py::test_sphere_each_control_installs_once_and_freezes_only_on_logical_configuration`
      and the three cases of
      `tests/test_spectrum_settings_spec.py::test_spectrum_declared_input_migrations_apply_each_private_alias_once` fail
      at 785d89be9 (run on a clean archive of it): the owner also receives `_spec_settings_epoch` twice
      (`bump_settings_epoch` before and after every spec write, `widgets/spotify_visualizer/config_applier.py`), and the
      test counts every attribute write. Next: the test counts control writes apart from the epoch and asserts the epoch
      moved by two (the epoch's owner decides).
- [~] **The preset repair tool kept retired card-growth keys a preset authored (found 19 Dec, settings proposal 5).**
      `tools/visualizer_preset_repair.py` rewrote a preset with `spectrum_growth` kept, and
      `tests/test_visualizer_presets.py` (`test_repair_tool_keeps_authored_values...`,
      `test_repair_file_preserves_authored_metadata...`) pinned that with a retired key as its example of an authored
      value. The loader drops the key (`RETIRED_CARD_GROWTH_KEYS`), so the file carried dead data. Fixed on the
      proposal 5 branch: the tool drops what the loader drops, the tests take a current key as the authored example and
      assert the growth keys go; awaiting the lead's audit.

- [ ] **The identity run on Vulkan dies at process exit (found 19 Dec, recording the Kelp Habitat take).**
      `native_record_identity.py` prints COMPLETE, then the process ends in a native access violation (bash exit 139, no
      faulthandler output: after Python's finalisation or in native teardown), any mode (Spectrum, Extruded Bubble);
      `--backend opengl` exits 0. Not the upscalers: with `srpss_ngx.dll` moved aside it still crashes, and the facts
      tool (the core's instance and hidden host, closed in order) exits 0. The captures complete before it, so no result
      is lost, but a crash at exit is a defect. Next: the teardown order after `start_identity_backend` (the backend
      owner, device, hidden host and instance at exit), fixed at the owner, and the child tests assert return code 0.
- [ ] **Watch, no work owed: one transient Vulkan frame in Extruded Bubble's P repeat (19 Dec, the re-baseline).** The
      capture's repeat (a fresh player process) drew input 149 differently once (`f91c9865…` against the first pass's
      `9fbadbcb…`; `20261219_capture_extruded_bubble`), so that capture was refused. Not reproduced: the same capture on
      the same module passed all 5455 frames, and six sequential and eight four-wide concurrent fresh players over
      inputs 0-199 agreed on every frame; the `kelp_layout` entries sample no item texture and dispatch once, so neither
      R-302 nor trigger tracking fits. If it recurs: keep that run's deliveries and `failing_frames`, rerun only the
      repeat on them before changing anything.
- [ ] **Watch, no work owed: two GUI stalls the trace could not attribute (the operator's run, 18 Dec 17:28:22-24,
      D1).** 260 and 298 ms inside `app.exec()`, while a GitHub build was downloading and import-checking native
      modules. Not reproduced twice with that trigger (19 Dec, visible D1 with a native build re-download and import
      check mid-run: quiet, `20261219_visible_d1_recover`, and under `--game60` with Extruded Bubble display-wide,
      `20261219_visible_d1_eb_game60`: no frame gap over 43 ms). If it recurs, that run's frame trace and stall stacks
      name it; the Extruded Bubble load box in Performance owns the 45-64 ms stalls.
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
- [ ] **A worktree cut from an older commit cannot run the Studio tests (found 19 Dec, settings proposal 8).** The
      source checkout loads the native core from `release/native_module`, which a worktree lacks, and the main
      checkout's copy speaks the ABI of main's commit (67 against the branch's 66), so every Studio-opening test fails
      with `NativeCoreUnavailable`: `tests/test_studio_preset_row_and_save_to_preset.py` and
      `tests/test_studio_view_commit_route.py` were not run on the settings branch (the lead ran them on the merge:
      passed). Fix: a worktree helper that fetches the GitHub build of its own commit's native module (never a local
      build).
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