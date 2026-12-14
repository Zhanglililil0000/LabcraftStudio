import json
import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

EXT = {'.txt', '.csv', '.dat', '.tsv', '.asc'}


def natural(name):
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r'(\d+)', name)]


class Catalog:
    filename = 'project.labcraft'

    def __init__(self, root, create=None):
        self.root = Path(root).resolve()
        self.file = self.root/self.filename
        if create is not None:
            self.file.touch(exist_ok=False)
        if self.file.is_symlink() or not self.file.is_file():
            raise ValueError('目录中没有有效的 project.labcraft')
        self.db = sqlite3.connect(self.file.as_uri()+'?mode=rw',uri=True)
        try:
            if create is not None:
                with self.db:
                    self.db.execute('begin')
                    self.db.execute('create table project(id text primary key, created text, info text)')
                    self.db.execute('create table notes(path text primary key, meta text)')
                    self.db.execute('insert into project values(?,?,?)',
                        (uuid.uuid4().hex,datetime.now().astimezone().isoformat(timespec='seconds'),
                         json.dumps(create,ensure_ascii=False)))
                    self.db.execute('pragma user_version=1')
            if self.db.execute('pragma user_version').fetchone()[0]!=1:
                raise ValueError('无法识别项目文件版本')
            self.uid,self.created,raw=self.db.execute('select id,created,info from project').fetchone()
            self.info=json.loads(raw)
            if not self.info.get('name'): raise ValueError('项目名称缺失')
            self.recipes=self.root/'绘图方案'
            try: self.ensure_recipes()
            except OSError: pass  # allow browsing read-only projects
            self.scan()
        except Exception:
            self.db.close()
            raise

    def ensure_recipes(self):
        if self.recipes.is_symlink() or os.path.isjunction(self.recipes):
            raise OSError('绘图方案目录不能是链接，请检查项目目录')
        self.recipes.mkdir(exist_ok=True)
        return self.recipes

    def recipe_folder(self,folder):
        if not folder.is_relative_to(self.ensure_recipes()) or '..' in folder.parts:
            raise ValueError('请选择绘图方案目录内的文件夹')
        return self.checked_folder(folder)

    def move_recipes(self,paths,folder):
        folder=self.recipe_folder(folder)
        plans={}
        names=set()
        for path in paths:
            self.recipe_folder(path.parent)
            if path.suffix.lower()!='.json' or path.is_symlink() or not path.is_file():
                raise ValueError('请选择绘图方案')
            dest=folder/path.name
            if path==dest: continue
            if dest in names or os.path.lexists(dest):
                raise ValueError(f'目标文件夹已有同名方案：{path.stem}')
            names.add(dest)
            plans[path.relative_to(self.root).as_posix()]=dest.relative_to(self.root).as_posix()
        if plans: self.relocate(plans,{})
        return plans

    def rename_recipe(self,source,name):
        folder=self.recipe_folder(source.parent)
        if source.suffix.lower()!='.json' or source.is_symlink() or not source.is_file():
            raise ValueError('请选择项目中的绘图方案')
        stem=name.strip()
        if stem.lower().endswith('.json'): stem=stem[:-5].strip()
        if not stem or stem.endswith('.') or os.path.isreserved(stem) or any(c in stem for c in '/\\:'):
            raise ValueError('请输入有效的方案名称')
        target=folder/(stem+'.json')
        if source.name==target.name: return source
        if target!=source and os.path.lexists(target):
            raise FileExistsError('已有同名绘图方案，请使用其他名称')
        source.rename(target)
        return target

    def write_recipe(self,stem,recipe,folder=None):
        folder=self.recipe_folder(folder or self.recipes)
        if not stem or stem.endswith('.') or os.path.isreserved(stem) or any(c in stem for c in '/\\:'):
            raise ValueError('请输入有效的方案名称')
        payload=json.dumps(recipe,ensure_ascii=False,indent=2)
        index=1
        while True:
            suffix='' if index==1 else f'_{index}'
            dest=folder/f'{stem}{suffix}.json'
            try:
                with dest.open('x',encoding='utf8') as stream:
                    stream.write(payload)
                return dest
            except FileExistsError:
                index+=1

    def replace_recipe(self,path,recipe,stamp):
        import tempfile
        self.recipe_folder(path.parent)
        if path.suffix.lower()!='.json' or path.is_symlink():
            raise ValueError('只能更新当前项目的方案')
        payload=json.dumps(recipe,ensure_ascii=False,indent=2)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
            temp=Path(stream.name)
        try:
            temp.write_text(payload,encoding='utf8')
            if path.stat().st_mtime_ns!=stamp:
                raise ValueError('方案已在外部修改，请另存为')
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)

    def edit(self,info):
        with self.db:
            self.db.execute('update project set info=? where id=?',
                            (json.dumps(info,ensure_ascii=False),self.uid))
        self.info=info

    def scan(self):
        annotations = dict(self.db.execute('select path,meta from notes'))
        self.dirs = []
        self.files = {}
        self.errors = []
        self.stamps={}
        pending=[self.root]
        while pending:
            folder=pending.pop()
            self.dirs.append(folder)
            try:
                with os.scandir(folder) as entries:
                    files=sorted(entries,key=lambda e:natural(e.name))
            except OSError as exc:
                self.errors.append(exc)
                continue
            children=[]
            prefix=folder.relative_to(self.root).as_posix()
            for entry in files:
                try:
                    if entry.is_symlink(): continue
                    if entry.is_dir():
                        if entry.name not in {'.git','.obsidian','.trash'} and not entry.is_junction():
                            children.append(Path(entry.path))
                        continue
                    if os.path.splitext(entry.name)[1].lower() not in EXT: continue
                    key=entry.name if prefix=='.' else prefix+'/'+entry.name
                    self.stamps[key]=entry.stat().st_mtime_ns
                    self.files[key]=dict(id=key,name=entry.name,meta=annotations.get(os.path.normcase(key),'{}'))
                except OSError as exc:
                    self.errors.append(exc)
            pending.extend(reversed(children))

    def path(self, row):
        return self.root/row['id']

    def update(self, rows, changes):
        pending=[]
        with self.db:
            for row in rows:
                meta = json.loads(row['meta'])
                meta.update(changes)
                value = json.dumps(meta,ensure_ascii=False)
                pending.append((row,value))
                self.db.execute('insert or replace into notes values(?,?)',
                                (os.path.normcase(row['id']),value))
        for row,value in pending: row['meta']=value

    def checked_folder(self,folder):
        if folder not in self.dirs or folder.resolve()!=folder or not folder.is_dir():
            raise ValueError('请刷新后选择项目内的真实文件夹')
        return folder

    def mkdir(self,parent,name):
        name=name.strip()
        if (not name or name.endswith('.') or os.path.isreserved(name)
                or name.casefold() in {'.git','.obsidian','.trash'}
                or any(c in name for c in '/\\:')):
            raise ValueError('请使用有效的单级文件夹名称')
        path=self.checked_folder(parent)/name
        path.mkdir()
        return path

    def identities(self,keys):
        with self.db:
            self.db.execute('create table if not exists links(path text primary key, uid text unique)')
            result={}
            for key in keys:
                row=self.db.execute('select uid from links where path=?',(key,)).fetchone()
                if row:
                    result[key]=row[0]
                else:
                    result[key]=uuid.uuid4().hex
                    self.db.execute('insert into links values(?,?)',(key,result[key]))
            return result

    def recipe_paths(self,links):
        if not links: return {}
        rows=dict(self.db.execute('select uid,path from links'))
        return {key:rows.get(uid,key) for key,uid in links.items()}

    def move(self,keys,folder):
        self.checked_folder(folder)
        changes={}
        targets=set()
        for key in keys:
            source=self.path(self.files[key])
            if source.parent==folder: continue
            if not source.is_file() or source.resolve()!=source:
                raise ValueError(f'源文件已变更，请刷新：{key}')
            target=folder/source.name
            new=target.relative_to(self.root).as_posix()
            if (target in targets or os.path.lexists(target) or
                    self.db.execute('select 1 from notes where path=?',(os.path.normcase(new),)).fetchone()):
                raise FileExistsError(f'目标目录已有同名文件或实验记录：{source.name}，未移动')
            targets.add(target)
            changes[key]=new
        self.relocate(changes,changes)
        return changes

    def relocate(self,paths,changes,trash=None,restore=None):
        moved=[]
        watcher=getattr(self,'watcher',None)
        watched=[]
        if watcher and any((self.root/p).is_dir() for p in paths):
            watched=[d for d in watcher.directories() if any(Path(d).is_relative_to(self.root/p) for p in paths)]
            if watched: watcher.removePaths(watched)
        try:
            with self.db:
                self.db.execute('begin immediate')
                linked=self.db.execute("select 1 from sqlite_master where type='table' and name='links'").fetchone()
                for old,new in changes.items():
                    self.db.execute('update notes set path=? where path=?',
                                    (os.path.normcase(new),os.path.normcase(old)))
                    if linked:
                        self.db.execute('update links set path=? where path=?',(new,old))
                if trash:
                    self.db.execute('create table if not exists trash(token text, paths text)')
                    self.db.execute('insert into trash values(?,?)',(trash,json.dumps(paths)))
                if restore:
                    self.db.execute('delete from trash where token=?',(restore,))
                for old,new in paths.items():
                    # Windows rename refuses overwrites and never copies across volumes.
                    (self.root/old).rename(self.root/new)
                    moved.append((old,new))
        except Exception as exc:
            failed=[]
            for old,new in reversed(moved):
                try: (self.root/new).rename(self.root/old)
                except OSError: failed.append(new)
            if watched: watcher.addPaths(watched)
            if failed: raise RuntimeError('未能恢复，请检查：'+', '.join(failed)) from exc
            raise

        if getattr(self,'on_move',None):
            self.on_move(paths,changes,trash,restore)

    def manage(self,paths=(),name=None,restore=False):
        """Move complete subtrees, remapping every tracked spectrum."""
        trash=self.root/'.trash'
        if trash.is_symlink() or os.path.isjunction(trash):
            raise ValueError('回收站不能是目录链接')
        token=None
        undo=None
        if restore:
            self.db.execute('create table if not exists trash(token text, paths text)')
            record=self.db.execute('select token,paths from trash order by rowid desc limit 1').fetchone()
            if not record: raise ValueError('没有可还原的文件')
            undo,raw=record
            plans={b:a for a,b in json.loads(raw).items()}
        else:
            plans={}
            paths=set(paths)
            if name is None:
                token=uuid.uuid4().hex
            for p in paths:
                if any(parent in paths for parent in p.parents): continue
                if p==self.root or p==self.recipes or (p.is_dir() and (p/self.filename).exists()):
                    raise ValueError('不能修改项目根目录、方案目录或子项目')
                old=p.relative_to(self.root).as_posix()
                if p not in self.dirs and old not in self.files:
                    raise ValueError('请选择项目内的数据或目录')
                if token:
                    new=Path('.trash')/token/old
                else:
                    name=name.strip()
                    if not name or name.endswith('.') or os.path.isreserved(name) or any(c in name for c in '/\\:') or name.casefold() in {'.trash','.git','.obsidian'}:
                        raise ValueError('无效名称')
                    if p.is_file() and not name.lower().endswith(p.suffix.lower()):
                        name+=p.suffix
                    new=Path(old).with_name(name)
                if new.as_posix()!=old: plans[old]=new.as_posix()
        changes={}
        for old,new in plans.items():
            a,b=self.root/old,self.root/new
            for path in (a,b):
                if '..' in path.parts or not path.is_relative_to(self.root) or path.resolve()!=path or path.is_symlink() or os.path.isjunction(path):
                    raise ValueError('路径无效')
            if not a.exists() or os.path.lexists(b):
                raise ValueError(f'源文件不存在或目标已存在：{new}')
            if undo and b.parent not in self.dirs:
                raise ValueError('原目录不存在，请先重新创建')
            if token: b.parent.mkdir(parents=True,exist_ok=True)
            files=a.rglob('*') if a.is_dir() else [a]
            for f in files:
                if f.is_file() and f.suffix.lower() in EXT:
                    target=b if f==a else b/f.relative_to(a)
                    changes[f.relative_to(self.root).as_posix()]=target.relative_to(self.root).as_posix()
        self.relocate(plans,changes,token,undo)
        return changes
