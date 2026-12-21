"""Extruded Spectrum's Studio adapter (Rainbow Ghost included): schema, evaluator and fixtures.

Truthfulness: the Studio changes no Extruded Spectrum simulation, timing, engine or render code and re-implements
none of it.

* **Spectrum's step under the Extruded identity.** Extruded Spectrum reuses Spectrum's frame runtime and capture
  (``logical_frame_capture._capture_spectrum_family`` with ``extruded_spectrum_parameters``), so its bars are the
  beat engine's own processing on the process clock, exactly as Spectrum's are. It therefore uses the Spectrum
  family's recorded engine answers (``ui.studio.engine_answers``): the worker
  ``ui.studio.extruded_spectrum_recorded_inputs`` replays the source through the production offline replay out of
  process and records every answer the engine gave the step; the Studio runs the production step in process from
  those answers. Engine-owned values (the shape editor, Reactivity / Shape Floor / Falloff and the technical
  analysis: what the production source projection hands the engine) re-run the worker; everything else (depth,
  colouring, hue drift, finish, reflection, overflow, ghosts and Rainbow Ghost, smoothing, bar colours, the view)
  is the mode's own and replays exactly at once.
* **Display context.** The store's 3D Detail tier reaches the presentation as the display manager hands it, and
  Mirror Faces reflect the saver's own photograph (``ui.studio.environment``) through production's reflection rule.
* **Camera.** A free-orbit mode (not the framed camera: no lens, dolly or pan): viewport drags orbit the
  descriptor's live view pose (turn, tilt), a preview view saved only through the store's camera policy.
* The screensaver's own native route (``ui.studio.native_viewport``) draws the resulting ``VisualizerLogicalFrame``
  at the live card's presentation (Fill by default), its reflection settled as on a photograph already on screen.
"""
from __future__ import annotations

from functools import cache
from typing import Any, Callable, Mapping

from core.settings.visualizer_mode_settings import Custom, require_mode_settings
from ui.studio import engine_answers, framed, spectrum_shape
from ui.studio.registry import studio_title
from ui.studio.adapter import StudioCapabilities, StudioFixture, StudioModeAdapter
from ui.studio.engine_answers import EngineAnswerEvaluator, EngineAnswerMode
from ui.studio.pages import CURVE, Layout, Page, Panel
from ui.studio.schema import ALPHA_ROW, COLOUR, SCALAR, SWITCH, StudioProperty, StudioSchema
from ui.studio.spectrum_shape import ShapeKeys
from ui.studio.technical import TECHNICAL_GROUP, admit_technical, technical_properties

MODE = "extruded_spectrum"
PREFIX = "extruded_spectrum_"
EXTRUDED_SPECTRUM = EngineAnswerMode(MODE)
SHAPE = ShapeKeys(PREFIX)
BAR_COLOUR_GROUP = "Bar Colours"
VIEW_GROUP = "View"
LAYOUT = Layout(PREFIX, (
    Page("look", "Colour", "palette",
         "The bars' fill and border colours, the rainbow surface and its hue drift, and the falling peak ghosts.", (
        Panel(BAR_COLOUR_GROUP, "colour", "Fill, border and border opacity", (
            "bar_fill_color", "bar_border_color", "bar_border_opacity")),
        Panel("Rainbow", "gradient", "Rainbow surface and hue drift", ("colouring", "hue_drift")),
        Panel("Ghosts", "sparkle", "Falling peak trails", (
            "ghosting_enabled", "ghost_alpha", "ghost_decay", "rainbow_ghost")))),
    Page("shape", "Shape & Response", "wave",
         "Bar depth, the authored silhouette and its frequency lanes, how hard the music drives them, and the audio "
         "analysis feeding the bars.", (
        Panel("Shape", "bars", "Depth and silhouette", ("depth", "mirrored"), weight=CURVE),
        Panel("Response", "bolt", "Reactivity, falloff and smoothing", (
            "wave_amplitude", "profile_floor", "drop_speed", "visual_smoothing_enabled", "visual_smoothing",
            "solid_bar_hysteresis_enabled")),
        Panel(TECHNICAL_GROUP, "bars", "Live analysis feeding the bars"))),
    Page("effects", "3D & Shadow", "cube",
         "The bars' finish, mirror faces and floor reflection, the shadow they cast and the preview view.", (
        Panel("Finish", "material", "Gloss, mirror and reflection", (
            "gloss", "face_mirror", "reflection", "smooth_edges", "allow_overflow")),
        Panel("Cast Shadow", "floor", "Reach and strength", ("shadow_enabled", "shadow_reach", "shadow_strength")),
        Panel(VIEW_GROUP, "view", "What dragging the preview sets"))),
), fallback="effects")
_ROW_ICONS = {"bar_fill_color": "colour", "bar_border_color": "colour", "colouring": "gradient", "depth": "height",
              "mirrored": "wave", "wave_amplitude": "bolt", "drop_speed": "height", "gloss": "material",
              "face_mirror": "material", "reflection": "floor", "ghosting_enabled": "sparkle",
              "rainbow_ghost": "sparkle"}
