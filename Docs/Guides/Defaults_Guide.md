# Defaults Guide

Canonical guidance for defaults, reset behavior, snapshots, import safety and runtime application.

## Sources of truth

Canonical defaults: `core/settings/default_settings.py`; Dashboard differences:
`core/settings/default_profile_overrides.py`; normalization/preserve-on-reset: `core/settings/defaults.py`;
persistent profile store is `JsonSettingsStore` through
`SettingsManager`. `core/settings/default_contract.py` is the lightweight read seam for code that must
resolve a product default without importing Settings UI/runtime owners; `core/settings/structured_roots.py`
owns structured-root repair membership; `core/settings/defaults_authority_audit.py` is the permanent
anti-fragmentation audit.

No generated copy of the defaults is checked in; `defaults_snapshot_builder.py` projects one in memory. How values are
stored, migrated and changed: [Settings architecture](../Architecture/Settings_Architecture.md). Normal/Screensaver
defaults are base authority; Dashboard is base plus compact differences.


## Canonical-default authority rules

A user-facing product default exists in exactly one place: `core/settings/default_settings.py` (plus the
small Dashboard differential where behavior truly differs). UI builders, previews, registries, runtime recovery,
tools and tests may **project or validate** that authority; they do not own a second literal.

Forbidden patterns include:

- local `dict.get(key, <product literal>)` / `to_bool(..., <product literal>)` recovery for a canonical key;
- copied widget/transition default tables in descriptors, preview helpers or runtime owners;
- treating a Settings-session capture, runtime history, recovery metadata or user `Custom` snapshot as a
  fresh-install product default;
- reintroducing checked-in copies of the defaults (`defaults_snapshot.json`, SST defaults documents), which the
  authority audit permanently rejects;
- allowing tooling/root entrypoints to escape the same authority audit as production packages.

Use `require_canonical_default(...)`, `get_default_settings(...)`, typed-model default projection, or the
resolved config already passed into a runtime owner. If a missing value is genuinely algorithmic/session/
presentation policy rather than a user-facing product setting, keep it local and name it as such.

The resolved defaults tree is built once per profile. `frozen_canonical_default(...)` hands out one leaf read-only and
shared, and is what a hot path reads; the other accessors return a private copy. Runtime paths
(context menu, transition batches, widget routing/construction) read one section or leaf with
`get_default_setting("dotted.key")` rather than copying the whole tree with `get_default_settings()`.

`None` is a real persisted value when the schema permits it; it is not interchangeable with a missing key.

### Test expectations

Tests are consumers of the same authority, not a second default registry. For an ordinary mutable product default,
obtain the expected value from `require_canonical_default(...)` or `get_default_settings(...)`. A default change is one
canonical edit; there are no derived copies to regenerate and no scattered test literals to update.

Retain a literal only when its exact value is independently contractual. Annotate those assertions with
`EXACT-VALUE INVARIANT:` and the reason. Conversely, a behavior test is free to choose an explicit non-default stimulus
or cadence; if it could be mistaken for a product default, label it `TEST INPUT, NOT A DEFAULT GOLDEN` and calculate
later expectations from the fixture value.

Collapsible Settings bucket identity is canonical under `ui.gmail_bucket_states`, `ui.widget_bucket_states` and
`ui.visualizer_bucket_states`, and every canonical bucket starts closed. Those three maps are deliberately **sparse
persisted state**: canonical defaults enumerate valid identities, while storage contains only the currently open
identity for each local accordion scope. Missing entries mean closed. `SettingsManager` must not deep-fill these sparse
subtrees on startup. Fresh runtime-store projection, Reset and SST replace-import likewise omit the all-closed maps
rather than re-emitting a full false representation. Legacy full boolean maps are accepted and normalized to one winner
per local scope; the next bucket interaction writes the sparse form. Nested card buckets (for example Steam
Layout/Appearance/Content) coordinate inside their parent card rather than closing that parent. The Visualizer Technical
AGC/Transient leaves and the outer Advanced / Technical disclosures are retired (`ui.visualizer_tech_bucket_states`,
`ui.visualizer_tech_states`, `ui.visualizer_adv_states`; AC-23): no builder constructs them, and
`project_settings_bucket_context` drops their stored members once.

### Schema admission is not runtime initialization

A runtime consumer needing a value **does not make that value persisted Settings schema**. Classify the value before
adding/removing a canonical default:

