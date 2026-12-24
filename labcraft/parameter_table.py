"""A model-backed comparison table. Row and field keys survive sorting and transposition."""
import csv
from io import StringIO
from copy import deepcopy

from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QRectF, QSaveFile, QIODevice
from PySide6.QtGui import QKeySequence, QShortcut, QFont, QFontMetricsF, QColor
from PySide6.QtWidgets import (QApplication,QWidget,QVBoxLayout,QHBoxLayout,QTableView,QMenu,
    QPushButton,QComboBox,QLabel,QLineEdit,QFileDialog,QInputDialog,QDialog,
    QDialogButtonBox,QListWidget,QListWidgetItem)
from . import parameter_data as pd
from .legend import FIELDS
from .ui_language import ui_text as tr

META={f'meta.{k}':v for k,v in FIELDS.items() if k not in ('layer','file','folder','path','column','side')}
DEFAULT=['meta.pol','meta.concentration']
STATES={'missing':'源记录缺失','incompatible':'结构已变化'}


def labels(data):
    return {**{k:tr(v) for k,v in {**pd.INFO,**META}.items()},**pd.fields(data)}


def validate_view(view,data):
    if not isinstance(view,dict): raise ValueError('参数表设置无效')
    for field in ('columns','order','hidden'):
        if not isinstance(view.get(field,[]),list) or not all(isinstance(k,str) for k in view.get(field,[])):
            raise ValueError('参数表列设置无效')
    if (not isinstance(view.get('widths',{}),dict) or
            any(type(v)!=int or not 15<=v<=10000 for v in view.get('widths',{}).values()) or
            any(type(view.get(k,False))!=bool for k in ('flip','desc','flags')) or
            view.get('errors',0) not in (0,1,2) or
            any(not isinstance(view.get(k,''),str) for k in ('filter','sort','search'))):
        raise ValueError('参数表视图无效')


def display(v):
    if v is None or v=='': return '—'
    if isinstance(v,float): return f'{v:.9g}'
    return str(v)


class Grid(QAbstractTableModel):
    def __init__(self,table):
        super().__init__(table)
        self.table=table
        self.cols=[]
        self.rows=[]
        self.flip=False

    def rowCount(self,parent=QModelIndex()):
        return len(self.cols if self.flip else self.rows)

    def columnCount(self,parent=QModelIndex()):
        return len(self.rows if self.flip else self.cols)

    def source(self,r,c):
        if self.flip: r,c=c,r
        return self.rows[r],self.cols[c]

    def headerData(self,i,orientation,role):
        if role!=Qt.DisplayRole: return
        if (orientation==Qt.Horizontal)!=self.flip:
            return self.table.caption(self.cols[i])
        row=self.table.data['rows'][self.rows[i]]
        return row['record'] if self.flip else str(self.rows[i]+1)

    def flags(self,index):
        flags=super().flags(index)
        if index.isValid() and self.source(index.row(),index.column())[1]=='include':
            flags|=Qt.ItemIsUserCheckable
        return flags

    def setData(self,index,value,role):
        if role!=Qt.CheckStateRole: return False
        i,key=self.source(index.row(),index.column())
        if key!='include': return False
        return self.table.update_rows({i:dict(included=Qt.CheckState(value)==Qt.Checked)})

    def data(self,index,role):
        if not index.isValid(): return
        i,key=self.source(index.row(),index.column())
        table=self.table
        row=table.data['rows'][i]
        if key=='include' and role==Qt.CheckStateRole:
            return Qt.Checked if row['included'] else Qt.Unchecked
        if role==Qt.DisplayRole:
            return '' if key=='include' else table.cell(i,key)
        if role==Qt.ToolTipRole:
            j=pd.slot(table.spec,row,key.split(':')[0])
            if j is not None:
                return '\n'.join(filter(None,[f"K{j} = {display(row['values'][j])}",
                    tr('误差')+' '+display(row['errors'][j])+' '+(row.get('error_kind') or ''),
                    tr('固定') if row['held'][j] else '',row['shared'][j]]))
            return row['file']+'\n'+row['record']
        if role==Qt.ForegroundRole and (not row['included'] or row.get('status')):
            return QColor('#b07b37')