_SMOOTHING = (
    ("visual_smoothing_enabled", "Smooth Sudden Bar Changes", SWITCH,
     "Interpolate bar heights on the existing visualizer tick. Audio analysis remains unchanged."),
    ("visual_smoothing", "Smoothing Strength", SCALAR,
     "Higher values soften one-tick spikes and drops more strongly."),
    ("solid_bar_hysteresis_enabled", "Stabilize Bar Heights", SWITCH,
     "Use the shared bar evaluator's hysteresis to suppress tiny height fluctuations."),
)


def _family_keys(family: str) -> dict[str, str]:
    from core.settings.visualizer_mode_registry import get_owned_mode_setting_keys
    return get_owned_mode_setting_keys(MODE, family)


@cache
def owned_keys() -> frozenset[str]:
    """Settings Extruded Spectrum's own step, capture or renderer reads (``EngineAnswerMode.owned_keys``)."""
    return EXTRUDED_SPECTRUM.owned_keys()


def engine_values(values: Mapping[str, Any]) -> dict:
    """The engine-owned subset of ``values`` (``tests/test_extruded_spectrum_studio.py`` proves both directions)."""
    return EXTRUDED_SPECTRUM.engine_values(values)


def engine_key(values: Mapping[str, Any]) -> str:
    return EXTRUDED_SPECTRUM.engine_key(values)


def structure_edit(action_id: str, values: Mapping[str, Any]):
    return spectrum_shape.structure_edit(SHAPE, action_id, values)


# ---------------------------------------------------------------------------------- schema
def build_schema() -> StudioSchema:
    spec = require_mode_settings(MODE)
    customs = {entry.name: entry for entry in spec.entries if isinstance(entry, Custom) and entry.bucket}
    view = framed.view_rows(framed.orbit_navigation(MODE), "effects", VIEW_GROUP)
    props = LAYOUT.rows(spec, icons=_ROW_ICONS, own={row.id for row in view})
    props.extend(view)

    def add(key_id: str, path: tuple, label: str, workspace: str, group: str, instrument: str, **extra) -> None:
        root = path[0]
        extra.setdefault("priority", LAYOUT.priority.get(root, 100))
        extra.setdefault("icon", _ROW_ICONS.get(root[len(PREFIX):], "") if len(path) == 1 else "")
        props.append(StudioProperty(id=key_id, path=path, label=label, workspace=workspace, group=group,
                                    instrument=instrument, **extra))

    # The smoothing row (Custom): Spectrum's own one-pole on the resolved bars and the solid-bar stabilization.
    smoothing = customs["smoothing"]
    for suffix, label, instrument, tooltip in _SMOOTHING:
        key = PREFIX + suffix
        if key not in smoothing.keys:
            raise KeyError(f"{key} is no longer a smoothing row key")
        extra = (dict(minimum=0.0, maximum=1.0, decimals=2, when=((PREFIX + "visual_smoothing_enabled", (True,)),))
                 if instrument == SCALAR else {})
        add(key, (key,), label, *LAYOUT.places[key], instrument, tooltip=tooltip, **extra)

    # The shared bar colours (Settings shows them on the mode's page; stored per mode).
    shared = _family_keys("shared_bar")
    for suffix, label in (("bar_fill_color", "Bar Fill Colour"), ("bar_border_color", "Bar Border Colour")):
        key = shared[suffix]
        add(key, (key,), label, *LAYOUT.places[key], COLOUR)
        add(f"{key}.3", (key, 3), f"{label} Opacity", *LAYOUT.places[key], **ALPHA_ROW, icon="",
            priority=LAYOUT.priority[key])
    border = shared["bar_border_opacity"]
    opacity = spec.control(border)                      # ranges from the spec's shared-family entries
    add(border, (border,), "Border Opacity", *LAYOUT.places[border], SCALAR, minimum=opacity.low,
        maximum=opacity.high, decimals=2, tooltip="Opacity of the bar edge lines.")

    # The shape (Custom): the layout switch and the shape instrument (curve nodes, frequency lanes and strengths).
    shape_spec = spectrum_shape.shape_properties(SHAPE, add, *LAYOUT.places[SHAPE.mirrored])

    technical = technical_properties(MODE, workspace=LAYOUT.workspace_of(TECHNICAL_GROUP))
    props.extend(prop for prop, _defn in technical.values())

    controls = {control.key: control for control in spec.controls}     # the shared bar family included
    switches = {PREFIX + suffix for suffix, _l, instrument, _t in _SMOOTHING if instrument == SWITCH}

    def admit(key: str, candidate: Any, previous: Any) -> Any:
        if key in technical:
            return admit_technical(technical[key], candidate, previous)
        if key in controls:
            return controls[key].admit(candidate, previous)
        shaped = spectrum_shape.admit_shape(SHAPE, key, candidate, previous)
        if shaped is not NotImplemented:
            return shaped
        if key == PREFIX + "visual_smoothing":
            return spectrum_shape.percent(candidate, previous)
        if key in switches:
            return bool(candidate)
        raise KeyError(f"{key} is not an Extruded Spectrum Studio value")

    return StudioSchema(MODE, studio_title(MODE), LAYOUT.workspaces(props), tuple(props), admit,
                        group_traces=(("Response", ("Level", "Peak")), ("Ghosts", ("Ghost",)), ("Shape", ("Level",))),
                        group_icons=tuple(LAYOUT.group_icons.items()), object_noun="Bar", shapes=(shape_spec,))



