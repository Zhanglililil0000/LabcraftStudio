"""Markdown editing with one buffer per local path and optimistic writes."""
from .ui_language import ui_message, ui_text
import codecs
import os
from pathlib import Path
import tempfile
from PySide6.QtCore import Qt,QObject,QTimer,QUrl,Signal
from PySide6.QtGui import QTextDocument,QImage
from PySide6.QtWidgets import (QWidget,QPlainTextEdit,QTextBrowser,QPlainTextDocumentLayout,
    QVBoxLayout,QHBoxLayout,QSplitter,QComboBox,QLabel,QPushButton,QFileDialog,QMessageBox)
from .assets import resolve,IMAGES
from .image_panel import raster,static_svg


class LocalDocument(QTextDocument):
    def __init__(self,root,path,parent=None):
        super().__init__(parent)
        self.root=root
        self.path=path
        self.missing=set()
        self.setBaseUrl(QUrl.fromLocalFile(str(path)))

    def loadResource(self,resource,url):
        if resource!=QTextDocument.ImageResource: return None
        url=self.baseUrl().resolved(url)
        if not url.isLocalFile() or url.host():
            self.missing.add(url.toString())
            return None
        try:
            rel=Path(url.toLocalFile()).relative_to(self.root)
            path=resolve(self.root,rel)
            if path.suffix.lower() not in IMAGES: raise ValueError('不支持的内嵌图片')
            if path.suffix.lower()=='.svg':
                from PySide6.QtGui import QPainter
                renderer=static_svg(path)
                size=renderer.defaultSize()
                if size.isEmpty() or size.width()*size.height()>8_000_000: return None
                image=QImage(size,QImage.Format_ARGB32)
                image.fill(Qt.transparent)
                painter=QPainter(image)
                renderer.render(painter)
                painter.end()
                return image
            return raster(path)
        except Exception:
            self.missing.add(url.toString())
            return None


class Session(QObject):
    status=Signal(str)
    def __init__(self,board,path):
        super().__init__(board)
        self.board,self.path=board,path
        self.doc=QTextDocument(self)
        self.doc.setDocumentLayout(QPlainTextDocumentLayout(self.doc))
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.flush)
        self.dirty=False
        self.error=''
        self.load()
        self.doc.contentsChanged.connect(self.changed)

    def load(self):
        if self.path.stat().st_size>16_000_000: raise ValueError('文档超过 16 MB，请使用外部编辑器')
        raw=self.path.read_bytes()
        text=raw.decode('utf-8-sig')
        self.bom=codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b''
        self.newline='\r\n' if '\r\n' in text else ('\r' if '\r' in text else '\n')
        self.raw=raw
        if self.doc.toPlainText()!=text.replace('\r\n','\n').replace('\r','\n'):
            self.doc.setPlainText(text)
        self.clean()

    def clean(self):
        self.timer.stop()
        self.dirty=False
        self.error=''
        self.doc.setModified(False)
        self.status.emit('已保存')

    def changed(self):
        self.dirty=True
        if not self.error:
            self.status.emit('未保存')
            self.timer.start(800)

    def content(self):
        return self.bom+self.doc.toPlainText().replace('\n',self.newline).encode('utf8')

    def flush(self):
        self.timer.stop()
        if not self.dirty: return True
        tmp=None
        try:
            root=self.board.host.cat.root
            rel=self.path.relative_to(root)
            path=resolve(root,rel)
            data=self.content()
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as out:
                tmp=Path(out.name)
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            if resolve(root,rel).read_bytes()!=self.raw:
                raise ValueError('原文件已在外部修改')
            os.replace(tmp,path)
            self.raw=data
            # Our own atomic replacement triggers the directory watcher. Preserve focus and selection.
            stat=path.stat()
            self.board.host.cat.stamps[rel.as_posix()]=(stat.st_mtime_ns,stat.st_size)
            self.clean()
            return True
        except (ValueError,OSError) as exc:
            self.error=str(exc)
            self.status.emit('未保存 · 处理冲突')
            self.board.host.statusBar().showMessage(ui_message(f'{self.path.name} 保存失败，请点击文档的“处理”按钮。{exc}'))
            return False
        finally:
            if tmp is not None: tmp.unlink(missing_ok=True)

    def save_copy(self,target):
        out=target.open('xb')
        try:
            with out: out.write(self.content())
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        self.clean()
        if self.path.exists(): self.load()

    def resolve_conflict(self):
        if self.flush(): return
        dlg=QMessageBox(self.board)
        try:
            dlg.setWindowTitle(ui_text('文档未保存'))
            dlg.setText(ui_message(self.error))
            try:
                import difflib
                raw=self.path.read_bytes().decode('utf-8-sig')
                dlg.setDetailedText(ui_message('\n'.join(difflib.unified_diff(raw.splitlines(),
                    self.doc.toPlainText().splitlines(),'磁盘','编辑器',lineterm=''))))
            except (OSError,ValueError): pass
            copy=dlg.addButton(ui_text('另存副本'),QMessageBox.ActionRole)
            reload=dlg.addButton(ui_text('放弃草稿并重载'),QMessageBox.DestructiveRole)
            dlg.setDefaultButton(dlg.addButton(QMessageBox.Cancel))
            dlg.exec()
            if dlg.clickedButton()==reload: self.load()
            elif dlg.clickedButton()==copy:
                name=QFileDialog.getSaveFileName(self.board,ui_text('另存副本'),'','Markdown (*.md)')[0]
                if name: self.save_copy(Path(name))
        except (OSError,ValueError) as exc:
            self.board.host.warn(exc)
        finally:
            dlg.deleteLater()


