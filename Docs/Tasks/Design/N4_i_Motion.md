# N4.i · Motion blur and trails

## Summary

The checklist for motion blur and trails, which are already ported. No new motion stage is scheduled; the sheet applies
only if a transition change touches velocity, trail draws or tile particles, and then traces the geometry, tests moving
neighbours in the route harness, and compares cost with motion on and off.

## Index

- [Checks](#checks)

## Checks

**Shipped; nothing is owed.** Use [playbook E5/E6](../../Guides/Native_Port_Playbook.md#pb-e5) if a transition change
touches velocity, trail draws or [tile particles](N4_l_Grid_and_Shadows.md). No new motion stage is scheduled.

- Trace `rendering/quick/transitions/native_scene.py` motion geometry, tile-max compute, gather and ghost
  values. Keep per-object eligibility, velocity sign and time with the existing run. Inspect actual attachment
  formats and the multisample resolve before modifying packing.
- In `transition_route_check.py`, use stationary and moving neighbours with opposite directions and a
  near-edge fast object. Inspect stationary pixels, ghost order and endpoints. Flip vertical velocity to
  demonstrate detection. If widening storage, poison unused channels.
- Compare the affected route with motion on/off at card-sized and 4K rasters on both APIs. Record dispatch,
  pass and GPU deltas. Ensure tile search remains bounded and old trails cannot survive the run.
