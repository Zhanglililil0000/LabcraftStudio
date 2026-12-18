"""Workspace version 1 is independent of the Storage V2 project format."""
from copy import deepcopy
import math
from . import workspace as ws
from .assets import kind,resolve


def encode(host):
    state=host.board.state()
    for spec in state['panels'].values():
        if spec['type']=='plot':
            plot=spec['plot']
            ids=[l['id'] for l in plot['layers']]
            plot.update(ids=ids,links=host.cat.identities(ids))
    return {**state['extra'],'workspace_version':1,'project':host.cat.uid,
            'layout':state['layout'],'active_panel':state['active_panel'],'panels':state['panels']}


def validate_view(spec):
    view=spec.get('view',{})
    if not isinstance(view,dict): raise ValueError('视图格式不正确')
    if spec['type']=='image':
        zoom=view.get('zoom',1)
        center=view.get('center',[.5,.5])
        if (view.get('mode','fit') not in ('fit','manual','original')
                or not isinstance(center,list) or len(center)!=2
                or any(type(v) not in (int,float) or not 0<=v<=1 for v in center)
                or type(zoom) not in (float,int) or not 0<zoom<=10000):
            raise ValueError('图片视图无效')
    elif (view.get('mode','preview') not in ('preview','edit','split')
          or any(type(view.get(k,0))!=int or not 0<=view.get(k,0)<2**31 for k in ('scroll','cursor'))):
        raise ValueError('笔记视图无效')


def decode(host,recipe):
    if type(recipe.get('workspace_version'))!=int or recipe['workspace_version']!=1:
        raise ValueError('不支持此工作区版本，请使用对应版本打开')
    ids=ws.check(recipe['layout'])
    panels=deepcopy(recipe['panels'])
    if not isinstance(panels,dict) or ids!=set(panels) or recipe['active_panel'] not in ids:
        raise ValueError('布局与面板不一致')
    total=0
    for spec in panels.values():
        category=spec['type']
        if category=='plot':
            plot=spec['plot']
            cfg,layers=host.recipe_content(plot)
            if (not isinstance(cfg.get('legend_fields',[]),list) or
                    not isinstance(cfg.get('legend_header',''),str) or
                    not isinstance(cfg.get('fonts',{}),dict) or
                    any(type(v) not in (int,float) or not 1<=v<=200 for v in cfg.get('fonts',{}).values())):
                raise ValueError('图例或字体配置无效')
            total+=len(layers)
            if len(layers)>host.max_layers or total>1000:
                raise ValueError('图层数量超过上限')
            for l in layers:
                if not all(k in l for k in ('id','color','visible','x','y','width','style','scale','offset')):
                    raise ValueError('图层字段缺失')
                if (not isinstance(l['id'],str) or not isinstance(l['color'],str)
                        or not isinstance(l.get('name',''),str)
                        or any(type(l[k])!=int or not 0<=l[k]<2**31 for k in ('x','y'))
                        or any(type(l[k]) not in (int,float) or not math.isfinite(l[k])
                               for k in ('scale','offset','width'))):
                    raise ValueError('图层列无效')
            for name,value in cfg.items():
                if name in ('title','x','xu','y','yu','y2','y2u','xr','yr','y2r','mode') and not isinstance(value,str):
                    raise ValueError('坐标轴设置无效')
            if not isinstance(cfg.get('guides'),list) or type(plot.get('index',0))!=int:
                raise ValueError('绘图配置无效')
            if not -1<=plot.get('index',0)<=len(layers): raise ValueError('图层选择无效')
            plot.update(cfg=cfg,layers=layers)
        elif category in ('image','markdown'):
            if kind(spec['path'])!=category: raise ValueError('素材类型不一致')
            resolve(host.cat.root,spec['path'])
            validate_view(spec)
        elif category!='empty':
            raise ValueError('未知面板类型')
    extra={k:v for k,v in recipe.items() if k not in
           ('workspace_version','project','active_panel','layout','panels')}
    return dict(layout=recipe['layout'],active_panel=recipe['active_panel'],
                panels=panels,extended=True,extra=extra)


def comparable(state):
    data=deepcopy(state)
    data.pop('active_panel',None)
    for spec in data['panels'].values():
        if spec['type']=='plot':
            for k in ('index','ids','links'): spec['plot'].pop(k,None)
        elif spec['type']=='markdown':
            for k in ('cursor','scroll'): spec.get('view',{}).pop(k,None)
    return data
