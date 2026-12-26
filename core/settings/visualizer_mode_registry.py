"""Shared visualizer mode contract metadata.

This module centralizes the stable mode identifiers and the UI/runtime wiring
metadata that had been duplicated across presets, WidgetsTab plumbing, and
tests. It is intentionally small: the goal is one source of truth for mode
identity and preset ownership without rebuilding the whole visualizer stack
around a giant generic schema.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache

from core.settings.sliced_roots import SlicedRoot

# The one switch of Extruded Spectrum's cast shadow: its controls' ``availability``, its pass and its reach read it.
# Off from R-128 until the operator named the shadow he wants (22 Dec 2026): flat on the floor behind the bars.
EXTRUDED_CAST_SHADOW_AVAILABLE = True


class VisualizerShellPolicy(str, Enum):
    """Retained chrome owned by the visualizer presentation root."""

    CARD = "card"
    FRAMELESS = "frameless"


class VisualizerClipPolicy(str, Enum):
    """Content clip resolved before a frame reaches the render thread."""

    CARD_INTERIOR = "card_interior"
    VIEWPORT_RECT = "viewport_rect"


@dataclass(frozen=True, slots=True)
class VisualizerModePresentationPolicy:
    shell_policy: VisualizerShellPolicy
    clip_policy: VisualizerClipPolicy
    viewport_resize_capable: bool
    # CUSTOM quarter-turn orientation is a presentation/layout capability.
    # Every mode except Sphere opts in; content orientation is independent of the internal camera orbit.
    content_rotation_capable: bool = False


_REFLOWING_CARDED_POLICY = VisualizerModePresentationPolicy(
    shell_policy=VisualizerShellPolicy.CARD,
    clip_policy=VisualizerClipPolicy.CARD_INTERIOR,
    # Carded modes recompute their domain from committed geometry
    # (Bubble via its baseline-relative logical domain), so every mode is
    # viewport-resize-capable. The deterministic G4 implementation is complete;
    # installed eyes-on acceptance is deferred until Quick is production
    # authoritative after H.
    viewport_resize_capable=True,
    content_rotation_capable=True,
)

#: The most ``VisualizerModeDescriptor.system_load`` can say.
MAX_SYSTEM_LOAD = 5


@dataclass(frozen=True)
class VisualizerModeDescriptor:
    mode_id: str
    display_name: str
    preset_slider_attr: str
    setting_prefixes: tuple[str, ...]
    presentation_policy: VisualizerModePresentationPolicy
    # Lazy wiring identity: import-path/name strings only. Holding these as
    # strings keeps this metadata module free of Qt/runtime imports; the actual
    # module is imported on demand by the owning caller
    # (quick_display_visualizer_owner for the frame runtime). This is the single
    # source of per-mode runtime wiring; the native route draws every mode.
    frame_runtime_module: str
    frame_runtime_class: str
    # How hard the mode works the computer, 1 (light) to ``MAX_SYSTEM_LOAD`` (very heavy): what the pill beside its name
    # shows (``ui/widgets/load_pill.py``), less one for each saving that is on (``estimated_system_load``). The column Load
    # of Docs/Reference/Benchmarks.md, "What each Visualizer costs": measured there first, never guessed.
    system_load: int
    # What the mode does while playback is paused (``widgets/spotify_visualizer/mode_capabilities.py``): True, its
    # motion comes from engine ticks; False, presentation gives it a resting scene that needs no source, and in playback
    # it shows nothing before its first fresh source.
    animates_while_paused: bool
    # The one sentence of its Settings page (``ui/tabs/media/spec_mode_builder.py``): its controls are in its Studio.
    settings_intro: str
    # Capture is lazy for the same reason as render/runtime wiring: importing a
    # disabled experiment must not instantiate or import its solver.
    capture_module: str = ""
    capture_factory: str = ""
    # What else its steps import when they first need it. ``logical_edges.start_logical_cadence`` loads these and the two
    # modules above before the cadence starts: a step that loads files stands still while the music plays on.
    first_step_modules: tuple[str, ...] = ()
    technical_controls: bool = True
    # None owns the complete shared technical API; a subset owns only settings
    # the mode consumes. Unused worker outputs are configured at resolution.
    technical_setting_suffixes: tuple[str, ...] | None = None
    analysis_notch_setting: str = ""
    # The mode draws one bar per analysis band: its Bar Count is the number of bars on screen and the shared Bar
    # Appearance (fill / border) colours those bars. Elsewhere Bar Count is only the analysis resolution (it still
    # moves the frame), so Settings and the Studio label it Analysis Bands (``technical_controls``).
    draws_bars: bool = False
    # Owned technical controls the mode's published frame provably never reads (measured by
    # ``tools/visualizer_replay/analysis_controls_audit.py``, which re-analyses recorded PCM through the production
    # DSP): Settings and the Studio do not offer them. Visibility only: the keys stay owned, stored, serialized and
    # preset-authorable, and a mode that starts reading one drops it from here. This is the one offered/hidden
    # mechanism (the Kick Lane Gain / Transient Pulse mode filters folded in here).
    technical_hidden_suffixes: tuple[str, ...] = ()
    # (feature id, the mode's recipe as the 3D Quality page states it) for each 3D quality feature the mode admits
    # (core/settings/scene3d_quality_features.py; Scene3D_Quality_Architecture 3.3): membership only, never the
    # feature's choices or policy. Its value is ``scene3d.<mode>_<feature>`` in the canonical defaults.
    quality_features: tuple[tuple[str, str], ...] = ()
    # Whether this mode participates in the shared per-mode Rainbow settings
    # contract. Experimental modes may deliberately omit that product surface;
    # callers must consult the descriptor rather than assume every mode owns
    # rainbow_enabled/rainbow_speed persisted keys.
    rainbow_controls: bool = True
    # Whether this mode owns the canonical per-mode shared bar appearance keys
    # (bar_fill_color / bar_border_color / bar_border_opacity). This is capability
    # metadata only: it never supplies values. Canonical defaults remain the sole
    # authority for persisted product values, and tests require descriptor/key
    # ownership to agree exactly.
    shared_bar_appearance: bool = True
    # Modes that do not own shared bar-appearance settings may explicitly
    # consume another canonical mode's persisted profile for internal runtime
    # mirrors. This is routing metadata only; it never supplies values.
    shared_bar_profile_mode: str = ""
    # Modes without their own technical controls may explicitly borrow one
    # canonical technical profile. Empty means the mode owns its own profile.
    technical_profile_mode: str = ""
    # A mode can reuse Spectrum's source/shaper implementation while owning the
    # corresponding persisted settings. These flags expose only controls that
    # the selected runtime actually consumes; they never create a second DSP
    # implementation or a live dependency on Spectrum's active preset.
    spectrum_shape_controls: bool = False
    spectrum_ghost_controls: bool = False
    # One transient bus, with a mode-owned input policy. Existing modes keep their accepted post-floor path.
    raw_musical_signals: bool = False
    # Another mode's settings that hear the fixed-scale body bands while above 0 (``feature_replay.hears_raw_bands``).
    raw_band_settings: tuple[str, ...] = ()
    # One-time persisted-input bridge for a mode that formerly borrowed its
    # source profile. The source preset is read only while missing owned keys
    # are promoted; runtime resolution remains wholly mode-local afterwards.
    profile_migration_source_mode: str = ""
    # Live borrowers resolve through the lender's active preset. A former RAW
    # borrower keeps False at its one-time migration boundary so promotion
    # preserves stored analysis values rather than selecting a curated preset.
    lender_preset_resolved: bool = True
    # A persistent world: it keeps presenting in playback while its reactive input waits for a current source.
    source_independent_scene: bool = False
    # The renderer draws the waveform's samples: only then are they captured, copied and synthesised while paused, a
    # reset waits for a fresh waveform, and the frame answers for the waveform's generation.
    draws_waveform_samples: bool = False
    # The frame answers for the engine's newest analysed frame; without it (and without samples) for the bars shown.
    reads_engine_frame: bool = False
    # Optional renderer-only overflow wiring. Empty means the mode can never
    # bypass the canonical local visualizer clip. This is capability/routing
    # metadata only; the boolean value itself remains a canonical persisted
    # product setting carried in the mode's immutable parameter snapshot.
    renderer_overflow_setting: str = ""
    # Whether Guided Setup offers the mode in the standard first-run mode chooser.
    # Keep False only for a registered mode whose product admission is not yet ready.
    guided_setup_offered: bool = True
    # 3D modes that expose an orbitable internal/free view name their (turn, tilt) presentation
    # settings here; W/A/S/D then orbit through widgets/spotify_visualizer/view_orbit.py. Turn's range is a full
    # circle (-1..1 but where a framed camera's ``yaw_span`` says otherwise) and wraps; ``view_orbit_steps`` is one key
    # event's (turn, tilt) step in setting units. Empty: the keys keep their ordinary meaning (any key exits).
    view_orbit_settings: tuple[str, ...] = ()
    view_orbit_steps: tuple[float, ...] = ()
    # Degrees one unit of (turn, tilt) stands for in a freeform mode, for readouts; a framed camera's spec says its own.
    view_orbit_degrees: tuple[float, ...] = ()
    # Framed camera (FC) policy, declared per mode (the camera code never branches on a mode id):
    # ``view_orbit_turn_wraps`` False clamps turn to its range (a landscape has no back to swing to);
    # ``view_orbit_inertia`` lets a released drag coast to a stop on the logical clock;
    # ``scene_pan_envelope`` (anchor x, anchor y, upper reference y, left, right), all screen-normalised, keeps a
    # framed scene's anchor between left and right and its anchor/upper reference reachable as pan and zoom change;
    # ``view_auto_rotate_settings`` names ([enabled toggle,] Auto Rotate After seconds, Auto Rotate Speed degrees/s)
    # presentation settings: after that long without camera input the view swivels gently round a full circle (turn
    # only), starting at once when a startup or mode/preset swap completes. A turn that does not wrap sweeps its range;
    # ``view_auto_rotate_width_setting`` names a setting (degrees to each side) that makes one that wraps sweep too.
    view_orbit_turn_wraps: bool = True
    view_orbit_inertia: bool = False
    scene_pan_envelope: tuple[float, ...] = ()
    view_auto_rotate_settings: tuple[str, ...] = ()
    view_auto_rotate_width_setting: str = ""
    # The standard framed physical camera (``core.settings.framed_camera``), as "module:SPEC": its declared pivot,
    # distances, pitch/yaw mapping and eye bounds. A mode with one gets keyboard flight, Camera Position, Camera
    # Field of View and reset from the shared camera; none of that code branches on a mode id.
    framed_camera: str = ""
    # Reset Camera for an orbiting mode WITHOUT a framed camera (checklist AC-11): "home" returns turn/tilt to the
    # preset's home (canonical, as freeform presets author no starting view) through the same R / card-glyph route,
    # with no physical camera, flight or lens; "none: <reason>" declines it. A framed camera is its own reset path.
    view_camera_reset: str = ""
    # Optional framed scene pose (scale, screen-normalized pan x/y). These
    # capabilities target the scene inside the card, never CUSTOM geometry.
    # Canonical presentation specs own the numeric ranges and defaults.
    scene_transform_settings: tuple[str, ...] = ()
    scene_scale_step: float = 1.1
    # The renderer offers ``prepare_step``: a mode or preset reveal stays hidden while it
    # compiles and allocates on the hidden frames (one spaced unit each), so first use never
    # costs a visible frame (``quick_display_visualizer_owner``, the native route).
    prepared_reveal: bool = False
    # A setting whose value above zero means the mode reflects the displayed wallpaper; its owner
    # then keeps a small copy of it in the mode's parameters (``widgets/spotify_visualizer/backdrop.py``).
    backdrop_setting: str = ""
    # CUSTOM geometry mechanics and persistence are deliberately separate.
    # ``geometry_kind`` selects the interaction/renderer contract (planar vs
    # freeform 3D). ``layout_profile`` selects the independently persisted stage
    # pose. Multiple modes may deliberately share one layout_profile when their
    # authored stage geometry is compatible; a new 3D mode must never inherit
    # another mode's pose merely because both use freeform_3d mechanics.
    geometry_kind: str = "planar"
    layout_profile: str = "planar"
    # Optional sole-logical-clock work, resolved once when this mode activates.
    # Keep lazy module/name strings here for the same import-dormancy reason as
    # frame runtimes and renderers.  The common logical tick calls only the
    # selected callable; it must never enumerate descriptor hooks per tick.
    logical_tick_hook_module: str = ""
    logical_tick_hook_factory: str = ""
    # Expanded Visualizer (plan 01, M1): whether the mode may take over its display as a display-wide viewport.
    # Capability metadata only, opted into per mode and never a Settings flag or preset field; the persisted user
    # intent is ``widgets.spotify_visualizer.expanded_display_requested``. Read it through
    # ``resolve_expanded_display_capable`` so a disabled, gated or unregistered mode can never force expansion.
    supports_expanded_display: bool = False
    # The graphics backends the core draws the mode on. A new mode is Vulkan only (``Docs/Guardrails.md``, Vulkan
    # first); the ones OpenGL draws too, as the fallback, say so. Where the mode cannot draw it is skipped and greyed
    # with its reason and no surface of it is created (``mode_unmet_reason``). Permanent: never a porting leftover.
    renderer_backends: tuple[str, ...] = ("vulkan",)
    # Device abilities the mode cannot draw without (``core.settings.graphics_abilities``, e.g. ``MESH_SHADERS``).
    needs: tuple[str, ...] = ()

    @property
    def preset_key(self) -> str:
        return f"preset_{self.mode_id}"


_ALL_DESCRIPTORS: tuple[VisualizerModeDescriptor, ...] = (
    VisualizerModeDescriptor(
        "spectrum",
        "Spectrum",
        "_spectrum_preset_slider",
        ("spectrum_",),
        _REFLOWING_CARDED_POLICY,
        frame_runtime_module="widgets.spotify_visualizer.spectrum_frame_runtime",
        frame_runtime_class="SpectrumFrameRuntime",
        system_load=1,
        animates_while_paused=False,
        settings_intro="The bars, their shape, colour and reactivity are all edited live in the Studio.",
        draws_bars=True,
        # Transient Pulse feeds only Bubble's pulse amplitude.
        technical_hidden_suffixes=("transient_pulse_gain",),
        # The original Spectrum owns its peak-ghost settings as well as the
        # Extruded family member. Without this capability, source-config
        # projection forces ghosting off before logical capture, even when
        # the authored Spectrum preset explicitly enables it.
        spectrum_ghost_controls=True,
        # Expanded Visualizer (operator, 7 Nov). Until its bar-count milestone (plan 01 M2b) the bars widen.
        supports_expanded_display=True,
        # N2.5: the native core draws it on Vulkan (rendering.quick.visualizer.native_route), at parity with the
        # Python renderer (rules (a), (b), (c), (e): Current_Plan.md item 8b).
        renderer_backends=("opengl", "vulkan"),
    ),
    VisualizerModeDescriptor(
        "oscilloscope",
        "Oscilloscope",
        "_osc_preset_slider",
        ("osc_", "oscilloscope_"),
        _REFLOWING_CARDED_POLICY,
        frame_runtime_module="widgets.spotify_visualizer.oscilloscope_frame_runtime",
        frame_runtime_class="OscilloscopeFrameRuntime",
        system_load=2,
        animates_while_paused=True,
        draws_waveform_samples=True,
        settings_intro="The trace, the beam and how it reacts are all edited live in the Studio.",
        # It draws the captured audio and reacts to musical onsets and loudness: it owns only the
        # analysis controls those depend on (Voxel Sphere's, without the transient clamp, which
        # touches only the transient lanes it no longer reads; its body: visualizer_mode_settings).
        technical_setting_suffixes=(
            "bar_count", "audio_block_size", "adaptive_sensitivity", "sensitivity",
            "dynamic_floor", "manual_floor", "input_gain",
        ),
        rainbow_controls=False,
        shared_bar_appearance=False,
        prepared_reveal=True,
        supports_expanded_display=True,                # Expanded Visualizer (operator, 7 Nov)
        # N5.1: the native core draws it on Vulkan as generic mode content, its Glow a program variant
        # (rendering.quick.visualizer.native_route, D12), accepted by the operator 21 Nov (Current_Plan.md item 8b).
        renderer_backends=("opengl", "vulkan"),
    ),
    VisualizerModeDescriptor(
        "bubble",
        "Bubble",
        "_bubble_preset_slider",
        ("bubble_",),
        _REFLOWING_CARDED_POLICY,
        frame_runtime_module="widgets.spotify_visualizer.bubble_frame_runtime",
        first_step_modules=("widgets.spotify_visualizer.bubble_simulation", "widgets.spotify_visualizer.bubble_ambient",
                            "widgets.spotify_visualizer.bubble_hero_occlusion",
                            "widgets.spotify_visualizer.bubble_ambient_geometry"),
        frame_runtime_class="BubbleFrameRuntime",
        system_load=3,
        animates_while_paused=True,
        reads_engine_frame=True,
        settings_intro="The bubbles, their motion, colour and reactivity are all edited live in the Studio.",
        logical_tick_hook_module="widgets.spotify_visualizer.tick_pipeline",
        logical_tick_hook_factory="dispatch_bubble_simulation",
        # No authored Spectrum shaping runs for Bubble, so the AGC and Output Lift stage after it is never reached; the
        # Spectrum-family kick lane is not its transient path.
        technical_hidden_suffixes=("agc_strength", "dynamic_range_enabled", "kick_lane_gain"),
        supports_expanded_display=True,                # Expanded Visualizer (operator, 7 Nov)
        # N5.1: the native core draws it on Vulkan as generic mode content with its ambient target and streams
        # (rendering.quick.visualizer.native_route, D12), at parity with the Python renderer (Current_Plan.md item 8b).
        renderer_backends=("opengl", "vulkan"),
    ),
    VisualizerModeDescriptor(
        "devcurve",
        "Spline Curve",
        "_devcurve_preset_slider",
        ("devcurve_",),
        _REFLOWING_CARDED_POLICY,
        frame_runtime_module="widgets.spotify_visualizer.devcurve_frame_runtime",
        frame_runtime_class="DevCurveFrameRuntime",
        system_load=2,
        animates_while_paused=True,
        settings_intro="Every layer's shape, colour and motion is edited live in the Studio.",
        logical_tick_hook_module="widgets.spotify_visualizer.tick_pipeline",
        logical_tick_hook_factory="dispatch_devcurve_field",
        # Same stage as Bubble: it reads the pre-AGC control lanes, never shaped bars, and neither the kick lane nor
        # Bubble's pulse.
        technical_hidden_suffixes=("agc_strength", "dynamic_range_enabled", "kick_lane_gain", "transient_pulse_gain"),
        supports_expanded_display=True,                # Expanded Visualizer (operator, 7 Nov)
        # N5.1: the native core draws it on Vulkan as generic mode content (rendering.quick.visualizer.native_route,
        # D12), at parity with the Python renderer (Current_Plan.md item 8b).
        renderer_backends=("opengl", "vulkan"),
    ),
    VisualizerModeDescriptor(
        "sphere",
        "Voxel Sphere",
        "_sphere_preset_slider",
        ("sphere_",),
        VisualizerModePresentationPolicy(
            shell_policy=VisualizerShellPolicy.FRAMELESS,
            clip_policy=VisualizerClipPolicy.VIEWPORT_RECT,
            viewport_resize_capable=True,
        ),
        frame_runtime_module="widgets.spotify_visualizer.sphere_frame_runtime",
        frame_runtime_class="SphereFrameRuntime",
        system_load=1,
        animates_while_paused=True,
        reads_engine_frame=True,
        settings_intro="The voxels, their finish, colour and reactivity are all edited live in the Studio.",
        capture_module="widgets.spotify_visualizer.sphere_capture",
        capture_factory="capture_sphere",
        technical_controls=True,
        technical_setting_suffixes=(
            "bar_count", "audio_block_size", "adaptive_sensitivity", "sensitivity",
            "dynamic_floor", "manual_floor", "input_gain", "transient_clamp",
        ),
        analysis_notch_setting="sphere_analysis_notch_positions",
        rainbow_controls=False,
        shared_bar_appearance=False,
        profile_migration_source_mode="spectrum",
        lender_preset_resolved=False,
        renderer_overflow_setting="sphere_allow_overflow",
        prepared_reveal=True,
        backdrop_setting="sphere_mirror",
        view_orbit_settings=("sphere_turn", "sphere_tilt"),
        view_orbit_steps=(2.0 / 180.0, 2.0 / 90.0),
        view_orbit_degrees=(180.0, 90.0),
        # Freeform (AC-11): coasts after a drag and wraps round the ball; Reset Camera returns to its home view.
        view_orbit_inertia=True,
        view_orbit_turn_wraps=True,
        view_camera_reset="home",
        geometry_kind="freeform_3d",
        layout_profile="3d:sphere",
        supports_expanded_display=True,
        # N5.3: the native core draws it on Vulkan as generic mode content (rendering.quick.visualizer.native_route,
        # D12), at parity with the Python renderer.
        renderer_backends=("opengl", "vulkan"),
    ),
    # The first Visualizer on the shared Scene3D foundation. It reuses Spectrum's frame
    # runtime implementation (bars, peaks, R-76 temporal treatment, the shape editor), while
    # owning its technical, bar, source-shaper and ghost profile. Frameless like Sphere (the 3D stands
    # over the wallpaper and may overflow its rectangle), reflowing with the viewport;
    # CUSTOM quarter-turn rotates its composition independently of the internal Turn/tilt orbit.
    VisualizerModeDescriptor(
        "extruded_spectrum",
        "Extruded Spectrum",
        "_extruded_spectrum_preset_slider",
        ("extruded_spectrum_",),
        VisualizerModePresentationPolicy(
            shell_policy=VisualizerShellPolicy.FRAMELESS,
            clip_policy=VisualizerClipPolicy.VIEWPORT_RECT,
            viewport_resize_capable=True,
            content_rotation_capable=True,
        ),
        frame_runtime_module="widgets.spotify_visualizer.spectrum_frame_runtime",
        frame_runtime_class="SpectrumFrameRuntime",
        system_load=1,
        animates_while_paused=False,
        settings_intro="The bars, their shape, finish and reactivity are all edited live in the Studio.",
        draws_bars=True,
        technical_controls=True,
        technical_hidden_suffixes=("transient_pulse_gain",),
        rainbow_controls=False,
        shared_bar_appearance=True,
        spectrum_shape_controls=True,
        spectrum_ghost_controls=True,
        profile_migration_source_mode="spectrum",
        renderer_overflow_setting="extruded_spectrum_allow_overflow",
        view_orbit_settings=("extruded_spectrum_turn", "extruded_spectrum_tilt"),
        view_orbit_steps=(2.0 / 180.0, 2.0 / 90.0),          # 2 degrees each way per key event
        view_orbit_degrees=(180.0, 90.0),
        # Freeform (AC-11): its own orbit policy, declared unchanged (no inertia; turn wraps); Reset Camera
        # returns to its home view.
        view_orbit_inertia=False,
        view_orbit_turn_wraps=True,
        view_camera_reset="home",
        prepared_reveal=True,
        backdrop_setting="extruded_spectrum_face_mirror",
        geometry_kind="freeform_3d",
        layout_profile="3d:extruded_spectrum",
        supports_expanded_display=True,
        # N5.3: the native core draws it on Vulkan as generic mode content with its box mesh, Mirror Faces' wallpaper
        # textures and its reach past the card (rendering.quick.visualizer.native_route; Current_Plan.md N5.3).
        renderer_backends=("opengl", "vulkan"),
    ),
    # A framed neon basin with an internal 3D view. Framed 3D uses the exact
    # shared planar/card CUSTOM geometry as framed 2D modes; only frameless 3D
    # owns a separate freeform stage profile. Camera pose remains mode-local.
    VisualizerModeDescriptor(
        "shockwave_grid",
        "Neon Lake",
        "_shockwave_grid_preset_slider",
        ("shockwave_grid_",),
        VisualizerModePresentationPolicy(
            shell_policy=VisualizerShellPolicy.CARD,
            clip_policy=VisualizerClipPolicy.CARD_INTERIOR,
            viewport_resize_capable=True,
            content_rotation_capable=True,
        ),
        frame_runtime_module="widgets.spotify_visualizer.shockwave_frame_runtime",
        frame_runtime_class="ShockwaveGridFrameRuntime",
        system_load=4,
        animates_while_paused=False,
        settings_intro="Shape the terrain, water, sky, light, camera and reactivity live in the Studio.",
        technical_controls=True,
        # Its kick-lane onset waves read Kick Lane Gain (offered); Transient Pulse feeds only Bubble.
        technical_hidden_suffixes=("transient_pulse_gain",),
        rainbow_controls=False,
        shared_bar_appearance=False,
        spectrum_shape_controls=True,
        profile_migration_source_mode="spectrum",
        raw_band_settings=("shockwave_grid_water_swell",),
        view_orbit_settings=("shockwave_grid_turn", "shockwave_grid_tilt"),
        view_orbit_steps=(2.0 / 180.0, 2.0 / 90.0),
        # A landscape: no wrapping through its back/underside. The shared physical camera's eye bounds keep it
        # out of the land and water, so pan only needs a loose composition envelope.
        view_orbit_turn_wraps=False,
        scene_pan_envelope=(0.50, 0.50, 0.50, -0.50, 1.50),
        framed_camera="core.settings.neon_lake_camera:SPEC",
        # Auto Rotate sweeps a landscape back and forth across its turn range (it never circles).
        view_auto_rotate_settings=("shockwave_grid_auto_rotate", "shockwave_grid_auto_rotate_after",
                                   "shockwave_grid_auto_rotate_speed"),
        scene_transform_settings=("shockwave_grid_scene_scale", "shockwave_grid_scene_pan_x", "shockwave_grid_scene_pan_y"),
        prepared_reveal=True,
        geometry_kind="planar",
        layout_profile="planar",
        supports_expanded_display=True,                # Expanded Visualizer (operator, 7 Nov)
        # N5.5: the native core draws it on Vulkan as generic mode content with its float terrain textures, instanced
        # marks and the shafts composite (rendering.quick.visualizer.native_route; Current_Plan.md N5.5).
        renderer_backends=("opengl", "vulkan"),
    ),
    # Its own mode (not original Bubble): a framed underwater volume of traced glass bubbles with its own simulation
    # (``extruded_bubble_simulation``), Settings and presets. Offered since 2026-10-18 (operator) for its physical
    # acceptance on real displays (EB5).
    VisualizerModeDescriptor(
        "extruded_bubble",
        "Extruded Bubble",
        "_extruded_bubble_preset_slider",
        ("extruded_bubble_",),
        VisualizerModePresentationPolicy(
            shell_policy=VisualizerShellPolicy.CARD,
            clip_policy=VisualizerClipPolicy.CARD_INTERIOR,
            viewport_resize_capable=True,
            content_rotation_capable=True,
        ),
        frame_runtime_module="widgets.spotify_visualizer.extruded_bubble_frame_runtime",
        first_step_modules=("rendering.native.extruded_bubble_shelf", "rendering.gl_programs.extruded_bubble_shelf",
                            "rendering.gl_programs.extruded_bubble_ice_lumps", "rendering.quick.visualizer.implementation_values"),
        frame_runtime_class="ExtrudedBubbleFrameRuntime",
        system_load=5,
        animates_while_paused=True,
        settings_intro="The light, the bubbles, the water and the camera are all edited live in the Studio.",
        # It reads the passage intensity and onsets on the fixed real-music scale; it owns only the analysis
        # settings those depend on.
        technical_setting_suffixes=(
            "bar_count", "audio_block_size", "adaptive_sensitivity", "sensitivity",
            "dynamic_floor", "manual_floor", "input_gain",
        ),
        rainbow_controls=False,
        shared_bar_appearance=False,
        view_orbit_settings=("extruded_bubble_turn", "extruded_bubble_tilt"),
        view_orbit_steps=(2.0 / 180.0, 2.0 / 90.0),
        view_auto_rotate_settings=("extruded_bubble_auto_rotate", "extruded_bubble_auto_rotate_after",
                                   "extruded_bubble_auto_rotate_speed"),
        framed_camera="core.settings.extruded_bubble_camera:SPEC",
        quality_features=(('vrs', 'the light shafts shaded in 2x2 blocks, the backdrop and the rock two pixels'
                                  ' wide; the glass, kelp leaves and stems, specks and trails at full rate'),
                          ('render_method', 'DLSS or FSR: the opaque scene (kelp, backdrop, terrain) drawn at two thirds'
                                            ' and upscaled; the specks, glass and near layer at full size'),
                          ('dlss_model', 'what brings the opaque scene to the full size')),
        # A volume, not a landscape: pan keeps its centre in view at every zoom.
        scene_pan_envelope=(0.50, 0.50, 0.50, 0.15, 0.85),
        scene_transform_settings=("extruded_bubble_scene_scale", "extruded_bubble_scene_pan_x",
                                  "extruded_bubble_scene_pan_y"),
        prepared_reveal=True,
        geometry_kind="planar",
        layout_profile="planar",
        # The first mode admitted to the Expanded Visualizer (plan 01).
        supports_expanded_display=True,
        # N5.6: the native core draws it on Vulkan as generic mode content with its drift compute and D3 geometry
        # arena (rendering.quick.visualizer.native_route), at parity with the Python renderer (Current_Plan.md N5.6).
        renderer_backends=("opengl", "vulkan"),
    ),
    VisualizerModeDescriptor(
        'waveform_ribbon','Waveform Ribbon','_waveform_ribbon_preset_slider',('waveform_ribbon_',),
        VisualizerModePresentationPolicy(shell_policy=VisualizerShellPolicy.CARD,
            clip_policy=VisualizerClipPolicy.CARD_INTERIOR,viewport_resize_capable=True,content_rotation_capable=True),
        frame_runtime_module='widgets.spotify_visualizer.waveform_ribbon_frame_runtime',
        first_step_modules=("widgets.spotify_visualizer.waveform_ribbon_parameters", "numpy.random"),
        frame_runtime_class='WaveformRibbonFrameRuntime',
        system_load=5,
        animates_while_paused=True,
        source_independent_scene=True, reads_engine_frame=True,
        settings_intro="Shape, colour, reactivity and the world of the Waveform are all edited live in the Studio.",
        capture_module='widgets.spotify_visualizer.waveform_ribbon_capture',capture_factory='capture_waveform_ribbon',
        # Raw musical signals: every lane it reads (fixed-scale body bands, the bus's onsets, level and intensity) sits
        # ahead of the sensitivity and noise-floor stage, so it owns only the analysis settings that reach its frame.
        # Use Recommended Sensitivity, Sensitivity, Dynamic Noise Floor and Noise Floor Baseline never did (measured
        # on PCM through the production DSP): retired 8 Nov 2026 (visualizer_retired_modes), not hidden. Input Gain
        # is what scales what the ribbon hears.
        technical_setting_suffixes=('bar_count','audio_block_size','input_gain'),
        rainbow_controls=False,shared_bar_appearance=False,
        raw_musical_signals=True,
        # VRS (Native_Core_Vulkan_Performance_Research 6.2): the floor's ripples run along the rows, so it shades two pixels wide.
        quality_features=(('vrs', 'the floor shaded two pixels wide; ribbons, beads and sparks at full rate'),),
        view_orbit_settings=('waveform_ribbon_turn','waveform_ribbon_tilt'),
        view_orbit_steps=(2./35.,2./90.),view_orbit_inertia=True,view_orbit_turn_wraps=True,   # a turn unit is 35 degrees
        view_auto_rotate_settings=('waveform_ribbon_auto_rotate','waveform_ribbon_auto_rotate_after','waveform_ribbon_auto_rotate_speed'),
        view_auto_rotate_width_setting='waveform_ribbon_auto_rotate_width',
        framed_camera='core.waveform_ribbon_scene:SPEC',
        scene_pan_envelope=(.5,.5,.5,.15,.85),
        scene_transform_settings=('waveform_ribbon_scene_scale','waveform_ribbon_scene_pan_x','waveform_ribbon_scene_pan_y'),
        prepared_reveal=True,geometry_kind='planar',layout_profile='planar',
        # Expanded Visualizer (operator, 7 Nov): capable with no perf gate on the flag; its full-display figures are
        # recorded at plan 01 M6 (already over budget under game load at the card).
        supports_expanded_display=True,
        # N5.4: the native core draws it on Vulkan (rendering.quick.visualizer.native_route), at parity with the
        # Python renderer (rules (a) and (b); layer T waits for Display 1).
        renderer_backends=("opengl", "vulkan"),
    ),
    # Concrete Rain (Docs/Tasks/Design/Concrete_Rain.md), native only: a night street marched once, its water drawn every
    # frame. Its kept street asks for compute and storage images, so it is a Vulkan mode (the default backends).
    VisualizerModeDescriptor(
        "concrete_rain",
        "Concrete Rain",
        "_concrete_rain_preset_slider",
        ("concrete_rain_",),
        _REFLOWING_CARDED_POLICY,
        frame_runtime_module="widgets.spotify_visualizer.concrete_rain_frame_runtime",
        frame_runtime_class="ConcreteRainFrameRuntime",
        system_load=5,
        animates_while_paused=True,
        source_independent_scene=True, reads_engine_frame=True,
        settings_intro="The rain, the light, the wet street and the camera are all edited live in the Studio.",
        capture_module="widgets.spotify_visualizer.concrete_rain_capture",
        capture_factory="capture_concrete_rain",
        # It reads the passage, the fixed-scale body bands and the bus's onsets, all ahead of the sensitivity and
        # noise-floor stage, as Waveform does.
        technical_setting_suffixes=("bar_count", "audio_block_size", "input_gain"),
        rainbow_controls=False,
        shared_bar_appearance=False,
        raw_musical_signals=True,
        view_orbit_settings=("concrete_rain_turn", "concrete_rain_tilt"),
        view_orbit_steps=(0.1, 0.05),          # a degree and half a degree (``concrete_rain_camera.UNIT_DEG``)
        view_orbit_turn_wraps=False,
        framed_camera="core.settings.concrete_rain_camera:SPEC",
        quality_features=(('vrs', 'the street and its water shaded two pixels wide; what is near and dry, leaves, falling'
                                  ' and thrown water at full rate'),
                          ('render_method', 'DLSS or FSR: the street with the water on it drawn at two thirds and'
                                            ' upscaled; leaves, falling and thrown water at full size'),
                          ('dlss_model', 'what brings the street and its water to the full size')),
        # The pan's envelope is ``concrete_rain_camera.PAN_LIMIT`` to each side.
        scene_pan_envelope=(0.5, 0.5, 0.5, 0.4, 0.6),
        scene_transform_settings=("concrete_rain_scene_scale", "concrete_rain_scene_pan_x", "concrete_rain_scene_pan_y"),
        prepared_reveal=True,
        geometry_kind="planar",
        layout_profile="planar",
        supports_expanded_display=True,
    ),
)

# Registered modes not yet offered: never selectable, cycled, shown in Guided Setup or the 3D Quality tab, and given no
# runtime work. A gate opens in code at its acceptance, never through an environment flag.
# (Retired modes are not gated here: they leave the registry and their saved state migrates through
# ``core.settings.visualizer_retired_modes``.)
_GATED_MODES: dict[str, callable] = {}

def _active_descriptors() -> tuple[VisualizerModeDescriptor, ...]:
    return tuple(d for d in _ALL_DESCRIPTORS if d.mode_id not in _GATED_MODES or _GATED_MODES[d.mode_id]())


VISUALIZER_MODE_IDS: tuple[str, ...] = tuple(d.mode_id for d in _ALL_DESCRIPTORS)
# Framed modes whose pan is bounded by a declared envelope (scale, pan x, pan y transform settings).
SCENE_PAN_ENVELOPE_DESCRIPTORS: tuple[VisualizerModeDescriptor, ...] = tuple(
    d for d in _ALL_DESCRIPTORS if d.scene_pan_envelope and len(d.scene_transform_settings) == 3)


def iter_visualizer_mode_descriptors() -> tuple[VisualizerModeDescriptor, ...]:
    """Return only the currently active (non-gated) mode descriptors."""
    return _active_descriptors()


def iter_all_visualizer_mode_descriptors() -> tuple[VisualizerModeDescriptor, ...]:
    """Return every registered canonical mode descriptor, gated or not.

    Schema/default/renderer-registration authority uses this (every canonical
    mode has a renderer/runtime regardless of enable-state); runtime *selection*
    and cycling use :func:`iter_visualizer_mode_descriptors` instead.
    """
    return _ALL_DESCRIPTORS


def get_visualizer_mode_descriptor(mode_id: str) -> VisualizerModeDescriptor:
    """Look up by mode_id.  Searches ALL modes (including gated) so
    settings plumbing never crashes on a stored gated-off mode."""
    for descriptor in _ALL_DESCRIPTORS:
        if descriptor.mode_id == mode_id:
            return descriptor
    raise KeyError(f"Unknown visualizer mode: {mode_id}")


_VISUALIZER_GEOMETRY_KINDS = frozenset(("planar", "freeform_3d"))
_LEGACY_VISUALIZER_LAYOUT_PROFILES = frozenset(("default", "freeform_3d"))


def get_visualizer_geometry_kind(mode_id: str) -> str:
    """Return the descriptor-owned CUSTOM geometry mechanics for *mode_id*."""

    descriptor = get_visualizer_mode_descriptor(mode_id)
    kind = str(descriptor.geometry_kind).strip().lower()
    if kind not in _VISUALIZER_GEOMETRY_KINDS:
        raise ValueError(
            f"visualizer mode {descriptor.mode_id!r} has invalid geometry kind {kind!r}"
        )
    return kind


def get_visualizer_view_pose_keys(mode_id: str) -> tuple[str, ...]:
    """The one mode-owned persistent live pose, separate from preset artwork.

    View authoring persists in the live mode-scoped visualizer settings, never
    inside curated or Custom artwork snapshots or CUSTOM stage rectangles.
    Optional camera-preset starting_view metadata may seed these same keys once.
    """
    descriptor = get_visualizer_mode_descriptor(mode_id)
    return tuple((*descriptor.view_orbit_settings, *descriptor.scene_transform_settings))


def visualizer_camera_reset_path(mode_id: str) -> str:
    """How an orbiting mode's Reset Camera works: "framed" (the shared physical camera's home, lens and position),
    "home" (turn/tilt to the preset home, no physical camera), "none: <reason>", or "" for a mode that does not
    orbit. One answer for the R key, the card glyph and the registry contract test."""
    descriptor = get_visualizer_mode_descriptor(mode_id)
    if not descriptor.view_orbit_settings:
        return ""
    if descriptor.framed_camera:
        return "framed"
    return descriptor.view_camera_reset


def visualizer_camera_reset_offered(mode_id: str) -> bool:
    return visualizer_camera_reset_path(mode_id) in ("framed", "home")


def get_visualizer_layout_profile(mode_id: str) -> str:
    """Return the descriptor-owned persisted CUSTOM stage profile for *mode_id*.

    This is intentionally independent from ``geometry_kind``.  A profile is a
    stable compatibility-group ID, not a renderer family.  Legacy ``default``
    and ``freeform_3d`` records are interpretation-only inputs and are forbidden
    as new descriptor-owned profile IDs.
    """

    descriptor = get_visualizer_mode_descriptor(mode_id)
    profile = str(descriptor.layout_profile).strip().lower()
    if not profile or profile in _LEGACY_VISUALIZER_LAYOUT_PROFILES:
        raise ValueError(
            f"visualizer mode {descriptor.mode_id!r} has invalid layout profile {profile!r}"
        )
    if get_visualizer_geometry_kind(mode_id) == "planar" and profile != "planar":
        # Every framed/card Visualizer deliberately shares one planar
        # compatibility profile, including framed 3D modes. If that product
        # decision changes, relax this assertion with an explicit migration
        # rather than accidentally fragmenting framed geometry state.
        raise ValueError(
            f"planar visualizer mode {descriptor.mode_id!r} must use layout profile 'planar'"
        )
    return profile


def load_mode_logical_tick_hook(mode_id: str):
    """Resolve one mode's optional sole-clock hook at activation.

    The descriptor owns the wiring as lazy strings.  The hot logical path keeps
    the returned callable on the active controller, so registry growth cannot
    add a common-tick branch, import, or call for unrelated modes.
    """

    from importlib import import_module

    descriptor = get_visualizer_mode_descriptor(mode_id)
    module_name = descriptor.logical_tick_hook_module
    factory_name = descriptor.logical_tick_hook_factory
    if not module_name and not factory_name:
        return None
    if not module_name or not factory_name:
        raise ValueError(
            f"visualizer mode {descriptor.mode_id!r} has incomplete logical hook wiring"
        )
    hook = getattr(import_module(module_name), factory_name)
    if not callable(hook):
        raise TypeError(
            f"visualizer mode {descriptor.mode_id!r} logical hook is not callable"
        )
    return hook



def is_framed_visualizer_layout_profile(profile: str) -> bool:
    """Return whether a *distinct* layout profile implies legacy framed-3D mechanics.

    Canonical framed 3D modes now share ``planar`` with framed 2D, so the shared
    profile must never manufacture special resize rules. The camera descriptor
    remains independent from CUSTOM geometry.
    """
    normalized = str(profile or "").strip().lower()
    if normalized == "planar":
        return False
    return any(
        descriptor.layout_profile == normalized and bool(descriptor.framed_camera)
        for descriptor in _ALL_DESCRIPTORS
    )


def get_technical_profile_mode(mode_id: str) -> str:
    """Return the canonical technical/DSP profile backing ``mode_id``.

    Experimental/presentation modes may intentionally expose no technical
    controls while still requiring a deterministic BeatEngine profile.  The
    descriptor owns that relationship so runtime/settings callers never add a
    mode-specific fallback branch.
    """

    descriptor = get_visualizer_mode_descriptor(mode_id)
    profile = str(descriptor.technical_profile_mode or descriptor.mode_id).strip().lower()
    if not profile:
        raise ValueError(f"visualizer mode {mode_id!r} has no technical profile")
    return profile




def get_profile_lender_modes(mode_id: str) -> tuple[str, ...]:
    """The other modes whose settings ``mode_id`` borrows, each to be resolved through the
    lender's own active preset (empty for a mode that owns its profiles)."""

    descriptor = get_visualizer_mode_descriptor(mode_id)
    if not descriptor.lender_preset_resolved:
        return ()
    lenders: list[str] = []
    for lender in (descriptor.technical_profile_mode, descriptor.shared_bar_profile_mode):
        lender = str(lender or "").strip().lower()
        if lender and lender != descriptor.mode_id and lender not in lenders:
            lenders.append(lender)
    return tuple(lenders)


