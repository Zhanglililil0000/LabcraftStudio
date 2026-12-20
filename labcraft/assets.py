"""Ordinary project files, never spectrum identities."""
from .ui_language import ui_message, ui_text
import os
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QInputDialog, QStyle, QTreeWidgetItem
from . import storage as st

ASSET = Qt.UserRole + 8
IMAGES = {'.png', '.jpg', '.jpeg', '.svg'}
MARKDOWN = {'.md', '.markdown'}
FORMATS = IMAGES | MARKDOWN
FILTER = '素材 (*.png *.jpg *.jpeg *.svg *.md *.markdown)'


def kind(path):
    ext = Path(path).suffix.lower()
    if ext in IMAGES:
        return 'image'
    if ext in MARKDOWN:
        return 'markdown'
    raise ValueError('不支持的素材格式')


def resolve(root, key):
    rel = Path(key)
    if (not rel.parts or rel.anchor or '..' in rel.parts or ':' in str(key)
            or any(s.lower() in {'.labcraft','.trash','.git','.obsidian','.labcraft-stage'}
                   for s in rel.parts) or rel.parts[0].lower() == 'plotplans'):
        raise ValueError('素材必须位于项目普通目录内')
    path = st.checked(root, root/rel)
    for parent in path.parents:
        if parent == root:
            break
        if (parent/'.labcraft').exists() or (parent/'project.labcraft').exists():
            raise ValueError('不能跨项目引用素材')
    return path


def create(cat, folder, name, source=None):
    from .catalog import valid_name
    cat.checked_folder(folder)
    if not valid_name(name) or Path(name).name != name:
        raise ValueError('文件名无效')
    kind(name)
    path = resolve(cat.root, (folder/name).relative_to(cat.root))
    if source and (not source.is_file() or source.is_symlink()):
        raise ValueError('请选择普通素材文件')
    import shutil
    with path.open('xb') as out:
        try:
            if source:
                with source.open('rb') as stream:
                    shutil.copyfileobj(stream,out)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            path.unlink(missing_ok=True)
            raise
    return path


class AssetActions:
    def populate_assets(self):
        self.asset_items = {}
        for key, category in self.cat.assets.items():
            path = self.cat.root/key
            parent = self.nodes.get(path.parent)
            if parent is None: continue
            node = QTreeWidgetItem(parent, [path.name])
            node.setToolTip(0, str(path))
            node.setData(0, ASSET, key)
            icon = QStyle.SP_FileDialogContentsView if category=='image' else QStyle.SP_FileIcon
            node.setIcon(0, self.style().standardIcon(icon))
            node.setFlags(node.flags() & ~Qt.ItemIsDropEnabled)
            self.asset_items[key] = node

    def add_assets(self, folder=None, *, markdown=False, paths=None):
        if not self.cat:
            return []
        folder = folder or self.folder_for(self.tree.currentItem())
        if markdown:
            name, ok = QInputDialog.getText(self,ui_text('新建 Markdown'),ui_text('文档名称'))
            if not ok or not name.strip():
                return []
            name = name.strip()
            if Path(name).suffix.lower() not in MARKDOWN:
                name += '.md'
            jobs = [(name,None)]
        else:
            if paths is None:
                paths = map(Path,QFileDialog.getOpenFileNames(self,ui_message('复制素材到 '+str(folder)),'',ui_message(FILTER))[0])
            jobs = [(p.name,p) for p in paths]
        created = []
        for name, source in jobs:
            try:
                created.append(create(self.cat,folder,name,source))
            except (OSError,ValueError) as exc:
                self.warn(exc)
        if created:
            self.rescan(force=True)
            key = created[-1].relative_to(self.cat.root).as_posix()
            if key in self.asset_items:
                self.tree.setCurrentItem(self.asset_items[key])
        return created

    def asset_menu(self, menu, item):
        folder = self.folder_for(item)
        if folder.is_relative_to(self.cat.recipes):
            return
        key = item.data(0,ASSET)
        if key:
            menu.addAction(ui_text('在分析面板中打开'), lambda:self.board.open_asset(key))
            def open_file():
                try:
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolve(self.cat.root,key))))
                except (ValueError,OSError) as exc:
                    self.warn(exc)
            menu.addAction(ui_text('使用系统程序打开'), open_file)
        menu.addAction(ui_text('导入素材…'),lambda:self.add_assets(folder))
        menu.addAction(ui_text('新建 Markdown…'),lambda:self.add_assets(folder,markdown=True))