# ------------------------------------------------------------------------------- evaluator
class ExtrudedSpectrumStudioEvaluator(EngineAnswerEvaluator):
    """Extruded Spectrum's production step and capture, run in process from recorded engine answers
    (``engine_answers.EngineAnswerEvaluator``), with the photograph Mirror Faces reflect."""

    def __init__(self, loader: Callable | None = None) -> None:
        super().__init__(EXTRUDED_SPECTRUM, loader)


# --------------------------------------------------------------------------------- adapter
class ExtrudedSpectrumStudioAdapter(StudioModeAdapter):
    mode_id = MODE
    title = studio_title(MODE)

    def __init__(self) -> None:
        self._schema: StudioSchema | None = None

    def capabilities(self) -> StudioCapabilities:
        return StudioCapabilities(viewport=True, camera=True, handles=False, objects=False)

    def schema(self) -> StudioSchema:
        if self._schema is None:
            self._schema = build_schema()
        return self._schema

    def scene_objects(self, values: Mapping[str, Any]):
        return ()

    def structure_edit(self, action_id: str, values: Mapping[str, Any]):
        return structure_edit(action_id, values)

    def create_evaluator(self) -> ExtrudedSpectrumStudioEvaluator:
        return ExtrudedSpectrumStudioEvaluator()

    def navigation(self):
        return framed.orbit_navigation(MODE)

    def framings(self, card_extent, card_style=None):
        return framed.card_framings(card_extent, card_style)

    def default_framing(self) -> str:
        return "fill"           # the live card's world and scale, filling the viewport; Live Card is exact

    def default_fixture(self, evaluator) -> str | None:
        return "mid"

    def recorded_clips(self) -> tuple[StudioFixture, ...]:
        """The Studios' shared recorded music (the shipped clips first, then a checkout's recordings)."""
        from ui.studio.waveform_adapter import recordings_directory
        from ui.studio.waveform_recorded_inputs import studio_clips
        return studio_clips(recordings_directory())

    def start_clip_load(self, clip: StudioFixture, values: Mapping[str, Any], finished):
        """Analyse ``clip`` under ``values``' engine-owned settings out of process (cached per engine values)."""
        return engine_answers.start_clip_load(EXTRUDED_SPECTRUM, clip, values, finished)


__all__ = [
    "EXTRUDED_SPECTRUM", "ExtrudedSpectrumStudioAdapter", "ExtrudedSpectrumStudioEvaluator",
    "build_schema", "engine_key", "engine_values", "owned_keys", "structure_edit",
]
