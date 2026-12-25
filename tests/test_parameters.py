"""Temporary-project comparison, shared snapshots, rendering, undo and persistence."""
import csv
import json
import sys
import numpy as np
from unittest.mock import patch
from unittest import TestCase
from PySide6.QtWidgets import QApplication,QFileDialog,QInputDialog
from PySide6.QtCore import Qt,QTimer
from tests.test_plot_panels import exercise
from labcraft import fit_models as fm, parameter_data as pd, workspace_recipe as wr
from labcraft.parameter_actions import Mapping,Records
from labcraft.ui_language import ui_text as tr
from labcraft.workspace_export import export,Options,preview_image


def sample(w,root):
    w.setAttribute(Qt.WA_DeleteOnClose)
    for key in ('b.csv','c.csv'): (root/key).write_bytes((root/'x.csv').read_bytes())
    w.rescan(force=True)
    for key,pol,x,a,center,e in [('x.csv','SSP',.01,.35,2850,.02),('b.csv','PPP',.01,0,0,0),
                                  ('c.csv','SSP',.02,.42,2852,None)]:
        w.cat.update([w.cat.files[key]],dict(pol=pol,concentration=f'{x} M'))
        w.cat.save_fit(key,dict(name='test',model=fm.MODEL,x=0,y=1,values=[0,0,a,center,3 if a else 0],
                              held=[False,False,not a,not a,not a],errors=[None,None,e,None,None]))
    d=Records(w,['x.csv','b.csv','c.csv'],None,{})
    d.accept()
    return d.data


def check(w,root):
    data=sample(w,root)
    board=w.board
    actions=board.parameters
    board.regrid(2,2)
    raw,key,amp,center=list(board.frames)
    assert actions.open_table('a',data,key)
    table=board.frames[key].content
    assert table.model.rowCount()==3
    table.errors.setCurrentIndex(2)
    table.sort(table.model.cols.index('meta.concentration'))
    assert table.model.rows==[0,1,2]
    table.toggle('flip')
    assert table.model.columnCount()==3
    table.toggle('flip')
    table.state.update(columns=['meta.pol'],hidden=['c.0','c.1','p.1.Γ'])
    table.rebuild()
    assert table.matrix()[2][1:3]==['0','0']
    assert table.matrix()[3][2]==''
    with patch('labcraft.parameter_table.QMenu') as menu:
        table.options()
        menu_actions=dict(args for args,_ in menu.return_value.addAction.call_args_list)

    vertical=tr('竖排（每条拟合记录一列）')
    horizontal=tr('横排（每条拟合记录一行）')

    def export_direction(action,filename,direction):
        destination=root.parent/filename
        with patch.object(QInputDialog,'getItem',return_value=(direction,True)) as choose, \
             patch.object(QFileDialog,'getSaveFileName',return_value=(str(destination),'CSV')):
            action()
        assert choose.call_args.args[3:]==([vertical,horizontal],0,False)
        with destination.open(encoding='utf-8-sig',newline='') as stream:
            return list(csv.reader(stream))

    for mode,label in [('split','导出 CSV…'),('flags','导出 CSV（含状态）…'),
                       ('combined','导出 CSV（值 ± 误差）…')]:
        action=menu_actions[tr(label)]
        vertical_rows=export_direction(action,f'{mode}-vertical.csv',vertical)
        horizontal_rows=export_direction(action,f'{mode}-horizontal.csv',horizontal)
        assert vertical_rows==[list(column) for column in zip(*horizontal_rows)]
        assert all(len(row)==4 for row in vertical_rows)
        fields={row[0]:row[1:] for row in vertical_rows}
        if mode=='combined':
            assert fields['A1']==['0.35 ± 0.02','0 ± 0','0.42']
            assert not any(name.endswith('_err') for name in fields)
        else:
            assert fields['A1']==['0.35','0','0.42']
            assert fields['A1_err']==['0.02','0','']
        assert ('A1_held' in fields)==('A1_linked' in fields)==(mode=='flags')
        table.toggle('flip')
        assert export_direction(action,f'{mode}-flipped-vertical.csv',vertical)==vertical_rows
        assert export_direction(action,f'{mode}-flipped-horizontal.csv',horizontal)==horizontal_rows
        table.toggle('flip')
        with patch.object(QInputDialog,'getItem',return_value=('',False)), \
             patch.object(QFileDialog,'getSaveFileName') as save:
            action()
            save.assert_not_called()

    table.grid.selectRow(0)
    table.copy(True)
    assert '0.35' in QApplication.clipboard().text()
    table.grid.clearSelection()
    for dest,y,group in [(amp,'p.1.A','meta.pol'),(center,'p.1.ω','')]:
        d=Mapping(w,data,{dest:'plot'},dict(ykeys=[y],group=group))
        assert d.ok.isEnabled() and d.unit=='M',d.note.text()
        assert actions.apply_plot('a',data,dest,d.mappings,d.unit,'left')
        QApplication.processEvents()
    p=board.frames[amp].content
    q=board.frames[center].content
    assert len(p.layers)==2
    assert np.isnan(q.data()[0][2][1])
    assert list(p.data()[0][2])==[.35,.42]
    assert p.data()[1][2][0]==0
    p.layers[0].update(layer_folder='SSP',folder_hidden=True)
    assert len(p.data())==1 and p.data()[0][2][0]==0
    p.layers[0].update(folder_hidden=False,scale=-2.,offset=5.)
    with patch.object(actions,'confirm',return_value=False):
        assert not table.update_rows({1:dict(included=False)})
    assert len(p.layers)==2 and table.data['rows'][1]['included']
    with patch.object(actions,'confirm',return_value=True):
        assert table.update_rows({1:dict(included=False)})
        assert len(p.layers)==1
        assert table.update_rows({1:dict(included=True)})
    assert len(p.layers)==2 and p.layers[0]['scale']==-2.
    assert not p.layers[1].get('layer_folder') and p.layers[1]['scale']==1
    assert table.model.setData(table.model.index(0,0),Qt.Unchecked,Qt.CheckStateRole)
    assert len(p.data()[0][1])==1
    assert table.model.setData(table.model.index(0,0),Qt.Checked,Qt.CheckStateRole)
    assert len(p.data()[0][1])==2
    assert p.data().parameters[0]['error'][0]==.04
    p.draw()
    assert table.update_rows({0:dict(included=False)})
    assert len(p.data()[0][1])==1 and len(q.data()[0][1])==2
    table.search.setText('PPP')
    assert len(table.model.rows)==1 and len(q.data()[0][1])==2
    table.search.clear()
    w.undo()
    assert len(board.frames[amp].content.data()[0][1])==2
    opt=Options(width=390,height=235,dpi=100,font=7)
    assert not preview_image(board,opt)[1]
    for ext in ('svg','pdf','png','jpg'):
        output=root.parent/('page.'+ext)
        export(board,output,opt)
        assert output.stat().st_size>500
    state=json.loads(json.dumps(wr.encode(w)))
    assert state['workspace_version']==2 and len(state['parameter_sets'])==1
    wr.decode(w,state)
    state['parameter_sets']['a']['rows'][0]['values'].pop()
    with TestCase().assertRaises(ValueError): wr.decode(w,state)
    board.replace(key,dict(type='empty'))
    with patch.object(w,'recipe_destination',return_value=('plan',w.cat.recipes)):
        assert w.save()
    plan=w.current_recipe
    old=w.cat.fit_records('x.csv')[0]
    w.cat.change_fit(old)
    w.cat.save_fit('x.csv',dict(old,values=[0,0,10,2800,2]))
    w.load(path=plan)
    assert board.frames[amp].content.data()[0][2][0]==4.3
    with patch.object(actions,'confirm',return_value=True):
        assert actions.refresh('a')
    assert actions.sets['a']['rows'][0]['status']=='missing'
    w.undo()
    assert 'status' not in actions.sets['a']['rows'][0]


