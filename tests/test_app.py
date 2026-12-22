import sys
import json
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QInputDialog, QLineEdit,
    QListView, QMenu, QMessageBox, QPlainTextEdit, QSpinBox,
)
# Load the same optional vendor dependencies as the application.
from labcraft.window import Window
import pyqtgraph as pg

from labcraft import plotting as pl
from labcraft.spectra import read
from labcraft.catalog import Catalog
from labcraft.importer import import_one


from unittest.mock import patch
import numpy as np
import tempfile

from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QWheelEvent
def check_fixed(widget,view):
    app.processEvents()
    assert not any(view.mouseEnabled())
    before=view.viewRange()
    vp=widget.viewport()
    p=vp.rect().center()
    wheel=QWheelEvent(p,vp.mapToGlobal(p),QPoint(),QPoint(0,120),Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
    QApplication.sendEvent(vp,wheel)
    QTest.mousePress(vp,Qt.LeftButton,Qt.NoModifier,p)
    QTest.mouseMove(vp,p+QPoint(60,40))
    QTest.mouseRelease(vp,Qt.LeftButton,Qt.NoModifier,p+QPoint(60,40))
    app.processEvents()
    assert np.allclose(view.viewRange(),before)

app=QApplication([])
original={p:p.read_bytes() for p in Path('samples').iterdir()}
from PySide6.QtCore import QSettings
with tempfile.TemporaryDirectory(dir='.') as prefs, tempfile.TemporaryDirectory(dir=".") as d:
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,str(Path(prefs).resolve()))
    w=Window()
    w.setAttribute(Qt.WA_DontShowOnScreen)
    w.show()
    import shutil
    root=Path(d).resolve()/'SFG'
    shutil.copytree('samples',root/'ACN'/'2026-12-14')
    second=root/'Water'
    second.mkdir()
    shutil.copyfile('samples/SFG_1.tsv',second/'SFG_0.csv')
    QTimer.singleShot(20,lambda:app.activeModalWidget().reject())
    assert not w.enter(root) and not (root/Catalog.filename).exists()
    QTimer.singleShot(20,lambda:app.activeModalWidget().accept())
    assert w.enter(root)
    entry=root/Catalog.entry_name
    assert json.loads(entry.read_bytes())=={'project':Catalog.filename}
    entry.unlink()
    config=(root/Catalog.filename).read_bytes()
    with patch.object(QFileDialog,'getExistingDirectory',return_value=str(root)):
        assert w.choose_folder() and entry.is_file()
    for target in (entry,root/Catalog.filename):
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(target),'')):
            assert w.choose() and w.cat.root==root
    entry.write_bytes(b'keep')
    assert w.open(root) and entry.read_bytes()==b'keep'
    assert (root/Catalog.filename).read_bytes()==config
    entry.unlink()
    assert w.open(root)
    def check_tree_footer():
        parent=w.nodes[w.cat.root]
        plans=w.nodes[w.cat.recipes]
        assert parent.child(parent.childCount()-2) is plans
        assert parent.child(parent.childCount()-1) is w.bin_node
        assert not plans.icon(0).isNull() and plans.icon(0).cacheKey()!=parent.icon(0).cacheKey()
    check_tree_footer()
    w.rescan(force=True)
    check_tree_footer()
    def edit_info():
        dlg=app.activeModalWidget()
        fields=dlg.findChildren(QLineEdit)
        fields[0].setText('ACN / Water')
        fields[1].setText('Lab')
        dlg.findChild(QPlainTextEdit).setPlainText('测试')
        dlg.accept()
    QTimer.singleShot(20,edit_info)
    w.project_info()
    w.tree.expandAll()
    assert w.mode.value()==0 and w.browser.gallery.count()==5
    w.browser.pool.waitForDone()
    app.processEvents()
    assert not w.browser.gallery.item(0).icon().isNull()
    if '--preview' in sys.argv: w.grab().save('docs/images/browse.png')
    assert len(w.items)==5
    a=w.items['ACN/2026-12-14/SFG_0.csv']
    b=w.items['Water/SFG_0.csv']
    assert a.text(0)==b.text(0)=='SFG_0.csv'
    assert a.parent().text(0)=='2026-12-14' and b.parent().text(0)=='Water'
    w.tree.setCurrentItem(a)
    assert w.browser.model.rowCount()==301 and not w.layers
    check_fixed(w.browser.plot,w.browser.plot.getViewBox())
    with patch.object(QInputDialog,'getText',return_value=('ACN test',True)):
        w.named_layer('ACN/2026-12-14/SFG_0.csv')
    assert w.mode.value()==1 and w.layers[0]['name']=='ACN test' and w.data()[0][0]=='ACN test'
    w.mode.setValue(0)
    w.tree.setCurrentItem(w.nodes[root])
    assert len(w.layers)==1
    w.clear_layers()
    w.tree.selectAll()
    assert all(w.cat.path(r).is_file() for r in w.selected())
    app.processEvents()
    for r in w.selected(): assert read(w.cat.path(r))[1].shape==(301,3)
    w.add_selected()
    w.y.setCurrentIndex(2)
    assert len(w.plots[0].listDataItems())==5
    from labcraft.palettes import colors_for
    assert w.plots[0].vb.border.color().name()=='#000000'
    assert w.browser.plot.getViewBox().border.color().name()=='#000000'
    original_colors=[l['color'] for l in w.layers]
    def select_scheme():
        dialog=app.activeModalWidget()
        dialog.listing.setCurrentRow(1)
        app.processEvents()
        if '--preview' in sys.argv: dialog.grab().save('docs/images/palette.png')
        dialog.reverse.setChecked(True)
        dialog.accept()
    QTimer.singleShot(50,select_scheme)
    w.choose_palette()
    assert [l['color'] for l in w.layers]==colors_for('深蓝 → 浅蓝',5,True)
    assert [d[3] for d in w.data()]==[l['color'] for l in w.layers]
    w.undo()
    assert [l['color'] for l in w.layers]==original_colors
    w.stack.item(1).setCheckState(0,Qt.Unchecked)
    def visible_palette():
        dialog=app.activeModalWidget()
        dialog.visible_only.setChecked(True)
        dialog.listing.setCurrentRow(2)
        dialog.accept()
    QTimer.singleShot(40,visible_palette)
    w.choose_palette()
    assert w.layers[1]['color']==original_colors[1]
    assert [l['color'] for l in w.layers if l['visible']]==colors_for('深红 → 浅红',4)
    w.undo()
    w.undo()
    assert all(l['visible'] for l in w.layers)
    w.cfg.update(mode='左右并排',xr='2820,3040')
    w.draw()
    assert len(w.plots)==5
    w.cfg.update(mode='叠加')
    def check_intensities():
        for i,layer in enumerate(w.layers):
            raw=read(root/layer['id'])[1][:,layer['y']]
            np.testing.assert_allclose(w.data()[i][2],raw)
    check_intensities()
    for ext in ['png','svg']:
        path=Path(d)/('figure.'+ext)
        pl.export(path,w.data(),w.cfg)
        assert path.stat().st_size>1000
    from unittest.mock import patch
    recipes=root/'PlotPlans'
    assert recipes.is_dir()
    with patch.object(w,'recipe_destination',return_value=None):
        assert w.save() is None and not list(recipes.glob('*.json'))
    with patch.object(w,'recipe_destination',return_value=('光谱比较',recipes)):
        saved=w.save()
    assert w.recipe_items[saved].text(0)=='光谱比较'
    assert w.recipe_items[saved].parent()==w.nodes[recipes]
    w.layers[0]['width']=2.6
    assert w.save()==saved and len(w.recipe_items)==1
    assert json.loads(saved.read_text(encoding='utf8'))['layers'][0]['width']==2.6
    assert saved.parent==recipes and saved.is_file()
    legacy=json.loads(saved.read_text(encoding='utf8'))
    assert 'norm' not in legacy['cfg']
    legacy['cfg'].update(norm=True,mode='堆叠',step='2')
    saved.write_text(json.dumps(legacy),encoding='utf8')
    w.load(path=saved)
    assert 'norm' not in w.cfg
    check_intensities()
    recipe=str(saved)
    before_save=saved.read_bytes()
    with patch.object(w,'recipe_destination',return_value=(saved.stem,recipes)):
        duplicate=w.save(named=True)
    w.tree.setCurrentItem(w.recipe_items[duplicate])
    with patch.object(QInputDialog,'getText',return_value=('光谱比较',True)),patch.object(w,'warn') as warning:
        QTest.keyClick(w.tree,Qt.Key_F2)
        assert warning.called and duplicate.is_file()
    with patch.object(QInputDialog,'getText',return_value=('新名称.json',True)):
        QTest.keyClick(w.tree,Qt.Key_F2)
    renamed=recipes/'新名称.json'
    assert w.current_recipe==renamed and renamed in w.recipe_items and not duplicate.exists()
    assert w.save()==renamed
    w.undo()
    w.undo()
    assert w.current_recipe==duplicate and duplicate.exists() and not renamed.exists()
    assert duplicate.stem==saved.stem+'_2' and saved.read_bytes()==before_save
    group=recipes/'ACN'
    sub=group/'SSP'
    sub.mkdir(parents=True)
    w.rescan()
    w.tree.setCurrentItem(w.nodes[sub])
    def save_nested():
        dlg=app.activeModalWidget()
        dlg.findChild(QLineEdit).setText('光谱比较')
        dlg.accept()
    QTimer.singleShot(30,save_nested)
    nested=w.save(named=True)
    assert nested==sub/saved.name and w.recipe_items[nested].parent()==w.nodes[sub]
    assert w.tree.mimeData([w.recipe_items[nested]]).hasUrls()
    with patch.object(w,'warn') as warning:
        w.move_files([nested],recipes)
        assert warning.called and nested.exists()
    w.move_files([nested],group)
    moved_plot=group/saved.name
    assert w.current_recipe==moved_plot and w.save()==moved_plot
    w.undo()
    w.undo()
    assert nested.exists() and w.current_recipe==nested
    w.tree.setCurrentItem(w.nodes[group])
    with patch.object(QInputDialog,'getText',return_value=('ACN2',True)): w.rename_item()
    assert w.current_recipe==recipes/'ACN2'/'SSP'/saved.name
    w.undo()
    w.search.setText('SSP 光谱比较')
    assert not w.nodes[sub].isHidden() and not w.recipe_items[nested].isHidden()
    w.search.clear()
    w.load(path=nested)
    assert w.current_recipe==nested and w.save()==nested
    a=w.items['ACN/2026-12-14/SFG_0.csv']
    b=w.items['Water/SFG_0.csv']
    w.cfg.update(mode='左右并排')
    w.tree.clearSelection()
    w.tree.itemDoubleClicked.emit(w.recipe_items[Path(recipe)],0)
    assert w.current_recipe==Path(recipe)
    assert len(w.layers)==5 and w.cfg['mode']=='叠加'
    w.tree.selectAll()
    from PySide6.QtTest import QTest
    assert all(w.form.isRowVisible(w.fields[k][0])==(k in w.basic) for k in w.fields)
    w.field_actions['date'][0].trigger()
    w.field_actions['conditions'][0].trigger()
    assert w.form.isRowVisible(w.fields['conditions'][0])
    for key,value in dict(sample='ACN',date='2026-12-14',conditions='pH 7').items():
        QTest.keyClicks(w.fields[key][1],value)
    kind=w.fields['kind'][0]
    kind.setCurrentIndex(0)
    kind.activated.emit(0)
    pol=w.fields['pol'][0]
    pol.setCurrentIndex(1)
    pol.activated.emit(1)
    QTest.qWait(600)
    assert not w.pending_meta
    assert all(json.loads(r['meta'])['conditions']=='pH 7' for r in w.selected())
    w.tree.setCurrentItem(a)
    assert w.info.text()==a.text(0)
    assert all(w.form.isRowVisible(w.fields[k][0]) for k in ('pol','sample','date','conditions'))
    assert not w.field_actions['conditions'][0].isEnabled()
    assert w.fields['conditions'][1].text()=='pH 7'
    w.field_actions['temp'][0].trigger()
    QTest.keyClicks(w.fields['temp'][1],'25 C')
    w.tree.setCurrentItem(b)
    assert 'temp' not in json.loads(w.selected()[0]['meta'])
    assert json.loads(w.cat.files['ACN/2026-12-14/SFG_0.csv']['meta'])['temp']=='25 C'
    w.fields['date'][1].selectAll()
    QTest.keyClicks(w.fields['date'][1],'2026-02-30')
    assert not w.flush_meta()
    w.fields['date'][1].selectAll()
    QTest.keyClicks(w.fields['date'][1],'2026-12-14')
    w.open(root)
    w.search.setText('acn ssp 2026-12')
    assert sum(not i.isHidden() for i in w.items.values())==5
    w.search.clear()
    w.tree.expandAll()
    w.tree.setCurrentItem(w.items['ACN/2026-12-14/SFG_0.csv'])
    assert w.form.isRowVisible(w.fields['temp'][0]) and w.fields['temp'][1].text()=='25 C'
    assert w.form.isRowVisible(w.fields['conditions'][0])
    w.add_selected()
    w.tree.setCurrentItem(w.items['Water/SFG_0.csv'])
    class CanvasDrop:
        def source(self): return w.tree
        def mimeData(self): return w.tree.mimeData(w.tree.selectedItems())
        def acceptProposedAction(self): pass
    w.graph.dropEvent(CanvasDrop())
    assert len(set(c[0] for c in w.data()))==2
    w.layoutMode.setCurrentIndex(0)
    assert len(w.data())==2 and len(w.plots[0].listDataItems())==2
    w.y.setCurrentIndex(1)
    app.processEvents()
    assert 'SSP' in w.data()[0][0]
    g=w.guides
    g.add('x')
    g.value.setText('2920.25')
    g.coordinate()
    g.add('y')
    g.value.setText('0.5')
    g.coordinate()
    g.lock.setChecked(True)
    assert len(g.lines)==2 and not g.lines[1][2].movable
    app.processEvents()
    w.stack.setCurrentRow(1)
    w.sideBox.setCurrentIndex(1)
    w.transform['scale'].setText('100')
    w.set_style()
    w.axes['y2'].setText('Signal')
    w.axes['y2u'].setText('counts')
    w.axis_changed()
    for k,pair in [('y',('-0.1','1.2')),('y2',('-20','160'))]:
        for field,value in zip(w.ranges[k],pair): field.setText(value)
    w.set_ranges()
    w.tabs.setCurrentIndex(0)
    app.processEvents()
    plot=w.plots[0]
    assert len(w.right_views)==1 and len(w.curve_items)==2
    assert np.allclose(plot.vb.viewRange()[1],[-.1,1.2])
    assert np.allclose(w.right_views[plot].viewRange()[1],[-20,160])
    assert np.allclose(plot.vb.viewRange()[0],w.right_views[plot].viewRange()[0],atol=1)
    assert max(w.data()[1][2])>90
    assert not any(w.right_views[plot].mouseEnabled())
    check_fixed(w.graph,plot.vb)
    legend=w.legend_panel
    w.tabs.setCurrentWidget(legend)
    legend.checks['file'].setChecked(False)
    legend.checks['temp'].setChecked(True)
    legend.position.setCurrentIndex(1)
    assert [r[0] for r in w.data()]==['ACN · SSP · 25 C · [L]','ACN · SSP · [R]']
    assert len(w.plots[0].legend.items)==2
    legend.enabled.setChecked(False)
    assert w.plots[0].legend is None and len(w.curve_items)==2
    legend.enabled.setChecked(True)
    legend.prefix.setChecked(True)
    assert '样品 ACN' in w.data()[0][0]
    legend.prefix.setChecked(False)
    w.axes['title'].setText('ACN | SFG spectra')
    w.axis_changed()
    legend.header.setText('Polarization series')
    legend.set_header()
    assert w.chart_title.isVisible() and w.plots[0].legend.heading
    def enter_note():
        dlg=app.activeModalWidget()
        dlg.content.setPlainText('Peak region')
        dlg.accept()
    QTimer.singleShot(30,enter_note)
    g.add_text()
    app.processEvents()
    assert len(g.notes)==1
    note=g.notes[0]
    point=w.graph.mapFromScene(note.mapToScene(note.boundingRect().center()))
    vp=w.graph.viewport()
    QTest.mousePress(vp,Qt.LeftButton,Qt.NoModifier,point)
    QTest.mouseMove(vp,point+QPoint(80,70))
    QTest.mouseRelease(vp,Qt.LeftButton,Qt.NoModifier,point+QPoint(80,70))
    assert g.items[-1]['x']>.5, g.items[-1]
    w.undo()
    assert g.items[-1]['x']==.5
    g.list.setCurrentRow(2)
    g.list.item(2).setCheckState(Qt.Unchecked)
    assert not g.notes
    g.list.item(2).setCheckState(Qt.Checked)
    g.items[2].update(x=.72,y=.36)
    g.paint_lines()
    app.processEvents()
    if '--preview' in sys.argv: w.grab().save('docs/images/preview.png')
    pl.export(root.parent/'legend.svg',w.data(),w.cfg)
    svg=(root.parent/'legend.svg').read_text(encoding='utf8')
    assert 'ACN · SSP · 25 C · [L]' in svg and 'SFG_0.csv' not in svg
    assert all(text in svg for text in ['ACN | SFG spectra','Polarization series','Peak region'])
    with patch.object(w,'recipe_destination',return_value=('Annotations',recipes)):
        annotated=w.save(named=True)
    assert annotated.is_file()
    g.remove()
    legend.reset()
    w.axes['title'].clear()
    w.axis_changed()
    w.load(path=annotated)
    assert w.axes['title'].text()=='ACN | SFG spectra'
    assert legend.header.text()=='Polarization series'
    assert len(g.notes)==1 and g.items[2]['x']==.72
    w.layoutMode.setCurrentIndex(1)
    g.items[2]['panel']=1
    g.paint_lines()
    assert len(g.notes)==1 and g.notes[0].view is w.plots[1].vb
    pl.export(root.parent/'notes.svg',w.data(),w.cfg)
    note_svg=(root.parent/'notes.svg').read_text(encoding='utf8')
    assert note_svg.count('Peak region')==1 and note_svg.count('ACN | SFG spectra')==1
    w.layoutMode.setCurrentIndex(0)
    g.list.setCurrentRow(2)
    g.remove()
    w.axes['title'].clear()
    w.axis_changed()
    legend.reset()
    w.tabs.setCurrentIndex(0)
    pl.export(root.parent/'dual.svg',w.data(),w.cfg)
    assert 'Signal (counts)' in (root.parent/'dual.svg').read_text(encoding='utf8')
    w.stack.item(0).setCheckState(0,Qt.Unchecked)
    assert w.plots[0].right_only and not w.right_views
    w.stack.item(0).setCheckState(0,Qt.Checked)
    w.stack.item(1).setCheckState(0,Qt.Unchecked)
    assert not w.right_views and not w.plots[0].getAxis('right').isVisible()
    w.stack.item(1).setCheckState(0,Qt.Checked)
    w.stack.setCurrentRow(1)
    assert [w.layoutMode.itemText(i) for i in range(3)]==['叠加','上下并排','左右并排']
    for index,filename in [(1,'vertical'),(2,'horizontal')]:
        w.layoutMode.setCurrentIndex(index)
        app.processEvents()
        a1,a2=w.plots
        assert not (a1 if index==1 else a2).getAxis('bottom' if index==1 else 'left').isVisible()
        assert a2.divider.pen().widthF()>=2
        assert np.allclose(a1.viewRange()[index-1],a2.viewRange()[index-1],atol=.01)
        if '--preview' in sys.argv: w.grab().save('docs/images/'+filename+'.png')
        pl.export(root.parent/(filename+'.svg'),w.data(),w.cfg)
    assert len(g.lines)==4
    line=g.lines[0][2]
    line.moving=True
    line.setValue(2921.125)
    line.moving=False
    assert g.lines[2][2].value()==2921.125 and g.items[0]['value']==2921.125
    g.list.item(1).setCheckState(Qt.Unchecked)
    assert len(g.lines)==2
    pl.export(root.parent/'guides.svg',w.data(),w.cfg)
    svg=(root.parent/'guides.svg').read_text(encoding='utf8')
    assert '#9751ac' in svg and '#167b70' not in svg and '2921.125' in svg
    w.layoutMode.setCurrentIndex(0)
    w.stack.setFocus()
    from PySide6.QtTest import QTest
    QTest.keyClick(w.stack,Qt.Key_Delete)
    assert (root/'Water/SFG_0.csv').is_file()
    assert len(w.data())==1
    w.fit()
    app.processEvents()
    assert all(p.read_bytes()==b for p,b in original.items())
    assert (root/Catalog.entry_name).is_file()
    assert len([f for f in root.rglob('*') if f!=root/Catalog.entry_name and '.labcraft' not in f.parts and not f.name.endswith('.labmeta.json')])==15  # includes nested and annotated plots
    from PySide6.QtTest import QTest
    for i in [10,2]: shutil.copyfile('samples/SFG_0.csv',second/f'scan{i}.csv')
    QTest.qWait(1250)
    assert len(w.items)==7
    assert w.nodes[second].child(0).text(0)=='scan2.csv'
    assert len(w.selected())==1
    w.search.setText('water scan10')
    assert sum(not i.isHidden() for i in w.items.values())==1
    moved=Path(d).resolve()/'移动后'
    shutil.copytree(root,moved)
    assert w.open(moved)
    check_tree_footer()
    recipe=str(moved/'PlotPlans'/saved.name)
    assert w.cat.info['owner']=='Lab'
    assert json.loads(w.cat.files['Water/SFG_0.csv']['meta'])['sample']=='ACN'
    w.tree.itemDoubleClicked.emit(w.recipe_items[Path(recipe)],0)
    assert w.current_recipe==Path(recipe)
    assert len(w.layers)==5
    try: Catalog(moved,{'name':'覆盖'})
    except FileExistsError: pass
    else: raise AssertionError('project overwritten')
    source=Path(d).resolve()/'外部光谱'
    source.mkdir()
    asc=source/'波数.asc'
    asc.write_bytes('波数\t强度\t参考\n3000\t-1.2345678901234567D-05\t.58\n2999\t0\t1\n'.encode('gb18030'))
    inputs=[asc,Path('samples/SFG_2.dat'),Path('samples/SFG_3.txt'),Path('samples/SFG_1.tsv'),Path('samples/SFG_0.csv')]
    before=[p.read_bytes() for p in inputs]
    QTimer.singleShot(30,lambda:app.activeModalWidget().accept())
    w.import_data(inputs)
    csv_path=moved/'波数.csv'
    assert csv_path.read_bytes().splitlines()[0]==b'3000,-1.2345678901234567E-05,.58'
    assert w.tree.mimeData(w.tree.selectedItems()).urls()[0].toLocalFile()==csv_path.as_posix()
    import numpy as np
    for p in inputs[1:]:
        assert np.array_equal(read(p)[1],read(moved/(p.stem+'.csv'))[1])
    assert import_one(asc,moved,moved,True).name=='波数_2.csv'
    assert (moved/'波数_2.csv').read_text(encoding='utf8').startswith('波数,强度,参考')
    assert csv_path.read_bytes().startswith(b'3000,')
    QTimer.singleShot(30,lambda:app.activeModalWidget().accept())
    w.import_data([source])
    assert (moved/source.name/'波数.csv').is_file()
    assert before==[p.read_bytes() for p in inputs]
    bad=source/'bad.asc'
    bad.write_text('1 2 3\n2 3\n')
    try: import_one(bad,moved,moved)
    except ValueError: pass
    else: raise AssertionError('invalid shape')
    assert not (moved/'bad.csv').exists()
    assert '打开项目' not in [a.text() for a in w.bar.actions()]
    w.tree.setCurrentItem(w.nodes[moved])
    with patch.object(QInputDialog,'getText',return_value=('整理',True)): w.new_folder()
    dest=moved/'整理'
    assert dest.is_dir()
    with patch.object(QInputDialog,'getText',return_value=('重复测量',True)): w.new_folder()
    dest=dest/'重复测量'
    assert dest.is_dir()
    old=['Water/SFG_0.csv','ACN/2026-12-14/SFG_1.tsv']
    w.clear_layers()
    w.restore(old,True)
    w.inspect()
    w.add_selected()
    with patch.object(w,'recipe_destination',return_value=('跟踪移动',w.cat.recipes/'ACN'/'SSP')):
        move_recipe=w.save(named=True)
    expected=[(moved/k).read_bytes() for k in old]
    class Drop:
        def source(self): return w.tree
        def mimeData(self): return w.tree.mimeData(w.tree.selectedItems())
        def position(self): return w.tree.visualItemRect(w.nodes[dest]).center().toPointF()
        def acceptProposedAction(self): pass
    branch=moved/'ACN'
    assert not w.nodes[moved].flags() & Qt.ItemIsDragEnabled
    assert w.nodes[branch].flags() & Qt.ItemIsDragEnabled
    with patch.object(w,'warn') as warning:
        w.move_files([branch],branch/'2026-12-14')
        warning.assert_called_once()
    uid=w.cat.identities([old[1]])[old[1]]
    w.tree.setCurrentItem(w.nodes[branch])
    w.items[old[1]].setSelected(True)
    w.tree.expandAll()
    w.tree.scrollToItem(w.nodes[dest])
    app.processEvents()
    assert not Drop().mimeData().hasUrls()
    w.tree.dropEvent(Drop())
    new_key=(dest/old[1]).relative_to(moved).as_posix()
    assert not branch.exists() and (dest/old[1]).read_bytes()==expected[1]
    assert w.cat.identities([new_key])[new_key]==uid
    assert new_key in [layer['id'] for layer in w.layers]
    assert w.tree.currentItem()==w.nodes[dest/'ACN']
    w.undo()
    assert (moved/old[1]).is_file() and not (dest/'ACN').exists()
    assert w.cat.identities([old[1]])[old[1]]==uid
    w.restore(old,True)
    w.tree.expandAll()
    w.tree.scrollToItem(w.nodes[dest])
    app.processEvents()
    w.tree.dropEvent(Drop())
    assert [ (dest/Path(k).name).read_bytes() for k in old ]==expected
    assert all(not (moved/k).exists() for k in old)
    assert len(w.selected())==len(w.layers)==2
    assert all(json.loads(r['meta'])['sample']=='ACN' for r in w.selected())
    assert w.open(moved)
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(move_recipe),'')): w.load()
    assert len(w.layers)==2 and all(w.cat.path(r).parent==dest for r in w.compared())
    conflict=['SFG_2.csv','SFG_0.csv']
    try: w.cat.move(conflict,dest)
    except FileExistsError: pass
    else: raise AssertionError('collision')
    assert all((moved/k).is_file() for k in conflict)
    assert (dest/'SFG_0.csv').read_bytes()==expected[0]
    w.stack.setCurrentRow(0)
    w.widthBox.setValue(3.4)
    w.styleBox.setCurrentIndex(1)
    with patch.object(QColorDialog,'getColor',return_value=QColor('#a52061')): w.choose_color()
    w.ranges['x'][0].setText('2800')
    w.ranges['x'][1].setText('3050')
    w.set_ranges()
    w.shift(1)
    w.stack.item(0).setCheckState(0,Qt.Unchecked)
    assert len(w.data())==1 and w.data()[0][3:6]==('#a52061','--',3.4)
    pl.export(moved/'visible.svg',w.data(),w.cfg)
    svg=(moved/'visible.svg').read_text(encoding='utf8')
    assert '#a52061' in svg and 'stroke-dasharray' in svg
    g.add('x')
    g.value.setText('2990.375')
    g.coordinate()
    g.add('y')
    g.remove()
    assert len(g.items)==1
    w.stack.setCurrentRow(1)
    w.sideBox.setCurrentIndex(1)
    w.legend_panel.checks['date'].setChecked(True)
    snapshot=w.save()
    w.legend_panel.reset()
    g.remove()
    w.clear_layers()
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(snapshot),'')): w.load()
    assert w.legend_panel.checks['date'].isChecked() and '2026-12-14' in w.data()[0][0]
    assert w.layers[1]['side']=='right' and w.plots[0].right_only
    assert g.items[0]['value']==2990.375 and len(g.lines)==1
    assert w.cfg['xr']=='2800,3050' and len(w.layers)==2 and len(w.data())==1
    assert w.data()[0][3:6]==('#a52061','--',3.4)
    w.tree.setCurrentItem(w.nodes[dest])
    with patch.object(QInputDialog,'getText',return_value=('Renamed',True)): w.rename_item()
    new=dest.parent/'Renamed'
    assert new.is_dir() and len(w.compared())==1
    w.tree.setCurrentItem(w.items[(new/'SFG_0.csv').relative_to(moved).as_posix()])
    with patch.object(QInputDialog,'getText',return_value=('test',True)): QTest.keyClick(w.tree,Qt.Key_F2)
    assert (new/'test.csv').read_bytes()==expected[0]
    w.tree.setCurrentItem(w.nodes[new])
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes): QTest.keyClick(w.tree,Qt.Key_Delete)
    assert not new.exists() and not w.layers
    assert len(w.bin_items)==2
    w.tree.setCurrentItem(next(iter(w.bin_items.values())))
    assert w.mode.value()==0 and w.browser.model.rowCount()==301
    w.mode.setValue(1)
    assert w.mode.value()==0
    for key in list(w.bin_items): w.restore_file(key)
    assert not w.bin_items
    assert (new/'test.csv').read_bytes()==expected[0]
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(snapshot),'')): w.load()
    assert len(w.data())==1 and len(w.layers)==2
    assert w.steps==w.max_layers==10
    assert not any(a.text()=='峰值归一化' for a in w.bar.actions())
    def configure_limits():
        dlg=app.activeModalWidget()
        fields=dlg.findChildren(QSpinBox)
        for field in fields:
            if field.objectName()!='thumbnailLimit': field.setValue(2)
        dlg.accept()
    QTimer.singleShot(40,configure_limits)
    w.preferences()
    assert w.steps==w.max_layers==2
    assert w.settings.value('history/steps',type=int)==2
    w.add_layers([w.layers[0]['id']])
    assert len(w.layers)==2
    w.history.clear()
    original_mode=w.layoutMode.currentIndex()
    w.layoutMode.setCurrentIndex((original_mode+1)%3)
    assert w.layoutMode.currentIndex()!=original_mode
    w.undo_action.trigger()
    assert w.layoutMode.currentIndex()==original_mode
    w.stack.setCurrentRow(1)
    before_side=w.layers[1]['side']
    w.sideBox.setCurrentIndex(0)
    assert w.layers[1]['side']=='left'
    w.undo()
    assert w.layers[1]['side']==before_side=='right'
    check_fixed(w.graph,w.plots[0].vb)
    def edit_limits():
        w.ranges['x'][0].setText('2850')
        w.ranges['x'][1].setText('2990')
        w.set_ranges()
    QTimer.singleShot(30,edit_limits)
    w.edit_ranges()
    assert w.cfg['xr']=='2850,2990'
    w.undo()
    assert w.cfg['xr']=='2800,3050'
    for i in range(3): w.guides.add('x')
    assert len(w.history)==2
    w.undo()
    w.undo()
    assert len(w.guides.items)==2
    w.tree.setCurrentItem(w.items[(new/'test.csv').relative_to(moved).as_posix()])
    old_sample=w.fields['sample'][1].text()
    QTest.keyClicks(w.fields['sample'][1],'extra')
    w.undo()
    assert w.fields['sample'][1].text()==old_sample
    with patch.object(QInputDialog,'getText',return_value=('changed',True)): w.rename_item()
    assert (new/'changed.csv').exists()
    w.undo()
    assert (new/'test.csv').exists()
    w.tree.setCurrentItem(w.nodes[new])
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes): w.delete_items()
    assert not new.exists()
    w.undo()
    assert new.exists() and len(w.layers)==2
    with patch.object(w,'recipe_destination',return_value=('undo',w.cat.recipes)): path=w.save(named=True)
    assert path.exists()
    w.save()
    w.undo()
    w.undo()
    assert not path.exists()
    w.bin_limit=1
    for name in ['SFG_2.csv','SFG_0.csv']:
        w.tree.setCurrentItem(w.items[name])
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes): w.delete_items()
    assert len(w.bin_items)==1 and list(w.recycled.values())==['SFG_0.csv']
    assert w.open(moved)
    assert len(w.bin_items)==1
    key=next(iter(w.bin_items))
    w.tree.setCurrentItem(w.bin_items[key])
    assert not w.layers and w.browser.model.rowCount()==301
    conflict=moved/'SFG_0.csv'
    conflict.write_bytes(b'1,2')
    with patch.object(w,'warn') as warn:
        w.restore_file(key)
        assert warn.called and conflict.read_bytes()==b'1,2' and (moved/key).is_file()
    conflict.rename(moved/'other.csv')
    w.restore_file(key)
    assert not w.bin_items and (moved/'SFG_0.csv').is_file()
    extra=moved/'Gallery'
    extra.mkdir()
    for i in range(19): shutil.copyfile('samples/SFG_0.csv',extra/f'spectrum_{i}.csv')
    for source in extra.glob('*.csv'): w.cat.register(source)
    w.rescan()
    browser=w.browser
    gallery=browser.gallery
    w.tree.setCurrentItem(w.nodes[extra])
    browser.pool.waitForDone()
    app.processEvents()
    assert gallery.count()==15 and browser.more is gallery.item(14)
    assert all(not gallery.item(i).icon().isNull() for i in range(14))
    def mouse(item,double=False):
        gallery.scrollToItem(item)
        app.processEvents()
        pos=gallery.visualItemRect(item).center()
        fn=QTest.mouseDClick if double else QTest.mouseClick
        fn(gallery.viewport(),Qt.LeftButton,Qt.NoModifier,pos)
        app.processEvents()
    mouse(gallery.item(0))
    assert browser.pages.currentWidget()==gallery and not w.layers
    assert w.meta_rows[0]['id']=='Gallery/spectrum_0.csv'
    assert w.info.text()=='spectrum_0.csv'
    assert w.form.isRowVisible(w.fields['sample'][0]) and not w.form.isRowVisible(w.fields['pol'][0])
    QTest.keyClicks(w.fields['sample'][1],'Water')
    mouse(gallery.item(1))
    assert w.fields['sample'][1].text()==''
    mouse(gallery.item(0))
    assert w.fields['sample'][1].text()=='Water'
    mouse(gallery.item(0),True)
    assert browser.pages.currentWidget()==browser.details and not w.layers
    browser.back.click()
    assert browser.pages.currentWidget()==gallery and gallery.currentRow()==0
    if '--preview' in sys.argv:
        w.resize(1690,1060)
        app.processEvents()
        mouse(gallery.item(0))
        w.grab().save('docs/images/browse.png')
    mouse(gallery.item(14))
    browser.pool.waitForDone()
    app.processEvents()
    assert gallery.count()==19 and not browser.more
    assert all(not gallery.item(i).icon().isNull() for i in range(19))
    key=gallery.item(16).data(Qt.UserRole)
    browser.analyze(key)
    assert w.mode.value()==1 and w.layers[-1]['id']==key
    w.mode.setValue(0)
    w.tree.setCurrentItem(w.nodes[moved])
    browser.locate(key)
    assert gallery.currentRow()==16
    browser.locate('Gallery/spectrum_0.csv')
    assert browser.gallery_title=='Gallery' and gallery.currentRow()==0
    from labcraft.processing import CleanDialog, Document, detect, replace
    for sep in ['\t',';','  ',',']:
        raw_line=('  1'+sep+'99'+sep+'5\r\n').encode()
        prefix='# 光谱\r\n'.encode('gb18030')
        assert Document(prefix+raw_line).changed(1,[0],[4])==prefix+raw_line.replace(b'99',b'4.0')
    x=np.arange(5)
    for y in ([10,10,30,10,10],[-1,-1,30,-1,-1]):
        assert not detect(x,np.array(y),0,4,5,3)[0].size
    for value in [0,2,-5]:
        indices,means=detect(x,np.array([12,12,value,12,12]),0,4,5,3)
        assert indices.tolist()==[2] and means.tolist()==[12]
    assert not detect(x,np.array([12,12,4,12,12]),0,4,5,3)[0].size
    assert detect(x,np.array([0,0,-9,0,0]),0,4,5,3)[0].tolist()==[2]
    assert detect(x,np.array([10,10,1000,10,10]),0,4,5,3)[0].tolist()==[2]
    from labcraft.processing import local_detect
    for base in (1000.,-100.,0.):
        baseline=np.array([1,0,-1,1,0,-35,1,0,-1,1,0])+base
        ii,yy=local_detect(np.arange(11),baseline,0,10,11,3,'low')
        assert ii.tolist()==[5] and np.isclose(yy[0],base+.2)
    assert not local_detect(x,x,0,4,5,3)[0].size
    root=w.cat.root
    w.bin_limit=100
    target=root/'trial.csv'
    raw='波数,强度,其他\r\n5,120,2\r\n4,10,2\r\n3,"100",2\r\n2,14,2\r\n1,150,2\r\n'.encode('utf-8-sig')
    target.write_bytes(raw)
    w.cat.register(target)
    w.rescan(force=True)
    w.tree.setCurrentItem(w.items[target.name])
    w.backup_data(target.name)
    backup=root/'[backup]trial.csv'
    assert backup.read_bytes()==raw and backup.name in w.cat.files
    with patch.object(w,'warn') as warning:
        w.backup_data(target.name)
        warning.assert_called_once()
    def select(dialog):
        dialog.show()
        app.processEvents()
        dialog.region.setRegion((2,4))
        assert list(dialog.idx)==[2] and dialog.means[0]==12
        dialog.direction.setCurrentIndex(2)
        assert not dialog.apply.isEnabled()
        dialog.direction.setCurrentIndex(0)
        dialog.lo.setText('3')
        assert not dialog.apply.isEnabled()
        dialog.lo.setText('2')
        assert dialog.apply.isEnabled()
        dialog.compare.setCurrentIndex(2)
        assert not dialog.raw.isVisible() and dialog.corrected.isVisible()
        dialog.compare.setCurrentIndex(1)
        assert dialog.raw.isVisible() and not dialog.corrected.isVisible()
        dialog.multiplier.setValue(12)
        assert not dialog.apply.isEnabled()
        dialog.multiplier.setValue(3)
        assert dialog.apply.isEnabled() and target.read_bytes()==raw

    def cancel_clean():
        dlg=app.activeModalWidget()
        dlg.region.setRegion((2,4))
        dlg.multiplier.setValue(4)
        dlg.reject()
    QTimer.singleShot(50,cancel_clean)
    w.clean_data(target.name)
    assert target.read_bytes()==raw and w.factor!=4
    def confirm_clean():
        dlg=app.activeModalWidget()
        select(dlg)
        dlg.accept()
    QTimer.singleShot(50,confirm_clean)
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes),patch.object(w,'warn',side_effect=AssertionError):
        w.clean_data(target.name)
    assert target.read_bytes()==raw.replace(b'"100"',b'"12.0"')
    assert backup.read_bytes()==raw
    assert read(target)[1][2,1]==12
    w.undo()
    assert target.read_bytes()==raw
    low_raw=raw.replace(b'"100"',b'"1"')
    target.write_bytes(low_raw)
    def confirm_low():
        dlg=app.activeModalWidget()
        dlg.region.setRegion((2,4))
        assert dlg.idx.tolist()==[2] and len(dlg.low_markers.getData()[0])==1
        dlg.direction.setCurrentIndex(1)
        assert not dlg.apply.isEnabled()
        dlg.method.setCurrentIndex(1)
        dlg.direction.setCurrentIndex(2)
        assert dlg.idx.tolist()==[2]
        dlg.method.setCurrentIndex(2)
        app.processEvents()
        point=dlg.graph.getViewBox().mapViewToScene(pg.Point(3,1))
        QTest.mouseClick(dlg.graph.viewport(),Qt.LeftButton,Qt.NoModifier,dlg.graph.mapFromScene(point))
        assert dlg.idx.tolist()==[2]
        dlg.accept()
    QTimer.singleShot(50,confirm_low)
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        w.clean_data(target.name)
    assert target.read_bytes()==low_raw.replace(b'"1"',b'"12.0"')
    w.undo()
    assert target.read_bytes()==low_raw
    target.write_bytes(raw)
    try: replace(target,b'outdated',b'conflict')
    except ValueError: pass
    else: raise AssertionError('external change was overwritten')
    assert target.read_bytes()==raw
    w.undo()
    assert not backup.exists()
    assert w.bin_items
    keep={root/k:(root/k).read_bytes() for k in w.bin_items}
    extras=[root/f'purge{i}.csv' for i in range(3)]
    for path in extras:
        path.write_bytes(raw)
        w.cat.register(path)
    w.rescan(force=True)
    w.rescan(w.cat.manage(extras),force=True)
    keys=[k for k,v in w.recycled.items() if v in [p.name for p in extras]]
    assert len(keys)==3
    w.tree.setCurrentItem(w.bin_items[keys[0]])
    w.bin_items[keys[1]].setSelected(True)
    menu=QMenu()
    w.preview_actions(menu,w.bin_items[keys[0]])
    action=menu.actions()[-1]
    assert '彻底删除' in action.text() and '2' in action.text()
    with patch.object(QMessageBox,'question',return_value=QMessageBox.No) as ask:
        action.trigger()
        assert w.recycled[keys[0]] in ask.call_args.args[2]
    assert all((root/k).exists() for k in keys)
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        action.trigger()
    assert all(not (root/k).exists() for k in keys[:2]) and (root/keys[2]).exists()
    assert w.browser.gallery.selectionMode()==QListView.ExtendedSelection
    menu.clear()
    w.preview_actions(menu,w.bin_items[keys[2]],[keys[2]])
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        menu.actions()[-1].trigger()
    assert not (root/keys[2]).exists() and len(w.bin_items)==len(keep)
    assert all(p.read_bytes()==data for p,data in keep.items())
    unrelated=root/'.trash'/'untracked.txt'
    unrelated.write_bytes(b'keep')
    menu=QMenu()
    w.preview_actions(menu,w.bin_node)
    action=menu.actions()[0]
    assert action.isEnabled() and '清空' in action.text()
    pending={root/key:(root/key).read_bytes() for key in w.bin_items}
    with patch.object(QMessageBox,'question',return_value=QMessageBox.No) as ask:
        action.trigger()
        assert ask.call_args.args[-1]==QMessageBox.No
    assert all(p.read_bytes()==data for p,data in pending.items())
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes),patch.object(w,'warn',side_effect=AssertionError):
        action.trigger()
    assert not w.bin_items and not w.history and not any(p.exists() for p in pending)
    assert unrelated.read_bytes()==b'keep' and target.read_bytes()==raw
    menu.clear()
    w.preview_actions(menu,w.bin_node)
    assert not menu.actions()[0].isEnabled()
    with patch.object(QMessageBox,'exec',return_value=QMessageBox.Discard if w.plot_changed() else QMessageBox.Yes):
        assert w.close()
print('PASS')
