"""Loading the native core module, ``_srpss_native_core`` (D5.7): the only code that imports it.

A missing or wrong module fails here, in one place, with one reason (``NativeCoreUnavailable.reason``):

- the module file is not there, or Windows cannot load it (a DLL it needs);
- its own exact-Qt guard refuses the process's Qt (``PyInit__srpss_native_core``: ImportError);
- the Qt it was compiled for, the Qt it runs on and PySide6's Qt are not one version;
- its ABI is not the one this package speaks (``EXPECTED_ABI``; ``native/core/src/abi.h``);
- the CPython stable ABI it was built for is newer than this interpreter;
- its MSVC runtime arrangement is unsupported (``runtime_check``): read from the file before the import, so such a
  module never runs code here, and checked again after it with the compiler version the module reports.
- on Linux amd64, its ELF dependency/version closure or explicitly selected PySide/native mapped origins are
  unsupported (``linux_runtime``); Linux uses these pre/post-import checks instead of MSVC. Source/venv wheels and
  the measured Nuitka layout each retain exact expected origins; a product probe must prove its actual bundle.

Where it is loaded from: by default the package itself (``rendering/native/_srpss_native_core.pyd``, where the product
build places it and where a frozen build carries it); tools and tests name a folder instead (``module_dir``, for
example ``release/native_module`` after a GitHub build). The product loads it only through the backend owner,
``rendering.quick.bootstrap`` (N2.7; a source checkout without the packaged module uses ``release/native_module``);
the host adapter's Python face is ``rendering.native.hosts`` (N2.2).
"""
from __future__ import annotations

import importlib
import importlib.machinery
import importlib.util
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Mapping, Sequence

from rendering.native import runtime_check
from rendering.native.backdrop import NativeBackdrop
from rendering.native.composite import CompositeItem
from rendering.native.hosts import HiddenHost, WindowHost
from rendering.native.packet_reader import (
    PacketReader,
    SchemaTableMismatch,
    python_schema_table,
    reader_config,
    schema_table_differences,
)
from rendering.native.mode import NativeMode, mode_blocks, program_json, schema_table_entry
from rendering.native.pipelines import Pipelines
from rendering.native.spectrum import NativeSpectrum, spectrum_block
from rendering.native.window_frame import WindowFrame

MODULE_NAME = "_srpss_native_core"
PACKAGE_MODULE = f"{__package__}.{MODULE_NAME}"
#: The ABI this package speaks; ``SRPSS_NATIVE_CORE_ABI`` in ``native/core/src/abi.h`` (a test holds them equal).
EXPECTED_ABI = 104  # the frame of a window with a title bar of our own.
HOST_KINDS = ("window", "hidden")


