"""Fit display grids, preference persistence, raw residuals and graphical exports."""
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication,QComboBox,QSpinBox,QDialogButtonBox,QFileDialog
from PySide6.QtCore import QTimer
from tests.test_plot_panels import exercise
from labcraft import fit_models as fm,plotting as pl
from labcraft.spectra import read
from labcraft.history import History
from labcraft.workspace_export import Options,export


def check(w,root):
    x=np.array([7.,4.,2.,1.])
    np.testing.assert_array_equal(fm.plot_grid(x,0,7),np.arange(7,0,-1))
    assert fm.plot_grid(x,1,0) is x
    for factor in (2,5,10):
        grid=fm.plot_grid(x,factor,0)
        assert len(grid)==len(x)*factor and grid[0]==7 and grid[-1]==1 and np.all(np.diff(grid)<0)
    key='x.csv'
    raw=read(root/key)[1]
    record=dict(model=fm.MODEL,values=[0,0,1,1.5,.1],x=0,y=1,digest=fm.fingerprint(raw,0,1))
    layer=w.new_layer(key,1)
    layer.update(fit=record,name='fit',output='拟合强度',residual=True)
    w.layers.append(layer)
    w.render_layers(1)
    first=w.active_plot
    w.board.divide('horizontal',dict(type='plot'))
    w.layers.append(layer.copy())
    w.render_layers(0)
    second=w.active_plot
    before=w.board.state()
    assert w.fit_sampling==(5,2000)
    assert len(first.curve_items[0].xData)==3
    assert len(first.curve_items[1].xData)==15
    expected=raw[:,1]-abs(fm.response(raw[:,0],record['values']))**2
    def choose(mode,accept=True):
        def configure():
            dialog=QApplication.activeModalWidget()
            combo=dialog.findChild(QComboBox,'fitSampling')
            count=dialog.findChild(QSpinBox,'fitPoints')
            if mode=='reset':
                dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.RestoreDefaults).click()
            else:
                combo.setCurrentIndex(combo.findData(mode))
                if count.isEnabled(): count.setValue(41)
            dialog.accept() if accept else dialog.reject()
        QTimer.singleShot(0,configure)
        w.preferences()
    choose(1,False)
    assert w.fit_sampling==(5,2000)
    for mode,n in [(1,3),(2,6),(10,30),(0,41)]:
        choose(mode)
        for p,index in [(first,1),(second,0)]:
            curve=p.curve_items[index]
            assert len(curve.xData)==n,(mode,index,w.fit_sampling,len(curve.xData))
            np.testing.assert_allclose(curve.yData,1/((curve.xData-1.5)**2+.01))
            np.testing.assert_array_equal(p.residual_items[index].xData,raw[:,0])
            np.testing.assert_allclose(p.residual_items[index].yData,expected)
    assert w.board.state()==before
    settings=History()
    settings.start_history()
    assert settings.fit_sampling==(0,41)
    assert np.isclose(second.curve_items[0].yData.max(),100)
    with patch.object(pl,'render',wraps=pl.render) as render:
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(root.parent/'single.png'),'PNG')):
            w.output()
        export(w.board,root.parent/'board.svg',Options())
        assert len(render.call_args_list)==3
        for call in render.call_args_list:
            curves=call.args[1]
            i=next(iter(curves.residuals))
            assert len(curves[i][1])==41
            np.testing.assert_array_equal(curves.residual_x[i],raw[:,0])
    choose('reset')
    assert w.fit_sampling==(5,2000) and len(first.curve_items[1].xData)==15


if __name__=='__main__': exercise(check)
