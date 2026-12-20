"""One-way migration of the documented user_version=1 schema."""
from .ui_language import ui_message, ui_text
import os
import shutil
import sqlite3
import uuid
from contextlib import closing, contextmanager
from pathlib import Path

from . import storage as st
from .catalog import Catalog, EXT
from .store_view import view

OLD='project.labcraft'
SCHEMA=dict(project='id created info',notes='path meta',links='path uid',
            fit_records='id uid name payload',global_runs='id payload',
            snr_records='uid x y payload',trash='token paths')


def stamp(root,key):
    path=st.checked(root,root/key)
    return [path.stat().st_ino,st.digest(path.read_bytes())]


def read_tables(root):
    path=st.checked(root,root/OLD)
    if (root/(OLD+'-journal')).exists():
        raise ValueError('请先在旧版完成 SQLite 日志恢复')
    wal=st.checked(root,root/(OLD+'-wal'))
    shm=st.checked(root,root/(OLD+'-shm'))
    if wal.exists() or shm.exists():
        if not wal.is_file() or not shm.is_file() or wal.stat().st_size<32 or shm.stat().st_size<32768:
            raise ValueError('SQLite 辅助文件不完整，停止迁移')
        with wal.open('rb') as f:
            header=f.read(32)
        with shm.open('rb') as f:
            index=f.read(48)
        if (int.from_bytes(header[:4],'big') not in (0x377f0682,0x377f0683)
                or int.from_bytes(index[:4],'little')!=3007000 or header[16:24]!=index[32:40]):
            raise ValueError('无法核实 SQLite 辅助文件身份')
    with closing(sqlite3.connect(path.as_uri()+('?mode=ro' if wal.exists() else '?mode=ro&immutable=1'),uri=True)) as db:
        db.execute('begin')
        if db.execute('pragma user_version').fetchone()!=(1,) or db.execute('pragma integrity_check').fetchall()!=[('ok',)]:
            raise ValueError('旧数据库版本未知或损坏')
        tables={}
        for name,kind in db.execute("select name,type from sqlite_master where name not like 'sqlite_%'"):
            if kind!='table' or name not in SCHEMA or [r[1] for r in db.execute(f'pragma table_xinfo({name})')]!=SCHEMA[name].split():
                raise ValueError('未知结构 '+name)
            tables[name]=db.execute(f'select * from {name} order by rowid').fetchall()
        if 'notes' not in tables or len(tables.get('project',[]))!=1:
            raise ValueError('项目结构不完整')
        return tables


