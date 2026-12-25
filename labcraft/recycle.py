import json
import os
import re
from pathlib import Path

from .ui_language import ui_message, ui_text
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTreeWidgetItem, QStyle, QMessageBox
from .browser import BIN
from .catalog import is_junction
from .theme import ui_icon


def checked(root,relative):
    key=Path(relative)
    if key.anchor or '..' in key.parts or not key.parts or ':' in relative:
        raise ValueError('无效回收路径')
    path=root/key
    if path.resolve()!=path or path.is_symlink() or is_junction(path):
        raise ValueError('不能操作目录链接')
    return path


def records(cat):
    """Only paths explicitly recorded by a project deletion are eligible."""
    if not cat.db.execute("select 1 from sqlite_master where name='trash'").fetchone(): return {}
    result={}
    for token,raw in cat.db.execute('select token,paths from trash order by rowid'):
        if not isinstance(token,str) or not re.fullmatch('[0-9a-f]{32}',token): continue
        try:
            paths=json.loads(raw)
        except (ValueError,TypeError):
            continue
        if not isinstance(paths,dict): continue
        for old,stored in paths.items():
            if stored!='.trash/'+token+'/'+old: continue
            try:
                base=checked(cat.root,stored)
                if not base.exists(): continue
                for p in sorted(base.rglob('*')) if base.is_dir() else [base]:
                    if not p.is_file() or p.is_symlink() or p.name.lower().endswith(".labmeta.json"): continue
                    key=p.relative_to(cat.root).as_posix()
                    checked(cat.root,key)
                    original=p.relative_to(cat.root/'.trash'/token).as_posix()
                    if original.startswith('绘图方案/') and p.suffix.lower()=='.json':
                        original='PlotPlans/'+original.split('/',1)[1]
                    result[key]=original
            except (ValueError,OSError,RuntimeError):
                continue
    return result


class Recycle:
    def populate_bin(self):
        self.bin_items={}
        self.recycled=records(self.cat)
        parent=self.nodes.get(self.cat.root)
        if not parent: return
        self.bin_node=QTreeWidgetItem(parent,[ui_text('项目回收站  ({})').format(len(self.recycled))])
        self.bin_node.setIcon(0,ui_icon('trash', 16))
        self.bin_node.setData(0,BIN,'bin')
        self.bin_node.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable)
        for key in reversed(self.recycled):
            original=self.recycled[key]
            item=QTreeWidgetItem(self.bin_node,[original])
            item.setData(0,BIN,key)
            item.setToolTip(0,ui_text('原位置 · ')+original)
            item.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable)
            self.bin_items[key]=item

    def restore_file(self,key):
        if not self.finish_meta(): return
        try:
            original=self.recycled[key]
            source=checked(self.cat.root,key)
            target=checked(self.cat.root,original)
            if not source.is_file() or os.path.lexists(target):
                raise ValueError('文件已移动或原位置有同名文件，未覆盖。')
            target.parent.mkdir(parents=True,exist_ok=True)
            self.cat.relocate({key:original},{key:original})
            self.rescan({key:original})
            if original in self.items:
                self.tree.setCurrentItem(self.items[original])
                self.tree.scrollToItem(self.items[original])
            self.statusBar().showMessage(ui_message('已还原 · '+original),5000)
        except Exception as exc: self.warn(exc)

    def empty_bin(self):
        self.confirm_purge(None)

    def delete_from_bin(self,keys):
        if keys: self.confirm_purge(tuple(dict.fromkeys(keys)))

    def confirm_purge(self,selection):
        if not self.cat or not self.finish_meta(): return
        try:
            entries=records(self.cat)
            if entries!=self.recycled:
                self.rescan(force=True)
                return self.warn('回收站内容已变化，请核对后重新操作。')
            if not entries: return
            if selection is None:
                keys=tuple(entries)
                title='清空项目回收站'
                msg=f'永久删除项目「{self.cat.root.name}」回收站中的全部 {len(keys)} 个文件？'
            else:
                keys=selection
                if any(k not in entries for k in keys):
                    return self.warn('所选文件已变化，请重新选择。')
                title='彻底删除所选文件'
                msg=f'永久删除回收站中选中的 {len(keys)} 个文件？\n'
                msg+='\n'.join(entries[k] for k in keys[:10])
                if len(keys)>10: msg+=f'\n另有 {len(keys)-10} 个文件'
            msg+='\n此操作无法撤回，并会清除当前项目的全部撤回记录。'
            if QMessageBox.question(self,ui_message(title),ui_message(msg),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
            if records(self.cat)!=entries:
                self.rescan(force=True)
                return self.warn('确认期间回收站内容已变化，未删除文件。')
            try:
                self.purge_bin(keys)
            finally:
                self.rescan(force=True)
                self.tree.setCurrentItem(self.bin_node)
                self.bin_node.setExpanded(bool(self.bin_items))
        except Exception as exc: self.warn(exc)

    def trim_bin(self):
        if not self.cat: return
        self.purge_bin(list(records(self.cat))[:-self.bin_limit])

    def purge_bin(self,keys):
        if not keys: return
        self.browser.cancel()
        removed=0
        empty_tokens=[]
        failures=[]
        for key in keys:
            file=checked(self.cat.root,key)
            if not file.is_file(): continue
            try:
                self.cat.move_pairs({key:key},purge=True)
                removed+=1
                if removed==1:
                    self.history.clear()
                    self.history_label()
            except (OSError,ValueError) as exc:
                failures.append(f'{file.name}：{exc}')
                continue
            parent=file.parent
            while parent!=self.cat.root/'.trash':
                try: parent.rmdir()
                except OSError: break
                parent=parent.parent
            token=Path(key).parts[1]
            if not os.path.lexists(self.cat.root/'.trash'/token):
                empty_tokens.append(token)
        if empty_tokens:
            try:
                self.cat.prune_trash(empty_tokens)
            except (OSError,ValueError) as exc:
                failures.append(str(exc))
        if removed:
            self.statusBar().showMessage(ui_message(f'已永久清理 {removed} 个文件，已重置撤回记录'),8000)
        if failures:
            self.warn(f'有 {len(failures)} 个文件未能清理。\n{failures[0]}')
