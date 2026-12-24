# Visualizer Reference

Current visualizer behavior and accepted presentation architecture.

Cold Quick-owner source admission follows **bind ThreadManager/generation → acquire → commit playback → explicitly
ensure capture when playing → start the logical producer**. Media may report playing before `start()`; that cold
observation records playback truth without calling `wake()` against an unbound source. Repeating the same True
playback state after acquisition is not an audio edge, so it cannot substitute for explicit startup admission.
Post-start pause→play preserves the normal wake/freshness contract. Failed admission releases the acquired source
and leaves no logical producer; a paused start acquires ownership without starting capture.

## 1. Modes

Visualizer uses its own logical production and viewport/scale geometry; ordinary-widget retained-child Edit
normalization does not own its paint or cadence.

`core/settings/visualizer_mode_registry.py` is the sole catalog authority. `VISUALIZER_MODE_IDS` / descriptors own
current membership, display names, shell/clip policy, lazy runtime/renderer/Settings/capture wiring and capability
metadata. **Do not mirror the registry here as a hand-counted list.** Adding a descriptor must automatically join
registry-derived Settings, dormancy, switching and harness coverage.

This reference documents shared policy plus mode-specific exceptions where they matter. Experimental status is an
admission state, not permission to create a private scheduler/presentation engine. Shared-profile routing is explicit
descriptor metadata. Spectrum-family 3D modes reuse the shared DSP implementation but own their persisted technical and
source profiles; old borrowed values are promoted only once. **Spectrum bar shaping is a descriptor-declared
capability**, not a universal BeatEngine operation. Only Spectrum, Extruded Spectrum and Neon Lake (`shockwave_grid`)
evaluate authored Spectrum shape nodes/lane strengths. Bubble and Sphere consume raw FFT/zone/control/transient data
without that stage. Spline Curve (`devcurve`) layer motion consumes a pre-AGC musical-energy output instead of shaped
Spectrum bars; Spline Curve applies its separate authored layer shaper in its logical runtime. Oscilloscope retains
waveform analysis. The single shared engine fences the policy on every activation/compute snapshot, with no second
DSP/capture authority. Bubble's accepted response is protected by differential synthetic PCM tests against the former
shaper-enabled path (energy, transient, onsets and adaptive-floor history); never replace this with static curated
preset-value assertions. Heavy implementation resources remain lazy and retire through the normal owner.

### Settings declarations

**Approved optional post-NF primitives, 23 Nov:** Existing-mode ports and
the native Studio N5.8 switch are parity obligations before any of the
six approved artistic extensions. The active N4/N6 art box in
`Current_Plan.md` governs all six optional additions to existing
Extruded Bubble, Waveform Ribbon and Neon Lake. Each must be reachable
in its existing Studio with canonical appearance AND music-reactivity
controls, preserve the original effect when off, and have a new,
freely editable demonstration preset. **No automated test may ever
read or use ANY real operator/curated preset**, even for schema,
roundtrip, saved bytes or visual snapshots. Create test-owned synthetic
settings and temporary preset-shaped files instead. Live human
reference captures and preset demonstrations do not define correctness.



`core/settings/visualizer_mode_settings.py` owns every registered original mode's body declarations;
`iter_mode_settings()` is the membership authority. Canonical defaults and editable presets own values. The model,
appliers and lazy body use the same declared type/range/owner, while bespoke editors retain named Custom
build/load/collect entries.

A mode with a registered Studio adapter (`ui/studio/registry.py`) gets an **Open Studio** button in its preset row on
every preset slot (the Studio opens on the slot shown, and its Save To <Preset> authors the curated presets; every mode
has one, and Settings' former Edit Preset is deleted). A mode whose controls are all Studio-edited (currently Waveform
Ribbon) builds its body with `build_studio_owned_mode_ui` (`ui/tabs/media/spec_mode_builder.py`): preset row and one
sentence, with values kept in the unchanged lazy-value/technical owners. The spec stays the declaration authority either
way; `Docs/Reference/Visualizer_Studio.md` owns the Studio contract.

Control types: `Slider`, `Toggle`, `Choice`, `Colour` and the **visual controls** (2026-10-18) `Range` (two values on
one bar, low <= high, persisted `[low, high]`: the reactive quiet..loud span; `scalar=True` admits a stored single
number x as `[x, x]`, so a Slider promoted to a Range keeps every stored value exactly), `Gradient` (independent
Dark/Light XY endpoints controlling direction, span and placement), `Triangle` (three shares summing to 1 placed by one
node, e.g. Fuse / Pop / Bounce) and `Direction` (`[around, height]` degrees on a disc, around wrapping, height clamped;
"arrow" for a stream, "light" for a light; equal height bounds make a compact angle dial for 2D directions such as
gradients, shadows or screen-plane rays, a visual replacement for 8-way direction drop-downs). Their widgets live in
`ui/widgets/visual_controls.py` (`RangeSlider`, `DirectionMapper`; a `Gradient` and a `Triangle` are edited in the
Studio and have none) so any Settings builder (Transitions, widgets) can adopt them: they paint the shared slider's
theme tokens (groove, fill, 16x10 pill handle, hover/pressed, and the page's single last-moved highlight via
`shared_styles.mark_last_moved_control`), repaint on theme change, ignore the wheel, offer keyboard control and an
accessible description, and save once per gesture or keyboard step (`valueCommitted`; the value label follows
`valueChanged`). Use `when` conditionals and nested buckets heavily so a body shows only what the current choices use.

`Choice(direction_mapper=True)` adds a shared `DirectionChoiceMapper` beside an existing compass enum combo.
The combo remains the sole value; the dial snaps to its admitted compass choices and disables for nonspatial values
such as Random or Center Out. Signal-blocked loads refresh the dial without writes. Undo restores the enum even
when a later selection or conditional has disabled interactive input. Bubble's specular direction and
Sphere's light direction use this adapter without changing their persisted meaning. Bubble's Stream Direction uses
the same adapter; None and Random retain their existing enum semantics and disable the compass.
The shared Transitions Direction row uses the same adapter, refreshing from each spec's own label-to-code mapping.
Lists without compass choices retain only their existing categorical selector; they do not show an inert compass.
Shared controls whose target changes with navigation retain that target in undo state; restoring an edit on another
transition updates that transition's existing leaf without changing the currently viewed page.

Advanced uses the existing large bucket header. Technical is nested within Advanced, alongside the mode's advanced
artistic buckets; Extruded Bubble's Camera bucket is advanced. The same disclosure maps retain only the chosen leaf
and the ancestors it requires. Legacy Technical-only opens acquire the Advanced ancestor; opening a normal leaf retires
both hidden disclosures. This remains Custom-only UI and does not change authored values or runtime configuration.

Each tier-aware 3D mode page embeds its mode's quality card (`Scene3DQualityCard`, `ui/tabs/scene3d_quality_card.py`),
the same card the 3D Quality tab draws for that mode: a segmented Quality row (its first entry "Same as All" is the
stored `Auto`) and one control per feature the mode admits, drawn by the feature's registry kind (a switch for VRS).
General and family cards stay on the 3D Quality tab. Both surfaces read/write the existing `scene3d` leaves and refresh
from Settings change edges. A feature choice never changes the tier (no Custom: a stored `Custom` tier reads as
`Auto`, a stored feature `Auto` as the feature's registry default), and quality edits never overwrite artistic
presets. These tier views do not introduce per-mode AA/Bloom overrides. Existing
transition AA/Bloom choices already pass through `resolve_scene_quality`; visualizer glow and Extruded Spectrum's Smooth
Edges retain their mode-owned consumers. New visualizer overrides require explicit renderer/resolver admission and must
not be inferred from the transition settings schema.

Oscilloscope's Trace Calm works in every display (Phase since 16 Dec); its Phase Delay row appears only in Phase, while
Graticule Colour appears for Grid/Crosshair. Signal-blocked loads apply the same conditions, and hidden values remain
authored and round-trip unchanged. Conditional signal bookkeeping and row-capturing predicates belong to the current
body generation: retirement drops them, and reconstruction binds the new widgets afresh. Section-lazy expansion reuses
only that generation's connections. Spline Curve's scalar controls are logical-owned, including ghost and foreground
styling, because its logical frame snapshot consumes them. Its four-layer spline editor remains Custom with independent
nodes, power, enabled/alpha/offset, opaque outlines and ranked stacking. The shared builder preserves paired FX toggles,
signed offsets, conditional rows and existing buckets. Loading either scalar controls or the Custom editor emits no save
or preset-change signal.

Extruded Spectrum's scalar controls and live orbit ranges are spec-owned. Its composite Rainbow surface selector,
mirrored/linear shape editor and shared smoothing controls remain Custom entries; Bar Appearance and technical controls
retain their existing tab/descriptor owners. A `source=True` control keeps the descriptor's existing source-profile
projection: shaping reaches BeatEngine, and ordinary ghost aliases reach their shared logical/presentation consumers.
Generic appliers create no unused private attributes for these authored source keys. Availability metadata keeps the
rejected cast-shadow controls disabled during build, preset load and reset while retaining their saved values. Orbit
turn/tilt remain excluded from the body/preset payload, and Rainbow Ghost remains independently editable.

Spectrum's scalar declarations retain its distinct consumer routes: source response enters BeatEngine, render mode maps
once to the logical solid-bar boolean, and Unique Colours maps once to the existing per-bar presentation field. Declared
input hooks reuse canonical alias migration; obsolete UI attribute/save paths are retired. Render-style buttons,
shape/lane authoring and smoothing stay Custom, with the shared Bar Appearance/Rainbow groups outside the body. The spec
preserves Spectrum's signal policy, slider-position conversion, conditional rows and the wider saved border-radius range
than its UI slider offers. Nested hydration restores the caller's prior signal-block state.

Sphere's response and frame-snapshotted styling declarations feed its existing configure-owned immutable logical bundle.
Mirror and bodyless orbit remain presentation-owned; Finish is persisted authoring-only metadata. Frequency Zones,
Finish and combined RGBA/alpha controls remain Custom hooks. `enabled_when` disables visible controls while preserving
latent values; it cannot override an unavailable capability. Recommended slider marks remain UI guidance. Trusted
runtime admission retains Sphere's explicit errors for malformed values and its direction normalization. Derived
control/consumer memberships are cached as immutable declaration data, so frame extraction adds no recurring membership
allocation.

Bubble's body settings use that same spec for model fields, admission, serialization, lazy controls and existing
logical/presentation consumers. Drift plus Swirl is a Custom projection of the single `bubble_drift_direction` key; it
creates no persisted Swirl toggle. The core gradient semantic resolver promotes old directions once at model/UI ingress,
and collection/serialization stamps the current version. The original gradient recipes retain their literal renderer
vectors and radial geometry; Custom consumes the shared two-node physical projection. Node gestures select Custom and
undo restores recipe plus nodes together; another recipe preserves those latent coordinates. `Bubble_Gradient.md` owns
the geometry, persistence and native pixel proof. Ghost enablement feeds both existing consumers once, while
opacity/decay remain presentation-owned and tail length remains logical-owned. Rainbow, Bar Appearance and Technical
keep their external owners; the existing Layout bucket has no body controls.

Bubble preserves its distinct domains: pulse sliders/storage span `0..2` but runtime caps at `1`; stream reactivity
spans `0..2` with runtime cap `1.25`; stream-speed cap authors `0.5..4` while storage/runtime admit `0.1..4`;
contraction authors `0..1` while storage/runtime admit `0..2`. UI hydration retains truncating slider conversion,
except Ghost Decay's existing rounding; integral population/probability ingress truncates. Friendly choice labels
persist canonical codes, and size labels retain their existing thousandths units. Other invalid/out-of-domain
imports are repaired by the canonical typed spec rather than retained in a second permissive Bubble model path.
This declaration migration does not change simulation, renderer equations, audio analysis or cadence. Full-output
native replay/GPU comparison is routed through `Docs/Reference/Harness_Index.md`; audible/physical timing remains
subject to the T layer of `Docs/Guides/Native_Parity_And_Timing_Proof.md`.

### Spectrum display filtering

Spectrum's logical runtime owns per-bar state for the shared reversal-band/speed-adaptive display filter.
`spectrum_visual_smoothing` controls its amount and `spectrum_extra_calm` reuses the shared wobble-dependent band
mechanism. Both belong to Spectrum's canonical settings spec; neither changes capture, DSP, source shaping, renderer
amplitude or the authored logical cadence. Disabled/zero smoothing passes targets exactly into the existing solid-bar
hysteresis and retains no active filter state. Zero is a valid initialized bar value. Activation, source, count,
clock and readiness boundaries prevent stale filter state crossing into the next active stream.

The drawn card's oriented device-pixel motion span is separate from authored viewport height. The scene resolves
it at the existing presentation-geometry edge, and the versioned worker view carries it before cadence starts or a
hidden target activation commits. Display replacement and failed transactions replace or restore that fact. Studio
uses its actual presentation/DPR at geometry edges; explicitly offline extraction uses a declared canonical card.
Geometry changes the spatial band, not a fullscreen time-constant multiplier. Authored height still owns boost and
solid-bar hysteresis. Extruded Spectrum and Neon Lake retain their existing one-pole law.

A wider adaptive band does not imply monotonic reduction in every final motion metric: the retained tiny-reversal
control exposes a shared-law latch cycle. `Docs/Diagnostics/Spectrum_Filter_Reproduction.md` owns the measured
response/quality evidence and limits; `Current_Plan.md` owns any further mechanism review and visible acceptance.

### Spectrum-family ghost and rainbow ownership

Spectrum and Extruded Spectrum expose separate **Rainbow Ghost** controls in their existing Ghost settings. Each setting
persists under its own mode (`spectrum_rainbow_ghost`, `extruded_spectrum_rainbow_ghost`) and colours **only existing
falling-peak geometry**, not the bars, faces, edges or reflection. A ghost uses its own enabled/opacity/decay ownership
and remains visible when the authored bar border is black or transparent. Spectrum's segmented and solid paths use the
same spectral ghost rule; a ghost must never be recoloured a second time by Rainbow Borders. Extruded uses its existing
Scene3D ghost-column pass and hue, not a second texture, draw loop, clock or BeatEngine. Both advance colours on their
existing Spectrum logical animation time; dormant/disabled modes create no extra work. User-authored presets are
editable and are not golden-value test fixtures. Real GL tests must verify visible peak-only pixels with dark borders
and bar-fill independence.

### Spectrum optional decoration

Spectrum (2D) carries optional, default-off decoration, declared in its spec and read only by Spectrum's own capture and
Quick shader (`widgets/spotify_visualizer/spectrum_decor.py`, `widgets/spotify_visualizer/shaders/spectrum.frag`):
**Ghost Colour** (Bar Colour / Custom / Bar Fill; Rainbow Ghost, when on, still colours the ghosts), **Ghost Gradient**
(toward a tip colour at the peak), the **Finish** bucket (Gloss, Fill Gradient toward a tip colour at the top of the
field (it spans the whole field, not the bar, so a tip colour must be set past the colour wanted at a normal bar
height), Peak Caps resting on the existing decaying peaks) and the **Pattern** bucket (a second-colour pattern over the
bar fill: Horizontal Bands, Scanlines, Dots, Diagonal Stripes, Grid, Chevrons; Pattern Anchor Per Bar or Shared; Colour,
Scale, Strength). The Pattern choice also offers **flag sheets** (USA, Japan, UK, Jamaica, Brazil, added 7 Nov 2026). A
flag sheet works differently from the geometric patterns:
- It lays one flag over the whole bar field in the flag's own colours, so the bars reveal it as they rise.
- The hoist stays put while gentle folds travel toward the fly. Spectrum's animation clock drives the folds, uploaded
  only while a flag is shown.
- Only Strength applies: Anchor, Colour and Scale hide.
- Edges are box-filtered, the stars are five-point, and Brazil's band follows the official arc.

Rules:

- Every option at its default draws byte-identically to the decoration-free renderer; the shader takes no decoration
  branch at rest and the renderer uploads the decoration uniforms only when they change.
- Patterns change fill pixels only, are box-filtered (a pattern finer than a pixel settles to its mean coverage) and
  are anchored to the bar baseline and each bar's own width (Diagonal Stripes to the field; Pattern Anchor Shared
  frames every pattern by the whole field: one sheet through bars and gaps), so moving bars reveal
  more or less of a fixed pattern and never shimmer.
