"""The Feeds page's own rows (``Own`` in ``core/settings/widget_settings.py``): a feed's address and a category's publishers,
each with the button that tries them now.

Only that button goes to the network: neither typing nor ticking does. It asks as the running card would, off the GUI
thread, and leaves the card's cache alone."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget
from shiboken6 import Shiboken

from core.feeds.news import news_providers_for
from core.feeds.normalization import redacted_url_for_log
from core.logging.logger import get_logger
from core.threading.manager import ThreadManager
from ui.tabs.shared_styles import LABEL_WIDTH, add_check_columns, fit_nested_rows, mark_label_annotation, show_status
from ui.widgets.outlined_button import OutlinedButton

if TYPE_CHECKING:
    from core.settings.controls import Text
    from core.settings.widget_settings import Several
    from ui.tabs.spec_page import Field, SpecPage

logger = get_logger(__name__)
_FAILURES = {
    "FeedDiscoveryError": "no feed found at this address",
    "FeedEmptyError": "the feed has no items right now",
    "FeedTransportError": "the address could not be reached",
    "ValueError": "not a valid http(s) address",
}


def _probe(url: str) -> Any:
    from core.feeds.probe import probe_feed_url

    return probe_feed_url(url)


def _failure(result: Any) -> str:
    failure = str(result.failure or "could not be validated")
    return _FAILURES.get(failure, failure)


def _feed_words(result: Any) -> str:
    if not result.ok:
        return f"FAILED · {_failure(result)[:180]}"
    said = [f"OK · {str(result.format or 'feed').upper()} · {result.item_count} items · {result.actionable_count} links · "
            f"{result.image_count} with images"]
    if result.newest_unix:
        said.append(f"newest {datetime.fromtimestamp(result.newest_unix):%Y-%m-%d %H:%M}")
    if result.discovered:
        said.append(f"feed found at {redacted_url_for_log(result.feed_url)}")
    return " · ".join(said)


def _publisher_words(results: list[tuple[str, Any]]) -> str:
    """All of them in one line, then a line for each that failed."""
    failed = [f"{name}: {_failure(result)[:120]}" for name, result in results if not result.ok]
    stories = sum(result.item_count for _name, result in results if result.ok)
    head = f"{len(results) - len(failed)} of {len(results)} publishers OK · {stories} stories"
    return "\n".join((f"FAILED · {head}" if failed else f"OK · {head}", *failed))


class _Test:
    """A button and, under it, the line that says what it found: empty and hidden until it is pressed."""

    def __init__(self, rows: QVBoxLayout, words: str, tooltip: str, asked: Callable[[], Any], missing: str, running: str,
                 work: Callable[[Any], Any], said: Callable[[Any], str], indent: int = 0) -> None:
        self._asked, self._missing, self._running, self._work, self._said = asked, missing, running, work, said
        self.button = OutlinedButton(words, role="standard")
        self.button.setToolTip(tooltip)
        self.button.clicked.connect(self._press)
        line = QHBoxLayout()
        line.setContentsMargins(indent, 0, 0, 0)
        line.addWidget(self.button)
        line.addStretch()
        rows.addLayout(line)
        self.status = QLabel("")
        mark_label_annotation(self.status)
        self.status.setWordWrap(True)
        self.status.setContentsMargins(indent, 0, 0, 0)
        self.status.setVisible(False)
        rows.addWidget(self.status)

    def say(self, words: str) -> None:
        self.status.setText(words)
        self.status.setVisible(bool(words))

    def _press(self) -> None:
        asked = self._asked()
        if not asked:
            self.say(self._missing)
            return
        self.button.setEnabled(False)
        self.say(self._running)

        def tell(task: Any) -> None:
            if not Shiboken.isValid(self.button):               # the page went meanwhile
                return
            self.button.setEnabled(True)
            self.say(self._said(task.result) if task.success else "FAILED · feed test task failed")

        try:
            ThreadManager.require_app_shared().submit_io_task(
                self._work, asked, callback=lambda task: ThreadManager.run_on_ui_thread(lambda: tell(task)))
        except Exception as exc:
            logger.warning("[FEEDS_TAB] A feed test could not start: %s", exc)
            self.button.setEnabled(True)
            self.say("FAILED · feed test could not start")


def add_address(page: "SpecPage", rows: QVBoxLayout, control: "Text") -> "Field":
    from ui.tabs.spec_page import Field

    line = page.make(control)
    page.add_labelled(rows, control.label, control.key, line)
    test = _Test(rows, "TEST FEED", "Fetch the address once and report what it contains.", line.said,
                 "Enter a feed or website address first.", "Testing (finding the site's feed if needed)…", _probe, _feed_words,
                 indent=LABEL_WIDTH + 12)

    def show(address: str) -> None:
        line.show(address)
        test.say("")
    return Field(line.widget, line.changed, show, line.said, fills=line.fills)


class _Publishers(QWidget):
    """A tick for each of the category's publishers, and the word that none is ticked."""

    changed = Signal()

    def __init__(self, widget_id: str) -> None:
        super().__init__()
        rows = fit_nested_rows(QVBoxLayout(self))
        columns = add_check_columns(rows, 3)
        self._providers = news_providers_for(widget_id)
        self._ticks = {provider.provider_id: QCheckBox(provider.display_name) for provider in self._providers}
        for provider, tick in zip(self._providers, self._ticks.values(), strict=True):
            tick.setProperty("circleIndicator", True)
            tick.setToolTip(provider.url)
            tick.toggled.connect(self._ticked)
            columns.addWidget(tick)
        self._none = QLabel("No publisher selected: this card will not appear.")
        mark_label_annotation(self._none)
        show_status(self._none, "warning")
        rows.addWidget(self._none)

    def _ticked(self) -> None:
        self._none.setVisible(not self.said())
        self.changed.emit()

    def said(self) -> list[str]:
        return [name for name, tick in self._ticks.items() if tick.isChecked()]

    def chosen(self) -> list[tuple[str, str]]:
        """The name and the address of each that is ticked."""
        return [(provider.display_name, provider.url) for provider in self._providers
                if self._ticks[provider.provider_id].isChecked()]

    def show_these(self, names: list[str]) -> None:
        """One change, however many ticks it moves."""
        moved = names != self.said()
        for name, tick in self._ticks.items():
            before = tick.blockSignals(True)
            tick.setChecked(name in names)
            tick.blockSignals(before)
        self._none.setVisible(not names)
        if moved:
            self.changed.emit()


def add_publishers(page: "SpecPage", rows: QVBoxLayout, _control: "Several") -> "Field":
    from ui.tabs.spec_page import Field

    publishers = _Publishers(page.spec.widget_id)
    rows.addWidget(publishers)
    test = _Test(rows, "TEST SOURCES", "Fetch each selected publisher once and report any that fail.", publishers.chosen,
                 "Select at least one publisher first.", "Testing each selected publisher…",
                 lambda chosen: [(name, _probe(url)) for name, url in chosen], _publisher_words)

    def show(names: list[str]) -> None:
        publishers.show_these(names)
        test.say("")
    return Field(publishers, publishers.changed, show, publishers.said)


__all__ = ["add_address", "add_publishers"]
