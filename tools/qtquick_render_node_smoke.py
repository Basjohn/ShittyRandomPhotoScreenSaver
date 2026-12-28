"""Production-shaped standalone threaded Qt Quick runtime lifecycle smoke.

N5.2h: the background is the native core's layer (``NativeBackgroundLayer``) on both APIs, so the smoke loads the
core as the product does (``start_quick_backend``) and reads the layer's own evidence: made, shown, the photos sent,
the runs drawn and their ticks, its composite's live node, rect and draws (the node goes at every scene-graph
invalidation and comes back at the next show), its close with the generation, and the core's live counts and window
hosts after each generation's runtime roots are destroyed. The deleted Python node's telemetry (GL counts, pixel
samples, midpoint colours) is gone with it; the transitions' pixels are judged on the core's own hidden host
(``tools/native_transition_capture.py``). Opens real windows: operator-run (Transitions.md), never an agent probe.

Screens: not the primary display (Display 0, the operator's). The windows go on ``--screens`` (Qt screen indices,
the primary refused), by default every non-primary screen in Qt's order; each window is invisible and click-through
(``keep_off_screen``). With ``--primary-if-needed`` the primary fills in, last, where there are fewer others than
``--windows`` (the operator, 28 Dec: invisible windows may use it whenever Display 1 is not there). With fewer such
screens than ``--windows`` the smoke runs the ones there are (reported as ``concurrent_windows``) and none at all is
an error; ``--topology-recreate`` needs two of them (its plan, the first and second selected screens: both, the second
alone, both again)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

import sys as _sys  # noqa: E402
from pathlib import Path as _Path  # noqa: E402
if str(_Path(__file__).resolve().parents[1]) not in _sys.path:
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from rendering.quick import bootstrap as quick_bootstrap
from rendering.quick.bootstrap import (
    configure_quick_environment,
    configure_quick_graphics,
)
from tools.tool_backend import start_tool_backend


# Fix process-owned Quick environment before importing Qt.
configure_quick_environment()

from PySide6.QtCore import (  # noqa: E402
    QCoreApplication,
    QEvent,
    QObject,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QScreen,
)
from PySide6.QtQuick import QQuickWindow  # noqa: E402

from rendering.quick.image_boundary import capture_qimage  # noqa: E402
from rendering.quick.image_state import PresentationImage  # noqa: E402
from rendering.quick.runtime import QuickDisplayRuntime  # noqa: E402
from rendering.quick.scene_controller import (  # noqa: E402
    QuickSceneController,
    QuickSceneFactory,
)
from rendering.quick.state import QuickWindowPolicy  # noqa: E402
from rendering.quick.transitions import (  # noqa: E402
    TransitionCompletion,
    TransitionRequest,
    TransitionRun,
)
from rendering.quick.window import QuickDisplayWindow  # noqa: E402
from tools import artifact_paths  # noqa: E402
from tests._invisible_windows import keep_off_screen  # noqa: E402


_TRANSITION_IDS = (
    "crossfade",
    "slide",
    "wipe",
    "warp_dissolve",
    "block_spins",
)
_TRANSITION_SMOKE_DIRECTIONS = {
    "crossfade": (None,),
    "slide": ("left", "right", "up", "down"),
    "wipe": (
        "left_to_right",
        "right_to_left",
        "top_to_bottom",
        "bottom_to_top",
        "diag_tl_br",
        "diag_tr_bl",
    ),
    "warp_dissolve": (None,),
    "block_spins": (
        "left",
        "right",
        "up",
        "down",
        "diag_tl_br",
        "diag_tr_bl",
    ),
}
_TRANSITION_DIRECTION_CHOICES = tuple(
    sorted(
        {
            direction
            for directions in _TRANSITION_SMOKE_DIRECTIONS.values()
            for direction in directions
            if direction is not None
        }
    )
)
_TRANSITION_SMOKE_PARAMETERS: dict[str, dict[str, object]] = {}
_TRANSITION_SMOKE_DURATIONS_MS = {
    "block_spins": 600,
}
# The core's live counts that every retired generation leaves at zero (the background layer's item, its surface, its
# QRhi objects and its photos).
_NATIVE_LIVE_COUNTS = ("handles", "items", "surfaces", "surface_resources", "mode_sources", "mode_resources",
                       "mode_textures")


@dataclass
class _WindowProbe:
    index: int
    generation: int
    screen_name: str
    runtime: QuickDisplayRuntime
    window: QuickDisplayWindow
    scene: QuickSceneController
    qml_object_name: str
    qml_runtime_role: str
    qml_screen_index: int
    qml_runtime_generation: int | None
    target_geometry: tuple[int, int, int, int]
    qml_root_identity: int
    presentation_identity_on_construction: str
    presentation_state_replayed: bool
    replayed_from_generation: int | None
    presentation_image: PresentationImage
    replacement_image: PresentationImage
    retired_presentation_identity: str | None = None
    # The background item's native layer, kept from the first capture (the item drops it at its close).
    layer: Any = None
    initial_capture: dict[str, Any] | None = None
    resized_capture: dict[str, Any] | None = None
    replacement_capture: dict[str, Any] | None = None
    initial_scene_state: dict[str, object] | None = None
    hide_show_cycles: list[dict[str, Any]] = field(default_factory=list)
    topology_loss_events: list[dict[str, Any]] = field(default_factory=list)
    display_identity_events: list[dict[str, Any]] = field(default_factory=list)
    transition_run_id: int | None = None
    transition_run: TransitionRun | None = None
    transition_state_at_start: dict[str, object] | None = None
    transition_completion: dict[str, object] | None = None
    stale_transition_rejected: bool = False


def _parse_size(value: str) -> QSize:
    try:
        width_text, height_text = value.lower().split("x", 1)
        width = int(width_text)
        height = int(height_text)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("size must be WIDTHxHEIGHT") from exc
    if width < 64 or height < 64:
        raise argparse.ArgumentTypeError("size must be at least 64x64")
    return QSize(width, height)


def _parse_screens(value: str) -> list[int]:
    try:
        indices = [int(part) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("screens are comma-separated Qt screen indices") from exc
    if not indices or len(set(indices)) != len(indices) or min(indices) < 0:
        raise argparse.ArgumentTypeError("screens are distinct non-negative Qt screen indices")
    return indices


def _same_screen(screen: Any, primary: Any) -> bool:
    if screen is primary:
        return True
    try:
        import shiboken6

        return shiboken6.getCppPointer(screen)[0] == shiboken6.getCppPointer(primary)[0]
    except Exception:                                   # not Qt wrappers (or a dead one): only identity matches
        return False


def selectable_screen_indices(screens: list[QScreen], primary: QScreen | None,
                              requested: list[int] | None = None, *, fill_up_to: int = 0) -> tuple[list[int], str | None]:
    """The Qt screen indices the smoke may open windows on, and the refusal if any: ``requested`` (or every
    non-primary screen in Qt's order), and the primary display (Display 0, the operator's) only where the others are
    fewer than ``fill_up_to``, after them. Fails closed: with no primary, or none of ``screens`` the primary (a stale
    or rewrapped QScreen), nothing is selectable, since every screen might be the primary."""
    primary_indices = {index for index, screen in enumerate(screens) if _same_screen(screen, primary)}
    if screens and (primary is None or not primary_indices):
        return [], "no screen matched the primary display, so any screen might be it: the smoke refuses"
    others = [index for index in range(len(screens)) if index not in primary_indices]
    fills = len(others) < fill_up_to
    if requested is None:
        return others + (sorted(primary_indices) if fills else []), None
    missing = [index for index in requested if index >= len(screens)]
    if missing:
        return [], f"--screens {missing} are not screens (available={len(screens)})"
    refused = [index for index in requested if index in primary_indices and not fills]
    if refused:
        return [], f"--screens {refused} is the primary display, which the smoke never uses"
    return list(requested), None


def _arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", type=int, default=2)
    parser.add_argument("--generations", type=int, default=1)
    parser.add_argument("--hide-show-cycles", type=int, default=0)
    parser.add_argument("--exit-via-input", action="store_true")
    parser.add_argument("--topology-recreate", action="store_true")
    parser.add_argument("--screens", type=_parse_screens, default=None,
                        help="comma-separated Qt screen indices, never the primary (default: every non-primary "
                             "screen)")
    parser.add_argument("--primary-if-needed", action="store_true",
                        help="the primary fills in, last, where there are fewer other screens than --windows")
    parser.add_argument("--size", type=_parse_size, default=QSize(480, 270))
    parser.add_argument("--phase-delay-ms", type=int, default=350)
    parser.add_argument(
        "--transition-id",
        choices=_TRANSITION_IDS,
        default="crossfade",
    )
    parser.add_argument(
        "--transition-direction",
        choices=_TRANSITION_DIRECTION_CHOICES,
    )
    parser.add_argument(
        "--slide-motion-style",
        choices=("Linear", "Elastic", "Wobble", "Flex", "Perspective Push"),
        default="Linear",
    )
    parser.add_argument("--output", type=artifact_paths.evidence_arg)
    args = parser.parse_args(argv)
    if args.windows < 1:
        parser.error("--windows must be positive")
    if not 1 <= args.generations <= 3:
        parser.error("--generations must be between 1 and 3")
    if not 0 <= args.hide_show_cycles <= 3:
        parser.error("--hide-show-cycles must be between 0 and 3")
    if args.exit_via_input and args.generations != 1:
        parser.error("--exit-via-input requires exactly one generation")
    if args.topology_recreate and (
        args.windows != 2
        or args.generations != 3
        or args.hide_show_cycles != 0
        or args.exit_via_input
    ):
        parser.error(
            "--topology-recreate requires --windows 2 --generations 3 "
            "without hide/show or input-exit scenarios"
        )
    if not 100 <= args.phase_delay_ms <= 5000:
        parser.error("--phase-delay-ms must be between 100 and 5000")
    allowed_directions = _TRANSITION_SMOKE_DIRECTIONS[args.transition_id]
    if args.transition_direction is None:
        args.transition_direction = allowed_directions[0]
    elif args.transition_direction not in allowed_directions:
        parser.error(
            f"--transition-direction {args.transition_direction!r} is invalid for "
            f"{args.transition_id}"
        )
    if args.transition_id != "slide" and args.slide_motion_style != "Linear":
        parser.error("--slide-motion-style applies only to --transition-id slide")
    return args


def _layer_facts(probe: "_WindowProbe") -> dict[str, Any]:
    """The background's native layer as the core reports it (N5.2h): the layer's own state and its composite's live
    node, rect and draws."""
    item = probe.scene.background_item
    facts: dict[str, Any] = {
        "degraded": bool(item.degraded),
        "item_size": [float(item.width()), float(item.height())],
        "presentation_identity": (
            None if item.presentation_image is None else item.presentation_image.identity
        ),
    }
    layer = item.native_layer
    if layer is None:
        facts["layer"] = False
        return facts
    state = layer.state()
    composite = state.get("composite") or {}
    facts.update(
        layer=True,
        made=bool(state.get("made")),
        closed=bool(state.get("closed")),
        shown=bool(state.get("shown")),
        failure=state.get("failure"),
        sent=int(state.get("sent", 0)),
        resent=int(state.get("resent", 0)),
        run=state.get("run"),
        runs=int(state.get("runs", 0)),
        ticks=int(state.get("ticks", 0)),
        rect=[float(value) for value in (composite.get("config") or {}).get("rect") or ()],
        nodes=int(composite.get("nodes", 0)),
        draws=int(composite.get("draws", 0)),
        composite_error=str(composite.get("error") or ""),
    )
    return facts


def _layer_draws(facts: dict[str, Any]) -> bool:
    """The layer is made, shown, not failed, its node live and drawing."""
    return bool(
        facts.get("layer")
        and not facts.get("degraded")
        and facts.get("made")
        and not facts.get("closed")
        and facts.get("shown")
        and facts.get("failure") is None
        and not facts.get("composite_error")
        and facts.get("nodes") == 1
        and facts.get("draws", 0) >= 1
    )


def _reveal_ready(readiness: Any) -> bool:
    """The scene's half of the product's reveal rule (``StartupReveal.readiness_changed``, N5.2h audit item 1):
    presentable, presented, and its background drew its photo (the manager adds the first authored wallpaper)."""
    return bool(readiness.scene_presentable and readiness.frame_presented and readiness.background_drawn)


def _native_release() -> dict[str, Any]:
    """The core's live counts and window hosts (every one 0 once a generation's windows are gone)."""
    core = quick_bootstrap.native_core()
    live = {} if core is None else core.composite_live()
    counts = {key: int(live.get(key, -1)) for key in _NATIVE_LIVE_COUNTS}
    hosts = len(quick_bootstrap._owner.window_hosts)
    return {
        "live": counts,
        "window_hosts": hosts,
        "released": core is not None and hosts == 0 and all(value == 0 for value in counts.values()),
    }


def _presentation_image(
    *,
    screen_index: int,
    generation: int,
    variant: str,
) -> PresentationImage:
    """One synthetic gradient per variant (blue-led initial, red-led replacement), distinct identities."""
    image = QImage(32, 24, QImage.Format.Format_RGBA8888)
    for x in range(image.width()):
        normalized_x = x / max(1, image.width() - 1)
        for y in range(image.height()):
            normalized_y = y / max(1, image.height() - 1)
            if variant == "initial":
                color = QColor(round(32 + 96 * normalized_x), round(32 + 96 * normalized_y), 220)
            else:
                color = QColor(220, round(32 + 96 * normalized_x), round(32 + 96 * normalized_y))
            image.setPixelColor(x, y, color)
    return capture_qimage(
        image,
        identity=f"quick-smoke:g{generation}:screen{screen_index}:variant:{variant}",
        source_path=f"synthetic://quick-smoke/{variant}",
    )


class _SmokeRunner(QObject):
    def __init__(self, app: QGuiApplication, args: argparse.Namespace) -> None:
        super().__init__()
        self._app = app
        self._args = args
        self._probes: list[_WindowProbe] = []
        self._initial_layer_facts: list[dict[str, Any]] = []
        self._reports: list[dict[str, Any]] = []
        self._errors: list[str] = []
        self._scene_factory = QuickSceneFactory(self)
        self._generation = 0
        self._completed_generations = 0
        self._retired_runtime_ids: set[int] = set()
        self._cycle_token = 0
        self._hide_show_cycle = 0
        self._active_hide_records: dict[int, dict[str, Any]] = {}
        self._visibility_deadline = 0.0
        self._retirement_started = False
        self._exit_request_count = 0
        self._exit_retirement_scheduled = False
        self._exit_sequence: dict[str, Any] | None = None
        self._report_finished = False
        self._pending_runtime_root_ids: set[int] = set()
        self._destroyed_runtime_root_ids: set[int] = set()
        self._runtime_root_destruction_barriers: list[dict[str, Any]] = []
        self._active_runtime_root_barrier: dict[str, Any] | None = None
        self._presentation_state_by_screen_key: dict[str, dict[str, Any]] = {}
        self._replayed_images: dict[str, PresentationImage] = {}
        self._topology_generations: list[dict[str, Any]] = []
        self._topology_replacements: list[dict[str, Any]] = []
        self._active_topology_generation: dict[str, Any] | None = None
        self._topology_displacement: dict[str, Any] | None = None
        self._screens: list[int] = []      # the Qt screen indices the windows open on
        self._fill_up_to = args.windows if args.primary_if_needed else 0

    def start(self) -> None:
        screens = QGuiApplication.screens()
        if not screens:
            self._finish_with_error("Qt reported no physical screens")
            return
        selectable, refusal = selectable_screen_indices(
            list(screens), QGuiApplication.primaryScreen(), self._args.screens, fill_up_to=self._fill_up_to
        )
        if refusal is not None:
            self._finish_with_error(refusal)
            return
        if not selectable:
            self._finish_with_error(
                "no screen but the primary display, which the smoke never uses"
            )
            return
        if self._args.topology_recreate and len(selectable) < 2:
            self._finish_with_error(
                "topology recreate requires two physical QScreens it may use"
            )
            return
        window_count = min(self._args.windows, len(selectable))
        if window_count < self._args.windows:
            print(
                f"[QUICK-A2] requested={self._args.windows} available={len(selectable)} "
                f"using={window_count}",
                flush=True,
            )
        self._window_count = window_count
        self._screens = selectable[:window_count]
        self._start_generation()

    def _start_generation(self) -> None:
        if self._generation > 0 and self._runtime_root_destruction_barriers:
            previous_barrier = self._runtime_root_destruction_barriers[-1]
            previous_barrier["next_generation_started"] = True
            previous_barrier["next_generation_started_after_crossing"] = bool(
                previous_barrier.get("crossed")
            )
        self._cycle_token += 1
        token = self._cycle_token
        self._probes = []
        self._initial_layer_facts = []
        self._retired_runtime_ids = set()
        self._hide_show_cycle = 0
        self._active_hide_records = {}
        self._retirement_started = False
        self._exit_retirement_scheduled = False
        self._pending_runtime_root_ids = set()
        self._destroyed_runtime_root_ids = set()
        self._active_runtime_root_barrier = None
        current_screens = list(QGuiApplication.screens())
        selected_indices = self._selected_screen_indices()
        missing_indices = [
            index for index in selected_indices if index >= len(current_screens)
        ]
        if missing_indices:
            self._errors.append(
                f"generation{self._generation} cannot bind physical screens "
                f"{missing_indices}; available={len(current_screens)}"
            )
            self._finish_report()
            return
        # Checked again each generation: a topology change between generations can move the primary onto an index
        # chosen at start.
        _, refusal = selectable_screen_indices(current_screens, QGuiApplication.primaryScreen(), selected_indices,
                                               fill_up_to=self._fill_up_to)
        if refusal is not None:
            self._errors.append(f"generation{self._generation}: {refusal}")
            self._finish_report()
            return
        self._current_screen_by_index = {
            index: current_screens[index] for index in selected_indices
        }
        try:
            for position, index in enumerate(selected_indices):
                screen = self._current_screen_by_index[index]
                self._probes.append(
                    self._create_window(
                        index,
                        screen,
                        generation=self._generation,
                        # Off-screen probes never take the operator's focus; requestActivate on a
                        # click-through zero-opacity window also never returned (12 Nov). Input is sent
                        # to the window directly (``_request_exit_via_input``).
                        accepts_focus=False,
                    )
                )
        except Exception as exc:
            self._errors.append(
                f"generation{self._generation} construction failed: "
                f"{type(exc).__name__}: {exc}"
            )
            self._finish_report()
            return

        self._record_topology_generation(selected_indices)

        # Construct the complete display generation before any native window
        # is shown, matching production multi-display ownership ordering.
        for probe in self._probes:
            if probe.window.qt_screen is not self._current_screen_by_index[probe.index]:
                self._errors.append(
                    f"generation{self._generation} screen{probe.index} "
                    "was not bound before show"
                )
            probe.runtime.show_on_screen()
            probe.window.setGeometry(*probe.target_geometry)
            probe.window.update()
        self._visibility_deadline = self._visibility_timeout_deadline()
        QTimer.singleShot(10, lambda token=token: self._capture_initial(token))

    def _create_window(
        self,
        index: int,
        screen: QScreen,
        *,
        generation: int,
        accepts_focus: bool,
    ) -> _WindowProbe:
        runtime = QuickDisplayRuntime(
            screen_index=index,
            runtime_generation=generation,
            screen=screen,
            scene_factory=self._scene_factory,
            window_policy=QuickWindowPolicy(
                always_on_top=False,
                accepts_focus=accepts_focus,
                blank_cursor=False,
            ),
            parent=self,
        )
        runtime.retirement_completed.connect(
            lambda retired_generation, runtime=runtime: self._on_runtime_retired(
                runtime,
                retired_generation,
            )
        )
        if self._args.exit_via_input:
            runtime.exit_requested.connect(
                lambda runtime=runtime: self._on_runtime_exit_requested(runtime)
            )
        window = runtime.window
        # Real, exposed and GPU-rendered on the native core, never on screen.
        keep_off_screen(window)
        window.setColor(QColor("#080b14"))

        size: QSize = self._args.size
        geometry = screen.availableGeometry()
        x = geometry.x() + max(0, (geometry.width() - size.width()) // 2)
        y = geometry.y() + max(0, (geometry.height() - size.height()) // 2)
        target_geometry = (x, y, size.width(), size.height())
        window.setGeometry(*target_geometry)

        scene = runtime.scene_controller
        screen_key = runtime.display_identity.screen_key
        saved_state = self._presentation_state_by_screen_key.get(screen_key)
        if saved_state is None:
            presentation_image = _presentation_image(
                screen_index=index,
                generation=generation,
                variant="initial",
            )
            replayed_from_generation = None
        else:
            # The replacement scene opens on the photo this screen's retired generation ended on.
            presentation_image = self._replayed_images[screen_key]
            replayed_from_generation = int(saved_state["generation"])
        replacement_image = _presentation_image(
            screen_index=index,
            generation=generation,
            variant="replacement",
        )
        runtime.set_presentation_image(presentation_image)
        scene_root = scene.scene_root
        probe = _WindowProbe(
            index=index,
            generation=generation,
            screen_name=screen.name(),
            runtime=runtime,
            window=window,
            scene=scene,
            qml_object_name=scene_root.objectName(),
            qml_runtime_role=str(scene_root.property("runtimeRole")),
            qml_screen_index=int(scene_root.property("screenIndex")),
            qml_runtime_generation=scene_root.property("runtimeGeneration"),
            target_geometry=target_geometry,
            qml_root_identity=id(scene_root),
            presentation_identity_on_construction=presentation_image.identity,
            presentation_state_replayed=saved_state is not None,
            replayed_from_generation=replayed_from_generation,
            presentation_image=presentation_image,
            replacement_image=replacement_image,
        )
        runtime.topology_loss_detected.connect(
            lambda loss, probe=probe: probe.topology_loss_events.append(
                loss.as_dict()
            )
        )
        runtime.display_identity_changed.connect(
            lambda identity, probe=probe: probe.display_identity_events.append(
                identity.as_dict()
            )
        )
        return probe

    def _selected_screen_indices(self) -> list[int]:
        if not self._args.topology_recreate:
            return list(self._screens)
        return list(self._topology_plan()[self._generation])

    def _topology_plan(self) -> tuple[list[int], list[int], list[int]]:
        """Both selected screens, the second alone, both again (the first is the one displaced)."""
        first, second = self._screens[:2]
        return [first, second], [second], [first, second]

    def _record_topology_generation(self, selected_indices: list[int]) -> None:
        if not self._args.topology_recreate:
            return
        generation_record = {
            "generation": self._generation,
            "selected_screen_indices": list(selected_indices),
            "construction_after_completed_generations": self._completed_generations,
            "construction_after_root_barriers": sum(
                1
                for barrier in self._runtime_root_destruction_barriers
                if barrier.get("crossed")
            ),
            "screens": [
                {
                    "screen_index": probe.index,
                    "screen_key": probe.runtime.display_identity.screen_key,
                    "display_identity": probe.runtime.display_identity.as_dict(),
                    "window_object_name": probe.window.objectName(),
                    "qml_runtime_generation": probe.qml_runtime_generation,
                    "presentation_identity_on_construction": (
                        probe.presentation_identity_on_construction
                    ),
                    "presentation_state_replayed": (
                        probe.presentation_state_replayed
                    ),
                    "replayed_from_generation": probe.replayed_from_generation,
                    "retired_presentation_identity": None,
                }
                for probe in self._probes
            ],
            "retirement_complete": False,
            "runtime_root_barrier_crossed": False,
        }
        if self._topology_generations:
            previous = self._topology_generations[-1]
            old_keys = {
                screen["screen_key"] for screen in previous["screens"]
            }
            new_keys = {
                screen["screen_key"] for screen in generation_record["screens"]
            }
            self._topology_replacements.append(
                {
                    "from_generation": previous["generation"],
                    "to_generation": self._generation,
                    "old_screen_keys": sorted(old_keys),
                    "new_screen_keys": sorted(new_keys),
                    "removed_screen_keys": sorted(old_keys - new_keys),
                    "added_screen_keys": sorted(new_keys - old_keys),
                    "old_generation_retired": previous["retirement_complete"],
                    "old_runtime_root_barrier_crossed": previous[
                        "runtime_root_barrier_crossed"
                    ],
                    "replayed_screen_keys": sorted(
                        screen["screen_key"]
                        for screen in generation_record["screens"]
                        if screen["presentation_state_replayed"]
                    ),
                }
            )
        self._active_topology_generation = generation_record
        self._topology_generations.append(generation_record)

    def _capture_initial(self, token: int) -> None:
        if token != self._cycle_token:
            return
        initial_ready = all(
            _reveal_ready(probe.runtime.scene_readiness)
            and _layer_draws(facts)
            and facts.get("sent") == 1
            and facts.get("presentation_identity") == probe.presentation_image.identity
            for probe, facts in ((probe, _layer_facts(probe)) for probe in self._probes)
        )
        if not initial_ready and time.monotonic() < self._visibility_deadline:
            QTimer.singleShot(10, lambda token=token: self._capture_initial(token))
            return
        if not initial_ready:
            self._errors.append(
                f"generation{self._generation} initial reveal readiness timed out"
            )
        try:
            for probe in self._probes:
                facts = _layer_facts(probe)
                probe.layer = probe.scene.background_item.native_layer
                probe.initial_capture = facts
                probe.initial_scene_state = probe.scene.describe_scene_state()
                self._initial_layer_facts.append(facts)
                # Re-admit the same immutable identity and force further frames;
                # the layer must not send it to the core again.
                probe.runtime.set_presentation_image(probe.presentation_image)
                probe.window.resize(
                    probe.window.width() + 80,
                    probe.window.height() + 45,
                )
                probe.window.update()
        except Exception as exc:
            self._errors.append(f"initial capture failed: {type(exc).__name__}: {exc}")
        self._visibility_deadline = self._visibility_timeout_deadline()
        QTimer.singleShot(10, lambda token=token: self._capture_resized(token))

    def _capture_resized(self, token: int) -> None:
        if token != self._cycle_token:
            return
        resized_ready = len(self._initial_layer_facts) == len(self._probes) and all(
            (
                _layer_draws(facts)
                and facts.get("rect") != initial.get("rect")
                and facts.get("rect") == [0.0, 0.0, *facts.get("item_size", [])]
                and facts.get("draws", 0) > initial.get("draws", 0)
                and facts.get("sent") == initial.get("sent")
                and facts.get("presentation_identity") == probe.presentation_image.identity
                and _reveal_ready(probe.runtime.scene_readiness)
            )
            for probe, facts, initial in (
                (probe, _layer_facts(probe), self._initial_layer_facts[position])
                for position, probe in enumerate(self._probes)
            )
        )
        if not resized_ready and time.monotonic() < self._visibility_deadline:
            QTimer.singleShot(10, lambda token=token: self._capture_resized(token))
            return
        if not resized_ready:
            self._errors.append(
                f"generation{self._generation} resized presentation timed out"
            )
        try:
            for probe in self._probes:
                probe.resized_capture = _layer_facts(probe)
                request = TransitionRequest(
                    runtime_generation=probe.generation,
                    transition_id=self._args.transition_id,
                    requested_name=self._args.transition_id,
                    selected_from_random=False,
                    # The fixture owns this timeline: three phase intervals keep the run open across several frames
                    # of the slowest selected display without changing production cadence.
                    duration_ms=max(
                        _TRANSITION_SMOKE_DURATIONS_MS.get(
                            self._args.transition_id,
                            80,
                        ),
                        self._args.phase_delay_ms * 3,
                    ),
                    direction=self._args.transition_direction,
                    parameters={
                        "smoke": "c3-transition-renderer",
                        **_TRANSITION_SMOKE_PARAMETERS.get(
                            self._args.transition_id,
                            {},
                        ),
                        **(
                            {"motion_style": self._args.slide_motion_style}
                            if self._args.transition_id == "slide"
                            else {}
                        ),
                    },
                    source_image=probe.presentation_image,
                    destination_image=probe.replacement_image,
                )
                run = probe.runtime.start_transition(
                    request,
                    on_finalized=(
                        lambda completion, probe=probe: (
                            self._on_probe_transition_finalized(
                                probe,
                                completion,
                            )
                        )
                    ),
                )
                probe.transition_run_id = run.run_id
                probe.transition_run = run
                probe.transition_state_at_start = (
                    probe.runtime.transition_controller.describe()
                )
        except Exception as exc:
            self._errors.append(f"resized capture failed: {type(exc).__name__}: {exc}")
        self._visibility_deadline = self._visibility_timeout_deadline()
        QTimer.singleShot(10, lambda token=token: self._capture_replacement(token))

    def _capture_replacement(self, token: int) -> None:
        if token != self._cycle_token:
            return
        replacement_ready = all(
            probe.resized_capture is not None
            and _layer_draws(facts)
            # The destination was sent once for the run; at its end it is the photo drawn (nothing sent again).
            and facts.get("sent") == int(probe.resized_capture.get("sent", 0)) + 1
            and facts.get("runs") == 1
            and facts.get("ticks", 0) >= 1
            and facts.get("run") is None
            and facts.get("presentation_identity") == probe.replacement_image.identity
            and probe.transition_completion is not None
            and not probe.runtime.transition_controller.is_active
            and probe.scene.background_item.transition_run is None
            and probe.scene.presentation_image == probe.replacement_image
            and _reveal_ready(probe.runtime.scene_readiness)
            for probe, facts in ((probe, _layer_facts(probe)) for probe in self._probes)
        )
        if not replacement_ready and time.monotonic() < self._visibility_deadline:
            QTimer.singleShot(
                10,
                lambda token=token: self._capture_replacement(token),
            )
            return
        if not replacement_ready:
            self._errors.append(
                f"generation{self._generation} replacement image timed out"
            )
        try:
            for probe in self._probes:
                run = probe.transition_run
                probe.stale_transition_rejected = bool(
                    run is not None
                    and not probe.scene.set_transition_run(run)
                    and probe.scene.background_item.transition_run is None
                )
                probe.replacement_capture = _layer_facts(probe)
        except Exception as exc:
            self._errors.append(
                f"replacement capture failed: {type(exc).__name__}: {exc}"
            )
        if self._args.topology_recreate and not self._errors:
            if self._generation == 0:
                self._begin_topology_displacement(token)
                return
        if self._args.hide_show_cycles > 0 and not self._errors:
            self._begin_hide_show_cycle(token)
            return
        self._finish_presentation_sequence(token)

    def _on_probe_transition_finalized(
        self,
        probe: _WindowProbe,
        completion: TransitionCompletion,
    ) -> None:
        if probe.transition_completion is not None:
            self._errors.append(
                f"generation{probe.generation} screen{probe.index} "
                "transition finalized more than once"
            )
            return
        probe.transition_completion = {
            "run_id": completion.run_id,
            "runtime_generation": completion.runtime_generation,
            "outcome": completion.outcome.value,
            "destination_image_identity": (
                completion.destination_image_identity
            ),
            "finalized_at_ns": completion.finalized_at_ns,
            "reason": completion.reason,
        }

    def _begin_hide_show_cycle(self, token: int) -> None:
        if token != self._cycle_token:
            return
        self._active_hide_records = {}
        try:
            for probe in self._probes:
                # Keep a real continuous Quick demand active across the
                # hide/show stress without inventing a visualizer polling owner.
                probe.runtime.frame_pacer.set_transition_active(True)
                geometry = probe.window.geometry()
                self._active_hide_records[id(probe)] = {
                    "cycle": self._hide_show_cycle,
                    "before": _layer_facts(probe),
                    "resume_geometry": list(geometry.getRect()),
                }
                probe.runtime.hide()
        except Exception as exc:
            self._errors.append(
                f"hide/show cycle {self._hide_show_cycle} hide failed: "
                f"{type(exc).__name__}: {exc}"
            )
            self._retire_generation(token)
            return
        self._visibility_deadline = self._visibility_timeout_deadline()
        QTimer.singleShot(10, lambda token=token: self._poll_hidden(token))

    def _poll_hidden(self, token: int) -> None:
        if token != self._cycle_token:
            return
        hidden_ready = True
        for probe in self._probes:
            facts = _layer_facts(probe)
            readiness = probe.runtime.scene_readiness
            if (
                probe.window.isVisible()
                or probe.runtime.phase.value != "paused"
                or not readiness.scene_graph_invalidated
                # The layer stays (its item, its photo), its node and the node's GPU objects go with the scene graph.
                or not facts.get("made")
                or facts.get("closed")
                or facts.get("nodes") != 0
            ):
                hidden_ready = False
                break

        if not hidden_ready:
            if time.monotonic() < self._visibility_deadline:
                QTimer.singleShot(10, lambda token=token: self._poll_hidden(token))
                return
            self._errors.append(
                f"generation{self._generation} hide/show cycle "
                f"{self._hide_show_cycle} did not reach hidden invalidation"
            )
            self._retire_generation(token)
            return

        try:
            for probe in self._probes:
                record = self._active_hide_records[id(probe)]
                record["hidden"] = _layer_facts(probe)
                record["hidden_runtime_state"] = (
                    probe.runtime.describe_runtime_state()
                )
                record["qml_root_preserved_while_hidden"] = (
                    id(probe.scene.scene_root) == probe.qml_root_identity
                )
                probe.runtime.show_on_screen()
                probe.window.setGeometry(*record["resume_geometry"])
                probe.window.update()
        except Exception as exc:
            self._errors.append(
                f"hide/show cycle {self._hide_show_cycle} show failed: "
                f"{type(exc).__name__}: {exc}"
            )
            self._retire_generation(token)
            return
        self._visibility_deadline = self._visibility_timeout_deadline()
        QTimer.singleShot(10, lambda token=token: self._poll_resumed(token))

    def _poll_resumed(self, token: int) -> None:
        if token != self._cycle_token:
            return
        resumed_ready = True
        for probe in self._probes:
            record = self._active_hide_records[id(probe)]
            hidden = record.get("hidden", {})
            facts = _layer_facts(probe)
            if (
                not probe.window.isVisible()
                or probe.runtime.phase.value != "visible"
                or not _reveal_ready(probe.runtime.scene_readiness)
                # A new node, drawing the photo the item kept.
                or not _layer_draws(facts)
                or facts.get("draws", 0) <= hidden.get("draws", 0)
                or facts.get("presentation_identity")
                != probe.replacement_image.identity
                or not probe.runtime.frame_pacer.is_active()
            ):
                resumed_ready = False
                break

        if not resumed_ready:
            if time.monotonic() < self._visibility_deadline:
                QTimer.singleShot(10, lambda token=token: self._poll_resumed(token))
                return
            self._errors.append(
                f"generation{self._generation} hide/show cycle "
                f"{self._hide_show_cycle} did not reach resumed readiness"
            )
            self._retire_generation(token)
            return

        for probe in self._probes:
            record = self._active_hide_records[id(probe)]
            record["resumed"] = _layer_facts(probe)
            record["resumed_runtime_state"] = probe.runtime.describe_runtime_state()
            record["qml_root_preserved_after_resume"] = (
                id(probe.scene.scene_root) == probe.qml_root_identity
            )
            probe.hide_show_cycles.append(record)

        self._hide_show_cycle += 1
        if self._hide_show_cycle < self._args.hide_show_cycles:
            QTimer.singleShot(0, lambda token=token: self._begin_hide_show_cycle(token))
            return
        self._finish_presentation_sequence(token)

    def _finish_presentation_sequence(self, token: int) -> None:
        if token != self._cycle_token:
            return
        if self._args.exit_via_input:
            self._request_exit_via_input(token)
            return
        self._retire_generation(token)

    def _request_exit_via_input(self, token: int) -> None:
        if token != self._cycle_token:
            return
        if not self._probes:
            self._errors.append("input exit requested without an active runtime")
            self._retire_generation(token)
            return

        source = self._probes[0]
        event = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_Escape,
            Qt.KeyboardModifier.NoModifier,
        )
        try:
            QCoreApplication.sendEvent(source.window, event)
        except Exception as exc:
            self._errors.append(
                f"input exit dispatch failed: {type(exc).__name__}: {exc}"
            )
            QTimer.singleShot(0, lambda token=token: self._retire_generation(token))
            return

        if self._exit_sequence is not None:
            self._exit_sequence["source_event_accepted"] = event.isAccepted()
        if self._exit_request_count != 1:
            self._errors.append(
                f"input exit emitted {self._exit_request_count} requests instead of one"
            )
            if not self._exit_retirement_scheduled:
                QTimer.singleShot(0, lambda token=token: self._retire_generation(token))

    def _on_runtime_exit_requested(self, runtime: QuickDisplayRuntime) -> None:
        self._exit_request_count += 1
        if all(probe.runtime is not runtime for probe in self._probes):
            self._errors.append("exit request came from a runtime outside the active set")
            return
        if runtime.runtime_generation != self._generation:
            self._errors.append(
                f"stale exit request generation={runtime.runtime_generation} "
                f"current={self._generation}"
            )
            return

        if self._exit_sequence is None:
            self._exit_sequence = {
                "source_screen_index": runtime.screen_index,
                "source_runtime_generation": runtime.runtime_generation,
                "source_event_accepted": False,
                "request_count": self._exit_request_count,
                "runtime_state_at_request": runtime.describe_runtime_state(),
                "runtime_phases_at_request": [
                    probe.runtime.phase.value for probe in self._probes
                ],
                "retirement_deferred": True,
            }
        else:
            self._exit_sequence["request_count"] = self._exit_request_count

        if self._exit_retirement_scheduled:
            return
        self._exit_retirement_scheduled = True
        token = self._cycle_token
        # Leave the QQuickWindow keyPressEvent stack before beginning teardown.
        QTimer.singleShot(0, lambda token=token: self._begin_exit_retirement(token))

    def _begin_exit_retirement(self, token: int) -> None:
        if token != self._cycle_token:
            return
        self._retire_generation(token)
        sequence = self._exit_sequence
        if sequence is None or not self._probes:
            return

        target = self._probes[-1]
        post_close_event = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_Escape,
            Qt.KeyboardModifier.NoModifier,
        )
        try:
            QCoreApplication.sendEvent(target.window, post_close_event)
        except Exception as exc:
            self._errors.append(
                f"post-close input fence dispatch failed: {type(exc).__name__}: {exc}"
            )
            return
        sequence.update(
            {
                "coordinated_runtime_count": len(self._probes),
                "post_close_event_screen_index": target.index,
                "post_close_event_accepted": post_close_event.isAccepted(),
                "request_count_after_post_close_event": self._exit_request_count,
                "runtime_states_after_admission_close": [
                    probe.runtime.describe_runtime_state() for probe in self._probes
                ],
            }
        )
        if self._exit_request_count != 1:
            self._errors.append(
                "closed Quick input admitted a duplicate exit request"
            )

    def _visibility_timeout_deadline(self) -> float:
        timeout_ms = max(1500, self._args.phase_delay_ms * 8)
        return time.monotonic() + (timeout_ms / 1000.0)

    def _begin_topology_displacement(self, token: int) -> None:
        """Exercise Qt moving one live window onto another physical screen."""

        if token != self._cycle_token:
            return
        try:
            first, second = self._screens[:2]
            displaced = next(probe for probe in self._probes if probe.index == first)
            fallback = next(probe for probe in self._probes if probe.index == second)
            fallback_screen = self._current_screen_by_index[second]
            # Keep a real continuous Quick demand active during displacement;
            # visualizer presentation itself is publication-driven.
            displaced.runtime.frame_pacer.set_transition_active(True)
            self._topology_displacement = {
                "generation": self._generation,
                "displaced_screen_index": displaced.index,
                "fallback_screen_index": fallback.index,
                "expected_identity_before": (
                    displaced.runtime.display_identity.as_dict()
                ),
                "pacer_before": displaced.runtime.frame_pacer.describe(),
                "fallback_refresh_rate_hz": float(fallback_screen.refreshRate()),
                "fallback_window_object_name": fallback.window.objectName(),
            }
            if self._active_topology_generation is not None:
                self._active_topology_generation[
                    "unexpected_screen_displacement"
                ] = self._topology_displacement
            displaced.window.setScreen(fallback_screen)
        except Exception as exc:
            self._errors.append(
                "topology displacement failed: "
                f"{type(exc).__name__}: {exc}"
            )
            self._retire_generation(token)
            return
        self._visibility_deadline = self._visibility_timeout_deadline()
        QTimer.singleShot(
            10,
            lambda token=token: self._poll_topology_displacement(token),
        )

    def _poll_topology_displacement(self, token: int) -> None:
        if token != self._cycle_token:
            return
        first, second = self._screens[:2]
        displaced = next(probe for probe in self._probes if probe.index == first)
        fallback = next(probe for probe in self._probes if probe.index == second)
        fallback_screen = self._current_screen_by_index[second]
        runtime_state = displaced.runtime.describe_runtime_state()
        pacer_state = runtime_state.get("frame_pacer", {})
        scene_state = runtime_state.get("scene_readiness", {})
        input_state = runtime_state.get("input", {})
        visible_on_fallback = [
            probe.window.objectName()
            for probe in self._probes
            if probe.window.isVisible() and probe.window.qt_screen is fallback_screen
        ]
        ready = bool(
            len(displaced.topology_loss_events) == 1
            and displaced.runtime.binding_loss is not None
            and displaced.window.binding_loss is not None
            and not displaced.window.isVisible()
            and displaced.runtime.phase.value == "paused"
            and pacer_state.get("paused")
            and not pacer_state.get("active")
            and pacer_state.get("demands") == ["transition"]
            and not input_state.get("admission_open")
            and scene_state.get("scene_graph_invalidated")
            and displaced.window.qt_screen is fallback_screen
            and visible_on_fallback == [fallback.window.objectName()]
        )
        if not ready and time.monotonic() < self._visibility_deadline:
            QTimer.singleShot(
                10,
                lambda token=token: self._poll_topology_displacement(token),
            )
            return
        if not ready:
            self._errors.append(
                "generation0 displaced runtime did not quiesce on the fallback screen"
            )

        original_loss = displaced.runtime.binding_loss
        displaced.window._on_window_screen_changed(fallback_screen)
        displaced.window._on_window_screen_changed(None)
        duplicate_callbacks_ignored = bool(
            original_loss is not None
            and displaced.runtime.binding_loss is original_loss
            and displaced.window.binding_loss == original_loss
            and len(displaced.topology_loss_events) == 1
        )

        record = self._topology_displacement
        if record is None:
            self._errors.append("topology displacement record was lost")
        else:
            record.update(
                {
                    "topology_loss_signal_count": len(
                        displaced.topology_loss_events
                    ),
                    "topology_loss": (
                        displaced.topology_loss_events[0]
                        if displaced.topology_loss_events
                        else None
                    ),
                    "identity_change_signal_count": len(
                        displaced.display_identity_events
                    ),
                    "duplicate_callbacks_ignored": duplicate_callbacks_ignored,
                    "identity_after_loss": (
                        displaced.runtime.display_identity.as_dict()
                    ),
                    "pacer_after_loss": pacer_state,
                    "runtime_state_after_loss": runtime_state,
                    "actual_window_screen_name_after_loss": str(
                        displaced.window.qt_screen.name()
                        if displaced.window.qt_screen is not None
                        else ""
                    ),
                    "displaced_presenter_active": bool(
                        displaced.window.isVisible()
                        or displaced.runtime.frame_pacer.is_active()
                    ),
                    "visible_presenters_on_fallback": visible_on_fallback,
                }
            )
        self._finish_presentation_sequence(token)

    def _retire_generation(self, token: int) -> None:
        if token != self._cycle_token:
            return
        if self._retirement_started:
            return
        self._retirement_started = True
        if self._args.topology_recreate:
            self._capture_topology_presentation_state()
        for probe in self._probes:
            try:
                if not probe.runtime.close_runtime():
                    self._errors.append(
                        f"generation{probe.generation} screen{probe.index} "
                        "runtime retirement was not admitted"
                    )
            except Exception as exc:
                self._errors.append(
                    f"generation{probe.generation} screen{probe.index} "
                    f"runtime retirement failed: {type(exc).__name__}: {exc}"
                )
        QTimer.singleShot(
            max(1500, self._args.phase_delay_ms * 8),
            lambda token=token: self._retirement_timeout(token),
        )

    def _capture_topology_presentation_state(self) -> None:
        generation_record = self._active_topology_generation
        screens_by_index = (
            {
                int(screen["screen_index"]): screen
                for screen in generation_record["screens"]
            }
            if generation_record is not None
            else {}
        )
        for probe in self._probes:
            image = probe.scene.presentation_image
            if image is None:
                self._errors.append(
                    f"generation{probe.generation} screen{probe.index} "
                    "presentation-state capture found no photo"
                )
                continue
            probe.retired_presentation_identity = image.identity
            screen_key = probe.runtime.display_identity.screen_key
            self._presentation_state_by_screen_key[screen_key] = {
                "generation": probe.generation,
                "presentation_identity": image.identity,
            }
            self._replayed_images[screen_key] = image
            screen_record = screens_by_index.get(probe.index)
            if screen_record is not None:
                screen_record["retired_presentation_identity"] = image.identity

    def _on_runtime_retired(
        self,
        runtime: QuickDisplayRuntime,
        retired_generation: int,
    ) -> None:
        if retired_generation != self._generation:
            self._errors.append(
                f"stale runtime retirement generation={retired_generation} "
                f"current={self._generation}"
            )
            return
        self._retired_runtime_ids.add(id(runtime))
        if len(self._retired_runtime_ids) == len(self._probes):
            token = self._cycle_token
            QTimer.singleShot(0, lambda token=token: self._finish_generation(token))

    def _retirement_timeout(self, token: int) -> None:
        if token != self._cycle_token:
            return
        pending = [
            f"screen{probe.index}:{probe.runtime.phase.value}"
            for probe in self._probes
            if id(probe.runtime) not in self._retired_runtime_ids
        ]
        if pending:
            self._errors.append(
                f"generation{self._generation} retirement timed out: {pending}"
            )
            self._finish_report()

    def _finish_generation(self, token: int) -> None:
        if token != self._cycle_token:
            return
        for probe in self._probes:
            final = {
                "layer_kept": probe.layer is not None,
                "layer_closed": probe.layer is not None and bool(probe.layer.closed),
                "layer_mode_released": probe.layer is not None and probe.layer.mode is None,
                # A retired scene has released its item; a live item must have dropped its layer.
                "item_dropped_layer": getattr(probe.scene, "_background_item", None) is None
                or probe.scene._background_item.native_layer is None,
            }
            initial_capture = probe.initial_capture or {}
            resized_capture = probe.resized_capture or {}
            replacement_capture = probe.replacement_capture or {}
            runtime_state = probe.runtime.describe_runtime_state()
            errors = self._validate_probe(
                probe,
                final,
                initial_capture,
                resized_capture,
                replacement_capture,
                runtime_state,
            )
            self._errors.extend(errors)
            self._reports.append(
                {
                    "index": probe.index,
                    "generation": probe.generation,
                    "screen": probe.screen_name,
                    "runtime_type": type(probe.runtime).__name__,
                    "window_type": type(probe.window).__name__,
                    "display_identity": probe.runtime.display_identity.as_dict(),
                    "runtime_state": runtime_state,
                    "window_state": runtime_state.get("window"),
                    "initial_scene_state": probe.initial_scene_state,
                    "final_scene_state": runtime_state.get("scene"),
                    "final": final,
                    "initial_capture": initial_capture,
                    "resized_capture": resized_capture,
                    "replacement_capture": replacement_capture,
                    "transition_run_id": probe.transition_run_id,
                    "transition_state_at_start": probe.transition_state_at_start,
                    "transition_completion": probe.transition_completion,
                    "stale_transition_rejected": (
                        probe.stale_transition_rejected
                    ),
                    "hide_show_cycles": probe.hide_show_cycles,
                    "presentation_identity_on_construction": (
                        probe.presentation_identity_on_construction
                    ),
                    "presentation_state_replayed": (
                        probe.presentation_state_replayed
                    ),
                    "replayed_from_generation": probe.replayed_from_generation,
                    "retired_presentation_identity": (
                        probe.retired_presentation_identity
                    ),
                    "errors": errors,
                }
            )
        if self._active_topology_generation is not None:
            self._active_topology_generation["retirement_complete"] = all(
                probe.runtime.phase.value == "retired" for probe in self._probes
            )
            # Read again once the runtime roots are destroyed (_complete_generation).
            self._active_topology_generation["render_resources_released"] = False
        self._pending_runtime_root_ids = {
            id(probe.runtime) for probe in self._probes
        }
        self._destroyed_runtime_root_ids = set()
        barrier = {
            "generation": self._generation,
            "expected_runtime_roots": len(self._pending_runtime_root_ids),
            "destroyed_runtime_roots": 0,
            "crossed": False,
            "native_release": None,
            "native_resources_released": False,
            "next_generation_started": False,
            "next_generation_started_after_crossing": False,
        }
        self._active_runtime_root_barrier = barrier
        self._runtime_root_destruction_barriers.append(barrier)
        for probe in self._probes:
            runtime_root_id = id(probe.runtime)
            probe.runtime.destroyed.connect(
                lambda *_args, runtime_root_id=runtime_root_id, token=token: (
                    self._on_runtime_root_destroyed(runtime_root_id, token)
                )
            )
            probe.runtime.deleteLater()
        QTimer.singleShot(
            max(1500, self._args.phase_delay_ms * 8),
            lambda token=token: self._runtime_root_destruction_timeout(token),
        )

    def _on_runtime_root_destroyed(self, runtime_root_id: int, token: int) -> None:
        if token != self._cycle_token:
            return
        if runtime_root_id not in self._pending_runtime_root_ids:
            self._errors.append(
                f"generation{self._generation} destroyed an untracked runtime root"
            )
            return
        self._destroyed_runtime_root_ids.add(runtime_root_id)
        barrier = self._active_runtime_root_barrier
        if barrier is not None:
            barrier["destroyed_runtime_roots"] = len(
                self._destroyed_runtime_root_ids
            )
        if self._destroyed_runtime_root_ids == self._pending_runtime_root_ids:
            if barrier is not None:
                barrier["crossed"] = True
            if self._active_topology_generation is not None:
                self._active_topology_generation[
                    "runtime_root_barrier_crossed"
                ] = True
            QTimer.singleShot(0, lambda token=token: self._complete_generation(token))

    def _runtime_root_destruction_timeout(self, token: int) -> None:
        if token != self._cycle_token:
            return
        pending = self._pending_runtime_root_ids - self._destroyed_runtime_root_ids
        if not pending:
            return
        self._errors.append(
            f"generation{self._generation} runtime-root destruction timed out: "
            f"{len(pending)} pending"
        )
        self._finish_report()

    def _complete_generation(self, token: int) -> None:
        if token != self._cycle_token:
            return
        barrier = self._active_runtime_root_barrier
        if barrier is None or not barrier.get("crossed"):
            self._errors.append(
                f"generation{self._generation} completed before its runtime-root barrier"
            )
            self._finish_report()
            return

        # Every window of the generation is destroyed: the core holds none of its layers and no window host.
        release = _native_release()
        barrier["native_release"] = release
        barrier["native_resources_released"] = release["released"]
        if self._active_topology_generation is not None:
            self._active_topology_generation["render_resources_released"] = release["released"]
        if not release["released"]:
            self._errors.append(
                f"generation{self._generation} left native resources: {release}"
            )
        self._completed_generations += 1
        if self._errors or self._completed_generations >= self._args.generations:
            self._finish_report()
            return
        self._generation += 1
        QTimer.singleShot(0, self._start_generation)

    def _finish_report(self) -> None:
        if self._report_finished:
            return
        self._report_finished = True
        self._errors.extend(self._validate_exit_sequence())
        self._errors.extend(self._validate_runtime_root_barriers())
        self._errors.extend(self._validate_topology_recreate())
        report = {
            "valid": not self._errors,
            "requested_windows": self._args.windows,
            "requested_generations": self._args.generations,
            "requested_hide_show_cycles": self._args.hide_show_cycles,
            "requested_exit_via_input": self._args.exit_via_input,
            "requested_topology_recreate": self._args.topology_recreate,
            "requested_transition_id": self._args.transition_id,
            "requested_transition_direction": self._args.transition_direction,
            "requested_slide_motion_style": self._args.slide_motion_style,
            "exit_sequence": self._exit_sequence,
            "runtime_root_destruction_barriers": (
                self._runtime_root_destruction_barriers
            ),
            "topology_generations": self._topology_generations,
            "topology_replacements": self._topology_replacements,
            "topology_displacement": self._topology_displacement,
            "presentation_state_by_screen_key": (
                self._presentation_state_by_screen_key
            ),
            "native_core_loaded": quick_bootstrap.native_core() is not None,
            "completed_generations": self._completed_generations,
            "physical_screens": len(QGuiApplication.screens()),
            "selected_screen_indices": list(self._screens),
            "created_windows": len(self._reports),
            "concurrent_windows": self._window_count,
            "render_loop": os.environ.get("QSG_RENDER_LOOP"),
            "graphics_api": QQuickWindow.graphicsApi().name,
            "qml_url": self._scene_factory.qml_url.toLocalFile(),
            "qml_loaded": self._scene_factory.is_ready,
            "windows": self._reports,
            "errors": self._errors,
        }
        rendered = json.dumps(report, indent=2, sort_keys=True)
        print(rendered, flush=True)
        if self._args.output is not None:
            self._args.output.parent.mkdir(parents=True, exist_ok=True)
            self._args.output.write_text(rendered + "\n", encoding="utf-8")
        self._app.exit(0 if report["valid"] else 1)

    def _validate_topology_recreate(self) -> list[str]:
        if not self._args.topology_recreate:
            if (
                self._topology_generations
                or self._topology_replacements
                or self._topology_displacement is not None
            ):
                return ["unexpected topology replacement records were created"]
            return []

        errors: list[str] = []
        expected_indices = self._topology_plan()
        if len(self._topology_generations) != len(expected_indices):
            return ["topology recreate did not complete all three generations"]

        retired_identity: dict[tuple[int, str], str] = {}
        window_names: list[str] = []
        for expected_generation, (record, indices) in enumerate(
            zip(self._topology_generations, expected_indices)
        ):
            if record.get("generation") != expected_generation:
                errors.append("topology generation order changed")
            if record.get("selected_screen_indices") != list(indices):
                errors.append(
                    f"generation{expected_generation} selected the wrong QScreens"
                )
            if record.get("construction_after_completed_generations") != (
                expected_generation
            ):
                errors.append(
                    f"generation{expected_generation} constructed before retirement completion"
                )
            if record.get("construction_after_root_barriers") != expected_generation:
                errors.append(
                    f"generation{expected_generation} constructed before root destruction"
                )
            if not record.get("retirement_complete"):
                errors.append(
                    f"generation{expected_generation} did not retire its runtime set"
                )
            if not record.get("render_resources_released"):
                errors.append(
                    f"generation{expected_generation} retained render resources"
                )
            if not record.get("runtime_root_barrier_crossed"):
                errors.append(
                    f"generation{expected_generation} retained runtime roots"
                )
            for screen in record.get("screens", []):
                screen_index = int(screen["screen_index"])
                identity = screen.get("display_identity", {})
                if identity.get("screen_index") != screen_index:
                    errors.append("topology screen identity was renumbered")
                if identity.get("runtime_generation") != expected_generation:
                    errors.append("topology runtime generation identity is stale")
                if screen.get("qml_runtime_generation") != expected_generation:
                    errors.append("topology QML generation identity is stale")
                window_names.append(str(screen.get("window_object_name")))
                retired = screen.get("retired_presentation_identity")
                if retired is None:
                    errors.append("topology presentation state was not captured")
                else:
                    retired_identity[
                        (expected_generation, str(screen["screen_key"]))
                    ] = str(retired)
                replayed_from = screen.get("replayed_from_generation")
                if replayed_from is None:
                    if expected_generation != 0:
                        errors.append("replacement scene did not replay presentation state")
                    continue
                source = retired_identity.get(
                    (int(replayed_from), str(screen["screen_key"]))
                )
                applied = screen["presentation_identity_on_construction"]
                if source is None or source != applied:
                    errors.append("replacement scene replayed stale presentation state")

        if len(window_names) != len(set(window_names)):
            errors.append("topology replacement reused a Quick window owner")

        displacement = self._topology_displacement
        if displacement is None:
            errors.append("topology recreate did not exercise screen displacement")
        else:
            before_identity = displacement.get("expected_identity_before", {})
            after_identity = displacement.get("identity_after_loss", {})
            loss = displacement.get("topology_loss", {})
            before_pacer = displacement.get("pacer_before", {})
            after_pacer = displacement.get("pacer_after_loss", {})
            runtime_after = displacement.get("runtime_state_after_loss", {})
            scene_after = runtime_after.get("scene_readiness", {})
            if displacement.get("topology_loss_signal_count") != 1:
                errors.append("topology loss was not published exactly once")
            if displacement.get("identity_change_signal_count") != 0:
                errors.append("displaced runtime published a fallback identity")
            if not displacement.get("duplicate_callbacks_ignored"):
                errors.append("topology loss was not one-shot across stale callbacks")
            if before_identity != after_identity:
                errors.append("displaced runtime mutated its physical identity")
            if (
                loss.get("screen_index") != self._screens[0]
                or loss.get("runtime_generation") != 0
                or loss.get("expected_screen_key")
                != before_identity.get("screen_key")
            ):
                errors.append("topology loss did not preserve generation identity")
            if before_pacer.get("target_hz") != after_pacer.get("target_hz"):
                errors.append("displaced runtime retargeted its frame pacer")
            if (
                runtime_after.get("phase") != "paused"
                or runtime_after.get("window", {}).get("visible")
                or not after_pacer.get("paused")
                or after_pacer.get("active")
                or runtime_after.get("input", {}).get("admission_open")
            ):
                errors.append("displaced runtime remained presentation-active")
            if (
                runtime_after.get("close_meta_calls_queued")
                or runtime_after.get("window_delete_queued")
                or runtime_after.get("retirement_completed")
                or scene_after.get("qml_objects_retired")
            ):
                errors.append("topology loss bypassed generation retirement barriers")
            if displacement.get("displaced_presenter_active"):
                errors.append("displaced runtime remained a fallback presenter")
            if displacement.get("visible_presenters_on_fallback") != [
                displacement.get("fallback_window_object_name")
            ]:
                errors.append("fallback display retained two active presenters")
        if len(self._topology_replacements) != 2:
            errors.append("topology recreate did not record remove and add replacements")
        else:
            remove_event, add_event = self._topology_replacements
            if len(remove_event.get("removed_screen_keys", [])) != 1 or remove_event.get(
                "added_screen_keys"
            ):
                errors.append("topology removal event is incorrect")
            if len(add_event.get("added_screen_keys", [])) != 1 or add_event.get(
                "removed_screen_keys"
            ):
                errors.append("topology addition event is incorrect")
            for event in self._topology_replacements:
                if not event.get("old_generation_retired"):
                    errors.append("topology replacement started before old retirement")
                if not event.get("old_runtime_root_barrier_crossed"):
                    errors.append("topology replacement started before root destruction")
                if sorted(event.get("replayed_screen_keys", [])) != sorted(
                    event.get("new_screen_keys", [])
                ):
                    errors.append("topology replacement did not replay every selected screen")
        return errors

    def _validate_runtime_root_barriers(self) -> list[str]:
        barriers = self._runtime_root_destruction_barriers
        if len(barriers) != self._completed_generations:
            return ["not every completed generation crossed a runtime-root barrier"]

        errors: list[str] = []
        for position, barrier in enumerate(barriers):
            if not barrier.get("crossed"):
                errors.append(
                    f"generation{barrier.get('generation')} runtime-root barrier was not crossed"
                )
            if barrier.get("destroyed_runtime_roots") != barrier.get(
                "expected_runtime_roots"
            ):
                errors.append(
                    f"generation{barrier.get('generation')} retained runtime roots"
                )
            if position < len(barriers) - 1 and not barrier.get(
                "next_generation_started_after_crossing"
            ):
                errors.append(
                    f"generation{barrier.get('generation')} replacement started before destruction"
                )
        return errors

    def _validate_exit_sequence(self) -> list[str]:
        if not self._args.exit_via_input:
            if self._exit_sequence is not None or self._exit_request_count:
                return ["unexpected input exit occurred during lifecycle smoke"]
            return []

        sequence = self._exit_sequence
        if sequence is None:
            return ["Quick runtime input exit was not observed"]

        errors: list[str] = []
        if sequence.get("request_count") != 1 or self._exit_request_count != 1:
            errors.append("Quick runtime input exit was not emitted exactly once")
        if not sequence.get("source_event_accepted"):
            errors.append("Quick window did not accept the exit key event")
        if sequence.get("source_runtime_generation") != self._generation:
            errors.append("Quick runtime exit used the wrong generation")
        runtime_at_request = sequence.get("runtime_state_at_request", {})
        input_at_request = runtime_at_request.get("input", {})
        if runtime_at_request.get("phase") != "visible":
            errors.append("Quick runtime exit was not observed from a visible runtime")
        if not input_at_request.get("admission_open") or not input_at_request.get(
            "exiting"
        ):
            errors.append("Quick input state did not publish the admitted exit")
        if sequence.get("runtime_phases_at_request") != [
            "visible"
        ] * self._window_count:
            errors.append("Quick runtime teardown began reentrantly inside keyPressEvent")
        if not sequence.get("retirement_deferred"):
            errors.append("Quick runtime exit retirement was not deferred")
        if sequence.get("coordinated_runtime_count") != self._window_count:
            errors.append("Quick input exit did not coordinate the complete runtime set")
        if not sequence.get("post_close_event_accepted"):
            errors.append("closed Quick input did not consume a stale exit event")
        if sequence.get("request_count_after_post_close_event") != 1:
            errors.append("closed Quick input emitted a stale exit request")
        states_after_close = sequence.get("runtime_states_after_admission_close", [])
        if len(states_after_close) != self._window_count:
            errors.append("Quick input exit did not capture every retiring runtime")
        for state in states_after_close:
            if state.get("phase") != "retiring":
                errors.append("Quick input exit left a runtime outside retirement")
            if state.get("input", {}).get("admission_open"):
                errors.append("Quick input remained open after coordinated exit")
            if not state.get("close_meta_calls_queued"):
                errors.append("Quick input exit bypassed queued window teardown")
        return errors

    def _validate_probe(
        self,
        probe: _WindowProbe,
        final: dict[str, Any],
        initial_capture: dict[str, Any],
        resized_capture: dict[str, Any],
        replacement_capture: dict[str, Any],
        runtime_state: dict[str, Any],
    ) -> list[str]:
        prefix = f"generation{probe.generation}.screen{probe.index}"
        errors: list[str] = []
        for name, capture in (
            ("initial", initial_capture),
            ("resized", resized_capture),
            ("replacement", replacement_capture),
        ):
            if capture.get("degraded") or not capture.get("layer"):
                errors.append(f"{prefix} {name}: the background had no native layer (degraded display)")
            elif capture.get("failure") or capture.get("composite_error"):
                errors.append(
                    f"{prefix} {name}: native layer failed: "
                    f"{capture.get('failure') or capture.get('composite_error')}"
                )
        if probe.qml_object_name != "displaySceneRoot":
            errors.append(f"{prefix} did not instantiate DisplayScene.qml")
        if probe.qml_runtime_role != "display-scene":
            errors.append(f"{prefix} QML runtime role is incorrect")
        if probe.qml_screen_index != probe.index:
            errors.append(f"{prefix} QML screen identity is incorrect")
        if probe.qml_runtime_generation != probe.generation:
            errors.append(f"{prefix} QML runtime generation is incorrect")
        initial_scene = probe.initial_scene_state or {}
        if not _reveal_ready(probe.runtime.scene_readiness) and not initial_capture:
            errors.append(f"{prefix} scene never reached explicit reveal readiness")
        initial_readiness = initial_scene.get("readiness", {})
        if not isinstance(initial_readiness, dict) or not (
            initial_readiness.get("frame_presented")
            and initial_readiness.get("qml_root_created")
            and initial_readiness.get("scene_graph_initialized")
        ):
            errors.append(f"{prefix} scene never reached explicit reveal readiness")
        initial_image_state = initial_scene.get("presentation_image")
        if (
            not isinstance(initial_image_state, dict)
            or initial_image_state.get("identity")
            != probe.presentation_image.identity
            or "rgba8" in initial_image_state
        ):
            errors.append(f"{prefix} scene did not expose detached image metadata")
        final_scene = runtime_state.get("scene", {})
        if not isinstance(final_scene, dict):
            final_scene = {}
        final_readiness = final_scene.get("readiness", {})
        if not isinstance(final_readiness, dict):
            errors.append(f"{prefix} final scene readiness is unavailable")
        else:
            if not final_readiness.get("scene_graph_invalidated"):
                errors.append(f"{prefix} scene controller missed invalidation")
            if not final_readiness.get("qml_objects_retired"):
                errors.append(f"{prefix} scene controller retained QML objects")
        identity = probe.runtime.display_identity
        if identity.screen_index != probe.index:
            errors.append(f"{prefix} display identity index is incorrect")
        if identity.runtime_generation != probe.generation:
            errors.append(f"{prefix} display runtime generation is incorrect")
        if identity.name != probe.screen_name:
            errors.append(f"{prefix} display identity name is incorrect")
        if runtime_state.get("phase") != "retired":
            errors.append(f"{prefix} runtime did not reach retired phase")
        if not runtime_state.get("close_meta_calls_queued"):
            errors.append(f"{prefix} runtime did not use queued window teardown")
        if not runtime_state.get("window_delete_queued"):
            errors.append(f"{prefix} window deletion was not queued")
        if not runtime_state.get("retirement_completed"):
            errors.append(f"{prefix} window destruction was not observed")
        transition_at_start = probe.transition_state_at_start or {}
        transition_completion = probe.transition_completion or {}
        final_transition = runtime_state.get("transition", {})
        final_completion = (
            final_transition.get("last_completion", {})
            if isinstance(final_transition, dict)
            else {}
        )
        if not isinstance(final_completion, dict):
            final_completion = {}
        if (
            not transition_at_start.get("active")
            or transition_at_start.get("active_run_id")
            != probe.transition_run_id
            or transition_at_start.get("active_transition_id")
            != self._args.transition_id
            or transition_at_start.get("active_source_identity")
            != probe.presentation_image.identity
            or transition_at_start.get("active_destination_identity")
            != probe.replacement_image.identity
        ):
            errors.append(f"{prefix} transition controller did not admit the run")
        if (
            transition_completion.get("run_id") != probe.transition_run_id
            or transition_completion.get("runtime_generation") != probe.generation
            or transition_completion.get("outcome") != "completed"
            or transition_completion.get("reason") != "deadline"
            or transition_completion.get("destination_image_identity")
            != probe.replacement_image.identity
        ):
            errors.append(f"{prefix} transition did not finalize its destination once")
        if (
            not isinstance(final_transition, dict)
            or final_transition.get("active")
            or not final_transition.get("closed")
            or final_transition.get("completion_count") != 1
            or final_completion.get("run_id") != probe.transition_run_id
        ):
            errors.append(f"{prefix} transition controller did not retire cleanly")
        if replacement_capture.get("runs") != 1 or replacement_capture.get("ticks", 0) < 1:
            errors.append(f"{prefix} native layer did not draw the transition run")
        if replacement_capture.get("run") is not None:
            errors.append(f"{prefix} native layer kept a finished run")
        if final_scene.get("transition_run") is not None:
            errors.append(f"{prefix} scene retained a finalized transition run")
        if final_scene.get("last_transition_run_id") != probe.transition_run_id:
            errors.append(f"{prefix} scene lost its stale-run fence")
        if not probe.stale_transition_rejected:
            errors.append(f"{prefix} scene re-admitted a stale transition run")
        if not final.get("layer_kept"):
            errors.append(f"{prefix} never made its native layer")
        elif not (final.get("layer_closed") and final.get("layer_mode_released")):
            errors.append(f"{prefix} native layer was not closed with its generation")
        if not final.get("item_dropped_layer"):
            errors.append(f"{prefix} background item retained its native layer after retirement")
        if initial_capture.get("nodes") != 1 or resized_capture.get("nodes") != 1:
            errors.append(f"{prefix} native layer did not keep one live node")
        if initial_capture.get("sent") != 1:
            errors.append(f"{prefix} initial image was not sent exactly once")
        if resized_capture.get("sent") != 1:
            errors.append(f"{prefix} stable image was sent again during resize")
        if replacement_capture.get("sent") != 2:
            errors.append(f"{prefix} replacement identity was not sent once")
        if (
            replacement_capture.get("presentation_identity")
            != probe.replacement_image.identity
        ):
            errors.append(f"{prefix} replacement identity did not reach the layer's item")
        if initial_capture.get("rect") == resized_capture.get("rect"):
            errors.append(f"{prefix} native layer was not placed again after resize")
        if resized_capture.get("rect") != [0.0, 0.0, *resized_capture.get("item_size", [])]:
            errors.append(f"{prefix} native layer rect does not cover the resized item")
        if initial_capture.get("item_size") == resized_capture.get("item_size"):
            errors.append(f"{prefix} item geometry did not follow window resize")
        if not resized_capture.get("draws", 0) > initial_capture.get("draws", 0):
            errors.append(f"{prefix} native layer did not draw after resize")
        if len(probe.hide_show_cycles) != self._args.hide_show_cycles:
            errors.append(
                f"{prefix} completed {len(probe.hide_show_cycles)} hide/show cycles; "
                f"expected {self._args.hide_show_cycles}"
            )
        for cycle_index, cycle in enumerate(probe.hide_show_cycles):
            cycle_prefix = f"{prefix}.hide_show{cycle_index}"
            hidden_runtime = cycle.get("hidden_runtime_state", {})
            hidden_layer = cycle.get("hidden", {})
            hidden_window = hidden_runtime.get("window", {})
            hidden_scene = hidden_runtime.get("scene_readiness", {})
            hidden_pacer = hidden_runtime.get("frame_pacer", {})
            resumed_runtime = cycle.get("resumed_runtime_state", {})
            resumed_window = resumed_runtime.get("window", {})
            resumed_scene = resumed_runtime.get("scene_readiness", {})
            resumed_pacer = resumed_runtime.get("frame_pacer", {})
            if hidden_runtime.get("phase") != "paused" or hidden_window.get(
                "visible"
            ):
                errors.append(f"{cycle_prefix} did not become hidden/paused")
            if (
                not hidden_scene.get("scene_graph_invalidated")
                or not hidden_scene.get("qml_root_created")
                or hidden_scene.get("qml_objects_retired")
                or not hidden_scene.get("admission_open")
            ):
                errors.append(
                    f"{cycle_prefix} did not preserve the invalidated QML scene"
                )
            if (
                not hidden_pacer.get("paused")
                or hidden_pacer.get("active")
                or hidden_pacer.get("demands") != ["transition"]
            ):
                errors.append(f"{cycle_prefix} did not preserve paused frame demand")
            if not cycle.get("qml_root_preserved_while_hidden"):
                errors.append(f"{cycle_prefix} replaced its QML root while hidden")
            if hidden_layer.get("nodes") != 0:
                errors.append(f"{cycle_prefix} kept its native node while invalidated")
            if not hidden_layer.get("made") or hidden_layer.get("closed"):
                errors.append(f"{cycle_prefix} lost its native layer while hidden")
            if resumed_runtime.get("phase") != "visible" or not resumed_window.get(
                "visible"
            ):
                errors.append(f"{cycle_prefix} did not become visible again")
            if not (
                resumed_scene.get("frame_presented")
                and resumed_scene.get("scene_graph_initialized")
                and not resumed_scene.get("scene_graph_invalidated")
            ):
                errors.append(f"{cycle_prefix} did not regain reveal readiness")
            if (
                resumed_pacer.get("paused")
                or not resumed_pacer.get("active")
                or resumed_pacer.get("demands") != ["transition"]
            ):
                errors.append(f"{cycle_prefix} did not resume frame demand")
            if not cycle.get("qml_root_preserved_after_resume"):
                errors.append(f"{cycle_prefix} replaced its QML root on resume")
            resumed_layer = cycle.get("resumed", {})
            if (
                resumed_layer.get("presentation_identity")
                != probe.replacement_image.identity
            ):
                errors.append(f"{cycle_prefix} did not keep its photo across the invalidation")
            if not _layer_draws(resumed_layer) or not (
                resumed_layer.get("draws", 0) > hidden_layer.get("draws", 0)
            ):
                errors.append(f"{cycle_prefix} did not draw its photo again on a new node")
        return errors

    def _finish_with_error(self, message: str) -> None:
        print(json.dumps({"valid": False, "errors": [message]}), flush=True)
        self._app.exit(1)


def main(argv: list[str] | None = None) -> int:
    args = _arguments(sys.argv[1:] if argv is None else argv)
    configure_quick_graphics(reason="a2-render-node-smoke")
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("SRPSSQuickRenderNodeSmoke")
    app.setQuitOnLastWindowClosed(False)
    start_tool_backend()
    if quick_bootstrap.native_core() is None:
        print(
            json.dumps(
                {
                    "valid": False,
                    "errors": [
                        "the native core did not load: "
                        f"{quick_bootstrap.degraded_reason() or 'no reason given'}"
                    ],
                }
            ),
            flush=True,
        )
        return 1

    expected_api = quick_bootstrap.active_quick_backend().qt_graphics_api     # the started one (or its fallback)
    if QQuickWindow.graphicsApi().name != expected_api:
        print(
            json.dumps(
                {
                    "valid": False,
                    "errors": [
                        f"Quick graphics API is {QQuickWindow.graphicsApi().name}, "
                        f"expected {expected_api}"
                    ],
                }
            ),
            flush=True,
        )
        return 1

    runner = _SmokeRunner(app, args)
    QTimer.singleShot(0, runner.start)
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
