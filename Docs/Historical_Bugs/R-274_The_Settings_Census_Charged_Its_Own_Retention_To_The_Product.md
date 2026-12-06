# R-274 | The Settings census charged its own retention to the product: shared weakrefs, reused addresses, a frozen-count gate

**STRONG RETENTION VALUE DOCUMENT**

**Status:** fixed 7 Dec 2026 in the live checks (`a2b16423e` identities, this entry's commit for the weakrefs, the
heap gate and the product-instance census). Owners: `tools/live_check_settings_roundtrip.py`
(`RoundTripMemoryProbe._survivors`, `product_instances`), `tools/live_check_settings_session.py` (`_ident`,
`_product_growth`, A9's heap gate). Regression bars: `tests/test_live_check_settings_roundtrip.py`
(`test_the_probe_drops_a_dead_generation_weakref_it_shares_with_the_product`,
`test_product_instances_count_the_frozen_heap_and_leave_it_frozen`, each with a control) and
`tests/test_live_check_settings_session.py` (identities use serials, no bare `id()`; the reveal refreeze is not a
failure; heap growth and an exact per-exit product rise fail). Evidence:
`.artifacts/evidence/visualizers/extruded_bubble/live_check/20261206_settings_l6r_census5`, `census6`. Sibling of
R-270, the census's first self-made signature.

## Symptom

After the real leaks were fixed (R-270, R-272, R-273), the L6-r census still reported three product faults:

1. census5: a renewed Visualizer owner read as **kept** across a Settings exit.
2. census6 (tracemalloc against the first warm exit): +207 allocations a Settings exit at
   `engine/runtime_destruction.py:387` (the dialog barrier's `weakref.ref`) and +47 at `ui/widgets/weak_widget_slot.py:30`.
3. Every kept close failed "the frozen count moved".

## Cause

1. **Reused addresses.** `display_identities` compared owners by `id()`. The renewed owner was allocated at the freed
   address of the old one, so the two compared equal. Python's `id()` is an address, valid only while the object lives.
2. **Shared weakrefs.** CPython keeps one plain `weakref.ref` per object and hands it to every later caller. The dialog
   barrier made the first one for each dialog object at open; the probe's `watch_generation` later received that same
   object and kept it in its generation entry for the rest of the run, dead. Tracemalloc charges a block to the line
   that allocated it, so the probe's own retention appeared as product growth at the barrier's line (and at the weak
   slot's line, for widgets whose shadow helper made the first weakref). The barrier pops its refs on `destroyed` and
   always completed. An offscreen run of the real dialog left nothing at either line.
3. **A gate older than the design.** The close thaws at the renewal and the exit reveal refreezes at its end, so the
   frozen count rises at every kept close by design. The gate predated that.

## Fix

Identities are serials stamped on the objects (`_ident`). The probe drops dead weakrefs at every census. A9 judges the
collector's heap after a close (tracked + frozen) across warm exits. The census also counts every instance of the
product's own classes with the frozen heap included (`product_instances`: unfreeze, walk, refreeze, collector
disabled). A class gaining the same number at every warm exit fails A1; an uneven rise is recorded for the lead.

## Why it hid

- Each signature pointed at real product code with a plausible story (a barrier keeping partials, a renewal keeping its
  owner).
- `gc.get_objects` and `gc.get_referrers` walk only the collector's generations. After the reveal freeze, the holder
  and the held object were both invisible to referrer chains.
- Tracemalloc names where a block was born, not who keeps it.

## Lessons

- Never identify objects across a lifecycle edge by `id()`: stamp a serial.
- A probe that stores `weakref.ref(x)` shares the product's weakref. Drop dead ones, or tracemalloc blames the product.
- Before chasing a census signature into product code, reproduce it offscreen without the census (the real dialog rig
  showed nothing at either line), as R-270 already taught.
- When a frozen heap hides objects, count them with an unfreeze-walk-refreeze under a disabled collector, not with
  `gc.get_objects` alone.
- When the design changes what a gate measures (thaw at renewal, refreeze at reveal), rewrite the gate in the same
  change.
