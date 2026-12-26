"""The running app's side of the prepared shaders: its one ``NoteKeeper`` (``core/shader_preparation/notes.py``), made with
the first window the native core hosts on Vulkan and told of the app's quiet moments, and its word to a running preparer. On
OpenGL there is no keeper yet: a recipe is Vulkan's.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core.logging.logger import get_logger

logger = get_logger(__name__)

#: Where the lists lie, in the folder of the core's own cache files.
FOLDER = "prepared"

_keeper: Any = None


def store_of(core: Any) -> Any:
    """The user's files of this program, beside the core's cache files wherever those are."""
    from core.shader_preparation.lists import Store
    from core.shader_preparation.program import program_name

    return Store(_folder(core), program_name())


def _folder(core: Any) -> Path:
    return Path(core.pipeline_cache_directory()) / FOLDER


def end_the_preparer(core: Any) -> None:
    """The app goes first: whatever compiles for it ahead ends now, and what is still missing the app compiles itself.
    Before the app's Vulkan instance: NVIDIA's driver gives a program's store to one process at a time, and a second one of
    its name another, in which nothing is ready (Shader_Preparation.md, "Two of one name")."""
    from core.shader_preparation import ending

    try:
        if ending.end_preparer(_folder(core)):
            logger.info("[SHADERS] The preparer was told to end: the app starts")
    except Exception:
        logger.warning("[SHADERS] A preparer could not be told to end", exc_info=True)


def follow(core: Any, device: int) -> None:
    """From the first hosted window on (its VkDevice): once a process. The app draws the same without it."""
    global _keeper
    if _keeper is not None:
        return
    try:
        from core.shader_preparation.notes import NoteKeeper
        from core.shader_preparation.shader_index import ShaderIndex

        head = core.pipelines.head(device)
        if not head:
            raise RuntimeError("the core does not know this device")
        _keeper = NoteKeeper(core.pipelines, store_of(core), head,
                             lambda: ShaderIndex.shipped(core.pipelines.core_shader_names().values()), submit=_submit)
    except Exception:
        logger.warning("[SHADERS] What this run draws with is not noted", exc_info=True)


def _submit(work: Any) -> None:
    from core.threading.manager import ThreadManager

    manager = ThreadManager.get_app_shared()
    if manager is None:
        raise RuntimeError("no pool runs")
    manager.submit_io_task(work)


def quiet_moment() -> None:
    """GUI thread, where nothing the app draws is in the making. Never waits, never raises."""
    if _keeper is not None:
        _keeper.quiet_moment()