def disconnect_panel(connections):
    while connections:
        QObject.disconnect(connections.pop())


class MarkdownPanel(QWidget):
    def __init__(self,board,path,view,preview=False):
        super().__init__()
        self.board=board
        if path not in board.documents:
            board.documents[path]=Session(board,path)
        self.session=board.documents[path]
        body=QVBoxLayout(self)
        body.setContentsMargins(1,1,1,1)
        row=QHBoxLayout()
        self.mode=QComboBox()
        self.mode.addItems(['阅读','编辑','分栏'])
        row.addWidget(self.mode)
        info=QLabel('未保存' if self.session.dirty else '已保存')
        row.addWidget(info,1)
        save=QPushButton('处理' if self.session.error else '保存')
        save.clicked.connect(self.session.resolve_conflict)
        self.save_button=save
        row.addWidget(save)
        if not preview: body.addLayout(row)
        else:
            holder=QWidget(self)
            holder.setLayout(row)
            holder.hide()
        split=QSplitter()
        body.addWidget(split)
        self.editor=QPlainTextEdit()
        self.editor.setAcceptDrops(False)
        self.editor.setDocument(self.session.doc)
        self.reader=QTextBrowser()
        self.reader.setOpenLinks(False)
        self.reader.setOpenExternalLinks(False)
        self.reader.setAcceptDrops(False)
        self.reader.setDocument(LocalDocument(board.host.cat.root,path,self.reader))
        split.addWidget(self.editor)
        split.addWidget(self.reader)
        self.mode.currentIndexChanged.connect(self.switch)
        connections=self.connections=[
            self.session.status.connect(info.setText),
            self.session.status.connect(self.status_changed),
            self.session.doc.contentsChanged.connect(self.update_preview)]
        # Keep the cleanup independent of the lifetime of the QWidget wrapper.
        self.destroyed.connect(lambda:disconnect_panel(connections))
        self.mode.setCurrentIndex(['preview','edit','split'].index(view.get('mode','preview')))
        self.switch()
        cur=self.editor.textCursor()
        cur.setPosition(max(0,min(view.get('cursor',0),self.session.doc.characterCount()-1)))
        self.editor.setTextCursor(cur)
        QTimer.singleShot(0,self,lambda:self.reader.verticalScrollBar().setValue(view.get('scroll',0)))

    def detach(self):
        disconnect_panel(self.connections)

    def status_changed(self,_):
        try: self.save_button.setText(ui_message('处理' if self.session.error else '保存'))
        except RuntimeError: self.detach()

    def switch(self):
        self.editor.setVisible(self.mode.currentIndex()!=0)
        self.reader.setVisible(self.mode.currentIndex()!=1)
        self.update_preview()

    def update_preview(self):
        try:
            if self.mode.currentIndex()==1: return
            bar=self.reader.verticalScrollBar()
            old=bar.value()
            self.reader.document().missing.clear()
            self.reader.document().setMarkdown(self.session.doc.toPlainText(),QTextDocument.MarkdownDialectGitHub |
                                                QTextDocument.MarkdownNoHTML)
            self.reader.document().size()
            if self.reader.document().missing:
                self.board.host.statusBar().showMessage(ui_text('笔记中有图片无法加载，请检查相对路径'),6000)
            bar.setValue(old)
        except RuntimeError:
            self.detach()

    def view_state(self):
        return dict(mode=['preview','edit','split'][self.mode.currentIndex()],
                    cursor=self.editor.textCursor().position(),scroll=self.reader.verticalScrollBar().value())
