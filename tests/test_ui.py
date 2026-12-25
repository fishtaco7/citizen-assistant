"""Window behaviour that does not need the game, a network or a visible screen."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from app.inventory import InventoryStore  # noqa: E402
from app.ui.clear_button import ClearButton, add_clear_button  # noqa: E402
from app.ui.hauling_panel import HaulingPanel  # noqa: E402
from app.ui.inventory_panel import InventoryPanel  # noqa: E402
from app.ui.settings_panel import SettingsPanel  # noqa: E402

APP = QApplication.instance() or QApplication([])


class ClearButtonTests(unittest.TestCase):
    def test_only_visible_with_text_and_clears_it(self):
        field = QLineEdit()
        button = add_clear_button(field)
        self.assertTrue(button.isHidden())
        field.setText("gold")
        self.assertFalse(button.isHidden())
        button.click()
        self.assertEqual(field.text(), "")
        self.assertTrue(button.isHidden())

    def test_station_picker_is_emptied(self):
        store = InventoryStore(Path(tempfile.mkdtemp()) / "inventory.json")
        combo = InventoryPanel(store).location
        combo.setCurrentIndex(3)
        combo.lineEdit().findChild(ClearButton).click()
        self.assertEqual((combo.currentIndex(), combo.currentText()), (-1, ""))

    def test_commodity_picker_returns_to_all(self):
        panel = HaulingPanel()
        panel._fetch_routes = panel._fetch_top_routes = lambda *a, **k: None
        panel.commodity.blockSignals(True)
        panel.commodity.clear()
        panel.commodity.addItem("All commodities", 0)
        panel.commodity.addItem("Gold", 7)
        panel.commodity.blockSignals(False)
        panel.commodity.setCurrentIndex(1)
        self.assertEqual(panel.current_commodity(), 7)
        panel.commodity.lineEdit().findChild(ClearButton).click()
        self.assertEqual(panel.commodity.currentIndex(), 0)
        self.assertEqual(panel.commodity.currentText(), "")


class SettingsTests(unittest.TestCase):
    def test_restart_is_offered_only_for_a_new_size(self):
        panel = SettingsPanel()
        self.assertTrue(panel.ui_scale_pending.isHidden())
        panel.ui_scale_slider.setValue(125)
        self.assertFalse(panel.ui_scale_pending.isHidden())
        panel.ui_scale_slider.setValue(100)
        self.assertTrue(panel.ui_scale_pending.isHidden())


if __name__ == "__main__":
    unittest.main()
