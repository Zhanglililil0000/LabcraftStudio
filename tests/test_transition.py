"""Use a supplied V1 checkout to build synthetic projects in a temporary folder."""
import ast
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys

import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings

from labcraft.fit_models import fingerprint, MODEL
from labcraft.global_fit import parse_global
from labcraft.snr import measure
from labcraft.window import Window
from labcraft.migration import upgrade, inspect
from labcraft.spectra import read
from labcraft.storage import side


def run(checkout):
    spec=importlib.util.spec_from_file_location('labcraft.legacy_catalog',checkout/'labcraft/catalog.py')
    old=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    assert old.Catalog.filename=='project.labcraft'
    tree=ast.parse(Path('tests/test_global_fit.py').read_text(encoding='utf8'))
    sample=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and n.targets[0].id=='sample')
    app=QApplication.instance() or QApplication([])
    with TemporaryDirectory(dir='.') as tmp:
        root=Path(tmp).resolve()
        QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
        folder=root/'第一组'
        folder.mkdir()
        keys=['第一组/水.6.csv','第一组/水.60.csv']
        for key in keys:
            (root/key).write_bytes(b'x,y\n2948,2\n2949,1\n2950,3\n2951,15\n2952,2')
        c=old.Catalog(root,{'name':'synthetic'})
        c.update(list(c.files.values()),dict(sample='water',pol='SSP'))
        data=read(root/keys[0])[1]
        bind=dict(x=0,y=1,model=MODEL,digest=fingerprint(data,0,1))
        c.save_fit(keys[0],dict(bind,name='manual',values=[0,0,1,2951,2],errors=[None,0,0,.01,.002]))
        c.save_global('linked',parse_global(sample),[(k,bind) for k in keys])
        snr=measure(*data.T,[2950,2952],[[2948,2950]])[0]
        c.save_snr(keys[0],dict(snr,**bind))
        results=[c.fit_records(k) for k in keys]
        saved=c.snr_records(keys[0])
        w=Window()
        layer=w.new_layer(keys[0],0)
        layer.update(fit=results[0][1],output='拟合强度',residual=True,x=0,y=1,side='right')
        c.write_recipe('compare',dict(project=c.uid,cfg=dict(w.cfg,title='Water'),layers=[layer],links=c.identities(keys)))
        c.db.close()
        manifest,_,_=inspect(root)
        upgrade(root,expected=manifest)
        try:
            baseline=None
            for iteration in range(3):
                if iteration==1:
                    folder.rename(root/'重命名')
                    keys=[k.replace('第一组','重命名') for k in keys]
                if iteration==2:
                    (root/'.labcraft/index.sqlite').unlink()
                with patch.object(w,'warn',side_effect=AssertionError):
                    assert w.open(root)
                    w.load(path=root/'PlotPlans/compare.json')
                assert [w.cat.fit_records(k) for k in keys]==results
                assert w.cat.snr_records(keys[0])==saved
                assert w.layers[0]['id']==keys[0] and w.layers[0]['side']=='right'
                assert w.layers[0]['fit']==results[0][1]
                arrays=w.data()
                current=np.array([arrays[0][2],arrays.residuals[0]])
                if baseline is None:
                    baseline=current
                np.testing.assert_array_equal(current,baseline)
        finally:
            with patch.object(w,'confirm_plot_exit',return_value=True):
                w.close()
            app.processEvents()
    print('PASS V1 global, ordinary, SNR, recipe, residual, folder move, index removal')


if __name__=='__main__':
    run(Path(sys.argv[1]))
