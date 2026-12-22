"""Translate presentation strings without rebuilding the workspace or changing data."""
from functools import lru_cache
import json
from pathlib import Path
import re
import sys

from PySide6.QtCore import (QCoreApplication, QEvent, QLibraryInfo, QObject, QSettings, QSignalBlocker,
                            QTranslator, Signal)
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox,
    QGroupBox, QLabel, QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QTabBar,
    QTableWidget, QTextEdit, QToolBar, QToolButton, QTreeWidget, QWidget)

PRODUCT = "LabcraftStudio"
SOURCE = "zh"
TARGET = "en"
_language = SOURCE


def settings():
    return QSettings("CraftStudio", PRODUCT)


@lru_cache(maxsize=1)
def catalog():
    if getattr(sys, "frozen", False):
        bundled = Path(sys._MEIPASS) / "labcraft" / "locales" / (TARGET + ".json")
        if bundled.exists():
            return json.loads(bundled.read_text(encoding="utf8"))
    path = Path(__file__).with_name("locales") / (TARGET + ".json")
    return json.loads(path.read_text(encoding="utf8"))


def ui_text(source):
    if _language == SOURCE or not isinstance(source, str):
        return source
    return catalog().get(source, source)


# Template slots contain already formatted numbers, units and user values.
# Match literal delimiters in sequence, never run a regex on the project data.
_SLOT = re.compile(r"\{\d*\}")


@lru_cache(maxsize=2)
def _lookup(reverse):
    entries = {}
    patterns = []
    for original, translation in catalog().items():
        key, value = (translation, original) if reverse else (original, translation)
        entries.setdefault(key, value)
        parts = _SLOT.split(key)
        if len(parts) > 1 and all(parts[1:-1]) and sum(map(len, parts)) >= 2:
            patterns.append((parts, value, _SLOT.findall(key)))
    patterns.sort(key=lambda row: -sum(map(len, row[0])))
    return entries, patterns


def _convert(text, reverse=False, depth=0):
    if not text or not isinstance(text, str) or len(text) > 12000:
        return text
    entries, patterns = _lookup(reverse)
    if text in entries:
        return entries[text]
    if depth >= 3:
        return text
    stripped = text.strip()
    if stripped and stripped != text and stripped in entries:
        return text.replace(stripped, entries[stripped], 1)
    for parts, target, slots in patterns:
        if not text.startswith(parts[0]) or not text.endswith(parts[-1]):
            continue
        pos, end = len(parts[0]), len(text) - len(parts[-1])
        values = []
        for separator in parts[1:-1]:
            stop = text.find(separator, pos, end)
            if stop < 0:
                break
            values.append(text[pos:stop])
            pos = stop + len(separator)
        else:
            if pos > end:
                continue
            values.append(text[pos:end])
            if slots[0] != "{}":
                values = [v for _, v in sorted(zip(slots, values))]
            if len(values) == len(_SLOT.findall(target)):
                if parts[0] in ("Undo ", "Redo ", "撤销", "重做", "Export ", "导出", "撤回 ", "Undo"):
                    values = [entries.get(v, v) for v in values]
                return target.format(*values)
    if text.startswith("K") and "  " in text:
        number, rest = text.split("  ", 1)
        if number[1:].isdigit():
            return number + "  " + _convert(rest, reverse, depth+1)
    if "\n" in text:
        return "\n".join(_convert(line, reverse, depth+1) for line in text.split("\n"))
    for delimiter in ("  ·  ", " · ", ": "):
        if delimiter in text:
            return delimiter.join(_convert(part, reverse, depth+1) for part in text.split(delimiter))
    return text


def ui_message(text):
    """Localize a complete status message, including legacy exception strings."""
    return _convert(text) if _language == TARGET else text


def _display(obj, name, current, setter):
    if not current:
        return
    # Keep the original per property. Two distinct labels may share a translation.
    cache = getattr(obj, "_language_sources", None)
    if cache is None:
        cache = obj._language_sources = {}
    source, last = cache.get(name, (None, None))
    if current != last:
        source = current
        if current not in catalog() and _convert(current) == current:
            source = _convert(current, True)
    translated = ui_message(source)
    cache[name] = (source, translated)
    if current != translated:
        setter(translated)


def translated_node(item, source):
    """Mark a fixed tree caption without treating filenames or model IDs as UI."""
    item.source_label = source
    item.treeWidget().setProperty("translatedTree", True)
    item.setText(0, ui_text(source))
    return item


def _action(a):
    if not a.text() or a.property("userText"):
        return
    icon, tip, text = a.iconText(), a.toolTip(), a.text()
    _display(a, "text", text, a.setText)
    if icon != text.replace("&", "").replace("…", ""):
        _display(a, "icon", icon, a.setIconText)
    if tip and tip != text.replace("&", "").replace("…", ""):
        _display(a, "tip", tip, a.setToolTip)
    _display(a, "status", a.statusTip(), a.setStatusTip)


