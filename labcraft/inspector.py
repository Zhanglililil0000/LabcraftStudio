"""Scrollable pages for the two tab groups in the right sidebar."""
from PySide6.QtWidgets import QScrollArea, QWidget


class InspectorPage(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setWidget(QWidget())

    def minimumSizeHint(self):
        # QTabWidget takes the maximum minimum size across all pages, even
        # hidden ones. Keep the controls' width but let tall forms scroll.
        size = super().minimumSizeHint()
        size.setWidth(max(size.width(), self.widget().minimumSizeHint().width()))
        return size
