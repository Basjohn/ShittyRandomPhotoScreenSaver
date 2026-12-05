# Theme hardcoded colour inventory — 5 December 2026

**Status: static source inventory.** Source HEAD: `2b3224889a8dd6031d28ec47a5fd32c77d66fc10`. Exact line numbers refer to that tree. No theme changes or roles are proposed here. Values in QML hex are `#AARRGGBB` when eight digits. A property default is not necessarily the effective production value: callers frequently supply resolved colours or explicit user overrides.

## Method and boundary

Reviewed theme contracts in `Index.md`, `Spec.md`, `Docs/Architecture/Settings_Theme_Architecture.md`, `Docs/Architecture/Card_Surface_Materials.md`, `Docs/Guides/Custom_Style_Implementation.md`; traced selected consumers below to `ui/widget_visual_roles.py` and `rendering/quick/widgets/media.py`. Settings colours, shadows, gradients and native tint are owned by `ui/settings_theme_spec.py`; runtime core colours and material by `ui/widget_theme_spec.py`, optional colour inheritance by `ui/widget_visual_roles.py`, and family overrides precede those roles. Runtime material recipes use `MaterialSurface.qml` and `shaders/surface_material.frag`; native Settings recipes use `NativeBackdropStyle.native_tint`. These recipes are rendering constants, not authored theme seeds.

Search used QColor, named colours, RGB/RGBA, hex, QML opacity/vector and alpha operations, plus a separate numeric-tuple pass. Paint consumers and role chains were traced by hand where stated in this report; Settings and QML source-assisted classifications are retained with their provenance in the companion table. Regex is discovery, not proof: colour values can arrive through models, helpers, tuple literals, shader arithmetic, resources or computed properties. The file ledger reports the scan boundary and residual classification quality per file. Theme-authored seed maps, technical mask/transparency colours and visualizer scene art are distinguished from independently authored UI paints. Shipped preset values and names are omitted. Zero/one lifecycle fade endpoints are distinguished from authored state alpha. No pixel, runtime, native-material or performance validation was performed.

## Traced sites

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/settings_dialog.py:166` | `QColor(100, 100, 100, 70)` | Settings custom title label drop shadow | Fixed local `QGraphicsDropShadowEffect`; no role is read at this site. Settings shadow vocabulary is `SettingsThemeSpec.shadows`. |
| `ui/widgets/continuous_border.py:192` | `QColor(0,0,0,51)` or `QColor(255,255,255,51)` | Optional Settings content-frame readability veil | Chooses black/white from `panel.group.text` lightness; `panel.border` supplies the separate stroke. Veil colours/alpha have no role read here. |
| `ui/widgets/outlined_button.py:112` | `QColor(0,0,0,150)` | Enabled checked outlined button's inset shadow | Fixed local paint; border colour is separately resolved by `_border_color()`. |
| `ui/onboarding/selection_pages.py:463`, `:465` | `QColor(0,0,0,165)`, `QColor(245,247,250)` | Onboarding selection frame's progress badge fill and text | Fixed local painter colours; no theme role read here. |
| `ui/tabs/widgets_tab_defaults.py:326-329` | `#7fe0a3`, `#ffbd70`, `#ff8585`, `rgba(255,255,255,175)` | Cache operation success, warning, error and information status text | Fixed trailing styles; no role read at these sites. |
| `ui/tabs/widgets_tab_steam.py:218-221`; `ui/tabs/shared_styles.py:1700-1701` | `#72d696`, `#efad5a`, `#ed7777`, `#d0d0d0` | Steam connection status text states | Fixed shared ready/attention colours and local error/pending colours; no theme role read at these sites. |
| `ui/settings_theme_spec.py:80-85` | Frosted white mix `0.5`, alpha floor `176`; Mica floor `216`; Smoked desaturation `0.6`, black mix `0.5`, alpha floor `168` | Native material tint derivation | `NativeBackdropStyle.tint` owns the authored input; recipe coefficients are fixed by `NativeBackdropStyle.native_tint`, not separate roles. |
| `rendering/quick/qml/MediaSeekBar.qml:20-21` | `#4dffffff`, `#ffffffff` | Seek track and fill component fallback | `media.progress.track` / `media.progress.fill`, `ui/widget_visual_roles.py`; Media model applies explicit overrides first (`rendering/quick/widgets/media.py:437-445`). |
| `rendering/quick/qml/MediaSeekBar.qml:23`, `:25` | `#00000000` | Seek shadow and glow component fallback | `media.progress.shadow` / `media.progress.glow`, same role owner; actual Media caller supplies model values. |
| `rendering/quick/qml/MediaSeekBar.qml:59` | Fill RGB with alpha `0.18` | Hover seek preview | `media.progress.fill` supplies RGB; this alpha is fixed locally and has no independent role at this site. |
| `rendering/quick/qml/MediaTransportBar.qml:29-30` | `#b3101010` | Flat and material transport surface fallback | `media.transport.surface` supplies ordinary flat bar; ordinary material fill instead comes from `media.volume.track` via `MediaPresentation.qml:879-880`. The two are distinct inputs. |
| `rendering/quick/qml/MediaTransportBar.qml:33`, `:36`, `:40` | `#ffffffff`, `#66ffffff`, `#66ffffff` | Transport icons, separator, outline fallbacks | `media.transport.icon` and `media.transport.border`; model deliberately supplies the border colour for separators too (`media.py:382-404`), despite a legacy `media.transport.separator` role existing. |
| `rendering/quick/qml/MediaTransportBar.qml:43`, `:57`, `:196` | `#00000000`, `#ffffffff`, `#ffffffff` | Transport shadow, material contrast text and glyph defaults | Caller-provided shadow/text and `media.transport.icon` respectively; separate hardcoded fallbacks, no independent shadow role established here. |
| `rendering/quick/qml/MediaTransportBar.qml:114` | tint alpha scale `0.4` | Transport child material | Fixed multiplier over resolved fill; `media.volume.track` covers its ordinary material tint colour, not this multiplier. `ChildMaterialSurface.qml:72-73` applies it. |
| `rendering/quick/qml/MediaTransportBar.qml:207` | `available ? (interactionEnabled ? 1.0 : 0.68) : 0.25` | Transport glyph state opacity | `media.transport.icon` covers base colour; no separate state-opacity role read here. |
| `rendering/quick/qml/MediaPresentation.qml:22-25` | outline alpha times `0.8` when card border material active | Volume track and level outline | `media.volume.outline` owns base colour; multiplier fixed in paint owner. |
| `rendering/quick/qml/MediaPresentation.qml:587` | `metadata.stateFits ? 0.62 : 0.0` | Media metadata state ink | Model text colour; fixed state opacity. |
| `rendering/quick/qml/MediaPresentation.qml:1160` | tint alpha scale `0.4` | Volume track child material | `media.volume.track` base tint; multiplier fixed locally. |
| `rendering/quick/qml/BrandedHeader.qml:23`, `:30`, `:39`, `:41` | `white`, `transparent`, `white`, `white` | Header logo tint, fill, border, text component defaults | `header.fill`, `header.border`, `header.text` and family subroles via `ui/widget_visual_roles.py`; logo tint separately supplied by caller. Defaults alone do not establish effective colours. |
| `rendering/quick/qml/BrandedHeader.qml:42` | text alpha times `0.72` | Secondary header text | `header.text` base; fixed derived alpha. |
| `rendering/quick/qml/BrandedHeader.qml:57`, `:62` | `#54000000`, `#55000000` | Header text and surface shadow fallbacks | Callers can supply shadow values; no independent Widget Theme colour role identified for these defaults. |
| `rendering/quick/qml/BrandedHeader.qml:120` | tint alpha scale `0.4` | Header child material | `header.fill` supplies base; fixed multiplier applied by `ChildMaterialSurface.qml:72-73`. |
| `rendering/quick/qml/MaterialSurface.qml:24-29` | border `#e6ffffff`, face `#b3101010`, text `#ffffffff`; legibility ink alpha `* 0.55` | Shared shader input fallbacks and contrast guard | Host supplies semantic face, border and text; legibility alpha is renderer-owned fixed calculation. |
| `rendering/quick/qml/MaterialSurface.qml:47-57` | `parameters` vectors for acrylic, glass, frosted, mica, smoked | Shared material blur, tint opacity, saturation, haze, smoke and contrast treatment | Widget Theme `surface_material` selects material; face tint comes from host semantic. Recipe vectors are fixed renderer coefficients, not authored roles. |
| `rendering/quick/qml/MaterialSurface.qml:61-67` | `borderParameters` vectors for same materials | Shared material border ring | Host border colour/material; fixed no-legibility coefficients. One shader/backdrop, not an independent backdrop capture. |
| `rendering/quick/qml/ExpandedVisualizerOverlays.qml:795`, `:817` | `0.88`, `0.75` | Now Playing secondary metadata opacity | Resolved overlay text colour; no separate opacity role read at these sites. |
| `rendering/quick/qml/ExpandedVisualizerOverlays.qml:853-858` | Seek fallback track `#4dffffff`, fill `#ffffffff`, shadow/glow `#00000000` | Fullscreen Now Playing seek bar | `seekLook` obtains the Media model look: `media.progress.track`, `.fill`, `.shadow` and `.glow`, subject to explicit Media overrides; these literals are fallback values. |
| `rendering/quick/qml/ExpandedVisualizerOverlays.qml:913-927` | bar fallback `#b3101010`; `materialMode: "normal"`; `bar_fill_opacity_adjust` | Fullscreen Now Playing transport fill | `mediaLook` supplies the Media model resolved `media.transport.surface`, and a separate neutral-zero adjustment is intended to modify its Normal alpha. It deliberately composites over visualizer pixels without the wallpaper backdrop. See the reproduced source-seam projection issue below. |
| `rendering/quick/qml/SystemAudioOSDPresentation.qml:106` | muted `0.37`, otherwise `1.0` | System OSD accent level opacity | `system_audio_osd.accent` is base role; fixed state multiplier. |
| `rendering/quick/qml/OverlayCard.qml:15-16`, `:30`, `:65` | `#b3101010`, `#e6ffffff`, `#ffffffff`, `#96000000` | Shared card fallback face, border, contrast ink and shadow | `card.background`, `card.border`, `card.text` in `ui/widget_theme_spec.py` cover semantic colour inputs; family overrides precede theme. Shadow is separately configured. |
| `rendering/quick/qml/ContextMenu.qml:18-32` | `#f21b1d24`, `#d8f3ff`, `#f6f8ff`, `#4f77b9e8`, `#59778a`, `#b9eaff`, `#82cdff`, `#f21b1d24`, `#d8f3ff`, `#f6f8ff`, `#4f77b9e8`, `#b9eaff`, `#334e718b`, `#b9eaff`, `#82cdff` respectively | Menu/submenu face, border, text, selected face, separator, indicator border/fill and checked variants, in declaration order | Corresponding `context.menu.*` / `context.submenu.*` roles: core owner `ui/widget_theme_spec.py`; indicator roles `ui/widget_visual_roles.py`. These are component fallbacks, not necessarily effective theme values. |
| `rendering/quick/qml/ContextMenu.qml:200`, `:392` | enabled `1.0`, disabled `0.45` | Menu and submenu row opacity | Base colours are menu roles; fixed disabled row multiplier is distinct. |
| `rendering/quick/qml/WeatherPresentation.qml:743` | `#eb67c1f5` | Weather missing-configuration action text | Missing state uses fixed blue directly, with no theme role; other states use model text, resolved via `resolve_primary_text_color` in `rendering/quick/widgets/weather.py:273-280` (family override then `card.text`). |
| `rendering/quick/qml/WidgetHoverEditGlyphs.qml:14-16` | `#d51b1e23`, `#c0777d86`, `#f2f4f7` | Edit-hover button surface, border, ink | Fixed local properties; no role read in this component. |
| `rendering/quick/qml/WidgetHoverEditGlyphs.qml:303`, `:305`, `:310` | `#e51d2634`, `#bdc38e88`, `#f6f6f8` | Edit-hover tooltip fill, border, text | Fixed local paint; no role read at these sites. |

