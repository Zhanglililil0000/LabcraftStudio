"""Choose fit records, place panels and update all consumers of a comparison together."""
from collections import Counter
from copy import deepcopy
from uuid import uuid4

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QVBoxLayout,QHBoxLayout,QFormLayout,
    QTreeWidget,QTreeWidgetItem,QPushButton,QCheckBox,QLabel,QLineEdit,QComboBox,QSpinBox,
    QListWidget,QListWidgetItem,QMessageBox,QInputDialog)
from . import workspace as ws, parameter_data as pd, plotting as pl
from .parameter_table import labels, META, STATES
from .history import editing
from .ui_language import ui_text as tr


def combo(items,current=None):
    box=QComboBox()
    for key,label in items.items(): box.addItem(tr(label),key)
    if current in items: box.setCurrentIndex(box.findData(current))
    return box


def buttons(dialog,layout):
    bar=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    bar.accepted.connect(dialog.accept)
    bar.rejected.connect(dialog.reject)
    layout.addWidget(bar)
    return bar.button(QDialogButtonBox.Ok)


class Records(QDialog):
    def __init__(self,host,keys,record,sets,existing=None):
        super().__init__(host)
        self.setWindowTitle(tr('对比拟合参数…'))
        self.resize(810,470)
        layout=QVBoxLayout(self)
        form=QFormLayout()
        layout.addLayout(form)
        self.target=combo({'':'新建对比',**{k:f"{i} · {v['name']}" for i,(k,v) in enumerate(sets.items(),1)}},existing)
        self.name=QLineEdit(tr('参数对比')+f' {len(sets)+1}')
        self.target.currentIndexChanged.connect(lambda i:self.name.setEnabled(i==0))
        self.name.setEnabled(not existing)
        self.target.setEnabled(not existing)
        form.addRow(tr('参数表格'),self.target)
        form.addRow(tr('名称'),self.name)
        top=QHBoxLayout()
        layout.addLayout(top)
        search=QLineEdit()
        search.setPlaceholderText(tr('搜索记录'))
        top.addWidget(search)
        self.tree=QTreeWidget()
        layout.addWidget(self.tree)
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels([tr(k) for k in ('文件名','记录名称','模型','X / Y','数据集','时间')])
        self.entries=[]
        self.sets=sets
        self.target.currentIndexChanged.connect(self.exclude_existing)
        missing=[]
        for key in keys:
            records=host.cat.fit_records(key)
            if not records: missing.append(key)
            for r in records:
                spec=pd.schema(r)
                row=pd.make_row(host.cat,key,r)
                item=QTreeWidgetItem(self.tree,[key,r['name'],spec['name'],f"{r['x']+1} / {r['y']+1}",
                                               row['wave'],str(r.get('created',''))])
                checked=r['id']==record['id'] if record else len(records)==1 and isinstance(keys,list)
                item.setCheckState(0,Qt.Checked if checked else Qt.Unchecked)
                self.entries.append((item,spec,row))
        self.exclude_existing()
        for i in range(5): self.tree.resizeColumnToContents(i)
        search.textChanged.connect(self.filter)
        for name,state in [('全选',Qt.Checked),('全不选',Qt.Unchecked)]:
            b=QPushButton(tr(name))
            b.clicked.connect(lambda _,s=state:self.check(s))
            top.addWidget(b)
        if missing:
            hint=QLabel(tr('没有拟合记录')+f' × {len(missing)}')
            hint.setToolTip('\n'.join(missing))
            layout.addWidget(hint)
        buttons(self,layout)

    def exclude_existing(self,*_):
        data=self.sets.get(self.target.currentData())
        taken={pd.identity(r) for r in data['rows']} if data else set()
        for item,spec,row in self.entries:
            disabled=pd.identity(row) in taken or bool(data and data['schema']!=spec)
            item.setDisabled(disabled)
            if disabled: item.setCheckState(0,Qt.Unchecked)

    def filter(self,text):
        for item,_,_ in self.entries:
            item.setHidden(text.casefold() not in ' '.join(item.text(i) for i in range(6)).casefold())

    def check(self,state):
        for item,_,_ in self.entries:
            if not item.isHidden() and not item.isDisabled(): item.setCheckState(0,state)

    def accept(self):
        self.chosen=[(s,r) for item,s,r in self.entries if item.checkState(0)==Qt.Checked]
        try:
            self.data=pd.make_set(self.name.text().strip() or tr('参数对比'),self.chosen)
            sid=self.target.currentData()
            if sid:
                old=self.parent().board.parameters.sets[sid]
                self.data=pd.make_set(old['name'],[(old['schema'],r) for r in old['rows']]+self.chosen)
            if self.data['schema']['model']==pd.cf.ARCHIVE and len(self.data['rows'])>1:
                if not self.parent().board.parameters.confirm(tr('请确认各记录的 K 系数含义一致')): return
        except ValueError as exc:
            self.parent().warn(tr(str(exc)))
            return
        super().accept()


