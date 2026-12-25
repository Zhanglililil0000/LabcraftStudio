"""Panel chrome, splitter interaction and workspace operations."""
import logging
from .ui_language import ui_message, ui_text
from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import Qt, QEvent, QMimeData, QPoint, QSize, QTimer
from PySide6.QtGui import QDrag, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication,QDialog,QDialogButtonBox,QFormLayout,
    QFrame,QHBoxLayout,QLabel,QMenu,QMessageBox,QPushButton,QScrollArea,QSpinBox,
    QSplitter,QSplitterHandle,QToolButton,QVBoxLayout,QWidget)
from . import workspace as ws
from .theme import ui_icon
from .assets import FORMATS,kind,resolve
from .markdown_panel import MarkdownPanel

PANEL_MIME='application/x-labcraft-panel'


class Handle(QSplitterHandle):
    def mouseDoubleClickEvent(self,event):
        self.splitter().equalize()
        event.accept()

    def mousePressEvent(self,event):
        self.splitter().begin()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        self.splitter().end()


class Splitter(QSplitter):
    def createHandle(self):
        return Handle(self.orientation(),self)


class Title(QLabel):
    def mouseDoubleClickEvent(self,event):
        self.parent().board.maximize(self.parent().key)

    def mousePressEvent(self,event):
        self.start=event.position()

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton and hasattr(self,'start') and (
                event.position()-self.start).manhattanLength()>=QApplication.startDragDistance():
            mime=QMimeData()
            mime.setData(PANEL_MIME,self.parent().key.encode())
            drag=QDrag(self)
            drag.setMimeData(mime)
            drag.exec(Qt.MoveAction)


class Frame(QFrame):
    def __init__(self,board,key):
        super().__init__()
        self.board,self.key=board,key
        self.setObjectName('workspacePanel')
        self.setMinimumSize(140,115)
        self.setAcceptDrops(True)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,2)
        layout.setSpacing(2)
        header=QFrame(self)
        header.setObjectName('panelHeader')
        row=QHBoxLayout(header)
        row.setContentsMargins(10,5,6,5)
        row.setSpacing(2)
        self.title=Title()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setMinimumWidth(28)
        self.title.setStyleSheet('font-weight:600;')
        self.title.setToolTip(ui_text('拖动交换位置 · 双击最大化 · 右键管理布局'))
        row.addWidget(self.title,1)
        self._tool_buttons=[]
        for icon_name,tip,fn in [('split_h','向右拆分',lambda:board.divide('horizontal')),
                                 ('split_v','向下拆分',lambda:board.divide('vertical')),
                                 ('more','面板操作',self.menu)]:
            b=QToolButton()
            if icon_name=='more': self.more_button=b
            b.setIcon(ui_icon(icon_name, 14))
            b.setIconSize(QSize(14,14))
            b.setAccessibleName(tip)
            b.setProperty('role', 'panelTool')
            b.setToolTip(ui_text(tip))
            b.clicked.connect(fn)
            row.addWidget(b)
            self._tool_buttons.append((b, icon_name))
        layout.addWidget(header)
        self.content=None

    def menu(self):
        if not self.board.activate(self.key): return
        button=self.more_button
        self.board.menu(button.mapToGlobal(QPoint(0,button.height())))

    def contextMenuEvent(self,event):
        self.board.activate(self.key)
        self.board.menu(event.globalPos())

    def dragEnterEvent(self,e):
        mime=e.mimeData()
        if (mime.hasFormat(PANEL_MIME) and isinstance(e.source(),Title)
                and e.source().parent().board is self.board) or (mime.hasUrls() and e.source() is self.board.host.tree):
            e.acceptProposedAction()

    def dropEvent(self,e):
        if e.mimeData().hasFormat(PANEL_MIME):
            try: source=bytes(e.mimeData().data(PANEL_MIME)).decode()
            except UnicodeDecodeError: return e.ignore()
            if source not in self.board.frames: return e.ignore()
            self.board.exchange(source,self.key)
        else:
            self.board.drop(self.key,[Path(u.toLocalFile()) for u in e.mimeData().urls()])
        e.acceptProposedAction()

    def detach(self):
        if isinstance(self.content,MarkdownPanel): self.content.detach()


