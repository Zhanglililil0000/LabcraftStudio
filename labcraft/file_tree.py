"""Project tree keyboard commands and drag-and-drop payloads."""
import json
from pathlib import Path

from PySide6.QtCore import QMimeData, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QTreeWidget

from .browser import BIN
from .assets import ASSET


def plot_plans_icon():
    image=QPixmap(64,64)
    image.fill(Qt.transparent)
    painter=QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor('#154d86'))
    painter.drawRoundedRect(3,7,27,25,5,5)
    painter.drawRoundedRect(3,14,58,43,6,6)
    painter.setBrush(QColor('#087ca8'))
    painter.drawRoundedRect(3,20,58,37,5,5)
    curve=QPainterPath()
    curve.moveTo(10,46)
    curve.cubicTo(23,46,21,27,29,27)
    curve.cubicTo(36,27,33,45,40,45)
    curve.cubicTo(46,45,46,34,54,34)
    painter.setPen(QPen(Qt.white,5,Qt.SolidLine,Qt.RoundCap))
    painter.drawPath(curve)
    painter.end()
    return QIcon(image)


class FileTree(QTreeWidget):
    folder_format='application/x-labcraft-tree-paths'
    requested=Signal(list,object)
    renameRequested=Signal()
    deleteRequested=Signal()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_F2: self.renameRequested.emit()
        elif event.key()==Qt.Key_Delete: self.deleteRequested.emit()
        else: super().keyPressEvent(event)


    def dragEnterEvent(self,event):
        if event.source() is self and (event.mimeData().hasUrls() or event.mimeData().hasFormat(self.folder_format)):
            event.acceptProposedAction()
        else:
            event.ignore()  # external imports are handled by Window

    def destination(self,event):
        item=self.itemAt(event.position().toPoint())
        if item and not item.data(0,ASSET) and not item.data(0,BIN) and item.data(0,Qt.UserRole) is None and not item.data(0,Qt.UserRole+1):
            return Path(item.toolTip(0))

    def dragMoveEvent(self,event):
        folder=self.destination(event)
        if event.source() is self and folder:
            mime=event.mimeData()
            if mime.hasFormat(self.folder_format) and any(folder.is_relative_to(p) for p in self.folder_paths(mime)):
                event.ignore()
                return
            super().dragMoveEvent(event)
            event.acceptProposedAction()
        else:
            event.ignore()

    def folder_paths(self,mime):
        return [Path(p) for p in json.loads(bytes(mime.data(self.folder_format)))]

    def dropEvent(self,event):
        folder=self.destination(event)
        if event.source() is not self or not folder:
            event.ignore()
            return
        mime=event.mimeData()
        if mime.hasFormat(self.folder_format):
            paths=self.folder_paths(mime)
        else:
            paths=[Path(url.toLocalFile()) for url in mime.urls()]
        event.acceptProposedAction()
        self.requested.emit(paths,folder)

    def mimeData(self,items):
        mime=QMimeData()
        if any(i.data(0,BIN) or not i.flags() & Qt.ItemIsDragEnabled for i in items):
            return mime
        if any(not i.data(0,ASSET) and not i.data(0,Qt.UserRole) and not i.data(0,Qt.UserRole+1) for i in items):
            # Folder moves stay inside this tree, never export a whole directory to other apps.
            mime.setData(self.folder_format,json.dumps([i.toolTip(0) for i in items]).encode())
            return mime
        mime.setUrls([QUrl.fromLocalFile(i.toolTip(0)) for i in items if i.data(0,ASSET) or i.data(0,Qt.UserRole) or i.data(0,Qt.UserRole+1)])
        return mime

    def startDrag(self,actions):
        mime=self.mimeData(self.selectedItems())
        if mime.hasUrls() or mime.hasFormat(self.folder_format):
            drag=QDrag(self)
            drag.setMimeData(mime)
            drag.exec(Qt.MoveAction if mime.hasFormat(self.folder_format) else Qt.CopyAction)