def layer_name(data,m):
    return ' · '.join(filter(None,[pd.fields(data)[m['ykey']],m['group_value']]))


class Mapping(QDialog):
    def __init__(self,host,data,targets,roles,layer=None):
        super().__init__(host)
        self.setWindowTitle(tr('参数映射与点样式…'))
        self.resize(490,540)
        self.data=data
        self.layer=layer
        m=layer['mapping'] if layer else roles
        names=labels(data)
        cols=pd.fields(data)
        layout=QVBoxLayout(self)
        form=QFormLayout()
        layout.addLayout(form)
        self.dest=combo(targets)
        if not layer: form.addRow(tr('绘制到…'),self.dest)
        default='meta.concentration' if any(pd.number(r['meta'].get('concentration'))[0] is not None for r in data['rows']) else 'index'
        self.x=combo({k:names[k] for k in ['index','manual','column',*META,*cols]},m.get('xkey',default))
        form.addRow('X',self.x)
        self.y=QListWidget()
        self.y.setMaximumHeight(150)
        for key,label in cols.items():
            item=QListWidgetItem(label,self.y)
            item.setData(Qt.UserRole,key)
            chosen=key in m.get('ykeys',[m.get('ykey','p.1.A' if 'p.1.A' in cols else next(iter(cols)))])
            item.setCheckState(Qt.Checked if chosen else Qt.Unchecked)
        form.addRow('Y',self.y)
        self.err=combo({'auto':'对应参数误差','':'无',**{k+':errors':v+'_err' for k,v in cols.items()},**cols},m.get('error','auto'))
        form.addRow(tr('Y 误差'),self.err)
        self.group=combo({'':'无',**{k:names[k] for k in ['file','record','wave',*META]}},m.get('group'))
        self.group.setEnabled(not layer)
        form.addRow(tr('分组'),self.group)
        self.side=combo({'left':'左轴','right':'右轴'},layer and layer['side'])
        form.addRow(tr('左右轴'),self.side)
        self.mode=combo(dict(zip(pd.MODES,['散点','连线','散点连线'])),m.get('mode'))
        self.marker=combo(pd.MARKERS,m.get('marker'))
        self.size=QSpinBox()
        self.size.setRange(1,40)
        self.size.setValue(int(m.get('size',8)))
        self.fill=QCheckBox(tr('实心'))
        self.fill.setChecked(m.get('filled',True))
        style=QHBoxLayout()
        for widget in (self.mode,self.marker,self.size,self.fill): style.addWidget(widget)
        form.addRow(tr('点样式'),style)
        self.sort=QCheckBox(tr('按 X 升序'))
        self.sort.setChecked(m.get('sort',True))
        layout.addWidget(self.sort)
        warning=pd.alignment_warning(data)
        if warning: layout.addWidget(QLabel(tr(warning)))
        self.note=QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        layout.addWidget(self.note)
        self.ok=buttons(self,layout)
        for box in (self.x,self.err,self.group,self.mode,self.marker,self.side,self.dest):
            box.currentIndexChanged.connect(self.preview)
        self.y.itemChanged.connect(self.choose_y)
        self.size.valueChanged.connect(self.preview)
        self.fill.toggled.connect(self.preview)
        self.sort.toggled.connect(self.preview)
        self.preview()

    def choose_y(self,item):
        if self.layer and item.checkState()==Qt.Checked:
            self.y.blockSignals(True)
            for i in range(self.y.count()):
                if self.y.item(i) is not item: self.y.item(i).setCheckState(Qt.Unchecked)
            self.y.blockSignals(False)
            if self.layer['mapping']['error']==self.layer['mapping']['ykey']+':errors':
                self.err.setCurrentIndex(0)
        self.preview()

    def preview(self,*_):
        self.ok.setEnabled(False)
        ys=[self.y.item(i).data(Qt.UserRole) for i in range(self.y.count()) if self.y.item(i).checkState()==Qt.Checked]
        field=self.group.currentData()
        groups=[self.layer['mapping']['group_value']] if self.layer else pd.groups(self.data,field)
        counts=Counter()
        valid=0
        self.mappings=[]
        try:
            if not ys or self.layer and len(ys)!=1: raise ValueError('请选择 Y，编辑图层时仅选一列')
            if len(ys)*len(groups)>self.parent().max_layers: raise ValueError('图层数量超过上限')
            for y in ys:
                family=uuid4().hex
                for g in groups:
                    error=self.err.currentData()
                    m=dict(xkey=self.x.currentData(),ykey=y,group=field,group_value=g,
                           error=y+':errors' if error=='auto' else error,sort=self.sort.isChecked(),
                           size=self.size.value(),marker=self.marker.currentData(),filled=self.fill.isChecked(),
                           mode=self.mode.currentData())
                    a,unit,c=pd.series(self.data,m)
                    counts.update(c)
                    valid+=int(np.isfinite(a[:,1]).sum())
                    self.mappings.append((family,m))
            self.unit=pd.axis_unit(self.data,self.x.currentData())
            if not valid: raise ValueError('没有有效数据点')
            host=self.parent()
            dest=self.dest.currentData()
            frame=host.board.frames.get(dest)
            existing=frame.content.layers if frame and frame.spec['type']=='plot' else []
            if not self.layer:
                if any(not pd.parameter(l) or l['mapping']['xkey']!=self.x.currentData()
                       or l['mapping']['unit']!=self.unit for l in existing):
                    raise ValueError('X 轴不兼容，请另开面板')
                host.board.parameters.check_limit({dest:existing+self.mappings})
            self.ok.setEnabled(True)
            message=f"{len(self.mappings)} {tr('图层')} · {valid} {tr('有效点')} · X {self.x.currentText()}"
            if self.unit: message+=f' ({self.unit})'
        except ValueError as exc: message=tr(str(exc))
        self.note.setText('   '.join([message]+[f'{tr(k)} × {v}' for k,v in counts.items()]))



