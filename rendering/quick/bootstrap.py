"""Deterministic process bootstrap for the production Qt Quick presenter.

Environment selection is deliberately separated from Qt configuration so the
render loop and QML root can be fixed before importing Qt.  Graphics and
surface selection must still happen before QApplication and before any Quick
window or scene graph is created.

The one backend owner (D10 point 1, N2.7). This module chooses the process's Qt Quick
graphics backend once, and every answer about it comes from here (:func:`active_quick_backend`):

- The product start (``main.py``'s RUN and CONFIG, never PREVIEW, which shows nothing:
  ``configure_quick_graphics(from_setting=True)``) runs the Graphics Backend
  setting (Settings -> Display, ``display.render_backend_mode``: ``core.settings.render_backend``), read once here
  before Qt exists; a change applies at the next start. The diagnostic switch ``--graphics-backend=<name>``
  (``core.diagnostics.experiment_flags``, never an environment variable) overrides it for that run.
  Every other caller (tests, tools, harnesses) names its backend or runs the switch, else the setting's default,
  Vulkan (OpenGL is only its fallback): none of them reads the operator's profile.
- On Vulkan every product Qt Quick window renders on a device of the native core's, given to it before its first
  show (D6 points 1 and 2: :func:`host_or_quit_quick_window`); the process's Vulkan instance is the module's, made
  after the application and before any window (:func:`start_quick_backend`).
- The start-up fallback (D6 point 5): a Vulkan start that cannot load the module or create the instance runs on
  OpenGL at once, before any window exists, and says so; the next start asks for Vulkan again, since that failure
  costs it nothing (operator, 26 Dec: OpenGL is the last resort). Only a Vulkan start that could show no picture (a
  window the core could not host, or a process that died before its first frame, as a driver crashing at device
  creation would leave it) is remembered in one owned place, a small record per start in the state folder beside the
  settings (``<data root>/state/graphics_backend/<product>/``): that product's next start runs on OpenGL and says why,
  and the one after tries Vulkan again. The Graphics Backend setting is never written by any of this. There is never a teardown from
  Vulkan to OpenGL in a running process. Every fallback is loud: the failed start logs CRITICAL, a start sent to
  OpenGL by an earlier failure logs ERROR (operator, 29 Nov).
  Only the product start reads and writes those records (a caller naming its own ``start_state_dir`` keeps its own);
  every other Vulkan caller keeps none and is never sent to OpenGL by one, so a tool's failure is its own and loud.
  A record is pending only while the start can still crash: the first frame, Qt's quit, or a normal interpreter
  exit (``atexit``: an early return, ``sys.exit``, an exception) removes it; a hard crash or a kill leaves it.
- Keep one native hidden host. Qt's threaded render control retains 2 handles and 1 USER object per create and
  destroy on OpenGL (J1). Only an idle capture exceeding the high-water extent on a newly supported display
  size can retire it in product use. See :func:`native_hidden_host`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
import atexit
import json
import os
from pathlib import Path
import re
import sys
import threading
from typing import Any
import weakref


QUICK_RENDER_LOOP = "threaded"
QUICK_TEXT_ANTIALIASING = "gray"
QUICK_OPENGL_VERSION = (4, 6)
QUICK_GLSL_VERSION = (4, 60)
QUICK_SWAP_INTERVAL = 0
QUICK_QML_IMPORT_ENV = "QML_IMPORT_PATH"
#: The Qt Quick backends the owner can run (``--graphics-backend`` names the same pair).
QUICK_BACKENDS = ("opengl", "vulkan")
_QT_GRAPHICS_API_NAMES = {"opengl": "OpenGL", "vulkan": "Vulkan"}
#: The start records' folder under the state folder, and the prefix of each record (one file per Vulkan start).
START_RECORD_FOLDER = "graphics_backend"
START_RECORD_PREFIX = "vulkan_start_"
#: The devices of closed windows kept for the next ones: one a display, and room for one whose job thread still compiles
#: (a layout loaded again and again while a scene's shaders compile). The next windows take them, so few ever rest.
_KEPT_WINDOW_DEVICES = 8

# These are the 4.6 foundation primitives used by scene3d consumers or admitted
# for its next slices. Naming them here makes startup rejection and the diagnostic
# record explicit without adding extension scans or frame-time driver queries.
_REQUIRED_GL_ENTRY_POINTS: dict[str, tuple[str, ...]] = {
    "direct_state_access": (
        "glCreateBuffers",
        "glNamedBufferStorage",
        "glNamedBufferSubData",
        "glCreateVertexArrays",
        "glVertexArrayVertexBuffer",
        "glEnableVertexArrayAttrib",
        "glVertexArrayAttribFormat",
        "glVertexArrayAttribBinding",
        "glCreateTextures",
        "glTextureStorage2D",
        "glProgramUniform1i",
        "glBindTextures",
        "glBindTextureUnit",
        "glTextureStorage2DMultisample",
        "glTextureParameteri",
        "glGenerateTextureMipmap",
        "glCreateFramebuffers",
        "glNamedFramebufferTexture",
        "glNamedFramebufferDrawBuffers",
        "glCheckNamedFramebufferStatus",
        "glCreateRenderbuffers",
        "glNamedRenderbufferStorageMultisample",
        "glNamedFramebufferRenderbuffer",
    ),
    "immutable_storage": ("glTexStorage2D", "glBufferStorage"),
    "shader_storage_buffers": ("glBindBufferBase",),
    "persistent_streaming": (
        "glMapNamedBufferRange",
        "glBindBuffersRange",
        "glBindBuffersBase",
        "glFenceSync",
        "glClientWaitSync",
        "glDeleteSync",
    ),
    "compute": ("glDispatchCompute", "glMemoryBarrier", "glBindImageTexture"),
}
_validated_contexts_lock = threading.Lock()
_validated_contexts: dict[
    int,
    tuple[weakref.ReferenceType[Any], "QuickOpenGLRuntimeInfo"],
] = {}
# (vendor, renderer) of the last validated production context. Unlike the context cache it
# outlives the windows, so Settings (opened after they close) and the 3D Detail ``Auto``
# resolution still know the GPU. One reference assignment; readers take it as is.
_last_validated_gpu: tuple[str, str] | None = None


def last_validated_gpu() -> tuple[str, str] | None:
    """(GL vendor, GL renderer) of the last validated context, or None before the first."""
    return _last_validated_gpu


@dataclass(frozen=True)
class QuickBootstrapState:
    """Resolved process-level presentation configuration."""

    render_loop: str
    graphics_api: str
    qml_root: Path
    surface_format: Any


@dataclass(frozen=True)
class QuickOpenGLRuntimeInfo:
    """One actual production-context OpenGL capability record."""

    requested_gl: tuple[int, int]
    requested_glsl: tuple[int, int]
    actual_gl: tuple[int, int]
    actual_glsl: tuple[int, int]
    vendor: str
    renderer: str
    capabilities: tuple[tuple[str, bool], ...]


def _gl_text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value or "")


def _gl_version(value: str, *, label: str) -> tuple[int, int]:
    match = re.search(r"(\d+)\.(\d+)", value)
    if match is None:
        raise RuntimeError(f"OpenGL {label} version was not reported: {value!r}")
    return int(match.group(1)), int(match.group(2))


def _has_resolved_entry_point(gl_api: Any, name: str) -> bool:
    """Reject PyOpenGL's callable-but-unresolved null entry-point wrappers."""

    entry_point = getattr(gl_api, name, None)
    try:
        return callable(entry_point) and bool(entry_point)
    except Exception:
        return False


