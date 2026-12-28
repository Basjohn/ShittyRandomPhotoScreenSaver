"""One change of the wallpaper over all displays: opened once, its transition chosen once, closed when every display is
done.

The engine opens a batch before it takes a picture from the queue (``mark``), so a second change is refused while one is
on its way. Every display then gets its picture (``present``): the first one directly, each later one by a transition
that all displays share in kind, settings and direction (``resolve``) while each draws its own run from its own seeds; a
display that is covered or paused runs it as a Crossfade (``spec_for``). A running transition always ends by itself. The
batch is over when every display shows its new picture (``close_if_complete``), and
``DisplayManager.transition_batch_idle`` tells the engine.

``DisplayManager`` holds the owner. GUI thread only, but for ``is_open``: the prefetch asks for it from elsewhere."""
from __future__ import annotations

import random
import weakref
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from core.constants.timing import TRANSITION_STAGGER_MS
from core.logging.logger import get_logger
from engine.startup_reveal import desktop_crossfade
from rendering.quick.image_state import PresentationImage
from rendering.quick.transitions.request_resolution import (
    RandomTransitionSelection,
    ResolvedQuickTransitionSpec,
    resolve_quick_transition_spec,
)
from rendering.quick.transitions.run_geometry import has_run_geometry, prepare_display_run_geometry

logger = get_logger(__name__)


