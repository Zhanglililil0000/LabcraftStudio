from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import numpy as np
from PySide6.QtWidgets import QApplication,QDialog,QComboBox,QLineEdit,QMessageBox,QTableWidget
from labcraft.processing import Document
from labcraft.plotting import transform_x
from labcraft.window import Window

app=QApplication.instance() or QApplication([])
raw=b'\xef\xbb\xbfWavelength,Intensity\r\n500,2\r\n532,3\r\n600,9\r\n'
plain=b'500,2\n600,3\n'
assert Document(plain).with_header(['nm','HV'],False)==b'nm,HV\n'+plain
assert Document(raw).with_header(['nm','HV'],True)==b'\xef\xbb\xbfnm,HV\r\n'+raw.split(b'\r\n',1)[1]
assert np.allclose(transform_x(np.array([500]),{'x_mode':'wavenumber'}),[20000])
with TemporaryDirectory(dir=Path.cwd()) as tmp:
    root=Path(tmp)
    path=root/'raman.csv'
    path.write_bytes(raw)
    w=Window()
    try:
        assert w.open(root,{'name':'Raman'})
        w.tree.setCurrentItem(w.items[path.name])
        kind=w.fields['kind'][0]
        assert kind.currentText()=='' and w.fields['pol'][0].isHidden()
        assert all(kind.findData(t)>=0 for t in ('UV-VIS','NMR'))
        kind.setCurrentIndex(0)
        kind.activated.emit(0)
        assert not w.fields['pol'][0].isHidden()
        rate=w.fields['rate'][1]
        assert rate.isHidden()
        w.field_actions['rate'][0].trigger()
        assert not rate.isHidden()
        kind.setCurrentIndex(2)
        kind.activated.emit(2)
        pol=w.fields['pol'][0]
        assert [pol.itemText(i) for i in range(1,pol.count())]==['HV','VH','HH','VV']
        for key,value in [('pol','HV'),('rate','1 kHz'),('excitation','532')]:
            w.fields[key][1].setText(value)
            w.queue_meta(key)
        assert w.flush_meta()
        w.inspect()
        assert not rate.isHidden() and rate.text()=='1 kHz'
        rate.clear()
        w.queue_meta('rate')
        rate.editingFinished.emit()
        assert rate.isHidden() and not w.field_actions['rate'][0].isChecked()
        assert json.loads(w.cat.files[path.name]['meta'])['kind']=='Raman'
        w.add_layers([path.name])
        def choose(d):
            assert d.findChild(QLineEdit).text()=='532'
            d.findChild(QComboBox).setCurrentIndex(1)
            return 1
        with patch.object(QDialog,'exec',choose):
            w.convert_axis()
        assert np.allclose(w.data()[0][1],[-1203.0075188,0,2130.3258145])
        assert w.cfg['x']=='Raman shift'
        recipe=dict(cfg=w.cfg,layers=w.layers)
        cfg,layers=w.recipe_content(json.loads(json.dumps(recipe)))
        assert layers[0]['laser_nm']==532 and cfg['xu']=='cm⁻¹'
        def rename(d):
            d.findChild(QTableWidget).item(1,1).setText('HV')
            return 1
        with patch.object(QDialog,'exec',rename),patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
            w.edit_header(path.name)
        assert path.read_bytes()==raw.replace(b'Intensity',b'HV')
        assert w.y.currentText()=='HV',w.y.currentText()
        w.undo()
        assert path.read_bytes()==raw
        w.remove_layer()
        assert w.cfg['x']=='Wavenumber' and 'original_axis' not in w.cfg
    finally:
        with patch.object(w,'confirm_plot_exit',return_value=True):
            w.close()
        app.processEvents()
print('PASS modalities')