- Peak caps reuse Spectrum's existing peak decay (Ghost Decay Speed); they add no logical state.
- Fill Gradient and Ghost Gradient blend by hue along the shorter arc, with saturation and value ramping. Green to red
  passes through yellow, not olive; a grey, white or black end takes the other end's hue. Rim glow reaches at most
  30% of a bar's width in from each side, so on 37 narrow bars it stays a rim instead of recolouring the bar
  (`tests/test_spectrum_decor.py`, each with a negative control against the old rule).
- **Rim Placement** (`spectrum_glow_placement`: Left, Right, Both; default Both) chooses the sides of each bar that
  carry the rim; the top edge always does. The presentation owner turns it into one envelope per side
  (`spectrum_decor`), so a side fades in or out when the placement changes. **Rim Sharpness**
  (`spectrum_glow_sharpness`, 0 to 1, default 0) reshapes the rim from the long-standing soft ramp (0) to a solid band
  with one feather at 80% of its reach (1). Both are Settings-only shader members: the native core packs them by name
  (`spectrum_settings_values`), the record does not carry them. Their defaults draw the rim exactly as before
  (`tests/test_spectrum_rim_glow.py`). The bar's side border is one band test on both edges (R-213): it used to be two
  units on the left and one on the right, which hid the left rim's brightest columns.
- Ghost Colour **Bar Fill** makes a ghost a soft, blurred, translucent trail of its own bar: inside the bar's border it
  shows the bar's own surface (Fill Gradient at that height, Rainbow Fill, a pattern or flag sheet, gloss) averaged over
  a box that grows from 0.08 to 0.2 of the field's height as the ghost rises (half as wide; 2 x 4 taps, each
  box-filtered over its share), so stripes, stars and pattern edges dissolve into the bar's colours; on the bar's side
  border (each segment's ring in Segments) the border colour at the border's own opacity. Its body is more transparent
  than a plain ghost (0.85 at the bar) and a light surface is made more transparent still, toward the brightness of a
  hue ghost like Preset 1's (operator, 8 Nov 2026: Bar Fill ghosts were "too solid and not blurred"). It reads as a soft
  glow, not a dim column of the bar's colours (1B.10, 14 Nov 2026, `spectrum_fill_ghost_shape`): its opacity falls as (1
  - t)^2 from the bar top to the peak instead of the usual 1 -> 0.15 ramp, so it is gone well before its peak, and its
  sides are feathered in (to a quarter at the very edge), over a tenth of the bar's width at the bar and the whole
  half-width from 60% of the way up. It never takes the bar's top stroke, so nothing lines a ghost's top. In solid bars
  it begins at the bar's fill top: the bar's top stroke is drawn over the ghost's start (a transparent top border shows
  the ghost, never a dark 1 px seam), it fills the bar's rounded top corners and its own bottom stays square, so two
  roundings never pinch the junction into a dark row; each ramps in as the peak lifts off the bar. An opaque border
  keeps its top stroke (an authored outline). Bar Colour, Custom and Rainbow ghosts are unchanged. A ghost's opacity
  falls toward its top; only Peak Caps draw over it (`tests/test_spectrum_decor.py`, with negative controls).
- Curated ghosts (operator, 8 Nov 2026, twice: caps alone "only draw the line, not the ghost effect"; then flat ghosts
  under caps had "a solid top edge line" and "no blend"). Every curated preset ghosts the way Preset 1 does: a trail
  continuing the bar's own colours, fading out, with no cap line. Preset 1 does it with Rainbow Ghost over its rainbow
  borders; the presets authored in 1B.10 (11 Nov 2026) use a Bar Colour, a Custom colour with a Ghost Gradient, or Bar
  Fill, as the author chose. Peak Caps are off on every curated preset. Opacities sit near Preset 1's (about 0.6). This
  supersedes both the 7 Nov caps-only rule and the first 8 Nov flat light colours. Authoring notes from 1B.10: the
  operator rejected fat bars, glossy "object" surfaces (chrome, capsules, ice rods), a grid on blocks, dark fills under
  a coloured veil and ghosts that sit on the bar as a second block; the kept looks are fine, luminous bars with a clean
  vertical gradient. A rounded bar (Border Radius above about 2) wants a Bar Fill ghost (the others float above it as a
  lens); a Bar Fill ghost of a dark, grey or near-white fill reads as soot; a pattern narrower than the bar pitch turns
  into bricks against the bar gaps; a Custom or Bar Colour ghost is as wide as the whole bar, so over a bar with a
  transparent border it is wider than the lit fill.
- **Bar Gap** (`spectrum_bar_gap`, 0 to 4 px at scale 1, default 2: the former fixed gap; Render bucket). The bars
  always fill the same span, so a narrower gap widens them. It is presentation-owned and travels in the frame's
  common style beside Border Radius to `compute_quick_spectrum_layout` (`tests/test_spectrum_bar_gap.py`). At 0
  the bars touch, but a bar's 1 px border zone is still drawn in the border colour (transparent at Border Opacity
  0), so a gradient fill does not yet join into one unbroken field.
- Toggling fades (`SpectrumDecorFade`, `FADE_SECONDS`): one envelope per option on the presentation owner, advanced
  only on the capture timestamp (no timer, thread or second clock); a pattern switched to another dips through zero.
  A fresh owner starts settled, so exact Studio replays and new activations show the settings directly.
- The Spectrum Studio edits them instantly (Spectrum-owned) in its Pattern & Finish workspace and Colour & Ghosts.
- Evidence: `tools/waveform_studio_capture.py --mode spectrum` (stills through the native core); pixel identity
  through the stored digests (`native_record_identity.py --mode spectrum --store compare`).

## 1A. Registered modes vs enabled modes

Per-mode admission/dormancy is implemented. `core/settings/visualizer_mode_registry.py` owns all registered descriptors
and lazy wiring; persisted `mode_activation` owns user mode admission; the top-level Visualizers Settings tab builds
mode bodies lazily and keeps disabled/unselected bodies dormant. The ownership distinction is:

```text
all registered canonical modes
    -> schema/default/migration/persisted settings authority

currently enabled modes
    -> Settings mode pills, selection/cycling, frame-runtime construction, renderer import/construction
```

Disabled modes retain their configuration without contributing meaningful runtime work. If the Visualizer family is
enabled, at least one mode remains enabled, but any registered mode may be the sole enabled mode when explicitly
admitted. Canonical per-mode activation defaults decide initial admission; experimental modes should remain dormant by
default unless product acceptance explicitly promotes them. Admission must remain behaviorally transparent to cadence,
source freshness, presets, renderer transfer, scale/extent and the stored Bubble references.

### 1B. Experimental mode policy after the shared Scene3D foundation

Sphere is the legacy migration case, **not** the template for building another private renderer stack. A new
experimental mode created after shared Scene3D exists joins the canonical registry, logical snapshot/cadence contract,
shared Scene3D/compute/resource/material/quality substrate, lifecycle and dormancy owners immediately. "Experimental"
means default-off/not-yet-product-accepted and permits private reaction semantics and mode-owned settings; it does not
mean private scheduling/presentation authority or a disposable GPU engine. Promotion to stable should normally change
admission/status/defaults and close acceptance gates, not require reimplementing the mode on a second substrate.

### Preset navigation glyphs

The default Visualizer is Extruded Bubble, Preset 1 (stored index 0); existing saved selections remain authoritative. On
hover, Previous Preset (left arrow) and Next Preset (right arrow) appear at the bottom right, immediately left of Reset
Camera or Rotate where available. Normal and Edit chrome use their existing glyph sizes, styling and fades. Both arrows
reuse middle-click's same-mode preset-change owner, including wraparound and Custom snapshot preservation; middle-click
still steps forward. Glyph tooltips use the existing themed, noninteractive reveal after at least one second of dwell,
resetting on leave or a different glyph. Edit parent actions also expose matching tooltips.

Normal Visualizer hover chrome also exposes lateral Previous/Next Display arrows when CUSTOM's existing live,
identity-based adjacent-display selector admits that direction. DisplayManager projects eligibility at display/owner
admission, context-menu refresh, transfer and Save/Cancel edges; SceneController retains it across lazy root creation.
There is no pointer-time topology scan or new polling. The hover click revalidates its current unit and direction before
entering the existing global Edit transaction, then invokes the same session-model transfer as the Edit arrow. Save,
Cancel, Undo, target fitting and scene/retirement ownership remain with CUSTOM. A failed newly opened transfer cancels
that new Edit session; a pre-existing Edit session remains the operator's. Ineligible arrows allocate no delegates,
lost eligibility retires their tooltip, and fading chrome cannot accept late clicks. Hide Controls stays Edit-only.

### Direct 3D interaction geometry

For unframed 3D modes, Alt+right starts a native press-scoped origin in the current display's direct CUSTOM transaction.
An Alt+wheel resize may keep that transaction open; a later Alt+right press must rebase the move origin to the
**current** rectangle before applying the new pointer delta, otherwise stale unscaled positions teleport the stage.
Freeform 3D whole-stage wheel scaling preserves the stage **centre** (subject to display-edge clamp), while
planar/ordinary widgets retain their own established anchor rule. These whole-stage paths may not create a timer or
borrow geometry from a sibling layout profile. Framed 3D modes route admitted Alt pan/scale inputs to the shared
internal camera instead, with no CUSTOM geometry transaction; see [Neon Lake](Neon_Lake_Basin.md) and [Extruded
Bubble](Extruded_Bubble/Target.md).

