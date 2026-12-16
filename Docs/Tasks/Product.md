# Resolve reported defects and expanded display gaps

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for operator-reported defects and expanded display gaps. It holds item 1 defects (a Waveform
floor fix awaiting an OpenGL fullscreen check, Foundry UX findings, lean guard output, the Dashboard halo and Studio
stall checks), the Expanded Visualizer M2 onward items, and card and theme legibility follow-ups from item 5.

## Index

- [Item 1. Operator-reported defects first](#item-1-operator-reported-defects-first)
- [Item 3. Expanded Visualizer M2 onward (plan 01; operator's M1 amendment: a mode
  switch…](#item-3-expanded-visualizer-m2-onward-plan-01-operators-m1-amendment-a-mode-switch-never-re-expands)
- [Item 5. Card/theme legibility beyond item 1.7 (details at section
  4)](#item-5-cardtheme-legibility-beyond-item-17-details-at-section-4)

### Item 1. Operator-reported defects first

- [~] Defect (operator, 8 Dec, a dual-display run): "The floor of waveform has degraded in fidelity tremendously when
  fullscreen." The run was on OpenGL. Fixed: the floor's pre-pass bound the reflection mipped as `uReflection` and
  unmipped as `uSpecular`, and OpenGL keeps one sampler state per texture; the placeholder takes the reflection's state
  and a pass declaration refuses one texture under two states (`rendering/native/mode.py`; Native_Port_Playbook N4.a).
  Hidden 4K replay (`.artifacts/evidence/visualizers/waveform_ribbon/gl_floor/`): OpenGL against Vulkan 6 of 6 frames.
  Left: an OpenGL Fullscreen still on D1 (`visualizer_live_check.py --setting 'display.render_backend_mode="opengl"'`).
- [ ] Foundry UX (operator, 14 Nov): `Docs/Future_Work/Foundry_UX_Audit_2026-11-14.md`; open from it its remaining high
  and medium findings, then the Build Foundry's port from Tkinter to PySide6.
- [ ] Lean guard output (unit tests only so far). Lead: confirm on the first real run of each: `native_stream_player.py`
  leaves only `work/index_<api>.json`, the report and `failing_frames/` in the evidence (no `frames_*.bin`),
  `owner_render_parity.py --native-only` completes with `_LastFrame`, and `extruded_bubble_music_response.py`
  publishes through `evidence_media`. The judged `--native` run still spills the whole
  take to owner scratch until it exits (transient).
- [ ] Bubble's fast-proof baseline and record check (found by the C guard, 22 Nov):
  - [ ] The accepted `native_render_parity.json` used by `--against` predates the card quad (ABI 31/32), so no frame
    keeps its verdict and every guard judges all frames; take a fresh accepted Bubble baseline on main, with input 22's
    tracked exception, and point the guide's Bubble guard command at it.
- [ ] Defect (operator): in the Dashboard profile, clicking a link kills the cursor halo completely. Root-cause and fix
  at the halo's owner, with a test.
- [ ] Studio stall, clip selection and sidecar log (contract: `Docs/Reference/Visualizer_Studio.md`), proved in a
  hidden Studio test (the control-hints pattern, a never-shown window):
  - [ ] Edit Reaction Mode while Waveform plays (the Studio keeps responding; the sidecar log shows the replay).
  - [ ] Pick Human once (the clip selection lands once, with its sidecar log line).

### Item 3. Expanded Visualizer M2 onward (plan 01; operator's M1 amendment: a mode switch never re-expands)

Context

- Contract and phase ladder: `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` (§0.6
  capable modes, cycling and inset; §G overlays; M3c Fullscreen Edit).
- Next: M2b, then M3 and M3b/M3c follow-ups.

Checklist

- [ ] M2b, Spectrum's width-scaled bar count (operator, 8 Nov: "20% more if fullscreen and horizontal"): the display
  rule is built (`widgets/spotify_visualizer/spectrum_display_bar_count.py`, round(1.2 x) bars, cap 64, resampled by the
  renderer); the width-ratio DSP recompute of plan 01 M2b stays open and needs the hidden activation transaction (an
  engine bar-count change bumps its generation). Spectrum's own edge fade is part of it.
- [ ] Bright-area text switch (operator's long-term item, plan 01 §G): overlay text white with a soft shadow should turn
      black where the Visualizer behind it is bright, with no per-frame read-back (a `ShaderEffect` on the text sampling
      the already-rendered frame, or a tiny luminance probe only while an overlay shows). Not built.
- [ ] M4 (plan 01 `02_E0_Covered_Display_Admission.md`): the GPU/render-thread measurement with photo changes on the
  other display.
- [ ] M4: the two-monitor look, as a D1 run (1B.14 harness, Expanded Visualizer on D1 with a hidden D0-side owner); what
  truly needs both displays visible is listed in that report, not assumed.

### Item 5. Card/theme legibility beyond item 1.7 (details at section 4)

- [ ] Rerun `tools/theme_legibility.py` against final composed surfaces.
- [ ] Fix light-theme widget shadows, then inspect actual faint text over the resulting cards (analytic panel contrast
  alone does not account for the shadow's effect); 4x crops, lead review. Extend the actual faint-run pixel checks to
  the light widget themes beyond the sampled Gmail/Media cards, and keep authoring-mirror failures separate from
  runtime material guards (contract: `Docs/Architecture/Card_Surface_Materials.md`).
