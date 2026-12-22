"""Regression for Igor's linked SSP/PPP output and project record controls."""
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6.QtWidgets import QApplication, QMessageBox, QInputDialog
from PySide6.QtCore import QSettings
from labcraft.window import Window
from labcraft.fit_panel import ParameterDialog
from labcraft.global_fit import parse_global
from labcraft.fit_models import CHARGED, MODEL

sample = """Global fit results
  Fit converged normally
  V_chisq =  0.0469411  V_npnts=  4096  V_numNaNs=  0  V_numINFs=  0
  Number of iterations:  2
  Data Set:   root:ssp   vs   root:wavenumber  ; Function:   sfg_lor
  0 K0[sfg_lor][root:ssp] 0.0334128 +- 0.00113063
  1 K1[sfg_lor][root:ssp] 0 +- 0 *HELD*
  2 K2[sfg_lor][root:ssp] 0.340411 +- 0.0271417
  3 K3[sfg_lor][root:ssp] 2951.67 +- 0.178573
  4 K4[sfg_lor][root:ssp] 2.41184 +- 0.243026
  Data Set:   root:ppp   vs   root:wavenumber  ; Function:   sfg_lor
  0 K0[sfg_lor][root:ppp] 0.00384947 +- 0.00816249
  1 K1[sfg_lor][root:ssp] 0 +- 0 *HELD*  ** LINKED to data set root:ssp coefficient 1: K1[sfg_lor][root:ssp]
  2 K2[sfg_lor][root:ppp] 0.0921385 +- 0.0360947
  3 K3[sfg_lor][root:ssp] 2951.67 +- 0.178573 ** LINKED to data set root:ssp coefficient 3: K3[sfg_lor][root:ssp]
  4 K4[sfg_lor][root:ssp] 2.41184 +- 0.243026 ** LINKED to data set root:ssp coefficient 4: K4[sfg_lor][root:ssp]"""
# The second resonance exists only in SSP. PPP retains its three locked slots.
paired=sample.replace("  Data Set:   root:ppp","""  5 K5[sfg_lor][root:ssp] 4
  6 K6[sfg_lor][root:ssp] 2951
  7 K7[sfg_lor][root:ssp] 2
  Data Set:   root:ppp""")
paired+="".join(f"\n  {i} K{i}[sfg_lor][root:ppp] 0 +- 0 *HELD*" for i in range(5,8))
for invalid in (paired.replace("K5[sfg_lor][root:ppp] 0 +- 0 *HELD*", "K5[sfg_lor][root:ppp] 0 +- 0"),
                paired.replace("K5[sfg_lor][root:ppp] 0", "K5[sfg_lor][root:ppp] 1")):
    with np.testing.assert_raises(ValueError):
        parse_global(invalid)
run = parse_global(sample)
assert len(run["params"]) == 7
assert run["datasets"][1]["refs"] == [5,1,6,3,4]
assert run["stats"]["V_chisq"] == .0469411 and run["stats"]["iterations"] == 2
for bad in (sample.replace("coefficient 3", "coefficient 1"), sample.replace("2.41184","3",1)):
    with np.testing.assert_raises(ValueError):
        parse_global(bad)
