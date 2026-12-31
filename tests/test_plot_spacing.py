"""Plot spacing preview, persistence, rollback and figure export."""
from unittest.mock import patch
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QSpinBox
from PySide6.QtTest import QTest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from tests.test_plot_panels import exercise
from labcraft import plotting as pl


def check(w,root):
    w.add_layers(['x.csv'])
    w.sideBox.setCurrentIndex(1)
    w.cfg.update(xr='1,3',yr='1,5',y2r='0,10')
    w.draw()
    QTest.qWait(50)
    before=w.view_ranges()
    settings=dict(x_ticks=9,y_ticks=8,x_title=12,y_title=11,left=12,right=7,top=8,bottom=10)
    def configure(dialog):
        for k,v in settings.items():
            dialog.findChild(QSpinBox,k).setValue(v)
            QTest.qWait(15)
        return QDialog.Accepted
    with patch.object(QDialog,'exec',configure):
        w.edit_plot_spacing()
    assert w.cfg['spacing']==settings and w.view_ranges()==before
    plot=w.plots[0]
    scale=w.active_plot.logicalDpiX()/72
    assert plot.getAxis('bottom').style['tickTextOffset'][1]==round(scale*9)
    for edge in ('left','right'):
        assert plot.getAxis(edge).style['tickTextOffset'][0]==round(scale*8)
    assert w.active_plot.layout().contentsMargins().left()==round(scale*12)
    def reset(dialog):
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.RestoreDefaults).click()
        assert 'spacing' not in w.cfg
        return QDialog.Rejected
    with patch.object(QDialog,'exec',reset):
        w.edit_plot_spacing()
    assert w.cfg['spacing']==settings
    w.undo()
    assert 'spacing' not in w.cfg
    with patch.object(QDialog,'exec',configure):
        w.edit_plot_spacing()
    with patch.object(w,'recipe_destination',return_value=('spacing',w.cat.recipes)):
        path=w.save()
    w.load(path=path)
    assert w.cfg['spacing']==settings
    fig=pl.export(None,w.data(),w.cfg)
    FigureCanvasAgg(fig).draw()
    for ax in fig.axes:
        assert ax.yaxis.labelpad==11 and ax.xaxis.labelpad==12
        assert ax.yaxis.get_major_ticks()[0].get_pad()==8
    for mode in ('叠加','左右并排','上下并排'):
        pl.export(root.parent/(mode+'.svg'),w.data(),dict(w.cfg,mode=mode))
    print('PASS spacing')


if __name__=='__main__':
    exercise(check)