SPECTRUM_ANALYSIS_SPLIT_KEYS: tuple[str, ...] = (
    "spectrum_mirrored",
    "spectrum_notch_positions_mirrored",
    "spectrum_notch_positions_linear",
)


def mode_reads_spectrum_analysis_split(mode_id: str) -> bool:
    """Whether ``mode_id``'s FFT analysis zones are Spectrum's stored split (``SPECTRUM_ANALYSIS_SPLIT_KEYS``): a mode
    with neither a Spectrum shaper of its own nor its own analysis notches (Sphere's). The one owner of that rule for
    the activation's borrowed keys and ``widgets.spotify_visualizer.source_config_applier``."""

    descriptor = get_visualizer_mode_descriptor(mode_id)
    owns_spectrum_shaper = descriptor.mode_id == "spectrum" or bool(descriptor.spectrum_shape_controls)
    return not owns_spectrum_shaper and not descriptor.analysis_notch_setting


def get_borrowed_setting_keys(mode_id: str) -> tuple[str, ...]:
    """The stored keys of another mode's slice that ``mode_id``'s activation reads without borrowing that mode's
    profile. The stored values, not ones resolved through Spectrum's preset (Spectrum is no lender):
    - the Spectrum transient lane's mix, which the one shared BeatEngine carries for a mode with no technical suffixes
      of its own (``widgets.spotify_visualizer.technical_config``);
    - Spectrum's analysis split (``mode_reads_spectrum_analysis_split``), the FFT zone boundaries of a mode that has
      none of its own (``widgets.spotify_visualizer.source_config_applier``)."""

    descriptor = get_visualizer_mode_descriptor(mode_id)
    keys: list[str] = []
    if not (descriptor.mode_id in ("spectrum", "extruded_spectrum")
            or descriptor.technical_setting_suffixes is not None):
        keys.append("spectrum_lane_transient_mix")
    if mode_reads_spectrum_analysis_split(descriptor.mode_id):
        keys.extend(SPECTRUM_ANALYSIS_SPLIT_KEYS)
    return tuple(keys)


