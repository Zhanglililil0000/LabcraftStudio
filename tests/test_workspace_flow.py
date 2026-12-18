"""From a legacy plot through two isolated fits to relocated mixed media."""
from pathlib import Path
import ast
import shutil
import numpy as np
from unittest.mock import patch
from tests.test_plot_panels import exercise
from labcraft.fit_models import MODEL,fingerprint
from labcraft.global_fit import parse_global
from labcraft.spectra import read
from labcraft.storage import side
from labcraft.workspace import keys
from labcraft.workspace_export import Options,export
from PySide6.QtWidgets import QApplication,QMessageBox


def check(w,root):
    sample=next(n.value.value for n in ast.parse(Path('tests/test_global_fit.py').read_text(encoding='utf8')).body
                if isinstance(n,ast.Assign) and n.targets[0].id=='sample')
    media=root/'资料'
    media.mkdir()
    (media/'fig.svg').write_text('<svg width="100" height="80" xmlns="http://www.w3.org/2000/svg"><circle cx="40" cy="30" r="18" fill="blue"/></svg>')
    (media/'实验.md').write_text('# 实验记录',encoding='utf8')
    second=root/'y.csv'
    w.cat.duplicate('x.csv',second,independent=True)
    w.rescan(force=True)
    path=root/'x.csv'
    data=read(path)[1]
    bind=dict(x=0,y=1,model=MODEL,digest=fingerprint(data,0,1))
    w.cat.save_fit(path.name,dict(bind,name='manual',values=[0,0,1,2,2],errors=[None,0,0,.01,.002]))
    w.cat.save_global('linked',parse_global(sample),[(k,bind) for k in ('x.csv','y.csv')])
    records=w.cat.fit_records('x.csv')
    raw=path.read_bytes()
    meta=side(path).read_bytes()
    w.layers[0].update(fit=records[0],output='拟合强度',residual=True)
    w.render_layers()
    with patch.object(w,'recipe_destination',return_value=('旧方案',w.cat.recipes)):
        old=w.save()
    previous=old.read_bytes()
    w.load(path=old)
    b=w.board
    b.regrid(2,2)
    a,c,d,e=keys(b.root)
    b.activate(c)
    w.add_layers(['x.csv'])
    w.layers[0].update(fit=records[1],output='拟合强度',residual=True)
    w.render_layers()
    b.activate(d)
    b.open_asset('资料/fig.svg')
    b.activate(e)
    b.open_asset('资料/实验.md')
    b.root['children'][1].pop('sync_group')
    b.root['children'][1]['weights']=[1,2]
    b.apply_sizes()
    baseline={p.key:np.array([p.data()[0][2],p.data().residuals[0]]) for p in b.plots()}
    with patch.object(w,'recipe_destination',return_value=('组合图',w.cat.recipes)):
        saved=w.save()
    assert old.read_bytes()==previous and side(path).read_bytes()==meta
    w.rescan(w.cat.manage([media],name='实验资料'))
    assert not w.plot_changed()
    for record in records: w.cat.change_fit(record)
    assert not w.cat.fit_records(path.name)
    moved=root.parent/'副本'
    shutil.copytree(root,moved)
    (moved/'.labcraft/index.sqlite').unlink()
    assert w.open(moved)
    w.load(path=moved/'PlotPlans'/saved.name)
    QApplication.processEvents()
    assert b.root['children'][1]['weights']==[1,2]
    assert not w.cat.fit_records(path.name)
    for p in b.plots():
        np.testing.assert_array_equal(baseline[p.key],[p.data()[0][2],p.data().residuals[0]])
    assert b.frames[e].content.session.path==moved/'实验资料/实验.md'
    assert path.read_bytes()==raw and old.read_bytes()==previous
    for fmt in ('pdf','svg','png','jpg'):
        export(b,root.parent/f'组合.{fmt}',Options())
    assert not list((moved/'实验资料').glob('*.labmeta.json'))
    assert not w.plot_changed()


if __name__=='__main__':
    exercise(check)
    print('PASS workspace flow')
