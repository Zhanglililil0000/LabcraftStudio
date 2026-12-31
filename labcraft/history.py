from .ui_language import ui_message, ui_text
from .fit_models import MAX_PLOT_POINTS
from copy import deepcopy
from functools import wraps
import uuid
import json
import os

from PySide6.QtCore import QSettings, QFile
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QSpinBox, QDoubleSpinBox,
                               QTabWidget, QVBoxLayout, QWidget, QLabel, QComboBox)


def editing(label):
    def decorate(fn):
        import inspect
        no_args=len(inspect.signature(fn).parameters)==1
        @wraps(fn)
        def wrapped(obj,*args,**kwargs):
            if no_args: args=()
            w=getattr(obj,'host',obj)
            if not w.cat or w.recording_blocked:
                return fn(obj,*args,**kwargs)
            before=w.snapshot()
            w.recording_blocked=True
            try:
                result=fn(obj,*args,**kwargs)
            finally:
                w.recording_blocked=False
            after=w.snapshot()
            if before[:4]!=after[:4] or before[5]!=after[5]:
                w.remember(label,before)
            return result
        return wrapped
    return decorate


class History:
    def start_history(self):
        self.settings=QSettings(QSettings.IniFormat,QSettings.UserScope,'LabcraftStudio','preferences')
        def setting(key,default,lo,hi):
            try: value=type(default)(self.settings.value(key,default))
            except (TypeError,ValueError,OverflowError): return default
            return max(lo,min(hi,value))

        self.window_size=setting('clean/window',11,3,10001)|1
        self.factor=setting('clean/factor',3.,1.01,100000.)
        self.steps=setting('history/steps',10,1,1000)
        self.max_layers=setting('plot/maxLayers',10,1,1000)
        mode=setting('plot/fitSampling',5,-1,11)
        self.fit_sampling=(mode if mode in (0,1,2,5,10) else 5,setting('plot/fitPoints',2000,2,MAX_PLOT_POINTS))
        self.thumb_limit=setting('browse/initialCount',14,1,10000)
        self.bin_limit=setting('files/trashLimit',100,1,100000)
        self.history=[]
        self.recording_blocked=False

    def preferences(self):
        dialog=QDialog(self)
        dialog.setWindowTitle(ui_text('首选项'))
        dialog.setMinimumWidth(400)
        layout=QVBoxLayout(dialog)
        tabs=QTabWidget()
        layout.addWidget(tabs)
        values=[]
        for title,label,initial,limit,tip in [
            ('回收站','最大文件数量',self.bin_limit,100000,'按项目计数。超限时永久清理最早移入的文件，清理后撤回记录重置。'),
            ('编辑','撤回记忆步数',self.steps,1000,'切换项目或退出时清空历史记录。'),
            ('浏览','首次显示缩略图数量',self.thumb_limit,10000,'超过此数量时显示“加载全部”，默认 14 张。'),
            ('绘图','最大图层数量',self.max_layers,1000,'隐藏图层也计入上限。已有图层不会被删除。')]:
            page=QWidget()
            form=QFormLayout(page)
            field=QSpinBox()
            if title=='浏览': field.setObjectName('thumbnailLimit')
            field.setRange(1,limit)
            field.setValue(initial)
            values.append(field)
            form.addRow(label,field)
            help_text=QLabel(tip)
            help_text.setWordWrap(True)
            form.addRow(help_text)
            if title=='绘图':
                sampling=QComboBox()
                sampling.setObjectName('fitSampling')
                for mode,text in [(1,'原始采样点'),(2,'2 倍采样'),(5,'5 倍采样（默认）'),(10,'10 倍采样'),(0,'自定义点数')]:
                    sampling.addItem(ui_text(text),mode)
                sampling.setCurrentIndex(sampling.findData(self.fit_sampling[0]))
                points=QSpinBox()
                points.setObjectName('fitPoints')
                points.setRange(2,MAX_PLOT_POINTS)
                points.setValue(self.fit_sampling[1])
                points.setEnabled(sampling.currentData()==0)
                sampling.currentIndexChanged.connect(lambda:points.setEnabled(sampling.currentData()==0))
                form.addRow(ui_text('拟合曲线采样密度'),sampling)
                form.addRow(ui_text('点数（含两端）'),points)
                note=QLabel(ui_text('用于拟合曲线和图形导出，最多生成 100 万点。残差始终使用原始采样点。'))
                note.setWordWrap(True)
                form.addRow(note)
            tabs.addTab(page,ui_message(title))
        page=QWidget()
        form=QFormLayout(page)
        window=QSpinBox()
        window.setRange(3,10001)
        window.setSingleStep(2)
        window.setValue(self.window_size)
        factor=QDoubleSpinBox()
        factor.setRange(1.01,100000)
        factor.setValue(self.factor)
        form.addRow(ui_text('窗口大小（点）'),window)
        form.addRow(ui_text('平均值倍数'),factor)
        hint=QLabel(ui_text('去除宇宙射线 / 异常点。窗口包含中心点，计算均值时排除该点。偶数窗口向上取为奇数。'))
        hint.setWordWrap(True)
        form.addRow(hint)
        tabs.addTab(page,ui_text('数据处理'))
        values.extend([window,factor])
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel|QDialogButtonBox.RestoreDefaults)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        def reset():
            for v,d in zip(values,[100,10,14,10,11,3]): v.setValue(d)
            sampling.setCurrentIndex(sampling.findData(5))
            points.setValue(2000)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(reset)
        layout.addWidget(buttons)
        if dialog.exec():
            limit,steps,thumbs,layers,size,factor=[f.value() for f in values]
            if self.cat and limit<len(self.bin_items):
                from PySide6.QtWidgets import QMessageBox
                if QMessageBox.question(self,ui_text('永久清理'),ui_message(f'将永久清理 {len(self.bin_items)-limit} 个最早移入的文件，继续？'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
                self.bin_limit=limit
                self.trim_bin()
                self.rescan(force=True)
            self.bin_limit,self.steps,self.max_layers=limit,steps,layers
            self.settings.setValue('files/trashLimit',self.bin_limit)
            self.settings.setValue('history/steps',self.steps)
            self.settings.setValue('plot/maxLayers',self.max_layers)
            previous=self.fit_sampling
            self.fit_sampling=(sampling.currentData(),points.value())
            self.settings.setValue('plot/fitSampling',self.fit_sampling[0])
            self.settings.setValue('plot/fitPoints',self.fit_sampling[1])
            if self.cat and self.fit_sampling!=previous:
                for panel in self.board.plots():
                    if any('fit' in layer for layer in panel.layers): panel.draw()
            if self.thumb_limit!=thumbs:
                self.thumb_limit=thumbs
                self.settings.setValue('browse/initialCount',thumbs)
                if self.cat and not self.mode.value() and self.browser.pages.currentWidget()==self.browser.gallery and hasattr(self.browser,'entries'):
                    self.browser.folder(self.browser.gallery_title,self.browser.entries)
            self.window_size,self.factor=size|1,factor
            self.settings.setValue('clean/window',self.window_size)
            self.settings.setValue('clean/factor',factor)
            self.settings.sync()
            if self.settings.status()!=QSettings.NoError:
                self.warn('无法写入首选项，设置仅在本次运行期间生效')
            self.history=self.history[-self.steps:]
            self.history_label()

    def view_ranges(self):
        return [(p.vb.viewRange(),self.right_views[p].viewRange()[1] if p in self.right_views else None)
                for p in self.plots]

    def restore_view(self,ranges):
        for plot,((x,y),right) in zip(self.plots,ranges):
            plot.vb.setRange(xRange=x,yRange=y,padding=0)
            if right and plot in self.right_views:
                self.right_views[plot].setYRange(*right,padding=0)

    def snapshot(self):
        state=self.board.state() if self.board.extended else None
        return deepcopy((self.cfg,self.layers,self.current_recipe,self.stack.currentRow(),self.view_ranges(),state,self.board.saved))

    def remember(self,label,state=None,inverse=None):
        if self.recording_blocked: return
        self.history.append((label,state,inverse))
        del self.history[:-self.steps]
        self.history_label()

    def history_label(self):
        self.undo_action.setEnabled(bool(self.history))
        self.undo_action.setToolTip(ui_text('撤回')+' '+(ui_text(self.history[-1][0]) if self.history else '')+'  Ctrl+Z')

    def undo(self):
        from PySide6.QtWidgets import QPlainTextEdit
        if isinstance(self.focusWidget(),QPlainTextEdit):
            self.focusWidget().undo()
            return
        if not self.finish_meta() or not self.history: return
        if not self.board.flush(): return
        label,state,inverse=self.history[-1]
        self.recording_blocked=True
        try:
            if inverse: inverse()
            if state and not (label in ('绘图范围','自动范围') and self.restore_dual_ranges(state)):
                cfg,layers,path,index,ranges,workspace,saved=deepcopy(state)
                self.board.saved=saved
                if workspace or self.board.extended:
                    self.board.restore_state(workspace)
                self.cfg,self.layers=cfg,layers
                self.set_recipe(path if path and path.is_file() else None)
                self.sync()
                for k,b in self.axes.items(): b.setText(self.cfg[k])
                self.sync_ranges()
                self.guides.reload()
                self.render_layers(index)
                self.restore_view(ranges)
            self.history.pop()
            self.history_label()
            self.statusBar().showMessage(ui_message('已撤回 · '+label),3500)
        except Exception as exc:
            self.warn(f'无法撤回 {label}：{exc}')
        finally:
            self.recording_blocked=False

    def restore_dual_ranges(self,state):
        """Keep the live right axis during undo if only plot limits changed."""
        cfg,layers,path,_,_,workspace,_=state
        if (not self.right_views or path!=self.current_recipe or layers!=self.layers
                or bool(workspace)!=self.board.extended
                or (workspace and workspace['active_panel']!=self.board.active)):
            return False
        changed={k for k in cfg.keys()|self.cfg.keys() if cfg.get(k)!=self.cfg.get(k)}
        if not changed or not changed<={'xr','yr','y2r'}:
            return False
        self.cfg=deepcopy(cfg)
        self.sync_ranges()
        self.active_plot.apply_ranges()
        return True

    def reverse_metadata(self,values):
        with self.cat.write():
            for key,value in values.items():
                self.cat.db.execute('insert or replace into notes values(?,?)',(os.path.normcase(key),value))
        for key,value in values.items():
            if key in self.cat.files: self.cat.files[key]['meta']=value
        self.search_cache.clear()
        self.refresh()

    def record_move(self,paths,changes,trash,restore):
        if not paths: return
        original=self.snapshot() if not self.recording_blocked else None
        self.board.files_moved(paths,trash)
        if self.recording_blocked: return
        rev={v:k for k,v in paths.items()}
        mapping={v:k for k,v in changes.items()}
        root=self.cat.root
        def reverse():
            for old,new in rev.items():
                a,b=root/old,root/new
                if (not a.exists() or os.path.lexists(b) or a.resolve()!=a or b.resolve()!=b
                        or not b.is_relative_to(root) or not a.is_relative_to(root)):
                    raise ValueError('路径变化或原位置已有同名项，未覆盖')
                if restore: b.parent.mkdir(parents=True,exist_ok=True)
            self.cat.relocate(rev,mapping,trash=restore,restore=trash)
            self.rescan(mapping,force=bool(trash or restore))
        self.remember('删除' if trash else '还原' if restore else '移动或重命名',original,reverse)
        if self.current_recipe:
            for old,new in paths.items():
                if self.current_recipe.is_relative_to(root/old):
                    self.current_recipe=None if trash else root/new/self.current_recipe.relative_to(root/old)
                    if self.current_recipe is None: self.recipe_stamp=None
                    self.title()
                    break

    def record_output(self,path,previous=None,state=None):
        stamp=path.stat().st_mtime_ns
        saved=json.loads(path.read_text(encoding='utf8')) if state else None
        def reverse():
            if not path.is_file() or path.is_symlink() or path.resolve()!=path:
                raise ValueError('文件已被外部修改或移动')
            if (state and json.loads(path.read_text(encoding='utf8'))!=saved) or (not state and path.stat().st_mtime_ns!=stamp):
                raise ValueError('文件已被外部修改或移动')
            if previous is not None:
                self.cat.replace_recipe(path,previous,path.stat().st_mtime_ns)
            elif state:
                self.cat.manage([path])
                self.rescan(force=True)
            elif not QFile.moveToTrash(str(path))[0]:
                raise OSError('系统回收站不可用，已保留文件')
            self.show_recipes()
        self.remember('保存方案' if state else '导出图形',state,reverse)