```text
user/product configuration meant to survive restart -> persisted Settings + canonical default
derived configuration from persisted state/environment -> resolved runtime projection
transient DSP/lifecycle/readiness/cache/history state -> runtime owner initialization/state
renderer/catalog/implementation capability fact -> implementation metadata
```

Never add a canonical key merely to silence an `AttributeError`/`KeyError` from transient runtime state. Conversely,
never remove a canonical setting merely because it looks presentation/runtime-like: first prove every current consumer
and persistence/import path has a legitimate replacement authority in the same change. The durable failure modes are
both guarded: transient Visualizer DSP snapshot attributes belong in `audio_worker.__init__`, while Visualizer
appearance fields are projected from mode-owned settings rather than invented as unprefixed defaults.

The permanent completeness tests are therefore intentionally **settings-contract** tests, not a claim that every runtime
attribute belongs in schema. `tests/test_settings_defaults_completeness.py` covers current settings/default-resolvable
descriptors and per-mode technical keys, allowing explicit derivation-by-design; runtime-state initialization needs its
own owner-specific tests.

## Approved fresh-profile baseline

The reviewed standard/Screensaver baseline is intentionally conservative about screen space and capability cost:

- Theme: `appearance.selected_id`, the shipped `Default Dark [Single] [Glass]`;
- all canonical Settings bucket state starts collapsed; sparse bucket persistence begins with no remembered open
  identity;
- every ordinary/Visualizer widget monitor route in the standard profile starts on **Display 1**; changing a route does
  not change that widget's `enabled` state;
- Dashboard is a deliberate profile exception and preserves its established monitor routes through
  `default_profile_overrides.py` (including existing Display-2 and `ALL` routes);
- Weather remains enabled with blank location (`""`), leaving location discovery/onboarding user-specific rather than
  baking a city into product defaults;
- Gmail remains enabled and starts on Display 1;
- Spotify Visualizer remains enabled and starts in **Bubble**; its existing Media/now-playing admission keeps it dormant
  when there is nothing to visualize. Which modes start enabled is `widgets.spotify_visualizer.mode_activation` in
  `default_settings.py` (22 Dec: Bubble, Extruded Bubble, Oscilloscope, Spectrum and Waveform Ribbon). The others, Voxel
  Sphere and Neon Lake (`shockwave_grid`) included, are standard registered modes that start disabled, not hidden
  product exceptions;
- Transitions start in Random mode through canonical `transitions.random_always=True`; `transitions.type` remains the
  remembered manual selection and must not be rewritten to the retired `"Random"` sentinel.

Do not infer ordinary widget enablement from monitor routing. The standard profile may place disabled families on
Display 1 so future activation has a sane single-monitor destination without consuming fresh-install screen space.

## Storage / durability

Use public SettingsManager APIs. UI does not reach backing store directly. Public mutation is authoritative
in memory, invalidates relevant caches and publishes canonical notification. Routine saves use process-owned
ordered writer; explicit flush is durability acknowledgement where required. Failed writes remain dirty/
retryable. SST export is explicit sync transport; import mutates canonical settings then uses normal
persistence ownership.

## Capability activation defaults

```text
widgets.family_activation.<family_id>
transitions.activation.<canonical transition name>
```

Family activation != ordinary widget enabled. Transition activation != Random pool/manual selection.
For every **known** family/transition, a missing persisted activation member resolves through the canonical
product default. Callers must not invent `True`/`False` fallbacks. Unknown external/compatibility identities
remain a separate admission concern. Any change to activation defaults is an intentional product/schema
decision.

Deactivation is not reset: preserve detailed settings, ordinary enabled, CUSTOM geometry and transition
pool preferences unless explicit schema/default migration says otherwise.

Canonical dependency: `media=false -> visualizers=false`; Media reactivation does not silently reactivate
Visualizers.

Transition repair is canonical settings repair, never renderer substitution: zero activated transitions
repairs Crossfade activation; Random + empty effective saved pool disables Random and persists deterministic
activated manual selection while preserving saved pool membership; final runtime admission revalidates.


## Adding/removing capability defaults without losing dormancy

### Widget family

`core/settings/widget_family_catalog.py` owns stable family membership/dependencies.
`rendering/widget_descriptors.py` owns factory/settings/runtime capability metadata. A new family therefore
adds one canonical `widgets.family_activation.<family_id>` default and its ordinary member defaults, then
extends descriptor/catalog truth instead of adding handwritten Settings/runtime branches. A deactivated
family preserves its detailed settings, ordinary enabled state and committed CUSTOM data, but must not
construct providers/services/workers or drag heavy family implementation imports through common Quick
infrastructure. Dependencies are catalog-owned (`visualizers` requires `media`); never scatter special-case
dependency checks.

