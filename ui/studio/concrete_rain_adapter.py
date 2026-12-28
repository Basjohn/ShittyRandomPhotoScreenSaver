"""Concrete Rain's Studio adapter: schema, evaluator and fixtures, on the shared framework.

Truthfulness: the Studio runs the production step and capture itself, from recorded engine answers
(``ui.studio.engine_answers``; worker ``ui.studio.concrete_rain_recorded_inputs``). Every ``concrete_rain_*`` setting is
the mode's own and replays at once; only the audio analysis re-runs the worker. The screensaver's own route draws the
frame. The street is drawn over many frames after the view or the wetness changed (``core.kept_street``): while paused,
the viewport offers the frame on screen again until the street is whole.
"""
from __future__ import annotations

from functools import cache
from typing import Any, Callable, Mapping

from core.settings.visualizer_mode_settings import SceneCameraPosition, require_mode_settings
from ui.studio import engine_answers, framed
from ui.studio.adapter import StudioCapabilities, StudioFixture, StudioModeAdapter
from ui.studio.concrete_rain_recorded_inputs import CONCRETE_RAIN
from ui.studio.engine_answers import EngineAnswerEvaluator, loudness_level
from ui.studio.pages import Layout, Page, Panel
from ui.studio.registry import studio_title
from ui.studio.schema import SCALAR, StudioProperty, StudioSchema
from ui.studio.technical import TECHNICAL_GROUP, admit_technical, technical_properties
from widgets.spotify_visualizer.concrete_rain_frame_runtime import strike_life

MODE = "concrete_rain"
PREFIX = "concrete_rain_"
VIEW_GROUP = "View"

LAYOUT = Layout(PREFIX, (
    Page("rain", "Rain", "flow",
         "How hard it rains, how the water answers the music, and the audio analysis feeding both.", (
        Panel("Rain", "flow", "The rain and what the passage adds", ("rain", "rain_reactivity", "splashes")),
        Panel("Water", "wave", "The water's skin, and what the music throws up from it",
              ("stir", "waves", "voice_ripples", "kick_size", "snare_size", "glitter", "surge")),
        Panel(TECHNICAL_GROUP, "bars", "Live analysis feeding the street"))),
    Page("street", "Street & Light", "sun",
         "The lamps and their pulse, the wet ground and the night air.", (
        Panel("Lamps", "colour", "How bright they are, and the colour of each",
              ("lamp_brightness", "street_lamp_color", "side_lamp_color", "far_lamp_color", "signal_light_color")),
        Panel("Pulse", "sun", "What the highest notes add to them", ("flares",)),
        Panel("Street", "floor", "Which street, its ground and its air", ("street", "wetness", "haze", "leaves", "leaf_drift", "grass")),
        Panel("Window", "view", "How bright the lit window is, how the beat turns the windows up, and whose shadow stands in one",
              ("window_brightness", "window_beat", "silhouette", "silhouette_rock")))),
    Page("camera", "Camera", "camera",
         "The camera's lens and place, and the view that dragging the preview sets.", (
        Panel("Camera", "camera", "Lens and position", ("camera_fov", "camera_position")),
        Panel(VIEW_GROUP, "view", "What dragging the preview sets"))),
), fallback="street")
_ROW_ICONS = {"rain": "flow", "rain_reactivity": "bolt", "stir": "wave", "kick_size": "bolt", "snare_size": "bolt",
              "waves": "wave", "voice_ripples": "wave", "glitter": "bolt", "surge": "flow", "flares": "sun", "lamp_brightness": "sun", "splashes": "flow", "street": "view", "wetness": "floor", "haze": "gradient", "leaves": "flow", "leaf_drift": "flow", "grass": "floor",
              "window_brightness": "sun", "window_beat": "sun", "silhouette": "view", "silhouette_rock": "wave", "camera_fov": "camera"}


@cache
def owned_keys() -> frozenset[str]:
    """Settings Concrete Rain's own step, capture or renderer reads (``EngineAnswerMode.owned_keys``)."""
    return CONCRETE_RAIN.owned_keys()


