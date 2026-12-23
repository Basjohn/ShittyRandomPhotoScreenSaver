# R-313: Extruded Bubble's first picture made every shader text on the GUI thread (2026-12-23)

**Status:** fixed in `rendering/native/extruded_bubble_upscale.py` (`jitter_members`).

## Seen

A layout load that brought Extruded Bubble (upscaled) stood still for 1.2 to 1.4 s, a second after the load itself was
done. Any first way into the mode in a run did the same: a mode switch, a start with it on.

## Cause

The upscale step needs the names of the members its jitter moves (`extruded_bubble_upscale.jitter_members`). It found
them by a search through `extruded_bubble_shaders.shader_files()`, which makes the source text of all 179 packs in
memory: a tool's function, for baking. The result was kept, so only the first picture paid, and no later measurement saw
it.

## Fix

The names come from the programs' own blocks (`block_members`), a fraction of a millisecond. The product never calls a
mode's `shader_files()`; only the bake tools and the tests do.

## Proof

`tests/test_eb_whole_scene_upscale.py::test_the_jitter_names_what_the_texts_read_and_makes_no_text_for_it`: the same
names as the texts read, with the maker of texts refused. Live, the same nine layouts before and after: the longest gap
between two frames behind that load fell from 1,166 to 1,372 ms to 80 ms
(`.artifacts/evidence/display/d1_run/20261223_layout_loads_*`).

## Lesson

A gap a second after an action belongs to what the action started. Stall samples named it in one run
(`tools/d1_run.py --diag gui-stall-stacks`); the sum of the action's own time had not.