_MODE_SETTING_FAMILY_SUFFIXES: dict[str, tuple[str, ...]] = {
    "rainbow": ("rainbow_enabled", "rainbow_speed"),
    "shared_bar": ("bar_fill_color", "bar_border_color", "bar_border_opacity"),
}


def mode_owns_setting_family(mode_id: str, family: str) -> bool:
    """Return whether ``mode_id`` owns persisted keys for ``family``.

    This is capability metadata only. Persisted values remain owned by the
    canonical defaults/schema/SettingsManager authority.
    """

    descriptor = get_visualizer_mode_descriptor(mode_id)
    if family == "technical":
        return bool(descriptor.technical_controls)
    if family == "rainbow":
        return bool(descriptor.rainbow_controls)
    if family == "shared_bar":
        return bool(descriptor.shared_bar_appearance)
    raise KeyError(f"Unknown visualizer setting family: {family!r}")


def get_owned_mode_setting_keys(mode_id: str, family: str) -> dict[str, str]:
    """Return canonical persisted keys owned directly by ``mode_id``.

    Non-owning modes return an empty mapping. Generic callers should use this
    rather than manufacturing ``{mode}_{suffix}`` keys independently.
    """

    if family == "technical":
        from core.settings.visualizer_settings_contract import PER_MODE_BASELINE_KEYS
        descriptor = get_visualizer_mode_descriptor(mode_id)
        suffixes = descriptor.technical_setting_suffixes
        if suffixes is None:
            suffixes = tuple(key for key, _coerce in PER_MODE_BASELINE_KEYS)
    else:
        suffixes = _MODE_SETTING_FAMILY_SUFFIXES.get(family)
    if suffixes is None:
        raise KeyError(f"Unknown visualizer setting family: {family!r}")
    if not mode_owns_setting_family(mode_id, family):
        return {}
    normalized = get_visualizer_mode_descriptor(mode_id).mode_id
    return {suffix: f"{normalized}_{suffix}" for suffix in suffixes}


