# R-275 | The Settings census read address reuse and the allocator's kept space as leaks, and charged its own records to A9

**STRONG RETENTION VALUE DOCUMENT**

**Status:** fixed 7 Dec 2026 in the live checks (this entry's commit). Owners: `tools/heap_block_census.py`
(`kept_or_reused`, `rising_sizes`, `default_heap_summary`), `tools/live_check_settings_roundtrip.py`
(`process_memory`, `own_retention`, `RoundTripMemoryProbe.own_roots`), `tools/live_check_settings_session.py`
(`_memory_gate`, the A1 outer bound, A9's heap after a close). Regression bars: `tests/test_heap_block_census.py`
(`test_a_generation_replaced_at_the_same_size_is_reused_not_risen_while_a_kept_set_rises`, with a kept control),
`tests/test_live_check_settings_session.py` (`test_the_census_records_kept_every_exit_are_not_charged_to_the_products_heap`,
`test_a1_judges_the_heaps_allocated_bytes_not_the_free_space_it_keeps`, each with a control) and
`tests/test_live_check_settings_roundtrip.py` (`test_own_retention_counts_the_records_and_not_the_graphs_they_point_at`).
Evidence: `.artifacts/evidence/visualizers/extruded_bubble/live_check/20261207_settings_l6r_census8`, `..._heap2`.
Sibling of R-274: the census's second self-made signature.

## Symptom

After the product's per-exit leaks were fixed (R-270, R-272, R-273), the L6-r Settings census still failed:

1. A1: private bytes rose 5-9 MB a Settings exit (census8, ten exits; heap2, four), and past the 40 MB pre-cycle
   allowance after ten. The memory map put it in the default (NT) heap's commit.
2. The default-heap walk (heap2) reported 3-7 MB an exit of blocks "allocated in one exit and alive after the next",
   decoded through MSVC RTTI as Qt Quick item privates, anchors, text, shader effects, scene-graph nodes and batch
   renderers: it looked like renewed widget items outliving their exit.
3. A9: the collector's heap after a close (tracked + frozen) rose about 560 objects every exit, no product class
   among them.

## Cause

1. **The allocator's kept space.** Each exit frees one renewed generation (about 58 MB of blocks) and builds the next.
   The heap keeps the freed space committed and fragmentation spreads the next generation into more of it: commit
   grows while the allocated bytes stay flat (391.1, 387.5, 388.6, 388.7 MB). Private bytes count both.
2. **Address reuse.** The walk called a block a survivor when a block of the same address and size was busy at the
   next census. The allocator hands a new same-size generation many of the freed addresses: a probe that freed
   20 000 blocks and allocated 20 000 more of the same size got 13 608 "survivors". The renewed items are the same
   classes at the same sizes, so the RTTI names matched too.
3. **The runner's own records.** The session driver and the probe keep a record per exit (cycle rows, observations,
   events), about 350 collector objects an exit, frozen at the reveal refreeze with everything else.

## Fix

A1 judges the default heap's allocated bytes per exit (`HeapSummary`, a few ms; the lower of each exit's after-close
and the next request's reading) and, against the pre-cycle level, private bytes less the heap's kept free space; raw
private is recorded. The heap walk reports `kept_or_reused` (named for what it is) and `rising_sizes`, the busy
population per block size, which a leak raises and a replaced generation leaves flat. A9 subtracts `own_retention`:
the collector objects reachable from the runner's records through plain containers, nothing else entered.

## Why it hid

- Every signal pointed at real product classes (Qt Quick items) with a plausible story (a renewal keeping last
  exit's items one exit longer).
- Address and size look like identity; under a same-size churn they are not, as `id()` was not in R-274.
- Private bytes and heap commit move with live bytes in most leaks; here they moved without them.

## Lessons

- Before calling a native block a survivor, check the population: a leak raises a size's busy count every exit, a
  replacement does not.
- Read the heap's allocated bytes (`HeapSummary`) before its commit or private bytes: free space the allocator keeps
  is not owned by anything.
- Any census that stores a record per exit adds to the heap it measures: subtract it, measured, as with R-274's
  weakrefs.
- Reproduce offscreen first: the renewal rig showed every Quick item an exit creates destroyed at the next.