def _widget(w):
    if w.isWindow() or isinstance(w, QToolBar):
        _display(w, "window", w.windowTitle(), w.setWindowTitle)
    if isinstance(w, QToolButton) and w.defaultAction():
        _action(w.defaultAction())
    if isinstance(w, QMenu):
        _display(w, "menu", w.title(), w.setTitle)
        for action in w.actions():
            _action(action)
    if isinstance(w, QGroupBox):
        _display(w, "title", w.title(), w.setTitle)
    if isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit)):
        _display(w, "placeholder", w.placeholderText(), w.setPlaceholderText)
    if isinstance(w, QTabBar):
        for i in range(w.count()):
            _display(w, ("tab", i), w.tabText(i), lambda t: w.setTabText(i, t))
    if isinstance(w, QComboBox) and w.count() and w.property("firstCaption"):
        with QSignalBlocker(w):
            w.setItemText(0, ui_text(w.property("firstCaption")))
    if isinstance(w, QComboBox) and (w.property("localizedChoices") or (
            not w.isEditable() and not w.property("userItems") and w.count() < 150)):
        if w.property("localizedChoices"):
            with QSignalBlocker(w):
                for i in range(w.count()):
                    w.setItemText(i, ui_text(w.itemData(i)))
            return
        with QSignalBlocker(w):
            for i in range(w.count()):
                _display(w, ("choice", i), w.itemText(i), lambda t: w.setItemText(i, t))
    if isinstance(w, (QTreeWidget, QTableWidget)):
        if isinstance(w, QTableWidget) and w.property("translatedRows"):
            with QSignalBlocker(w):
                for row in range(w.rowCount()):
                    for col in range(w.columnCount()):
                        item = w.item(row, col)
                        if item and hasattr(item, "source_label"):
                            text = item.source_label
                            if text.startswith("K") and "  " in text:
                                key, text = text.split("  ", 1)
                                text = key + "  " + ui_message(text)
                            else:
                                text = ui_message(text)
                            item.setText(text)
        if isinstance(w, QTreeWidget) and w.property("translatedTree"):
            with QSignalBlocker(w):
                stack = [w.invisibleRootItem()]
                while stack:
                    parent = stack.pop()
                    for i in range(parent.childCount()):
                        child = parent.child(i)
                        if hasattr(child, "source_label"):
                            child.setText(0, ui_text(child.source_label))
                        if hasattr(child, "source_issue"):
                            issue = child.source_issue
                            child.setText(0, ui_message(issue.kind))
                            child.setText(2, ui_message(issue.detail))
                            child.setToolTip(2, ui_message(issue.detail))
                        stack.append(child)
        for i in range(w.columnCount()):
            if isinstance(w, QTreeWidget):
                header = w.headerItem()
                if header:
                    _display(w, ("header", i), header.text(i), lambda t: header.setText(i, t))
            else:
                item = w.horizontalHeaderItem(i)
                if item:
                    _display(w, ("header", i), item.text(), item.setText)
    if isinstance(w, QAbstractButton) and w.property("fixedCaption"):
        w.setText(ui_text(w.property("fixedCaption")))
    elif isinstance(w, (QLabel, QAbstractButton)) and not w.property("userText"):
        if not (isinstance(w, QToolButton) and w.defaultAction()):
            _display(w, "text", w.text(), w.setText)
    _display(w, "tip", w.toolTip(), w.setToolTip)
    _display(w, "accessible", w.accessibleName(), w.setAccessibleName)


class LanguageController(QObject):
    changed = Signal(str)

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.translator = QTranslator(self)
        self.has_chinese = self.translator.load(
            "qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath))
        self.busy = False

    def eventFilter(self, obj, event):
        # Covers newly opened dialogs, context menus and optional feature packages.
        if (not self.busy and _language == TARGET and event.type() == QEvent.Show
                and isinstance(obj, QWidget)):
            self.busy = True
            try:
                _widget(obj)
            finally:
                self.busy = False
        return False

    def apply(self, language):
        global _language
        self.busy = True
        try:
            _language = self.app.ui_language = language
            if self.has_chinese:
                if language == "zh":
                    self.app.installTranslator(self.translator)
                else:
                    self.app.removeTranslator(self.translator)
            # Deliver Qt's default button translations before restoring custom labels.
            QCoreApplication.sendPostedEvents(None, QEvent.LanguageChange)
            for window in self.app.topLevelWidgets():
                for a in window.findChildren(QAction):
                    _action(a)
            for w in self.app.allWidgets():
                _widget(w)
            self.changed.emit(language)
        finally:
            self.busy = False


def configure_language(app):
    language = settings().value("ui/language", SOURCE)
    app.languages = LanguageController(app)
    app.languages.apply(language if language in ("zh", "en") else SOURCE)
    app.installEventFilter(app.languages)


def add_language_menu(window, app):
    menu = window.menuBar().addMenu("语言 / Language")
    # Keep both Python wrappers alive with the window. In some PySide6 builds
    # destroying a temporary wrapper returned by menuBar().actions() destroys
    # the QMenu, so menuBar().actions()[-1].menu() would become invalid.
    window._language_menu = menu
    window._language_action = menu.menuAction()
    group = QActionGroup(menu)

    def checked(code):
        for choice in group.actions():
            choice.setChecked(choice.data() == code)

    def choose(action):
        code = action.data()
        if code == app.ui_language:
            return
        prefs = settings()
        prefs.setValue("ui/language", code)
        prefs.sync()
        if prefs.status() != QSettings.NoError:
            checked(app.ui_language)
            QMessageBox.warning(window, PRODUCT, "无法保存语言设置。\nCould not save language.")
            return
        app.languages.apply(code)

    for code, label in (("zh", "简体中文"), ("en", "English")):
        choice = menu.addAction(label)
        choice.setData(code)
        choice.setCheckable(True)
        group.addAction(choice)
    checked(app.ui_language)
    app.languages.changed.connect(checked)
    if hasattr(window, "retranslate_ui"):
        app.languages.changed.connect(window.retranslate_ui)
    group.triggered.connect(choose)

