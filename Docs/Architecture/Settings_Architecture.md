# Settings architecture

The binding contract for how settings are stored, read, changed and drawn from. Read it before touching
`core/settings/`, a settings write or read on a click, edit or activation path, or a new setting. It states the rules,
who owns each and the test that holds it. Files on disk and editing-path memory are owned by [Settings bucket
persistence](Settings_Bucket_Persistence_Contract.md), old input by [Persisted input](Persisted_Input_Compatibility.md),
default values by the [Defaults guide](../Guides/Defaults_Guide.md), and what a Settings session does to the running
displays by `Spec.md`, Lifecycle, and `Docs/Contracts.md`, Physical presentation.

## Why these rules exist

Every Visualizer change once went through one flat section of every mode's keys: normalised, rebuilt into one model and
deep-copied for safety, on the GUI thread, beside render threads that multiply each GIL hand-off. A preset click froze
both displays for 105-145 ms. The cost was fixed on one path (R-212), then on another (R-216), and the next path nobody
had looked at paid it again, five times a click (R-308). **The lesson: fix the shape, never the path.** The same root
cause, two places that each believe they own a value, gave the older faults: presets merged with leftovers (R-04, R-06),
keys dropped by one hand-wired layer of five (R-13), stale values copied into Custom (R-58), presets renumbered under a
stored index (R-190) and a preset file overwritten by another mode (R-174). How it was built and what was rejected:
[the 19-20 December record](../Historical_Work/Settings_Architecture_For_Growth.md).

## The chain

```text
SettingsManager             meaning, normalisation, one publication for each real change
-> JsonSettingsStore        the one in-memory state: frozen values, slices, revision, change set
-> OrderedSettingsPersistence   the one writer thread: owner files, crash-safe commits
```

No second store, cache, model, writer or notifier beside it. A change that needs one is a redesign for the lead.

**What the displays show** is the store's own frozen `widgets` root, asked for each time (`DisplaysLook.widgets` in
`engine/displays_look.py`): no copy, and nobody patches one after a write. Only while the store is ahead of the displays
is the root from before held: a layout that is written, until they show it, and an open Settings session, whose edits
move it on one by one. A write from a click on the displays is shown already and holds nothing.

## The rules

The number is the one code comments cite ("settings proposal 3"). 7 was withdrawn; 9 is the music player's, not built.

| # | Rule | Owner | Held by |
| --- | --- | --- | --- |
| 1 | The Visualizer section is shared keys plus one slice for each mode. A slice nothing changed stays the same object, so a change is normalised, compared and labelled for its own slice only. A mode's keys never depend on another mode's, except the declared borrowed keys. | `core/settings/sliced_roots.py`; `visualizer_mode_registry` (`visualizer_setting_slice`, the one answer to "which mode owns a key"; `get_borrowed_setting_keys`) | `test_settings_sliced_roots.py`, `test_visualizer_slice_memo.py`, `test_visualizer_canonical_outputs.py` |
| 2 | A listener acts on what a write changed (the store's change keys, the slices whose object differs), never on "something was written". | `JsonSettingsStore.change_set` / `observe_changes`; `sliced_roots.keys_of_changed_slices` | `test_settings_exit_compare_slices.py`, `test_visualizer_prepared_steps.py`, `test_settings_unchanged_writes_do_not_publish.py` |
| 3 | A stored value is frozen and handed out without a copy. A caller that edits takes `thaw()` of it, or a shallow `dict()` when it only assigns top-level entries. A settings function returns its result and never changes its argument (the guard walks module-level functions; a class method that breaks this raises on the frozen value). | `core/settings/stored_values.py` | `test_settings_stored_values_frozen.py`, `test_settings_edits_never_change_their_argument.py`, `test_settings_store_structural_sharing.py` |
| 4 | One model for each mode, one shared. An activation builds only the shared model, its own mode's and its lenders'. | `core/settings/models/visualizer/` | `test_visualizer_slice_models.py` |
| 5 | Old input is migrated only where it is loaded, before the defaults merge. For the Visualizer, every other path refuses it (`LegacyVisualizerInput`), and what cannot be migrated is set aside and the user told once, never dropped. | `core/settings/visualizer_migrations.py` | `test_visualizer_migrations_at_load.py` |
| 6 | A stored key has exactly one declaration (the guard covers the Visualizer section, 3D Quality and every widget; a new widget without a spec fails it) and one canonical default. Rows, models, admission, appliers and Custom and preset membership come from it. | the kinds: `controls.py`; the specs: `visualizer_mode_settings.py`, `widget_settings.py` and `feed_settings.py` (on `section_spec.py`), `rendering/transition_settings.py`; `default_settings.py`, `scene3d_quality_features.py` | `test_settings_one_declaration.py`, `test_settings_defaults_completeness.py`, `test_defaults_schema_authority.py` |
| 8 | Once a window shows, the settings package reads and writes no file on the GUI thread. A dialog's file action runs through `run_file_action` / `@file_action`, never from a timer or an animation callback. | `core/settings/disk_owner.py`; writes: `persistence.py` | `test_settings_no_disk_on_gui_thread.py` |
| 10 | Every hot path has a counted cost contract. | `CONTRACTS` in `test_settings_visualizer_route_write_cost.py` | the same file, with its controls |

**Also binding:**

- **A preset or Custom apply replaces, never merges:** `restore_visualizer_snapshot`, never `.update()`. A preset file
  is written only through `visualizer_preset_file.py`, which checks that the target belongs to the mode.
- **A widget's page stores what the user changed, each value under its own key** (`ui/tabs/page_values.py`,
  `WidgetsTab._save_settings_now`; `test_widget_page_writes_what_changed.py`). A stored value it has no control for, one
  written elsewhere meanwhile, and one its control can only show rounded all stay. No page writes a section, and none
  carries values it does not show.
