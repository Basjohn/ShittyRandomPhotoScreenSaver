"""What a Settings session warms for its first Studio open (plan 13.2t), and nothing else.

The first Studio open in a process imported the Studio's modules and its mode's adapter on the GUI thread, then
derived its chrome theme, while the user waited (1.0-1.4 s of the open inside the saver's Settings session). The
Settings dialog runs ``studio_warm_up_steps`` from its idle queue after it is shown (``ui/settings_dialog.py``), one
short step per idle slice; nothing runs in a saver run without Settings. Each step does what the open would have done
first, the same way: it imports one module (a module already imported costs nothing) or derives a chrome theme once
(``ui/studio/theme.py`` keeps its last two derivations). Nothing user-visible changes; the open only stops waiting.

The modules are the Studio's shared ones, leaves first so each step imports little more than one module's own body
(what brings many others has the largest of them before it), and every mode's open path (each adapter
reads its recordings through ``waveform_adapter``, loads clips through ``waveform_recorded_inputs`` and replays through
``feature_replay`` and ``logical_frame_capture``); then the adapter module the registry names for the stored mode. A
module this list misses is imported by the open, as before.
"""
from __future__ import annotations

from importlib import import_module
from typing import Callable

#: The Studio's shared modules the first open imports, leaves first.
STUDIO_OPEN_MODULES: tuple[str, ...] = (
    "ui.studio.theme",
    "ui.studio.colour",
    "ui.studio.schema",
    "ui.studio.technical",
    "ui.studio.shape",
    "ui.studio.framed",
    "ui.studio.adapter",
    "ui.studio.transport",
    "ui.studio.clip_loop",
    "core.process.worker_lifetime",
    "ui.studio.replay_engine",
    "ui.studio.environment",
    "ui.studio.engine_answers",
    "ui.studio.session",
    "ui.studio.presence",
    "ui.studio.chrome",
    # What the native viewport's route brings with it, 148 modules: one step held the window for a quarter of a second.
    "numpy",
    "core.process.supervisor",
    "widgets.spotify_visualizer.audio_worker",
    "widgets.spotify_visualizer.render_state",
    "rendering.native.gpu_timing",
    "rendering.native.loader",
    "rendering.native.mode",
    "rendering.native.extruded_bubble_values",
    "rendering.native.extruded_spectrum_values",
    "rendering.quick.bootstrap",
    "widgets.spotify_visualizer.quick_display_visualizer_owner",
    "rendering.quick.visualizer.native_capture",
    "rendering.quick.visualizer.native_route",
    "ui.studio.native_viewport",
    "ui.studio.surface",
    "ui.studio.editor_bridge",
    "ui.studio.editor_controller",
    "ui.studio.controller",
    "ui.studio.settings_entry",
    "ui.studio.settings_link",
    "ui.studio.waveform_recorded_inputs",
    "core.waveform_ribbon_beads",
    "core.waveform_ribbon_scene",
    "core.waveform_ribbon_dynamics",
    "core.settings.visualizer_mode_settings",
    "ui.studio.waveform_adapter",
    "core.settings.models.visualizer",
    "widgets.spotify_visualizer.feature_replay",
    "widgets.spotify_visualizer.logical_frame_capture",
    # The Theme Studio's own (its preview's surfaces are imported in the preview's process, never here).
    "ui.studio.appearance.preview_protocol",
    "ui.studio.appearance.preview_link",
    "ui.studio.appearance.draft",
    "ui.studio.appearance.theme_files",
    "ui.studio.appearance.bridge",
    "ui.studio.appearance.controller",
    "ui.studio.appearance.surface",
    "ui.studio.appearance.settings_link",
)


def _import_step(name: str) -> Callable[[], bool]:
    def step() -> bool:
        import_module(name)
        return False
    return step


def _adapter_step(mode_id: str) -> Callable[[], bool]:
    def step() -> bool:
        from ui.studio.registry import studio_modes
        factory = next((entry.factory for entry in studio_modes() if entry.mode_id == mode_id), None)
        if factory is not None:
            import_module(factory.partition(":")[0])
        return False
    return step


def _derive_theme() -> bool:
    from ui.studio.theme import studio_theme
    studio_theme()
    return False


def _derive_fixed_theme() -> bool:
    """The Theme Studio's own."""
    from ui.studio.theme import fixed_studio_theme
    fixed_studio_theme()
    return False


def studio_warm_up_steps(mode_id: object) -> list[Callable[[], bool]]:
    """The idle steps that prepare the first Studio open of ``mode_id`` (the stored Visualizer mode).

    Each step returns False: it is done in one slice. Building the list imports nothing. A mode without a Studio
    adapter warms the shared modules and the theme only.
    """

    steps = [_import_step(name) for name in STUDIO_OPEN_MODULES]
    steps.append(_adapter_step(str(mode_id)))
    steps += [_derive_theme, _derive_fixed_theme]
    return steps


__all__ = ["STUDIO_OPEN_MODULES", "studio_warm_up_steps"]