## Independent surfaces identified

Settings shell and native backdrop; Settings controls and popups; ordinary card and border; branded header; Media transport surface, volume track and filled level, mute child, seek track/fill/glow/shadow; Context Menu and submenu; fullscreen Now Playing card, bar, artwork frame and controls; edit-hover and layout controls; system audio OSD. Their existence as separate surfaces does not itself decide that each needs a new theme role. Header, transport and volume children share the existing per-display backdrop when material is active; fullscreen Now Playing uses Normal. Existing explicit family overrides must be included when deriving any future baseline.

## Additional Settings paint helpers

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/widgets/bucket_tree.py:127` | rail colour alpha times `0.42` | Settings bucket hierarchy connector rails | `SettingsThemeSpec.bucket_rail_color()` supplies the RGB/alpha; multiplier is fixed in the painter. |
| `ui/widgets/theme_filter.py:26` | input ink alpha times `0.75`, floor 1 | Theme-filter clear glyph | `control.input.text` supplies base colour, `ui/settings_theme_spec.py`; alpha transform is fixed locally. |
| `ui/widgets/theme_filter.py:77` | `setAlpha(255)` | Autocomplete popup surface | `combo.popup.surface` supplies RGB; painter replaces authored alpha with full opacity. |
| `ui/onboarding/arrange.py:170`, `:185` | selected accent alpha `255` and drop-target wash `34` | Arrange display target outline and wash | `control.list.selected_accent` supplies RGB; painter fixes the two alphas. |
| `ui/onboarding/arrange.py:209`, `:211` | fill alpha floor `225`; border alpha `255` selected / `225` hovered / `165` otherwise | Arrange widget tile fill and outline | `control.list.selected_surface` or `control.button.hover_surface` / `control.button.surface`, and `control.button.border`, supply RGB; state alpha is fixed. |
| `ui/onboarding/arrange.py:226` | `control.button.text` RGB with alpha `150` | Arrange tile size annotation | Existing `control.button.text` role covers base RGB, fixed annotation alpha. |
| `ui/onboarding/selection_pages.py:480-484` | border alpha `200`, track `190`, selected handle `235`, hovered handle `255` | Prominent onboarding scrollbar | `control.button.border`, `control.button.surface`, `control.list.selected_accent` supply RGB; each stated alpha is fixed in QSS helper. |


## Edit guide and shared capsule sites

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/CustomLayoutGuideUnderlay.qml:30`, `:43` | `#3a555a60` every fourth line, otherwise `#1c45494e` | Vertical and horizontal edit grid | Fixed local paint; no theme role is read. |
| `rendering/quick/qml/CustomLayoutGuideUnderlay.qml:55`, `:64` | `#7061666c` | Absolute display-centre cross, both axes | Fixed local paint; no theme role is read. |
| `rendering/quick/qml/CustomLayoutGuideUnderlay.qml:73` | `#746a6f76` | Safe-gutter frame | Fixed local paint; transparent fill is structural. |
| `rendering/quick/qml/CustomLayoutGuideUnderlay.qml:86`, `:99` | `#a8737981` | Vertical and horizontal centering snap guides | Fixed local paint; no theme role is read. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:22-24` | `#000000`, `#ffffff`, `#ffffff` | Edit close-button face, border, glyph properties | Fixed local paint properties; their callers include close and other editing controls. No theme role read here. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:28-31` | `#e01b1e23`, `#ee353a41`, `#c0777d86`, `#f2f4f7` | Transfer button face, hover face, border and glyph | Fixed local paint properties; no theme role read here. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:32-35` | `#d05f656d`, `#e6d7dbe0`, `#e06f757d`, `#f1d7dbe0` | Content-envelope frame, cage, pivot and pivot border | Fixed local properties; no theme role read here. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:3502-3503` | semantic anchor `#dc7a8088`, otherwise `#a85f656d` | Child role edit outline | Fixed state colours; no role read. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:3512` | `#df9ba1a9` | Child column span | Fixed local paint; no theme role read. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:3540`, `:3542`, `:3548` | `#eb252a30`, `#d08c929a`, `#e3e6e9ed` | Thin child move grip surface, border, mark | Fixed local paints; no theme role read. |
| `rendering/quick/qml/AchievementCapsule.qml:19-20`, `:23`, `:25`, `:28` | `#26c7d5e0`, `#91c7d5e0`, `#6ec7d5e0`, `#ffffffff`, `#54000000` | Achievement capsule fill, border, shelf separator, text and text shadow fallback | Achievement caller supplies model values (`AchievementPulsePresentation.qml:1406-1410`): fill and border resolve through `steam.metric.surface` and `steam.metric.border` with explicit family overrides (`rendering/quick/widgets/achievement_pulse.py:338-361`); shelf uses `steam.metric.separator`. Text and shadow come from the model. |
| `rendering/quick/qml/AchievementCapsule.qml:54`, `:119` | `#72000000` | Primary and detail capsule shell shadows | Fixed local shadow paint; no theme role read here. |

