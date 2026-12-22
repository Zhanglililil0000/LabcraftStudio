import math
import numpy as np
from .legend import legend_position
from .spectra import read
from matplotlib.figure import Figure

FONT_DEFAULTS=dict(title=14,axis=10,ticks=10,legend=10,guide=10)

def layer_visible(layer):
    return layer['visible'] and not layer.get('folder_hidden',False)


def fonts(cfg):
    return {**FONT_DEFAULTS,**cfg.get('fonts',{})}

defaults=dict(title='',mode='叠加',x='Wavenumber',xu='cm⁻¹',y='Intensity',yu='a.u.',xr='',yr='',y2='Intensity',y2u='a.u.',y2r='',
              color='#006eaa,#d45416,#008373,#8246ad,#b02d55,#956313',width='1.6',style='-',scale='1',offset='0')

def axis(cfg,k):
    return cfg[k]+(' ('+cfg[k+'u']+')' if cfg[k+'u'] else '')

def limits(cfg,k):
    if cfg[k+'r']:
        lo,hi=map(float,cfg[k+'r'].split(','))
        if not (math.isfinite(lo) and math.isfinite(hi)): raise ValueError('范围需要有限数值')
        if not lo<hi: raise ValueError('范围需要下限小于上限')
        return lo,hi

def transform_x(x,layer):
    mode=layer.get('x_mode','raw')
    if mode=='raw':
        return x
    valid=np.isfinite(x)&(x>0)
    if not valid.any():
        raise ValueError('波长列需要正数，单位为 nm')
    wave=np.divide(1e7,x,out=np.full(x.shape,np.nan),where=valid)
    if mode=='wavenumber':
        return wave
    if mode!='raman':
        raise ValueError('未知横坐标变换')
    excitation=float(layer['laser_nm'])
    if not np.isfinite(excitation) or excitation<=0:
        raise ValueError('请输入正的激发波长 (nm)')
    return 1e7/excitation-wave


STYLES=('-', '--', ':', '-.')


def line_style(layer):
    style=layer.get('style')
    return style if style in STYLES else '-'


def check_columns(layer,count):
    if not (0<=layer['x']<count and 0<=layer['y']<count):
        raise ValueError('光谱列号超出范围，请重新选择 X、Y 列')


def curves(paths,cfg):
    for i,(name,a,layer) in enumerate(paths):
        check_columns(layer,a.shape[1])
        xx,yy=transform_x(a[:,layer['x']],layer),a[:,layer['y']]
        yy=yy*float(cfg['scale'])+float(cfg['offset'])
        yy=yy*float(layer['scale'])+float(layer['offset'])
        yield name,xx,yy,layer['color'],line_style(layer),layer['width'],layer.get('side','left')

def shared_bounds(data,cfg,vertical):
    # Resolve the shared scale once for both the canvas and export.
    spans=[]
    for i,row in enumerate(data):
        key='x' if vertical else ('y2' if row[-1]=='right' else 'y')
        bounds=limits(cfg,key)
        if not bounds:
            values=row[1 if vertical else 2]
            if not vertical and i in getattr(data,'parameters',{}):
                err=data.parameters[i]['error']
                values=np.concatenate((values,values+err,values-err))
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


class CurveData(list):
    """Main curves plus raw residuals indexed by visible curve position."""
    def __init__(self,curves,residuals,parameters=None,residual_x=None):
        super().__init__(curves)
        self.residuals=residuals
        self.residual_x=residual_x or {i:self[i][1] for i in residuals}
        self.parameters=parameters or {}


def residual_layout(data,cfg):
    residuals=getattr(data,'residuals',{})
    if not residuals: return 0,[],1.
    peak=0.
    bounds=limits(cfg,'x')
    for i,y in residuals.items():
        x=data.residual_x[i]
        mask=np.isfinite(y)&np.isfinite(x)
        if bounds:
            mask &= (x>=min(bounds)) & (x<=max(bounds))
        if mask.any(): peak=max(peak,float(np.abs(y[mask]).max()))
    horizontal=cfg['mode']=='左右并排'
    split=cfg.get('split_residuals',False) and not horizontal
    if horizontal:
        groups=[(0,i,[i]) for i in residuals]
    elif split:
        groups=[(j,0,[i]) for j,i in enumerate(residuals)]
    else:
        groups=[(0,0,list(residuals))]
    return len(groups) if split else 1,groups,peak*1.08 or 1.


