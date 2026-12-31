from .ui_language import ui_message, ui_text
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QThreadPool, QSize, Signal
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QListWidget,
    QListWidgetItem, QListView, QTableView, QStackedWidget, QTabWidget, QSlider,
    QToolButton, QMenu, QInputDialog, QPlainTextEdit)
from .spectra import Bus, Thumb, read
from .theme import theme_tokens

BIN=Qt.UserRole+2


class Switch(QSlider):
    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setRange(0,1)
        self.setFixedSize(54,26)
        self.setObjectName("modeSwitch")

    def mousePressEvent(self,event):
        self.setValue(int(event.position().x()>=self.width()/2))

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton:
            self.setValue(int(event.position().x()>=self.width()/2))


class Numbers(QAbstractTableModel):
    def __init__(self,parent):
        super().__init__(parent)
        self.labels=[]
        self.array=np.empty((0,0))

    def load(self,labels,array):
        self.beginResetModel()
        self.labels,self.array=labels,array
        self.endResetModel()

    def rowCount(self,parent=QModelIndex()): return len(self.array)
    def columnCount(self,parent=QModelIndex()): return len(self.labels)

    def data(self,index,role):
        if role==Qt.DisplayRole and index.isValid():
            return str(self.array[index.row(),index.column()])

    def headerData(self,i,orientation,role):
        if role==Qt.DisplayRole:
            return self.labels[i] if orientation==Qt.Horizontal else str(i+1)


