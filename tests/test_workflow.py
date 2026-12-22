"""Combined gallery, layer, recipe recovery and fit export regression."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QSpinBox, QDialogButtonBox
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
        assert w.layer_details.isHidden()
        assert w.stack.horizontalScrollBarPolicy()==Qt.ScrollBarAlwaysOff
        assert w.stack.textElideMode()==Qt.ElideMiddle
        assert w.layers[0]["name"] in w.stack.item(0).toolTip(0)
        w.details_button.click()
        assert not w.layer_details.isHidden() and not w.x.isEnabled()
        w.details_button.click()
        assert w.layer_details.isHidden()
        z=-3/(2999-data[:,0]-1j)
        np.testing.assert_allclose(w.data()[0][2],abs(z)**2)
        assert w.residual_toggle.isHidden()
        w.tree.setCurrentItem(w.items["spec1.csv"])
        w.info_tabs.setCurrentIndex(1)
        w.stack.itemDoubleClicked.emit(w.stack.item(0),0)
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
        # Long unbroken strings and many JSON lines must not resize hidden pages.
        w.cfg["long_value"]="x"*8000
        with patch.object(w,"recipe_destination",return_value=("long",w.cat.recipes)):
            other=w.save(named=True)
        w.load(path=recipe)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            w.delete_items(recipe=other)
        app.processEvents()
        size=w.size()
        graph_size=w.graph.size()
        w.tree.setCurrentItem(next(iter(w.bin_items.values())))
        app.processEvents()
        assert w.browser.pages.currentWidget()==w.browser.raw
        assert w.browser.raw.isReadOnly() and "long_value" in w.browser.raw.toPlainText()
        assert w.size()==size
        w.load(path=recipe)
        app.processEvents()
        assert w.size()==size and w.graph.size()==graph_size
        w.restore_file(next(iter(w.bin_items)))
        def set_sizes():
            dlg=app.activeModalWidget()
            for key,value in (("title",20),("ticks",12),("axis",14),("legend",13),("guide",11)):
                dlg.findChild(QSpinBox,key).setValue(value)
            dlg.accept()
        QTimer.singleShot(0,set_sizes)
        w.edit_plot_fonts()
        assert w.plots[0].getAxis("bottom").style["tickFont"].pointSize()==12
        assert w.cfg["fonts"]["legend"]==13 and w.plot_changed()
        w.undo()
        assert "fonts" not in w.cfg
        QTimer.singleShot(0,set_sizes)
        w.edit_plot_fonts()
        assert w.save()==recipe
        w.load(path=recipe)
        assert w.cfg["fonts"]["axis"]==14 and not w.plot_changed()
        def reset_sizes():
            dlg=app.activeModalWidget()
            dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.RestoreDefaults).click()
            dlg.reject()
        QTimer.singleShot(0,reset_sizes)
        w.edit_plot_fonts()
        assert w.cfg["fonts"]["axis"]==14 and not w.plot_changed()
        from labcraft import plotting
        plotting.export(root/"fonts.svg",w.data(),w.cfg)
        plotting.export(root/"fonts.png",w.data(),w.cfg)
        assert (root/"fonts.png").stat().st_size>0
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
        w.cfg.update(xr="2999.25,3000.8",yr="-1,12",y2r="-2,8",legend_header="Test")
        w.draw()
        main=w.plots[0]
        strip=w.residual_plots[0]
        for step,(index,side) in enumerate([(1,1),(0,1),(1,0),(0,0)]*2):
            w.stack.setCurrentRow(index)
            w.sideBox.setCurrentIndex(side)
            w.resize(1300+step*10,800)
            for _ in range(5): app.processEvents()
            assert w.plots[0] is main and w.residual_plots[0] is strip
            assert len(main.legend.items)==2
            assert len(w.range_followers)==1+len(w.right_views)
            for view in [main.vb,strip.vb,*w.right_views.values()]:
                np.testing.assert_allclose(view.viewRange()[0],[2999.25,3000.8],rtol=0,atol=1e-9)
            np.testing.assert_allclose(main.vb.viewRange()[1],[-2,8] if main.right_only else [-1,12])
            if main in w.right_views:
                np.testing.assert_allclose(w.right_views[main].viewRange()[1],[-2,8])
            assert abs(main.vb.sceneBoundingRect().width()-strip.vb.sceneBoundingRect().width())<1
        w.fit()
        app.processEvents()
        np.testing.assert_allclose(w.plots[0].vb.viewRange()[0],w.residual_plots[0].vb.viewRange()[0])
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