def _qt_gl_string_reader(context: Any):
    """Resolve glGetString from this current Qt context, using the platform GL calling convention."""
    import ctypes

    address = context.getProcAddress(b"glGetString")
    if not address:
        raise RuntimeError("current Qt OpenGL context cannot resolve glGetString")
    function_type = ctypes.WINFUNCTYPE if sys.platform == "win32" else ctypes.CFUNCTYPE
    return function_type(ctypes.c_char_p, ctypes.c_uint)(int(address))


def _retire_validated_context(
    context_key: int,
    context_ref: weakref.ReferenceType[Any],
) -> None:
    """Forget one exact context wrapper without disturbing a reused key."""

    with _validated_contexts_lock:
        entry = _validated_contexts.get(context_key)
        if entry is not None and entry[0] is context_ref:
            _validated_contexts.pop(context_key, None)


def validate_current_opengl_context(
    *,
    reason: str,
    context: Any | None = None,
    gl_api: Any | None = None,
) -> QuickOpenGLRuntimeInfo:
    """Log and enforce the actual current 4.6-Core production context once.

    Call only at an existing render-thread context-initialisation boundary. This
    queries driver state once per context; it is intentionally never a frame
    path or a compatibility/fallback selector.
    """

    if context is None:
        from PySide6.QtGui import QOpenGLContext

        context = QOpenGLContext.currentContext()
    if context is None:
        raise RuntimeError(
            f"OpenGL 4.6 Core validation has no current context ({reason})"
        )

    context_key = id(context)
    destroyed = getattr(context, "destroyed", None)
    try:
        probe_ref = weakref.ref(context)
    except TypeError:
        probe_ref = None
    can_cache = probe_ref is not None and callable(getattr(destroyed, "connect", None))
    if can_cache:
        with _validated_contexts_lock:
            cached = _validated_contexts.get(context_key)
            if cached is not None:
                cached_ref, cached_result = cached
                if cached_ref() is context:
                    return cached_result
                # A wrapper can disappear before the C++ context emits
                # destroyed. Never let an id-reused wrapper inherit its record.
                if _validated_contexts.get(context_key) is cached:
                    _validated_contexts.pop(context_key, None)

    if gl_api is None:
        get_string = _qt_gl_string_reader(context)
        actual_gl_text = _gl_text(get_string(0x1F02))  # GL_VERSION
        actual_glsl_text = _gl_text(get_string(0x8B8C))  # GL_SHADING_LANGUAGE_VERSION
        vendor = _gl_text(get_string(0x1F00))  # GL_VENDOR
        renderer = _gl_text(get_string(0x1F01))  # GL_RENDERER
        entry_available = lambda name: bool(context.getProcAddress(name.encode("ascii")))
    else:
        actual_gl_text = _gl_text(gl_api.glGetString(gl_api.GL_VERSION))
        actual_glsl_text = _gl_text(gl_api.glGetString(gl_api.GL_SHADING_LANGUAGE_VERSION))
        vendor = _gl_text(gl_api.glGetString(gl_api.GL_VENDOR))
        renderer = _gl_text(gl_api.glGetString(gl_api.GL_RENDERER))
        entry_available = lambda name: _has_resolved_entry_point(gl_api, name)
    actual_gl = _gl_version(actual_gl_text, label="driver")
    actual_glsl = _gl_version(actual_glsl_text, label="shading-language")

    fmt = context.format()
    profile_name = getattr(fmt.profile(), "name", str(fmt.profile()))
    context_version = (int(fmt.majorVersion()), int(fmt.minorVersion()))
    capabilities = tuple(
        (name, all(entry_available(entry_point) for entry_point in entry_points))
        for name, entry_points in _REQUIRED_GL_ENTRY_POINTS.items()
    )
    missing_capabilities = tuple(name for name, present in capabilities if not present)
    valid = (
        context_version >= QUICK_OPENGL_VERSION
        and actual_gl >= QUICK_OPENGL_VERSION
        and actual_glsl >= QUICK_GLSL_VERSION
        and profile_name == "CoreProfile"
        and not missing_capabilities
    )
    if not valid:
        details = (
            f"requested_gl={QUICK_OPENGL_VERSION[0]}.{QUICK_OPENGL_VERSION[1]} "
            f"requested_glsl={QUICK_GLSL_VERSION[0]}.{QUICK_GLSL_VERSION[1]:02d} "
            f"context_gl={context_version[0]}.{context_version[1]} "
            f"actual_gl={actual_gl_text or '<missing>'} "
            f"actual_glsl={actual_glsl_text or '<missing>'} "
            f"profile={profile_name} vendor={vendor or '<missing>'} "
            f"renderer={renderer or '<missing>'} "
            f"missing_capabilities={','.join(missing_capabilities) or '<none>'}"
        )
        from core.logging.logger import get_logger

        get_logger(__name__).critical(
            "[QUICK_GL] OpenGL 4.6 Core production requirement failed reason=%s %s",
            reason,
            details,
        )
        raise RuntimeError(
            "OpenGL 4.6 Core production requirement was not met; no renderer "
            f"fallback is available ({details})"
        )

    result = QuickOpenGLRuntimeInfo(
        requested_gl=QUICK_OPENGL_VERSION,
        requested_glsl=QUICK_GLSL_VERSION,
        actual_gl=actual_gl,
        actual_glsl=actual_glsl,
        vendor=vendor,
        renderer=renderer,
        capabilities=capabilities,
    )
    global _last_validated_gpu
    _last_validated_gpu = (vendor, renderer)
    if can_cache:
        # Both callbacks capture only the weak reference and integer key. Their
        # identity check prevents a delayed former wrapper/context callback from
        # deleting a newer wrapper's entry when Python recycles an object id.
        context_ref = weakref.ref(
            context,
            lambda retired_ref: _retire_validated_context(context_key, retired_ref),
        )
        destroyed.connect(
            lambda *_args: _retire_validated_context(context_key, context_ref)
        )
        with _validated_contexts_lock:
            _validated_contexts[context_key] = (context_ref, result)

    from core.logging.logger import get_logger

    get_logger(__name__).info(
        "[QUICK_GL] validated reason=%s requested_gl=%s.%s requested_glsl=%s.%02d "
        "actual_gl=%s actual_glsl=%s vendor=%s renderer=%s capabilities=%s",
        reason,
        QUICK_OPENGL_VERSION[0],
        QUICK_OPENGL_VERSION[1],
        QUICK_GLSL_VERSION[0],
        QUICK_GLSL_VERSION[1],
        actual_gl_text,
        actual_glsl_text,
        vendor,
        renderer,
        ",".join(f"{name}={present}" for name, present in capabilities),
    )
    return result


