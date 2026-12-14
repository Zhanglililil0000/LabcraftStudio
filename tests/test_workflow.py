"""Combined gallery, layer, recipe recovery and fit export regression."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QSpinBox
from labcraft.window import Window
from labcraft.fit_export import ExportDialog, sampling
from labcraft.fit_models import MODEL, fingerprint
from labcraft.fit_models import CHARGED, response
from labcraft.fit_panel import ParameterDialog
from labcraft.spectra import read

app = QApplication.instance() or QApplication([])
with TemporaryDirectory(dir=".") as tmp:
    root=Path(tmp).resolve()
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    for i in range(4):
        (root/f"spec{i}.csv").write_text("x,y\n2999,3\n3000,12\n3001,7\n")
    w=Window()
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.show()
    try:
        assert w.open(root,{"name":"workflow"})
        gallery=w.browser.gallery
        def check_thumbs():
            w.browser.pool.waitForDone()
            app.processEvents()
            gallery.doItemsLayout()
            for i in range(gallery.count()):
                item=gallery.item(i)
                assert not item.icon().isNull()
                assert gallery.visualItemRect(item).height()>=140
        assert w.thumb_limit==14 and gallery.count()==4
        check_thumbs()
        def configure():
            dlg=app.activeModalWidget()
            dlg.findChild(QSpinBox,"thumbnailLimit").setValue(2)
            dlg.accept()
        QTimer.singleShot(0,configure)
        w.preferences()
        assert w.thumb_limit==2 and gallery.count()==3
        w.browser.click(w.browser.more)
        assert gallery.count()==4
        check_thumbs()
        key="spec0.csv"
        source=root/key
        _,data=read(source)
        values=[1,-1,4,3000,2,-3,2999,1]
        w.cat.save_fit(key,dict(name="test",model=MODEL,x=0,y=1,values=values,
                              errors=[None]*8,digest=fingerprint(data,0,1)))
        w.tree.setCurrentItem(w.items[key])
        panel=w.fits
        panel.component.setCurrentIndex(3)
        panel.add_layer()
        z=-3/(2999-data[:,0]-1j)
        np.testing.assert_allclose(w.data()[0][2],abs(z)**2)
        assert w.residual_toggle.isHidden()
        w.tree.setCurrentItem(w.items["spec1.csv"])
        w.info_tabs.setCurrentIndex(1)
        w.stack.itemDoubleClicked.emit(w.stack.item(0))
        assert w.meta_rows[0]['id']==key and w.info_tabs.currentIndex()==0
        assert w.mode.value()==1
        panel.component.setCurrentIndex(3)
        def export(d):
            d.mode.setCurrentIndex(1)
            d.start.setText("2998")
            d.stop.setText("3002")
            d.count.setValue(5)
            d.filename.setText("output")
            d.accept()
            return d.result()
        with patch.object(ExportDialog,"exec",export):
            panel.export.click()
        out=np.loadtxt(root/"output.csv",delimiter=",",skiprows=1)
        assert out.shape==(5,4)
        np.testing.assert_allclose(out[1:-1,1],abs(z)**2)
        np.testing.assert_allclose(out[1:-1,2]+1j*out[1:-1,3],z)
        np.testing.assert_allclose(sampling(None,2,"3001","2999",0,"0.5"),np.linspace(3001,2999,5))
        with patch.object(w,"recipe_destination",return_value=("peak",w.cat.recipes)):
            recipe=w.save()
        w.load(path=recipe)
        np.testing.assert_allclose(w.data()[0][2],abs(z)**2)
        w.tree.setCurrentItem(w.recipe_items[recipe])
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            w.delete_items()
        assert not recipe.exists() and source.exists() and w.current_recipe is None
        assert w.cat.fit_records(key) and len(w.layers)==1
        w.undo()
        assert recipe.exists() and not w.bin_items
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            w.delete_items(recipe=recipe)
        w.restore_file(next(iter(w.bin_items)))
        assert recipe in w.recipe_items and recipe.is_file()
        w.tree.setCurrentItem(w.items[key])
        manual=ParameterDialog(panel,["x","y"],data)
        manual.count.setValue(2)
        for i,v in enumerate(values):
            manual.grid.item(i,1).setText(str(v))
        manual.function.setCurrentIndex(1)
        assert manual.grid.item(6,1).text()=="-3" and not manual.grid.item(5,1).text()
        manual.grid.item(5,1).setText("90")
        manual.grid.item(9,1).setText("-90")
        manual.accept()
        params=manual.record["values"]
        assert manual.record["model"]==CHARGED
        x=data[:,0]
        expected=1-1j+4j/(3000-x-2j)+3j/(2999-x-1j)
        np.testing.assert_allclose(response(x,params,model=CHARGED),expected)
        np.testing.assert_allclose(response(x,params,2,CHARGED),3j/(2999-x-1j),atol=1e-14)
        zero=params.copy()
        zero[5]=zero[9]=0
        np.testing.assert_allclose(response(x,zero,model=CHARGED),response(x,values))
        text="Coefficient values ± one standard deviation\n"+"\n".join(
            f"K{i} = {v} ± 0.01" for i,v in enumerate(params))
        def ordinary(d):
            d.raw.setPlainText(text)
            assert not d.save_button.isEnabled()
            d.function.setCurrentIndex(1)
            assert d.count.value()==2 and d.save_button.isEnabled()
            d.accept()
            return d.result()
        with patch.object(ParameterDialog,"exec",ordinary):
            panel.paste.click()
        assert panel.records.currentData()["model"]==CHARGED
        assert "φ2" in panel.grid.item(9,0).text()
        panel.add_layer()
        w.residual_toggle.click()
        np.testing.assert_allclose(w.data()[-1][2],abs(expected)**2)
        np.testing.assert_allclose(w.data().residuals[1],data[:,1]-abs(expected)**2)
        def export_charged(d):
            d.filename.setText("charged.csv")
            d.accept()
            return d.result()
        with patch.object(ExportDialog,"exec",export_charged):
            panel.export.click()
        out=np.loadtxt(root/"charged.csv",delimiter=",",skiprows=1)
        np.testing.assert_allclose(out[:,2]+1j*out[:,3],expected)
    finally:
        with patch.object(w,"confirm_plot_exit",return_value=True):
            w.close()
        app.processEvents()
print("PASS workflow")
