# Scene3D Quality Architecture and Granular Controls

## Summary

How **Settings, 3D Quality** is built and the rules a new quality feature follows: one inherited tier, one feature
registry, mode-owned membership, one Render Method, VRS with every method. Built: the registry, the cards page, VRS and
Render Method. Open: anti-aliasing under Native, and later features as each earns a row.

## Index

- [1. What it is for](#1-what-it-is-for)
- [2. Product contract](#2-product-contract)
- [3. Architecture: tier authority and feature registry](#3-architecture-tier-authority-and-feature-registry)
  - [3.1 Tier authority stays narrow](#31-tier-authority-stays-narrow)
  - [3.2 The quality-feature registry](#32-the-quality-feature-registry)
  - [3.3 Mode descriptors own membership](#33-mode-descriptors-own-membership)
  - [3.4 No second god object](#34-no-second-god-object)
  - [3.5 Persistence](#35-persistence)
- [4. Resolution order](#4-resolution-order)
- [5. VRS](#5-vrs)
- [6. Render Method: one reconstruction or anti-aliasing
  path](#6-render-method-one-reconstruction-or-anti-aliasing-path)
  - [6.1 Native anti-aliasing](#61-native-anti-aliasing)
  - [6.3 VRS works with every Render Method](#63-vrs-works-with-every-render-method)
  - [6.4 Frame Generation: open, as an option only](#64-frame-generation-open-as-an-option-only)
- [7. Other features](#7-other-features)
- [8. The page](#8-the-page)
  - [8.1 As it ships (operator, 19 Dec)](#81-as-it-ships-operator-19-dec)
  - [8.2 No Auto anywhere: a design kept, not built](#82-no-auto-anywhere-a-design-kept-not-built)
- [9. Rules for a new feature or method](#9-rules-for-a-new-feature-or-method)
- [10. What tests hold](#10-what-tests-hold)
- [11. Non-goals](#11-non-goals)

## 1. What it is for

One inherited tier answers how much 3D budget a family or mode spends. Features that are a real choice of their own are
a second layer a mode admits. The tier object (`Scene3DDetail`, `rendering/gl_programs/scene3d.py`) must not grow a
field per feature, and a user never sees a graphics word that does nothing for the mode in front of them. Sequencing:
`Docs/Tasks/Performance.md`; which mode earns VRS: the [performance
research](Native_Core_Vulkan_Performance_Research.md) section 6.

## 2. Product contract

- **The tier** (`core/settings/scene3d_quality.py`): General `Auto / High / Balanced / Performance / KAK`, family and
  mode overrides. `Auto` is a policy choice, never stored as what it resolved to.
- **A feature row appears** only for a mode with a real implementation, a measurable or visible effect, a declared
  membership, defined behaviour and proof, and no recurring cost when off. Otherwise it is absent, not disabled.
- **Mechanisms are not controls:** mesh and task shaders, subgroups, QRhi or native routes, bindless, load and store
  policy, pipeline cache, workgroup size, primitive choice. The user chooses an effect or a quality trade.
- **Presentation, not art:** quality values are never preset fields, Studio values or reactivity controls.

## 3. Architecture: tier authority and feature registry

### 3.1 Tier authority stays narrow

`scene3d_quality.py` owns inheritance, choices, the GPU-class `Auto`, the reading of the `scene3d` section and one
effective tier; no per-feature renderer logic.

### 3.2 The quality-feature registry

`core/settings/scene3d_quality_features.py` owns what a feature means: id, label, kind (`toggle`, `method`), stored
choices, default. No feature gets its own Settings builder.

### 3.3 Mode descriptors own membership

A mode's descriptor lists the feature ids it admits (`VisualizerModeDescriptor.quality_features`), nothing else of the
feature. That one list decides the rows, the legal stored keys and what reaches the renderer; no second hand-kept list.

### 3.4 No second god object

A consumer gets the resolved tier where it uses one, and only the features its mode declared, as a generic mapping,
never a dataclass that grows.

### 3.5 Persistence

Flat keys `scene3d.<mode>_<feature>` beside the `<mode>_detail` tiers, so the section keeps one shape for live apply and
repair. One store: no preset copy, no Studio copy, no renderer default that disagrees. Retired keys are dropped or
migrated by the ordinary compatibility rules.

## 4. Resolution order

1. The mode declares the feature, or it does not exist for it.
2. The stored choice; missing or `Auto` reads as the registry's default.
3. The device and backend. A lacking capability never crashes and never rewrites the stored choice; the page says why.

## 5. VRS

A switch per admitted mode. **On means that mode's accepted recipe** (broad soft areas coarse, silhouettes, rims, crests
and fine specular detail 1x1), never "the whole mode at 2x2"; maps and rates are not shown. Off is the original pixels
with no VRS-only resource.

On at every tier (operator, 18 Dec): "Default will be on though, even on high unless I say otherwise." "You won't need
my approval for acceptance since it's a toggle, if I dislike it we can rework it and I can just turn it off in 3D
Quality no? After it has landed I would measure with and without it and then look for other cut areas and consider FSR &
DLSS but only if you cannot find pixel identical cuts after VRS is in." And: "Until we can get Waveform to ~40 usage or
less at fullscreen on my 4090 it needs to be on including high by default". A recipe still passes the research's A/B (a
measured saving, VRS the only variable) before its mode gains the row.

## 6. Render Method: one reconstruction or anti-aliasing path

One row, `Native | DLSS | FSR` (DLSS and FSR at Quality only, no Auto). They are competing ways to make the final image,
never stacked: while a reconstructor is on, that scene's MSAA is inactive, no MSAA image is made to feed it, and the
stored choice of each method is kept for the switch back. A vendor mode is not offered because an SDK has it.

### 6.1 Native anti-aliasing

Open: one row under Native, Off or 2x. 2x is the visualizers' most (operator, 8 Dec; `SCENE_SAMPLES_MAX`); the page
shows what is drawn, never a control that cannot change the mode.

### 6.3 VRS works with every Render Method

VRS shades fewer fragments, which is another job than reconstruction, so the two add up. **Where a mode has VRS and it
is on, it is on under Native, DLSS and FSR alike** (operator, 26 Dec). The operator set it on for every level on 18 and
19 Dec. The rule that stood here from 4 Dec, no VRS under an upscaler until each pair had its own proof, was never asked
for and is withdrawn; an agent had built it into Concrete Rain without a word in Settings.

A switch that is on is never ignored in silence: a mode that cannot do what a switch says shows that at the switch. A
pair that visibly harms a picture is reported with pictures, and the operator decides.

### 6.4 Frame Generation: open, as an option only

Not built. The operator's word of 7 Nov stands: no door is closed on what DLSS 4 and FSR 3 can give, and where ([the
note](../Historical_Work/Graphics_Backend_Decision_2026-11-05.md)). At most a choice of the user's for slow, ambient
scenes on a full display at high refresh, with its added delay measured; never on by default, because interpolated
frames blur what the hits do. The ban that stood here from 4 Dec named no request and no measurement and is withdrawn
(26 Dec).

**With the player as the source** (operator's idea, 29 Dec; not promoted, nothing measured): its
[ring](ShittyMusicPlayer/06_Audio_Core_Design.md) holds the sound about half a second before it is heard. So a scene
could be drawn for a moment a little ahead of the ear, by just the time that generated frames hold a picture back, and a
hit known beforehand could get a drawn frame of its own in place of a guessed one. The analysis stays the same and is
only read earlier. It does not help the view under the user's hand, whose delay stays, nor a seek. The database's
waveform is too coarse for it; what a whole song would need stored is its hits and bands. First to settle: that a
vendor's frame generation can live beside our presentation at all without touching the cadence.

Transitions have no upscaler: they are short and cheap, and reconstruction smears the lines and particles they are made
of (the lead's judgement; a measurement reopens it).

## 7. Other features

Reflection, shadow, volumetric, simulation-presentation and soft-layer quality are candidates, not admissions. Admit one
only if more than one choice is useful, it moves cost or fidelity, it is presentation and not art, the tier maps to it,
and its off and unsupported states cost nothing and hide nothing. Otherwise it stays internal.

## 8. The page

### 8.1 As it ships (operator, 19 Dec)

His verdict on the first page: unintuitive, worse than most game menus. So:

- **One general quality, then one card a mode.** An "All 3D Visualizers" card with the tier as a segmented row, the
  GPU's recommended level marked with its reason; below it one compact card per 3D mode in a responsive grid. The 3D
  Transitions tab follows the same pattern.
- **A card holds only what its mode admits:** its Quality (first entry "Same as All", the stored `Auto`), then its
  features drawn by kind: a toggle switch, or a segmented method row with a choice the device cannot run disabled and
  its reason as the tooltip. A new feature is a registry entry; the card needs no code.
- **No coupling and no hidden values.** A feature never changes the tier (`Custom` is retired; a stored `Custom` reads
  as `Auto`), and no stored value is rewritten.
- **One widget, two places:** each mode's Visualizers section embeds the same card
  (`ui/tabs/scene3d_quality_card.py`). Sheets: `tools/scene3d_quality_sheet.py`.

### 8.2 No Auto anywhere: a design kept, not built

The operator, 19 Dec: "'Auto' really shouldn't exist anywhere, it's a fake setting"; later that day: "We can leave Auto
with the current visual design improvements". 8.1 is what ships. If he asks for it again: every stored 3D quality value
is what draws (a mode's and the Transitions' tier High, Balanced, Performance or KAK; features On or Off), "All" is a
view and a write into every mode, the recommendation is only a mark, a transition's own Anti-aliasing, Bloom and Motion
Blur are explicit and take the tier's recipe when the tier is chosen, and one load-time migration turns each `Auto`,
`General` or "Same as All" into what it resolved to (a fixed point, the drawing unchanged).

## 9. Rules for a new feature or method

- Keep tier inheritance where it is; add to the registry, not to the tier object, a one-off builder or a mode's own
  store.
- A change of the policy layer keeps every tier's effective rendering unless a quality change is meant and shown.
- A method or feature is shown only after its mode's own admission; no placeholder choices.
- Still owed: the inventory of what reads `Scene3DDetail`, before fields move out of it.

## 10. What tests hold

Inheritance is one chain; every declared id is registered and an undeclared mode resolves nothing; only admitted rows
show; the two reconstructors and MSAA are never effective together and each keeps its stored choice; a VRS that is on is
drawn under every method through the product's path; a backend or device change rewrites no stored value; off allocates
and records nothing of the feature; renderers never read Settings.

## 11. Non-goals

No retuning of a mode's look, no machine-specific presets, no promise of every feature on OpenGL, no universal
"Performance" switch, no second renderer, store, registry or scheduler, and no quality change that lowers the logical or
music-response cadence.
