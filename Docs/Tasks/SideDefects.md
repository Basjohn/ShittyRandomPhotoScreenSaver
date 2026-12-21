# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch, and three small
findings of the 21 Dec soak (exit cleanup, the first Widgets tab open, the render method in the logs). The watches with
no work owed (a Studio tooltip failure, a rehearsal probe failure, an Extruded Bubble P repeat frame, an 18 Dec stall
pair) are in the [Watchlist](Watchlist.md).

## Index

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
- [ ] **A source run lingers after exit while it deletes `__pycache__` (soak, 21 Dec).** `cleanup_pycache` (`main.py`)
  walks the whole checkout: 38 s on 21 Dec (07:22:55 to 07:23:33), 20 s on 20 Dec, 2 s on 19 Dec. Warm, the same walk
  takes 1.4 s, 1.25 s of it in `.artifacts` (11,486 of 15,701 folders, no bytecode in them). It also empties `.venv`'s
  bytecode, so the next launch compiles its imports again. Builds are unaffected (script mode only). Next: walk only
  the source packages, or drop the cleanup.
- [ ] **The first Widgets tab open in a Settings session holds the GUI 0.8 s when it opens on News (soak, 21 Dec
  07:20:52).** `Tab 'widgets' built in 795.5 ms`: `_setup_ui_sections` 762.5 ms, of which the feeds section 313.2 and
  defaults 43.7, the rest untimed. The tab fade drew 3 frames, and Qt logged 154 "Failed to create a precise timer"
  lines in the same moment (152 of them 20 ms timers; the earlier runs in the evidence chest have none). One sample.
  Next: time the untimed 400 ms and name the timers' owner before changing anything.
- [ ] **No log line says which render method drew (soak, 21 Dec).** Extruded Bubble's load could be judged as DLSS only
  from the settings file, never from the run's logs. Next: log the resolved method once per activation.
