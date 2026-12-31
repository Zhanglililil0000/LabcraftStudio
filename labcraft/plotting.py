import math
import numpy as np
from .legend import legend_position
from .spectra import read
from matplotlib.figure import Figure

FONT_DEFAULTS=dict(title=14,axis=10,ticks=10,legend=10,guide=10)
SPACING_LIMITS=dict(x_ticks=30,y_ticks=30,x_title=30,y_title=30,
                    left=72,right=72,top=72,bottom=72)


def spacing(cfg):
    values=cfg.get('spacing')
    if not isinstance(values,dict): return {}
    return {k:v for k,v in values.items()
            if k in SPACING_LIMITS and type(v) is int and 0<=v<=SPACING_LIMITS[k]}


def export_spacing(fig,settings):
    """Apply physical point distances after choosing the final figure size."""
    if not settings: return
    for ax in fig.axes:
        for name,axis in (('x',ax.xaxis),('y',ax.yaxis)):
            if name+'_ticks' in settings:
                ax.tick_params(axis=name,pad=settings[name+'_ticks'])
            if name+'_title' in settings:
                axis.labelpad=settings[name+'_title']
    w,h=fig.get_size_inches()*72
    l,r,t,b=(settings.get(k,0) for k in ('left','right','top','bottom'))
    fig.set_layout_engine('constrained',rect=(l/w,b/h,1-(l+r)/w,1-(b+t)/h),
                          wspace=0,hspace=0)


def guide_text(value):
    return format(value,'z.2f')

def guide_position(g):
    pos=g.get('label_position',.85)
    return pos if type(pos) in (int,float) and 0<=pos<=1 else .85


def guide_shift(pos,length,width):
    """Shift the center in display units only when the text would cross an end."""
    margin=min(width/2,length/2)
    center=pos*length
    return max(margin,min(length-margin,center))-center


def guide_layout(labels,width,height,gap):
    """Place measured labels in display units, reserving user positions first.

    Each entry is (index, guide, distance from left/bottom, text width, text height).
    The result holds fractions along each line, independent of axis units.
    """
    placed=[]
    result={}
    for i,g,cross,w,h in sorted(labels,key=lambda row:'label_position' not in row[1]):
        vertical=g['axis']=='x'
        length=height if vertical else width
        if length<=0 or not 0<=cross<=(width if vertical else height): continue
        pos=guide_position(g)
        center=pos*length+guide_shift(pos,length,w)
        if 'label_position' not in g:
            # Project nearby rectangles onto this line, then find the closest
            # free center on either side of the preferred position.
            blocked=[]
            for x,y,rx,ry in placed:
                across,along,a,b=(x,y,rx,ry) if vertical else (y,x,ry,rx)
                if abs(across-cross)<a+h/2+gap:
                    blocked.append((along-b-gap-w/2,along+b+gap+w/2))
            low=high=center
            for start,end in sorted(blocked):
                if start<high<end: high=end
            for start,end in sorted(blocked,reverse=True):
                if start<low<end: low=start
            choices=[p for p in (low,high) if w/2<=p<=length-w/2]
            if choices and center not in choices:
                center=min(choices,key=lambda p:abs(p-center))
                pos=center/length
        result[i]=pos
        placed.append((cross,center,h/2,w/2) if vertical else (center,cross,w/2,h/2))
    return result


def draw_guide_labels(ax,guides,size):
    from matplotlib.font_manager import FontProperties
    from matplotlib.transforms import Affine2D
    font=FontProperties(size=size)
    labels=[(i,g,guide_text(g['value'])) for i,g in enumerate(guides)
            if g['visible'] and g['axis']!='text' and g['label']]
    cache_key=None
    shifts={}

    def coordinates(renderer,index):
        # Layout and output DPI are only final at draw time.
        nonlocal cache_key
        key=(id(renderer),ax.bbox.bounds,ax.get_xlim(),ax.get_ylim(),renderer.points_to_pixels(1))
        if key!=cache_key:
            measured=[]
            pad=renderer.points_to_pixels(4)
            for i,g,text in labels:
                axis=0 if g['axis']=='x' else 1
                cross=ax.transData.transform((g['value'],g['value']))[axis]-ax.bbox.min[axis]
                w,h,_=renderer.get_text_width_height_descent(text,font,False)
                measured.append((i,g,cross,w+pad,max(h,renderer.points_to_pixels(size))+pad))
            positions=guide_layout(measured,ax.bbox.width,ax.bbox.height,pad/2)
            for i,g,_,w,_ in measured:
                length=ax.bbox.height if g['axis']=='x' else ax.bbox.width
                pos=positions.get(i,guide_position(g))
                shifts[i]=(pos-guide_position(g))*length+guide_shift(pos,length,w)
            cache_key=key
        shift=shifts[index]
        vertical=guides[index]['axis']=='x'
        if vertical: return ax.get_xaxis_transform()+Affine2D().translate(0,shift)
        return ax.get_yaxis_transform()+Affine2D().translate(shift,0)

    for i,g,text in labels:
        vertical=g['axis']=='x'
        pos=guide_position(g)
        xy=(g['value'],pos) if vertical else (pos,g['value'])
        ax.annotate(text,xy,xycoords=lambda renderer,j=i:coordinates(renderer,j),
                    color=g['color'],clip_on=True,fontproperties=font,
                    rotation=90 if vertical else 0,ha='center',va='center',
                    bbox=dict(facecolor='white',edgecolor='none',pad=1))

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
            x,y=visible_points(row[1],row[2],limits(cfg,'x'),
                               limits(cfg,'y2' if row[-1]=='right' else 'y'))
            values=x if vertical else y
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


