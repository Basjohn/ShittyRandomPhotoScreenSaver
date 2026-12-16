# Accept the Studios on rendered evidence

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for giving every visualizer a Studio that replaces its builder, with the Waveform Studio as the
framework bar. Remaining work is Waveform Studio acceptance and extracting Waveform-shaped assumptions, then lead
acceptance reviews of the Neon Lake, Extruded Spectrum, Spectrum, Spline Curve and Oscilloscope Studios and of Open
Studio and Save To. It also holds the seamless clip loop review and a direct Sun/Moon drag for Neon Lake.

## Index

- [9. Studio for every visualizer (replaces the builders)](#9-studio-for-every-visualizer-replaces-the-builders)
  - [Spline Curve Studio: awaiting the lead's acceptance
    review](#spline-curve-studio-awaiting-the-leads-acceptance-review)
  - [Oscilloscope Studio: awaiting the lead's acceptance
    review](#oscilloscope-studio-awaiting-the-leads-acceptance-review)
  - [Open Studio and Save To (Edit Preset's replacement)](#open-studio-and-save-to-edit-presets-replacement)
  - [Operator side requests (6 Nov, "important eventually"; queue after the running
    work)](#operator-side-requests-6-nov-important-eventually-queue-after-the-running-work)
  - [Neon Lake: drag the Sun/Moon in the Studio preview](#neon-lake-drag-the-sunmoon-in-the-studio-preview)

## 9. Studio for every visualizer (replaces the builders)

**Context**

- Operator (5 Nov): instead of a Bubble UX sweep, every visualizer (Sine retired 2026-11-05) gets a version of the
  reusable Studio (`ui/studio`, mode registry + adapters) that replaces its builder.
- The Waveform Studio is the first adapter and the framework bar; each mode contributes only an adapter (typed schema
  from the canonical registry, truthful evaluator on its production logical/render path, fixtures, scene objects,
  workspaces and instruments), never a copied shell.
- The former Bubble scalar-to-range idea is folded in: each adapter picks the right instrument per control under the
  design pack's control policy (a spec Range, a genuine quiet-to-loud pair, is one two-handle range row; no
  scalar, choice or colour becomes a range; 12 Dec), with unchanged serialized data unless a migration is justified.
- Accepted looks/behaviour (the stored references, presets, timings) must not change.

- [ ] Finish Waveform Studio acceptance first (remaining mock parity; real-window checks on hardware through the hidden
  [Studio harness](../Reference/Harness_Index.md#studio-harness-toolsstudio_harnesspy-plan-step-7)
  (`tools/studio_harness.py --hidden`, never a visible window): native Settings hide/restore, exit timing via
  `[STUDIO] retire` logs, D1's per-monitor DPI), then extract any remaining Waveform-shaped assumptions.
- [ ] Adapters in order of authoring pain (Extruded Bubble, Bubble, Spectrum/Rainbow Ghost, Extruded Spectrum and Neon
  Lake (`shockwave_grid`) built, Spline Curve (`devcurve`) and Oscilloscope built below):
  - [ ] Neon Lake awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/shockwave_grid/studio/20261107_studio/`, Presets 1 and 3): recorded engine
    answers like Spectrum, the shared framed camera, no wallpaper; its terrain is painted with the Studio's shared
    brush (evidence `.artifacts/evidence/studio/completion/20261106_completion/brush/`; the retired Settings editor's
    3/4 view Sun / Moon drag is now Position X / Y / Z only).
  - [ ] Extruded Spectrum awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/extruded_spectrum/studio/20261107_studio/`); its cast-shadow rows stay out of the
    Studio while they are unavailable (`EXTRUDED_CAST_SHADOW_AVAILABLE`).
  - [ ] Spectrum awaits the lead's acceptance review on its rendered Studio frames (evidence
    `.artifacts/evidence/visualizers/spectrum/studio/20261105_studio/`).
  - [~] Lead review of the rendered Settings pages (the real SettingsDialog, off-screen), one sentence per mode:
    every mode's Settings body is now the preset row and the Studio launcher (operator 6 Nov: migrate fully once
    parity+ is proven; `tests/test_visualizer_studio_parity.py`).

#### Spline Curve Studio: awaiting the lead's acceptance review

**Context**

- `ui/studio/devcurve_adapter.py`, registered; Spline Curve's preset row shows Open Studio and no Edit Preset.
- Evidence `.artifacts/evidence/visualizers/devcurve/studio/20261107_studio/` (two presets, on Rag Doll and on Human:
  every workspace with the live traces, plus the node rows).

- [~] Lead review on the rendered Studio frames: the per-layer Body / Accent / Swell traces as the way to read the
  reworked reactivity.
- [~] Lead review on the rendered Studio frames: the Layers workspace (one panel per layer).

- The Audio Analysis group stays (decided 7 Dec): it is re-analysed from PCM through the production DSP and every
  offered control moves Spline Curve's frame; AGC Strength and Output Lift read nothing and are hidden
  (`Docs/Reference/Visualizer_Reference.md` -> Audio Analysis controls per mode).

#### Oscilloscope Studio: awaiting the lead's acceptance review

**Context**

- `ui/studio/oscilloscope_adapter.py`, registered.
- Its earlier evidence is no longer on disk (checked 16 Dec): render two presets again, on Human and on Rag Doll, with
  every workspace and the live traces, before the review.
- Recorded engine answers with the capture history recorded by identity (binary sidecar;
  `Docs/Reference/Visualizer_Studio.md` section 3).

- [~] Lead review on the rendered Studio frames: Level / Afterglow / Ghosts / Flare / Drive / Tone as the way to
  read the beam.
- [~] Lead review on the rendered Studio frames: the three workspaces.

- The Audio Analysis group stays (decided 7 Dec): every offered control moves Flare and Drive, and Bar Count, Block Size
  and Input Gain also move Tone (the trace itself is the raw capture; `Docs/Reference/Visualizer_Reference.md` ->
  Audio Analysis controls per mode).

#### Open Studio and Save To (Edit Preset's replacement)

**Context**

- Contract: `Docs/Reference/Visualizer_Studio.md` section 4 (Open Studio and the confirmed Save To <Preset>).

- [~] Lead review on a render of the real SettingsDialog (off-screen): Open Studio's place in the preset row.
- [~] Lead review on a render of the real SettingsDialog with its popup patched: the Save To flow.

#### Operator side requests (6 Nov, "important eventually"; queue after the running work)

- [ ] **Studio clips are seamless loops, awaiting the lead's review of the wrap.** The Studio plays no
  sound: the clips are the capture stream the analysis reads, so the check is the music-reactive picture across the
  wrap. Contract `Docs/Reference/Visualizer_Studio.md` section 3 "Studio clips"; evidence
  `.artifacts/evidence/studio/clip_loop/20261106_clip_loop/`. Lead:
  - [~] Review a rendered loop WebP of each of the three clips across the wrap (end of the 13 s timeline): the
    preview should not jump, empty, or re-start its motion.
  - [ ] Rag Doll has no steady beat, so its seam is the least certain: judge it first.

#### Neon Lake: drag the Sun/Moon in the Studio preview

- [ ] The Sun/Moon is placed with Position X/Y/Z only (the retired Settings terrain section's 3/4 view had a
  drag). Give the Studio preview a direct drag for it: the same pick
  through the production camera as the terrain brush, one undoable commit on release.
