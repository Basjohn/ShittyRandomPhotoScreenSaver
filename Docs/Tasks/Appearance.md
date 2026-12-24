# Complete material work, M4 and Theme Studio

[Return to the live plan](../../Current_Plan.md) · Temporary checklist · Repository paths start at the root.

## Summary

The temporary checklist for finishing the material work (light themes still nearly opaque in the saver, fullscreen Now
Playing fills), then the M4 Unified Appearance Theme, then Theme Studio. M4 folds the separate Settings and Widget
themes into one typed, versioned theme with separate Settings and Widget projections, and carries bordered/borderless
theme semantics and the Style Overrides move. Theme Studio is delivered only after M4 meets its requirements. The boxes
below own the status.

## Index

- [1B.8 Light themes are practically opaque in the saver (M3 waits behind the native
  core)](#1b8-light-themes-are-practically-opaque-in-the-saver-m3-waits-behind-the-native-core)
  - [Material track](#material-track)
  - [M4 Unified Appearance Theme](#m4-unified-appearance-theme)
  - [Theme Studio](#theme-studio)

### 1B.8 Light themes are practically opaque in the saver (M3 waits behind the native core)

#### Material track

**Context**

- Material track (operator, 11 Nov: proper transparency on light themes, no inset while keeping the material on all
  themes, border materials). One agent, one shader, in this order, each its own reviewed checkpoint.
- Contract: `Docs/Architecture/Card_Surface_Materials.md` ("M1 dark-ink rule"; it also holds M1, M2, M2b and the 12
  Nov follow-ups with their evidence folders).

**Open work**

- [ ] **Fullscreen Now Playing's fills:** Media Bar Fill Opacity and Card Fill Opacity are built (Visualizers →
  Fullscreen Mode → Now Playing). Left: hidden captures with the card on and off over a bright and a dark Visualizer
  frame, text contrast measured.
  - [ ] **Seekbar track and progress-fill surface investigation (do not dismiss):** inspect the ordinary Media seekbar
    and fullscreen Now Playing seekbar separately for their semantic RGBA fill, alpha/composition and existing
    material-source availability. Compare a subtle inherited material where the true underlay is available with
    semantic Normal translucency where it is not; preserve separate track/fill roles, progress legibility, scrubbing
    hit targets and controls. Decide by screenshots and GPU timing rather than dismissing thin geometry or requiring a
    new blur pass.

- [ ] Each step: `.qsb` regenerated, the SURFACE block kept identical across its three shader files, one focused
  GPU before/after, lead pixel review on the operator's two wallpapers.

#### M4 Unified Appearance Theme

- **Who and when (lead, 22 Dec, on the operator's question):** the theme model, its migration and its proof can go to
  one agent beside the primitives, in stages with an audit after each, as soon as a slot is free. It stays out of
  `core/settings/visualizer_mode_settings.py` and the presets, which the primitives are changing, and follows
  `Docs/Architecture/Settings_Architecture.md`. Theme Studio's design stays with the lead and starts once the migrated
  model is merged.
- **State, 22 Dec:** the document, both projections, the one list and choice, and the conversion of older profiles are
  built and wait for acceptance (`[~]` boxes in [the sheet](Design/M4_Appearance.md)). The three-state border choices
  and Guided Setup's third choice are built with Theme Studio's first stage. Style Overrides stand on the Themes page,
  and the colours that did not read are corrected.
- [ ] **M4 Unified Appearance Theme (operator, 16 and 23 Nov):** independent current-product QoL, after 1B.8 M3 / 1.7b
  material-border rendering and its proof. Consolidate the separately selected
  Settings and Widget themes into ONE typed, versioned Appearance Theme, one chosen ID and one global selector. Keep
  separate actual native Settings-HWND and Qt Quick rendering projections. Current linked pairs and mirror generation
  are transitional, not the desired permanent architecture.
  - [~] (built 22 Dec, `ui/appearance_roles.py`) Shared semantic roles with independently authored Settings / Widget
    scopes: surface colour/material, **surface transparency bias** (neutral 0), border-surface colour/material, **border
    transparency bias** (neutral 0), **border thickness** and **four-corner curvature** (correct concentric inner edge;
    not the Settings and Studio windows' own corners, whose radius is Windows'), plus typography/contrast. The skinning
    system does not own these global renderers. Neutral user Style Overrides inherit the authored theme value; nonzero
    user biases are relative adjustments applied once.
  - [~] Retire roles left unused by the 22 Nov tile unification (System Stats' `metric_surface_color` and its theme
        role; tiles now take `tile_wash`) when the themes are regenerated here. That one is gone (22 Dec); the roles
        nothing draws are listed in [the side defects](SideDefects.md) for the format's next version.
  - [~] Borderless on the one unified theme page (operator, 28 Nov): today it sits on only one of the two theme pages;
    it belongs on both, so it lands here when the unification leaves a single page.
    Named by the operator on 4 Dec: the unified page carries two buttons, "Borderless Settings" and "Borderless
    Widgets", each a two-line label in one button (the treatment built with the Borderless Settings box in section 1).
  - [~] **Bordered and borderless as theme semantics (operator, 11 Dec).** Built 22 Dec: [how it
        works](../Architecture/Settings_Theme_Architecture.md#bordered-borderless-and-shared-controls).
    - A theme declares its preferred presentation, bordered or borderless, for Settings and for widgets.
    - Borderless Settings and Borderless Widgets stay as the user's overrides, each with three states: Theme,
      Bordered, Borderless.
    - The user's Borderless has the highest precedence, as today (`with_borderless` after family resolution,
      `rendering/quick/widgets/theme_projection.py:34-77`; `core/settings/surface_borders.py`).
    - Every built-in theme declares bordered, so the default look does not change, and an existing user's stored
      choice maps to its explicit state.
    - This replaces `Docs/Architecture/Settings_Theme_Architecture.md` line 71's rule that Settings borderless is
      separate from theme identity.
  - [~] **Style Overrides move** from Widgets > General to the Themes page's second pill, beside the other overrides
        (operator, 11 Dec; built 22 Dec, `ui/tabs/style_overrides.py`).
  - [~] **Guided Setup's Borderless step gets a third choice, "Let My Theme Decide", with no preview** (operator, 11
    Dec; built 22 Dec, the Ready summary names it). The two existing choices keep their stills
    (`ui/onboarding/basic_pages.py:439-514`, `Docs/Reference/Guided_Setup.md` lines 51-55). The Ready summary and step
    label boxes in the QoL list name three choices once this lands.
  - [~] The overlay roles seeded in the QoL round (`overlay.control.*`, `overlay.paused`) move into the unified theme
    with the other roles; their defaults stay today's look.
  - [~] **Semantic completeness alongside unification (operator, 18 Nov; built 22 Dec, [the
    roles](Design/M4_Appearance.md)):** typed roles for the elements that genuinely have an authored surface/ink purpose
    (the Media Control Bar, volume child, branded headers, seekbar track/fill, overlay controls), each seeded with
    today's effective value so the default theme is visually unchanged, proved by before/after pixels before any
    re-authoring; fullscreen Now Playing's two fill-opacity biases stay neutral zero adjustments. Detail:
    `Docs/Architecture/Settings_Theme_Architecture.md`, "M4 Unified Appearance Theme".
  - [~] **Media application-volume child border thickness becomes semantic (operator, 19 Nov; built 22 Dec):** a typed
    `media.volume.outline.width` role (baseline the current 2.5 logical px) that the Widgets -> Media -> Volume Control
    Outline Width setting then overrides; an untouched value inherits the theme, non-default widths (zero included)
    survive migration.
  - [~] **Hierarchical sub-semantics (operator, 20 Nov; built 22 Dec, a role names its parent), if architecture and cost
    allow:** resolved once at theme load and on change into flat per-element values (zero recurring work; precedence
    element, role, theme default, user Style Override), no sub-semantic authored where today's look comes from the role.
  - [~] **Theme-authored legibility guard per eligible surface (built 22 Dec, `*.guard`):** a typed on/off with the same
    precedence, defaults mirroring each component's current guard state; no global switch, no duplicate shader or
    capture.
  - [~] (built 22 Dec, the colours corrected 23 Dec) Regenerate the curated themes semantically into the new format (old
    bundled pairs need not be byte-identical); retire the duplicate catalogues and mirror sync after accepted
    projection; convert user themes and Custom values in a bounded one-time importer or back them up (no silent
    deletion); author the colour fixes in the same pass (the accent-collapse and sub-3:1 accents on eight dark themes
    and the raw Widget Theme roles failing `tools/theme_legibility.py`; figures in the same section).
  - [~] **The older pairs and their tools go** (operator, 24 Dec: "Aren't Theme Foundry and Widget Theme Foundry dead
    tools now that we have Theme unification and Theme Studio?"). Built and checked by the lead 24 Dec (Studio, theme,
    installer and Godzip tests, the Linux install tests under Debian); closes with the build ordered for it:
    - [~] A shipped theme's `.srappearance` document is its own source. `tools/ship_theme.py` takes a theme the Theme
      Studio exported into `themes/`; `tools/theme_legibility.py` reads documents.
    - [~] Gone: the 118 `.srtheme` and 118 `.srwtheme` files, the Theme Foundry, the Widget Theme Foundry, the Theme
      Sorter with its guide, both generators, their tests and Godzip's three cards. `themes/shipped-older-themes.txt`
      stays as it is.
    - [~] Both installers, `build_layout.ps1`, `build_runner.py` and the Linux package neither ship nor ask for the
      pairs. The installers' "Replace Installed Themes" task and the Linux `--keep-themes` governed nothing else, so
      they went too. No installer clears the older files of an earlier version: they can be the user's own.
    - [~] Our tools' own colours (`tools/godzip_themes/`) and the capture tools' `--theme` read documents.
    - Stays: the readers of the older files, which convert an older profile (`Persisted_Input_Compatibility.md`).
    - [~] What an upgrade does (lead, 24 Dec): a theme SRPSS shipped comes over as it ships today, half by half, so a
      user of 5.2.0 gets the legibility fixes, as the installers' ticked task gave them. A theme file the user made or
      edited keeps its look and becomes a theme of their own; the old task wrote over an edited one. "Not all of it
      could be found" is said only for a half that neither a file nor a shipped document has.
  - [ ] Prove dark/light/material themes, Settings, Context Menu, Media and ordinary widgets; neutral and non-neutral
    surface/border bias, border width/curves, flat/material fallback, DPR 100 and 150%, real bright/dark
    backgrounds, hot selection, legibility and no extra underlay capture. The M3 material-border pass and native
    corner constraints remain independent renderer contracts.

#### Theme Studio

- [~] [Theme Studio](Design/Theme_Studio.md) from **Settings → Themes → OPEN STUDIO**: in main since 23 Dec. Close once
  the operator has used it and the last proof of [M4](Design/M4_Appearance.md) above has passed.
