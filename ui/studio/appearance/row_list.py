"""The side panel's rows for QML: a list whose rows come and go one by one, so the view keeps its place and can fade."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from difflib import SequenceMatcher
from typing import Any

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, QObject, Qt

_ROLES = {Qt.ItemDataRole.UserRole + at: name for at, name in
          enumerate(("kind", "rowId", "title", "icon", "open", "now"))}
_ROLE_OF = {name: role for role, name in _ROLES.items()}
_NOTHING = QModelIndex()


class RowList(QAbstractListModel):
    """``rows``: dictionaries with a ``rowId`` of their own. What a row shows now (``now`` for QML)
    is asked of ``state``."""

    def __init__(self, parent: QObject, state: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        super().__init__(parent)
        self._state = state
        self._rows: list[dict[str, Any]] = []
        self._shown: list[dict[str, Any]] = []

    def rowCount(self, parent: QModelIndex = _NOTHING) -> int:  # noqa: N802 - Qt override
        return 0 if parent.isValid() else len(self._rows)

    def roleNames(self) -> dict[int, QByteArray]:  # noqa: N802 - Qt override
        return {role: QByteArray(name.encode()) for role, name in _ROLES.items()}

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        name = _ROLES.get(role)
        if name == "now":
            return self._shown[index.row()]
        return self._rows[index.row()].get(name)

    @property
    def rows(self) -> list[dict[str, Any]]:
        return self._rows

    def row_of(self, row_id: str) -> int:
        return next((at for at, row in enumerate(self._rows) if row["rowId"] == row_id), -1)

    def show(self, rows: list[dict[str, Any]]) -> None:
        """Make the list ``rows``: rows that stay keep their place in the view."""
        old, new = [row["rowId"] for row in self._rows], [row["rowId"] for row in rows]
        for action, start, end, at, until in reversed(SequenceMatcher(None, old, new, autojunk=False).get_opcodes()):
            if action in ("replace", "delete"):
                self.beginRemoveRows(_NOTHING, start, end - 1)
                del self._rows[start:end], self._shown[start:end]
                self.endRemoveRows()
            if action in ("replace", "insert"):
                self.beginInsertRows(_NOTHING, start, start + until - at - 1)
                self._rows[start:start] = rows[at:until]
                self._shown[start:start] = [self._state(row) for row in rows[at:until]]
                self.endInsertRows()
        for at, row in enumerate(rows):
            if row != self._rows[at]:
                self._rows[at] = row
                self._tell(at, ("title", "icon", "open"))
        self.refresh()

    def refresh(self, row_ids: Iterable[str] | None = None) -> int:
        """Ask for the states again (all, or those of ``row_ids``); only rows whose state differs are told of."""
        wanted = None if row_ids is None else frozenset(row_ids)
        told = 0
        for at, row in enumerate(self._rows):
            if wanted is not None and row["rowId"] not in wanted:
                continue
            state = self._state(row)
            if state != self._shown[at]:
                self._shown[at] = state
                self._tell(at, ("now",))
                told += 1
        return told

    def _tell(self, at: int, names: tuple[str, ...]) -> None:
        index = self.index(at)
        self.dataChanged.emit(index, index, [_ROLE_OF[name] for name in names])


__all__ = ["RowList"]