Removing a family is the inverse operation: caller-proof it, remove member/runtime/settings descriptor and
catalog ownership, remove the canonical activation/default subtree when no persisted compatibility contract
requires it, retire packaging/tests/docs, and prove common imports stay clean. Do not leave a dead default key
or a dormant-looking UI branch as a hidden second registry.

### Transition

`rendering/transition_registry.py` owns canonical identity/labels/aliases/cycle/hardware metadata.
`rendering/quick/transitions/implementation_registry.py` owns lazy renderer import paths. Canonical defaults
own activation, Random-pool membership, duration and effect parameters. A deactivated transition is excluded
from manual/Random admission and its renderer implementation is not resolved merely because the application
started; saved pool/manual preferences remain data, not execution permission. If persisted state leaves zero
activated transitions, canonical repair explicitly reactivates Crossfade rather than bypassing activation.

Adding/removing a transition updates those authorities together and keeps registry/implementation/default
parity tests green. Dynamic import dormancy does **not** exempt the implementation module/resources from
frozen-build packaging visibility.

## 5.0.0 installer reset/import compatibility

For the 5.0.0 compatibility boundary, the Standard and Dashboard installer `resetsettings` task defaults ON. A selected
reset must remove both the profile's settings files (`settings_v3.json`, `settings_v3.visualizer.json`,
`settings_v3.terrain.json`, `settings_v3.commit.json` and the older `settings_v2.json`) and that profile's pre-JSON Qt
`QSettings` registry tree; deleting JSON alone is not a reset because first launch can import the legacy registry state
again. Diagnostic deliberately remains opt-in because it consumes the ordinary Screensaver profile.

If reset is not selected, valid legacy state is intentionally migrated, canonical missing leaves are filled, known
aliases/schema are normalized, and validation repairs known invalid values. Malformed JSON or a non-mapping snapshot is
treated as a load failure and regenerates canonical defaults. A syntactically valid historical value outside known
migration/validation rules can survive by design, so v5's default-checked installer reset is the safe compatibility
baseline rather than a substitute for ongoing schema validation.

## Reset / import safety

Hidden/unbuilt/deactivated Settings page never overwrites preserved detail values with controls it did not hydrate. An
SST defaults document is projected in memory, never checked in, and must not leak private/machine-local state.

## Retired schema accepted only as compatibility input

Modern defaults/exports do not emit retired schema as current authority:

- old global preset/custom-preset-backup keys are migration input only where compatibility still reads;
- legacy `transitions.type="Random"` is migration input only; `random_always` is live;
- `shadowtuning.json` is retired;
- deprecated Imgur product/default surface was removed in F0 and must not be recreated;
- retired visualizer growth/card-height fields are not Quick presentation geometry and are removed/ignored
  at explicit settings-epoch/caller-cleanup boundary rather than copied forward.

## The operator's changes to defaults are accepted

A default the operator changes, in the Foundry or by hand, is accepted by being made, as a preset is
([Visualizer presentation](../Guardrails/Visualizer_Presentation.md), first section). It needs no plan box, reason,
approval, audit or proof, and it is never reported as a defect, "corrected", reverted or brought back by a merge: in a
conflict their value wins. Found uncommitted in the main checkout, it is theirs and stays as it is. A test that fails
because a default changed is a faulty test: mend the test, never the default. The same holds for which modes and
transitions are on, which preset a mode starts on and what opens first.

Anyone else changes a default only where the task in hand asks for it, and says so in its report. A new setting's first
default is a proposal, and the operator's from the moment they touch it.

## Safe default change

Update canonical source -> profile override only for genuine profile differences -> the key's one declaration, which
models, normalisers and UI rows follow from (never edit those by hand) -> the settings guards -> compatibility/import
coverage when installed settings are affected -> current docs when the contract changes. Tests guard contract; they are
not second authority.

Nothing is generated from the canonical defaults. Readers (runtime, Settings, tools, tests) use
`get_default_settings()` / `require_canonical_default()` directly, or `core.settings.defaults_snapshot_builder`
for an in-memory projection (sanitised defaults, SST transport shape). The check path is:

```powershell
python tools/check_defaults_authority.py
pytest tests/test_defaults_schema_authority.py tests/test_defaults_projection.py -q --tb=short
```

`check_defaults_authority.py` runs the authority audit (no second default table, no revived derived copies) and
rejects credential-shaped keys in every profile's projection. The build and the Defaults Foundry run it.

## Runtime application / no-op safety

Identical effective values no-op before invalidation. Hydration is not runtime change. Building Settings
page does not contact providers/start workers. Do not replay whole subtree for one leaf or recreate full
runtime when local owner suffices. Do not use broad persisted replay as Cancel for preview-only state.
Family deactivation and ordinary enabled=False remain distinct.

## Defaults Foundry

A Defaults Foundry/editor may edit canonical defaults/profile differences, but it is an authoring surface rather than
authority. After a save, `tools/default_settings_editor.py` runs `tools/check_defaults_authority.py` in a fresh
interpreter (so the written sources are what gets imported) and restores the previous sources if it fails; it generates
nothing. Any Foundry must remain import-safe, must not carry its own product-default literals, must strip
private/machine-local state on import, and must never mutate installed user settings merely because defaults are being
edited.

The files may change while the window is open (a merge, another session). A save then reads them again and puts the
unsaved edits on top; a setting changed in both places stops the save once and is named. Closing over unsaved edits asks
first. **Undo Most Recent Save** works only while the files still hold exactly what that save wrote, so it never takes
back a later change.

**Import SST / JSON** takes an exported SST or any one of a stored profile's files, and then reads the whole profile
(`owner_files.load_profile_files`, which only reads). Presets come in by name, at the place they hold today. What
belongs to one person or machine stays out: folders, feeds, places, displays, accounts, games, a theme that is not
shipped, a mode's Custom preset (`NON_IMPORTABLE_PREFIXES`, `_settle_personal_choices`). A text setting is chosen from
the values its own declaration names (`text_options`), and a value the list does not know is shown, never replaced.

Finding values (operator UX pass, 2026-10-10): **All Settings** shows every default as stored, each section's loose
values first and its subsections sorted by label (a transition's own section reads as its Settings name, e.g.
`blockspin` as 3D Block Spins). **By Transition** gathers each registered transition into one row, named and sorted as
in Settings, whose value reads On/Off, Random Pool and its duration; opening it shows Activated, In Random Pool,
Duration and every value of its own section (`TransitionDescriptor.settings_section`), and **All Transitions** holds the
shared ones. **By Visualizer** gives each mode one row that reads On/Off, the preset it starts on by name and which mode
a new profile opens on; opening it shows Enabled, Default Preset (a list of names, without Custom, which a new profile
does not have) and the mode's own settings, and **All Visualizers** holds Opens First and the shared ones. A save is
refused while the mode that opens first is off. All views edit the same paths. **Changed Only** shows just the unsaved
edits (in the Dashboard view also every Dashboard difference); a matching section in a search shows everything inside
it.

## Visualizer / CUSTOM defaults

A mode's default preset is its first one, whichever stands there now: swapping presets in the Studio or by hand needs no
edit here. To start a mode on another one, name it in `widgets.spotify_visualizer.preset_references` ([Persisted Input
Compatibility](../Architecture/Persisted_Input_Compatibility.md), "Visualizer preset references"). In the Defaults
editor choose the mode's Default Preset; saving stores its name, so it stays that preset wherever it is moved. Choosing
the first one takes the name away again.

Visualizer default changes require registry/field-spec, curated preset and import/export review plus
runtime-shaped validation when visible behavior changes. Curated preset JSON is a separate authored overlay
authority and must not be regenerated as a side effect of changing product defaults. User Custom snapshots
are persisted user state, not product defaults. Identical resolved config is no-op. Viewport aspect
1.5; 420×280 is internal reference only.

Authored widget defaults remain baseline under CUSTOM; committed CUSTOM geometry overlays them. Layout slots
start empty in checked-in defaults. Family deactivation preserves saved layout/detail. Preview Cancel restores
prior live state when not committed.

## Post-sanitization settings authority

The Quick-era family/transition activation defaults, Random/pool defaults and retired-presentation schema handling are
current destination behavior. Duplicate/shadow product-default owners are forbidden and the whole-first-party-Python
anti-fragmentation audit enforces that boundary. Cleanup may delete caller-dead residue only after exact use/caller
proof; it must not silently redefine reset/default behavior. Any future default change follows the safe-default workflow
above.