- **Settings starts from what the runtime draws:** the selected preset is resolved by the shared authority before any
  control loads.
- **Every default leaf is classified for the Settings exit** in `engine/settings_live_apply.py`. An unnamed key takes
  the full rebuild on purpose; name its owner instead of living with that (`test_settings_live_every_leaf_l7a.py`).
- **The disk keeps the flat section.** Presets, exports and older builds read it; slices are made in memory at load.
  Stored ids are never renamed.
- **An older version can write the profile too.** Its store flattens every mapping root it does not know into dotted
  keys. A new structured root therefore holds strings, numbers and lists, and a mapping only when none of its own keys
  can hold a dot; anything else is stored as one JSON string, as `appearance.custom` is
  (`test_appearance_conversion.py`, which writes the profile the way an older version does).
- **Loading asks for older theme files at every start,** because they can appear at any time. With nothing new that is
  one listing for each theme folder and no theme file opened, counted by
  `test_a_start_with_nothing_new_opens_no_theme_file` in the same file. What was read is recorded in
  `state/older_themes.json`, which is not a setting.
- **The mechanisms name no consumer.** `sliced_roots`, `stored_values` and the store know no mode and no Visualizer. The
  music player's settings are no root here: its process has [a store of its
  own](../Future_Work/ShittyMusicPlayer/Player_Settings_Store.md), for a reason given there rule by rule, and the app
  gets no key, stub or placeholder for it before.

## Adding or changing something

- **A control on an existing mode:** its canonical default, plus one control in the mode's spec. Nothing else is
  hand-wired; if something else seems to need it, the generator is what to extend. Then every curated preset takes the
  key (`tools/visualizer_preset_repair.py --repair-all`).