def get_resolved_mode_setting_profile(mode_id: str, family: str) -> str | None:
    """Resolve the canonical persisted profile consumed by ``mode_id``.

    Owning modes resolve to themselves. Shared-bar non-owners may explicitly
    consume a descriptor-declared profile for non-persisted runtime mirrors.
    Rainbow has no inherited profile: a mode that does not own Rainbow simply
    does not participate in that product surface.
    """

    descriptor = get_visualizer_mode_descriptor(mode_id)
    if mode_owns_setting_family(mode_id, family):
        return descriptor.mode_id
    if family == "rainbow":
        return None
    if family != "shared_bar":
        raise KeyError(f"Unknown visualizer setting family: {family!r}")
    profile = str(descriptor.shared_bar_profile_mode).strip().lower()
    if not profile:
        return None
    if not mode_owns_setting_family(profile, "shared_bar"):
        raise ValueError(
            f"visualizer shared-bar profile {profile!r} for mode {mode_id!r} does not own canonical shared-bar settings"
        )
    return profile


def get_resolved_mode_setting_keys(mode_id: str, family: str) -> dict[str, str]:
    """Return canonical persisted keys backing ``mode_id`` for ``family``.

    This function resolves only key ownership/routing; callers must still read
    values from canonical defaults/SettingsManager.
    """

    profile = get_resolved_mode_setting_profile(mode_id, family)
    if profile is None:
        return {}
    keys = get_owned_mode_setting_keys(profile, family)
    if not keys:
        raise ValueError(
            f"visualizer setting profile {profile!r} for {family!r} exposes no canonical keys"
        )
    return keys