def selection(w,root):
    sample(w,root)
    board=w.board
    board.divide('horizontal')
    key=board.active
    def pick():
        d=QApplication.activeModalWidget()
        if isinstance(d,Records):
            d.check(Qt.Checked)
            d.accept()
        elif d: d.reject()
    QTimer.singleShot(0,pick)
    assert board.parameters.start(target=key)
    table=board.frames[key].content
    assert len(table.data['rows'])==3
    assert 'parameter_sets' in board.state()['extra']
    with patch.object(w,'recipe_destination',return_value=('table',w.cat.recipes)):
        assert w.save()
    plan=w.current_recipe
    w.open(root)
    w.load(path=plan)
    table=board.frames[key].content
    assert table.model.rowCount()==3
    assert not w.plot_changed()
    with patch.object(Mapping,'exec',return_value=1):
        table.plot()
    assert w.layers[0]['mapping']['ykey']=='p.1.A'
    assert board.frames[key].content.data is board.parameters.sets[table.sid]


def direct(w,root):
    data=sample(w,root)
    board=w.board
    a=board.parameters
    key=board.active
    w.clear_layers()
    with patch.object(Mapping,'exec',return_value=0):
        assert not a.plot('id',data,key)
    assert not a.sets and not w.layers
    with patch.object(Mapping,'exec',return_value=1):
        assert a.plot('id',data,key,roles=dict(ykeys=['p.1.A','p.1.Γ']))
    assert len(w.layers)==2 and len(board.frames)==1
    d=Mapping(w,data,{key:'plot'},{},w.layers[1])
    d.mode.setCurrentIndex(2)
    d.side.setCurrentIndex(1)
    assert a.apply_plot('id',data,key,d.mappings,d.unit,'right',1)
    assert w.right_views and w.layers[1]['mapping']['mode']=='both'
    assert not w.x.isEnabled() and not w.y.isEnabled()
    assert a.open_table('id',target='horizontal')
    table=board.frames[board.active].content
    table.search.setText('ssp')
    table.toggle('flip')
    board.replace(key,dict(type='empty'))
    board.activate(table.key)
    state=wr.encode(w)
    assert state['workspace_version']==2 and state['panels'][board.active]['view']['flip']
    board.restore_state(wr.decode(w,json.loads(json.dumps(state))))
    assert board.frames[board.active].content.model.columnCount()==2
    assert a.open_table('id',a.sets['id'],key)
    assert board.frames[key].content.model.rowCount()==3
    assert board.frames[key].content.data is a.sets['id']
    assert board.frames[key].content.update_rows({0:dict(included=False)})
    for frame in board.frames.values(): assert not frame.content.data['rows'][0]['included']
    board.replace(key,dict(type='empty'))
    board.replace(next(k for k in board.frames if k!=key),dict(type='empty'))
    assert wr.encode(w)['workspace_version']==1
    w.undo()
    assert wr.encode(w)['workspace_version']==2


if __name__=='__main__':
    errors=[]
    sys.excepthook=lambda *args:(errors.append(args),sys.__excepthook__(*args))
    exercise(check)
    exercise(direct)
    exercise(selection)
    assert not errors
