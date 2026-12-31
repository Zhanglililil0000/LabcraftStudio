"""Switch the actual Qt menu twice, keeping project and user data intact."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QLineEdit

from labcraft import ui_language as ui
from labcraft.fit_models import DESCRIPTIONS
from tests.test_plot_panels import exercise

class LanguageTests(unittest.TestCase):
    def test_unique_translation_keys(self):
        path = Path(ui.__file__).with_name("locales") / "en.json"
        pairs = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=list)
        seen = set()
        for key, _ in pairs:
            self.assertNotIn(key, seen)
            seen.add(key)

    def test_live_menu(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefs = QSettings(str(root / "prefs.ini"), QSettings.IniFormat)
            with patch.object(ui, "settings", return_value=prefs):
                ui.configure_language(app)
                errors = []
                with patch.object(sys, "excepthook", lambda *args: errors.append(args)):
                    self.exercise_window(app, root)
                self.assertEqual(errors, [])

    def switch(self, app, window, code):
        menu = window.menuBar().actions()[-1].menu()
        choice = next(a for a in menu.actions() if a.data() == code)
        choice.trigger()
        app.processEvents()
        self.assertEqual(app.ui_language, code)
        self.assertEqual(ui.settings().value("ui/language"), code)
        self.assertTrue(choice.isChecked())

    def exercise_window(self, app, root):
        def check(window, project):
            ui.add_language_menu(window, app)
            window.layoutMode.setCurrentIndex(1)
            kind = window.fields["kind"][0]
            kind.setCurrentIndex(kind.findData("其他"))
            window.axes["title"].setText("未保存 Mirror")
            snapshot = deepcopy((window.cfg, window.layers))
            graph = window.graph
            for code in ("en", "zh", "en", "zh"):
                self.switch(app, window, code)
                self.assertEqual(window.menuBar().actions()[0].text(), "File" if code == "en" else "文件")
                self.assertIs(window.graph, graph)
                self.assertEqual(window.axes["title"].text(), "未保存 Mirror")
                self.assertEqual(window.layoutMode.currentData(), "上下并排")
                self.assertEqual(window.fields["kind"][0].currentData(), "其他")
                self.assertEqual((window.cfg, window.layers), snapshot)
                if code == "en":
                    for description in DESCRIPTIONS.values():
                        self.assertNotRegex(ui.ui_text(description), "[一-鿿]")
                    self.assertEqual(ui.ui_message("峰 3"), "Peak 3")
                    self.assertEqual(ui.ui_message("非共振虚部"), "Nonresonant imaginary part")
        exercise(check)


if __name__ == "__main__":
    unittest.main()