def mode_has_rainbow_controls(mode_id: str) -> bool:
    """Return whether ``mode_id`` owns canonical per-mode Rainbow settings."""

    return mode_owns_setting_family(mode_id, "rainbow")


def mode_has_shared_bar_appearance(mode_id: str) -> bool:
    """Return whether ``mode_id`` owns canonical shared bar-appearance keys.

    This is a capability query, not a defaults authority. Callers that need a
    value must still resolve it from canonical Settings/defaults.
    """

    return mode_owns_setting_family(mode_id, "shared_bar")

def get_default_visualizer_mode_id() -> str:
    """Return the canonical default active mode id.

    The persisted product baseline is owned by ``default_settings`` through the
    lightweight default contract. A missing/invalid schema value is an
    authority error, not an invitation to invent a second mode default here.
    """
    from core.settings.default_contract import require_canonical_default

    configured = str(
        require_canonical_default("widgets.spotify_visualizer.mode")
    ).strip().lower()
    if configured not in VISUALIZER_MODE_IDS:
        raise ValueError(f"invalid canonical visualizer mode default: {configured!r}")
    if not is_mode_active(configured):
        raise ValueError(
            f"canonical visualizer mode default is not active: {configured!r}"
        )
    return configured


def get_preset_slider_attr(mode_id: str) -> str:
    return get_visualizer_mode_descriptor(mode_id).preset_slider_attr


