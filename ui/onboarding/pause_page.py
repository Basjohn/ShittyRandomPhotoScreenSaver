"""Guided Setup's Pause And Resume step: when the saver pauses itself and when it carries on.

The rows (keys, labels, ranges, tooltips) are the Accessibility page's own tables; this page only arranges them, with
one line each on what they do, under a strip that draws the result: what pauses it under the first arrow, what resumes
it under the second. Edits go to the wizard's draft.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.onboarding.common import Page, checkbox, font_with_point_delta, text_label, title_case
from ui.onboarding.state import PAUSE_PREFIX, auto_pause_choice
from ui.settings_theme_runtime import get_active_settings_theme
from ui.tabs import shared_styles
from ui.tabs.accessibility_tab import AccessibilityTab
from ui.tabs.shared_styles import NoWheelSlider

#: What each switch does, under its name. The full explanation is the Accessibility page's tooltip.
DETAILS = {
    "auto_enabled": "Off, only you pause it.",
    "auto_idle_enabled": "No mouse or keyboard use.",
    "auto_time_enabled": "Once, after the saver starts.",
    "auto_display_enabled": "A monitor it is shown on goes away.",
    "auto_resume_enabled": "Off, it stays paused until you press Space.",
    "auto_resume_activity_enabled": "Move the mouse or press a key.",
    "auto_resume_display_enabled": "A few seconds after your displays are back.",
}
#: The minutes each trigger owns, on its own row.
MINUTES = {"auto_idle_enabled": "auto_idle_minutes", "auto_time_enabled": "auto_time_minutes"}
#: What Enable Auto-Pause starts with when no trigger is chosen yet: a switch that does nothing is not a choice.
FIRST_TRIGGER = "auto_idle_enabled"


class PauseStory(QWidget):
    """Playing, PAUSED, Playing: the chosen triggers written on the way from one to the next."""

    #: The most lines written over an arrow. Their room is always kept: a switch never moves the page.
    LINES = 3
    BOX, OVER_LINE, UNDER_BOX = 52.0, 8.0, 4.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pauses: tuple[str, ...] = ()
        self._resumes: tuple[str, ...] = ()
        self._fit()

    def _fit(self) -> None:
        words = QFontMetricsF(font_with_point_delta(self, 0)).height()
        over = max(self.BOX / 2, self.OVER_LINE + self.LINES * words)
        self.setFixedHeight(round(over + self.BOX / 2 + self.UNDER_BOX + 0.5))

    def event(self, event):
        if event.type() in (QEvent.Type.Polish, QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit()
        return super().event(event)

    def set_story(self, pauses, resumes) -> None:
        self._pauses, self._resumes = tuple(pauses), tuple(resumes)
        self.setAccessibleName("What will happen")
        self.setAccessibleDescription(
            f"Playing. {', '.join(self.steps()[0])}: paused. {', '.join(self.steps()[1])}: playing.")
        self.update()

    def steps(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """The words on the two arrows: by hand wherever nothing is chosen."""
        return tuple(tuple(title_case(text) for text in chosen or (by_hand,)) for chosen, by_hand in (
            (self._pauses, "You press Pause"), (self._resumes, "You press Space")))

    def paintEvent(self, _event):
        theme = get_active_settings_theme()

        def color(token: str, alpha: int | None = None) -> QColor:
            value = QColor(*theme.color(token).as_tuple())
            if alpha is not None:
                value.setAlpha(alpha)
            return value

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        name_font = font_with_point_delta(self, 2)
        name_font.setBold(True)
        step_font = font_with_point_delta(self, 0)
        width, box = float(self.width()), QRectF(0, 0, min(168.0, self.width() * 0.2), self.BOX)
        middle = self.height() - box.height() / 2 - self.UNDER_BOX
        accent, text = color("control.list.selected_accent"), color("panel.group.text")
        centres = (box.width() / 2 + 2, width / 2, width - box.width() / 2 - 2)
        for index, (centre, name) in enumerate(zip(centres, ("Playing", "PAUSED", "Playing"))):
            paused = index == 1
            rect = QRectF(box)
            rect.moveCenter(QPointF(centre, middle))
            painter.setBrush(color("control.list.selected_accent", 120) if paused
                             else color("control.button.surface", 110))
            painter.setPen(QPen(accent if paused else color("control.button.border", 165), 2.5 if paused else 2.0))
            painter.drawRoundedRect(rect, 8, 8)
            painter.setFont(name_font)
            words = QFontMetricsF(name_font).horizontalAdvance(name)
            left = centre - (words + 22) / 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(text)
            if paused:
                painter.drawRoundedRect(QRectF(left, middle - 7, 4.5, 14), 1, 1)
                painter.drawRoundedRect(QRectF(left + 8, middle - 7, 4.5, 14), 1, 1)
            else:
                painter.drawPolygon(QPolygonF([QPointF(left, middle - 7), QPointF(left + 12.5, middle),
                                               QPointF(left, middle + 7)]))
            painter.setPen(text)
            painter.drawText(QRectF(left + 22, rect.top(), words + 2, rect.height()),
                             Qt.AlignmentFlag.AlignVCenter, name)
        painter.setFont(step_font)
        metrics = QFontMetricsF(step_font)
        for index, lines in enumerate(self.steps()):
            start = centres[index] + box.width() / 2 + 10
            end = centres[index + 1] - box.width() / 2 - 10
            painter.setPen(QPen(accent, 2.0))
            painter.drawLine(QPointF(start, middle), QPointF(end - 8, middle))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawPolygon(QPolygonF([QPointF(end - 10, middle - 6), QPointF(end, middle),
                                           QPointF(end - 10, middle + 6)]))
            painter.setPen(text)
            top = middle - self.OVER_LINE - metrics.height() * len(lines)
            for row, line in enumerate(lines):
                painter.drawText(QRectF(start, top + metrics.height() * row, end - start, metrics.height()),
                                 Qt.AlignmentFlag.AlignCenter,
                                 metrics.elidedText(line, Qt.TextElideMode.ElideRight, end - start))


class PausePage(Page):
    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.checks, self.sliders, self._values, self._suffix = {}, {}, {}, {}
        self.body.addWidget(text_label("Pause and resume", heading=True))
        self.body.addWidget(text_label(
            "The saver can pause itself while you are away and carry on when you are back. While paused the picture "
            "holds still and the PC has less to do. Point at a display's top-right corner for its Pause button; Space "
            "resumes."))
        self.story = PauseStory()
        self.body.addWidget(self.story)
        columns = QHBoxLayout()
        columns.setSpacing(40)
        _section, self.pause_rows = self._section("Pause by itself", AccessibilityTab.AUTO_PAUSE_ROWS, columns)
        self.resume_section, self.resume_rows = self._section(
            "Resume by itself", AccessibilityTab.AUTO_RESUME_ROWS, columns)
        self.body.addLayout(columns, 1)
        self.refresh()

    def _section(self, title: str, rows, columns: QHBoxLayout) -> tuple[QWidget, QWidget]:
        """A column: one switch and, inset under it, the choices it opens. Returns (its content, those choices); the
        column keeps its place while its content is hidden."""
        column, section = QWidget(), QWidget()
        place = QVBoxLayout(column)
        place.setContentsMargins(0, 0, 0, 0)
        place.addWidget(section)
        place.addStretch()
        columns.addWidget(column, 1)
        layout = QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(text_label(title, heading=True))
        table = {leaf: (kind, label, options) for leaf, kind, label, options, _shown in rows}
        master = rows[0][0]
        layout.addWidget(self._check(master, table[master][1]))
        holder = QWidget()
        grid = QGridLayout(holder)                             # its first column lines the sliders up
        grid.setContentsMargins(34, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        choices = [(leaf, label) for leaf, (kind, label, _options) in table.items()
                   if kind == "check" and leaf != master]
        for row, (leaf, label) in enumerate(choices):
            if leaf in MINUTES:
                grid.addWidget(self._check(leaf, label), row, 0)
                self._minutes(grid, row, MINUTES[leaf], table[MINUTES[leaf]][2])
            else:
                grid.addWidget(self._check(leaf, label), row, 0, 1, 3)
        layout.addWidget(holder)
        return section, holder

    def _check(self, leaf: str, label: str):
        check = checkbox("")
        check.setText(f"{label}\n{title_case(DETAILS[leaf])}")             # the label as the Accessibility page has it
        check.setMinimumHeight(48)
        check.setToolTip(AccessibilityTab.PAUSE_TIPS[leaf])
        check.toggled.connect(lambda checked, key=leaf: self._toggle(key, bool(checked)))
        self.checks[leaf] = check
        return check

    def _minutes(self, grid: QGridLayout, row: int, leaf: str, options) -> None:
        slider = NoWheelSlider(Qt.Orientation.Horizontal)
        slider.setRange(*options["range"])
        slider.setToolTip(AccessibilityTab.PAUSE_TIPS[leaf])
        value = QLabel()
        shared_styles.apply_shared_label_style(value, "INFO_LABEL_EMPHASIS_STYLE")
        value.setMinimumWidth(64)
        slider.valueChanged.connect(lambda minutes, key=leaf: self._show_minutes(key, minutes))
        slider.valueCommitted.connect(lambda minutes, key=leaf: self._store(key, int(minutes)))
        grid.addWidget(slider, row, 1)
        grid.addWidget(value, row, 2)
        self.sliders[leaf], self._values[leaf], self._suffix[leaf] = slider, value, options["suffix"]

    def _show_minutes(self, leaf: str, minutes: int) -> None:
        self._values[leaf].setText(f"{minutes}{self._suffix[leaf]}")

    def _toggle(self, leaf: str, checked: bool) -> None:
        if leaf == "auto_enabled" and checked and not auto_pause_choice(self.settings, master=True)[0]:
            self.settings.set(PAUSE_PREFIX + FIRST_TRIGGER, True)
        self._store(leaf, checked)

    def _store(self, leaf: str, value) -> None:
        self.settings.set(PAUSE_PREFIX + leaf, value)
        self.refresh()

    def refresh(self):
        """Show the draft. A choice is hidden while the switch above it is off, as on the Accessibility page."""
        for leaf, check in self.checks.items():
            with QSignalBlocker(check):
                check.setChecked(self.settings.get_bool(PAUSE_PREFIX + leaf))
        for leaf, slider in self.sliders.items():
            with QSignalBlocker(slider):
                slider.setValue(int(self.settings.get(PAUSE_PREFIX + leaf)))
            self._show_minutes(leaf, slider.value())
        on = self.checks["auto_enabled"].isChecked()
        self.pause_rows.setVisible(on)
        self.resume_section.setVisible(on)
        self.resume_rows.setVisible(self.checks["auto_resume_enabled"].isChecked())
        for switch, leaf in MINUTES.items():
            shown = self.checks[switch].isChecked()
            self.sliders[leaf].setVisible(shown)
            self._values[leaf].setVisible(shown)
        self.story.set_story(*auto_pause_choice(self.settings))
