from .ui_language import ui_message, ui_text
from .history import editing
from .inspector import InspectorPage
from .layer_tree import LayerTree, LayerFolders
from .catalog import parse_meta
import math
from pathlib import Path
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt,Signal,QSize
from PySide6.QtGui import QColor,QIcon,QPixmap
import pyqtgraph as pg
from . import plotting as pl
from .spectra import read
from .palettes import PaletteDialog
from .theme import theme_tokens


def frame_plot(plot):
    # Draw a full frame without introducing extra ticks or changing the linked axes.
    tokens = theme_tokens()
    ink = tokens['plot_fg'] if tokens['is_dark'] else '#000000'
    plot.getViewBox().setBorder(pg.mkPen(ink, width=1))
    for edge in ('left','bottom','right','top'):
        axis = plot.getAxis(edge)
        axis.setPen(pg.mkPen(ink, width=1))
        axis.setTextPen(tokens['plot_fg'])
        axis.setTickPen(ink)


class SpacedAxis(pg.AxisItem):
    """Measure tick labels with the actual plot font and number formatting."""
    def __init__(self,edge,gap,timer):
        self.gap=gap
        self.timer=timer
        self.extent=0
        super().__init__(edge)

    def generateDrawSpecs(self,painter):
        specs=super().generateDrawSpecs(painter)
        if specs and specs[2]:
            bottom=self.orientation=='bottom'
            ticks=max(rect.height() if bottom else rect.width() for rect,_,_ in specs[2])
            offset=self.style['tickTextOffset'][int(bottom)]
            title=self.label.boundingRect().height()-8 if self.label.isVisible() else 0
            extent=math.ceil(ticks+offset+title+self.gap)
            if self.extent!=extent:
                self.extent=extent
                # Resize after painting; changing the grid inside paint is unsafe.
                self.timer.start()
        return specs


class FixedView(pg.ViewBox):
    """Keep plot navigation explicit while leaving guide handles interactive."""
    def __init__(self):
        super().__init__(enableMenu=False)
        self.setMouseEnabled(x=False,y=False)

    def mouseDragEvent(self,event,axis=None):
        event.accept()

    def wheelEvent(self,event,axis=None):
        event.accept()

    def sync_x(self,source,bounds):
        self.setXRange(*bounds,padding=0)

    def sync_y(self,source,bounds):
        self.setYRange(*bounds,padding=0)


class Canvas(pg.GraphicsLayoutWidget):
    dropped=Signal(list)

    def __init__(self,tree):
        super().__init__()
        # Overlaid ViewBoxes and their children are frequently moved or
        # replaced. Avoid stale BSP entries during the next Windows paint.
        self.scene().setItemIndexMethod(QGraphicsScene.NoIndex)
        self.tree=tree
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def wheelEvent(self,event):
        event.accept()

    def dragEnterEvent(self,e):
        if e.source() is self.tree and e.mimeData().hasUrls(): e.acceptProposedAction()
        else: e.ignore()

    def dragMoveEvent(self,e):
        self.dragEnterEvent(e)

    def dropEvent(self,e):
        if e.source() is self.tree:
            e.acceptProposedAction()
            self.dropped.emit([Path(u.toLocalFile()) for u in e.mimeData().urls()])
        else: e.ignore()