def get_preset_key(mode_id: str) -> str:
    return get_visualizer_mode_descriptor(mode_id).preset_key


def get_setting_prefixes(mode_id: str) -> tuple[str, ...]:
    return get_visualizer_mode_descriptor(mode_id).setting_prefixes


@lru_cache(maxsize=4096)
def visualizer_setting_slice(key: str) -> str | None:
    """The mode whose slice of the stored Visualizer section holds ``key``: the mode whose setting prefix it starts with
    (no key starts with two modes' prefixes: the partition test). None for a shared key: the selection (``mode``, the
    preset indices and references), the widget's own keys and the active-mode mirrors. The one owner of "which mode
    owns a key", and the key-to-slice function of the Visualizer's sliced root."""
    text = key if isinstance(key, str) else str(key)
    for descriptor in _ALL_DESCRIPTORS:
        if text.startswith(descriptor.setting_prefixes):
            return descriptor.mode_id
    return None


def _visualizer_slice_model(slice_id: str):
    """The model of one slice of the Visualizer section (``core.settings.models.visualizer``, which imports this
    registry: imported on first use)."""
    from core.settings.models.visualizer import visualizer_slice_model as model_of

    return model_of(slice_id)


# The Visualizer section as the first sliced root (Settings_Architecture, proposals 1 and 4): shared keys
# plus one slice per mode, the store keeping each slice's identity while nothing in it changes, each slice with its
# model (the shared model, one per mode).
VISUALIZER_SLICED_ROOT = SlicedRoot(
    path=("widgets", "spotify_visualizer"),
    slice_ids=VISUALIZER_MODE_IDS,
    slice_of_key=visualizer_setting_slice,
    slice_model=_visualizer_slice_model,
)


