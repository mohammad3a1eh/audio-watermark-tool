"""Queue of audio files: any number, all processed with the same settings."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QWidget

from core.formats import AUDIO_EXTENSIONS
from core.utils import format_bytes

ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_STATUS = Qt.ItemDataRole.UserRole + 1

_MARKS = {"running": "\u25B6 ", "done": "\u2714 ", "failed": "\u2716 ", "cancelled": "\u25A0 "}


class AudioListWidget(QListWidget):
    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setToolTip("Drop audio files here. The list is processed from top to bottom.")

    # ----------------------------------------------------------- public --
    def paths(self) -> list[str]:
        return [self.item(i).data(ROLE_PATH) for i in range(self.count())]

    def add_paths(self, paths: list[str]) -> tuple[int, list[str]]:
        known = set(self.paths())
        added = 0
        rejected: list[str] = []
        for raw in paths:
            full = os.path.abspath(raw)
            if Path(full).suffix.lower() not in AUDIO_EXTENSIONS or not os.path.isfile(full):
                rejected.append(Path(full).name)
                continue
            if full in known:
                continue
            item = QListWidgetItem()
            item.setData(ROLE_PATH, full)
            item.setData(ROLE_STATUS, "")
            item.setToolTip(full)
            self._refresh_text(item)
            self.addItem(item)
            known.add(full)
            added += 1
        if added:
            self.changed.emit()
        return added, rejected

    def remove_selected(self) -> None:
        for item in self.selectedItems():
            self.takeItem(self.row(item))
        self.changed.emit()

    def clear_all(self) -> None:
        self.clear()
        self.changed.emit()

    def move_current(self, delta: int) -> None:
        row = self.currentRow()
        new = row + delta
        if row < 0 or not 0 <= new < self.count():
            return
        item = self.takeItem(row)
        self.insertItem(new, item)
        self.setCurrentRow(new)
        self.changed.emit()

    def current_path(self) -> str:
        item = self.currentItem()
        return item.data(ROLE_PATH) if item else ""

    def set_status(self, row: int, status: str) -> None:
        item = self.item(row)
        if item is not None:
            item.setData(ROLE_STATUS, status)
            self._refresh_text(item)

    def reset_status(self) -> None:
        for row in range(self.count()):
            self.set_status(row, "")

    def status_of(self, row: int) -> str:
        item = self.item(row)
        return item.data(ROLE_STATUS) if item else ""

    # ---------------------------------------------------------- internals --
    @staticmethod
    def _refresh_text(item: QListWidgetItem) -> None:
        path = item.data(ROLE_PATH)
        try:
            size = format_bytes(os.path.getsize(path))
        except OSError:
            size = "?"
        mark = _MARKS.get(item.data(ROLE_STATUS), "")
        item.setText(f"{mark}{Path(path).name}   ({size})")

    # ----------------------------------------------------------- events --
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.add_paths(paths)
        event.acceptProposedAction()
