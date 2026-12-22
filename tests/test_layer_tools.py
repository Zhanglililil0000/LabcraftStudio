"""Folder visibility, plan round trips and pointer-local zoom in real Qt views."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
import sys

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QWheelEvent, QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

from labcraft.window import Window

app=QApplication.instance() or QApplication([])
errors=[]
sys.excepthook=lambda *args: (errors.append(args),sys.__excepthook__(*args))


def move(view,point):
    obj=view.viewport()
    pos=QPointF(point)
    event=QMouseEvent(QEvent.MouseMove,pos,QPointF(obj.mapToGlobal(point)),Qt.NoButton,Qt.NoButton,Qt.NoModifier)
    app.sendEvent(obj,event)
    QTest.qWait(40)
    assert not errors,errors
    assert lens.isVisible() and not lens.frame.isNull()
    assert not lens.geometry().contains(obj.mapTo(w,point))


def wheel(view,point,n):
    obj=view.viewport()
    event=QWheelEvent(QPointF(point),QPointF(obj.mapToGlobal(point)),QPoint(),QPoint(0,n*120),
                      Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
    app.sendEvent(obj,event)
    QTest.qWait(35)
    assert not errors,errors


with TemporaryDirectory() as tmp:
    root=Path(tmp)
    for i in range(4):
        (root/f"{i}.csv").write_text(f"x,y\n0,0\n1,{i+1}\n2,0\n")
    image=QImage(200,200,QImage.Format_RGB32)
    image.fill(QColor("navy"))
    for x in range(96,105):
        for y in range(96,105):
            image.setPixelColor(x,y,QColor("red"))
    image.save(str(root/"test.png"))
    w=Window()
    w.show()
    w.confirm_plot_exit=lambda:True
    try:
        assert w.open(root,{"name":"Layer tests"})
        w.tree.setCurrentItem(w.items["0.csv"])
        lens=w.magnifier
        assert lens.action in w.bar.actions() and lens.action.isVisible()
        lens.action.trigger()
        app.processEvents()
        view=w.browser.plot
        ranges=view.viewRange()
        point=view.viewport().rect().center()
        move(view,point)
        wheel(view,point,1)
        assert lens.levels[lens.step]==3 and view.viewRange()==ranges
        wheel(view,point,-3)
        assert not lens.isVisible() and not lens.action.isChecked()
        assert view.viewRange()==ranges
        w.add_layers([f"{i}.csv" for i in range(4)])
        tree=w.stack
        tree.item(2).setCheckState(0,Qt.Unchecked)
        tree.setCurrentRow(0)
        tree.item(2).setSelected(True)
        with patch.object(QInputDialog,"getText",return_value=("SSP",True)):
            tree.ask_name(tree.selected_rows())
        assert [l["id"] for l in w.layers]==["0.csv","2.csv","1.csv","3.csv"]
        folder=tree.folders["SSP"]
        assert folder.childCount()==2 and tree.currentRow()==0
        folder.setExpanded(False)
        assert len(w.data())==3
        folder.setCheckState(0,Qt.Unchecked)
        assert len(w.data())==2 and set(w.curve_items)=={2,3}
        assert [l["visible"] for l in w.layers]==[True,False,True,True]
        assert len(w.compared())==len(w.active_plot.compared())==2
        w.undo()
        assert len(w.data())==3
        tree.folders["SSP"].setCheckState(0,Qt.Unchecked)
        tree.setCurrentRow(2)
        app.processEvents()
        drop=Mock()
        drop.source.return_value=tree
        drop.position.return_value=QPointF(tree.visualItemRect(tree.folders["SSP"]).center())
        with patch.object(tree,"dropIndicatorPosition",return_value=tree.DropIndicatorPosition.OnItem):
            tree.dropEvent(drop)
        drop.accept.assert_called_once()
        assert len(w.data())==1
        with patch.object(w,"recipe_destination",return_value=("Folders",w.cat.recipes)):
            plan=w.save()
        assert plan
        w.clear_layers()
        w.load(path=plan)
        assert len(w.data())==1 and tree.folders["SSP"].childCount()==3
        tree.folders["SSP"].setCheckState(0,Qt.Checked)
        assert len(w.data())==3 and not w.layers[1]["visible"]
        tree.setCurrentItem(tree.folders["SSP"])
        w.shift(1)
        assert w.layers[0]["id"]=="3.csv"
        w.place_layers([1,2,3],"PPP",rename=True)
        assert "PPP" in tree.folders and "SSP" not in tree.folders
        w.place_layers([1,2,3],None)
        assert not tree.folders and len(w.layers)==4 and len(w.data())==3
        lens.action.trigger()
        app.processEvents()
        QTest.qWait(120)
        ranges=w.view_ranges()
        move(w.graph,w.graph.viewport().rect().center())
        wheel(w.graph,w.graph.viewport().rect().center(),2)
        assert ranges==w.view_ranges(),(ranges,w.view_ranges())
        w.place_layers([0,1],"Same name")
        tree.folders["Same name"].setCheckState(0,Qt.Unchecked)
        a=w.board.active
        w.board.divide("horizontal")
        b=w.board.active
        w.add_layers(["0.csv","1.csv"])
        w.place_layers([0,1],"Same name")
        assert len(w.data())==2
        w.board.activate(a)
        assert len(w.data())==1 and tree.folders["Same name"].checkState(0)==Qt.Unchecked
        w.board.activate(b)
        assert tree.folders["Same name"].checkState(0)==Qt.Checked
        w.mode.setValue(0)
        w.board.preview("test.png")
        app.processEvents()
        view=w.center.currentWidget()
        point=view.mapFromScene(view.bounds.center())
        state=view.view_state()
        move(view,point)
        wheel(view,point,1)
        assert view.view_state()==state
        pix=lens.frame.toImage()
        assert pix.pixelColor(pix.rect().center()).red()>200
        wheel(view,point,-20)
        assert not lens.action.isChecked() and view.view_state()==state
        wheel(view,point,1)
        assert view.zoom>state["zoom"]
        assert not errors,errors
    finally:
        w.close()
        app.processEvents()
sys.excepthook=sys.__excepthook__
assert not errors,errors
print("PASS layer tools")