app = QApplication.instance() or QApplication([])
with TemporaryDirectory(dir=".") as tmp:
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    root = Path(tmp).resolve()
    for key in ("ssp.csv","ppp.csv"):
        (root/key).write_text("x,y\n2951,1\n2952,2\n")
    (root/"both.csv").write_text("wavenumber,ssp,ppp\n2951,1,3\n2952,2,4\n")
    w = Window()
    assert w.open(root,{"name":"global"})
    panel = w.fits
    w.tree.setCurrentItem(w.items["ssp.csv"])
    def paste(d):
        d.raw.setPlainText(paired)
        assert d.save_button.isEnabled(),d.feedback.text()
        d.accept()
        return d.result()
    with patch.object(ParameterDialog,"exec",paste):
        panel.paste.click()
    assert panel.records.count()==1
    r = panel.records.currentData()
    assert r["held"][1] and r["errors"][1]==0
    from labcraft.fit_models import derived
    from labcraft.spectra import read
    data=read(root/"ssp.csv")[1]
    np.testing.assert_allclose(derived(data,r,"虚部",2)[:,1],[2,1.6])
    with np.testing.assert_raises(ValueError):
        w.cat.save_global("Igor · 1",run,[("both.csv",{}),("ppp.csv",{})])
    assert not w.cat.fit_records("both.csv")
    with patch.object(QInputDialog,"getText",return_value=("pair",True)):
        panel.manage(False)
    assert w.open(root)
    w.tree.setCurrentItem(w.items["ppp.csv"])
    r = panel.records.currentData()
    assert r["group"]=="pair" and r["values"]==[.00384947,0,.0921385,2951.67,2.41184,0,0,0]
    assert r["shared"][3]=="root:ssp K3" and r["raw"]==paired
    assert r["held"][5:]==[True]*3 and panel.component.count()==4
    data=read(root/"ppp.csv")[1]
    expected=abs(.00384947+.0921385/(2951.67-data[:,0]-2.41184j))**2
    np.testing.assert_allclose(derived(data,r,"残差")[:,1],data[:,1]-expected)
    from labcraft.fit_export import ExportDialog
    export=ExportDialog(panel,r,data[:,0],2,root/"ppp.csv")
    export.filename.setText("zero.csv")
    with patch.object(QMessageBox,"warning",side_effect=AssertionError):
        export.accept()
    np.testing.assert_array_equal(np.loadtxt(root/"zero.csv",delimiter=",",skiprows=1)[:,1:],np.zeros((2,3)))
    panel.add_layer()
    before=w.data()[0][2]
    np.testing.assert_allclose(before,expected)
    with patch.object(w,"recipe_destination",return_value=("held",w.cat.recipes)):
        plan=w.save()
    assert plan
    with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        panel.manage(True)
    assert not w.cat.fit_records("ssp.csv") and not w.cat.fit_records("ppp.csv")
    assert w.open(root)
    w.load(path=plan)
    np.testing.assert_allclose(w.data()[0][2],before)
    w.tree.setCurrentItem(w.items["both.csv"])
    with patch.object(ParameterDialog,"exec",paste):
        panel.paste.click()
    assert [r["y"] for r in w.cat.fit_records("both.csv")]==[1,2]
    charged=sample.replace("sfg_lor","sfg_lor_ChargedInterface")
    phase="5 K5[sfg_lor_ChargedInterface][root:ssp] 90 +- 0.7"
    charged=charged.replace("  Data Set:   root:ppp",phase+"\n  Data Set:   root:ppp")
    charged+="\n"+phase+" ** LINKED to data set root:ssp coefficient 5: K5[sfg_lor_ChargedInterface][root:ssp]"
    with np.testing.assert_raises(ValueError):
        parse_global(charged,MODEL)
    def paste_charged(d):
        d.raw.setPlainText(charged)
        assert d.function.currentData()==CHARGED and d.grid.rowCount()==6
        d.function.setCurrentIndex(0)
        assert not d.save_button.isEnabled()
        d.function.setCurrentIndex(1)
        d.accept()
        return d.result()
    with patch.object(ParameterDialog,"exec",paste_charged):
        panel.paste.click()
    assert w.open(root)
    w.tree.setCurrentItem(w.items["both.csv"])
    assert panel.records.count()==4
    panel.records.setCurrentIndex(3)
    record=panel.records.currentData()
    assert record["model"]==CHARGED and record["shared"][5]=="root:ssp K5"
    assert record["values"][5]==90 and record["errors"][5]==.7
    panel.add_layer()
    np.testing.assert_allclose(w.data()[0][2],abs(.00384947+1j*.0921385/(2951.67-w.data()[0][1]-2.41184j))**2)
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Discard):
        assert w.close()
    app.processEvents()
print("PASS global")
