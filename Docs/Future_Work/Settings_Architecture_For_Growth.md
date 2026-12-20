# Settings architecture for growth (proposals, 19 Dec 2026)

[Return to Future Work](../../Future_Work.md) · Admitted 19 Dec (`Current_Plan.md`); built: 1-6, 8 and 10; open: 7
(moot) and 9 (deferred with SMP).

## Summary

The operator asked (19 Dec) for architectural suggestions that keep the settings system cheap and safe as primitives,
modes and eventually SMP add keys. Today's cost comes from one shape: every Visualizer change goes through one whole
section of every mode's ~774 keys, built into one flat model and (until proposal 3) copied whole for safety. R-212,
R-216 and R-308 each cut one path of that cost, but each new path pays it again until it is cut too. The proposals below
change the shape so a change pays for what it changes by construction. They are ordered by value against risk; each
names the proof it would need. The evidence is the preset-click work of 18-19 Dec (`Docs/Tasks/Performance.md`, box "A
preset or mode click pays for what it changes"; R-308).

## Index

- [What today's cost is made of](#what-todays-cost-is-made-of)
- [Proposals](#proposals)
  - [1. A slice per mode](#1-a-slice-per-mode)
  - [2. Writes declare what they change](#2-writes-declare-what-they-change)
  - [3. Immutable stored values](#3-immutable-stored-values)
  - [4. One model per mode](#4-one-model-per-mode)
  - [5. Migrations at load only](#5-migrations-at-load-only)
  - [6. One control registry generates everything](#6-one-control-registry-generates-everything)
  - [7. No Python worker threads for CPU work in the GUI
    process](#7-no-python-worker-threads-for-cpu-work-in-the-gui-process)
  - [8. No disk on the GUI thread](#8-no-disk-on-the-gui-thread)
  - [9. SMP gets its own root](#9-smp-gets-its-own-root)
  - [10. Cost contracts as tests](#10-cost-contracts-as-tests)
- [Suggested order](#suggested-order)
- [The reactivity stores as the gate (19 Dec)](#the-reactivity-stores-as-the-gate-19-dec)

## What today's cost is made of

A preset click, measured 18-19 Dec on the frozen Extruded Bubble section, quiet machine, single thread:

- **One whole pass** (`normalize_visualizer_section_mapping`) ran a dozen migrations (at load only since proposal 5),
  then builds the flat `SpotifyVisualizerSettings` model from all ~774 keys, then serialises it back (~9-10 ms).
- **The model is built again** for the activation (~5 ms).
- **Safety copies** of whole sections: memos keep private deep copies and hand out fresh ones, and reads copy what
  they return.
- **Whole-model `asdict` copies** for the runtime and the presentation.

A whole pass beside two render threads costs about twice its quiet time. The prepared steps of 19 Dec take the
click's share off the GUI thread. But the work is the same, and a Python worker holds the GIL against the GUI
thread (below).

## Proposals

### 1. A slice per mode

Store the Visualizer section as shared keys plus one slice per mode, rather than one flat mapping. Normalising,
comparing, copying and digesting a slice costs that mode's keys only. A preset step, a mode's Settings edit or a
Studio edit then touches one slice. Mode-to-mode reads (lenders, active-mode mirrors) become declared dependencies of
the shared slice.

Proof: per mode, the whole section's canonical form equals the shared slice plus every mode slice, each normalised
alone. Use the frozen settings and the fixed-point harness of `tests/test_visualizer_canonical_outputs.py`. Migration
is a one-time split at load.

**Design (19 Dec, from the code; built with proposal 4).** The canonical section's 774 keys already partition cleanly
by the registry's setting prefixes (`get_setting_prefixes`, no key matches two modes): 20 shared keys (`enabled`,
`visualizers_enabled`, `monitor`, `position`, `mode`, `mode_activation`, the nine `preset_<mode>` indices,
`preset_references`, `expanded_display_requested`, `fullscreen_overlays`, and the active-mode mirrors `rainbow_enabled`
and `rainbow_speed`), and one slice per mode: Oscilloscope 24 keys, Extruded Spectrum 45, Sphere 52, Spectrum 60,
DevCurve 73, Bubble 84, Extruded Bubble 116, Neon Lake 136, Waveform Ribbon 164.

*The root is data.* One generic owner, `core/settings/sliced_roots.py`, holds `SlicedRoot` declarations and the
mechanism; it imports nothing of the Visualizer. A declaration names:
- its store path (`widgets.spotify_visualizer`);
- its slice ids and a key-to-slice function (unmatched keys are the shared slice);
- each slice's normaliser and model (proposal 4) and its declared reads of other slices: the shared slice's selection
  keys (`mode`, the slice's `preset_<mode>`), a borrower's lenders (`get_profile_lender_modes`) and the active-mode
  mirrors.

The Visualizer's declaration lives beside its registry (`visualizer_mode_registry`), as the first root. The selection
(mode, preset indices, references) stays shared: it names which slice and which preset; a slice holds what its mode
draws. Nothing is added for any other root.

*What the store holds.* The value at a sliced path is a `SlicedSection`: a `FrozenDict` of the flat keys (so every
reader, dotted path, `isinstance(x, dict)` check and the cost counters see the section exactly as today) that also
carries its slices (`.slices`: the shared slice and one `FrozenDict` per mode, sharing the same value objects). A write
of the flat section is split by the declaration (a dict lookup per key) and `share_unchanged` runs per slice, so a
slice nothing changed keeps its identity across writes; the flat view is rebuilt from the slices (774 references, tens
of microseconds). The store makes it in `setValue`, `replace_all` and the load, the one place `share_unchanged` runs
(`json_store` asks the root registry whether a path is sliced: the mechanism, no Visualizer name).

*Disk and migration.* The disk image stays flat: presets, SST files, the frozen fixtures, the terrain owner's carved
paths (`widgets.spotify_visualizer.shockwave_grid_terrain`) and older builds read it unchanged, and no persisted id is
renamed. The split is the load's in-memory step after proposal 5's migrations (which keep running on the flat section;
quarantine and the pending record are unchanged): every load splits once, no disk format changes.

*Readers and writers.* Readers keep their API: `get`, dotted keys and the flat section. What changes is who uses
slices:
- the write path normalises only the slices whose identity changed, plus their declared dependents (a `mode` change
  re-derives the rainbow mirrors from the new active slice);
- the canonical memo, the prepared steps and the activation memo key on slice identities: shared, active and lenders;
- the Custom snapshot of a mode is its slice: `_filter_settings_for_mode` and `extract_visualizer_snapshot` read
  `.slices[mode]`;
- the reactivity digest reads one slice.

R-212's key-local derivation becomes a shared-slice write (route keys are shared keys) and is deleted with the
whole-section memo (`_CANONICAL_OUTPUTS`, `normalize_visualizer_section_from_canonical`). `_CANONICAL_PAYLOADS` becomes
the per-slice memo.

*Frozen values carry over.* Slices and the flat view are `FrozenDict`s over the same frozen values; a hit hands out a
new top level over them, as today.

*Proof.*
- Per mode, the whole section's canonical form equals the shared slice plus every slice normalised alone. This runs
  on the frozen settings and the fixed-point harness of `tests/test_visualizer_canonical_outputs.py`, all nine modes.
- A write that changes one mode's key keeps every other slice's identity.
- The split and join are exact inverses on every frozen fixture.
- Its control: a declaration that mis-assigns one key fails the partition test.

**Step 1 built (19 Dec): the root declaration, the partition and the `SlicedSection` in the store.**
- `core/settings/sliced_roots.py` holds `SlicedRoot` (the store path, the slice ids, the key-to-slice function), the
  registry and the split. Its only project import is `stored_values`.
- The Visualizer's declaration, `VISUALIZER_SLICED_ROOT`, sits beside its registry in `visualizer_mode_registry`. Its
  key-to-slice function, `visualizer_setting_slice`, is the one owner of "which mode owns a key":
  `mode_reads_setting_key` now reads it instead of scanning the prefixes itself.
- `JsonSettingsStore` keeps the section as a `SlicedSection` after a load, `setValue` and `replace_all`. Readers are
  unchanged: nothing reads `.slices` before step 3, so no mode's inputs move and step 1 needs no L check.

Where the design above was ambiguous or did not fit the code, these were decided by its intent:
- *`SlicedSection` is a frozen type, so it lives in `stored_values`* (the one owner of the frozen types: `freeze`,
  `thaw`, `same_stored_value` and `share_unchanged` must treat it as a frozen dict), not in `sliced_roots`. It copies,
  thaws and pickles as its flat section (the slices are the store's index; a worker reads flat keys), and its `slices`
  cannot be replaced.
- *Sharing runs once, then the split.* The store's `share_unchanged` runs on the whole written value as before, which
  already makes every unchanged value the stored object. The flat section is then split, and a slice whose members are
  the very same objects under the same keys is the previous slice. That is the identity "`share_unchanged` per slice"
  asked for in one pass. The flat view keeps the written key order (a join from the slices would regroup the keys).
- *The declaration holds what step 1 uses.* The slice models and normalisers (`slice_model`) and the declared reads of
  other slices join in steps 2 and 3, which consume them: no field is added before it has a reader.
- *The registry is data.* `sliced_roots.ROOT_DECLARATIONS` lists each declaration as "module:attribute", read once on
  first use. The store calls `sliced_roots()` in its constructor, outside its lock. The mechanism imports no root's
  module, the store names none, and slicing never depends on whether the Visualizer registry was imported first. SMP's
  admission adds its line (proposal 9).
- *`replace_all` shares as `setValue` does*: it kept fresh frozen copies, so a reset or an import replace kept no slice;
  it now keeps strictly equal parts as the stored objects. A load splits from scratch.

The tests are `tests/test_settings_sliced_roots.py`:
- the partition against the modes' own authorities (Settings specs, owned families, view poses, the registry's
  prefixes) and the shared selection and mirrors; its controls mis-assign one mode key and one shared key;
- split and join exact inverses (keys, order, the same value objects) on the nine frozen fixtures, the canonical
  section and the frozen saver profile's stored section;
- the store's identities: one mode's key written keeps every other slice and the shared one, a shared key keeps every
  mode slice, an unchanged write or replace keeps the section itself, through the store and the `SettingsManager`;
- the disk image stays flat: the frozen saver profile's state saved with slicing on and off gives every owner file the
  same bytes;
- the frozen type's refusals, plain copies and pickle;
- a root that is not the Visualizer, sliced by the same store.

The plain-store negative control of proposal 3 now also turns the slicing off, since a sliced section is frozen too.
Side fix: the Studio replay's `_clone` built `type(value)()` for any dict that was not exactly a `dict` or `FrozenDict`
(a `SlicedSection` would have been built empty and then refused its first entry); it now clones every frozen dict as a
plain one.

**Step 2 built (19 Dec): the slice models and the slice normaliser.**
- `core/settings/models/visualizer/` holds the shared model (`VisualizerSharedModel`) and one model per mode, a module
  each (`shockwave_grid.py` is Neon Lake). A mode model is a dataclass whose fields are its slice's keys: each control
  its Settings spec declares, read through the control's admission, and the keys it reads and stores by its own rules
  (`KeyRule`).
- The hand rules moved out of `SpotifyVisualizerSettings.__post_init__` to the modes that own them, each declared with
  the keys it touches (`HandRule`): DevCurve's layer stack (missing lists, the active layer, outline widths and opacity,
  empty shapes, the ranks), Sphere's analysis notches, the Spectrum source profile (Spectrum's own shape record and
  smoothing, and the profile repair of Extruded Spectrum and Neon Lake, `_spectrum_source.py`), Neon Lake's terrain and
  shaper, and Bubble's gradient direction read and semantics stamp. The shared bar appearance repair is a family rule:
  the base adds it to every mode the registry says owns that family. The shared model owns the widget's keys (the route
  keys' rules and the Expanded Visualizer intent moved there), the selection and the Rainbow mirrors.
- `SlicedRoot.slice_model` names each slice's model. `sliced_roots.normalize_sliced_section` normalises the shared slice
  first (its model is handed the raw member slices and reads the one it declares: the active slice, for the Rainbow
  mirrors), then each member slice alone against the canonical shared slice, and joins them; it knows no slice.
  `normalize_visualizer_section_by_slices` is the Visualizer's; it has no reader before step 3.

Where the design was ambiguous or did not fit the code, these were decided by its intent:
- *One owner now; the flat class goes in step 3.* The flat model still declares its fields, but reads, repairs and
  stores every slice through its owner's model (`build_values`, `normalize_fields`, `store_rules`) and keeps only the
  active mode's derived values. Its `to_dict` keeps the key order it has always written (a preset file keeps the order
  it is written in), named once in `_flat_store_rules`. `_build_live_visualizer_mode_kwargs` and its shared bar twin,
  which the models' `build_values` replaced, are deleted.
- *The derived active values stay in the flat model* (`bar_count`, the technical gains, the shared bar appearance): they
  join the shared model with the composite's `kwargs()` in step 3, their first reader. No field is added before it has
  a reader.
- *A stamp is not a field.* Bubble's gradient semantics version is stored as a constant; no model ever held it.
- *A rule or key given to another mode is refused where the model is built*, as is a key both the mode and its spec
  declare; that is the mis-ownership control.
- *A slice refuses old input itself* (`from_slice`), so step 3's write of one slice still refuses what a load migration
  reads.
- *The per-mode Rainbow pair is stored from the raw slice, as before* (`VisualizerModeModel.stored_rainbow`, now its one
  owner): a missing member of the active mode takes the shared mirror.
- *The join puts the shared keys first*, then each mode's. Step 3 gives it readers and keeps the flat order wherever an
  order is written to a file.

The proof:
- nothing a mode is given moved: before and after the move, 286 outputs were identical in values, types and key order
  (the flat model's `asdict`, which is the activation's `logical_kwargs`; the whole normaliser with the indices resolved
  and not, with and without the preset overlay; the Custom payload normaliser; and 81 activations, every frozen fixture
  with each mode active), on the nine frozen fixtures, input every hand rule repairs and the canonical section (a
  one-off proof, not a pinned test);
- `tests/test_visualizer_slice_models.py`: every mode has its model and the root names them; each model's fields are its
  slice; each model round-trips its slice of every frozen fixture's canonical section; the slices normalised alone join
  to the whole pass on input every hand rule repairs; controls: a rule or key given to another mode is refused, a hand
  rule taken from its owner changes its slice, a shared slice that loses its read of the active slice no longer joins to
  the whole; every model pickles;
- `tests/test_visualizer_canonical_outputs.py`, the fixed-point harness (all nine modes): the join equals the whole pass
  for both index modes and is its own fixed point, and equals it across each control's range;
- `tests/test_settings_sliced_roots.py`: a root that is not the Visualizer is normalised slice by slice by the same
  mechanism;
- L, fast (the scoped compare of each mode's canonical take, `nightsolong_acousticsoft1`, 19 Dec): Spectrum, DevCurve,
  Extruded Spectrum, Neon Lake, Extruded Bubble, Waveform Ribbon, Oscilloscope and Bubble the same as the store on every
  input; Sphere refuses by decision (unprotected), covered by the fixed-point harness and its tests
  (`.artifacts/evidence/native_core/fast_proof/20261219_settings_step2_<mode>`). No `--full` set: the risk the
  reactivity gate names is a mode's own model deciding what the mode is given, which starts in step 3; in step 2 the 286
  identical outputs show every mode is given what it was, and step 3 runs the full sets of the modes whose own model
  then drives them.

Side defects found (kept: step 2 changes no output; SideDefects 19 Dec): a stored Rainbow speed is `float()` of the raw
value, never its slider's admission, so an out-of-range stored speed stays in the section and in the active mirror the
runtime reads; and the flat model's two readers disagree on a missing active Rainbow member (`from_mapping` takes the
mirror's default, `from_settings` the stored mirror).

**Step 3 built (19 Dec): the write path, memos, prepared steps and activation on slices.**
- *One memo, of slices.* `sliced_roots.SliceMemo` remembers each slice's last canonical forms (16 per slice), per preset
  catalogue (`token`). A slice that is one of them (the same objects, or the same values and types) costs a comparison,
  not a pass. A member slice's canonical form is its own normalisation whatever the shared slice is (it holds every key,
  so it never reads the shared mirrors; `tests/test_visualizer_slice_memo.py` proves it per mode against every frozen
  fixture's shared slice). A member slice given in another form is answered only against the same canonical shared
  slice. The shared slice's entry names what its model read (`read_keys`: each name `active_mode_reader` tries for the
  active mode's Rainbow members, and its value or that it was missing) and holds only while each is the same, under the
  same options. A canonical shared slice is also kept under the options it is a fixed point of (`fixed_under`: canonical
  with preset indices resolved is canonical without), so a prepared step's unresolved pass at the completion is
  answered. A catalogue that cannot be read labels nothing (`visualizer_catalogue_token`, one owner). An entry keeps the
  slice it was given frozen, so a caller that changes its own lists in place is answered by value, never by the identity
  of a list it mutated (audit, 20 Dec).
- *The whole-section normaliser is the join.* `normalize_visualizer_section_mapping` splits its input, takes each slice
  from the memo or normalises it alone, and joins them in the order the section has always been written (preset files
  keep it). A write, a preset step and an activation therefore pay the slices they changed. The whole-section memo
  (`_CANONICAL_OUTPUTS`), the payload memo (`_CANONICAL_PAYLOADS`), R-212's key-local derivation
  (`normalize_visualizer_section_from_canonical`), the store's normalisation pairs and the prepared step's adoption are
  deleted. The store remembers the slices it keeps after each normalised write (`remember_canonical_visualizer_slices`),
  so the next write that holds the stored objects costs identity checks; a view write (an orbit save) patches admitted
  values in and remembers the patched slices only when the memo already held the section it patched as canonical
  (`visualizer_slices_known_canonical`), so a hand-edited or imported section stays unlabelled until a normalised write
  repairs it (audit, 20 Dec); the load normalises the stored section once and remembers its slices when they are
  canonical. A mode payload (a preset, a Custom snapshot) is the shared slice and that mode's slice.
- *The activation builds what it draws.* `resolve_visualizer_mode_activation` returns the shared slice, the active
  mode's slice (and its lenders', none today) and the keys it borrows as the resolved config, and builds
  `VisualizerSettings`, the composite of the shared model and those mode models. `logical_kwargs` and the
  presentation values are its `kwargs()`: the shared values, the derived active values (computed from the repaired
  model values), the borrowed keys and the built modes' fields. The technical cache holds the modes it built. The
  activation memo keys on each mode's reads (the shared slice but `mode` and its mirrors, the active slice, the
  borrowed keys), so an edit of another mode no longer drops a mode's activation.
- *Borrowed keys.* Bubble, DevCurve and Neon Lake have no technical suffix of their own, so their technical cache reads
  Spectrum's `spectrum_lane_transient_mix`. A mode with neither a Spectrum shaper nor analysis notches of its own
  (Bubble, Oscilloscope, DevCurve, Extruded Bubble, Waveform Ribbon; `mode_reads_spectrum_analysis_split`) reads
  Spectrum's stored analysis split (`spectrum_mirrored` and both notch lists) as its FFT zone boundaries
  (`source_config_applier`). `get_borrowed_setting_keys` names all four; the activation's section and composite carry
  them. The split was missed at step 3 (the flat model's `asdict` had carried every mode's fields) and borrowed after
  the audit (20 Dec, `tests/test_visualizer_activation_spectrum_split.py`); the frozen fixtures hold the canonical
  split, which is why the L compares stayed identical.
- *The flat class is deleted.* Every reader takes the composite: `VisualizerSettings.from_mapping` builds every mode
  for a whole section (`from_settings` reads the stored section through it), `for_activation` the activation's modes,
  `mode_model(mode_id)` reads one, and attribute reads find a field by its slice.
- *Prepared steps stay keyed on the whole section.* Their inputs (the stored section and Custom cache) are compared by
  identity, so a slice key buys nothing; what a step resolved is in the slice memo, so its write needs no adoption.
- *The Rainbow pair is admitted by its controls.* The stored pair (`stored_rainbow`), the shared mirrors the runtime
  reads and the composite's active member are each admitted by the mode's own toggle and speed slider
  (`admit_rainbow`); a missing active member reads as the shared mirror in the store and the composite alike. This
  changes stored output only for out-of-range or missing input (no frozen fixture holds any), and closes the two
  Rainbow side defects of step 2.

Where the design did not fit the code, these were decided by its intent:
- *A route write is a shared-slice pass* (about 0.4 ms), where R-212 derived it with comparisons: one rule for every
  write instead of a special case (proposal 2's closure is the general form).
- *One parity change, with no production caller:* with the preset overlay on, the stored per-mode Rainbow pair is the
  overlaid one (the old whole pass read it from the data before the overlay): 2 of 508 outputs, Spectrum's.
- *`kwargs()` gives plain values*, where `asdict` kept frozen lists for a few keys (shape nodes, notch positions).
- *A mode step can pay the shared slice twice:* once for the new `mode`, and again when the target's preset changes its
  own Rainbow members (Spectrum, Bubble, DevCurve), whose mirrors the shared slice derives.

What a click now pays (proposal 10's contracts, counted per slice; the settings stages timed single-threaded on the
frozen Extruded Bubble section, median of 11, machine not idle, before against after on the same run): a prepared
preset step asks two sections of the memo, passes no slice and builds no model (4.6 -> 2.9 ms: two `kwargs()` copies
and the stored write); a cold preset step passes its mode's slice at most once and builds one model (23.6 -> 8.0 ms);
a prepared mode step passes nothing (7.1 -> 3.9 ms); a cold one passes the shared slice (twice at most, above) and the
target's slice once, and builds one model (24.2 -> 6.1 ms); a Studio or Settings edit passes its mode's slice once
(it was a whole pass and a model build). No click or edit path pays a whole pass; the evidence is
`settings/preset_click_cost/20261219_step3/`.

The proof:
- nothing a mode is given moved but the overlay change above: against main's head before step 3, 508 outputs (the
  whole normaliser both ways with and without the overlay, the payload and Custom normalisers, the Custom cache, and 81
  activations: their config, payload, technical cache and kwargs, compared on what each mode reads) were identical in
  values, types and key order except those 2 (a one-off proof, not a pinned test);
- `tests/test_visualizer_slice_memo.py`: the mechanism on a toy root (a section given back costs no pass, one changed
  slice pays alone, a read key's change pays the shared slice, another option its own entry; controls: a shared model
  that declares no reads is never remembered, one that hides a read hands out a stale slice; tokens; frozen entries),
  and every mode's canonical slice against every frozen fixture's shared slice;
- `tests/test_visualizer_canonical_outputs.py` (all nine modes): the normaliser equals the reference join (every slice
  normalised alone, nothing remembered) cold and remembered, across each control's range, for mode payloads too; a
  canonical section passes no slice; an edited or retyped value pays its own slice; another or a changing catalogue
  pays every slice;
- `tests/test_visualizer_slice_models.py`: the normaliser equals the reference join on input every hand rule repairs;
  the Rainbow admissions;
- `tests/test_settings_visualizer_route_write_cost.py`: the lowered contracts and their controls;
- L, fast (the scoped compare of each mode's canonical take, `nightsolong_acousticsoft1`, 19 Dec): Spectrum,
  Oscilloscope, Bubble, DevCurve, Extruded Spectrum, Neon Lake, Extruded Bubble and Waveform Ribbon the same as the
  store on all 5455 inputs; Sphere stays covered by the fixed-point harness and its tests
  (`.artifacts/evidence/native_core/fast_proof/20261219_settings_step3_<mode>`). No `--full` set, though step 2's text
  expected one: a scoped window answers here, because each mode's canonical take is now driven by its own model and
  the 508 outputs show what every mode is given is unchanged on the frozen inputs (the 2 overlay rows have no
  production caller);
- every test file that reaches step 3's owners (188, the chunked runner): green but two reds on main's code after the
  whole-scene upscale (SideDefects). The run found readers that still took the composite for the deleted flat class
  (two replay tools' `asdict`; tests that built it with no or flat arguments, or used `vars`, `replace`, its dataclass
  fields or the deleted file's text). Each now reads it as a value (`from_mapping`, `kwargs()`, `for_activation`, a
  copy). The same run found a test-order red on main's code (the window host test counted the process's kept hidden
  host), fixed in that test.


### 2. Writes declare what they change

**Rewritten 20 Dec against the code (the lead, from the Opus helper's map).** Two of the first text's claims no longer
held:

- **The normalisation half is done.** Proposal 1's step 3 normalises only the slices a write changed (the slice memo).
  A key-level dependency closure would save part of one shared-slice pass (about 0.4 ms), so it is not built.
- **A same-mode preset or settings change stays a whole activation, by decision.** P2's 5.4
  ([Native_Core_P2_Engine_Design](Native_Core_P2_Engine_Design.md)) records that a preset change stops the runtime and
  resets the engine's smoothing and floor, in process and on the worker alike; a logical delta that kept that state
  would change reactivity. Only presentation state travels as a delta (`VIS_SET_VIEW`). A Settings change is not an
  activation at all: the Visualizer is parked while Settings is open and its exit renews it (operator, 6 Dec).

What remains is the delivery: **the store names the slices and keys a revision changed, and listeners act only on
what reaches them.** Identity gives the delta for free: the store keeps every unchanged slice the same object
(`share_unchanged`, `split_section`), so the changed slices are the ones whose object differs, and the changed keys are
`changed_keys` over those slices. It rides beside `ChangeSet.keys` (which the disk writer, the session journal and the
observers read), never in it. **Built 20 Dec (steps 1-3; step 4 measured, not built):**

1. **The prepared steps follow their inputs.** A store observer, held by the display manager while a Visualizer is
   admitted (`_PreparedStepInputsWatch`), posts one re-preparation after any write to the Visualizer section or the
   Custom cache, on every path (a Settings save, an orbit save, a silent route write, a reset), skipped while Settings
   is open (the exit's new owner prepares its own). The store's exact change keys are the delta it needs. The engine
   route's two calls, which fired on every widget's write and missed orbit saves, are gone. Guards:
   `tests/test_visualizer_prepared_steps.py` (an orbit save, then a click that resolves nothing on the GUI thread),
   with a control.
2. **The Settings exit compares only the changed slices.** `sliced_roots.keys_of_changed_slices` names the keys of the
   slices whose object differs between two stored sections; `settings_live_apply._changed_leaves` compares only
   those, and which mode a leaf belongs to is `visualizer_setting_slice`'s answer (plus `preset_<mode>`), not a second
   prefix scan. Same classification. Guards: `tests/test_settings_exit_compare_slices.py` (a counted compare, the
   agreement with the prefixes, the same plan as over every leaf), with a control.
3. **The engine's settings route publishes the overlays only when their inputs changed.** Every input the overlays
   publish (their options, the mode, its preset index, the references) is in the shared slice, so
   `apply_live_expanded_overlays(unless_unchanged=True)` skips a write that kept that slice's object (an orbit save, a
   look edit). The close and a takeover still publish unconditionally. Guards: `test_settings_live_apply_l2b_manager.py`
   (the skip, with a control, and the shared-slice membership) and `test_expanded_display_style_switch.py`.
4. **Not built: the payload is small.** `VIS_SET_MODE`'s payload pickles in under 0.25 ms for every mode but Neon Lake
   (its terrain: 354 KiB, 0.78 ms), measured 20 Dec over each mode's first preset. A smaller payload would save
   less than a millisecond on one mode's click and change the worker's activation input, so it is not worth it.

Not without the operator's word: an in-place logical, source or technical delta; a preset step without its
activation; Settings edits live while Settings is open, or a delta in place of the exit's renewal.
### 3. Immutable stored values

Store settings as frozen structures: mapping proxies over tuples and frozen dataclasses. Two things follow:

- identity means equality, which today rests on a convention (`JsonSettingsStore.peek`: never changed in place);
- memos and readers need no defensive deep copies.

The canonical-output memo, the prepared steps and the activation memo all copy today to stay poison-proof. A large
share of a click's remaining cost is those copies.

Proof: a mutation of anything a reader receives raises, store-wide.

**Built (19 Dec).** One owner, `core/settings/stored_values.py`, holds the frozen types and the two conversions:
- `FrozenDict` and `FrozenList` are `dict` and `list` subclasses whose every mutator raises `StoredValueReadOnly` (a
  `TypeError` naming `thaw`). Being subclasses, they compare equal to plain values, serialise to JSON as they are,
  pass `isinstance` checks and pickle. `copy.copy` gives a plain shallow copy and `copy.deepcopy` a plain deep one.
- `freeze(value)` returns the frozen form, a frozen value itself unchanged; `thaw(value)` returns a plain deep copy for
  a caller that edits.

The store holds frozen values only: a load freezes what it reads, and `setValue`, `replace_all` and `update_metadata`
freeze what they keep (`share_unchanged` builds frozen containers and still shares unchanged parts). Every reader
receives the stored object itself, with no copy:
- `JsonSettingsStore.value` and `peek`;
- `SettingsManager.get` and its cache; a canonical default is frozen once per key (`frozen_canonical_default`), where
  every read of a nested key used to deep-copy its default even when a value was stored;
- change listeners: the stored root itself (`_store_widgets_root_locked` returns it), and any other published value
  frozen once.

A caller that edits a value it read takes `thaw()` of it, or a shallow `dict()` when it only assigns top-level entries;
`get_widgets_map` is the thawed root. A mutation in place raises at the line that does it. Exact type checks that meant
"a stored mapping" became `isinstance` checks, and `same_stored_value` treats a frozen value and its plain form as the
same type.

A settings function that repairs or edits a value, whatever its name, never changes its argument: it works on its own
copy and returns the result, and its callers use what it returns, so no caller has to know whether the value it holds is
stored. A repair returns the repaired value or None when nothing needed repair (the capability normalisers,
`ensure_recovery_transition_activated`), a refused edit or one with nothing to do returns None
(`apply_transition_menu_selection`, `apply_layout_slot`, `save_layout_slot`, `restore_visualizer_snapshot`,
`fold_paused_opacity_in_section`). The Settings dialog's bucket setters (`set_single_open_bucket_state`,
`set_active_widget_bucket_path`) return the new map, which the tab keeps (19 Dec: these five changed their argument in
place on a caller's working copy; the Auditor's call was copy-and-return, so the guard names no edit of a caller's
copy).

The guard test `test_settings_edits_never_change_their_argument.py` finds these functions by what their code does, not
by a name pattern. `tests/_settings_argument_writes.py` follows each parameter that can take a settings value (a
mapping, a list, or an unannotated, `Any` or `object` one) of every public `core/settings` function through its body and
the settings functions it calls, private helpers, nested functions and lambdas included (a nested function or lambda
with its parameters bound at each call, or to what the call it is handed to holds):
- none writes into such an argument;
- each that edits its own copy of one (an editor: a `thaw`, or a shallow copy whose top level it changes) is also
  called with a frozen input that needs the edit.

A parameter changed in place by contract is named with its reason, only for true caller-owned scratch that cannot
reasonably return (the entry must name a parameter the function writes into): the migrations' failure lists, a preset
file's payload (the repair tool patches it on purpose), and `write_back_store_values`' manager (a store, not a value). A
write into the function's own copy that the walk cannot see as one carries `# own copy: <why>` on its line. The negative
controls: a transition normaliser with its copy taken away raises on a frozen value, and functions no name pattern
listed (`sync_`, `prune_`, `migrate_`), writing directly, into a value inside a shallow copy, through a private helper,
a closure, a lambda (handed to `map` or bound to a name) or an augmented assignment (a list's `+=`, a dict's `|=`), are
found as writers or editors; the closure control has the old `assign` shape of `normalize_sst_snapshot`. The broadened
guard found one writer, `normalize_sst_snapshot`, in two places: it folded the retired Paused Opacity into the
snapshot's own `accessibility` section, and a dotted key (`accessibility.dimming.enabled`) after its nested section was
written into the snapshot's own section (Auditor, 19 Dec). A frozen snapshot raised at either; a plain one was changed
in the caller's data. It now folds a thaw, and a dotted key writes only into a section the function built (a snapshot's
section is copied before the first dotted key lands in it).

*Scope:* the guard covers module-level functions. Class methods are not walked yet: about 80 public methods of 28
`core/settings` classes (19 Dec) take a value a stored one could be, among them `SettingsManager`'s and
`JsonSettingsStore`'s, the spec controls' `admit`/`coerce` and the models' `from_mapping`. A stored value one of them
changed in place would raise at that line (every reader is handed the frozen value,
`test_settings_stored_values_frozen.py`), and the frozen-store tests of the seams that call them run several, but
nothing reads their sources.

The saver's two transition seams run against a real store over a copy of the frozen saver profile
(`test_transition_choices_on_a_frozen_store.py`): the context menu's choice (concrete, Random, a refused deactivated
one) and the C key's cycle, including the fallback whose recovery repair is written once and whose selection reads the
repaired value back.

The normaliser and its memos share frozen values instead of copying them:
- a whole pass freezes the model's nested values as it builds the section (in place of the deep copy it made);
- the canonical-output memo keeps the frozen output (one top level over values already frozen) and a hit hands out a
  new top level over them, so a caller may assign entries but changes a nested value only through `thaw`;
- the write pair the store derives from is the frozen output, not a deep copy;
- the prepared steps and the activation memo resolve from the stored, frozen section and Custom cache, not from copies;
- the display manager's snapshot of the section is a top level of its own over the same frozen values.

Every whole-section copy left the cost contracts (proposal 10's table): each `section_copies` line is now 0, guarded by
a second mutation control (one more copy of the section at the `widgets` store write) on every path. The counters
count `thaw` as a copy.

Deleted with it:
- `SettingsManager._plain_copy` and `_PLAIN_SCALARS`, and `_published_widgets` (the listener copy of the root);
- the per-read copy in `get` and in `_StateSnapshot`, the memo's private and handed-out deep copies, the write pair's
  deep copy, the step resolver's deep copy of its input, the preset persistence's four notice copies, the view write's
  copies, the reset's preserved-value copies and the Visualizers tab save's copy of the whole widgets root.

The tests are `tests/test_settings_stored_values_frozen.py`: every value a reader receives, store-wide (each key through
`get`, `value` and `peek`, the structured roots' children and the metadata), raises on every mutator; a reader gets the
stored object and a write replaces it; listeners receive frozen values; the frozen types behave as plain values
elsewhere (equality, JSON, pickle, copies); a write shares unchanged parts and freezes the rest. The negative control,
run: a store that keeps plain values lets a reader change the stored value through what it was handed. The memo's
poison test and the structural-sharing tests now assert the refusal and the sharing.

### 4. One model per mode

Replace the flat model with one typed model per mode plus a shared one. The engine worker needs only the active mode's
kwargs, so the activation builds one small model, and pickles and `asdict` copies shrink with it. A primitive's new
controls add fields to one mode's model, not to a class every mode pays for.

**Design (19 Dec, from the code; built with proposal 1).** `SpotifyVisualizerSettings` is one dataclass of every
mode's fields. `from_mapping` and `to_dict` walk all of them, and `asdict(model)` is the activation's `logical_kwargs`
(`display_manager`, `visualizer_host_binding`, `feature_replay`). Its slice keys are already declared almost whole by
the mode specs (`visualizer_mode_settings`):
- Oscilloscope, Extruded Bubble and Waveform Ribbon are fully declared;
- Bubble and Sphere are fully declared but for one key each (the gradient semantics stamp; the analysis notches);
- Spectrum, Extruded Spectrum and Neon Lake are fully declared but for their Spectrum source profile (8-11 keys), plus
  Neon Lake's terrain and shaper;
- DevCurve has 37 hand-written layer keys.

*Models from the root's registry.* `core/settings/models/` gets one shared model (the 20 shared keys and the derived
active-mode values: `bar_count`, the technical gains, the shared bar appearance and the rainbow, read from the active
slice through the existing `resolve_*` rules) and one model per mode. Each mode model's fields are its slice's keys:
the spec controls' `coerce`/`admit` plus the hand rules moved from today's `__post_init__` to the mode that owns them
(DevCurve's layer defaults, ranks and outline clamps; Sphere's notches; the Spectrum source profile for Spectrum,
Extruded Spectrum and Neon Lake; Neon Lake's terrain and shaper; Bubble's stamp; the per-mode technical families).

The root declaration names the model of each slice (`SlicedRoot.slice_model`), so the mechanism builds and serialises
a slice without knowing the mode. A mode model's `from_slice(slice, shared)` and `to_slice()` are the slice
normaliser. The whole-section normaliser joins the shared model and every mode model; it runs at load, import and reset
only.

*The activation builds what it draws.* `resolve_visualizer_mode_activation` and the prepared steps build the shared
model, the active mode's model and its lenders' models (through the lenders' own active presets, as
`apply_lender_presets_to_config` resolves today), not nine. `logical_kwargs` becomes the composite's `kwargs()`: the
shared values, the active mode's slice, the lender values it reads and the derived active values. The native core's
inputs (the record, the settings JSON, the card, the blocks) are built from those same names, so the named L digests
must not move: that is the behaviour proof. The 20 call sites of the flat model take the composite (`shared`,
`mode(mode_id)`, `kwargs()`): the runtime, presentation, Studio, preset and replay readers. The flat class,
`_build_constructor_kwargs_from_mode_state`, the cross-mode serialiser tables and the whole-model `asdict` copies are
deleted, not kept beside it.

*Cost contracts and controls (proposal 10, both proposals).*
- New counters: slice passes per slice id and model builds per model kind. Whole passes stay counted.
- After the build, no click or edit path pays a whole pass. A preset step or a mode's Settings, Studio or view edit
  pays at most one pass of its own slice and one of the shared slice; a mode step pays the target slice.
- Model builds are of the shared and the active (and lender) models only; `asdict` counts the small models.
- Each lowered line keeps its controls (one more whole pass; one more copy). It also gains a third: one more pass of a
  slice the path does not own fails it.

*The reactivity gate.* Each code step runs the scoped L check (one admitted window per mode) of the modes it reaches.
The storage split (proposal 1) and the model split (proposal 4) reach every mode, so each runs all nine. A mode's
`--full` set runs only where a scoped window cannot answer. Oscilloscope's and Bubble's stores compare again
(re-admitted; both the same as the store at step 2, 19 Dec). Sphere is unprotected by decision: it is covered by the
canonical-output harness and its tests, and each commit names that coverage.

*Steps, each its own commit set and gate.*
1. The root declaration, the partition test and the `SlicedSection` in the store (identity and sharing tests). Built
   19 Dec: proposal 1's "Step 1 built".
2. The mode models and the slice normaliser, proved equal to the whole normaliser on every frozen fixture. Built 19 Dec:
   proposal 1's "Step 2 built".
3. The write path, memos, prepared steps and activation on slices; the flat model and the whole-section memo deleted;
   the contracts lowered with their controls. Built 19 Dec: proposal 1's "Step 3 built".

### 5. Migrations at load only

`_normalize_visualizer_section_whole` runs about twelve migration passes on every normalisation, click paths included.
Run them once when a profile, an import or a preset file is loaded, and stamp the schema version. Then a hot path never
meets a legacy key, and a stray one is refused rather than migrated quietly.

**Built (19 Dec).** One owner, `core/settings/visualizer_migrations.py`, holds the order of every forward migration of
Visualizer input. The bridges themselves stay where `Docs/Architecture/Persisted_Input_Compatibility.md` lists them;
the owner is the only caller. Its entry points run only where input enters:

| Input | Seam |
| --- | --- |
| a stored profile's section and Custom cache | `SettingsManager._migrate_visualizer_inputs_before_defaults`, every load, before the defaults merge |
| an SST import (its preview and category list too) | `normalize_sst_snapshot` |
| a preset file (curated, snapshot override, saved, imported) | `resolve_preset_payload_settings` |
| frozen test and tool fixtures | `frozen_visualizer_settings` (tests), `load_frozen` (`tools/freeze_visualizer_settings.py`) |
| the reactivity stores' settings fixtures | `load_settings_fixture` (`tools/visualizer_replay/reactivity_settings.py`) |

`migrate_visualizer_section` runs, in order:
1. the profile-only, schema-gated repairs (with the stored schema version; other inputs pass none):
   - the schema-10 Extruded profile (below 11);
   - Neon Lake's catalogue selection (below 12);
2. `enabled_modes` -> `mode_activation`;
3. the Sphere finish and response-control renames;
4. Extruded Bubble's Flicker -> Shimmer;
5. the retired keys and modes, the old card-growth keys among them;
6. Neon Lake's retired surface styles;
7. the shared technical keys (dropped), then the shared bar and ghost keys (promoted into each mode's own);
8. Bubble's gradient labels into the current semantics, stamped with its version;
9. last, the lender promotion, which resolves a lender's preset from the migrated section.

`migrate_visualizer_custom_cache` does the same for each Custom entry, after dropping retired modes and folding the flat
`mode.leaf` shape. `migrate_preset_section` runs a preset's own older shapes first (Spectrum's render mode and colours,
the shared Rainbow keys, doubled prefixes), then the section migration.

The hot path migrates nothing. That is `normalize_visualizer_section_mapping`, `normalize_visualizer_mode_payload`,
`normalize_visualizer_custom_snapshot_cache`, `restore_visualizer_snapshot` and
`SpotifyVisualizerSettings.from_mapping`. A whole pass (memo misses only) and a snapshot restore refuse their input with
`LegacyVisualizerInput` (a `ValueError`) when it holds anything a migration reads:
- a key: a retired key or prefix, the shared keys, the old Sphere and Flicker names, `enabled_modes`;
- a value: a retired mode, an old Neon Lake surface style or Sphere material name, or a Bubble gradient version older
  than the current.

A key no migration knows is still dropped, as before: it carries nothing to lose. The check costs a set intersection
and one scan of the keys, about 0.1 ms beside the pass's 8 ms; the migrations it replaces cost about 0.2 ms per pass.

The load migration runs at every load, saver launches included, not only when the schema advances. Retiring a key is
one line in the owner, with no schema bump to remember: a stored key the owner does not migrate at load would otherwise
be refused at the first click. The schema version (14) still gates the one whole normalisation of a profile whose schema
advanced.

Its cost, measured on the nine frozen profiles (evidence `settings/migrations_at_load/20261219_load_migration_cost`):
- on a current profile, what every later load pays: 0.7-1.7 ms of an 11-16 ms load. It was 1.9-2.9 ms until the seam
  read the stored section and Custom cache without copying them (`peek`; the owner never changes its input, tested on
  every frozen and legacy input);
- on a profile that still needs migrating: 3-8 ms once, then it is current;
- the first load of a process: about 40 ms in all, imports and first-use caches included.

The cost contract `load_migration_current` (`tests/test_settings_visualizer_route_write_cost.py`) holds it on every
frozen profile: no whole pass, no model build, no section copy, no write. Its mutation controls are a migration that
grew one normalisation, and the copying read the seam used before. Both break it.

There is never a session on unmigrated data. Left in the live section, old input would make every widgets write (any
widget's Save), every Studio and preset click and the saver's Visualizer refuse the whole section. So what no migration
consumes is quarantined:
- an old key no migration reads;
- the stored keys owned by a skipped step. A step that refuses its data (a `TypeError` or `ValueError`) is skipped at
  once. A step failing for another reason (an import, a catalogue not ready) is retried once, in process, and skipped
  if it fails again. The later steps still run, so only that step's keys are set aside;
- a Custom-cache entry too malformed to migrate. The other entries load. A cache whose migration fails twice is set
  aside whole.

The seam moves these out of the live data into the Visualizer quarantine, a list in the profile's metadata that the live
path never reads. Each record holds its time, the schema, the failed steps, and the section's and Custom cache's keys
with their values. A record with the same content as one already kept moves to the newest place instead of adding
another. The newest five are kept, so a build beside this one that writes old keys again cannot grow the list without
end. The rest of the profile loads. The next Settings open tells the user once, in a warning popup titled "Old
Visualizer Settings Set Aside" (`SettingsManager.take_visualizer_quarantine_notice` clears it). New input set aside
later is told again; the same input is not.

A skipped step that owns no stored key (the lender promotion, a schema-gated repair) leaves a valid section, and the
session runs, logged with `logger.exception`. The schema is not stamped by any write this session, so the step runs
again at the next load. The defaults merge still fills everything, the keys the step would have produced included. The
keys it fills there are recorded with their values (`visualizer_migration_pending`). For the Custom cache, each entry's
missing owned keys are recorded, which a Custom write materialises. At the next load a recorded key that still holds
that value goes back to missing before the rerun, so the rerun produces it; a key the user changed is kept. If the step
fails again, the keys come back as stored and the record stays: a load that changes nothing writes nothing, saver
launches included. A reset to defaults clears the record.

A known edge: a user value set during that one held session equal to the value the defaults filled cannot be told apart
from it. If the step later succeeds, the promoted value replaces it.

The tests use a deliberately unmigratable key, a refusing step, a step failing once (retried) and twice (set aside,
then any widget's Save, the saver's activation and normalisation all work), a step owning no stored key (the session
runs, the rerun promotes the borrowed values and stamps the schema), a repeated and a new quarantine, and the cap.
Their controls were run, and each fails as it must:
- nothing set aside: a widget's Save refuses the section;
- no in-process retry;
- no record of the merged keys (section or Custom entry): the rerun is pre-empted;
- the dropped keys not restored when the step fails again: every load writes;
- the schema stamped by a write: the step never reruns;
- no dedupe;
- no cap.

An SST file's flat dotted form (`widgets.spotify_visualizer.<leaf>`) is folded into its widget's section (a nested value
wins) before the section migration, so it migrates like the nested form.

Deleted with it:
- every migration call in `_normalize_visualizer_section_whole` and `from_mapping`;
- the migrations inside `_ensure_widgets_defaults`;
- the defaults merge's skip list (the Bubble version is stamped before the merge);
- the strips in the activation resolver, the Custom snapshot builder and restore, and the Settings tab's live config;
- the visualizer strip in `validate_and_repair`;
- the empty alias migration, the unused `migrate_legacy_global_technical_keys` and `strip_legacy_global_visual_keys`;
- the mode payload's pops of keys no output holds;
- the model's per-read Bubble semantics and its overlay pre-step.

Three behaviour changes, all toward the bridges' stated intent:
- **The rename bridges now run before the defaults merge.** A profile load used to merge the defaults first, so a stored
  old Sphere material, the old Sphere response controls, Extruded Bubble's Flicker (on a profile at schema 13 or
  later) or the shared bar colours met a defaulted current key and were dropped (SideDefects, 19 Dec). Now they are
  kept.
- **Bubble's labels are migrated once.** A hot-path input without a version reads as current; it used to be converted
  on every whole pass.
- **The lender promotion is a load step.** A partial hot-path input without a borrowing mode's own keys (a tool's
  overlay, a test's few keys) now gets their canonical defaults. It used to get the lender's curated preset values,
  which made the result depend on a mutable preset. Product sections are complete after the load's defaults merge, so
  no product path changes.

The tests are `tests/test_visualizer_migrations_at_load.py`; the bridges' own tests that fed old input to the hot path
now call the owner and assert the refusal. They cover:
- each seam migrating old input: a raw old profile in a temporary profile folder (at the current schema), an SST file,
  and a synthetic preset payload;
- every key the refusal knows being consumed by the owner;
- the refusal, key by key and value by value;
- idempotence: a second load writes nothing.

The negative controls, run:
- the hot path without the refusal passes every legacy input without an error;
- a profile load without the owner's call leaves the old keys stored, and the next whole pass refuses them.

The frozen fixtures resolve to the same canonical sections as before, all nine modes key for key. This was compared
against the pre-change checkout by `control_old_vs_new.py` (evidence `settings/migrations_at_load`). On that checkout
the old profile lost its Sphere material and Flicker values to the defaults, and the hot path accepted the raw
section.

### 6. One control registry generates everything

The 3D quality-feature registry (`core/settings/scene3d_quality_features.py`) shows the pattern. Each control is
declared once: its key, scope (mode, shared, display), default, coercion, dependencies and UI row. From that declaration
come:

- the normaliser;
- the Settings and Studio rows;
- the reactivity digest's names;
- Custom and preset membership.

A new primitive then adds declarations instead of hand-wiring six places, and a test can check that every stored key
has exactly one declaration.

**Built 20 Dec (checked against the code first, the Opus helper's map, lead-read).** Most of it already existed: a
per-mode control is two declarations, its value in `default_settings.py` and its control in
`visualizer_mode_settings.py`'s spec, from which the model's fields and admission, the normaliser, the Settings and
Studio rows, the appliers, Custom and preset membership and the `Needs` gating are generated. Its renderer sites (the
uniform mapping and the shader) are the renderer's own, and no registry generates them. One claim above was wrong: the
reactivity digest's names are the renderer's uniform names and block layouts, not settings declarations. Generating them
from a registry would move every digest, so they stay with the renderer. The remainder is built, one owner per rule,
with no stored key renamed and nothing the core receives changed:

- `tests/test_settings_one_declaration.py`, from the canonical defaults only (never presets, never the operator's
  Custom). Every `widgets.spotify_visualizer` key is declared once, by a spec control, a model's own rule or stamp, or
  the shared model, in the key's own slice. Every Custom row key is one of its model's own rules. The technical and
  shared bar members are stored as their canonical defaults' types. Every `scene3d` key is one tier or one admitted
  feature key.
- `TECHNICAL_STORED_TYPES` (`models/visualizer/_mode_model.py`) derives the technical members' types from the
  contract's `PER_MODE_BASELINE_KEYS`. The types are the same.
- A 3D quality feature's host attribute is installed by one loop over the registry
  (`config_applier.install_scene3d_quality_features`, which the Extruded Bubble Studio adapter calls too). Its off value
  and host form are the feature's own (`QualityFeature.off`, `host_value`). Each mode's carry rule into its frame
  parameters is unchanged (Extruded Bubble's only while on, Waveform's always), because those rules shape what the
  reactivity digests read.
- The preset key filter (`visualizer_presets._is_key_for_mode`) asks `visualizer_setting_slice`, the one owner of
  "which mode owns a key", instead of scanning prefixes itself.

Side defects fixed alongside: the Extruded Bubble frame runtime read six keys with fallbacks of its own (decay 0.0
against the canonical 0.4); it now reads them as installed frames carry them, so a missing key fails loudly. The
contract's `build_visualizer_mode_kwargs` and `resolve_visualizer_baselines` had no caller outside tests and are
deleted, with the tests that only kept them alive (the retired shared technical keys are stripped at load, which
`strip_legacy_global_technical_keys` owns). `tests/test_s_hotkey_workflow.py` writes its profile under `tmp_path`;
it had left one under `tests_tmp_appdata/` on every run.

### 7. No Python worker threads for CPU work in the GUI process

Measured 19 Dec: the preset steps' preparation job (~50 ms of pure Python on a COMPUTE thread) ran beside the apply's
GUI work in every click. The GUI thread waited at each GIL reacquisition, about 5 ms each time a CPU-bound thread runs,
which is the convoy effect. That was R-104's lesson for feeds as well. The settle wait reduces the overlap but not the
convoy.

CPU-heavy settings work belongs in a process: the engine worker already holds each mode's logical state, and could
resolve a mode's activation from the stored slice it is sent. Otherwise make the work small enough (1-5) not to need a
thread.

### 8. No disk on the GUI thread

Settings `sync()`, preset file checks (`get_preset_file_path` → `is_file`), shader pack reads and folder resolution all
ran on the GUI thread until each was found in a stall stack. Give every file read and write in settings and presets
one owner off the GUI thread (the ordered writer for writes; a catalogue loaded at startup and on change for reads),
and add a test that fails when the settings package touches the file system from the GUI thread.

**Built (19 Dec).** The call sites were surveyed with every file-system entry point watched on the GUI thread. The
paths watched: the saver's clicks, a display move's Save, Settings opening a mode page, and Settings and Studio edits.
Where each one moved:

| GUI-thread call site (before) | When | Now |
| --- | --- | --- |
| `get_preset_file_path` -> `is_file`, from `resolve_visualizer_activation_payload` | every cold preset or mode activation | the catalogue's record of the file it loaded, no disk check |
| the same, from the activation memo's `_with_current_preset_path` | every mode click, prepared ones too | removed: the path is fixed while the catalogue token is |
| `reload_presets_if_changed` -> `_folder_state` (list and stat the folder) | Settings or the Studio opening a mode | `check_presets_on_disk` on the catalogue's disk owner; the slider shows a reload when told |
| `_presets_root` -> `Path(__file__).resolve()`, and the shared tree's `is_dir` in frozen builds | every preset folder lookup | root resolved once at import; a shared tree found stays found |
| settings writes (`sync`) | every write | already the ordered writer's; unchanged |

A page whose mode changed on disk while the process ran now opens on the catalogue loaded and follows the reload a
moment later, its slider on the stored preset found again by identity (it opened on the new catalogue before;
`tests/test_visualizer_preset_references.py` waits for the owner). Because a preset's path is the catalogue's record, a
file moved or removed since the load is found by the writer: Save To Preset raises `PresetFileMissing` (a
`FileNotFoundError`; read-only stays `PresetFileReadOnly`), and the Studio shows **Preset File Missing** with the path,
never a traceback (`preset_file_state` tells the prompts missing from read-only).

Every mode's catalogue is already read at startup: the settings load resolves every mode's preset index, about 0.7 s
for nine modes, before any window. The canonicaliser's catalogue key (`catalogue_state`) reads only the lists already
loaded (an unread mode answers its Custom-only seed), so a process that resolves one mode, like the engine worker's
first configure, reads that mode alone. A reload replaces a list rather than
re-seeding it, so no later path reads a catalogue for the first time.

The settings package's disk owner is one daemon thread, `core/settings/disk_owner.py` (`DISK_OWNER`,
"SRPSSSettingsDisk"); settings writes stay the ordered writer's. It runs, in order:
- the catalogue's folder checks and the reloads they find. A list it replaces is a new object, so every memo keyed by
  `catalogue_token` misses;
- the explicit file actions behind dialogs (`run_file_action`, or `@file_action` on the function): Save To Preset
  (`save_changes_to_preset`) and its overwrite check (`preset_file_state`), Save Preset As
  (`write_new_preset_file`, the preset row's default name and the saved file's slot), the preset row's reload,
  settings export, import, its chooser and preview (`sst_io`), preset export and import
  (`visualizer_preset_transfer`).

A file action asked from the GUI thread runs on the owner while the GUI thread waits in a local event loop, behind an
invisible application-modal guard window (transparent, passing input through, one pixel). The owner tells the loop on
completion and the dialog continues with the action's result, or its exception, so errors show as before and nothing
is lost. From any other thread an action runs where it is asked. Qt's own modality does the holding: input to every
other window, windows opened during the wait included, is dropped (a double-click on Save saves once; nothing is
queued or replayed), and a blocked window's close (Alt+F4, the title bar) is refused, not deferred. A hand-made input
filter before it (19 Dec) deferred real window-system input to after the wait and missed windows opened during it.
Queued calls and timers run (a queued settings change applies: an action touches files, never the store). After 10 s it
logs and shows Settings' **Still Working** notice instead of holding input silently; after the application quit it
sleeps on the completion in short steps. No timer or animation callback may run a file action (the close-flush finding
below). An in-app save updates the catalogue on the owner before the dialog continues: Save To Preset replaces its
preset, Save Preset As reloads its mode, so a mode opened right after shows the saved preset, not only after a folder
check.

The startup load stays synchronous on the main thread: the store's construction, the first catalogue reads and a frozen
build's first copy of the shared preset tree all run before any window shows. Settings' close flush stays a bounded
wait on the ordered writer (2 s; the writer writes, the GUI thread touches no file): a local event loop there would run
inside the close fade's animation callback, and that stopped every later animation of the process
(`tests/test_settings_window_motion.py` caught it, 19 Dec). Log records are written by the logging handlers on the
thread that logs them, GUI included; that is the log owner's rule, not the settings package's.

The test is `tests/test_settings_no_disk_on_gui_thread.py`, with `tests/_gui_thread_disk_watch.py` (`os.access` is
watched too, and the preset row's own module for Save Preset As). Its negative controls:
- the former folder check and the former `is_file` lookup are both caught on the GUI thread;
- every file action run in place on the GUI thread (no owner to hand it to) is caught;
- a worker thread's reads are not;
- a save whose catalogue update is removed leaves a mode reopened after it without the saved preset.

### 9. SMP gets its own root

When SMP is admitted, give it its own settings root, canonical owner, slices and registry entries from the start,
never keys inside the Visualizer section. It inherits proposals 1-8 instead of retrofitting them.

**The deferral stays clean (operator, 19 Dec: SMP is far away, "no frankenstein"):** proposals 1, 4 and 6 are built
with the owner root as data, not as the Visualizer section hard-wired: a slice belongs to a named root, a per-mode
model to its root's registry, and a registry declaration names its root and scope. The Visualizer is then the first
root, and SMP's admission adds a root declaration and its controls, with no rework of 1-8. Nothing for SMP is added
before its admission: no key, stub, placeholder root or flag (additive debt). Each of 1, 4 and 6 is audited for one
thing beside its own proof: no Visualizer-only assumption in the mechanism itself.

### 10. Cost contracts as tests

`tests/test_settings_visualizer_route_write_cost.py` counts whole passes per click. Grow it into a declared cost
contract per hot path: a route write, a preset step, a mode step, a Studio edit, a Settings edit. Each names its
allowed passes, model builds and deep copies, counted rather than timed. A new path that pays the whole section
then fails a test instead of an operator run.

**Built (19 Dec).** `CONTRACTS` in that file, counted by `tests/_settings_cost_counters.py`. The counts are:
- whole-section normalisations, and of them the passes that rebuild and the canonicaliser's remembered answers;
- `SpotifyVisualizerSettings` builds;
- whole-model `asdict` copies;
- deep copies of a whole section (`copy.deepcopy`, `stored_values.thaw`).

Each line is a ceiling at the 19 Dec count. Normalisations are the stable count: which of them the memo answers
depends on what ran before. Every path runs once before it is counted, on fresh default stores. The click paths are
the display manager's own `_request_quick_*` with the owner's completion; the worker's preparation is not counted.

| Path | Norm. | Passes | Models | `asdict` | Copies |
| --- | --- | --- | --- | --- | --- |
| Route write (a display move's Save) | 0 | 0 | 0 | 0 | 0 |
| Preset step, prepared (onto or off Custom too) | 0 | 0 | 0 | 2 | 0 |
| Preset step, prepared, a mode's first (no Custom snapshot yet) | 1 | 0 | 0 | 2 | 0 |
| Preset step, cold (first click, Select Preset) | 2 | 1 | 2 | 2 | 0 |
| Preset step, cold, onto Custom | 3 | 1 | 2 | 2 | 0 |
| Preset step, cold, off Custom | 5 | 2 | 3 | 2 | 0 |
| Mode step, prepared | 1 | 1 | 1 | 2 | 0 |
| Mode step, cold | 3 | 3 | 4 | 2 | 0 |
| Studio body edit on Custom | 1 | 1 | 1 | 0 | 0 |
| Studio lens edit (view keys only) | 0 | 0 | 0 | 0 | 0 |
| Settings edit (the Visualizers tab's save) | 1 | 1 | 1 | 0 | 0 |

Each contract has two mutation controls: one more whole pass, or one more copy of the section, at the `widgets` store
write fails it. The copies went to 0 with proposal 3. What the counts show
for the next steps:
- the prepared mode step's one pass is the completion's store write of `mode`, which is not key-local (proposal 2);
- a Custom snapshot the normaliser returned is a remembered answer when it comes back (`_CANONICAL_PAYLOADS`, two per
  mode, apart from the sections; 19 Dec): a mode's first prepared step no longer pays a pass and a model build at the
  click for the snapshot its preparation seeded, and the cold steps onto and off Custom pay one pass less (the lines
  above are the lowered ones). The re-checks themselves remain, a comparison and a new top level over frozen values.

**Step 3 (19 Dec): counted per slice.** The counters now count sections asked of the slice memo (`SliceMemo.slices`,
the stable count), passes of the shared slice, of the path's own mode slice and of any other mode's slice, composite
`VisualizerSettings` builds, their `kwargs()` copies and deep copies of a whole section. The lowered ceilings:

| Path | Asked | Shared | Own | Other | Models | `kwargs()` | Copies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Route write (a display move's Save) | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| Preset step, prepared (onto or off Custom too) | 2 | 0 | 0 | 0 | 0 | 2 | 0 |
| Preset step, prepared, a mode's first (no Custom snapshot yet) | 3 | 0 | 0 | 0 | 0 | 2 | 0 |
| Preset step, cold (first click, Select Preset) | 5 | 0 | 1 | 0 | 1 | 2 | 0 |
| Preset step, cold, onto Custom | 6 | 1 | 1 | 0 | 1 | 2 | 0 |
| Preset step, cold, off Custom | 8 | 0 | 0 | 0 | 1 | 2 | 0 |
| Mode step, prepared | 1 | 0 | 0 | 0 | 0 | 2 | 0 |
| Mode step, cold | 4 | 2 | 1 | 0 | 1 | 2 | 0 |
| Studio body edit on Custom | 2 | 0 | 1 | 0 | 0 | 0 | 0 |
| Studio lens edit (view keys only) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Settings edit (the Visualizers tab's save) | 2 | 0 | 1 | 0 | 0 | 0 | 0 |

Each contract has four controls, each installed at the `widgets` store write: one more pass of the shared slice; one
more pass of a mode slice the write is not for; one more copy of the section; and a slice memo that remembers nothing.
Some click of each path breaks its contract under each control (a ceiling is the most a click of the path pays, and
which clicks pay it depends on what the memo holds). The route write's controls for the counts beside the passes (one
more composite build, `kwargs()` copy or section copy) stay. The worker's preparation is still not counted.

## Suggested order

1. **Proposal 10 first:** cheap, and it pins today's gains.
2. **Then 5 and 8:** small and local.
3. **Then 3:** it removes the copies the memos rely on (built 19 Dec).
4. **Then 1 with 4:** the structural change, proved slice by slice.
5. **Then 2 and 6.**
6. **Proposal 9** waits for SMP's admission.
7. **Proposal 7** becomes moot once 1-4 make the work small. If it is still needed then, it moves the resolution into
   the engine worker.

## The reactivity stores as the gate (19 Dec)

The named L digests (Fast_Reactivity_Baselines 11.2) key on what the native core is given: the record's fields, the
settings JSON's keys, the card's keys and each block's members. None of those is a stored setting name, so restructuring
storage (per-mode slices, immutable values, one model per mode) moves no digest while the core's inputs stay the same.
That makes the L compares the rework's behaviour proof, and a moved column is a behaviour change to explain, never a
re-baseline. **Fast, not full (operator, 19 Dec: "No 30-40 minute proof runs unless absolutely needed, this is FAST
reactivity checking"):** a step runs the scoped check of the modes its change reaches (one 30-60 s window or branch per
mode, the tool's own scoped command, `--window`/`--role`; minutes in all), not every run of every mode. A mode's full
set (`--full`, about 15 minutes for Extruded Bubble) runs only where a change is risky for that mode (the storage split
of proposal 1, a mode's own model in proposal 4) or at the merge of the largest batch; every mode's full set together
(30-40 minutes) only when nothing smaller can answer, named as such in the commit. Two things follow. The stores' frozen
fixtures are stored-section mappings, so they load through the rework's load-time migration (proposal 5) and double as
its tests. And a step that renames a member the core receives shows as a missing name in that column: rename only with a
deliberate, named re-capture. Convert the remaining modes to named digests before the rework starts (the plan's
re-baseline step).
