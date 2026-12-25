"""Rebuild the existing query interface from the authority files."""
import json
import os
import sqlite3
import stat
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path

from . import storage as st


def view(project, docs):
    db = sqlite3.connect(':memory:')
    try:
        db.executescript("""
            create table notes(path text primary key,meta text);
            create table links(path text primary key,uid text unique);
            create table trash(token text primary key,paths text);
            create table global_runs(id text primary key,payload text);
            create table snr_records(uid text,x integer,y integer,payload text,primary key(uid,x,y));
        """)
        runs = {}
        for entry in project['trash']:
            db.execute('insert into trash values(?,?)', (entry['token'],json.dumps(entry['paths'])))
        for key, obj in docs.items():
            st.validate(obj)
            uid = obj['dataset_id']
            db.execute('insert into links values(?,?)', (key,uid))
            db.execute('insert into notes values(?,?)', (os.path.normcase(key),json.dumps(obj['metadata'],ensure_ascii=False)))
            for group, run in obj['global_runs'].items():
                if runs.setdefault(group,run) != run:
                    raise ValueError('全局拟合定义冲突 '+group)
            for r in obj['fit_results']:
                db.execute('create table if not exists fit_records(id text primary key,uid text,name text,payload text,unique(uid,name))')
                db.execute('insert into fit_records values(?,?,?,?)',(r['id'],uid,r['name'],json.dumps(r)))
            for r in obj['snr_results']:
                db.execute('insert into snr_records values(?,?,?,?)',(uid,r['x'],r['y'],json.dumps(r)))
        db.executemany('insert into global_runs values(?,?)',[(k,json.dumps(v)) for k,v in runs.items()])
        db.commit()
        return db
    except Exception:
        db.close()
        raise


