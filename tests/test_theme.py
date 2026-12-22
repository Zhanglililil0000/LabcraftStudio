"""Regression tests for the Westlake Photonics theme switcher and Phosphor Duotone icons."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor

from PySide6.QtWidgets import QApplication

from labcraft import theme, window


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.settings_dir = TemporaryDirectory()
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, cls.settings_dir.name)

    @classmethod
    def tearDownClass(cls):
        cls.settings_dir.cleanup()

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
            with patch.object(win, "confirm_plot_exit", return_value=True):
                win.close()
            win.deleteLater()
            self.app.processEvents()

    def test_theme_keeps_plots_and_browser_state(self):
        theme.apply_theme(self.app, "aurora_light", persist=False)
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for i in range(4):
                (root / f"x{i}.csv").write_text("1,2\n2,4\n3,3\n", encoding="utf8")
            win = window.Window()
            win.show()
            try:
                with patch.object(win, "warn", side_effect=AssertionError):
                    self.assertTrue(win.open(root, {"name": "theme test"}))
                    win.add_layers(["x0.csv"])
                    win.cfg["legend_header"] = "Header"
                    win.cfg["title"] = "Title"
                    win.cfg["guides"] = [dict(axis="text", text="note", x=.5, y=.3, panel=0,
                                             size=12, color="#20384c", lock=True, visible=True)]
                    win.render_layers()
                    first = win.active_plot
                    win.board.divide("horizontal")
                    win.add_layers(["x1.csv"])
                    second = win.active_plot
                    self.app.processEvents()
                    before = win.board.state()
                    plot = first.plots[0]
                    curve = first.curve_items[0]
                    note = first.guides.notes[0]
                    ranges = plot.viewRange()
                    with patch.object(first, "data", side_effect=AssertionError("data recalculated")), \
                            patch.object(second, "draw", side_effect=AssertionError("scene redrawn")), \
                            patch.object(win, "preview_current", side_effect=AssertionError("preview reopened")):
                        theme.apply_theme(self.app, "darkroom", persist=False)
                        self.app.processEvents()
                        self.assertEqual(before, win.board.state())
                        self.assertIs(first.plots[0], plot)
                        self.assertIs(first.curve_items[0], curve)
                        self.assertIs(first.guides.notes[0], note)
                        self.assertEqual(note.defaultTextColor(), QColor(theme.theme_tokens()["plot_fg"]))
                        self.assertEqual(plot.getAxis("left").textPen().color(), QColor(theme.theme_tokens()["plot_fg"]))
                        self.assertEqual(plot.viewRange(), ranges)
                        theme.set_toolbar_labels(True, persist=False)
                        theme.apply_theme(self.app, "darkroom", persist=False)
                        self.assertTrue(theme.show_toolbar_labels())
                    win.mode.setValue(0)
                    win.thumb_limit = 1
                    win.tree.setCurrentItem(win.nodes[root])
                    win.preview_current()
                    gallery = win.browser.gallery
                    win.browser.click(win.browser.more)
                    item = gallery.item(1)
                    gallery.setCurrentItem(item)
                    win.browser.enlarge(item)
                    preview = win.browser.plot.listDataItems()[0]
                    theme.apply_theme(self.app, "titanium", persist=False)
                    self.app.processEvents()
                    self.assertTrue(win.browser.back.isVisible())
                    self.assertIs(win.browser.pages.currentWidget(), win.browser.details)
                    self.assertIs(win.browser.plot.listDataItems()[0], preview)
                    self.assertIs(gallery.currentItem(), item)
                    self.assertEqual(gallery.count(), 4)
                    win.browser.return_gallery()
                    self.assertIs(gallery.currentItem(), item)
            finally:
                with patch.object(win, "confirm_plot_exit", return_value=True):
                    win.close()
                win.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
