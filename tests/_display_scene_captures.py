"""The display scene's capture layers, for the guards that keep the background and the cards directly composited.

``Docs/Guides/10_WIDGET_GUIDELINES.md`` (Card surface contract) and ``Docs/Architecture/Card_Surface_Materials.md``: the
abandoned Sep 2026 Glass/Acrylic experiments captured the wallpaper (a ``ShaderEffectSource`` or a layer-backed
background) and must not return. The one capture the scene holds is the PAUSED indicator's Motion Trail: its own
blurred border and text (``pausedTrailArt``, blurred by ``pausedTrailBlur``), captured once (``pausedTrailImage``) for
its trail copies to share. ``scene_capture_violations`` admits that capture by name, and only while its source is
still that art and the art holds nothing but the border and the text; every other capture is a violation.
"""
from __future__ import annotations

import re

# The admitted capture's source, what that source must blur, and the item types its art may hold.
ADMITTED_CAPTURE_SOURCE = "pausedTrailBlur"
ADMITTED_BLUR_SOURCE = "pausedTrailArt"
ADMITTED_ART_TYPES = frozenset({"Item", "Rectangle", "Text"})


def _code(qml: str) -> str:
    return re.sub(r"//.*?$", "", qml, flags=re.MULTILINE)


def _block(code: str, open_brace: int) -> str:
    """The text between the brace at ``open_brace`` and its match."""
    depth = 0
    for index in range(open_brace, len(code)):
        if code[index] == "{":
            depth += 1
        elif code[index] == "}":
            depth -= 1
            if depth == 0:
                return code[open_brace + 1:index]
    raise ValueError("unbalanced QML block")


def _block_with_id(code: str, item_id: str) -> str | None:
    match = re.search(r"\bid:\s*" + re.escape(item_id) + r"\b", code)
    if match is None:
        return None
    depth, index = 0, match.start()
    while index > 0:                        # the brace that opens the item holding this id
        index -= 1
        if code[index] == "}":
            depth += 1
        elif code[index] == "{":
            if depth == 0:
                return _block(code, index)
            depth -= 1
    return None


def _property(block: str, name: str) -> str | None:
    match = re.search(r"^\s*" + re.escape(name) + r":\s*([A-Za-z_][\w.]*)\s*$", block, flags=re.MULTILINE)
    return match.group(1) if match else None


def scene_capture_violations(qml: str) -> list[str]:
    """Every capture in ``qml`` the contract refuses; empty when the scene keeps it."""
    code = _code(qml)
    violations = [f"a layer-backed item ({word})" for word in ("layer.enabled", "layer.effect") if word in code]
    for match in re.finditer(r"\bShaderEffectSource\s*\{", code):
        source = _property(_block(code, match.end() - 1), "sourceItem")
        if source != ADMITTED_CAPTURE_SOURCE:
            violations.append(f"a ShaderEffectSource of {source!r}")
    blur = _block_with_id(code, ADMITTED_CAPTURE_SOURCE)
    if blur is not None:
        if _property(blur, "source") != ADMITTED_BLUR_SOURCE:
            violations.append(f"{ADMITTED_CAPTURE_SOURCE} blurs {_property(blur, 'source')!r}, not {ADMITTED_BLUR_SOURCE}")
        art = _block_with_id(code, ADMITTED_BLUR_SOURCE)
        types = set(re.findall(r"\b([A-Z]\w*)\s*\{", art or ""))
        if art is None or not types <= ADMITTED_ART_TYPES or re.search(r"\b(source|sourceItem)\s*:", art):
            violations.append(f"{ADMITTED_BLUR_SOURCE} holds more than the PAUSED border and text ({sorted(types)})")
    return violations
