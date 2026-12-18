# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: tooling and lab follow-ups, a display that keeps the last 3D mode's content
after the Visualizer moves away, Waveform tick-cut findings, the Settings dialog heap per open and close, Studio replay
stalls for three modes that should take the frame budget, tests that still build real windows, and several lead reviews
of the expanded Visualizer card. It also notes a test that fails in worktrees only because untracked originals exist
solely in the main checkout.

## Index

- [3. Side defects](#3-side-defects)
  - [Active or paused](#active-or-paused)
  - [Environmental test note](#environmental-test-note)
  - [Side defects (Studio stall / clip selection)](#side-defects-studio-stall--clip-selection)
  - [Expanded Visualizer: the lead's looks and one test](#expanded-visualizer-the-leads-looks-and-one-test)

## 3. Side defects

- [ ] **Three Linux-only tests fail at head on Debian (health check, 18 Dec; skipped on Windows, so no Windows run sees
      them).** `test_linux_dashboard_build_contract.py`:
      `test_linux_dashboard_only_appears_as_an_optional_github_remote_job` (asserts the Linux Dashboard job is not
      default-selected; it now is) and `test_one_payload_fans_out_to_the_deb_and_appimage_and_all_three_arrive_together`
      (IndexError at line 113: the gitpack list it indexes changed shape);
      `test_linux_native_vulkan_admission.py::test_linux_bootstrap_installs_graphics_error_receiver_before_native_attach`
      (its SimpleNamespace host lacks `.state`, which `bootstrap.host_quick_window` now reads at bootstrap.py:555).
      Each: decide whether the product or the test moved, then rewrite against the current owner with a mutation
      control.
- [ ] **Extruded Bubble: a hard-edged dark sliver on some bubbles' inner top rim (Kelp Cathedral, 18 Dec).** A short
      dark crescent cut off by a horizontal edge, seen at 3x on orbiting Kelp stills
      (`extruded_bubble/live_check/20261218_ebvrs_kelp_orbit/orbit_pairs_3x.png`, the 23 s pair) and on the VRS-off
      still (`20261218_ebvrs_kelp_stills_off`, top crop): not VRS. Suspect the reflection probe (a cube face seam or the
      probe backdrop's edge) or the reflected surface window; compare with
      `Docs/Reference/Extruded_Bubble/Targets/Originals/Kelp_Cathedral_DarkerGoal.png` before touching anything (strict
      parity).
- [ ] **Waveform's validation round is not clean on Vulkan** (18 Dec, found beside Small_Changes box 2.2):
      `native/core/python/waveform_check.py --require-validation` reports 10 unexplained errors with the ABI 66 module
      before and after the stencil trial (`native_core/n5_4_waveform/20261218_stencil_validation*`): a WRITE_AFTER_WRITE
      hazard on the hidden host's own Qt Quick target (a render pass's UNDEFINED transition after the previous submit's
      store) and a layer registry lookup. Neither is the mode's content; attribute the hazard (Qt's or the host's) and
      excuse or fix it, so the round can gate native changes again.
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs;
  the historical lab mismatch has no demonstrated product effect and admits no reactivity work.
- [ ] **A display the Visualizer moved away from keeps the last 3D mode's content** (Audit B, 16 Dec; found by reading,
  not measured). Its route only unbinds, so the hidden item holds targets, maps and meshes until it draws Spectrum or
  closes. The fix is `_renew_content` (`native_route.py`), but never at `sync(identity=None)`: the target takes the
  stored history from the source's item at its own first settings, so the source may let go only after that. Measure
  first with `d1_run`'s `rhi_memory`.
- [ ] **Vocal-band scorer into the music-response tool (8 Nov):** the PCM vocal-band (300-3400 Hz) series behind the
  mid-led routing evidence and guide §2C lives only in scratch (`lead_audit/vocal_band.py`); add it to
  `tools/visualizer_replay/waveform_music_response.py` as a lane so it survives scratch pruning.
- [ ] **Side findings of the Waveform second tick cut (7 Nov, not fixed there):**
  - [ ] `capture_visualizer_logical_frame` refreezes the common style (`freeze_render_fields(_common_style(widget))`,
    logical_frame_capture.py) on every tick of every mode, ~0.02-0.04 ms; the existing `FrozenFieldsMemo`
    (`render_state.py`, already used by the EB and Waveform frame runtimes) would remove it.
  - [ ] The logical-tick capture reads every Waveform control (~150 getattr) and compares the whole configuration
    dict every tick (~0.07 ms together); a settings-change token would make the no-change tick free.
  - [ ] The Studio's step-state copy refuses NumPy dtype objects ("uncopyable Float64DType"); a dtype-keyed cache in
    a logical owner fails every Waveform Studio (`tests/test_waveform_studio_evaluator.py`; key by `dtype.str`).
    Add a line to the Studio's step-state contract.

#### Active or paused

- [ ] Repair the shared Achievement Pulse mock field IDs (`build_mock_steam_view_model`): it emits rarity/session,
  while the card accepts total/latest/playtime/previous/source/selected. Existing fixtures can test impossible rows.
- [ ] **Settings dialog native heap per open and close (R-175; record `Docs/Historical_Bugs/R-175_*`):** the main cause
  is fixed (re-measured 7 Dec: the real dialog's round trip leaves +0.02 MB of native heap offscreen). Left: the
  Studio's about 1-2 MB a session (not re-measured), and `QuickSceneFactory`'s docstring (it is per display generation,
  and its unparented `QQmlComponent`s outlive their engine).

#### Environmental test note

- [ ] Gate note: `tests/test_release_media.py::test_source_change_during_capture_discards_media` fails in any agent
  worktree (and in a fresh one on main) because the operator's Usu scene originals (`assets/usu/scenes/UsuScene*.png`)
  are untracked and exist only in the main checkout; environmental, not a product defect.

#### Side defects (Studio stall / clip selection)

- [ ] Bubble, Sphere and Extruded Bubble replay a Studio edit made while paused in one GUI-thread evaluation (no frame
  budget): 6 s into Human it costs about 1.5 s (Bubble), 0.3 s (Sphere) or 0.2 s (Extruded Bubble), measured 7 Nov
  without load. Decided 7 Dec: give them the frame budget (`ExactReplay`) as Waveform has. The 2 s analysis lead-in
  replay under the 8 ms budget (about 0.7 s on Waveform, 1 s on DevCurve, "Updating...") stays as it is.
- [ ] `tests/test_visualizer_control_hints.py::test_lazy_visualizer_root_retains_initial_hint_capability` still
  builds a `QuickDisplayWindow` (it is never shown), which the probe rule forbids. Move it to the render-control
  pattern.
- [ ] `tests/test_studio_exit_every_mode.py` still calls `shiboken6.delete(...)`. The plain-orbit file's two calls
  left Qt Quick's pointer state dangling, and the next Quick window's mouse event in the same process crashed (the
  control-hints access violation). Check whether this call is safe.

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
