# Small changes before the next primitive

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The operator's small changes of 18 Dec 2026, done after the Kelp Habitat merge, the reworked presets 2–7 and the debt
the merge left. The boxes own the status; what landed is in git history and the owning guides, and the cut candidates
still worth trying moved to [Performance 8.V](Performance.md#8v-vulkan-path).

## Index

- [Boxes](#boxes)

## Boxes

- [ ] **4. Run the in-process suite on Vulkan, the default: the wall-time cuts.** Hygiene owns the box itself ([Run the
  in-process suite on Vulkan](Hygiene.md)) and its wall-time review; the recipe is
  [Vulkan_Tool_Migration](../Guides/Vulkan_Tool_Migration.md). Cut from the first per-test durations table
  (`durations.json`, `tests/run_chunked.py`). At the same time, examine the tests for waste, churn, excessive length
  and poor logic or design, and fix what is found or record it there. Replace brittleness with durability where it
  fits (operator, 18 Dec): a test proves a setting works and functions, never its exact value; exact values stay only
  in reactivity work and its hashes ([Test_Durability](../Guides/Test_Durability.md)).
