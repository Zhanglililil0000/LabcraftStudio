"""Read-only fit projections and copy-on-write data for parameter comparisons."""
from collections import Counter
import math
import re
import numpy as np

from . import fit_models as fm
from . import custom_fit as cf
from .catalog import parse_meta

NUMBER=re.compile(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)\s*([^\d\s]+)?')
MARKERS={'o':'●','s':'■','t1':'▲','t':'▼','d':'◆'}
MODES=('points','line','both')
INFO={'index':'序号','file':'文件名','record':'记录名称','wave':'数据集','column':'Y 列',
      'manual':'自填 X','status':'来源状态'}


class Snapshot(dict):
    """Replaced as a whole on edit. History can share the read-only rows."""
    def __deepcopy__(self,memo):
        return self


def schema(record):
    model=cf.restore(record)
    result=dict(model=record['model'],name=cf.name_of(model))
    if isinstance(model,cf.Formula):
        return dict(result,definition=model.definition(),common=list(model.common),repeat=list(model.repeat))
    if model==cf.ARCHIVE:
        return dict(result,name=record.get('function_name',''),common=[],repeat=[])
    fm.stride(model)
    repeat=['A','ω','Γ']
    if model==fm.CHARGED: repeat.append('φ')
    if model in fm.TITLES: repeat.append('σ')
    return dict(result,common=['NR_Re','NR_Im'],repeat=repeat)


def make_row(cat,key,record):
    file=cat.files[key]
    meta=parse_meta(file['meta'])
    wave=record['waves'][record['dataset']] if 'run' in record else ''
    if wave:
        pol=wave.split(':')[-1].upper()
        if len(pol)==3 and set(pol)<=set('SP'): meta['pol']=pol
    values=record['values']
    row=dict(uid=file['dataset_id'],fit=record['id'],file=key,record=record['name'],
             wave=wave,run=record.get('run'),dataset=record.get('dataset'),
             column=record['y']+1,x=record['x'],digest=record.get('digest'),
             error_kind=record.get('error_kind'),meta=meta,values=values,included=True)
    for k in ('errors','held','shared'):
        row[k]=record.get(k) or [None]*len(values)
    return row


def make_set(name,entries):
    if not entries: raise ValueError('请选择拟合记录')
    spec=entries[0][0]
    if any(s!=spec for s,_ in entries):
        raise ValueError('请选择同一模型、同一参数定义的记录')
    data=Snapshot(name=name,schema=spec,rows=[row for _,row in entries])
    if spec['model']==cf.ARCHIVE and len({len(r['values']) for r in data['rows']})>1:
        raise ValueError('参数列长度不一致')
    validate(data)
    return data


def identity(row):
    return row['uid'],row['fit']


def refresh(cat,data):
    paths={v['dataset_id']:k for k,v in cat.files.items()}
    records={}
    rows=[]
    changes=[]
    for old in data['rows']:
        path=paths.get(old['uid'])
        if path and path not in records:
            records[path]={r['id']:r for r in cat.fit_records(path)}
        record=records.get(path,{}).get(old['fit'])
        updated=dict(old)
        if not record:
            updated['status']='missing'
        elif schema(record)!=data['schema'] or len(record['values'])!=len(old['values']):
            updated['status']='incompatible'
        else:
            updated.pop('status',None)
            updated.update(make_row(cat,path,record))
            updated['included']=old['included']
        if updated!=old:
            changes.append((old,updated))
        rows.append(updated)
    return Snapshot(data,rows=rows),changes


def peaks(spec,row):
    width=len(spec['repeat'])
    return (len(row['values'])-len(spec['common']))//width if width else 0


def fields(data):
    spec=data['schema']
    if spec['model']==cf.ARCHIVE:
        return {f'k.{i}':f'K{i}' for i in range(max(len(r['values']) for r in data['rows']))}
    out={f'c.{i}':v for i,v in enumerate(spec['common'])}
    count=max(peaks(spec,r) for r in data['rows'])
    for n in range(1,count+1):
        for key in spec['repeat']:
            out[f'p.{n}.{key}']=f'{key}{n}' if spec['model']!=cf.CUSTOM else f'{key}[{n}]'
    return out


def alignment_warning(data):
    spec=data['schema']
    rows=data['rows']
    counts={peaks(spec,r) for r in rows}
    if len(counts)>1: return '峰数不同，请核对峰序'
    if spec['model'] in fm.SOURCES:
        for n in range(1,max(counts)+1):
            points=[(value(spec,r,f'p.{n}.ω',i,plot=True),value(spec,r,f'p.{n}.Γ',i,plot=True))
                    for i,r in enumerate(rows)]
            active=[(x,w) for x,w in points if x is not None]
            if active:
                centers,widths=zip(*active)
                if max(centers)-min(centers)>2*max(widths): return '峰位差异较大，请核对峰序'


def slot(spec,row,key):
    parts=key.split('.')
    if parts[0]=='p':
        n=row.get('mapping',{}).get(parts[1],int(parts[1]))
        if not n or n>peaks(spec,row): return None
        return len(spec['common'])+(n-1)*len(spec['repeat'])+spec['repeat'].index(parts[2])
    if parts[0] in ('k','c'):
        i=int(parts[1])
        if i<len(row['values']): return i