## Fullscreen Media look provenance

`ExpandedVisualizerOverlays.qml:69-100` obtains transport, seek and artwork properties from JSON emitted by `MediaPresentationModel.transportBarLook`, `seekBarLook` and `artworkLook` in `rendering/quick/widgets/media.py:1608-1668`. Thus the fullscreen transport surface, border and icon normally originate in `media.transport.surface`, `media.transport.border` and `media.transport.icon`; the material fill originates in `media.volume.track`. The fullscreen seek normally uses `media.progress.track`, `.fill`, `.shadow` and `.glow`, subject to explicit Media overrides. The QML literals listed above are missing-model/property fallbacks, not universal current values. Artwork border is the Media model's artwork setting. The overlay card's text is projected from `surface_text_color()` (`widgets/spotify_visualizer/expanded_overlays.py:66`); its border, card surface and shadow come from Visualizer card chrome, per that module's ownership comment.

**Reproduced source-seam defect:** `widgets/spotify_visualizer/expanded_overlays.py:34-62` omits `card_fill_opacity_adjust` and `bar_fill_opacity_adjust` from the projected overlay map, while `ExpandedVisualizerOverlays.qml:304` and `:923` read those keys. The lead checked non-default values through the source projection and found both absent. No native pixel validation was performed; inventory-only scope does not alter product code.



| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/shaders/surface_material.frag:108-111`, `:215-219` | White `vec3(1.0)` haze, multiplicative smoke darkening, tint alpha interpolated between material coefficients | Shared material face and border shading | The host provides semantic face/border tint; fixed coefficients are `MaterialSurface.qml` vectors. Shader white/black treatments are renderer recipe, not authored colour roles. |
| `rendering/quick/qml/shaders/surface_material.frag:120`, `:124`, `:126-127`, `:225` | `0.35 + 0.65 * facing`, `0.10 * sheen` | Shared material face/ring highlight | Fixed shader treatment modulated by material parameters; no separate theme role. |
| `rendering/quick/qml/shaders/surface_material.frag:152`, `:170`, `:179` | `vec3(1.0)` | Material contrast-guard lift for dark ink | Technical contrast correction from host ink and guard calculations; not an independent authored surface colour. |

### Further custom-layout paint sites

These edit-only paints read no Widget Theme role in `CustomLayoutOverlay.qml`; inherited property references are traced to that file's declarations above. `transparent` fills are structural and opacity `0`/`1` on animation/visibility branches is presentation state, rather than a new colour authority.

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/CustomLayoutOverlay.qml:200`, `:213` | `#aa696f77` | Vertical/horizontal active alignment guides | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:423-424` | `#fff4f4f4`; `0.35` with content envelope else `1.0` | Edit frame border and opacity | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:557-558` | white `#ffffffff` outer stroke, black `#ff000000` inner stroke | North indicator canvas strokes | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:955`, `:957`, `:962` | `#e51d2634`, `#bdc38e88`, `#f6f6f8` | Edit tooltip fill, border, text | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:1449`, `:1451-1453` | viewport `#e74b5057`/`#ff20242a`, otherwise `#fff4f4f4`/`#ff222222`; `0.22` when envelope and idle else `1.0` | Parent corner resize handle face, outline, state opacity | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:1537`, `:1539-1542` | viewport `#c85f656d`/`#ff252a30`, otherwise `#c84b5058`/`#ff1a1e23`; `0.22` when envelope and idle else `1.0` | Parent edge resize handle face, outline, state opacity | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:1691`, `:1702`, `:1704`, `:1709` | `#a9656b73`, `#d83e434a`, `#e89ba1a9`, `white` | Column rail, grip fill, grip border, arrow | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:1839`, `:1850` | semantic `#dc7a8088` else `#b4666c74` | Child vertical/horizontal alignment guides | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:3709`, `:3711`, `:3715` | `#e02b3036`, `#d0767c84`, `#f0e7eaed` | Child alignment-flip badge face, border, glyph | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:3787`, `:3789` | `#e0767c84`, `#ff252a31` | Child corner resize handle face and border | No role read locally. |
| `rendering/quick/qml/CustomLayoutOverlay.qml:3891`, `:4042` | `#efc5c9ce`, `#dc737981` | Child horizontal-rail edge grip; content corner diagonal | No role read locally. |

### Resource artwork paint sites

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/assets/ui/icons/circle_checkbox_checked.svg:2-4`; `circle_checkbox_checked_hover.svg:2-4`; `circle_checkbox_unchecked.svg:2-3`; `circle_checkbox_unchecked_hover.svg:2-4` | Black `#000000` stroke at opacity `0.7`, white `#ffffff` stroke and dot, hover checked `#999999` dot, unchecked hover white dot at `0.4` | Settings circle checkbox indicator source artwork | `ui/tabs/shared_styles.py:870-904` uses `control.checkbox.text` for dark-ink theme recolouring of exact white, inverts under-stroke, and otherwise uses original artwork. Gray hover dot and opacity are fixed in source. |
| `ui/assets/ui/icons/combobox_closed.svg:4-6`; `combobox_closed_hover.svg:4` | shadow `0.8`, body `#282828`, outline `#fff` | Packaged combo icon SVG artwork | Resource aliases exist; current runtime consumer and role coverage not established by filename search, so do not assume these resources paint current combo controls. |
| `ui/assets/branding/logos/gmail-archive.svg:2` | `#f2f2f2` | Gmail archive action artwork | Used by `rendering/quick/widgets/gmail.py:68`; no theme-role recolour established for source artwork. |
| `ui/assets/branding/logos/gmail-envelope.svg:2-4`; `gmail-read.svg:2-4` | white `#ffffff`, near-black `#050505` | Gmail unread/read envelope source art | Model uses packaged PNG variants (`rendering/quick/widgets/gmail.py:63-64`), not these SVG paths directly; raster equivalence and theme recolour not verified. |
| `ui/assets/branding/logos/gmail-spam.svg:2-4`; `gmail-trash.svg:2-7` | `#ffcc00`, `#ff5555` | Gmail spam/trash source art | Model uses packaged PNG variants (`rendering/quick/widgets/gmail.py:69-70`); raster equivalence and theme recolour not verified. |
| `ui/assets/widgets/system/system_stats_tools.svg:2` | `#ffffff` | System Stats tools logo | Resource used by `rendering/quick/widgets/system_stats.py:52`; consumer tint chain still requires review. |