def inspect(root,resume=None):
    from .global_fit import projection
    before=stamp(root,OLD)
    tables=read_tables(root)
    pid,created,info=tables['project'][0]
    namespace=uuid.UUID(pid)
    project=dict(storage_version=2,id=pid,created=created,info=st.decode(info),trash=[])
    if not project['info'].get('name'):
        raise ValueError('项目名称缺失')
    for token,raw in tables.get('trash',[]):
        paths=st.decode(raw)
        if uuid.UUID(token).hex!=token:
            raise ValueError('回收站身份异常')
        for a,b in paths.items():
            if b!='.trash/'+token+'/'+a:
                raise ValueError('回收站路径异常')
            st.checked(root,root/a)
            st.checked(root,root/b)
        project['trash'].append(dict(token=token,paths=paths,deleted=None))
    links=dict(tables.get('links',[]))
    notes={os.path.normcase(k):st.decode(v) for k,v in tables['notes']}
    if len(notes)!=len(tables['notes']):
        raise ValueError('元数据路径冲突')
    docs,outputs,source,plans={},{},{},{}
    allowed=(resume or {}).get('targets',{})
    def fail(exc):
        raise exc
    for folder,children,names in root.walk(on_error=fail):
        if folder!=root and OLD in names:
            raise ValueError('请先分离嵌套项目')
        for n in children[:]:
            st.checked(root,folder/n)
            if n in {'.git','.obsidian'} or folder==root and n=='.labcraft':
                children.remove(n)
            elif n=='.labcraft' or n=='PlotPlans' and not resume:
                raise ValueError('混合项目目录 '+str(folder/n))
        for name in names:
            path=st.checked(root,folder/name)
            key=path.relative_to(root).as_posix()
            if key in allowed:
                continue
            if name.lower().endswith('.labmeta.json'):
                raise ValueError('存在未登记的伴随文件 '+key)
            if path.suffix.lower() in EXT:
                if path.is_relative_to(root/'绘图方案') or st.side(path).relative_to(root).as_posix() in outputs:
                    raise ValueError('数据路径冲突 '+key)
                source[key]=stamp(root,key)
                obj=st.dataset(path,links.pop(key,uuid.uuid5(namespace,key).hex),notes.pop(os.path.normcase(key),{}))
                obj['identity']={'migrated_from':key}
                docs[key]=obj
                outputs[st.side(path).relative_to(root).as_posix()]=obj
            elif path.is_relative_to(root/'绘图方案') and path.suffix.lower()=='.json':
                source[key]=stamp(root,key)
                plans[key]=st.decode(path.read_bytes())
    if len(dict(tables.get('links',[])))!=len(tables.get('links',[])):
        raise ValueError('重复链接')
    if notes or links:
        raise ValueError('未匹配的历史路径 '+str(list(notes)+list(links)))
    by_id={o['dataset_id']:o for o in docs.values()}
    runs={k:st.decode(v) for k,v in tables.get('global_runs',[])}
    if len(runs)!=len(tables.get('global_runs',[])):
        raise ValueError('全局记录重复')
    members={}
    for ident,uid,name,raw in tables.get('fit_records',[]):
        fit=st.decode(raw)
        if fit['id']!=ident or fit['name']!=name:
            raise ValueError('拟合身份不一致')
        obj=by_id[uid]
        if 'run' in fit:
            group=fit['run']
            run=runs[group]
            idx=fit['dataset']
            projection(run,run['datasets'][idx])
            members.setdefault(group,[]).append(idx)
            obj['global_runs'][group]=run
        obj['fit_results'].append(fit)
        obj['versions'][ident]=dict(source='legacy-unverified')
    for group,run in runs.items():
        if sorted(members.get(group,[]))!=list(range(len(run['datasets']))):
            raise ValueError('全局拟合关联不完整')
    for uid,x,y,raw in tables.get('snr_records',[]):
        record=st.decode(raw)
        if (record['x'],record['y'])!=(x,y):
            raise ValueError('SNR 列不一致')
        by_id[uid]['snr_results'].append(record)
        by_id[uid]['versions'][f'snr:{x}:{y}']=dict(source='legacy-unverified')
    missing=[]
    for key,recipe in plans.items():
        if recipe['project']!=pid or not isinstance(recipe['cfg'],dict):
            raise ValueError('绘图方案项目不一致 '+key)
        for layer in recipe.get('layers',[]) or [{'id':k} for k in recipe['ids']]:
            k=layer['id']
            ref=recipe.get('links',{}).get(k)
            if not ref:
                raise ValueError('缺少可靠 UID '+key+' '+k)
            uuid.UUID(ref)
            if ref not in by_id:
                if k in docs:
                    raise ValueError('旧引用与现路径冲突 '+k)
                missing.append([key,k,ref])
            elif layer.get('fit') and not layer['fit'].get('id'):
                raise ValueError('拟合快照缺少 ID '+key)
        outputs['PlotPlans/'+key.split('/',1)[1]]=recipe
    from .fit_models import validate as validate_model
    with closing(view(project,docs)) as db:
        probe=Catalog.__new__(Catalog)
        probe.db=db
        for key,obj in docs.items():
            if not obj['fit_results']: continue
            results=probe.fit_records(key)
            if len(results)!=len(obj['fit_results']):
                raise ValueError('拟合无法重新加载 '+key)
            for result in results:
                validate_model(result['values'],result['model'])
                if len(result['values'])!=len(result['errors']) or not all(k in result for k in ('x','y','digest')):
                    raise ValueError('拟合记录不完整 '+key)
    source[OLD]=stamp(root,OLD)
    if source[OLD]!=before or tables!=read_tables(root):
        raise ValueError('旧项目正在变化')
    cleanup=[OLD]+list(plans)
    for suffix in ('-wal','-shm'):
        key=OLD+suffix
        if (root/key).exists():
            if not (root/(OLD+'-wal')).exists():
                raise ValueError('无法确认孤立 SQLite 辅助文件')
            source[key]=stamp(root,key)
            cleanup.append(key)
    targets={k:st.digest(st.encode(v)) for k,v in outputs.items()}
    manifest=dict(id=(resume or {}).get('id',st.uid()),sources=source,targets=targets,
                  mapping={k:o['dataset_id'] for k,o in docs.items()},cleanup=cleanup,
                  project=st.digest(st.encode(project)),missing=missing,
                  counts={**{k:len(v) for k,v in tables.items()},'spectra':len(docs),'plans':len(plans)})
    if resume and manifest!=resume:
        raise ValueError('迁移源或目标已变化，暂停升级')
    return manifest,project,outputs

