"""Project tree keyboard commands and drag-and-drop payloads."""
from pathlib import Path

from PySide6.QtCore import QMimeData, QUrl, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QTreeWidget

from .browser import BIN


class FileTree(QTreeWidget):
    requested=Signal(list,object)
    renameRequested=Signal()
    deleteRequested=Signal()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_F2: self.renameRequested.emit()
        elif event.key()==Qt.Key_Delete: self.deleteRequested.emit()
        else: super().keyPressEvent(event)


    def dragEnterEvent(self,event):
        if event.source() is self and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()  # external imports are handled by Window

    def destination(self,event):
        item=self.itemAt(event.position().toPoint())
        if item and not item.data(0,BIN) and item.data(0,Qt.UserRole) is None and not item.data(0,Qt.UserRole+1):
            return Path(item.toolTip(0))

    def dragMoveEvent(self,event):
        if event.source() is self and self.destination(event):
            super().dragMoveEvent(event)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self,event):
        folder=self.destination(event)
        if event.source() is not self or not folder:
            event.ignore()
            return
        paths=[Path(url.toLocalFile()) for url in event.mimeData().urls()]
        event.acceptProposedAction()
        self.requested.emit(paths,folder)

    def mimeData(self,items):
        mime=QMimeData()
        mime.setUrls([QUrl.fromLocalFile(i.toolTip(0)) for i in items if i.data(0,Qt.UserRole) or i.data(0,Qt.UserRole+1)])
        return mime

    def startDrag(self,actions):
        mime=self.mimeData(self.selectedItems())
        if mime.hasUrls():
            drag=QDrag(self)
            drag.setMimeData(mime)
            drag.exec(Qt.CopyAction)
