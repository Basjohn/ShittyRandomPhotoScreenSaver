# Resolve reported defects and expanded display gaps

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for operator-reported defects and expanded display gaps. It holds item 1 defects (a Waveform
floor fix awaiting an OpenGL fullscreen check, and the Foundries' findings), the Expanded Visualizer M2 onward items,
and card and theme legibility follow-ups from item 5.

## Index

- [Item 1. Operator-reported defects first](#item-1-operator-reported-defects-first)
- [Item 3. Expanded Visualizer M2 onward (plan 01; operator's M1 amendment: a mode
  switch…](#item-3-expanded-visualizer-m2-onward-plan-01-operators-m1-amendment-a-mode-switch-never-re-expands)
- [Item 5. Card and theme legibility](#item-5-card-and-theme-legibility)

### Item 1. Operator-reported defects first

- [~] Defect (operator, 8 Dec, a dual-display run): "The floor of waveform has degraded in fidelity tremendously when
  fullscreen." The run was on OpenGL. Fixed: the floor's pre-pass bound the reflection mipped as `uReflection` and
  unmipped as `uSpecular`, and OpenGL keeps one sampler state per texture; the placeholder takes the reflection's state
  and a pass declaration refuses one texture under two states (`rendering/native/mode.py`; Native_Port_Playbook N4.a).
  Hidden 4K replay (`.artifacts/evidence/visualizers/waveform_ribbon/gl_floor/`): OpenGL against Vulkan 6 of 6 frames.
  Left: an OpenGL Fullscreen still on D1 (`visualizer_live_check.py --setting 'display.render_backend_mode="opengl"'`).
- [ ] Foundry UX (operator, 14 Nov; [the audit](../Future_Work/Foundry_UX_Audit_2026-11-14.md)). Seen in the code on 28
  Dec, its high findings are all still open; in this order:
  - [ ] Build Foundry (`tools/build_runner.py`): several jobs share one progress line (`_progress_detail`). Each row
    says its own step, the line sums up ("2 of 4 done, 1 building").
  - [ ] Build Foundry: no row says how long its job usually takes. The last good duration of each job is kept and shown.
  - [ ] Godzip Foundry (`tools/godzip_foundry.py`): a long operation shows only a bar without an end. A count, the
    elapsed time, and Cancel while it only reads.
  - [ ] The audit's medium findings, then the Build Foundry's port from Tkinter to PySide6.

### Item 3. Expanded Visualizer M2 onward (plan 01; operator's M1 amendment: a mode switch never re-expands)

Context

- Contract and phase ladder: `Docs/Future_Work/Expanded_Visualizer/01_Expanded_Visualizer_Implementation_Plan.md` (§0.6
  capable modes, cycling and inset; §G overlays; M3c Fullscreen Edit).
- M2b, M3, M3b and M3c are built; what is left is below. The plan itself holds no boxes.

Checklist

- [ ] Bright-area text switch (operator's long-term item, plan 01 §G): overlay text white with a soft shadow should turn
      black where the Visualizer behind it is bright, with no per-frame read-back (a `ShaderEffect` on the text sampling
      the already-rendered frame, or a tiny luminance probe only while an overlay shows). Not built.
- [ ] Plan 01 M4 ([admission](../Future_Work/Expanded_Visualizer/02_E0_Covered_Display_Admission.md)): the GPU and
      render thread are measured with photo changes on the other display; the covered display has no backlog or stalled
      batch across staggered transitions and a collapse rejoins safely; the look over two monitors is one hidden Display
      1 run with a hidden owner on the other side. No unmeasured claim of dormancy.
- [ ] Plan 01 M5: capable to capable and to incapable, a failed activation, the double-click cycle, context-menu mode
      and middle-click preset; a transfer across different DPI, size and refresh keeps one owner and retires exactly;
      cold launch expanded, repeated Settings open and close, a CUSTOM draft Save and Cancel, hotplug, restart and
      shutdown; event traces and flat resource counts, on the private hidden displays.
- [ ] Plan 01 M6: the focused tests, a live check of representative modes expanded at 4K against plan 01 0.7 (Waveform
      Ribbon is already over budget at the card), stored reactions unchanged.
- [ ] Plan 01 M2 to M3c looks (card inset, widget cover, overlays, Fullscreen Edit, display styles, the moves between
      displays): the lead looks at native-pixel stills and films from a hidden Display 1 run.

### Item 5. Card and theme legibility

- [ ] Rerun `tools/theme_legibility.py` against final composed surfaces.
- [ ] Fix light-theme widget shadows, then inspect actual faint text over the resulting cards (analytic panel contrast
  alone does not account for the shadow's effect); 4x crops, lead review. Extend the actual faint-run pixel checks to
  the light widget themes beyond the sampled Gmail/Media cards, and keep authoring-mirror failures separate from
  runtime material guards (contract: `Docs/Architecture/Card_Surface_Materials.md`).
