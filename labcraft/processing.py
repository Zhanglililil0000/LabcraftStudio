from .ui_language import ui_message, ui_text
from .theme import theme_tokens
import math
import os
import re
import tempfile
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                                QLineEdit, QPushButton, QMessageBox, QFormLayout, QSpinBox,
                                QDoubleSpinBox, QFrame, QWidget, QCheckBox)
from .catalog import parse_meta
from .spectra import decode_table, parse


def detect(x,y,lo,hi,size,factor,direction="both"):
    valid=np.isfinite(x)&np.isfinite(y)&(x>=lo)&(x<=hi)
    idx=np.flatnonzero(valid)
    # Exclude the candidate itself and compute every replacement from the original.
    sums=np.r_[np.longdouble(0),np.cumsum(np.where(valid,y,0),dtype=np.longdouble)]
    counts=np.r_[0,np.cumsum(valid)]
    left=np.maximum(0,idx-size//2)
    right=np.minimum(len(x),idx+size//2+1)
    count=counts[right]-counts[left]-1
    mean=np.asarray((sums[right]-sums[left]-y[idx])/np.maximum(count,1),float)
    eligible=(count>=2)&np.isfinite(mean)&(mean>=0)
    high=eligible&(y[idx]>mean*factor)
    low=eligible&(y[idx]<mean/factor)
    if direction=='high': low[:]=False
    if direction=='low': high[:]=False
    # A single large spike can inflate the mean and make normal neighbours look low.
    for j in np.flatnonzero(high|low):
        window=slice(left[j],right[j])
        mask=valid[window].copy()
        mask[idx[j]-left[j]]=False
        neighbours=y[window][mask]
        if high[j]:
            high[j]=np.count_nonzero(neighbours<y[idx[j]]/factor)*2>count[j]
            continue
        threshold=max(0.,float(y[idx[j]])*factor)
        low[j]=np.count_nonzero(neighbours>threshold)*2>count[j] or np.all(neighbours==0)
    hit=high|low
    return idx[hit],mean[hit]


def local_detect(x,y,lo,hi,size,factor,direction='both'):
    """Compare to neighbouring median and scaled median absolute deviation."""
    valid=np.isfinite(x)&np.isfinite(y)&(x>=lo)&(x<=hi)
    radius=size//2
    offsets=np.r_[-radius:0,1:radius+1]
    points=np.flatnonzero(valid)
    hits=[]
    step=max(1,150000//size)
    for start in range(0,len(points),step):
        center=points[start:start+step]
        rows=center[:,None]+offsets
        inside=(rows>=0)&(rows<len(y))
        rows=rows.clip(0,len(y)-1)
        ok=inside&valid[rows]
        enough=(ok.sum(axis=1)>=2)&ok[:,:radius].any(axis=1)&ok[:,radius:].any(axis=1)
        if not enough.any(): continue
        center=center[enough]
        values=np.where(ok[enough],y[rows[enough]],np.nan)
        base=np.nanmedian(values,axis=1)
        spread=1.4826*np.nanmedian(abs(values-base[:,None]),axis=1)
        delta=y[center]-base
        limit=factor*spread
        above=(delta>limit)&(direction!='low')
        below=(delta< -limit)&(direction!='high')
        # Require agreement on both sides to avoid flagging a smooth slope.
        for side in (values[:,:radius],values[:,radius:]):
            mid=np.nanmedian(side,axis=1)
            above&=y[center]>mid
            below&=y[center]<mid
        hits.extend(center[above|below])
    return replacements(x,y,lo,hi,size,hits)


def replacements(x,y,lo,hi,size,selected):
    valid=np.isfinite(x)&np.isfinite(y)&(x>=lo)&(x<=hi)
    idx=np.array(sorted(selected),dtype=int)
    idx=idx[valid[idx]]
    valid[idx]=False
    left=np.maximum(0,idx-size//2)
    right=np.minimum(len(x),idx+size//2+1)
    sums=np.r_[0.,np.cumsum(np.where(valid,y,0),dtype=float)]
    counts=np.r_[0,np.cumsum(valid)]
    n=counts[right]-counts[left]
    usable=n>=2
    return idx[usable],(sums[right[usable]]-sums[left[usable]])/n[usable]


class Document:
    def __init__(self,raw):
        self.raw=raw
        for self.encoding in ('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf8','gb18030'):
            try:
                self.text=raw.decode(self.encoding)
                if self.text.encode(self.encoding)==raw: break
            except UnicodeError: pass
        else: raise ValueError('无法无损保留文件编码，未处理')
        self.labels,self.data,self.cols,self.rows=decode_table(self.text,True)
        if len(self.cols)<2: raise ValueError('需要至少两列数值')

    def header_info(self):
        start,line=self.rows[0]
        separators=[c for c in ',;\t' if c in line]
        if len(separators)!=1:
            raise ValueError('只支持单一逗号、分号或制表符分隔的 CSV')
        sep=separators[0]
        count=len(line.split(sep))
        prefix=self.text[:start]
        lines=prefix.splitlines(keepends=True)
        idx=next((i for i in reversed(range(len(lines))) if lines[i].strip()),None)
        names=[f'Col {i+1}' for i in range(count)]
        if idx is not None:
            candidate=lines[idx].rstrip('\r\n')
            fields=candidate.strip().lstrip('#').strip().split(sep)
            # A partial first data row (e.g. 532,NaN) must never be replaced.
            for field in fields:
                try: float(field.strip(' "'))
                except ValueError: continue
                return sep,names,start,0
            if len(fields)==count:
                names=[v.strip(' "') for v in fields]
                return sep,names,len(''.join(lines[:idx])),len(candidate)
        return sep,names,start,0

    def with_header(self,names,overwrite):
        sep,old,start,length=self.header_info()
        names=[v.strip() for v in names]
        if len(names)!=len(old) or len(set(names))!=len(names):
            raise ValueError('请为每一列填写不同的名称')
        for name in names:
            if not name or re.search(r'[,;\t"\r\n]',name) or name.startswith('#'):
                raise ValueError('列名不能为空、以 # 开头或包含引号、换行及分隔符')
            try: float(name)
            except ValueError: continue
            raise ValueError('请勿使用纯数字作为列名')
        header=sep.join(names)
        if not overwrite or not length:
            start,length=self.rows[0][0],0
            eol=re.search(r'\r\n|\n|\r',self.text)
            header+=eol.group() if eol else '\n'
        elif self.text[start:start+length].lstrip().startswith('#'):
            header='# '+header
        new=(self.text[:start]+header+self.text[start+length:]).encode(self.encoding)
        result=Document(new)
        if result.labels!=[names[i] for i in self.cols] or not np.array_equal(result.data,self.data,equal_nan=True):
            raise ValueError('无法保留原始数据，未写入')
        return new

    def changed(self,col,indices,means):
        if len(indices)!=len(means):
            raise ValueError('异常点索引与替换值数量不一致')
        previous=-1
        for i in indices:
            if not isinstance(i,(int,np.integer)) or not previous<i<len(self.rows):
                raise ValueError('异常点索引必须在数据范围内且严格递增')
            previous=i
        if not all(math.isfinite(value) for value in means):
            raise ValueError('异常点替换值必须为有限数值')
        chunks=[]
        cursor=0
        for i,value in zip(indices,means):
            start,line=self.rows[i]
            # Match the same separators as the spectrum reader, preserving all other bytes.
            delim=r'[,;\t]' if any(c in line for c in ',;\t') else r'\s+'
            body=line.strip()
            parts=re.split(delim,body)
            k=self.cols[col]
            token=parts[k].strip(' "')
            if float(token)!=self.data[i,col]: raise ValueError('数据列未对齐')
            offset=sum(len(v) for v in parts[:k])+sum(len(v) for v in re.findall(delim,body)[:k])
            pos=start+len(line)-len(line.lstrip())+offset+parts[k].index(token)
            chunks.extend((self.text[cursor:pos],repr(float(value))))
            cursor=pos+len(token)
        return (''.join(chunks)+self.text[cursor:]).encode(self.encoding)


def check(path,expected):
    if path.resolve()!=path or path.is_symlink() or path.read_bytes()!=expected:
        raise ValueError('文件已移动或内容已改变，请刷新后重试')


def replace(path,expected,new):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        check(path,expected)
        os.replace(tmp,path)
        parse.cache_clear()
    finally: tmp.unlink(missing_ok=True)


class CleanDialog(QDialog):
    def __init__(self,host,path,doc):
        super().__init__(host)
        self.doc=doc
        self.setWindowTitle(ui_message('去除宇宙射线 / 异常点 · '+path.name))
        self.resize(1020,590)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(18,16,18,16)
        layout.setSpacing(12)
        top=QHBoxLayout()
        layout.addLayout(top)
        title=QLabel(path.name)
        title.setTextFormat(pg.QtCore.Qt.PlainText)
        title.setProperty('role','heading')
        top.addWidget(title,1)
        self.compare=QComboBox()
        self.compare.addItems(['前后叠加','仅原始','仅修复后'])
        top.addWidget(QLabel(ui_text('对比预览')))
        top.addWidget(self.compare)
        body=QHBoxLayout()
        body.setSpacing(16)
        layout.addLayout(body,1)
        left=QVBoxLayout()
        body.addLayout(left,1)
        tokens=theme_tokens()
        graph=pg.PlotWidget(background=tokens['plot_bg'],enableMenu=False)
        for axis_name in ('bottom','left'):
            axis=graph.getAxis(axis_name)
            axis.setPen(tokens['plot_fg'])
            axis.setTextPen(tokens['plot_fg'])
        self.graph=graph
        left.addWidget(graph,1)
        left.addWidget(QLabel(ui_text('拖动蓝色选区调整范围    ·    橙色高点    ·    紫色低点    ·    青色修复曲线')))
        graph.setMouseEnabled(x=False,y=False)
        graph.hideButtons()
        graph.showGrid(x=True,y=True,alpha=.12)
        self.raw=graph.plot(pen=pg.mkPen('#899bad',width=1.5))
        self.corrected=graph.plot(pen=pg.mkPen(tokens['accent_text'] if tokens['is_dark'] else '#007d86',width=1.8))
        self.markers=graph.plot(pen=None,symbol='o',symbolBrush='#db5128',symbolSize=8)
        self.low_markers=graph.plot(pen=None,symbol='t',symbolBrush='#843ec7',symbolSize=10)
        self.region=pg.LinearRegionItem(brush='#3599ed22')
        self.region.setZValue(-1)
        graph.addItem(self.region,ignoreBounds=True)
        panel=QFrame()
        panel.setFixedWidth(264)
        body.addWidget(panel)
        controls=QVBoxLayout(panel)
        controls.setContentsMargins(4,6,4,6)
        controls.setSpacing(6)
        controls.addWidget(QLabel(ui_text('<b>处理范围</b>')))
        form=QFormLayout()
        controls.addLayout(form)
        self.x,self.y=QComboBox(),QComboBox()
        self.lo,self.hi=QLineEdit(),QLineEdit()
        for box in (self.x,self.y):
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setProperty("userItems", True)
            box.addItems(doc.labels)
        self.y.setCurrentIndex(1)
        for name,field in [('X 轴',self.x),('处理列',self.y),('起点',self.lo),('终点',self.hi)]:
            form.addRow(name,field)
        self.focus=QCheckBox(ui_text('放大选区'))
        controls.addWidget(self.focus)
        controls.addWidget(QLabel(ui_text('<b>异常点检测</b>')))
        settings=QFormLayout()
        controls.addLayout(settings)
        self.window_points=QSpinBox()
        self.window_points.setRange(3,10001)
        self.window_points.setSingleStep(2)
        self.window_points.setValue(host.window_size)
        self.window_points.editingFinished.connect(lambda:self.window_points.setValue(self.window_points.value()|1))
        self.multiplier=QDoubleSpinBox()
        self.multiplier.setRange(1.01,100000)
        self.multiplier.setValue(host.factor)
        self.multiplier.setSingleStep(.1)
        self.direction=QComboBox()
        self.direction.addItems(['异常高值和低值','仅异常高值','仅异常低值'])
        self.method=QComboBox()
        self.method.addItems(['均值倍数','局部波动（MAD）','手动点选'])
        self.picked=set()
        graph.scene().sigMouseClicked.connect(self.pick_point)
        settings.addRow(ui_text('检测方法'),self.method)
        settings.addRow(ui_text('检测对象'),self.direction)
        settings.addRow(ui_text('窗口大小（点）'),self.window_points)
        settings.addRow(ui_text('阈值倍数'),self.multiplier)
        hint=QLabel(ui_text('高值超过均值 × 倍数，低值低于均值 ÷ 倍数。参数仅本次生效。'))
        hint.setWordWrap(True)
        self.hint=hint
        controls.addWidget(hint)
        self.status=QLabel()
        self.status.setWordWrap(True)
        self.status.setProperty('role','statusBanner')
        controls.addWidget(self.status)
        controls.addStretch()
        reset=QPushButton(ui_text('重置选区和参数'))
        reset.setAutoDefault(False)
        controls.addWidget(reset)
        def defaults():
            self.window_points.setValue(host.window_size)
            self.multiplier.setValue(host.factor)
            self.picked.clear()
            self.method.setCurrentIndex(0)
            self.direction.setCurrentIndex(0)
            self.focus.setChecked(False)
            self.reset_region()
        reset.clicked.connect(defaults)
        bottom=QHBoxLayout()
        layout.addLayout(bottom)
        bottom.addWidget(QLabel(ui_text('当前仅预览。确认后将修改原文件，可按 Ctrl+Z 撤回。')),1)
        self.apply=QPushButton(ui_text('确定并写回原文件'))
        self.apply.setObjectName("primary")
        cancel=QPushButton(ui_text('取消'))
        for b in (cancel,self.apply):
            b.setAutoDefault(False)
            bottom.addWidget(b)
        for signal in (self.window_points.valueChanged,self.multiplier.valueChanged,
                       self.direction.currentIndexChanged,self.compare.currentIndexChanged,self.focus.toggled):
            signal.connect(self.from_fields)
        cancel.clicked.connect(self.reject)
        self.apply.clicked.connect(self.accept)
        self.region.sigRegionChanged.connect(self.from_plot)
        for field in (self.lo,self.hi): field.textChanged.connect(self.from_fields)
        self.x.currentIndexChanged.connect(self.reset_region)
        self.y.currentIndexChanged.connect(self.clear_picks)
        self.method.currentIndexChanged.connect(self.clear_picks)
        self.reset_region()

    def clear_picks(self):
        self.picked.clear()
        self.from_fields()

    def pick_point(self,event):
        if self.method.currentIndex()!=2 or event.button()!=pg.QtCore.Qt.LeftButton: return
        view=self.graph.getViewBox()
        if not view.sceneBoundingRect().contains(event.scenePos()): return
        pos=view.mapSceneToView(event.scenePos())
        dx,dy=view.viewPixelSize()
        if not dx or not dy: return
        x,y=self.doc.data[:,self.x.currentIndex()],self.doc.data[:,self.y.currentIndex()]
        lo,hi=self.region.getRegion()
        distance=np.hypot((x-pos.x())/dx,(y-pos.y())/dy)
        candidates=np.flatnonzero((x>=lo)&(x<=hi)&(distance<=14))
        if not len(candidates): return
        k=int(candidates[np.argmin(distance[candidates])])
        self.picked.symmetric_difference_update({k})
        self.from_fields()

    def reset_region(self):
        self.picked.clear()
        x=self.doc.data[:,self.x.currentIndex()]
        valid=x[np.isfinite(x)]
        if not valid.size: return
        self.region.setRegion((valid.min(),valid.max()))
        self.from_plot()

    def from_plot(self):
        for field,val in zip((self.lo,self.hi),self.region.getRegion()):
            field.blockSignals(True)
            field.setText(str(float(val)))
            field.blockSignals(False)
        self.preview()

    def from_fields(self):
        try:
            lo,hi=float(self.lo.text()),float(self.hi.text())
            if not np.isfinite([lo,hi]).all() or lo>hi: raise ValueError
        except ValueError:
            self.apply.setEnabled(False)
            self.status.setText(ui_text('请输入有效的 X 范围，起点不能大于终点'))
            return
        self.region.blockSignals(True)
        self.region.setRegion((lo,hi))
        self.region.blockSignals(False)
        self.preview()

    def preview(self):
        i,j=self.x.currentIndex(),self.y.currentIndex()
        x,y=self.doc.data[:,i],self.doc.data[:,j]
        method=self.method.currentIndex()
        self.direction.setEnabled(method!=2)
        self.multiplier.setEnabled(method!=2)
        self.hint.setText(ui_message(['高值超过均值 × 倍数，低值低于均值 ÷ 倍数。',
                           '按邻域波动检测，适合高背景或负基线。调低倍数可提高灵敏度。',
                           '单击选区内原始曲线上的点，再次单击取消。至少需要两个未选邻点。'][method]))
        args=(x,y,*self.region.getRegion(),self.window_points.value()|1)
        if method==2:
            self.idx,self.means=replacements(*args,self.picked)
        else:
            fn=local_detect if method==1 else detect
            self.idx,self.means=fn(*args,self.multiplier.value(),('both','high','low')[self.direction.currentIndex()])
        corrected=y.copy()
        corrected[self.idx]=self.means
        self.raw.setData(x,y)
        self.corrected.setData(x,corrected)
        above=y[self.idx]>self.means
        high,low=self.idx[above],self.idx[~above]
        self.markers.setData(x[high],y[high])
        self.low_markers.setData(x[low],y[low])
        mode=self.compare.currentIndex()
        self.raw.setVisible(mode!=2)
        self.markers.setVisible(mode!=2)
        self.low_markers.setVisible(mode!=2)
        self.corrected.setVisible(mode!=1)
        lo,hi=self.region.getRegion()
        mask=np.isfinite(x)&np.isfinite(y)
        if self.focus.isChecked(): mask&=(x>=lo)&(x<=hi)
        if mask.any():
            self.graph.setXRange(float(x[mask].min()),float(x[mask].max()),padding=.035)
            shown=corrected if mode==2 else y
            self.graph.setYRange(float(shown[mask].min()),float(shown[mask].max()),padding=.08)
        note=f'待替换 {len(self.idx)} 点 · 高 {len(high)} / 低 {len(low)}'
        if len(self.idx):
            k=self.idx[0]
            note+=f'\n首个异常点 X = {x[k]:.8g}\n{y[k]:.8g}  →  {self.means[0]:.8g}'
        self.status.setText(ui_message(note if i!=j else '请选择不同的 X 和处理列'))
        self.apply.setEnabled(i!=j and len(self.idx)>0)


class Processing:
    def source_path(self,key):
        path=self.cat.path(self.cat.files[key])
        self.cat.checked_folder(path.parent)
        if path.is_symlink() or not path.is_file(): raise ValueError('请选择项目内的数据文件')
        return path

    def backup_data(self,key):
        if not self.finish_meta(): return
        try:
            path=self.source_path(key)
            dest=path.with_name('[backup]'+path.name)
            data=path.read_bytes()
            if dest.exists(): raise ValueError('同名备份已存在，请先重命名已有备份')
            self.cat.duplicate(key,dest)
            def reverse():
                check(dest,data)
                if len(self.bin_items)>=self.bin_limit: raise ValueError('回收站已满，请先调整上限')
                self.rescan(self.cat.manage([dest]),force=True)

            self.rescan(force=True)

            self.remember('创建数据备份',inverse=reverse)
            self.statusBar().showMessage(ui_message('已备份 · '+dest.name),5000)
        except Exception as exc: self.warn(exc)

    def edit_header(self,key):
        from PySide6.QtWidgets import QTableWidget,QTableWidgetItem,QDialogButtonBox
        if not self.finish_meta(): return
        dialog=None
        try:
            path=self.source_path(key)
            doc=Document(path.read_bytes())
            _,names,start,length=doc.header_info()
            dialog=QDialog(self)
            dialog.setWindowTitle(ui_message('编辑 CSV 表头 · '+path.name))
            layout=QVBoxLayout(dialog)
            overwrite=QCheckBox(ui_text('替换下方原列名所在行（取消勾选则保留该行并新增表头）'))
            overwrite.setChecked(bool(length) and not doc.text[start:start+length].lstrip().startswith('#'))
            if length: layout.addWidget(overwrite)
            else: layout.addWidget(QLabel(ui_text('将在第一行数值前插入表头')))
            table=QTableWidget(len(names),2)
            table.setHorizontalHeaderLabels([ui_text('原列名 / 默认名'),ui_text('新列名')])
            table.horizontalHeader().setStretchLastSection(True)
            for i,name in enumerate(names):
                item=QTableWidgetItem(name)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                table.setItem(i,0,item)
                table.setItem(i,1,QTableWidgetItem(name))
            layout.addWidget(table)
            buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            dialog.resize(480,330)
            while dialog.exec():
                try:
                    new=doc.with_header([table.item(i,1).text() for i in range(len(names))],overwrite.isChecked())
                except ValueError as exc:
                    QMessageBox.warning(dialog,ui_text('检查列名'),ui_message(str(exc)))
                    continue
                if new==doc.raw: return
                if QMessageBox.question(self,ui_text('写回 CSV'),ui_message(f'将修改 {key} 的表头。继续？'),
                                        QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
                self.cat.process(key,doc.raw,new,'header')
                def reverse():
                    self.cat.process(key,new,doc.raw,'undo-header')
                    self.rescan(force=True)
                self.remember('编辑 CSV 表头',inverse=reverse)
                self.rescan(force=True)
                self.statusBar().showMessage(ui_text('表头已更新，可按 Ctrl+Z 撤回'),5000)
                return
        except Exception as exc: self.warn(exc)
        finally:
            if dialog is not None: dialog.deleteLater()

    def clean_data(self,key):
        if not self.finish_meta(): return
        try:
            path=self.source_path(key)
            doc=Document(path.read_bytes())
            dlg=CleanDialog(self,path,doc)
            try:
                if not dlg.exec() or not dlg.apply.isEnabled(): return
                col,idx,means=dlg.y.currentIndex(),dlg.idx,dlg.means
            finally:
                dlg.deleteLater()
            msg=f'{key}\n第 {col+1} 列 · {doc.labels[col]}\n将直接替换 {len(idx)} 个点。建议先右键创建数据备份。继续写回？'
            if QMessageBox.question(self,ui_text('修改原文件'),ui_message(msg),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
            new=doc.changed(col,idx,means)
            old=doc.raw
            self.cat.process(key,old,new,'repair')
            def reverse():
                self.cat.process(key,new,old,'undo-repair')
                self.rescan(force=True)
            self.remember('去除异常点',inverse=reverse)
            self.rescan(force=True)
            self.statusBar().showMessage(ui_message(f'{path.name} · 已替换 {len(idx)} 个点，可按 Ctrl+Z 撤回'),6000)
        except Exception as exc: self.warn(exc)
