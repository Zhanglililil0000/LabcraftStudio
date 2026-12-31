"""Toolbar actions, independent fit labels and reusable plot settings."""
from copy import deepcopy
import json
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog,QInputDialog,QMessageBox

from labcraft import fit_models as fm
from labcraft.plot_template import TemplateDialog, TEMPLATE_KEYS
from labcraft.spectra import read
from tests.test_plot_panels import exercise


def check(w,root):
    actions={a.text():a for a in w.bar.actions()}
    titles=list(a.text() for a in w.bar.actions())
    assert titles[titles.index('新建 Markdown…')+1]=='新建绘图方案'
    assert not w.clean_tool.isVisible()
    w.mode.setValue(0)
    assert w.clean_tool.isVisible()
    with patch.object(w,'clean_data') as clean:
        w.tree.setCurrentItem(w.nodes[root])
        w.clean_tool.trigger()
        clean.assert_not_called()
        w.tree.setCurrentItem(w.items['x.csv'])
        w.clean_tool.trigger()
        clean.assert_called_once_with('x.csv')
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        actions['新建绘图方案'].trigger()
    assert w.mode.value() and not w.layers and not w.current_recipe
    raw=read(root/'x.csv')[1]
    for i in range(2):
        layer=w.new_layer('x.csv',i)
        record=dict(model=fm.MODEL,values=[0,0,1,1.5+i,.1],x=0,y=1,digest=fm.fingerprint(raw,0,1))
        layer.update(fit=record,name='fit',output='拟合强度')
        w.layers.append(layer)
    w.render_layers(1)
    with patch.object(QInputDialog,'getText',return_value=('  第二组  ',True)):
        QTest.keyClick(w.stack,Qt.Key_F2)
    assert [c[0] for c in w.plot_data()]==['fit','第二组']
    w.undo()
    assert w.layers[1]['name']=='fit'
    with patch.object(QInputDialog,'getText',return_value=('第二组',True)):
        w.stack.rename_layer(1)
    w.cfg.update(xr='1,2',y2r='2,6',legend_fields=['layer'],fonts={'legend':16},spacing={'left':12})
    save=w.bar.widgetForAction(actions['保存绘图方案'])
    with patch.object(w,'recipe_destination',return_value=('results',w.cat.recipes)):
        save.click()
    path=w.current_recipe
    assert path and path.is_file()
    w.load(path=path)
    assert [c[0] for c in w.plot_data()]==['fit','第二组']
    menu=save.menu()
    menu.aboutToShow.emit()
    def capture(dialog):
        assert not dialog.save_button.isEnabled()
        dialog.name.setText('示例')
        assert dialog.save_button.isEnabled() and dialog.selected_keys()==list(TEMPLATE_KEYS)
        return QDialog.Accepted
    with patch.object(TemplateDialog,'exec',capture):
        menu.actions()[0].trigger()
    full=json.loads(w.settings.value('plot/templates'))['示例']
    full.pop('_keys')
    w.board.divide('horizontal',dict(type='plot'))
    w.add_layers(['x.csv'],name='目标')
    before=deepcopy(w.layers)
    w.cfg['legend_header']='旧标题'
    menu.aboutToShow.emit()
    next(a for a in menu.actions() if a.text()=='示例').trigger()
    assert w.layers==before and w.cfg['xr']=='1,2' and w.cfg['y2r']=='2,6'
    assert w.cfg['legend_fields']==['layer'] and 'legend_header' not in w.cfg
    assert w.cfg['fonts']=={'legend':16} and w.current_recipe==path
    assert w.cfg['spacing']=={'left':12}
    w.undo()
    assert not w.cfg['xr'] and w.cfg['legend_header']=='旧标题'
    menu.aboutToShow.emit()
    def partial(dialog):
        dialog.name.setText('示例')
        dialog.select_keys(())
        assert not dialog.save_button.isEnabled()
        dialog.select_keys(dialog.custom)
        assert 'legend_header' in dialog.selected_keys() and 'xr' not in dialog.selected_keys()
        dialog.select_keys(('fonts','xr'))
        return QDialog.Accepted
    with patch.object(TemplateDialog,'exec',partial), \
            patch.object(QMessageBox,'question',return_value=QMessageBox.Yes) as confirm:
        menu.actions()[0].trigger()
        confirm.assert_called_once()
    saved=json.loads(w.settings.value('plot/templates'))['示例']
    assert set(saved['_keys'])=={'fonts','xr'} and 'legend_header' not in saved
    w.cfg.update(xr='1,3',yr='3,6',fonts={'ticks':18},spacing={'top':8},title='保留')
    old=deepcopy(w.cfg)
    menu.aboutToShow.emit()
    next(a for a in menu.actions() if a.text()=='示例').trigger()
    expected=dict(old,xr='')
    expected.pop('fonts')
    assert w.cfg==expected and w.layers==before
    w.undo()
    assert w.cfg==old
    w.apply_template(full)
    assert w.cfg['xr']=='1,2' and w.cfg['fonts']=={'legend':16} and 'legend_header' not in w.cfg
    # A malformed preference must not partially apply or enter undo history.
    previous=deepcopy(w.cfg)
    history=w.history.copy()
    for key,value in [('legend_show','false'),('legend_prefix',[]),('split_residuals','false'),
                      ('spacing',{'top':-1}),('xr','3,1'),('fonts',{'guide':None})]:
        with patch.object(w,'warn') as warn:
            w.apply_template({'_keys':['title',key],'title':'无效',key:value})
            warn.assert_called_once()
        assert w.cfg==previous and w.history==history
    menu.aboutToShow.emit()
    with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
        menu.actions()[-1].menu().actions()[0].trigger()
    menu.aboutToShow.emit()
    assert len(menu.actions())==1


if __name__=='__main__':
    exercise(check)
