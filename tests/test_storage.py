import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from labcraft import migration as m, storage as st
from labcraft.catalog import Catalog
from labcraft.recycle import records


class Storage(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir='.')
        self.addCleanup(tmp.cleanup)
        self.root=r=Path(tmp.name).resolve()
        self.path=a=r/'水.6.csv'
        a.write_bytes(b'x,y\n1,2\n3,4')
        self.uid=st.uid()
        self.project=st.uid()
        self.fit=dict(id=st.uid(),name='f',errors=[None,0.0000123456,0,0,0],held=[True,False,None,None,None],
                      values=[0,1,2,3,4],model='sfg_lor@1',x=0,y=1,digest='external',unknown={'test':False})
        self.meta=dict(sample='H₂O',pol='ssp',custom=[0,None,''])
        self.snr=dict(x=0,y=1,method='baseline',signal=[1,3],value=12.34)

    def legacy(self,wal=False):
        db=sqlite3.connect(self.root/m.OLD)
        if wal:
            db.execute('pragma journal_mode=wal')
        db.execute('pragma user_version=1')
        for table,fields in m.SCHEMA.items():
            db.execute(f"create table {table}({','.join(fields.split())})")
        db.execute('insert into project values(?,?,?)',(self.project,'2026','{"name":"A"}'))
        db.execute('insert into notes values(?,?)',(os.path.normcase(self.path.name),json.dumps(self.meta)))
        db.execute('insert into links values(?,?)',(self.path.name,self.uid))
        db.execute('insert into fit_records values(?,?,?,?)',(self.fit['id'],self.uid,'f',json.dumps(self.fit)))
        db.execute('insert into snr_records values(?,?,?,?)',(self.uid,0,1,json.dumps(self.snr)))
        token=st.uid()
        key=f'.trash/{token}/old.csv'
        (self.root/key).parent.mkdir(parents=True)
        (self.root/key).write_bytes(b'0,0')
        db.execute('insert into trash values(?,?)',(token,json.dumps({'old.csv':key})))
        db.commit()
        plan=self.root/'绘图方案'/'方案.json'
        plan.parent.mkdir()
        st.atomic(plan,dict(project=self.project,cfg=dict(title='plot',guides=[1]),
                            layers=[dict(id='prev.csv',fit=self.fit,axis='right',residual=True)],
                            links={'prev.csv':self.uid}))
        if wal:
            return db
        db.close()

    def test_validate(self):
        obj=st.dataset(self.path)
        for key in obj:
            incomplete=obj.copy()
            del incomplete[key]
            with self.subTest(key=key),self.assertRaises(ValueError):
                st.validate(incomplete)
        for fit in (None,[],{}):
            with self.assertRaisesRegex(ValueError,'拟合记录'):
                st.validate(dict(obj,fit_results=[fit]))

    def test_scan_errors(self):
        note=self.root/'a.md'
        other=self.root/'other.csv'
        for path in (note,other): path.write_bytes(b'1,2')
        cat=Catalog(self.root,{'name':'test'})
        self.addCleanup(lambda:cat.db.close())
        cat.save_snr(self.path.name,self.snr)
        original=Path.stat
        def stat(path,**kwargs):
            if path in (note,other): raise PermissionError('stat failed')
            return original(path,**kwargs)
        with patch.object(Path,'stat',stat),patch.object(st,'integrity',side_effect=OSError('read failed')):
            cat.scan()
        self.assertIn(self.path.name,cat.docs)
        self.assertNotIn(other.name,cat.files)
        self.assertNotIn(note.name,cat.assets)
        self.assertEqual(sum('stat failed' in e for e in cat.errors),2)
        self.assertTrue(any('read failed' in e for e in cat.errors))
        with patch.object(Path,'replace',side_effect=PermissionError('locked')):
            cat.scan()
        self.assertTrue(any('索引未更新' in e for e in cat.errors))
        self.assertFalse(list(cat.control.glob('*.tmp')))
        self.assertIn(other.name,cat.docs)
        self.assertIn(note.name,cat.assets)

    def test_publish_rollback(self):
        paths=[self.path,self.root/'b.csv',self.root/'c.csv']
        for path in paths[1:]: path.write_bytes(b'0,0')
        cat=Catalog(self.root,{'name':'test'})
        self.addCleanup(lambda:cat.db.close())
        before=cat.raw.copy()
        atomic=st.atomic
        def write(path,obj,previous):
            if path==st.side(paths[2]): raise OSError('publish')
            if path==st.side(paths[0]) and not obj['metadata']: raise OSError('rollback')
            return atomic(path,obj,previous)
        with patch.object(st,'atomic',write),self.assertRaisesRegex(OSError,'publish') as err:
            cat.publish({p.name:dict(cat.docs[p.name],metadata=self.meta) for p in paths})
        self.assertIn('rollback',err.exception.__notes__[0])
        self.assertEqual(st.side(paths[1]).read_bytes(),before[paths[1].name])

    def test_missing_run(self):
        cat=Catalog(self.root,{'name':'test'})
        self.addCleanup(lambda:cat.db.close())
        before=st.side(self.path).read_bytes()
        with self.assertRaisesRegex(ValueError,'缺少全局拟合定义 missing'):
            cat.save_fit(self.path.name,dict(self.fit,run='missing'))
        self.assertEqual(st.side(self.path).read_bytes(),before)

    def test_folder_batch(self):
        a,b,dest=[self.root/name for name in ('空目录','实验','归档')]
        for p in (a,b,dest,dest/b.name): p.mkdir()
        (b/'说明.md').write_bytes(b'notes')
        cat=Catalog(self.root,{'name':'test'})
        self.addCleanup(lambda:cat.db.close())
        with self.assertRaises(FileExistsError):
            cat.move_items([a,self.path,b],dest)
        self.assertTrue(a.is_dir() and self.path.exists() and b.exists())
        (dest/b.name).rmdir()
        cat.scan()
        cat.move_items([a,self.path,b],dest)
        cat.scan()
        self.assertIn(dest/a.name,cat.dirs)
        self.assertEqual((dest/b.name/'说明.md').read_bytes(),b'notes')
        self.assertIn('归档/'+self.path.name,cat.docs)

    def test_upgrade(self):
        self.legacy()
        before=self.path.read_bytes()
        m.inspect(self.root)
        self.assertFalse((self.root/'.labcraft').exists())
        m.upgrade(self.root)
        self.assertEqual(before,self.path.read_bytes())
        self.assertFalse((self.root/m.OLD).exists())
        c=Catalog(self.root)
        self.assertEqual(len(records(c)),1)
        plan=st.decode((c.recipes/'方案.json').read_bytes())
        self.assertEqual(plan['layers'][0]['fit'],self.fit)
        c.db.close()
        dest=self.root/'目录'
        dest.mkdir()
        for f in (self.path,st.side(self.path)):
            f.rename(dest/f.name)
        dest.rename(self.root/'新目录')
        self.path.write_bytes(b'3,4')
        (c.control/'index.sqlite').unlink()
        c=Catalog(self.root)
        k=c.recipe_paths(plan['links'])['prev.csv']
        self.assertEqual(k,'新目录/'+self.path.name)
        self.assertEqual(c.fit_records(k),[self.fit])
        self.assertEqual(c.snr_records(k),[self.snr])
        self.assertEqual(c.docs[k]['metadata'],self.meta)
        c.db.close()

    def interrupt(self,when):
        self.legacy()
        def hook(phase,path):
            if phase==when:
                raise RuntimeError()
        with self.assertRaises(RuntimeError):
            m.upgrade(self.root,hook)
        m.upgrade(self.root)
        self.assertFalse((self.root/m.OLD).exists())

    def test_staging(self): self.interrupt('stage')
    def test_commit(self): self.interrupt('commit')
    def test_cleanup(self): self.interrupt('cleanup')

    def test_corrupt(self):
        self.legacy()
        def hook(phase,path):
            if phase=='verify':
                st.side(self.path).write_bytes(b'bad')
        with self.assertRaises(ValueError):
            m.upgrade(self.root,hook)
        self.assertTrue((self.root/m.OLD).exists())

    def test_swap(self):
        self.legacy()
        def hook(phase,path):
            if phase=='cleanup':
                path.rename(path.with_suffix('.original'))
                path.write_bytes(b'user')
        with self.assertRaises(ValueError):
            m.upgrade(self.root,hook)
        self.assertTrue((self.root/m.OLD).exists())

    def test_wal(self):
        db=self.legacy(True)
        try:
            self.assertEqual(m.inspect(self.root)[0]['counts']['snr_records'],1)
        finally:
            db.close()
        m.upgrade(self.root)

    def test_conflict(self):
        c=Catalog(self.root,{'name':'A'})
        k=self.path.name
        other=Catalog(self.root)
        c.update([c.files[k]],self.meta)
        with self.assertRaises(ValueError):
            other.update([other.files[k]],{'sample':'bad'})
        other.db.close()
        a=self.root/'copy.csv'
        c.duplicate(k,a)
        c.scan()
        self.assertNotEqual(c.docs[k]['dataset_id'],c.docs[a.name]['dataset_id'])
        shutil.copyfile(st.side(self.path),st.side(a))
        c.scan()
        self.assertEqual(len(c.conflicts),1)
        self.assertNotIn(k,c.docs)
        st.side(a).write_bytes(b'bad')
        c.scan()
        self.assertIn(k,c.docs)
        self.assertEqual(st.side(a).read_bytes(),b'bad')
        c.db.close()

    def test_pair(self):
        c=Catalog(self.root,{'name':'A'})
        rename=Path.rename
        def fail(path,target):
            if path==st.side(self.path):
                raise PermissionError()
            return rename(path,target)
        with patch.object(Path,'rename',fail),self.assertRaises(PermissionError):
            c.manage([self.path],name='new')
        self.assertTrue(self.path.exists() and st.side(self.path).exists())
        c.manage([self.path])
        c.scan()
        self.assertEqual(len(records(c)),1)
        c.manage(restore=True)
        self.assertTrue(self.path.exists() and st.side(self.path).exists())
        c.db.close()

    def test_cancel(self):
        self.legacy()
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('PySide6.QtWidgets.QMessageBox') as box:
            box.return_value.clickedButton.return_value=None
            self.assertIsNone(m.prepare(self.root,None))
            box.return_value.deleteLater.assert_called_once()
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_live_writer(self):
        self.legacy()
        db=sqlite3.connect(self.root/m.OLD)
        try:
            db.execute('begin immediate')
            with self.assertRaises(PermissionError):
                m.upgrade(self.root)
        finally:
            db.close()
        self.assertFalse((self.root/'.labcraft').exists())

    def test_unknown_schema(self):
        self.legacy()
        db=sqlite3.connect(self.root/m.OLD)
        db.execute('create table private(value)')
        db.close()
        with self.assertRaises(ValueError):
            m.upgrade(self.root)
        self.assertTrue((self.root/m.OLD).exists())

    def test_stale_cleanup(self):
        self.legacy()
        def stop(phase,path):
            if phase=='commit':
                raise OSError()
        with self.assertRaises(OSError):
            m.upgrade(self.root,stop)
        side=st.side(self.path)
        side.write_bytes(b'new user edit')
        with self.assertRaises(ValueError):
            m.upgrade(self.root)
        self.assertEqual(side.read_bytes(),b'new user edit')
        self.assertTrue((self.root/m.OLD).exists())

    def test_unpaired_and_future(self):
        c=Catalog(self.root,{'name':'new'})
        old=st.side(self.path)
        moved=self.root/'renamed.csv'
        self.path.rename(moved)
        c.scan()
        self.assertNotIn(moved.name,c.docs)
        self.assertFalse(st.side(moved).exists())
        obj=st.decode(old.read_bytes())
        obj['schema_version']=999
        old.rename(st.side(moved))
        st.side(moved).write_bytes(st.encode(obj))
        c.scan()
        self.assertNotIn(moved.name,c.docs)
        self.assertEqual(st.side(moved).read_bytes(),st.encode(obj))
        c.db.close()

    def test_cross_project(self):
        c=Catalog(self.root,{'name':'source'})
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            root=Path(tmp).resolve()
            other=Catalog(root,{'name':'destination'})
            c.duplicate(self.path.name,root/self.path.name,False)
            other.scan()
            self.assertEqual(other.docs,c.docs)
            other.db.close()
        c.db.close()

    def test_missing_reference(self):
        c=Catalog(self.root,{'name':'A'})
        links=c.identities([self.path.name])
        c.manage([self.path])
        self.path.write_bytes(b'0,1')
        c.register(self.path)
        c.scan()
        self.assertTrue(c.recipe_paths(links)[self.path.name].startswith('Missing Dataset/'))
        c.db.close()

    def test_unknown_fields(self):
        c=Catalog(self.root,{'name':'A'})
        side=st.side(self.path)
        obj=st.decode(side.read_bytes())
        obj['future']={'n':0,'v':None}
        side.write_bytes(st.encode(obj))
        c.scan()
        c.update([c.files[self.path.name]],self.meta)
        self.assertEqual(st.decode(side.read_bytes())['future'],obj['future'])
        c.db.close()

    def test_user_file(self):
        self.legacy()
        unknown=self.root/'project.labcraft-shm'
        unknown.write_bytes(b'user')
        with self.assertRaises(ValueError):
            m.upgrade(self.root)
        self.assertEqual(unknown.read_bytes(),b'user')

    def test_versions(self):
        a=st.integrity(self.path,{})
        self.path.write_bytes(b'1.00,2\r\n3,4')
        b=st.integrity(self.path,{})
        self.assertEqual(a['numeric'],b['numeric'])
        self.assertNotEqual(a['sha256'],b['sha256'])
        self.assertNotEqual(a['numeric'],st.integrity(self.path,{'excitation':532})['numeric'])


if __name__=='__main__':
    unittest.main(verbosity=2)