def validate_or_quit_current_opengl_context(
    *,
    reason: str,
    context: Any | None = None,
    gl_api: Any | None = None,
) -> QuickOpenGLRuntimeInfo:
    """Fail closed through the established queued quit authority on incompatibility."""

    try:
        return validate_current_opengl_context(
            reason=reason,
            context=context,
            gl_api=gl_api,
        )
    except Exception:
        # A Python virtual callback failure can otherwise leave an empty Quick
        # window alive. Queue native application termination so no renderer
        # fallback or blank presentation continues after a floor rejection.
        from core.logging.logger import get_logger
        from engine.runtime_destruction import request_application_quit

        get_logger(__name__).critical(
            "[QUICK_GL] terminating after OpenGL 4.6 Core validation failure "
            "reason=%s",
            reason,
            exc_info=True,
        )
        request_application_quit("quick_gl_capability_incompatible")
        raise


@lru_cache(maxsize=1)
def quick_qml_root() -> Path:
    """Return the package-owned root for runtime QML data and imports (resolved once: a ``realpath`` is a disk call, and
    a transition's run names each of its packs under it)."""

    return Path(__file__).resolve().parent / "qml"


def _prepend_environment_path(name: str, path: Path) -> None:
    resolved = str(path.resolve())
    existing = [part for part in os.environ.get(name, "").split(os.pathsep) if part]
    resolved_key = os.path.normcase(os.path.normpath(resolved))
    if any(
        os.path.normcase(os.path.normpath(part)) == resolved_key
        for part in existing
    ):
        return
    os.environ[name] = os.pathsep.join((resolved, *existing))


def configure_quick_environment() -> Path:
    """Fix the Quick render loop and package QML root before Qt startup."""

    root = quick_qml_root()
    if not root.is_dir():
        raise RuntimeError(f"Qt Quick QML root is unavailable: {root}")

    # This is a production architecture choice, not a user/runtime fallback.
    os.environ["QSG_RENDER_LOOP"] = QUICK_RENDER_LOOP
    # Qt's distance-field text starts with subpixel (LCD) edges and turns grayscale the first time a text node is
    # updated, for good; a live settings change then never matches a fresh bind. Grayscale from the first frame
    # makes every text one render path (operator, 5 Dec: no visible difference, choose by architecture).
    os.environ["QSG_DISTANCEFIELD_ANTIALIASING"] = QUICK_TEXT_ANTIALIASING
    _prepend_environment_path(QUICK_QML_IMPORT_ENV, root)
    return root


def configure_quick_graphics(
    *,
    reason: str = "quick-bootstrap",
    backend: str | None = None,
    start_state_dir: Path | None = None,
    from_setting: bool = False,
) -> QuickBootstrapState:
    """Select the production Quick graphics API and global surface format.

    This function intentionally fails if a Qt application already exists.  A
    late call could leave an already-created Quick scene on a different render
    loop, graphics API, or surface format and would make the process topology
    nondeterministic.

    The backend is the owner's choice (:func:`active_quick_backend`): ``backend`` names the request, else the
    diagnostic switch does (``--graphics-backend``), else, with ``from_setting`` (the product start only), the
    Graphics Backend setting, else its default, Vulkan. Every backend gets the same OpenGL surface format
    and application attributes, so a Vulkan start that falls back before any window exists runs exactly the OpenGL
    product configuration. ``start_state_dir`` is where Vulkan start records live; when None, only the product start
    (``from_setting``) keeps them, in the product's state folder. Every other caller keeps none: a tool's or test's
    Vulkan failure is its own, never remembered for the product, and the product's records never send it to OpenGL.
    """

    qml_root = configure_quick_environment()

    # Keep these imports local: configure_quick_environment() must be callable
    # before the process imports Qt at all.
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtGui import QSurfaceFormat
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

    if QCoreApplication.instance() is not None:
        raise RuntimeError(
            "Qt Quick graphics bootstrap must run before QApplication creation"
        )

    chosen = _choose_quick_backend(backend, start_state_dir,
                                   setting_reader=_read_backend_setting if from_setting else None,
                                   product_start=from_setting)

    from rendering.gl_format import build_surface_format

    QCoreApplication.setAttribute(
        Qt.ApplicationAttribute.AA_UseDesktopOpenGL,
        True,
    )
    QCoreApplication.setAttribute(
        Qt.ApplicationAttribute.AA_ShareOpenGLContexts,
        True,
    )

    surface_format, _preferences = build_surface_format(reason=reason)
    surface_format.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    surface_format.setVersion(*QUICK_OPENGL_VERSION)
    surface_format.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    # Keep the established Quick-era uncapped swap policy. Installed two-display
    # validation rejected forcing swapInterval=1: mixed-refresh presentation lost
    # headroom and user-visible pacing/interactivity regressed materially. The
    # display-local Quick pacer and scene demand remain the presentation owners.
    surface_format.setSwapInterval(QUICK_SWAP_INTERVAL)
    QSurfaceFormat.setDefaultFormat(surface_format)

    if chosen.api == "vulkan":
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Vulkan)
    else:
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.OpenGL)

    return QuickBootstrapState(
        render_loop=os.environ["QSG_RENDER_LOOP"],
        graphics_api=chosen.qt_graphics_api,
        qml_root=qml_root,
        surface_format=surface_format,
    )


# ------------------------------------------------------------------------------------------- the backend owner (N2.7)


@dataclass(frozen=True)
class QuickBackend:
    """The Qt Quick graphics backend this process runs: the one owner's answer (D10 point 1)."""

    # Vulkan is the default backend and OpenGL only its fallback, so a process that has not started one reports Vulkan
    # (the Graphics Backend setting's canonical default, ``core.settings.render_backend``).
    api: str = "vulkan"          # what the process runs: one of QUICK_BACKENDS
    requested: str = "vulkan"    # what was asked for (the diagnostic switch, else the setting, else the default)
    reason: str = ""             # why ``api`` is not ``requested``; "" when it is
    requested_by: str = "default"  # who asked: "argument" (a caller or the switch), "setting" or "default"

    @property
    def qt_graphics_api(self) -> str:
        """Qt's name for it (``QSGRendererInterface.GraphicsApi``)."""
        return _QT_GRAPHICS_API_NAMES[self.api]

    @property
    def fell_back(self) -> bool:
        return self.api != self.requested


class _BackendOwner:
    """The owner's process state. GUI thread only (start-up, window creation, the queued completion edge)."""

    def __init__(self) -> None:
        self.backend = QuickBackend()
        self.started = False
        self.record: Path | None = None          # this process's Vulkan start record while it is pending
        self.core: Any = None                    # rendering.native.NativeCore, once loaded
        self.window_hosts: dict[int, Any] = {}   # host handle -> rendering.native.WindowHost
        self.text_timed_hosts: set[int] = set()  # the host handles whose GPU timer the performance text switched on
        self.window_host_handles: dict[int, int] = {}   # the hosted QQuickWindow's C++ address -> its host handle
        self.completion: Any = None              # the QObject receiving the first presented frame
        self.completion_windows: list[weakref.ReferenceType[Any]] = []
        self.hidden_host: Any = None
        self.hidden_host_size: tuple[int, int, float] | None = None
        self.hidden_hosts_created = 0
        self.quit_edge_connected = False
        self.degraded_reason = ""                # set once when no native core loads (N5.2h's degraded display)
        # The windows the core refused to host on OpenGL: each shows the degraded display alone (per window; the
        # core stays loaded for every other window).
        self.unhosted_windows: weakref.WeakSet[Any] = weakref.WeakSet()
        # The device abilities (``core.settings.graphics_abilities``) the core's Vulkan device is known not to have;
        # None until a window has been hosted on one.
        self.missing_abilities: frozenset[str] | None = None
        self.upscalers_prepared: set[str] = set()         # the methods prepare_upscalers asked the core for
        self.upscalers_pending: frozenset[str] = frozenset()  # upscaler abilities still to come from the core's probe
        self.upscalers_reported: dict[str, tuple[str, str]] = {}   # method -> (state, why) last logged
        self.upscaler_refusals: set[tuple] = set()        # (method, render size, card size) logged as refused
        self.dlss_model_reported = ("", "")              # the model asked for and the one that runs, as last logged
        self.upscalers_card = 0                           # the physical device the probe answers for


