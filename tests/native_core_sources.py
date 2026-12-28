"""The native core's C++ sources as the tests read them: by what a source defines, never by the file it stands in today.

A test over a function's text names the function; which file holds it is the core's own business, so a cut through a large
source changes no test. ``mode_source()`` is what most of them read: a generic mode's program, its source and its
content, as one text in that order. A test about one file as such opens that file."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "native" / "core" / "src"
#: A generic mode's three classes, in the order their definitions are read.
MODE_CLASSES = ("ModeProgram", "ModeSource", "ModeContent")


@lru_cache(maxsize=None)
def _texts(suffix: str) -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8").replace("\r\n", "\n") for path in sorted(SRC.glob("*" + suffix))}


def _joined(suffix: str, patterns: list[tuple[str, str]]) -> str:
    """The sources in which a pattern matches, each once, in the patterns' order; a name nobody defines is said so."""
    names: list[str] = []
    for what, pattern in patterns:
        found = [name for name, text in _texts(suffix).items() if re.search(pattern, text, re.M)]
        if not found:
            raise AssertionError(f"no {suffix} of the core defines {what}")
        names += [name for name in found if name not in names]
    return "\n".join(_texts(suffix)[name] for name in names)


def mode_source() -> str:
    """The sources that define a member function of a generic mode's classes."""
    return _joined(".cpp", [(f"{name}::", rf"^\w[\w:<>,&* ]*?\b{name}::~?\w+\(") for name in MODE_CLASSES])


def mode_header() -> str:
    """The headers that define those classes."""
    return _joined(".h", [(name, rf"^(?:struct|class) {name}\b[^;]*$") for name in MODE_CLASSES])


def core_source(name: str) -> str:
    """The source ``name`` with what was cut from it for the checks and tools: its ``_harness`` files, the switches they
    set (``harness_switches``), and what both halves share (``module_shared``, ``upscaler_libraries``)."""
    stem, suffix = name.rsplit(".", 1)
    beside = {"module": ("module_shared",), "upscalers": ("upscaler_libraries",), "vulkan_context": ("vulkan_harness",),
              "gpu_timer": ("simulations_harness",), "stream_source": ("simulations_harness",)}.get(stem, ())
    texts = _texts("." + suffix)
    more = [held for held in texts if held.startswith(stem + "_harness")
            or held in (f"{part}.{suffix}" for part in (*beside, "harness_switches"))]
    return "\n".join([texts[name], *(texts[held] for held in more if held != name)])


def body(signature: str, text: str | None = None) -> str:
    """The definition that begins with ``signature`` at the start of a line, to the brace that closes it there, in the one
    source that holds it (or in ``text``, a copy a test broke on purpose)."""
    texts = _texts(".cpp") if text is None else {"the text given": text}
    found = []
    for name, held in texts.items():
        for start in re.finditer("^" + re.escape(signature), held, re.M):
            brace, end = held.find("{", start.end()), held.find(";", start.end())
            if brace >= 0 and (end < 0 or brace < end):                    # a declaration ends before any brace
                found.append((name, held[start.start():held.index("\n}", brace) + 2]))
    if len(found) != 1:
        raise AssertionError(f"{signature!r} is defined {len(found)} times: {[name for name, _text in found]}")
    return found[0][1]
