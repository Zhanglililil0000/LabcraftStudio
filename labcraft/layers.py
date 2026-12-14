from .history import editing
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt,Signal
from PySide6.QtGui import QColor,QIcon,QPixmap
import pyqtgraph as pg
from . import plotting as pl
from .spectra import read
from .palettes import PaletteDialog


def frame_plot(plot):
    # Draw a full frame without introducing extra ticks or changing the linked axes.
    plot.getViewBox().setBorder(pg.mkPen('#000000', width=1))
    for edge in ('left','bottom','right','top'):
        plot.getAxis(edge).setPen(pg.mkPen('#000000', width=1))


class FixedView(pg.ViewBox):
    """Keep plot navigation explicit while leaving guide handles interactive."""
    def __init__(self):
        super().__init__(enableMenu=False)
        self.setMouseEnabled(x=False,y=False)

    def mouseDragEvent(self,event,axis=None):
        event.accept()

    def wheelEvent(self,event,axis=None):
        event.accept()


class Canvas(pg.GraphicsLayoutWidget):
    dropped=Signal(list)

    def __init__(self,tree):
        super().__init__()
        self.tree=tree
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def wheelEvent(self,event):
        event.accept()

    def dragEnterEvent(self,e):
        if e.source() is self.tree: e.acceptProposedAction()
        else: e.ignore()

    def dragMoveEvent(self,e):
        self.dragEnterEvent(e)

    def dropEvent(self,e):
        if e.source() is self.tree:
            e.acceptProposedAction()
            self.dropped.emit([Path(u.toLocalFile()) for u in e.mimeData().urls()])
        else: e.ignore()


class LayerList(QListWidget):
    removeRequested=Signal()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Delete:
            self.removeRequested.emit()
            return
        super().keyPressEvent(event)