_owner = _BackendOwner()


def active_quick_backend() -> QuickBackend:
    """The backend this process runs (the default, Vulkan, until the owner chose otherwise)."""
    return _owner.backend


def quick_backend_api() -> str:
    """``"opengl"`` or ``"vulkan"``: the capability registries' "available on this backend" reads this."""
    return _owner.backend.api


@lru_cache(maxsize=None)
def _abilities(api: str, missing: frozenset[str]) -> frozenset[str]:
    from core.settings.graphics_abilities import MESH_SHADERS, UPSCALERS, VULKAN

    return frozenset((api, MESH_SHADERS, *UPSCALERS)) - missing if api == VULKAN else frozenset((api,))


def quick_backend_abilities() -> frozenset[str]:
    """What this run draws with, in ``core.settings.graphics_abilities``'s names: its backend and, on Vulkan, every
    device ability not known to be missing (before the first hosted window there is no device to ask, and none is).
    The same object for the same answer, so a result kept for it is compared by identity. The upscalers' answers come
    from a probe after the device is made (ABI 76, 79): until each does, it counts as not missing and is asked again
    here."""
    if _owner.upscalers_pending:
        _learn_upscalers()
    return _abilities(quick_backend_api(), _owner.missing_abilities or frozenset())


def _learn_device_abilities(host: Any) -> None:
    """What the device under ``host`` lacks, read from the core's own probe once a process (Vulkan only)."""
    if _owner.backend.api != "vulkan":
        return
    from core.settings.graphics_abilities import MESH_SHADERS, UPSCALERS

    device = (host.state() or {}).get("device") or {}
    if device.get("vk_device"):
        from rendering.quick import shader_notes

        shader_notes.follow(_owner.core, int(device["vk_device"]))
    if _owner.missing_abilities is not None:
        return
    mesh = device.get("mesh_shader") or {}
    if "available" not in mesh:
        return
    missing = set()
    if not mesh["available"]:
        missing.add(MESH_SHADERS)
        _logger().info("[QUICK_BACKEND] This Vulkan device draws no mesh shaders: %s", mesh.get("why_unavailable"))
    _owner.missing_abilities = frozenset(missing)
    _owner.upscalers_card = int(device["physical_device"])
    _owner.upscalers_pending = frozenset(UPSCALERS)
    _learn_upscalers()


def _learn_upscalers() -> None:
    """Each upscaler's availability (``dlss``, ``fsr``) on the first hosted device's card (ABI 91: the core's probe
    asked alone; it runs on a thread of its own from the device's start and its answer is kept for the process, so no
    display has to live for it): missing where it answered no; asked again while it is pending (a pending one counts as
    present)."""
    if _owner.core is None:
        return
    answers = _owner.core.upscale_availability(_owner.upscalers_card)
    learned = set()
    for ability in _owner.upscalers_pending:
        answer = answers[ability]
        if answer.get("pending"):
            continue
        learned.add(ability)
        if not answer.get("available"):
            _owner.missing_abilities = frozenset((_owner.missing_abilities or frozenset()) | {ability})
            _logger().info("[QUICK_BACKEND] This Vulkan device has no %s: %s", ability.upper(),
                           answer.get("why") or "not reported")
    _owner.upscalers_pending = frozenset(_owner.upscalers_pending - learned)


def prepare_upscalers(method: str) -> bool:
    """``method``'s initialisation ("dlss": NGX's; "fsr": FFX's warm context) on every device of the process's native
    core, now and on each it makes after (ABI 75, 79's ``upscale_prepare``; the Upscalers guide), once a
    process. Whether it was asked now."""
    if method in _owner.upscalers_prepared or _owner.core is None:
        return False
    _owner.core.module.upscale_prepare(method)
    _owner.upscalers_prepared.add(method)
    return True


def report_upscalers(*, frames: bool = False) -> None:
    """Log each prepared upscaler's start once it has settled, and take one that failed out of the run's abilities: its
    mode then draws Native from the next activation on, instead of its two-thirds-size frame enlarged plainly (what the
    core shows until an upscaler is ready). Called where the app already stops to look (an activation, a finished
    reveal, the displays' quiesce); ``frames`` adds the run's own count of upscaled and plainly enlarged frames. A
    size an upscaler refused (ABI 89) is logged once and takes nothing away: another card may still have it. The model DLSS
    draws with (ABI 97) is logged as it changes, in the library's own word for it, with the one it has not. A report
    that cannot be made is logged and never reaches the reveal or the teardown it was called from."""
    if not _owner.upscalers_prepared or _owner.core is None:
        return
    try:
        _report_upscaler_state(json.loads(_owner.core.module.upscale_state()), frames)
    except Exception:
        _logger().warning("[UPSCALER] The upscalers' state could not be read", exc_info=True)


def _report_upscaler_state(state: dict[str, Any], frames: bool) -> None:
    settled: dict[str, tuple[str, str]] = {}
    for held in state.get("devices", ()):
        method, answer = str(held.get("method")), (str(held.get("state")), str(held.get("why") or ""))
        if method not in _owner.upscalers_prepared:
            continue
        # One of its devices that failed speaks for the method, then one still starting.
        order = ("failed", "pending", "ready")
        known = settled.get(method)
        if known is None or order.index(answer[0]) < order.index(known[0]):
            settled[method] = answer
    for method, answer in settled.items():
        if answer[0] == "pending" or _owner.upscalers_reported.get(method) == answer:
            continue
        _owner.upscalers_reported[method] = answer
        if answer[0] == "failed":
            _owner.missing_abilities = frozenset((_owner.missing_abilities or frozenset()) | {method})
            _logger().warning("[UPSCALER] %s did not start (%s): modes set to it draw Native from their next activation",
                              method.upper(), answer[1] or "no reason given")
        else:
            _logger().info("[UPSCALER] %s ready", method.upper())
    for refused in state.get("refused", ()):
        method, render, card = str(refused.get("method")), tuple(refused["render"]), tuple(refused["card"])
        if (method, render, card) in _owner.upscaler_refusals:
            continue
        _owner.upscaler_refusals.add((method, render, card))
        _logger().warning("[UPSCALER] %s refused a card of %d x %d from %d x %d, which is shown enlarged plainly: %s",
                          method.upper(), *card, *render, refused.get("why") or "no reason given")
    model = state.get("dlss_model") or {}
    asked, runs = str(model.get("asked") or ""), str(model.get("runs") or "")
    if runs and _owner.dlss_model_reported != (asked, runs):
        _owner.dlss_model_reported = (asked, runs)
        if asked and asked != runs:
            _logger().warning("[UPSCALER] DLSS draws with model %s: this library or its driver does not give model %s",
                              runs.upper(), asked.upper())
        else:
            _logger().info("[UPSCALER] DLSS draws with model %s", runs.upper())
    if frames:
        _logger().info("[UPSCALER] This run's upscaled frames: %d drawn by %s, %d enlarged plainly while it started or a "
                       "card's size changed",
                       int(state.get("evaluated") or 0), "/".join(sorted(m.upper() for m in _owner.upscalers_prepared)),
                       int(state.get("lifted") or 0))


