"""Typed, mode-supplied description of what a Studio can edit.

A property addresses one canonical persisted value (``path[0]`` is the settings key;
further elements index into a nested list/dict value). The framework never stores
mode defaults: ``admit`` is the mode's canonical validator and the hydrated session
is the only value authority.

``spec_properties`` is the one spec-to-Studio translator: a mode's Settings body controls become Studio properties
here, under one rule set; an adapter supplies only its bucket map, priorities, icons and its own extra rows.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from core.settings.visualizer_mode_settings import control_condition

# Instruments the shell knows how to draw. A mode picks one per property; the
# framework never infers an instrument from the storage shape alone (brief §9).
SCALAR = "scalar"            # one bounded number: compact slider + exact entry
COUNT = "count"              # small integer count: segmented 1..N
SWITCH = "switch"            # boolean
CHOICE = "choice"            # categorical: chips
RANGE = "range"              # two response endpoints of ONE quantity, low <= high: one two-handle range slider
COLOUR = "colour"            # display swatch + exact hex entry
GRADIENT = "gradient"        # ordered colour nodes [[position, rgb], ...]: draggable strip + picker
SHAPE = "shape"              # a node curve with its frequency lanes on one canvas (``ShapeSpec``)
INSTRUMENTS = frozenset({SCALAR, COUNT, SWITCH, CHOICE, RANGE, COLOUR, GRADIENT, SHAPE})

Path = tuple  # (settings_key, *index)


# A colour's own opacity row: the alpha of its stored RGBA (0..255), shown in percent as every other opacity is.
ALPHA_ROW = {"instrument": SCALAR, "minimum": 0.0, "maximum": 255.0, "integer": True, "decimals": 0, "units": "%",
             "shown_scale": 100.0 / 255.0}


@dataclass(frozen=True)
class StudioProperty:
    """One editable value and how to author it."""

    id: str
    path: Path
    label: str
    workspace: str
    group: str
    instrument: str
    minimum: float = 0.0
    maximum: float = 1.0
    decimals: int = 2
    units: str = ""
    choices: tuple[str, ...] = ()
    tooltip: str = ""
    # Scene object ids (from the adapter) this property affects; empty = global.
    targets: tuple[str, ...] = ()
    # Shown only when the scene object with this id is selected (per-object inspector).
    object_scope: str = ""
    integer: bool = False
    # The row shows (and reads a typed number as) the stored value times this: a percent stored 0..1 reads 0..100, as
    # does a colour's alpha, stored 0..255.
    shown_scale: float = 1.0
    # COLOUR only: "srgb255" (0..255 display channels, alpha kept) or "linear01" (0..1 linear-light RGB).
    colour_format: str = "srgb255"
    # Edited by a dedicated instrument (e.g. the response tuner / routing table), not as an inspector row.
    instrument_only: bool = False
    # A live view-pose value (camera navigation): edited as a preview pose, saved only by the store's
    # camera policy, never as an ordinary committed edit.
    view_pose: bool = False
    # Lower first within its group (stable otherwise): headline controls lead their group.
    priority: int = 100
    # CHOICE only: one plain-language line per choice, shown for the current choice and as chip tooltips.
    choice_notes: tuple[str, ...] = ()
    # A small glyph name (StudioIcon) shown before the row label where a canonical icon exists.
    icon: str = ""
    # SCALAR only: the stored value a small mark on the slider's track points at; None: no mark.
    recommended: float | None = None
    # CHOICE only: the stored value of each choice (e.g. 256 for "256 samples"); empty: the label is the value (a
    # mode's own row may say so; every spec control's row names its values, ``spec_properties``).
    choice_values: tuple = ()
    # Shown only while every term holds: ((property id, (accepted stored values...)), ...) - the canonical
    # Settings condition (e.g. a control shown only while its feature toggle is on).
    when: tuple = ()
    # Shown only while at least one term holds (same term shape as ``when``; empty: no such condition). Settings'
    # OR conditions, e.g. Bubble's particle size shown while any particle population is on.
    when_any: tuple = ()
    # Structural edits offered on this row (e.g. remove this curve node): run by the adapter's ``structure_edit``.
    actions: tuple["StudioAction", ...] = ()
    # Availability to author, independent of conditional visibility. Tooltip explains an unavailable control.
    enabled: bool = True
    # Shown but greyed out, its value kept, until every term holds (same term shape as ``when``): the registry's
    # ``enabled_when``, e.g. an amount whose feature is off.
    enabled_when: tuple = ()

    def __post_init__(self) -> None:
        if self.instrument not in INSTRUMENTS:
            raise ValueError(f"Unknown Studio instrument {self.instrument!r} for {self.id}")
        if not self.path or not isinstance(self.path[0], str):
            raise ValueError(f"Studio property {self.id} needs a settings-key path")
        if self.instrument in (SCALAR, RANGE, COUNT) and not self.minimum <= self.maximum:
            raise ValueError(f"Studio property {self.id} has inverted bounds")
        if self.instrument == CHOICE and not self.choices:
            raise ValueError(f"Studio choice {self.id} declares no choices")


@dataclass(frozen=True)
class StudioAction:
    """A structural edit of canonical values (add / remove / reorder an element of a list value), offered as a
    button on a row or a group. The adapter's ``structure_edit(id, values)`` answers the edit as one undoable
    change set admitted by the schema, or None while it is not admissible (the button is then disabled)."""
    id: str
    label: str
    icon: str = ""
    tooltip: str = ""


@dataclass(frozen=True)
class SceneObject:
    """A selectable thing in the viewport (identity swatch, label, visibility)."""

    id: str
    label: str
    swatch: str = "#808080"
    visible: bool = True
    # Path of a boolean-ish value that hides it, if the mode has one; None = not hideable.
    visibility_path: Path | None = None
    # A short note shown when it is hidden (e.g. why), and whether the eye toggle may change it.
    hidden_note: str = ""
    toggleable: bool = False


@dataclass(frozen=True)
class WorkspaceColumn:
    """One dashboard panel under the viewport: a titled column of the workspace's groups.

    ``groups`` lists group keys in order; the reserved key ``"@response"`` places the response editor (the
    schema's ``StudioResponse``) in this panel. ``weight`` is the panel's share of the width."""
    title: str
    groups: tuple[str, ...]
    icon: str = ""
    subtitle: str = ""
    weight: float = 1.0


RESPONSE_PANEL = "@response"


@dataclass(frozen=True)
class Workspace:
    id: str
    title: str
    groups: tuple[str, ...]
    # Groups open when the workspace is shown (default: the first two).
    open_groups: tuple[str, ...] = ()
    icon: str = ""             # a short glyph for the workspace tab
    help: str = ""             # one sentence for the help overlay: what this workspace is for
    # Dashboard panels under the viewport; empty: the groups split evenly into up to three panels.
    columns: tuple["WorkspaceColumn", ...] = ()


@dataclass(frozen=True)
class ResponseSource:
    id: str
    label: str


@dataclass(frozen=True)
class ResponseCell:
    """How one source drives one target: two property ids the session edits."""
    source: str
    gain: str
    power: str


@dataclass(frozen=True)
class ResponseTarget:
    id: str
    label: str
    description: str
    cells: tuple[ResponseCell, ...]
    range_property: str = ""           # the target's quiet/peak endpoints, if it has them


@dataclass(frozen=True)
class StudioResponse:
    """A provider-driven target x source response model (any count of either)."""
    sources: tuple[ResponseSource, ...]
    targets: tuple[ResponseTarget, ...]
    gain_bounds: tuple[float, float]
    power_bounds: tuple[float, float]
    timing_properties: tuple[str, ...] = ()
    timing_note: str = ""
    # (label, power) starting shapes for a source's transfer curve; they set only the power.
    curve_presets: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class StudioPreset:
    """A reversible starting point for a group: applied as one undoable edit of real values."""
    id: str
    label: str
    description: str = ""
    swatch: tuple[str, ...] = ()      # display colours for the tile


@dataclass(frozen=True)
class LifecycleSpec:
    """A birth -> sustain -> fade timeline over existing values (quiet/peak endpoints edited one at a time).

    ``total`` is the full lifetime (seconds); ``fade_share`` the share of it spent fading at the end;
    ``peel`` an optional delay before the object detaches/is fully born (seconds)."""
    group: str
    total: str
    fade_share: str = ""
    peel: str = ""
    label: str = ""


@dataclass(frozen=True)
class CardSpec:
    """A schematic preview card above a group's controls (a diagram of real values, never a render).

    ``kind`` is a shell diagram ("falloff", "reflection", "exposure"); ``roles`` maps the diagram's
    roles to property ids."""
    group: str
    kind: str
    roles: tuple[tuple[str, str], ...]
    title: str = ""
    # True: the mode renders this card (``StudioModeAdapter.card_preview``); the diagram is the fallback.
    rendered: bool = False


SHAPE_BLEND = "blend"        # a lane is a point: strengths interpolate between the lanes' positions
SHAPE_BANDS = "bands"        # a lane is a span: it owns the axis from its position up to the next lane's


@dataclass(frozen=True)
class ShapeLayout:
    """One layout of a shape instrument's lanes: where they sit ([[x, label], ...]) and how strong each is
    ({label: 0..1})."""
    notches: Path
    lanes: Path
    # What the layout is called where two are offered, and the words for the two ends of its axis.
    name: str = ""
    low: str = "Low"
    high: str = "High"
    # Drawn as the editable half (x = 0 at the centre) beside a ghost of its mirror image.
    mirrored: bool = False
    # ``StudioAction`` id prefixes (+ the lane's index): exchange a lane with the one before / after it.
    previous: str = ""
    next: str = ""


@dataclass(frozen=True)
class ShapeSpec:
    """The SHAPE instrument of one property, whose path holds the curve's nodes ([[x, y], ...] in 0..1).

    The framework owns the canvas and its gestures; every rule stays the mode's: values pass the schema's
    ``admit``, node add / remove and lane swaps are the adapter's ``structure_edit`` actions named here, and what the
    shape does is ``profile`` (the mode's production functions on the current values)."""
    property: str
    layouts: tuple[ShapeLayout, ...]
    # A stored boolean choosing the layout (False: ``layouts[0]``, True: ``layouts[1]``); None: one layout. The
    # instrument offers the choice itself, so the SWITCH property holding it is carried (``instrument_only``).
    layout_switch: Path | None = None
    node_limits: tuple[int, int] = (1, 5)
    lane_mode: str = SHAPE_BLEND
    # Leading lanes whose position the mode pins (their strength is still editable).
    pinned_lanes: int = 0
    value_label: str = "Height"
    # What a node and a lane are called in undo labels and on the canvas.
    node_noun: str = "Shape Node"
    lane_noun: str = "Lane"
    # ``StudioAction`` ids: add a node (in the widest gap), remove a node (prefix + its index).
    add: str = ""
    remove: str = ""
    # (values) -> {"bars": [[silhouette, driven], ...] left to right, "lanes": [[x, weight], ...] along the node
    # axis}: the preview under the curve, from the mode's production functions. None: no preview.
    profile: Callable[[Any], Any] | None = field(compare=False, repr=False, default=None)
    # Other keys ``profile`` reads (the instrument is re-shown when one of them changes).
    reads: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.layouts or (self.layout_switch is None) != (len(self.layouts) == 1):
            raise ValueError(f"Studio shape {self.property} needs one layout, or two with a layout switch")
        if self.lane_mode not in (SHAPE_BLEND, SHAPE_BANDS):
            raise ValueError(f"Studio shape {self.property} has an unknown lane mode {self.lane_mode!r}")
        if not 1 <= self.node_limits[0] <= self.node_limits[1]:
            raise ValueError(f"Studio shape {self.property} has inverted node limits")

    @property
    def paths(self) -> tuple[Path, ...]:
        """Every stored value the instrument edits besides its property's own nodes."""
        return tuple(path for layout in self.layouts for path in (layout.notches, layout.lanes))

    @property
    def keys(self) -> frozenset[str]:
        """Every settings key the instrument shows (its lanes, its layout switch and what its preview reads)."""
        switch = (self.layout_switch[0],) if self.layout_switch is not None else ()
        return frozenset((*(path[0] for path in self.paths), *switch, *self.reads))


@dataclass(frozen=True)
class StudioSchema:
    """A mode's complete editable surface."""

    mode_id: str
    title: str
    workspaces: tuple[Workspace, ...]
    properties: tuple[StudioProperty, ...]
    # The mode's canonical validator for one settings key: (key, candidate, previous) -> admitted.
    admit: Callable[[str, Any, Any], Any] = field(compare=False, repr=False, default=lambda _k, v, _p: v)
    response: StudioResponse | None = None
    # Live signal channels (names the evaluator measures) to trace beside an inspector group.
    group_traces: tuple[tuple[str, tuple[str, ...]], ...] = ()
    group_icons: tuple[tuple[str, str], ...] = ()      # (group, glyph) for inspector section headers
    object_noun: str = "Object"                         # e.g. "Add <noun>" in the scene list
    group_presets: tuple[tuple[str, tuple[StudioPreset, ...]], ...] = ()
    lifecycles: tuple[LifecycleSpec, ...] = ()
    cards: tuple[CardSpec, ...] = ()
    # Dependent edits the mode's Settings body makes alongside one (key, admitted value, current values) ->
    # {other key: value}: e.g. a finish choice writes Gloss and Specular, a manual Gloss edit marks the finish
    # Custom. Applied in the same undoable edit and admitted like any other value.
    follow: Callable[[str, Any, Any], dict] | None = field(compare=False, repr=False, default=None)
    # Structural edits offered under a group's rows: ((group, (StudioAction, ...)), ...).
    group_actions: tuple[tuple[str, tuple[StudioAction, ...]], ...] = ()
    # A row label that follows the current values (property, values) -> label, e.g. a list element whose meaning
    # moves with it; None: the property's own label.
    row_label: Callable[[StudioProperty, Any], str] | None = field(compare=False, repr=False, default=None)
    # The SHAPE instruments: one spec per SHAPE row (a SHAPE property without one only carries its value).
    shapes: tuple[ShapeSpec, ...] = ()
    # Immutable availability projections: raw pointer samples need only a set lookup.
    disabled_ids: frozenset[str] = field(init=False, compare=False, repr=False, default_factory=frozenset)
    _disabled_paths: tuple[Path, ...] = field(init=False, compare=False, repr=False, default=())

    def __post_init__(self) -> None:
        ids = [prop.id for prop in self.properties]
        if len(ids) != len(set(ids)):
            raise ValueError("Studio property ids must be unique")
        known = {workspace.id for workspace in self.workspaces}
        for prop in self.properties:
            if prop.workspace not in known:
                raise ValueError(f"Studio property {prop.id} names unknown workspace {prop.workspace}")
        carried = {prop.path[0] for prop in self.properties}
        by_id = {prop.id: prop for prop in self.properties}
        for spec in self.shapes:
            prop = by_id.get(spec.property)
            if prop is None or prop.instrument != SHAPE or prop.instrument_only:
                raise ValueError(f"Studio shape {spec.property} is not a SHAPE row of this schema")
            missing = sorted(key for key in spec.keys if key not in carried)
            if missing:
                raise ValueError(f"Studio shape {spec.property} edits values no property carries: {missing}")
        if len({spec.property for spec in self.shapes}) != len(self.shapes):
            raise ValueError("A Studio SHAPE row has one spec")
        rows = {prop.id for prop in self.properties if prop.instrument == SHAPE and not prop.instrument_only}
        if rows != {spec.property for spec in self.shapes}:
            raise ValueError("Every Studio SHAPE row needs its ShapeSpec")
        disabled = tuple(tuple(prop.path) for prop in self.properties if not prop.enabled)
        disabled += tuple(tuple(path) for spec in self.shapes if not by_id[spec.property].enabled
                          for path in spec.paths)
        object.__setattr__(self, "_disabled_paths", disabled)
        object.__setattr__(self, "disabled_ids", frozenset(prop.id for prop in self.properties if not prop.enabled))

    def shape(self, property_id: str) -> ShapeSpec | None:
        """The SHAPE instrument's spec of ``property_id``, or None."""
        return next((spec for spec in self.shapes if spec.property == property_id), None)

    def edits(self, path: Path) -> bool:
        """Whether ``path`` (a stored value or an element of one) is editable here: a property addresses it or an
        ancestor of it, or a SHAPE instrument edits it."""
        path = tuple(path)
        if self.unavailable(path):
            return False
        owners = [tuple(prop.path) for prop in self.properties]
        owners += [tuple(shape_path) for spec in self.shapes for shape_path in spec.paths]
        return any(path[:len(owner)] == owner for owner in owners)

    def unavailable(self, path: Path) -> bool:
        """A write overlaps an unavailable control, including a whole-value replacement of its element."""
        if not self._disabled_paths:
            return False
        path = tuple(path)
        return any(path[:len(owner)] == owner or owner[:len(path)] == path for owner in self._disabled_paths)

    def find(self, property_id: str) -> StudioProperty:
        for prop in self.properties:
            if prop.id == property_id:
                return prop
        raise KeyError(property_id)

    @property
    def keys(self) -> frozenset[str]:
        return frozenset(prop.path[0] for prop in self.properties)

    @property
    def condition_keys(self) -> frozenset[str]:
        """Every key that decides whether a property is shown or greyed out."""
        return frozenset(key for prop in self.properties
                         for key, _accepted in (*prop.when, *prop.when_any, *prop.enabled_when))


def _term_holds(values, key, accepted) -> bool | None:
    """Whether a condition's term holds on ``values``; None when they lack its key (it is then not judged)."""
    try:
        return values[key] in accepted
    except (KeyError, TypeError):
        return None


def condition_hidden(schema: StudioSchema, values) -> dict[str, bool]:
    """Property id -> True for every property whose condition fails on ``values`` (Settings' conditional rows).

    ``when``: every term must hold; ``when_any``: at least one."""
    def holds(key, accepted):
        return _term_holds(values, key, accepted)

    hidden = {}
    for prop in schema.properties:
        if any(holds(key, accepted) is False for key, accepted in prop.when):
            hidden[prop.id] = True
        elif prop.when_any:
            results = [holds(key, accepted) for key, accepted in prop.when_any]
            if False in results and True not in results and None not in results:
                hidden[prop.id] = True
    return hidden


def group_waiting(schema: StudioSchema, values, hidden: Mapping[str, bool]) -> dict[str, str]:
    """``"<workspace>/<group>"`` -> what it waits for, for every group whose rows are all hidden: its panel or header
    stands empty and says why."""
    shown, waiting, labels = set(), {}, None
    for prop in schema.properties:
        place = f"{prop.workspace}/{prop.group}"
        if not hidden.get(prop.id):
            shown.add(place)
            continue
        failed = next((term for term in (*prop.when, *prop.when_any) if _term_holds(values, *term) is False), None)
        if failed is not None and place not in waiting:
            labels = labels or {row.id: row for row in schema.properties}
            waiting[place] = _waits_for(labels.get(failed[0]), *failed)
    return {place: text for place, text in waiting.items() if place not in shown}


def condition_waiting(schema: StudioSchema, values) -> dict[str, str]:
    """Property id -> what it waits for, for every property greyed out on ``values`` (its ``enabled_when``)."""
    labels = None
    waiting = {}
    for prop in schema.properties:
        for key, accepted in prop.enabled_when:
            if _term_holds(values, key, accepted) is not False:
                continue
            labels = labels or {row.id: row for row in schema.properties}
            waiting[prop.id] = _waits_for(labels.get(key), key, accepted)
            break
    return waiting


def _waits_for(driver: StudioProperty | None, key: str, accepted) -> str:
    """"Works while Auto-Zoom is Follow Loudness or Follow Pulse."""
    shown = dict(zip(driver.choice_values, driver.choices)) if driver is not None and driver.choice_values else {}
    names = ["on" if value is True else "off" if value is False else str(shown.get(value, value)) for value in accepted]
    label = driver.label if driver is not None else key.replace("_", " ").title()
    return f"Works while {label} is {' or '.join(names)}."


# ------------------------------------------------------------------------------- spec -> Studio translator
def settings_label(text: str) -> str:
    """A Settings row label as a Studio label (its trailing colon dropped)."""
    return str(text).rstrip(":").strip()


def control_available(control) -> bool:
    """The spec's availability rule (a control's ``availability`` flag, resolved by
    ``spec_mode_builder.resolve_spec_reference``): unavailable controls remain visible but cannot be edited."""
    if not getattr(control, "availability", ()):
        return True
    from ui.tabs.media.spec_mode_builder import resolve_spec_reference
    return bool(resolve_spec_reference(control.availability[0]))


def control_unavailable_reason(spec, control) -> str:
    """Why ``control`` is shown greyed, or "": its availability flag is down, or this run cannot draw its effect
    (``visualizer_drawable``; ``Docs/Contracts.md``, "What this run can draw")."""
    if not control_available(control):
        return control.availability[1]
    from core.settings.visualizer_drawable import control_unmet_reason
    return control_unmet_reason(spec, control)


def _toggle_text(control) -> str:
    from core.settings.visualizer_mode_settings import Toggle
    return control.text if isinstance(control, Toggle) else ""


def control_label(control, prefix: str) -> str:
    """The row label: Settings' row label, else a checkbox's own words, else the key's words in Title Case."""
    return (settings_label(control.label) or settings_label(_toggle_text(control))
            or control.key[len(prefix):].replace("_", " ").title())


def control_tooltip(control, label: str) -> str:
    """The control's tooltip; a checkbox without one shows its own words unless they already are the row label."""
    if control.tooltip:
        return control.tooltip
    text = _toggle_text(control)
    return text if settings_label(text) not in ("", label) else ""


def slider_display(control) -> dict[str, Any]:
    """How a slider's (or range's) value box shows its stored value: as the control's own ``text`` says it. A percent is
    stored 0..1 and shown x100 with its sign; a display multiplier (Bubble's sizes, x1000) applies here too."""
    if control.percent:
        return {"decimals": 0, "units": "%", "shown_scale": 100.0}
    return {"decimals": 0 if control.integer else control.decimals, "units": control.suffix,
            "shown_scale": float(getattr(control, "display_multiplier", 1.0))}


def choice_entries(control) -> tuple[tuple[str, ...], tuple]:
    """(shown labels, stored values): Settings' friendly labels over the stored choices, an indexed choice's
    position, otherwise the choices themselves."""
    if control.labels:
        return tuple(control.labels), tuple(control.choices)
    if control.indexed:
        return tuple(str(choice) for choice in control.choices), tuple(range(len(control.choices)))
    return tuple(str(choice) for choice in control.choices), tuple(control.choices)


def _spelling(name: str) -> str:
    return name.replace("colour", "color")


def control_bucket(spec, control, prefix: str, owners: Mapping[str, str]) -> str:
    """The Settings bucket a control is edited in: its own, else that of the Custom row editing it (named in
    ``owners``, or the row of its name: ``render_mode`` writes ``spectrum_render_mode``); "" when none."""
    from core.settings.visualizer_mode_settings import Custom
    if control.bucket:
        return control.bucket
    rows = {entry.name: entry for entry in spec.entries if isinstance(entry, Custom) and entry.bucket}
    name = owners.get(control.key)
    if name is None:
        suffix = _spelling(control.key[len(prefix):])
        name = next((row for row in rows if _spelling(row) == suffix), "")
    row = rows.get(name)
    return row.bucket if row is not None else ""


def spec_properties(spec, prefix: str, *, buckets: Mapping[str, Any], fallback: str,
                    priority: Mapping[str, int] | None = None, icons: Mapping[str, str] | None = None,
                    own: Iterable[str] = (), owners: Mapping[str, str] | None = None,
                    places: Mapping[str, tuple[str, str]] | None = None,
                    conditions: Mapping[str, Mapping[str, tuple]] | None = None,
                    overrides: Mapping[str, Mapping[str, Any]] | None = None,
                    expand: Mapping[type, Callable[..., Iterable[StudioProperty]]] | None = None,
                    ) -> list[StudioProperty]:
    """Every Settings body control of ``spec`` as Studio properties, in registry order (the one translator).

    ``buckets`` maps a Settings bucket to its workspace (the group is the bucket's title) or to (workspace, group); a
    bucket it does not name lands in ``fallback`` under its own title, so a new bucket's controls still appear.
    ``priority`` (by key) and ``icons`` (by key suffix) order and mark the rows. ``own`` names the controls the mode
    builds itself (its view pose, its visual editors); unavailable controls retain disabled rows with their reason.
    ``owners`` names the Custom row editing a bucketless control (default: the row of its name); ``places`` puts a
    control in (workspace, group) by key. ``conditions`` adds Settings' hand-written ``when`` / ``when_any`` terms to
    the registry's; ``overrides`` replaces fields of the control's whole-value row (``label`` also titles its
    derived rows); ``expand`` builds the rows of a control type the mode owns: ``(control, label, common)`` ->
    properties, ``common`` holding workspace, group, tooltip, when, when_any, enabled_when, priority and icon.

    A control with no Settings owner, or of a type nobody builds, raises: no Settings control silently vanishes."""
    from core.settings.visualizer_mode_settings import Choice, Colour, Gradient, Range, Slider, Toggle
    priority, icons, owners = priority or {}, icons or {}, owners or {}
    places, conditions, overrides, expand = places or {}, conditions or {}, overrides or {}, expand or {}
    own = frozenset(own)
    titles = {bucket.key: bucket.title for bucket in spec.buckets}
    props: list[StudioProperty] = []
    for control in spec.body_controls:
        key = control.key
        if key in own:
            continue
        if key in places:
            workspace, group = places[key]
        else:
            bucket = control_bucket(spec, control, prefix, owners)
            if not bucket:
                raise KeyError(f"{key} has no Settings owner the Studio knows: give it a bucket or a Custom row, "
                               "place it, or build it as the mode's own row")
            target = buckets.get(bucket, fallback)
            workspace, group = (target, titles.get(bucket, bucket)) if isinstance(target, str) else target
        override = dict(overrides.get(key, {}))
        label = override.pop("label", None) or control_label(control, prefix)
        terms = conditions.get(key, {})
        reason = control_unavailable_reason(spec, control)
        enabled = not reason
        if reason:
            override.update(enabled=False, tooltip=reason)
        common = dict(workspace=workspace, group=group, enabled=enabled,
                      enabled_when=control_condition(control, "enabled_when"),
                      tooltip=reason or control_tooltip(control, label),
                      when=control_condition(control) + tuple(terms.get("when", ())),
                      when_any=tuple(terms.get("when_any", ())), priority=priority.get(key, 100),
                      icon=icons.get(key[len(prefix):], ""))
        build = next((build for kind, build in expand.items() if isinstance(control, kind)), None)
        if build is not None:
            props.extend(build(control, label, common))
            continue
        if isinstance(control, Gradient):
            # Dark / Light endpoints in normalized top-left coordinates.
            for index, (end, axis) in enumerate((("Dark", "X"), ("Dark", "Y"), ("Light", "X"), ("Light", "Y"))):
                props.append(StudioProperty(id=f"{key}.{index}", path=(key, index), label=f"{label} · {end} {axis}",
                                            instrument=SCALAR, minimum=0.0, maximum=1.0, decimals=2,
                                            **{**common, "priority": common["priority"] + index, "icon": ""}))
            continue
        if isinstance(control, (Range, Slider)):
            row = dict(instrument=RANGE if isinstance(control, Range) else SCALAR, minimum=control.low,
                       maximum=control.high, integer=control.integer, **slider_display(control))
        elif isinstance(control, Toggle):
            row = dict(instrument=SWITCH)
        elif isinstance(control, Choice):
            shown, stored = choice_entries(control)
            row = dict(instrument=CHOICE, choices=shown, choice_values=stored)
        elif isinstance(control, Colour):
            row = dict(instrument=COLOUR)
        else:
            raise TypeError(f"{key} is a {type(control).__name__} no Studio row builds: expand it or build it as the "
                            "mode's own row")
        props.append(StudioProperty(id=key, path=(key,), label=label, **{**common, **row, **override}))
        if isinstance(control, Colour) and control.alpha:
            props.append(StudioProperty(id=f"{key}.3", path=(key, 3), label=f"{label} Opacity", **ALPHA_ROW,
                                        **{**common, "icon": ""}))      # same priority: right after its colour
    return props


def place_groups(placed: dict[str, list[str]], props: Iterable[StudioProperty]) -> None:
    """Each property's group under its workspace in ``placed``, in first-appearance order."""
    for prop in props:
        groups = placed[prop.workspace]
        if prop.group not in groups:
            groups.append(prop.group)


__all__ = [
    "RESPONSE_PANEL", "WorkspaceColumn",
    "CardSpec", "GRADIENT", "LifecycleSpec", "StudioPreset",
    "ResponseCell", "ResponseSource", "ResponseTarget", "StudioResponse",
    "CHOICE", "COLOUR", "COUNT", "INSTRUMENTS", "RANGE", "SCALAR", "SHAPE", "SHAPE_BANDS", "SHAPE_BLEND",
    "SWITCH", "SceneObject", "ShapeLayout", "ShapeSpec", "StudioAction", "StudioProperty", "StudioSchema",
    "Workspace", "choice_entries", "condition_hidden", "condition_waiting", "control_available", "control_bucket",
    "control_condition", "control_label", "control_tooltip", "control_unavailable_reason", "place_groups",
    "settings_label", "slider_display", "spec_properties",
]
