"""Compare exported artwork with the live panel in a temporary project."""
from unittest.mock import patch
from xml.etree import ElementTree

import numpy as np
from PySide6.QtGui import QImage,QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from labcraft import plotting as pl,workspace_export as we
from tests.test_plot_panels import exercise


def red_bounds(path):
    if path.suffix=='.png':
        image=QImage(str(path))
    else:
        ElementTree.parse(path)
        svg=QSvgRenderer(str(path))
        assert svg.isValid()
        image=QImage(1000,700,QImage.Format_RGB32)
        image.fill(0xffffffff)
        painter=QPainter(image)
        try: svg.render(painter)
        finally: painter.end()
    assert not image.isNull()
    image=image.convertToFormat(QImage.Format_RGBA8888)
    pixels=np.frombuffer(image.constBits(),np.uint8).reshape(image.height(),image.width(),4)
    y,x=np.where((pixels[:,:,0]>210)&(pixels[:,:,1]<60)&(pixels[:,:,2]<60))
    assert len(x)>50,path
    w,h=image.width(),image.height()
    return np.array([x.min(),x.max(),y.min(),y.max()])/[w,w,h,h]


def check(w,root):
    panel=w.active_plot
    w.layers[0].update(color='#ff0000',width=3)
    w.cfg.update(xr='1,2.5',yr='1,5',legend_show=False,title='光谱 Test',
                 fonts=dict(title=16,ticks=11,axis=12))
    w.draw()
    QTest.qWait(100)
    fig=pl.export(None,panel.plot_data(),w.cfg,panel=panel)
    dpi=panel.logicalDpiX()
    np.testing.assert_allclose(fig.get_size_inches()*dpi,[panel.width(),panel.height()])
    line=fig.axes[0].lines[0]
    assert line.get_linewidth()==3*72/dpi
    assert fig.axes[0].xaxis.label.get_fontsize()==12
    np.testing.assert_equal(line.get_xdata(),[1.,2.,np.nan])
    np.testing.assert_equal(panel.curve_items[0].xData,line.get_xdata())
    np.testing.assert_equal(panel.plot_data()[0][1],[1.,2.,3.])
    for scope in ('single','workspace'):
        boxes=[]
        for ext in ('png','svg'):
            path=root.parent/(scope+'.'+ext)
            if scope=='single':
                with patch.object(QFileDialog,'getSaveFileName',return_value=(str(path.with_suffix('')),ext.upper())):
                    w.output()
            else:
                we.export(w.board,path,we.Options(current=True,dpi=144))
            bounds=red_bounds(path)
            assert .55<bounds[1]<.8,(path,bounds)
            boxes.append(bounds)
        np.testing.assert_allclose(*boxes,atol=.015)
    w.add_layers(['x.csv'])
    w.sideBox.setCurrentIndex(1)
    w.cfg.update(xr='',yr='2,3',y2r='3,4')
    panel.apply_ranges()
    np.testing.assert_equal(panel.curve_items[0].yData,[2.,np.nan,3.])
    np.testing.assert_equal(panel.curve_items[1].yData,[np.nan,4.,3.])
    w.fit()
    for curve in panel.curve_items.values():
        np.testing.assert_equal(curve.yData,[2.,4.,3.])
    # Export immediately, before Qt paints the newly built views.
    w.layers[1]['scale']=100
    w.draw()
    left,right=pl.export(None,panel.plot_data(),w.cfg,panel=panel).axes
    assert left.get_ylim()[0]<=2 and left.get_ylim()[1]>=4
    assert right.get_ylim()[0]<=200 and right.get_ylim()[1]>=400
    w.remove_layer()
    ax=pl.export(None,panel.plot_data(),w.cfg,panel=panel).axes[0]
    assert ax.get_xlim()[0]<=1 and ax.get_xlim()[1]>=3
    assert ax.get_ylim()[0]<=2 and ax.get_ylim()[1]>=4


def check_limits():
    x=np.arange(5.)
    y=np.array([0.,1.,8.,2.,3.])
    cfg=dict(pl.defaults,xr='1,4',yr='1,3',y2r='10,20',legend_show=False)
    data=pl.CurveData([('a',x,y,'red','-',2,'left'),('b',x,10*y,'blue','-',2,'right')],
                      {0:y[::2]},residual_x={0:x[::2]},
                      parameters={1:dict(error=np.ones(5),mapping=dict(marker='o',size=8,
                                                                       filled=True,mode='points'))})
    left,strip,right=pl.export(None,data,cfg).axes
    np.testing.assert_equal(left.lines[0].get_ydata(),[np.nan,1,np.nan,2,3])
    np.testing.assert_equal(right.lines[0].get_ydata(),[np.nan,10,np.nan,20,np.nan])
    np.testing.assert_equal(strip.lines[-1].get_xdata(),[np.nan,2,4])
    np.testing.assert_equal(right.collections[0].get_segments(),[[[1,10],[1,11]],[[3,19],[3,20]]])
    np.testing.assert_equal(y,[0,1,8,2,3])


if __name__=='__main__':
    check_limits()
    exercise(check)
    print('PASS plot export')