class ParameterActions:
    def __init__(self,board):
        self.board=board
        self.host=board.host

    @property
    def sets(self):
        return self.board.extra.get('parameter_sets',{})

    def confirm(self,text):
        lines=text.splitlines()
        if len(lines)>12: text=lines[0]+f' ({len(lines)-1})'
        box=QMessageBox(QMessageBox.Question,tr('参数对比'),text,QMessageBox.Yes|QMessageBox.No,self.host)
        if len(lines)>12: box.setDetailedText('\n'.join(lines[1:]))
        box.setTextFormat(Qt.PlainText)
        box.setDefaultButton(QMessageBox.No)
        try: return box.exec()==QMessageBox.Yes
        finally: box.deleteLater()

    def start(self,plot=False,target=None,selected=False,record=None,existing=None):
        w=self.host
        if not w.cat or not w.finish_meta(): return
        keys=[r['id'] for r in w.selected()] if selected or record else w.cat.files.keys()
        sets={} if plot or target else self.board.state()['extra'].get('parameter_sets',{})
        try: d=Records(w,keys,record,sets,existing)
        except (ValueError,KeyError,OSError,TypeError) as exc: return w.warn(exc)
        try:
            if not d.entries: return w.warn(tr('没有拟合记录'))
            if not d.exec(): return
            sid=d.target.currentData()
            if sid:
                if self.replace_set(sid,d.data):
                    w.mode.setValue(1)
                    for key,frame in self.board.frames.items():
                        if frame.spec.get('set_id')==sid: self.board.activate(key); break
                    return True
                return False
            create=self.plot if plot else self.open_table
            return create(uuid4().hex,data=d.data,target=target)
        finally: d.deleteLater()

    def add(self,sid):
        self.start(existing=sid)

    @staticmethod
    def blank(frame):
        return (frame.spec['type']=='empty' or frame.spec['type']=='plot' and not frame.content.layers
                and not frame.content.cfg.get('guides') and not frame.content.cfg.get('title'))

    def targets(self,plot):
        empty={}
        used={}
        for i,key in enumerate(ws.keys(self.board.root),1):
            frame=self.board.frames[key]
            kind=frame.spec['type']
            if self.blank(frame):
                empty[key]=f"{i} · {tr('空白面板')}"
            elif plot and kind=='plot' and all(pd.parameter(l) for l in frame.content.layers):
                used[key]=f"{i} · {tr('添加图层')}"
            elif not plot:
                used[key]=f"{i} · {tr('替换面板')}"
        return {**empty,'horizontal':tr('向右拆分'),'vertical':tr('向下拆分'),**used}

    def place(self,target,spec,sid,data):
        board=self.board
        root=deepcopy(board.root)
        try:
            if target in ('vertical','horizontal'): target=ws.divide(root,board.active,target)
            sets=board.state()['extra'].get('parameter_sets',{})
            if board.change(root,target,{target:spec},parameter_sets={**sets,sid:data}):
                self.host.mode.setValue(1)
                return True
        except ValueError as exc: self.host.warn(exc)

    def open_table(self,sid,data=None,target=None):
        if data is None:
            for k,f in self.board.frames.items():
                if f.spec.get('set_id')==sid: return self.board.activate(k)
            data=self.sets[sid]
        if not target:
            choices=self.targets(False)
            name,ok=QInputDialog.getItem(self.host,tr('参数表格'),tr('目标面板'),list(choices.values()),0,False)
            if not ok: return
            target=next(k for k,v in choices.items() if v==name)
        if target in self.board.frames:
            f=self.board.frames[target]
            if not self.blank(f):
                if not self.confirm(tr('替换当前面板内容？')): return
        return self.place(target,dict(type='parameter_table',set_id=sid),sid,data)

    def duplicate(self,sid):
        data=self.sets[sid]
        self.open_table(uuid4().hex,pd.Snapshot(data,name=data['name']+' · '+tr('副本')))

    def remove(self,sid,indices):
        data=self.sets[sid]
        rows=[r for i,r in enumerate(data['rows']) if i not in indices]
        if not rows: return self.host.warn(tr('请至少保留一条记录'))
        self.replace_set(sid,pd.Snapshot(data,rows=rows))

    def refresh(self,sid):
        if not self.host.finish_meta(): return
        try: data,changes=pd.refresh(self.host.cat,self.sets[sid])
        except (ValueError,KeyError,TypeError,OSError) as exc: return self.host.warn(exc)
        if not changes: return self.host.statusBar().showMessage(tr('拟合数据没有变化'),4000)
        lines=[' · '.join([r['file'],r['record'],tr(STATES.get(new.get('status'),'更新'))]) for r,new in changes]
        if self.confirm(tr('刷新拟合数据？缺失或不兼容的记录将保留旧值。')+'\n'+'\n'.join(lines)):
            return self.replace_set(sid,data)

    def edit_layer(self,index):
        self.plot(self.host.layers[index]['set_id'],index=index)

    def plot(self,sid,data=None,target=None,roles=None,index=None):
        data=data or self.sets[sid]
        layer=self.host.layers[index] if index is not None else None
        if layer: target=self.board.active
        d=Mapping(self.host,data,{target:tr('当前面板')} if target else self.targets(True),roles or {},layer)
        try:
            if not d.exec(): return
            return self.apply_plot(sid,data,d.dest.currentData(),d.mappings,d.unit,d.side.currentData(),index)
        except ValueError as exc: self.host.warn(tr(str(exc)))
        finally: d.deleteLater()

    def check_limit(self,updates):
        sizes=[len(updates.get(p.key,p.layers)) for p in self.board.plots()]
        sizes.extend(len(v) for k,v in updates.items() if k not in {p.key for p in self.board.plots()})
        if any(n>self.host.max_layers for n in sizes) or sum(sizes)>1000:
            raise ValueError('图层数量超过上限')

    def apply_plot(self,sid,data,target,mappings,unit,side,index=None):
        spec=self.board.state()['panels'].get(target)
        if not spec or spec['type']=='empty':
            spec=dict(type='plot',plot=dict(cfg=deepcopy(pl.defaults),layers=[]))
        plot=spec['plot']
        layers=plot['layers']
        cfg=plot['cfg']
        names=labels(data)
        x=mappings[0][1]['xkey']
        others=[l for i,l in enumerate(layers) if i!=index]
        for l in others:
            if not pd.parameter(l) or l['mapping']['xkey']!=x or l['mapping']['unit']!=unit:
                raise ValueError('X 轴不兼容，请另开面板')
        if not others:
            if not layers or layers[0]['mapping']['xkey']!=x or layers[0]['mapping']['unit']!=unit:
                cfg.update(x=names[x],xu=unit,xr='')
        axis='y2' if side=='right' else 'y'
        if not any(l['side']==side for l in others) and (index is None or
                layers[index]['mapping']['ykey']!=mappings[0][1]['ykey'] or layers[index]['side']!=side):
            cfg[axis]=' / '.join(dict.fromkeys(names[m['ykey']] for _,m in mappings))
            units={pd.intrinsic_unit(data,m['ykey']) for _,m in mappings}
            cfg[axis+'u']=units.pop() if len(units)==1 else ''
            if index is None: cfg[axis+'r']=''
        for family,m in mappings:
            m=dict(m,unit=unit)
            pd.validate_mapping(data,m)
            if index is None:
                layer=self.host.new_layer(uuid4().hex,len(layers))
                layers.append(layer)
            else:
                layer=layers[index]
                family=layer['family']
                # Editing one member leaves the other curves and their styles untouched.
                if layer['mapping']['ykey']!=m['ykey'] and layer['mapping']['group']:
                    layer['single_group']=True
                    family=uuid4().hex
            if index is None or layer['name']==layer_name(data,layer['mapping']):
                layer['name']=layer_name(data,m)
            layer.update(source='parameters',set_id=sid,side=side,mapping=m,family=family)
        self.check_limit({target:layers})
        plot['index']=index if index is not None else len(layers)-1
        return self.place(target,spec,sid,data)

    @editing('更新参数对比')
    def replace_set(self,sid,data):
        changes=[]
        updates={}
        try:
            pd.validate(data)
            for p in self.board.plots():
                families={}
                for layer in p.layers:
                    if pd.parameter(layer) and layer['set_id']==sid:
                        families.setdefault(layer['family'],[]).append(layer)
                if not families: continue
                layers=p.layers.copy()
                for group in families.values():
                    first=group[0]
                    m=first['mapping']
                    before=pd.groups(self.sets[sid],m['group'])
                    after=pd.groups(data,m['group'])
                    if before!=after and not first.get('single_group'):
                        keep=[l for l in group if l['mapping']['group_value'] in after]
                        new=[g for g in after if g not in before and not any(l['mapping']['group_value']==g for l in keep)]
                        if not keep and not new: keep=[first]
                        for l in group:
                            if l not in keep:
                                changes.append('− '+l['name'])
                                layers.remove(l)
                        for g in new:
                            mapping=dict(m,group_value=g)
                            name=layer_name(data,mapping)
                            changes.append('+ '+name)
                            style=self.host.new_layer(uuid4().hex,len(layers))
                            # A new group has its own visibility, folder and numeric transform.
                            style.update(source='parameters',set_id=sid,family=first['family'],
                                         mapping=mapping,name=name,side=first['side'])
                            layers.append(style)
                for l in layers:
                    if pd.parameter(l) and l['set_id']==sid: pd.validate_mapping(data,l['mapping'])
                updates[p.key]=layers
            self.check_limit(updates)
        except ValueError as exc:
            self.host.warn(tr(str(exc)))
            return False
        if changes and not self.confirm(tr('同步分组图层？')+'\n'+'\n'.join(changes)): return False
        self.board.extra['parameter_sets']={**self.sets,sid:data}
        for frame in self.board.frames.values():
            if frame.spec.get('set_id')==sid: frame.content.reload()
        for p in self.board.plots():
            if p.key in updates:
                p.layers=updates[p.key]
                p.index=min(p.index,len(p.layers)-1)
                if p is self.host.active_plot: self.host.render_layers(self.host.stack.currentRow())
                else: p.draw()
        return True
