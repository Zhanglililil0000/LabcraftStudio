"""Labcraft Studio application entry point and project workspace."""
import sys
from pathlib import Path


from PySide6.QtCore import (
    QFileSystemWatcher, QItemSelectionModel, QSize, QTimer, QUrl,
    Qt,
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QProgressDialog, QScrollArea, QSizePolicy,
    QSplitter, QStyle, QToolButton, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)
import pyqtgraph as pg

from . import plotting as pl
from .browser import BIN, Browsing
from .layers import Layers
from .history import editing, History
from .catalog import Catalog, parse_meta
from .canvas import PlotCanvas
from .recipes import Recipes
from .metadata import ExperimentInfo
from .file_tree import FileTree
from .processing import Processing
from .recycle import Recycle
from .importer import import_one, sources


class Window(PlotCanvas,Recipes,ExperimentInfo,Processing,Browsing,Recycle,History,Layers,QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1340,810)
        self.setWindowTitle('Labcraft Studio   ·   Manage    View    Plot')
        self.setAcceptDrops(True)
        self.cat = None
        self.start_history()
        self.cfg=pl.defaults.copy()
        self.plots=[]
        pg.setConfigOptions(background='w',foreground='#33465b',antialias=True)
        split=QSplitter()
        self.setCentralWidget(split)
        left=QWidget()
        nav=QVBoxLayout(left)
        split.addWidget(left)
        self.tree=FileTree()
        self.tree.setDragEnabled(True)
        self.tree.setDragDropMode(QAbstractItemView.DragDrop)
        self.tree.setAcceptDrops(True)
        self.tree.setAutoExpandDelay(600)
        self.tree.requested.connect(self.move_files)
        self.tree.setHeaderHidden(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(17)
        self.tree.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemClicked.connect(self.toggle_folder)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context)
        self.project_controls(nav)
        self.bin_items={}
        self.watcher=QFileSystemWatcher(self)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.rescan)
        self.watcher.directoryChanged.connect(self.directory_changed)
        self.current_recipe=None
        self.recipe_items={}
        self.curve_items={}
        self.right_views={}
        self.search_cache={}
        self.items={}
        self.nodes={}
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText('文件夹、文件名、实验条件…')
        nav.addWidget(self.search)
        self.count=QLabel()
        nav.addWidget(self.count)
        nav.addWidget(self.tree,1)
        self.hint=QLabel()
        nav.addWidget(self.hint)
        self.tree.itemDoubleClicked.connect(self.activate_node)
        side=QWidget()
        panel=QVBoxLayout(side)
        self.info=QLabel()
        self.info.setTextFormat(Qt.PlainText)
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info.setStyleSheet('font-weight:600;color:#12617b;padding:2px')
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        head=QHBoxLayout()
        head.addWidget(self.info,1)
        self.add_field=QToolButton()
        self.add_field.setText('＋ 添加字段')
        self.add_field.setPopupMode(QToolButton.InstantPopup)
        self.field_menu=QMenu(self.add_field)
        self.add_field.setMenu(self.field_menu)
        head.addWidget(self.add_field)
        panel.addLayout(head)
        self.fields={}
        self.basic=('kind','pol','sample')
        self.field_actions={}
        self.meta_rows=[]
        self.pending_meta={}
        self.meta_timer=QTimer(self)
        self.meta_timer.setSingleShot(True)
        self.meta_timer.timeout.connect(self.flush_meta)
        self.form=QFormLayout()
        panel.addLayout(self.form)
        for key,title,hint in [
            ('kind','数据类型','请选择'),
            ('rate','激光重复频率','如 1 kHz、80 MHz'),
            ('excitation','激发波长 (nm)','如 532'),
            ('pol','偏振','SSP、PPP、PSP…'),('sample','样品','Air / ACN–water'),
            ('date','实验日期','YYYY-MM-DD'),('concentration','浓度','x = 0.0088'),
            ('temp','温度','25 °C'),('vis','VIS / NIR','532 nm · 400 mW'),
            ('ir','IR','3000 cm⁻¹ · 30 mW'),('angle','入射角','VIS / IR (°)'),
            ('time','采集时间','100 s × 3'),('ref','参考 / 归一化','Quartz / Au'),
            ('conditions','实验条件','pH、电位、湿度等'),('note','备注','其他记录')]:
            if key in ('pol','kind'):
                box=QComboBox()
                box.setEditable(True)
                box.setInsertPolicy(QComboBox.NoInsert)
                editor=box.lineEdit()
                if key=='kind':
                    editor.setReadOnly(True)
                    box.addItems(['SFG','SHG','Raman','IR-AS','time-dependent','其他'])
                    box.activated.connect(self.change_kind)
                else:
                    box.activated.connect(lambda _:self.queue_meta('pol'))
            else:
                box=editor=QLineEdit()
            editor.setPlaceholderText(hint)
            editor.textEdited.connect(lambda _,k=key:self.queue_meta(k))
            editor.editingFinished.connect(self.flush_meta)
            if key=='rate':
                editor.editingFinished.connect(self.collapse_empty_rate)
            self.fields[key]=(box,editor,hint)
            self.form.addRow(title,box)
            if key not in self.basic:
                action=self.field_menu.addAction(title)
                action.setCheckable(True)
                action.triggered.connect(lambda visible,k=key:self.toggle_field(k,visible))
                self.field_actions[key]=(action,title)
                self.form.setRowVisible(box,False)
        self.meta_status=QLabel()
        self.meta_status.setStyleSheet('color:#496879;padding:0px')
        self.meta_status.setWordWrap(True)
        panel.addWidget(self.meta_status)
        panel.addStretch()
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(side)
        right=self.workspace(split,scroll)
        split.setStretchFactor(1,1)
        split.setSizes([255,735,350])
        self.bar=self.addToolBar('光谱工具')
        self.bar.setMovable(False)
        self.layoutMode=QComboBox()
        self.layoutMode.addItems(['叠加','上下并排','左右并排'])
        self.layoutMode.currentIndexChanged.connect(self.options)
        menus=[self.menuBar().addMenu(t) for t in ['文件','文件夹','绘图','视图','帮助']]
        tools={}
        def action(i,title,fn,key='',tool=False):
            a=menus[i].addAction(title)
            a.triggered.connect(fn)
            if key: a.setShortcut(key)
            if tool: tools[title]=a
            return a
        edit=QMenu('编辑',self)
        self.menuBar().insertMenu(menus[1].menuAction(),edit)
        self.undo_action=edit.addAction('撤回')
        self.undo_action.setShortcut('Ctrl+Z')
        self.undo_action.triggered.connect(self.undo)
        self.history_label()
        pref=edit.addAction('首选项…')
        pref.setShortcut('Ctrl+,')
        pref.triggered.connect(self.preferences)
        action(0,'新建项目',self.new_project,'Ctrl+N')
        action(0,'打开项目',self.choose,'Ctrl+O')
        action(0,'导入数据',self.import_files,'Ctrl+I',True)
        action(0,'导入文件夹',self.import_dir,'Ctrl+Shift+I')
        action(0,'项目属性',self.project_info,'Ctrl+Alt+P')
        action(0,'刷新',self.rescan,'F5',True)
        action(0,'新建空白绘图',self.blank_plot,'Ctrl+Alt+N')
        action(0,'保存绘图方案',self.save,'Ctrl+S')
        action(0,'绘图方案另存为',lambda:self.save(named=True),'Ctrl+Shift+S')
        action(0,'打开绘图方案',self.load,'Ctrl+L')
        action(1,'新建文件夹',self.new_folder,'Ctrl+Shift+N',True)
        action(1,'展开全部',self.tree.expandAll)
        action(1,'折叠全部',self.collapse)
        action(1,'在资源管理器中打开',self.reveal)
        action(1,'搜索',lambda:self.search.setFocus(),'Ctrl+F')
        self.tree.renameRequested.connect(self.rename_item)
        self.tree.deleteRequested.connect(self.delete_items)
        action(1,'重命名',self.rename_item)
        action(1,'移至项目回收站',self.delete_items)
        action(2,'添加图层',self.add_selected,'Ctrl+D',True)
        action(2,'移除当前图层',self.remove_layer)
        action(2,'添加竖线',lambda:self.guides.add('x'),'Alt+V')
        action(2,'添加说明文本…',self.guides.add_text)
        action(2,'添加横线',lambda:self.guides.add('y'),'Alt+H')
        action(2,'色系',self.choose_palette,'',True)
        action(2,'绘图区字号…',self.edit_plot_fonts)
        action(2,'绘图范围',self.edit_ranges,'Ctrl+R',True)
        action(2,'自适应',self.fit,'Home',True)
        action(0,'导出图形',self.output,'Ctrl+E',True)
        action(0,'退出',self.close,'Ctrl+Q')

        self.bar.setIconSize(QSize(16,16))
        self.bar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        def group(title,entries):
            if self.bar.actions(): self.bar.addSeparator()
            head=QLabel(title)
            head.setObjectName('group')
            self.bar.addWidget(head)
            for name,icon in entries:
                item=tools[name] if name in tools else self.undo_action
                item.setIcon(self.style().standardIcon(icon))
                self.bar.addAction(item)
        group('文件',[('导入数据',QStyle.SP_DialogOpenButton),('新建文件夹',QStyle.SP_FileDialogNewFolder),('刷新',QStyle.SP_BrowserReload)])
        group('编辑',[('撤回',QStyle.SP_ArrowBack),('添加图层',QStyle.SP_FileDialogListView)])
        self.browse_cut=len(self.bar.actions())-1
        group('绘图',[])
        self.bar.addWidget(self.layoutMode)
        for name,icon in [('色系',QStyle.SP_DialogResetButton),('绘图范围',QStyle.SP_FileDialogDetailedView),('自适应',QStyle.SP_TitleBarMaxButton)]:
            if name=='色系':
                from .palettes import swatch, colors_for
                tools[name].setIcon(swatch(colors_for('分类对比',4), 20))
            else: tools[name].setIcon(self.style().standardIcon(icon))
            self.bar.addAction(tools[name])
        group('输出',[('导出图形',QStyle.SP_DialogSaveButton)])
        for title,widget in [('文件浏览器',left),('右侧面板',right)]:
            a=menus[3].addAction(title)
            a.setCheckable(True)
            a.setChecked(True)
            a.toggled.connect(widget.setVisible)
        from .fit_panel import library
        edit.addAction('拟合函数库…',lambda:library(self))
        action(4,'光谱对比说明',lambda:QMessageBox.information(self,'Labcraft Studio',
            '拖动文件至画布，或双击添加图层。勾选控制显示，拖动调整顺序。删除图层不影响文件。'))
        self.search.textChanged.connect(self.filter_tree)
        self.tree.itemSelectionChanged.connect(self.inspect)
        self.tree.currentItemChanged.connect(self.preview_current)
        self.analysis_tools=self.bar.actions()[self.browse_cut:]
        self.analysis_tools.remove(tools["添加图层"])
        self.layer_button=self.bar.widgetForAction(tools["添加图层"])
        self.change_mode(0)
        self.setStyleSheet("""
        QWidget {color:#20384c;background:#f4f7fa;font:10pt 'Microsoft YaHei UI'}
        QMenuBar,QMenu,QToolBar,QHeaderView::section {background:white;border:none;padding:5px}
        QMenu::item {padding:7px 28px}
        QMenu::item:selected,QMenuBar::item:selected,QToolButton:hover {background:#d9eef3}
        QLabel,QToolButton {padding:5px}
        QTreeWidget,QListWidget,QComboBox,QLineEdit {background:white;border:1px solid #d5dfe7;border-radius:5px;padding:4px}
        QTreeWidget::item,QListWidget::item {padding:6px}
        QTreeWidget::item:selected,QListWidget::item:selected {background:#d4ecf4;color:#005e78}
        QPushButton {background:#086984;color:white;padding:8px;border-radius:5px}
        QSplitter::handle {background:#dae3e9}
        QToolBar {background:#ffffff;spacing:4px;padding:6px;border-bottom:1px solid #d6e0e8}
        QToolBar::separator {background:#d5dfe7;width:1px;margin:5px 7px}
        QToolBar QLabel#group {font-size:9pt;color:#587287;padding:3px}
        QToolBar QToolButton {border-radius:5px;background:#edf3f7;padding:6px 9px;color:#1d455e}
        QToolBar QToolButton:hover {background:#d4ebf3}
        QToolBar QToolButton:pressed {background:#badce8}
        QToolBar QToolButton:disabled {color:#9aadba;background:#f5f7fa}
        QToolTip {background:white;color:#20384c}
        """)
        self.refresh()

    @editing('绘图模式')
    def options(self):
        self.cfg.update(mode=self.layoutMode.currentText())
        self.draw()

    def sync(self):
        self.legend_panel.sync()
        self.layoutMode.blockSignals(True)
        self.layoutMode.setCurrentText(self.cfg['mode'])
        self.layoutMode.blockSignals(False)

    def compared(self):
        return [self.cat.files[l['id']] for l in self.layers if l['visible'] and l['id'] in self.cat.files]

    def directory_changed(self,folder):
        if not self.cat: return
        path=Path(folder)
        if path in self.nodes:
            self.timer.start(450)

    def output(self):
        if not self.compared(): return
        path,fmt=QFileDialog.getSaveFileName(self,'导出为新文件','','PNG (*.png);;SVG (*.svg)')
        if path:
            try:
                if not path.lower().endswith(('.png','.svg')): path+=('.svg' if 'SVG' in fmt else '.png')
                pl.export(Path(path),self.data(),self.cfg)
                self.record_output(Path(path))
            except Exception as exc: self.warn(exc)

    def choose(self):
        path=QFileDialog.getOpenFileName(self,'打开项目','','Labcraft (project.labcraft)')[0]
        if path: self.open(Path(path).parent)

    def new_project(self):
        root=QFileDialog.getExistingDirectory(self,'选择新建或已有的实验目录')
        if root: self.enter(Path(root))

    def enter(self,root):
        if (root/Catalog.filename).exists(): return self.open(root)
        info=self.details(root,{'name':root.name})
        if info: return self.open(root,info)
        return False

    def details(self,root,info,created=None):
        dlg=QDialog(self)
        dlg.setWindowTitle('项目属性' if created else '新建项目')
        dlg.resize(510,470)
        form=QFormLayout(dlg)
        path=QLabel(str(root/Catalog.filename))
        path.setWordWrap(True)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow('项目文件',path)
        if created: form.addRow('创建时间',QLabel(created))
        fields={}
        for key,label in [('name','项目名称'),('owner','负责人'),('system','研究体系'),
                          ('instrument','仪器 / 平台'),('description','项目说明')]:
            field=QPlainTextEdit() if key=='description' else QLineEdit()
            if key=='description': field.setPlainText(info.get(key,''))
            else: field.setText(info.get(key,''))
            form.addRow(label,field)
            fields[key]=field
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        try:
            while dlg.exec():
                data={k:(b.toPlainText() if k=='description' else b.text()).strip() for k,b in fields.items()}
                if data['name']: return data
                self.warn('请填写项目名称')
        finally:
            dlg.deleteLater()

    def project_info(self):
        if not self.cat: return self.new_project()
        info=self.details(self.cat.root,self.cat.info,self.cat.created)
        if info:
            previous=self.cat.info
            try: self.cat.edit(info)
            except Exception as exc: return self.warn(exc)
            self.remember('项目属性',inverse=lambda:(self.cat.edit(previous),self.title()))
            self.title()

    def title(self):
        name=self.cat.info['name']
        self.mode_panel.setToolTip(str(self.cat.file))
        active=self.current_recipe.stem if self.current_recipe else '未命名绘图'
        self.setWindowTitle(f'{name}  ·  {active}  —  Labcraft Studio')

    def warn(self,msg):
        QMessageBox.warning(self,'Labcraft',str(msg))

    def open(self,root,create=None):
        if not self.finish_meta(): return False
        try: cat=Catalog(root,create)
        except Exception as exc: return self.warn(exc)
        self.timer.stop()
        self.search.clear()
        self.mode.blockSignals(True)
        self.mode.setValue(0)
        self.mode.blockSignals(False)
        self.change_mode(0)
        if self.cat: self.cat.db.close()
        self.cat=cat
        self.history.clear()
        self.history_label()
        cat.on_move=self.record_move
        cat.watcher=self.watcher
        self.current_recipe=None
        self.recipe_stamp=None
        self.layers.clear()
        self.cfg=pl.defaults.copy()
        self.guides.reload()
        self.sync()
        for boxes in self.ranges.values():
            for b in boxes: b.clear()
        for k,b in self.axes.items(): b.setText(self.cfg[k])
        self.title()
        self.start_buttons.hide()
        self.mode_panel.show()
        self.build(set(),{cat.root})
        if len(self.bin_items)>self.bin_limit:
            self.trim_bin()
            self.build(set(),{cat.root})
        self.tree.setCurrentItem(self.nodes[cat.root])
        self.mode_panel.setToolTip(str(cat.file))
        return True

    def folder_for(self,item):
        if not item or item.data(0,BIN): return self.cat.root
        path=Path(item.toolTip(0))
        return path.parent if item.data(0,Qt.UserRole) or item.data(0,Qt.UserRole+1) else path

    def new_folder(self,checked=False,parent=None):
        if not self.finish_meta(): return
        if not self.cat: return self.warn('请先打开项目')
        parent=parent or self.folder_for(self.tree.currentItem())
        name,ok=QInputDialog.getText(self,'新建文件夹',f'在 {parent.name} 下创建')
        if not ok: return
        try: path=self.cat.mkdir(parent,name)
        except Exception as exc: return self.warn(exc)
        self.search.clear()
        self.rescan()
        self.remember('新建文件夹',inverse=lambda:(path.rmdir(),self.rescan()))
        if path not in self.nodes: return
        self.tree.setCurrentItem(self.nodes[path])
        self.tree.scrollToItem(self.nodes[path])

    def move_files(self,paths,folder):
        if not self.finish_meta(): return False
        if not self.cat: return
        try:
            if any(p in self.recipe_items for p in paths):
                if not all(p in self.recipe_items for p in paths):
                    raise ValueError('请分开移动数据和绘图方案')
                plans=self.cat.move_recipes(paths,folder)
                if plans:
                    self.search.clear()
                    self.show_recipes(True)
                    item=self.recipe_items.get(self.cat.root/next(iter(plans.values())))
                    if item:
                        self.tree.setCurrentItem(item)
                        self.tree.scrollToItem(item)
                return
            keys=[p.relative_to(self.cat.root).as_posix() for p in paths]
            changes=self.cat.move(keys,folder)
        except Exception as exc:
            self.warn(exc)
            return
        if not changes: return
        self.search.clear()
        self.rescan(changes)
        if folder in self.nodes: self.nodes[folder].setExpanded(True)
        item=self.items.get(next(iter(changes.values())))
        if item:
            self.tree.setCurrentItem(item,0,QItemSelectionModel.NoUpdate)
            self.tree.scrollToItem(item)
        self.statusBar().showMessage(f'已移动 {len(changes)} 个文件至 {folder.name}',5000)

    def rescan(self,changes=None,force=False):
        if not self.finish_meta(): return False
        if not self.cat: return
        changes=changes or {}
        current=self.tree.currentItem()
        current_key=current.data(0,Qt.UserRole) if current else None
        current_path=Path(current.toolTip(0)) if current else None
        selected={changes.get(r['id'],r['id']) for r in self.selected()}
        expanded={p for p,node in self.nodes.items() if node.isExpanded()}
        previous=self.cat.dirs,self.cat.files,self.cat.stamps
        self.cat.scan()
        if not force and not changes and previous==(self.cat.dirs,self.cat.files,self.cat.stamps):
            self.meta_rows=self.selected()
            self.show_recipes()
            return
        for layer in self.layers:
            layer['id']=changes.get(layer['id'],layer['id'])
        self.layers=[l for l in self.layers if not l['id'].startswith('.trash/')]
        self.build(selected,expanded)
        active=self.items.get(changes.get(current_key,current_key)) if current_key else self.nodes.get(current_path)
        if active is None: active=self.nodes.get(self.cat.root)
        if active is not None:
            self.tree.setCurrentItem(active,0,QItemSelectionModel.NoUpdate)

    def build(self,selected,expanded):
        self.browser.cancel()
        self.tree.blockSignals(True)
        self.recipe_items={}
        self.search_cache.clear()
        self.tree.clear()
        self.items={}
        self.nodes={}
        style=self.style()
        folder_icon=style.standardIcon(QStyle.SP_DirIcon)
        file_icon=style.standardIcon(QStyle.SP_FileIcon)
        for path in self.cat.dirs:
            node=QTreeWidgetItem(self.nodes.get(path.parent,self.tree),[path.name or str(path)])
            node.setFlags(node.flags() & ~Qt.ItemIsDragEnabled)
            node.setIcon(0,folder_icon)
            node.setToolTip(0,str(path))
            node.setExpanded(path in expanded)
            self.nodes[path]=node
        for key,row in self.cat.files.items():
            path=self.cat.path(row)
            node=QTreeWidgetItem(self.nodes[path.parent],[path.name])
            node.setData(0,Qt.UserRole,key)
            node.setFlags(node.flags() & ~Qt.ItemIsDropEnabled)
            node.setIcon(0,file_icon)
            node.setToolTip(0,str(path))
            self.items[key]=node
        self.populate_bin()
        self.tree.blockSignals(False)
        self.show_recipes(True)
        watched=set(self.watcher.directories())
        wanted={str(p) for p in self.nodes}
        if watched-wanted: self.watcher.removePaths(list(watched-wanted))
        if wanted-watched: self.watcher.addPaths(list(wanted-watched))
        self.restore(selected)
        self.refresh()
        if self.cat.errors: self.statusBar().showMessage(str(self.cat.errors[0]))

    def restore(self,keys,reveal=False):
        self.tree.blockSignals(True)
        self.tree.clearSelection()
        for key in keys:
            if key in self.items:
                node=self.items[key]
                node.setSelected(True)
                if reveal:
                    while node.parent():
                        node=node.parent()
                        node.setExpanded(True)
        self.tree.blockSignals(False)

    def collapse(self):
        self.tree.collapseAll()
        if self.nodes: self.nodes[self.cat.root].setExpanded(True)

    def toggle_folder(self,item,column):
        if not self.mode.value() and self.browser.pages.currentWidget()==self.browser.gallery and item.data(0,Qt.UserRole):
            self.preview_current()
        if not item.data(0,Qt.UserRole+1) and item.data(0,Qt.UserRole) is None:
            item.setExpanded(not item.isExpanded())

    def reveal(self):
        if not self.cat: return
        item=self.tree.currentItem()
        if item and item.data(0,BIN): return
        path=Path(item.toolTip(0)) if item else self.cat.root
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path if path.is_dir() else path.parent)))

    def context(self,pos):
        item=self.tree.itemAt(pos)
        if not item: return
        menu=QMenu(self)
        try:
            self.preview_actions(menu,item)
            if item.data(0,BIN):
                if not menu.isEmpty(): menu.exec(self.tree.viewport().mapToGlobal(pos))
                return
            if item.data(0,Qt.UserRole+1):
                menu.addAction('打开绘图方案',lambda:self.activate_node(item))
                scheme=Path(item.toolTip(0))
                targets=menu.addMenu('移动到文件夹')
                for folder in self.recipe_folders():
                    if folder!=scheme.parent:
                        targets.addAction(folder.relative_to(self.cat.root).as_posix(),
                                          lambda checked=False,dest=folder:self.move_files([scheme],dest))
                targets.setEnabled(not targets.isEmpty())
                menu.addAction('重命名绘图方案  F2',lambda:self.rename_scheme(item))
                menu.addAction('移至项目回收站  Delete',lambda:self.delete_items(recipe=scheme))
                menu.addAction('在资源管理器中打开',self.reveal)
                menu.exec(self.tree.viewport().mapToGlobal(pos))
                return
            menu.addAction('新建文件夹',lambda:self.new_folder(parent=self.folder_for(item)))
            menu.addAction('在资源管理器中打开',self.reveal)
            menu.addAction('复制完整路径',lambda:QApplication.clipboard().setText(item.toolTip(0)))
            menu.addAction('重命名  F2',self.rename_item)
            menu.addAction('移至项目回收站',self.delete_items)
            if not item.data(0,Qt.UserRole): menu.addAction('展开子目录',lambda:self.tree.expandRecursively(self.tree.indexFromItem(item)))
            menu.exec(self.tree.viewport().mapToGlobal(pos))
        finally:
            menu.deleteLater()

    def import_files(self):
        if not self.cat: return self.warn('请先打开或新建项目')
        names=QFileDialog.getOpenFileNames(self,'导入光谱','','光谱 (*.dat *.asc *.txt *.tsv *.csv)')[0]
        if names: self.import_data(list(map(Path,names)))

    def import_dir(self):
        if not self.cat: return self.warn('请先打开或新建项目')
        folder=QFileDialog.getExistingDirectory(self,'选择外部数据目录')
        if folder: self.import_data([Path(folder)])

    def import_data(self,paths):
        if not self.cat or not self.nodes: return
        jobs=[]
        for p,d in sources(paths):
            try: resolved=p.resolve()
            except (OSError,RuntimeError): continue
            if resolved.is_relative_to(self.cat.root/'.trash') or '.trash' in resolved.parts or '.trash' in p.parts:
                continue
            jobs.append((p,d))
        if not jobs: return self.warn('没有支持的光谱文件')
        dlg=QDialog(self)
        dlg.setWindowTitle('导入为 CSV')
        form=QFormLayout(dlg)
        dest=QComboBox()
        dest.setMinimumWidth(320)
        current=self.tree.currentItem()
        folder=self.folder_for(current)
        if folder.is_file(): folder=folder.parent
        for path in self.nodes:
            dest.addItem(str(path.relative_to(self.cat.root)) if path!=self.cat.root else '项目根目录',str(path))
        dest.setCurrentIndex(max(0,dest.findData(str(folder))))
        form.addRow(f'目标目录（{len(jobs)} 个文件）',dest)
        header=QCheckBox('写入列名（默认仅数值，便于拖入 Igor）')
        form.addRow(header)
        form.addRow(QLabel('保留源文件及子目录结构，同名文件自动添加 _2、_3。'))
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        try:
            if not dlg.exec() or dest.currentData() is None: return
            destination=Path(dest.currentData())
            include_header=header.isChecked()
        finally:
            dlg.deleteLater()
        saved=[]
        errors=[]
        progress=QProgressDialog('正在转换光谱','停止',0,len(jobs),self)
        progress.setWindowModality(Qt.WindowModal)
        self.timer.stop()
        self.watcher.blockSignals(True)
        try:
            for i,(source,subdir) in enumerate(jobs):
                progress.setValue(i)
                if progress.wasCanceled(): break
                try:
                    target=import_one(source,destination/subdir,self.cat.root,include_header)
                    saved.append(target.relative_to(self.cat.root).as_posix())
                except Exception as exc: errors.append(f'{source}  {exc}')
        finally:
            progress.close()
            progress.deleteLater()
            self.watcher.blockSignals(False)
        self.search.clear()
        self.rescan()
        if saved:
            created={self.cat.root/k:(self.cat.root/k).stat().st_mtime_ns for k in saved}
            def undo_import():
                if any(not p.is_file() or p.stat().st_mtime_ns!=stamp for p,stamp in created.items()):
                    raise ValueError('已导入文件在外部发生变化')
                changes=self.cat.manage(list(created))
                self.rescan(changes,force=True)
            self.remember('导入数据',inverse=undo_import)
            if saved[0] in self.items:
                self.tree.setCurrentItem(self.items[saved[0]])
                self.restore(saved[:1],True)
                self.tree.scrollToItem(self.items[saved[0]])
                self.inspect()
        result=f'已导入 {len(saved)} / {len(jobs)} 个 CSV'
        self.statusBar().showMessage(result)
        if errors:
            msg=QMessageBox(QMessageBox.Warning,'导入结果',result+'，失败 '+str(len(errors))+' 个',parent=self)
            msg.setDetailedText(chr(10).join(errors))
            try:
                msg.exec()
            finally:
                msg.deleteLater()

    def dragEnterEvent(self,e):
        if e.source()!=self.tree and e.mimeData().hasUrls():
            e.setDropAction(Qt.CopyAction)
            e.accept()

    def dropEvent(self,e):
        try:
            paths=[Path(u.toLocalFile()).resolve() for u in e.mimeData().urls() if u.isLocalFile()]
        except (OSError,RuntimeError) as exc:
            return self.warn(exc)
        if not paths: return
        if self.cat and any(p.is_relative_to(self.cat.root/'.trash') for p in paths):
            return self.warn('回收站数据请先还原')
        if self.cat and any(not p.is_relative_to(self.cat.root) for p in paths) and not any(p.name==Catalog.filename or (p/Catalog.filename).is_file() for p in paths):
            e.setDropAction(Qt.CopyAction)
            e.accept()
            self.import_data(paths)
            return
        root=paths[0] if paths[0].is_dir() else paths[0].parent
        if any(p!=root and p.parent!=root for p in paths): return self.warn('请拖入一个共同的上级目录')
        if not self.cat or not all(p.is_relative_to(self.cat.root) for p in paths):
            if not self.enter(root): return
        self.restore({p.relative_to(self.cat.root).as_posix() for p in paths if p.is_file()},True)
        self.inspect()
        e.setDropAction(Qt.CopyAction)
        e.accept()

    def rename_item(self):
        if not self.finish_meta(): return False
        item=self.tree.currentItem()
        if not item or item.data(0,BIN): return
        if item.data(0,Qt.UserRole+1): return self.rename_scheme(item)
        p=Path(item.toolTip(0))
        name,ok=QInputDialog.getText(self,'重命名','新名称',text=p.name)
        if not ok: return
        try: self.rescan(self.cat.manage([p],name=name))
        except Exception as exc: self.warn(exc)

    def delete_items(self,checked=False,*,recipe=None):
        if not self.finish_meta(): return False
        paths=[recipe] if recipe else [Path(i.toolTip(0)) for i in self.tree.selectedItems() if not i.data(0,BIN)]
        if not paths: return
        names=chr(10).join(str(p.relative_to(self.cat.root)) for p in paths[:8])
        if QMessageBox.question(self,'移至项目回收站',f'移入项目回收站（共 {len(paths)} 项，含子目录）？超过 {self.bin_limit} 个文件会永久清理最早移入的文件。'+chr(10)+names,
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
        try:
            changes=self.cat.manage(paths)
            self.trim_bin()
            self.rescan(changes,force=True)
            self.bin_node.setExpanded(True)
        except Exception as exc: self.warn(exc)

    def refresh(self):
        self.filter_tree()
        self.inspect()
        self.render_layers()

    def filter_tree(self):
        terms=self.search.text().casefold().split()
        before=len(self.tree.selectedItems())
        self.tree.blockSignals(True)
        visible=set()
        seen=set()
        count=0
        for key,item in self.items.items():
            if terms and key not in self.search_cache:
                meta=parse_meta(self.cat.files[key]['meta'])
                self.search_cache[key]=(key+' '+' '.join(map(str,meta.values()))).casefold()
            text=self.search_cache.get(key,'')
            match=all(t in text for t in terms)
            item.setHidden(not match)
            if not match:
                if item.isSelected(): item.setSelected(False)
                continue
            count+=1
            if terms:
                node=item.parent()
                while node and id(node) not in seen:
                    seen.add(id(node))
                    visible.add(Path(node.toolTip(0)))
                    node=node.parent()
        for p,node in self.recipe_items.items():
            match=all(t in p.relative_to(self.cat.recipes).with_suffix("").as_posix().casefold() for t in terms)
            node.setHidden(not match)
            if match and terms: visible.update(p.parents)
        for path,node in self.nodes.items():
            node.setHidden(bool(terms) and path not in visible)
            if terms and path in visible: node.setExpanded(True)
        self.tree.blockSignals(False)
        if before!=len(self.tree.selectedItems()): self.inspect()
        self.count.setText(f'光谱  {count}')

    def closeEvent(self,event):
        focused=self.focusWidget()
        if focused: focused.clearFocus()
        if not self.finish_meta() or not self.confirm_plot_exit():
            event.ignore()
            return
        self.timer.stop()
        self.browser.cancel()
        self.browser.pool.waitForDone()
        if self.cat: self.cat.db.close()
        super().closeEvent(event)

def run():
    app=QApplication(sys.argv)
    window=Window()
    window.show()
    return app.exec()
