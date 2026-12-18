import codecs
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtCore import QEvent,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from tests.test_plot_panels import exercise
from labcraft.markdown_panel import MarkdownPanel

def check(w,root):
    path=root/'笔记.md'
    initial=codecs.BOM_UTF8+'# 中文\r\n第一行'.encode()
    path.write_bytes(initial)
    w.rescan(force=True)
    b=w.board
    b.regrid(1,3)
    views=[]
    for key in list(b.frames)[1:]:
        b.activate(key)
        b.open_asset(path.name)
        panel=b.frames[key].content
        assert isinstance(panel,MarkdownPanel),panel.text()
        panel.mode.setCurrentIndex(2)
        views.append(panel)
    doc=views[0].session
    views[0].editor.appendPlainText('新增')
    assert '新增' in views[1].reader.toPlainText()
    assert doc.flush() and path.read_bytes()==initial+'\r\n新增'.encode()
    views[1].editor.appendPlainText('自动')
    QTest.qWait(1000)
    assert not doc.dirty and '自动' in path.read_text(encoding='utf-8-sig')
    w.activateWindow()
    views[1].editor.setFocus()
    QApplication.processEvents()
    views[1].editor.appendPlainText('手动')
    with patch.object(w,'recipe_destination',side_effect=AssertionError):
        QTest.keyClick(views[1].editor,Qt.Key_S,Qt.ControlModifier)
    assert not doc.dirty and '手动' in path.read_text(encoding='utf-8-sig')
    views[1].editor.appendPlainText('草稿')
    with patch('os.replace',side_effect=OSError('full')):
        assert not doc.flush()
    path.write_bytes(b'external')
    assert not doc.flush() and path.read_bytes()==b'external' and doc.dirty
    assert '草稿' in doc.doc.toPlainText()
    target=root/'copy.md'
    with patch.object(doc,'content',side_effect=OSError('full')),TestCase().assertRaises(OSError):
        doc.save_copy(target)
    assert not target.exists() and doc.dirty
    with TestCase().assertRaises(FileExistsError):
        doc.save_copy(path)
    assert path.read_bytes()==b'external' and doc.dirty
    with patch('labcraft.markdown_panel.QMessageBox') as box:
        box.return_value.clickedButton.return_value=None
        doc.resolve_conflict()
        box.return_value.deleteLater.assert_called_once()
    doc.load()
    assert not doc.dirty

    # A replacement can share the document before Qt deletes the old widgets.
    key=list(b.frames)[1]
    b.replace(key,dict(type='markdown',path=path.name))
    current=b.frames[key].content
    assert current.session is doc
    doc.doc.setPlainText('updated')
    assert views[0].reader.toPlainText()=='external'
    assert views[1].reader.toPlainText()==current.reader.toPlainText()=='updated'
    doc.load()
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        b.close_panel(list(b.frames)[2])
    assert not views[1].connections
    b.preview(path.name)
    preview=w.center.widget(2)
    b.preview(path.name)
    assert not preview.connections
    extra=MarkdownPanel(b,path,{})
    extra.deleteLater()
    with patch('sys.excepthook') as hook:
        QApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        assert not extra.connections
        doc.status.emit('已保存')
        doc.doc.setPlainText('still live')
        assert current.reader.toPlainText()=='still live'
        hook.assert_not_called()
    doc.load()

if __name__=='__main__':
    exercise(check)
    print('PASS markdown')
