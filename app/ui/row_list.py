"""A scrolling list that builds its rows only when they come into view."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QWidget

from . import theme

# Rows built beyond each edge, so a wheel step never shows a gap.
EXTRA_PX = 200


class RowList(QScrollArea):
    """Fixed-height rows, given as (height, function that builds the row).

    Building hundreds of widgets for a list that shows eight of them made
    every keystroke in a search box stall the panel.
    """

    _host: QWidget | None = None     # Qt sends events during construction

    def __init__(self, style: str, margins: tuple[int, int, int, int],
                 spacing: int = 0, parent=None):
        super().__init__(parent)
        self._left, self._top, self._right, self._bottom = margins
        self._spacing = spacing
        self._heights: list[int] = []
        self._tops: list[int] = []
        self._builders: list[Callable[[], QWidget]] = []
        self._built: dict[int, QWidget] = {}
        self._message: QLabel | None = None

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(style)
        self._host = QWidget()
        self._host.setStyleSheet(theme.qss("background: transparent;"))
        self._host.installEventFilter(self)
        self.setWidget(self._host)
        self.verticalScrollBar().valueChanged.connect(self._fill)

    # ------------------------------------------------------------------
    def set_rows(self, rows: list[tuple[int, Callable[[], QWidget]]]) -> None:
        self._clear()
        y = self._top
        for height, build in rows:
            self._tops.append(y)
            self._heights.append(height)
            self._builders.append(build)
            y += height + self._spacing
        self._host.setMinimumHeight(
            y - self._spacing + self._bottom if rows else 0)
        self._fill()

    def set_message(self, label: QLabel) -> None:
        """Show one note instead of rows."""
        self.set_rows([])
        self._message = label
        label.setParent(self._host)
        self._place_message()
        label.show()

    def row_count(self) -> int:
        return len(self._builders)

    def built_count(self) -> int:
        return len(self._built)

    def row(self, index: int) -> QWidget:
        """The row widget, built now if it has not been seen yet."""
        widget = self._built.get(index)
        if widget is None:
            widget = self._builders[index]()
            widget.setParent(self._host)
            self._built[index] = widget
            self._place(index)
            widget.show()
        return widget

    # ------------------------------------------------------------------
    def _clear(self) -> None:
        old = [*self._built.values()]
        if self._message is not None:
            old.append(self._message)
        for widget in old:
            widget.hide()
            widget.deleteLater()     # it may be handling the click right now
        self._message = None
        self._built.clear()
        self._heights.clear()
        self._tops.clear()
        self._builders.clear()

    def _row_width(self) -> int:
        return max(0, self._host.width() - self._left - self._right)

    def _place(self, index: int) -> None:
        self._built[index].setGeometry(self._left, self._tops[index],
                                       self._row_width(), self._heights[index])

    def _place_message(self) -> None:
        if self._message is not None:
            width = self._row_width()
            self._message.setGeometry(self._left, self._top, width,
                                      self._message.heightForWidth(width))

    def _fill(self) -> None:
        if not self._builders:
            return
        top = self.verticalScrollBar().value() - EXTRA_PX
        bottom = top + self.viewport().height() + 2 * EXTRA_PX
        first = max(0, bisect_right(self._tops, top) - 1)
        for index in range(first, bisect_left(self._tops, bottom)):
            self.row(index)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fill()

    def eventFilter(self, watched, event):  # noqa: N802
        if watched is self._host and event.type() == QEvent.Type.Resize:
            for index in self._built:
                self._place(index)
            self._place_message()
        return super().eventFilter(watched, event)
