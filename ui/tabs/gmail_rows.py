"""The Gmail page's own rows (``Own`` in ``core/settings/widget_settings.py``): how the text is shared between sender and
subject, and the sound's file with the buttons that choose and try it. Guided Setup has the same two buttons."""
from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QLabel, QLineEdit, QVBoxLayout, QWidget
from shiboken6 import Shiboken

from ui.styled_popup import StyledPopup
from ui.tabs.shared_styles import NoWheelSlider, add_aligned_row
from ui.widgets.outlined_button import OutlinedButton

if TYPE_CHECKING:
    from core.settings.controls import Slider, Text
    from ui.tabs.spec_page import Field, SpecPage


def add_text_balance(_page: "SpecPage", rows: QVBoxLayout, control: "Slider") -> "Field":
    """The sender's column stands at the left, so its share grows to the left."""
    from ui.tabs.spec_page import Field

    share, words = NoWheelSlider(Qt.Orientation.Horizontal), QLabel()
    share.setRange(int(control.low), int(control.high))
    share.setInvertedAppearance(True)
    share.setInvertedControls(True)
    share.setMinimumWidth(220)
    share.setToolTip(control.tooltip)
    words.setMinimumWidth(166)

    def say(sender: int) -> None:
        words.setText(f"Sender {sender}% / Subject {100 - sender}%")

    def show(sender: int) -> None:
        share.setValue(sender)
        say(share.value())                                      # a page loads with its signals silent
    share.valueChanged.connect(say)
    line, _label = add_aligned_row(rows, control.label, wrap=True)
    line.addWidget(share)
    line.addWidget(words)
    line.addStretch()
    return Field(share, share.valueChanged, show, share.value)


def add_sound_file(page: "SpecPage", rows: QVBoxLayout, control: "Text") -> "Field":
    file = page.make(control)
    file.widget.setMinimumWidth(220)
    line, _label = add_aligned_row(rows, control.label, wrap=True)
    line.addWidget(file.widget)
    for words, pressed in (
            ("Browse...", lambda: browse_sound(page.widget, file.widget)),
            ("Test", lambda: try_sound(page.widget, file.said(), page.field("sound_volume_percent").said()))):
        button = OutlinedButton(words, role="standard")
        button.clicked.connect(pressed)
        line.addWidget(button)
    line.addStretch()
    return file


def browse_sound(owner: QWidget, file: QLineEdit) -> None:
    """Choose the sound's file, and say at once if it cannot be played."""
    from core.audio.app_sounds import FILES, app_sounds

    chosen = Path(file.text()) if file.text() else None
    path, _filter = QFileDialog.getOpenFileName(
        owner, "Choose Notification Sound", str(chosen.parent) if chosen and chosen.exists() else "",
        f"Audio Files ({FILES});;All Files (*.*)")
    if path:
        file.setText(path)
        app_sounds().check(path, partial(_say_of_sound, owner))


def try_sound(owner: QWidget, path: str, volume: int) -> None:
    from core.audio.app_sounds import app_sounds

    app_sounds().mail(path, volume, partial(_say_of_sound, owner))


def _say_of_sound(owner: QWidget, why: str) -> None:
    """The one sentence about a sound that is not heard. Its file may have taken seconds: the page can be gone."""
    if Shiboken.isValid(owner):
        StyledPopup.show_warning(owner, "Notification Sound", why)


__all__ = ["add_sound_file", "add_text_balance", "browse_sound", "try_sound"]
