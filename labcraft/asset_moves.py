"""Prepare reference changes before moving files. The pair journal holds rollback bytes."""
from base64 import b64decode,b64encode
from pathlib import Path
import os
import tempfile
from . import storage as st
from .assets import resolve,kind


def mapped(key,paths):
    path=Path(key)
    for src,dst in paths.items():
        if path.is_relative_to(src):
            return (Path(dst)/path.relative_to(src)).as_posix()
    return key


def rewrite(panels,paths):
    changed=False
    for spec in panels.values():
        if spec['type'] in ('image','markdown'):
            key=spec['path']
            target=mapped(key,paths)
            if target!=key:
                spec['path']=target
                changed=True
    return changed


def prepare(cat,paths):
    from .workspace import check
    plans={}
    if not any(mapped(key,paths)!=key for key in cat.assets): return plans
    def fail(exc): raise exc
    for folder,dirs,files in st.checked(cat.root,cat.recipes).walk(on_error=fail):
        for name in dirs: st.checked(cat.root,folder/name)
        for name in files:
            if Path(name).suffix.lower()!='.json': continue
            file=st.checked(cat.root,folder/name)
            raw=file.read_bytes()
            try:
                obj=st.decode(raw)
                if 'workspace_version' not in obj: continue
                if (obj['workspace_version'] not in (1,2) or obj.get('project')!=cat.uid or
                        check(obj['layout'])!=set(obj['panels'])):
                    raise ValueError('未知版本、项目或布局')
                for spec in obj['panels'].values():
                    if spec['type'] in ('image','markdown'):
                        resolve(cat.root,spec['path'])
                        if kind(spec['path'])!=spec['type']: raise ValueError('素材类型错误')
                    elif spec['type'] not in ('empty','plot','parameter_table'):
                        raise ValueError('面板类型未知')
                if rewrite(obj['panels'],paths):
                    plans[file.relative_to(cat.root).as_posix()]=dict(
                        previous=b64encode(raw).decode(),updated=obj,checksum=st.digest(st.encode(obj)))
            except (ValueError,TypeError,KeyError,AttributeError) as exc:
                raise ValueError(f'无法核对方案 {file}，未移动') from exc
    return plans


def update(root,plans):
    for key,entry in plans.items():
        path=st.checked(root,root/key)
        st.atomic(path,entry['updated'],b64decode(entry['previous']))


def recover_plans(root,plans,committed):
    for key,entry in plans.items():
        path=st.checked(root,root/key)
        if not path.is_relative_to(root/'PlotPlans') or path.suffix.lower()!='.json':
            raise ValueError('方案恢复路径无效')
        old=b64decode(entry['previous'],validate=True)
        st.decode(old)
        raw=path.read_bytes()
        if not committed and raw==old: continue
        if st.digest(raw)!=entry['checksum']:
            raise ValueError('方案已在外部改写，保留恢复日志 '+key)
        if committed: continue
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            f.write(old)
            f.flush()
            os.fsync(f.fileno())
        try:
            if path.read_bytes()!=raw: raise ValueError('恢复时方案发生变化')
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)
