# Investigate tooling, Studio replay and layout defects

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist of side defects: a lab check owed at reuse, the onboarding media mismatch and the
build runner losing a Linux native run. The watches with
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
- [ ] **The build runner lost an accepted Linux native run (20 Dec, full build at 15:11).** GitHub built it green (run
      50629584248, created two seconds after its dispatch), but the runner's exact lookup (`gh run list --commit`,
      the exact title) listed it in none of its tries over the 87 s its request had of the batch's shared 120 s window;
      the last query had 0.42 s and timed out, and the job ended as "identity refused" with no module fetched. The
      runner's own `recover` command fetched it (15:41). Cause not proven: a commit-filtered list that lags the
      workflow's own list is the suspect (the Windows lookups, without `--commit`, saw theirs in 8 s). The runner now
      logs each Linux lookup's tries and time, so the next occurrence names it; then change the lookup with its tests
      (`test_native_linux_dispatch.py` holds the shared budget and the commit filter on purpose).