def export(path,data,cfg):
    n=1 if cfg['mode']=='叠加' else len(data)
    from matplotlib import rc_context
    sizes=fonts(cfg)
    with rc_context({'font.family':['DejaVu Sans','Microsoft YaHei'],
                     'axes.labelsize':sizes['axis'],'xtick.labelsize':sizes['ticks'],
                     'ytick.labelsize':sizes['ticks'],'legend.fontsize':sizes['legend'],
                     'legend.title_fontsize':sizes['legend']}):
        return render(path,data,cfg,n)

def render(path,data,cfg,n):
    vertical=cfg['mode']=='上下并排'
    horizontal=cfg['mode']=='左右并排'
    fig=Figure(figsize=(7 if vertical else max(7,n*4),max(4.8,n*2.6) if vertical else 4.8))
    title=cfg.get('title','').strip()
    sizes=fonts(cfg)
    if title: fig.suptitle(title,fontsize=sizes['title'],fontweight='bold',parse_math=False)
    if n==1: fig.set_layout_engine('constrained')
    else:
        extra=(max(0,sizes['axis']-10)+max(0,sizes['ticks']-10))/72
        fig.subplots_adjust(hspace=0,wspace=0,left=(.95+2*extra)/fig.get_figwidth(),right=.975,
                            bottom=(.78+1.5*extra)/fig.get_figheight(),
                            top=1-(.54+max(0,sizes['title']-14)/60)/fig.get_figheight() if title else .965)
    bands,groups,limit=residual_layout(data,cfg)
    if bands:
        fig.set_figheight(fig.get_figheight()+.85*bands)
        rows=n if vertical else 1
        grid=fig.add_gridspec(rows+bands,n if horizontal else 1,
                              height_ratios=[.85]*bands+[(fig.get_figheight()-.85*bands)/rows]*rows)
        axes=[]
        for j in range(n):
            axes.append(fig.add_subplot(grid[bands+(j if vertical else 0),j if horizontal else 0],
                sharex=axes[0] if vertical and j else None,sharey=axes[0] if horizontal and j else None))
        for row,col,indices in groups:
            strip=fig.add_subplot(grid[row,col],sharex=axes[col])
            strip.tick_params(axis='x',bottom=False,labelbottom=False)
            strip.set_ylim(-limit,limit)
            strip.set_ylabel('ΔI')
            strip.axhline(0,color='#78838e',ls='--',lw=.75)
            for j in indices:
                _,x,_,color,style,width,_=data[j]
                strip.plot(data.residual_x[j],data.residuals[j],style,color=color,lw=width)
    else:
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
        shown=[]
        for j,(name,x,y,c,style,width,side) in enumerate(group):
            target=right if side=='right' else ax
            label=name+(' [R]' if side=='right' else ' [L]') if len(sides)>1 and 'legend_fields' not in cfg else name
            param=getattr(data,'parameters',{}).get(i+j*n)
            if param:
                m=param['mapping']
                marker={'t1':'^','t':'v','d':'D'}.get(m['marker'],m['marker'])
                handle,=target.plot(x,y,linestyle=style if m['mode']!='points' else 'none',
                    marker=marker if m['mode']!='line' else None,ms=m['size']*.75,
                    markerfacecolor=c if m['filled'] else 'none',lw=float(width),color=c,label=label)
                mask=np.isfinite(param['error']) & np.isfinite(y)
                if mask.any():
                    target.errorbar(x[mask],y[mask],yerr=param['error'][mask],fmt='none',
                                    color=c,capsize=3,elinewidth=1)
            else:
                handle,=target.plot(x,y,style,lw=float(width),color=c,label=label)
            if name: shown.append((handle,label))
        header=cfg.get('legend_header','').strip()
        if (shown or header) and cfg.get('legend_show',True):
            # Matplotlib 3.8 and 3.9 filter even explicit labels starting with "_".
            labels=[label for _,label in shown]
            legend=right.legend([h for h,_ in shown],[s if not s.startswith('_') else ' '+s for s in labels],
                                frameon=False,title=header or None,loc=legend_position(cfg))
            for text,label in zip(legend.get_texts(),labels):
                text.set_text(label)
            legend.get_title().set_fontweight('bold')
            legend.get_title().set_parse_math(False)
        # Resolve pending limits before freezing them for guide annotations.
        for target in (ax,right) if right is not ax else (ax,):
            target.autoscale_view()
            target.set_autoscale_on(False)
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
                ax.text(x,y,format(g['value'],'.9g'),color=g['color'],clip_on=True,fontsize=sizes['guide'],
                        transform=ax.get_xaxis_transform() if guide_x else ax.get_yaxis_transform(),
                        backgroundcolor='white',ha='center',va='center')
    if path is None:
        return fig
    stream=open(path,'xb')
    try:
        with stream as f:
            fig.savefig(f,format=path.suffix[1:],dpi=300)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
