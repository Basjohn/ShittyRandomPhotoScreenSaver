"""What asked for a pipeline, as a word: ``CompositeItem.label`` is given it, the lists hold it, ``order`` reads it."""
from __future__ import annotations

VISUALIZER, TRANSITION = "visualizer", "transition"
#: The display's photo by itself: every start draws it.
PHOTO = "photo"


def visualizer_label(mode: str, preset: str) -> str:
    return f"{VISUALIZER}/{mode}/{preset}"


def transition_label(transition_id: str) -> str:
    return f"{TRANSITION}/{transition_id}"


def parts(label: str) -> tuple[str, str, str]:
    """(kind, mode or transition, preset): ``""`` where a label has none."""
    kind, _, rest = label.partition("/")
    name, _, preset = rest.partition("/")
    return kind, name, preset
