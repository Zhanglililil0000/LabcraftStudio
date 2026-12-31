"""Labcraft Studio application entry point and project workspace."""
from .ui_language import ui_message, ui_text, configure_language, add_language_menu
import sys
from pathlib import Path


from PySide6.QtCore import (
    QEvent, QFileSystemWatcher, QItemSelectionModel, QObject, QSize, QTimer, QUrl,
    Qt,
)
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QProgressDialog, QScrollArea, QSizePolicy,
    QSplitter, QStyle, QToolButton, QTreeWidgetItem, QVBoxLayout,
    QWidget, QFrame,
)
import pyqtgraph as pg

from . import plotting as pl
from .assets import AssetActions, ASSET, FORMATS
from .browser import BIN, Browsing
from .layers import Layers
from .history import editing, History
from .catalog import Catalog, parse_meta
from .canvas import PlotCanvas
from .plot_panel import PlotEditor
from .recipes import Recipes
from .metadata import ExperimentInfo
from .file_tree import FileTree, plot_plans_icon
from .processing import Processing
from .recycle import Recycle
from .importer import import_one, sources
from .theme import (ThemeSwitcher, apply_theme, cycle_theme, install_hover_tooltips, set_toolbar_labels,
                    show_toolbar_labels, theme_notifier, theme_tokens, ui_icon)


class ComboWheelFilter(QObject):
    """Let the surrounding scroll area handle wheels. Popup lists scroll normally."""
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Wheel and isinstance(obj,QComboBox):
            event.ignore()
            return True
        return False


