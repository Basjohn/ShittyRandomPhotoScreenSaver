# Verify material density, borders and corners

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for material density, borders and corners. It covers a mode switch with no known cause (waiting
for logs), the Studio legibility follow-up, the material-aware widget border (1.7b, built with its controls; its visual
and cost proof is owed), and the unsolved clipping of Settings' native Accent material at rounded corners, where no
candidate code ships.

## Index

- [1A. Fullscreen, Rotate, material and corner items (1.0 to
  1.9)](#1a-fullscreen-rotate-material-and-corner-items-10-to-19)
  - [1.1 Mode switch with no direct cause (Awaiting Logs)](#11-mode-switch-with-no-direct-cause-awaiting-logs)
  - [1.7a Studio legibility follow-up](#17a-studio-legibility-follow-up)
  - [1.7 Material density (separate reversible slice)](#17-material-density-separate-reversible-slice)
  - [1.7b Material-aware widget border (near-term, independent material slice; 10
    Nov)](#17b-material-aware-widget-border-near-term-independent-material-slice-10-nov)
  - [1.9 Settings native corner clipping (next step is 1B.9: the operator's +2 px
    border…](#19-settings-native-corner-clipping-next-step-is-1b9-the-operators-2-px-border-allowance)

## 1A. Fullscreen, Rotate, material and corner items (1.0 to 1.9)

### 1.1 Mode switch with no direct cause (Awaiting Logs)

- [ ] No direct mode-switch cause in the supplied archive. On recurrence, correlate the reported time, prior/result
  mode, selected preset and runtime generation with the existing mode-transition owner and frame trace.
- [ ] Distinguish explicit selection, enabled-mode normalization and Settings restoration first.

### 1.7a Studio legibility follow-up

- [ ] Resolve the intended density once (the panel guard raises broad light surfaces nearly opaque to carry
  accent/focus marks).
- [ ] Minimally correct runtime semantic ink against its actual composed locations; retain authored/scene colours.
- [ ] Prove controls/traces on final off-screen wallpaper renders.

### 1.7 Material density (separate reversible slice)

**Context**

- Contracts and evidence: `Docs/Architecture/Card_Surface_Materials.md`,
  `Docs/Architecture/Settings_Theme_Architecture.md`, `Docs/Reference/Visualizer_Studio.md`.
- Final native checks use both operator wallpapers under `C:\Users\Basjohn\Documents\[4] WALLPAPERS\PERSONALSET`; Studio
  renders have no DWM proof.

- [ ] The remaining unsampled control/delegate inks.

### 1.7b Material-aware widget border (near-term, independent material slice; 10 Nov)

**Context**

- Built (checked in the code 16 Dec): the shared `OverlayCard`/`MaterialSurface` path carries one separate material
  ring, a global Border Surface choice (Normal / Theme / Acrylic / Glass / Frosted / Mica / Smoked) and an independent
  Border Opacity slider (neutral 0), both in Widgets -> General -> Style Overrides, the shader packs current and the
  Visualizer card included. Contract: `Docs/Architecture/Card_Surface_Materials.md` §3.2.1. The boxes below are the
  proof still owed, not missing controls.

- [ ] **No fixed minimum border width (operator, 19 Nov):** built, every positive width draws the ring
  (`tests/test_widget_border_material_and_media_separators.py`). Left: hidden captures at 1, 2 and 5 px at 100 and 150
  %.
- [ ] **Compatibility proof:** Normal, Flat and zero-width borders keep today's Rectangle border pixel-identically;
  older themes and settings through neutral defaults; Theme inheritance, explicit override, hot switch, missing
  backdrop, opacity reset and no scene-graph churn after repeated Settings edits.
- [ ] **Visual proof:** ring/face order and corner coverage at 1, 2 and 5 px at DPR 100 and 150 %, each material once,
  one light and one dark theme, a bright and a dark wallpaper (3x edge zooms); the border never inherits the card's
  legibility guard and no flat outline overpaints an active material border.
- [ ] **Measure the incremental overhead (operator, 19 Nov), not accepted card-material cost:** ring off against on, a
  single and a crowded widget set, over static wallpaper and during a transition, Vulkan and OpenGL: per-pass GPU
  median/p90, frame p90/p99, CPU, scene-graph nodes, GPU-memory delta. Reject or optimise only a measured regression;
  never reopen the accepted card materials.
- [ ] **The framed and expanded Visualizer frame** draws its border through the border-only pass (built). Left, its
  measurement: 4K/90 Hz cost, 1-2 px strokes, Native/Vulkan/OpenGL parity; no shader instantiated for Normal, zero width
  or a missing backdrop; if unacceptable, optimise or defer only this path.

### 1.9 Settings native corner clipping (next step is 1B.9: the operator's +2 px border allowance)

**Context**

- Reproducer: `tools/settings_native_corners.py`; evidence and the rejected candidates (Qt and post-Accent regions, an
  inset native-child blur): `Docs/Architecture/Settings_Theme_Architecture.md`.
- No candidate code ships.
- **The operator still sees it in Borderless Settings (22 Dec: "we STILL don't have accurately curved corners").** The
  AccentPolicy blur fills the whole rectangle of the layered window and nothing we paint can clip it. A bordered window
  mostly hides that under its ring. Borderless takes the ring away and doubles the radius (`BORDERLESS_RADIUS_SCALE`),
  so about four times the area of square blur lies outside the curve. Read from the code, not captured yet. More
  painting, caps, thicker borders and regions are all measured and rejected: only a window whose material Windows
  itself clips can close it.

- [ ] Capture Borderless Settings first (`tools/settings_native_corners.py`, both wallpapers, light and dark): the four
  corners at 3x as the reference every candidate is judged beside.
- [ ] Find a composition treatment that actually clips Accent material at the rounded silhouette. Two to build as small
  test windows and compare before the dialog is touched: (a) a non-layered window with Windows 11's own backdrop
  (`DWMWA_SYSTEMBACKDROP_TYPE`) and corner preference, whose radius Windows fixes; (b) a composition backdrop visual
  with a rounded clip, which may take our own radius. Prefer (b) if it holds, for the theme's own curvature (M4).
  Needed: a viable rounded composition host, with input, resize/DPI, activation and lifetime proof (material
  transparency alone cannot close it).
  - [ ] First candidate, if the operator still sees escape (from 1B.9): the Windows 11 DWM corner preference on a
    non-layered variant (Microsoft's guidance excludes layered windows and windows with a region from system
    rounding; cost check: shadow ownership, translucency, the layered-window repaint path of section 9's freeze
    fix), then a composition-host clip. Whichever clips needs input, resize, snap and maximise, DPI change,
    activation and Studio-over-Settings modality proven on the real `SettingsDialog` and Studio window.
- [ ] Keep it a separate reversible fix.
- [ ] Repeat the four-case corner/border/shadow gate before claiming improvement.
