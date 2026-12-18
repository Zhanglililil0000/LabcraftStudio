import tempfile
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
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

def check(w,root):
    board=w.board
    a=board.active
    first=w.graph
    board.divide('horizontal')
    b=board.active
    w.add_layers(['x.csv'])
    w.cfg['title']='second'
    w.layers[0]['color']='#ff0000'
    w.guides.add('x')
    assert first is not w.graph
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
