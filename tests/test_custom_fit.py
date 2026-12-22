"""Independent numeric, dialog, persistence and archive checks in a temporary project."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton, QComboBox

from labcraft import custom_fit as cf
from labcraft.fit_models import response, derived, fingerprint
from labcraft.igor import ordinary_fit
from labcraft.fit_export import ExportDialog
from labcraft.formula_dialog import FormulaDialog
from labcraft.fit_panel import ParameterDialog, library
from labcraft.window import Window

app=QApplication.instance() or QApplication([])
line=cf.Formula("Linear","single",("a","b"),(),"a*x+b","")
gauss=cf.Formula("Gauss","multi",("B",),("A","x0","s"),"B","A*exp(-((x-x0)/s)^2/2)")
sfg=cf.Formula("Res","complex",("r","j"),("A","x0","g"),"r+i*j","A/(x0-x-i*g)")
x=np.array([-1.,0.,1.])
np.testing.assert_allclose(response(x,[1,1,4,0,2],model=sfg),[1.8+2.6j,1+3j,.2+2.6j])
data=np.column_stack([x,[10,11,12]])
result=dict(**cf.snapshot(sfg),x=0,y=1,digest=fingerprint(data,0,1),values=[1,1,4,0,2])
np.testing.assert_allclose(derived(data,result,"拟合强度")[:,1],[10,10,6.8])
np.testing.assert_allclose(derived(data,result,"虚部",1)[:,1],[1.6,2,1.6])
result["definition"]["term"]="x.__class__"
with np.testing.assert_raises(ValueError):
    derived(data,result,"拟合强度")
values=[-1,2,0,1,4,1,2]
first=2*np.exp(-x*x/2)
second=4*np.exp(-(x-1)**2/8)
np.testing.assert_allclose(response(x,values,model=gauss),-1+first+second)
np.testing.assert_allclose(response(x,values,2,gauss),second)
np.testing.assert_allclose(response(x,values,0,gauss),-1)
for invalid in ("x.real","x[1]","__import__('os')","not x","a(x)","exp(x,x)","x//2","i*x","1e500","2+"*70+"x"):
    with np.testing.assert_raises(ValueError):
        cf.Formula("Bad","single",("a",),(),invalid,"")
with np.testing.assert_raises(ValueError):
    ordinary_fit("K0=2",line)
with np.testing.assert_raises(ValueError):
    response(x,[0,1,0,0],model=gauss)
global_text="""Global fit results
Data Set: root:ssp vs root:x ; Function: Linear
0 K0[Linear][root:ssp] 2 +- 0 *HELD*
1 K1[Linear][root:ssp] -1 +- 0.5
Data Set: root:ppp vs root:x ; Function: Linear
0 K0[Linear][root:ssp] 2 +- 0 *HELD* ** LINKED to data set root:ssp coefficient 0: K0[Linear][root:ssp]
1 K1[Linear][root:ppp] 4"""
with TemporaryDirectory() as tmp, patch.object(cf,"config_path",return_value=Path(tmp)/"config/functions.json"):
    root=Path(tmp)/"project"
    root.mkdir()
    path=root/"both.csv"
    path.write_text("x,ssp,ppp\n-1,4,2\n0,5,4\n1,6,6\n")
    w=Window()
    assert w.open(root,{"name":"Custom"})
    w.tree.setCurrentItem(w.items[path.name])
    panel=w.fits
    def editor(d):
        for i in (0,2,1):
            d.kind.setCurrentIndex(i)
            d.preview()
            assert len(d.plot.listDataItems())==1,d.message.text()
        d.name.setText("Gauss")
        d.preview()
        assert len(d.plot.listDataItems())==1,d.message.text()
        d.accept()
        return d.result()
    def show(d):
        next(b for b in d.findChildren(QPushButton) if b.text()=="新建函数").click()
        assert d.findChild(QComboBox).currentData().name=="Gauss"
        return 0
    with patch.object(QDialog,"exec",show),patch.object(FormulaDialog,"exec",editor):
        library(w)
    assert cf.read_library()[0].name=="Gauss"
    def change(d):
        box=d.findChild(QComboBox)
        box.setCurrentIndex(4)
        buttons={b.text():b for b in d.findChildren(QPushButton)}
        buttons["编辑"].click()
        assert box.currentData().name=="NewName"
        buttons["删除"].click()
        assert box.count()==4
        return 0
    def rename(d):
        d.name.setText("NewName")
        d.accept()
        return d.result()
    with patch.object(QDialog,"exec",change),patch.object(FormulaDialog,"exec",rename),patch.object(
            QMessageBox,"question",return_value=QMessageBox.Yes):
        library(w)
    assert not cf.read_library()
    cf.save_library([line,gauss,sfg])
    with np.testing.assert_raises(ValueError):
        cf.save_library([line,line])
    def manual(d):
        d.function.setCurrentIndex(4)
        assert d.grid.rowCount()==2
        for i,v in enumerate(("2","-1")): d.grid.item(i,1).setText(v)
        d.accept()
        return d.result()
    with patch.object(ParameterDialog,"exec",manual):
        panel.edit()
    assert panel.output.count()==1 and not panel.component.isEnabled()
    panel.add_layer()
    np.testing.assert_allclose(w.data()[0][2],2*x-1)
    w.residual_toggle.click()
    np.testing.assert_allclose(w.residual_items[0].yData,[7,6,5])
    record=panel.records.currentData()
    d=ExportDialog(panel,record,x,None,path)
    d.folder.setText(tmp)
    d.filename.setText("fit.csv")
    d.accept()
    np.testing.assert_allclose(np.loadtxt(Path(tmp)/"fit.csv",skiprows=1,delimiter=",")[:,1],2*x-1)
    with patch.object(w,"recipe_destination",return_value=("Formula",w.cat.recipes)):
        plan=w.save()
    def paste(raw,index=None):
        def ingest(d):
            if index is not None: d.function.setCurrentIndex(index)
            d.raw.setPlainText(raw)
            assert d.save_button.isEnabled(),d.feedback.text()
            d.accept()
            return d.result()
        with patch.object(ParameterDialog,"exec",ingest):
            panel.edit(importing=True)
        return panel.records.currentData()
    rec=paste("\n".join(f"K{i}={v}" for i,v in enumerate(values)),5)
    assert rec["model"]==cf.CUSTOM and panel.component.count()==4
    rec=paste(global_text)
    assert rec["shared"][0]=="root:ssp K0" and rec["held"][0]
    assert cf.restore(rec)==line
    rec=paste("K0=4 +- 0 *HELD*\nK1=-7\nK2=0.3",7)
    assert rec["model"]==cf.ARCHIVE and rec["held"][0] and rec["errors"]==[0,None,None]
    def only(d):
        d.function.setCurrentIndex(7)
        d.function.activated.emit(7)
        d.raw.setPlainText(global_text)
        assert d.model==cf.ARCHIVE and d.save_button.isEnabled()
        return 0
    def manual_archive(d):
        d.function.setCurrentIndex(7)
        d.count.setValue(3)
        for i in range(3): d.grid.item(i,1).setText(str(i))
        d.accept()
        return d.result()
    with patch.object(ParameterDialog,"exec",manual_archive):
        panel.edit()
    assert panel.records.currentData()["values"]==[0,1,2] and not panel.export.isEnabled()
    before=panel.records.count()
    with patch.object(ParameterDialog,"exec",only):
        panel.edit(importing=True)
    assert panel.records.count()==before
    archive=global_text.replace("Linear","UnknownModel")
    rec=paste(archive)
    assert rec["function_name"]=="UnknownModel" and rec["shared"][0] and rec["held"][0]
    assert not panel.add.isEnabled() and not panel.export.isEnabled()
    cf.save_library([])
    assert w.open(root)
    w.tree.setCurrentItem(w.items[path.name])
    panel.records.setCurrentIndex(panel.records.count()-1)
    assert panel.records.currentData()["raw"]==archive and not panel.add.isEnabled()
    panel.records.setCurrentIndex(0)
    assert cf.restore(panel.records.currentData())==line and panel.add.isEnabled()
    assert panel.output.currentData()=="拟合值"
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        panel.manage(True)
    w.load(path=plan)
    np.testing.assert_allclose(w.data()[0][2],2*x-1)
    with patch.object(w,"confirm_plot_exit",return_value=True):
        assert w.close()
print("PASS custom fits")
