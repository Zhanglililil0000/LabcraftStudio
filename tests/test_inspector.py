"""Drag the themed inspector handle with tall forms in both tab groups."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from labcraft import theme
from tests.test_plot_panels import exercise


def check(window, root):
    theme.apply_theme(QApplication.instance(), theme.DEFAULT_THEME, persist=False)
    split = window.right_split
    handle = split.handle(1)

    def drag(distance):
        before = split.sizes()[0]
        point = handle.rect().center()
        QTest.mousePress(handle, Qt.LeftButton, pos=point)
        QTest.mouseMove(handle, point + QPoint(0, distance))
        QTest.mouseRelease(handle, Qt.LeftButton, pos=point)
        QTest.qWait(40)
        assert abs(split.sizes()[0] - before - distance) <= 2, (before, distance, split.sizes())

    for height in (810, 700):
        window.resize(1340, height)
        QTest.qWait(80)
        assert split.orientation() == Qt.Vertical and handle.isVisible()
        assert window.height() <= height
        drag(-60)
        drag(60)

    window.details_button.setChecked(True)
    drag(220)
    sizes = split.sizes()
    for index in (1, 2, 0):
        window.tabs.setCurrentIndex(index)
        QTest.qWait(40)
        assert split.sizes() == sizes
        page = window.tabs.currentWidget()
        bar = page.verticalScrollBar()
        assert bar.maximum() > 0
        bar.setValue(bar.maximum())
        assert page.widget().geometry().bottom() < page.viewport().height()

    drag(-220)
    window.mode.setValue(0)
    QTest.qWait(50)
    assert not handle.isVisible()
    window.mode.setValue(1)
    QTest.qWait(50)
    assert handle.isVisible()
    drag(60)


if __name__ == '__main__':
    exercise(check)