def residual_limit(series,bounds):
    peak=0.
    for x,y in series:
        mask=np.isfinite(y)&np.isfinite(x)
        if bounds:
            mask &= (x>=bounds[0]) & (x<=bounds[1])
        if mask.any(): peak=max(peak,float(np.abs(y[mask]).max()))
    return peak*1.08 or 1.


def residual_layout(data,cfg):
    residuals=getattr(data,'residuals',{})
    if not residuals: return 0,[],1.
    series=((data.residual_x[i],y) for i,y in residuals.items())
    horizontal=cfg['mode']=='左右并排'
    split=cfg.get('split_residuals',False) and not horizontal
    if horizontal:
        groups=[(0,i,[i]) for i in residuals]
    elif split:
        groups=[(j,0,[i]) for j,i in enumerate(residuals)]
    else:
        groups=[(0,0,list(residuals))]
    return len(groups) if split else 1,groups,residual_limit(series,limits(cfg,'x'))


def visible_points(x,y,xlim,ylim):
    # Qt SVG may ignore Matplotlib clip paths. Break the line at excluded
    # samples instead of connecting the two sides of a gap.
    if not xlim and not ylim: return x,y
    keep=np.isfinite(x)&np.isfinite(y)
    if xlim: keep &= (x>=xlim[0]) & (x<=xlim[1])
    if ylim: keep &= (y>=ylim[0]) & (y<=ylim[1])
    if keep.all(): return x,y
    return np.where(keep,x,np.nan),np.where(keep,y,np.nan)


def error_beam(x):
    if not x.size: return 0.
    return (np.ptp(x) or max(1,abs(x[0]))*.01)*.022


def draw_errors(ax,x,y,errors,beam,xlim,ylim,color,width):
    mask=np.isfinite(errors)&np.isfinite(y)&np.isfinite(x)
    if not mask.any(): return
    x,y,err=x[mask],y[mask],errors[mask]
    lo,hi=y-err,y+err
    if ylim:
        lo=np.maximum(lo,ylim[0])
        hi=np.minimum(hi,ylim[1])
    ax.vlines(x,lo,hi,color=color,lw=width)
    left,right=x-beam/2,x+beam/2
    if xlim:
        left=np.maximum(left,xlim[0])
        right=np.minimum(right,xlim[1])
    for end in (y-err,y+err):
        valid=(end>=lo)&(end<=hi)
        ax.hlines(end[valid],left[valid],right[valid],color=color,lw=width)


def export(path,data,cfg,*,panel=None,aspect=None):
    if not data: raise ValueError('没有可绘制的图层')
    n=1 if cfg['mode']=='叠加' else len(data)
    from matplotlib import rc_context
    sizes=fonts(cfg)
    with rc_context({'font.family':['DejaVu Sans','Microsoft YaHei'],
                     'axes.labelsize':sizes['axis'],'xtick.labelsize':sizes['ticks'],
                     'ytick.labelsize':sizes['ticks'],'legend.fontsize':sizes['legend'],
                     'legend.title_fontsize':sizes['legend']}):
        return render(path,data,cfg,n,panel=panel,aspect=aspect)

