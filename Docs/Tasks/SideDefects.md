# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse and the onboarding media mismatch. The watches with
no work owed (a Studio tooltip failure, a rehearsal probe failure, an Extruded Bubble P repeat frame, an 18 Dec stall
pair) are in the [Watchlist](Watchlist.md).

## Index

- [ ] **Captures from source rewrite an 84 MB pipeline cache on C: every time** (21 Dec, measured: the capture process
      itself wrote 84.6 MB for one still). Every tool run through `python.exe` shares
      `%LOCALAPPDATA%/Python/cache/qtpipelinecache-*` (`qqpc_vulkan` 53 MB, `srpss_core_vulkan` 31 MB), which keeps the
      pipelines of every shader version ever tried. The saver's own core file is 3.7 MB. Give the tools a cache of their
      own in owner scratch (the loader's harness `directory`), start it afresh when the shaders change, and write a
      cache only when a pipeline was added.
- [ ] **Waveform's floor has a faint upright seam at the middle of the frame** (21 Dec, blind audit of the older presets
      at 1600x900: a step of 1.4 to 2 grey levels at x=800, y 580 to 780; much weaker in the presets as they are,
      clearer with cloth and the key light). Find its source before any older preset takes the cloth.
- [3. Side defects](#3-side-defects)

## 3. Side defects

- [ ] Before reusing `tools/labs/waveform_ribbon_recorded_input.py`, compare it with current production inputs; the
  historical lab mismatch has no demonstrated product effect and admits no reactivity work. Investigated 18 Dec: a check
  owed at reuse, not a live defect (no product path reads the lab); it stays until someone reuses the lab.
- [ ] **Onboarding media disagree with their generator (20 Dec, box 4 batch 4).** The committed source PNGs are smaller
      than what the generator makes (weather 828x515 against 1324x624; the old GL generator made 1324x624 too), and
      `borderless_on` differs at 0.06 % of its edge pixels between the GL and native hosts. The shipped `manifest.json`
      generation labels name the old host. Owner: the next onboarding media regeneration, proposed to the operator
      first.