def native_core() -> Any:
    """The process's native core (``rendering.native.NativeCore``) once the owner loaded it (the Vulkan start, or the
    first hidden host); None before. The Visualizer's native route draws through it (N2.5)."""
    return _owner.core


def window_hosted(window: Any) -> bool:
    """Whether ``window``'s scene can draw through the native core: a core is loaded and the core did not refuse to
    host this window (a refused window shows the degraded display alone; ``host_quick_window``)."""
    return _owner.core is not None and (window is None or window not in _owner.unhosted_windows)


def reset_quick_backend_for_testing() -> None:
    """Forget the owner's choice (tests of the owner only; a process chooses once)."""
    global _owner
    _owner = _BackendOwner()


def _logger():
    from core.logging.logger import get_logger

    return get_logger(__name__)


def _start_record_folder(state_dir: Path | None) -> Path:
    """Where the starts of this product are remembered: the products share one state folder, and the crash of one says
    nothing about the next start of another (2 Jan 2027: a Dashboard that died sent the Screensaver to OpenGL)."""
    if state_dir is None:
        from core.product import current_product
        from core.settings.storage_paths import get_state_dir

        folder = get_state_dir() / START_RECORD_FOLDER / current_product().name
    else:
        folder = Path(state_dir) / START_RECORD_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _process_created(pid: int) -> float | None:
    """The creation time of the live process ``pid``, or None when no such process runs."""
    import psutil

    try:
        return float(psutil.Process(int(pid)).create_time())
    except (psutil.Error, ValueError, OverflowError):
        return None


