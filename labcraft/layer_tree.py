"""Layer folders are local to one plot. Leaves retain their flat plot indices."""
from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtGui import QBrush, QColor, QDrag
from PySide6.QtWidgets import (QTreeWidget, QTreeWidgetItem, QAbstractItemView,
                               QMenu, QInputDialog)
from .history import editing
from .theme import ui_icon, theme_tokens
from .ui_language import ui_text


class LayerTree(QTreeWidget):
    removeRequested=Signal()

    def __init__(self,host):
        super().__init__()
        self.host=host
        self.leaves=[]
        self.folders={}
        self.setHeaderHidden(True)
        self.setIndentation(16)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos:self.menu(self.viewport().mapToGlobal(pos)))
        self.itemCollapsed.connect(lambda item:self.remember_fold(item,True))
        self.itemExpanded.connect(lambda item:self.remember_fold(item,False))

    def remember_fold(self,item,closed):
        name=item.data(0,Qt.UserRole+1)
        if name:
            folded=self.host.active_plot.folded
            if closed: folded.add(name)
            else: folded.discard(name)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_F2:
            rows=self.selected_rows()
            if len(rows)==1: self.rename_layer(rows[0])
            return
        if event.key()==Qt.Key_Delete:
            self.removeRequested.emit()
            return
        super().keyPressEvent(event)

    def row(self,item):
        index=item.data(0,Qt.UserRole) if item else None
        return index if index is not None else -1

    def item(self,index):
        return self.leaves[index] if 0<=index<len(self.leaves) else None

    def currentRow(self):
        return self.row(self.currentItem())

    def setCurrentRow(self,index):
        self.setCurrentItem(self.item(index))

    def reset_items(self):
        self.clear()
        self.leaves=[]
        self.folders={}
        self.setRootIsDecorated(any(l.get('layer_folder') for l in self.host.layers))

    def leaf(self,layer,icon,text):
        name=layer.get('layer_folder')
        if name and name not in self.folders:
            folder=QTreeWidgetItem(self,[name])
            folder.setData(0,Qt.UserRole+1,name)
            folder.setIcon(0,ui_icon('folder',16))
            folder.setCheckState(0,Qt.Unchecked if layer.get('folder_hidden') else Qt.Checked)
            folder.setFlags(folder.flags() & ~Qt.ItemIsDragEnabled)
            folder.setExpanded(name not in self.host.active_plot.folded)
            font=folder.font(0)
            font.setBold(True)
            folder.setFont(0,font)
            folder.setToolTip(0,ui_text('勾选显示整组，展开或折叠不影响曲线'))
            self.folders[name]=folder
        item=QTreeWidgetItem(self.folders.get(name,self),[text])
        item.setData(0,Qt.UserRole,len(self.leaves))
        item.setIcon(0,icon)
        self.leaves.append(item)
        return item

    def style_folder(self,folder):
        hidden=folder.checkState(0)==Qt.Unchecked
        brush=QBrush(QColor(theme_tokens()['text_muted'])) if hidden else QBrush()
        with QSignalBlocker(self):
            for i in range(folder.childCount()):
                folder.child(i).setForeground(0,brush)

    def selected_rows(self):
        return sorted(i for item in self.selectedItems() if (i:=self.row(item))>=0)

    def menu(self,pos):
        rows=self.selected_rows()
        current=self.currentItem()
        name=current.data(0,Qt.UserRole+1) if current else None
        menu=QMenu(self)
        if len(rows)==1:
            menu.addAction(ui_text('重命名图层…')+'\tF2',lambda:self.rename_layer(rows[0]))
        if len(rows)==1 and self.host.layers[rows[0]].get('source')=='parameters':
            sid=self.host.layers[rows[0]]['set_id']
            menu.addAction(ui_text('查看参数表'),lambda:self.host.board.parameters.open_table(sid))
            menu.addAction(ui_text('参数映射与点样式…'),lambda:self.host.board.parameters.edit_layer(rows[0]))
            menu.addAction(ui_text('刷新拟合数据'),lambda:self.host.board.parameters.refresh(sid))
            menu.addSeparator()
        if rows:
            menu.addAction(ui_text('新建图层文件夹…'),lambda:self.ask_name(rows))
            if self.folders:
                sub=menu.addMenu(ui_text('移至文件夹'))
                for target in self.folders:
                    sub.addAction(target.replace('&','&&'),lambda checked=False,t=target:self.host.place_layers(rows,t))
            if any(self.host.layers[i].get('layer_folder') for i in rows):
                menu.addAction(ui_text('移出文件夹'),lambda:self.host.place_layers(rows,None))
        if name:
            members=[self.row(current.child(i)) for i in range(current.childCount())]
            menu.addAction(ui_text('重命名文件夹…'),lambda:self.ask_name(members,name))
            menu.addAction(ui_text('解散文件夹并保留图层'),lambda:self.host.place_layers(members,None))
        if menu.isEmpty():
            self.host.statusBar().showMessage(ui_text('请先选中一个或多个图层'),3500)
        else:
            menu.exec(pos)
        menu.deleteLater()

    @editing('重命名图层')
    def rename_layer(self,index):
        from pathlib import Path
        layer=self.host.layers[index]
        old=layer.get('name') or Path(layer['id']).stem
        name,ok=QInputDialog.getText(self,ui_text('重命名图层'),ui_text('图层名称'),text=old)
        name=name.strip()
        if not ok or name==layer.get('name'): return
        if not name: return self.host.warn(ui_text('请输入图层名称'))
        layer['name']=name
        self.host.render_layers(index)

    def ask_name(self,rows,old=''):
        title='重命名文件夹…' if old else '新建图层文件夹…'
        name,ok=QInputDialog.getText(self,ui_text(title),ui_text('文件夹名称'),text=old)
        name=name.strip()
        if not ok or name==old: return
        if not name or name in self.folders:
            return self.host.warn(ui_text('文件夹名称不能为空或重复'))
        self.host.place_layers(rows,name,rename=bool(old))

    def startDrag(self,actions):
        leaves=[self.item(i) for i in self.selected_rows()]
        if not leaves: return
        drag=QDrag(self)
        drag.setMimeData(self.mimeData(leaves))
        drag.exec(Qt.MoveAction)
        drag.deleteLater()

    def dropEvent(self,event):
        if event.source() is not self: return event.ignore()
        target=self.itemAt(event.position().toPoint())
        rows=self.selected_rows()
        if not rows: return event.ignore()
        position=self.dropIndicatorPosition()
        if target is None or position==QAbstractItemView.OnViewport:
            folder,at=None,len(self.leaves)
        elif self.row(target)<0:
            folder,at=target.data(0,Qt.UserRole+1),None
        else:
            if self.row(target) in rows: return event.ignore()
            folder=self.host.layers[self.row(target)].get('layer_folder')
            at=self.row(target)+int(position==QAbstractItemView.BelowItem)
        event.setDropAction(Qt.MoveAction)
        event.accept()
        self.host.place_layers(rows,folder,at)