class ImageBatch:
    """One manager's batch of image changes. Screens are the displays' ``screen_index``."""

    def __init__(self, manager: Any) -> None:
        self._manager_ref = weakref.ref(manager)
        #: The engine's pick for Random; kept until it is replaced, so Previous, which picks nothing, uses it again.
        self.random_selection: RandomTransitionSelection | None = None
        #: Drawn when the next batch's transition is prepared while idle (``TransitionWarmup``): the batch then meets
        #: the spec the displays warmed and the geometry COMPUTE has built, unless the settings changed meanwhile.
        self.next_seed: int | None = None
        self.is_open = False
        self._forget()

    def _forget(self) -> None:
        self.expected: set[int] = set()             # screens this batch must reach
        self.published: set[int] = set()            # that got their picture, or whose transition to it has started
        self.running: dict[int, str] = {}           # screen -> the picture its running transition ends on
        #: Displays whose run is a Crossfade, read once as the batch opens (``crossfade_rule``): one covered or paused
        #: later keeps the authored effect for this batch and finishes intact, and the other way round.
        self.crossfade_screens: frozenset[int] = frozenset()
        self._spec: ResolvedQuickTransitionSpec | None = None
        self._seed: int | None = None               # every display's run draws its own seeds from it
        self._is_resolved = False

    def end(self) -> None:
        """Forget the batch, whatever it still waited for: its displays are cleared or retired."""
        self.is_open = False
        self._forget()

    # Open and close ---------------------------------------------------------------------------------------------------
    def open(self, screens: Iterable[int]) -> None:
        """Open the batch for ``screens``; one that is open already waits for them too."""
        manager, screens = self._manager_ref(), {int(screen) for screen in screens}
        manager.transition_warmup.cancel()
        if self.is_open:
            self.expected |= screens
            return
        if self.running or manager.has_running_transition():
            raise RuntimeError("cannot admit a new image batch while a Quick transition is active")
        self._forget()
        self.expected = screens
        self.crossfade_screens = self.crossfade_rule()
        self.is_open = True

    def close_if_complete(self) -> bool:
        """Close the batch once every display it was opened for shows its new picture."""
        manager = self._manager_ref()
        if (not self.is_open or self.running or manager.has_running_transition()
                or not self.expected <= self.published):
            return False
        self.end()
        manager.transition_batch_idle.emit()
        return True

    def mark(self, pending: bool, screen: int | None = None) -> None:
        """The engine's word: a change is on its way to ``screen`` (every display when None), or nothing more comes."""
        selected = self._manager_ref()._selected_destination_screen_indices()
        if not selected:
            self.is_open = bool(pending)
        elif pending:
            self.open(selected if screen is None else {int(screen)})
        else:
            # Every picture that started stays; a screen that got none must not hold the batch open for ever.
            self.expected = self.expected & self.published if screen is None else self.expected - {int(screen)}
            if screen is not None:
                self.published.discard(int(screen))
            self.close_if_complete()

    # Its transition ---------------------------------------------------------------------------------------------------
    def crossfade_rule(self) -> frozenset[int]:
        """Screens whose image changes run as a Crossfade: every one while the saver is paused, else the one under the
        Expanded Visualizer. One rule, the pause owner's (``PauseState.crossfade_screens``).

        The covered display stays an ordinary destination of every batch (option C, operator, 30 Nov 2026): the same
        queue, decode, stagger, accounting and duration, only a cheap effect, so the wallpaper under a translucent card
        still changes gently while no authored effect competes with the Visualizer's frame. While paused the rotation
        keeps its interval, which guards against burn-in."""
        manager = self._manager_ref()
        unit = getattr(manager._expanded_display_coordinator, "covered_unit", None)
        return manager.pause.state.crossfade_screens(
            manager._selected_destination_screen_indices(), () if unit is None else (int(unit.screen_index),))

    def resolve_spec(self, selection: RandomTransitionSelection | None, seed: int) -> ResolvedQuickTransitionSpec | None:
        """What the settings ask for, or ``selection`` where they say Random; what is random in it comes from ``seed``."""
        return resolve_quick_transition_spec(self._manager_ref().settings_manager, random_selection=selection,
                                             random_source=random.Random(seed))

    def resolve(self) -> ResolvedQuickTransitionSpec | None:
        """The batch's transition, chosen at the first call: its seed is the one reserved while idle, else a new one."""
        if not self._is_resolved:
            seed, self.next_seed = self.next_seed, None
            self._seed = random.getrandbits(64) if seed is None else seed
            self._spec = self.resolve_spec(self.random_selection, self._seed)
            self._is_resolved = True
            self.prepare_geometry(self._spec, self._seed, self._manager_ref().displays)
        return self._spec

    def is_admissible(self) -> bool:
        """Whether the open batch may go on, asked before the queue or the history moves. The first pictures of all need
        no transition; once a display shows one, the settings must give one."""
        if not self.is_open:
            return False
        if not self._manager_ref().has_presented_image():
            return True
        try:
            return self.resolve() is not None
        except Exception:
            logger.exception("[TRANSITION] Open image batch failed transition preflight")
            return False

    def spec_for(self, display: Any, spec: ResolvedQuickTransitionSpec | None,
                 seed: int | None) -> ResolvedQuickTransitionSpec | None:
        """One display's copy of a batch's ``spec``: run seeds of its own (plan 1D.15), or the Crossfade of the batch's
        duration where ``crossfade_rule`` says so; the open batch goes by what it read as it opened."""
        if spec is None:
            return None
        if int(display.screen_index) in (self.crossfade_screens if self.is_open else self.crossfade_rule()):
            return spec.as_crossfade()
        if seed is None or not spec.has_run_seed:
            return spec
        try:
            # The key display moves bind to, never the index: a display keeps its own sequence across a move.
            key = str(getattr(display.runtime.display_identity, "screen_key", "") or "")
        except (AttributeError, RuntimeError):
            key = ""                                # a retired unit
        if not key:
            logger.warning("[TRANSITION] Display has no stable identity; its run keeps the batch seed screen=%s",
                           display.screen_index)
            return spec
        return spec.for_display(seed, key)

    def prepare_geometry(self, spec: ResolvedQuickTransitionSpec | None, seed: int | None,
                         displays: Iterable[Any]) -> None:
        """Build the runs' fracture geometry on COMPUTE while the pictures are processed: one task that makes each of
        ``displays`` its own set, in order (the next to run first). A set that is there or on its way is not built again.

        The render thread uploads the bytes, waits briefly for a set still on its way, or builds the same bytes itself.
        The key's aspect must be the renderer's own (the background item's size, the R-63 window, never the monitor's),
        or every run misses and builds on the render thread."""
        threads = self._manager_ref()._thread_manager
        if threads is None or spec is None or not has_run_geometry(spec.transition_id):
            return
        jobs: list[tuple[dict[str, object], float]] = []
        for display in displays:
            try:
                width, height = display.transition_logical_size()
            except Exception:
                logger.debug("[TRANSITION] Render size unavailable for geometry preparation", exc_info=True)
                continue
            own = self.spec_for(display, spec, seed)
            if width > 0.0 and height > 0.0 and own.transition_id == spec.transition_id:    # a Crossfade has none
                jobs.append((dict(own.parameters), width / height))
        if not jobs:
            return
        try:
            threads.submit_compute_task(prepare_display_run_geometry, spec.transition_id, tuple(jobs), spec.direction,
                                        category="transition_geometry")
        except Exception:
            logger.debug("[TRANSITION] Geometry preparation not submitted", exc_info=True)

    # Its pictures -----------------------------------------------------------------------------------------------------
    def present(self, display: Any, image: PresentationImage, path: str) -> str:
        """Show ``image`` on ``display``: at once where nothing is shown yet, else by a transition."""
        manager, screen = self._manager_ref(), int(display.screen_index)
        if display.has_running_transition():
            # Never cancelled to make room: the engine refuses a newer picture before it leaves the queue.
            raise RuntimeError(f"screen {screen} still owns an active Quick transition during admitted image publication")
        if not self.is_open:
            self.open({screen})

        source = display.current_image()
        if source is None:
            display.present_captured_image(image)
            self.published.add(screen)
            # Closed before the picture counts as displayed: what waits for the first one runs inside that call and must
            # find the batch idle, or it would wait for the end of a transition that never was.
            self.close_if_complete()
            manager._on_image_displayed(screen, path)
            return "base_published"

        if screen in manager.startup_reveal.desktop_screens and screen not in manager.current_images:
            request = desktop_crossfade().build_request(runtime_generation=int(manager._runtime_generation or 0),
                                                        source_image=source, destination_image=image)
            logger.info("[STARTUP_DESKTOP] Crossfade admitted screen=%s duration_ms=%s", screen, request.duration_ms)
        else:
            spec = self.resolve()
            if spec is None:
                # No permission to flash the picture instead: the one shown stays, and the batch fails loudly.
                logger.error("[TRANSITION] Image batch has no admissible transition; destination withheld screen=%s "
                             "image=%s", screen, path)
                raise RuntimeError(f"screen {screen} image batch has no admissible transition")
            own = self.spec_for(display, spec, self._seed)
            if screen in self.crossfade_screens:
                logger.info("[TRANSITION][BATCH] %s screen=%s runs Crossfade duration_ms=%s (batch effect %s)",
                            "paused" if manager.pause.state.paused else "covered", screen, own.duration_ms,
                            spec.transition_id)
            request = own.build_request(runtime_generation=int(manager._runtime_generation or 0),
                                        source_image=source, destination_image=image)
            # Later displays start later (``image_pipeline``); each run is longer by its own delay, so all look alike.
            late = sorted(self.expected).index(screen) if screen in self.expected else 0
            if late:
                request = replace(request, duration_ms=request.duration_ms + late * TRANSITION_STAGGER_MS)
        display.start_transition(request)
        self.running[screen] = str(path or "")
        self.published.add(screen)
        return "transition_started"

    def fade_to(self, pictures: list[tuple[Any, PresentationImage]]) -> None:
        """Fade each display into a picture that is no wallpaper (the dark of a start that found none), as one batch: a
        change asked for meanwhile is refused and comes after it. A display that shows nothing has its own at once."""
        if not pictures:
            return
        manager = self._manager_ref()
        self.open({int(display.screen_index) for display, _image in pictures})
        for display, image in pictures:
            source = display.current_image()
            try:
                if source is None:
                    display.present_captured_image(image)
                else:
                    display.start_transition(desktop_crossfade().build_request(
                        runtime_generation=int(manager._runtime_generation or 0), source_image=source,
                        destination_image=image))
            except Exception:
                logger.exception("[TRANSITION] The picture before stays screen=%s", display.screen_index)
            self.published.add(int(display.screen_index))
        self.close_if_complete()

    def finalized(self, display: Any, completion: Any) -> None:
        """``display``'s transition has ended: only now does its picture count as displayed."""
        manager, screen = self._manager_ref(), int(display.screen_index)
        path, current = self.running.pop(screen, None), display.current_image()
        wanted = str(completion.destination_image_identity or "")
        if path is not None and current is not None and current.identity == wanted:
            manager._on_image_displayed(screen, path)
        elif path is not None and not manager._retired:
            logger.error("[TRANSITION] Finalized destination was not installed screen=%s expected=%s current=%s",
                         screen, wanted, getattr(current, "identity", None))
        # Closed first: the last display's end makes the batch idle, and the prefetch goes on from the signal, unpolled.
        self.close_if_complete()
        manager.transition_completed.emit(screen)
