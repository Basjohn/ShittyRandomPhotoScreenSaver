# Custom Style Implementation

Owns the relationship between Settings styling, runtime Widget Theme semantics, explicit family overrides and the user's
own `Custom` copy.

## Settings UI

Settings is QWidget based. Its control shadows (`ui/widgets/control_shadow.py`) are Settings styling, apart from runtime
widget shadow authority. Its visual values come from schema-v6 `SettingsThemeSpec` ([Settings Theme
Architecture](../Architecture/Settings_Theme_Architecture.md)). The frameless translucent top-level is a layered HWND on
Windows; Acrylic and Glass are **Settings-window** backdrop modes (untinted Accent blur plus the Qt window fill's tint
once; Glass has none). Never compensate a QSS or palette defect with a native backdrop change. The retired
`themes/dark.qss` is absent: do not restore it, add a fallback stylesheet loader or introduce another monolithic
Settings QSS.

## Theme selection

The Themes tab has one list. A theme is an **Appearance Theme** (`.srappearance`): one document holding the Settings
window's and the widgets' look, chosen, stored and drawn together. "Widget Theme" here is its widget half. The shipped
documents are their own source: make one in the Theme Studio, export it, and `tools/ship_theme.py` takes it into
`themes/`. The widget half holds colours and typed values and may name one card surface material (`card.material`,
[Card Surface Materials](../Architecture/Card_Surface_Materials.md) section 4). The Sep 2026 material keys
(`default_card_material_mode`, `card_material_override`) stay retired. A shipped theme's `[Glass]`/`[Acrylic]` tag names
its window's backdrop, and its cards have the same material (operator, 7 Nov 2026: cards follow the theme).

**Layout.** Shipped: `%ProgramData%\SRPSS\themes` (from source `<repo>\themes`); a user's own: `%APPDATA%\SRPSS\themes`.
The catalogue receives both folders resolved; do not repeat path policy in a renderer or merge the ProgramData and
repository trees. The older `.srtheme`/`.srwtheme` pairs are read as input only, for older profiles
(`ui/appearance_older_themes.py`; `themes/shipped-older-themes.txt` names the files once shipped).

## Precedence

```text
intentional family/widget override (explicit widgets.<family>.card.* value)
    -> exact Widget Theme role
    -> shared semantic parent
    -> local/current semantic value
    -> preserved fallback
```

`local.*` is runtime context and is never serialized. A default-valued stored family swatch means **Inherit**; a changed
one stays an explicit override. The Context Menu has no family override. A specialized role may share a semantic parent
without sharing its default pixel: the caller supplies the specialized value at its `local.*` terminal
(`media.volume.fill` and `media.progress.fill` inherit a theme accent, while Default Dark keeps its own fallbacks).
Group related controls in semantic buckets, and add no permanent swatch for every separator, panel, icon or outline the
resolver knows.

**Headers** are no family override: Media, Gmail, Reddit and Steam use shared `header.*` roles (Media keeps only Seek
Bar and Volume Control). Their fill is the one GUI control (Style Overrides, row Headers); border and text resolve from
`header.border` and `header.text` and may be authored in the Theme Studio. Old persisted header fields are
compatibility-read only until their deletion and never become invisible precedence.

## Editing a colour the theme owns

Card Surface, Card Border and Header Fill belong to the theme. Editing one makes the **working copy** in one settings
write:

1. take the whole selected document;
2. pin the optional colours it draws, so a later edit of their parent does not move them;
3. apply the edit;
4. store it as `appearance.custom` and select `custom`.

The theme's file and the Settings half are unchanged. The copy is listed as `<name> (edited)`, stays when another theme
is chosen, and lives in Settings, so Undo, Revert and export carry it. No hidden per-property inheritance on top.

## Themes -> Style Overrides

`ui/tabs/style_overrides.py`: one row per surface, one column per property.

- **Opacity** (-1..1, zero leaves the theme or material recipe in control) for Cards, Card Borders, Headers, the Media
  Bar and the Settings Window, stored under `widgets.global`, outside the theme schema;
  `core/settings/surface_opacity.py` alone admits and maps it. It changes semantic surface density only, never root
  opacity, border or shadow; Settings derives the ink contrast correction from the resolved stack and the slider never
  fades text. On Normal widgets it changes the main card, menu and Visualizer fill and child controls keep theirs; on
  material widgets their child material surfaces inherit it. Alpha-zero structural roles stay empty. A drag is stored
  when released, a key step at once.
- **Colour** of Cards, Card Borders and Headers: theme-owned edits that make the working copy.
- **Reset All Colours to Theme:** an explicit action that returns family colour and card-alpha compatibility overrides
  to Inherit, one write and one Undo step; never at startup and never Visualizer colours. It keeps the opacity
  overrides.
- **Card Border Width:** global card geometry, outside the Widget Theme schema.
- **Surface of Cards:** global card and Context Menu selector (**Theme default**, Normal when the theme names none, or
  explicit Normal, Acrylic, Glass, Frosted, Mica, Smoked), separate persisted state from the theme's `surface_material`;
  an explicit `widgets.<id>.surface_material` still wins. Card Borders, Headers and the Media Bar have their own
  Surface, whose Theme follows the card's.

## Runtime card, header and menu ownership

The card path, text shadow, fade and backdrop-capture ban are in the
[widget guide](10_WIDGET_GUIDELINES.md#12-card-text-header-and-widget-theme). The runtime shadow controls are:

```text
Widget/Card: enabled, frame_opacity, blur_radius, frame_extra_offset
Text:        text_enabled, text_opacity, text_extra_offset
Header:      header_enabled
All:         direction = NW/N/NE/W/E/SW/S/SE
```

Direction resolves in Python. `shadowtuning.json` / `core.settings.shadow_tuning` is retired and must not return under
another name, nor be reconstructed from old sidecar data.

Branded headers (Media, Gmail, Reddit, Achievement Pulse, Abandonment Issues) use `BrandedHeader.qml`, so geometry,
casing, width, logo and text shadows are one shared contract. Its small local `MultiEffect` use is image masking, not
permission for card or display backdrop capture.

The Context Menu is a Quick overlay consuming the card shadow contract, the theme palette and the Surface Material
baseline once per runtime generation; its shadow is composed in the menu plane. No Settings read per open or frame.
Settings HWND Glass/Acrylic is never reused for it.

## Sectional navigation

Sectional pill navigation is layout, not a new theme semantic: reuse the `navigation.subtab.*` roles.

## Clock analogue

`tests/test_qtquick_clock_presentation.py` is the executable analogue-shadow contract. Global direction applies to
directional analogue shadows; do not flatten ring, marker, numeral and hand relationships into card or text recipes.