# ---------------------------------------------------------------------------------- schema
def _camera_position_rows(control, _label: str, common: dict) -> list[StudioProperty]:
    """Camera Position as one row per axis the framed camera lets the eye move along."""
    return [StudioProperty(id=f"{control.key}.{index}", path=(control.key, index), label=f"Camera {'XYZ'[index]}",
                           instrument=SCALAR, minimum=low, maximum=high, decimals=3,
                           **{**common, "priority": common["priority"] + index, "icon": ""})
            for index, low, high in framed.camera_position_axes(MODE)]


def build_schema() -> StudioSchema:
    spec = require_mode_settings(MODE)
    view = framed.view_rows(framed.camera_navigation(MODE, PREFIX), LAYOUT.workspace_of(VIEW_GROUP), VIEW_GROUP)
    props = LAYOUT.rows(spec, icons=_ROW_ICONS, own={row.id for row in view},
                        expand={SceneCameraPosition: _camera_position_rows})
    props.extend(view)
    technical = technical_properties(MODE, workspace=LAYOUT.workspace_of(TECHNICAL_GROUP))
    props.extend(prop for prop, _defn in technical.values())
    controls = {control.key: control for control in spec.controls}

    def admit(key: str, candidate: Any, previous: Any) -> Any:
        if key in technical:
            return admit_technical(technical[key], candidate, previous)
        if key in controls:
            return controls[key].admit(candidate, previous)
        raise KeyError(f"{key} is not a Concrete Rain Studio value")

    return StudioSchema(MODE, studio_title(MODE), LAYOUT.workspaces(props), tuple(props), admit,
                        group_traces=(("Rain", ("Loud", "Pour", "Glitter")), ("Water", ("Waves", "Voice", "Strikes")),
                                      ("Pulse", ("Pulse",)), ("Window", ("Windows",))),
                        group_icons=tuple(LAYOUT.group_icons.items()), object_noun="Street")


# ------------------------------------------------------------------------------- evaluator
class ConcreteRainStudioEvaluator(EngineAnswerEvaluator):
    """Concrete Rain's production step and capture, run in process from recorded engine answers."""

    timeline_measure = staticmethod(loudness_level)

    def __init__(self, loader: Callable | None = None) -> None:
        super().__init__(CONCRETE_RAIN, loader)

    def measurements(self) -> dict[str, dict[str, float]]:
        """Studio-only reads of the frame on screen: what the street hears, the newest of the road's waves, the freshest
        strike's fading rings, the brightest lamp's pulse and how far the beat turns the windows up."""
        frame = self._last
        if frame is None:
            return {"sources": {}, "targets": {}, "signals": {}}
        state = frame.mode_state
        rings = [size * max(0.0, 1.0 - age / strike_life(size))
                 for size, age in zip(map(abs, state.strikes[2::4]), state.strikes[3::4])]
        return {"sources": {}, "targets": {}, "signals": {
            "Loud": min(1.0, float(state.loud)), "Stir": float(state.stir), "Voice": float(state.voice), "Windows": float(state.window),
            "Glitter": float(state.glitter), "Waves": float(next(iter(state.past), 0.0)), "Pulse": max(state.flares, default=0.0),
            "Pour": min(1.0, float(state.runoff) + float(state.surge)), "Strikes": min(1.0, max(rings, default=0.0))}}


# --------------------------------------------------------------------------------- adapter
class ConcreteRainStudioAdapter(StudioModeAdapter):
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

    def create_evaluator(self) -> ConcreteRainStudioEvaluator:
        return ConcreteRainStudioEvaluator()

    def navigation(self):
        return framed.camera_navigation(MODE, PREFIX)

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
        return engine_answers.start_clip_load(CONCRETE_RAIN, clip, values, finished)


__all__ = ["CONCRETE_RAIN", "ConcreteRainStudioAdapter", "ConcreteRainStudioEvaluator", "build_schema", "owned_keys"]
