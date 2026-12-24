# Settings Theme Architecture

Expansion persistence follows the [single-current-context Settings bucket
contract](Settings_Bucket_Persistence_Contract.md). Connector rails show that hierarchy; they do not own its stored
editing path.

Durable contract for the QWidget Settings theme system, native backdrop ownership and theme authoring. This document
owns the current Settings-theme architecture. Historical investigation belongs under `Docs/Historical_Bugs/`; temporary
theme migration notes do not override this contract.

## Product boundary

Settings remains a frameless QWidget/QDialog surface. The top-level Settings widget uses `WA_TranslucentBackground`; on
Windows Qt presents that top-level as a layered HWND. Theme implementation must therefore preserve the composition
contract that has been physically validated on this actual window architecture.

The theme stack is deliberately split by responsibility:

```text
ui/appearance_theme.py, ui/appearance_roles.py
    -> what a theme may hold: the Settings scope and the Widget scope, each admitted whole or refused whole

.srappearance -> AppearanceTheme -> SettingsThemeSpec + WidgetThemeSpec (ui/appearance_projection.py)
    -> semantic visual request, flat, one per kind of renderer

ui/appearance_catalog.py, ui/appearance_selection.py, ui/appearance_active.py
    -> the one list, the one stored choice, the one activation of both halves

ui/settings_theme_runtime.py
    -> one active immutable theme + synchronous live notification

ui/settings_theme.py + component QSS/renderers
    -> Qt semantic surfaces, colours, alpha, geometry-preserving selector rendering

ui/settings_dialog.py
    -> shell lifecycle, forged edge/corner renderer, native-mode transition ownership

core/windows/dwm_blur.py, core/windows/dwm_corners.py
    -> Windows AccentPolicy and window-corner mechanics only
```

No renderer may invent a second palette because a particular native material is inconvenient.

## Shared text and control painting

QLabel text shadows use the label's already padded `contentsRect`, then its margin and actual indent, followed by the
selected signed shadow offset. Do not add title-bar padding a second time. The shared overlay draws one shadow and
leaves foreground text to QLabel; no per-theme shadow-strength override is permitted.

Shadow-direction arrows consume `control.button.text`. Combo indicators consume the existing `control.stepper.*`
state roles, including disabled state, with the existing explicit Foundry-preview properties retained. Light and dark
surfaces use the same semantic resolution and paint path. Native Glass/Acrylic composition must be inspected; declared
palette contrast alone is insufficient evidence of legibility.

The Settings root projects plain line/spin/combo input text from `control.input.text`; placeholders use that same
colour at half its authored alpha, and disabled text/placeholder roles use `control.input.disabled_text`. Component
surface overrides keep this shared foreground rule. An inherited Windows palette must not leave white input text
on a light semantic surface. This adds no theme field, watcher, surface adjustment or shadow override.

`ui/theme_semantics.py` derives light-palette admission from existing semantic foreground/surface roles; it stores no
theme state. `ui/theme_typography.py` copies authored fonts and adds a real weight increment for light palettes. Jost
uses a private variable family with explicit `wght`, retaining the original static family for dark matching; other
variable families retain their axes, and static families use their nearest stronger installed face. Settings applies the
reversible policy through existing root/shared/lazy style edges, including tooltips. Quick uses the generation-owned
notifying typography input and shared text primitives. The retained display generation (Dashboard and ordinary saver)
receives a resolved Widget-theme commit at the Settings exit through its scene owners, and the exit's renewal admits the
family cards fresh with it; the older stop-and-restart route still constructs a fresh factory. See `Docs/Contracts.md`
and the readiness document's current Widget-theme boundary. No extra theme watcher or frame-time font scan exists.
Repeated projection must not accumulate weight, replace the stored font choice or change dark glyph pixels.

Runtime text/header-logo shadow softness is an explicit global Settings choice,
`widgets.shadows.soft_text_on_light_themes`, projected once through the existing family styles. It keeps text shadows
enabled under the existing master, signed offsets and opacity. `SoftShadowEffect` supplies one fixed-kernel diffuse
profile, applied to half-resolution shadow-only captures; header logos reuse their existing effect layer. It does not
blur foreground text or alter card backgrounds. Dark palettes and an unchecked modifier retain their original hard path.
Settings-window theme-authored `ShadowStyle` values are unchanged. See the shadow authority in `Docs/Contracts.md`.

## Bordered, borderless and shared controls

A theme says for each scope whether its borders show (`border.shown`). The user decides over it with two choices,
`ui.settings_borders` and `widgets.global.borders`: `theme` (the default: as the theme was made), `bordered` or
`borderless`. `core/settings/surface_borders.py::borders_hidden` is the one rule; the widgets apply it last, after
family resolution (`theme_projection.with_borderless`). The two older on/off switches are read once, where a profile is
loaded or a settings file imported (`core/settings/border_choice_input_compat.py`): on becomes `borderless`. Off becomes
`theme`, not `bordered`: it was the stored default and always left the theme's own word standing, so nobody's look
changes. The existing Settings shell applies the live transition; no second theme variant or backdrop owner is created.
Borderless mode retains shadows and opaque no-material body painting while the outside shadow margin stays translucent.
`core/settings/surface_borders.py` owns corner-radius policy, `ui/settings_surface_composition.py` the shell projection,
`ui/tabs/shared_styles.py` shared field geometry, and `ui/widgets/control_shadow.py` fitted control casts. Native popup
composition still requires its own evidence; QWidget captures cannot certify Studio QML or native popups. Judge
named-area crops at 3× or greater in both bordered/borderless modes over both dark and bright wallpapers before claiming
the change accepted. Preserve the existing capture/display holds.

**What is chosen stands out by its fill.** The sidebar's page and the pill of the open page differ from their neighbours
by about 0.1 (light themes) to 0.14 and more in Oklab, in the theme's own hue, and the chosen row of an open list is the
row its menus use; text on them keeps 4.5:1. The shipped pairs were lifted to this on 22 Dec; a theme's own choice is
not checked.

Shared combo/spin controls own row alignment. User-data combos use `StyledComboBox.use_bounded_width` and `widen_popup`
for a bounded resting control and a screen-capped list that can show longer entries; models filled later must follow
their existing change signals, without a timer. `ui/widgets/two_line_button.py::ThemeChoiceButton` owns the two-line
border buttons of the Themes page: the first line names the target, the second what is drawn, with `Theme:` before it
while the theme decides. A click leaves the theme's choice for the unlike one first, then the like one, then returns;
the button is latched only on a choice of the user's own. Current visual acceptance debt is tracked only in
`Current_Plan.md`.

## Schema-v6 contract: the Settings half and the `.srtheme` source

`ui/settings_theme_spec.py` owns the compiled `DEFAULT_DARK_SETTINGS_THEME` and schema-v6 semantic vocabulary.