class ParameterTable(QWidget):
    def __init__(self,board,key,spec):
        super().__init__()
        self.board=board
        self.key=key
        self.sid=spec['set_id']
        self.controller=board.parameters
        self.state=deepcopy(spec.get('view',{}))
        self.busy=True
        self.roles={}
        layout=QVBoxLayout(self)
        layout.setContentsMargins(4,4,4,4)
        layout.setSpacing(3)
        top=QHBoxLayout()
        layout.addLayout(top)
        self.search=QLineEdit()
        self.search.setPlaceholderText(tr('搜索记录'))
        self.search.setMinimumWidth(30)
        self.search.setText(self.state.get('search',''))
        top.addWidget(self.search,1)
        for title,fn in [('＋',lambda:self.controller.add(self.sid)),('绘制到…',self.plot),('⋯',self.options)]:
            btn=QPushButton(tr(title))
            if title=='＋': btn.setToolTip(tr('添加拟合记录'))
            btn.clicked.connect(fn)
            top.addWidget(btn)
        row=QHBoxLayout()
        layout.addLayout(row)
        self.scope=QComboBox()
        self.errors=QComboBox()
        self.errors.addItems([tr(v) for v in ('仅数值','值 ± 误差','误差分列')])
        self.errors.setCurrentIndex(self.state.get('errors',0))
        for box in (self.scope,self.errors):
            box.setMinimumWidth(30)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            row.addWidget(box,1)
        columns=QPushButton(tr('列…'))
        columns.clicked.connect(self.choose_columns)
        row.addWidget(columns)
        self.grid=QTableView()
        self.model=Grid(self)
        self.grid.setModel(self.model)
        self.grid.setAlternatingRowColors(True)
        self.grid.setWordWrap(False)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.context)
        self.grid.doubleClicked.connect(self.edit_x)
        header=self.grid.horizontalHeader()
        header.setMinimumSectionSize(24)
        header.setSectionsMovable(True)
        header.sectionMoved.connect(self.order_changed)
        header.sectionResized.connect(self.resized)
        header.sectionClicked.connect(self.sort)
        header.setContextMenuPolicy(Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(self.column_menu)
        layout.addWidget(self.grid,1)
        self.note=QLabel()
        self.note.setTextFormat(Qt.PlainText)
        self.note.setProperty('userText',True)
        self.note.setMinimumWidth(0)
        layout.addWidget(self.note)
        shortcut=QShortcut(QKeySequence.Copy,self.grid)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.copy)
        self.search.textChanged.connect(self.rebuild)
        self.scope.currentIndexChanged.connect(self.rebuild)
        self.errors.currentIndexChanged.connect(self.rebuild)
        self.reload()

    def reload(self):
        self.data=self.controller.sets[self.sid]
        self.spec=self.data['schema']
        self.names=labels(self.data)
        self.fields=pd.fields(self.data)
        rows=self.data['rows']
        self.identifiers=[k for k in DEFAULT if any(self.raw(i,k) for i in range(len(rows)))]
        self.details=['file','record']+(['meta.sample'] if any(r['meta'].get('sample') for r in rows) else [])
        if any(r['wave'] for r in rows): self.details.append('wave')
        self.warning=pd.alignment_warning(self.data)
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem(tr('全部参数'),'')
        for field in self.spec['repeat']: self.scope.addItem(field,'field.'+field)
        counts={pd.peaks(self.spec,r) for r in self.data['rows']}
        for i in range(1,max(counts)+1): self.scope.addItem(tr('峰 {}').format(i),f'peak.{i}')
        self.scope.setCurrentIndex(max(0,self.scope.findData(self.state.get('filter',''))))
        self.scope.blockSignals(False)
        self.rebuild()

    def view_state(self):
        return deepcopy(self.state)

    def caption(self,key):
        if key=='include': return tr('参与')
        base,_,suffix=key.partition(':')
        label=self.names[base]+{'errors':'_err','held':'_held','shared':'_linked','':''}[suffix]
        return label

    def raw(self,i,key):
        row=self.data['rows'][i]
        if key=='include': return int(row['included'])
        if key=='status': return tr(STATES.get(row.get('status'),''))
        return pd.value(self.spec,row,key,i)

    def cell(self,i,key):
        v=self.raw(i,key)
        if key.endswith(':held'): return 'HELD' if v else ''
        if key.endswith(':shared'): return v or ''
        text=display(v)
        if key in self.fields and v is not None:
            if self.errors.currentIndex()==1: text+=' ± '+display(self.raw(i,key+':errors'))
            if self.state.get('flags',True):
                if self.raw(i,key+':held'): text+=' 🔒'
                if self.raw(i,key+':shared'): text+=' ↗'
        return text

    def order_changed(self,*_):
        if self.busy or self.model.flip: return
        header=self.grid.horizontalHeader()
        self.state['order']=[self.model.cols[header.logicalIndex(j)] for j in range(len(self.model.cols))]

    def resized(self,i,old,new):
        if not self.busy and not self.model.flip and i<len(self.model.cols) and 24<=new<=10000:
            self.state.setdefault('widths',{})[self.model.cols[i]]=new

    def sort(self,j):
        if self.model.flip: return
        key=self.model.cols[j]
        desc=key==self.state.get('sort') and not self.state.get('desc')
        self.state.update(sort=key,desc=desc)
        self.rebuild()

    def rebuild(self,*_):
        self.busy=True
        s=self.state
        scope=self.scope.currentData() or ''
        query=self.search.text().strip().casefold()
        s.update(filter=scope,errors=self.errors.currentIndex(),search=self.search.text())
        cols=['include']
        if any(r.get('status') for r in self.data['rows']): cols.append('status')
        cols.extend(k for k in s.get('columns',self.identifiers) if k in self.names and k not in self.fields and k!='status')
        for key in sorted(self.fields,key=lambda k:k.startswith('c.')):
            if scope.startswith('field.') and not (key.startswith('p.') and key.endswith('.'+scope[6:])): continue
            if scope.startswith('peak.') and not key.startswith('p.'+scope[5:]+'.'): continue
            if key in s.get('hidden',[]): continue
            cols.append(key)
            if s['errors']==2: cols.append(key+':errors')
        if 'columns' not in s: cols.extend(self.details)
        order={k:i for i,k in enumerate(s.get('order',[]))}
        cols=sorted(dict.fromkeys(cols),key=lambda k:order.get(k,len(order)))
        rows=[i for i,r in enumerate(self.data['rows']) if not query or query in
              ' '.join(map(str,[r['file'],r['record'],r['wave'],*r['meta'].values()])).casefold()]
        sort=s.get('sort')
        if sort in cols:
            def sort_key(i):
                raw=self.raw(i,sort)
                num,_=pd.number(raw)
                return (0,num) if num is not None else (1,str(raw or '').casefold())
            rows.sort(key=sort_key,reverse=s.get('desc',False))
        m=self.model
        m.beginResetModel()
        m.cols,m.rows,m.flip=cols,rows,s.get('flip',False)
        m.endResetModel()
        h=self.grid.horizontalHeader()
        h.setSectionsMovable(not m.flip)
        h.setSortIndicatorShown(bool(sort in cols and not m.flip))
        for j in range(m.columnCount()):
            if h.visualIndex(j)!=j: h.moveSection(h.visualIndex(j),j)
            if not m.flip:
                width={'include':52,'meta.pol':58,'meta.concentration':85}.get(cols[j],120 if cols[j] in self.details else 82)
                if s['errors']==1 and cols[j] in self.fields: width=152
                h.resizeSection(j,s.get('widths',{}).get(cols[j],width))
            else: h.resizeSection(j,112)
        if sort in cols and not m.flip: h.setSortIndicator(cols.index(sort),Qt.DescendingOrder if s.get('desc') else Qt.AscendingOrder)
        self.busy=False
        self.note.setText(f"{self.data['name']}  ·  {len(rows)} / {len(self.data['rows'])}  "+
            (tr(self.warning) if self.warning else ''))
        self.note.setToolTip(tr('勾选参与绘图，右键指定列或调整峰序。🔒 固定，↗ 共享'))

    def choose_columns(self):
        d=QDialog(self)
        d.setWindowTitle(tr('显示列'))
        box=QVBoxLayout(d)
        listing=QListWidget()
        box.addWidget(listing)
        for key,label in self.names.items():
            if key=='status': continue
            item=QListWidgetItem(label,listing)
            item.setData(Qt.UserRole,key)
            shown=key not in self.state.get('hidden',[]) if key in self.fields else key in self.model.cols
            item.setCheckState(Qt.Checked if shown else Qt.Unchecked)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(d.accept)
        buttons.rejected.connect(d.reject)
        box.addWidget(buttons)
        if d.exec():
            selected=[listing.item(i).data(Qt.UserRole) for i in range(listing.count())
                      if listing.item(i).checkState()==Qt.Checked]
            self.state.update(columns=[k for k in selected if k not in self.fields],
                              hidden=[k for k in self.fields if k not in selected])
            self.rebuild()
        d.deleteLater()

    def update_rows(self,changes):
        rows=[dict(r,**changes[i]) if i in changes else r for i,r in enumerate(self.data['rows'])]
        return self.controller.replace_set(self.sid,pd.Snapshot(self.data,rows=rows))

    def edit_x(self,index):
        i,key=self.model.source(index.row(),index.column())
        if key=='manual': self.manual(i)

    def manual(self,i):
        v,ok=QInputDialog.getText(self,tr('自填 X'),tr('仅用于此方案，留空清除'),text=str(self.data['rows'][i].get('manual','')))
        if not ok: return
        if v.strip() and pd.number(v)[0] is None: return self.board.host.warn(tr('请输入数值'))
        row=dict(self.data['rows'][i])
        row.pop('manual',None)
        if v.strip(): row['manual']=v.strip()
        rows=self.data['rows'].copy()
        rows[i]=row
        self.controller.replace_set(self.sid,pd.Snapshot(self.data,rows=rows))

    def remap(self,i):
        r=self.data['rows'][i]
        n=pd.peaks(self.spec,r)
        count=max(pd.peaks(self.spec,v) for v in self.data['rows'])
        current=[r.get('mapping',{}).get(str(j),j if j<=n else 0) for j in range(1,count+1)]
        v,ok=QInputDialog.getText(self,tr('调整峰序'),tr('按目标列填写原峰号，逗号分隔，0 表示缺席'),text=','.join(map(str,current)))
        if not ok: return
        try:
            ids=[int(j) for j in v.replace('，',',').split(',')]
            used=[j for j in ids if j]
            if len(ids)!=count or len(used)!=len(set(used)) or any(not 0<=j<=n for j in ids): raise ValueError
        except ValueError: return self.board.host.warn(tr('请核对峰号，不能重复'))
        self.update_rows({i:dict(mapping={str(j+1):k for j,k in enumerate(ids)})})

    def visual(self):
        h=self.grid.horizontalHeader()
        return [h.logicalIndex(j) for j in range(self.model.columnCount())]

    def matrix(self,selection=False,headers=True,formatted=False,flags=False,*,combine_errors=False,transpose=None):
        m=self.model
        chosen=self.grid.selectedIndexes() if selection else []
        visual=self.visual()
        if chosen:
            rr=[idx.row() for idx in chosen]
            cc=[self.grid.horizontalHeader().visualIndex(idx.column()) for idx in chosen]
            visual=visual[min(cc):max(cc)+1]
            positions=range(min(rr),max(rr)+1)
        else: positions=range(m.rowCount())
        if m.flip:
            rows=visual
            keys=[m.cols[i] for i in positions]
        else:
            rows=positions
            keys=[m.cols[i] for i in visual]
        out=[]
        for key in keys:
            if key=='include': continue
            if combine_errors and key.endswith(':errors'): continue
            out.append(key)
            if key in self.fields and not formatted and not combine_errors:
                if key+':errors' not in keys: out.append(key+':errors')
                if flags: out.extend([key+':held',key+':shared'])
        matrix=[]
        if headers: matrix.append([self.caption(k) for k in out])
        for j in rows:
            i=m.rows[j]
            line=[]
            for k in out:
                v=self.cell(i,k) if formatted else self.raw(i,k)
                if combine_errors and k in self.fields and v is not None:
                    error=self.raw(i,k+':errors')
                    if error is not None:
                        v=f'{v} ± {error}'
                line.append('' if v is None else str(v))
            matrix.append(line)
        if transpose is None:
            transpose=m.flip
        if transpose:
            return [list(column) for column in zip(*matrix)]
        return matrix

    def copy(self,headers=False):
        buf=StringIO()
        csv.writer(buf,delimiter='\t',lineterminator='\n').writerows(self.matrix(True,headers))
        QApplication.clipboard().setText(buf.getvalue())

    def export(self,flags=False,*,combine_errors=False):
        vertical=tr('竖排（每条拟合记录一列）')
        horizontal=tr('横排（每条拟合记录一行）')
        direction,accepted=QInputDialog.getItem(
            self,tr('导出方向'),tr('请选择 CSV 的排列方向'),[vertical,horizontal],0,False)
        if not accepted: return
        filename='parameters-value-error.csv' if combine_errors else 'parameters.csv'
        name,_=QFileDialog.getSaveFileName(self,tr('导出参数表'),filename,'CSV (*.csv)')
        if not name: return
        from pathlib import Path
        path=Path(name)
        if path.suffix.lower()!='.csv': path=Path(name+'.csv')
        if path.exists() and not self.controller.confirm(tr('覆盖已有文件？')): return
        buf=StringIO()
        rows=self.matrix(flags=flags,combine_errors=combine_errors,transpose=direction==vertical)
        csv.writer(buf).writerows(rows)
        raw=buf.getvalue().encode('utf-8-sig')
        dest=QSaveFile(str(path))
        if not dest.open(QIODevice.WriteOnly) or dest.write(raw)!=len(raw) or not dest.commit():
            self.board.host.warn(dest.errorString())

    def plot(self):
        self.controller.plot(self.sid,roles=self.roles)

    def toggle(self,key):
        self.state[key]=not self.state.get(key,key=='flags')
        self.rebuild()

    def options(self):
        menu=QMenu(self)
        for title,fn in [('刷新拟合数据',lambda:self.controller.refresh(self.sid)),
                         ('另开共享视图',lambda:self.controller.open_table(self.sid,self.data)),
                         ('复制为独立对比',lambda:self.controller.duplicate(self.sid)),
                         ('应用筛选到绘图',self.apply_filter),('转置',lambda:self.toggle('flip')),
                         ('显示固定与共享标记',lambda:self.toggle('flags')),
                         ('复制并包含表头',lambda:self.copy(True)),('导出 CSV…',self.export),
                         ('导出 CSV（值 ± 误差）…',lambda:self.export(combine_errors=True)),
                         ('导出 CSV（含状态）…',lambda:self.export(True))]:
            menu.addAction(tr(title),lambda checked=False,f=fn:f())
        menu.exec(self.mapToGlobal(self.rect().topRight()))
        menu.deleteLater()

    def apply_filter(self):
        shown=set(self.model.rows)
        self.update_rows({i:dict(included=i in shown) for i in range(len(self.data['rows']))})

    def column_menu(self,pos):
        j=self.grid.horizontalHeader().logicalIndexAt(pos)
        if j>=0 and not self.model.flip: self.context(pos,[self.model.cols[j]])

    def context(self,pos,keys=None):
        menu=QMenu(self)
        selected=[self.model.source(i.row(),i.column()) for i in self.grid.selectedIndexes()]
        if keys is None: keys=list(dict.fromkeys(k for _,k in selected))
        if len(keys)==1 and keys[0] not in ('include','file','record','wave','status') and ':' not in keys[0]:
            menu.addAction(tr('设为 X'),lambda:self.roles.update(xkey=keys[0]))
        if keys and all(k in self.fields for k in keys):
            menu.addAction(tr('设为 Y'),lambda:self.roles.update(ykeys=keys))
        if len(keys)==1 and keys[0].split(':')[0] in self.fields:
            menu.addAction(tr('设为 Y 误差'),lambda:self.roles.update(error=keys[0]))
        menu.addAction(tr('绘制到…'),self.plot)
        menu.addAction(tr('复制'),self.copy)
        menu.addAction(tr('复制并包含表头'),lambda:self.copy(True))
        if selected:
            i=selected[0][0]
            menu.addAction(tr('自填 X'),lambda:self.manual(i))
            if self.spec['repeat']: menu.addAction(tr('调整峰序'),lambda:self.remap(i))
            menu.addAction(tr('移除所选记录'),lambda:self.controller.remove(self.sid,{i for i,_ in selected}))
        from PySide6.QtGui import QCursor
        menu.exec(QCursor.pos())
        menu.deleteLater()

    def paint_table(self,painter,rect,size):
        rows=self.matrix(formatted=True)
        if not rows or not rows[0]: return False
        font=QFont('Microsoft YaHei')
        font.setPixelSize(round(size*254/72))
        painter.setFont(font)
        fm=QFontMetricsF(font)
        line=fm.height()*1.4
        widths=[max(fm.horizontalAdvance(t) for t in col)+line*.6 for col in zip(*rows)]
        for i,row in enumerate(rows):
            top=rect.top()+i*line
            if top+line>rect.bottom(): break
            left=rect.left()
            for text,width in zip(row,widths):
                if left+width>rect.right(): break
                cell=QRectF(left,top,width,line)
                painter.fillRect(cell,QColor('#dceafa' if not i else '#f2f6fa' if i%2 else '#ffffff'))
                painter.setPen(QColor('#173452'))
                painter.drawText(cell.adjusted(line*.25,0,0,0),Qt.AlignVCenter|Qt.AlignLeft,text)
                left+=width
        return sum(widths)<=rect.width() and len(rows)*line<=rect.height()
