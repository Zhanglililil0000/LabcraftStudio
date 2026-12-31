"""Dropdown wheel protection and draggable guide coordinates in a temporary project."""
from unittest.mock import Mock,patch
from PySide6.QtCore import QPoint,QPointF,Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QComboBox
from labcraft import plotting as pl
from tests.test_plot_panels import exercise


def wheel(box):
    pt=box.rect().center()
    event=QWheelEvent(QPointF(pt),QPointF(box.mapToGlobal(pt)),QPoint(),QPoint(0,-120),
                      Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
    QApplication.sendEvent(box,event)
    assert not event.isAccepted()


def check(w,root):
    assert [pl.guide_text(v) for v in (2,12.376,-.01234,2921.123,-.001,1e8)]==[
        '2.00','12.38','-0.01','2921.12','0.00','100000000.00']
    w.tree.setCurrentItem(w.items['x.csv'])
    pol=w.fields['pol'][0]
    w.polarization_options('SFG')
    assert isinstance(pol,QComboBox) and pol.count()>1
    for box in (pol,w.layoutMode,w.guides.style):
        box.setCurrentIndex(0)
        box.setFocus()
        wheel(box)
        assert box.currentIndex()==0
    QTest.keyClick(w.layoutMode,Qt.Key_Down)
    assert w.layoutMode.currentIndex()==1
    w.layoutMode.setCurrentIndex(0)
    QTest.qWait(100)
    g=w.guides
    g.add('x')
    g.add('y')
    g.position.setValue(32)
    assert g.items[1]['label_position']==.32
    QTest.qWait(100)
    x,y=[line.label for _,_,line in g.lines]
    assert x.angle==90 and y.angle==0 and x.orthoPos==.85 and y.orthoPos==.32
    assert x.toPlainText()==pl.guide_text(g.items[0]['value'])
    assert x.anchor.x()==x.anchor.y()==.5
    point=w.graph.mapFromScene(x.sceneBoundingRect().center())
    view=w.graph.viewport()
    old=g.items[0]['value']
    QTest.mouseMove(view,point)
    QTest.qWait(50)
    QTest.mousePress(view,Qt.LeftButton,Qt.NoModifier,point)
    for dy in (10,30,60):
        QTest.mouseMove(view,point+QPoint(0,dy),delay=30)
    QTest.mouseRelease(view,Qt.LeftButton,Qt.NoModifier,point+QPoint(0,60))
    QTest.qWait(50)
    assert g.items[0]['value']==old and g.items[0]['label_position']<.85,g.items
    assert abs(g.position.value()/100-x.orthoPos)<.001
    w.undo()
    assert pl.guide_position(g.items[0])==.85
    # Moving perpendicular to a guide can pin its automatic position
    # without changing the displayed percentage. Undo must unpin it.
    label=g.lines[0][2].label
    event=Mock()
    event.button.return_value=Qt.LeftButton
    event.buttonDownScenePos.return_value=QPointF()
    event.scenePos.return_value=QPointF(10,0)
    event.isStart.side_effect=[True,False]
    event.isFinish.side_effect=[False,True]
    label.mouseDragEvent(event)
    label.mouseDragEvent(event)
    assert g.items[0]['label_position']==.85
    w.undo()
    assert 'label_position' not in g.items[0]
    g.list.setCurrentRow(0)
    g.position.setValue(42)
    g.lock.setChecked(True)
    assert not g.position.isEnabled() and not g.lines[0][2].label.movable
    w.add_layers(['x.csv'])
    w.layoutMode.setCurrentIndex(1)
    assert [l.label.orthoPos for _,_,l in g.lines]==[.42,.32,.42,.32]
    with patch.object(w,'recipe_destination',return_value=('guides',w.cat.recipes)):
        path=w.save()
    w.load(path=path)
    assert [l.label.orthoPos for _,_,l in w.guides.lines]==[.42,.32,.42,.32]
    fig=pl.export(None,w.data(),w.cfg)
    for ax in fig.axes:
        a,b=ax.texts[-2:]
        assert a.get_rotation()==90 and a.get_position()[1]==.42
        assert b.get_rotation()==0 and b.get_position()[0]==.32
    for i,pos in enumerate((0,1)):
        w.guides.items[i].update(value=2.12345678,label_position=pos)
    w.guides.paint_lines()
    # A restored view may need multiple Qt layout and paint passes.
    for _ in range(50):
        QTest.qWait(20)
        if all(line.label.isVisible() and plot.vb.sceneBoundingRect().adjusted(-1,-1,1,1)
               .contains(line.label.sceneBoundingRect()) for plot,_,line in w.guides.lines):
            break
    for plot,i,line in w.guides.lines:
        bounds=line.label.sceneBoundingRect()
        assert line.label.isVisible()
        assert plot.vb.sceneBoundingRect().adjusted(-1,-1,1,1).contains(bounds),(i,bounds,plot.vb.sceneBoundingRect())
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=pl.export(None,w.data(),w.cfg)
    canvas=FigureCanvasAgg(fig)
    canvas.draw()
    for ax in fig.axes:
        for label in ax.texts[-2:]:
            bounds=label.get_window_extent(canvas.get_renderer())
            assert ax.bbox.contains(*bounds.min) and ax.bbox.contains(*bounds.max)
    for suffix in ('png','svg'):
        dest=root.parent/('labels.'+suffix)
        pl.export(dest,w.data(),w.cfg)
        assert dest.stat().st_size>0
    w.layoutMode.setCurrentIndex(0)
    w.guides.items.clear()
    check_layout(w,root)


def check_layout(w,root):
    from itertools import combinations
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    g=w.guides
    w.cfg.update(xr='1,3',yr='2,4')
    w.draw()
    for axis,start in (('x',1.12345),('y',2.34567)):
        for i in range(4):
            g.items.append(dict(axis=axis,value=start+i*.00001,visible=True,label=True,
                                color='#165678',style='--',lock=False,width=1))
    g.reload()
    g.paint_lines()
    QTest.qWait(100)
    def verify():
        boxes=[line.label.sceneBoundingRect() for _,_,line in g.lines]
        assert not any(a.intersects(b) for a,b in combinations(boxes,2)),boxes
    verify()
    assert all('label_position' not in item for item in g.items)
    g.list.setCurrentRow(1)
    g.position.setValue(85)
    verify()
    assert g.items[1]['label_position']==.85 and g.lines[0][2].label.orthoPos!=.85
    fig=pl.export(None,w.data(),w.cfg)
    canvas=FigureCanvasAgg(fig)
    canvas.draw()
    boxes=[a.get_window_extent(canvas.get_renderer()) for a in fig.axes[0].texts]
    assert len(boxes)==8 and not any(a.overlaps(b) for a,b in combinations(boxes,2))
    g.auto_position.click()
    verify()
    assert 'label_position' not in g.items[1]
    w.plots[0].setXRange(1.123449,1.12349,padding=0)
    QTest.qWait(50)
    assert all(line.label.orthoPos==.85 for _,i,line in g.lines if i<4)
    # The first line is just outside the left edge. Even a partial label
    # would imply that a coordinate inside the view had been marked.
    w.plots[0].setXRange(1.123451,3,padding=0)
    assert not g.lines[0][2].label.isVisible() and g.lines[1][2].label.isVisible()
    w.plots[0].setXRange(1.12345,3,padding=0)
    assert g.lines[0][2].label.isVisible()
    w.undo()
    assert g.items[1]['label_position']==.85


if __name__=='__main__':
    exercise(check)