### Feed presentation

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/FeedPresentation.qml:288-290` | card shadow alpha `* 0.45` | Feed branded header shadow | Card shadow input from host; fixed scale in QML, no independent role. |
| `rendering/quick/qml/FeedPresentation.qml:316-318`, `:404-405` | text alpha `* 0.70`, `* 0.20` | Header subtitle and divider | Feed model text comes from family/theme resolution; multipliers fixed locally. |
| `rendering/quick/qml/FeedPresentation.qml:344`, `:357-358` | disabled refresh opacity `0.45`; hover border `white` | Feed refresh action and hover frame | Base header text supplied by feed model; white hover border and opacity fixed locally. |
| `rendering/quick/qml/FeedPresentation.qml:505-506`, `:565-566` | hover wash white alpha `0.065`; hover frame `white` | Feed list row hover wash and artwork frame | Fixed hover colours; non-hover frame uses model header border. |
| `rendering/quick/qml/FeedPresentation.qml:575-576`, `:611-612`, `:632-633` | text alpha `* 0.12`, `* 0.58`, `* 0.70` | List row divider, age, summary | Model text colour, fixed alpha scales. |
| `rendering/quick/qml/FeedPresentation.qml:685-690`, `:805-810` | text RGB with alpha `0.055`; hover border white; text alpha `* 0.68` and `* 0.55` | Grid card fill, border, summary and age | Model text/header border; grid tint and state alpha fixed locally. |
| `rendering/quick/qml/FeedPresentation.qml:871-872` | hover border `white` | Grid artwork hover frame | Model header border when idle; white hover fixed locally. |
| `rendering/quick/qml/FeedPresentation.qml:1081-1082`, `:1112-1113` | text alpha `* 0.72`, `* 0.58` | Feed loading/empty/error/missing state and overflow footer | Model text colour; fixed scales. |


### Work-in-progress source accounting

The companion [candidate table](Theme_Hardcoded_Colour_Candidates_2026-12-05.tsv) records 2,325 lexical hits plus four sites from a bounded opacity-animation pass (2,329 rows total), and the [file ledger](Theme_Hardcoded_Colour_File_Ledger_2026-12-05.tsv) accounts for 600 scanned sources, including 410 with no lexical hit. Every row has a source classification, including direct table traces, runtime-model review, exclusions and dynamic bindings. Pure dynamic forwarding and zero/one lifecycle visibility are distinguished from fixed authored state alpha; nearby QML identifiers are context rather than guaranteed object ownership. Family QML extraction identifies model getters, with conditional and multiline source context retained for review. This is a static inventory, not a mathematical guarantee that search patterns found every possible paint site or a determination of effective values in every runtime configuration.

### Compiled theme role seeds

[Compiled role seed table](Theme_Compiled_Role_Seeds_2026-12-05.tsv) lists 227 source entries from the Settings colour, shadow and gradient maps and Widget colour map, preserving each role, literal/expression and source line. These are existing authored-role authorities and built-in fallbacks, not separate local paint decisions. `ui/settings_theme_spec.py:69-71` defines `TRANSPARENT = Rgba(0,0,0,0)`, `WHITE = Rgba(255,255,255,255)` and `BLACK = Rgba(0,0,0,255)` used by map entries. The compiled Settings backdrop seed at `:765-767` is mode `acrylic`, tint `Rgba(24,24,24,80)`; effective tint depends on the selected theme and material recipe, not this seed alone. Catalogued source seeds are not assertions about editable theme files.

### Friend Pulse presentation

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/FriendPulsePresentation.qml:578`, `:908` | event glow level `* 0.82` | Row/grid activity glow opacity | Accent from `steam.friend_pulse.accent` (`rendering/quick/widgets/friend_pulse.py:306-310`); opacity scale fixed. |
| `rendering/quick/qml/FriendPulsePresentation.qml:596-598`, `:925-927` | card shadow alpha `* 0.22` | Row/grid avatar contact shadow | Shared card shadow colour; fixed scale. |
| `rendering/quick/qml/FriendPulsePresentation.qml:611-612`, `:941`, `:1246` | accent RGB with fixed alpha `0.22`, `0.22`, `0.16` | Row/grid avatar fallback fill, state icon background | `steam.friend_pulse.accent` supplies RGB; local alpha replaces authored alpha. |
| `rendering/quick/qml/FriendPulsePresentation.qml:655-656`, `:681-682`, `:708`, `:981-982`, `:1014-1015`, `:1033` | hover `white` | Row/grid avatar outline, name and game text hover | Idle colours come from model; hover white fixed locally. |
| `rendering/quick/qml/FriendPulsePresentation.qml:721-729`, `:1049-1057` | pinned accent RGB alpha `0.34`; unpinned hover white alpha `0.16`; hover glyph white | Row/grid pin action fill and glyph | Accent from `steam.friend_pulse.accent`; alpha and hover white fixed. |
| `rendering/quick/qml/FriendPulsePresentation.qml:740-741`, `:1068-1069` | hover white alpha `0.14`, glyph `white` | Row/grid menu button hover fill and glyph | Idle glyph is model muted text; hover paint fixed locally. |
| `rendering/quick/qml/FriendPulsePresentation.qml:1317`, `:1319` | hover white alpha `0.12`, text `white` | Action-menu item hover | Idle text model colour; hover paint fixed locally. |

