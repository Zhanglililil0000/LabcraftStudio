"""File operations use a durable intent and a project revision as commit marker."""
import os
from copy import deepcopy
from pathlib import Path

from . import storage as st
from . import asset_moves


def recover(root, control):
    journal = control/'pair.json'
    if not journal.exists():
        return
    data = st.decode(st.checked(root,journal).read_bytes())
    project = st.decode(st.checked(root,control/'project.json').read_bytes())
    committed = project.get('revision') == data['id']
    asset_moves.recover_plans(root,data.get('plans',{}),committed)
    for a,b,ino in reversed(data['moves']):
        src,dst = [st.checked(root,root/p) for p in (a,b)]
        if committed:
            if data['purge'] and dst.exists():
                if dst.parent!=control or dst.name!=data['id']+str(ino) or dst.stat().st_ino!=ino:
                    raise ValueError('清理目标已改变')
                dst.unlink()
        elif not src.exists() and dst.exists() and dst.stat().st_ino==ino:
            dst.rename(src)
        elif not src.exists() or src.stat().st_ino!=ino:
            raise ValueError('文件事务冲突，请检查 '+a)
    journal.unlink()


class Pairs:
    def duplicate(self,key,dest,independent=True):
        src = self.root/key
        with st.lock(self.control):
            st.checked(self.root,src)
            st.checked(self.root if dest.is_relative_to(self.root) else dest.parent,dest)
            if key not in self.docs or st.checked(self.root,st.side(src)).read_bytes()!=self.raw[key]:
                raise ValueError('数据身份未确认或已变化')
            if dest.exists() or st.side(dest).exists():
                raise FileExistsError(dest)
            obj = st.validate(st.decode(st.side(src).read_bytes()))
            if independent:
                obj = independent_copy(obj)
            data = src.read_bytes()
            with dest.open('xb') as f:
                try:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                except Exception:
                    f.close()
                    dest.unlink()
                    raise
            try:
                st.atomic(st.side(dest),obj)
            except Exception:
                if dest.read_bytes()==data:
                    dest.unlink()
                raise

    def move_pairs(self,paths,trash=None,restore=None,purge=False):
        with st.lock(self.control):
            if self.file.read_bytes()!=self.project_raw:
                raise ValueError('项目已变化，请刷新')
            revision = st.uid()
            project = deepcopy(self.project)
            project['revision'] = revision
            if trash:
                project['trash'].append(dict(token=trash,paths=paths,deleted=st.now()))
            if restore:
                project['trash'] = [e for e in project['trash'] if e['token']!=restore]
            moves = []
            destinations=set()
            for a,b in paths.items():
                src = st.checked(self.root,self.root/a)
                dst = st.checked(self.root,self.root/b)
                pairs = [(src,dst)]
                if src.is_file() and src.suffix.lower() in self.extensions:
                    if a not in self.docs or st.checked(self.root,st.side(src)).read_bytes()!=self.raw[a]:
                        raise ValueError('伴随文件缺失或已变化 '+a)
                    pairs.append((st.side(src),st.side(dst)))
                for source,target in pairs:
                    ino = source.stat().st_ino
                    if purge:
                        target = self.control/(revision+str(ino))
                    st.checked(self.root,target)
                    if target in destinations or os.path.lexists(target):
                        raise FileExistsError(target)
                    destinations.add(target)
                    moves.append((source.relative_to(self.root).as_posix(),target.relative_to(self.root).as_posix(),ino))
            journal = self.control/'pair.json'
            if journal.exists(): raise ValueError('上次文件操作未完成，请先刷新')
            plans={} if purge or trash or restore else asset_moves.prepare(self,paths)
            st.atomic(journal,dict(id=revision,moves=[list(m) for m in moves],purge=purge,plans=plans))
            try:
                for a,b,ino in moves:
                    source = st.checked(self.root,self.root/a)
                    if source.stat().st_ino!=ino:
                        raise ValueError('源文件已变化')
                    source.rename(st.checked(self.root,self.root/b))
                asset_moves.update(self.root,plans)
                for key,entry in plans.items():
                    if st.digest(st.checked(self.root,self.root/key).read_bytes())!=entry['checksum']:
                        raise ValueError('方案同时被修改')
                self.project_raw = st.atomic(self.file,project,self.project_raw)
                self.project = project
            finally:
                recover(self.root,self.control)

    def prune_trash(self,tokens):
        tokens=set(tokens)
        if not tokens: return
        with st.lock(self.control):
            if self.file.read_bytes()!=self.project_raw:
                raise ValueError('项目已变化，请刷新')
            remaining=[e for e in self.project['trash'] if e['token'] not in tokens]
            if len(remaining)==len(self.project['trash']):
                return
            project=deepcopy(self.project)
            project['trash']=remaining
            self.project_raw=st.atomic(self.file,project,self.project_raw)
            self.project=project
            if self.db is not None:
                with self.db:
                    self.db.executemany('delete from trash where token=?',[(t,) for t in tokens])


def independent_copy(obj):
    obj = deepcopy(obj)
    obj['identity'] = dict(source=obj['dataset_id'],created=st.now())
    obj['dataset_id'] = st.uid()
    groups = {k:st.uid() for k in obj['global_runs']}
    obj['global_runs'] = {groups[k]:v for k,v in obj['global_runs'].items()}
    for r in obj['fit_results']:
        old = r['id']
        r['id'] = st.uid()
        if old in obj['versions']:
            obj['versions'][r['id']] = obj['versions'].pop(old)
        if 'run' in r:
            r['run'] = groups[r['run']]
    return obj
