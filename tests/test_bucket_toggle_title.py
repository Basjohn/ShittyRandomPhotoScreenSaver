"""A bucket header's title is a plain label: an ampersand in it is drawn and measured, never taken as a mnemonic."""
from __future__ import annotations

from PySide6.QtGui import QColor

from ui.widgets.continuous_border import BucketToggle


def _ink_columns(toggle: BucketToggle) -> int:
    toggle.resize(toggle.sizeHint())
    image = toggle.grab().toImage()
    base = image.pixelColor(image.width() - 3, image.height() // 2)
    return sum(1 for x in range(image.width())
               if any(_differs(image.pixelColor(x, y), base) for y in range(4, image.height() - 4)))


def _differs(a: QColor, b: QColor) -> bool:
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue()) > 240      # the words, not the material under them


def test_an_ampersand_in_a_bucket_title_is_drawn_and_given_room(qtbot):
    plain, ampersand = BucketToggle(), BucketToggle()
    for toggle, text in ((plain, "Connection  Privacy and what else belongs"), (ampersand, "Connection & Privacy and what else belongs")):
        qtbot.addWidget(toggle)
        toggle.setText(text)
    assert ampersand.sizeHint().width() > plain.sizeHint().width()
    assert _ink_columns(ampersand) > _ink_columns(plain)
