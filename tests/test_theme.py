"""Regression tests for the Westlake Photonics theme switcher and Phosphor Duotone icons."""

import unittest

from PySide6.QtWidgets import QApplication

from labcraft import theme, window


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        theme.set_toolbar_labels(False, persist=False)
        theme.apply_theme(self.app, theme.DEFAULT_THEME, persist=False)

    def test_three_theme_icon_switcher(self):
        theme.apply_theme(self.app, "aurora_light", persist=False)
        win = window.Window()
        try:
            self.assertEqual(tuple(win.theme_switcher.buttons.keys()), theme.THEME_ORDER)
            for key in ("aurora_light", "darkroom", "titanium", "aurora_light"):
                btn = win.theme_switcher.buttons[key][0]
                btn.click()
                self.assertEqual(theme.current_theme_name(), key)
                self.assertTrue(btn.isChecked())
                self.assertFalse(btn.icon().isNull())
            qss = self.app.styleSheet()
            self.assertIn("#004990", qss)
            self.assertIn("#f18d00", qss)
        finally:
            win.deleteLater()


if __name__ == "__main__":
    unittest.main()