class Layers:
    def workspace(self,split,scroll):
        self.layers=[]
        self.graph=Canvas(self.tree)
        self.graph.host=self
        self.graph.dropped.connect(self.drop_layers)
        self.graph.scene().sigMouseMoved.connect(self.position)
        center=QWidget()
        body=QVBoxLayout(center)
        body.setContentsMargins(4,4,4,4)
        self.range_dialog=QDialog(self)
        self.range_dialog.setWindowTitle('绘图范围')
        self.range_dialog.setMinimumWidth(410)
        grid=QGridLayout(self.range_dialog)
        self.ranges={}
        for col,title in enumerate(['坐标轴','下限','上限']): grid.addWidget(QLabel(title),0,col)
        for row,(key,title) in enumerate([('x','X 轴'),('y','左 Y 轴'),('y2','右 Y 轴')],1):
            grid.addWidget(QLabel(title),row,0)
            self.ranges[key]=[]
            for col in [1,2]:
                field=QLineEdit()
                field.setPlaceholderText('自动')
                self.ranges[key].append(field)
                grid.addWidget(field,row,col)
        self.range_error=QLabel()
        grid.addWidget(self.range_error,4,0,1,3)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel|QDialogButtonBox.Reset)
        buttons.button(QDialogButtonBox.Reset).setText('全部自动')
        buttons.button(QDialogButtonBox.Reset).clicked.connect(lambda:[b.clear() for pair in self.ranges.values() for b in pair])
        buttons.accepted.connect(self.set_ranges)
        buttons.rejected.connect(self.range_dialog.reject)
        grid.addWidget(buttons,5,0,1,3)
        self.chart_title=QLabel()
        self.chart_title.setTextFormat(Qt.PlainText)
        self.chart_title.setAlignment(Qt.AlignCenter)
        self.chart_title.setStyleSheet('font-size:17px;font-weight:600;color:#152c40;background:white;padding:5px')
        self.chart_title.setWordWrap(True)
        self.chart_title.hide()
        body.addWidget(self.chart_title)
        body.addWidget(self.graph,1)
        from .browser import Browser
        self.center=QStackedWidget()
        self.browser=Browser(self)
        self.center.addWidget(self.browser)
        self.center.addWidget(center)
        split.addWidget(self.center)
        right=QSplitter(Qt.Vertical)
        top=QTabWidget()
        self.info_tabs=top
        top.addTab(scroll,'实验信息')
        from .fit_panel import FitPanel
        self.fits=FitPanel(self)
        top.addTab(self.fits,'拟合结果')
        right.addWidget(top)
        self.tabs=QTabWidget()
        right.addWidget(self.tabs)
        right.setMaximumWidth(510)
        split.addWidget(right)
        right.setSizes([265,520])
        tab=QWidget()
        box=QVBoxLayout(tab)
        box.setContentsMargins(6,5,6,5)
        self.tabs.addTab(tab,'图层')
        self.stack=LayerList()
        self.stack.itemDoubleClicked.connect(self.locate_layer)
        self.stack.removeRequested.connect(self.remove_layer)
        self.stack.setMinimumHeight(76)
        self.stack.setDragDropMode(QAbstractItemView.InternalMove)
        self.stack.model().rowsMoved.connect(self.reorder)
        self.stack.currentRowChanged.connect(self.edit_layer)
        self.stack.itemChanged.connect(self.visibility)
        box.addWidget(self.stack,1)
        buttons=QHBoxLayout()
        for label,fn in [('＋ 选中',self.add_selected),('↑',lambda:self.shift(-1)),('↓',lambda:self.shift(1)),('移除',self.remove_layer),('清空',self.clear_layers)]:
            btn=QPushButton(label)
            btn.setMinimumWidth(26)
            btn.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
            btn.clicked.connect(fn)
            buttons.addWidget(btn)
        buttons.setStretch(0,3)
        buttons.setStretch(1,1)
        buttons.setStretch(2,1)
        buttons.setStretch(3,2)
        buttons.setStretch(4,2)
        box.addLayout(buttons)
        self.editor=QWidget()
        grid=QGridLayout(self.editor)
        grid.setContentsMargins(0,0,0,0)
        self.x,self.y=QComboBox(),QComboBox()
        self.color=QPushButton('颜色')
        self.color.clicked.connect(self.choose_color)
        self.styleBox=QComboBox()
        self.styleBox.addItems(['实线','虚线','点线','点划线'])
        self.widthBox=QDoubleSpinBox()
        self.widthBox.setRange(.1,20)
        self.widthBox.setSingleStep(.2)
        self.widthBox.setSuffix(' px')
        for i,widget in enumerate([QLabel('X'),self.x,QLabel('Y'),self.y]):
            grid.addWidget(widget,0,i)
        grid.addWidget(self.color,1,0,1,2)
        grid.addWidget(self.styleBox,1,2,1,2)
        grid.addWidget(QLabel('线宽'),2,0)
        grid.addWidget(self.widthBox,2,1)
        self.sideBox=QComboBox()
        self.sideBox.addItems(['左 Y 轴','右 Y 轴'])
        self.sideBox.currentIndexChanged.connect(self.set_side)
        grid.addWidget(self.sideBox,2,2,1,2)
        self.transform={}
        for key,title,row,col in [('scale','倍率',3,0),('offset','偏移',3,2)]:
            field=QLineEdit()
            grid.addWidget(QLabel(title),row,col)
            grid.addWidget(field,row,col+1)
            field.editingFinished.connect(self.set_style)
            self.transform[key]=field
        for combo in (self.x,self.y,self.styleBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.currentIndexChanged.connect(self.set_style)
        self.widthBox.valueChanged.connect(self.set_style)
        self.residual_toggle=QCheckBox('显示残差')
        self.residual_mode=QComboBox()
        self.residual_mode.addItems(['残差叠加','残差分行'])
        self.residual_mode.setToolTip('所有已勾选的拟合共用纵轴尺度。左右并排时各列独立显示。')
        self.residual_toggle.setToolTip('在主图上方显示实验值 − 拟合值，使用原始强度')
        grid.addWidget(self.residual_toggle,4,0,1,2)
        grid.addWidget(self.residual_mode,4,2,1,2)
        self.residual_toggle.clicked.connect(self.set_residual)
        self.residual_mode.activated.connect(self.set_residual)
        self.residual_toggle.hide()
        self.residual_mode.hide()
        box.addWidget(self.editor)
        axes=QWidget()
        form=QFormLayout(axes)
        self.axes={}
        for k,label in [('title','图表标题'),('x','横轴'),('xu','单位'),('y','左 Y 轴'),('yu','左轴单位'),('y2','右 Y 轴'),('y2u','右轴单位')]:
            field=QLineEdit(self.cfg[k])
            self.axes[k]=field
            form.addRow(label,field)
            field.editingFinished.connect(self.axis_changed)
        self.tabs.addTab(axes,'坐标轴')
        from .guides import Guides
        self.guides=Guides(self)
        self.tabs.addTab(self.guides,'辅助线与文本')
        from .legend import LegendPanel
        self.legend_panel=LegendPanel(self)
        self.tabs.addTab(self.legend_panel,'图例')
        self.edit_layer(-1)
        return right

    @editing('坐标轴')
    def axis_changed(self):
        self.cfg.update({k:v.text() for k,v in self.axes.items()})
        self.draw()

    def edit_ranges(self):
        for k,pair in self.ranges.items():
            for field,value in zip(pair,(self.cfg[k+'r'] or ',').split(',')):
                field.setText(value)
        self.range_error.setText('上下限同时留空时自动调整')
        self.range_dialog.exec()

    @editing('绘图范围')
    def set_ranges(self):
        cfg=self.cfg.copy()
        try:
            for k,fields in self.ranges.items():
                values=[b.text().strip() for b in fields]
                cfg[k+'r']=','.join(values) if any(values) else ''
                pl.limits(cfg,k)
        except ValueError:
            return self.range_error.setText('请填写递增的数字上下限，或同时留空')
        self.cfg=cfg
        self.range_dialog.accept()
        self.draw()

    @editing('自动范围')
    def fit(self):
        for k,fields in self.ranges.items():
            self.cfg[k+'r']=''
            for box in fields: box.clear()
        self.draw()

    def drop_layers(self,paths):
        self.add_layers([p.relative_to(self.cat.root).as_posix() for p in paths])

    def add_selected(self):
        self.add_layers([r['id'] for r in self.selected()])

    def locate_layer(self,item):
        i=self.stack.row(item)
        if i<0 or not self.finish_meta(): return
        key=self.layers[i]['id']
        node=self.items.get(key)
        if node is None:
            return self.statusBar().showMessage('原始光谱缺失，请检查项目文件',4500)
        if self.search.text(): self.search.clear()
        parent=node.parent()
        while parent:
            parent.setExpanded(True)
            parent=parent.parent()
        self.tree.clearSelection()
        self.tree.setCurrentItem(node)
        node.setSelected(True)
        self.tree.scrollToItem(node)
        self.info_tabs.setCurrentIndex(0)
        self.inspect()

    def new_layer(self,key,i):
        colors=self.cfg['color'].split(',')
        return dict(id=key,side="left",visible=True,x=0,y=1,color=colors[i%len(colors)].strip(),
                    width=float(self.cfg['width']),style=self.cfg['style'],scale=1.,offset=0.)

    @editing('添加图层')
    def add_layers(self,keys,name=None):
        if len(self.layers)+len(keys)>self.max_layers:
            self.statusBar().showMessage(f'图层上限为 {self.max_layers}，可在“编辑 → 首选项”调整。此次未添加。',6500)
            return
        errors=[]
        for key in keys:
            if key not in self.cat.files:
                errors.append('只能添加已还原的项目数据')
                continue
            try: read(self.cat.path(self.cat.files[key]))
            except Exception as exc:
                errors.append(f'{key} · {exc}')
                continue
            layer=self.new_layer(key,len(self.layers))
            if name: layer['name']=name
            self.layers.append(layer)
        if keys and len(errors)<len(keys): self.mode.setValue(1)
        self.tabs.setCurrentIndex(0)
        self.render_layers(len(self.layers)-1)
        if errors: self.statusBar().showMessage(errors[0])

    @editing('曲线色系')
    def choose_palette(self):
        if not self.layers:
            self.statusBar().showMessage('请先添加图层',3000)
            return
        dialog=PaletteDialog(self)
        if dialog.exec():
            for index,color in dialog.selection():
                self.layers[index]['color']=color
            self.render_layers()
        dialog.deleteLater()

    def render_layers(self,index=None):
        if index is None: index=max(0,self.stack.currentRow())
        self.stack.blockSignals(True)
        self.stack.clear()
        from collections import Counter
        names=Counter(Path(l['id']).name for l in self.layers)
        for layer in self.layers:
            key=layer['id']
            icon=QPixmap(14,14)
            icon.fill(QColor(layer['color']))
            text=Path(key).name if key in self.cat.files else '缺失 · '+key
            if layer.get('name'): text=layer['name']
            elif names[Path(key).name]>1:
                text+=f"   ·   {Path(key).parent.name or '/'}"
            text=('右  ' if layer.get('side')=='right' else '左  ')+text+f"   ·   Y{layer['y']+1}" 
            item=QListWidgetItem(QIcon(icon),text,self.stack)
            item.setToolTip(key)
            item.setCheckState(Qt.Checked if layer['visible'] else Qt.Unchecked)
            item.setFlags(item.flags() & ~Qt.ItemIsDropEnabled)
        self.stack.setCurrentRow(min(index,len(self.layers)-1))
        self.stack.blockSignals(False)
        self.edit_layer(self.stack.currentRow())
        self.draw()

    @editing('图层可见性')
    def visibility(self,item):
        self.layers[self.stack.row(item)]['visible']=item.checkState()==Qt.Checked
        self.draw()

    @editing('图层顺序')
    def reorder(self,parent,start,end,dest,row):
        self.layers.insert(row-int(row>start),self.layers.pop(start))
        self.draw()

    @editing('图层顺序')
    def shift(self,direction):
        i=self.stack.currentRow()
        if i>=0 and 0<=i+direction<len(self.layers):
            self.layers.insert(i+direction,self.layers.pop(i))
            self.render_layers(i+direction)

    @editing('移除图层')
    def remove_layer(self):
        i=self.stack.currentRow()
        if i>=0:
            self.layers.pop(i)
            self.render_layers(i)

    @editing('清空图层')
    def clear_layers(self):
        self.layers.clear()
        self.render_layers()

    @editing('残差显示')
    def set_residual(self):
        i=self.stack.currentRow()
        if i<0 or self.layers[i].get('output')!='拟合强度' or self.layers[i].get('component') is not None: return
        self.layers[i]['residual']=self.residual_toggle.isChecked()
        self.cfg['split_residuals']=bool(self.residual_mode.currentIndex())
        self.draw()

    def edit_layer(self,i):
        fit=i>=0 and self.layers[i].get('output')=='拟合强度' and self.layers[i].get('component') is None
        self.residual_toggle.setVisible(fit)
        self.residual_mode.setVisible(fit)
        self.residual_toggle.setChecked(fit and self.layers[i].get('residual',False))
        self.residual_mode.setCurrentIndex(int(self.cfg.get('split_residuals',False)))
        self.editor.setEnabled(i>=0)
        self.updating=True
        try:
            self.x.clear()
            self.y.clear()
            if i<0: return
            layer=self.layers[i]
            self.color.setStyleSheet('background:'+layer['color']+';color:white')
            self.sideBox.setCurrentIndex(int(layer.get("side")=="right"))
            self.styleBox.setCurrentIndex(['-','--',':','-.'].index(layer['style']))
            self.widthBox.setValue(layer['width'])
            for k,b in self.transform.items(): b.setText(str(layer[k]))
            labels=read(self.cat.path(self.cat.files[layer['id']]))[0]
            for k,b in [('x',self.x),('y',self.y)]:
                b.setEnabled('fit' not in layer)
                b.addItems(labels)
                b.setCurrentIndex(layer[k])
            if 'fit' in layer:
                self.y.setItemText(layer['y'],layer['output'])
        except Exception as exc:
            self.editor.setEnabled(False)
            self.statusBar().showMessage(str(exc))
        finally: self.updating=False

    @editing('左右轴')
    def set_side(self,index):
        i=self.stack.currentRow()
        if self.updating or i<0: return
        self.layers[i]['side']='right' if index else 'left'
        self.render_layers(i)

    @editing('图层颜色')
    def choose_color(self):
        i=self.stack.currentRow()
        if i<0: return
        color=QColorDialog.getColor(QColor(self.layers[i]['color']),self)
        if color.isValid():
            self.layers[i]['color']=color.name()
            self.color.setStyleSheet('background:'+color.name()+';color:white')
            pix=QPixmap(14,14)
            pix.fill(color)
            self.stack.blockSignals(True)
            self.stack.item(i).setIcon(QIcon(pix))
            self.stack.blockSignals(False)
            self.update_pen(i)

    def update_pen(self,i):
        if i not in self.curve_items: return
        layer=self.layers[i]
        styles=dict(zip(['-','--',':','-.'],[Qt.SolidLine,Qt.DashLine,Qt.DotLine,Qt.DashDotLine]))
        self.curve_items[i].setPen(pg.mkPen(layer['color'],width=layer['width'],style=styles[layer['style']]))
        if i in self.residual_items:
            self.residual_items[i].setPen(pg.mkPen(layer['color'],width=layer['width'],style=styles[layer['style']]))

    @editing('图层样式')
    def set_style(self):
        i=self.stack.currentRow()
        if self.updating or i<0: return
        try: values={k:float(b.text()) for k,b in self.transform.items()}
        except ValueError: return self.statusBar().showMessage('倍率和偏移需要数字')
        data_changed=self.layers[i]['x']!=self.x.currentIndex() or any(self.layers[i][k]!=v for k,v in values.items())
        changed=self.layers[i]['y']!=self.y.currentIndex()
        self.layers[i].update(values,x=self.x.currentIndex(),y=self.y.currentIndex(),
                              style=['-','--',':','-.'][self.styleBox.currentIndex()],width=self.widthBox.value())
        if changed: self.render_layers(i)
        elif data_changed: self.draw()
        else: self.update_pen(i)
