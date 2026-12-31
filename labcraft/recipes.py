"""Plot recipe navigation, persistence and layer restoration."""
from .ui_language import ui_message, ui_text
import json
from pathlib import Path

from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QInputDialog, QLineEdit, QMessageBox, QStyle, QTreeWidgetItem,
)

from . import plotting as pl
from . import workspace_recipe as wr
from .browser import BIN
from .catalog import recipe_stem
from .history import editing
from .plot_template import TEMPLATE_KEYS, TemplateDialog
from .theme import ui_icon


class Recipes:
    def populate_templates(self):
        menu=self.template_menu
        menu.clear()
        if not self.cat or not self.mode.value() or self.active_plot is self.idle_plot:
            menu.addAction(ui_text('请先在分析模式中选择绘图面板')).setEnabled(False)
            return
        try:
            templates=json.loads(self.settings.value('plot/templates','{}'))
            if not isinstance(templates,dict) or not all(isinstance(t,dict) for t in templates.values()):
                raise ValueError
        except (ValueError,TypeError):
            menu.addAction(ui_text('绘图设置模板格式无效')).setEnabled(False)
            return
        menu.addAction(ui_text('保存当前绘图设置为模板…'),lambda:self.save_template(templates))
        if not templates: return
        menu.addSection(ui_text('应用到当前绘图'))
        for name in sorted(templates):
            menu.addAction(name.replace('&','&&'),lambda checked=False,n=name:self.apply_template(templates[n]))
        menu.addSeparator()
        remove=menu.addMenu(ui_text('删除模板'))
        for name in sorted(templates):
            remove.addAction(name.replace('&','&&'),lambda checked=False,n=name:self.delete_template(templates,n))

    def save_template(self,templates):
        dialog=TemplateDialog(self,self.cfg)
        try:
            if not dialog.exec(): return
            name=dialog.name.text().strip()
            keys=dialog.selected_keys()
            if not name or not keys: return
        finally:
            dialog.deleteLater()
        if name in templates and QMessageBox.question(self,ui_text('绘图设置模板'),
                ui_text('覆盖同名模板？'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
        # Remember selected defaults even if their optional keys are absent.
        templates[name]={'_keys':keys,**{k:self.cfg[k] for k in keys if k in self.cfg}}
        self.write_templates(templates)

    def delete_template(self,templates,name):
        if QMessageBox.question(self,ui_text('删除模板'),ui_text('删除模板「{}」？').format(name),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
        del templates[name]
        self.write_templates(templates)

    def write_templates(self,templates):
        self.settings.setValue('plot/templates',json.dumps(templates,ensure_ascii=False))
        self.settings.sync()
        if self.settings.status()!=QSettings.NoError:
            return self.warn(ui_text('绘图设置模板保存失败'))
        self.statusBar().showMessage(ui_text('绘图设置模板已更新'),3000)

    @editing('应用绘图设置模板')
    def apply_template(self,template):
        cfg=self.cfg.copy()
        # Older templates captured all settings, including implicit defaults.
        keys=template.get('_keys',list(TEMPLATE_KEYS))
        if not isinstance(keys,list) or not keys or any(k not in TEMPLATE_KEYS for k in keys):
            return self.warn(ui_text('绘图设置模板格式无效'))
        for k in keys:
            if k in template: cfg[k]=template[k]
            elif k in pl.defaults: cfg[k]=pl.defaults[k]
            else: cfg.pop(k,None)
        try:
            for axis in ('x','y','y2'): pl.limits(cfg,axis)
            if (any(not isinstance(cfg[k],str) for k in TEMPLATE_KEYS if k in pl.defaults)
                    or cfg['mode'] not in ('叠加','上下并排','左右并排')
                    or any(type(cfg[k]) is not bool for k in ('legend_show','legend_prefix','split_residuals') if k in cfg)
                    or any(not isinstance(cfg[k],str) for k in ('legend_position','legend_separator') if k in cfg)
                    or not isinstance(cfg.get('legend_header',''),str)
                    or not isinstance(cfg.get('legend_fields',[]),list)
                    or not all(isinstance(f,str) for f in cfg.get('legend_fields',[]))
                    or cfg.get('spacing',{})!=pl.spacing(cfg)
                    or not isinstance(cfg.get('fonts',{}),dict)
                    or any(type(v) not in (int,float) or not 1<=v<=200 for v in cfg.get('fonts',{}).values())):
                raise ValueError
        except (ValueError,TypeError,AttributeError):
            return self.warn(ui_text('绘图设置模板格式无效'))
        self.cfg=cfg
        self.sync()
        self.sync_ranges()
        for k,b in self.axes.items(): b.setText(cfg[k])
        self.render_layers()

    def recipe_folders(self):
        return [p for p in self.cat.dirs if p.is_relative_to(self.cat.recipes)]

    def show_recipes(self,reveal=False):
        paths=[]
        for folder in self.recipe_folders():
            if folder not in self.nodes or folder.resolve()!=folder: continue
            paths.extend(sorted((p for p in folder.glob('*.json') if p.is_file() and not p.is_symlink()),
                                key=lambda p:p.name.casefold()))
        for path in self.recipe_items.keys()-set(paths):
            node=self.recipe_items.pop(path)
            parent=node.parent()
            if parent: parent.removeChild(node)
        for path in paths:
            if path not in self.recipe_items:
                node=QTreeWidgetItem(self.nodes[path.parent],[path.stem])
                node.setToolTip(0,str(path))
                node.setData(0,Qt.UserRole+1,str(path))
                node.setFlags((node.flags() | Qt.ItemIsDragEnabled) & ~Qt.ItemIsDropEnabled)
                node.setIcon(0,ui_icon('recipe', 16))
                self.recipe_items[path]=node
            node=self.recipe_items[path]
            font=node.font(0)
            font.setBold(path==self.current_recipe)
            node.setFont(0,font)
        if reveal and self.cat.recipes in self.nodes:
            self.nodes[self.cat.recipes].setExpanded(True)
            if self.current_recipe in self.recipe_items:
                node=self.recipe_items[self.current_recipe].parent()
                while node:
                    node.setExpanded(True)
                    node=node.parent()

    def recipe_destination(self,path):
        folders=self.recipe_folders()
        selected=self.folder_for(self.tree.currentItem())
        default=selected if selected in folders else path.parent if path and path.parent in folders else self.cat.recipes
        dialog=QDialog(self)
        dialog.setWindowTitle(ui_message('绘图方案另存为' if path else '保存绘图方案'))
        dialog.setMinimumWidth(420)
        form=QFormLayout(dialog)
        name=QLineEdit(path.stem+' 副本' if path else '')
        name.selectAll()
        form.addRow(ui_text('方案名称'),name)
        combo=QComboBox()
        for folder in folders:
            combo.addItem(folder.relative_to(self.cat.root).as_posix(),folder)
        combo.setCurrentIndex(folders.index(default))
        form.addRow(ui_text('保存位置'),combo)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        try:
            if dialog.exec(): return name.text(),combo.currentData()
        finally:
            dialog.deleteLater()

    def activate_node(self,item,column=0):
        from .assets import ASSET
        if item.data(0,ASSET):
            return self.board.open_asset(item.data(0,ASSET))
        path=item.data(0,Qt.UserRole+1)
        if path: self.load(path=path)
        elif self.mode.value() and item.data(0,Qt.UserRole): self.add_layers([item.data(0,Qt.UserRole)])

    def set_recipe(self,path):
        self.current_recipe=path
        self.recipe_stamp=path.stat().st_mtime_ns if path else None
        self.recipe_bytes=path.read_bytes() if path else None
        self.title()
        self.show_recipes(True)
        if self.search.text(): self.filter_tree()

    @editing('新建绘图')
    def blank_plot(self):
        if not self.cat: return
        if not self.board.flush(): return
        if (self.layers or self.board.extended or self.plot_changed()) and QMessageBox.question(
                self,ui_text('新建绘图方案'),ui_text('清空当前画布？未保存的修改将丢失。'),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
        self.tree.setCurrentItem(self.nodes[self.cat.root])
        self.mode.setValue(1)
        self.set_recipe(None)
        if self.board.extended: self.board.restore_state()
        self.board.saved=None
        self.cfg=pl.defaults.copy()
        self.guides.reload()
        self.sync()
        for k,b in self.axes.items(): b.setText(self.cfg[k])
        self.clear_layers()
        self.fit()

    def recipe_content(self,recipe):
        if not isinstance(recipe,dict) or not isinstance(recipe.get('cfg'),dict):
            raise ValueError('绘图方案格式无效')
        layers=recipe.get('layers',[])
        if not isinstance(layers,list) or any(not isinstance(layer,dict) or 'id' not in layer for layer in layers):
            raise ValueError('绘图方案图层格式无效')
        mapping=self.cat.recipe_paths(recipe.get('links'))
        cfg={**pl.defaults,**recipe['cfg']}
        cfg.pop('norm',None)
        cfg.pop('step',None)
        cfg['mode']={'堆叠':'叠加','并排':'左右并排'}.get(cfg['mode'],cfg['mode'])
        cfg.setdefault('guides',[])
        for layer in layers:
            if (not isinstance(layer.get('layer_folder',''),str)
                    or type(layer.get('folder_hidden',False)) is not bool):
                raise ValueError('图层文件夹无效')
        layers=[layer.copy() for layer in layers]
        if 'layers' not in recipe:
            for i,key in enumerate(recipe['ids']):
                layer=self.new_layer(key,i)
                layer.update(x=recipe.get('x',0),y=recipe.get('y',1))
                layers.append(layer)
        for layer in layers:
            if layer.get('source')=='parameters': continue
            layer['id']=mapping.get(layer['id'],'Missing Dataset/unresolved/'+Path(layer['id']).name)
        return cfg,layers

    def plot_changed(self):
        if self.board.extended:
            return not self.current_recipe or wr.comparable(self.board.state())!=self.board.saved
        if not self.current_recipe:
            return bool(self.layers or {**self.cfg,'guides':self.cfg.get('guides',[])}!={**pl.defaults,'guides':[]})
        try:
            recipe=json.loads(self.current_recipe.read_text(encoding='utf8'))
            if recipe.get('project')!=self.cat.uid: return True
            saved=self.recipe_content(recipe)
            return json.dumps(saved,sort_keys=True)!=json.dumps((self.cfg,self.layers),sort_keys=True)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            return True

    def confirm_workspace_change(self):
        if not self.board.extended or not self.plot_changed(): return True
        choice=QMessageBox.question(self,ui_text('切换工作区'),ui_text('保存当前工作区的修改？'),
            QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
        return choice==QMessageBox.Discard or (choice==QMessageBox.Save and bool(self.save()))

    def confirm_plot_exit(self):
        if not self.cat or not self.plot_changed():
            box=QMessageBox(QMessageBox.Question,ui_message('确认退出'),ui_message('确定退出 Labcraft Studio 吗？'),
                            QMessageBox.Yes|QMessageBox.Cancel,self)
            box.button(QMessageBox.Yes).setText(ui_text('退出'))
            box.button(QMessageBox.Cancel).setText(ui_text('取消'))
            box.setDefaultButton(QMessageBox.Cancel)
            box.setEscapeButton(QMessageBox.Cancel)
            return box.exec()==QMessageBox.Yes
        name=self.current_recipe.stem if self.current_recipe else '未命名绘图'
        box=QMessageBox(QMessageBox.Question,ui_message('保存绘图'),ui_message(f'退出前要保存「{name}」的更改吗？'),
                        QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,self)
        box.setTextFormat(Qt.PlainText)
        box.setInformativeText(ui_text('不保存将丢失本次绘图修改。'))
        for role,label in ((QMessageBox.Save,'保存并退出'),(QMessageBox.Discard,'不保存并退出'),(QMessageBox.Cancel,'取消')):
            box.button(role).setText(ui_text(label))
        box.setDefaultButton(QMessageBox.Save)
        box.setEscapeButton(QMessageBox.Cancel)
        choice=box.exec()
        if choice==QMessageBox.Discard: return True
        if choice!=QMessageBox.Save: return False
        try:
            return bool(self.save())
        except OSError as exc:
            self.warn(exc)
            return False

    def save(self,checked=False,*,named=False):
        if not self.cat: return
        from .markdown_panel import MarkdownPanel
        frame=self.board.frames[self.board.active]
        if (not named and self.mode.value() and isinstance(frame.content,MarkdownPanel)
                and frame.content.editor.hasFocus() and self.sender() is getattr(self,'save_action',None)):
            frame.content.session.resolve_conflict()
            return
        rows=self.layers
        if not rows and not self.current_recipe and not self.plot_changed():
            self.statusBar().showMessage(ui_text('请先选择要保存的光谱'),4000)
            return
        path=self.current_recipe
        if (path and self.board.extended and self.board.saved and
                self.board.state()['extra'].get('parameter_sets') and
                not self.board.saved.get('extra',{}).get('parameter_sets')):
            named=True
        if path and self.board.extended and not self.board.saved:
            named=True
        if path:
            try:
                if (not path.is_file() or path.stat().st_mtime_ns!=self.recipe_stamp or
                        path.read_bytes()!=self.recipe_bytes):
                    named=True
            except OSError: named=True
        if named or not path:
            if not self.recipe_folders(): return self.warn('绘图方案目录不可用，请刷新项目')
            result=self.recipe_destination(path)
            if not result: return
            stem,folder=result
            stem=recipe_stem(stem)
            if not stem: return self.warn('请输入方案名称')
            path=None
        try:
            if self.board.extended:
                recipe=wr.encode(self)
            else:
                keys=[r['id'] for r in rows]
                recipe=dict(cfg=self.cfg,layers=self.layers,ids=keys,
                            links=self.cat.identities(keys),project=self.cat.uid)
            state=self.snapshot()
            if path and path.read_bytes()!=self.recipe_bytes:
                raise ValueError('方案发生外部变化，请另存为')
            previous=json.loads(self.recipe_bytes) if path else None
            if path:
                merged={**previous,**recipe}
                if 'parameter_sets' not in recipe:
                    merged.pop('parameter_sets',None)
                recipe=merged
                self.cat.replace_recipe(path,recipe,self.recipe_stamp)
            else:
                path=self.cat.write_recipe(stem,recipe,folder)
            self.set_recipe(path)
            self.board.saved=wr.comparable(self.board.state()) if self.board.extended else None
            self.record_output(path,previous,state)
            self.statusBar().showMessage(ui_message(f'已保存至 {path}'),6000)
            return path
        except Exception as exc: self.warn(exc)

    @editing('打开方案')
    def load(self,checked=False,*,path=None):
        if not self.cat: return
        path=path or QFileDialog.getOpenFileName(self,ui_text('加载方案'),str(self.cat.recipes),'JSON (*.json)')[0]
        if path:
            try:
                from .storage import decode
                recipe=decode(Path(path).read_bytes())
                if not isinstance(recipe,dict): raise ValueError('绘图方案格式无效')
                if recipe.get('project')!=self.cat.uid: return self.warn('请先打开对应项目')
                if not self.board.flush() or not self.confirm_workspace_change(): return
                if 'workspace_version' in recipe:
                    state=wr.decode(self,recipe)
                    self.board.restore_state(state)
                    self.mode.setValue(1)
                    path=Path(path).resolve()
                    self.set_recipe(path if path.parent in self.recipe_folders() and path.suffix.lower()=='.json' else None)
                    self.board.saved=wr.comparable(self.board.state())
                    return
                layers=recipe.get('layers',recipe.get('ids',[]))
                if isinstance(layers,list) and len(layers)>self.max_layers:
                    return self.warn(f'方案超过 {self.max_layers} 层，请先在“编辑 → 首选项”调高上限。')
                cfg,rows=self.recipe_content(recipe)
                if self.board.extended: self.board.restore_state()
                self.board.saved=None
                self.cfg,self.layers=cfg,rows
                self.guides.reload()
                self.sync()
                for k,b in self.axes.items(): b.setText(self.cfg[k])
                self.sync_ranges()
                if self.tree.currentItem() and self.tree.currentItem().data(0,BIN):
                    self.tree.setCurrentItem(self.nodes[self.cat.root])
                self.mode.setValue(1)
                self.render_layers(0)
                path=Path(path).resolve()
                self.set_recipe(path if path.parent in self.recipe_folders() and path.suffix.lower()==".json" else None)
            except Exception as exc: self.warn(exc)

    def rename_scheme(self,item):
        if not self.finish_meta(): return
        old=Path(item.data(0,Qt.UserRole+1))
        name,ok=QInputDialog.getText(self,ui_text('重命名绘图方案'),ui_text('方案名称'),text=old.stem)
        if not ok: return
        try:
            new=self.cat.rename_recipe(old,name)
            if new.name==old.name: return
            saved=new.read_bytes()
            def reverse():
                if not new.is_file() or new.read_bytes()!=saved:
                    raise ValueError('方案已被修改或移动，不能撤回重命名')
                self.cat.rename_recipe(new,old.name)
                self.recipe_renamed(new,old)
            self.remember('重命名绘图方案',inverse=reverse)
            self.recipe_renamed(old,new)
        except Exception as exc: self.warn(exc)

    def recipe_renamed(self,old,new):
        if self.current_recipe==old:
            self.current_recipe=new
            self.title()
        node=self.recipe_items.pop(old,None)
        if node and node.parent(): node.parent().removeChild(node)
        self.show_recipes(True)
        if self.search.text(): self.search.clear()
        if new not in self.recipe_items: return
        self.tree.setCurrentItem(self.recipe_items[new])
        self.tree.scrollToItem(self.recipe_items[new])
