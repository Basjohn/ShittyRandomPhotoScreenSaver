"""The core's pipelines as data (ABI 92, ``native/core/src/pipeline_door.h``): each noted once as the driver is asked for
it, and made again from the notes before anyone waits for it (``Docs/Tasks/Design/Shader_Preparation.md``).

A recipe is bytes, and its key the BLAKE2b-256 of them: the same in every process on every machine. It names its shaders by
their code (:meth:`Pipelines.code_name`), so whoever keeps a list keeps the packs beside it; the core finds its own shaders
itself. :class:`Preparer` compiles in a process with nothing but a device, :meth:`Pipelines.submit` on the compile threads
of a running window. Both take a :class:`Listed`, and what a file did to it is told, never tried: it is skipped with the
reason. Nothing here converts what it is given: the core refuses another type with a TypeError.
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from types import ModuleType, TracebackType
from typing import NamedTuple

#: Who asked for a pipeline: ``window``, a frame waited for it; ``job``, a field on the job thread; ``twin``, a content's
#: pipeline made ahead of the window; ``list``, a recipe out of a list, or a program the OpenGL warmer links.
ASKERS = ("window", "job", "twin", "list")
#: How a recipe of a list can end, and before that ``waiting`` or ``running``.
ENDS = ("made", "skipped", "failed", "dropped")

class Listed(NamedTuple):
    """One recipe to compile, as it was noted: ``recipe`` must be the bytes that ``key`` was made of. ``packs`` hold its
    shaders (more do no harm; the core's own are in none)."""

    key: bytes
    recipe: bytes
    packs: Sequence[bytes]


class PipelineNote(NamedTuple):
    """The first pipeline of ``key`` that ``asker`` made in this process, and the milliseconds the driver took."""

    key: bytes
    recipe: bytes
    asker: str
    ms: float


class PipelineUse(NamedTuple):
    """What the app calls ``label`` (``CompositeItem.label``) draws with the pipeline of ``key``, whoever made it."""

    label: str
    key: bytes


class PipelineNotes(NamedTuple):
    pipelines: list[PipelineNote]
    uses: list[PipelineUse]


class Prepared(NamedTuple):
    """``skipped``: nothing was asked of the driver, and ``why`` says what this card or this core lacks, or what is wrong
    with the entry."""

    state: str
    ms: float
    why: str


class RecipeList:
    """A list a running window took (:meth:`Pipelines.submit`), until :meth:`drop`."""

    def __init__(self, module: ModuleType, ticket: int) -> None:
        self._module = module
        self._ticket = ticket

    def state(self) -> dict:
        """``left``, and for each of ``recipes`` in the list's order its ``state``, ``ms`` and ``why``. ``dropped``: its
        window went, or :meth:`drop`; whoever still wants it submits it again. Empty after :meth:`drop`."""
        return json.loads(self._module.recipe_list_state(self._ticket))

    def drop(self) -> None:
        """What has not begun never does; a compile that runs ends by itself."""
        self._module.recipe_list_drop(self._ticket)


class Preparer:
    """A device to compile recipes on, one at a time, in a process without a window: after ``NativeCore.vulkan_instance``,
    on the thread that opens it. It may be killed at any moment; what it has compiled is the driver's."""

    def __init__(self, module: ModuleType, null: bool = False) -> None:
        self._module = module
        self.head: dict = json.loads(module.prepare_open(null))

    def prepare(self, listed: Listed) -> Prepared:
        """The GIL is released while the driver works."""
        return Prepared(*self._module.prepare_recipe(listed))

    def close(self) -> None:
        self._module.prepare_close()

    def __enter__(self) -> Preparer:
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self.close()


class Pipelines:
    """``NativeCore.pipelines``: the whole process's, whichever windows it has."""

    def __init__(self, module: ModuleType) -> None:
        self._module = module

    def take_notes(self) -> PipelineNotes:
        """What came since the last call; nothing is told twice. Cheap, and never needed in a frame: at a content's first
        drawn frame, at a pause, at the end."""
        pipelines, uses = self._module.take_pipeline_notes()
        return PipelineNotes([PipelineNote(*note) for note in pipelines], [PipelineUse(*use) for use in uses])

    def in_flight(self) -> int:
        """How many pipelines the process makes at this moment, on any thread, the drawing one's among them."""
        return int(self._module.pipelines_in_flight())

    def state(self) -> dict:
        """The counts by asker, what is held, and what no recipe holds with the reason (diagnostics)."""
        return json.loads(self._module.pipelines_state())

    def facts(self, recipe: bytes) -> dict:
        """``key`` (hex), ``kind``, ``backend``, ``shaders`` (``stage`` and ``code``), ``capabilities`` and what else it
        asks of a card; ValueError for bytes this core does not read (another form: the entry falls out of the list)."""
        return json.loads(self._module.pipeline_recipe_facts(recipe))

    def code_name(self, pack: bytes) -> str:
        """The name recipes give the shader in ``pack``: ``hashlib.blake2b(spirv, digest_size=32)``, hex; ``""`` for bytes
        without one."""
        return str(self._module.shader_code_name(pack))

    def core_shader_names(self) -> dict[str, str]:
        """The core's own shaders by file; they are in no pack, and no list has to bring them."""
        return json.loads(self._module.core_shader_names())

    def head(self, device: int) -> dict:
        """Where a list holds, of a device the core made (its VkDevice handle): ``backend``, ``device_name``, ``vendor_id``,
        ``device_id``, ``driver_version``, ``pipeline_cache_uuid``, ``qt``, ``recipe_form``. Under another head nothing is
        ready; the recipes stay."""
        return json.loads(self._module.pipeline_head(int(device)))

    def preparer(self, *, null: bool = False) -> Preparer:
        """``null``: a harness's, on Qt's Null backend, which needs no card and asks no driver."""
        return Preparer(self._module, null)

    def submit(self, recipes: Sequence[Listed]) -> tuple[RecipeList | None, str]:
        """For the compile threads of one running window: they take one only while nothing of a content's waits, and never
        with the last free thread. ``None`` with the reason where no window has two."""
        ticket, why = self._module.recipe_list_submit(recipes)
        return (RecipeList(self._module, ticket) if ticket else None), str(why)

    def salt(self, number: int) -> None:
        """A harness's: every shader goes to the driver with ``number`` in it (0: as it is), so that no driver knows it.
        Recipes, keys and pictures stay."""
        self._module.pipeline_salt(int(number))

    def self_test(self, salt: int = 1) -> dict:
        """The door on Qt's Null backend (``tests/test_native_core_pipelines.py``)."""
        return json.loads(self._module.pipeline_door_self_test(int(salt)))