- **A setting of a widget** (`core/settings/widget_settings.py`; the Feed cards: `feed_settings.py`): its canonical
  default, plus one control in the spec. The page, what the card reads and what the close of Settings renews come from
  it. Every widget has one ([its parts](../Guides/10_WIDGET_GUIDELINES.md#its-settings-declared-once)).
- **A setting of the music player** (`smp/settings/table.py`): its default in `smp/settings/defaults.py`, plus one
  control in its section, of the same kinds as everybody's. None of it is a key of the app's ([its
  store](../Future_Work/ShittyMusicPlayer/Player_Settings_Store.md)).
- **A setting of a transition** (`rendering/transition_settings.py`): its canonical default, plus one control in its
  spec, of the same kinds as everybody's ([the checklist](../Guides/Transition_Change_Checklist.md)).
- **A page of several stored sections** (Clock, Reddit): one spec for each section, and the further ones stand as rows
  of the first (`Section.sections`). Each shows, reads and stores its own keys alone; what one takes from another is the
  card's to know, never a second stored copy. Each card is on by its own tick alone; what they share stays on the page
  while any of them is on (`while_on`). Where Edit places them together (the clocks: `position_settings_key` of their
  runtime descriptors), the first one's position box says Custom and leads back, and the others' only say so. What cards
  share can be a section without a switch (`feeds`): it is no card, so it has no place, and its rows always stand.
- **Cards under one switch that is no card itself** (Steam's): `shared_switch_section` of their family in
  `widget_family_catalog.py`. A tick writes its own value and no other; whoever asks whether a widget is on
  asks `capability_activation.is_widget_switched_on`, never the stored `enabled`. Whether it also has something to
  show (a feed needs an address or a publisher) is `is_widget_shown`: for whoever makes a card, counts its room or
  asks after its display.
- **A new mode:** its registry descriptor and key prefixes, its defaults and spec, and its model module listed in
  `VISUALIZER_MODE_MODELS`. The slice, the memo and the store need no edit.
- **A key the spec cannot describe:** a `KeyRule` on that mode's model, a repair a `HandRule` naming its keys. Never a
  branch in the normaliser, the composite or `SettingsManager`.
- **Retiring or renaming a key:** a step or an entry in the load migration. No schema bump, and nothing on a hot path.
  A widget's key that nothing reads gets its line in `core/settings/retired_widget_leaves.py`, which takes it out of the
  profile, a settings file and every stored layout: a layout would bring it back in the middle of a session. Then its
  entry in [Persisted-Input Compatibility](Persisted_Input_Compatibility.md).
- **A write that touches several keys:** one `change_set()` or `set_many`, so it is one revision and one publication.
- **A new click, edit or activation path that reads or writes settings:** its own line in `CONTRACTS`, with its
  controls, in the same commit. A path made cheaper lowers its line. A line is never raised to turn a test green.
- **A section elsewhere that grows by members or becomes hot:** its own `SlicedRoot` declaration, not a special case.

## Find a setting

A magnifier beside the window's buttons is all one sees of it (operator, 29 Dec: a box above the sidebar stuck out). A
click on it or Ctrl+F opens the box (`ui/settings_search.py`) in the page's free upper edge; Escape, a second click or
work elsewhere closes it, and what was typed is there again the next time. It finds every setting by the words of its
label, its place and its tooltip. **It has no list of its own** (`ui/settings_search_index.py`):

- What is declared (the widgets', the transitions' and the Visualizers' specs) is read from there, with the conditions
  that show or grey it. A new control of a spec is found without another line.
- Everything else is read from its page's controls once the page stands. After the first letter, whenever the keys rest,
  the tabs and pages nobody has opened are built and read one at a time, until all are read or the user leaves the box.
  A tab with pages of its own names them in `settings_pages`, those still to build in `unbuilt_pages`, and opens one by
  `restore_view_state`.
- A page made by hand that hides or greys a control by another one says so where it wires it: `goes_by`
  (`ui/settings_reading_order.py`). The search then leads to that switch. A control hidden without a word counts as not
  offered here, and is not found.

A jump goes through the gates of any other way (an Arrange draft, leaving a widget's page), opens the folds and writes
no setting. **It never opens a Studio** (operator, 29 Dec): a Visualizer's setting leads to the Open Studio button of
its mode, and the user presses it. The mark comes and goes once and never blinks. Held by
`tests/test_settings_search.py`.

## Refuse on sight

- Normalising, rebuilding or copying a whole section or the widgets root on a click, edit or save, or comparing one
  value by value.
- `deepcopy` "for safety" of a stored value, or a new cache of whole sections. The slice memo is the only one.
- Catching `StoredValueReadOnly` or `LegacyVisualizerInput` to carry on, or migrating "just here".
- A product literal as a read's fallback, or a prefix scan to decide which mode owns a key.
- A hidden widget holding a value another surface edits.
- One more special case for one slow path. If two paths share a cost, the shape is wrong: fix it at the owner.
- Weakening a guard above, adding to its exceptions, or pinning a default or preset value, to land a change.

## Decided; not reopened without the operator

- A preset or settings change within one mode stays a whole activation. Keeping the engine's smoothing and floor across
  it would change the reactivity.
- Settings edits reach the Visualizer at the exit's renewal, not live while Settings is open.

## Proving a change

Run the tests the table names for the rules it touches, plus `test_settings_visualizer_route_write_cost.py` for any
Visualizer settings path. Each needs a negative control for what it adds. A settings, storage or lifecycle change gets
an audit by someone who did not build it.

The reactivity stores hash what the native core is given, not stored names, so restructuring storage moves no digest: a
moved column is a behaviour change to explain, never a re-baseline. Run the scoped check of the modes a change reaches
([the proofs](../Guides/Visualizer_Proofs.md)), and only when it can alter what a mode is given.
