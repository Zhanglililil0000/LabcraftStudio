"""Exercise browser edits, filesystem changes and the derived SQLite index."""
from pathlib import Path
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QInputDialog,
                               QLineEdit, QMessageBox)
from labcraft.window import Window
from labcraft.storage import side

app=QApplication.instance() or QApplication([])
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    w=Window()
    w.show()
    assert w.open(root,{'name':'Browser'})
    path=root/'scan.csv'
    path.write_text('0,0\n1,2\n2,1\n3,4\n')
    invalid=root/'bad.txt'
    invalid.write_text('no numbers')
    index=root/'.labcraft/index.sqlite'
    index.write_bytes(b'corrupt cache')
    with patch.object(QMessageBox,'information') as report:
        w.check_storage()
        assert invalid.name in report.call_args.args[2]
    assert side(path).exists() and not side(invalid).exists() and invalid.name not in w.items
    with closing(sqlite3.connect(index)) as db:
        assert db.execute('select path from links').fetchall()==[(path.name,)]
    actions={a.text():a for a in w.bar.actions()}
    assert not actions['保存绘图方案'].isVisible() and w.save_action.isVisible() and actions['绘图范围'].isVisible()
    b=w.browser
    def thumbnail():
        b.pool.waitForDone()
        app.processEvents()
        icon=b.gallery.item(0).icon()
        assert not icon.isNull()
        return icon.pixmap(320,180).toImage()
    before=thumbnail()
    b.gallery.setCurrentRow(0)
    def apply(dialog):
        for box,value in zip(dialog.findChildren(QLineEdit),('1','2','0','3')):
            box.setText(value)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()
    with patch.object(QDialog,'exec',apply):
        actions['绘图范围'].trigger()
    assert thumbnail()!=before
    b.enlarge(b.gallery.item(0))
    assert b.plot.viewRange()==[[1,2],[0,3]]
    assert not w.cfg.get('xr') and not w.cfg.get('yr')
    editor=w.fields['kind'][1]
    editor.setText('Custom spectrum')
    editor.textEdited.emit(editor.text())
    assert w.flush_meta()
    assert w.open(root)
    assert thumbnail()!=before
    w.tree.setCurrentItem(w.items[path.name])
    assert editor.text()=='Custom spectrum' and w.fields['pol'][0].isHidden()
    assert b.plot.viewRange()==[[1,2],[0,3]]
    def reset(dialog):
        buttons=dialog.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Reset).click()
        buttons.button(QDialogButtonBox.Ok).click()
    with patch.object(QDialog,'exec',reset):
        actions['绘图范围'].trigger()
    assert w.cat.docs[path.name]['preview_range']=={}
    assert b.plot.viewRange()[0][0]<=0 and b.plot.viewRange()[0][1]>=3
    w.mode.setValue(1)
    assert actions['保存绘图方案'].isVisible()
    w.mode.setValue(0)
    with patch.object(QInputDialog,'getText',return_value=('notes',True)):
        actions['新建 Markdown…'].trigger()
    assert (root/'notes.md').is_file()
    w.tree.setCurrentItem(w.items[path.name])
    w.fields['sample'][1].setText('pending')
    w.queue_meta('sample')
    path.unlink()
    with patch.object(QMessageBox,'warning',return_value=QMessageBox.Discard):
        w.rescan()
    assert not w.meta_rows and not w.pending_meta and path.name not in w.items
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Yes):
        assert w.close()
