"""What a drawn thing may need of the run it is in, and the reason people read where the run has not got it.

Vulkan is the primary and OpenGL the fallback that draws what it always drew (``Docs/Guardrails.md``): a new mode,
transition or effect is Vulkan only, and one may need a device ability on top. The needs are declared where the thing is
(a descriptor, a control's ``needs``); what this run has is ``rendering.quick.bootstrap.quick_backend_abilities``; this
module holds the names both use. The whole rule: ``Docs/Contracts.md``, "What this run can draw".
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

OPENGL = "opengl"
VULKAN = "vulkan"
#: ``VK_EXT_mesh_shader`` with its meshShader feature enabled on the core's device.
MESH_SHADERS = "mesh_shaders"
#: NVIDIA DLSS Super Resolution on the core's device (NGX's requirements, ABI 76: an RTX card and a driver that has it).
DLSS = "dlss"
#: AMD FSR through FFX's Vulkan upscaler (ABI 79; Windows builds: Linux's needs the SDK's source built, a parity item).
FSR = "fsr"
#: The upscalers the core's probe answers for a device (each its device state's key).
UPSCALERS = (DLSS, FSR)

_NAMES = {OPENGL: "OpenGL", VULKAN: "Vulkan"}
_LACKING = {MESH_SHADERS: "Needs mesh shaders, which this graphics card does not have.",
            DLSS: "Needs NVIDIA DLSS, which this graphics card or its driver does not offer.",
            FSR: "Needs AMD FSR, which this build or graphics card does not offer."}


@dataclass(frozen=True)
class Needs:
    """What the effect a control turns on needs to draw.

    ``off`` is the control's value that leaves the effect undrawn: the runtime uses it where the run lacks ``ability``,
    whatever is stored. A preset holding any other value needs the ability too, unless the effect is ``optional``: a
    garnish its preset plays without."""

    ability: str
    off: object
    optional: bool = False


def _run_abilities() -> frozenset[str]:
    from rendering.quick.bootstrap import quick_backend_abilities

    return quick_backend_abilities()


def ability_unmet_reason(ability: str) -> str:
    """"" where this run has ``ability``, else one sentence saying what is missing."""
    have = _run_abilities()
    if ability in have:
        return ""
    if ability in _LACKING and VULKAN in have:
        return _LACKING[ability]
    return backend_unmet_reason((VULKAN,))          # every device ability is a Vulkan one


def backend_unmet_reason(backends: Iterable[str], needs: Iterable[str] = (), *, backend: str | None = None) -> str:
    """"" where a thing with a renderer on ``backends`` and the device ``needs`` draws, else the reason. ``backend``
    asks about another backend than this run's; its device is unknown, so ``needs`` are then not judged."""
    backends = tuple(backends)
    have = _run_abilities() if backend is None else frozenset((str(backend),))
    if have.isdisjoint(backends):
        wanted = " or ".join(_NAMES.get(name, name) for name in backends)
        running = next((shown for name, shown in _NAMES.items() if name in have), "neither")
        return f"Needs {wanted}. This run uses {running}."
    if backend is None:
        for need in needs:
            if reason := ability_unmet_reason(need):
                return reason
    return ""


__all__ = ["DLSS", "FSR", "MESH_SHADERS", "Needs", "OPENGL", "UPSCALERS", "VULKAN", "ability_unmet_reason",
           "backend_unmet_reason"]
