import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch
from labcraft.workspace_recipe import decode
from tests.test_plot_panels import exercise
from PySide6.QtWidgets import QMessageBox

def check(w,root):
    board=w.board
    (root/'笔记.md').write_text('notes')
    w.rescan(force=True)
    with patch.object(w,'recipe_destination',return_value=('old',w.cat.recipes)):
        old=w.save()
    raw=old.read_bytes()
    w.load(path=old)
    board.divide('horizontal')
    board.open_asset('笔记.md')
    board.divide('vertical')
    w.add_layers(['x.csv'])
    w.cfg['title']='标题'
    with patch.object(w,'recipe_destination',return_value=('mix',w.cat.recipes)):
        saved=w.save()
    assert saved!=old and old.read_bytes()==raw
    data=json.loads(saved.read_bytes())
    before=deepcopy(data)
    decoded=decode(w,data)
    decoded['layout']['weights'][0]=0
    assert data==before
    key=data['active_panel']
    for spec in (None,[],{},dict(type='plot'),dict(type='plot',plot=[]),
                 dict(type='image'),dict(type='markdown',path=1)):
        invalid=dict(data,panels={**data['panels'],key:spec})
        with TestCase().assertRaises(ValueError):
            decode(w,invalid)
    invalid=deepcopy(data)
    for width in (0,-1):
        invalid['panels'][key]['plot']['layers'][0]['width']=width
        with TestCase().assertRaisesRegex(ValueError,'线宽'):
            decode(w,invalid)
    assert 'links' not in data and 'notes' not in str(data)
    assert not w.plot_changed()
    w.load(path=old)
    assert not board.extended
    w.load(path=saved)
    assert len(board.plots())==2 and w.cfg['title']=='标题'
    assert not w.plot_changed()
    data['workspace_version']=100
    bad=root/'bad.json'
    bad.write_text(json.dumps(data))
    with patch.object(w,'warn') as warn:
        w.load(path=bad)
        assert warn.called and w.current_recipe==saved
    data['workspace_version']=1
    data['layout']['weights']=[0,1]
    bad.write_text(json.dumps(data))
    with patch.object(w,'warn') as warn:
        w.load(path=bad)
        assert warn.called and w.current_recipe==saved
    (root/'笔记.md').unlink()
    w.load(path=saved)
    assert len(board.frames)==3
    assert w.save()==saved
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes): w.blank_plot()
    (root/'only.md').write_bytes(b'only')
    w.rescan(force=True)
    board.open_asset('only.md')
    with patch.object(w,'recipe_destination',return_value=('笔记',w.cat.recipes)):
        doc=w.save()
    w.load(path=doc)
    assert not board.plots() and not w.plot_changed()
    import os
    stamp=doc.stat()
    doc.write_bytes(doc.read_bytes()+b' ')
    os.utime(doc,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
    with patch.object(w,'recipe_destination',return_value=('新版',w.cat.recipes)):
        assert w.save()!=doc
    assert doc.read_bytes().endswith(b' ')

if __name__=='__main__':
    exercise(check)
    print('PASS workspace recipe')
