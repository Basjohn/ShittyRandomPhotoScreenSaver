# Scene3D Quality Architecture and Granular Controls

## Summary

The admitted design for 3D Quality: keep the inherited tier from General down to each mode, and add a typed
quality-feature registry with descriptor-driven controls instead of growing the existing detail struct. It defines the
resolution order, the VRS and Render Method contracts (one method for a scene at a time, VRS beside any), the Settings
UX, an implementation order Q0 to Q5, tests and non-goals. The plan owns the live sequencing.

## Index

- [Scope and status](#scope-and-status)
- [1. Why this exists](#1-why-this-exists)
- [2. Product contract](#2-product-contract)
  - [2.1 Keep the inherited tier](#21-keep-the-inherited-tier)
  - [2.2 Granular controls appear only where they matter](#22-granular-controls-appear-only-where-they-matter)
  - [2.3 Quality implementation mechanisms are not automatically user
    controls](#23-quality-implementation-mechanisms-are-not-automatically-user-controls)
  - [2.4 Presentation quality is not authored art](#24-presentation-quality-is-not-authored-art)
- [3. Target architecture: tier authority + quality-feature
  registry](#3-target-architecture-tier-authority--quality-feature-registry)
  - [3.1 Tier authority remains narrow](#31-tier-authority-remains-narrow)
  - [3.2 New quality-feature registry](#32-new-quality-feature-registry)
  - [3.3 Mode descriptors own membership](#33-mode-descriptors-own-membership)
  - [3.4 Do not replace one god struct with another](#34-do-not-replace-one-god-struct-with-another)
  - [3.5 Persistence](#35-persistence)
- [4. Resolution order](#4-resolution-order)
- [5. VRS user-facing contract](#5-vrs-user-facing-contract)
  - [5.1 Choices](#51-choices)
  - [5.2 Initial Auto policy](#52-initial-auto-policy)
  - [5.3 UI status examples](#53-ui-status-examples)
- [6. Render Method: one mutually exclusive reconstruction/AA
  path](#6-render-method-one-mutually-exclusive-reconstructionaa-path)
  - [6.1 Native MSAA is the first implementation](#61-native-msaa-is-the-first-implementation)
  - [6.2 Reconstruction owns anti-aliasing for that path](#62-reconstruction-owns-anti-aliasing-for-that-path)
  - [6.3 VRS works with every Render Method](#63-vrs-works-with-every-render-method)
  - [6.4 Frame Generation: open, as an option only](#64-frame-generation-open-as-an-option-only)
- [7. Other granular features: admit only with a real
  consumer](#7-other-granular-features-admit-only-with-a-real-consumer)
- [8. Settings → 3D Quality target UX](#8-settings--3d-quality-target-ux)
  - [General](#general)
  - [3D Transitions](#3d-transitions)
  - [3D Visualizers](#3d-visualizers)
  - [8.1 The page as it ships next (operator, 19 Dec; supersedes the per-row `Auto` /
    `Now:`…](#81-the-page-as-it-ships-next-operator-19-dec-supersedes-the-per-row-auto--now-sketch-above)
  - [8.2 No Auto anywhere (operator, 19 Dec: "'Auto' really shouldn't exist anywhere, it's
    a…](#82-no-auto-anywhere-operator-19-dec-auto-really-shouldnt-exist-anywhere-its-a-fake-setting-superseded-19-dec-late-auto-stays-on-the-tier-and-feature-rows-the-render-method-row-has-none)
- [9. Implementation order: do the god-struct avoidance
  first](#9-implementation-order-do-the-god-struct-avoidance-first)
  - [Q0 — inventory and freeze current behaviour](#q0--inventory-and-freeze-current-behaviour)
  - [Q1 — split tier policy from feature policy](#q1--split-tier-policy-from-feature-policy)
  - [Q2 — descriptor-driven 3D Quality UI](#q2--descriptor-driven-3d-quality-ui)
  - [Q3 — Render Method foundation, Native/MSAA first](#q3--render-method-foundation-nativemsaa-first)
  - [Q4 — VRS product admission](#q4--vrs-product-admission)
  - [Q5 — reconstruction providers and later quality features](#q5--reconstruction-providers-and-later-quality-features)
- [10. Tests and negative controls](#10-tests-and-negative-controls)
  - [Tier / resolution](#tier--resolution)
  - [Feature registry](#feature-registry)
  - [Settings UI](#settings-ui)
  - [Runtime / ownership](#runtime--ownership)
  - [VRS-specific](#vrs-specific)
- [11. Non-goals](#11-non-goals)

## Scope and status

**Status:** admitted design / implementation work, operator 4 Dec 2026.  
**Live sequencing:** `Docs/Tasks/Performance.md` 8.10.  
**Vulkan/VRS measurement contract:** `Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6.  
**Global performance/fidelity guardrail:** `Docs/Guardrails/Performance_Optimization_Contract.md`.

## 1. Why this exists

The current **Settings → 3D Quality** page is deliberately small. One inherited tier flows:

`General → 3D Transitions / 3D Visualizers → individual 3D Visualizer`

through `core/settings/scene3d_quality.py`. The tier currently resolves concrete renderer policy through
`Scene3DDetail` in `rendering/gl_programs/scene3d.py`: multisampling, shadows, particle share, post effects,
grid density, Visualizer overlay samples and reflections.

That was a useful first abstraction, but it must **not** become the permanent container for every future rendering
choice. Adding fields such as `vrs`, `reflection_quality`, `volumetric_quality`, `surface_quality`, temporal
upscaling and future primitive-specific knobs directly to `Scene3DDetail` would create a renderer-policy god
struct whose members are meaningless to many consumers.

The target architecture keeps the tier as the answer to one question:

> **How much 3D rendering budget does this user want this family/mode to spend?**

and moves independently useful quality mechanisms into a capability-aware feature layer:

> **Which granular quality mechanisms does this particular mode actually support, and what has the user chosen
> for them?**

The user should receive meaningful control where a real quality/performance trade exists. They should never see a
catalogue of graphics-API buzzwords that do nothing for the selected mode.

## 2. Product contract

### 2.1 Keep the inherited tier

The existing tier names and inheritance remain:

- General: `Auto / High / Balanced / Performance / KAK`;
- 3D Transitions: `Use General / High / Balanced / Performance / KAK`;
- 3D Visualizers: `Use General / High / Balanced / Performance / KAK`;
- each admitted 3D Visualizer: `Auto / High / Balanced / Performance / KAK`.

`Auto` remains a **policy choice**, never a persisted resolved value. The one tier resolver remains the authority
for inheritance and GPU-class Auto resolution.

The tier is a coarse budget/policy input. It may supply defaults to granular features, but it is no longer the
schema into which every new feature is stuffed.

### 2.2 Granular controls appear only where they matter

A granular quality feature is shown for a mode only after all of these are true:

1. the production renderer has a real implementation for that mode;
2. the feature has a measurable or visible quality/performance effect worth exposing;
3. the mode's canonical quality capability declaration admits it;
4. its choices have defined resolution, backend/capability behaviour and proof;
5. its inactive path has no recurring feature-only work/resources.

A feature that fails admission is absent. It is not shown disabled merely because another mode supports it.

Examples:

- Extruded Bubble may eventually expose MSAA and an admitted VRS strategy.
- Neon Lake may expose MSAA and VRS only if its water/reflection route earns VRS admission.
- Waveform Ribbon may expose VRS only if an atmosphere/floor pass earns it.
- Spectrum, Oscilloscope or Spline Curve do **not** receive a VRS row merely because VRS exists.
- A mode whose GPU cost is already negligible does not receive a knob with no practical reward.

### 2.3 Quality implementation mechanisms are not automatically user controls

Do **not** expose these merely because the renderer uses them:

- mesh shaders / task shaders;
- subgroup operations;
- raw Vulkan;
- QRhi versus native-pass route;
- descriptor indexing/bindless;
- attachment load/store policy;
- pipeline cache;
- compute workgroup size;
- internal primitive selection.

Those are implementation/capability decisions. The user controls the **artistic feature** or **quality trade**, not
the API mechanism.

Kelp Cathedral, for example, can be user-enabled when admitted. “Mesh Shaders” is not a user setting.

### 2.4 Presentation quality is not authored art

Granular 3D Quality settings are **presentation context**:

- not Visualizer preset fields;
- not Visualizer Studio authored values;
- not music/reactivity controls;
- not a second mode-settings owner.

Studio answers questions such as “how viscous is Melt Pool?” or “how much kelp is present?”.
3D Quality answers questions such as “use 2x MSAA” or “allow the admitted VRS recipe”.

The existing `scene3d_detail` presentation-context boundary is the model to preserve.

## 3. Target architecture: tier authority + quality-feature registry

### 3.1 Tier authority remains narrow

`core/settings/scene3d_quality.py` remains responsible for:

- the General/family/mode tier inheritance;
- canonical tier choices;
- GPU-class Auto tier;
- reading the canonical `scene3d` section;
- resolving one effective tier.

It must not accumulate per-feature renderer logic.

### 3.2 New quality-feature registry

Introduce one typed quality-feature authority, tentatively
`core/settings/scene3d_quality_features.py` (name may change if an existing canonical settings module is a better
owner).

It owns **feature semantics**, not mode membership. A feature descriptor should contain only reusable facts needed by
Settings and resolution, such as:

- stable feature id, e.g. `msaa`, `vrs`, `reflection_quality`;
- label/help text;
- legal persisted choices and canonical default;
- whether choices are Boolean-like, enumerated levels, sample counts, etc.;
- resolver/policy for `Auto`;
- capability/backend reason formatting;
- optional “effective value” presentation formatter.

Do not create feature-specific parallel Settings builders.

### 3.3 Mode descriptors own membership

The canonical 3D Visualizer/mode descriptor declares which quality-feature IDs the mode supports. It does **not**
copy the feature's choices, labels or resolver.

Conceptually:

```
mode descriptor
    quality_features = ("msaa", "vrs")

quality-feature registry
    "msaa" -> one canonical MSAA definition
    "vrs"  -> one canonical VRS definition
```

This gives one source for:

- which modes show a feature;
- which Settings rows exist;
- which persisted keys are legal;
- which runtime presentation values may be resolved.

There must not be a hand-maintained UI list beside a renderer list beside a test list.

### 3.4 Do not replace one god struct with another

Do **not** create:

```
Scene3DQuality(
    detail,
    samples,
    shadows,
    particles,
    post_effects,
    grid_cells,
    reflections,
    vrs,
    dlss,
    reflection_quality,
    fog_quality,
    ...
)
```

A consumer should receive:

- the resolved tier where it genuinely consumes tier policy; and
- only the resolved quality-feature values that the consumer declared.

A generic immutable mapping/typed feature-value collection is preferable to a forever-growing dataclass. Mode-local
code may project that collection into its own compact render parameters at the existing presentation edge.

Likewise, do not turn the Visualizer mode descriptor itself into a second god object. It declares **feature IDs and
mode membership**, while the quality-feature registry owns shared feature semantics.

### 3.5 Persistence

Granular quality values live in the canonical **`scene3d` Settings family**, not in Visualizer presets.

Preferred logical shape:

```yaml
scene3d:
  detail: Auto
  transitions_detail: General
  visualizers_detail: General
  extruded_bubble_detail: Auto
  shockwave_grid_detail: Auto

  features:
    visualizers:
      extruded_bubble:
        msaa: Auto
        vrs: Auto
      shockwave_grid:
        msaa: Auto
        vrs: Auto
```

The exact physical JSON shape may be adjusted once against the current Settings persistence/migration contract, but
the ownership above is binding (18 Dec 2026, the first feature: flat `scene3d.<mode>_<feature>` keys beside the
`<mode>_detail` tiers, so the section's leaves, live-apply class and repair stay one shape; built in
`core/settings/scene3d_quality_features.py` with VRS for Waveform Ribbon, Performance 8.V):

- one canonical scene3d store;
- stable feature IDs;
- no duplicate per-mode quality store;
- no preset copy;
- no Studio copy;
- no hidden renderer defaults that disagree with Settings.

Unsupported/retired feature keys are forward-stripped or migrated through the ordinary persisted-input compatibility
contract rather than silently becoming live.

## 4. Resolution order

For one mode/feature, resolve in this order:

1. **Mode supports the feature?** If no, the feature does not exist for that mode.
2. **User choice.** Explicit user choice is read from canonical `scene3d` state; otherwise canonical default is
   `Auto`.
3. **Auto policy.** Auto maps from the already-resolved 3D Detail tier through that feature's admitted policy. A mode
   may supply a narrowly declared policy override only when measured/artistic evidence requires it.
4. **Backend/device capability.** The production renderer validates the requested/effective route. Unsupported
   capability never causes a crash or hidden replacement.
5. **Effective status.** Settings shows what actually applies and why.

Do not silently change the persisted user choice because the current backend/device cannot provide it.

Examples:

- stored `vrs=On`, OpenGL selected → persisted choice remains On; effective state reports unavailable/off on this
  backend with the reason.
- stored `msaa=4x`, device supports only 2x for that target → preserve the request and report the effective clamp or
  refusal according to the admitted MSAA contract; never pretend the requested value is what is drawing.
- stored `vrs` left at its default → On at every tier (operator, 18 Dec; section 5.2), drawn only where the mode has an
  accepted recipe and the device reports the extension.

## 5. VRS user-facing contract

The renderer experiment and mode/pass suitability matrix live in
`Docs/Future_Work/Native_Core_Vulkan_Performance_Research.md` §6. That document decides **whether a mode earns VRS**.
This document decides how an admitted route appears to the user.

### 5.1 Choices

For an admitted mode:

`Variable Rate Shading: Auto / Off / On` (stored; since 19 Dec the page shows one switch, a stored `Auto` reading as the
feature's default: 8.1)

- **Off:** never use VRS for that mode.
- **On:** use that mode's **accepted VRS strategy** wherever the active Vulkan device supports it.
- **Auto:** follow the feature's tier policy.

“On” does **not** mean “shade the whole mode at 2x2”.

It means “permit the exact accepted recipe for this mode”, for example:

- Extruded Bubble: broad smooth water/background regions may be coarse-rate while silhouettes, bubble rims and
  thin-film/specular structure remain 1x1.
- Melt Pool: broad chamber surfaces may be coarse-rate while liquid crests, droplets, silhouettes and narrow
  specular/emissive detail remain 1x1.
- Neon Lake: only an admitted broad water/reflection route may be coarse-rate; wire terrain/contour lines stay 1x1.

The quality page must not expose raw shading-rate-map editing, tile sizes or 2x4/4x2/4x4 implementation choices.

### 5.2 Initial Auto policy

Until mode-specific measurements justify another policy:

| Resolved 3D Detail | VRS Auto |
| --- | --- |
| High | On (operator, 18 Dec 2026; Off before) |
| Balanced | On, accepted conservative recipe only |
| Performance | On |
| KAK | On |

A mode may override this only as part of that mode's VRS admission evidence. **Operator, 18 Dec 2026** (Waveform's
floor, Performance 8.V): "Default will be on though, even on high unless I say otherwise." and "You won't need
my approval for acceptance since it's a toggle, if I dislike it we can rework it and I can just turn it off in 3D
Quality no? After it has landed I would measure with and without it and then look for other cut areas and consider FSR
& DLSS but only if you cannot find pixel identical cuts after VRS is in." So Auto resolves On at every tier, and a
mode's VRS recipe needs no operator acceptance gate: Off is one toggle away. A recipe still passes the research's A/B
(a measured saving, VRS the only variable) before the mode gains the row (Q4). Later the same day: "Until we can get
Waveform to ~40 usage or less at fullscreen on my 4090 it needs to be on including high by default, there is only one
better GPU than the 4090 and most people do not have either. ... Also we can have High switch to Custom when VRS is
toggled if you prefer." The standing target is Waveform at about 40 % GPU or less, fullscreen on the RTX 4090, read
with its clock (Performance.md); Auto stays On at High at least until then. A granular choice that departs from what
the resolved tier gives (VRS Off under Auto's On, say) shows the tier as Custom, so High never silently means two
things; returning every choice to Auto shows the tier again. (Superseded on 19 Dec by 8.1: a feature never
changes the tier, and `Custom` is retired.)

### 5.3 UI status examples

The page should be explicit about the resolved result:

- `Now: Off (High)`
- `Now: On — 2x2 broad water/background; edges remain 1x1`
- `Now: Unavailable — OpenGL fallback`
- `Now: Unavailable — device lacks the required shading-rate capability`

Do not make the user infer whether the setting did anything.

## 6. Render Method: one mutually exclusive reconstruction/AA path

MSAA, DLAA/native temporal AA, DLSS Super Resolution and FSR Super Resolution are **not independent additive
checkboxes**. For one scene input they are competing ways of producing the final anti-aliased/reconstructed image.
The UI and resolver must make that exclusivity obvious instead of allowing a graphics-driver-control-panel pile-up.

**As built (19 Dec), and it outranks the sketch below:** the row is `Native | DLSS | FSR`, without Auto and at Quality
only (`core/settings/scene3d_quality_features.py`). Open is one row under Native, anti-aliasing Off or 2x; 2x is the
visualizers' most (operator, 8 Dec; `SCENE_SAMPLES_MAX`).

The sketch of 4 Dec: for a mode that has admitted reconstruction support, expose one primary row:

`Render Method: Auto / Native / NVIDIA DLSS / AMD FSR`

Then expose **only the subordinate row for the selected method**:

- **Native** → `Anti-aliasing: Auto / Off / 2x MSAA / 4x MSAA`
- **NVIDIA DLSS** → `DLSS Quality: Auto / DLAA / Quality / Balanced / Performance`
- **AMD FSR** → `FSR Quality: Auto / Native AA / Quality / Balanced / Performance`

The precise DLSS/FSR mode list remains subject to the version actually integrated and admitted. Do not surface a
vendor mode merely because an SDK advertises it.

When Render Method changes, preserve the user's last subordinate choice for each method but hide the irrelevant rows.
For example, switching Native 4x MSAA → DLSS Quality hides the MSAA row without rewriting its stored 4x choice;
switching back to Native restores it. The user therefore never sees “4x MSAA + DLSS” as a simultaneously active
configuration.

### 6.1 Native MSAA is the first implementation

`Docs/Tasks/Performance.md` 8.10 already admits investigation of the current 4x cost and 2x/user-adjustable
alternatives. Build **Native + Anti-aliasing** first, before any reconstruction provider:

`Anti-aliasing: Auto / Off / 2x MSAA / 4x MSAA`

Add 8x only for a consumer where:

- the native target/device supports it;
- the quality difference is real;
- the cost is acceptable;
- there is an actual product reason to expose it.

Do not advertise 8x merely because an older transition-specific enum contains it.

`Auto` follows tier policy. The page reports the effective samples actually used. A fixed-sample mode may remain
fixed until its renderer is deliberately converted to a configurable sample request; do not lie by showing a control
that cannot alter that mode.

### 6.2 Reconstruction owns anti-aliasing for that path

When DLSS/FSR reconstruction is active for a scene input:

- conventional MSAA for that same scene input is inactive;
- no resolved MSAA image is generated merely to feed the temporal reconstructor;
- the stored Native/MSAA preference is preserved but not active;
- switching back to Native restores the stored Native/MSAA choice.

This is an architecture rule, not a UI convenience. A future specialized renderer may challenge it only with new
measured evidence and an explicit operator decision.

### 6.3 VRS works with every Render Method

VRS shades fewer fragments, which is another job than reconstruction, so the two add up. **Where a mode has VRS and it
is on, it is on under Native, DLSS and FSR alike** (operator, 26 Dec). The operator set it on for every level on 18 and
19 Dec. The rule that stood here from 4 Dec, no VRS under an upscaler until each pair had its own proof, was never asked
for and is withdrawn; an agent had built it into Concrete Rain without a word in Settings.

A switch that is on is never ignored in silence: a mode that cannot do what a switch says shows that at the switch. A
pair that visibly harms a picture is reported with pictures, and the operator decides.

### 6.4 Frame Generation: open, as an option only

Not built. The operator's word of 7 Nov stands: no door is closed on what DLSS 4 and FSR 3 can give, and where ([the
note](Graphics_Backend_Decision_2026-11-05.md)). At most a choice of the user's for slow, ambient scenes on a full
display at high refresh, with its added delay measured; never on by default, because interpolated frames blur what the
hits do. The ban that stood here from 4 Dec named no request and no measurement and is withdrawn (26 Dec).

Transitions have no upscaler: they are short and cheap, and reconstruction smears the lines and particles they are made
of (the lead's judgement; a measurement reopens it).

## 7. Other granular features: admit only with a real consumer

Likely future feature IDs include, but are not pre-admitted merely by this document:

- reflection quality;
- shadow quality;
- volumetric/atmosphere quality;
- surface/simulation presentation quality where it changes rendering cost without changing authored physics;
- reduced-resolution soft-layer quality;
- per-mode reconstruction support, represented through the single Render Method path above and only if separately
  admitted later.

Frame Generation: [6.4](#64-frame-generation-open-as-an-option-only).

For each candidate ask:

1. Does more than one useful choice exist?
2. Does the choice materially affect cost or fidelity?
3. Can the feature remain a presentation-quality decision rather than authored art?
4. Can `Auto` map cleanly from tier?
5. Can the renderer prove inactive/unsupported behaviour without hidden fallback or recurring cost?

If not, keep it internal.

## 8. Settings → 3D Quality target UX

The current three top-level pages remain useful:

### General

- Overall 3D Detail.
- concise explanation of what Auto currently resolved to and the detected GPU class/reason.
- no giant list of per-mode implementation details.

### 3D Transitions

- inherited Transition Detail.
- only shared transition-quality features that have a genuine family-wide contract.
- transition-specific artistic/effect options remain on the Transition settings they already belong to.

### 3D Visualizers

- inherited Visualizer Detail.
- one expandable/clearly separated block for each active 3D mode.
- each block shows:
  - mode Detail;
  - only that mode's declared granular quality features;
  - effective `Now:` result/reason for every row.

Illustrative mature result, not a list of pre-approved features:

```
Extruded Bubble
  Detail                 Auto        Now: High
  Render Method          Native
  Anti-aliasing          2x
  Variable Rate Shading  On

Neon Lake
  Detail                 Auto        Now: High
  Render Method          NVIDIA DLSS
  DLSS Quality           Quality
  Variable Rate Shading  On

Sphere
  Detail                 Auto        Now: High
  [no reconstruction or VRS rows if it never earned them]
```

Only the subordinate row for the chosen Render Method is visible. Do not simultaneously show Native MSAA, DLSS and
FSR quality rows.

Use the existing shared Settings styling and lazy page construction. Do not build a second “advanced graphics”
window or duplicate the 3D mode catalogue.

### 8.1 The page as it ships next (operator, 19 Dec; supersedes the per-row `Auto` / `Now:` sketch above)

The operator's verdict on the shipped page: unintuitive, worse than most game menus, and it will not hold the settings
still to come (Render Method with DLSS and FSR, their quality levels). Its faults: a flat full-width row per mode and
per feature, on/off features in comboboxes, the real value hidden in a `Now:` readout, and a feature choice rewriting
the mode's tier to `Custom`. The page is rebuilt so:

- **One general quality, then one card a mode.** The 3D Visualizers tab opens with an "All 3D Visualizers" card: the
  Quality choice (High / Balanced / Performance, KAK where it exists) as a segmented button row, the level this GPU is
  recommended marked on it with its one-line reason. Below it one compact card per active 3D mode in a responsive grid
  (two columns where the page is wide, one where narrow), so the page grows by cards, never by a screen-wide row per
  setting. The 3D Transitions tab follows the same pattern.
- **A card holds only what its mode admits** (its descriptor's `quality_features`): its Quality (a compact choice whose
  first entry is "Same as All", the stored `Auto` relabelled: no migration), then its features, each drawn by its
  kind from the registry: an on/off feature is the Settings' styled toggle switch (VRS), a method is a segmented row
  (Render Method: Native / DLSS / FSR, a choice a device cannot run disabled with its reason as the tooltip), and only
  the chosen method's subordinate row is shown (section 6: DLSS Quality's levels, FSR's, Native's anti-aliasing).
  Adding a feature is a registry entry with its kind; the card needs no new code.
- **No coupling and no hidden values.** A feature never changes the tier: `Custom` and `feature_departures` are
  retired. A feature's control shows its own value; a feature's default lives in the registry (VRS On at every tier:
  the operator and the lead saw no loss); a stored feature `Auto` reads as that default (no migration). `Now:` remains
  only where a device decides (the general Quality's recommendation, a method the device lacks).
- **One widget, two places:** each mode's Visualizers section embeds the same card (today's
  `builder_scaffold.py` rows become the card), never a second copy of the rows.
- **Proof:** 3x sheets of both tabs and of an Extruded Bubble section, wide and narrow, judged by the lead before the
  operator sees them; the settings' focused tests and the contract tests; the stored values unchanged on a copied
  profile (only labels and controls change).

- [ ] **Q-page (Workhorse, isolated; the lead judges the sheets, the Auditor reads the diff).** Build the page above in
  `ui/tabs/scene3d_tab.py` and the Visualizers sections (`builder_scaffold.py`'s quality rows become the shared card),
  retiring `Custom` and `feature_departures` in `core/settings/scene3d_quality_features.py` (a stored `Custom` tier
  reads as `Auto`: no migration, no stored value rewritten). Kinds in the registry: `toggle` (VRS; hidden `upscale`
  stays hidden) and `method` (reserved for Render Method; no method feature is shown until its settings row lands).
  Proof: the real `SettingsDialog` on a fresh tmp profile (never shown, `StyledPopup` patched, a negative control: the
  old combobox and the tier rewrite gone), the focused 3D quality tests and the contract tests; 3x sheets of both tabs
  and an Extruded Bubble section, wide and narrow, on the operator wallpapers with a light and a low-contrast theme, and
  8x edge crops of the toggle and segmented controls (no seams). Built and accepted (operator, 19 Dec late):
  `ui/widgets/toggle_switch.py`, `segmented_choice.py` and `ui/tabs/scene3d_quality_card.py` (one card for the pages and
  the Visualizers sections); registry kinds `toggle` / `method` (reserved), `Custom` and `feature_departures` retired.
  Sheets: `tools/scene3d_quality_sheet.py` (evidence `settings/scene3d_quality`).

### 8.2 No Auto anywhere (operator, 19 Dec: "'Auto' really shouldn't exist anywhere, it's a fake setting") (superseded 19 Dec late: Auto stays on the tier and feature rows, the Render Method row has none)

This supersedes 8.1 and 2.1 where they keep `Auto` (the per-mode "Same as All", the feature `Auto`, a transition's
"Auto follows the tier") and 5.2's Auto policy. Every stored 3D quality value is what draws; nothing stored means
"decide for me", and no value changes by itself.

- **Tiers are explicit where something draws.** Each 3D Visualizer mode's tier (`<mode>_detail`) and the 3D
  Transitions' tier (`transitions_detail`) hold High, Balanced, Performance or KAK, never `Auto`, `General` or "Same as
  All". The General `detail` and the family `visualizers_detail` retire as stored values.
- **"All 3D Visualizers" is a view and an action, not a value.** Its segmented row shows the tier every mode holds,
  or no segment selected with "Mixed" under it when they differ (shown, never stored); choosing a tier writes it into
  every mode's entry at once. A mode's own choice changes nothing else.
- **The recommendation is advice.** The GPU-class pick (`scene3d_auto_tier`, renamed `recommended_tier`) is only the
  mark on the row with its one-line reason. A fresh profile's tiers are the canonical defaults (High); nothing writes
  a tier for the user.
- **Features are On or Off.** A fresh profile holds the registry's default as the stored value (VRS On, the upscale
  Off); the resolver reads only On and Off.
- **A 3D transition's own choices are explicit** (Anti-aliasing Off, 2x, 4x or 8x; Bloom and Motion Blur On or Off).
  Choosing the Transitions tier writes its recipe's values into every 3D transition's choices (one visible action);
  a transition's own choice never changes the tier. The tier still sets what its recipe holds that no control shows.
- **Migration at load (proposal 5's mechanism), once:** every stored `Auto`, `General` or "Same as All" becomes the
  value it resolved to (a tier with no GPU known resolves to High); a stored feature `Auto` becomes its default; the
  retired keys are dropped (with the hidden toggle's `<mode>_upscale`, which Render Method replaced on 19 Dec). A
  profile migrated twice is unchanged (the fixed point).
- **Proof:** the migration on the frozen fixtures and a copied profile (each old value's resolved draw unchanged: the
  L stores key on the core's inputs, so they stay identical), the focused 3D quality tests and the contract tests, a
  test that no stored 3D quality value is `Auto` after load, and 3x sheets of both tabs with "Mixed" shown.

**Not built (operator, 19 Dec late: "We can leave Auto with the current visual design improvements"):** Auto stays as
8.1 ships it (the cards, the segmented Quality, the toggles). This section is kept as the design if the operator
asks for it again. Nothing reads the retired `<mode>_upscale` keys (Render Method replaced them; the operator's
profile holds none), so dropping them needs no box of its own.

## 9. Implementation order: do the god-struct avoidance first

**Where it stands (26 Dec):** Q1 to Q5 are built: the registry, the page (as 8.1 has it, without `Now:` on every row),
Render Method and VRS. Left: the inventory of `Scene3DDetail` (Q0), the anti-aliasing row under Native, and later
features. The steps below are kept for the rules they carry, not as work ahead.

### Q0 — inventory and freeze current behaviour

Before changing storage or UI:

- inventory every consumer of `Scene3DDetail` fields;
- inventory every `scene3d_detail` presentation-context producer/consumer;
- inventory fixed versus tier-derived sample requests;
- inventory existing mode-specific quality choices already living elsewhere;
- record current High/Balanced/Performance/KAK effective values for synthetic test-owned cases.

No visual behaviour changes in Q0.

### Q1 — split tier policy from feature policy

Do this **before adding VRS or any new granular setting**.

- Keep tier inheritance in `scene3d_quality.py`.
- Introduce the quality-feature registry/resolver.
- Move concrete policies out of the monolithic tier object where doing so is necessary for granular ownership.
- Preserve existing effective rendering exactly for every current tier/mode.
- A compatibility projection may temporarily construct the old values for untouched consumers, but it is a migration
  seam with an explicit retirement point, not the new permanent API.
- Do not perform a project-wide rewrite of unrelated renderer code merely to make the new abstraction aesthetically
  pure.

### Q2 — descriptor-driven 3D Quality UI

- Generate mode feature rows from canonical mode membership + quality-feature registry.
- Preserve lazy Settings construction.
- Show only relevant rows.
- Implement `Now:` effective status/reasons.
- Add canonical persistence and migration.
- Prove reset/import/export/restart and malformed-value repair through existing Settings authorities.
- Still no new VRS behaviour in this phase.

### Q3 — Render Method foundation, Native/MSAA first

- Add the mutually exclusive Render Method resolver/model even though only Native is initially implemented.
- Complete Current Plan 8.10 measurement/ownership work.
- Admit Native MSAA as the first granular subordinate control only for modes where the request is genuinely
  configurable.
- Preserve exact old Auto behaviour before changing defaults.
- Operator reviews 2x/4x stills and cost before any default change.
- Do **not** expose placeholder DLSS/FSR choices before a mode/provider has passed its own admission.

### Q4 — VRS product admission

Only after a mode passes the VRS experiment in
`Native_Core_Vulkan_Performance_Research.md` §6:

- add `vrs` to that mode's quality-feature membership;
- expose `Auto / Off / On`;
- implement the accepted recipe, capability reason and feature-off zero-cost path;
- prove OpenGL fallback leaves the accepted base mode unchanged;
- do not add VRS rows to non-admitted modes.

### Q5 — reconstruction providers and later quality features

If a Visualizer later earns DLSS or FSR, add that provider to the mode's Render Method membership and its subordinate
quality choices. Native/MSAA remains a sibling method, never a simultaneously active layer. VRS, where it is on, stays
on beside either ([6.3](#63-vrs-works-with-every-render-method)). Frame Generation: 6.4.

Each later feature uses the same registry/resolution/UI path. A new feature does not justify adding fields to the
tier object, a one-off Settings builder or a mode-specific persistence island.

## 10. Tests and negative controls

Minimum durable proof:

### Tier / resolution

- General → family → mode inheritance remains exactly one chain.
- `Auto` is resolved, never stored as a derived concrete value.
- malformed values follow canonical compatibility/default policy.
- current tiers reproduce the pre-refactor renderer decisions before any deliberate quality change.

### Feature registry

- every persisted feature ID has one registered definition;
- every mode-declared feature ID exists;
- unsupported modes cannot resolve/persist a live feature through the normal UI path;
- removing a mode-feature membership removes its UI row and runtime delivery without deleting unrelated mode state.

### Settings UI

- only admitted features appear;
- one mode gaining VRS does not cause every 3D mode to display VRS;
- Render Method exposes only the subordinate controls for the selected method;
- Native/MSAA and DLSS/FSR reconstruction cannot become simultaneously effective for the same scene input;
- switching Render Method preserves each method's stored subordinate preference and restores it when selected again;
- VRS that is on is drawn under Native, DLSS and FSR alike, in every mode that offers it, proved through the product's
  path;
- the effective `Now:` status changes correctly for tier, explicit override, backend and device capability;
- OpenGL/Vulkan selection does not rewrite the stored user choice;
- reset/import/restart preserve canonical values;
- lazy page construction remains intact.

### Runtime / ownership

- renderer receives only declared presentation-quality values;
- no renderer reads Settings directly;
- quality values are not copied into presets or Studio;
- feature Off or unavailable means no feature-only recurring work/allocation;
- changing a quality feature follows the admitted live-Settings/reconfigure ownership once that common milestone
  exists; no private teardown/restart lane.

### VRS-specific

- Off is exact original pixels and allocates no VRS-only map;
- On uses only the accepted mode/pass recipe;
- sharp/high-frequency protected passes remain 1x1;
- OpenGL retains accepted base-mode output with no fake VRS twin;
- unsupported Vulkan capability reports a reason and never fails device creation.

## 11. Non-goals

This work does not:

- retune the artistic appearance of current modes;
- convert presets into machine-specific quality profiles;
- move quality controls into Visualizer Studio;
- make every renderer feature user-configurable;
- promise every quality feature on OpenGL;
- replace mode-specific measured optimisation with a universal “Performance” switch;
- create a second renderer, settings store, mode registry or quality scheduler;
- allow quality changes to reduce logical/music-response cadence.

The desired end state is small and boring architecturally: **one tier authority, one quality-feature registry,
descriptor-owned membership, one Settings surface, and each renderer consuming only the quality decisions it
actually understands.**
