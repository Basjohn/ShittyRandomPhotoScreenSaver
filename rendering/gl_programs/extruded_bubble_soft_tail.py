"""Extruded Bubble's soft tails (Soft Tails): the water a bubble stirred, as a short glow behind it.

A tail is drawn from the wake trail's own text (``TRAIL_VERTEX``, ``TRAIL_FRAGMENT``) and is no sheet of glass: it has no walls and
no edge, its threads are faint, and it is brightest at the bubble and soon gone. The trail follows the way its bubble came, sway and
drifting water with it; the tail lies straight down the stream (``extruded_bubble_values.soft_tails``), where the ice scene's dust
lies too. Each is a draw of its own with a setting of its own, so a scene has either, both or neither. How strong a tail is comes
with its row, where a trail's strength is its settings'.
"""
from __future__ import annotations

#: What the trail's fragment says, what is drawn here.
_TAIL = (
    ("    float body = 1.0 - smoothstep(1.0 - 1.5 * pixel - blur, 1.0, abs(x));\n", "    float body = 1.0 - smoothstep(0.05, 0.95, abs(x));\n"),
    ("    float rim = exp(", "    float rim = 0.0 * exp("),
    # Its lines are as wide as a pixel at any size: a small one's fill it, across a wide one they were scratches.
    ("    float strands = pow(web, 5.0) * body * sharp;\n", "    float strands = pow(web, 5.0) * body * sharp * (1.0 - smoothstep(0.008, 0.022, vWidthPx / max(uTargetSize.y, 1.0)));\n"),
    ("    fine *= body * smoothstep(0.85, 0.55, abs(x)) * sharp;\n", "    fine *= 0.55 * body * sharp * (1.0 - 0.8 * s) * (1.0 - smoothstep(0.008, 0.022, vWidthPx / max(uTargetSize.y, 1.0)));\n"),
    ("(1.0 - smoothstep(TRAIL_FADE, 1.0, s));\n", "pow(1.0 - s, 1.6);\n"),
    ("smoothstep(0.06, 0.16, vWidthPx / ", "smoothstep(0.14, 0.26, vWidthPx / "),                     # as wide as the bubble that leads
    ("    float fill = body * (0.03 + 0.14 * ", "    float fill = body * (0.05 + 0.10 * "),
    ("    vec3 glow = light * tint * (", "    vec3 glow = 0.7 * light * tint * ("),
)
_STRENGTH = ((" * min(1.0, uTrails * 1.5) * uTrailOpacity\n", "\n"),)


def _taken_up(text: str, pairs) -> str:
    for says, drawn in pairs:
        if text.count(says) != 1:
            raise ValueError(f"the wake trail's text has changed where the soft tail takes it up: {says.strip()[:60]}")
        text = text.replace(says, drawn)
    return text


def soft_tail(vertex: str, fragment: str) -> tuple[str, str]:
    """The soft tail's two stages (``eb_soft_tails``) from the wake trail's."""
    return _taken_up(vertex, _STRENGTH), _taken_up(fragment, _TAIL)


__all__ = ["soft_tail"]
