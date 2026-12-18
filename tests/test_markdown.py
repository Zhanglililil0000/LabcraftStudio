import codecs
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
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
    doc.load()
    assert not doc.dirty

if __name__=='__main__':
    exercise(check)
    print('PASS markdown')
