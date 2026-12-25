"""The small "x" at the right of a search box that empties it."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QLineEdit, QPushButton

from . import theme

SIZE = 18


class ClearButton(QPushButton):
    """Sits inside a line edit and is only visible while there is text."""

    def __init__(self, field: QLineEdit, on_clear: Callable[[], None]):
        super().__init__("✕", field)
        self._field = field
        self._on_clear = on_clear
        self.setFixedSize(theme.px(SIZE), theme.px(SIZE))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Clear")
        self.setAccessibleName("Clear search")
        self.setStyleSheet(theme.qss("""
            QPushButton { color: rgba(150,166,182,0.95); background: transparent;
                          border: none; padding: 0; font-size: 10px; }
            QPushButton:hover { color: #ffffff; }
        """))
        # Keep typed text from running underneath the button.
        margins = field.textMargins()
        margins.setRight(theme.px(SIZE))
        field.setTextMargins(margins)

        self.clicked.connect(self._clear)
        field.textChanged.connect(lambda text: self.setVisible(bool(text)))
        field.installEventFilter(self)
        self.setVisible(bool(field.text()))
        self._place()

    def _clear(self) -> None:
        self._on_clear()
        self._field.setFocus()

    def _place(self) -> None:
        self.move(self._field.width() - self.width() - theme.px(3),
                  (self._field.height() - self.height()) // 2)

    def eventFilter(self, watched, event):  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self._place()
        return False


def add_clear_button(field: QLineEdit,
                     on_clear: Callable[[], None] | None = None) -> ClearButton:
    """Give ``field`` an "x"; ``on_clear`` replaces the plain ``clear()``."""
    return ClearButton(field, on_clear or field.clear)
