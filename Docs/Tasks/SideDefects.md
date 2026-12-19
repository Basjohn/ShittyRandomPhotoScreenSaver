# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: two watches with no work owed (an unreproduced Extruded Bubble P repeat
frame, an unreproduced 18 Dec stall pair) and a lab check owed at reuse.

## Index

- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] **The L gate refuses Oscilloscope and Bubble (found 19 Dec, settings proposal 3's reactivity gate).** Their
      stores (`tools/baselines/reactivity/oscilloscope_L.json.xz`, `bubble_L.json.xz`) refuse every scoped compare,
      the canonical take and the first admitted window alike: "missing or stale material provenance". So the settings
      rework's behaviour proof covers six of nine modes (Spectrum, DevCurve, Extruded Spectrum, Neon Lake, Extruded
      Bubble and Waveform Ribbon compared IDENTICAL on their first window; Sphere is unprotected by the operator's 1 Dec
      decision). Next: re-admit the two stores' material provenance at the next re-baseline slot (never a re-capture
      of values), then rerun proposal 3's two windows (evidence `settings/proposal3_l_gate`).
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
- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.