class Store:
    filename = '.labcraft/project.json'
    entry_name = '打开项目.labcraft'

    def ensure_entry(self):
        # The entry is disposable. Never follow a path supplied by this file.
        path = self.root/self.entry_name
        entry = {'project': self.filename}
        if not path.exists():
            st.atomic(path, entry)
        elif (path.is_symlink() or not path.is_file() or path.stat().st_size > 1024
              or path.read_bytes() != st.encode(entry)):
            raise FileExistsError(path)
        return path

    def __init__(self, root, create=None):
        self.root = Path(root).resolve()
        self.file = st.checked(self.root,self.root/self.filename)
        self.control = self.file.parent
        self.recipes = self.root/'PlotPlans'
        if (self.root/'project.labcraft').exists():
            raise ValueError('旧版项目需要先确认升级')
        if create is not None:
            if self.control.exists(): raise FileExistsError(self.control)
            if not create.get('name') or any(self.root.rglob('*.labmeta.json')):
                raise ValueError('已有项目数据或项目名称为空')
            self.control.mkdir()
            st.atomic(self.file,dict(storage_version=2,id=st.uid(),created=st.now(),info=create,trash=[]))
        config=st.decode(self.file.read_bytes())
        if config.get('storage_version')!=2:
            raise ValueError('项目版本不支持')
        self.ensure_recipes()
        self.db = None
        self.scan()

    def edit(self, info):
        with st.lock(self.control):
            project = dict(self.project,info=info)
            self.project_raw = st.atomic(self.file,project,self.project_raw)
            self.project, self.info = project, info

    @contextmanager
    def write(self):
        with st.lock(self.control), self.db:
            if self.file.read_bytes()!=self.project_raw:
                raise ValueError('项目已变化，请刷新')
            yield
            self.flush()

    def flush(self):
        db = self.db
        fits, snr = {}, {}
        runs = {k:json.loads(v) for k,v in db.execute('select * from global_runs')}
        if db.execute("select 1 from sqlite_master where name='fit_records'").fetchone():
            for uid, raw in db.execute('select uid,payload from fit_records order by rowid'):
                fits.setdefault(uid,[]).append(json.loads(raw))
        for uid, raw in db.execute('select uid,payload from snr_records order by rowid'):
            snr.setdefault(uid,[]).append(json.loads(raw))
        meta = dict(db.execute('select * from notes'))
        pending = {}
        for key, old in self.docs.items():
            uid = old['dataset_id']
            records = fits.get(uid,[])
            groups = {}
            for r in records:
                if 'run' not in r: continue
                if not isinstance(r['run'],str) or r['run'] not in runs:
                    raise ValueError('缺少全局拟合定义 ' + str(r['run']))
                groups[r['run']] = runs[r['run']]
            obj = dict(old,metadata=json.loads(meta[os.path.normcase(key)]),
                       fit_results=records,snr_results=snr.get(uid,[]),global_runs=groups)
            if obj == old:
                continue
            path = st.checked(self.root,self.root/key)
            obj['identity'] = dict(old['identity'],modified=st.now())
            obj['data_integrity'] = st.integrity(path,obj['metadata'])
            versions = obj['versions'] = old['versions'].copy()
            for field in ('fit_results','snr_results'):
                for r in obj[field]:
                    if r not in old[field]:
                        ident = r.get('id') or f"snr:{r['x']}:{r['y']}"
                        if field=='snr_results' or ident not in versions:
                            versions[ident] = dict(saved=st.now(),numeric=obj['data_integrity']['numeric'],
                                                   source='external-unverified' if field=='fit_results' else 'local')
            pending[key] = st.validate(obj)
        self.publish(pending)

    def publish(self, pending):
        written = {}
        try:
            for key, obj in pending.items():
                path = st.checked(self.root,st.side(self.root/key))
                written[key] = st.atomic(path,obj,self.raw[key])
        except Exception as exc:
            for key, data in written.items():
                try:
                    self.raw[key] = st.atomic(st.side(self.root/key),self.docs[key],data)
                except Exception as rollback:
                    exc.add_note(f'回滚失败 {key} · {rollback}')
            raise
        for key,data in written.items():
            if key in self.stamps:
                self.stamps[key]=(*self.stamps[key][:2],st.digest(data))
        self.raw.update(written)
        self.docs.update(pending)

    def save_preview_range(self,key,uid,ranges):
        with st.lock(self.control):
            doc=self.docs.get(key)
            if not doc or doc['dataset_id']!=uid or not (self.root/key).is_file():
                raise ValueError('光谱已变化，请刷新')
            updated=dict(doc,preview_range=ranges,identity=dict(doc['identity'],modified=st.now()))
            self.publish({key:st.validate(updated)})

    def process(self,key,old,new,operation):
        from .processing import replace
        path = st.checked(self.root,self.root/key)
        with st.lock(self.control):
            obj = deepcopy(self.docs[key])
            replace(path,old,new)
            try:
                obj['data_integrity'] = st.integrity(path,obj['metadata'])
                obj['processing_history'].append(dict(time=st.now(),operation=operation,
                                                       before=st.digest(old),after=st.digest(new)))
                self.publish({key:obj})
            except Exception:
                replace(path,new,old)
                raise
    def register(self,path,source=None):
        obj=st.dataset(st.checked(self.root,path))
        if obj['data_integrity']['numeric'] is None:
            raise ValueError('无法读取光谱，至少需要两列有效数值，已跳过')
        if source:
            obj['identity']['imported_from']=source.name
        st.atomic(st.side(path),obj)

    def scan(self):
        from .pairs import recover
        from .assets import FORMATS, kind
        assets={}
        from .catalog import natural
        with st.lock(self.control):
            recover(self.root,self.control)
            raw=st.checked(self.root,self.file).read_bytes()
            project=st.decode(raw)
            if project.get('storage_version')!=2 or not project['info']['name']:
                raise ValueError('项目损坏或版本不支持')
            dirs,files,errors,stamps=[],{},[],{}
            candidates,sides,ids={},set(),{}
            for folder,children,names in self.root.walk(on_error=errors.append):
                hidden=folder.is_relative_to(self.root/'.trash')
                if not hidden:
                    dirs.append(folder)
                children[:]=sorted([n for n in children if n.lower() not in
                    {'.git','.obsidian','.labcraft','.labcraft-stage'} and
                    not (folder/n).is_junction() and not (folder/n).is_symlink() and
                    not (folder/n/'.labcraft').exists() and not (folder/n/'project.labcraft').exists()],key=natural)
                if folder.is_relative_to(self.recipes):
                    continue
                for name in sorted(names,key=natural):
                    path=folder/name
                    if name.lower().endswith('.labmeta.json'):
                        sides.add(path)
                    asset=not hidden and path.suffix.lower() in FORMATS
                    if not asset and path.suffix.lower() not in self.extensions:
                        continue
                    key=path.relative_to(self.root).as_posix()
                    try:
                        info=path.stat(follow_symlinks=False)
                    except OSError as exc:
                        errors.append(f'{key} · {exc}')
                        continue
                    if not stat.S_ISREG(info.st_mode): continue
                    if not hidden:
                        stamps[key]=(info.st_mtime_ns,info.st_size)
                    if asset:
                        assets[key]=kind(path)
                        continue
                    candidates.setdefault(st.side(path),[]).append(key)
                    if not hidden:
                        files[key]=dict(id=key,name=name,meta='{}')
            docs,raws,missing={},{},{}
            orphans={}
            for orphan in sides-candidates.keys():
                try:
                    fingerprint=st.decode(st.checked(self.root,orphan).read_bytes())['data_integrity']['sha256']
                    if not isinstance(fingerprint,str):
                        raise ValueError('伴随文件指纹无效')
                    orphans[orphan]=fingerprint
                except Exception as exc:
                    errors.append(f'{orphan} · {exc}')
            fingerprints=set(orphans.values())
            for side,keys in candidates.items():
                key=keys[0]
                try:
                    if len(keys)!=1:
                        raise ValueError('同名光谱冲突 '+str(keys))
                    path=st.checked(self.root,self.root/key)
                    st.checked(self.root,side)
                    if not side.exists():
                        if key not in files:
                            raise ValueError('回收站缺少伴随文件')
                        # An externally moved spectrum may still have its original identity.
                        if fingerprints:
                            fingerprint=st.digest(path.read_bytes())
                            if fingerprint in fingerprints:
                                missing[key]=fingerprint
                                raise ValueError('可能为外部移动，请配对原伴随文件或解决数据身份冲突')
                        self.register(path)
                    data=side.read_bytes()
                    if key in files: stamps[key]+=(st.digest(data),)
                    obj=st.validate(st.decode(data))
                    ids.setdefault(obj['dataset_id'],[]).append(key)
                    docs[key],raws[key]=obj,data
                except Exception as exc:
                    errors.append(f'{key} · {exc}')
            self.conflicts={u:v for u,v in ids.items() if len(v)>1}
            for keys in self.conflicts.values():
                errors.append('重复 UUID '+str(keys))
                for key in keys:
                    docs.pop(key,None)
            for orphan,fingerprint in orphans.items():
                matches=[k for k,v in missing.items() if v==fingerprint]
                errors.append(f'孤立伴随文件 {orphan}，候选 {matches}')
            files={k:v for k,v in files.items() if k in docs}
            groups={}
            prev_cache=getattr(self,'_numeric_cache',{})
            numeric_cache={}
            for key,obj in docs.items():
                if key in files:
                    meta_json=json.dumps(obj['metadata'],ensure_ascii=False)
                    files[key]['meta']=meta_json
                    files[key]['dataset_id']=obj['dataset_id']
                    if obj['fit_results'] or obj['snr_results']:
                        stamp=stamps.get(key)
                        cache_key=(stamp[0],stamp[1],meta_json) if stamp and len(stamp)>=2 else None
                        cached=prev_cache.get(key)
                        try:
                            if cache_key and cached and cached[:3]==cache_key:
                                current=cached[3]
                            else:
                                current=st.integrity(self.root/key,obj['metadata'])['numeric']
                                if cache_key: numeric_cache[key]=(*cache_key,current)
                        except OSError as exc:
                            errors.append(f'{key} · {exc}')
                        else:
                            if cache_key and key not in numeric_cache:
                                numeric_cache[key]=(*cache_key,current)
                            for ident,version in obj['versions'].items():
                                if version.get('numeric') and version['numeric']!=current:
                                    errors.append(f'{key} 数据版本变化，需复核 {ident}')
                for r in obj['fit_results']:
                    if 'run' in r:
                        groups.setdefault(r['run'],set()).add(r['dataset'])
            self._numeric_cache=numeric_cache
            for obj in docs.values():
                for group,run in obj['global_runs'].items():
                    if groups.get(group)!=set(range(len(run['datasets']))):
                        errors.append('全局拟合成员缺失 '+group)
            db=view(project,docs)
            if self.db is not None:
                self.db.close()
            self.db,self.docs,self.raw=db,docs,raws
            self.unpaired=list(missing)
            self.assets=assets
            self.dirs,self.files,self.stamps,self.errors=dirs,files,stamps,errors
            self.project,self.project_raw=project,raw
            self.uid,self.created,self.info=project['id'],project['created'],project['info']
            try:
                index=st.checked(self.root,self.control/'index.sqlite')
                temp=self.control/(st.uid()+'.tmp')
                try:
                    with closing(sqlite3.connect(temp)) as cache:
                        db.backup(cache)
                    temp.replace(index)
                finally:
                    temp.unlink(missing_ok=True)
            except (OSError,sqlite3.Error,ValueError) as exc:
                errors.append('索引未更新 '+str(exc))
