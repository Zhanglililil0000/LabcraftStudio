import numpy as np
from .spectra import read
from matplotlib.figure import Figure

defaults=dict(title='',mode='叠加',x='Wavenumber',xu='cm⁻¹',y='Intensity',yu='a.u.',xr='',yr='',y2='Intensity',y2u='a.u.',y2r='',
              color='#006eaa,#d45416,#008373,#8246ad,#b02d55,#956313',width='1.6',style='-',scale='1',offset='0')

def axis(cfg,k):
    return cfg[k]+(' ('+cfg[k+'u']+')' if cfg[k+'u'] else '')

def limits(cfg,k):
    if cfg[k+'r']:
        lo,hi=map(float,cfg[k+'r'].split(','))
        if not lo<hi: raise ValueError('范围需要下限小于上限')
        return lo,hi

def curves(paths,cfg):
    for i,(name,a,layer) in enumerate(paths):
        xx,yy=a[:,layer['x']],a[:,layer['y']]
        yy=yy*float(cfg['scale'])+float(cfg['offset'])
        yy=yy*float(layer['scale'])+float(layer['offset'])
        yield name,xx,yy,layer['color'],layer['style'],layer['width'],layer.get('side','left')

def shared_bounds(data,cfg,vertical):
    # Resolve the shared scale once for both the canvas and export.
    spans=[]
    for row in data:
        key='x' if vertical else ('y2' if row[-1]=='right' else 'y')
        bounds=limits(cfg,key)
        if not bounds:
            values=row[1 if vertical else 2]
            valid=values[np.isfinite(values)]
            if not valid.size: continue
            lo,hi=float(valid.min()),float(valid.max())
            margin=.04*(hi-lo) or .04*max(abs(lo),1)
            bounds=lo-margin,hi+margin
        spans.append(bounds)
    if spans: return min(v[0] for v in spans),max(v[1] for v in spans)
    return 0.,1.


def common_label(data,cfg):
    return ' / '.join(dict.fromkeys(axis(cfg,'y2' if r[-1]=='right' else 'y') for r in data))


def export(path,data,cfg):
    n=1 if cfg['mode']=='叠加' else len(data)
    from matplotlib import rc_context
    with rc_context({'font.family':['DejaVu Sans','Microsoft YaHei']}):
        return render(path,data,cfg,n)

def render(path,data,cfg,n):
    vertical=cfg['mode']=='上下并排'
    horizontal=cfg['mode']=='左右并排'
    fig=Figure(figsize=(7 if vertical else max(7,n*4),max(4.8,n*2.6) if vertical else 4.8))
    title=cfg.get('title','').strip()
    if title: fig.suptitle(title,fontsize=14,fontweight='bold',parse_math=False)
    if n==1: fig.set_layout_engine('constrained')
    else: fig.subplots_adjust(hspace=0,wspace=0,left=.95/fig.get_figwidth(),right=.975,
                              bottom=.78/fig.get_figheight(),top=1-.54/fig.get_figheight() if title else .965)
    axes=fig.subplots(n if vertical else 1,1 if vertical else n,sharex=vertical,
                      sharey=horizontal,squeeze=False).ravel()
    shared=shared_bounds(data,cfg,vertical) if vertical or horizontal else None
    for i,ax in enumerate(axes):
        group=data[i::n]
        sides={v[-1] for v in group}
        right=ax.twinx() if len(sides)>1 else ax
        if sides=={'right'} and not horizontal:
            ax.yaxis.tick_right()
            ax.yaxis.set_label_position('right')
        if not vertical or i==n-1: ax.set_xlabel(axis(cfg,'x'))
        else: ax.tick_params(axis='x',bottom=False,labelbottom=False)
        if vertical: ax.set_xlim(*shared)
        elif limits(cfg,'x'): ax.set_xlim(*limits(cfg,'x'))
        if horizontal:
            ax.set_ylim(*shared)
            if not i: ax.set_ylabel(common_label(data,cfg))
            else: ax.tick_params(axis='y',left=False,labelleft=False)
        else:
            for side in sides:
                target,key=(right,'y2') if side=='right' else (ax,'y')
                target.set_ylabel(axis(cfg,key))
                if limits(cfg,key): target.set_ylim(*limits(cfg,key))
        for edge in ax.spines.values():
            edge.set_visible(True)
            edge.set_color('black')
            edge.set_linewidth(.9)
        if i:
            divider=ax.spines['top' if vertical else 'left']
            divider.set_linewidth(2.2)
            divider.set_color('#243c50')
            divider.set_zorder(10)
        handles=[]
        for name,x,y,c,style,width,side in group:
            target=right if side=='right' else ax
            label=name+(' [R]' if side=='right' else ' [L]') if len(sides)>1 and 'legend_fields' not in cfg else name
            handles.extend(target.plot(x,y,style,lw=float(width),color=c,label=label))
        shown=[(h,h.get_label()) for h,entry in zip(handles,group) if entry[0]]
        header=cfg.get('legend_header','').strip()
        if (shown or header) and cfg.get('legend_show',True):
            legend=right.legend([h for h,_ in shown],[label for _,label in shown],frameon=False,
                         title=header or None,loc=cfg.get('legend_position','upper left'))
            legend.get_title().set_fontweight('bold')
            legend.get_title().set_parse_math(False)
        ax.set_autoscale_on(False)
        for g in cfg.get('guides',[]):
            if not g['visible']: continue
            if g['axis']=='text':
                if g['panel']==i:
                    right.text(g['x'],1-g['y'],g['text'],transform=right.transAxes,
                               fontsize=g['size'],color=g['color'],ha='center',va='center',
                               clip_on=True,parse_math=False,zorder=12)
                continue
            guide_x=g['axis']=='x'
            line=ax.axvline if guide_x else ax.axhline
            line(g['value'],color=g['color'],lw=g['width'],ls=g['style'])
            if g['label']:
                x,y=(g['value'],.85) if guide_x else (.85,g['value'])
                ax.text(x,y,format(g['value'],'.9g'),color=g['color'],clip_on=True,
                        transform=ax.get_xaxis_transform() if guide_x else ax.get_yaxis_transform(),
                        backgroundcolor='white',ha='center',va='center')
    with open(path,'xb') as f:
        fig.savefig(f,format=path.suffix[1:],dpi=300)
