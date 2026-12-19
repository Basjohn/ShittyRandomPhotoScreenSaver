# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: tooling and lab follow-ups, a display that keeps the last 3D mode's content
after the Visualizer moves away, Waveform tick-cut findings, the Settings dialog heap per open and close, Studio replay
stalls for three modes that should take the frame budget, tests that still build real windows, and several lead reviews
of the expanded Visualizer card.

## Index

- [3. Side defects](#3-side-defects)
  - [Active or paused](#active-or-paused)
  - [Side defects (Studio stall / clip selection)](#side-defects-studio-stall--clip-selection)
  - [Expanded Visualizer: the lead's looks and one test](#expanded-visualizer-the-leads-looks-and-one-test)

## 3. Side defects

- [ ] **Two expanded-overlay findings (found fixing Now Playing's border over a frameless mode, 19 Dec; not fixed).**
      (1) Under Hide Borders the overlay card decides it is borderless from the frame's border colour, not the widget
      theme's (`rendering/quick/scene_controller.py` ~2839): the two are the same colour today, so nothing shows.
      (2) `resize_visualizer_presentation` does not carry `display_style`, so a resized non-Default expanded record
      would fall back to Default; check whether anything resizes an expanded record before fixing.
- [ ] **GUI stalls in the operator's run of 18-19 Dec (23:41-00:34, Dashboard, D1) that are not preset or mode clicks
  (Ctrl+\'s 75-133 ms grab is the release-capture key, not a defect: operator, 19 Dec).** One stack is sampled ~40 ms
  into each stall, so the leaf is where the GUI had got to, not proof of a slow call: measure each before cutting. An
  Arrange save's scene retire (`custom_layout_owner.save -> _finish -> custom_layout_scene.retire`, 148 ms) (the 159 ms
  `feed_runtime._default_schedule -> single_shot` sample is the same retire: a Feeds widget closed in the gesture, its
  lease's deactivate rescheduling the family's shared deadline) and, entering Arrange (a double-click, not the save),
  the session bind (`custom_layout_overlay.bind_session`, 54-66 ms: setting `sessionModel` on the overlay builds its QML
  handles at once; asynchronous delegate creation would spread it); Feeds committing rows (`feeds.py replace_rows`, 77
  ms); a Visualizer model build's heightfield during a GC heap census (`normalize_heightfield`, 184 ms: the census is
  the opt-in `--life` diagnostic's, not the product's); about ten 45-83 ms stalls with no Python frame (Qt/native).
  Settings opening at 00:34:03 (2 s, paused by design; the dialog built in 393 ms) is not a defect. Map:
  `.artifacts/evidence/settings/preset_click_cost/20261219/stall_map.py logs/gui_stall_stacks.log`.
- [ ] **Three Linux-only tests fail at head on Debian (health check, 18 Dec; skipped on Windows, so no Windows run sees
      them).** `test_linux_dashboard_build_contract.py`:
      `test_linux_dashboard_only_appears_as_an_optional_github_remote_job` (asserts the Linux Dashboard job is not
      default-selected; it now is) and `test_one_payload_fans_out_to_the_deb_and_appimage_and_all_three_arrive_together`
      (IndexError at line 113: the gitpack list it indexes changed shape);
      `test_linux_native_vulkan_admission.py::test_linux_bootstrap_installs_graphics_error_receiver_before_native_attach`
      (its SimpleNamespace host lacks `.state`, which `bootstrap.host_quick_window` now reads at bootstrap.py:555).
      Each: decide whether the product or the test moved, then rewrite against the current owner with a mutation
      control.
  Investigated 18 Dec (no code yet). All three are the tests', not the product's. (1) The Linux Dashboard job is
  default-selected since 49b9fefc9 (operator, 8 Dec: both cores and the Linux Dashboard are defaults): assert that it
  is. (2) The fan-out test's own parsing: `split("\njobs:\n")` eats the newline before `  build:`, so
  `split("\n  build:\n")` never matches (it fails on Windows too when called): read the workflow as YAML and assert the
  job graph (build, deb needs build, deb-install needs deb, both in `debian:trixie`, the named steps). (3) aa9c8f8e8 (17
  Dec) reads `host.state()` in `_learn_device_abilities`: the stand-in host gains `state`. Root cause:
  `tests/conftest.py:93` skips every `test_linux_*.py` off Linux by name, so contract tests that need no Linux rot
  between health checks; move the platform-free ones out of the prefix so the Windows chunked suite runs them, keeping
  the prefix for Linux-runtime tests. Each rewrite with a mutation control.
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
- [ ] **Preset catalogue writers take no build lock (Auditor, 19 Dec, read only).** `reload_presets` and
      `replace_preset_from_saved_payload` (`core/settings/visualizer_presets.py`) change the catalogue without
      `_BUILD_LOCK`, so a Settings or Studio reload on the GUI thread can interleave with a worker's first build of the
      same mode (the next click's preparation, `DisplayManager._submit_quick_visualizer_next_steps`). Rare: it needs a
      reload during a once-per-mode build. Fix: take `_BUILD_LOCK` in both writers; test with two threads.
- [ ] **Two GUI stalls the trace cannot attribute (the operator's run, 18 Dec 17:28:22-24, D1).** 260 and 298 ms, the
  GUI thread inside `app.exec()` (native) with the silence between the native draw and its swap, so a present held
  outside Python; no slow callback, no usage sample, none of the lead's runs then (the GitHub build was downloading
  and import-checking native modules at 17:28:04-10). Next: `tools/gpu_present_trace.py` beside a D1 run with a build
  download and import check running, to see whether that reproduces it.
- [ ] **Waveform's validation round is not clean on Vulkan** (18 Dec, found beside Small_Changes box 2.2):
      `native/core/python/waveform_check.py --require-validation` reports 10 unexplained errors with the ABI 66 module
      before and after the stencil trial (`native_core/n5_4_waveform/20261218_stencil_validation*`): a WRITE_AFTER_WRITE
      hazard on the hidden host's own Qt Quick target (a render pass's UNDEFINED transition after the previous submit's
      store) and a layer registry lookup. Neither is the mode's content; attribute the hazard (Qt's or the host's) and
      excuse or fix it, so the round can gate native changes again.
  Investigated 18 Dec (no code yet). Steps: (1) the same round with the hidden host and no mode (an empty scene): if the
  WRITE_AFTER_WRITE stays, it is the host's or Qt's, not Waveform's; (2) the hazard is a render pass beginning from
  UNDEFINED on Qt Quick's target after the previous submit stored it: check whether the native core records into Qt's
  target outside QRhi's own barriers (the host's begin-pass); if so, the barrier goes there, else it is Qt's and is
  excused by its message id with that reason; (3) the layer registry lookup is the loader reading the extracted layers'
  manifest: excuse it by id as environmental, naming the path; (4) then `--require-validation` gates native changes
  again.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **A display the Visualizer moved away from keeps the last 3D mode's content** (Audit B, 16 Dec; found by reading,
  not measured). Its route only unbinds, so the hidden item holds targets, maps and meshes until it draws Spectrum or
  closes. The fix is `_renew_content` (`native_route.py`), but never at `sync(identity=None)`: the target takes the
  stored history from the source's item at its own first settings, so the source may let go only after that. Measure
  first with `d1_run`'s `rhi_memory`. Investigated 18 Dec (no code yet). Order: (1) measure the claim (d1_run's
  rhi_memory across a 3D mode's move to another display, then the source display drawing Spectrum); (2) only if it
  holds, `_renew_content` after the target's first settings, never at `sync(identity=None)`; (3) re-measure.
- [ ] **Vocal-band scorer into the music-response tool (8 Nov):** the PCM vocal-band (300-3400 Hz) series behind the
  mid-led routing evidence and guide §2C lives only in scratch (`lead_audit/vocal_band.py`); add it to
  `tools/visualizer_replay/waveform_music_response.py` as a lane so it survives scratch pruning. Investigated 18 Dec (no
  code yet). First check that `lead_audit/vocal_band.py` still exists in scratch (if pruned, rebuild it from guide 2C's
  definition), then add it as a lane with a fixed-input test.
- [ ] **Side findings of the Waveform second tick cut (7 Nov, not fixed there):**
  - [ ] `capture_visualizer_logical_frame` refreezes the common style (`freeze_render_fields(_common_style(widget))`,
    logical_frame_capture.py) on every tick of every mode, ~0.02-0.04 ms; the existing `FrozenFieldsMemo`
    (`render_state.py`, already used by the EB and Waveform frame runtimes) would remove it.
  - [ ] The logical-tick capture reads every Waveform control (~150 getattr) and compares the whole configuration
    dict every tick (~0.07 ms together); a settings-change token would make the no-change tick free.
  - [ ] The Studio's step-state copy refuses NumPy dtype objects ("uncopyable Float64DType"); a dtype-keyed cache in a
    logical owner fails every Waveform Studio (`tests/test_waveform_studio_evaluator.py`; key by `dtype.str`). Add a
    line to the Studio's step-state contract. Investigated 18 Dec: latent, not live
    (`tests/test_waveform_studio_evaluator.py` passes 20); the contract line is the guard.

#### Active or paused

- [ ] Repair the shared Achievement Pulse mock field IDs (`build_mock_steam_view_model`): it emits rarity/session, while
  the card accepts total/latest/playtime/previous/source/selected. Existing fixtures can test impossible rows.
  Investigated 18 Dec (no code yet). `widgets/steam_card_models.py:87`; six tests use it. Steps: take the card's
  accepted fields from its view-model owner, make the mock emit exactly those, drop rarity and session, run the six; a
  test asserting a rarity or session row tested an impossible row and is rewritten on a real field.
- [ ] **Settings dialog native heap per open and close (R-175; record `Docs/Historical_Bugs/R-175_*`):** the main cause
  is fixed (re-measured 7 Dec: the real dialog's round trip leaves +0.02 MB of native heap offscreen). Left: the
  Studio's about 1-2 MB a session (not re-measured), and `QuickSceneFactory`'s docstring (it is per display generation,
  and its unparented `QQmlComponent`s outlive their engine).

  Investigated 18 Dec (no code yet). Two parts: the `QuickSceneFactory` docstring is a text fix now; the Studio's 1-2 MB
  a session needs the R-175 harness re-run on a Studio session before any change.

#### Side defects (Studio stall / clip selection)

- [ ] Bubble, Sphere and Extruded Bubble replay a Studio edit made while paused in one GUI-thread evaluation (no frame
  budget): 6 s into Human it costs about 1.5 s (Bubble), 0.3 s (Sphere) or 0.2 s (Extruded Bubble), measured 7 Nov
  without load. Decided 7 Dec: give them the frame budget (`ExactReplay`) as Waveform has. The 2 s analysis lead-in
  replay under the 8 ms budget (about 0.7 s on Waveform, 1 s on DevCurve, "Updating...") stays as it is. Investigated 18
  Dec (no code yet). `ui/studio/exact_replay.py:94` (`ExactReplay`) is Waveform's; route the three modes' paused-edit
  replay through it from their Studio adapters, then re-measure the 6 s Human edit (1.5, 0.3, 0.2 s before).
- [ ] `tests/test_visualizer_control_hints.py::test_lazy_visualizer_root_retains_initial_hint_capability` still builds a
  `QuickDisplayWindow` (it is never shown), which the probe rule forbids. Move it to the render-control pattern.
  Investigated 18 Dec (no code yet). Still true (`QuickDisplayWindow` at lines 290-292); port it to the hidden
  QQuickRenderControl host as `tests/test_visualizer_glyph_row.py` does.

#### Expanded Visualizer: the lead's looks and one test

- [~] Lead review of a rendered expanded-card frame (hidden host, then D1 grab): the expanded card shows the theme's
  surface material (`visualizerCardSurfaceMaterial`).
- [~] Lead review on rendered stills (Glass over Extruded Bubble, then other modes): a Card on a material shows the
  blurred wallpaper, not the Visualizer, which the Visualizer hides everywhere else (surfaces over the Visualizer stay
  Normal: D7 point 7 was rejected, operator 29 Nov). Is it acceptable?
- [~] Lead review on rendered expanded-card frames: the right-hand corners sit further in than the left ones (they
  keep clear of the hover-revealed controls); revisit if the gap reads odd.
- [ ] `tests/test_visualizer_preset_glyphs.py` opens a real window (offscreen QPA hangs it), so its updated assertion
  (Edit's glyphs match the card's 26 px) could not be run. Port it to the hidden production host (QQuickRenderControl,
  as `tests/test_visualizer_glyph_row.py` does) and run it.

  Investigated 18 Dec (no code yet). This and the three looks above wait on the same thing:
  `tools/expanded_visualizer_evidence.py`'s hidden host is OpenGL only (the tools survey in Small_Changes box 4);
  migrate that host to the Vulkan hidden host first, then the glyph test's port and the three looks.