def verify(root,m,project,outputs):
    docs={}
    for key,obj in outputs.items():
        data=st.checked(root,root/key).read_bytes()
        if st.digest(data)!=m['targets'][key] or st.decode(data)!=obj:
            raise ValueError('迁移核对失败 '+key)
    for key,identity in m['mapping'].items():
        obj=st.validate(st.decode(st.side(root/key).read_bytes()))
        if obj['dataset_id']!=identity or stamp(root,key)!=m['sources'][key]:
            raise ValueError('光谱身份或字节变化 '+key)
        docs[key]=obj
    view(project,docs).close()


def cleanup(root,m,hook):
    control=root/'.labcraft'
    marker=control/'project.json'
    config=st.decode(st.checked(root,marker).read_bytes())
    if config.pop('migration_digest',None)!=st.digest(st.encode(m)):
        raise ValueError('迁移清单与提交标记不匹配')
    if st.digest(st.encode(config))!=m['project']:
        raise ValueError('已提交项目被修改，已暂停清理')
    if not m.get('id') or OLD not in m['cleanup'] or not m['sources'].get(OLD):
        raise ValueError('迁移清单不完整')
    if (root/OLD).exists() and stamp(root,OLD)!=m['sources'][OLD]:
        raise ValueError('旧库身份已改变')
    for key in m['cleanup']:
        path=st.checked(root,root/key)
        if not path.exists():
            continue
        if key not in (OLD,OLD+'-wal',OLD+'-shm'):
            if not key.startswith('绘图方案/') or path.suffix.lower()!='.json' or 'PlotPlans/'+key.split('/',1)[1] not in m['targets']:
                raise ValueError('清理清单路径异常')
        hook('cleanup',path)
        if st.decode(st.checked(root,marker).read_bytes())!=dict(config,migration_digest=st.digest(st.encode(m))):
            raise ValueError('项目配置已变化，停止清理')
        for dest,sha in m['targets'].items():
            if st.digest(st.checked(root,root/dest).read_bytes())!=sha:
                raise ValueError('已提交文件变化，停止清理 '+dest)
        for src in m['mapping']:
            if stamp(root,src)!=m['sources'][src]:
                raise ValueError('光谱变化，停止清理')
        if stamp(root,key)!=m['sources'][key]:
            raise ValueError('旧文件已被替换，停止清理 '+key)
        if key==OLD:
            for other in m['cleanup']:
                if stamp(root,other)!=m['sources'][other]:
                    raise ValueError('源文件变化 '+other)
        path.unlink()
    cat=Catalog(root)
    cat.db.close()
    report=control/'migration_report.json'
    if not report.exists():
        st.atomic(report,dict(time=st.now(),version=2,counts=m['counts'],verified=True,
                              previously_missing=len(m['missing']),cleanup='complete'))
    (control/'migration.json').unlink()


