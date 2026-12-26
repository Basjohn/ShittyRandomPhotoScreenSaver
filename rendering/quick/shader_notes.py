"""The running app's side of the prepared shaders: it takes its program's name before its Vulkan instance, and has one
``NoteKeeper`` (``core/shader_preparation/notes.py``), made with the first window the native core hosts on Vulkan and told
of the app's quiet moments. On OpenGL there is no keeper yet: a recipe is Vulkan's. Who prepares while Settings is open is
``shaders_ahead.py``'s.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

from core.logging.logger import get_logger

logger = get_logger(__name__)

#: Where the lists lie, in the folder of the core's own cache files.
FOLDER = "prepared"
#: How long after its process a preparer's lock may still stand.
_LOCK_GONE_WITHIN_S = 0.25

_keeper: Any = None
_followed: Followed | None = None


class Followed(NamedTuple):
    """What this process draws with, from its first hosted window on."""

    pipelines: Any
    store: Any
    device: dict
    index: Any                  # () -> ShaderIndex, read on a pool thread
    holds: bool                 # it has the program's store (``holding.py``) and draws on one card: it may judge and prepare


def store_of(core: Any) -> Any:
    """The user's files of this program, beside the core's cache files wherever those are."""
    from core.shader_preparation.lists import Store
    from core.shader_preparation.program import program_name

    return Store(folder_of(core), program_name())


def folder_of(core: Any) -> Path:
    return Path(core.pipeline_cache_directory()) / FOLDER


def take_the_name(core: Any) -> None:
    """Before the app's Vulkan instance, from which on the driver has a store for it: the app goes first, so whatever
    compiles for it ahead ends now, and what is still missing the app compiles itself. Then it takes its program's name
    (``holding.py``). A preparer that was only starting did not hear the call and may have the name by then; it listens
    before it takes it, so a second call reaches it. Where another process has the name, this one draws the same, and
    neither judges nor prepares."""
    from core.shader_preparation import ending, holding

    try:
        store = store_of(core)

        def take() -> bool:
            ended = ending.end_preparer(store.folder)
            if ended:
                logger.info("[SHADERS] The preparer was told to end: the app starts")
            return holding.hold(store.folder, store.program, wait=_LOCK_GONE_WITHIN_S if ended else 0.0)

        if not take() and not take():
            logger.info("[SHADERS] Another %s runs: this one neither judges what is ready nor prepares", store.program)
    except Exception:
        logger.warning("[SHADERS] The program's name could not be taken: nothing is judged or prepared", exc_info=True)


def follow(core: Any, device: int) -> None:
    """Every hosted window's VkDevice: from the first one on the app is followed. It draws the same without it."""
    global _keeper, _followed
    if _keeper is not None:
        if _followed.holds and not _is_the_same_card(core, device):
            logger.info("[SHADERS] The app draws on two cards: it neither judges what is ready nor prepares")
            _keeper.draws_on_two_cards()
            _followed = _followed._replace(holds=False)
        return
    try:
        from core.shader_preparation import holding
        from core.shader_preparation.notes import NoteKeeper
        from core.shader_preparation.shader_index import ShaderIndex

        head = core.pipelines.head(device)
        if not head:
            raise RuntimeError("the core does not know this device")
        store = store_of(core)
        followed = Followed(core.pipelines, store, head,
                            lambda: ShaderIndex.shipped(core.pipelines.core_shader_names().values()),
                            holding.holds(store.folder, store.program))
        _keeper = NoteKeeper(core.pipelines, store, head, followed.index, holds=followed.holds, submit=on_the_pool)
        _followed = followed
    except Exception:
        logger.warning("[SHADERS] What this run draws with is not noted", exc_info=True)


def _is_the_same_card(core: Any, device: int) -> bool:
    try:
        return core.pipelines.head(device) == _followed.device
    except Exception:
        logger.warning("[SHADERS] A window's card could not be asked for", exc_info=True)
        return False


def followed() -> Followed | None:
    """None before the first hosted window, and on OpenGL."""
    return _followed


def on_the_pool(work: Any) -> None:
    from core.threading.manager import ThreadManager

    manager = ThreadManager.get_app_shared()
    if manager is None:
        raise RuntimeError("no pool runs")
    manager.submit_io_task(work)


def quiet_moment() -> None:
    """GUI thread, where nothing the app draws is in the making. Never waits, never raises."""
    if _keeper is not None:
        _keeper.quiet_moment()