class Browser(QWidget):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.pool=QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.bus=Bus(self)
        self.bus.ready.connect(self.thumb)
        self.generation=0
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        card=QFrame(self)
        card.setObjectName("sidebarCard")
        card_box=QVBoxLayout(card)
        card_box.setContentsMargins(0,0,0,0)
        card_box.setSpacing(0)
        layout.addWidget(card,1)

        head_bar=QFrame(card)
        head_bar.setObjectName("cardHeader")
        header=QHBoxLayout(head_bar)
        header.setContentsMargins(12,9,10,9)
        header.setSpacing(8)
        self.title=QLabel(ui_text('打开项目后，选择文件夹浏览光谱'))
        self.title.setObjectName("cardTitle")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.back=QToolButton()
        self.back.setText(ui_text('‹ 返回缩略图'))
        self.back.hide()
        self.back.clicked.connect(self.return_gallery)
        header.addWidget(self.back)
        header.addWidget(self.title,1)
        card_box.addWidget(head_bar)
        self.entries=[]
        self.more=None
        self.gallery_title=''

        body=QVBoxLayout()
        body.setContentsMargins(8,8,8,8)
        body.setSpacing(0)
        self.pages=QStackedWidget()
        body.addWidget(self.pages,1)
        card_box.addLayout(body,1)
        self.gallery=QListWidget()
        self.gallery.setFrameShape(QFrame.NoFrame)
        self.gallery.setViewMode(QListView.IconMode)
        self.gallery.setMovement(QListView.Static)
        self.gallery.setResizeMode(QListView.Adjust)
        self.gallery.setIconSize(QSize(196,110))
        self.gallery.setGridSize(QSize(220,max(155,132+self.gallery.fontMetrics().height())))
        self.gallery.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.gallery.setUniformItemSizes(True)
        self.gallery.setWordWrap(False)
        self.gallery.itemSelectionChanged.connect(self.selection)
        self.gallery.itemClicked.connect(self.click)
        self.gallery.itemDoubleClicked.connect(self.enlarge)
        self.gallery.setObjectName("galleryList")
        self.gallery.setContextMenuPolicy(Qt.CustomContextMenu)
        self.gallery.customContextMenuRequested.connect(self.context)
        self.pages.addWidget(self.gallery)
        self.details=QTabWidget()
        self.pages.addWidget(self.details)
        from .layers import FixedView, frame_plot
        self.plot=pg.PlotWidget(viewBox=FixedView(),enableMenu=False)
        host.magnifier.watch(self.plot)
        frame_plot(self.plot)
        self.plot.showGrid(x=True,y=True,alpha=.14)
        self.details.addTab(self.plot,ui_text('曲线'))
        table=QTableView()
        self.model=Numbers(table)
        table.setModel(self.model)
        table.horizontalHeader().setDefaultSectionSize(145)
        table.setAlternatingRowColors(True)
        self.details.addTab(table,ui_text('数据表'))
        # Hidden stacked pages still contribute their minimum size to the canvas.
        self.raw=QPlainTextEdit()
        self.raw.setReadOnly(True)
        self.raw.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.pages.addWidget(self.raw)

    @staticmethod
    def preview_palette():
        if theme_tokens()['is_dark']:
            return ('#4ca3ff', '#ffa21f', '#c084fc', '#34d399')
        return ('#004990', '#cb5b23', '#8051a4', '#148772')

    def refresh_theme(self, *, refresh_thumbnails=True):
        """Keep the current preview, selection, scroll and load-all state."""
        from .layers import frame_plot
        self.plot.setBackground(theme_tokens()['plot_bg'])
        frame_plot(self.plot)
        palette = self.preview_palette()
        for i, item in enumerate(self.plot.listDataItems()):
            item.setPen(pg.mkPen(palette[i % len(palette)], width=1.5))
        self.translate_more()
        if refresh_thumbnails and (self.pages.currentWidget() is self.gallery or self.back.isVisible()):
            self.reload_thumbnails()

    def reload_thumbnails(self):
        self.cancel()
        # Existing items stay in place. Ignore stale worker results.
        count=self.gallery.count()-int(self.more is not None)
        for i,(key,path) in enumerate(self.entries[:count]):
            self.start_thumb(i,key,path)

    def cancel(self):
        self.generation+=1
        self.pool.clear()

    def thumb(self,generation,i,image,error):
        if generation!=self.generation: return
        item=self.gallery.item(i)
        if item:
            item.setIcon(QIcon(QPixmap.fromImage(image)))
            if error: item.setToolTip(error)

    def selection(self):
        items=self.gallery.selectedItems()
        if not items or not self.host.cat: return
        node=self.host.preview_node(items[0].data(Qt.UserRole))
        if not node: return
        if not self.host.finish_meta():
            self.gallery.blockSignals(True)
            if self.host.meta_rows: self.focus_key(self.host.meta_rows[0]['id'])
            self.gallery.blockSignals(False)
            return
        # Link the tree and inspector without activating the full-size preview.
        tree=self.host.tree
        tree.blockSignals(True)
        tree.clearSelection()
        tree.setCurrentItem(node)
        node.setSelected(True)
        tree.blockSignals(False)
        self.host.inspect()

    def click(self,item):
        if item is self.more:
            self.gallery.takeItem(self.gallery.row(item))
            self.more=None
            self.append_entries(len(self.entries))
            self.update_title()

    def enlarge(self,item):
        key=item.data(Qt.UserRole)
        if not key or not self.host.finish_meta(): return
        self.gallery.setCurrentItem(item)
        self.details.setCurrentIndex(0)
        name=self.host.recycled.get(key,key)
        self.file(self.host.cat.root/key,name,from_gallery=True)

    def return_gallery(self):
        self.pages.setCurrentWidget(self.gallery)
        self.back.hide()
        self.update_title()
        self.gallery.setFocus()

    def locate(self,key):
        if key not in self.host.items: return
        parent=self.host.items[key].parent()
        self.host.tree.setCurrentItem(parent)
        parent.setExpanded(True)
        self.host.tree.scrollToItem(self.host.items[key])
        # This file was already revealed in the previous gallery.
        if self.more and not any(k==key for k,_ in self.entries[:self.host.thumb_limit]):
            self.click(self.more)
        self.focus_key(key)

    def focus_key(self,key):
        for i in range(self.gallery.count()):
            item=self.gallery.item(i)
            if item.data(Qt.UserRole)==key:
                self.gallery.setCurrentItem(item)
                self.gallery.scrollToItem(item)
                return

    def analyze(self,key):
        if not self.host.finish_meta(): return
        if key not in self.host.cat.files: return
        self.host.add_layers([key])

    def context(self,pos):
        item=self.gallery.itemAt(pos)
        if not item or item is self.more: return
        if not item.isSelected(): self.gallery.setCurrentItem(item)
        key=item.data(Qt.UserRole)
        node=self.host.preview_node(key)
        if not node: return
        menu=QMenu(self)
        menu.addAction(ui_text('放大预览'),lambda:self.enlarge(item))
        if not node.data(0,BIN):
            folder=(self.host.cat.root/key).parent
            menu.addAction(ui_text('进入所在目录'),lambda:self.locate(key))
            menu.addAction(ui_text('在资源管理器中打开'),lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
            menu.addSeparator()
            menu.addAction(ui_text('进入分析模式'),lambda:self.analyze(key))
        self.host.preview_actions(menu,node,[i.data(Qt.UserRole) for i in self.gallery.selectedItems()])
        try:
            menu.exec(self.gallery.viewport().mapToGlobal(pos))
        finally:
            menu.deleteLater()

    def translate_more(self):
        if self.more:
            tokens=theme_tokens()
            tile=QPixmap(196,110)
            tile.fill(QColor(tokens['bg_card_subtle']))
            painter=QPainter(tile)
            painter.setPen(QColor(tokens['accent_text']))
            font=painter.font()
            font.setPointSize(13)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(tile.rect(),Qt.AlignCenter,ui_text('＋ 加载全部'))
            painter.end()
            self.more.setIcon(QIcon(tile))
            self.more.setText(ui_text('剩余 {} 张').format(len(self.entries)-self.gallery.count()+1))

    def update_title(self):
        total=len(self.entries)
        shown=self.gallery.count()-int(self.more is not None)
        self.title.setText(ui_message(f'{self.gallery_title}    /    已显示 {shown} / {total} 个文件'))

    def folder(self,title,entries):
        from collections import Counter
        self.cancel()
        self.back.hide()
        self.gallery_title=title
        self.entries=entries
        self.names=Counter(p.name for _,p in entries)
        self.pages.setCurrentWidget(self.gallery)
        self.gallery.clear()
        recycling=bool(entries and entries[0][0] in self.host.bin_items)
        self.gallery.setSelectionMode(QListView.ExtendedSelection if recycling else QListView.SingleSelection)
        self.more=None
        limit=self.host.thumb_limit
        self.append_entries(min(limit,len(entries)))
        if len(entries)>limit:
            self.more=QListWidgetItem(self.gallery)
            self.translate_more()
            self.more.setSizeHint(self.gallery.gridSize())
            self.more.setFlags(Qt.ItemIsEnabled)
        self.update_title()

    def start_thumb(self,i,key,path):
        ranges=self.host.cat.docs.get(key,{}).get('preview_range',{})
        self.pool.start(Thumb(self.bus,self.generation,i,path,ranges))

    def append_entries(self,end):
        for i in range(self.gallery.count(),end):
            key,path=self.entries[i]
            caption=path.name if self.names[path.name]==1 else f'{path.parent.name} / {path.name}'
            item=QListWidgetItem(caption,self.gallery)
            # Reserve the full tile before asynchronous thumbnail delivery.
            item.setSizeHint(self.gallery.gridSize())
            item.setData(Qt.UserRole,key)
            item.setToolTip(key)
            self.start_thumb(i,key,path)

    def file(self,path,name,from_gallery=False):
        self.back.setVisible(from_gallery)
        if not from_gallery: self.cancel()
        self.title.setText(name)
        try:
            if path.suffix.lower() not in ('.txt','.csv','.dat','.asc','.tsv'):
                with path.open('rb') as stream:
                    raw=stream.read(32768)
                self.raw.setPlainText(raw.decode('utf-8-sig',errors='replace') if b'\0' not in raw else ui_text('不支持预览此文件类型'))
                self.pages.setCurrentWidget(self.raw)
                return
            labels,a=read(path)
            self.title.setText(ui_message(f'{name}    ·    {len(a)} 行 × {len(labels)} 列'))
            self.plot.clear()
            self.plot.setLabel('bottom',labels[0])
            self.plot.setLabel('left',labels[1] if len(labels)==2 else 'Intensity')
            palette=self.preview_palette()
            for i in range(1,min(a.shape[1],9)):
                c=palette[(i-1)%4]
                self.plot.plot(a[:,0],a[:,i],pen=pg.mkPen(c,width=1.5),autoDownsample=True)
            self.plot.autoRange()
            key=path.relative_to(self.host.cat.root).as_posix()
            ranges=self.host.cat.docs.get(key,{}).get('preview_range',{})
            if 'x' in ranges: self.plot.setXRange(*ranges['x'],padding=0)
            if 'y' in ranges: self.plot.setYRange(*ranges['y'],padding=0)
            self.model.load(labels,a)
            self.pages.setCurrentWidget(self.details)
            if len(labels)>9: self.title.setText(self.title.text()+ui_text(' · 曲线预览前 8 个 Y 列'))
        except Exception as exc:
            self.raw.setPlainText(str(exc))
            self.pages.setCurrentWidget(self.raw)


class Browsing:
    def edit_preview_range(self):
        from . import plotting as pl
        rows=self.selected()
        if len(rows)!=1:
            self.statusBar().showMessage(ui_text('请先选择一张光谱'),4000)
            return
        if not self.finish_meta(): return
        cat=self.cat
        key=rows[0]['id']
        doc=cat.docs[key]
        def save():
            ranges={}
            try:
                for axis,pair in fields.items():
                    values=[box.text().strip() for box in pair]
                    if any(values):
                        ranges[axis]=list(pl.limits({axis+'r':','.join(values)},axis))
            except ValueError:
                error.setText(ui_text('请填写递增的数字上下限，或同时留空'))
                return
            try:
                cat.save_preview_range(key,doc['dataset_id'],ranges)
            except Exception as exc:
                self.warn(exc)
                return
            dialog.accept()
            browser=self.browser
            if browser.pages.currentWidget() is browser.gallery or browser.back.isVisible():
                browser.reload_thumbnails()
            if browser.pages.currentWidget() is browser.details and self.tree.currentItem() is self.items.get(key):
                browser.file(cat.root/key,key,browser.back.isVisible())
        dialog,fields,error=self.make_range_dialog('浏览绘图范围',[('x','X 轴'),('y','Y 轴')],save)
        for axis,limits in doc.get('preview_range',{}).items():
            for box,value in zip(fields[axis],limits): box.setText(str(value))
        error.setText(ui_text('仅用于此光谱的预览和缩略图，整对留空自动调整'))
        try: dialog.exec()
        finally: dialog.deleteLater()

    def project_controls(self,nav):
        self.start_buttons=QWidget()
        row=QHBoxLayout(self.start_buttons)
        row.setContentsMargins(0,0,0,0)
        from PySide6.QtWidgets import QFrame, QPushButton
        from .theme import ui_icon
        for i, (text, fn) in enumerate([('新建项目',self.new_project),('打开项目',self.choose),('打开文件夹',self.choose_folder)]):
            button=QPushButton(ui_text(text))
            if i == 0:
                button.setObjectName("primary")
            button.clicked.connect(fn)
            row.addWidget(button)
        nav.addWidget(self.start_buttons)
        self.mode_panel=QFrame()
        self.mode_panel.setObjectName("modeCard")
        row=QHBoxLayout(self.mode_panel)
        row.setContentsMargins(3,3,3,3)
        row.setSpacing(3)
        self.mode=Switch()
        self.mode.hide()
        self.mode_buttons=[]
        from PySide6.QtWidgets import QSizePolicy
        from .theme import install_hover_tooltips
        for i,(text,icon_name,tip) in enumerate((
            ('浏览','layout_grid','浏览模式 (Ctrl+1)'),
            ('分析','spectrum','分析模式 (Ctrl+2)'),
        )):
            button=QToolButton()
            button.setText(ui_text(text))
            button.setIcon(ui_icon(icon_name, 14))
            button.setIconSize(QSize(14,14))
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setMinimumHeight(30)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(i==0)
            button.setToolTip(ui_text(tip))
            button.clicked.connect(lambda checked=False,v=i:self.mode.setValue(v))
            row.addWidget(button, 1)
            self.mode_buttons.append((button, icon_name))
        install_hover_tooltips(self.mode_panel)
        nav.addWidget(self.mode_panel)
        self.mode_panel.hide()
        self.mode.valueChanged.connect(self.change_mode)

    def change_mode(self,index):
        for i, (btn, _icon) in enumerate(getattr(self, 'mode_buttons', ())):
            btn.setChecked(i == int(bool(index)))
        node=self.tree.currentItem()
        if index and node and node.data(0,BIN):
            self.mode.setValue(0)
            self.statusBar().showMessage(ui_text('请先还原回收站数据，或选中项目内文件。'),4000)
            return
        self.layer_button.setVisible(bool(index))
        self.clean_tool.setVisible(not index)
        self.statusBar().showMessage(ui_message('分析模式' if index else '浏览模式 · 预览不改变图层'))
        from .theme import show_toolbar_labels
        group_acts = set(getattr(self, '_bar_group_actions', ()))
        for tool in self.analysis_tools:
            tool.setVisible(bool(index) and (tool not in group_acts or show_toolbar_labels()))
        self.hint.setText(ui_message(ui_text('拖到绘图区或双击添加图层') if index else ui_text('单击选中 · 双击放大 · 右键分析')))
        self.center.setCurrentIndex(index)
        self.tabs.setVisible(bool(index) and self.active_plot is not self.idle_plot)
        self.asset_info.setVisible(bool(index) and self.active_plot is self.idle_plot)
        if hasattr(self, 'lower_card'):
            self.lower_card.setVisible(bool(index))
        if index: self.browser.cancel()
        else: self.preview_current()

    def preview_node(self,key):
        return self.bin_items.get(key) or self.items.get(key)

    def preview_current(self,*args):
        if not self.cat: return
        node=self.tree.currentItem()
        if not node: return
        deleted=node.data(0,BIN)
        if deleted and self.mode.value():
            self.mode.setValue(0)
            return
        if self.mode.value() or node.data(0,Qt.UserRole+1): return
        from .assets import ASSET
        asset=node.data(0,ASSET) or deleted
        if asset and Path(asset).suffix.lower() in {'.png','.jpg','.jpeg','.svg','.md','.markdown'}:
            if deleted:
                self.center.setCurrentIndex(0)
                return self.browser.folder('回收站 · 还原后可查看素材',[])
            return self.board.preview(asset)
        self.center.setCurrentIndex(0)
        key=node.data(0,Qt.UserRole)
        if deleted=='bin':
            self.browser.folder('项目回收站',[(k,self.cat.root/k) for k in self.bin_items])
        elif deleted:
            self.browser.file(self.cat.root/deleted,ui_text('回收站 · ')+self.recycled.get(deleted,deleted))
        elif key:
            self.browser.file(self.cat.root/key,key)
        else:
            folder=Path(node.toolTip(0))
            prefix='' if folder==self.cat.root else folder.relative_to(self.cat.root).as_posix()+'/'
            paths=[(k,self.cat.root/k) for k in self.items if k.startswith(prefix)]
            self.browser.folder(folder.name,paths)

    def clean_selected(self):
        rows=self.selected()
        if len(rows)!=1 or len(self.tree.selectedItems())!=1:
            self.statusBar().showMessage(ui_text('请先选择一张光谱'),4000)
            return
        self.clean_data(rows[0]['id'])

    def preview_actions(self,menu,node,selected=None):
        deleted=node.data(0,BIN)
        if deleted:
            if deleted=='bin':
                menu.addAction(ui_text('清空回收站…'),self.empty_bin).setEnabled(bool(self.bin_items))
            else:
                menu.addAction(ui_text('还原到原位置'),lambda:self.restore_file(deleted))
                if selected is None:
                    selected=[i.data(0,BIN) for i in self.tree.selectedItems()]
                keys=tuple(k for k in selected if k in self.bin_items) if deleted in selected else (deleted,)
                label=f'彻底删除所选 {len(keys)} 个文件…' if len(keys)>1 else '彻底删除…'
                menu.addAction(ui_message(label),lambda:self.delete_from_bin(keys))
        else:
            key=node.data(0,Qt.UserRole)
            if key:
                menu.addAction(ui_text('创建新图层…'),lambda:self.named_layer(key))
                if str(key).lower().endswith('.csv'):
                    menu.addAction(ui_text('编辑 CSV 表头…'),lambda:self.edit_header(key))
                menu.addAction(ui_text('创建数据备份'),lambda:self.backup_data(key))
                menu.addAction(ui_text('去除宇宙射线 / 异常点…'),lambda:self.clean_data(key))

    def named_layer(self,key):
        if key not in self.cat.files: return
        name,ok=QInputDialog.getText(self,ui_text('创建新图层'),ui_text('图层名称'),text=Path(key).stem)
        if not ok: return
        if not name.strip(): return self.warn('请输入图层名称')
        self.tree.setCurrentItem(self.items[key])
        self.add_layers([key],name=name.strip())
