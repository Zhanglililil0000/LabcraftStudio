"""Pure layout operations. Child order is also the export reading order."""
import math
from uuid import uuid4

MAX_PANELS = 36
MAX_DEPTH = 12


def leaf(key=None):
    return {'panel':key or uuid4().hex}


def split(axis, children, group=None):
    if len(children)==1:
        return children[0]
    node=dict(axis=axis,children=children,weights=[1]*len(children))
    if group:
        node['sync_group']=group
    return node


def walk(node):
    yield node
    for child in node.get('children',[]):
        yield from walk(child)


def keys(node):
    return [n['panel'] for n in walk(node) if 'panel' in n]


def check(node):
    ids=set()
    def visit(n,depth):
        if not isinstance(n,dict) or depth>MAX_DEPTH:
            raise ValueError('布局嵌套过深或节点无效')
        if 'panel' in n:
            key=n['panel']
            if (not isinstance(key,str) or not key or key in ids or 'children' in n
                    or len(ids)>=MAX_PANELS):
                raise ValueError('面板标识重复、无效或数量过多')
            ids.add(key)
            return
        children,weights=n.get('children'),n.get('weights')
        if (n.get('axis') not in ('horizontal','vertical') or not isinstance(children,list)
                or not isinstance(weights,list) or not 2<=len(children)==len(weights)
                or any(type(w) not in (int,float) or not 0<w<=1e12 for w in weights)
                or not math.isfinite(sum(weights))):
            raise ValueError('分隔方向或比例无效')
        for child in children:
            visit(child,depth+1)
    visit(node,0)
    return ids


def grid(rows,columns,keep=()):
    if min(rows,columns)<1 or not len(keep)<=rows*columns<=MAX_PANELS:
        raise ValueError('请保留所有非空面板，最多 36 格')
    order=iter(keep)
    group=uuid4().hex
    return split('vertical',[split('horizontal',[leaf(next(order,None)) for _ in range(columns)],group)
                             for _ in range(rows)])


def parent(root,key):
    for n in walk(root):
        for i,child in enumerate(n.get('children',[])):
            if child.get('panel')==key:
                return n,i
    return None,None


def divide(root,key,axis):
    if len(keys(root))>=MAX_PANELS:
        raise ValueError('最多 36 格')
    node=next(n for n in walk(root) if n.get('panel')==key)
    container,_=parent(root,key)
    extra=leaf()
    original=node.copy()
    node.clear()
    node.update(split(axis,[leaf(key),extra]))
    try:
        check(root)
    except Exception:
        node.clear()
        node.update(original)
        raise
    if container: container.pop('sync_group',None)
    return extra['panel']


def remove(root,key,merge_into=None):
    container,i=parent(root,key)
    if container is None:
        return
    if merge_into:
        j=next((j for j,c in enumerate(container['children']) if c.get('panel')==merge_into),-1)
        if j<0 or abs(j-i)!=1: raise ValueError('仅可合并相邻同级面板')
        container['weights'][j]+=container['weights'][i]
    container.pop('sync_group',None)
    container['children'].pop(i)
    container['weights'].pop(i)
    if len(container['children'])==1:
        child=container['children'][0]
        container.clear()
        container.update(child)


def swap(root,a,b):
    for node in walk(root):
        if node.get('panel') in (a,b):
            node['panel']=b if node['panel']==a else a


def rectangles(node,x,y,width,height,gap):
    if min(width,height)<=0: raise ValueError('页面太小或间距过大')
    if 'panel' in node:
        yield node['panel'],(x,y,width,height)
        return
    horizontal=node['axis']=='horizontal'
    weights=node['weights']
    space=(width if horizontal else height)-gap*(len(weights)-1)
    start=0
    for child,w in zip(node['children'],weights):
        size=space*w/sum(weights)
        bounds=(x+start,y,size,height) if horizontal else (x,y+start,width,size)
        yield from rectangles(child,*bounds,gap)
        start+=size+gap