class Window(PlotEditor,AssetActions,PlotCanvas,Recipes,ExperimentInfo,Processing,Browsing,Recycle,History,Layers,QMainWindow):
    def __init__(self):
        super().__init__()
        app=QApplication.instance()
        if not hasattr(app,'combo_wheel_filter'):
            app.combo_wheel_filter=ComboWheelFilter(app)
            app.installEventFilter(app.combo_wheel_filter)
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("branding") / "logo.svg")))
        self.resize(1340,810)
        self.setWindowTitle(ui_text('Labcraft Studio   ·   管理    浏览    绘图'))
        self.setAcceptDrops(True)
        self.cat = None
        self.start_history()
        from .magnifier import Magnifier
        self.magnifier=Magnifier(self)
        tokens = theme_tokens()
        pg.setConfigOptions(background=tokens['plot_bg'],foreground=tokens['plot_fg'],antialias=True)
        self.outer_split=QSplitter(Qt.Vertical)
        self.outer_split.setChildrenCollapsible(False)
        self.outer_split.setContentsMargins(10,10,10,10)
        self.setCentralWidget(self.outer_split)
        split=QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        self.main_split=split
        self.outer_split.addWidget(split)
        self._compact_layout=False
        left=QWidget()
        left.setMinimumWidth(220)
        left_col=QVBoxLayout(left)
        left_col.setContentsMargins(0,0,0,0)
        left_col.setSpacing(10)
        split.addWidget(left)
        self.tree=FileTree()
        self.tree.setObjectName('projectTree')
        self.tree.setDragEnabled(True)
        self.tree.setDragDropMode(QAbstractItemView.DragDrop)
        self.tree.setAcceptDrops(True)
        self.tree.setAutoExpandDelay(600)
        self.tree.requested.connect(self.move_files)
        self.tree.setHeaderHidden(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(16)
        self.tree.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemClicked.connect(self.toggle_folder)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context)
        self.project_controls(left_col)

        left_card=QFrame(left)
        left_card.setObjectName('sidebarCard')
        card_box=QVBoxLayout(left_card)
        card_box.setContentsMargins(0,0,0,10)
        card_box.setSpacing(8)
        card_head=QFrame(left_card)
        card_head.setObjectName('cardHeader')
        head_row=QHBoxLayout(card_head)
        head_row.setContentsMargins(12,9,10,9)
        card_title=QLabel(ui_text('项目文件'))
        card_title.setObjectName('cardTitle')
        self.count=QLabel()
        self.count.setObjectName('countBadge')
        head_row.addWidget(card_title,1)
        head_row.addWidget(self.count)
        card_box.addWidget(card_head)

        nav=QVBoxLayout()
        nav.setContentsMargins(10,0,10,0)
        nav.setSpacing(8)
        card_box.addLayout(nav,1)
        left_col.addWidget(left_card,1)

        self.bin_items={}
        self.watcher=QFileSystemWatcher(self)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.rescan)
        self.watcher.directoryChanged.connect(self.directory_changed)
        self.current_recipe=None
        self.recipe_items={}
        self.search_cache={}
        self.items={}
        self.nodes={}
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(ui_text('文件夹、文件名、实验条件…'))
        self._search_action = self.search.addAction(ui_icon('search', 14), QLineEdit.LeadingPosition)
        nav.addWidget(self.search)
        nav.addWidget(self.tree,1)
        self.hint=QLabel()
        self.hint.setObjectName('hintFooter')
        self.hint.setWordWrap(True)
        nav.addWidget(self.hint)
        self.tree.itemDoubleClicked.connect(self.activate_node)
        side=QWidget()
        panel=QVBoxLayout(side)
        self.info=QLabel()
        self.info.setProperty('userText',True)
        self.info.setTextFormat(Qt.PlainText)
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info.setProperty('role','accentTitle')
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        head=QHBoxLayout()
        head.addWidget(self.info,1)
        self.add_field=QToolButton()
        self.add_field.setText(ui_text('＋ 添加字段'))
        self.add_field.setPopupMode(QToolButton.InstantPopup)
        self.add_field.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.field_menu=QMenu(self.add_field)
        self.add_field.setMenu(self.field_menu)
        head.addWidget(self.add_field)
        panel.addLayout(head)
        self.fields={}
        self.basic=('kind','sample')
        self.field_actions={}
        self.meta_rows=[]
        self.pending_meta={}
        self.meta_timer=QTimer(self)
        self.meta_timer.setSingleShot(True)
        self.meta_timer.timeout.connect(self.flush_meta)
        self.form=QFormLayout()
        self.form.setVerticalSpacing(5)
        self.form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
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
                    box.setCompleter(None)
                    box.setProperty('localizedChoices',True)
                    for choice in ('SFG','SHG','Raman','IR-AS','time-dependent','UV-VIS','NMR','FTIR','XPS','XRD','PL','其他'):
                        box.addItem(ui_text(choice),choice)
                    box.activated.connect(self.change_kind)
                else:
                    box.activated.connect(lambda _:self.queue_meta('pol'))
            else:
                box=editor=QLineEdit()
            editor.setPlaceholderText(ui_text(hint))
            if key=='kind':
                editor.textEdited.connect(self.change_kind)
            else:
                editor.textEdited.connect(lambda _,k=key:self.queue_meta(k))
            editor.editingFinished.connect(self.flush_meta)
            if key=='rate':
                editor.editingFinished.connect(self.collapse_empty_rate)
            self.fields[key]=(box,editor,hint)
            self.form.addRow(ui_text(title),box)
            if key not in self.basic:
                action=self.field_menu.addAction(ui_text(title))
                action.setCheckable(True)
                action.triggered.connect(lambda visible,k=key:self.toggle_field(k,visible))
                self.field_actions[key]=(action,title)
                self.form.setRowVisible(box,False)
        self.meta_status=QLabel()
        self.meta_status.setProperty('role','secondary')
        self.meta_status.setWordWrap(True)
        panel.addWidget(self.meta_status)
        panel.addStretch()
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(side)
        right=self.workspace(split,scroll)
        split.setStretchFactor(1,1)
        split.setSizes([255,735,350])
        self.bar=self.addToolBar(ui_text('光谱工具'))
        self.bar.setMovable(False)
        self.bar.setFloatable(False)
        self.layoutMode=QComboBox()
        for mode in ('叠加','上下并排','左右并排'):
            self.layoutMode.addItem(ui_text(mode), mode)
        self.layoutMode.currentIndexChanged.connect(self.options)
        menus=[self.menuBar().addMenu(ui_text(t)) for t in ['文件','文件夹','绘图','视图','帮助']]
        tools={}
        def action(i,title,fn,key='',tool=False):
            a=menus[i].addAction(ui_text(title))
            a.triggered.connect(fn)
            if key: a.setShortcut(key)
            if tool: tools[title]=a
            return a
        edit=QMenu(ui_text('编辑'),self)
        self.menuBar().insertMenu(menus[1].menuAction(),edit)
        self.undo_action=edit.addAction(ui_text('撤回'))
        self.undo_action.setShortcut('Ctrl+Z')
        self.undo_action.triggered.connect(self.undo)
        self.history_label()
        pref=edit.addAction(ui_text('首选项…'))
        pref.setShortcut('Ctrl+,')
        pref.triggered.connect(self.preferences)
        action(0,'新建项目',self.new_project,'Ctrl+N')
        action(0,'打开项目',self.choose,'Ctrl+O')
        action(0,'打开项目文件夹',self.choose_folder,'Ctrl+Shift+O')
        action(0,'导入数据',self.import_files,'Ctrl+I',True)
        action(0,'导入文件夹',self.import_dir,'Ctrl+Shift+I')
        action(0,'导入素材…',lambda:self.add_assets())
        action(0,'新建 Markdown…',lambda:self.add_assets(markdown=True),tool=True)
        action(0,'项目属性',self.project_info,'Ctrl+Alt+P')
        action(0,'刷新',self.rescan,'F5',True)
        action(0,'导出完整数据文件对',self.export_pair)
        action(0,'检查完整性与重建索引',self.check_storage)
        action(0,'解决数据身份冲突',self.resolve_storage)
        action(0,'查看迁移报告',self.migration_report)
        action(0,'新建绘图方案',self.blank_plot,'Ctrl+Alt+N',True)
        self.save_action=action(0,'保存绘图方案',self.save,'Ctrl+S')
        action(0,'保存整个工作区',lambda:self.save())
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
        action(2,'移除当前图层',self.remove_layer,'Ctrl+Backspace')
        action(2,'添加竖线',lambda:self.guides.add('x'),'Alt+V')
        action(2,'添加说明文本…',lambda:self.guides.add_text(),'Alt+T')
        action(2,'添加横线',lambda:self.guides.add('y'),'Alt+H')
        action(2,'色系',self.choose_palette,'Ctrl+Shift+P',True)
        action(2,'绘图区字号…',self.edit_plot_fonts)
        action(2,'坐标轴与外边距…',self.edit_plot_spacing)
        action(2,'绘图范围',self.edit_ranges,'Ctrl+R',True)
        action(2,'自适应',self.fit,'Home',True)
        action(0,'导出图形',self.output,'Ctrl+E',True)
        self.plot_actions=list(menus[2].actions())[1:]+[tools['导出图形']]
        lens=menus[2].addAction(ui_text('放大镜'))
        lens.toggled.connect(self.magnifier.toggle)
        lens.setCheckable(True)
        self.magnifier.action=lens
        action(2,'对比拟合参数…',lambda:self.board.parameters.start())
        action(2,'绘制参数…',lambda:self.board.parameters.start(plot=True))
        action(2,'工作区布局…',self.board.layout_dialog,'Ctrl+Shift+L',True)
        action(0,'导出工作区',self.export_workspace,'Ctrl+Shift+E',True)
        action(0,'退出',self.close,'Ctrl+Q')

        self.bar.setIconSize(QSize(16,16))
        self.bar.setContentsMargins(0,0,0,0)
        self.bar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if show_toolbar_labels() else Qt.ToolButtonIconOnly)
        self._themed_icons = []
        self._bar_group_actions = []
        def bind_icon(item, icon_name):
            self._themed_icons.append((item, icon_name))
            item.setIcon(ui_icon(icon_name, 16))
        def group(title,entries):
            if self.bar.actions(): self.bar.addSeparator()
            head=QLabel(ui_text(title))
            head.setObjectName('group')
            head_act = self.bar.addWidget(head)
            head_act.setVisible(show_toolbar_labels())
            self._bar_group_actions.append(head_act)
            for name,icon_name in entries:
                item=tools[name] if name in tools else self.undo_action
                bind_icon(item, icon_name)
                self.bar.addAction(item)
        group('文件',[('导入数据','folder_open'),('新建文件夹','folder_plus'),('新建 Markdown…','note_plus'),
                     ('新建绘图方案','plot_plus'),('刷新','refresh')])
        group('编辑',[('撤回','undo'),('添加图层','layers_plus')])
        self.clean_tool=QAction(ui_text('去除宇宙射线 / 异常点…'),self)
        self.bar.insertAction(tools['添加图层'],self.clean_tool)
        self.clean_tool.triggered.connect(self.clean_selected)
        bind_icon(self.clean_tool,'clean_spike')
        bind_icon(lens,'magnifier')
        self.bar.insertAction(tools['添加图层'],lens)
        self.browse_cut=len(self.bar.actions())-1
        group('绘图',[])
        # Keep the File menu and Ctrl+S available when analysis tools are hidden.
        save_tool=self.bar.addAction(ui_text('保存绘图方案'))
        save_tool.triggered.connect(self.save)
        bind_icon(save_tool,'save')
        self.template_menu=menus[2].addMenu(ui_text('绘图设置模板'))
        self.template_menu.aboutToShow.connect(self.populate_templates)
        save_button=self.bar.widgetForAction(save_tool)
        save_button.setMenu(self.template_menu)
        save_button.setPopupMode(QToolButton.MenuButtonPopup)
        bind_icon(tools['工作区布局…'], 'layout_grid')
        self.bar.addAction(tools['工作区布局…'])
        self.bar.addWidget(self.layoutMode)
        for name,icon_name in [('色系',None),('绘图范围','axis_range'),('自适应','fit')]:
            if name=='色系':
                from .palettes import swatch, colors_for
                tools[name].setIcon(swatch(colors_for('分类对比',4), 20))
            else: bind_icon(tools[name], icon_name)
            self.bar.addAction(tools[name])
        group('输出',[('导出图形','export_img'),('导出工作区','export_doc')])
        for title,widget,key in [('文件浏览器',left,'Ctrl+B'),('右侧面板',right,'Ctrl+Shift+B')]:
            a=menus[3].addAction(ui_text(title))
            a.setCheckable(True)
            a.setChecked(True)
            a.setShortcut(key)
            a.toggled.connect(widget.setVisible)
        menus[3].addSeparator()
        action(3,'浏览模式',lambda:self.cat and self.mode.setValue(0),'Ctrl+1')
        action(3,'分析模式',lambda:self.cat and self.mode.setValue(1),'Ctrl+2')
        action(3,'切换主题',lambda:cycle_theme(persist=True),'Ctrl+T')
        menus[3].addSeparator()
        self.toolbar_labels_action = menus[3].addAction(ui_text('显示工具栏文字'))
        self.toolbar_labels_action.setCheckable(True)
        self.toolbar_labels_action.setChecked(show_toolbar_labels())
        self.toolbar_labels_action.toggled.connect(lambda checked: set_toolbar_labels(checked, persist=True))
        from .fit_panel import library
        edit.addAction(ui_text('拟合函数库…'),lambda:library(self))
        action(4,'快捷键一览',self.show_shortcuts,'F1')
        action(4,'光谱对比说明',lambda:QMessageBox.information(self,'Labcraft Studio',
            ui_text('拖动文件至画布，或双击添加图层。勾选控制显示，拖动调整顺序。删除图层不影响文件。')))
        self._split_h_shortcut = QShortcut(QKeySequence('Ctrl+\\'), self)
        self._split_h_shortcut.activated.connect(lambda: self.mode.value() and self.board.divide('horizontal'))
        self._split_v_shortcut = QShortcut(QKeySequence('Ctrl+Shift+\\'), self)
        self._split_v_shortcut.activated.connect(lambda: self.mode.value() and self.board.divide('vertical'))
        self.search.textChanged.connect(self.filter_tree)
        self.tree.itemSelectionChanged.connect(self.inspect)
        self.tree.currentItemChanged.connect(self.preview_current)
        self.analysis_tools=self.bar.actions()[self.browse_cut:]
        self.analysis_tools.remove(tools["添加图层"])
        self.analysis_tools.remove(tools["绘图范围"])
        self.layer_button=self.bar.widgetForAction(tools["添加图层"])
        corner = QWidget(self.menuBar())
        corner.setFixedSize(84, 26)
        corner_layout = QHBoxLayout(corner)
        corner_layout.setContentsMargins(0, 2, 8, 2)
        corner_layout.setSpacing(0)
        self.theme_switcher = ThemeSwitcher(corner)
        corner_layout.addWidget(self.theme_switcher)
        self.menuBar().setCornerWidget(corner, Qt.TopRightCorner)
        theme_notifier().changed.connect(self.refresh_theme_visuals)
        theme_notifier().toolbar_labels_changed.connect(self.refresh_toolbar_labels)
        self.board.rebuild()
        self.change_mode(0)
        self.sync_toolbar_tooltips()
        self.refresh()

    def sync_toolbar_tooltips(self):
        self.bar.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        for item, _icon_name in getattr(self, '_themed_icons', ()):
            title = (item.text() or '').replace('&', '').rstrip('….').strip()
            shortcut = item.shortcut().toString()
            tip = f"{title} ({shortcut})" if (shortcut and shortcut not in title) else title
            if item is self.magnifier.action:
                tip=ui_text('放大镜 · 滚轮调节倍率，缩到最小后再向下滚动退出')
            if tip:
                item.setToolTip(tip)
                widget = self.bar.widgetForAction(item)
                if widget is not None:
                    widget.setAttribute(Qt.WA_AlwaysShowToolTips, True)
                    widget.setToolTip(tip)
        for act in self.bar.actions():
            if not act.isSeparator():
                w = self.bar.widgetForAction(act)
                if isinstance(w, QToolButton):
                    w.setAttribute(Qt.WA_AlwaysShowToolTips, True)
                    if not w.toolTip():
                        title = (act.text() or '').replace('&', '').rstrip('….').strip()
                        if title:
                            act.setToolTip(title)
                            w.setToolTip(title)
        if hasattr(self, 'layoutMode'):
            self.layoutMode.setAttribute(Qt.WA_AlwaysShowToolTips, True)
            self.layoutMode.setToolTip(ui_text('绘图模式'))
        for (btn, _icon), tip in zip(getattr(self, 'mode_buttons', ()), ('浏览模式 (Ctrl+1)', '分析模式 (Ctrl+2)')):
            btn.setToolTip(ui_text(tip))
        install_hover_tooltips(self.bar)

    def show_shortcuts(self):
        QMessageBox.information(
            self,
            ui_text('快捷键一览'),
            ui_text(
                '项目与文件：\n'
                '  Ctrl+N  新建项目 · Ctrl+O  打开项目 · Ctrl+Shift+O  打开文件夹\n'
                '  Ctrl+I  导入数据 · Ctrl+Shift+I  导入文件夹 · Ctrl+Shift+N  新建文件夹\n'
                '  Ctrl+S  保存绘图方案 · Ctrl+Shift+S  另存为 · Ctrl+L  打开绘图方案\n'
                '  F5  刷新 · Ctrl+F  搜索 · F2  重命名 · Delete  移至回收站\n\n'
                '模式与视图：\n'
                '  Ctrl+1  浏览模式 · Ctrl+2  分析模式 · Ctrl+T  切换主题\n'
                '  Ctrl+B  文件浏览器 · Ctrl+Shift+B  右侧面板 · Esc  退出面板最大化\n\n'
                '分析与绘图：\n'
                '  Ctrl+Alt+N  新建绘图方案 · F2  重命名图层\n'
                '  Ctrl+D  添加图层 · Ctrl+Backspace  移除当前图层 · Ctrl+Z  撤回\n'
                '  Ctrl+R  绘图范围 · Home  自适应 · Ctrl+Shift+P  色系\n'
                '  Ctrl+Shift+L  工作区布局 · Ctrl+\\  向右拆分 · Ctrl+Shift+\\  向下拆分\n'
                '  Alt+V  添加竖线 · Alt+H  添加横线 · Alt+T  添加说明文本\n'
                '  Ctrl+E  导出图形 · Ctrl+Shift+E  导出工作区'
            ),
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'right_split'):
            return
        w = event.size().width()
        if not self._compact_layout and w < 1080:
            self._set_compact_layout(True)
        elif self._compact_layout and w > 1140:
            self._set_compact_layout(False)

    def _set_compact_layout(self, compact):
        self._compact_layout = compact
        right = self.right_split
        if compact:
            right.setMaximumWidth(16777215)
            right.setOrientation(Qt.Horizontal)
            self.outer_split.addWidget(right)
            self.outer_split.setStretchFactor(0, 3)
            self.outer_split.setStretchFactor(1, 1)
            h = max(540, self.height())
            self.outer_split.setSizes([int(h * 0.64), int(h * 0.36)])
            w = max(720, self.width())
            right.setSizes([w // 2, w // 2])
            self.main_split.setSizes([236, max(360, w - 260)])
        else:
            right.setOrientation(Qt.Vertical)
            right.setMaximumWidth(510)
            self.main_split.addWidget(right)
            self.main_split.setStretchFactor(1, 1)
            w = max(1160, self.width())
            self.main_split.setSizes([248, max(540, w - 610), 340])
            right.setSizes([265, 520])

    def refresh_toolbar_labels(self, *_args):
        labels_on = show_toolbar_labels()
        if hasattr(self, 'toolbar_labels_action'):
            self.toolbar_labels_action.blockSignals(True)
            self.toolbar_labels_action.setChecked(labels_on)
            self.toolbar_labels_action.blockSignals(False)
        self.bar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if labels_on else Qt.ToolButtonIconOnly)
        for act in getattr(self, '_bar_group_actions', ()):
            act.setVisible(labels_on and (act not in self.analysis_tools or bool(self.mode.value())))
        self.sync_toolbar_tooltips()

    def refresh_theme_visuals(self, *_args):
        if hasattr(self, '_search_action'):
            self._search_action.setIcon(ui_icon('search', 14))
        for btn, icon_name in getattr(self, 'mode_buttons', ()):
            btn.setIcon(ui_icon(icon_name, 14))
        for item, icon_name in getattr(self, '_themed_icons', ()):
            item.setIcon(ui_icon(icon_name, 16))
        self.folder_button.setIcon(ui_icon('folder_plus',16))
        folder_icon = ui_icon('folder', 16)
        self.stack.blockSignals(True)
        for folder in self.stack.folders.values():
            folder.setIcon(0,folder_icon)
            self.stack.style_folder(folder)
        self.stack.blockSignals(False)
        file_icon = ui_icon('file_chart', 16)
        if self.cat:
            recipes_icon = plot_plans_icon()
            for path, node in self.nodes.items():
                node.setIcon(0, recipes_icon if path == self.cat.recipes else folder_icon)
            for node in self.items.values():
                node.setIcon(0, file_icon)
            image_icon, text_icon = ui_icon('file_image', 16), ui_icon('file_text', 16)
            for key, node in getattr(self, 'asset_items', {}).items():
                category = self.cat.assets.get(key)
                node.setIcon(0, image_icon if category == 'image' else text_icon)
            recipe_icon = ui_icon('recipe', 16)
            for node in getattr(self, 'recipe_items', {}).values():
                node.setIcon(0, recipe_icon)
            if hasattr(self, 'bin_node') and self.bin_node is not None:
                self.bin_node.setIcon(0, ui_icon('trash', 16))
        self.browser.refresh_theme(refresh_thumbnails=self.center.currentWidget() is self.browser)
        self.board.refresh_theme()
        for panel in self.board.plots():
            panel.refresh_theme()
        self.idle_plot.refresh_theme()

    @editing('绘图模式')
    def options(self):
        self.cfg.update(mode=self.layoutMode.currentData())
        self.draw()

    def sync(self):
        self.legend_panel.sync()
        self.layoutMode.blockSignals(True)
        self.layoutMode.setCurrentIndex(max(0, self.layoutMode.findData(self.cfg['mode'])))
        self.layoutMode.blockSignals(False)

    def compared(self):
        return [self.cat.files[l['id']] for l in self.layers if pl.layer_visible(l) and l['id'] in self.cat.files]

    def directory_changed(self,folder):
        if not self.cat: return
        path=Path(folder)
        if path in self.nodes:
            self.timer.start(450)

    def export_workspace(self):
        if not self.cat: return
        from .workspace_export import ExportDialog
        dialog=ExportDialog(self.board)
        try: dialog.exec()
        finally: dialog.deleteLater()

    def output(self):
        if not self.active_plot.has_visible_layers(): return
        path,fmt=QFileDialog.getSaveFileName(self,ui_text('导出为新文件'),'','PNG (*.png);;SVG (*.svg)')
        if path:
            try:
                if not path.lower().endswith(('.png','.svg')): path+=('.svg' if 'SVG' in fmt else '.png')
                pl.export(Path(path),self.plot_data(),self.cfg,panel=self.active_plot)
                self.record_output(Path(path))
            except Exception as exc: self.warn(exc)

    def export_pair(self):
        if not self.cat or not self.finish_meta(): return
        rows=self.selected()
        if len(rows)!=1: return self.warn('请选择一条光谱')
        folder=QFileDialog.getExistingDirectory(self,ui_text('导出光谱与伴随文件'))
        if not folder: return
        dest=Path(folder).resolve()/rows[0]['name']
        try:
            internal=dest.is_relative_to(self.cat.root)
            if internal and dest.parent not in self.cat.dirs or dest.is_relative_to(self.cat.recipes):
                raise ValueError('请选择普通数据文件夹')
            self.cat.duplicate(rows[0]['id'],dest,independent=internal)
            if internal: self.rescan(force=True)
            self.statusBar().showMessage(ui_message('已导出文件对 '+str(dest)),5000)
        except Exception as exc: self.warn(exc)

    def check_storage(self):
        if not self.cat or self.rescan(force=True) is False: return
        QMessageBox.information(self,ui_text('项目完整性'),ui_message(chr(10).join(map(str,self.cat.errors)) or '已重建索引，未发现关联异常'))

    def resolve_storage(self):
        from . import storage as st
        from .pairs import independent_copy
        if not self.cat or not self.finish_meta(): return
        cat=self.cat
        keys=[k for group in cat.conflicts.values() for k in group if not k.startswith('.trash/')]
        keys.extend(cat.unpaired)
        if not keys: return self.check_storage()
        key,ok=QInputDialog.getItem(self,ui_text('解决冲突'),ui_text('指定为独立副本或新导入（仅缺失伴随文件时）。取消可暂缓。'),keys,0,False)
        if not ok: return
        path=st.side(cat.root/key)
        try:
            with st.lock(cat.control):
                if key in cat.raw:
                    st.atomic(st.checked(cat.root,path),independent_copy(st.decode(cat.raw[key])),cat.raw[key])
                else:
                    cat.register(cat.root/key)
            self.rescan(force=True)
        except Exception as exc: self.warn(exc)

    def migration_report(self):
        if not self.cat: return
        path=self.cat.control/'migration_report.json'
        QMessageBox.information(self,ui_text('迁移报告'),ui_message(path.read_text(encoding='utf8') if path.is_file() else '无迁移记录'))

    def choose_folder(self):
        path=QFileDialog.getExistingDirectory(self,ui_text('选择项目根目录'))
        if not path: return
        root=Path(path)
        if root.name=='.labcraft': root=root.parent
        if not (root/Catalog.filename).is_file() and not (root/'project.labcraft').is_file() and not (root/'.labcraft/migration.json').is_file():
            return self.warn('未找到项目，请选择项目根目录。')
        return self.open(root)

    def choose(self):
        path=QFileDialog.getOpenFileName(self,ui_text('打开项目'),'','Labcraft (*.labcraft project.json)')[0]
        if path: return self.open_entry(Path(path))

    def open_entry(self,path):
        if path.name=='project.json' and path.parent.name=='.labcraft':
            return self.open(path.parent.parent)
        if path.name.casefold()=='project.labcraft':
            return self.open(path.parent)
        if path.suffix.lower()=='.labcraft' and (path.parent/Catalog.filename).is_file():
            return self.open(path.parent)
        return self.warn('未找到对应项目，请选择项目根目录中的入口文件。')

    def new_project(self):
        root=QFileDialog.getExistingDirectory(self,ui_text('选择新建或已有的实验目录'))
        if root: self.enter(Path(root))

    def enter(self,root):
        if (root/'.labcraft').exists() or (root/'project.labcraft').exists(): return self.open(root)
        info=self.details(root,{'name':root.name})
        if info: return self.open(root,info)
        return False

    def details(self,root,info,created=None):
        dlg=QDialog(self)
        dlg.setWindowTitle(ui_text('项目属性' if created else '新建项目'))
        dlg.resize(510,470)
        form=QFormLayout(dlg)
        path=QLabel(str(root))
        path.setWordWrap(True)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow(ui_text('项目文件夹'),path)
        if created: form.addRow(ui_text('创建时间'),QLabel(created))
        fields={}
        for key,label in [('name','项目名称'),('owner','负责人'),('system','研究体系'),
                          ('instrument','仪器 / 平台'),('description','项目说明')]:
            field=QPlainTextEdit() if key=='description' else QLineEdit()
            if key=='description': field.setPlainText(info.get(key,''))
            else: field.setText(info.get(key,''))
            form.addRow(ui_text(label),field)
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

    def retranslate_ui(self, language):
        if hasattr(self, 'theme_switcher'):
            self.theme_switcher.refresh()
        self.sync_toolbar_tooltips()
        if self.cat:
            self.title()
            if getattr(self, 'bin_node', None):
                self.bin_node.setText(0, ui_text('项目回收站  ({})').format(len(self.recycled)))
            plans = self.nodes.get(self.cat.recipes)
            if plans:
                plans.setText(0, ui_text('绘图方案'))
        self.browser.translate_more()
        self.history_label()
        index = self.stack.currentRow()
        if 0 <= index < len(self.layers) and 'fit' in self.layers[index]:
            layer = self.layers[index]
            self.y.setItemText(layer['y'], ui_text(layer['output']))
        if not self.meta_rows and not self.info.property("userText"):
            self.info.setText(ui_text('请选择光谱'))
        for frame in self.board.frames.values():
            panel = frame.content
            if frame.spec['type']=='parameter_table':
                panel.reload()
                frame.title.setText(frame.title.text().split()[0]+'   '+ui_text('参数表格'))
            if hasattr(panel, 'graph'):
                for i, guide in enumerate(panel.guides.items):
                    row = panel.guides.list.item(i)
                    if row:
                        row.setText(panel.guides.caption(guide))
                for item in panel.graph.scene().items():
                    if getattr(item, 'empty_caption', None):
                        item.setText(ui_text(item.empty_caption))

    def title(self):
        name=self.cat.info['name']
        self.mode_panel.setToolTip(str(self.cat.root))
        active=self.current_recipe.stem if self.current_recipe else ui_text('未命名绘图')
        self.setWindowTitle(f'{name}  ·  {active}  —  Labcraft Studio')

    def warn(self,msg):
        QMessageBox.warning(self,'Labcraft',ui_message(str(msg)))

    def open(self,root,create=None):
        if not self.board.flush() or not self.finish_meta() or not self.confirm_workspace_change(): return False
        try:
            from .migration import prepare
            migrated=prepare(Path(root).resolve(),self) if create is None else False
            if migrated is None: return False
            cat=Catalog(root,create)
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
        cat.before_move=self.board.flush
        cat.on_move=self.record_move
        cat.watcher=self.watcher
        self.current_recipe=None
        self.recipe_stamp=None
        self.recipe_bytes=None
        self.board.clear_preview()
        for doc in self.board.documents.values(): doc.deleteLater()
        self.board.documents.clear()
        self.board.unlinked.clear()
        self.board.saved=None
        if self.board.extended: self.board.restore_state()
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
        if not migrated and len(self.bin_items)>self.bin_limit:
            self.trim_bin()
            self.build(set(),{cat.root})
        self.tree.setCurrentItem(self.nodes[cat.root])
        try:
            cat.ensure_entry()
        except (OSError,ValueError) as exc:
            self.statusBar().showMessage(ui_message(f'未能生成项目入口，可用 Ctrl+Shift+O 打开项目文件夹。{exc}'),12000)
        return True

    def folder_for(self,item):
        if not item or item.data(0,BIN): return self.cat.root
        path=Path(item.toolTip(0))
        return path.parent if item.data(0,Qt.UserRole) or item.data(0,Qt.UserRole+1) or item.data(0,ASSET) else path

    def new_folder(self,checked=False,parent=None):
        if not self.finish_meta(): return
        if not self.cat: return self.warn('请先打开项目')
        parent=parent or self.folder_for(self.tree.currentItem())
        name,ok=QInputDialog.getText(self,ui_text('新建文件夹'),ui_message(f'在 {parent.name} 下创建'))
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
            plans,changes=self.cat.move_items(paths,folder)
        except Exception as exc:
            self.warn(exc)
            return
        if not plans: return
        self.search.clear()
        self.rescan(changes,force=True)
        if folder in self.nodes: self.nodes[folder].setExpanded(True)
        first=next(iter(plans.values()))
        item=self.nodes.get(self.cat.root/first) or self.items.get(first) or self.asset_items.get(first)
        if item:
            if first in self.items or first in self.asset_items:
                self.tree.setCurrentItem(item,0,QItemSelectionModel.NoUpdate)
            else:
                self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        self.statusBar().showMessage(ui_message(f'已移动 {len(plans)} 项至 {folder.name}'),5000)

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
        previous_errors=list(map(str,self.cat.errors))
        try: self.cat.scan()
        except Exception as exc:
            self.warn(exc)
            return False
        if previous_errors!=list(map(str,self.cat.errors)):
            force=True
        links={key:r['dataset_id'] for key,r in previous[1].items() if 'dataset_id' in r}
        changes=dict(changes)
        for layer in [l for plot in self.board.plots() for l in plot.layers]:
            if layer.get('source')=='parameters': continue
            key=layer['id']
            if key.startswith('Missing Dataset/'): links[key]=key.split('/')[1]
        for old,new in self.cat.recipe_paths(links).items():
            if old!=new: changes.setdefault(old,new)
        if not force and not changes and previous==(self.cat.dirs,self.cat.files,self.cat.stamps):
            self.meta_rows=self.selected()
            self.show_recipes()
            return
        for plot in self.board.plots():
            for layer in plot.layers:
                if layer.get('source')=='parameters': continue
                layer['id']=changes.get(layer['id'],layer['id'])
            plot.layers=[l for l in plot.layers if not l['id'].startswith('.trash/')]
            if plot is not self.active_plot: plot.draw()
        self.board.refresh_assets(previous[2])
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
        folder_icon=ui_icon('folder', 16)
        file_icon=ui_icon('file_chart', 16)
        for path in self.cat.dirs:
            node=QTreeWidgetItem(self.nodes.get(path.parent,self.tree),[path.name or str(path)])
            if path==self.cat.recipes: node.setText(0,ui_text('绘图方案'))
            if path in (self.cat.root,self.cat.recipes):
                node.setFlags(node.flags() & ~Qt.ItemIsDragEnabled)
            node.setIcon(0,plot_plans_icon() if path==self.cat.recipes else folder_icon)
            node.setToolTip(0,str(path))
            self.nodes[path]=node
        for key,row in self.cat.files.items():
            path=self.cat.path(row)
            node=QTreeWidgetItem(self.nodes[path.parent],[path.name])
            node.setData(0,Qt.UserRole,key)
            node.setFlags(node.flags() & ~Qt.ItemIsDropEnabled)
            node.setIcon(0,file_icon)
            node.setToolTip(0,str(path))
            self.items[key]=node
        self.populate_assets()
        # Keep the complete plans subtree just above the recycle bin.
        root=self.nodes[self.cat.root]
        plans=self.nodes.get(self.cat.recipes)
        if plans is not None:
            root.addChild(root.takeChild(root.indexOfChild(plans)))
        for path in expanded:
            if path in self.nodes: self.nodes[path].setExpanded(True)
        self.populate_bin()
        self.tree.blockSignals(False)
        self.show_recipes(True)
        watched=set(self.watcher.directories())
        wanted={str(p) for p in self.nodes}
        if watched-wanted: self.watcher.removePaths(list(watched-wanted))
        if wanted-watched: self.watcher.addPaths(list(wanted-watched))
        self.restore(selected)
        self.refresh()
        if self.cat.errors: self.statusBar().showMessage(ui_message(str(self.cat.errors[0])))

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
                menu.addAction(ui_text('打开绘图方案'),lambda:self.activate_node(item))
                scheme=Path(item.toolTip(0))
                targets=menu.addMenu(ui_text('移动到文件夹'))
                for folder in self.recipe_folders():
                    if folder!=scheme.parent:
                        targets.addAction(folder.relative_to(self.cat.root).as_posix(),
                                          lambda checked=False,dest=folder:self.move_files([scheme],dest))
                targets.setEnabled(not targets.isEmpty())
                menu.addAction(ui_text('重命名绘图方案  F2'),lambda:self.rename_scheme(item))
                menu.addAction(ui_text('移至项目回收站  Delete'),lambda:self.delete_items(recipe=scheme))
                menu.addAction(ui_text('在资源管理器中打开'),self.reveal)
                menu.exec(self.tree.viewport().mapToGlobal(pos))
                return
            if self.selected():
                menu.addAction(ui_text('对比拟合参数…'),lambda:self.board.parameters.start(selected=True))
                menu.addAction(ui_text('绘制参数…'),lambda:self.board.parameters.start(plot=True,selected=True))
            self.asset_menu(menu,item)
            menu.addAction(ui_text('新建文件夹'),lambda:self.new_folder(parent=self.folder_for(item)))
            menu.addAction(ui_text('在资源管理器中打开'),self.reveal)
            menu.addAction(ui_text('复制完整路径'),lambda:QApplication.clipboard().setText(item.toolTip(0)))
            menu.addAction(ui_text('重命名  F2'),self.rename_item)
            menu.addAction(ui_text('移至项目回收站'),self.delete_items)
            if not item.data(0,Qt.UserRole): menu.addAction(ui_text('展开子目录'),lambda:self.tree.expandRecursively(self.tree.indexFromItem(item)))
            menu.exec(self.tree.viewport().mapToGlobal(pos))
        finally:
            menu.deleteLater()

    def import_files(self):
        if not self.cat: return self.warn('请先打开或新建项目')
        names=QFileDialog.getOpenFileNames(self,ui_text('导入光谱'),'',ui_message('光谱 (*.dat *.asc *.txt *.tsv *.csv)'))[0]
        if names: self.import_data(list(map(Path,names)))

    def import_dir(self):
        if not self.cat: return self.warn('请先打开或新建项目')
        folder=QFileDialog.getExistingDirectory(self,ui_text('选择外部数据目录'))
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
        dlg.setWindowTitle(ui_text('导入为 CSV'))
        form=QFormLayout(dlg)
        dest=QComboBox()
        dest.setMinimumWidth(320)
        current=self.tree.currentItem()
        folder=self.folder_for(current)
        if folder.is_file(): folder=folder.parent
        for path in self.nodes:
            if path.is_relative_to(self.cat.recipes): continue
            dest.addItem(str(path.relative_to(self.cat.root)) if path!=self.cat.root else ui_text('项目根目录'),str(path))
        dest.setCurrentIndex(max(0,dest.findData(str(folder))))
        form.addRow(ui_message(f'目标目录（{len(jobs)} 个文件）'),dest)
        header=QCheckBox(ui_text('写入列名（默认仅数值，便于拖入 Igor）'))
        form.addRow(header)
        form.addRow(QLabel(ui_text('保留源文件及子目录结构，同名文件自动添加 _2、_3。')))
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
        progress=QProgressDialog(ui_text('正在转换光谱'),ui_text('停止'),0,len(jobs),self)
        progress.setWindowModality(Qt.WindowModal)
        self.timer.stop()
        self.watcher.blockSignals(True)
        try:
            for i,(source,subdir) in enumerate(jobs):
                progress.setValue(i)
                if progress.wasCanceled(): break
                try:
                    target=import_one(source,destination/subdir,self.cat.root,include_header)
                    identity=target.stat().st_ino
                    try:
                        self.cat.register(target,source)
                    except Exception:
                        if target.stat().st_ino==identity: target.unlink()
                        raise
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
        self.statusBar().showMessage(ui_message(result))
        if errors:
            msg=QMessageBox(QMessageBox.Warning,ui_message('导入结果'),ui_message(result+'，失败 '+str(len(errors))+' 个'),parent=self)
            msg.setDetailedText(ui_message(chr(10).join(errors)))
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
        if len(paths)==1 and paths[0].is_file() and (paths[0].suffix.lower()=='.labcraft' or
                (paths[0].name=='project.json' and paths[0].parent.name=='.labcraft')):
            self.open_entry(paths[0])
            e.setDropAction(Qt.CopyAction)
            e.accept()
            return
        if self.cat and any(p.is_relative_to(self.cat.root/'.trash') for p in paths):
            return self.warn('回收站数据请先还原')
        if self.cat and any(not p.is_relative_to(self.cat.root) for p in paths) and not any(p.name=='project.labcraft' or (p/'project.labcraft').is_file() or (p/Catalog.filename).is_file() for p in paths):
            e.setDropAction(Qt.CopyAction)
            e.accept()
            assets=[p for p in paths if p.suffix.lower() in FORMATS and p.is_file()]
            if assets:
                folder=self.folder_for(self.tree.currentItem())
                if QMessageBox.question(self,ui_text('导入素材'),ui_message(f'复制 {len(assets)} 个素材至 {folder}？'))==QMessageBox.Yes:
                    self.add_assets(folder,paths=assets)
            rest=[p for p in paths if p not in assets]
            if rest: self.import_data(rest)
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
        name,ok=QInputDialog.getText(self,ui_text('重命名'),ui_text('新名称'),text=p.name)
        if not ok: return
        try: self.rescan(self.cat.manage([p],name=name))
        except Exception as exc: self.warn(exc)

    def delete_items(self,checked=False,*,recipe=None):
        if not self.finish_meta(): return False
        paths=[recipe] if recipe else [Path(i.toolTip(0)) for i in self.tree.selectedItems() if not i.data(0,BIN)]
        if not paths: return
        names=chr(10).join(str(p.relative_to(self.cat.root)) for p in paths[:8])
        if QMessageBox.question(self,ui_text('移至项目回收站'),ui_message(f'移入项目回收站（共 {len(paths)} 项，含子目录）？超过 {self.bin_limit} 个文件会永久清理最早移入的文件。'+chr(10)+names),
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
        try:
            changes=self.cat.manage(paths)
            self.cat.scan()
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
        for key,node in getattr(self,'asset_items',{}).items():
            match=all(t in key.casefold() for t in terms)
            node.setHidden(not match)
            if not match: node.setSelected(False)
            if match and terms: visible.update((self.cat.root/key).parents)
        for p,node in self.recipe_items.items():
            match=all(t in p.relative_to(self.cat.recipes).with_suffix("").as_posix().casefold() for t in terms)
            node.setHidden(not match)
            if match and terms: visible.update(p.parents)
        for path,node in self.nodes.items():
            node.setHidden(bool(terms) and path not in visible)
            if terms and path in visible: node.setExpanded(True)
        self.tree.blockSignals(False)
        if before!=len(self.tree.selectedItems()): self.inspect()
        self.count.setText(ui_text('光谱') + f'  {count}')

    def closeEvent(self,event):
        focused=self.focusWidget()
        if focused: focused.clearFocus()
        if not self.finish_meta() or not self.board.flush() or not self.confirm_plot_exit():
            event.ignore()
            return
        app=QApplication.instance()
        if app: app.removeEventFilter(self.board)
        self.timer.stop()
        self.magnifier.dismiss()
        self.browser.cancel()
        self.browser.pool.waitForDone()
        if self.cat: self.cat.db.close()
        super().closeEvent(event)

def smoke_test(app):
    """Start the packaged app without opening or modifying any user project."""
    from tempfile import TemporaryDirectory
    from PySide6.QtCore import QSettings
    from .ui_language import catalog

    with TemporaryDirectory() as tmp:
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
        app.setWindowIcon(QIcon(str(Path(__file__).with_name("branding") / "logo.svg")))
        if app.windowIcon().isNull() or not catalog() or not list(Path(__file__).with_name("models").glob("*.ipf")):
            return 1
        configure_language(app)
        apply_theme(app, "aurora_light")
        win = Window()
        win.show()
        for name in ("darkroom", "titanium", "aurora_light"):
            apply_theme(app, name)
            app.processEvents()
        win.hide()
        win.deleteLater()
        app.processEvents()
    return 0


def run():
    app=QApplication(sys.argv)
    app.setApplicationName("Labcraft Studio")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("branding") / "logo.svg")))
    if "--smoke-test" in sys.argv:
        return smoke_test(app)
    configure_language(app)
    apply_theme(app)
    window=Window()
    add_language_menu(window, app)
    window.show()
    if len(sys.argv) > 1:
        candidate = Path(sys.argv[1])
        target = candidate.parent if candidate.is_file() else candidate if candidate.is_dir() else None
        if target is not None:
            window.open(target)
    return app.exec()
