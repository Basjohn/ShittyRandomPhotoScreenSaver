"""The next transition drawn once, small and out of sight, while the photo before it still stands.

A transition's pipelines are made at its first frame, and until they stand the core keeps the old photo. The device keeps
what a pipeline was made from, so a second making of the same one takes a hundredth of the time: whoever drew the run once
in this window has made it ready. No pipeline knows a size, a photo or a seed, so a stage of a sixteenth of the display's
sides over two plain pictures makes them all.

The rehearsal is the background layer's own run start (``NativeBackgroundLayer``) on a stage beside the window's picture,
so it cannot leave out a pass the run will draw. It is the last unit of the idle warm-up (``BackgroundRenderItem``), once
for a transition and its settings in a window. The core asks for its few frames itself, as for every still whose pipelines
are not made yet; with the frame that drew it the stage goes. GUI thread only.
"""
from __future__ import annotations

from functools import cache
from typing import Any, Hashable

from PySide6.QtCore import QPointF, QSizeF
from PySide6.QtQuick import QQuickItem

from core.logging.logger import get_logger
from rendering.quick.image_state import PresentationImage
from rendering.quick.render.native_background import NativeBackgroundLayer

logger = get_logger(__name__)

#: The display's sides over the stage's: a power of two, so its aspect is the display's to the bit and the run's geometry,
#: which is kept by it, is the one already prepared.
STAGE_SHARE = 16.0
_PICTURE = (256, 144)
#: Frames rendered without the run drawn before the stage goes anyway: far more than a driver that makes every pipeline
#: anew was seen to take.
_FRAMES = 600


def rehearsal_key(spec: Any) -> Hashable:
    """What a rehearsal of ``spec`` stands for: every run of that transition with those settings, whatever its seeds."""
    from rendering.quick.transitions.parameter_resolution import RUN_SEED_FIELDS

    return spec.transition_id, tuple(item for item in spec.parameters if item[0] not in RUN_SEED_FIELDS)


@cache
def _picture(name: str) -> PresentationImage:
    width, height = _PICTURE
    return PresentationImage(identity=f"rehearsal-{name}", source_path="", logical_size=(float(width), float(height)),
                             device_pixel_ratio=1.0, pixel_size=_PICTURE, row_stride=width * 4,
                             rgba8=bytes((96, 96, 96, 255)) * (width * height))


class TransitionRehearsal(NativeBackgroundLayer):
    """One run of ``spec`` at its first place on a stage of its own in ``item`` (the ``BackgroundRenderItem``); ``closed``
    once it was drawn, or could not be. Never raises: the run itself makes whatever is left."""

    LAYER = "content"            # the display's background is one layer, and this is not it
    FADES = False                # nobody sees it

    def __init__(self, core: Any, item: Any, spec: Any) -> None:
        self._stage = stage = QQuickItem(item)
        stage.setObjectName("transitionRehearsal")
        stage.setSize(QSizeF(float(item.width()) / STAGE_SHARE, float(item.height()) / STAGE_SHARE))
        stage.setPosition(QPointF(-2.0 * float(item.width()), 0.0))
        super().__init__(core, stage)
        self._trace = None                                        # no frame of the display's transitions
        self._frames = 0
        self._over = False
        from rendering.quick.transitions.state import TransitionRun

        old, new = _picture("old"), _picture("new")
        self.present(old)
        if not self._over:
            request = spec.build_request(runtime_generation=0, source_image=old, destination_image=new)
            self.transition(TransitionRun.start(run_id=1, request=request, start_ns=int(self._clock_ns()), waiting=True))
        if self._over:
            self.close()

    def _connect_clock(self) -> None:
        """No clock: the run stays at its first place, so each frame is the last one again and only what is still made
        asks for another."""

    def _give_up(self, run: Any, message: str, exc: BaseException) -> None:
        self._stop(message, exc)

    def _fail(self, message: str, exc: BaseException | None = None) -> None:
        self._stop(message, exc)

    def _stop(self, message: str, exc: BaseException | None) -> None:
        """It ends at its next frame, never here: this may be a call from its own item."""
        logger.debug("[TRANSITION] A rehearsal ends early: %s", message, exc_info=exc)
        self._over = True

    def _verdict(self) -> None:
        self._frames += 1
        status = None if self._over else self._mode.composite.content_status()
        if (status is None or status.failing or self._frames >= _FRAMES
                or (status.program_drawn and not self._fields_pending)):
            self.close()
        else:
            self._arm("afterRendering")

    def close(self) -> None:
        if self.closed:
            return
        super().close()
        stage, self._stage = self._stage, None
        try:
            stage.setParentItem(None)
            stage.deleteLater()
        except RuntimeError:
            pass                                                  # its window went first


__all__ = ["STAGE_SHARE", "TransitionRehearsal", "rehearsal_key"]