class Board(QScrollArea):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.root=ws.leaf()
        self.active=self.root['panel']
        self.frames={}
        self.documents={}
        self.large=None
        self.saved=None
        self.extra={}
        from .parameter_actions import ParameterActions
        self.parameters=ParameterActions(self)
        self.splitters=[]
        self.before=None
        self.unlinked=set()
        self.syncing=False
        self.extended=False
        self.setFocusPolicy(Qt.NoFocus)
        QApplication.instance().installEventFilter(self)
        self.escape=QShortcut(QKeySequence('Esc'),self)
        self.escape.activated.connect(lambda:self.maximize(None))

    def eventFilter(self,obj,event):
        if event.type() in (QEvent.MouseButtonPress,QEvent.FocusIn) and isinstance(obj,QWidget):
            node=obj
            while node and node is not self:
                if isinstance(node,Frame) and node.board is self:
                    if node.key in self.frames and node.key!=self.active:
                        return not self.activate(node.key)
                    break
                node=node.parentWidget()
        return False

    def install(self,key,spec):
        frame=self.frames[key]
        if frame.content:
            frame.detach()
            frame.content.hide()
            frame.content.setParent(None)
            frame.content.deleteLater()
        frame.spec=deepcopy(spec)
        category=spec['type']
        if category=='plot':
            from .plot_panel import PlotPanel
            widget=PlotPanel(self,key,spec.get('plot',{}))
        elif category=='parameter_table':
            from .parameter_table import ParameterTable
            widget=ParameterTable(self,key,spec)
        elif category=='empty':
            widget=QWidget()
            box=QVBoxLayout(widget)
            box.addStretch()
            for label,fn in [('＋ 绘图',lambda:self.replace(key,{'type':'plot'})),
                             ('参数表格',lambda:self.parameters.start(target=key)),
                             ('绘制参数…',lambda:self.parameters.start(plot=True,target=key)),
                             ('图片 / Markdown',lambda:self.pick(key))]:
                b=QPushButton(ui_text(label))
                b.clicked.connect(fn)
                box.addWidget(b,0,Qt.AlignCenter)
            box.addStretch()
        else:
            widget=self.asset_widget(frame)
        frame.content=widget
        frame.layout().addWidget(widget,1)
        if category=='plot' and self.host.cat: widget.draw()

    def add(self,key,spec):
        self.frames[key]=Frame(self,key)
        self.install(key,spec)

    def rebuild(self,discard=False):
        self.large=None
        old=self.takeWidget()
        if not discard:
            for f in self.frames.values():
                f.hide()
                f.setParent(None)
        if old and old not in self.frames.values(): old.deleteLater()
        self.splitters=[]
        def build(node):
            if 'panel' in node:
                frame=self.frames[node['panel']]
                return frame
            s=Splitter(Qt.Horizontal if node['axis']=='horizontal' else Qt.Vertical)
            self.splitters.append((s,node))
            s.setChildrenCollapsible(False)
            s.setHandleWidth(10)
            for child in node['children']:
                widget=build(child)
                s.addWidget(widget)
                widget.show()
            s.begin=self.begin_resize
            s.end=self.end_resize
            s.equalize=lambda:self.equalize(node)
            s.splitterMoved.connect(lambda *_:self.resize_group(node,s.sizes()))
            return s
        self.setWidget(build(self.root))
        self.widget().show()
        self.apply_sizes()
        QTimer.singleShot(0,self,self.apply_sizes)
        self.activate(self.active,force=True)
        self.prune_documents()

    def prune_documents(self):
        retained={f.content.session for f in self.frames.values() if hasattr(f.content,'session')}
        preview=self.host.center.widget(2)
        if hasattr(preview,'session'): retained.add(preview.session)
        for path,doc in list(self.documents.items()):
            if doc not in retained and not doc.dirty:
                self.documents.pop(path)
                doc.deleteLater()

    def apply_sizes(self):
        if self.large: return
        self.syncing=True
        try:
            for s,node in self.splitters:
                s.setSizes([max(1,round(w*10000/sum(node['weights']))) for w in node['weights']])
        finally:
            self.syncing=False

    def begin_resize(self):
        self.before=self.host.snapshot()

    def end_resize(self):
        if self.before and self.before!=self.host.snapshot():
            self.host.remember('调整面板比例',self.before)
        self.before=None

    def resize_group(self,node,sizes):
        if self.syncing or self.large or not sizes or min(sizes)<=0: return
        self.syncing=True
        try:
            for s,n in self.splitters:
                if n is node or (n.get('sync_group') and n['sync_group']==node.get('sync_group')
                                 and n['axis']==node['axis'] and len(n['weights'])==len(sizes)):
                    n['weights']=list(sizes)
                    if n is not node: s.setSizes(sizes)
        finally:
            self.syncing=False

    def equalize(self,node=None):
        self.begin_resize()
        for s,n in self.splitters:
            if node is None or node is n:
                self.resize_group(n,[1]*s.count())
        self.apply_sizes()
        self.end_resize()

    def maximize(self,key):
        self.large=key if key!=self.large else None
        for k,f in self.frames.items(): f.setVisible(not self.large or k==self.large)
        for s,n in self.splitters:
            s.setVisible(not self.large or self.large in ws.keys(n))
        if not self.large: self.apply_sizes()

    def activate(self,key,force=False):
        if key not in self.frames: return False
        if not force and self.active==key: return True
        if not force and not self.host.finish_meta(): return False
        if not force and self.host.focusWidget() in (*self.host.axes.values(),self.host.legend_panel.header,
                                                    *self.host.transform.values()):
            self.host.focusWidget().clearFocus()
        self.active=key
        for i,k in enumerate(ws.keys(self.root),1):
            frame=self.frames[k]
            category=frame.spec['type']
            title={'plot':ui_text('绘图'),'empty':ui_text('空白'),'parameter_table':ui_text('参数表格')}.get(category,Path(frame.spec.get('path','')).name)
            frame.title.setProperty('userText',category not in ('plot','empty'))
            frame.title.setText(f'{i}   {title}')
            self._style_frame(frame, k==key)
        self.host.bind_panel(self.frames[key])
        return True

    def _style_frame(self, frame, active):
        if frame.property('activePanel') != active:
            frame.setProperty('activePanel', active)
            frame.style().unpolish(frame)
            frame.style().polish(frame)
            frame.update()

    def refresh_theme(self):
        # Active borders are now handled by the application stylesheet.
        for frame in self.frames.values():
            for button, icon_name in getattr(frame, '_tool_buttons', ()):
                button.setIcon(ui_icon(icon_name, 14))

    def change(self,root,active,updates=None,*,parameter_sets=None):
        updates=updates or {}
        ids=ws.check(root)
        if not self.flush() or not self.host.finish_meta(): return
        before=self.host.snapshot()
        if parameter_sets is not None: self.extra['parameter_sets']=parameter_sets
        if self.large: self.maximize(None)
        for k in list(self.frames):
            if k not in ids:
                frame=self.frames.pop(k)
                frame.detach()
                frame.deleteLater()
        self.root=root
        for k in ws.keys(root):
            if k not in self.frames: self.add(k,updates.get(k,{'type':'empty'}))
            elif k in updates: self.install(k,updates[k])
        self.active=active
        self.extended=True
        self.rebuild()
        if not self.host.recording_blocked: self.host.remember('调整工作区',before)
        return True

    def divide(self,axis,spec=None):
        root=deepcopy(self.root)
        try: key=ws.divide(root,self.active,axis)
        except ValueError as exc: return self.host.warn(exc)
        return self.change(root,key,{key:spec} if spec else {})

    def exchange(self,a,b):
        if a==b: return
        root=deepcopy(self.root)
        ws.swap(root,a,b)
        self.change(root,a)

    def regrid(self,rows,cols):
        ids=ws.keys(self.root)
        used=[k for k in ids if self.frames[k].spec['type']!='empty']
        if rows*cols<len(used):
            return self.host.warn('空间不足，请先清空不需要的面板或增加行列数。')
        keep=ids if rows*cols>=len(ids) else used
        try: root=ws.grid(rows,cols,keep)
        except ValueError as exc: return self.host.warn(exc)
        self.change(root,self.active if self.active in keep else ws.keys(root)[0])

    def layout_dialog(self):
        if not self.host.cat: return self.host.warn('请先打开项目')
        self.host.mode.setValue(1)
        dlg=QDialog(self)
        dlg.setWindowTitle(ui_text('工作区布局'))
        form=QFormLayout(dlg)
        rows,cols=QSpinBox(),QSpinBox()
        preview=QLabel()
        preview.setWordWrap(True)
        def update():
            order=[str(i) for i,k in enumerate(ws.keys(self.root),1) if self.frames[k].spec['type']!='empty']
            preview.setText(ui_message(f'共 {rows.value()*cols.value()} 格，最多 36 格。保留面板 '+ '、'.join(order)))
        for name,field in [('行数',rows),('列数',cols)]:
            field.setRange(1,36)
            field.setValue(2)
            field.valueChanged.connect(update)
            form.addRow(name,field)
        presets=QHBoxLayout()
        for r,c in [(1,1),(1,2),(2,1),(2,2),(2,3),(3,3)]:
            b=QToolButton()
            b.setText(f'{r}×{c}')
            b.clicked.connect(lambda _,r=r,c=c:(rows.setValue(r),cols.setValue(c)))
            presets.addWidget(b)
        form.addRow(presets)
        form.addRow(preview)
        update()
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec(): self.regrid(rows.value(),cols.value())
        dlg.deleteLater()

    def replace(self,key,spec):
        return self.change(self.root,key,{key:spec})

    def close_panel(self,key,keep=None,clear=False):
        if self.frames[key].spec['type']!='empty' and QMessageBox.question(
                self,ui_text('移除面板'),ui_text('移除这格内容？保留原文件。'),QMessageBox.Yes|QMessageBox.Cancel,
                QMessageBox.Cancel)!=QMessageBox.Yes: return
        if clear or len(self.frames)==1: return self.replace(key,{'type':'empty'})
        root=deepcopy(self.root)
        ws.remove(root,key,keep)
        self.change(root,keep or ws.keys(root)[0])

    def menu(self,pos):
        key=self.active
        menu=QMenu(self)
        menu.addAction(ui_text('对比拟合参数…'),lambda:self.parameters.start())
        menu.addAction(ui_text('绘制参数…'),lambda:self.parameters.start(plot=True))
        menu.addAction(ui_text('工作区布局…'),self.layout_dialog)
        menu.addAction(ui_text('向右拆分'),lambda:self.divide('horizontal'))
        menu.addAction(ui_text('向下拆分'),lambda:self.divide('vertical'))
        menu.addAction(ui_text('均分尺寸'),lambda:self.equalize())
        menu.addAction('恢复布局' if self.large else '最大化',lambda:self.maximize(key))
        node,index=ws.parent(self.root,key)
        if node:
            for j,c in enumerate(node['children']):
                if abs(j-index)==1 and 'panel' in c:
                    other=c['panel']
                    number=ws.keys(self.root).index(other)+1
                    menu.addAction(ui_message(f'合并面板 {number}，保留当前'),lambda _,k=other:self.close_panel(k,key))
                    menu.addAction(ui_message(f'合并面板 {number}，保留对方'),lambda _,k=other:self.close_panel(key,k))
        if self.frames[key].spec['type'] in ('image','markdown'):
            menu.addAction(ui_text('重新定位或替换素材…'),lambda:self.pick(key))
        menu.addAction(ui_text('清空面板'),lambda:self.close_panel(key,clear=True))
        menu.addAction(ui_text('关闭面板'),lambda:self.close_panel(key))
        menu.exec(pos)
        menu.deleteLater()

    def state(self):
        panels={}
        for k,f in self.frames.items():
            spec=deepcopy(f.spec)
            if spec['type']=='plot':
                p=f.content
                index=self.host.stack.currentRow() if p is self.host.active_plot else p.index
                spec['plot']={**spec.get('plot',{}),'cfg':p.cfg,'layers':p.layers,'index':index}
            elif hasattr(f.content,'view_state'):
                spec['view']=f.content.view_state()
            panels[k]=spec
        from .parameter_data import referenced
        extra=self.extra.copy()
        used=referenced(panels)
        if used: extra['parameter_sets']={k:self.extra['parameter_sets'][k] for k in used}
        else: extra.pop('parameter_sets',None)
        return deepcopy(dict(layout=self.root,panels=panels,active_panel=self.active,
                             extended=self.extended,extra=extra))

    def restore_state(self,state=None):
        if state is None:
            root=ws.leaf()
            key=root['panel']
            state=dict(layout=root,panels={key:{'type':'plot'}},active_panel=key)
        old=self.frames
        old_extra=self.extra
        self.extra=deepcopy(state.get('extra',{}))
        self.frames={}
        try:
            for key,spec in state['panels'].items(): self.add(key,spec)
        except Exception:
            for f in self.frames.values():
                f.detach()
                f.deleteLater()
            self.frames=old
            self.extra=old_extra
            self.prune_documents()
            raise
        for f in old.values(): f.detach()
        self.root=deepcopy(state['layout'])
        self.active=state['active_panel']
        self.extended=state.get('extended',False)
        self.rebuild(discard=True)

    def pick(self,key):
        from PySide6.QtWidgets import QFileDialog
        from .assets import FILTER
        path=QFileDialog.getOpenFileName(self,ui_text('选择项目素材'),str(self.host.cat.root),ui_message(FILTER))[0]
        if not path: return
        try:
            rel=Path(path).resolve().relative_to(self.host.cat.root).as_posix()
            resolve(self.host.cat.root,rel)
            category=kind(rel)
            if category==self.frames[key].spec['type']:
                view=self.state()['panels'][key].get('view',{})
            else:
                view={}
            self.unlinked.discard(rel)
            self.replace(key,dict(type=category,path=rel,view=view))
        except (ValueError,OSError,RuntimeError) as exc: self.host.warn(exc)

    def open_asset(self,path):
        self.host.mode.setValue(1)
        self.unlinked.discard(path)
        spec=dict(type=kind(path),path=path)
        frame=self.frames[self.active]
        if frame.spec['type']=='empty' or (frame.spec['type']=='plot' and not frame.content.layers
                                            and not frame.content.cfg.get('guides') and not frame.content.cfg.get('title')):
            return self.replace(self.active,spec)
        empty=next((k for k in ws.keys(self.root) if self.frames[k].spec['type']=='empty'),None)
        dlg=QMessageBox(self)
        try:
            dlg.setWindowTitle(ui_text('打开素材'))
            dlg.setText(Path(path).name)
            new=dlg.addButton(ui_text('使用空位' if empty else '向右拆分'),QMessageBox.AcceptRole)
            replace=dlg.addButton(ui_text('替换当前'),QMessageBox.DestructiveRole)
            dlg.addButton(QMessageBox.Cancel)
            dlg.setDefaultButton(new)
            dlg.exec()
            if dlg.clickedButton()==new:
                return self.replace(empty,spec) if empty else self.divide('horizontal',spec)
            if dlg.clickedButton()==replace: return self.replace(self.active,spec)
        finally:
            dlg.deleteLater()

    def asset_widget(self,frame,preview=False):
        from .image_panel import ImagePanel
        spec=frame.spec
        try:
            path=resolve(self.host.cat.root,spec['path'])
            if not path.is_file():
                if not preview: self.unlinked.add(spec['path'])
                raise FileNotFoundError('素材缺失')
            if not preview and spec['path'] in self.unlinked:
                raise ValueError('同名文件重新出现，请重新定位确认')
            view=spec.get('view',{})
            if spec['type']=='image':
                image=ImagePanel(path,view)
                self.host.magnifier.watch(image)
                return image
            return MarkdownPanel(self,path,view,preview)
        except UnicodeDecodeError:
            text=QLabel(ui_text('原文不是 UTF-8，以下为只读预览。请在外部确认编码。'))
            text.setTextFormat(Qt.PlainText)
            text.setWordWrap(True)
            text.setText(text.text()+'\n'+path.read_bytes()[:4096].decode('gb18030','replace'))
            return text
        except Exception as exc:
            error=QLabel()
            error.setTextFormat(Qt.PlainText)
            error.setText(str(exc)+'\n'+spec['path']+ui_text('\n可在面板菜单重新定位'))
            error.setWordWrap(True)
            error.setAlignment(Qt.AlignCenter)
            return error

    def clear_preview(self):
        center=self.host.center
        previous=center.widget(2)
        if previous:
            if isinstance(previous,MarkdownPanel): previous.detach()
            center.removeWidget(previous)
            previous.deleteLater()

    def preview(self,key):
        from types import SimpleNamespace
        center=self.host.center
        self.clear_preview()
        widget=self.asset_widget(SimpleNamespace(spec=dict(type=kind(key),path=key)),True)
        center.addWidget(widget)
        center.setCurrentWidget(widget)
        self.prune_documents()

    def target_plot(self):
        if self.frames[self.active].spec['type']=='empty':
            return self.replace(self.active,{'type':'plot'})
        return self.divide('horizontal',{'type':'plot'})

    def drop(self,key,paths):
        if not self.activate(key) or not paths: return
        assets=[p for p in paths if p.suffix.lower() in FORMATS]
        for path in assets:
            try:
                rel=path.resolve().relative_to(self.host.cat.root).as_posix()
                self.open_asset(rel)
            except (ValueError,OSError,RuntimeError) as exc:
                self.host.warn(exc)
        rest=[p for p in paths if p not in assets]
        if rest: self.host.drop_layers(rest)

    def plots(self):
        return [f.content for f in self.frames.values() if f.spec['type']=='plot']

    def files_moved(self,paths,trash):
        from .asset_moves import mapped,rewrite
        root=self.host.cat.root
        if trash: return
        for a,b in paths.items():
            if a.startswith('.trash/'):
                self.unlinked={k for k in self.unlinked if not Path(k).is_relative_to(b)}
        for path,doc in list(self.documents.items()):
            new=root/mapped(path.relative_to(root),paths)
            if new!=path:
                del self.documents[path]
                doc.path=new
                self.documents[new]=doc
        for f in self.frames.values():
            if rewrite({f.key:f.spec},paths):
                f.relocated=True
        if self.saved: rewrite(self.saved['panels'],paths)
        current=self.host.current_recipe
        if current and current.exists() and self.extended:
            import json
            try:
                if any(mapped(k,paths)!=k for k in self.host.cat.assets):
                    from .workspace_recipe import decode,comparable
                    disk=decode(self.host,json.loads(current.read_bytes()))
                    if comparable(disk)==self.saved:
                        self.host.recipe_stamp=current.stat().st_mtime_ns
                        self.host.recipe_bytes=current.read_bytes()
            except (OSError,ValueError,KeyError,TypeError,AttributeError):
                logging.getLogger(__name__).warning('刷新当前工作区方案戳记失败',exc_info=True)

    def refresh_assets(self,old):
        host=self.host
        cat=host.cat
        for path,doc in list(self.documents.items()):
            key=path.relative_to(cat.root).as_posix()
            if doc.dirty: continue
            if key not in cat.assets:
                self.documents.pop(path)
                doc.deleteLater()
            elif old.get(key)!=cat.stamps.get(key):
                try: doc.load()
                except (OSError,ValueError):
                    self.documents.pop(path)
                    doc.deleteLater()
        for k,f in self.frames.items():
            if f.spec['type'] not in ('markdown','image'): continue
            key=f.spec['path']
            relocated=getattr(f,'relocated',False)
            if not relocated and key in cat.assets and old.get(key)==cat.stamps.get(key): continue
            if key in cat.assets and key in self.unlinked and not relocated:
                continue
            if hasattr(f.content,'session') and f.content.session.dirty: continue
            if hasattr(f.content,'view_state'): f.spec['view']=f.content.view_state()
            self.install(k,f.spec)
            f.relocated=False
        self.activate(self.active,force=True)

    def flush(self):
        return all(d.flush() for d in list(self.documents.values()))
