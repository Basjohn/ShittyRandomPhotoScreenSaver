# 05 | The Player's Looks: the One Theme (Skins Deferred)

## Summary

How the player looks: it draws with the one Appearance Theme every product surface uses, which is built and has its
Studio, so its panels are new card families of that theme and nothing else. **Skins** (optional
artwork in a safe ZIP) **are deferred until the operator says otherwise** (28 Dec 2026: the work goes into the theme
looking as good as possible). Their design is kept here and nothing is built, tested or prepared for it.

## Index

- [Scope and status](#scope-and-status)
- [1. Two layers and deliberately small skin scope](#1-two-layers-and-deliberately-small-skin-scope)
- [2. Timing and ownership](#2-timing-and-ownership)
- [8.2A Theme, shape and motion skeleton: built with M1, edited richly later (operator,
  16…](#82a-theme-shape-and-motion-skeleton-built-with-m1-edited-richly-later-operator-16-nov)
  - [Material hierarchy](#material-hierarchy)
- [3. One Themes tab and scoped opt-in](#3-one-themes-tab-and-scoped-opt-in)
- [4. `.srskin` is a safe, self-contained ZIP](#4-srskin-is-a-safe-self-contained-zip)
- [5. Visual Theme & Skin Studio](#5-visual-theme--skin-studio)
- [6. Acceptance](#6-acceptance)
- [8.2B Skinning boundaries, packages and future visual Studio (operator, 16
  Nov)](#82b-skinning-boundaries-packages-and-future-visual-studio-operator-16-nov)

## Scope and status

[02 · Admission and milestones](02_ShittyMusicPlayer_Implementation_Plan.md) · [Proof and budgets](Verification.md) ·
Admitted 23 Dec 2026: sections 1 and 8.2A with the player's panels (step 7). Deferred: sections 3 to 5, but for the
artwork accent, and 8.2B

The [Appearance Theme](../../Architecture/Settings_Theme_Architecture.md) with its Settings and widget halves, its one
file format, its converter and the Theme Studio (**Settings → Themes → OPEN STUDIO**) is in main since 23 Dec. The
player adds to it and changes nothing in it.

## 1. Two layers and deliberately small skin scope

**Theme (always):** the one selected Appearance Theme styles Settings, every ordinary widget, the Context Menu, Media
and the player. **It keeps its two halves; there is no third `smp.*` half** (lead, 23 Dec, from the
[audit](../../Audits/SMP_Plan_Audit_2026-12-22.md)):
- Library, playlist, queue, transport and track information are new **card families** in the widget half
  (`CARD_FAMILIES`, `ui/appearance_roles.py`). They inherit everything until a theme says otherwise, so every existing
  theme fits the player on its first day.
- The player's own window (frame, title bar, navigation) uses the roles the Settings window has.
- A role exists only if something draws it, and each needs its place in the Studio's table of parts
  (`ui/studio/appearance/parts.py`, which refuses to load without one) and a page in the Studio's preview, drawn with
  sample content and never with sound.

**Skin (deferred):** a bounded, explicit overlay of supported roles, state-dependent glyph/button
artwork, custom PNG/SVG shells/masks, shapes and motion for an admitted presentation. It can override almost any
supported semantic for that target, but cannot introduce new commands, arbitrary executable QML/JS/Python, shaders,
audio/Visualizer ownership or saved layout mutations. Every component without skin support remains fully themeable.
Removing a skin restores the resolved theme and user family settings.

**Initial supported targets:** `smp_full`, `smp_compact`, and separately admitted `ordinary_media` using the SAME
existing Media component. A skin advertises its targets; the user enables each supported target. Only their intersection
activates a skin. Ordinary Media defaults OFF on Standard and Dashboard even when SMP is playing. Do not turn every
Gmail, Clock, Reddit, Steam or Settings component into an arbitrary image/mask skin surface in advance. Adding such a
target later requires a genuine consumer and a measured bounded implementation, not a new generic renderer.

## 2. Timing and ownership

- **Built (Dec 2026):** the material-aware border ring, the unified theme with border and transparency biases, thickness
  and four corners, the user's Style Overrides on top of it, and the Theme Studio.
- **Step 7, with the player's first panels:** their card families and roles, the Studio's parts and preview page for
  them (section 8.2A). No skin loader, no second appearance system.
- **Steps 7 and 9:** the same looks on the Dashboard and in the player's own window: accessibility, mixed DPI,
  lifecycle, no restart of playback or Visualizer on a theme change.
- **Skins:** deferred; sections 3 to 5 and 8.2B wait for the operator's word.

## 8.2A Theme, shape and motion skeleton: built with M1, edited richly later (operator, 16 Nov)

**Binding decision:** SMP's movable, resizable mock is a **presentation**, not a hard-coded appearance. The first
Library and Playlist QML therefore reads roles, never colours or radii of its own, and so do the compact Media view and
the later section tree. The theme schema is the existing one (section 1); this section says what the player's roles must
cover. A skin (§8.2B) is a later overlay, never a competing engine.

- [ ] **Roles and inheritance:** title bar, primary and secondary panes, nested panels, section junctions, queue and
      library rows, album tiles, artwork frames, navigation, transport, buttons and inputs, seek and scroll bars,
      status, text and icons, with hover, selected, playing, focused, disabled and error. Each names the existing role
      it inherits; a role that would only repeat its parent is not made. Overrides stay apart from the saved layout
      tree.
- [ ] **Full shape spectrum:** expose square `0` through fully round/pill with logical-DP and bounded proportional
      options. Separate outer window, outer pane/section, inner nested panel, track row/tile, button/control and popup
      radii. Support four-corner overrides, *concave* interior/split junctions and the relationship between outer and
      inner corner arcs. Calculate inset/concentric radii and border masks consistently at actual size/DPR. Clip visuals
      and pointer/focus regions together without square pixels protruding through curved translucent corners or rounded
      settings changing layout gaps.
- [ ] **Surfaces and geometry:** independently semantic surface/material recipes
      (Normal/Glass/Acrylic/Frosted/Mica/Smoked), surface/alternate surface, tint/opacity/contrast, border fill/material
      inheritance, border thickness/colour, separators, shadows/elevation, focus/selection ring, optional glow/vibrancy
      and gradients. Named spacing/density/padding/gutter/splitter, typography families/weights/size/line heights,
      icons, control/seek/scrollbar thickness, minimum hit sizes and accessibility roles. Theme the visual **gutter and
      shared edge** without introducing holes into the §16A rectangular tiling tree. Do not require an unsupported
      blur/shader feature to render a fallback correctly; share one bounded backdrop capture per host, not one per row.
- [ ] <a id="motion"></a>**Movement is built in from the first panel, and tuned at the end** (operator, 2 January 2027:
      "we have sliding as our designed animation language. Studio does this a little bit, but we want more"). Dear to
      add later is only the structure, so that comes first: a layout says where a thing *belongs*, one shared part says
      how it *gets there*, and everything that moves stands under a key of its own, so that it can be followed from one
      place to the next. Times and curves are a handful of named roles in that part (small, panel, drawer, give), none
      on a page of its own; they are set by eye at the end, on the real player, in one place. The part does not exist
      yet: it is [piece 8 of the first window](Hosts.md#the-first-window-in-pieces).
- [ ] <a id="give"></a>**A list gives at its end** (operator, 2 January 2027: "if you try and drag/scroll higher than
      exists in a list/custom view area it has a wobble effect"). Pulled or scrolled beyond its first or last row, it
      follows a little way with growing weight and swings back once. So does a section's edge that is pulled below its
      smallest size. It is the same in every list of the player and the Studio (today some of the Studio's stop hard).
      It answers the hand only: nothing gives by itself, and a list that follows the song never does.
- [ ] **Slide to show a change of place** (operator, 31 Dec). Use the shared Qt Quick motion roles. Slide the active
      marker between tabs, bring a drawer from its owning edge, reverse the route on Back and let neighbouring sections
      slide into the space opened by a fold, reorder or swap. Keep motion local to the changing area. Use a short,
      smooth ease out without bounce: what gives is [the end of a list](#give), not a panel on its way. Keep the title
      bar and unaffected panes steady. The item under the hand follows immediately. Only its neighbours ease into place
      at the [live drag timing](Hosts.md#qt-quick-and-the-native-core-only-and-a-drag-that-feels-live). On interruption
      continue from the visible position toward the latest destination, with no queued moves.
- [ ] **Fade when something appears, disappears or changes in place.** Keep the existing hover glyph and
      tab fades, colour transitions, artwork crossfades and required display handovers. A new title need
      not send a whole panel sliding away. Keep established fade timings with their owners. Avoid applying a
      second fade over a transition already in progress. Animate presentation only, never audio timing,
      persisted geometry or the Visualizer clock.
- [ ] **Reduced motion and performance:** respect OS/application reduced-motion and a full motion-disable option,
      deterministic initial/restore state, interruptible/reversible transitions and sensible shortened/fade-only
      equivalents. Avoid independent effects/timers per virtualised row, per-frame Python animation work, shader
      recompiles, backdrop duplication or hidden-window animation. Keep a single authority for animation when a reusable
      Qt Quick component already owns it.
- [ ] **Early proof:** with the first panels, demonstrate 0/pill and mixed per-corner outer/inner radii, material and
      opaque fallbacks, light/dark contrast, mouse focus/click geometry, a slide, its reversal, a fade and their
      reduced-motion equivalent, live token changes and 100/125/150/200% DPR on both initial panes. Ensure changing the
      theme never changes saved geometry, split ratios, row IDs, queue or playback. Full mode extends it to adjoining
      panes, rearrangement and several hosts.

### Material hierarchy

- [ ] **One continuous object.** Give the environment the richest colour variation, the major sections a
  clear but restrained material boundary and the controls the quietest resting state. The actual Visualizer
  supplies the moving colour. Preserve readable tracks when a bright cover or scene sits beside them.
  Keep the selected theme recognisable with a plain backdrop and all effects at rest. Follow the
  [surface contract](../../Architecture/Card_Surface_Materials.md) and its ink correction.
- [ ] **Light belongs to the material.** Let one broad reflection or soft colour field continue across a join. Keep an
  outer rim and use one fine separator on a shared edge rather than two matching bright lines. Outer corners can take
  the theme's full radius. Tighten inner corners where panels meet. At a T or four-way junction avoid dots of doubled
  light, holes and stacked shadows. Derive edge ownership from the actual neighbours during swaps and at every display
  scale. Where a transport rail meets the title bar, terminate its divider at the shared seam. Avoid a bright cap,
  doubled line or a line running into the window controls. Preserve sharp themes and deliberately split corners.
- [ ] **Prioritise the eye.** Give the primary playback ring the most presence among controls. Keep ordinary
  navigation faces, idle scrollbars and repeated cover edges restrained. Current playback, selected navigation,
  keyboard focus and pressed state must read separately. Avoid giving every thumbnail a neon frame or putting
  a second card behind each label. Show a usable thumb. Use the existing glyph family with consistent stroke,
  optical size and centred baselines in a compact rail as well as a wide bar.
- [ ] **Preview the actual player** in the SMP theme preview with a populated list, repeated art, a long title,
  concurrent selection and playback, a transport and a still representing the Visualizer. Show a bright and a
  dark environment, as well as the plain treatment. Keep SMP previews out of other products while gated.

## 3. One Themes tab and scoped opt-in

Once SMP skins are admitted, extend the existing Themes tab without displacing Style Overrides. Provide one **Appearance
Themes** page (one global selected theme) and a **Skins** page (skin preview/selection, optional
Inherit/Coordinated/Independent colour/material mapping and `Apply To` targets). The target list is derived from a small
explicit supported-target registry intersected with the skin's manifest, not from an independently maintained catalogue
of every widget. Show unsupported targets greyed out with an explanation if helpful. Never add permanent skin-toggle
glyph buttons to every live widget; the existing Edit/hover controls have separate purposes.

Skin application is an explicit appearance context, NOT the name of the current music provider. `smp_compact` and
`ordinary_media` are distinct eligible contexts even though both reuse `MediaPresentation.qml`. The ordinary card always
follows the base theme unless the manifest explicitly supports `ordinary_media` AND the user turns it on for that
profile. Profile-specific choices cannot mutate the user's selected global theme or another profile's skin settings.

**Optional artwork accent (operator-approved, 13 Dec; not deferred: step 9).** An opt-in accent colour taken from the
current track's artwork, computed once per track off the GUI thread and applied through the semantic theme roles, never
as a hard-coded colour. Off, the theme's own accent applies. It never mutates the selected theme.

- [ ] Prefer a characteristic hue with enough separation from the material and readable active ink. The most
  common pixel may be an unhelpful neutral. Check alternatives against this theme's actual states. A neutral
  cover or missing art can keep the theme accent. Derive colour from the same source across crop sizes so
  resizing a pane never recolours the player.
- [ ] Limit the accent to the play ring, seek progress, current item and restrained active or environmental
  highlights. Leave ordinary text, outlines, unrelated glyphs and semantic warnings stable. Album backdrop
  and artwork accent remain independent choices.
- [ ] Coordinate art, environment and highlight changes with the [track
  handover](Workspace.md#queue-and-playback-identity). Start from what is actually visible on interruption. Keep the
  existing fade and reduced-motion rules. Avoid a bright intermediate, a trip through a default colour or a stale image
  on restore. A late cover changes once when ready, with no replay of intermediate skips. Reuse the host capture and
  cached colours. Stop at the settled result. No polling, extra scene, repeated sampling or subsequent frame cost.

## 4. `.srskin` is a safe, self-contained ZIP

**Decision:** an `.srskin` file is a standard ZIP with a versioned `skin.json` manifest and optional `assets/`
directory. ZIP is a better *distribution and installation* unit than a live loose folder: atomic import, integrity,
removal and sharing. Studio edits a working project directory and exports a validated, reproducible ZIP. Production uses
installed immutable validated bundles, never arbitrary working directories as a second source of truth.

Manifest: stable namespaced ID, format/revision, supported target IDs, common + Full/Compact variants, sparse semantic
override roles, per-role normal/hover/pressed/focused/disabled/playing assets, hashes, intrinsic dimensions,
stretch/nine-slice/vector rules and declared optional features. Missing optional art reverts to built-in vector icons.
Asset mappings cannot change the semantic action, hitbox, keyboard focus, accessible name, tooltip or playback command.

Validation: reject absolute or traversal paths, symlinks, case-insensitive name collisions, unexpected file types,
corrupt hashes, unsupported manifest, excessive members/unpacked bytes/ratio, high decoded pixel counts and malformed
SVG. Only static SVG and transparent PNG assets, with no scripts, external URL/resource references, executable content
or runtime custom QML/JS/Python/shaders. Decode at activation/asset edges, cache within measured bounds, never per frame
or on the audio thread. SMP disabled means no skin scan/decode/render work. Curated read-only skins and imported
per-user skins have explicitly separate directories and stable-ID collision rules; their loader does not introduce a
second *global-theme* catalogue.

## 5. Visual Theme & Skin Studio

The theme half is built; the skin half adds glyph and state mapping, shells and masks. Together they supply direct
visual editing at the quality of the existing Visualizer Studios: live native Settings + Qt Quick widgets + Media + SMP
Full/Compact preview; light/dark backdrops; real DPR and clipping; independently scoped surface/border materials,
transparency bias, thickness and curvature; SVG/PNG drop and glyph/state mapping; unique shells, curved masks,
scalable/nine-slice assets; hover/press/selection motion, reduced-motion previews and responsive layouts. Include
source/inheritance inspector, one-click revert, gesture undo/redo, Save/Cancel, strict export/import roundtrip through
production loaders and legibility/interaction diagnostics.

Studio edits **appearance**, not the Full section tree or user layout slots, and never starts another media/Visualizer
backend. Existing Qt Quick components remain action/lifecycle owners. Skin authors can make a visually radical Full
player and a completely different Compact shell, but only inside those components' admitted layout/hitbox constraints.

## 6. Acceptance

Release/Studio proof: changing global theme affects all standard surfaces coherently; enabling a skin changes only
opted-in declared targets; disabling returns them to the theme; ordinary Media and all unrelated widgets remain
unchanged by SMP-only skin selection. No duplicate renderer/audio/Visualizer, no extra material capture, no per-frame
skin parsing, no surprise geometry or linked-theme writes. An author can package and re-import a distinct Full/Compact
skin without touching code. **Do not widen target coverage merely because the manifest makes adding names easy.**

## 8.2B Skinning boundaries, packages and future visual Studio (operator, 16 Nov)

All of this is deferred with the skins.

- [ ] **Design.** Inventory actual theme roles, [Settings](Settings.md) navigation, resolver and
  Studio edit history. Map scoped additions to real [pane](Workspace.md) targets. Decide stable ID collision
  policy, archive/decode limits and diagnostic messages before writing a loader.
- [ ] **Minimal runtime.** Validate into staging, reject malformed or unbounded inputs from §4, then
  publish a complete immutable bundle. Inject a failed install and retain the previous selection. Test
  an invalid required asset separately from an omitted optional glyph. Demonstrate one sample on real QML.
  Count cold decode, resident bytes and gate-off imports, scans and resources.
- [ ] **Host proof.** Follow the [mock](04_Full_Player_Mock_2026-11-11.md) and [two-host contract](Hosts.md). Show a
  distinct Full shell and Compact Media under one skin. Vary declared target, profile opt-in and provider independently.
  Exercise Inherit, Coordinated and Independent colour/material mapping. Confirm unchanged ordinary Media until
  separately enabled. Test pointer hit regions, keyboard focus, masks, disabled motion and mixed DPI.
- [ ] **Studio.** Add the §5 editors to the same Studio. Compare real Full and Compact previews with
  product renders. Exercise missing glyphs, direct manipulation, nested undo/redo, Save/Cancel and a failed
  export. Export twice and compare reproducibility, import in a clean profile through the shipping loader,
  then remove the skin. Check restored appearance, unchanged layout slots, queue and selection, and no extra
  backdrop capture or player/Visualizer restart. Require lead and operator review.
