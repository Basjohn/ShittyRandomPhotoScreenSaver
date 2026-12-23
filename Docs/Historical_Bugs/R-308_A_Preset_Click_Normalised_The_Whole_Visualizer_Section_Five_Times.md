# R-308: A preset click normalised the whole Visualizer section five times (2026-12-18)

**Status:** the settings side is fixed. 18 Dec (c60419c15, e95c2a971): one whole pass a click. 19 Dec: no whole pass at all;
the section is normalised slice by slice, and the memos, write pairs and copies described below are deleted
(`Docs/Architecture/Settings_Architecture.md`). The apply side (`_sync_present_owed`) is open in
`Docs/Tasks/Performance.md`, box "A preset or mode click pays for what it changes".
Evidence `.artifacts/evidence/settings/preset_click_cost/20261218/` (`timeline.txt` and the timing scripts).

## What was seen

The operator's run, 18 Dec 17:25-17:36 on D1: each middle-click preset step held the GUI thread 105-145 ms, then
55-100 ms more applying it; each double-click mode step about 60 ms. Both displays froze for that long, since no
window renders while the GUI thread is busy. The operator: "This was supposed to be fixed ages ago."

## Cause

R-212 (14 Nov) fixed the same cost for a widgets write that changes only the route, and Studio's writes got their own
single pass (ce048f335). The runtime preset step never went through either. Each stage of one click called the
canonicaliser (`normalize_visualizer_section_mapping`, every mode's ~550 keys) on its own:

- the step's resolve (`visualizer_runtime_preset_cycle.py`);
- the completion (`SettingsManager._normalized_runtime_preset_state`);
- the store write (`_store_widgets_root_locked`, whose R-212 derivation covers only key-local keys);
- the activation twice (`resolve_visualizer_activation_payload`), then one more model build from the result
  (`resolve_visualizer_mode_activation`).

Inside each pass:
- a fresh defaults model was built for the fallbacks;
- every default was deep-copied, flat lists included;
- the heightfield grid was validated twice;
- the Custom snapshots of every mode were normalised even when the step never touched Custom.

One step's resolve alone cost 33 ms on a quiet machine, single-threaded; beside two render threads each GIL hand-off
multiplied it.

## Fix and evidence

- c60419c15: the step normalises the Custom snapshot only when it leaves or lands on Custom. Fallbacks come from a
  defaults model built once per defaults profile (a read-only view that copies every mutable value it hands out).
  Flat defaults are copied shallowly. A canonical heightfield is remembered by its whole input, types included
  (0.64 -> 0.16 ms a call). One step: 33 -> 10.4 ms.
- e95c2a971:
  - The click resolves its section through the store's preparation
    (`normalize_section=SettingsManager.prepare_visualizer_section_for_write`), which remembers the pair; the completion
    and the store write derive from it. A miss (another write, a catalogue change) falls back to the whole pass.
    Resolve to stored write: 3 passes / 38.8 ms -> 1 / 23.3 ms.
  - The canonicaliser remembers its last four outputs per parameters and preset catalogue, overlay-off passes only. An
    input equal to one, value for value and type for type, is returned as a fresh copy without a rebuild. Entries are
    private deep copies; a catalogue that changed during the pass stores nothing.
  - The activation skips its second pass when its overlays changed nothing and the mode is the section's own.
    Activation 25.4 -> 8.5 ms.
- A click's settings stages now: read 1.3, resolve 14.8, activation 8.5, two `asdict` copies 1.5, store write 8.0 ms.
- 19 Dec: a click's settings work is prepared before the click. After each completed activation one COMPUTE job
  resolves the active mode's preset step each way and the next mode's activation
  (`SettingsManager.prepare_visualizer_preset_steps`, `core/settings/visualizer_prepared_steps.py`); the click takes its
  step while the stored objects, catalogue and abilities are the ones it was resolved from, once, and resolves as
  before otherwise. The click's resolve and activation: 23.5 -> 0.25 ms (frozen EB, quiet machine). Proofs
  `tests/test_visualizer_prepared_steps.py`.

Regression bars:
- `tests/test_settings_visualizer_route_write_cost.py`: one whole pass per click for every active mode; the stored
  section and Custom cache equal the old path's, a catalogue change between click and write included.
- `tests/test_visualizer_canonical_outputs.py`, on the frozen settings per mode:
  - the canonicaliser is a fixed point without the overlay, and a section canonical with indices resolved is
    canonical without them;
  - a caller can neither receive nor change a remembered output;
  - a retyped value, another catalogue and the overlay all miss;
  - the activation with and without the skip resolves the same, a mode override included.
- `tests/test_heightfield.py`: a remembered grid still rejects every malformed record.

Two independent audits; their findings fixed:
- the heightfield memo's hash moved inside the validation;
- the store's lock is no longer held through a pass;
- the skip is refused for a mode override, whose first pass derived another mode's mirrored keys.

Found on the way: with the preset overlay the canonicaliser is not a fixed point for Bubble (filed in
`Docs/Tasks/SideDefects.md`; the memo never serves overlay passes).

## Lesson

R-212's lesson was applied to one edge and not as a rule, so the next hot path paid the same cost. A click path
normalises once, at the store, and every later stage derives from that result or compares against it. A memo of the
canonicaliser's own outputs turns "already canonical" into a comparison, provided:
- it keeps private copies and hands out fresh ones;
- its comparison is type-strict;
- it is keyed by everything else the pass reads;
- the fixed point it relies on is proven per mode first.