class Layers(LayerFolders):
    def workspace(self,split,scroll):
        from .panels import Board
        from .plot_panel import PlotPanel
        self.board=Board(self)
        self.idle_plot=PlotPanel(self.board,None,{})
        self.idle_plot.setParent(self)
        self.idle_plot.hide()
        self.board.add(self.board.active,{'type':'plot'})
        self.active_plot=self.board.plots()[0]
        self.range_dialog,self.ranges,self.range_error=self.make_range_dialog(
            '绘图范围',[('x','X 轴'),('y','左 Y 轴'),('y2','右 Y 轴')],self.set_ranges)
        from .browser import Browser
        self.center=QStackedWidget()
        self.browser=Browser(self)
        self.center.addWidget(self.browser)
        self.center.addWidget(self.board)
        split.addWidget(self.center)
        right=QSplitter(Qt.Vertical)
        right.setChildrenCollapsible(False)
        self.right_split=right

        info_card=QFrame()
        info_card.setObjectName('inspectorCard')
        info_box=QVBoxLayout(info_card)
        info_box.setContentsMargins(0,0,0,4)
        info_box.setSpacing(0)
        top=QTabWidget()
        top.setObjectName('cardTabs')
        self.info_tabs=top
        top.addTab(scroll,ui_text('实验信息'))
        from .fit_panel import FitPanel
        self.fits=FitPanel(self)
        top.addTab(self.fits,ui_text('拟合结果'))
        from .snr import SNRPanel
        self.snr=SNRPanel(self)
        top.addTab(self.snr,ui_text('信噪比'))
        top.currentChanged.connect(self.snr.refresh)
        info_box.addWidget(top,1)
        right.addWidget(info_card)

        self.lower_card=QFrame()
        self.lower_card.setObjectName('inspectorCard')
        lower_box=QVBoxLayout(self.lower_card)
        lower_box.setContentsMargins(0,0,0,4)
        lower_box.setSpacing(0)
        self.tabs=QTabWidget()
        self.tabs.setObjectName('cardTabs')
        lower_box.addWidget(self.tabs,1)
        self.asset_info=QLabel()
        self.asset_info.setTextFormat(Qt.PlainText)
        self.asset_info.setWordWrap(True)
        self.asset_info.setContentsMargins(12,10,12,10)
        self.asset_info.hide()
        lower_box.addWidget(self.asset_info)
        right.addWidget(self.lower_card)
        right.setMaximumWidth(510)
        split.addWidget(right)
        right.setSizes([265,520])
        tab=InspectorPage()
        box=QVBoxLayout(tab.widget())
        box.setContentsMargins(6,5,6,5)
        self.tabs.addTab(tab,ui_text('图层'))
        tab.setObjectName("layerPanel")
        box.setSpacing(5)
        actions=QHBoxLayout()
        actions.setSpacing(2)
        box.addLayout(actions)
        self.layer_count=QLabel()
        actions.addWidget(self.layer_count)
        actions.addStretch()
        self.layer_tools=[]
        for label,tip,fn in [
                ('↑','上移图层',lambda:self.shift(-1)),('↓','下移图层',lambda:self.shift(1)),
                ('移除','移除当前图层 (Delete)',self.remove_layer),('清空','移除所有图层',self.clear_layers)]:
            btn=QToolButton()
            btn.setText(ui_text(label))
            btn.setToolTip(ui_text(tip))
            btn.clicked.connect(fn)
            actions.addWidget(btn)
            self.layer_tools.append(btn)
        self.stack=LayerTree(self)
        from .theme import ui_icon
        self.folder_button=QToolButton()
        self.folder_button.setIcon(ui_icon('folder_plus',16))
        self.folder_button.setToolTip(ui_text('图层文件夹 · 可多选图层后归组'))
        self.folder_button.clicked.connect(lambda:self.stack.menu(
            self.folder_button.mapToGlobal(self.folder_button.rect().bottomLeft())))
        actions.insertWidget(2,self.folder_button)
        self.stack.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.stack.setTextElideMode(Qt.ElideMiddle)
        self.stack.setIconSize(QSize(12,12))
        self.stack.itemDoubleClicked.connect(self.locate_layer)
        self.stack.removeRequested.connect(self.remove_layer)
        self.stack.setMinimumHeight(84)
        self.stack.currentItemChanged.connect(lambda item,old:self.edit_layer(self.stack.row(item)))
        self.stack.itemChanged.connect(self.visibility)
        box.addWidget(self.stack,1)
        self.editor=QWidget()
        controls=QVBoxLayout(self.editor)
        controls.setContentsMargins(0,0,0,0)
        controls.setSpacing(5)
        style=QHBoxLayout()
        style.setSpacing(5)
        controls.addLayout(style)
        self.layer_details=QWidget()
        grid=QGridLayout(self.layer_details)
        grid.setContentsMargins(0,0,0,0)
        grid.setHorizontalSpacing(5)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(1,1)
        grid.setColumnStretch(3,1)
        self.x,self.y=QComboBox(),QComboBox()
        self.color=QPushButton()
        self.color.setFixedSize(28,24)
        self.color.setToolTip(ui_text('更改曲线颜色'))
        self.color.setAccessibleName(ui_text('曲线颜色'))
        self.color.clicked.connect(self.choose_color)
        self.styleBox=QComboBox()
        self.styleBox.addItems([ui_text(item) for item in ['实线','虚线','点线','点划线']])
        self.widthBox=QDoubleSpinBox()
        self.widthBox.setRange(.1,20)
        self.widthBox.setSingleStep(.2)
        self.widthBox.setSuffix(' px')
        for i,widget in enumerate([QLabel('X'),self.x,QLabel('Y'),self.y]):
            grid.addWidget(widget,0,i)
        self.sideBox=QComboBox()
        self.sideBox.addItems([ui_text(item) for item in ['左 Y 轴','右 Y 轴']])
        self.sideBox.currentIndexChanged.connect(self.set_side)
        self.styleBox.setToolTip(ui_text('线型'))
        self.widthBox.setToolTip(ui_text('线宽'))
        self.sideBox.setToolTip(ui_text('纵坐标轴'))
        self.widthBox.setMinimumWidth(76)
        for widget,stretch in [(self.color,0),(self.styleBox,1),(self.widthBox,1),(self.sideBox,1)]:
            style.addWidget(widget,stretch)
        self.x_conversion=QPushButton()
        self.x_conversion.clicked.connect(self.convert_axis)
        grid.addWidget(self.x_conversion,2,0,1,4)
        self.transform={}
        for key,title,row,col in [('scale','倍率',1,0),('offset','偏移',1,2)]:
            field=QLineEdit()
            grid.addWidget(QLabel(ui_text(title)),row,col)
            grid.addWidget(field,row,col+1)
            field.editingFinished.connect(self.set_style)
            self.transform[key]=field
        for combo in (self.x,self.y,self.styleBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.currentIndexChanged.connect(self.set_style)
        self.widthBox.valueChanged.connect(self.set_style)
        self.residual_toggle=QCheckBox(ui_text('显示残差'))
        self.residual_mode=QComboBox()
        self.residual_mode.addItems([ui_text(item) for item in ['残差叠加','残差分行']])
        self.residual_mode.setToolTip(ui_text('所有已勾选的拟合共用纵轴尺度。左右并排时各列独立显示。'))
        self.residual_toggle.setToolTip(ui_text('在主图上方显示实验值 − 拟合值，使用原始强度'))
        options=QHBoxLayout()
        options.setSpacing(5)
        controls.addLayout(options)
        self.details_button=QToolButton()
        self.details_button.setText(ui_text('数据与变换'))
        self.details_button.setToolTip(ui_text('选择 X、Y 列，设置倍率与偏移'))
        self.details_button.setCheckable(True)
        self.details_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.details_button.setArrowType(Qt.RightArrow)
        self.details_button.toggled.connect(self.toggle_layer_details)
        options.addWidget(self.details_button)
        options.addStretch()
        options.addWidget(self.residual_toggle)
        options.addWidget(self.residual_mode)
        controls.addWidget(self.layer_details)
        self.layer_details.hide()
        self.residual_toggle.clicked.connect(self.set_residual)
        self.residual_mode.activated.connect(self.set_residual)
        self.residual_toggle.hide()
        self.residual_mode.hide()
        box.addWidget(self.editor)
        axes=InspectorPage()
        form=QFormLayout(axes.widget())
        form.setVerticalSpacing(4)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.axes={}
        for k,label in [('title','图表标题'),('x','横轴'),('xu','单位'),('y','左 Y 轴'),('yu','左轴单位'),('y2','右 Y 轴'),('y2u','右轴单位')]:
            field=QLineEdit(self.cfg[k])
            self.axes[k]=field
            form.addRow(ui_text(label),field)
            field.editingFinished.connect(self.axis_changed)
        self.tabs.addTab(axes,ui_text('坐标轴'))
        self.tabs.addTab(self.guides,ui_text('辅助线与文本'))
        from .legend import LegendPanel
        self.legend_panel=LegendPanel(self)
        self.tabs.addTab(self.legend_panel,ui_text('图例'))
        self.edit_layer(-1)
        return right

    @editing('坐标轴')
    def axis_changed(self):
        self.cfg.update({k:v.text() for k,v in self.axes.items()})
        self.draw()

    @editing('绘图区字号')
    def edit_plot_fonts(self):
        self.plot_options('fonts','绘图区字号',[
            ('title','图表标题'),('axis','坐标轴标题与单位'),('ticks','坐标刻度'),
            ('legend','图例与首行说明'),('guide','辅助线坐标')],pl.FONT_DEFAULTS,pl.fonts(self.cfg))

    @editing('坐标轴与外边距')
    def edit_plot_spacing(self):
        self.plot_options('spacing','坐标轴与外边距',[
            ('x_ticks','X 轴线到刻度数字'),('x_title','X 刻度数字到轴标题'),
            ('y_ticks','Y 轴线到刻度数字'),('y_title','Y 刻度数字到轴标题'),
            ('left','左外边距'),('right','右外边距'),('top','上外边距'),('bottom','下外边距')],
            {},pl.spacing(self.cfg))

    def plot_options(self,option,title,labels,defaults,initial):
        dialog=QDialog(self)
        dialog.setWindowTitle(ui_text(title))
        form=QFormLayout(dialog)
        fields={}
        for key,label in labels:
            field=QSpinBox()
            field.setObjectName(key)
            if option=='spacing':
                field.setRange(-1,pl.SPACING_LIMITS[key])
                field.setSpecialValueText(ui_text('自动'))
            else:
                field.setRange(6,36)
            field.setSuffix(' pt')
            field.setValue(initial.get(key,-1))
            form.addRow(ui_text(label),field)
            fields[key]=field
        hint=('左右 Y 轴共用间距。外边距应用于整张图。' if option=='spacing' else
              '应用于当前绘图和图片导出。图内说明文本保留各自字号。')
        form.addRow(QLabel(ui_text(hint)))
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel|QDialogButtonBox.RestoreDefaults)
        form.addRow(buttons)
        previous=self.cfg.get(option)
        def preview():
            values={k:b.value() for k,b in fields.items() if b.value()>=0}
            if values==defaults:
                self.cfg.pop(option,None)
            else:
                self.cfg[option]=values
            self.draw()
        def reset():
            for k,b in fields.items():
                b.blockSignals(True)
                b.setValue(defaults.get(k,-1))
                b.blockSignals(False)
            preview()
        for field in fields.values(): field.valueChanged.connect(preview)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(reset)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        try:
            if not dialog.exec():
                if previous is None: self.cfg.pop(option,None)
                else: self.cfg[option]=previous
                self.draw()
        finally:
            dialog.deleteLater()

    def make_range_dialog(self,title,axes,accept):
        dialog=QDialog(self)
        dialog.setWindowTitle(ui_text(title))
        dialog.setMinimumWidth(410)
        grid=QGridLayout(dialog)
        fields={}
        for col,title in enumerate(['坐标轴','下限','上限']): grid.addWidget(QLabel(ui_text(title)),0,col)
        for row,(key,title) in enumerate(axes,1):
            grid.addWidget(QLabel(ui_text(title)),row,0)
            fields[key]=[]
            for col in [1,2]:
                field=QLineEdit()
                field.setPlaceholderText(ui_text('自动'))
                fields[key].append(field)
                grid.addWidget(field,row,col)
        error=QLabel()
        grid.addWidget(error,4,0,1,3)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel|QDialogButtonBox.Reset)
        buttons.button(QDialogButtonBox.Reset).setProperty('fixedCaption','全部自动')
        buttons.button(QDialogButtonBox.Reset).setText(ui_text('全部自动'))
        buttons.button(QDialogButtonBox.Reset).clicked.connect(lambda:[b.clear() for pair in fields.values() for b in pair])
        buttons.accepted.connect(accept)
        buttons.rejected.connect(dialog.reject)
        grid.addWidget(buttons,5,0,1,3)
        return dialog,fields,error

    def sync_ranges(self):
        for k,(low,high) in self.ranges.items():
            lo,_,hi=(self.cfg.get(k+'r') or '').partition(',')
            low.setText(lo)
            high.setText(hi)

    def edit_ranges(self):
        if not self.mode.value():
            return self.edit_preview_range()
        self.sync_ranges()
        self.range_error.setText(ui_text('上下限同时留空时自动调整'))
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
            return self.range_error.setText(ui_text('请填写递增的数字上下限，或同时留空'))
        self.cfg=cfg
        self.range_dialog.accept()
        self.active_plot.apply_ranges()

    @editing('自动范围')
    def fit(self):
        for k,fields in self.ranges.items():
            self.cfg[k+'r']=''
            for box in fields: box.clear()
        self.active_plot.apply_ranges()

    def drop_layers(self,paths):
        if not self.cat: return
        try:
            keys=[p.resolve().relative_to(self.cat.root).as_posix() for p in paths]
        except (ValueError,OSError,RuntimeError):
            return self.statusBar().showMessage(ui_text('请拖入当前项目内的光谱'))
        self.add_layers(keys)

    def add_selected(self):
        self.add_layers([r['id'] for r in self.selected()])

    def locate_layer(self,item):
        i=self.stack.row(item)
        if i<0 or not self.finish_meta(): return
        if self.layers[i].get('source')=='parameters':
            return self.board.parameters.open_table(self.layers[i]['set_id'])
        key=self.layers[i]['id']
        node=self.items.get(key)
        if node is None:
            return self.statusBar().showMessage(ui_text('原始光谱缺失，请检查项目文件'),4500)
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
        if self.active_plot is self.idle_plot and not self.board.target_plot(): return
        if any(l.get('source')=='parameters' for l in self.layers):
            return self.warn(ui_text('X 轴不兼容，请另开面板'))
        if len(self.layers)+len(keys)>self.max_layers:
            self.statusBar().showMessage(ui_message(f'图层上限为 {self.max_layers}，可在“编辑 → 首选项”调整。此次未添加。'),6500)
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
        if errors: self.statusBar().showMessage(ui_message(errors[0]))

    @editing('曲线色系')
    def choose_palette(self):
        if not self.layers:
            self.statusBar().showMessage(ui_text('请先添加图层'),3000)
            return
        dialog=PaletteDialog(self)
        if dialog.exec():
            for index,color in dialog.selection():
                self.layers[index]['color']=color
            self.render_layers()
        dialog.deleteLater()

    def toggle_layer_details(self,expanded):
        self.details_button.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.layer_details.setVisible(expanded)

    def render_layers(self,index=None,*,axis_change=False,redraw=True):
        if 'original_axis' in self.cfg and all(l.get('x_mode','raw')=='raw' for l in self.layers):
            title,unit,limits=self.cfg.pop('original_axis')
            self.set_x_display(title,unit,limits)
        if index is None: index=max(0,self.stack.currentRow())
        self.stack.blockSignals(True)
        self.stack.reset_items()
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
            side='右' if layer.get('side')=='right' else '左'
            parameter=layer.get('source')=='parameters'
            column=ui_text('参数') if parameter else f"Y{layer['y']+1}"
            detail=f"{side}轴 · {column}"
            if 'fit' not in layer and not parameter:
                text+=f"  ·  {column}"
            item=self.stack.leaf(layer,QIcon(icon),f"{side}  {text}")
            item.setSizeHint(0,QSize(1,max(28,self.stack.fontMetrics().height()+10)))
            item.setToolTip(0,ui_message(f"{text}\n{key}\n{detail} · 双击定位源光谱"))
            if parameter: item.setToolTip(0,text+'\n'+ui_text('双击查看参数表'))
            item.setCheckState(0,Qt.Checked if layer['visible'] else Qt.Unchecked)
            item.setFlags(item.flags() & ~Qt.ItemIsDropEnabled)
        for folder in self.stack.folders.values():
            self.stack.style_folder(folder)
        self.active_plot.folded.intersection_update(self.stack.folders)
        self.stack.setCurrentRow(min(index,len(self.layers)-1))
        self.stack.blockSignals(False)
        self.edit_layer(self.stack.currentRow())
        if self.stack.currentItem():
            self.stack.scrollToItem(self.stack.currentItem())
        if not redraw: return
        if axis_change: self.draw(axis_change=True)
        else: self.draw()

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
        if i<0 or self.layers[i].get('output') not in ('拟合强度','拟合值') or self.layers[i].get('component') is not None: return
        self.layers[i]['residual']=self.residual_toggle.isChecked()
        self.cfg['split_residuals']=bool(self.residual_mode.currentIndex())
        self.draw()

    def edit_layer(self,i):
        self.layer_count.setText(ui_text('图层') + f' {len(self.layers)}')
        item=self.stack.currentItem()
        parent=(item.parent() if item else None) or self.stack.invisibleRootItem()
        row=parent.indexOfChild(item) if item else -1
        self.folder_button.setEnabled(bool(self.layers))
        for button,enabled in zip(self.layer_tools,(row>0,0<=row<parent.childCount()-1,i>=0,bool(self.layers))):
            button.setEnabled(enabled)
        self.editor.setVisible(i>=0)
        fit=i>=0 and self.layers[i].get('output') in ('拟合强度','拟合值') and self.layers[i].get('component') is None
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
            mode=layer.get('x_mode','raw')
            caption={'raw':'原始列','raman':f"拉曼位移 · {layer.get('laser_nm')} nm",'wavenumber':'绝对波数'}
            self.x_conversion.setText(ui_text('横坐标变换 · ')+ui_message(caption.get(mode,'未知'))+'…')
            self.color.setStyleSheet('background:'+layer['color']+';border:1px solid #adbfcb;border-radius:4px')
            self.sideBox.setCurrentIndex(int(layer.get("side")=="right"))
            self.styleBox.setCurrentIndex(pl.STYLES.index(pl.line_style(layer)))
            self.widthBox.setValue(layer['width'])
            for k,b in self.transform.items(): b.setText(str(layer[k]))
            if layer.get('source')=='parameters':
                self.x_conversion.setText(ui_text('参数映射与点样式…'))
                for j,box in enumerate((self.x,self.y)):
                    box.setEnabled(False)
                    box.addItems([layer['mapping']['xkey'],layer['mapping']['ykey']])
                    box.setCurrentIndex(j)
                return
            labels=read(self.cat.path(self.cat.files[layer['id']]))[0]
            for k,b in [('x',self.x),('y',self.y)]:
                b.setEnabled('fit' not in layer)
                b.setProperty('userItems',True)
                b.addItems(labels)
                b.setCurrentIndex(layer[k] if 0<=layer[k]<len(labels) else -1)
            if min(self.x.currentIndex(),self.y.currentIndex())<0:
                self.statusBar().showMessage(ui_text('光谱列号超出范围，请重新选择 X、Y 列'))
            elif 'fit' in layer:
                self.y.setItemText(layer['y'],ui_text(layer['output']))
        except Exception as exc:
            self.editor.setEnabled(False)
            self.statusBar().showMessage(ui_message(str(exc)))
        finally: self.updating=False

    def set_x_display(self,title,unit,limits):
        self.cfg.update(x=title,xu=unit,xr=limits)
        self.axes['x'].setText(title)
        self.axes['xu'].setText(unit)
        for field,val in zip(self.ranges['x'],(limits or ',').split(',')):
            field.setText(val)

    @editing('横坐标变换')
    def convert_axis(self):
        i=self.stack.currentRow()
        if i<0 or not self.finish_meta(): return
        layer=self.layers[i]
        if layer.get('source')=='parameters':
            return self.board.parameters.edit_layer(i)
        if not self.cat or layer['id'] not in self.cat.files:
            return self.warn('找不到图层对应的光谱，请刷新项目')
        row=self.cat.files[layer['id']]
        meta=parse_meta(row['meta'])
        dialog=QDialog(self)
        dialog.setWindowTitle(ui_text('横坐标变换'))
        form=QFormLayout(dialog)
        modes=['raw','raman','wavenumber']
        choice=QComboBox()
        choice.addItems([ui_text(item) for item in ['原始列','波长 (nm) → 拉曼位移 (cm⁻¹)','波长 (nm) → 绝对波数 (cm⁻¹)']])
        choice.setCurrentIndex(modes.index(layer.get('x_mode','raw')))
        laser=QLineEdit(str(layer.get('laser_nm',meta.get('excitation',''))))
        form.addRow(ui_text('X 列'),QLabel(self.x.currentText()))
        form.addRow(ui_text('显示方式'),choice)
        form.addRow(ui_text('激发波长 (nm)'),laser)
        laser.setEnabled(choice.currentIndex()==1)
        choice.currentIndexChanged.connect(lambda k:laser.setEnabled(k==1))
        form.addRow(QLabel(ui_text('仅变换当前图层。请确保叠加曲线使用相同坐标。')))
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        try:
            while dialog.exec():
                mode=modes[choice.currentIndex()]
                settings={'x_mode':mode}
                try:
                    if mode=='raman':
                        settings['laser_nm']=float(laser.text().strip().lower().removesuffix('nm'))
                    array=read(self.cat.path(row))[1]
                    pl.check_columns(layer,array.shape[1])
                    pl.transform_x(array[:,layer['x']],settings)
                except (ValueError,OSError) as exc:
                    QMessageBox.warning(self,ui_text('请检查波长或 X 列'),ui_message(str(exc)))
                    continue
                if mode==layer.get('x_mode','raw') and settings.get('laser_nm')==layer.get('laser_nm'):
                    return
                if not any(l.get('x_mode','raw')!='raw' for l in self.layers):
                    self.cfg['original_axis']=[self.cfg['x'],self.cfg['xu'],self.cfg['xr']]
                layer.pop('laser_nm',None)
                layer.update(settings)
                active={l.get('x_mode','raw') for l in self.layers}-{ 'raw' }
                if active:
                    title='Raman shift' if active=={'raman'} else 'Wavenumber'
                    if len(active)>1: title='Raman shift / Wavenumber'
                    self.set_x_display(title,'cm⁻¹','')
                self.render_layers(i)
                return
        finally:
            dialog.deleteLater()

    @editing('左右轴')
    def set_side(self,index):
        i=self.stack.currentRow()
        if self.updating or i<0: return
        self.layers[i]['side']='right' if index else 'left'
        self.render_layers(i,axis_change=True)

    @editing('图层颜色')
    def choose_color(self):
        i=self.stack.currentRow()
        if i<0: return
        color=QColorDialog.getColor(QColor(self.layers[i]['color']),self)
        if color.isValid():
            self.layers[i]['color']=color.name()
            self.color.setStyleSheet('background:'+color.name()+';border:1px solid #adbfcb;border-radius:4px')
            pix=QPixmap(14,14)
            pix.fill(color)
            self.stack.blockSignals(True)
            self.stack.item(i).setIcon(0,QIcon(pix))
            self.stack.blockSignals(False)
            self.update_pen(i)

    def update_pen(self,i):
        if self.layers[i].get('source')=='parameters': return self.draw()
        if i not in self.curve_items: return
        layer=self.layers[i]
        styles=dict(zip(['-','--',':','-.'],[Qt.SolidLine,Qt.DashLine,Qt.DotLine,Qt.DashDotLine]))
        self.curve_items[i].setPen(pg.mkPen(layer['color'],width=layer['width'],style=styles[pl.line_style(layer)]))
        if i in self.residual_items:
            self.residual_items[i].setPen(pg.mkPen(layer['color'],width=layer['width'],style=styles[pl.line_style(layer)]))

    @editing('图层样式')
    def set_style(self):
        i=self.stack.currentRow()
        if self.updating or i<0: return
        if min(self.x.currentIndex(),self.y.currentIndex())<0: return
        try: values={k:float(b.text()) for k,b in self.transform.items()}
        except ValueError: return self.statusBar().showMessage(ui_text('倍率和偏移需要数字'))
        if not all(map(math.isfinite,values.values())):
            return self.statusBar().showMessage(ui_text('倍率和偏移需要有限数值'))
        data_changed=self.layers[i]['x']!=self.x.currentIndex() or any(self.layers[i][k]!=v for k,v in values.items())
        changed=self.layers[i]['y']!=self.y.currentIndex()
        self.layers[i].update(values,x=self.x.currentIndex(),y=self.y.currentIndex(),
                              style=pl.STYLES[self.styleBox.currentIndex()],width=self.widthBox.value())
        if changed: self.render_layers(i)
        elif data_changed: self.draw()
        else: self.update_pen(i)
