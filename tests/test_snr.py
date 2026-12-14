"""Baseline signal-to-noise tests with independent analytical values."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication
from labcraft.window import Window
from labcraft.snr import measure, SNRDialog

x=np.arange(10,dtype=float)
y=np.array([9,10,11,10,12,20,15,12,11,9.])
r,line,noise=measure(x,y,[4,7],[[0,2],[1,2]])
assert r['snr']==10 and r['n']==3 and r['signal_n']==4
assert r['sigma']==1 and r['reference']==10 and r['position']==5
assert measure(x,y,[4,7],[[0,2]],2)[0]['snr']==20
assert measure(x[::-1],-y[::-1],[4,7],[[0,2]],negative=True)[0]['snr']==10
z=10+2*x
z[:4]+=[1,-1,-1,1]
z[5]+=12
r,line,_=measure(x,z,[4,7],[[0,3]],1)
np.testing.assert_allclose(line,10+2*x)
np.testing.assert_allclose(r['snr'],12/np.sqrt(2))
for signal,noise in [([4,7],[[0,0.5]]),([11,12],[[0,3]]),([4,7],[[0,1]])]:
    with np.testing.assert_raises(ValueError):
        measure(x,z,signal,noise,1)
with np.testing.assert_raises(ValueError):
    measure(x,10+2*x,[4,7],[[0,3]],1)

app=QApplication.instance() or QApplication([])
with TemporaryDirectory(dir='.') as tmp:
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    root=Path(tmp).resolve()
    folder=root/'moved'
    folder.mkdir()
    path=root/'data.csv'
    np.savetxt(path,np.column_stack((x,y,z)),delimiter=',')
    original=path.read_bytes()
    w=Window()
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.show()
    try:
        assert w.open(root,{'name':'snr'})
        w.tree.setCurrentItem(w.items[path.name])
        w.info_tabs.setCurrentWidget(w.snr)
        p=w.snr
        assert p.button.isEnabled()
        with patch.object(SNRDialog,'exec',return_value=0):
            p.button.click()
        assert not w.cat.snr_records(path.name)
        def select(d):
            d.regions[0].setRegion([4,7])
            d.fields[1][1].setText('2')
            assert d.result_data['snr']==10
            d.second.setChecked(True)
            d.regions[2].setRegion([1,2])
            assert d.result_data['n']==3
            d.accept()
            return d.result()
        with patch.object(SNRDialog,'exec',select):
            p.button.click()
        assert p.saved['snr']==10 and not w.layers
        p.columns[1].setCurrentIndex(2)
        assert p.saved is None
        key=w.cat.move([path.name],folder)[path.name]
        assert w.open(root)
        w.tree.setCurrentItem(w.items[key])
        assert p.saved['noise']==[[0,2],[1,2]]
        path=folder/path.name
        assert path.read_bytes()==original
        path.write_bytes(original+b'10,11,12\n')
        w.rescan(force=True)
        w.tree.setCurrentItem(w.items[key])
        p.refresh()
        assert not p.saved and '变化' in p.details.text()
    finally:
        with patch.object(w,'confirm_plot_exit',return_value=True):
            w.close()
        app.processEvents()
print('PASS snr')