def mode_reads_setting_key(mode_id: str, key: str, *, borrowed: bool = True) -> bool:
    """Whether ``mode_id`` can read the persisted Visualizer ``key``: a shared key (``visualizer_setting_slice``) is
    read by all; a mode's key only by that mode, the lenders it borrows from (``get_profile_lender_modes``) and, with
    ``borrowed``, the keys of another slice its activation borrows (``get_borrowed_setting_keys``). The one owner of
    "which keys does a mode read" for a settings fingerprint (``borrowed=False``: the definition the reactivity stores
    held until 20 Dec 2026, which a provenance re-admission recognises)."""

    owner = visualizer_setting_slice(key)
    reading = {get_visualizer_mode_descriptor(mode_id).mode_id, *get_profile_lender_modes(mode_id)}
    return owner is None or owner in reading or (borrowed and key in get_borrowed_setting_keys(mode_id))


def filter_mode_read_settings(mode_id: str, settings: Mapping, *, borrowed: bool = True) -> dict:
    """``settings`` without the keys that belong to modes ``mode_id`` does not read (``mode_reads_setting_key``)."""

    return {key: value for key, value in settings.items() if mode_reads_setting_key(mode_id, key, borrowed=borrowed)}


def get_visualizer_presentation_policy(
    mode_id: str,
) -> VisualizerModePresentationPolicy:
    return get_visualizer_mode_descriptor(mode_id).presentation_policy


def is_mode_active(mode_id: str) -> bool:
    """True if *mode_id* is not behind a closed dev gate."""
    gate = _GATED_MODES.get(mode_id)
    return gate is None or gate()


def coerce_visualizer_mode_id(mode_id: str | None) -> str:
    """Return canonical mode id when known, else fallback to default active mode.

    Unknown values fall back to the first active mode.
    """
    raw = str(mode_id or "").strip().lower()
    if raw in VISUALIZER_MODE_IDS:
        return raw
    return get_default_visualizer_mode_id()


def _coerce_activation_bool(value: object, default: bool) -> bool:
    """Coerce one persisted activation leaf without inventing a second default."""

    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    if value is None:
        return bool(default)
    return bool(value)


def normalize_visualizer_mode_activation(requested: object) -> dict[str, bool]:
    """Return the canonical per-mode activation mapping.

    Persisted Visualizer dormancy now mirrors transition capability activation:
    every registered stable mode id owns one boolean under
    ``widgets.spotify_visualizer.mode_activation``. Missing persisted leaves
    resolve through the canonical defaults map. Unknown persisted members are
    discarded. A malformed/all-false mapping recovers to canonical defaults so
    a live Visualizer family can never be left with zero admitted modes.

    The retired ``enabled_modes`` list is intentionally *not* accepted here.
    SettingsManager owns its temporary one-time migration boundary so runtime
    and ordinary settings readers have exactly one current schema.
    """

    from core.settings.default_contract import require_canonical_default

    configured_defaults = require_canonical_default(
        "widgets.spotify_visualizer.mode_activation"
    )
    if not isinstance(configured_defaults, Mapping):
        raise TypeError(
            "canonical visualizer mode_activation must be a mapping of mode ids to booleans"
        )

    default_keys = {str(key or "").strip().lower() for key in configured_defaults}
    expected_keys = set(VISUALIZER_MODE_IDS)
    missing_defaults = expected_keys.difference(default_keys)
    unknown_defaults = default_keys.difference(expected_keys)
    if missing_defaults or unknown_defaults:
        problems: list[str] = []
        if missing_defaults:
            problems.append("missing=" + ",".join(sorted(missing_defaults)))
        if unknown_defaults:
            problems.append("unknown=" + ",".join(sorted(unknown_defaults)))
        raise ValueError(
            "canonical visualizer mode_activation keys do not match registry: "
            + " ".join(problems)
        )

    defaults = {
        mode_id: _coerce_activation_bool(configured_defaults.get(mode_id), False)
        for mode_id in VISUALIZER_MODE_IDS
    }
    if not any(defaults.values()):
        raise ValueError("canonical visualizer mode_activation must enable at least one mode")

    if not isinstance(requested, Mapping):
        return dict(defaults)

    normalized = {
        mode_id: _coerce_activation_bool(requested.get(mode_id), defaults[mode_id])
        for mode_id in VISUALIZER_MODE_IDS
    }
    if not any(normalized.values()):
        return dict(defaults)
    return normalized


def build_visualizer_mode_activation(enabled_modes: object) -> dict[str, bool]:
    """Build the persisted activation mapping from a canonical enabled-id view.

    This is a write-side bridge for Settings UI/body-host code. It accepts the
    internal tuple/list/set view only; the persisted product schema remains the
    explicit boolean mapping returned here.
    """

    if isinstance(enabled_modes, str):
        selected = {enabled_modes.strip().lower()}
    elif isinstance(enabled_modes, (list, tuple, set, frozenset)):
        selected = {str(item or "").strip().lower() for item in enabled_modes}
    else:
        selected = set(resolve_effective_enabled_modes(None))
    mapping = {mode_id: mode_id in selected for mode_id in VISUALIZER_MODE_IDS}
    if not any(mapping.values()):
        return normalize_visualizer_mode_activation(None)
    return mapping


def migrate_legacy_enabled_modes_to_activation(requested: object) -> dict[str, bool]:
    """Translate the retired enabled-id list for one-time persisted migration.

    This is deliberately migration-only. Runtime readers never accept the old
    shape. Invalid/empty legacy values recover through canonical current
    defaults rather than inventing another fallback.
    """

    if isinstance(requested, str):
        raw_items: tuple[object, ...] = (requested,)
    elif isinstance(requested, (list, tuple, set, frozenset)):
        raw_items = tuple(requested)
    else:
        return normalize_visualizer_mode_activation(None)

    selected = {
        str(item or "").strip().lower()
        for item in raw_items
        if str(item or "").strip().lower() in VISUALIZER_MODE_IDS
    }
    if not selected:
        return normalize_visualizer_mode_activation(None)
    return {mode_id: mode_id in selected for mode_id in VISUALIZER_MODE_IDS}


def resolve_effective_enabled_modes(
    requested: object,
) -> tuple[str, ...]:
    """Return enabled mode ids from canonical ``mode_activation`` state.

    The result preserves registry order and is a derived runtime/UI view only.
    Persisted dormancy is the explicit per-mode boolean mapping, matching the
    transition activation schema.
    """

    activation = normalize_visualizer_mode_activation(requested)
    return tuple(
        mode_id for mode_id in VISUALIZER_MODE_IDS if activation.get(mode_id, False)
    )


