"""Run with python -m tests.test_fit in an isolated Qt session."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
from labcraft.window import Window
from labcraft.igor import ordinary_fit
from PySide6.QtCore import QTimer
from labcraft.fit_panel import ParameterDialog
from labcraft.fit_models import response, check
from labcraft.spectra import read

app = QApplication.instance() or QApplication([])
sample = """Coefficient values ± one standard deviation
	K0	= 0.025376 ± 0.000145
	K1	= 0 ± 0
	K2	= 0.3795 ± 0.00154
	K3	= 2951.4 ± 0.0103
	K4	= 2.6451 ± 0.0131"""
for bad in ("", sample + "\nK0=1", sample.replace("K2", "K5"), sample.replace("2.6451", "-1")):
    with np.testing.assert_raises(ValueError):
        ordinary_fit(bad)
extra = ordinary_fit(sample + "\nK5=-1e-3 +- 0 *HELD*\nK6=3000\nK7=4")
assert extra["held"][5] and extra["errors"][6] is None
with TemporaryDirectory(dir=".") as tmp:
    root = Path(tmp).resolve()
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
    folder = root / "moved"
    folder.mkdir()
    path = root / "spec.csv"
    path.write_text("x,y\n2999,3\n3000,12\n3001,7\n")
    original = path.read_bytes()
    w = Window()
    assert w.open(root, {"name": "fit test"})
    assert not w.plot_changed()
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Cancel):
        assert not w.close()
    w.cfg["title"]="test"
    assert w.plot_changed()
    w.cfg["title"]=""
    assert not w.plot_changed()
    key = "spec.csv"
    w.tree.setCurrentItem(w.items[key])
    panel = w.fits
    labels, data = read(path)
    assert panel.create.isEnabled()
    assert panel.records.count() == 0
    assert not w.cat.db.execute("select 1 from sqlite_master where name='fit_records'").fetchone()
    dialog = ParameterDialog(panel, labels, data)
    for i, value in enumerate([1, -1, 4, 3000, 2]):
        dialog.grid.item(i, 1).setText(str(value))
    dialog.grid.item(3, 2).setText("0.25")
    dialog.accept()
    record = dialog.record
    w.cat.save_fit(key, record)
    w.cat.save_fit(key, dict(record, name="second"))
    panel.refresh(w.selected())
    assert panel.records.count() == 2
    assert panel.grid.item(3, 2).text() == "0.25"
    assert panel.grid.item(0, 2).text() == ""
    z = response(data[:, 0], record["values"])
    np.testing.assert_allclose(z, [1.8+.6j, 1+1j, .2+.6j])
    np.testing.assert_allclose(response(data[:, 0], record["values"]+[-4,3000,2]), 1-1j)
    w.add_layers([key])
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Save),patch.object(w,'recipe_destination',return_value=None):
        assert not w.close()
    assert w.cat.fit_records(key)
    for i in range(3):
        panel.output.setCurrentIndex(i)
        panel.add_layer()
    assert not w.y.isEnabled()
    for curve, expected in zip(w.data(), [data[:,1], abs(z)**2, z.real, z.imag], strict=True):
        np.testing.assert_allclose(curve[2], expected)
    w.stack.setCurrentRow(1)
    w.residual_toggle.click()
    assert 1 in w.residual_items,w.statusBar().currentMessage()
    np.testing.assert_allclose(w.residual_items[1].yData,data[:,1]-abs(z)**2)
    w.undo()
    assert len(w.layers) == 4 and not w.residual_items
    w.stack.setCurrentRow(1)
    w.residual_toggle.click()
    with patch.object(w, "recipe_destination", return_value=("check", w.cat.recipes)):
        recipe = w.save()
    assert recipe
    assert not w.plot_changed()
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Cancel) as ask:
        assert not w.close()
        ask.assert_called_once()
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Yes) as ask:
        assert w.confirm_plot_exit()
        ask.assert_called_once()
    moved = w.cat.move([key], folder)[key]
    assert w.open(root)
    w.tree.setCurrentItem(w.items[moved])
    assert panel.records.count() == 2
    w.load(path=recipe)
    assert not w.plot_changed()
    assert 1 in w.residual_items
    np.testing.assert_allclose(w.data()[-1][2], z.imag)
    w.layers[1]["fit"] = dict(w.layers[1]["fit"], digest="stale")
    w.draw()
    assert set(w.curve_items) == {0, 2, 3}
    with np.testing.assert_raises(ValueError):
        w.data()
    assert (folder / key).read_bytes() == original
    with np.testing.assert_raises(ValueError):
        check(data + 1, record)
    held_sample = sample + "\nK5=0 +- 0 *HELD*\nK6=3000 *HELD*\nK7=0 *HELD*"
    def paste_sample():
        dlg = app.activeModalWidget()
        dlg.raw.setPlainText(held_sample)
        dlg.save_button.click() if dlg.save_button.isEnabled() else dlg.reject()
    QTimer.singleShot(0, paste_sample)
    panel.paste.click()
    assert panel.records.count() == 3
    assert w.open(root)
    w.tree.setCurrentItem(w.items[moved])
    panel.records.setCurrentIndex(2)
    imported = panel.records.currentData()
    assert imported["raw"] == held_sample and imported["held"][1] is None
    assert imported["values"] == [.025376, 0, .3795, 2951.4, 2.6451, 0, 3000, 0]
    assert imported["held"][5:] == [True]*3 and "固定" in panel.grid.item(7,0).text()
    assert imported["errors"] == [.000145, 0, .00154, .0103, .0131, 0, None, None]
    assert panel.grid.horizontalHeaderItem(2).text() == "误差 (1σ)"
    w.load(path=recipe)
    panel.output.setCurrentIndex(0)
    panel.add_layer()
    np.testing.assert_allclose(w.data()[-1][2], abs(.025376 + .3795/(2951.4-data[:,0]-2.6451j))**2)
    w.residual_toggle.click()
    assert set(w.residual_items)=={1,4}
    assert len(w.residual_plots)==1
    w.residual_mode.setCurrentIndex(1)
    w.set_residual(1)
    assert len(w.residual_plots)==2
    from labcraft import plotting
    for i,mode in enumerate(["叠加","上下并排","左右并排"]):
        w.cfg["mode"]=mode
        w.draw()
        assert set(w.residual_items)=={1,4},w.statusBar().currentMessage()
        plotting.export(root/f"plot{i}.svg",w.data(),w.cfg)
    with patch.object(QInputDialog,"getText",return_value=("ordinary",True)):
        panel.manage(False)
    assert panel.records.currentText()=="ordinary"
    with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
        panel.manage(True)
    assert panel.records.count()==3
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        panel.manage(True)
    assert panel.records.count()==2
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Cancel):
        assert not w.close()
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Save),patch.object(w.cat,'replace_recipe',side_effect=OSError("test")),patch.object(w,'warn'):
        assert not w.close()
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Save):
        assert w.close()
    import json
    saved=json.loads(recipe.read_text(encoding="utf8"))["layers"]
    assert len(saved)==5 and saved[-1]["fit"]["held"][5:]==[True]*3
    app.processEvents()
print("PASS fit")
