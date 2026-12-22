"""Test saved fit projections independently of the Igor parser and plot widgets."""
from unittest import TestCase,main
from types import SimpleNamespace
import json
import numpy as np
from labcraft import custom_fit as cf, fit_models as fm, parameter_data as pd, global_fit


class Projections(TestCase):
    def setUp(self):
        self.cat=SimpleNamespace(files={'a':dict(dataset_id='uid',meta='{}')})

    def entry(self,i,values,model=fm.MODEL,**kwargs):
        rec=dict(id=str(i),x=0,y=i,name='r',**cf.snapshot(model),values=values,**kwargs)
        return pd.schema(rec),pd.make_row(self.cat,'a',rec)

    def test_global(self):
        run=dict(datasets=[dict(refs=[0,1,2,3,4]),dict(refs=[0,1,5,6,7])],
                 params=[dict(value=v,error=0,held=j>=5,wave='root:ssp',index=j)
                         for j,v in enumerate([0,0,.35,2850,3,0,0,0])])
        entries=[]
        for i,ds in enumerate(run['datasets']):
            entries.append(self.entry(i+1,run='abc',dataset=i,waves=['root:ssp','root:ppp'],
                                      **global_fit.projection(run,ds)))
        data=pd.make_set('global',entries)
        self.assertEqual(pd.groups(data,'meta.pol'),['SSP','PPP'])
        self.assertEqual(data['rows'][1]['shared'][0],'root:ssp K0')
        m=dict(group='',xkey='index',ykey='p.1.A')
        self.assertEqual(pd.series(data,m)[0][1,1],0)
        self.assertTrue(np.isnan(pd.series(data,dict(m,ykey='p.1.ω'))[0][1,1]))
        self.assertEqual(pd.axis_unit(data,'p.1.Γ'),'cm⁻¹')
        with self.assertRaises(ValueError): pd.make_set('duplicate',[entries[0]]*2)

    def test_custom(self):
        formula=cf.Formula('Linear','single',('a','b'),(),'a*x+b','')
        other=cf.Formula('Linear','single',('a','b'),(),'a*x-b','')
        entry=self.entry(1,[1,2],formula)
        data=pd.make_set('line',[entry])
        pd.validate(json.loads(json.dumps(data)))
        self.assertEqual(pd.fields(data),{'c.0':'a','c.1':'b'})
        with self.assertRaises(ValueError): pd.make_set('line',[entry,self.entry(2,[1,2],other)])
        archive=self.entry(1,[0,2,3],cf.ARCHIVE,function_name='f')
        self.assertEqual(list(pd.fields(pd.make_set('k',[archive])).values()),['K0','K1','K2'])
        with self.assertRaises(ValueError):
            pd.make_set('k',[archive,self.entry(2,[0,2],cf.ARCHIVE,function_name='f')])

    def test_alignment_and_units(self):
        a=self.entry(1,[0,0,1,2900,2])
        b=self.entry(2,[0,0,3,2860,2,4,2900,3])
        a[1].update(manual='1e-2 M',mapping={'1':0,'2':1})
        b[1].update(manual='10 mM')
        data=pd.make_set('unit',[a,b])
        self.assertTrue(pd.alignment_warning(data))
        with self.assertRaises(ValueError): pd.axis_unit(data,'manual')
        m=dict(xkey='index',ykey='p.2.ω',group='')
        self.assertEqual(list(pd.series(data,m)[0][:,1]),[2900,2900])
        self.assertIsNone(pd.number('1 to 2')[0])
        self.assertEqual(pd.number('1e-2 M'),(.01,'M'))
        with self.assertRaises(ValueError):
            pd.series(pd.make_set('e',[self.entry(1,[-1,0,1,2900,2])]),dict(m,error='c.0'))


if __name__=='__main__': main()