Every orbiting 3D mode (framed, and freeform Sphere and Extruded Spectrum since 7 Nov: operator, "both it and
sphere are supposed to") also admits ordinary held-left orbit after Qt's drag threshold in interaction/Ctrl mode;
a freeform stage's rectangle owns the press as a framed card does (`tests/test_visualizer_freeform_held_left_orbit.py`).
The actual retained card/stacking determines admission. Glyphs, visualizer descendants and higher controls
retain first refusal; lower passive handlers cannot veto the visible card. Windows confinement uses the real
client pixel rectangle, preserves foreign owners and retains failed cleanup at the existing runtime deletion
gate. Release/reset/menu/Edit/mode/focus/topology/close cancel through one unwind. Cursor hiding/reveal reuses
the existing fade timer/cache; held motion adds no polling, timer or cursor allocation. Stock native-arrow
states explicitly decline because no alpha raster is available; existing menus already exclude orbit.
An existing exclusive/mouse grab must retain its complete press/release sequence even below the card: any
exclusive grab (including a lower retained MouseArea) declines orbit promotion, and only passive grabs use the
lower-passive-handler stacking exception, which does not authorize stealing that sequence. Closed 23 Oct 2026
(commit 35acf71e); the falsifier is `test_lower_retained_mouse_area_exclusive_grab_keeps_its_press_and_release`
in `tests/test_visualizer_plain_orbit.py`. Physical orbit remains operator acceptance (synthetic Qt presses are not).

Framed 3D modes reuse `VisualizerPresentation.qml` for a noninteractive keyboard/mouse hint at the top right. A pointer
entry gently reveals the supplied artwork with the hover chrome; fade-out begins after five seconds even if the pointer
stays inside. Internal movement, menu dismissal and Ctrl changes do not restart the visit; leaving/re-entering admits
another visit. The retained animation is suppressed during Edit/direct layout gestures, menus, hidden/borderless
presentations and modes without framed scene transforms. Disabling hints or retiring/hiding the presentation also
retires its passive observer and clears the visit. It adds no input hitbox, polling, Python timer or settings read on
pointer motion. Widgets → General → Appearance owns **Show Glyphs** (`input.always_show_glyphs`, unchanged storage key)
and the independent **Show 3D Control Hints** (`input.show_3d_control_hints`, default on). Both use the normal deferred
Widgets save/close-flush and reset path. Hint artwork is immutable RCC content sourced from
`ui/assets/widgets/visualizer/`.

## 2. Capability model

Capability is mode-owned and registry/test-discovered, not inferred from catalog position or a fixed number of modes.
Shared rules are:

- every admitted mode participates in the retained Visualizer reveal/fade and lifecycle owner;
- live audio reactivity requires a fresh current source; playback/presence semantics remain mode-specific;
- idle self-animation and presentation-owned idle scenes are explicit mode behavior, never a generic clock entitlement;
- shell/clip/viewport/orbit/overflow/rotation/prepared-reveal behavior comes from descriptor capability or the mode's
  immutable presentation parameters;
- new modes extend registry-derived capability tests instead of requiring prose count updates.

Paused Spectrum remains intentionally mixed: presentation may remain ready while reactive source readiness is false.
That exception does not create a second source/cadence authority.

## 3. Logical cadence

Primary owner:

`VisualizerLogicalRuntime`

Supporting logical/source modules remain Python.

Durable accepted flow:

```text
source / engine
    -> sole VisualizerLogicalRuntime
    -> mode-owned logical frame runtime / capture (spectrum/oscilloscope/bubble/devcurve/sphere)
    -> immutable latest logical publication
    -> GUI/Quick synchronization owner
        -> current resolved presentation state
        -> complete VisualizerRenderSnapshot
        -> existing VisualizerSnapshotBridge
    -> Quick take-for-render (not a paint ack)
    -> native route: the mode's record for the core
    -> the native core draws into its own target and composites it, clipped to the card
    -> retained Quick shell/chrome
    -> admitted display's standalone QQuickWindow
```

Bridge binding alone does not prove delivery: a complete current snapshot must actually be composed, published and
admitted by the retained visualizer item.

Old GUI `present_tick`/compositor presentation is retired production architecture. Any surviving reference belongs to
historical evidence or caller-dead residue and must not be restored merely to satisfy an old harness.

## 4. Presentation ownership

Destination:

- visualizer pixels live inside the display's sole `QQuickWindow`;
- no separately presented visualizer surface;
- no `QQuickWidget`;
- no independent swap/vsync owner;
- no self-driven visualizer repaint loop.

The historical `SpotifyBarsGLOverlay` presenter is retired. A surviving import/reference is cleanup residue unless exact
caller proof identifies a neutral non-presentation contract.

## 5. Logical / presentation split

Logical worker owns plain-data evolution.

Presentation side owns:

- current immutable scene state;
- presentation policy;
- presentation geometry;
- optional shell/chrome;
- content clipping;
- fade/reveal;
- GPU resource use;
- physical presentation.

The worker does not mutate Quick items or GPU resources.

**Musical onsets (event-driven modes).** The transient bus publishes each onset as an immutable `MusicalOnset`
(`widgets/spotify_visualizer/transient_bus.py`): a process-wide serial (it never restarts, not even with a replaced
bus), the analysis timestamp, the kind, the clipped strength (0..1), the unclipped magnitude (0..3: how far above its
adaptive threshold, relative to it, so a big hit still differs from a medium one), the absolute post-noise-floor,
pre-AGC loudness it happened at (the bus's own input is loudness-normalised, so a near-silent passage triggers as
readily as a loud one) and its presence (that loudness against a 6 s running level). The last 16 are one tuple the audio
lane replaces per onset; `BeatEngine.get_onset_events(after_serial)` returns the ones a consumer has not taken. Sampling
the bus's per-frame onset flag instead depended on the analysis and logical cadences lining up. Bars:
`tests/test_qtquick_shockwave_grid.py`. The shared primitive for Neon Lake (`shockwave_grid`), Reactive Particle Field
and lightning. `BeatEngine.get_musical_level()` reads the latest frame's (loudness, presence), the same measurement an
onset there carries, for modes whose events come from elsewhere (Voxel Sphere); near-silence does not drain the running
level. What an onset *earns* follows one shared rule beside them (`musical_weight`, `musical_emphasis` on the fixed
loudness scale; nothing learned from the track). Real scales (loudness 3-17 in music, presence about 1):
`Docs/Guides/Visualizer_Reactivity_Authoring.md` 2A. Bars: `tests/test_transient_bus.py`.

**Shared 3D view and lines.** Every 3D Visualizer orbits and projects through `SCENE3D_ORBIT_GLSL` /
`scene3d_orbit_project` (`rendering/gl_programs/scene3d.py`): turn about the vertical axis, tilt toward the camera
about a `pivot` that then sits at an `anchor` in front of a pinhole camera; a mode supplies only those constants and
its own fit (Extruded Spectrum pivots at mid-bar; Neon Lake pivots about the basin centre). Lines use the shared
screen-pixel coverage helpers; Neon adds curved surface wire coordinates through its dedicated reference. A new 3D
mode reuses the shared projection instead of copying it. See [Neon Lake](Neon_Lake_Basin.md).

**Prepared reveal.** A mode whose descriptor sets `prepared_reveal` (today Oscilloscope and every 3D mode) offers
`prepare_step(frame)`: on a hidden frame (content fade 0) the render host lets it compile or allocate one unit of what
its first visible frame of that activation would create (a program, a mesh, the stream ring, the target, the glow chain,
the backdrop copy), at least `PREPARE_SPACING_S` (30 ms) apart, and records the (mode, activation) as prepared; a
visible draw records it too. The owner keeps a mode or preset reveal in `waiting_target` (fade 0) until the render
thread reports the activation prepared, and reveals anyway once `_PREPARED_REVEAL_DEADLINE_S` (1.5 s) passes with no
preparation unit completed (counted from the commit or the last completed unit, `renderer_preparation_progress`), so a
window that renders nothing cannot strand the activation and a long unit does not reveal the target into the rest of its
compiles. Nothing is preloaded: only the incoming activation prepares, and only what its parameters need. Measured at a
1600x900 card (RTX 4090), first visible frame: Extruded 6-8 ms -> 3-4 ms, Neon Lake with glow 22 ms -> 4 ms; the steps
themselves cost 0.5-11 ms each on hidden frames with the driver's shader cache warm. The first hidden frame of a session
also imports the renderer's modules (~20 ms once, shared with the 3D transitions once those have run). Bars:
`tests/test_visualizer_prepared_reveal.py`.

**A cold driver shader cache (R-180).** NVIDIA keeps its GL program cache per executable path, so every new frozen
build (a new onefile extraction folder) and every edited shader starts cold. Cold, one unit is the driver's whole
link of that program, on the render thread, and Qt's threaded loop holds the GUI thread in its next sync for all of it
(every display freezes; the clock ticker reports the gap). Measured 8 Nov (RTX 4090, driver 617.42, a nonce comment
forcing the miss): Neon Lake's basin program links in 5.1-6.4 s (warm 39 ms), its sky 0.35-0.42 s and skyline 0.09-
0.14 s; Extruded Bubble's programs 0.35-0.54 s each, Waveform Ribbon's two ribbon primitives ~1.0 s each. The 6 s
activation deadline therefore extends while the committed target's render progress advances
(`_SLOW_TARGET_DEADLINE_EXTENSIONS`, 4): a slow-but-alive target stays hidden and then fades in; only a target with no
render progress in a whole window is reconstructed. The freeze itself is now paid once per machine and driver, not
per build: every program link goes through the app-owned program binary cache (`Docs/Reference/Scene3D_Resources.md`
"Program links and the program binary cache"), and a later process loads the same basin in ~33 ms.

Audio analysis uses one persistent serial `visualizer.audio_analysis` compute lane with one in-flight packet plus
newest-pending source replacement. Detached DSP state is retained across ordinary frames and rebuilt/fenced only at real
config/activation/reset epochs; no generic per-frame Future/task fallback is part of the current architecture.

System loopback capture has one separate native owner: the shared BeatEngine lazily creates its
`visualizer.audio_capture` affinity lane on ThreadManager's dedicated `audio_capture` worker.  Device/backend creation,
open, restart and release remain serial on that worker. The GUI changes one newest desired state and admits at most one
drain; a blocked open cannot grow a lifecycle queue. Pending open is `STARTING`, and callback grace begins at native
success. Restart reports admission; failure is logged by the owner. Stop immediately fences generation, activation and
buffer identity at final callback publication. Failed close retains native ownership in the backend and the affinity
lane's `resource_held` observation; a joined worker alone does not close the lifecycle barrier. The Windows selector is
the canonical PyAudioWPatch WASAPI path; it is not an environment-variable switch to another backend.
Capture opens the authored block once: positive values are exact and Auto uses the native driver's unspecified value
`0`. Rejected opens are loud failures, not admission to a sequence of alternative block sizes. The shared BeatEngine
registry retains the actual owner graph while capture is opening, draining or holding failed-release resources.

Exactly one source of sound is heard at a time (`SoundSource` in `utils/audio_capture.py`; `set_sound_source` of the
engine and its audio worker): the system's sound in every product, a recording in the gates, and in a run from source
with `--smp` the music player's own sound. A change while capture runs is one step on that same lane: the old source is
fenced at once and closed before the new one opens. With the new one's first block the noise floor, the envelopes and
the onsets begin anew, once; activation, preset and fade stay, and the bars go over from where they stand. A source also
says whether it delivers by itself. Only one that does is taken for dead when nothing comes, and opened again.
[Figures](../Future_Work/ShittyMusicPlayer/06_Audio_Core_Design.md#what-the-visualizers-hear).

Configuration follows the consuming owner. Values used by authored logical evolution or mode-owned frame runtimes are
presentation-neutral resolved configuration; renderer-only style/chrome is presentation-owned. Legacy widget attribute
location and Settings subsection are not ownership rules.

The resolved technical cache is deliberately not monolithic: DSP/capture controls apply through the controller-owned
shared BeatEngine/audio-worker boundary, while technical-origin transient controls that authored logical evolution reads
live on controller-owned logical state. Bar-count reconfiguration keeps controller, engine generation and logical
display-bar mirror/freshness state coherent. Legacy overlay-only mirrors have no current role without an exact retained
consumer.

### Audio Analysis controls per mode (measured 6 Nov 2026)

One DSP stage serves every mode (`bar_computation.fft_to_bars`): the FFT is binned into **Bar Count** log-spaced bands;
three zone means (split at the notch fractions) give the raw bass / mid / treble lanes; the noise floor
(**Sensitivity**, **Use Recommended Sensitivity**, **Dynamic Noise Floor**, **Noise Floor Baseline**) turns them into
the post-floor energies that feed the transient bus (onsets, musical level and intensity) and the pre-AGC control and
live lanes; **Input Gain** scales the PCM before the FFT and **Audio Block Size** sets the FFT length. Only a mode with
authored Spectrum shaping continues into the shaped bars, where **AGC Strength**, **Output Lift**, **Kick Lane Gain /
Mix** and **Transient Clamp** act; **Transient Pulse** and the Bubble mixes are read by Bubble's own tick. So Bar Count
is the number of drawn bars only for Spectrum and Extruded Spectrum; elsewhere it is analysis resolution and moves the
zone means (and with them every lane downstream) by a few percent to a quarter.

`tools/visualizer_replay/analysis_controls_audit.py` measures this: ordinary replay serves *recorded* post-DSP lanes, so
a technical control could never move them. The audit recomputes every lane from the clip's native PCM through the
production DSP and the production getters (`feature_replay.ProductionLaneEngine`, which the Studios' Spline Curve,
Oscilloscope, Neon Lake, Bubble, Extruded Bubble and Sphere clip workers also replay on since 6 Nov), moves each owned
control from the mode's frozen baseline, and diffs the mode's published frame field by field (shipped Studio clips, two
clips, deterministic; a repeat of the baseline differs by exactly 0). Scale caveat: it takes one analysis block per 11
ms tick, where live analyses every capture callback, so absolute levels approximate the live engine's while structural
facts (a control that reaches nothing) are exact.

| Mode | What its frame reads from the engine | Audio Analysis controls that move it | Inert (read by nothing the frame publishes) |
| --- | --- | --- | --- |
| Spectrum, Extruded Spectrum | shaped, smoothed bars (Bar Count of them) and their peaks | all offered; Kick Lane Gain / Mix and Transient Clamp only slightly | Transient Pulse (hidden) |
| Neon Lake | the same bars, onset waves from the bus, the analysis spectrum for Terrain Reaction; Growth / Indents read only the passage intensity and the onsets' loudness on the fixed scale, Spire Glow those onsets alone, Vertex Trace those onsets and the intensity (which hits stand out), its pace and the sky's drift the analysis spectrum's voice band (300 to 3400 Hz) on a fixed scale (`Neon_Lake_Basin.md`, 1B.6) | all offered, Kick Lane Gain included (it moves the frame; offered since the 7 Nov spec fold, the old mode filter had hidden it) | Transient Pulse (hidden) |
| Oscilloscope | raw capture history for the trace; onsets, musical level / intensity and the analysis spectrum for Flare, Drive, Tone | all offered (Bar Count, Block Size and Gain also move Tone) | none offered |
| Bubble | the Bubble feed, transient lanes, the event scheduler | Bar Count, Block Size, Sensitivity, Floors, Gain, Transient Pulse / Clamp / Mixes (Vocal Mix only through Rotation Amount) | **AGC Strength, Output Lift, Kick Lane Gain** (hidden) |
| Extruded Bubble | onsets from the bus; fixed-scale body bands | all offered; Sensitivity and the floors reach it only through onset detection (the body bands sit ahead of them) | none offered |
| Voxel Sphere | the analysis spectrum (Analysis Bands), live pre-AGC lanes, onsets | all offered | none offered |
| Spline Curve (`devcurve`) | the pre-AGC control lanes, transient lanes, musical level and intensity | Bar Count, Block Size, Sensitivity, Floors, Gain, Transient Clamp | **AGC Strength, Output Lift, Kick Lane Gain, Transient Pulse** (hidden) |
| Waveform | fixed-scale raw body bands, raw-scale bus onsets, level and intensity | all it owns: Bar Count (Analysis Bands), Block Size, Input Gain | none owned: its Use Recommended Sensitivity, Sensitivity, Dynamic Noise Floor and Noise Floor Baseline were hidden here, then **retired 8 Nov 2026** |

A control a mode provably never reads is hidden with the descriptor's `technical_hidden_suffixes`
(`core/settings/visualizer_mode_registry.py`), the one offered/hidden mechanism (the former Kick Lane Gain / Transient
Pulse mode filters folded into it): visibility only. The key stays owned, stored, serialized and preset-authorable; the
Settings value cache and the Studio's Audio Analysis group (both read the mode spec's
`ModeSettings.technical_controls()`, `core/settings/visualizer_mode_settings.py`) do not offer it; a mode that starts
reading it drops it from the tuple. `tests/test_audio_analysis_controls.py` derives both directions from the registry:
every hidden control leaves the published frame bit-identical, every offered one moves it, and hidden values round-trip
through the model and the real tab. A mode that declares its own subset (`technical_setting_suffixes`) owns only what it
consumes, so an inert control there is retired rather than hidden: Waveform's four sensitivity and floor settings left
its subset on 8 Nov 2026 (operator asked "what is Waveform's sensitivity"; it is **Input Gain**, the pre-FFT gain every
lane it reads scales with) and joined the forward-retired keys (`core/settings/visualizer_retired_modes.py`). While
Waveform runs, the shared worker's sensitivity and floor resolve to Spectrum's canonical defaults (the model's
unowned-key rule), which shape only lanes it never reads; `tests/test_waveform_analysis_ownership.py` proves that on
re-analysed PCM, with the post-floor lanes moving in the same replay as the negative control. Bar Count is not hidden
anywhere (it moves every mode's frame). It is the drawn bar count only on a mode whose descriptor `draws_bars`
(Spectrum, Extruded Spectrum; the same fact shows the page's Bar Appearance family there); everywhere else the spec's
`audio_analysis_entries` labels it **Analysis Bands** with a tooltip saying it is the analysis resolution, and Settings
and the Studio read that one definition (decided 6 Nov with the Studio migration).

## 6. Latest-state semantics

One slot/latest wins.

No FIFO, catch-up, or paint acknowledgement.

Every authored event integrates before later state may supersede it.

## 7. Presentation policy

Do not assume every possible visualizer must draw a card.

Minimum policy vocabulary:

```text
shell:
    CARD
    FRAMELESS

clip:
    CARD_INTERIOR
    VIEWPORT_RECT
```

Descriptors that use the shared card path select `CARD + CARD_INTERIOR`; free-standing modes may select
`FRAMELESS + VIEWPORT_RECT`. New modes must declare policy explicitly. The registry, not this prose, owns which modes
currently use each policy.

That removes card background/frame/shadow while preserving the same QQuickWindow, presentation root,
fade/lifecycle and assigned viewport.

## 8. Presentation geometry

One authoritative display-local geometry snapshot feeds:

- outer shell/card rect where present;
- inner content rect;
- custom render item;
- viewport/scissor/scene clip;
- DPR;
- mask/border;
- CUSTOM geometry;
- uniform visual scale;
- content viewport extent/aspect.

Do not create separate QWidget and Quick pixel geometry authorities.

Do not represent freeform aspect changes by stretching final rendered pixels.

## 9. Clip

For current carded modes, custom GL remains clipped to the rounded **inner card path** so it sits
visually above the fill and below the frame/border.

Historical R-21 proves that shrinking the content geometry to hide bleed is not acceptable.

The clip is the **native core's composite**: the mode is drawn into a target of the core's own, and the one scene-graph
texture node that shows it tests each texel's centre against the card's clip path (`resolve_card_clip_path`;
[Visualizer Presentation](../Guardrails/Visualizer_Presentation.md#7-clip-contract) owns the contract). The `QSGClipNode
-> QSGRenderNode` handoff was attempted under PySide 6.9.1
and **failed** that runtime's bar (rounded cases exposed stencil metadata whose framebuffer contents did not
match; rectangular cases could expose an invalid sentinel scissor). Any proposal to replace the current clip owner
must first repeat that proof on the current runtime; version advancement by itself does not reopen the failed handoff.
That failed handoff is
**not a selectable implementation** and must not be reopened or kept as a fallback unless new
contradictory evidence later justifies it.

Quick clip geometry must derive from Quick chrome; do not copy centred-QPainter border formulas.

Frameless modes normally use a rectangular viewport clip.

## 10. Card / frameless shell

### Carded policy

Preserve visual fidelity:

- background;
- border/radius;
- card shadow;
- opacity;
- customization;
- alignment;
- fade.

Stable shell pixels must not be expensively rebuilt every visualizer frame.

### Frameless policy

Architecture permits a mode to omit:

- background;
- border/frame;
- card shadow.

FRAMELESS + VIEWPORT_RECT remains inside the same retained Quick scene/lifecycle; it omits card chrome rather than
creating another surface. A mode may additionally declare overflow capability, in which case its renderer can extend
beyond the local viewport without inventing a card or second presentation owner.

Frameless does not mean display-global or separate-window rendering.

Frameless omits only the mode's own frame. The Expanded Visualizer's overlay cards (Now Playing, the preset name) still
draw the widget cards' chrome: a frameless record carries it, authored and scale-free, as `overlay_chrome`
(`resolve_visualizer_presentation`; resize and every display style keep it). Side defect, 19 Dec 2026.

## 11. Canonical aspect, scale and viewport extent

Quick deliberately retires the pre-Quick per-mode preferred-height/growth customization:

```text
spectrum_growth
osc_growth
bubble_growth
devcurve_growth
```

Those values altered card height independently of common width and were already ignored once CUSTOM
geometry owned the old visualizer. They are not authored mode behavior and are not current
settings.

Modes using the shared card policy share one canonical baseline viewport aspect ratio. A mode switch or
preset load does not change viewport/card shape.

That canonical baseline aspect is **1.5**. It is the sensible DEFAULT shape for ordinary non-CUSTOM
layout, not a universal invariant. Distinguish three concepts:

- **default/baseline aspect (1.5)** — the default shape for the shared card policy;
- **resolved runtime size** — for normal non-CUSTOM layout the layout owner resolves an appropriate
  width from widget/media/free-space rules and derives height from the 1.5 baseline aspect (screen-fit
  clamps uniformly); mode presets tune authored visual behaviour, never viewport/card dimensions;
- **explicit viewport extent** — the logical/render world, which required CUSTOM edge operations intentionally push off
  1.5 (all modes reflow, never anisotropic final-pixel stretch).

The literal `420x280` (`CANONICAL_VISUALIZER_BASELINE_VIEWPORT_SIZE`) arose from layout history and is
**not** a required/sacred visible or runtime size. It is retained only as an internal reference
coordinate extent corresponding to the 1.5 aspect, useful for normalization and authored stroke/radius
scaling (e.g. Spline Curve's baseline content extent). Do not freeze runtime visualizers to 420x280, and do
not delete the 1.5 default aspect in favour of arbitrary mode-specific card shapes; the retired
`*_growth` values are not an alternate aspect/height authority.

Visualizer geometry then distinguishes:

```text
uniform scale
```

from:

```text
viewport width / viewport height
```

Whole-size operations preserve the baseline aspect:

```text
scroll-wheel resize -> uniform scale
corner-handle resize -> uniform scale
```

Required retained CUSTOM edge operations change viewport playroom at the same scale:

```text
left/right edge -> viewport width only
top/bottom edge -> viewport height only
```

Expected adaptation at constant scale:

- Spectrum reflows/redistributes bars across available width/height;
- Bubble's world grows in canonical-card units (R-170): stream, drift, swirl, trails, collision/spawn policy and
  lifecycle distances (entry depth/margin, cluster spread, exit/drain and contraction grace, overlap retry, pre-entry
  prediction) are canonical literals on every shape, so each card moves and sizes like the canonical card at equal
  uniform scale; only the population follows area (with an isotropic `world_scale` zoom past the 110-hero render
  capacity); canonical output and random draw order are exact;
- Oscilloscope/Spline Curve adapt domain while keeping stroke scale;
- Sphere uses aspect-correct projection and stays round.

Every registered mode is viewport-resize-capable through its declared presentation policy; carded and frameless policies
adapt their authored domain through their own geometry contract. The core Bubble capability/reflow path is landed. Do
not reintroduce a Bubble false gate to conceal an implementation defect. Committed viewport truth remains separate from
temporary CUSTOM working geometry; any newly reproduced spatial defect must preserve authored Bubble response and the
stored Bubble references (what binds) rather than reviving phase-specific gates.

## 12. Bubble timing and viewport

Bubble's reactivity and timing proof is `Docs/Guides/Fast_Reactivity_Baselines.md` (layers L, P, T, C) and
`Docs/Guides/Native_Parity_And_Timing_Proof.md`.

Bubble is a canary for shared timing and must not receive mode-specific cadence hacks to hide
presentation defects.

Viewport geometry changes are spatial configuration, not logical cadence authority.
Bubble radius and response project through the canonical card's equal-area response height
`sqrt(w * h / 1.5)` at the current uniform scale and inset, times the world's capacity zoom `world_scale` (R-170), so
every card shape draws the canonical card's bubbles and a larger card gains density, not size. Outlines firm only with
`world_scale`, with a framebuffer-pixel coverage footprint. Bubble-local specular offsets and
ellipse orientation retain the canonical content aspect at the same scale/inset. The Quick payload
retains the already validated immutable BubbleFrame tuples; native uploads still use persistent
render-thread float32 buffers.

Consume-once kick/snare/vocal events forward-carry a bounded motion accent through Bubble's existing stream-burst state.
This affects stream/drift displacement, not authored motion settings, pulse/radius authority, cadence, or clock
ownership. Canonical/wide/tall runs of the same event must retain equal canonical-unit (pixel, at equal uniform scale)
head/trail travel, one event delivery and an identical radius sequence.

## 13. Playback

Pause/Play preserves:

- logical runtime identity;
- mode identity;
- source/capture policy;
- no visualizer pause debounce;
- prompt visible authored state change.

Historical/current `BeatEngine` retains the same cold-Play ramp and warm-capture policy. Newly introduced visible delay
must be localized across Media truth -> owner -> source freshness -> mode readiness -> publication -> retained draw
rather than hidden by retuning the historical ramp.

Normal Pause/Play must not turn into renderer/window recreation. Current timing/reactivity authoring guidance lives in
`Docs/Guides/Visualizer_Reactivity_Authoring.md`; the reactivity and timing proof (stored references, layers L/P/T/C) is
`Docs/Guides/Fast_Reactivity_Baselines.md`.

**Reactivity without Dynamic Floor:** no mode may depend on Dynamic Floor (it learns a level from the track and degrades
as a song continues). `get_bubble_energy_bands` divides by `_raw_bass_avg`, which only adapts while the floor is ON;
floor-OFF it equals the manual floor and pins the lanes. A mode needing floor-independent body response reads raw lanes
on fixed real-scale references through its own getter, as Extruded Bubble does with `get_extruded_bubble_body_bands`,
and is measured against 2D Bubble with Dynamic Floor ON (Parity+). Method, measurements and tools:
`Docs/Guides/Visualizer_Reactivity_Authoring.md` §13A; general lessons for new modes (driver saturation, block size,
authored maxima, collisions on kinematic motion, test thresholds): §13B.

## 14. CUSTOM / Edit

CUSTOM/Edit preserves one authoritative committed geometry.

Control UI may remain QWidget if appropriate.

Live runtime pixels belong to the Quick scene; edit plumbing must not recreate a
second accelerated presentation surface.

**CUSTOM geometry identity is mode-compatible, not merely 2D versus 3D.** The generic CUSTOM schema already supports
arbitrary `geometry_variant` values under one widget/display key. Visualizer descriptors therefore expose two separate
facts: `geometry_kind` selects interaction mechanics (`planar` or `freeform_3d`) while `layout_profile` selects the
persisted CUSTOM variant. All framed modes share `planar`, including framed 3D modes such as Neon Lake and Extruded
Bubble. Their internal camera/view state remains mode-owned and does not create a geometry profile. Only
frameless/freeform 3D stages use distinct profiles today: Extruded Spectrum uses `3d:extruded_spectrum` and Sphere uses
`3d:sphere`. A future pair of freeform modes may deliberately share a profile only when their stage geometry is actually
compatible. This remains one CUSTOM session/commit/hydration owner, not per-mode X/Y settings and not a second 3D store.
A same-profile hot-swap leaves the committed rectangle/viewport untouched; framed 2D ↔ framed 3D therefore stays on the
exact `planar` geometry with no sibling-profile lookup. Only a true cross-profile swap restores a target profile before
reveal, and it never lends outgoing geometry to a missing target; missing profiles begin from authored baseline. Legacy
`default` / `freeform_3d` are one-way migration input claimed by at most one canonical profile, never permanent
competing authorities.

For `freeform_3d`, the saved rectangle is a **stage/viewport**, not a promise that the currently projected scene fills
it. Edit keeps that rectangle as the only persisted geometry while also showing a derived projected content envelope and
a perspective-correct read-only wireframe cage. The cage consists of eight renderer-consistent projected vertices,
twelve edges and an `N` at the canonical north/far face centre. It is paint/orientation chrome only: never a
snap/collision/persistence, Fit Scene, movement or resize authority. Extruded Spectrum derives it from its production
projection/fit and Sphere from its stage/perspective convention. Framed 3D modes do not use this freeform cage; they
retain the shared planar card rectangle while their camera operates inside it. These records update only on relevant
Edit/view/geometry edges, not per-audio-frame. Turn/tilt and optional internal scene pan/scale remain mode-owned view
settings, excluded from artistic presets and never copied into layout profiles. For framed Neon Lake, the fixed card
owns selection and its internal guide stays clipped derivative paint; see [Neon Lake](Neon_Lake_Basin.md).

Required visualizer resize semantics:

```text
scroll wheel   -> uniform visual scale
corner handles -> uniform visual scale
left/right     -> viewport width
top/bottom     -> viewport height
```

Viewport resizing is part of the current CUSTOM contract, not optional QoL and not permission to stretch a
rendered image. Save/Cancel and layout slots preserve scale and extent separately.

Modes whose descriptor sets `content_rotation_capable` admit the shared CUSTOM **content quarter-turn** control.
Orientation is layout/presentation state, not a Visualizer setting or preset value: a sparse
`content_rotation_quarters_by_mode` map lives inside the existing CUSTOM `size_payload`, keyed by canonical mode ID,
with missing/zero meaning 0°. A legacy global `content_rotation_quarters` scalar is interpretation-only compatibility
input; new writes use the per-mode map. Odd quarter-turns swap the effective logical viewport axes before authored mode
presentation and the shared render contract maps that logical world back into the unchanged physical card. This
preserves stored X/Y/extent/uniform scale and avoids stretching finished pixels. Save/Cancel, layout slots, display
transfer and Restore semantics remain in the existing CUSTOM owner. Rotation is event-driven and adds no timer, poller,
alternate Visualizer cadence or per-frame Settings lookup. Modes without `content_rotation_capable` remain excluded
through descriptor capability metadata, so Sphere stays excluded and every mode retains its declared shell and geometry
policy.

Every mode except Voxel Sphere admits this content quarter-turn in ordinary Edit, independently of camera orbit;
expansion-capable modes also offer it in Fullscreen Edit. Extruded Spectrum retains its frameless freeform extent.
The Rotate Widget Content glyph depicts a quarter-turn around a content rectangle; Reset Camera retains its return
arrow. Both actions keep their existing owners and Save/Cancel semantics.

### Scene3D content orientation

The existing Scene3D target renders a quarter-turned mode in an oriented logical viewport: odd turns swap its axes,
with the same uniform pixel scale and immutable camera/geometry payload. The existing final composite maps integer
texels rigidly back into the physical stage. No extra target, scene owner, render pass, sampler interpolation or camera
roll setting is introduced. The physical card/freeform extent and clip stay fixed; the shared reach frame carries
orientation through overflow. Ordinary 2D modes retain their existing vertex/UV quarter-turn mapping. Sphere declines
rotation at the descriptor boundary. Legacy global quarter-turn scalars keep their historical mode admission; new
per-mode maps can store every capable mode.

## 14A. Visualizer display admission / semantic mode + preset cycles

Current product semantics admit one visualizer instance. Python orchestration resolves the requested monitor against
actual participating Quick displays and constructs exactly one visualizer owner. Non-owning displays do not duplicate
controller, source or authored logical runtime ownership. Preserve committed/CUSTOM geometry and the established
requested-monitor fallback/transfer behavior.

Retained visualizer double-click means cycle visualizer mode. The global display double-click means next image only when
no retained family/visualizer semantic hit consumes it.

Retained visualizer **middle-click** is a separate runtime action: advance exactly one preset in the current mode,
wrapping through that mode's curated slots and Custom without changing mode identity. Presets and modes this run cannot
draw are stepped over ([What this run can draw](../Contracts.md#what-this-run-can-draw)). `Custom` is a user-owned
snapshot, not an ordinary preset payload: leaving it snapshots the exact current Custom state and returning restores
that state. Runtime preset cycling persists only the visualizer settings subtree and must not refresh unrelated
Media/widget state. Quick/QML may report the retained hit; Python owns preset resolution, activation and persistence.

**One preset switch.** Settings' preset slider, the preset step above and the context menu's **Select Preset** make
the same config change through one owner, `visualizer_presets.select_visualizer_preset`: leaving Custom snapshots what
shows now as Custom (keeping its camera), selecting Custom restores that snapshot and its camera (Move To Custom instead
makes Custom from what shows, with the current view), and a curated preset is applied with REPLACE semantics and seeds
its starting view. Settings passes its controls' live values and reloads its controls; the running saver passes the
stored section (`visualizer_runtime_preset_cycle.resolve_visualizer_runtime_preset`, which also seeds a missing Custom
snapshot from the raw section and normalizes the result).

**Select Preset** (context menu, by default, beside Change Visualizer) lists the running mode's presets in Settings'
order, curated then Custom, the stored one checked and the ones this run cannot draw disabled. A pick goes through the
menu's admitted-action path (an open, live generation and an enabled row naming the running mode; the shared
click-through guard) and a pick-time check that this run draws the preset (`preset_unmet_reason`, as the rows), then the
same-mode preset activation the step uses (`DisplayManager._request_quick_visualizer_preset_change`,
`QuickDisplayVisualizerOwner.request_preset_change`): one retained activation, no route close or reopen, persisted on
completion with the Custom cache. The rows come from the preset owner's cached catalogue and are rebuilt only when the
catalogue (`catalogue_token`), the mode, the stored preset or the run's abilities change (`quick_backend_abilities`: a
Vulkan device's are learned at its first hosted window) (`rendering/quick/context_menu.py`, `QuickPresetMenuRows`). The
submenu is absent with no Visualizer and for a mode with no preset to pick. While Settings is open its modal dialog
holds the saver's input, so neither Change Visualizer nor Select Preset can be reached.

"Exact current Custom state" means the mode-owned authored payload only. Widget admission, `position`, `monitor`, and
outer CUSTOM geometry are separate live authorities and must remain unchanged while a preset or Custom snapshot is
applied.

## 14B. Retirement

Visualizer generation retirement requires successful stop/join of the sole authored logical runtime. Failed join is a
hard barrier and leaves the owner/generation unresolved; it is not permission to detach presentation and continue
display teardown.

## 15. Validation

Use:

- deterministic authored-behavior goldens;
- logical scheduler tests;
- the stored Bubble references (`Docs/Guides/Fast_Reactivity_Baselines.md`);
- source freshness tests;
- real renderer/output tests where visibility matters;
- canonical settings/preset -> technical-engine/logical/presentation owner routing;
- real retained-item snapshot consumption rather than direct bridge-drain-only proof;
- Quick runtime-shaped presentation checks;
- card-inner clip tests;
- cardless-policy scene test;
- default/wide/tall geometry tests;
- lifecycle generation tests;
- installed manual review.

A test name does not prove it exercises the real output path.

## 16. 3D scene foundation (optional for modes)

Extruded Spectrum and Neon Lake use the shared 3D foundation the transitions use. Voxel Sphere also uses its GPU
resource/ring substrate while its reaction semantics remain mode-owned and its authoring/product promotion remains in
`Docs/Reference/Sphere_Visualizer.md` (already operator-accepted). The binding lessons in
`Docs/Reference/Transitions.md` ("3D foundation lessons") apply to modes as well.

**Framed physical camera (the standard for framed 3D modes).** Extruded Bubble's camera is the standard (operator
2026-10-24): `core/settings/framed_camera.py` owns orbit, dolly (Scene Scale), eye-translating pan, Camera Position,
Camera Field of View and bounded eye admission; `widgets/spotify_visualizer/view_orbit.py` owns held-key flight on the
capture clock. A mode opts in with `framed_camera="module:SPEC"` on its descriptor and gets W/A/S/D flight, Q/E yaw,
Shift+W/S pitch, held-left orbit, Alt+right pan, Alt+wheel dolly, R home and the control hint. Its renderer resolves the
eye through the same functions (bounded by its floor hook over the exact card) and projects with that eye; Neon Lake's
`BasinView` is the raster example, EB's ray-traced scene the volume example. Specs:
`core/settings/extruded_bubble_camera.py`, `core/settings/neon_lake_camera.py`, `core/waveform_ribbon_scene.py`,
`core/settings/concrete_rain_camera.py`. The camera is edited by flying it in the Studio; Settings keeps only its
persistence (`ui/tabs/media/framed_camera_editor.py`). **Lens.** Camera Field of View is the vertical angle at the
canonical card; edge resizing scales it by the card's aperture (`framed_aperture_scale`: viewport extent height over the
canonical 280). `viewport_tangents` is the one lens every consumer projects with, and it caps the horizontal view at
`FRAMED_MAX_HORIZONTAL_FOV_DEG` (90°, operator 8 Nov 2026): a card whose aspect and aperture would show more has its
vertical view reduced until the horizontal view is exactly 90°; below the cap nothing changes.
`effective_aperture_scale` is the aperture that lens really has (EB's near-field blur reference height uses it). Scene
Pan keeps the authored lens, so the eye never depends on the card. The lens range is the spec's `fov_range` (the
standard `FOV_RANGE` is 20-62°; Neon declares 20-62°, Waveform its own long-lens 2-35°); each mode's Field of View
slider is built from it. Waveform opts into the optional `GroundedOrbitSpec`: one fixed-height admitted eye in an
annulus round the whole scene (a full circle since 21 Dec) and a focus-preserving left/right orbit; Look Down,
Perspective and Frame Shift act on the finished pose (16D). W/S changes physical radius; A/D orbits rather than strafing
out of the scene. Tilt changes the physical focus within the body; its near-level endpoint uses the admitted radius and
retains visible floor. The Perspective camera, editor marker/aim inverse and persisted offsets consume
`resolve_camera_frame` and the same policy in `core/settings/waveform_ribbon_camera.py`. Other modes retain their
ordinary physical-flight policy. Perspective is the only projection (Orthographic and its fitted raster slab were
removed 5 Nov 2026); every mode keeps its positive clipping.

- **GLSL:** include `SCENE3D_GLSL` from `rendering/gl_programs/scene3d.py` (camera with a real near plane, lighting,
  planar shadows, streaks, integer hash, impulse and departure helpers). Every function has a CPU mirror in the same
  module, checked on the GPU by `tests/test_scene3d_glsl_mirrors.py`.
- **GL helpers:** `rendering/quick/scene3d/`: `MeshResources` (programs, meshes, depth clear), `SceneTarget`
  (multisampled target sized to the card's pixel rect), `blend_scope`, the shared particle and planar-shadow passes,
  and the bendable grid (`grid.py`: a Spectrum Terrain or Waveform Ribbon writes only its `sceneDisplace`). Draw inside
  `with target.scope(frame, samples, resources): ...` in the mode's `render`; the clip host already wraps that call,
  so the composite stays inside the card clip.
- **Time:** only the snapshot's logical time. Never real seconds and never a new clock (one authored clock, R-69).
- **Resources:** owned by the mode renderer, reused while the card fits its 64 px allocation bucket (a CUSTOM resize
  drag does not reallocate per frame), released in the renderer's `release_resources` when the mode retires or is
  disabled. Nothing is allocated per frame.
- **Cost / quality:** continuous Visualizers and one-shot transitions retain separate internal budget tables because
  their sustainable cost differs, while the current shared 3D Quality surface uses one vocabulary: **Auto / High /
  Balanced / Performance / KAK** plus explicit per-feature disable/override controls. `Auto` resolves before admission,
  never per frame; `KAK` is the minimum-viable base effect with optional expensive facilities off. Each mode may still
  own artistic parameters and explicit overrides. Per-frame Python GL calls remain the primary CPU hazard.
- **Motion blur:** a mode may pass `motion_blur=True` to `scope` and write its screen motion inside
  `velocity_writes()`, evaluating its points at the snapshot's logical t and t - shutter (never real time).
- **Fence:** the Visualizer fence is unchanged (CHK26-protected hot path; modes that do not use a target pay nothing);
  `SceneTarget.scope` itself restores framebuffers, viewport and scissor, including when the scene raises.

## 16B. Neon Lake (`shockwave_grid`)

[Neon Lake](Neon_Lake_Basin.md) owns the terrain/water authoring, curved wire rendering, growth, sky/sun, framed-card
clipping, internal scene pose and resource contracts. The mode ID and settings prefix remain `shockwave_grid`; as a
framed mode its CUSTOM geometry is the shared `planar` profile used by 2D framed Visualizers. Its internal 3D camera
remains mode-owned and the scene always stays inside the rounded interior. The old overflow setting and flat-grid
fit/reach path are retired.

The existing musical source remains authoritative: the mode projects its owned technical and Spectrum frequency
profile onto the shared source implementation. Its bounded onset ring consumes each serial once, spaces admission
by passage intensity, preserves deterministic origins and onset strength, and ages/drops events on the logical
capture clock. Water retains that travelling crest/trough/echo response. Terrain growth uses separate eight-region
attack/release envelopes from the resolved bars; paused Spectrum idle bars never become musical growth. The renderer
consumes immutable events and growth rather than owning another simulation or clock. Current visual acceptance and
cost work remain in the live plan, not the retired flat-grid acceptance description.

**Water Lines** (`shockwave_grid_water_lines`, Water bucket, 0..1, 1 as authored; 12 Nov 2026) fades the water's face
lines (Water Reaction's whole net included) and its shoreline, with the glow that belongs to them, and at 0
skips them (a branch on the `uWaterLines` uniform, and the mirrored-line pass is not issued); the water's body,
Water Reaction's flat lift of the lake, and the land's own lines stay.
See [Neon Lake](Neon_Lake_Basin.md), "Water Lines".

## 16A. Extruded Spectrum

The first Visualizer on the shared foundation (`rendering/quick/visualizer/implementations/extruded_spectrum.py`,
GLSL and CPU mirrors in `rendering/gl_programs/extruded_spectrum_program.py`).

- **Authored state:** Extruded Spectrum reuses Spectrum's frame-runtime and one source/shaper implementation, while it
  owns its technical response, bar fill/border/opacity, mirrored layout, nodes, notches, lane strengths, profile floor,
  falloff, ghosts, smoothing and solid-bar stabilization. Before the ownership migration it was a live Spectrum-profile
  borrower: activation resolved Spectrum's currently selected preset. Thus there was no single hidden hard-coded
  Extruded response. On the canonical fresh/default path, Spectrum preset 0 is **Organs**, so the effective
  pre-migration Extruded profile was Organs in full: 35 bars, 128-sample blocks, Dynamic Floor ON / 0.42 baseline,
  Output Lift ON, AGC 0.34, Input Gain 0.98, Recommended Sensitivity OFF / 0.97, Kick Lane Gain 1.70, Transient Pulse
  1.0, Clamp 1.85, Kick Lane Mix 0.90, mirrored layout, the Organs nodes/notches/lane strengths, wave amplitude 0.15,
  profile floor 0.20, falloff 0.72, smoothing 0.50 and ghost 0.59 / decay 0.18. Old inputs missing owned fields still
  receive a one-time promoted copy of their selected Spectrum preset; no runtime setting follows Spectrum afterwards.

  Canonical Extruded defaults and every shipped Extruded curated preset now freeze that complete default-Organs
  effective response into `extruded_spectrum_*` keys while their **3D finish/material settings remain independently
  authored**. Live orbit remains separate from art presets. The one historical presentation exception is fill alpha: old
  Extruded rendered the borrowed Organs fill opaquely, so the owned colour preserves Organs RGB `[12,12,12]` with alpha
  255 rather than importing Organs' planar alpha 230. A schema-11 repair recognizes only the accidentally generated
  schema-10 Extruded bundle (33 bars / 512 samples plus its matching generic response anchors) and replaces only fields
  still equal to those generated values, including the newly owned kick lane mix. User deviations survive.
  `ExtrudedSpectrumFrame` remains a `SpectrumFrame`; its height transfer equals Spectrum's (`extruded_height` mirrors
  the upload ×0.55, pow 1.15, height scale, 0.95 cap; tested).
- **Presentation-only keys** (`extruded_spectrum_*`): depth, tilt, turn, colouring (Spectral Faces / Spectral Edges /
  Bar Colours), hue drift, gloss, mirror faces, reflection, smooth edges, the optional cast shadow and allow
  overflow. Hue drift advances with logical time only. Body opacity is the fill swatch's alpha and edge opacity the
  border swatch's; the separate `extruded_spectrum_body_alpha` key is retired and an old stored value is inert (it must
  never override the swatches).
- **Edge lines** are drawn by the shader along each face's border. Smooth Edges (on by default) measures them in true
  screen pixels (`fwidth` of the face coordinates): each line keeps its head-on width converted to screen
  pixels along that axis, but never narrower than 1.2 smoothed pixels, so faces seen at an angle keep a ramped line
  instead of one foreshortened below a pixel; head-on (Glass Floor) the lines
  are unchanged. Off, lines are sized as if seen head-on. Smooth Edges also doubles the tier's multisampling
  (High 8x instead of 4x: +0.035 ms GPU at a full 2560x1440 card).
- **3D Detail** (3D Quality tab, its own row under 3D Visualizers; `extruded_quality`): High 4x multisampling,
  Balanced 2x, Performance single-sampled; Mirror Faces on those, off at KAK (the tier's `reflections`).
- **Translucent order** (body, ghost columns, floor reflection): exact for any view without OIT. The bar records reach
  the shader in a painter's order (`extruded_draw_order`: farthest from the orbit's eye along the row first, the eye
  from `scene3d_orbit_eye`; the boxes occupy disjoint x slabs, so that order is exact and two bars on opposite sides of
  the eye never cover each other), each carrying its bar index; the translucent passes drop faces turned from the eye,
  so a box never blends over itself (winding-independent, so the mirrored reflection is right too). Each box now blends
  once. Ghost/reflection alpha retains the opacity its front and back faces used to add up to, a(2 - a), clamped first
  (the reflection's authored alpha exceeds 1 above the floor line). Body alpha remains its directly authored opacity.
- **Material alpha:** fill RGBA controls face coverage; the border alpha independently retains edge coverage. Body Alpha
  multiplies that combined surface alpha. Spectral Edges supplies its own opaque spectral edge colour; Bar Colours uses
  the authored edge RGBA. Fully opaque bodies use depth writes; translucent bodies use the same ordered visible-face
  path without depth writes. Ghost and floor-reflection opacity remain independent authored axes.
- **Cast shadow** (optional; operator 2026-12-22: "flat coming out from the extruded shape |___ ... 90degrees", and
  2026-12-23: "behind the bars not facing us"): it lies on the floor the bars stand on, always on the far side of the
  row from the viewer. Every bar has its own strip of it, as wide as the bar, from the bar's foot straight away, and
  longer the higher the bar stands at that moment. The light stands on the viewer's side, so when the view goes round to
  the other side of the row the shadow lies on the other side too (`extruded_shadow_length`, below 0 on the world's near
  side). It never flips: as the view comes to look along the row it draws in to nothing, then grows out again. Shadow
  Reach is its length in bar heights (`EXTRUDED_SHADOW_LENGTHS`: Nearby 1.0, Distant 1.9; the operator, 23 Dec: "half
  the length they should be"), the same from every height of the view, in the camera's own perspective. So from a low
  view in front the bars hide it but for what shows between and beside them, and the higher the view the more of it is
  seen behind them. Its outline is the row's own, step for step: the edge is sharp at the foot and softens evenly to 3 %
  of the length at the end (`EXTRUDED_SHADOW_SOFT`; at twice that the steps melted into a brush). The gap between two
  bars shows at the foot only: nine gap widths behind it the two shadows have met in its middle and are one even dark
  (`EXTRUDED_SHADOW_CLOSES`; open all the way, the gaps looked like rays of light), while a missing or a low bar leaves
  its hole. A ghost is see-through, so past its bar's own shadow it casts a fainter one (`EXTRUDED_SHADOW_GHOST` of a
  bar's, times the ghost's alpha), as long as its peak is high. It is drawn first, under everything that stands on the
  floor, and never meets the mirror image, which comes toward the viewer. Bars that do not show cast none.
  `extruded_shadow_corners` is its one shape for the target's reach, the Edit frame and, with Allow Overflow off, the
  fit. There the row gives up 15 % of its size at most for the shadow's room and a longer shadow is shortened to it
  (`extruded_shadow_kept`), so the card's edge never cuts one. The expanded view, which enlarges the bars past the
  picture's edges, steps back as far as the shadow stands out beyond them, until the picture holds all of it with every
  bar at its ceiling (`extruded_fullscreen_fit`); from low views its size is as ever. Long Shadows (Preset 5) shows it
  off, seen from high up and a little from the side; the other presets keep the option off. On a wallpaper that is
  nearly black behind the bars there is no light for it to take, and it hardly shows. Cost beside the same frame without
  it: 0.020 ms at 4K (0.119 against 0.099 ms, a loud frame of Preset 5 on a card 3600 x 1320, RTX 4090 at 2475 MHz, 23
  Dec); expanded it costs nothing more, for the bars are drawn smaller there. The swept screen-space casts before it
  were rejected (R-125 to R-128); so were a shadow running toward the viewer and one stretched to stand out over the
  bars from the front (both 23 Dec). *To change it:* every figure is an `EXTRUDED_SHADOW_*` constant in
  `extruded_spectrum_program.py`; those the shader reads are baked into the packs
  (`tools/es_native_shaders.py --write`). The `extruded_*` functions there take radians, not the settings' -1 to 1.
  `extruded_scene` keeps the fit in a memo keyed on the view and the length, not on the constants: judge a changed one
  in a fresh process. A test's small picture from straight above cannot hold the long shadow of high bars;
  `tests/test_extruded_cast_shadow.py` uses low ones there.
- **Mirror Faces** (0 by default) gives the faces, never the edge lines, a polished mirror surface reflecting the
  wallpaper; procedural brushed/hash grain is intentionally absent because it produced visible vertical ribbing across
  bright reflected faces. An invented studio environment reads as washout/sheen and is not the product contract. The
  displayed photograph is downsampled once per image change (`widgets/spotify_visualizer/backdrop.py`, 512 on the longer
  side, ~1.3 ms on the GUI thread at 4K) by the Visualizer's owner, only while the mode reflects (the descriptor's
  `backdrop_setting` above zero on a tier with reflections; the scene tells the owner when the photograph changes),
  carried in the mode's parameters (`backdrop`, immutable bytes) and uploaded once into the renderer's own mipmapped
  texture (`BackdropEnvironment`); a face shows it where the pixel sits, displaced by the reflected ray toward a near
  virtual eye (so it varies across the row and slides as the view turns), sharper with Gloss. It replaced reading back
  the target being drawn every 6th frame (a ~0.55 ms GPU stall each): at a full 2560x1440 card GPU median (p90) is now
  0.097 (0.098) ms with Mirror Faces on, against 0.10 (0.60) before. No GL texture is shared with the background, so
  PR-04's lend/reclaim lifetime is untouched; widgets beneath are no longer reflected, only the wallpaper. The
  reflection never switches in one frame: a new wallpaper goes into a second slot and crossfades from the old one, and
  the first one fades in from no reflection (Voxel Sphere's Mirror Cubes share this). A wallpaper a transition brings in
  changes with the transition: the runtime announces the destination photograph and duration at the transition's start
  (`scene_controller.incoming_image`), the owner makes its copy then (~1-1.5 ms on the GUI thread at 1440p-4K, only
  while a mode reflects) and the reflection crossfades over the transition's duration, so it has finished when the scene
  adopts the photograph; otherwise over `BackdropEnvironment.BLEND_S` (2 s) of logical time. With Mirror Faces at 0, or
  no reflections, nothing is made or held. A new activation starts this history from nothing (the drawn item's
  `forget_history` at the route's bind; 7 Dec, the operator): a Settings generation, a preset cycle or a mode switched
  to again fades the reflection in afresh and sends the wallpaper again. Flipping the Visualizer between displays keeps
  it (7 Dec, the operator): Expanded keeps the same item, and a display move carries the history from the source's item
  to the target's (`NativeVisualizerRoute.take_history` / `carry_history` through the scene transfer), which draws on it
  and is sent the textures it shows. Preset 4 (Chrome Organ) pairs it with Spectral Edges and the floor reflection.
- **Rendering:** one instanced box draw per admitted pass from per-bar std430 records (level, peak) on the stream ring
  at binding 3, into a tier-resolved multisampled `SceneTarget` laid over the card in overlay mode. Passes: optional
  directional shadow, opaque or translucent bars, floor reflection (fades to zero at the field bottom), and ghost
  columns for the peaks. S17 material lighting.
- **Fit:** `extruded_fit` frames the projected bounding box of the tallest possible field for the current tilt, turn,
  depth and reflection, so no setting can push the scene out of the rectangle; with overflow on (default), the scene
  keeps its front-on scale and is not contained to its frame: the target covers everything the bars can draw for the
  view (`extruded_reach`, every bar at the ceiling plus its reflection), grown in `REACH_STEP` steps and clamped to
  the window (`reach_item_frame`). This overflow policy belongs to Extruded Spectrum; framed Neon Lake
  always clips its internal scene instead. Stacking: the Visualizer layer is
  above every widget and below only the OSD, Edit chrome and the context menu (`DisplayScene.qml`).
- **CUSTOM quarter-turn** turns the rendered field independently of camera orbit, through the shared Scene3D
  orientation.
- **Live view pose:** every orbiting mode (the table below) declares turn/tilt through `view_orbit_settings`. W/A/S/D
  holds one immutable `ViewOrbitMotion`; the logical capture evaluates it at its own timestamp, independent of OS key
  repeat. Held-left and Alt+left drags use the same orbit owner. The GUI owner settles the reached view once through
  canonical Settings when the gesture finishes or the owner retires; ordinary frames write nothing. These are
  mode-specific live view settings, excluded from curated artwork and Custom art snapshots. Ordinary art hydration
  cannot reset the view or switch an orbit edit to Custom. The active CUSTOM `layout_profile` remains stage geometry,
  with no camera authority; framed modes share `planar` rather than owning mode-specific layout positions.
- **Framed camera policy is declared, never keyed on a mode id (FC, 2026-10-18):** descriptor fields
  `view_orbit_turn_wraps` (False clamps turn: Neon Lake's landscape), `view_orbit_inertia` (a released drag coasts:
  Sphere), `scene_pan_envelope` (anchor x/y, upper reference y, left/right margins bounding pan at each zoom: Neon Lake;
  identical to its former bounds over a dense scale/pan grid) and `view_auto_rotate_settings` (Auto Rotate After
  seconds, Speed degrees/s). Orbit is rotation of the view (turn/tilt); pan and zoom are the separate scene transform.
  **Auto Rotate** swivels turn only, round a full circle (a mode may keep it to a width,
  `view_auto_rotate_width_setting`: Waveform's Orbit Width; a turn that does not wrap sweeps its range), after that long
  without camera input; a completed startup or mode/preset swap (the orbit-admission edge) starts it at once, so a
  preset's starting view is where it begins. The GUI thread publishes one immutable `AutoRotate` record (armed at that
  edge and when orbiting stops, dropped by any camera input, which first settles the swivelled turn so the view never
  snaps); the logical capture evaluates it at its frame time. No timer, polling or per-frame write; the swivel is never
  persisted. Tests: `test_visualizer_view_orbit.py` (swivel, wait, input takeover, off/clamped/undeclared).
- **One camera control contract across every orbiting mode (checklist AC-11, operator 7 Nov: "don't ruin the
  bordered 3D cameras so adjust the freeform Sphere").** Every mode that declares `view_orbit_settings` declares a
  Reset Camera path (`visualizer_camera_reset_path`): `framed` (the shared physical camera of
  `core/settings/framed_camera.py`: preset home, lens and position) or, for a freeform mode, `home` through the
  descriptor's `view_camera_reset` (turn/tilt to the preset's home, which is the canonical view because freeform
  presets author no starting view; no physical camera, flight or lens), or `none: <reason>`. R and the in-card Reset
  Camera glyph share one route (`DisplayManager._reset_quick_visualizer_camera`); the glyph consumes its own
  double-click (`Docs/Guardrails/Visualizer_Presentation.md` §14A). The freeform modes keep their look, framing and
  free orbit: the renderer is untouched and a reset is pixel-identical to the never-orbited home view. Inertia and
  wrap are declared per mode; `tests/test_visualizer_camera_contract.py` holds the registry to this table:

  | Mode | Reset Camera | Inertia | Turn wraps | Why |
  | --- | --- | --- | --- | --- |
  | `sphere` | home | yes | yes | A freeform ball: a drag spins it and it coasts; it has no back to hide. |
  | `extruded_spectrum` | home | no | yes | Freeform bars: its orbit policy is kept as it was (a drag places the view). |
  | `shockwave_grid` | framed | no | no | A landscape: no underside to swing round to. |
  | `extruded_bubble` | framed | no | yes | A volume seen from any side; Auto Rotate swivels it round. |
  | `waveform_ribbon` | framed | yes | yes | A ribbon over a floor, all the way round it; the eye never goes below the floor. |
  | `concrete_rain` | framed | no | no | A crossing with a back nobody built: the view turns only as far as it holds. |

  **The camera home has one owner, `framed_camera.home_view(mode, preset_index)` (operator, 22 Nov).** It is the record
  a preset save writes: the pose from the preset's `starting_view` and, for a framed camera, the lens (`camera_fov`) and
  eye offset (`camera_position`) from the same preset's settings, canonical where absent. A preset without a starting
  view (saved with "Include current camera view" off) keeps its lens but has the canonical pose and offset, because the
  offset is relative to the pose. Custom's home is the camera last saved for it in Settings or the Studio (17 Dec,
  R-302: `custom_slot_home`, kept as `starting_view` in Custom's cache entry), with Custom's own lens, which Reset never
  overwrites; canonical until one is saved. Making Custom from a preset takes the view on the card. Reset Camera and
  preset selection (`apply_preset_starting_view`) both read the home; a gesture saves its pose and offset into the live
  view only, never into a preset or Custom's home, so only a save (Studio Save To Preset / Save Camera, Save Preset As)
  moves it. This supersedes the earlier "Reset restores the canonical FOV and zero offset" rule, under which every
  framed preset with its own lens or offset reset somewhere other than its saved camera.
  `tests/test_framed_camera_home_round_trip.py` saves a camera into a preset and resets, per orbiting mode.

- **Reusable framed 3D camera contract:** Neon Lake, Extruded Bubble, Waveform Ribbon and Concrete Rain consume the
  shared bounded internal-camera capability through the existing descriptor/view-orbit/scene-transform owners; future
  bordered 3D modes reuse it rather than copying renderer bounds/pan logic or adding another camera store. A framed mode
  supplies its declared pivot, fit, safe turn/tilt limits, bounded internal pan/zoom and valid near-plane/content
  coverage. Persisted live view state is presentation-only and mode-specific, while the outer framed CUSTOM geometry
  remains the shared `planar` profile. Explicit capability gating preserves unframed Sphere and Extruded Spectrum's
  free-orbit policy. `Docs/Reference/Scene3D_Resources.md` owns shared depth/transparency/shadow primitives;
  `Current_Plan.md` owns only currently admitted implementation work.
- **Framed scene exception:** the framed modes additionally declare `scene_transform_settings` for scene scale and pan
  X/Y. The complete five-key view pose persists independently of art and layout Save/Cancel. WASD flies and Alt+left
  orbits inside the card; Alt+right pans inside it; Alt+wheel scales about the interior centre, using either Qt wheel
  axis. They never move/resize the card or alter its viewport, in ordinary interaction or Edit. See [Neon
  Lake](Neon_Lake_Basin.md) for admission, persistence and clipping.
- **Gated modes:** `_GATED_MODES` in `visualizer_mode_registry.py` holds registered modes that are not offered
  (currently none; Sine (`sine_wave`) and Blob are retired, not gated: `core/settings/visualizer_retired_modes.py`
  strips their settings on load, `Docs/Architecture/Persisted_Input_Compatibility.md`). A gated mode owns defaults, a
  spec, presets, a runtime and a renderer, but is never selectable, cycled, offered in Guided Setup or listed in the 3D
  Quality tab, and gets no runtime work. The gate opens in code, never through an environment flag; tests open it for
  themselves with `monkeypatch` when they exercise the body.
- **Framed preset starting views:** optional top-level `starting_view` JSON metadata contains exactly the mode's
  descriptor-declared pose keys. `core/settings/visualizer_view_orbit.py` validates complete finite numeric values
  against the same typed controls; malformed, foreign, missing or out-of-range leaves reject the record loudly.
  The existing live-view owner applies a starting pose once on a changed Settings preset selection or runtime cycle.
  Missing optional metadata means canonical mode defaults on that selection. A raw activation with no live pose
  also seeds it; complete Settings hydration, restart, mode reentry and ordinary saves preserve the current pose.
  Settings hydrates the target pose before admitting its Camera Position; persistence seeds missing pose controls
  before normalization and preserves explicit camera edits made before the coalesced save. Runtime same-mode
  selection rebases held orbit/flight, retires drag/inertia and arms or clears Auto Rotate in the hidden activation
  transaction, before the first target capture. Visible completion only persists; it never restarts that motion.
  Custom artwork retains the live view and never caches a separate camera. Save Preset As offers **Include current
  camera view when saving**, checked initially for framed modes only, and exports the settled Settings pose outside
  the artwork snapshot. Ordinary orbit gestures never rewrite a preset. Explicit override and repair/reindex tooling
  preserve valid starting metadata. Existing preset files need no automatic rewrite, and old camera leaves embedded
  in artwork remain inert. There is no preset-camera cache, timer, renderer lookup or additional layout authority.
- **Whole-stage gestures:** for unframed 3D modes, Alt+right and Alt+wheel retain the existing direct CUSTOM
  move/resize transaction outside Edit. Press-time move origins rebase to the current rectangle after scaling; wheel
  scaling preserves the stage centre subject to display-edge clamping. One completed gesture commits through the
  existing Save boundary. During Edit, those whole-stage operations use the active `CustomLayoutSession`, without
  opening a second direct session. Orbit still settles through its separate view-settings owner. Native product-input
  blocking remains binding; descriptor admission routes only the selected mode's supported gestures. Without Alt,
  outside the admitted Visualizer, or outside interaction/Ctrl/Edit admission, pointer behavior is unchanged.

- **Cost** at a card filling a 2560x1440 display (the worst case; RTX 4090), median (p90): about 0.7 (0.8) ms CPU
  submit and 0.09 (0.10) ms GPU per frame; Mirror Faces 0.10 (0.62) ms GPU, the p90 being every sixth frame's
  backdrop copy.
- **Regression reference (accepted, not an open gate):** each preset with live music on both displays (Visualizer
  freshness alongside 3D transitions); edge lines at strong tilt/turn with Smooth Edges on and off; Mirror Faces'
  horizon and softboxes while orbiting; W/A/S/D feel (step size, held-key pace), the view surviving a restart
  independently of art presets; Extruded Allow Overflow near screen edges.
- **Guided Setup preview:** rendered by the foundry through the production capture and renderer
  (`_RENDERED_VISUALIZER_PREVIEWS`); legacy screenshot sheets are not catalog authority.

## 16D. Waveform Ribbon: cloth, folds, key light and camera (21 Dec 2026)

Candidate, not yet accepted (`Docs/Tasks/Waveform.md`); preset 9, Shadow Theatre, shows all of it together. Every
default leaves an older preset as it was. Keys carry the prefix `waveform_ribbon_`; the spec is in
`core/settings/visualizer_mode_settings.py`, the Studio page in `ui/studio/waveform_adapter.py::LAYOUT`.

| Feature | Controls | What it does |
| --- | --- | --- |
| Cloth | `material_strand_body`, `_strand_gap`, `_strand_sheen` | Filament Body 0 is the ribbon of light every older preset has; above it the sheet is woven cloth: it hides what is behind it, takes the key light and mirrors in a wet floor. Gaps are how open the weave is; Sheen is its gleam in the Key Light, greyed without one. Quiet and loud ends like every material. |
| Threads of light | `material_lattice_light` (Cross Threads), with `material_strands` and the other Filament rows | A ribbon of light is lengthwise filaments under a fine diagonal net. Cross Threads is the net's light: 25% is what every older preset has, 0% leaves the filaments alone, which reads as silk (Rain Slick). Filaments closer than a pixel or so fuse into a sheet and dash where they slant: fewer, thinner ones keep dark between them. Cloth hides the net. |
| Folds | `gather`, `gather_open`, `_spacing`, `_turn`, `_variety`, `_lean`, `_fan`, `_sink`, `_arch` | Waists along the waveform with folds between them, travelling with it (`core/waveform_ribbon_dynamics.py::Gather`). Gather, Fold Turn, Fold Fan, Waist Sink or Fold Arch above 0 shapes them; Variety and Lean then act, Open Crossings with Gather. Smooth curves, never dents. Logical: they are part of the motion. |
| Key Light | `key_enabled`, `key_light`, `_colour`, `_turn`, `_height`, `_shadow`, `_layers`, `_softness` | One far light over the floor and the shadow the ribbons cast in it (`core/waveform_ribbon_scene.py::KeyLight`, `rendering/native/light_fit.py`; design: `Docs/Tasks/Design/N4_h_Shadows.md`). Vulkan only; off in the OpenGL renderer. The shadow is deep and sharp where the ribbon nearly touches the floor, softer and lighter with height; Fold Shade (`_layers`) is how much each sheet behind the first darkens it: 0% one flat shade, 100% panes of glass. |
| Camera | `camera_raise` (Look Down), `camera_depth` (Perspective), `camera_shift` (Frame Shift), `auto_rotate_width` (Orbit Width) | Turn is a full circle that wraps, the eye always above the floor; far ends fade before they would show a cut. On a card wider than 16:9 a slanted view turns back towards the ribbons so they stay in frame (`wide_card_pose`); square on, nothing changes. Orbit Width is how far Auto Orbit swings to each side; at 180 it goes round and round. |
| Floor | `floor_texture` | Surface Texture: the concrete's grain and relief, 0% a smooth, even floor. |
| Puddles | `floor_puddles`, `floor_puddle_size`, `floor_puddle_edge` (Shore Roughness), `floor_ripples` | Water in fixed, seeded hollows of the floor (`rendering/gl_programs/wet_ground.py`). Puddles raises its level: 0% is the floor without any, and the other three then draw nothing. Water shows the Reflection Style whole and hides the ground's grain; damp ground is darker; dry ground stands up in stones that glint in the ribbons' colours and holds next to no reflection, so a reflected ribbon breaks at the shore. Ripples bend what the water shows, quiet to beat (the Sparkle target drives them); nothing else about the puddles moves with the music. |
| Stones | `floor_stones`, `floor_stone_size` | Loose wet rock as real geometry (`rendering/gl_programs/stones.py`, lit in `waveform_stones.py`): grit, pebbles and a few large stones, fixed and seeded, on the ground the puddles leave dry, so a shore is stones coming out of the water. 0% draws none, at no cost. Mesh shaders where the device has them; else a plain form without the grit. Vulkan only. Nothing about them moves with the music but the light they mirror. |
| Smoke | `smoke_enabled`, `_amount`, `_rise`, `_wind`, `_curl`, `_whirls`, `_place`, `_length`, `_life`, `_strands`, `_body`, `_light`, `_cooling`, `_colour` | Silk smoke that rises from the ribbons in their light, carried by a flow kept on the GPU (`core/smoke_flow.py`, `rendering/gl_programs/smoke_flow.py`, `waveform_smoke.py`; design: `Docs/Tasks/Design/N6_3_Smoke.md`). Amount, Rise and Curl run from quiet to loud; a hit writes a line in the shape the ribbon has then, as strong as its own jump on the fixed scale, and a strong one lets a whirl go. Its clock is the frame's (`SmokeClock`, logical) and the picture is the same at any frame rate; a still means something only with the frames before it drawn. Off it runs, stores and draws nothing. Vulkan only. |
| Reflection Style | `floor_style`, with Reflectivity, Reflection Spread, Wetness (`floor_reflection`, `_streak`, `_wetness`) | How the floor shows the ribbons, light or cloth (`rendering/gl_programs/waveform_cloth_mirror.py`). **Streaks**: their light drawn out into columns; Reflection Spread is the columns' length. **Mirror**: a crisp picture; Spread does nothing. **Soft Mirror**: the picture under a clean Gaussian, softer the higher a sheet hangs. **Light Pools**: round out-of-focus lamps, each smearing toward the viewer, over faint columns; Spread is their size, and with the music they swell in place. On a dark floor a mirror keeps hot light and lets dim light sink, and its hot light glows in the scene's bloom. Vulkan only; OpenGL draws Streaks. Off at Reflectivity 0, at no cost. Beside a mirror picture the mist and sparks reflect at a fixed share (`LIGHT_SHARE`). |

The program has two forms (`native_route.waveform_variant`): with a shadow (Key Light on, Light Strength and Shadow
above 0) or without, so a preset that casts none holds no shadow pass, target or sampler. Dragging Shadow or Light
Strength through 0 in the Studio therefore builds the other form once. Every other feature is a count in the one
program.

## 16E. Extruded Bubble: Abyssal Lanterns (22 Dec 2026)

Candidate, not yet accepted ([design and what was built](../Tasks/Design/N4_m_Lights.md)); preset 12 shows it. Off by
default and then absent: no pass, buffer or loop, and older presets keep their picture to the bit. Vulkan only. Keys
carry the prefix `extruded_bubble_`; the spec is in `core/settings/visualizer_mode_settings.py`, the Studio page in
`ui/studio/extruded_bubble_adapter.py::LAYOUT`.

| Feature | Controls | What it does |
| --- | --- | --- |
| Chains | `lanterns`, `_colonies` (1 to 6), `_size`, `_speed` | Strands of small lights on one S-curve each, fine at both ends and growing toward three slim lanterns in the middle, held together by two faint threads, with a dust of motes beside them. They rise with the stream, each in its own lane, stay inside the picture from any camera, bend round large bubbles, keep off the eye and the rock, and light up and go dark out of notice. |
| Music | `_glow` (quiet to loud), `_pulse` | The voice, heard against the last seconds round it, opens every lantern (larger, rounder, brighter, a wider halo), runs amber down the threads and swings the curves. A drum hit runs down a strand from head to tail in .35 s, light by light: kicks and snares down the first, kicks down the second, snares down the third; a fourth to sixth start over. The phrase carries them a little faster. New mappings: no older reaction is read or changed. |
| Light on glass | `_on_glass`, `_reach` | A shell near a lantern mirrors it: a crescent on the inside of the near wall, a small image in the outer one and a thin arc across. It slides round the shell as either moves, breaks where the wall is thin and is gone at twice the Reach. Never a wash: the middle of the shell stays clear, and small beads take only a little of it. |
| Light elsewhere | `_in_water`, `_reach` | A small halo in the water close round each lantern; particles, rock and kelp near one take its colour. |
| Colours | `_voice_colour`, `_bass_colour`, `_highs_colour`, `_hold_colours` | One for each of the three. Hold Colours off lets the three wander slowly from chain to chain. |

## 16F. Concrete Rain (`concrete_rain`)

Candidate, not yet accepted (`Docs/Tasks/Design/Concrete_Rain.md`: what it shows and why). A night street marched once
into kept images, its water, rain, pour and steam drawn over them every frame. Native only and Vulkan only (compute
and storage images); on OpenGL it is skipped and greyed with that reason.

| Part | Owner |
| --- | --- |
| What the music does | `widgets/spotify_visualizer/concrete_rain_frame_runtime.py` (every number of it at the top; how strong a hit is and how loud the voice sings, which Neon Lake hears too: `heard_music.py`), captured by `concrete_rain_capture.py` as `render_state.ConcreteRainFrame` |
| All that differs between its streets outside their drawing | `core/settings/concrete_rain_streets.py` (one entry a street) |
| What the Settings make of it, and the view of the drawn card | `rendering/native/concrete_rain_values.py` |
| The record | `core/visualizer_engine/concrete_rain_native_schema.py` (`MEMBERS`: one line a member) |
| How far the street has been asked for | `core/kept_street.py`, one `KeptStreet` per drawn item (`native_route.GENERIC_MODE_HELD`) |
| The camera and how far it may go | `core/settings/concrete_rain_camera.py` (every bound a constant there) |
| Program, texts and packs | `rendering/native/concrete_rain_program.py`, `rendering/gl_programs/concrete_*.py`, `rendering/native/concrete_rain_shaders.py`, `tools/concrete_rain_native_shaders.py` |
| Studio | `ui/studio/concrete_rain_adapter.py`; worker `concrete_rain_recorded_inputs.py` |

- **One program a street, a Render Method and VRS.** The settings pick it (`variant_of`); VRS (3D Quality) shades the
  street and its water two pixels wide at full size, never under DLSS or FSR, whose picture is small already; a street's
  packs are baked under its name, those whose text every street shares once (`concrete_rain_program.SHARED`). The record
  is the same for all.
- **The kept street.** Each record asks for one more step until the view has all its samples (and 900 more, for records
  taken while the core still builds its programs); then the step stands still and nothing is marched. The view, the
  drawn size, the street, Wetness and 3D Detail are what the images show: a change of any gives the view another number
  and the street is filled anew. Nothing else does. The images belong to the item that drew them, so a display move and
  a rebuilt program start over too.
- **A view that moves is never dark.** A copy of the finished street (`rendering/gl_programs/concrete_past.py`, 91 MB
  whatever the card's size) is looked up from the new eye; what it never saw gets a small picture of its own at once,
  and the steps refine from there. The street fades in once, when the first picture of all is made
  (`test_a_view_that_moves_keeps_its_light_from_its_first_record_on`).
- **One still frame.** `NativeVisualizerRoute.records_short` says how many more drawn records the bound picture wants.
  A capture (snapshots, preset tiles, the previews) offers its frame again that often before it reads it, and a paused
  Studio does the same in its window's own frames. Every other mode answers 0.
- **The lit window.** `rendering/gl_programs/concrete_window.py` holds the shapes that may stand in it (`SILHOUETTES`),
  drawn every frame in the window's own plane over the kept street, so a change of In the Window or Slow Rock never
  marches anything anew. Each street says where a shape stands and how far it may lean (`FIGURE`, `ROCKS`).
- **A lamp gives its whole light, always; music moves the water.** No lamp's level follows anything heard: dimming one
  to sing it up again looked like blinking eyes in the first live run
  (`test_a_lamp_gives_its_whole_light_whatever_plays_and_sparks_only_come_on_top`). The highest notes add sparks
  (`u_flare`, Lamp Sparks): small soft glows without a ray or a point, quick and at most three a second. A strike is its
  place, its size (a snare's below 0) and its age; the size before the Settings' own factor says how it breaks and how
  long its rings are seen (`STRIKE_LIFE`).
- **A voice turns up the lit windows** (Window Voice, `u_windows`), the street's own by up to two fifths, every other by
  up to a fifth, as the picture shows it, with what each throws on wall, air and water; never below their own light. A
  pane stops before it would turn white (`PANE_MOST` in `concrete_window.py`). Each phrase and strong syllable is a
  rise, and between two they sink most of the way back; a drum does not move them. The scale is fixed and gets flatter
  towards its top, so a held voice still does (`_light` and `window_level` in the runtime). The kept street marks the
  other windows (`gPane`), so nothing is marched anew.
- **The road is a record of the music.** The runtime keeps the last 64 samples of what was heard, 36 ms apart: how high
  the bass and the beat stood (Beat Waves), how far the voice bent (Voice Bends) and the stir. The water reads it by
  distance (`heardAge` in `concrete_water.py`), so a front runs from the lamps to the eye in some two seconds and keeps
  the shape it was heard with. At the corner each has a line, a pace and a width of its own, by when it was heard and
  how strong its hit was (`heardWave`, `u_waves`). Its water ends at stone (`shoreAt`).
- **Three clocks.** Real time for what a hit throws, the weather's and the falling drops' own, both slow while nothing
  plays (`u_clock`, `u_water`); each is summed in the runtime, so none jumps when its pace changes.
- **Raw signals.** It reads the fixed-scale body bands, the passage's intensity and the bus's onsets, so its Audio
  Analysis offers only the bands' count, the block size and the input gain.

## 16C. Oscilloscope

**Operator accepted and fully validated, 2026-10-12.** Reopen only for a concrete regression or a newly changed feature.

Rebuilt from scratch on 2026-10-11 (operator: the old mode had very bad Settings UX and unreliable, disappointing
output). An analog scope's phosphor beam drawing the music itself. Settings: its spec in
`core/settings/visualizer_mode_settings.py`; trace math and reaction rules with GLSL in
`rendering/gl_programs/oscilloscope_program.py`; state in `widgets/spotify_visualizer/oscilloscope_frame_runtime.py`;
renderer `rendering/quick/visualizer/implementations/oscilloscope.py`.

- **Audio:** while Oscilloscope is the mode (and only then: `set_waveform_history_demand`, declared per tick from
  `mode_capabilities.consumes_waveform_samples`), the capture callback keeps a contiguous history of the newest 4096
  samples across callbacks, taken from each whole block before analysis trims it, with the device's actual rate
  (`get_waveform_history` / `get_waveform_history_rate`). Spans and delays convert at that rate. Paused, the engine's
  idle waveform is drawn; replay serves a recording's full capture history (`tools/music_recorder.py` clips).
- **Picture:** Trace (a triggered sweep: a rising zero crossing of the smoothed signal chosen among the recent ones
  as the one that best continues the previous trace, so a steady tone stands still; spans longer than the trace's 384
  points draw each bin's low and high in time order, never an aliased subsample; the sweep runs past both item
  edges along its axis, so the card's inner clip cuts it under the border rather than it stopping short, while the
  graticule keeps the screen's margin), Ring (the trace clockwise around a
  circle, ends eased to the circle) or Phase (the signal against itself Phase Delay later, turned 45 degrees, its
  narrow axis widened toward the other's spread: shape only). Detail low-passes the drawn audio (about 1.5 kHz at 0,
  every sample at 1); Gain scales the DC-free signal on a fixed scale with a tanh soft limit (nothing learned from
  the track).
- **Afterglow:** earlier traces (one per 1/45 s, at most 15) kept by the frame runtime and fading on the logical
  clock; the renderer keeps no history and no clock. A display change clears them.
- **Reactions** (the shared musical rule, `transient_bus`): the beam's drive is `musical_weight` x `passage_ramp`
  (quietest passage 0.3), eased up in 0.08 s and down in 0.7 s; each musical onset, taken once by serial, flares the
  beam (`flare_strength`: weight x emphasis on the fixed loudness scale x hit size x the passage's share), decaying
  over 0.3 s; the tone is the pre-AGC analysis spectrum's centroid, eased (Spectral Colour tints the beam warm for bass,
  cool for treble). Hit Flare scales the flare's thickening and light; Loudness Glow how much the drive brightens.
- **Rendering:** every trace's points (float32, back to back) go to one std430 array on a stream ring (binding 3) and
  one instanced draw: each segment a quad whose fragment measures its distance to the segment (anti-aliased at any
  width, with a white-hot centre), dimmer where the beam moves fast with Analog Beam up (a CRT's writing speed), faded
  near the centre in Phase. Segments and traces combine by their maximum in a single-sample overlay `SceneTarget`
  (joints never bead, the picture is bit-repeatable), with the optional graticule (Grid 10 x 8 with ticks, or
  Crosshair) drawn first. The beam's light goes to the emission attachment and the target's bloom adds the glow;
  Glow 0 allocates no emission attachment or bloom; the light combines by its maximum too, so overlaps and afterglow
  never stack glow. `prepare_step` compiles, allocates the ring and the target on hidden frames before the reveal
  (`prepared_reveal`). CUSTOM quarter turns: everything is laid out in the rotated content (the logical content rect)
  and only each vertex turns into the item's physical space, a rigid quarter turn, so widths and anti-aliasing stay
  exact.
- **Owned analysis controls:** Voxel Sphere's subset (bar count, block size, sensitivity, floors, input gain,
  transient clamp), since the onsets and loudness it reacts to come from that analysis. It owns no Rainbow or shared bar
  colours. Every pre-rework key is retired (`core/settings/visualizer_retired_modes.py`).
- **Curated presets:** Phosphor (green Trace on a grid), Neon Halo (Ring, spectral tint), Lissajous (Phase, gold, long
  afterglow), Amber Terminal (dense amber Trace, analog beam). Authored content: never test fixtures.
- **Regression reference (accepted, not an open gate):** the look and the presets on real music on both displays (card
  and wallpaper behind it), trigger steadiness on sustained notes, afterglow pace, flare and loudness-glow feel through
  quiet and loud passages, Settings body UX, and cost against the other modes
  (`tools/visualizer_replay/native_stream_cost.py`).