def render(path,data,cfg,n,*,panel=None,aspect=None):
    vertical=cfg['mode']=='上下并排'
    horizontal=cfg['mode']=='左右并排'
    bands,groups,limit=residual_layout(data,cfg)
    # Qt pens and symbols use logical pixels, fonts and margins use points.
    dpi=panel.logicalDpiX() if panel is not None else 96
    px=72/dpi
    if panel is not None:
        w,h=panel.width()/dpi,panel.height()/dpi
    else:
        w=7 if vertical else max(7,n*4)
        h=(max(4.8,n*2.6) if vertical else 4.8)+.85*bands
    if aspect:
        aspect=max(.25,min(4,aspect))
        w,h=max(w,h*aspect),max(h,w/aspect)
    fig=Figure(figsize=(w,h))
    title=cfg.get('title','').strip()
    sizes=fonts(cfg)
    if title: fig.suptitle(title,fontsize=sizes['title'],fontweight='bold',parse_math=False)
    fig.set_layout_engine('constrained',wspace=0,hspace=0)
    xlim=limits(cfg,'x')
    if bands:
        strip_height=min(116/dpi,h*.19,h*.42/bands)
        rows=n if vertical else 1
        grid=fig.add_gridspec(rows+bands,n if horizontal else 1,
                              height_ratios=[strip_height]*bands+[(h-strip_height*bands)/rows]*rows)
        axes=[]
        for j in range(n):
            axes.append(fig.add_subplot(grid[bands+(j if vertical else 0),j if horizontal else 0],
                sharex=axes[0] if vertical and j else None,sharey=axes[0] if horizontal and j else None))
        for row,col,indices in groups:
            strip=fig.add_subplot(grid[row,col],sharex=axes[col])
            strip.tick_params(axis='x',bottom=False,labelbottom=False)
            strip.set_ylim(-limit,limit)
            strip.set_ylabel('ΔI')
            strip.axhline(0,color='#78838e',ls='--',lw=px)
            for j in indices:
                _,x,_,color,style,width,_=data[j]
                rx,ry=visible_points(data.residual_x[j],data.residuals[j],xlim,None)
                strip.plot(rx,ry,style,color=color,lw=float(width)*px)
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
        elif xlim: ax.set_xlim(*xlim)
        if horizontal:
            ax.set_ylim(*shared)
            if not i: ax.set_ylabel(common_label(data,cfg))
            else: ax.tick_params(axis='y',left=False,labelleft=False)
        else:
            for side in sides:
                target,key=(right,'y2') if side=='right' else (ax,'y')
                target.set_ylabel(axis(cfg,key))
                if limits(cfg,key): target.set_ylim(*limits(cfg,key))
        if panel is not None and len(panel.plots)==n:
            plot=panel.plots[i]
            # A newly built or hidden panel may not have had its first paint.
            # Resolve pending automatic axes before copying the live limits.
            plot.vb.updateAutoRange()
            vx,vy=plot.vb.viewRange()
            if not vertical and not xlim: ax.set_xlim(*vx)
            if not horizontal and not limits(cfg,'y2' if sides=={'right'} else 'y'):
                ax.set_ylim(*vy)
            if right is not ax and plot in panel.right_views and not limits(cfg,'y2'):
                overlay=panel.right_views[plot]
                overlay.updateAutoRange()
                right.set_ylim(*overlay.viewRange()[1])
        ax.set_axisbelow(True)
        ax.grid(alpha=.12,color='black',linewidth=px)
        for edge in ax.spines.values():
            edge.set_visible(True)
            edge.set_color('black')
            edge.set_linewidth(px)
        if i:
            divider=ax.spines['top' if vertical else 'left']
            divider.set_linewidth(3*px)
            divider.set_color('#243c50')
            divider.set_zorder(10)
        shown=[]
        for j,(name,x,y,c,style,width,side) in enumerate(group):
            target=right if side=='right' else ax
            ylim=limits(cfg,'y2' if side=='right' else 'y')
            raw_x=x
            x,y=visible_points(x,y,xlim,ylim)
            label=name+(' [R]' if side=='right' else ' [L]') if len(sides)>1 and 'legend_fields' not in cfg else name
            param=getattr(data,'parameters',{}).get(i+j*n)
            if param:
                m=param['mapping']
                marker={'t1':'^','t':'v','d':'D'}.get(m['marker'],m['marker'])
                handle,=target.plot(x,y,linestyle=style if m['mode']!='points' else 'none',
                    marker=marker if m['mode']!='line' else None,ms=m['size']*px,mew=px,
                    markerfacecolor=c if m['filled'] else 'none',lw=float(width)*px,color=c,label=label)
                draw_errors(target,x,y,param['error'],error_beam(raw_x),xlim,ylim,c,px)
            else:
                handle,=target.plot(x,y,style,lw=float(width)*px,color=c,label=label)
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
        guides=[]
        for g in cfg.get('guides',[]):
            if not g['visible']: continue
            if g['axis']=='text':
                if g['panel']==i:
                    right.text(g['x'],1-g['y'],g['text'],transform=right.transAxes,
                               fontsize=g['size'],color=g['color'],ha='center',va='center',
                               clip_on=True,parse_math=False,zorder=12)
                continue
            guide_x=g['axis']=='x'
            low,high=ax.get_xlim() if guide_x else ax.get_ylim()
            if not low<=g['value']<=high: continue
            guides.append(g)
            line=ax.axvline if guide_x else ax.axhline
            line(g['value'],color=g['color'],lw=g['width']*px,ls=g['style'])
        draw_guide_labels(ax,guides,sizes['guide'])
    export_spacing(fig,spacing(cfg))
    if path is None:
        return fig
    stream=open(path,'xb')
    try:
        with stream as f:
            fig.savefig(f,format=path.suffix[1:],dpi=300)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
