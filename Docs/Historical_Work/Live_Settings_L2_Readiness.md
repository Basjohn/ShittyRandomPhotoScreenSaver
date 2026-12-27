# HISTORICAL WORK: Live Settings, stages L2 to L7 (5 to 7 December 2026)

## Summary

Live Settings was built in stages: appearance edits show on the kept display generation while Settings is open, Revert
and Undo work from a journal, and closing Settings renews the widget and Visualizer layer behind a fade. The work is
finished. Its rules are in [Contracts](../Contracts.md), "Physical presentation", and in `Spec.md`. This page keeps the
decision taken and the way not taken, the measured resource figures and what stayed unattributed. The stage-by-stage
record, the inventory from before the build and the closed boxes are in git.

## Index

- [The decision on how Settings closes](#the-decision-on-how-settings-closes)
- [Ways rejected](#ways-rejected)
- [Resource measurements](#resource-measurements)
- [Operator run of 6 December](#operator-run-of-6-december)
- [Viewport clipping of 6 December](#viewport-clipping-of-6-december)
- [Where a follow-up would start](#where-a-follow-up-would-start)

## The decision on how Settings closes

Operator, 6 December: "the gentle partial rebuild after settings exit, which reinits everything but the compositor with
a gentle fade in. The no teardown policy of just edits even across the displays unless critical as a fallback remains."
"No warm resumes other than for the compositor." It is built (`DisplayManager.renew_live_presentation`,
`tests/test_settings_exit_renewal.py`); the lead's decision on owners and GC is in `Spec.md`, Lifecycle.

## Ways rejected

- **Batching changes while Settings is open and applying them at a paused close**, instead of live edits (the assessment
  before the decision). It saw retiring and re-admitting widgets behind the kept compositor as plausible but not as an
  existing transaction, and warned that a fade does not make a broader rebuild cheap or safe.
- **Same-mode re-activation as the Visualizer's reinit:** it kept Extruded Bubble's poisoned target. Nor is a switch
  through another mode synthesized.
- **Rebuilding widgets as the cure for the Edit viewport fault:** the viewport saves happened before Settings, so a
  rebuild on exit could only have masked a stale-state fault.

## Resource measurements

- The first repeated runs (ten native cycles, `.artifacts/evidence/visualizers/spectrum/live_check/`
  `20261206_settings_l6_mixed/`, `20261206_settings_l6_reserved_mode/`) failed their private-memory and unfrozen-return
  budgets and could not attribute them from aggregate records; both mode closes kept the generation.
- The census runs of 6 and 7 December named every per-exit retention, each fixed or the census's own (R-270, R-272,
  R-273, R-274); guards in `tests/test_lifecycle_hygiene_guards.py`. After them the Python heap, product instances
  (frozen included), QObjects, timers, handles, threads and GL counters are flat across exits. The close's collection
  runs behind closed gates in 94 to 106 ms (bound 150).
- Native heap: no owner. The default heap's allocated bytes are flat across exits (391.1, 387.5, 388.6, 388.7 MB) while
  its commit grows (+1.4 to +10 MB an exit): freed space the allocator keeps, because each exit frees one renewed
  generation (about 58 MB of blocks) and builds the next. The gates judge allocated bytes and private bytes less kept
  free space (R-275).

## Operator run of 6 December

Nine Settings visits: seven kept the generation, two rebuilt (refusals naming `widgets.system_audio_osd.inactivity_ms`
and `transitions.activation`, both closed since). The log showed 45 writes and no failure. A small whole-layout shift at
Edit Save was fixed the same day (`dff65e814`). Four Qt precise-timer downgrade warnings were bounded in a later box.
15-second memory samples (1.0 to 2.4 GB, falling again) mixed construction, rebuilds and editing and are no leak slope.
Evidence: `.artifacts/evidence/settings/operator_run_20261206_055152/`.

## Viewport clipping of 6 December

A clipped Extruded Bubble viewport after Edit Save, repaired by switching to another mode and back: a live
invalidation fault, not a bad saved viewport. Fixed in the core the same day (`141d4c721`; a kept scene and a fresh one
are pixel-identical). Evidence: `.artifacts/evidence/settings/operator_run_20261206_134954_viewport/`.

## Where a follow-up would start

Two hazards seen before the build are unsettled and listed in [Hygiene](../Tasks/Hygiene.md): a theme file changed on
disk before Settings opens (suspected), and popups that run a nested event loop inside the close.