class LayerFolders:
    @editing('图层文件夹')
    def place_layers(self,rows,name,at=None,*,rename=False):
        # Keep each folder contiguous so tree, curve and legend order agree.
        layers=self.layers
        selected=set(rows)
        moving=[l for i,l in enumerate(layers) if i in selected]
        if not moving: return
        members=[i for i,l in enumerate(layers) if name and l.get('layer_folder')==name]
        hidden=bool(members and layers[members[0]].get('folder_hidden'))
        if rename: hidden=bool(moving[0].get('folder_hidden'))
        if at is None:
            if members:
                at=members[-1]+1
            else:
                first=min(rows)
                source=layers[first].get('layer_folder')
                at=first
                if source and not rename:
                    at=max(i for i,l in enumerate(layers) if l.get('layer_folder')==source)+1
        for layer in moving:
            layer.pop('folder_hidden',None)
            layer.pop('layer_folder',None)
            if name:
                layer['layer_folder']=name
                if hidden: layer['folder_hidden']=True
        remaining=[l for i,l in enumerate(layers) if i not in selected]
        dest=at-sum(i<at for i in selected)
        layers[:]=remaining[:dest]+moving+remaining[dest:]
        if name: self.active_plot.folded.discard(name)
        self.render_layers(dest)

    @editing('图层可见性')
    def visibility(self,item,column=0):
        index=self.stack.row(item)
        shown=item.checkState(0)==Qt.Checked
        if index>=0:
            self.layers[index]['visible']=shown
        else:
            for i in range(item.childCount()):
                layer=self.layers[self.stack.row(item.child(i))]
                if shown: layer.pop('folder_hidden',None)
                else: layer['folder_hidden']=True
            self.stack.style_folder(item)
        self.draw()

    def shift(self,direction):
        item=self.stack.currentItem()
        if not item: return
        parent=item.parent() or self.stack.invisibleRootItem()
        neighbor=parent.child(parent.indexOfChild(item)+direction)
        if not neighbor: return
        def indices(node):
            if node.childCount():
                return [self.stack.row(node.child(i)) for i in range(node.childCount())]
            return [self.stack.row(node)]
        rows=indices(item)
        other=indices(neighbor)
        dest=min(other) if direction<0 else max(other)+1
        name=self.layers[rows[0]].get('layer_folder')
        folder=bool(item.childCount())
        self.place_layers(rows,name,dest)
        if folder:
            self.stack.setCurrentItem(self.stack.folders[name])