class NativeCoreUnavailable(ImportError):
    """The native core cannot be used in this process; ``reason`` says why, in one sentence."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class NativeCore:
    """The loaded, checked module and what it reported about itself."""

    module: ModuleType = field(repr=False)
    info: Mapping[str, Any]

    @property
    def version(self) -> str:
        return str(self.info["version"])

    @property
    def abi(self) -> int:
        return int(self.info["abi"])

    @property
    def qt_version(self) -> str:
        return str(self.info["qt_compiled"])

    @property
    def path(self) -> Path:
        return Path(str(self.info["module_path"]))

    def attach_host(self, window: Any, kind: str = "window") -> WindowHost:
        """The host adapter's entry for a Qt Quick window the product shows (D5.1): the core's frame driver is connected
        to its ``beforeRendering`` in C++ (D5.2). On Vulkan call it before the window is first shown, with the process
        instance created (:meth:`vulkan_instance`). Refuses anything that is not a live ``QQuickWindow``; a hidden host
        owns its window (:meth:`hidden_host`)."""
        from PySide6.QtQuick import QQuickWindow
        import shiboken6

        if kind not in HOST_KINDS:
            raise ValueError(f"unknown host kind {kind!r} (the hosts are {', '.join(HOST_KINDS)})")
        if kind != "window":
            raise ValueError("a hidden host owns its window: NativeCore.hidden_host(width, height)")
        if not isinstance(window, QQuickWindow) or not shiboken6.isValid(window):
            raise TypeError(f"a host hands over a live QQuickWindow, not {type(window).__name__}")
        return WindowHost(self.module, self.module.host_attach(kind, shiboken6.getCppPointer(window)[0]))

    def window_frame(self, window: Any, *, grip: float, corner: float) -> WindowFrame:
        """The frame of a window with a title bar of our own (``native/core/src/window_frame.h``): once its native window
        exists and before its first show. Windows alone; refused elsewhere."""
        import shiboken6

        return WindowFrame(self.module, self.module.window_frame_attach(shiboken6.getCppPointer(window)[0], float(grip),
                                                                        float(corner)))

    def hidden_host(self, width: int, height: int, *, threaded: bool = True, dpr: float = 1.0,
                    timestamps: bool = False) -> HiddenHost:
        """A hidden host: a Qt Quick window the core drives with a render control on its own render thread
        (``threaded``; False renders on the calling thread, the thread probe's negative control). ``width`` and
        ``height`` are device pixels, laid out in logical pixels at ``dpr``. On Vulkan it runs on a device of the
        module's (create the process instance first). ``timestamps``: Qt's QRhi times its whole frames (the GPU timer's
        frame figure, the only one QRhi gives on D3D11 and D3D12); off, QRhi creates no query objects of its own."""
        if timestamps:
            return HiddenHost(self.module, self.module.host_attach("hidden", 0, int(width), int(height),
                                                                   bool(threaded), float(dpr), True))
        if dpr == 1.0:
            return HiddenHost(self.module, self.module.host_attach("hidden", 0, int(width), int(height),
                                                                   bool(threaded)))
        return HiddenHost(self.module, self.module.host_attach("hidden", 0, int(width), int(height), bool(threaded),
                                                               float(dpr)))

    def composite(self, parent: Any) -> CompositeItem:
        """A composite item (D5.2, N2.4) in the Qt Quick item ``parent``: a scene-graph texture node carrying the
        card's coverage, its surface drawn by the frame driver of a host attached to the parent's window. Placed with
        :meth:`CompositeItem.place` from ``rendering.native.composite.composite_geometry``."""
        from PySide6.QtQuick import QQuickItem
        import shiboken6

        if not isinstance(parent, QQuickItem) or not shiboken6.isValid(parent):
            raise TypeError(f"a composite is placed in a live QQuickItem, not {type(parent).__name__}")
        return CompositeItem(self.module, self.module.composite_create(shiboken6.getCppPointer(parent)[0]))

    def backdrop(self, parent: Any, *, parked: bool = False) -> NativeBackdrop:
        """The card-material backdrop pyramid (N5.7b, ``rendering.native.backdrop``) as an item in the Qt Quick item
        ``parent``: built from the background layer of the parent's window by a frame driver attached to it; ``item``
        is the texture provider ``MaterialSurface`` samples. ``parked``: made with no demand (nothing built)."""
        from PySide6.QtQuick import QQuickItem
        import shiboken6

        if not isinstance(parent, QQuickItem) or not shiboken6.isValid(parent):
            raise TypeError(f"a backdrop is placed in a live QQuickItem, not {type(parent).__name__}")
        handle, address = self.module.backdrop_create(shiboken6.getCppPointer(parent)[0], bool(parked))
        return NativeBackdrop(self.module, handle, address)

    @property
    def pipelines(self) -> Pipelines:
        """Every pipeline the core makes, noted, and made again from the notes (ABI 92)."""
        return Pipelines(self.module)

    def composite_live(self) -> dict:
        """Composite items, surfaces and their QRhi objects alive in the process, the native Spectrum's and the generic
        modes' sources and QRhi objects, and the items' textures (``mode_textures``, ``mode_texture_bytes``, the core's
        copies not yet uploaded ``mode_texture_images``, ``mode_texture_uploads``; lifecycle proofs)."""
        return json.loads(self.module.composite_live())

    def spectrum(self, parent: Any) -> NativeSpectrum:
        """The native Spectrum (N2.5) on a new composite item in ``parent``; place the composite and bind a stream.
        Refused while the module's compiled-in frame schemas differ from this build's (``SchemaTableMismatch``)."""
        differences = schema_table_differences(self.frame_schemas(), python_schema_table())
        if differences:
            raise SchemaTableMismatch(f"{MODULE_NAME}'s frame schemas are not this build's: {'; '.join(differences)}")
        return NativeSpectrum(self.module, self.composite(parent))

    def spectrum_block(self, record: bytes, card: Mapping[str, Any], pack: bytes | None,
                       settings: Mapping[str, Any]) -> tuple[bytes | None, dict]:
        """The SpectrumDraw block the native Spectrum uploads for ``record`` under ``card``, drawn by ``pack`` (None:
        the compiled-in copy) with ``settings`` by name (GPU-free)."""
        return spectrum_block(self.module, record, card, pack, settings)

    def spectrum_block_layout(self, pack: bytes | None = None) -> dict:
        """SpectrumDraw as ``pack`` (None: the module's compiled-in copy) reflects it (size, binding, members) and
        the members the core fills per frame."""
        return json.loads(self.module.spectrum_block_layout(pack))

    def mode(self, parent: Any) -> NativeMode:
        """A generic mode (N2.9, ``rendering.native.mode``) on a new composite item in ``parent``: place the
        composite, give it its program and settings, bind its stream with its schema. Refused while the module's
        compiled-in frame schemas differ from this build's (``SchemaTableMismatch``)."""
        differences = schema_table_differences(self.frame_schemas(), python_schema_table())
        if differences:
            raise SchemaTableMismatch(f"{MODULE_NAME}'s frame schemas are not this build's: {'; '.join(differences)}")
        return NativeMode(self.module, self.composite(parent))

    def mode_blocks(self, schema: Any, passes: Any, settings: Mapping[str, Any], record: bytes,
                    card: Mapping[str, Any] | None, target: tuple[int, int]) -> tuple[list[bytes], dict]:
        """Each pass's block bytes a generic mode uploads for ``record`` under ``card`` into ``target`` pixels
        (GPU-free)."""
        return mode_blocks(self.module, schema, passes, settings, record, card, target)

    def mode_core_members(self) -> dict:
        """The core's conventions as compiled: name -> (components, read from the card)."""
        rows = json.loads(self.module.mode_core_members())["members"]
        return {str(name): (int(components), bool(from_card)) for name, components, from_card in rows}

    def mode_core_values(self, name: str, card: Mapping[str, Any], target: tuple[int, int]) -> list[float]:
        """One core member's numbers for ``card`` (``mode.mode_card``'s keys) and ``target`` pixels, from its own row
        of the conventions (audit N29 round 2, L6); KeyError for a name the core does not fill (never zeros)."""
        from rendering.native.mode import _card

        return list(self.module.mode_core_values(str(name), _card(card), (int(target[0]), int(target[1]))))

    def shaders_ahead(self, program: Mapping[str, Any]) -> tuple[int, int]:
        """The shaders of ``program`` (:meth:`NativeMode.program`'s arguments by name), which an item is about to be given,
        unpacked now on the calling thread, a pool's, while the interpreter runs on (ABI 99): the item takes them from
        there. (Unpacked by this call, held.)"""
        packs = program_json(program["passes"])[1]
        return tuple(self.module.mode_shaders_ahead([pack for pack in packs if pack]))

    def mode_program_layout(self, passes: Any, targets: Any = ()) -> dict:
        """The program's passes, blends, uv inputs, samplers and reflected blocks (GPU-free); N3.1: its scene targets
        and each pass's target, attachments, depth and capture."""
        declared, packs = program_json(passes, targets)
        return json.loads(self.module.mode_program_layout(declared, packs))

    def scene_target_next_allocation(self, current: tuple[int, int], needed: tuple[int, int],
                                     anchored: bool = False) -> tuple[tuple[int, int], str]:
        """N3.1 (D14 point 2, GPU-free): a scene target's next allocation for ``needed`` pixels given ``current``
        ((0, 0): none), and why it changed ("" when it did not). ``anchored``: a surface-sized target of an anchored
        scene, which takes the needed size's bucket and never keeps a larger one."""
        (width, height), reason = self.module.scene_target_next_allocation(
            (int(current[0]), int(current[1])), (int(needed[0]), int(needed[1])), bool(anchored))
        return (int(width), int(height)), str(reason)

    def scene_target_viewport(self, y_up_in_framebuffer: bool, allocation: tuple[int, int],
                              content: tuple[int, int]) -> tuple[int, int, int, int]:
        """N3.1 (D14 point 2, GPU-free): QRhi's viewport of a content in its allocation on a backend whose framebuffer
        is Y-up (OpenGL) or not."""
        return tuple(int(v) for v in self.module.scene_target_viewport(
            bool(y_up_in_framebuffer), (int(allocation[0]), int(allocation[1])), (int(content[0]), int(content[1]))))

    def scene_target_clamp(self, supported: Any, requested: int) -> int:
        """N3.1 (D14 point 7, GPU-free): the largest supported sample count not above ``requested`` (1 when none)."""
        return int(self.module.scene_target_clamp([int(v) for v in supported], int(requested)))

    def scene_sample_counts_control(self, removed: Any = ()) -> None:
        """N3.1, harness only: sample counts taken out of every device's supported set (the clamp's negative control);
        ``()`` restores them."""
        self.module.scene_sample_counts_control([int(v) for v in removed])

    def scene_target_control(self, name: str, value: int = 0) -> None:
        """Harness only: content_at_top / one_pixel_bucket (0/1), allocation_steps (0..32; 0 restores all steps)."""
        self.module.scene_target_control(str(name), int(value))

    def scene_depth_prime_control(self, skip: bool) -> None:
        """N3.1, harness only: the depth's rule C prime skipped (``True``: its negative control under synchronisation
        validation) or restored."""
        self.module.scene_depth_prime_control(bool(skip))

    def scene_resolve_prime_control(self, skip: bool) -> None:
        """N3.1 audit 2 (H1), harness only: the resolves' prime before each run skipped (``True``: its negative control
        under synchronisation validation) or restored."""
        self.module.scene_resolve_prime_control(bool(skip))

    def scene_nearest_first_sample_control(self, first_only: bool) -> None:
        """N3.1 (D14 point 10), harness only: the nearest resolve takes sample 0 instead of the minimum (``True``: its
        negative control) in contents built after the call, or the minimum again."""
        self.module.scene_nearest_first_sample_control(bool(first_only))

    def program_block_pack(self, pack: bytes, block: str, values: Mapping[str, Any]) -> tuple[bytes, dict]:
        """One reflected block of ``pack`` packed from ``values`` by name, as the core packs every block (GPU-free):
        its bytes and facts (``layout``, ``unfilled``); ValueError when a value is refused."""
        from rendering.native.program_values import settings_json

        data, facts = self.module.program_block_pack(bytes(pack), str(block), settings_json(values))
        return bytes(data), json.loads(facts)

    def vulkan_instance(self, *, validation: bool = False, shader_accesses: bool = False) -> dict:
        """The process's Vulkan instance (D6 point 1), before any Vulkan host. ``validation`` (harness only) enables the
        Khronos layer and synchronisation validation when installed; the result says whether it loaded.
        ``shader_accesses`` (harness only, with validation) also turns on the layer's shader-access hazard checks, which
        the layer leaves off by default; ``synchronisation_shader_accesses`` in the result says whether it did."""
        if shader_accesses:
            return json.loads(self.module.vulkan_instance_create(bool(validation), True))
        return json.loads(self.module.vulkan_instance_create(bool(validation)))

    def destroy_vulkan_instance(self) -> dict:
        """After every Vulkan host and window: the teardown steps and the validation messages per phase."""
        return json.loads(self.module.vulkan_instance_destroy())

    def keep_window_devices(self, most: int) -> dict:
        """Up to ``most`` devices of closed windows rest for the next windows instead of being destroyed (ABI 88, the
        product's start; ``0``, as every process begins, destroys each with its window). NVIDIA's driver compiles heavy
        shaders on in the background and holds a device's destruction until it is done: seconds on the GUI thread."""
        return json.loads(self.module.vulkan_keep_window_devices(int(most)))

    def set_vulkan_phase(self, phase: str) -> None:
        """The phase the validation messages that follow are counted under."""
        self.module.vulkan_set_phase(str(phase))

    def process_counters(self) -> dict:
        """Platform process measurements; Linux returns explicit per-metric availability and resident semantics."""
        return json.loads(self.module.process_counters())

    def upscale_availability(self, physical_device: int) -> dict:
        """ABI 91: ``dlss`` and ``fsr`` on a graphics card (a host's ``state()["device"]["physical_device"]``), each
        ``available`` and ``why``, with ``pending`` until the core's probe has answered. Kept for the process, so it
        needs no host that still lives."""
        return json.loads(self.module.upscale_availability(int(physical_device)))

    def live_hosts(self) -> int:
        return int(self.module.live_hosts())

    def frame_schemas(self) -> dict:
        """The frame ABI version, mode codes and native schemas compiled into the module (N2.3)."""
        return json.loads(self.module.frame_schemas())

    def packet_reader(self, mapping_name: str, *, expect: Mapping[str, int] | None = None,
                      controls: tuple[str, ...] = (), schema: Any = None) -> PacketReader:
        """The core's reader of a frame stream (N2.3, D1 and D2) on its own view of the named mapping. ``expect``: the
        stream's identity (runtime and engine generation, activation id, mode code; a slot of another is foreign);
        ``controls``: a harness's negative controls (``READER_CONTROLS``); ``schema``: a generic mode's
        ``NativeSchema`` (or its table entry), admitted beside the compiled ones (N2.9). Refused while the module's
        compiled-in schemas differ from this build's (``SchemaTableMismatch``)."""
        differences = schema_table_differences(self.frame_schemas(), python_schema_table())
        if differences:
            raise SchemaTableMismatch(f"{MODULE_NAME}'s frame schemas are not this build's: {'; '.join(differences)}")
        config = reader_config(expect, tuple(controls))
        if schema is None:
            return PacketReader(self.module, self.module.packet_reader_open(str(mapping_name), config))
        table = schema if isinstance(schema, Mapping) else schema_table_entry(schema)
        return PacketReader(self.module, self.module.packet_reader_open(str(mapping_name), config,
                                                                        json.dumps(dict(table))))

    def packet_reader_live(self) -> dict:
        """Packet readers alive, views mapped and handles: all zero once every reader is closed."""
        return json.loads(self.module.packet_reader_live())

    def job_counts(self) -> dict:
        """The job services' process-wide counts (N3.8, D9): ``job_services``, ``job_threads``, ``jobs_queued``,
        ``jobs_running``, ``job_images`` and ``job_image_bytes`` (outputs held), ``job_releases_pending``,
        ``job_wakeups``, and the windows' ``job_images_retiring``."""
        return json.loads(self.module.job_counts())

    def job_services_state(self, *, with_log: bool = False) -> dict:
        """Every device's job service: its QRhi's facts, its counts and (``with_log``) the last jobs' times."""
        return json.loads(self.module.job_services_state(bool(with_log)))

    def compiles_waiting(self) -> int:
        """How many batches and recipes wait for a compile thread: between two of them ``pipelines.in_flight`` is 0."""
        return sum(int(service["primes"]["queued_batches"]) + int(service["lists"]["waiting"])
                   for service in self.job_services_state().get("services", ()))

    def wait_jobs_idle(self, timeout_ms: int = 5000) -> bool:
        """A harness's wait (never the product's): until no job is queued, running or waiting for its release."""
        return bool(self.module.job_services_wait_idle(int(timeout_ms)))

    def job_service_self_test(self, script: list[dict]) -> dict:
        """The job service's thread, latch, cancellation and teardown under a scripted backend, GPU-free (N3.8)."""
        return json.loads(self.module.job_service_self_test(json.dumps(list(script))))

    def field_recipe_check(self, recipe: dict, packs: list[bytes], blocks: list[bytes]) -> dict:
        """ABI 43, GPU-free: a field recipe's admission against its packs' reflection (``field_recipe.h``): ``{"ok",
        "error"?, "recipe"?}`` with the reflected bindings per dispatch."""
        return json.loads(self.module.field_recipe_check(json.dumps(dict(recipe)), [bytes(p) for p in packs],
                                                         [bytes(b) for b in blocks]))

    def field_counts(self) -> dict:
        """ABI 43: the field recorders' counts (``fields_recorded``, ``field_dispatches``, ``field_pipelines``,
        ``field_recorders``)."""
        return json.loads(self.module.field_counts())

    def raw_vulkan_counts(self) -> dict:
        """N3.6: the raw Vulkan objects the core retired inside a frame (``vulkan_context.h``): ``raw_vulkan_deferred``,
        ``raw_vulkan_released_at_edges``, ``raw_vulkan_released_at_idle`` and ``raw_vulkan_pending``."""
        return json.loads(self.module.raw_vulkan_counts())

    def device_create_failures(self, count: int | None = None) -> dict:
        """N3.6, checkpoint audit 11 M2, harness only: the next ``count`` Vulkan device creations fail as a failed
        ``vkCreateDevice`` does (0 stops; None only reads). Returns ``remaining``, ``forced`` and ``submit_loss`` (the
        lost-submit injection's counts: ``armed``, ``sticky``, ``injected``, ``forwarded``)."""
        return json.loads(self.module.vulkan_device_create_failures(-1 if count is None else int(count)))

    def extension_list_failures(self, failures: int | None = None, incomplete: int | None = None) -> dict:
        """Harness only (ABI 90): the next ``failures`` lists of Vulkan extensions (the instance's, the validation
        layer's, a device's) fail, and the next ``incomplete`` answers of one say it grew between its two calls (0
        stops, None leaves). Returns ``failures`` and ``incomplete``, each with ``remaining`` and ``forced``."""
        return json.loads(self.module.vulkan_extension_list_failures(
            -1 if failures is None else int(failures), -1 if incomplete is None else int(incomplete)))

    def rhi_owned_counts(self) -> dict:
        """N3.6, checkpoint audit 11 L1: the core's QRhi resource wrappers live (``live_total``; ``rhi_owned.h``)."""
        return json.loads(self.module.rhi_owned_counts())

    def pipeline_cache_self_test(self, directory: str | Path) -> dict:
        """N3.6, GPU-free: the core's pipeline cache file (``pipeline_cache.h``) in ``directory``: the format's accept
        and every refusal, the round trip, and two writer threads replacing the file while it is read."""
        return json.loads(self.module.pipeline_cache_self_test(str(directory)))

    def pipeline_cache_directory(self, directory: str | Path | None = None) -> str:
        """N3.6: the directory of the core's pipeline cache file for devices made afterwards (Qt Quick's own,
        ``<CacheLocation>/qtpipelinecache-<abi>``). A ``directory`` (harness only, so a run never touches the user's
        cache) replaces it; ``""`` restores Qt's."""
        if directory is None:
            return str(self.module.pipeline_cache_directory())
        return str(self.module.pipeline_cache_directory(str(directory)))

    def gl_shader_warm(self, sets: Sequence[Sequence[bytes]]) -> int:
        """N5.2h Fix 7, GUI thread, OpenGL only: each stage set (a compute pack, a fragment pack the core draws with its
        triangle, or a vertex and a fragment pack) linked on the core's warmer thread, so Qt's program binary disk cache
        holds the program before a record creates it on the render thread (``gl_warm.h``). Returns the sets queued
        (each set once a process)."""
        return int(self.module.gl_shader_warm([[bytes(pack) for pack in stage_set] for stage_set in sets]))

    def gl_shader_warm_state(self, with_log: bool = False) -> dict:
        """The OpenGL warmer's facts (``gl_warm.h``)."""
        return json.loads(self.module.gl_shader_warm_state(bool(with_log)))

    #: The work a runtime destruction barrier waits for (audit N38 M3): only work in flight, which ends by itself (a job
    #: queued or running, a release queued to its job thread, a replaced output waiting for the frames that sampled it,
    #: which the window renders on its own since M2, or releases at its scene graph's invalidation when it renders no
    #: more, driver or not, and the hidden host at the end of its synchronous frame: ABI 63, R-282. A window hidden with
    #: its scene graph kept would release only at its next frame: the windows hosting native items drop theirs when
    #: hidden, ``rendering/quick/window.py`` and ``ui/studio/surface.py``; a new host must too). What a live item holds (its textures, a job output shown as a front,
    #: a copy not yet uploaded) is not counted: the counts are process-wide, so a native item outside the retiring
    #: generation (another display's background layer, a surviving window) would hold the barrier to its timeout, the
    #: fail-closed exit. Each item's own resources are proved released by its destruction (``composite_live``).
    IN_FLIGHT_WORK = ("jobs_queued", "jobs_running", "job_releases_pending", "job_images_retiring")

    def pending_native_work(self) -> list[dict]:
        """What a runtime destruction barrier waits for in the core (N3.8, the N2.5 audit's L8, narrowed by audit N38
        M3 to ``IN_FLIGHT_WORK``). One entry per kind that is not zero (``{"kind": ..., "count": ...}``); empty when
        nothing is in flight."""
        jobs = self.job_counts()
        counts = {kind: jobs.get(kind, 0) for kind in self.IN_FLIGHT_WORK}
        return [{"kind": f"native_{kind}", "count": int(count)} for kind, count in counts.items() if count]

    def gpu_timer_live(self) -> dict:
        """GPU timers alive in the process and the query objects they hold (``timers``, ``query_pools``,
        ``queries``): all zero while every timer is off (N2.6)."""
        return json.loads(self.module.gpu_timer_live())


def _bind_pyside6_qt() -> str:
    """Load PySide6's Qt first (the DLLs the module must bind to, by name) and return its version."""
    import PySide6
    from PySide6 import QtCore, QtGui, QtQml, QtQuick  # noqa: F401  Qt6Core/Gui/Qml/Quick, PySide6's copies

    if os.name == "nt":
        package = Path(PySide6.__file__).resolve().parent
        if (package / "Qt6Core.dll").is_file():          # a frozen build keeps Qt beside the executable instead
            os.add_dll_directory(str(package))
    return QtCore.qVersion()


def linux_module_filenames() -> frozenset[str]:
    """Interpreter suffixes plus the Linux stable-ABI filename emitted by our native build."""
    return frozenset(MODULE_NAME + suffix for suffix in (*importlib.machinery.EXTENSION_SUFFIXES, ".abi3.so"))


def _module_candidates(folder: Path) -> list[Path]:
    if os.name == "nt":
        return sorted(folder.glob(f"{MODULE_NAME}*.pyd")) if folder.is_dir() else []
    names = linux_module_filenames()
    candidates = sorted(path for path in folder.iterdir() if path.is_file() and path.name in names) if folder.is_dir() else []
    if len(candidates) > 1:
        raise NativeCoreUnavailable(f"ambiguous native core modules in {folder}: "
                                    + ", ".join(path.name for path in candidates))
    return candidates


def _module_file(module_dir: Path | None) -> Path | None:
    """Find the import file without executing it. Linux packaged candidates are always checked explicitly;
    other routes return None when the module is already cached in this process."""
    if module_dir is None:
        if sys.platform == "linux":
            folder = Path(__file__).resolve().parent
            candidates = _module_candidates(folder)
            if not candidates:
                raise NativeCoreUnavailable(f"{MODULE_NAME}: packaged Linux candidate discovery found no accepted "
                                            f"extension in {folder}")
            _loaded_linux_alias(candidates[0])
            return candidates[0]
        if PACKAGE_MODULE in sys.modules:
            return None
        try:
            spec = importlib.util.find_spec(PACKAGE_MODULE)
        except (ImportError, ValueError) as exc:
            raise NativeCoreUnavailable(f"{MODULE_NAME} cannot be imported: {exc}") from exc
        if spec is None:
            raise NativeCoreUnavailable(
                f"{MODULE_NAME} cannot be imported: no {MODULE_NAME}.pyd in {Path(__file__).resolve().parent}")
        if not spec.origin or not Path(spec.origin).is_file():
            raise NativeCoreUnavailable(f"{MODULE_NAME} cannot be imported: the import system names no file for it "
                                        f"({spec.origin!r}), so its MSVC runtime cannot be checked first")
        return Path(spec.origin)
    folder = Path(module_dir)
    candidates = _module_candidates(folder)
    if not candidates:
        suffix = ".pyd" if os.name == "nt" else ".abi3.so"
        raise NativeCoreUnavailable(f"the native core is not built: no {MODULE_NAME}{suffix} in {folder}")
    return None if MODULE_NAME in sys.modules else candidates[0]


def _refuse_by_runtime(problems_of) -> None:
    """The MSVC runtime refusal, before or after the import: the first problem is the one reason."""
    try:
        problems = problems_of()
    except (OSError, ValueError) as exc:
        problems = [f"its MSVC runtime cannot be checked: {exc}"]
    if problems:
        raise NativeCoreUnavailable(f"{MODULE_NAME}'s MSVC runtime: {problems[0]}")


def _check_before_import(path: Path) -> None:
    """The runtime rule from the file alone (``runtime_check.check_file``), so a module it refuses is never imported:
    importing runs the module's code (its ``DllMain``, its static initialisers, ``PyInit``) in this process."""
    if sys.platform == "linux":
        from rendering.native import linux_runtime
        try:
            problems = linux_runtime.check_file(path)
        except (OSError, ValueError) as exc:
            problems = [f"file/dependency inspection failed: {exc}"]
        if problems:
            raise NativeCoreUnavailable(f"{MODULE_NAME}'s Linux runtime: {problems[0]}")
        return
    try:
        problems = runtime_check.check_file(path)
    except (OSError, runtime_check.PeFormatError) as exc:   # not a readable image: Windows could not load it either
        raise NativeCoreUnavailable(f"{MODULE_NAME} cannot be imported: {exc}") from exc
    except ValueError as exc:                               # an image, but not linked by an MSVC 14.x toolset
        problems = [f"its MSVC runtime cannot be checked: {exc}"]
    _refuse_by_runtime(lambda: problems)


def _loaded_linux_alias(path: Path) -> ModuleType | None:
    """The package and explicit-directory names must never load different native images in one process."""
    result = None
    for name in (MODULE_NAME, PACKAGE_MODULE):
        loaded = sys.modules.get(name)
        if loaded is None:
            continue
        origin = getattr(loaded, "__file__", None)
        if not origin or Path(origin).resolve() != path.resolve():
            raise NativeCoreUnavailable(f"{MODULE_NAME} is already loaded from {origin}; "
                                        "a process holds one copy of the module")
        result = loaded
    return result


def _import_module(module_dir: Path | None) -> ModuleType:
    name = MODULE_NAME
    if module_dir is None:
        if sys.platform != "linux":
            return importlib.import_module(PACKAGE_MODULE)
        # Frozen finders need not advertise manually carried abi3 extensions. Use the unique checked file.
        candidates = [_module_file(None)]
        name = PACKAGE_MODULE
    else:
        folder = Path(module_dir)
        candidates = _module_candidates(folder)
        if not candidates:
            suffix = ".pyd" if os.name == "nt" else ".abi3.so"
            raise NativeCoreUnavailable(f"the native core is not built: no {MODULE_NAME}{suffix} in {folder}")
    if sys.platform == "linux":
        reused = _loaded_linux_alias(candidates[0])
        if reused is not None:
            return reused
    if MODULE_NAME in sys.modules:
        loaded = sys.modules[MODULE_NAME]
        if Path(getattr(loaded, "__file__", "")).resolve() != candidates[0].resolve():
            raise NativeCoreUnavailable(
                f"{MODULE_NAME} is already loaded from {loaded.__file__}; a process holds one copy of the module")
        return loaded
    spec = importlib.util.spec_from_file_location(
        name, candidates[0], loader=importlib.machinery.ExtensionFileLoader(name, str(candidates[0])))
    try:
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        if sys.platform == "linux":
            # Both aliases were absent above; a failed initializer must not leave either partially loaded.
            sys.modules.pop(MODULE_NAME if name == PACKAGE_MODULE else PACKAGE_MODULE, None)
        raise
    return module


def checked(module: ModuleType, running_qt: str, *, hexversion: int | None = None,
            runtime_problems=runtime_check.check_module) -> NativeCore:
    """Check an imported module against this process (PySide6's Qt ``running_qt``, this interpreter); the one place
    every check after the import lives."""
    try:
        info = dict(module.runtime_info())
    except Exception as exc:                            # an older module, or one that is not ours
        raise NativeCoreUnavailable(f"{MODULE_NAME} reports nothing about itself ({type(exc).__name__}: {exc})") from exc
    abi = info.get("abi")
    if abi != EXPECTED_ABI:
        raise NativeCoreUnavailable(
            f"{MODULE_NAME} speaks ABI {abi}, rendering.native speaks ABI {EXPECTED_ABI}: the module was built from "
            "another commit; rebuild it from this one")
    compiled, runtime = info.get("qt_compiled"), info.get("qt_runtime")
    if not (compiled == runtime == running_qt):
        raise NativeCoreUnavailable(
            f"{MODULE_NAME} was built for Qt {compiled} and runs on Qt {runtime}, but PySide6 ships Qt {running_qt}")
    limited = info.get("py_limited_api")
    if not isinstance(limited, int) or limited > (sys.hexversion if hexversion is None else hexversion):
        raise NativeCoreUnavailable(f"{MODULE_NAME} needs the CPython stable ABI 0x{limited or 0:08x}, newer than "
                                    f"this interpreter {sys.version.split()[0]}")
    _refuse_by_runtime(lambda: runtime_problems(Path(str(info.get("module_path"))), int(info.get("msc_full_ver") or 0)))
    return NativeCore(module, info)


#: The Linux image this process admitted (its pre-import ELF check and its post-import mapped-origin check passed). A
#: later ``load`` of the same imported image is not judged again: its dependencies were bound at its import, and what
#: the process maps since (a Vulkan driver, NGX's memory copy of the DLSS runtime) cannot change them. Judging the
#: whole process again refused the loaded core under the suite on Vulkan (20 Dec, Debian: dozen's
#: ``/usr/lib/wsl/lib`` mappings, NGX's ``/memfd:`` image), as Windows never re-checks a module already imported.
_ADMITTED_LINUX_IMAGE: list[Path] = []


def load(module_dir: Path | None = None) -> NativeCore:
    """Check, import and check again the native core; raises ``NativeCoreUnavailable`` with the one reason it cannot be
    used. The MSVC runtime rule runs on the file before the import (PySide6's Qt, and with it shiboken6's runtime
    copies, is loaded first, so the copies the module would bind to are the ones checked). Linux source/venv uses
    the same Qt/native/CPython gates with ELF/mapped-origin validation instead of the Windows runtime rule."""
    if os.name != "nt":
        import platform
        if sys.platform != "linux" or platform.machine().lower() not in ("x86_64", "amd64"):
            raise NativeCoreUnavailable("the native core supports Windows or best-effort Linux x86_64")
    running_qt = _bind_pyside6_qt()
    path = _module_file(module_dir)
    admitted = (sys.platform == "linux" and path is not None and _ADMITTED_LINUX_IMAGE
                and _ADMITTED_LINUX_IMAGE[0] == path.resolve() and _loaded_linux_alias(path) is not None)
    if path is not None and not admitted:
        _check_before_import(path)
    try:
        module = _import_module(module_dir)
    except NativeCoreUnavailable:
        raise
    except ImportError as exc:                          # a DLL that does not load, the exact-Qt guard
        if sys.platform == "linux":
            raise NativeCoreUnavailable(f"{MODULE_NAME}: explicit Linux extension import refused for {path}: {exc}") from exc
        raise NativeCoreUnavailable(f"{MODULE_NAME} cannot be imported: {exc}") from exc
    imported = getattr(module, "__file__", None)
    if path is not None and imported and os.path.normcase(Path(imported).resolve()) != os.path.normcase(path.resolve()):
        raise NativeCoreUnavailable(f"{MODULE_NAME} was imported from {imported}, not from {path}, the file checked "
                                    "before the import")
    if sys.platform == "linux":
        from rendering.native import linux_runtime
        # Reuse the one Qt/native/CPython ABI gate. Linux's ELF and native-origin checks replace MSVC only.
        core = checked(module, running_qt, runtime_problems=lambda _path, _msc: [])
        if imported and _ADMITTED_LINUX_IMAGE and _ADMITTED_LINUX_IMAGE[0] == Path(imported).resolve():
            return core                 # the image this process admitted (an explicit folder imports nothing again)
        try:
            if not imported:
                raise ValueError("the imported module names no own-image file")
            problems = linux_runtime.module_problems(dict(core.info), Path(imported))
        except (OSError, ValueError) as exc:
            problems = [f"native origin inspection failed: {exc}"]
        if problems:
            raise NativeCoreUnavailable(f"{MODULE_NAME}'s Linux runtime: {problems[0]}")
        if not _ADMITTED_LINUX_IMAGE:   # a process holds one image of the module: the first one admitted
            _ADMITTED_LINUX_IMAGE.append(Path(imported).resolve())
        return core
    return checked(module, running_qt)