@contextmanager
def deny_legacy_writes(root):
    """Windows read handle denying writers while permitting verified removal."""
    import ctypes
    from ctypes import wintypes
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,
                              ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    api.CreateFileW.restype=wintypes.HANDLE
    api.CloseHandle.argtypes=[wintypes.HANDLE]
    path=st.checked(root,root/OLD)
    if not path.exists():
        yield
        return
    handle=api.CreateFileW(str(path),0x80000000,5,None,3,0,None)
    if handle==ctypes.c_void_p(-1).value:
        raise PermissionError('无法独占旧项目，请先关闭其他程序')
    try:
        yield
    finally:
        api.CloseHandle(handle)


def upgrade(root,hook=lambda phase,path:None,expected=None):
    root=Path(root).resolve()
    with deny_legacy_writes(root):
        _upgrade(root,hook,expected)


def _upgrade(root,hook=lambda phase,path:None,expected=None):
    root=Path(root).resolve()
    control=st.checked(root,root/'.labcraft')
    journal=st.checked(root,control/'migration.json')
    marker=st.checked(root,control/'project.json')
    if control.exists() and not journal.exists():
        raise ValueError('混合或未知项目，未执行清理')
    if not control.exists():
        m,project,outputs=inspect(root)
        if expected: m['id']=expected['id']
        if expected and m!=expected: raise ValueError("预览后项目已变化，请重新确认")
        control.mkdir()
        st.atomic(journal,m)
    with st.lock(control):
        m=st.decode(journal.read_bytes())
        if not marker.exists():
            m,project,outputs=inspect(root,m)
            for key,obj in outputs.items():
                path=st.checked(root,root/key)
                path.parent.mkdir(exist_ok=True,parents=True)
                if not path.exists():
                    st.atomic(path,obj)
                hook('stage',path)
            verify(root,m,project,outputs)
            inspect(root,m)
            hook('verify',root)
            verify(root,m,project,outputs)
            for key,identity in m['sources'].items():
                if stamp(root,key)!=identity:
                    raise ValueError('源文件变化 '+key)
            project['migration_digest']=st.digest(st.encode(m))
            st.atomic(marker,project)
        hook('commit',marker)
    cleanup(root,m,hook)


def prepare(root,parent):
    from PySide6.QtWidgets import QMessageBox
    control=st.checked(root,root/'.labcraft')
    if (control/'migration.json').exists():
        upgrade(root)
        return True
    if not (root/OLD).exists():
        return False
    if control.exists():
        raise ValueError('混合架构缺少迁移清单，未修改')
    m,project,outputs=inspect(root)
    space=shutil.disk_usage(root).free
    if space<sum(len(st.encode(v)) for v in outputs.values())+len(st.encode(project))+len(st.encode(m)) or not os.access(root,os.W_OK):
        raise ValueError('剩余空间或写入权限不足')
    box=QMessageBox(parent)
    try:
        box.setWindowTitle('Storage V2')
        box.setText(ui_message(f"即将升级 {root}\n{m['counts']}\n原缺失引用 {len(m['missing'])}，剩余 {space//1048576} MB，写入预检通过。\n"
                    "保留原始光谱，迁移实验信息、拟合、已保存的信噪比、绘图方案和回收站。"
                    "验证通过后自动删除已替代的旧管理文件，不保留旧版备份。升级后可能无法用旧版打开。"))
        yes=box.addButton(ui_text('升级项目'),QMessageBox.AcceptRole)
        box.setDefaultButton(box.addButton(ui_text('取消'),QMessageBox.RejectRole))
        box.exec()
        if box.clickedButton()!=yes:
            return None
    finally:
        box.deleteLater()
    upgrade(root,expected=m)
    return True