def value(spec,row,key,index,*,plot=False):
    if key=='index': return index+1
    if key.startswith('meta.'): return row['meta'].get(key[5:])
    if key in INFO: return row.get(key)
    key,_,part=key.partition(':')
    j=slot(spec,row,key)
    if j is None: return None
    if plot and key.startswith('p.') and spec['model'] in fm.SOURCES:
        amp=2+((j-2)//len(spec['repeat']))*len(spec['repeat'])
        if j!=amp and row['values'][amp]==0 and row['held'][amp]: return None
    return row[part or 'values'][j]


def number(v):
    if type(v) in (float,int): return float(v),''
    match=NUMBER.fullmatch(str(v).strip())
    if match and math.isfinite(float(match[1])): return float(match[1]),match[2] or ''
    return None,''


def groups(data,field):
    if not field: return ['']
    return list(dict.fromkeys(str(value(data['schema'],r,field,i) or '—')
                             for i,r in enumerate(data['rows']) if r['included']))


def series(data,mapping):
    """Preserve gaps, duplicate X and stable source indices. All axes use raw units."""
    spec=data['schema']
    points=[]
    counts=Counter()
    units=set()
    for i,row in enumerate(data['rows']):
        if not row['included']: continue
        def read(key):
            return value(spec,row,key,i,plot=True)
        if mapping['group'] and str(read(mapping['group']) or '—')!=mapping['group_value']: continue
        x,unit=number(read(mapping['xkey']))
        if x is None:
            counts['X 缺失或非数值']+=1
            continue
        units.add(unit)
        y=read(mapping['ykey'])
        if y is None: counts['Y 缺失或峰缺席']+=1
        error=read(mapping['error']) if mapping.get('error') else None
        if error is not None and error<0: raise ValueError('误差不能为负')
        points.append((x,y,error,i))
    if len(units)>1: raise ValueError('X 单位不一致，请统一单位或选择自填 X')
    if mapping.get('sort',True): points.sort(key=lambda p:p[0])
    a=np.asarray(points,dtype=float).reshape(-1,4)
    return a,next(iter(units),''),counts


def validate(data):
    spec=data['schema']
    if not isinstance(data['name'],str) or not data['name'] or not isinstance(data['rows'],list) or not data['rows']:
        raise ValueError('参数快照无效')
    model=cf.restore(spec)
    if schema(dict(spec,function_name=spec['name']))!=spec: raise ValueError('参数结构无效')
    seen=set()
    for row in data['rows']:
        if (not all(isinstance(row[k],str) for k in ('uid','fit','file','record','wave'))
                or not isinstance(row['meta'],dict) or not isinstance(row['included'],bool)
                or identity(row) in seen):
            raise ValueError('参数记录缺失或重复')
        seen.add(identity(row))
        n=len(row['values'])
        if not n or any(not isinstance(row[k],list) or len(row[k])!=n for k in ('values','errors','held','shared')):
            raise ValueError('参数列长度不一致')
        if (any(type(v) not in (float,int) or not math.isfinite(v) for v in row['values'])
                or any(v is not None and (type(v) not in (float,int) or not math.isfinite(v) or v<0) for v in row['errors'])
                or any(v is not None and type(v)!=bool for v in row['held'])
                or any(v is not None and not isinstance(v,str) for v in row['shared'])):
            raise ValueError('参数值或误差无效')
        fm.validate(row['values'],model,held=row['held'])
        if (type(row['column'])!=int or type(row['x'])!=int or
                row.get('status') not in (None,'missing','incompatible') or
                not isinstance(row.get('error_kind') or '',str)):
            raise ValueError('参数记录无效')
        if not isinstance(row.get('mapping',{}),dict) or any(type(v)!=int or not 0<=v<=peaks(spec,row)
                 for v in row.get('mapping',{}).values()):
            raise ValueError('峰映射无效')
        mapped=[v for v in row.get('mapping',{}).values() if v]
        if len(mapped)!=len(set(mapped)): raise ValueError('峰映射无效')
        if 'manual' in row and number(row['manual'])[0] is None: raise ValueError('自填 X 无效')


def parameter(layer):
    return layer.get('source')=='parameters'


def referenced(panels):
    keys=set()
    for spec in panels.values():
        if spec['type']=='parameter_table': keys.add(spec['set_id'])
        if spec['type']=='plot':
            keys.update(l['set_id'] for l in spec['plot']['layers'] if parameter(l))
    return keys


def intrinsic_unit(data,key):
    if data['schema']['model'] in fm.SOURCES and key.startswith('p.'):
        return {'ω':'cm⁻¹','Γ':'cm⁻¹','σ':'cm⁻¹','φ':'°'}.get(key.split('.')[-1],'')
    return ''


def axis_unit(data,xkey):
    if intrinsic_unit(data,xkey): return intrinsic_unit(data,xkey)
    units=set()
    for i,r in enumerate(data['rows']):
        if r['included']:
            x,unit=number(value(data['schema'],r,xkey,i,plot=True))
            if x is not None: units.add(unit)
    if len(units)>1: raise ValueError('X 单位不一致，请统一单位或选择自填 X')
    return next(iter(units),None)


def validate_mapping(data,m):
    cols=fields(data)
    from .legend import FIELDS
    metadata={'meta.'+k for k in FIELDS}
    if (m['xkey'] not in metadata|set(cols)|{'manual','index','column'}
            or m['ykey'] not in cols or m['group'] not in metadata|{'','file','record','wave'}
            or not isinstance(m['group_value'],str)
            or m.get('error') and m['error'] not in set(cols)|{k+':errors' for k in cols}
            or not isinstance(m['unit'],str) or not isinstance(m['error'],str)
            or any(type(m[k])!=bool for k in ('sort','filled'))
            or m['mode'] not in MODES or m['marker'] not in MARKERS
            or type(m['size']) not in (int,float) or not 1<=m['size']<=40):
        raise ValueError('参数图层映射无效')
    if axis_unit(data,m['xkey']) not in (None,m['unit']): raise ValueError('X 轴不兼容，请另开面板')
    series(data,m)