def _write_record(path: Path, record: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(record, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


def _consume_unfinished_starts(folder: Path) -> list[dict[str, Any]]:
    """Every remembered Vulkan start that did not complete, oldest first; each is read once and removed (the next
    start runs OpenGL, the one after tries Vulkan again). A pending record whose process still runs is another
    start in progress, not a failure, and is left alone."""
    unfinished: list[dict[str, Any]] = []
    for path in sorted(folder.glob(f"{START_RECORD_PREFIX}*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(record, dict):
                raise ValueError("not a record")
        except (OSError, ValueError):
            record = {"state": "unreadable", "started": "", "reason": f"its record {path.name} cannot be read"}
        if record.get("state") == "pending":
            created = _process_created(record.get("pid", -1))
            if created is not None and abs(created - float(record.get("process_created", 0.0))) < 1.0:
                continue
            record["reason"] = "the process ended before its first frame"
        unfinished.append(record)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    unfinished.sort(key=lambda item: str(item.get("started", "")))
    return unfinished


def _read_backend_setting() -> str:
    from core.settings.render_backend import read_render_backend_setting

    return read_render_backend_setting()


_REQUESTED_BY_TEXT = {"argument": "the command line or its caller", "setting": "the Graphics Backend setting",
                      "default": "the default (no setting read)"}


def _choose_quick_backend(backend: str | None, state_dir: Path | None, *,
                          setting_reader: Any = None, product_start: bool = False) -> QuickBackend:
    """``setting_reader`` (the product start's :func:`_read_backend_setting`) is called at most once, and only when
    neither ``backend`` nor the diagnostic switch names a backend. Vulkan start records are kept in ``state_dir``,
    else, for the ``product_start`` only, in the product's state folder; any other caller reads and keeps none."""
    requested_by = "argument"
    if backend is None:
        from core.diagnostics.experiment_flags import graphics_backend_request

        backend = graphics_backend_request()
    if backend is None:
        requested_by = "default"
        if setting_reader is not None:
            backend, requested_by = setting_reader(), "setting"
    if not backend:
        from core.settings.render_backend import render_backend_default

        backend = render_backend_default()
    requested = str(backend).strip().lower()
    if requested not in QUICK_BACKENDS:
        raise ValueError(f"unknown Qt Quick backend {backend!r} (the backends are {', '.join(QUICK_BACKENDS)})")
    _logger().info("[QUICK_BACKEND] %s requested by %s", _QT_GRAPHICS_API_NAMES[requested],
                   _REQUESTED_BY_TEXT[requested_by])
    if requested == "opengl":
        _owner.backend = QuickBackend("opengl", "opengl", requested_by=requested_by)
        return _owner.backend
    if sys.platform == "linux":
        # Linux never changes the selected API because of a previous start failure.
        _owner.backend = QuickBackend("vulkan", requested, requested_by=requested_by)
        return _owner.backend
    if state_dir is None and not product_start:
        _owner.backend = QuickBackend("vulkan", requested, requested_by=requested_by)
        _logger().info("[QUICK_BACKEND] Vulkan start not recorded: not the product start, so no start record is read "
                       "or kept")
        return _owner.backend
    folder = _start_record_folder(state_dir)
    unfinished = _consume_unfinished_starts(folder)
    if unfinished:
        last = unfinished[-1]
        reason = (f"the Vulkan start of {last.get('started') or 'an earlier run'} did not complete "
                  f"({last.get('reason') or 'no reason recorded'})")
        _owner.backend = QuickBackend("opengl", requested, reason, requested_by)
        _logger().error("[QUICK_BACKEND] Starting on OpenGL instead of Vulkan: %s; the next start tries Vulkan "
                        "again", reason)
        return _owner.backend
    record = folder / f"{START_RECORD_PREFIX}{os.getpid()}.json"
    _write_record(record, {
        "backend": "vulkan",
        "state": "pending",
        "pid": os.getpid(),
        "process_created": _process_created(os.getpid()) or 0.0,
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reason": "",
    })
    _owner.record = record
    _register_exit_hook()
    _owner.backend = QuickBackend("vulkan", requested, requested_by=requested_by)
    _logger().info("[QUICK_BACKEND] Vulkan start record %s", record)
    return _owner.backend


def _record_failed_start(reason: str) -> None:
    record = _owner.record
    if record is None:
        return
    try:
        current = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        current = {"backend": "vulkan", "pid": os.getpid()}
    current.update(state="failed", reason=reason)
    _write_record(record, current)
    _owner.record = None


def _drop_start_record() -> bool:
    record, _owner.record = _owner.record, None
    if record is None:
        return False
    record.unlink(missing_ok=True)
    return True


def _forget_start_record(how: str) -> None:
    """The start completed (or the process quit cleanly): its record goes."""
    if _drop_start_record():
        _logger().info("[QUICK_BACKEND] Vulkan start complete (%s)", how)


_exit_hook_registered = False


def _register_exit_hook() -> None:
    global _exit_hook_registered
    if not _exit_hook_registered:
        _exit_hook_registered = True
        atexit.register(_forget_at_normal_exit)


def _forget_at_normal_exit() -> None:
    """A normal interpreter exit (a return, ``sys.exit``, an exception, a preview that shows nothing) did not crash the
    start: a still-pending record goes. A hard crash or a kill runs no ``atexit`` and leaves it, as it should; a
    recorded failure is no longer pending and stays."""
    try:
        _forget_start_record("the process exited normally")
    except Exception:
        pass


def _native_module_dir() -> Path | None:
    """Where the native core is loaded from: the package (the product build and a frozen build carry it there), else
    a source checkout's platform-specific GitHub module payload."""
    import importlib.util

    try:
        if importlib.util.find_spec("rendering.native._srpss_native_core") is not None:
            return None
    except (ImportError, ValueError):
        pass
    release = Path(__file__).resolve().parents[2] / "release"
    candidate = release / "linux" / "native_module" if sys.platform == "linux" else release / "native_module"
    return candidate if candidate.is_dir() else None


def load_native_core() -> Any:
    """The core this process has to use, loaded; ``NativeCoreUnavailable`` with the one reason it cannot be."""
    from rendering.native import load

    return load(_native_module_dir())


def _put_windows_on(api: str) -> bool:
    """Qt Quick's windows drawn on ``api`` from now on; False when one exists already: Qt's choice is made with it."""
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickWindow, QSGRendererInterface

    if any(isinstance(window, QQuickWindow) for window in QGuiApplication.allWindows()):
        return False
    QQuickWindow.setGraphicsApi(getattr(QSGRendererInterface.GraphicsApi, _QT_GRAPHICS_API_NAMES[api]))
    return True


def _hold_windows_to_vulkan() -> None:
    """A process that never called ``configure_quick_graphics`` has the API Qt picks (Direct3D 11 on Windows) while this
    owner says Vulkan. Its hidden host then drew on Direct3D, where the core has no compile threads (R-314)."""
    from PySide6.QtQuick import QQuickWindow

    found = QQuickWindow.graphicsApi().name
    if found == _QT_GRAPHICS_API_NAMES["vulkan"]:
        return
    if not _put_windows_on("vulkan"):
        raise RuntimeError(f"a Qt Quick window was made on {found} before the Vulkan start")
    _logger().warning("[QUICK_BACKEND] Qt's windows were on %s: this process never called configure_quick_graphics(). "
                      "They are on Vulkan now, like the backend", found)


def _fall_back_before_any_window(reason: str) -> None:
    """This process alone runs OpenGL: it shows its pictures, so nothing is remembered and the next start asks for Vulkan
    again."""
    if not _put_windows_on("opengl"):
        # Never a teardown from Vulkan to OpenGL in a running process (D6 point 5): too late to change.
        _record_failed_start(reason)
        raise RuntimeError(f"the Vulkan start failed after a Qt Quick window exists ({reason})")
    requested = _owner.backend.requested
    _owner.backend = QuickBackend("opengl", requested, f"the Vulkan start failed: {reason}",
                                  _owner.backend.requested_by)
    _drop_start_record()
    _logger().critical("[QUICK_BACKEND] Vulkan start failed (%s): this process runs on OpenGL; the next start tries "
                       "Vulkan again", reason)


def _degrade(reason: str) -> None:
    """No native core on either API: the degraded display (logged as an error once per process)."""
    _owner.core = None
    if not _owner.degraded_reason:
        _owner.degraded_reason = reason
        _logger().error("[QUICK_BACKEND] Degraded display: %s; the photos show through Qt's own image node with "
                        "hard cuts and no transitions", reason)


def degraded_reason() -> str:
    """Why the process runs the degraded display ("" while the native core draws the background)."""
    return _owner.degraded_reason


def _refuse_linux_start(api: str, reason: str, *, window_failure: bool = False) -> None:
    from engine.runtime_destruction import request_application_quit

    if not window_failure:
        _owner.started = False
        _owner.core = None
    _logger().critical("[QUICK_BACKEND] Linux %s start refused: %s", api, reason)
    request_application_quit("quick_backend_start_failed")
    raise RuntimeError(f"Linux {api} start refused: {reason}")


def start_quick_backend(*, load_core: Any = None, before_instance: Any = None) -> QuickBackend:
    """After the application and before any Qt Quick window: on Vulkan, load the native core and create the process
    instance (D6 point 1). A failure falls back to OpenGL here, before any window exists, for this process alone.
    ``load_core`` returns the ``rendering.native.NativeCore`` to use (tests and tools; the product loads its own).
    ``before_instance`` is called with the core just before its Vulkan instance is made, from which on the driver reads
    and writes its store for this process.
    N5.2h: on OpenGL the core is loaded too (the background family is native on both APIs); a Vulkan start that fails
    falls back to native OpenGL with the core it loaded. A module that loads on neither leaves the process on the
    degraded display (``native_core()`` None: the photos through Qt's own image node, hard cuts, one logged error).
    Linux instead refuses a failed selected API without fallback or degraded rendering.
    Returns the backend the process runs."""
    backend = _owner.backend
    if _owner.started:
        return _owner.backend
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance()
    if app is None:
        raise RuntimeError("the Qt Quick backend starts after the application is created")
    _owner.started = True
    _connect_quit_edge(app)
    loader = load_core or load_native_core
    if backend.api != "vulkan":
        try:
            _owner.core = loader()
        except Exception as exc:
            reason = f"the native core did not load: {getattr(exc, 'reason', '') or exc}"
            if sys.platform == "linux":
                _refuse_linux_start(backend.api, reason)
            _degrade(reason)
        return _owner.backend
    core = None
    try:
        core = loader()
        if before_instance is not None:
            before_instance(core)
        created = core.vulkan_instance()
        if not created.get("ok"):
            detail = created.get("error") or dict(created.get("instance") or {}).get("error") or "no reason given"
            raise RuntimeError(f"the native core's Vulkan instance was not created: {detail}")
        _hold_windows_to_vulkan()
        core.keep_window_devices(_KEPT_WINDOW_DEVICES)
    except Exception as exc:
        reason = str(getattr(exc, "reason", "") or exc)
        if sys.platform == "linux":
            _refuse_linux_start(backend.api, reason)
        _fall_back_before_any_window(reason)
        if core is not None:
            _owner.core = core            # native OpenGL: the module loaded, only its Vulkan instance failed
        else:
            _degrade(f"the native core did not load: {reason}")
        return _owner.backend
    _owner.core = core
    _logger().info("[QUICK_BACKEND] Vulkan: the native core %s (Qt %s) owns the instance; windows render on its "
                   "devices", core.version, core.qt_version)
    return _owner.backend


def start_app_backend() -> QuickBackend:
    """``start_quick_backend`` for a program of ours, called where its first Qt Quick window is about to be made and never
    earlier: from the instance on the driver has a store for this process, and a process that shows no such window
    (Settings by itself) leaves it to the one that compiles ahead (``shader_notes.take_the_name``)."""
    from rendering.quick.shader_notes import take_the_name

    return start_quick_backend(before_instance=take_the_name)


def backend_started() -> bool:
    return _owner.started


def _connect_quit_edge(app: Any) -> None:
    if not _owner.quit_edge_connected:
        _owner.quit_edge_connected = True
        app.aboutToQuit.connect(_on_about_to_quit)


def close_native_hidden_host() -> None:
    """Close the process's kept hidden host (a no-op when there is none), on either API. The application's quit edge
    calls it (``native_hidden_host`` connects that edge when it makes the host); a capture that needs another size or
    timing closes the host first, and the next request creates it again (a started process that runs the degraded
    display has no core, so none is made)."""
    host, _owner.hidden_host = _owner.hidden_host, None
    _owner.hidden_host_size = None
    if host is not None:
        host.close()


def leave_compiles_behind(exit_code: int) -> None:
    """At the process's end: a compile that still runs is the driver's, for as long as it takes, and nobody waits for it.
    The process then ends itself with ``exit_code``, the driver still loaded (``core/process_end.py``)."""
    running = 0 if _owner.core is None else _owner.core.pipelines.in_flight() + _owner.core.compiles_waiting()
    if running:
        from core import process_end

        _logger().info("[QUICK_BACKEND] %d pipelines are still being compiled or wait for it: the process ends without them", running)
        process_end.end_without_unloading("pipelines were still being compiled", exit_code)


def _on_about_to_quit() -> None:
    # The kept hidden host goes with the process, before Qt's own teardown (its render thread is the core's).
    close_native_hidden_host()
    # A process that quits cleanly did not fail its start, whether or not a frame was presented.
    _forget_start_record("the process quit cleanly")


def _completion_receiver() -> Any:
    if _owner.completion is None:
        from PySide6.QtCore import QObject, Slot

        class _StartCompletion(QObject):
            """Receives the first frame a hosted window presented (queued from the render thread)."""

            @Slot()
            def frame_presented(self) -> None:
                _complete_start("first frame presented")

        _owner.completion = _StartCompletion()
    return _owner.completion


def _complete_start(how: str) -> None:
    receiver = _owner.completion
    windows, _owner.completion_windows = _owner.completion_windows, []
    for window_ref in windows:
        window = window_ref()
        if window is None or receiver is None:
            continue
        try:
            window.frameSwapped.disconnect(receiver.frame_presented)
        except (RuntimeError, TypeError):
            pass
    _forget_start_record(how)


def _window_address(window: Any) -> int | None:
    """The live C++ window's address, or None (a deleted window, or a stand-in that is not a Qt object)."""
    import shiboken6

    try:
        return int(shiboken6.getCppPointer(window)[0]) if shiboken6.isValid(window) else None
    except TypeError:
        return None


def _hosted(window: Any, host: Any) -> Any:
    """Record ``host`` as ``window``'s one host (closed and forgotten when the window is destroyed)."""
    from functools import partial

    address = _window_address(window)
    _owner.window_hosts[host.handle] = host
    if address is not None:
        _owner.window_host_handles[address] = host.handle
    window.destroyed.connect(partial(_close_window_host, host.handle, address))
    return host


def _existing_window_host(window: Any) -> Any:
    """The open host of a window hosted before, or None: a window is hosted once, whoever asks again."""
    address = _window_address(window)
    host = None if address is None else _owner.window_hosts.get(_owner.window_host_handles.get(address, -1))
    return host if host is not None and not getattr(host, "closed", False) else None


def _close_window_host(handle: int, address: int | None = None) -> None:
    if address is not None and _owner.window_host_handles.get(address) == handle:
        del _owner.window_host_handles[address]
    host = _owner.window_hosts.pop(handle, None)
    _owner.text_timed_hosts.discard(handle)
    if host is not None:
        host.close()


#: What a display window shows when the core refuses to host it (``host_quick_window``'s logged consequence).
DISPLAY_WINDOW_DEGRADED = ("its photos show through Qt's own image node with hard cuts and no transitions, every "
                           "other window stays native")


def _connect_linux_vulkan_failure(window: Any) -> None:
    """The Linux native surface error arrives after platform creation; keep shutdown with the existing quit owner."""
    from PySide6.QtCore import QObject, Slot
    from PySide6.QtQuick import QQuickWindow

    class _LinuxVulkanFailure(QObject):
        @Slot(QQuickWindow.SceneGraphError, str)
        def failed(self, _error, message: str) -> None:
            from engine.runtime_destruction import request_application_quit

            _logger().critical("[QUICK_BACKEND] Linux Vulkan scene graph failed: %s", message)
            request_application_quit("quick_backend_vulkan_scene_graph_error")

    receiver = _LinuxVulkanFailure(window)
    window.sceneGraphError.connect(receiver.failed)


def host_quick_window(window: Any, *, degraded: str = DISPLAY_WINDOW_DEGRADED) -> Any:
    """Hand ``window`` (a product ``QQuickWindow``, before its first show) to the native core on either API (N5.2h:
    the core's frame driver records the background layer at the window's edge); returns its
    ``rendering.native.WindowHost``, closed when the window is destroyed. On Vulkan the window renders on the core's
    device (D6) and the first frame any hosted window presents completes the Vulkan start; a failure there is
    remembered (the next start runs OpenGL) and raised. On OpenGL a failure leaves that window alone on the degraded
    display (None, ``window_hosted`` False, logged once per window as an error naming ``degraded``: what that window
    shows instead), the core loaded for every other window; a process without a core returns None. Linux refuses
    any unhosted window on its selected API and requests application shutdown. A window already hosted keeps its one
    host, which is returned (a second frame driver on the same window would record its layer twice)."""
    existing = _existing_window_host(window)
    if existing is not None:
        return existing
    core = _owner.core
    if _owner.backend.api != "vulkan":
        if core is None or window in _owner.unhosted_windows:
            if sys.platform == "linux":
                _refuse_linux_start(_owner.backend.api, "the window has no native host", window_failure=True)
            return None
        _time_whole_frames(window)
        try:
            host = core.attach_host(window)
        except Exception as exc:
            if sys.platform == "linux":
                _refuse_linux_start(_owner.backend.api, f"the window could not be hosted: {exc}", window_failure=True)
            _owner.unhosted_windows.add(window)
            _logger().error("[QUICK_BACKEND] Degraded display on one window: the window could not be hosted on the "
                            "native core (%s); %s", exc, degraded)
            return None
        _hosted(window, host)
        _admit_gpu_pass_timing(window, host)
        _admit_native_frame_trace(window, host)
        return host
    if sys.platform == "linux":
        _connect_linux_vulkan_failure(window)
    _time_whole_frames(window)
    try:
        if core is None:
            raise RuntimeError("no native core: start_quick_backend() runs after the application and before any "
                               "window (D6 point 1)")
        host = core.attach_host(window)
    except Exception as exc:
        reason = f"the window could not be hosted on the native core's device: {exc}"
        if sys.platform == "linux":
            _refuse_linux_start(_owner.backend.api, reason, window_failure=True)
        _record_failed_start(reason)
        _logger().critical("[QUICK_BACKEND] %s; the next start runs on OpenGL", reason)
        raise RuntimeError(reason) from exc
    from PySide6.QtCore import Qt

    _hosted(window, host)
    if _owner.record is not None:
        receiver = _completion_receiver()
        window.frameSwapped.connect(receiver.frame_presented, Qt.ConnectionType.QueuedConnection)
        _owner.completion_windows.append(weakref.ref(window))
    _learn_device_abilities(host)
    _admit_gpu_pass_timing(window, host)
    _admit_native_frame_trace(window, host)
    return host


def _gpu_pass_timing_sink() -> Any:
    """The frame trace ``--gpu-pass-timing`` writes into (N2.6), or None when the timer is not admitted."""
    from core.diagnostics.experiment_flags import active_experiment_flags
    from core.performance.frame_trace import current_frame_trace
    from rendering.native.gpu_timing import gpu_pass_timing_wanted

    sink = current_frame_trace()
    return sink if gpu_pass_timing_wanted(active_experiment_flags(), sink) else None


def window_gpu_samples(window: Any) -> tuple[Any, ...]:
    """What the core's timer measured on ``window`` since the last call, for the performance text, which asks once a
    second; the first call switches the timer on. Empty while ``--gpu-pass-timing`` takes the samples into the trace."""
    host = _existing_window_host(window)
    if host is None or _gpu_pass_timing_sink() is not None:
        return ()
    if host.handle not in _owner.text_timed_hosts:      # once: each setting makes the core begin its timer anew
        _owner.text_timed_hosts.add(host.handle)
        host.set_gpu_timer(True)
    return tuple(host.gpu_samples())


def _time_whole_frames(window: Any) -> None:
    """Admitted by ``--gpu-pass-timing`` (N2.6, step 8.0): Qt's QRhi for ``window`` is created with EnableTimestamps, so
    the host's GPU timer also reads Qt's whole frame (``GpuPassKind::Frame``, the trace's ``frame`` kind) beside the
    core's own passes. Set before the window's first show and before the core hands it its device (the device keeps the
    window's configuration). Not admitted, the window's configuration is untouched and Qt creates no query objects."""
    if _gpu_pass_timing_sink() is None:
        return
    config = window.graphicsConfiguration()
    config.setTimestamps(True)
    window.setGraphicsConfiguration(config)


def _admit_gpu_pass_timing(window: Any, host: Any) -> None:
    """``--gpu-pass-timing`` with a frame trace (N2.6): the host's GPU timer on, drained into the trace on the GUI
    thread at each presented frame (queued). Not admitted, nothing is created or connected."""
    from rendering.native.gpu_timing import write_to_frame_trace

    sink = _gpu_pass_timing_sink()
    if sink is None:
        return
    from PySide6.QtCore import QObject, Qt, Slot

    screen_index = int(getattr(window, "screen_index", -1))

    class _GpuTimingDrain(QObject):
        @Slot()
        def drain(self) -> None:
            if not host.closed:
                write_to_frame_trace(sink, host.gpu_samples(), screen_index=screen_index)

    host.set_gpu_timer(True)
    drain = _GpuTimingDrain(window)          # lives (and goes) with the window, on the GUI thread
    window.frameSwapped.connect(drain.drain, Qt.ConnectionType.QueuedConnection)


def _admit_native_frame_trace(window: Any, host: Any) -> None:
    """A frame trace: the host's frame phases stamped in C++ (Visualizer_Proofs 7, a stall's kind, ABI 81),
    switched on here at the host's attach so they run before the scene's own Python trace slots on each signal, and what
    the core recorded (ABI 94, which it counts always), both drained into the trace on the GUI thread at each presented
    frame (queued). No frame trace, nothing is switched on or connected."""
    from core.performance.frame_trace import current_frame_trace

    sink = current_frame_trace()
    if sink is None:
        return
    from PySide6.QtCore import QObject, Qt, Slot

    from rendering.native.frame_phases import drain_to_frame_trace
    from rendering.native.frame_work import TraceDrain

    screen_index = int(getattr(window, "screen_index", -1))
    work = TraceDrain(sink, screen_index=screen_index)

    class _NativeFrameDrain(QObject):
        @Slot()
        def drain(self) -> None:
            if not host.closed:
                drain_to_frame_trace(sink, host, screen_index=screen_index)
                work.drain(host)

    host.set_phase_stamps(True)
    drain = _NativeFrameDrain(window)        # lives (and goes) with the window, on the GUI thread
    window.frameSwapped.connect(drain.drain, Qt.ConnectionType.QueuedConnection)


def host_or_quit_quick_window(window: Any, *, reason: str, degraded: str = DISPLAY_WINDOW_DEGRADED) -> Any:
    """:func:`host_quick_window` failing closed through the established queued quit authority, as the OpenGL
    validation does: no window renders on a device that is not the module's."""
    try:
        return host_quick_window(window, degraded=degraded)
    except Exception:
        from engine.runtime_destruction import request_application_quit

        _logger().critical("[QUICK_BACKEND] terminating after a failed Vulkan window host reason=%s", reason,
                           exc_info=True)
        request_application_quit("quick_backend_window_host_failed")
        raise


def native_hidden_host_size() -> tuple | None:
    """The kept hidden host's (width, height, dpr[, timestamps]) as it was made; None while there is none."""
    host = _owner.hidden_host
    return None if host is None or host.closed else _owner.hidden_host_size


def native_hidden_host(width: int, height: int, *, dpr: float = 1.0, timestamps: bool = False) -> Any:
    """The process's one hidden host of the native core (``rendering.native.HiddenHost``), created at the first
    request and kept, never one per use (facts J1). It renders ``width`` x ``height`` device pixels at ``dpr``;
    ``timestamps`` (a tool's ``--cost``) has its QRhi time whole frames (the default creates no query objects). A
    request for another size or timing is refused while retained. The capture owner retires all scenes before
    explicit close on supported growth. Standalone tools must likewise own the host exclusively or claim it
    through native_capture. On Vulkan it needs the started backend."""
    size = (int(width), int(height), float(dpr)) + ((True,) if timestamps else ())
    host = _owner.hidden_host
    if host is not None and not host.closed:
        if size != _owner.hidden_host_size:
            raise ValueError(f"the process's hidden host renders {_owner.hidden_host_size}, not {size}; it is "
                             "created once and kept")
        return host
    core = _owner.core
    if core is None:
        if _owner.backend.api == "vulkan":
            raise RuntimeError("the Vulkan backend has not started: start_quick_backend() comes first")
        if _owner.started:
            # The started process runs the degraded display (no core loaded): one-way, never a reload here.
            raise RuntimeError(f"no native core: the process runs the degraded display ({_owner.degraded_reason})")
        core = load_native_core()       # a tool or test process that never starts the backend
        _owner.core = core
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance()
    if app is None:
        raise RuntimeError("a hidden host needs the application")
    host = core.hidden_host(size[0], size[1], dpr=size[2], **({"timestamps": True} if timestamps else {}))
    _owner.hidden_host, _owner.hidden_host_size = host, size
    _owner.hidden_hosts_created += 1
    _connect_quit_edge(app)          # it is closed when the application quits, never earlier
    return host
