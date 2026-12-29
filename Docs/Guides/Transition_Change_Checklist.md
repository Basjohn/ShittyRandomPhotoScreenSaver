# Transition Change Checklist

Quick transition presentation is the current production path. Use this for future transition changes.

## Geometry and shader negative controls from retired minor incidents

- Random selection or rotation never rewrites the operator's authored transition direction; session choice is separate
  from Settings persistence.
- Circular/angle-dependent transitions must not treat wrapped `atan` angles as monotonically linear across the branch
  cut; inspect the wrap seam at representative aspect ratios.
- Animated noise fields (including Melt) require spatial continuity: chaotic floating-point hashes can diverge between
  compiler/precision paths and make obvious rectangular cell boundaries; prefer deterministically defined lattice hashes
  with tested interpolation and end states.

## Canonical flow

```text
canonical transition registry/settings
-> activation + manual/random admission
-> resolved immutable request
-> TransitionRequest / TransitionRun
-> lazy Quick implementation (scene/block values)
-> the native core's display item
```

No new transition may depend on `GLCompositorWidget`, QWidget pixels or a compatibility presenter.

## Settings: one spec per transition

A transition's Settings page is declared once, in `rendering/transition_settings.py`: its Direction
choices with the codes they resolve to (and the order Random draws from), its page controls in
order (`Slider`, shown as a number box, `Toggle`, `Choice`, `Colour`: the kinds of `core/settings/controls.py`, which
every page uses) and its closed Advanced bucket. From that spec:

- the Transitions tab builds, hydrates, saves and signal-blocks the page and fills the shared
  Direction box; widgets are named `<section>_<key>_<spin|check|combo|btn>`;
- request admission (`parameter_resolution.py`) clamps numbers to the same ranges, admits choices and their retired
  spellings (a `Choice`'s `normalizer`, the Direction's `aliases`) the same way and resolves directions through the same
  codes; `spec.page_values()` hands every page number and toggle to the renderer under its own name;
- `tests/test_transition_settings_spec.py` checks the spec owns exactly its defaults section, the
  registry and spec agree, admission clamps to the page's ranges, and the real tab builds, saves and
  reloads every control; `test_transition_direction_labels.py` renders every offered side label.

Adding a transition's Settings therefore touches the registry descriptor, the canonical defaults
(its section, activation, duration and pool entries), its spec, and its resolver (usually three lines:
`_spec_inputs`, `page_values`, any colour or code mapping). Values never go in the spec. A page the
tab cannot build from them (sliders with value labels, colours with alpha, controls that show or
hide each other: Blinds, Particle, Burn) sets `custom` and provides `_build_<section>_group`,
`_hydrate_<section>_page` and `_save_<section>_page`. Its numbers are still declared in the spec, in
`custom_controls`: the page takes every widget range from them (spin boxes their range, percent sliders their
range in hundredths), hydrates through `spec.admit`, and the resolver (and any renderer validation) admits
through the same controls; only visibility and the remaining fields (`custom_fields`) stay the page's own. A field
the page never shows is saved as stored (canonical when absent), never as a literal.
`tests/test_transition_custom_pages_through_spec.py` probes the resolver's admitted range against every widget.

## Retired transition presentation

All canonical transitions have Quick implementations. The old `transition_factory`/GL-compositor pixel stack and its
presentation helpers are retired and absent from current source. They are not visual-reference authority and must not be
reconstructed to satisfy stale tests or old documentation. Historical failure mechanisms belong in
`Docs/Historical_Bugs/`.

## Preserve

- canonical transition ids/settings;
- application activation semantics;
- manual vs Random-pool semantics;
- deterministic invalid-state recovery;
- `TransitionRequest` / `TransitionRun` monotonic/exactly-once behavior;
- authored effect math/shaders/parameters used by Quick;
- exact endpoints;
- the native core's ownership of drawing and of GPU resources.

## Activation

Activated/deactivated is distinct from:

- manual selection;
- Random pool membership.

Effective Random candidates:

```text
activated ∩ saved pool membership ∩ runnable/hardware
```

Do not execute a deactivated Crossfade as a silent fallback.

## Timing

Use authored per-effect timing.

No:

- catch-up;
- paint acknowledgement;
- producer/display divisor;
- per-transition physical frame timer;
- easing used to hide cadence defects.

## Rich effects

Preserve actual authored behavior. Do not replace 3D Block Spins, Particle, Burn or other rich effects
with simplified lookalikes.

See `Docs/Architecture/Compositor_Architecture.md` and `Spec.md` for the durable retained transition contracts.

## Display geometry (R-63 overscan)

A transition draws at `frame.logical_size`: the background item's size. That is the monitor's device-exact rectangle
inside the R-63 window (at 150% a 2560 px monitor is 1706.67 logical px, while `display_bounds()`, Qt's rounded screen
geometry, says 1707) and, before the window's native rectangle is known, the whole overscanned window. Anything computed
for a run outside the renderer (COMPUTE-prepared geometry, caches, per-display aspect or pixel math) must key on the
renderer's own size (`QuickDisplayUnit.transition_logical_size()`), never on the monitor rectangle, or it silently never
matches and the render thread rebuilds it every run (R-95: Glass froze 43–141 ms). A prepared-work bar must prove a
*hit* when the render size differs from `display_bounds()`, not just that preparation ran.

## The start of a run

A run waits at its first place, 1 ms into its course, until the core has drawn it once; its course and its whole
duration begin with that frame. So the picture at the first place must already be the run's own, and all but still the
old photo: `test_every_transition_moves_at_the_first_place_even_in_its_longest_run` holds the first half. The next run
is drawn once ahead by its own start (`render/transition_rehearsal.py`), which needs nothing from a new transition. A
parameter that changes with every run and changes no pass belongs in `RUN_SEED_FIELDS`, or the run is drawn ahead again
for each value.

## GPU ownership

The native core draws every transition and owns, warms and releases its GPU resources. A Python implementation only
supplies values (`block_values` / `scene_values`): it holds no GPU object and touches no graphics state. (The Python
render host and the state fence every implementation once had to restore were deleted at N5.2h, 28 Nov 2026.)

## Future change gate

Choose the smallest falsifiable set:

- registry parity;
- activation/lazy dormancy;
- request/settings resolution;
- endpoints/midpoint behavior;
- parameter sensitivity;
- interruption/exactly-once completion;
- generation fencing;
- prepared-work hit when the render size differs from `display_bounds()` (when anything is prepared off the render
  thread);
- resource cleanup;
- frames from the native core's hidden host (`tools/native_transition_capture.py`), judged by eye, when the visual claim
  requires it.
