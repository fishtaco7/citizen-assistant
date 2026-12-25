"""The list that builds rows only when they come into view."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app.ui.row_list import RowList  # noqa: E402

APP = QApplication.instance() or QApplication([])


class RowListTests(unittest.TestCase):
    def setUp(self):
        self.list = RowList("", margins=(2, 2, 2, 2), spacing=3)
        self.list.resize(300, 400)
        self.list.show()
        self.fill(200)

    def tearDown(self):
        self.list.close()

    def fill(self, count):
        self.list.set_rows([(60, lambda i=i: QLabel(str(i)))
                            for i in range(count)])
        APP.processEvents()

    def shown_at(self, y):
        widget = self.list.widget().childAt(20, y)
        return widget.text() if widget else None

    def test_only_visible_rows_are_built(self):
        self.assertEqual(self.list.row_count(), 200)
        self.assertLess(self.list.built_count(), 15)

    def test_no_gaps_at_any_scroll_position(self):
        bar = self.list.verticalScrollBar()
        height = self.list.viewport().height()
        for value in [*range(0, bar.maximum(), 777), bar.maximum()]:
            bar.setValue(value)
            for index in range(200):
                y = 2 + index * 63 + 30
                if value <= y < value + height:
                    self.assertEqual(self.shown_at(y), str(index))
        self.assertEqual(self.shown_at(2 + 199 * 63 + 30), "199")

    def test_shorter_list_after_scrolling_to_the_end(self):
        bar = self.list.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.fill(3)
        self.assertEqual(bar.value(), 0)
        self.assertEqual([self.shown_at(32 + 63 * i) for i in range(3)],
                         ["0", "1", "2"])

    def test_message_replaces_rows_and_rows_replace_message(self):
        label = QLabel("Nothing here")
        self.list.set_message(label)
        APP.processEvents()
        self.assertEqual(self.list.row_count(), 0)
        self.assertTrue(label.isVisible())
        self.assertGreater(label.height(), 0)
        self.fill(5)
        self.assertEqual(self.shown_at(32), "0")


if __name__ == "__main__":
    unittest.main()
