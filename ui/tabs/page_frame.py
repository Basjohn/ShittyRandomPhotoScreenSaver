"""The one frame of a Settings page: where its title, its words, its pills and its boxes stand.

Every page starts at the same height, has the same left and right edge and the same distances. The scroll bar keeps its
room while there is nothing to scroll, so a page is as wide with it as without: nothing moves sideways, and nothing is
laid out twice, when a folding heading opens.
"""
from __future__ import annotations

from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QScrollBar, QVBoxLayout, QWidget

from ui.flow_layout import FlowContainer
from ui.tabs import shared_styles

PAGE_MARGIN = 24
PAGE_SPACING = 16
#: Right of a box and under it, for the shadow it casts there: what holds the box cuts the rest.
CAST_ROOM = 8


class PageBar(QScrollBar):
    """A page's scroll bar: its room is always kept, and it is drawn only where there is something to scroll."""

    def paintEvent(self, event) -> None:  # noqa: N802
        if self.maximum() > self.minimum():
            super().paintEvent(event)


class PageFrame(NamedTuple):
    scroll: QScrollArea
    layout: QVBoxLayout


#: What every page's controls wear. It hangs on the page's scroll area alone, before there is anything in it: each sheet
#: further out styles the whole page once more, at its building and at every theme change (50 ms on the Widgets page).
PAGE_STYLES = ("SLIDER_STYLE", "SPINBOX_STYLE", "COMBOBOX_STYLE", "CIRCLE_CHECKBOX_STYLE", "TOOLTIP_STYLE")


def page_scroll(parent: QWidget) -> QScrollArea:
    scroll = QScrollArea(parent)
    scroll.setVerticalScrollBar(PageBar(Qt.Orientation.Vertical, scroll))
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    shared_styles.apply_scroll_area_style(scroll, *PAGE_STYLES)
    return scroll


def fit_page_layout(layout: QVBoxLayout) -> QVBoxLayout:
    layout.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN, CAST_ROOM, PAGE_MARGIN)
    layout.setSpacing(PAGE_SPACING)
    return layout


def build_page_frame(tab: QWidget, title: str, words: str = "") -> PageFrame:
    """``tab``'s whole page: scrolling, with its title and, where it needs them, its words. What the page holds goes
    into the layout given back, a box in a ``page_around`` it."""
    scroll = page_scroll(tab)
    content = QWidget()
    layout = fit_page_layout(QVBoxLayout(content))
    scroll.setWidget(content)
    outer = QVBoxLayout(tab)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.addWidget(scroll)
    heading = QLabel(title)
    shared_styles.apply_shared_label_style(heading, "PAGE_TITLE_STYLE")
    layout.addWidget(heading)
    if words:
        said = QLabel(words)
        said.setWordWrap(True)
        shared_styles.apply_shared_label_style(said, "INFO_LABEL_STYLE")
        layout.addWidget(said)
    return PageFrame(scroll, layout)


def pill_row() -> FlowContainer:
    """What a page's pills stand in: in columns, between the same edges as the boxes below them."""
    row = FlowContainer(h_spacing=8, v_spacing=8, columns=True)
    row.flow.setContentsMargins(0, 0, CAST_ROOM, 0)
    return row


def page_around(*boxes: QWidget) -> QWidget:
    """What holds a page's boxes, with room for their shadows from the start: room given only once they are styled comes
    after they were laid out. Call it while a box is still empty: a filled one is styled again, widget by widget, when it
    is moved (30 ms on the Steam page)."""
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, CAST_ROOM, CAST_ROOM)
    layout.setSpacing(PAGE_SPACING)
    for box in boxes:
        layout.addWidget(box)
    return page


__all__ = ["CAST_ROOM", "PAGE_MARGIN", "PAGE_SPACING", "PAGE_STYLES", "PageBar", "PageFrame", "build_page_frame", "fit_page_layout",
           "page_around", "page_scroll", "pill_row"]
