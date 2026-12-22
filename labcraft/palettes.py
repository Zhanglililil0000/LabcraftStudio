"""Ordered curve colours. Sequential ramps sample the full range at any layer count."""
from .ui_language import ui_text
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QLabel,
                               QListWidget, QListWidgetItem, QVBoxLayout)

SCHEMES = {
    '分类对比': '#006eaa #d45416 #008373 #8246ad #b02d55 #956313 #427b37 #43519c #bc488d #426470',
    '深蓝 → 浅蓝': '#092356 #124f98 #1b7bbe #58acd9 #99cee9',
    '深红 → 浅红': '#740024 #b11937 #da4142 #ef774f #f6ad87',
    '墨绿 → 青绿': '#073b38 #006555 #008f76 #43b597 #92d8b6',
    '蓝 → 红': '#244399 #3179bd #738aac #b67a72 #d64c32 #96152b',
    '紫 → 金': '#440154 #414487 #2a788e #22a884 #7ad151 #dbbd18',
    '黑 → 灰': '#101010 #adadad',
}


def colors_for(name, count, reverse=False):
    stops = SCHEMES[name].split()
    if count <= 0:
        return []
    if name == '分类对比':
        colors = [stops[i % len(stops)] for i in range(count)]
    else:
        colors = []
        for i in range(count):
            pos = i * (len(stops)-1) / max(1, count-1)
            j = min(int(pos), len(stops)-2)
            a, b = (QColor(c).getRgb()[:3] for c in stops[j:j+2])
            colors.append(QColor(*(round(x+(y-x)*(pos-j)) for x,y in zip(a,b))).name())
    return colors[::-1] if reverse else colors


def swatch(colors, width=150):
    image = QPixmap(width, 18)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    for i, color in enumerate(colors):
        left = round(i*width/len(colors))
        right = round((i+1)*width/len(colors))
        painter.fillRect(left, 0, right-left-1, 18, QColor(color))
    painter.end()
    return QIcon(image)


class PaletteDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(ui_text('曲线色系'))
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        self.info = QLabel()
        layout.addWidget(self.info)
        self.listing = QListWidget()
        self.listing.setIconSize(QSize(150, 18))
        for name in SCHEMES:
            item = QListWidgetItem(name, self.listing)
            item.setSizeHint(QSize(350, 34))
        self.listing.setMinimumHeight(252)
        self.listing.setCurrentRow(0)
        layout.addWidget(self.listing)
        self.reverse = QCheckBox(ui_text('反转色序'))
        self.visible_only = QCheckBox(ui_text('仅应用于可见图层'))
        for box in (self.reverse, self.visible_only):
            layout.addWidget(box)
            box.toggled.connect(self.refresh)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.apply_button = buttons.button(QDialogButtonBox.Ok)
        self.apply_button.setProperty('fixedCaption','应用色系')
        self.apply_button.setText(ui_text('应用色系'))
        buttons.button(QDialogButtonBox.Cancel).setText(ui_text('取消'))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def refresh(self):
        from .plotting import layer_visible
        host = self.parent()
        self.indices = [i for i,layer in enumerate(host.layers)
                        if not self.visible_only.isChecked() or
                        (layer_visible(layer) and (layer.get('source')=='parameters' or layer['id'] in host.cat.files))]
        n = len(self.indices)
        self.info.setText(ui_text('色块从左到右对应图层从上到下，共 {} 层').format(n)
                          + (ui_text('（分类色每 10 层循环）') if n>10 else ''))
        self.apply_button.setEnabled(n>0)
        for i, name in enumerate(SCHEMES):
            item = self.listing.item(i)
            reverse = self.reverse.isChecked()
            caption = ui_text(name)
            item.setText(' → '.join(reversed(caption.split(' → '))) if reverse else caption)
            item.setIcon(swatch(colors_for(name, min(n, 24), reverse)))

    def selection(self):
        colors = colors_for(tuple(SCHEMES)[self.listing.currentRow()], len(self.indices), self.reverse.isChecked())
        return zip(self.indices, colors)