### Shared Settings QSS projections

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/tabs/shared_styles.py:172-176`, `:1130` | `rgb(channel * authored_alpha // 255)` | Solid combo-popup surface over black | `combo.popup.surface`; QSS renderer precomposes its authored RGBA, producing opaque output. |
| `ui/tabs/shared_styles.py:1443`, `:1450-1455` | RGB channels `* 0.55`, authored alpha retained | Checked compact action-button inset fill | `control.button.surface` supplies base RGBA; QSS helper fixes darkening factor. |
| `ui/tabs/shared_styles.py:758-853`, `:994-1017`, `:1105-1154`, `:1172-1173`, `:1190-1414`, `:1464-1582`, `:1616-1632`, `:1687-1764`, `:1787-1828`, `:1859-1910` | `@@color:...@@`, `@@rgba:...@@`, `@@gradient:...@@` and `_theme_*` calls | Shared input, stepper, popup, tooltip, button, navigation, source, shadow direction, mode, label and slider QSS | Each token names its existing `SettingsThemeSpec` colour or gradient role directly; these dynamic colour bindings are not independent fixed palette values. Values of compiled role seeds are in the companion seed table. This mapping does not cover QSS generated outside this file. |

### Gmail and Reddit presentation

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/GmailPresentation.qml:323-325`; `RedditPresentation.qml:251-252` | card shadow alpha `* 0.45` | Branded header shadow | Card shadow colour from host; fixed scale. |
| `rendering/quick/qml/GmailPresentation.qml:359-360`; `RedditPresentation.qml:291-292` | hover `white` | Refresh accessory outline | Idle model header border; hover white fixed locally. |
| `rendering/quick/qml/GmailPresentation.qml:553-557`; `RedditPresentation.qml:420-424` | model text RGB with alpha `0.065` | Message/post row hover fill | Family primary text resolves through theme/family override; alpha replaces base alpha locally. |
| `rendering/quick/qml/GmailPresentation.qml:640-641`, `:714-715`; `RedditPresentation.qml:528-529`, `:552-553` | hover `white` | Gmail message subject/separator and Reddit post title/separator | Idle text or `gmail.separator` / `reddit.separator`; hover white fixed locally. |
| `rendering/quick/qml/GmailPresentation.qml:786-787`, `:819` | white alpha `0.12`, `white` | Gmail action-popup row hover fill and text | Idle surface/text derive `gmail.action.surface` / `gmail.action.text`, `ui/widget_visual_roles.py`; hover colours fixed locally. |


### Studio chrome boundary

Studio is a separate Visualizer authoring window, not an ordinary widget or fullscreen overlay. It derives chrome from the Settings theme, so the following is recorded for boundary review; its mode previews and authored scene colours remain scene art rather than UI theme authority.

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/qml/StudioShell.qml:23-43`, `:81`, `:86` | `tc` fallbacks, in declaration order: `#0b0d14`, `#121621`, `#181d2b`, `#7a6248`, `#3a3128`, `#9a7cff`, `#2c2350`, `#f0f0f0`, `#b8b8c0`, `#73737a`, `#1f1f1f`, `#2a2f3d`, `#ffffffb4`, `#e0605a`, `#05060a`, `#101010`, `#ffffff`, `#9a7cff`, `#b8b8c0`, `#6aa9d9`, `#e81123`, `#5a000000` | Studio palette fallback properties | `ui/studio/theme.py::studio_theme` projects active Settings roles into named chrome properties; these literals are fallbacks if a named projection is unavailable, not necessarily effective chrome. |
| `ui/studio/theme.py:23-31` | density `0.70`, floor `0.58`, `max(floor*density, authored alpha*density)` | Studio material panel alpha | Settings theme supplies surface colour and alpha; fixed density/floor and contrast guard are Studio projection. |
| `ui/studio/qml/StudioShell.qml:647-653`, `:671-676` | white and black alpha gradients, HSV rainbow and white marker | Colour picker saturation/value and hue guides | Colour-selection visualization; these fixed spectrum/mask colours are functional picker graphics rather than independently authored UI surface roles. |
| `ui/studio/qml/StudioShell.qml:1689-1690`, `:1706-1707` | `#55ffffff` to `#00ffffff`; background RGB alpha `0` to `0.78` | Studio preview sheen and fade | Chrome base colour from projected Settings theme; gradient alpha/white are fixed. |

### Other ordinary widget presentation

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/AchievementPulsePresentation.qml:407-409`; `AbandonmentIssuesPresentation.qml:376-378`; `GamesYouFollowPresentation.qml:120-122` | Card shadow alpha `* 0.45` | Family branded-header shadow | Card shadow from host; fixed alpha scale. |
| `rendering/quick/qml/SystemStatsPresentation.qml:214-218` | Card shadow alpha `* 0.42` | System Stats branded-header shadow | Card shadow from host; fixed alpha scale. |
| `rendering/quick/qml/AchievementPulsePresentation.qml:546`, `:912`; `AbandonmentIssuesPresentation.qml:587` | `#76000000` | Artwork/shelf backing shadows | Fixed local black shadow; no colour role read at those sites. |
| `rendering/quick/qml/AchievementPulsePresentation.qml:598`; `AbandonmentIssuesPresentation.qml:690` | hover `white` | Artwork frame hover stroke | Idle `steam.artwork.border`; hover white fixed. |
| `rendering/quick/qml/AchievementPulsePresentation.qml:1089`, `:1224`, `:1240` | pulse level `* 0.82`, `* 0.16`, `* 0.44` | Progress glow and text echo layers | Resolved progress colours; effect opacity scales fixed locally. |
| `rendering/quick/qml/AchievementPulsePresentation.qml:1099-1103`, `:1209-1213` | capsule fill alpha `* 0.72`, progress ring alpha `* 0.38` | Progress disc face and inner border | `steam.metric.surface` and resolved progress-ring colour; alpha scales fixed. |
| `rendering/quick/qml/AbandonmentIssuesPresentation.qml:775-779`, `:987-991` | text alpha `max(0.47, alpha * 0.72)` | Secondary text runs | Model text supplies colour; opacity floor and scale fixed. |
| `rendering/quick/qml/AbandonmentIssuesPresentation.qml:844-848`, `:972-976` | text RGB alpha `0.75`; accent RGB alpha `0.76` | Secondary detail and accent mark | Model text and `abandonment_issues.accent`; alpha replaced locally. |
| `rendering/quick/qml/GamesYouFollowPresentation.qml:304-305`, `:690` | tertiary text alpha `* 0.76`, separate text opacity `0.76` | Followed-game tertiary text | Model primary/text colours; fixed factors. |
| `rendering/quick/qml/GamesYouFollowPresentation.qml:352-354`, `:533-535`, `:583-585`, `:633-635` | card shadow alpha `* 0.22` | Contact shadows for followed-game artwork/tiles | Host card shadow; fixed scale. |
| `rendering/quick/qml/GamesYouFollowPresentation.qml:375`, `:732` | no-art opacity `0.48`, hover frame `white` | Game artwork placeholder and hover outline | Local opacity/white; no independent colour role at these sites. |
| `rendering/quick/qml/ClockAnalogueFace.qml:213-217` | analogue shadow alpha `* 0.84` | Analogue face shadow | Model `analogShadowColor`; fixed scale. |
| `rendering/quick/qml/MediaMetadataColumn.qml:163`, `:188`, `:247`, `:268` | text opacity `0.92`, album opacity `0.75` or `0` when it cannot fit, text opacity `0.92`, `0.75` | Media metadata text runs | Model text; fixed presentational opacity. Zero when hidden is visibility state. |

### Visualizer controls and fullscreen overlays

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/VisualizerPresentation.qml:157-158`, `:221`, `:389` | `#4c232323`, `#ffffffff`, `#96000000`, `#ffffffff` | Visualizer card face, border, shadow, surface text fallback | Actual host supplies Visualizer card chrome and Widget Theme surface ink; these are component defaults. Visualizer card-authored face/border remain distinct from generic theme art. |
| `rendering/quick/qml/VisualizerPresentation.qml:63`, `:648`, `:739` | `#f2f4f7`, `white`, `#f2f4f7` | Full-display arrow and camera glyph ink | Local canvas/glyph colour; no role read locally. |
| `rendering/quick/qml/VisualizerPresentation.qml:814`, `:816`, `:819-820`, `:832`; `:885`, `:887`, `:890-891` | face `#bb20262c`, border `#c2ffffff`, hover opacity `0.92`, camera glyph `white` | Camera-reset and expand circular controls | Fixed local paints/state alpha; no theme role read at those sites. |
| `rendering/quick/qml/VisualizerPresentation.qml:1023`, `:1025`, `:1031`; `:1052`, `:1054`, `:1059` | `#e61b1e23` / `#e51d2634`, `#bdc38e88`, `#f6f6f8` | Camera and expand tooltip faces, borders, text | Fixed local paints; no theme role read at those sites. |
| `rendering/quick/qml/VisualizerPresentation.qml:1200-1201`, `:1210`; `DisplayScene.qml:405-406`, `:415` | `#80000000` / `#99000000`, `#80ffffff`, `white` | Visualizer and display diagnostic HUD fill, border and text | Diagnostic UI fixed colours; no theme role read. |
| `rendering/quick/qml/ExpandedVisualizerOverlays.qml:48`, `:54`, `:58`, `:60`, `:122`, `:131` | border `#ffffffff`, card `#4c232323`, text `#ffffffff`, card shadow `#96000000`, text shadow `#d9000000` | Fullscreen overlay component chrome/text fallbacks | Actual border, surface and shadow are Visualizer card chrome; `cardTextColor` is projected Widget Theme surface text (`widgets/spotify_visualizer/expanded_overlays.py:66`). Text-shadow literal is locally fixed. |
| `rendering/quick/qml/ExpandedVisualizerOverlays.qml:533`, `:544`, `:562-563` | artwork border fallback `#ffffffff`, artwork shadow `#73000000`, note ink border RGB with alpha `0.55` | Fullscreen Now Playing artwork frame, shadow and missing-art note | Border is Media model artwork look; fixed fallback/shadow and note alpha. |
| `rendering/quick/qml/ExpandedVisualizerOverlays.qml:904`, `:916`, `:928-929`, `:932` | border `#ffffffff`, material fill `#b3101010`, icon `#ffffffff`, separator `#66ffffff`, shadow `#00000000` | Now Playing transport fallbacks | Model look supplies `media.transport.border`, `media.volume.track`, `media.transport.icon`, same border for separator and configured shadow; literals only apply absent look fields. Fullscreen transport uses Normal. |
| `rendering/quick/qml/WidgetHoverEditGlyphs.qml:84`, `:136`, `:147`, `:172`, `:180` | hover opacity `0.94`; ink `#f2f4f7` | Widget edit-hover control and drawn glyphs | Fixed local state opacity and glyph colour; no theme role read here. |
| `rendering/quick/qml/DisplayScene.qml:31-45` | Same menu/submenu fallback declarations as `ContextMenu.qml:18-32` | Display-level inputs to context-menu component | Existing `context.menu.*` and `context.submenu.*` roles from Widget Theme project into actual runtime; declaration defaults are fallback. |

### Runtime model tuple fallbacks

These tuples illustrate why QColor/hex scans alone miss paint values. They are model fallback inputs, not always rendered values: optional role resolution and explicit authored overrides can replace them. The second-pass tuple search is separately classified in the companion accounting TSV.

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/widgets/steam_common.py:116-131` | In declaration order `(240,144,45,230)`, `(255,230,180,220)`, `(255,255,255,255)`, `(43,43,43,255)`, `(154,154,154,200)`, `(255,255,255,255)`, `(12,15,20,230)`, `(255,255,255,175)`, `(255,255,255,38)`, `(105,115,124,255)`, `(105,115,124,255)`, `(23,27,32,255)`, `(199,213,224,69)`, `(199,213,224,199)`, `(199,213,224,99)`, `(199,213,224,110)` | Steam info face/border/text, tooltip face/border/text, artwork face/border/stripe/gradient stops, metric face/border/inner border/separator | Corresponding `steam.info.*`, `steam.tooltip.*`, `steam.artwork.*`, `steam.metric.*` resolved by `project_steam_semantic_palette` at `:134-175`; each family may supply a different local fallback. |
| `rendering/quick/widgets/achievement_pulse.py:316`, `:320-323` | `(12,15,20,230)`, `(199,213,224,255)`, `(105,115,124,255)`, `(105,115,124,255)`, `(23,27,32,255)` | Achievement artwork face, border, gradient stops | `steam.artwork.surface`, `.border`, `.gradient.start`, `.middle`, `.end`; family-local fallbacks passed into shared resolver. |
| `rendering/quick/widgets/abandonment_issues.py:311-320` | `(30,20,10,230)`, `(20,21,24,190)`, accent RGB alpha `199`, `(255,255,255,38)`, accent alpha `79`, `(72,48,32,150)`, `(18,20,23,205)`, accent alphas `69`, `199`, `99`, `110` | Info text, artwork surface/border/stripe/gradient, metric surface/border/inner/separator | Corresponding `steam.info.text`, `steam.artwork.*`, `steam.metric.*`; accent input resolves `abandonment_issues.accent`. |
| `rendering/quick/widgets/friend_pulse.py:313-316` | `(25,90,128,92)`, `(102,192,244,205)`, `(102,192,244,92)`, `(146,202,232,92)` | Friend Pulse metric face/border/inner/separator | Corresponding `steam.metric.*` through shared resolver. |
| `rendering/quick/widgets/games_you_follow.py:263-265` | `(38,51,69,230)`, `(102,192,244,230)`, `(237,246,252,245)` | Followed-game info face/border/text | `steam.info.surface`, `.border`, `.text` through shared resolver. |
| `rendering/quick/widgets/media.py:334-337`, `:383`, `:409-414`, `:420` | local border `(255,255,255,85)`, separator `(255,255,255,56)`, muted `(200,200,200,180)`; mute border `(255,255,255,65)`, inner `(0,0,0,60)`, muted icon `(200,200,200,180)` | Transport and mute local fallback colours | `media.transport.border`, `media.mute.border`, `.inner_border`, `.muted_icon` and semantic parent chain in `ui/widget_visual_roles.py`; explicit values are local fallbacks. |
| `rendering/quick/widgets/clock.py:436` | `QColor(0,0,0,230)` | Analogue clock shadow input | Fixed model style input; runtime shadow controls separately determine enabled/offset. |
| `rendering/quick/widgets/gmail.py:914`, `:921`, `:928`, `:935`; `reddit.py:886` | `(200,200,200,255)`, `(180,180,180,220)`, `(220,220,220,230)`, `(180,180,180,200)`; `(200,200,200,220)` | Gmail sender/read subject/timestamp and Reddit age local fallback colours | `gmail.sender`, `gmail.read_sender`, `gmail.read_subject`, `gmail.timestamp`, `reddit.age` role resolution follows each assignment in its source. |

Settings-side mechanical review covered 806 non-Studio UI candidate lines; its source classifications are incorporated in the candidate table. Pure forwarding has been distinguished from fixed paint, and manual entries in this report provide more exact owner evidence where needed.

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/tabs/widgets_tab_feeds.py:372` | `#FF9800` | Empty-publisher hint text | Fixed trailing QSS; no theme role read at this site. |
| `ui/tabs/widgets_tab.py:555`, `:560-561` | `rgba(255,176,82,235)` and link `rgba(255,176,82,255)` | Custom resize-lock notice and link | Fixed local QSS/markup ink; no theme role read at these sites. |
| `ui/settings_window_edge.py:124` | `QColor(0,0,0,CORNER_OUTSIDE_ALPHA)` | Native Settings window outside-corner painter | Technical nearly transparent corner/input mask, not an independently authored surface. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/widgets/system_stats.py:136-138`, `:187-200`, `:641` | metric surface `(35,46,62,188)`, border `(151,187,214,128)`, track `(8,14,22,176)` | System Stats metric palette fallback | `system_stats.metric.surface`, `.border`, `.track` are resolved, but current tile face uses `tile_wash(self.config.text_color)` at `:641` rather than the resolved metric-surface value; border and track are consumed by QML. |
| `rendering/quick/widgets/feeds.py:295`, `:300`, `:302`; `games_you_follow.py:246-248`, `:252` | text `(255,255,255,230)`, background `(35,35,35,255)`, border `(255,255,255,255)` | Feed and followed-game fallback card colours | Config/default lookup precedes these final fallbacks; runtime card roles and intentional family override resolve actual card output. |
| `rendering/quick/widgets/host.py:162`, `:165`, `:173`, `:200` | `QColor(16,16,16,179)`, `QColor(255,255,255,230)`, `QColor(0,0,0,150)`, `QColor(255,255,255,230)` | Generic card-style default face/border/shadow and surface text | Style container fallbacks; consuming family projections supply semantic card colours and settings-owned shadow. |


The separate [tuple candidate table](Theme_Tuple_Candidates_2026-12-05.tsv) retains 485 additional three/four-integer tuple matches, including geometry, already counted seeds and scene shader vectors. This table is a second-pass accounting index, not 485 additional colours: it classifies geometry, existing seeds, model fallbacks, technical colours and scene-only data. Source rows with independent UI paint or fallback purposes are explained above.

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/settings_material_underlay.py:13-14` | dark `Rgba(30,30,32,255)`, light `Rgba(224,225,228,255)` | Non-Windows neutral material underlay for Settings | Fixed platform substitute selected by theme polarity; `window_surface()` applies the authored material tint above it. Windows uses native blur instead. |

### Independent material consumers

| File:line | Value / expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/MediaPresentation.qml:962-967`, `:974-992` | Mute Normal gradient alpha `min(1, fill.a * 0.95 + 30/255)` top, `fill.a * 0.85` bottom; child material uses fill | System mute button face | `media.mute.surface` supplies colour; fixed Normal-gradient alpha treatment; material child shares card backdrop and its default tint multiplier. Border is `media.transport.border` (`:954`), not `media.mute.border` at that site. |
| `rendering/quick/qml/MediaPresentation.qml:1152-1161`, `:1262-1268` | Track tint multiplier `0.4`, both child guards `false`; fill child uses default tint multiplier | Media application-volume track and filled level material | `media.volume.track` and `media.volume.fill`; distinct material children share backdrop, no text guard. Outline is `media.volume.outline` with fixed material-border adjustment noted above. |
| `rendering/quick/qml/MediaTransportBar.qml:98-114` | tint multiplier `0.4`; guard off | Media transport material | Separate child chooses/inherits material and uses resolved volume-track tint; Normal uses transport surface. Shared backdrop, not separate capture. |
| `rendering/quick/qml/BrandedHeader.qml:111-124` | tint multiplier `0.4`; guard on | Branded header material | `header.fill`; separate header material selection and guard over shared backdrop. |
| `rendering/quick/qml/AchievementPulsePresentation.qml:1140-1160`, `:1176-1200` | Ring own choice/guard; disc tint multiplier `0.65`, guard on | Achievement progress ring and disc materials | Ring colour from model; disc tint `steam.progress.disc` (`rendering/quick/widgets/achievement_pulse.py:363-368`). Both reuse shared backdrop. |
| `rendering/quick/qml/ContextMenu.qml:139-144`, `:355-360` | menu and submenu material derived from selected material and their own semantic face | Context menu and submenu faces | `context.menu.surface` and `context.submenu.surface`; same shared material backdrop. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `core/settings/surface_opacity.py:39`, `:65-66` | Widget baseline `-0.35`; Settings material density baseline acrylic `-0.10`, frosted `-0.20`, mica `-0.20`, glass `+0.10`, smoked `-0.10` for dark surfaces | Shared semantic surface-density projection | `core/settings/surface_opacity.py` is the mapping owner. These are fixed calibration inputs applied to authored surface alpha and user adjustment, not independent colour roles. Transparent structural Settings surfaces remain zero (`:77-80`). |



| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/widgets/theme_projection.py:62`, `:65-69`; `abandonment_issues.py:1102`, `friend_pulse.py:1179`, `games_you_follow.py:409`, `system_stats.py:641` | `TILE_WASH_ALPHA = 0.055`; RGB from current text, alpha `round(255 * 0.055)` | Shared body tile wash in the four families | Body text resolves from family/Widget Theme; local helper intentionally replaces text alpha with a fixed wash alpha. No independent tile-fill role is read by this helper. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/theme.py:140`, `:145`, `:149`, `:157-160` | respective missing-role fallbacks `(255,255,255,255)`, `(60,60,60,120)`, `(60,60,60,120)`, `(255,255,255,255)`, `(170,170,170,255)`, `(102,102,102,255)`, `(255,255,255,255)` | Studio primary/secondary/disabled ink, panel and outline projection | `text.primary`, `panel.group.surface`, `text.secondary`, `text.disabled`, `panel.border` from active Settings theme; tuples are `KeyError` fallbacks. |
| `ui/studio/theme.py:189`, `:199`, `:208-209`, `:278`, `:294-296` | fallback tuples `(106,169,217,255)`, `(255,100,100,255)`, `(12,12,12,209)`, white `(255,255,255,255)`, white `(255,255,255,255)`, `(62,62,62,204)`, `(50,50,50,220)`, `(232,17,35,204)` | Studio focus, danger, title, outer edge, title-button states | Corresponding Settings `popup.input.focus_border`, `popup.icon.error`, `window.titlebar.surface`, `window.titlebar.text`, `chrome.outer_border`, `window.titlebar.button.hover`, `.pressed`, `window.titlebar.close.hover`. Tuples only cover missing roles. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/qml/StudioShell.qml:69-71`, `:108`, `:110`, `:193`, `:324`, `:346` | accent alpha `0.38`, `0.16`, `0.22`; lighter panel `1.18`, lighter/darker background `1.35`/`1.2`; darker accent `1.7`, lighter raised `1.4` | Studio glow, panel gradient, border and control-state treatments | Base projected Settings theme chrome tokens; transforms fixed in QML. |
| `ui/studio/qml/StudioShell.qml:211`, `:851`, `:1333`, `:1359`, `:2669`, `:2818` | disabled `0.45`, read-only `0.45`, pinned unselected `0.72`, selected/lit node `0.6`, excluded view `0.15`, invisible model item `0.5` | Studio button/editor, trace-node, view and mode-state opacity | Base theme/model colours; fixed state opacities. Lifecycle-only 0/1 visibility transitions are not separate authored colour roles. |
| `ui/studio/qml/StudioShell.qml:1308`, `:1358`, `:1407`, `:1710`, `:2093`, `:3522` | trace alpha multipliers `0.24`, `0.22`, `0.75`; accent alpha `0.10`, `0.05`, `0.18` | Studio trace, top sheen, group and camera edit accents | Projected Studio theme trace/accent RGB; QML fixes listed alpha transforms. |
| `ui/studio/qml/StudioShell.qml:1329`, `:2476`, `:2544`, `:2734`, `:2826`, `:4102` | `Qt.lighter` factors `1.3`, `1.3`, `1.15`, `1.4`, `1.35`; `Qt.darker` `1.15` | Studio lane, title, pill, panel, mode swatch and selection visuals | Base colour from projected Settings theme or model swatch; fixed transforms. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/widgets/achievement_pulse.py:1014` | invalid card accent fallback `QColor(199,213,224,255)` | Achievement accent model projection | Card data supplies valid accent; fallback local, rather than a direct theme-role read. |
| `rendering/quick/widgets/surface_material.py:204` | `Rgba(255,255,255,230)` | Material contrast text fallback | `card.text` resolved by Widget Theme semantic resolver; this is its local fallback. |
| `ui/styled_popup.py:590` | `QColor(255,255,255,255)` | Colour swatch without supplied initial colour | Swatch-specific value, supplied caller colour takes precedence; no theme colour read for this fallback. |
| `ui/tabs/widgets_tab_steam.py:1144-1146`, `:1905-1907` | fill `(11,16,22,230)`, text `(255,255,255,230)`, border `(229,237,244,216)` | Internal Steam family header colour compatibility fallbacks | Settings reads stored/default family colour for compatibility; runtime header resolves shared `header.fill`, `.text`, `.border`. These fallbacks do not reinstate a family header colour control. |


| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/cursor_controller.py:408`, `:412-413` | shadow `(0,0,0,153)`; light/dark pointer fill and outline `#fcfcfc` / `#000000` | Custom pointer pixmap polygon and shadow | Local cursor painter chooses contrast by pointer style; no theme role read. |
| `rendering/quick/cursor_controller.py:439-440`, `:467`, `:471`, `:492-493`, `:498`, `:504`, `:525-526` | shadow `(12,14,28,161)`, line `(246,248,255,235)`, gradient transparent black, inner `#ffffff`, center `(255,255,255,240)` to `(130,205,255,199)` | Custom crosshair, diamond, ring and center dot | Local cursor painter; no theme role read. Fade opacity at `:332-357` is lifecycle animation, distinct from these paint alphas. |

Boundary review outside the 600-file source scan: `core/windows/dwm_blur.py:72-78,122-147,164-175,198-210` packs the supplied theme backdrop tint for native Acrylic; Glass leaves native `GradientColor` at zero and Qt semantic surfaces provide tint. The zero is a native API convention, not an independent authored tint. `native/core/shaders/composite.frag` composites drawn content and Qt opacity; its zero vector is a technical discard, not a UI palette colour. Native visualizer scene art is outside this inventory.

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/qml/StudioShell.qml:3142` | `#66000000` | Studio editable-content outline under-stroke | Fixed dark contrast under-stroke; projected Studio accent supplies the separate dashed outline. |
| `ui/studio/qml/StudioShell.qml:3315-3316` | `#80000000` under-stroke; outer ring uses `shell.cDanger` when refused or `shell.cAccent` otherwise; inner rings `#e6ffffff` | Studio brush edit rings | Danger/accent are projected Settings theme colours in `ui/studio/theme.py`; contrast under-stroke and inner ring are fixed locally. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/chrome.py:91-94`, `:152` | transparent `(0,0,0,0)` initial frame face/top/border/shadow; white `(255,255,255)` initial window edge | Studio frame and window-edge painter initialization | QML supplies frame colours and projected Studio `outerBorder` (Settings `chrome.outer_border`); initialization values remain fallbacks if properties are not supplied. |
| `ui/studio/schema.py:104`; `ui/studio/extruded_bubble_adapter.py:725`; `ui/studio/qml/StudioShell.qml:631`, `:755`, `:818`, `:1872`, `:2390` | `#808080` | Studio editor swatch/colour-node missing-value fallback | Studio editable model provides values when available; fallback local to editor, no Settings chrome role read. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/ChildMaterialSurface.qml:29`, `:37`, `:72-73` | white text `#ffffffff`, face `#b3101010`; tint alpha `fillColor.a * tintAlphaScale` | Child material standalone inputs and tint | A card supplies `cardSurfaceTextColor`; callers supply each child fill and may set scale. See individual Media/header material consumers above. |
| `rendering/quick/qml/TextLegibilityPlate.qml:17`, `:26`, `:40-41`, `:54`, `:56-58` | white run/text, transparent underlay/tint; vectors `(0,1,1,1)`, `(0,0,0,1)`, `(0,0,0,0)`, `(0,0,0,1)` | Shared text legibility shader input fallbacks | Actual card and runs supply their resolved material/text; fallback vectors are shader parameters, not separately authored UI colours. |
| `rendering/quick/qml/Separator.qml:10`, `:16` | `#66ffffff`, `#96000000` | Shared separator and shadow fallback | Callers may supply separator colour and configured global shadow; no independent separator shadow colour role in this primitive. |
| `rendering/quick/qml/ClockHand.qml:14`; `rendering/quick/qml/ContextMenu.qml:10`; `rendering/quick/qml/DisplayScene.qml:23`; `rendering/quick/qml/OverlayWidget.qml:246`; `rendering/quick/qml/ShadowedText.qml:36` | respectively `#e6000000`, `#c4000000`, `#c4000000`, `#96000000`, `#96000000` | Clock hand, menu, scene menu, card and text shadow fallbacks | Callers supply configured shadow colour; these local declarations remain fallback values. |
| `rendering/quick/qml/LegibilityRow.qml:15` | `#ffffffff` | Legibility row primary text fallback | Caller supplies run colour; fallback local to primitive. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/AbandonmentIssuesPresentation.qml:376-378`; `rendering/quick/qml/FriendPulsePresentation.qml:366-367`; `rendering/quick/qml/GamesYouFollowPresentation.qml:120-122`; `rendering/quick/qml/RedditPresentation.qml:251-252` | configured card shadow alpha `* 0.45` | Family inner card shadow | Configured global card shadow supplies base colour; each presentation applies fixed alpha reduction. |
| `rendering/quick/qml/OverlayCard.qml:31-32`, `:150-151`; `rendering/quick/qml/VisualizerPresentation.qml:457-460` | surface text alpha `* 0.55`; border alpha `* 0.65` | Material contrast ink and border tint | `card.text` and `card.border` supply base colours (family override may precede role); the renderer fixes alpha factors. |
| `rendering/quick/qml/RedditPresentation.qml:421-423` | model text RGB, alpha `0.065` | Hover wash on actionable Reddit row | Reddit model resolved text supplies RGB; fixed local hover alpha. |
| `rendering/quick/qml/BrandedHeader.qml:37-38`; `rendering/quick/qml/MediaTransportBar.qml:54-56`; `rendering/quick/qml/ExpandedOverlaySlot.qml:52-54` | input RGB and `SurfaceContrast.adjustedDensity(input.a, adjustment)`; slot transparent if no stage | Header, transport and fullscreen card density | Each receives respective resolved role/override face and adjustment; function owns density projection. |
| `rendering/quick/qml/ExpandedOverlaySlot.qml:66` | `stage.cardTextColor` when card active, else `#ffffffff` | Fullscreen overlay text | Stage/model text when card on; fixed white card-off fallback. |
| `rendering/quick/qml/MaterialSurface.qml:37-38`, `:95`, `:103`; `rendering/quick/qml/OverlayCard.qml:44` | dynamic contrast limits, disabled legibility vector `(x,y,0,1)`, render convention flag `(flag,0,0,0)`, absent material limits `(0,1,1,1)` | Shader contrast, legibility and coordinate inputs | Material shader parameters, not independent UI colours; card text and material select active values. |
| `rendering/quick/qml/ShadowedText.qml:94`, `:185-186`; `rendering/quick/qml/SurfaceContrast.js:223`, `:266` | computed contrast ink or text; ink alpha `* inkOpacity`; supplied underlay and clamped opacity | Text legibility solution and input propagation | Caller text, underlay and material determine result; helper has no independent colour seed on these lines. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/window.py:110` | `#000000` | Quick display window clear colour behind the scene | Local window clear, not a semantic widget role. |
| `widgets/steam_abandonment_models.py:234`, `:251` | `#de9d58` | Steam Abandonment view-model accent, both available and unavailable branches | Local view-model data, not a theme role; runtime Abandonment presentation also resolves `abandonment_issues.accent` from its config and Widget Theme projection. This inventory does not assert that this model accent is used by that presentation. |
| `widgets/steam_card_models.py:98`, `:114`, `:130`, `:146` | `#66c0f4`, `#c7d5e0`, `#f0b35f`, `#ff7aa8` | Fixture Steam card view-model accents | Explicit mock fixture data, not production theme seeds; included for source accounting. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/qml/StudioShell.qml:3168-3170`, `:3174`, `:3185-3186`, `:3189`, `:3193` | combined gizmo `#f0ffffff` at idle opacity `0.85`; axis guide `#e6ffffff` at idle opacity `0.7`; hovered/dragged opacity `1` | Studio scene edit move and axis guides | Fixed white guide inks and state alpha; no semantic role read at these lines. |
| `ui/studio/qml/StudioShell.qml:3211`, `:3217`, `:3225`, `:3227-3228` | handle idle `#e6ffffff`, dragging `shell.cAccent`; icon white when dragging or accent; label black `#cc000000`, white text and idle opacity `0.8` | Studio scene handle and value label | Accent is projected Settings theme colour; white/black local constants and alpha are not theme reads. |
| `ui/studio/qml/StudioShell.qml:3433`, `:3444`, `:3448`, `:3458` | readout `#99000000`, unchanged `#e8e8e8`, secondary `#bbbbbb`, status `#cc0b0d14` | Studio camera readout and viewport status | Changed readout uses projected accent; fixed readout/status colours at the listed sites. |
| `ui/studio/qml/StudioShell.qml:3976` | `#b3000000` | Studio help overlay scrim | Fixed local scrim; no role read. |
| `ui/studio/qml/StudioShell.qml:771`, `:1785`, `:2375`, `:3741` | unselected gradient node border white, dim text opacity `.7`, colour editor fallback `#000000`, trace opacity `.85` | Studio gradient editor, text, swatch and trace | Focus, dim and trace colours from projected theme; fixed white/fallback black and opacity values local to controls. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/onboarding/basic_pages.py:413` | image opacity `1` selected/hovered else `0.62` | Setup image choice preview | Source image is supplied content; state alpha fixed locally. |
| `ui/styled_popup.py:649` | swatch colour alpha `* 0.4` when disabled | Styled popup colour swatch | Caller-provided swatch colour; disabled alpha fixed locally. |
| `ui/tabs/themes_tab.py:97` | `max(24,min(92,int(color.alpha()*0.28)))` | Theme-tab lock icon fill | Derived from caller icon colour; fixed alpha transform. |
| `ui/widgets/visual_controls.py:371-374`, `:740-742`, `:750-751` | guide alpha `0.15+0.55*share`; light rays `0.45,0.85,0.45`, glow `0.12,0.22` | Settings visual-control guide and light marker | Guide RGB from `slider.handle.hover_border`; light marker uses current accent. Alpha is local calculation. |
| `ui/widgets/waveform_ribbon_editors.py:68` | palette highlight alpha `.08+.6*gain/2.` | Waveform editor matrix-cell fill | Qt palette highlight supplies RGB; gain-dependent alpha fixed locally. |
| `ui/tabs/widgets_tab_steam.py:810`, `:814`, `:827` | `#72d696`, `#efad5a`, `#ed7777` | Steam library status ready, attention and error | Fixed local status text, no theme role read here. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/DisplayScene.qml:186`, `:405-406`, `:415` | dimmer black with configured opacity; diagnostic HUD `#99000000` fill, `#80ffffff` border, white text | Display dimming and optional performance HUD | Dimming input is display state; HUD colours fixed locally; no Widget Theme role read for these elements. |
| `ui/studio/qml/StudioIcon.qml:9`; `rendering/quick/qml/ShadowedText.qml:22` | white / `#ffffffff` | Studio icon and shared text component colour fallbacks | Callers normally provide icon/text colours; absent input falls back locally. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/tabs/widgets_tab.py:127`, `:159` | per-letter input colour with alpha `60` | Widgets-tab rainbow label glow | RGB comes from the caller's letter colours; glow alpha fixed in `_RainbowGlowLabel`. |
| `ui/widgets/control_shadow.py:286`, `:382`, `:468`, `:612` | layered shadow alpha `max(1,round(alpha/steps))`; disabled alpha `alpha * disabled_alpha_scale` | Control shadow layers and disabled states | Base shadow colour and disabled scale are active Settings input style/configuration; step quantization is local renderer calculation. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/studio/qml/StudioShell.qml:476` | `shell.cRaised` RGB with alpha `1` | Opaque Studio raised surface over material | Projected Studio raised colour supplies RGB; local expression fixes alpha. |
| `rendering/quick/qml/WidgetInteractionGlow.qml:119` | `glow.intensity * 0.85` | Secondary widget interaction glow shader opacity | Glow colour/intensity come from interaction state and host input; `0.85` is local shader-layer opacity. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/settings_dialog.py:1020`, `:1036` | theme shell RGB or platform underlay RGB with forced alpha `255` | Settings no-material body or non-native material underlay | `theme.window_surface()` supplies no-material shell RGB; `ui/settings_material_underlay.py` supplies platform substitute RGB. Both paths force opaque underlay. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/settings_surface_composition.py:200-209`, `:232-240`, `:258-275`, `:318-348` | Borderless decorative borders get alpha `0`; input fill searches toward `control.input.border` then opposite black/white, increasing alpha up to `255` for `1.25` separation subject to text contrast; native and surface density computed from authored alpha | Settings borderless input surfaces and material composition | Existing input/panel roles and native backdrop supply base colours; projection can alter RGB/alpha. Black/white are contrast targets, not new authored roles. Renderer clamps and quantizes its computed alpha. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `ui/styled_popup.py:50-51` | `(255 - title_text.r, 255 - title_text.g, 255 - title_text.b, 255)` | Colour-picker wrapper hover colour | `color_picker.window_text` supplies RGB; fixed channel inversion and opaque alpha produce local hover colour. |

| File:line | Fixed value or expression | Element painted / scope | Existing covering role and owner |
| --- | --- | --- | --- |
| `rendering/quick/qml/MediaPresentation.qml:1046-1059` | `white`, feedback opacity animates from `0.47` to `0` | Media mute-button interaction feedback flash | Fixed local flash colour and peak alpha; no Widget Theme role read for this overlay. |
| `rendering/quick/qml/VisualizerPresentation.qml:1133-1139`, `:1176-1179` | hover-hint image opacity rises to `0.90` | Visualizer hover guidance image | Image supplies RGB; local animation fixes peak alpha. No role read for that alpha. |
| `ui/studio/qml/StudioShell.qml:1395` | removed node border fades from `0.9` to `0` | Studio shape-editor removed-node feedback | Projected Studio `cWellTrace1` supplies border colour; nonzero peak opacity is fixed in animation. |
| `rendering/quick/qml/RefreshStateGlyph.qml:16` | `restOpacity: 0.7` | Shared refresh-state glyph resting opacity fallback | Caller-supplied glyph colour and optional opacity override; local default factor is `0.7`. |

The bounded opacity-animation pass inspected QML `from`/`to`/value and opacity decimals and Python animation setters in the same source roots. It added the three non-unit interaction/feedback peaks and one refresh resting factor in the table above. Python animation setters found only 0/1 lifecycle fades. The pass does not establish pixel behaviour or prove that every computed opacity is visible.