def resolve_admissible_enabled_modes(mode_activation: object) -> tuple[str, ...]:
    """Return effective enabled modes intersected with dev-active descriptors.

    UI pill/body admission must never expose or construct a currently dev-gated
    inactive mode, even if persisted ``mode_activation`` enables it. Persisted
    canonical activation state is preserved untouched — this is a read-only
    admission view, not a mutation. With all gates open (today) it equals
    :func:`resolve_effective_enabled_modes`.
    """
    admitted = tuple(
        mode_id
        for mode_id in resolve_effective_enabled_modes(mode_activation)
        if is_mode_active(mode_id)
    )
    if admitted:
        return admitted
    # A configuration could enable only closed-gate modes. Preserve that stored
    # selection, but never strand the live visualizer with a closed-gate mode:
    # the first default-enabled live mode is the safe substitute.
    return tuple(
        mode_id for mode_id in resolve_effective_enabled_modes(None)
        if is_mode_active(mode_id)
    )[:1]


def _canonicalize_internal_enabled_mode_ids(requested: object) -> tuple[str, ...]:
    """Normalize the derived enabled-id view used inside Settings UI helpers.

    This accepts an iterable of ids only as an in-memory convenience. Persisted
    settings never flow through this seam; product state is ``mode_activation``.
    """

    if isinstance(requested, str):
        raw_items: tuple[object, ...] = (requested,)
    elif isinstance(requested, (list, tuple, set, frozenset)):
        raw_items = tuple(requested)
    else:
        return resolve_effective_enabled_modes(None)
    selected = {str(item or "").strip().lower() for item in raw_items}
    ordered = tuple(mode_id for mode_id in VISUALIZER_MODE_IDS if mode_id in selected)
    return ordered or resolve_effective_enabled_modes(None)


def can_disable_visualizer_mode(enabled_modes: object, mode_id: str) -> bool:
    """Whether *mode_id* may be toggled off while the family stays ON.

    The family invariant is at least one enabled mode. Disabling the final
    enabled mode is rejected here so a UI toggle can be blocked *before* it
    produces an empty set — which :func:`resolve_effective_enabled_modes` would
    otherwise widen back to all modes. Turning the whole family OFF is a
    separate control, not this path.
    """
    effective = _canonicalize_internal_enabled_mode_ids(enabled_modes)
    target = str(mode_id or "").strip().lower()
    if target not in effective:
        return False
    return len(effective) > 1


def apply_visualizer_mode_disable(enabled_modes: object, mode_id: str) -> tuple[str, ...]:
    """Return the enabled set with *mode_id* removed, or unchanged if it is last.

    Never returns an empty set while the family is ON: if *mode_id* is the sole
    enabled mode the current effective set is returned unchanged (the caller
    should also disable the toggle via :func:`can_disable_visualizer_mode`). The
    result is always the canonical-ordered effective set, never widened to all.
    """
    effective = _canonicalize_internal_enabled_mode_ids(enabled_modes)
    if not can_disable_visualizer_mode(enabled_modes, mode_id):
        return effective
    target = str(mode_id or "").strip().lower()
    return tuple(mode for mode in effective if mode != target)


def resolve_effective_mode(
    requested_mode: object,
    mode_activation: object,
) -> tuple[str, bool]:
    """Resolve a requested mode against the effective enabled-mode set.

    Returns ``(mode_id, substituted)``:

    - requested is enabled            -> (requested, False)
    - requested is canonical, disabled -> deterministic enabled substitute
      (the next enabled mode in canonical order, wrapping once), True
    - requested is unknown/retired     -> the configured default when enabled,
      else the first enabled canonical mode, True

    A stale/disabled selection is never silently re-enabled: the substitute is
    always drawn from the derived enabled-mode view. Callers own persisting/logging the
    substitution; this function is pure.
    """

    enabled = resolve_admissible_enabled_modes(mode_activation)
    requested = str(requested_mode or "").strip().lower()

    if requested in enabled:
        return requested, False

    if requested in VISUALIZER_MODE_IDS:
        # Canonical but disabled: walk canonical order from just after the
        # requested mode, wrapping once, and pick the first enabled mode.
        start = VISUALIZER_MODE_IDS.index(requested)
        count = len(VISUALIZER_MODE_IDS)
        for step in range(1, count + 1):
            candidate = VISUALIZER_MODE_IDS[(start + step) % count]
            if candidate in enabled:
                return candidate, True

    # Unknown/retired: prefer the configured default if it is enabled.
    default_mode = get_default_visualizer_mode_id()
    if default_mode in enabled:
        return default_mode, True
    return enabled[0], True


def mode_unmet_reason(mode_id: object, backend: str | None = None) -> str:
    """Why this run cannot draw ``mode_id`` (one sentence), or "" where it can. ``backend`` asks about another backend
    than the one this process runs."""

    from core.settings.graphics_abilities import backend_unmet_reason

    descriptor = get_visualizer_mode_descriptor(str(mode_id or "").strip().lower())
    return backend_unmet_reason(descriptor.renderer_backends, descriptor.needs, backend=backend)


def is_mode_available_on_backend(mode_id: object, backend: str | None = None) -> bool:
    """Whether this run (or ``backend``) draws ``mode_id`` (``mode_unmet_reason``). Unknown modes answer False."""

    requested = str(mode_id or "").strip().lower()
    return requested in VISUALIZER_MODE_IDS and not mode_unmet_reason(requested, backend)


def resolve_backend_mode(
    requested_mode: object,
    mode_activation: object,
    backend: str | None = None,
) -> str | None:
    """The mode the Visualizer starts in on ``backend`` (the process's when None), or None when no enabled mode has a
    renderer there: then no Visualizer is created (D10 point 2: never a surface without a renderer).

    :func:`resolve_effective_mode`'s answer when it has a renderer on the backend; else the next
    enabled mode in canonical order that has one. Never re-enables a disabled mode. Pure."""

    effective, _substituted = resolve_effective_mode(requested_mode, mode_activation)
    if is_mode_available_on_backend(effective, backend):
        return effective
    enabled = resolve_admissible_enabled_modes(mode_activation)
    start = VISUALIZER_MODE_IDS.index(effective)
    count = len(VISUALIZER_MODE_IDS)
    for step in range(1, count + 1):
        candidate = VISUALIZER_MODE_IDS[(start + step) % count]
        if candidate in enabled and is_mode_available_on_backend(candidate, backend):
            return candidate
    return None


def resolve_expanded_display_capable(mode_id: object, mode_activation: object) -> bool:
    """Whether ``mode_id`` may be expanded to its display right now (Expanded Visualizer, plan 01 §B2).

    Four of the plan's five predicates, each required: *registered* (a canonical descriptor), *active* (not behind a
    closed gate), *enabled* (admitted by the canonical ``mode_activation``) and *capable* (its descriptor opts into
    ``supports_expanded_display``). The fifth, expanded-effective, belongs to the takeover reducer
    (``core.expanded_visualizer_takeover``). Unknown, retired, gated or disabled modes answer False and raise nothing,
    so no stale or hand-written mode id can force expansion. Pure: no import, write or default is created here.
    """

    requested = str(mode_id or "").strip().lower()
    if requested not in VISUALIZER_MODE_IDS:
        return False
    if not get_visualizer_mode_descriptor(requested).supports_expanded_display:
        return False
    if not is_mode_active(requested):
        return False
    return requested in resolve_admissible_enabled_modes(mode_activation)


def resolve_effective_visualizer_section(
    section: object,
) -> tuple[dict, bool, str, str]:
    """Return a section whose ``mode`` is the effective enabled mode.

    Resolves a disabled/stale persisted mode to an enabled substitute **before**
    the activation/model payload is resolved from the section, so mode-A
    activation/preset state is never field-patched onto mode B. Pure: the input
    section is not mutated; on substitution a shallow copy with the effective
    mode is returned.

    Returns ``(effective_section, substituted, requested_mode, effective_mode)``.
    A non-mapping input yields an empty section and the default mode.
    """

    if not hasattr(section, "get"):
        default_mode = get_default_visualizer_mode_id()
        return {}, False, "", default_mode

    requested_mode = str(section.get("mode") or "").strip().lower()
    effective_mode, substituted = resolve_effective_mode(
        requested_mode, section.get("mode_activation")
    )
    if not substituted:
        return dict(section), False, requested_mode, effective_mode
    effective_section = {**section, "mode": effective_mode}
    return effective_section, True, requested_mode, effective_mode