Since 22 Dec 2026 (`[~]`) the product runs on Appearance Theme documents ([One Appearance
Theme](#one-appearance-theme)); a `.srtheme` is the source the Foundries still author and what an older profile is
converted from. Its content is a document's Settings scope. A complete `.srtheme` owns:

- `backdrop.mode`: `off`, `acrylic`, `glass`, `frosted`, `mica` or `smoked`;
- `backdrop.tint`: material tint recipe payload; retained in the schema for all modes, but Glass does not apply it. The
  tinted materials need non-zero alpha. Frosted, Mica and Smoked derive their material tint from it
  (`NativeBackdropStyle.native_tint`, renderer constants in `ui/settings_theme_spec.py`): Frosted mixes it halfway to
  white at a heavier strength (a milky haze), Mica keeps it near-solid (the wallpaper only faintly through), Smoked
  desaturates and darkens it. They are the card materials' family (`Card_Surface_Materials.md` 3.5) on the Settings
  window;
- the complete semantic colour-role map;
- the complete semantic Settings shadow-role map;
- the complete semantic gradient-role map.

`ui/settings_theme_io.py` admits a file whole or rejects it whole, by building the Appearance Theme's Settings scope
(`ui/appearance_theme.py`), which holds the only rules. Values the file format has no place for (the scope's `roles`:
window density, hidden borders, named tone) make the writer refuse, so an export never drops them silently. Current
parsing is schema-v6-only after the explicit `ui.settings_theme_input_compat` boundary has promoted an exact supported
schema-v5 user file. Unknown/missing roles, wrong format/schema or invalid values do not partially merge into a theme.
Compiled Default Dark remains the unconditional no-file/failure fallback.

Schema v6 owns `about.art.liquid`, the Settings-only colour authority for the explicitly masked liquid/background field
in `:/srpss/branding/about/Logo.png` and `:/srpss/branding/about/Shoogle300W.png` (sources in
`ui/assets/branding/about/`). The companion masks preserve source shading/alpha and leave bubbles, text, outlines, fish
shading and drop shadows untouched. New theme generation may seed `about.art.liquid` from `chrome.outer_border` RGB, but
these are **independently operator-editable artistic roles** after authoring. Never assert all current themes match one
another or pin a named theme's current palette. The role remains explicit/editable in Theme Foundry, not a second
runtime inheritance mechanism. Supported schema-v5 user themes are admitted only by `ui.settings_theme_input_compat`:
the v5 colour-role set must be exact, then `about.art.liquid` is seeded from `chrome.outer_border` RGB at full alpha and
the payload becomes v6 before strict current parsing. No arbitrary missing/unknown role is default-merged.

The stored theme is resolved, validated and active before the first Settings widget is built. A valid stored theme must
never be preceded by a flash of Default Dark.

## Theme file storage / packaged path authority

Two folders hold themes, and the catalogue lists both:

| Folder | Installed | From source | Holds |
| --- | --- | --- | --- |
| shipped | `%ProgramData%\SRPSS\themes` (Linux: `SRPSS/themes` in the user's XDG data home) | `<repo-root>\themes` | `*.srappearance`, and for now the older pack: `*.srtheme`, `widgets\*.srwtheme` |
| the user's | `%APPDATA%\SRPSS\themes` (Linux: the shared data root's `themes`) | the same | `user_<hash>.srappearance`; `set_aside\`: versions a save replaced |

`ui/settings_theme_paths.py` resolves the shipped folder; `core/settings/storage_paths.py::get_user_themes_dir` the
user's. No installer touches the user's folder, and the saver and the Dashboard both read it.

Resolution rules:

1. explicit path injection remains valid for tests/tools;
2. every installed/frozen flavour uses the stable ProgramData folder, never its extraction tree;
3. source/dev builds use repository-root `themes`;
4. the shipped folder is never merged with a second shipped one (bundle, repository); a missing one lists nothing;
5. a shipped file wins over a user file of the same ID, and the loser is listed as an issue;
6. shipped files are read-only assets: the installers replace every `.srappearance` on each install, because the product
   has no theme list without them, and never empty the folder, because it can still hold a user's own older files;
7. the working copy a colour edit makes lives in settings (`appearance.custom`), never in a file;
8. compiled Default Dark is always listed first and is what is drawn when the stored theme cannot be; the working copy,
   the user's own themes by name and then the shipped ones follow it.

Widget Theme palette roles are runtime **baseline/defaults** rather than a writer that erases existing per-family
`widgets.<family>.card.*` settings. Explicit family card values win for that family; the Context Menu consumes Widget
Theme values directly because it has no family layer. This precedence is independent of the shared filesystem root.

Widget Theme schema v3 separates a strict core card/context role set from a sparse optional semantic vocabulary.
Specialized roles may be omitted and inherit through `ui/widget_visual_roles.py`: exact role -> semantic parent ->
runtime `local.*` current value -> preserved fallback, with an intentional family override above the theme when one
exists. `local.*` roles are never file/persistence data. This is the approved mechanism for separators, panels,
gradients, branded headers, Media controls and similar visual-only detail; do not encode those fallbacks independently
in each widget and do not make every optional role mandatory in every `.srwtheme`. The resolver vocabulary is
intentionally larger than the Settings GUI. **Branded Header Fill/Text/Border are no longer per-family Settings
palettes:** shared `header.*` semantics own them, with the header fill exposed once in `Themes -> Style Overrides`.
Durable specialized family overrides such as Media Seek/Volume may remain where they represent a genuinely useful family
contract. Retired family header fields are compatibility inputs only until their deletion horizon; they are not
permission to recreate hidden header authority.

IDs are portable and never hold a path.

### One choice for the window and the widgets

A user chooses one Appearance Theme; there is no second selection to link, unlink or mismatch.
`ui/appearance_selection.py` owns every route to it, and each ends in one `activate_appearance`, which resolves both
halves before it publishes either, puts the first back when the second one's listeners fail, and notifies a half only
when what it draws changed (a name or an ID alone redraws nothing). A choice is one settings write, so it is one Undo
step.

Editing the colour of Cards, Card Borders or Headers under Style Overrides makes the working copy, `custom`: the
selected document whole, with that one colour changed and its optional colours pinned, stored in `appearance.custom` and
listed as `<name> (edited)`. The Settings half stays as it was. Choosing another theme keeps the working copy in the
list.

A stored theme that is missing or broken is never replaced in the store: Default Dark is drawn, the Themes page says why
and selects no row, and the theme is back as soon as its file is.

The Themes page's second section, **Style Overrides** (`ui/tabs/style_overrides.py`), is the single place for what every
card shares, one row a surface: Cards, Card Borders, Headers, Media Bar, Settings Window. **Colour** is the theme's, so
an edit makes the working copy. **Surface**, **Opacity** and **Card Border Width** are the user's own (`widgets.global`,
[materials](Card_Surface_Materials.md)) and stand over every theme; Theme and 0 leave a surface to it. Each control
writes its own key when it is changed, is one Undo step and holds nothing itself: Undo, Import and Reset are read back
from the store. The Widgets page's save keeps those keys as they are stored. A new surface or width ends a Borderless;
the Media Bar's does not, for it has no border. **Reset All Colours to Theme** asks, then gives every widget the theme's
colours again in one write that Undo takes back, and the Widgets page reads them. It is never a startup migration and
leaves Visualizer colours alone. Settings-window Glass/Acrylic remains a separate native-window concern.

Hydrated Feeds, Steam-card and System Stats savers project their base payload from current stored values restricted to
canonical default keys, then replace the controls the page actually owns. Supported unexposed local styling therefore
survives an unrelated content, font or sampling edit. Retired/unknown leaves cannot return through this projection;
explicit Reset All Colours and imports remain authoritative because the base is read at save time, not cached in the UI.
Reset membership derives from the canonical widget-family catalogue, including disabled families and every Clock,
Feeds, Steam and System Stats member. Visualizer-authored colours remain excluded; no second family list is maintained.

The shipped documents are generated: `tools/generate_appearance_themes.py --write` makes them from the pairs the
Foundries author (`.srtheme` and its `.srwtheme` mirror), and `--check` fails when a document does not draw what its
pair draws. The pack includes genuinely light/white-adjacent and silver/metal themes; the folder owns membership and
count. Every theme has both its own halves; the generator refuses a file without its partner.

**Materials and light themes (operator, 8 Nov 2026).** A theme's material is the window's base, not decoration under an
opaque shell: `window.dialog_glass` stays under half opacity on every theme with a material. Light themes carry a tinted
pale material (Frosted or Mica): over untinted Glass a dark desktop shows through, so dark text could only stay legible
by making the shell nearly opaque, which hid the material entirely (the light themes' "no material at all"). Every text
role of a light theme and of every Frosted/Mica/Smoked theme holds 4.5:1 small / 3:1 large over its surface stack, over
its material, over a black and a white desktop (`tools/theme_legibility.py`; compositing is affine in the desktop
colour, so those two bound every wallpaper). Bar: `tests/test_theme_material_legibility_contract.py`. Dark themes on
untinted Glass or a light Acrylic tint do not meet that bar over a bright wallpaper; that is recorded in
`Current_Plan.md`, not hidden. (The four made on 22 Dec do meet it, through a half-dense `content.surface`.)
Mirrors use the same stable-ID projection authority as the original pack. Dark-text
light/light-metal Widget mirrors also establish a high-opacity light runtime card floor because, unlike the Settings
HWND, runtime cards sit directly over arbitrary wallpaper. Regeneration must remain deterministic; mirrors change only
when their semantic source/mapping intentionally changes.

**Light themes reworked (22 Dec 2026, operator: "light themes have always looked bad").** They looked bad over dark
wallpapers for one measured reason: the -20 % density calibration, right for dark Frosted and Mica, thinned a pale
window until the desktop turned it mid-grey and took its colour. A pale material now keeps 90 %
(`LIGHT_DENSITY_BASELINE`, the same table in `SurfaceContrast.js`, so cards follow). The recipe every light theme
shares, for the next one: tint alpha about 236 and a saturated pale hue; near-white controls on it; **one solid deep
colour with white text for the selected page**, a pale wash of it for the open bucket and selected row; one second hue
for checked pills; borders, shadows and text in the theme's own dark hue, never neutral grey or black. The pack holds
ten: the seven older ones keep their names and hues, and Porcelain Cobalt, Washi Vermilion and Garden Raspberry are new.
Every text role holds its bar over black and white desktops; body text went from about 5:1 to 8:1 and better.

What the whole family needed besides colours: a control that only follows a pale card keeps its own fill instead of
sampling the wallpaper again (`ChildMaterialSurface.onPaleCard`; a material the user picked for it still applies);
Weather's rain, humidity and wind glyphs have dark twins for dark ink; Borderless fields on pale themes lift toward
white; the Studio's accent is the most saturated colour *that reads on a panel* (a pastel used to win and was darkened
to grey, in two dark themes too) and its selected fill on a pale theme is a clean pastel of that accent; a light Widget
mirror draws the media progress track in the border colour. Evidence:
`.artifacts/evidence/settings/light_themes/20261222_rework/`.

## One Appearance Theme

**Built 22 Dec 2026, `[~]` until accepted** ([the design](../Tasks/Design/M4_Appearance.md#the-design)): one document
(`ui/appearance_theme.py`, `.srappearance`), one catalogue (`ui/appearance_catalog.py`) and one stored choice
(`appearance.selected_id`), with independently authored `settings.*` and `widgets.*` scopes. The native Windows Settings
window and the retained Qt Quick widgets stay separate renderers; neither invents backdrop pixels to imitate glass.


**Opening the catalogue** (`open_appearance_catalog`) reads the selected theme's file only, found by its name, before
the first widget. The rest is read at Settings' idle in short slices, or by the first reader that needs the whole list.
A dialog releases its catalogue when it is destroyed; the compiled theme and the active one stay.

**Older themes are converted once each, whenever they appear,** where settings are loaded and nowhere else
(`ui/appearance_conversion.py`): the settings store is switched last, after a verified backup and after every new file
was read back and found to draw the same. A failure keeps the older look on screen, says why on the Themes page and is
tried again at the next start. A choice whose file is not here is remembered until it is. A start with nothing new lists
the theme folders and opens no theme file. Where the older keys and files went: [Persisted Input
Compatibility](Persisted_Input_Compatibility.md).

Theme-authored semantic controls include surface material/colour and **surface transparency bias** (neutral 0),
border-surface material/colour and **border transparency bias** (neutral 0), **border thickness**, and **four-corner
curvature** (correct inner/outer relationship), plus other existing palettes and typography. A neutral user Style
Override inherits the authored theme value rather than cancelling it; a nonzero user adjustment applies relative to that
baseline once. Preserve useful family-specific settings and existing contrast rules.

The [current-product Theme Studio](../Tasks/Design/Theme_Studio.md) edits this
unified theme. [SMP](../Future_Work/ShittyMusicPlayer/05_Theme_Skin_Studio.md) takes its looks from the same theme;
whether skins with artwork of their own follow is decided after its release. Unskinned surfaces continue to use
the theme. Current theme work has no dependency on player packages or player screens.

## Settings and Studio lifecycle

The Dashboard and interactive saver already use `engine/settings_session.py`. Consult the
[route inventory](../Future_Work/Live_Settings_L2_Readiness.md) and [contracts](../Contracts.md)
for in-place application, targeted changes, fades and rebuild boundaries. Preserve strict teardown barriers.
Keep the QWidget Settings shell and layered native backdrop. Project edits through the existing surface owners.

Both Studios must conceal Settings after the first presented editor frame, keep it invisible and non-interactive
until exit, and restore the same QWidget without a double focus change. Extend the existing WindowPresence and
WM_PAINT path. Verify focus, paint, first-frame ordering and retirement with the
[A2/A3 real-window checks](../Future_Work/Live_Settings_Transactional_Runtime_2026-11-23.md), including
layered-window behaviour. Preserve Winlogon restrictions.

## Theme Studio

**Opens, previews, edits and saves since 22 Dec 2026, `[~]` until accepted** ([its
sheet](../Tasks/Design/Theme_Studio.md)). OPEN STUDIO on the Themes page opens it over the selected theme. Its window is
any Studio's ([Visualizer Studio, module ownership](../Reference/Visualizer_Studio.md)); what is its own is
`ui/studio/appearance/`.

**The stage shows the product's own surfaces, drawn in a process of their own.** The active theme is one per process
(`ui/appearance_active.py`), so a draft applied inside the running product would restyle the product. The preview
process (`preview_host.py`; the same program, started with one flag) therefore holds a private temporary profile, the
real `SettingsDialog` and the real display unit with every card on sample content, and answers a request (view, page,
size, ratio, theme) with a picture. The rules that keep it honest and cheap:

- The newest request and the newest theme win; one picture is outstanding at a time; a view that has settled draws
  nothing until something changes.
- The product's fonts, decode limits and backend setup are the ones the product starts with. Only Window Motion is
  off, in the private profile.
- A picture of a Settings page is taken with `ui/widgets/control_shadow.py::render_window`, never with
  `QWidget.render()` alone, which places a control that carries a graphics effect at twice its offset.
- The preview's window is parked out of the pointer's reach, or the operator's pointer would hover its rows.
- A preview that cannot start is a failed opening: Settings stays, with a popup. One that dies later says so on the
  stage, keeps the draft and can be started again. It never outlives the Studio (`ui/studio/worker_lifetime.py`).

**What Windows shows behind the Settings window is drawn, not blurred by Windows** (`preview_material.py`): a hidden
window has no desktop behind it. Every material asks Windows for the same untinted blur, so one recipe serves them all,
and theme mode `off` gets none. It was measured on 22 December from captures of a real window at 150 % over a known
picture: a Gaussian of 30 device pixels over the window's own rectangle, mirrored at its edges (nothing beside the
window shines in), 0.835 of its brightness, 1.10 of its saturation and a lift of 7 levels. Drawn over the same picture
with the same theme files, 99.7 % of the pixels lie within 8 levels of the real window, in a dark glass theme and in a
light frosted one, and the content panel is off by less than 0.4 on average. Left out: Windows' grain (about 1.5
levels) and its shadow around the window. An assumption, not a measurement: the blur is taken as 20 logical pixels, so
it follows the display's scale; only 150 % was captured.

**What is edited is the theme's own document, never what is seen.** `draft.py` holds every role a theme can hold, with
None for what the theme leaves to its parent; `ui/studio/session.py` keeps the baseline, one live gesture and the undo
steps, as for the Visualizer Studio. `parts.py` names and groups the roles from the product's own descriptors and
resolves each (its own value, the nearest authored parent, the card's, the role's default) and says which. The side
panel lists the parts (`inspector.py`) with one editor under them, built from the part's kind (`part_fields.py`): what
the theme says itself, what it would inherit and what it opened with stand side by side, each one click away. Where the
user's own Style Overrides stand over a part, the editor says so (`own_styles.py`); the preview draws the theme alone
and an override is never written into it.

**A colour can be changed everywhere at once** (`colour_sets.py`): the second list shows the distinct colours the theme
itself says, each with its uses. A set is every authored value of one red, green and blue: colour roles, shadow colours,
gradient stops, the material's tint. Each keeps its own opacity, any use can be left out, and the change is one step.

**Parts are found on the stage by drawing it, for nothing states which role paints which pixel** (`preview_search.py`,
in the preview process). For a map of a page every part that has a colour is given a code word and the page is drawn
four times, each part in one of six plain colours a picture: a pixel's four colours spell what paints it, and one that
is nobody's (the photograph, an edge that is some of both its sides) spells nothing. These four pictures are drawn
without the window's material: under a dense one the composition below leaves the surfaces over it nothing to paint. To
show where a chosen part is, whatever its kind, it is drawn unmistakably different; what changes is where it is, on this
page or the next that shows it. Searches run in short turns, only while the stage stands still, and any request comes
first. A page that comes in slowly (the cards fade in) is looked at once it stands still, and a page has the roles it is
for, so the likeliest is searched first (`preview_views.py::PreviewPage.roles`). A map stays true while colours change,
so it is made once a page and size until a part appears, goes or changes its shape (`locator.py`). **What is being
edited is outlined where it is** (`outline.py`: one rectangle for what belongs together), in full for a moment and then
fainter; when the page has none of it the stage says so and offers the page that has it. Only the eye button dims the
rest (`spotlight.py`): a stage that dimmed at every click would flash. A part no page shows is answered with where it is
(`parts.py`: `ELSEWHERE`, `ONLY_WHEN`), one that nothing SRPSS draws takes is not listed (`WITHOUT_EFFECT`; the draft
and the file keep its value).

**The Studio wears the built-in Default Dark look, whatever theme is in use or edited**
(`ui/studio/theme.py::fixed_studio_theme`). A theme with a bad colour, saved and in use, could otherwise hide the
control that mends it, and a coloured frame shifts how a colour beside it is seen. The Visualizer Studio follows the
Settings theme as before (`FOLLOWS_SETTINGS_THEME`).

**Its questions stand in its own window** (`StudioQuestion.qml`, `EditorBridge.ask`): the whole Studio is dimmed and
takes nothing meanwhile, tips are closed, and only file dialogs are the system's. The one thing to do is the filled
button, what loses work is plain and stands apart, Escape keeps everything as it is. While there are changes Save is the
one filled button of the header. A notice about the edits ("Saved ...") goes with the next edit.

**A page can be looked at as it is used.** Settings' controls are put under the pointer, pressed or disabled the way a
mouse does it (`preview_states.py`), all of a page at once, and are as they were afterwards. Popups, menus and tooltips
are the product's own windows, rendered hidden and laid over the window where they would open (`preview_guests.py`). On
the display menus open by real pointer events (`preview_over_cards.py`). A part of the list puts the stage into the
state its key names; picking keeps the state.

**Each surface puts its own half of the theme on before it opens a page.** The active Settings theme and the active
Widget Theme are one each in the process, and the Settings window applies its profile's when it is built.

**A theme edit restyles only what it changes.** Qt restyles a widget and everything in it for every `setStyleSheet`,
even of the same text, so the product sets a sheet only when it differs (`ui/tabs/shared_styles.py::set_style_sheet`),
and the preview keeps the pages it does not show outside the window: they take the newest theme when they are shown
again.

**A save is a new file and a new choice, never a file written over.** A user document's ID is the hash of its content,
so everything that follows the choice (Undo, Revert Changes, the other product's renewal, `.sst`) works on a saved edit
as on any other choice. `ui/appearance_user_files.py` owns the user's files: it writes the document and reads it back,
lists it, stores the choice in one write, and only then moves the version it replaces to `themes/set_aside/`. A failure
on the way takes the new file away again and leaves the choice and the drawing as they were. A set-aside version is
found by its ID (`AppearanceCatalog.set_aside`), has a row only while it is the choice, and is listed again when an Undo
or a revert chooses it: SRPSS deletes no theme of the user's. A right click on one of the user's own themes in the list
offers to take it off the list, which sets it aside the same way; the theme in use stays. What the Studio asks and tells
is `theme_files.py`; the prompts and file dialogs are Settings' own. The table of what Save does with each kind of theme
is in the [sheet](../Tasks/Design/Theme_Studio.md).

**Nobody loses an edit, and nobody is trapped.** Closing with unsaved edits asks (Save, Discard, Keep Editing). When
nobody can be asked (quit, Settings gone), the draft becomes a theme in the list, "<name> (unsaved)", and the choice
stays. An export writes the draft to a file the user names, never into SRPSS's own theme folders. An import becomes the
draft as one step of its history, through the loader a start uses: it chooses nothing and saves nothing, and its save
always asks for a name.

## Proven Windows backdrop mapping

Material density calibration belongs to runtime semantic composition, not authored catalogue files.
`core/settings/surface_opacity.py` owns the Settings Opacity Adjust mapping (-1..1; zero is the calibrated
recipe, negative removes a fraction of density, positive fills remaining transparency). The cached projection in
`ui/settings_surface_composition.py` applies calibration to the **combined native and Qt stack**, then solves each
neutral overlay alpha against its already projected parent. A native underlay, window shell and group must not each
claim an independent contrast floor for the same text. Acrylic, Frosted and Mica reduce combined density by their
material calibration; Glass gains density; Smoked reduces dark surfaces only. Structural alpha-zero roles remain absent.
Interaction fills retain their authored state distinction and receive the same mapping at their own layer.

The same module owns the actual text/surface stack map used by the analytic legibility tool. After density is resolved,
semantic ink keeps its authored RGB when raising ink alpha suffices; otherwise the smallest readable mix toward either
black or white preserves hue and seeks the role's contrast bar. Runtime material cards with dark ink use the same order
against their bounded panel (density capped at this calibration of the card's own surface; `SurfaceContrast.legibleInk`,
`Card_Surface_Materials.md` 3.3 "Dark ink"): the surface keeps its density and the ink is corrected. Encoded ink
brightness alone does not choose polarity; the actual composed locations do. Mode buttons resolve checked and hover ink
separately against those states, including styled subsection parents; a state ink alone may cross to the opposite pole,
and only when its own pole cannot read and the result lies beyond every location (R-186: a dark checked fill under dark
mode text); the lock icon consumes the same checked/hover ink, with checked precedence. State inks are cached
derivatives, never extra authored tokens. Faint 10–11px tertiary/helper ink reserves 0.3 contrast headroom above 4.5 for
actual antialiasing; mode-state ink reserves 5.1 for its small geometric icon/text. The disabled action text
(`control.ghost_action.disabled_text`, a disabled button's label) holds a 3:1 floor (`DISABLED_TEXT_FLOOR`) over the
button fill under the group, subsection and sidebar parents, polarity kept and well below the enabled 4.5:1: the
authored role is a dim ink at low alpha, which read 1.3-1.75:1 in about 70 of the 100 shipped themes (7 Dec survey);
like the other inks, an Off theme without an adjustment stays authoring identity. A switched-off field follows the
same idea in every theme, Off themes included (`_switched_off_fields`): its text reaches 3:1 on the field without
coming near the enabled text, and its frame and stepper are mixed opaquely into the field up to a small contrast
(`SWITCHED_OFF_FRAMES`), because an authored gold or green frame around dim words was the loudest thing in its row;
the authored colour still gives the hue. Status words ("Conflicts with ...", an account's state) take
`SettingsThemeSpec.status_text(kind)`: the theme's own success, warning and error colours raised to 4.5:1 over every
place they stand in, computed when first asked for; `shared_styles.show_status` is the only way a page shows one.
No extra panel density is invented
when a very transparent stack cannot meet a conservative desktop bound. Native pixel evidence remains necessary for
actual ink, blur and layered-window composition; the analytic model cannot prove every painted glyph or native AA
sample. `SettingsThemeSpec.material_tint()` exposes the cached material tint, and `window_surface()` composes the
existing window role over that tint once. `native_backdrop_request()` selects the existing untinted Accent state-3 blur
for every enabled Settings material. This avoids Acrylic state 4's observed alpha-insensitive luminosity on light tints;
Qt owns the controllable tint and haze. Glass has no material tint and retains its untinted primitive; Normal remains
Off. The raw `NativeBackdropStyle.native_tint()` recipe and authoring files remain unchanged.

Settings, Studio and Foundry chrome consume this shared native request and combined Qt window fill. The explicit
non-Windows underlay represents only the neutral blurred-desktop base; the same Qt fill applies the tint once.
Analytic tools model the material tint and semantic stack once. One bounded per-theme projection cache is invalidated
by the admitted override, so paint-time lookups perform no contrast search. Native visual acceptance belongs in
`Current_Plan.md`; this transparency contract does not establish native rounded-corner clipping.

All enabled Settings materials use `SetWindowCompositionAttribute` / `WCA_ACCENT_POLICY` state 3 on the existing
layered Qt HWND. The native adapter still exposes state 4 as a primitive, but the shared Settings composition request
does not select it.

```text
Off -> ACCENT_DISABLED (state 0)

Glass/Acrylic/Frosted/Mica/Smoked
    -> ACCENT_ENABLE_BLURBEHIND (state 3), zeroed native GradientColor
    -> Qt window_surface applies the resolved material tint once (none for Glass)
    -> remaining semantic Qt surfaces compose above it
```

`ACCENT_ENABLE_BLURBEHIND` is the undocumented AccentPolicy state used through `SetWindowCompositionAttribute`. It is
**not** the documented `DwmEnableBlurBehindWindow` API. Windows documentation about the latter must not be used to
declare AccentPolicy state 3 equivalent, obsolete or unsupported.

### Glass visual ownership

Glass is intentionally untinted at the native layer. A Glass theme obtains its appearance from the semantic Qt layers
painted over state-3 blur:

- `window.dialog_glass` controls the outer semantic surface;
- title bar, sidebar, navigation, panels, lists, buttons and other role alpha values compose above it;
- different Glass themes may therefore differ materially in RGB and opacity without changing the native primitive.

Do not make Glass opacity by inventing a hidden native tint or by changing the native primitive per Glass theme.

## Live Settings-root QObject lifetime

`ui/settings_theme.py` keeps registered Settings roots in a Python `WeakSet`, but **Python wrapper lifetime is not C++
QObject lifetime under PySide**. A `SettingsDialog` wrapper can remain weak-referenceable after Qt has deleted the
underlying C++ object. Theme publication must therefore validate each registered root with Shiboken before applying QSS.

Required transaction behavior:

- an invalid/deleted QObject wrapper is stale ownership debris: prune it from the registry and continue publishing the
  theme;
- if a `RuntimeError` occurs and Shiboken confirms the target became invalid, prune it and continue;
- a renderer failure from a still-valid Settings root is **not** stale ownership and must remain fatal so
  `settings_theme_runtime.py` can roll the theme transaction back;
- do not solve stale wrappers by weakening all renderer errors, retry timers, event-loop pumping or asynchronous QSS
  replay.

This distinction is important for native Glass/Acrylic as well as QSS. A stale root-QSS listener must not abort theme
publication before the live native-backdrop listeners receive the committed theme.

## Native transition ownership

The native mode is stateful but simple. Avoid compositor churn.

- Enabled material -> enabled material: native no-op; only the cached Qt tint/surfaces change.
- Any material -> Off: state 0 disables the AccentPolicy backdrop once.
- Off -> material: install state 3 once.
- Repeated Off is cached even though the adapter returns False to mean no material is active.

No post-show retries, zero-delay timers, stylesheet replay, event-loop pumping or repeated native calls are part of this
contract.

The mode -> AccentPolicy mapping is one function, `core/windows/dwm_blur.py:apply_backdrop`, called by Settings'
backdrop owner and by the Visualizer Studio's frameless window (`ui/studio/surface.py`), which carries the active
theme's material the same way (applied once on first show; Normal makes no call). The Studio window is a Qt Quick
(OpenGL, alpha surface) top-level rather than a layered QWidget HWND, so its composition is not covered by the
physical validation of the Settings HWND: it awaits its own physical Default Dark / Acrylic / Glass smoke
(`Docs/Tasks/Materials.md` 1.9). The forged edge painter is likewise shared (`ui/settings_window_edge.py`, below).

## Non-Windows material underlay

Native Glass/Acrylic exist only on Windows. On every other platform the dialog's backdrop owner
(`SettingsDialog._apply_native_backdrop_theme`) never calls `core/windows/dwm_blur.py`; it paints one opaque
underlay beneath the dialog content instead (`ui/settings_material_underlay.py`), announced once per process with
`[PLATFORM]`. The underlay stands in for "the blurred desktop under the material": a neutral matched to the
palette polarity (`settings_theme_is_light`). The shared Qt `window_surface()` combines the resolved material tint
and shell above this neutral exactly once, matching the Windows split between native untinted blur and Qt tint.
Theme files carry no per-platform data. Mode `off` paints no underlay. Windows never paints it.
The Studio window, which wears the same material, never calls `dwm_blur` off Windows either
(`StudioWindowSurface.apply_backdrop`); its theme owner (`ui/studio/theme.py` `studio_theme`) composes the window
surface over this same underlay, so the Studio is opaque there for every material. Off Windows, Settings text over
the underlay is never less legible than the Windows black/white-desktop bound the legibility contract checks
(`tools/theme_legibility.py` with the underlay as the desktop: no role of any shipped theme regresses, 8 Nov).

Why opaque: Linux compositors (where present) show the raw, unblurred desktop through translucent layers, and
without a compositor those layers fall onto black, so the authored look and readability would depend on the
wallpaper. Compositor-specific blur (e.g. KWin's blur-behind hint) is a possible later refinement tracked in
`Linux_Plan.md`, not part of this contract.

## Rejected backdrop architectures for the current Settings HWND

The following were investigated and are **not** current implementation options:

- `DWMWA_SYSTEMBACKDROP_TYPE` / `DWMSBT_TRANSIENTWINDOW` as Settings Glass;
- `DWMWA_REDIRECTIONBITMAP_ALPHA` as a bridge between Qt alpha and the Glass backdrop;
- a QWindow Expose callback/reassertion;
- a post-show native retry;
- native-then-QSS replay ordering;
- near-clear state-4 Acrylic as a fake Glass underlay.

The system-backdrop path accepted DWM writes/readbacks but failed to compose reliably on first startup. The near-clear
state-4 experiment produced an opaque black Settings surface. The physically accepted solution is state-3 Glass on the
same AccentPolicy family as Acrylic.

A future move to DWM system backdrops is an **architecture change**, not a theme tweak. It requires a deliberate
non-layered/native-host presentation design and fresh physical proof before this contract changes.

## Semantic QSS ownership

`ui/settings_theme_qss.py` is the central colour serializer. Opaque semantic values may render as compact hex;
translucent values must retain integer 0-255 alpha in Qt `rgba(...)` syntax.

`ui/settings_theme.py`, `ui/tabs/shared_styles.py` and component renderers own selector/geometry application while
ThemeSpec owns visual values. Typography, spacing, radii, dimensions and behavior stay renderer-owned unless
deliberately promoted into the schema.

The rounded Settings outer edge remains renderer-owned: its geometry and painter live in
`ui/settings_window_edge.py` (`paint_forged_window_edge`), called by Settings' `ForgedWindowEdgeOverlay` and by the
Studio's frameless window, never copied. Its geometry is fragile and is **not** theme data; only its colour
(`chrome.outer_border`) is themed.

**Windows rounds both windows itself (22 Dec 2026).** On Windows 11 Settings and the Studio ask the system for its
rounded corners and no line of its own (`core/windows/dwm_corners.py`, asked at each show, square while maximised by
us). The compositor then clips everything in the window along its curve, the AccentPolicy blur too, which no region,
mask or painting of ours can, smooths the edge and adds its soft shadow, which fades with the window. The border is
painted inside that curve (`system_clipped`): as wide as before, its inner edge concentric. The radius is Windows' own,
8 px (`SYSTEM_CORNER_RADIUS`), bordered or Borderless: a rounder one would show blur between the two curves again.
Microsoft's guidance says layered windows are not rounded; ours are, on build 26300, and the note repeating it kept this
untried for six weeks. Before, square blur lay outside every corner, widest in Borderless, whose painted radius was
twice as large. Evidence: `.artifacts/evidence/settings/native_corners/20261222_*` (`borderless_before` against
`borderless_after`, `bordered_after`, `studio_before` against `studio_after`), 150 %, one wallpaper, a dark Glass and a
light Frosted theme. Where the system does not round windows (Windows 10, Linux), the corners below stay as they are.

**See-through corners (11 Nov 2026, plan 1B.9; the fallback since 22 Dec).** The native window is a rectangle; the
rounded silhouette is the 4 px rounded border itself. Every pixel outside the border's outer edge is left see-through:
the painter overwrites it with alpha 1/255 (`CORNER_OUTSIDE_ALPHA`), whatever the content painted there, so the corner
shows the desktop through the window's material and never a painted colour. Not alpha 0: Settings is a layered window
and Windows passes the mouse through a layered window's alpha-0 pixels, so one invisible level keeps every corner pixel
the window's own for hit-testing, drag and resize, exactly as when the corners were opaque. The size grip keeps its
place 4 px inside the bottom-right corner (`SETTINGS_SIZE_GRIP_INSET`), wholly inside the border. A painter can only
overwrite what is beneath it in its own surface: Settings' overlay paints into the dialog's backing store, so it
overwrites the shell surfaces beneath; the Studio's edge is a Quick item with its own texture, so the Studio's
full-window fills (the window surface and the title bar) are rounded (radius 7, under the border's stroke) instead.
Maximised, the edge is a plain rectangle and nothing is cleared. Bars: `tests/test_window_edge_see_through_corners.py`
(painter at 100/150/200%, negative control), `tests/test_settings_forged_edge_over_content.py` (real dialog, size grip),
`tests/test_studio_chrome.py` (the real Studio shell rendered off-screen, negative control).

This replaced the *forged* edge (April to 10 Nov 2026): opaque corner caps and a 6 px backing stroke in the title-bar
colour forced opaque camouflaged the rectangle outside the border. The border's outer arc already reaches almost to
the window corner, so the caps only ever showed as a small wedge of flat camouflage colour at each corner (a
near-white speck on light themes), and the backing, 1 px wider than the border on each side, showed as a 1 px line
just inside it. That line was camouflage showing through, not an authored highlight (no theme role; its colour was
the title-bar fill forced opaque), so it was dropped with the caps.

The edge paints **over** the window's content in both windows (the Studio's edge item at z 1000; Settings' overlay, a
mouse-transparent child kept above every other child). Settings' shell surfaces fill the whole window
(`window.dialog_glass`, the title bar), so an edge painted beneath them is covered: dark themes author those surfaces
nearly clear and hid the defect, light themes author them nearly opaque and lost the border and the rounded corners
(fixed 8 Nov 2026; bar: `tests/test_settings_forged_edge_over_content.py`). `SettingsDialog.paintEvent` paints only
the non-Windows material underlay (`paint_material_underlay`), beneath the content.

**What painting cannot remove.** The AccentPolicy material covers the whole window rectangle and ignores window regions
and masks, so a painted see-through corner still shows the *blurred* desktop, not the raw desktop. Only the system's own
rounding clips it (above). Native acceptance is visual: a properly rounded, antialiased border with no painted colour
and no blur outside it, in dark and light themes. Offscreen captures prove the painter and the Studio shell but cannot
close this native composition gate.

`tools/settings_native_corners.py` captures this gate from the Windows desktop after `DwmFlush`, using an isolated
profile and controlled backgrounds; never substitute its offscreen functional checks for those pixels. The rejected
logical-mask and post-Accent physical-region evidence of 9 Nov is under
`.artifacts/evidence/settings/native_outer_border/` (`20261109_border_before`, `20261109_border_candidate`,
`20261109_region_diagnostic`, `20261109_physical_region_diagnostic`). [Microsoft's rounded-corner
guidance](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/ui/apply-rounded-corners) also excludes
per-pixel alpha layering and window regions from system rounding, including the opt-in API; for layering that is not
what the system does (22 Dec, above).

### Native corner measurements (11 Nov 2026, plan 1B.9)

`tools/settings_native_corners.py` measures the real Settings dialog or the real Studio window (`--window`),
captures several border widths from one short showing (`--extra-border-device-px`, device pixels, applied through
`paint_forged_window_edge`'s measurement-only `extra_border_device_px` / `border_growth` parameters; no product
caller passes them), can set a native region before the Accent call (`--region-before-accent`), and can emulate
another DPR (`--qt-scale-factor`: Qt rasterises at the emulated DPR on the real 150% monitor; DWM shadow and blur stay
at 150%). Besides the nominal-arc count it reports the **escape**: changed pixels beyond the painted border's outer
edge, and that edge's "leg" (how far from the corner it leaves the window edge: the nominal arc's leg is its radius,
a square corner's is 0). Evidence: `.artifacts/evidence/settings/native_corners/20261111_*` (table
`20261111_summary/corner_table.json`; corner crops and comparison sheets only); real wallpapers (`uwyTD.jpg`,
`Usu_Underwater_Lab_1440p.png`), Alpine Observatory (Mica, dark) and Pearl Blush (Frosted, light).

Forged edge, by border width (per corner, all four theme/background cases alike):

| DPR | width | escape px (all forged camouflage) | painted-edge leg | nominal-arc changed px |
|---|---|---|---|---|
| 150% (real) | 4 px / +1 / +2 device px | 5 / 3 / 1 | 3.27 / 2.42 / 1.62 px (nominal 9.75) | 21 / 21 / 21 |
| 100% (emulated) | 4 px / +1 / +2 | 3 / 1 / **0** | 2.18 / 1.34 / **0.58** px (nominal 6.5) | 8 / 8 / 8 |
| 200% (emulated) | 4 px / +1 / +2 | 8 / 6 / 3 | 4.36 / 3.50 / 2.69 px (nominal 13) | 34 / 34 / 34 |

The worst escape difference stayed 224-251 on light themes and 62-72 on dark themes until the last pixel went.
**Rejected: thicker borders.** Within the operator's +2 px they shrink the camouflage wedge only by squaring the
outer corner; they remove it only at 100%, where the corner is then square (leg 0.58 px). The width stays 4 px.

**Rejected: a native rounded region set before the AccentPolicy call** (`CreateRoundRectRgn` at the nominal radius,
`SetWindowRgn`, then Accent on the regioned HWND; `GetWindowRgn` reports COMPLEXREGION). Windows clips Qt's painting
to the region with an aliased staircase but still composes the material across the whole rectangle (worst
difference 57-58 on the light wallpaper, 12-13 on the dark). Same result as the region applied after Accent (9 Nov).

**Shipped: see-through corners** (above). Native, 150%, the same four cases (`20261111_settings_150_see_through`,
`*_forged_vs_see_through.png`): the corner outside the border shows only the material, the border is round and
antialiased, the camouflage speck and the inner line are gone; worst escape difference falls from 225-251 to 71-86 in
the three cases with a light theme or a light wallpaper and from 72 to 41 in the dark/dark case (what remains is
material plus the border's antialiasing). The Studio is proven off-screen (`20261111_offscreen_see_through`, a
never-shown render of the real shell): its corner alpha outside the border is 1 where it was 255. Its native capture
showed no Quick scene until 22 Dec: the tool never revealed the cloaked window. It does now.

Settings shadows remain under `ui/widgets/control_shadow.py`; ThemeSpec supplies their semantic visual parameters.
Runtime screensaver widget shadow authority is separate. A control's body cast (`_BodyShadowEffect`) draws the control
through `drawSource` (exact), except inside another effect (a `StyledPopup`'s body carries a drop shadow): there
`drawSource` renders the widget with its offset applied twice, so the pool popup's pills and Order combo were drawn
displaced or not at all while their casts stayed in place (operator, 7 Dec), and the control is drawn as Qt's own
effects draw their source, its device-coordinate pixmap under an identity transform. The popup body (`PopupSurface`)
paints `popup.container.surface` at full opacity: a popup is its own window with no native material behind it, so a
translucent body showed the page through it unblurred.

Rounded borders on action buttons (every `OutlinedButton` role: compact, standard and the Sources look, each keeping
its original size), buckets, lists, the content area and popups are painted as one `QPainterPath` stroke
(`ui/widgets/outlined_button.py`, `ui/widgets/continuous_border.py`); their QSS border stays transparent. Qt style
sheets draw a rounded border as separate edge and corner pieces whose antialiased ends overlap, and a translucent
theme border colour then shows seams (R-101). New outlined controls reuse these painters rather than a QSS border.
A disabled button's label takes the disabled action text in every role, beside its painted disabled outline: the
compact and Sources roles through their own rule, the standard role, plain buttons and popup buttons through the root
sheet's `QPushButton:disabled` (a widget's own colour rule, such as the mode toggles', still wins).

Popups are separate top-level windows and inherit nothing. `ui/styled_popup.py` applies the Settings root stylesheet and
paints `PopupSurface`, so every popup, including the colour picker and account dialogs, takes the active theme's text,
controls and border. `_popup_body` makes that body with the room for its shadow, and the colour dialog stands in it too,
in its own `color_picker.window` colour; the parts Qt draws itself (the strip beside the brightness slider, the
swatches' frames) take the theme's colours from the dialog's style sheet. A new dialog builds on `StyledPopup` (or those
two pieces), never on a bare `QDialog` or `QMessageBox`. File and folder pickers stay native OS dialogs. Every Settings
action button (tabs, popups, Guided Setup / Quick Start) uses the ordinary Settings button semantics
(`control.button.surface` at rest, `hover_surface` on hover); there is no emphasis-pill style. A default button answers
Enter but is never painted as a permanently filled pill, which reads as a stuck hover in themes that fill it. Navigation
pills, mode toggles and the setup Enable/Disable All actions keep their own theme roles. Only warning, error and success
popups show a glyph beside the title; a plain question or notice shows its title alone.

Bucket headers (`BucketToggle`, every collapsible bucket in Settings and the wizard) lay out their label exactly as Qt's
tool-button label does (arrow box `iconSize.width + 4` by the content height, title after it) except that the title sits
1 px (normal) or 2 px (large) further from the arrow, because the windows11 down arrow fills its box. The size hint
grows by the same amount, so a title never clips at any scale. The header padding is renderer geometry defined once in
`ui/settings_theme.py` (its QSS and `BucketToggle` both read it; the renderer never imports widgets).

Expanded bucket children use `BucketTreeBody` (`ui/widgets/bucket_tree.py`) through the shared bucket and Visualizer
scaffold builders. One 18-logical-pixel content gutter per disclosure level preserves each level's sibling label/control
columns. The body paints a 1-logical-pixel connector using the active `bucket.open.border` colour at 42% of its authored
alpha. Theme schema, settings values, persistence and accordion ownership are unchanged.

The actual widget/layout tree owns these rails: horizontal form rows contribute their first visible label/control;
vertical grouping hosts are transparent; a nested bucket contributes its header while its `BucketTreeBody` owns its
descendants. Shared explanatory label styles and contextual status owners mark their labels as `settingsAnnotation`;
they remain visible in their existing positions but are not independent tree leaves. Hidden rows, spacers, empty
alignment labels and these annotations are excluded. Each trunk ends at
the last visible relevant child, using mapped widget geometry at paint time. Existing Qt layout requests invalidate the
decoration after lazy insertion, conditions or expansion; ordinary resize/scroll/theme paints handle the rest. There are
no retained endpoint maps, per-page renderer copies, event filters, subscriptions, timers, polling or geometry writes.

Shared combo typography uses positive point sizes equivalent to its authored 14/13/12 logical-pixel sizes at
Windows' 96 logical DPI. Qt 6.11's Windows 11 menu-indicator metric reads `QFont.pointSize()` even for a pixel font;
pixel-only combo QSS therefore produces `QFont::setPointSize(-1)`. Preserve text metrics at the shared style owner,
without suppressing messages or replacing the native style. Painted onboarding labels adjust fonts in their
original units through `ui/onboarding/common.py`, including Arrange's readable minimum size.

## `dark.qss` status

`themes/dark.qss` is **retired and physically deleted**. Both runtime loaders are gone after caller-proofing the
surviving structure: `ui/settings_theme.py` owns the narrow Settings-root typography/checkbox structural base,
`ui/settings_menu_style.py` owns tray-menu structure using ThemeSpec context-menu roles, and the color-picker wrapper
owns its residual subsettings chrome. No legacy palette was copied into a replacement monolith.

The permanent rule is simple: never restore `dark.qss`, add a fallback stylesheet loader, or replace it with another
monolithic Settings QSS. Surviving structure belongs to narrow renderer/component owners; colour, opacity and shadow
semantics belong to `SettingsThemeSpec`. Native backdrop code and forged edge geometry remain separate owners unless an
independently proven defect requires change. Acceptance evidence is retained in `Docs/TestSuite.md`; the completed
execution diary is not a live architecture document.

## Theme Foundry authoring contract

Theme Foundry must consume the current `SettingsThemeSpec` and `ui.settings_theme_io` APIs directly. It may not maintain
a private old schema.

Required backdrop authoring semantics:

- expose `Off`, `Acrylic`, `Glass`, `Frosted`, `Mica` and `Smoked` as supported schema-v6 modes;
- tint controls are meaningful only for the tinted materials (Acrylic, Frosted, Mica, Smoked), whose alpha must remain
  non-zero;
- Glass must be described as untinted AccentPolicy state-3 blur whose visible colour/opacity comes from semantic Qt
  surfaces;
- Glass must never be authored as a pale/clear Acrylic recipe;
- the DWM system-backdrop experiments (Mica/transient window, rejected above) are not selectable theme modes; the
  selectable Mica is, like every enabled material, the untinted AccentPolicy state-3 blur with its own tint drawn by Qt
  (`native_backdrop_request` in `ui/settings_surface_composition.py`);
- save only complete themes that strict runtime loading can round-trip;
- after saving, `tools/generate_appearance_themes.py --write` turns the pack into the documents the product lists;
- `Save Widget Counterpart…` is an explicit authoring action, not runtime coupling: persist the current Settings theme
  into the catalogue first so it has a stable `builtin:`/`file:` identity, then generate/save the `.srwtheme` through
  the same `widget_counterpart_for_settings_theme()` authority used by the curated mirror pack; never duplicate the
  semantic mapping inside Foundry.

Foundry previews are authoring aids, not runtime authorities. The actual Settings window remains the final visual oracle
for layered composition.

## Change guardrail

For any future Settings visual/backdrop change:

```text
inspect exact current source
-> identify semantic owner vs renderer/native mechanism
-> make one bounded ownership change
-> strict theme round-trip/focused tests
-> physical Default Dark + Acrylic + Glass smoke
-> update this contract only when the proven architecture changes
```

Do not fix a native-material problem by perturbing stylesheet order, and do not fix a QSS-role problem by changing the
native compositor.

## Shared content-list style

Settings' content lists (the theme list, Sources' Folders and online lists) are `OutlinedListWidget`s bound to one
style, `shared_styles.SETTINGS_LIST_STYLE` (`apply_settings_list_style`): the list typography (Jost family, one size,
projected through `settings_typography_qss` like every shared style, so light palettes get the readability face) and the
row height (`SETTINGS_LIST_ROW_HEIGHT`). Surface, text, hover, selection, padding and radius stay with the root
`QListWidget` rule in `ui/settings_theme.py`; the frame is painted seam-free. Row delegates draw their text with the
list's own font (the style's), set no font and synthesise no face; distinctions are semantic (a short ALL CAPS tag in
`control.list.selected_accent`, as Sources' `JMIW POOL` rows), never a slant. Painted row glyphs (the theme star,
Sources' status marks) share one stroke width (`theme_list.LIST_GLYPH_STROKE`). Bar:
`tests/test_settings_list_style_real_dialog.py`. The lists' vertical bar is the theme's, from the same owner
(`shared_styles._settings_scrollbar_qss`: input-surface track, list-accent handle, no arrow buttons); the filter's
suggestion popup (`COMBOBOX_POPUP_VIEW_STYLE`) takes the same bar, and so does every tab's scroll area
(`shared_styles.SCROLL_AREA_STYLE`, bound live through `apply_scroll_area_style`; Guided Setup's pages in Settings
included). Without it Qt paints the platform style's native bar (black and white under Fusion/offscreen, the system's
own scheme under Windows 11), which ignores the theme. Active Just Make It Work pools are rows in Sources' list (heading
"Pools and Feeds, Most Used First: Drag to Reorder"), an arrow glyph and the `JMIW POOL` tag, with a right-aligned share in percent and a
validity mark read from stored health (no network, no timer); the style is 12 pt Jost on 32 px rows. Evidence (12 Nov,
Sources above Themes at 2x on three themes): `.artifacts/evidence/settings/rss_pools/20261111_restyle/`.

The Settings size grip (`settings_dialog.CornerSizeGrip`) paints three solid antialiased strokes in
`chrome.size_grip` (a dotted aliased pen read as the native Windows grip on light themes).

## Catalogue palette previews and favourites

The theme list is a `ThemeListWidget`: one delegate paints each row's right-aligned 2×2 palette and star, without
per-row child widgets. Palette RGBs are derived once from the document's own colours, ranked by role prevalence and
alpha, grouping nearby shades and excluding invisible/shadow effects. The window's and the widgets' colours each count
as half, because the window has several times as many roles. Fully transparent palettes preview their authored RGBs.
These previews never become a new palette authority. The square's slightly rounded 2 px border uses the current
`swatch.border`; palette cells are clipped inside it so they cannot leak through corners or tint the border. The star
uses `control.list.selected_accent`.

`appearance.favourites` is one list of theme IDs. Favourites sort first, retaining catalogue order within both groups,
and an ID whose file is missing is kept for its return. A star click or Ctrl+D in the focused list toggles only this
preference; selection and active theme do not move.
Names elide before the decorations; the square remains at the visible viewport's right edge.

## Theme filter

The Themes page has a type-in filter (`ui/widgets/theme_filter.py` `ThemeFilterField`) beside the two border buttons,
across the row's free space.

- **Terms are derived, never tagged.** `ui.theme_semantics.theme_filter_terms(theme)` reads only the document (no active
  theme, no opacity projection), so a user's own themes are covered automatically. Tone, from the window: `Light` when
  the ink is dark on a light surface (`uses_dark_text_on_light_surface`: ink luminance <= 0.18 and surface >= 0.55),
  else `Dark`. Materials: the window's `backdrop.mode` (`off` is Normal) and the cards' `card.material`, once when they
  agree, labelled by `SURFACE_MATERIAL_LABELS`. Colours name the theme's visible identity, from both halves (window:
  `control.list.selected_accent`, `panel.group.surface`; cards: `widget.accent` else `card.border`, `card.background`).
  Hue buckets (HSV degrees): Red < 15, Orange < 45, Yellow < 70, Green < 160, Teal < 195, Blue < 250, Purple < 290, Pink
  < 345, Red again to 360. The accent always contributes its family unless it is neutral (chroma < 18 of 255 or
  saturation < 0.22: steel and slate greys). The surface contributes only when it is clearly coloured to the eye (chroma
  >= 56 and saturation >= 0.5), so the faintly tinted near-black navy/plum and near-white surfaces most themes use name
  nothing. A theme with no colour family is `Grey`. Guard: no colour family may cover more than a third of the shipped
  catalogue (`test_theme_filter_terms.py`); a colour word must narrow the list.
- **Matching.** Case-insensitive; words combine with AND; an empty filter shows everything
  (`theme_matches_filter`). A word matches a name by word start: it is a prefix of one of the name's words, split on
  non-alphanumerics, with bracket tags such as `[Glass]` as words too (a query word spanning words, such as
  `two-tone`, must match consecutive name words). "Red" therefore never finds "Weathered". A word matches a term
  when it equals or prefixes it.
- **View state only.** Filtering only hides `ThemeListWidget` rows (`set_filter_text`): the current/selected row stays
  (even hidden), no selection signal is emitted, nothing is re-applied and nothing is written to Settings.
  Favourites and their favourites-first order are unchanged; the filter is re-applied after a
  favourites reorder. When nothing matches the list paints a short empty-state line. Filtering runs on
  `textChanged`; there are no timers.
- **Autocomplete.** A `QCompleter` completes the last word and keeps the words before it. Its model is the tones,
  materials and colour families that occur in the loaded list, then the theme names
  (`ThemeListWidget.filter_vocabulary`), rebuilt when the list's themes change. The popup reuses
  `COMBOBOX_POPUP_VIEW_STYLE`; as a translucent top-level it fills its rounded body itself with `combo.popup.surface` at
  full density, as an open combo list does (never blended with black, which made cream grey; opaque: a suggestion list
  over the theme list must not let rows bleed through) and strokes `combo.popup.border` as one continuous path. Its
  corners stay see-through.
- **Look.** `THEME_FILTER_INPUT_STYLE` (shared_styles) uses the `control.input.*` roles at the border buttons' height
  and radius, with a transparent stylesheet border; the field strokes `control.input.border` as one continuous path (no
  seams). The clear (x) is painted in the input ink and shows only while there is text.
- Tests: `tests/test_theme_filter_terms.py` (synthetic specs), `tests/test_theme_filter_real_dialog.py` (real
  `SettingsDialog` with one theme of the user's own; expectations derived from the catalogue).

## Theme sorting (standalone tool)

[Theme Sorter Foundry](../Guides/Theme_Sorter_Foundry.md) previews editable Settings themes on itself and performs
explicit paired Widget/Settings theme file rename/delete using `linked_settings_theme_id`. It does not change product
theme selection. [Test Durability](../Guides/Test_Durability.md) prevents freezing current curated colours, file names
or pack count in tests.

## M4 Unified Appearance Theme: design detail

(The live boxes are `Docs/Tasks/Design/M4_Appearance.md` and `Docs/Tasks/Appearance.md`. Status: the schema, roles,
projections, catalogue, single choice and conversion are built, `[~]`; the colour fixes and the Themes page controls are
planned.)

- **Semantic completeness alongside unification (operator, 18 Nov):** use the [static source
  inventory](../Audits/Theme_Hardcoded_Colour_Inventory_2026-12-05.md) to review fixed colours, alpha, tint and
  independent Settings/widget/fullscreen surfaces, then give missing eligible elements typed roles **where the
  element genuinely has an authored surface/ink purpose**, especially the Media Control Bar (distinct from the Media
  card), volume child, branded headers, seekbar track/fill and overlay controls. Seed every new role with the
  **effective visual value the element renders today**, including existing style overrides, so the default unified
  theme is visually unchanged unless the operator explicitly requests a change. Preserve fullscreen Now Playing’s
  two fill-opacity biases as neutral-zero adjustments on the resolved Normal semantic alpha, not new standalone
  colour authority or preset metadata. Preserve shared renderer/semantic ownership and per-element
  inheritance/Normal overrides; avoid indiscriminate material passes for decorative lines, tiny fills or
  already-correct surfaces. Prove baseline parity with before/after pixels before re-authoring aesthetics.
- **Media application-volume child border thickness becomes semantic at M4 (operator, 19 Nov):** introduce an
  authored, typed `media.volume.outline.width` thickness role shared by both the vertical track and its filled-level
  outline, and use the current **2.5 logical px** as the unified-theme baseline. The Widgets → Media → Volume
  Control **Outline Width** setting, added before M4, must then become an explicit override of that role; an
  untouched/default value must inherit the theme instead of freezing all users at 2.5 px. Preserve non-default
  user-authored widths across migration, including zero (intentional no outline). Keep the material-border 20% alpha
  adjustment and the single-stroke clipping behavior independent of thickness. Confirm round-trip, theme
  switch/reset, DPI scaling, both alignment sides, Normal/material states and no new renderer or capture.
- **Hierarchical sub-semantics (operator, 20 Nov), if architecture and cost allow.** Each role (for example
  border: colour, thickness, surface) has an overarching semantic, and each element (a widget's border, the volume
  child's outline) may carry an optional sub-semantic that takes authority for that element when provided.
  - Design check first: resolve the hierarchy once, at theme load and on change, into flat per-element values,
    so drawing reads one value with no per-frame lookup chain. Record the cost (zero recurring work) and the
    precedence: element sub-semantic, then role semantic, then theme default, then user Style Override where exposed.
  - Defaults: no sub-semantic is authored where today's look comes from the role. Where an element differs today,
    its sub-semantic reproduces that, so the regenerated themes render as now (pixel comparison per theme).
- **Theme-authored legibility guard per eligible surface:** evaluate a typed semantic on/off (and inheritance
  precedence) for the guard/legibility panel, resolving theme default -> user Style Override if that component
  exposes one -> material child, with no duplicate shader or capture. Defaults mirror **current effective
  per-component states**: the ordinary Media card keeps its guard; the volume child and Media Control Bar do not
  have theirs restored by accident. Do not apply a global switch that disables guards on unrelated cards or
  sacrifices necessary contrast; prove light/dark/bright-scene ink accessibility and independently configurable
  card/child guards.
- The curated themes, the user's own and Custom are converted without any change of look (22 Dec). **The colours were
  corrected after that, on their own [~]:** in 40 of the 117 shipped widget pairs the accent stayed under 4.5:1 on the
  card or its panel (Royal Orchard 1.56, Tungsten Brass 2.08, Lantern Grove 2.39), and three headers' labels just under
  it on their fill. Each accent became lighter in a perceptual space (Oklab) until it read, as strongly coloured for its
  new lightness as before; the roles that carry the same colour as an ink or a graphic went with it (progress, volume
  fill, menu marks), borders and surfaces of that colour stayed. The accent is now a graphic well over 3:1 everywhere,
  and the ink correction has little left to do, so an accent no longer collapses toward the card text.
  `tools/theme_legibility.py` finds no failing card role in any shipped theme. Its Settings part still names the text
  over see-through windows (Glass and Acrylic over a white desktop): that is the material, not a colour. Pictures:
  `.artifacts/evidence/settings/theme_studio/20261222_colour_corrections/`.
