import tempfile
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QMimeData,QSettings,Qt,QPoint,QPointF
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QFileDialog
from labcraft.panels import PANEL_MIME
from labcraft.window import Window

def exercise(fn):
    app=QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as d:
        base=Path(d).resolve()
        QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,str(base))
        root=base/'光谱'
        root.mkdir()
        (root/'x.csv').write_bytes(b'1,2\n2,4\n3,3')
        w=Window()
        try:
            with patch.object(w,'warn',side_effect=AssertionError):
                assert w.open(root,{'name':'test'})
                w.show()
                w.add_layers(['x.csv'])
                app.processEvents()
                fn(w,root)
        finally:
            with patch.object(w,'confirm_plot_exit',return_value=True): w.close()
            app.processEvents()

def check_drop(w,root):
    board=w.board
    key=board.active
    mime=QMimeData()
    with patch.object(board,'exchange') as exchange:
        for payload in (b'unknown',b'\xff'):
            mime.setData(PANEL_MIME,payload)
            event=QDropEvent(QPointF(),Qt.MoveAction,mime,Qt.LeftButton,Qt.NoModifier)
            board.frames[key].dropEvent(event)
            assert not event.isAccepted()
        exchange.assert_not_called()
    path=root/'PlotPlans'/'..'/'note.md'
    (root/'note.md').write_bytes(b'notes')
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
            patch.object(board,'replace') as replace:
        board.pick(key)
        replace.assert_called_once_with(key,dict(type='markdown',path='note.md',view={}))
    with patch.object(w,'warn') as warn,patch.object(board,'open_asset') as opened:
        board.drop(key,[root.parent/'outside.md',path])
        warn.assert_called_once()
        opened.assert_called_once_with('note.md')
    with patch('labcraft.panels.QMessageBox') as box:
        box.return_value.clickedButton.return_value=None
        board.open_asset('note.md')
        box.return_value.deleteLater.assert_called_once()

def check_menu(board,key):
    QApplication.processEvents()
    button=board.frames[key].more_button
    with patch.object(board,'menu') as menu:
        QTest.mouseClick(button,Qt.LeftButton)
        menu.assert_called_once_with(button.mapToGlobal(button.rect().bottomLeft())+QPoint(0,1))
    assert board.active==key


def check(w,root):
    check_drop(w,root)
    board=w.board
    a=board.active
    check_menu(board,a)
    first=w.graph
    board.divide('horizontal')
    b=board.active
    w.add_layers(['x.csv'])
    w.cfg['title']='second'
    w.layers[0]['color']='#ff0000'
    w.guides.add('x')
    assert first is not w.graph
    check_menu(board,a)
    check_menu(board,b)
    board.activate(a)
    assert w.graph is first and w.cfg['title']=='' and not w.cfg.get('guides')
    assert w.layers[0]['color']!='#ff0000'
    board.exchange(a,b)
    board.maximize(a)
    board.maximize(None)
    w.undo()
    board.activate(b)
    assert w.cfg['title']=='second' and w.cfg['guides']
    w.rescan(w.cat.manage([root/'x.csv'],name='renamed'))
    assert all(p.layers[0]['id']=='renamed.csv' for p in board.plots())
    w.undo()
    assert all(p.layers[0]['id']=='x.csv' for p in board.plots())

if __name__=='__main__':
    exercise(check)
    print('PASS panels')
