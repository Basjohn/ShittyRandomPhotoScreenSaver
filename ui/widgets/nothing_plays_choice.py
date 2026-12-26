"""The one question "When Nothing Plays": what the Visualizers do while no music plays, Idle or Pause.

One control for the Visualizers page's Setup and for Guided Setup, so both ask it in the same words. The value is
``widgets.spotify_visualizer.when_nothing_plays``; whoever places the control stores it.
"""
from __future__ import annotations

from PySide6.QtWidgets import QSizePolicy

from core.settings.models import WHEN_NOTHING_PLAYS_IDLE, WHEN_NOTHING_PLAYS_PAUSE
from ui.widgets.segmented_choice import SegmentedChoice

LABEL = "When Nothing Plays"
IDLE_TIP = "Idle: the Visualizer goes quiet and keeps moving gently."
PAUSE_TIP = ("Pause: the Visualizer dims and stands still, and uses almost nothing. It comes back when music plays "
             "again.")
#: What a page says of Pause beside the choice, in what is seen: the word alone reads like pausing the music.
PAUSE_NOTE = "With Pause the Visualizer dims and stands still until music plays."
#: The same on Guided Setup's last page.
PAUSE_SUMMARY = "Dims and stands still when nothing plays"


def nothing_plays_choice(parent=None) -> SegmentedChoice:
    """Idle / Pause, each with a tooltip of its own, as wide as its words need."""
    choice = SegmentedChoice(((WHEN_NOTHING_PLAYS_IDLE, "Idle"), (WHEN_NOTHING_PLAYS_PAUSE, "Pause")), parent)
    choice.set_item_tip(WHEN_NOTHING_PLAYS_IDLE, IDLE_TIP)
    choice.set_item_tip(WHEN_NOTHING_PLAYS_PAUSE, PAUSE_TIP)
    choice.setAccessibleName(LABEL)
    choice.setAccessibleDescription(f"{IDLE_TIP} {PAUSE_TIP}")
    choice.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return choice
