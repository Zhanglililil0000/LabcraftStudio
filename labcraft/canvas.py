"""Interactive spectrum rendering and linked axes for the main window."""
import logging
from .ui_language import ui_message, ui_text
from pathlib import Path
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGraphicsLineItem
import pyqtgraph as pg

from . import plotting as pl, parameter_data as pd
import numpy as np
from .catalog import parse_meta
from .legend import POSITIONS, format_label, legend_position
from .layers import FixedView, SpacedAxis, frame_plot
from .spectra import read
from .theme import theme_tokens


class PlotCanvas:
    def position(self,pos):
        for plot in self.plots:
            if plot.sceneBoundingRect().contains(pos):
                point=plot.vb.mapSceneToView(pos)
                side='右' if plot.right_only else '左'
                text=f'X  {point.x():.6g}     {side} Y  {point.y():.6g}'
                if plot in self.right_views:
                    text+=f'     右 Y  {self.right_views[plot].mapSceneToView(pos).y():.6g}'
                self.statusBar().showMessage(ui_message(text))
                break

    def has_visible_layers(self):
        return any(pl.layer_visible(l) and (pd.parameter(l) or l['id'] in self.cat.files)
                   for l in self.layers)

    def plot_data(self,visible=None):
        return self.data(visible,sampling=self.board.host.fit_sampling)

    def data(self,visible=None,*,sampling=(1,2000)):
        """Return original-point values for analysis unless a display grid is requested."""
        residual_x={}
        parameters={}
        paths=[]
        residuals={}
        rows=self.compared()
        from collections import Counter
        names=Counter(r['name'] for r in rows)
        for index,layer in enumerate(self.layers):
            if not pl.layer_visible(layer): continue
            if pd.parameter(layer):
                source=self.board.extra['parameter_sets'][layer['set_id']]
                mapping=layer['mapping']
                array,_,_=pd.series(source,mapping)
                factor=abs(float(self.cfg['scale'])*float(layer['scale']))
                parameters[len(paths)]=dict(mapping=mapping,error=array[:,2]*factor,rows=array[:,3])
                if visible is not None: visible.append(index)
                paths.append((layer['name'],array,layer))
                continue
            if layer['id'] not in self.cat.files: continue
            r=self.cat.files[layer['id']]
            m=parse_meta(r['meta'])
            labels,array=read(self.cat.path(r))
            try:
                pl.check_columns(layer,array.shape[1])
            except ValueError as exc:
                if visible is None: raise
                self.statusBar().showMessage(ui_message(f"已跳过 {layer['id']} · {exc}"))
                continue
            if 'fit' in layer:
                from .fit_models import check, model_values, plot_grid
                try:
                    record,output=layer['fit'],layer['output']
                    check(array,record)
                    x=array[:,record['x']]
                    y=array[:,record['y']]
                    component=layer.get('component')
                    grid=x if output=='残差' else plot_grid(x,*sampling)
                    try:
                        values=model_values(grid,record,output,component)
                    except ValueError:
                        if grid is x: raise
                        # A custom formula can be undefined between measured points.
                        grid=x
                        values=model_values(x,record,output,component)
                        self.statusBar().showMessage(ui_text('加密采样计算失败，已使用原始采样点'),6000)
                    if output=='残差': values=y-values
                    if output in ('拟合强度','拟合值') and layer.get('residual'):
                        raw=values if grid is x else model_values(x,record,output,component)
                        residual_x[len(paths)]=pl.transform_x(x,layer)
                        residuals[len(paths)]=y-raw
                    array=np.column_stack((grid,values))
                except ValueError as exc:
                    if visible is None: raise
                    self.statusBar().showMessage(ui_message(f"已跳过 {layer['name']} · {exc}"))
                    continue
                layer=dict(layer,x=0,y=1)
                labels=[labels[record['x']],output]
            column=labels[layer['y']].upper()
            m.setdefault('kind','SFG')
            if m['kind']=='Raman':
                pol=column if column in ('HV','VH','HH','VV') else m.get('pol')
            else:
                pol=column if m['kind']=='SFG' and len(column)==3 and set(column)<=set('SP') else m.get('pol')
            parts=[m.get('sample'),pol,m.get('concentration'),r['id'] if names[r['name']]>1 else r['name']]
            label=' · '.join(str(value) for value in parts if value)
            values=dict(m,pol=pol,file=r['name'],layer=layer.get('name') or Path(r['name']).stem,
                        folder=Path(r['id']).parent.name or self.cat.root.name,path=r['id'],
                        column=labels[layer['y']],side='[R]' if layer.get('side')=='right' else '[L]')
            if visible is not None: visible.append(index)
            paths.append((format_label(self.cfg,values,layer.get('name') or label),array,layer))
        return pl.CurveData(pl.curves(paths,self.cfg),residuals,parameters,residual_x)

    def align_right(self):
        for plot,view in self.right_views.items():
            view.setGeometry(plot.vb.mapRectToScene(plot.vb.rect()))

    @staticmethod
    def auto_dual_x(plot,arrays):
        # Auto X must include curves owned by both independent ViewBoxes.
        xs=[x[np.isfinite(x)] for x in arrays]
        spans=[(x.min(),x.max()) for x in xs if x.size]
        if spans: plot.setXRange(min(lo for lo,_ in spans),max(hi for _,hi in spans))

    def apply_ranges(self):
        # Replacing a dual-axis scene while the range dialog closes can crash
        # Qt's next paint. Keep the views, curves and X followers connected.
        if not self.right_views:
            return self.draw()
        plot,right=next(iter(self.right_views.items()))
        xlim=pl.limits(self.cfg,'x')
        for curve in self.curve_items.values():
            x,y,side=curve.range_source
            xx,yy=pl.visible_points(x,y,xlim,pl.limits(self.cfg,side))
            curve.setData(xx,yy)
            if hasattr(curve,'range_bars'):
                bars,errors=curve.range_bars
                mask=np.isfinite(xx)&np.isfinite(yy)&np.isfinite(errors)
                bars.setData(x=xx[mask],y=yy[mask],top=errors[mask],bottom=errors[mask])
        for item in self.residual_items.values():
            rx,ry=pl.visible_points(*item.range_source,xlim,None)
            item.setData(rx,ry)
        limit=pl.residual_limit((item.range_source for item in self.residual_items.values()),xlim)
        for strip in self.residual_plots:
            strip.setYRange(-limit,limit,padding=0)
        if xlim:
            plot.setXRange(*xlim,padding=0)
        else:
            self.auto_dual_x(plot,(curve.xData for curve in self.curve_items.values()
                                   if curve.xData is not None))
        for key,view in (('y',plot.vb),('y2',right)):
            if bounds:=pl.limits(self.cfg,key):
                view.setYRange(*bounds,padding=0)
            else:
                view.enableAutoRange(axis='y')
                view.updateAutoRange()

    def follow_x(self,source,target):
        # Geometry-based ViewBox links can feed transient layout offsets back
        # into the master range. Only copy data coordinates, in one direction.
        target.sync_x(source,source.viewRange()[0])
        source.sigXRangeChanged.connect(target.sync_x)
        self.range_followers.append((source.sigXRangeChanged,target.sync_x))

    def fit_axis_labels(self):
        # Align shared axes and residual strips using the widest visible labels.
        vertical=[]
        for plot in self.plots+self.residual_plots:
            bottom=plot.getAxis('bottom')
            if isinstance(bottom,SpacedAxis) and bottom.extent and bottom.isVisible():
                self.axis_height=bottom.extent
                bottom.setHeight(self.axis_height)
            for edge in ('left','right'):
                axis=plot.getAxis(edge)
                if isinstance(axis,SpacedAxis) and axis.isVisible() and axis.extent:
                    vertical.append(axis)
        if vertical:
            self.axis_width=max(axis.extent for axis in vertical)
            for axis in vertical:
                axis.setWidth(axis.extent if len(self.plots)==1 and not self.residual_plots else self.axis_width)
            if self.right_views:
                for strip in self.residual_plots:
                    strip.layout.setContentsMargins(1,1,self.axis_width+1,1)
            if self.cfg['mode']=='上下并排' and len({p.right_only for p in self.plots})>1:
                for plot in self.plots:
                    plot.layout.setContentsMargins(self.axis_width if plot.right_only else 0,0,
                                                  0 if plot.right_only else self.axis_width,0)
                for strip in self.residual_plots:
                    strip.layout.setContentsMargins(1,1,self.axis_width+1,1)
        self.balance_panels()

    def balance_panels(self):
        n=len(self.plots)
        rect=self.graph.ci.layout.contentsRect()
        bands=getattr(self,'residual_rows',0)
        height=max(38,min(116,rect.height()*.19,rect.height()*.42/max(1,bands)))
        for strip in getattr(self,'residual_plots',[]):
            strip.setMinimumHeight(height)
            strip.setMaximumHeight(height)
        if n<2: return
        for i,plot in enumerate(self.plots):
            if self.cfg['mode']=='上下并排':
                plot.setPreferredHeight(max(1,(rect.height()-height*bands-self.axis_height)/n)+(self.axis_height if i==n-1 else 0))
            elif self.cfg['mode']=='左右并排':
                plot.setPreferredWidth(max(1,(rect.width()-self.axis_width)/n)+(self.axis_width if i==0 else 0))

    def divider(self,plot,vertical):
        line=QGraphicsLineItem(plot.vb)
        line.setPen(pg.mkPen(theme_tokens()['plot_divider'],width=3))
        line.setZValue(100)
        line.setAcceptedMouseButtons(Qt.NoButton)
        def align():
            rect=plot.vb.rect()
            if vertical: line.setLine(0,2,rect.width(),2)
            else: line.setLine(2,0,2,rect.height())
        plot.vb.sigResized.connect(align)
        align()
        plot.divider=line

    def style_title(self):
        tokens = theme_tokens()
        size = pl.fonts(self.cfg)['title']
        self.chart_title.setStyleSheet(
            f"font-size:{size}pt;font-weight:600;color:{tokens['plot_title']};"
            f"background:{tokens['plot_bg']};padding:5px"
        )

    def refresh_theme(self):
        """Recolor the existing scene, without reading data or rebuilding plots."""
        tokens = theme_tokens()
        self.graph.setBackground(tokens['plot_bg'])
        self.style_title()
        for plot in (*self.plots, *getattr(self, 'residual_plots', ())):
            frame_plot(plot)
            if hasattr(plot, 'divider'):
                plot.divider.setPen(pg.mkPen(tokens['plot_divider'], width=3))
            if plot.legend:
                legend_color = tokens['plot_fg'] if tokens['is_dark'] else '#20384c'
                plot.legend.setLabelTextColor(legend_color)
                if hasattr(plot.legend, 'heading'):
                    heading = plot.legend.heading
                    heading.setText(heading.text, color=tokens['plot_fg'] if tokens['is_dark'] else '#152c40')
        for item in self.graph.ci.items:
            if hasattr(item, 'empty_caption'):
                item.setText(item.text, color=tokens['plot_empty'])
        for note in self.guides.notes:
            note.refresh_theme()
        for _,_,line in self.guides.lines:
            if hasattr(line,'label'):
                line.label.fill=pg.mkBrush(tokens['plot_bg'])
                line.label.update()

    def draw(self,*,axis_change=False):
        # Switching a Y axis in overlay mode leaves the grid and residual rows
        # intact. Reuse their widgets rather than tearing down the whole scene.
        reuse=(axis_change and self.cfg['mode']=='叠加' and len(self.plots)==1
               and bool(self.residual_plots))
        old_main=self.plots[0] if reuse else None
        old_strips=self.residual_plots if reuse else []
        for signal,slot in getattr(self,'range_followers',()):
            try: signal.disconnect(slot)
            except (RuntimeError,TypeError): pass
        self.range_followers=[]
        for plot,view in self.right_views.items():
            try: plot.vb.sigResized.disconnect(self.align_right)
            except (RuntimeError,TypeError): pass
            plot.getAxis('right').unlinkFromView()
            view.clear()
            self.graph.scene().removeItem(view)
            view.close()
        self.right_views.clear()
        self.curve_items.clear()
        self.residual_items={}
        self.residual_plots=[]
        self.residual_rows=0
        self.guides.clear_notes()
        self.guides.clear_lines()
        self.plots=[]
        if not reuse: self.graph.clear()
        sizes=pl.fonts(self.cfg)
        gaps={k:round(v*self.logicalDpiX()/72) for k,v in pl.spacing(self.cfg).items()}
        def axes():
            return {edge:SpacedAxis(edge,gaps[key],self.axis_timer)
                    for edge,key in (('left','y_title'),('right','y_title'),('bottom','x_title'))
                    if key in gaps}
        # The title belongs inside the outer margins, above the graphics view.
        edges=('left','top','right','bottom')
        self.layout().setContentsMargins(*(gaps.get(k,0) for k in edges))
        self.graph.ci.layout.setContentsMargins(*(0 if k in gaps else 9 for k in edges))
        self.axis_width=84+max(0,sizes['ticks']-10)*6+max(0,sizes['axis']-10)*2
        self.axis_height=60+2*(max(0,sizes['axis']-10)+max(0,sizes['ticks']-10))
        self.axis_width+=gaps.get('y_ticks',5)-5+gaps.get('y_title',10)-10
        self.axis_height+=gaps.get('x_ticks',2)-2+gaps.get('x_title',10)-10
        axis_style={'font-size':f"{sizes['axis']}pt"}
        legend_size=f"{sizes['legend']}pt"
        tick_font=QFont(self.font())
        tick_font.setPointSize(sizes['ticks'])
        tokens=theme_tokens()
        self.style_title()
        title=self.cfg.get('title','').strip()
        self.chart_title.setText(title)
        count=sum(pl.layer_visible(l) and (pd.parameter(l) or l['id'] in self.cat.files) for l in self.layers)
        self.chart_title.setVisible(bool(title and count))
        if self.mode.value(): self.statusBar().showMessage(ui_message(f'显示 {count} / {len(self.layers)} 个图层'))
        if not count:
            if reuse: self.graph.clear()
            caption=('所有图层已隐藏或缺失' if self.layers else '将左侧光谱拖到这里，或双击文件') if self.cat else '文件  →  新建项目或打开项目'
            self.graph.addLabel(ui_text(caption),color=tokens['plot_empty'],size='14pt').empty_caption=caption
            return
        cfg=self.cfg
        try:
            visible=[]
            data=self.plot_data(visible)
            self.residual_rows,groups,limit=pl.residual_layout(data,cfg)
            if reuse and (not data or len(groups)!=len(old_strips)):
                reuse=False
                self.graph.clear()
            if not data:
                caption="原始数据已变化，请核对光谱列及拟合记录"
                self.graph.addLabel(ui_text(caption),color=tokens['plot_empty']).empty_caption=caption
                return
            sides={row[-1] for row in data}
            vertical=cfg['mode']=='上下并排'
            horizontal=cfg['mode']=='左右并排'
            separate=vertical or horizontal
            dual=len(sides)>1 and not separate
            self.graph.ci.layout.setSpacing(0)
            if not hasattr(self,'panel_connection'):
                self.panel_connection=self.graph.ci.geometryChanged.connect(self.balance_panels)
            shared=pl.shared_bounds(data,cfg,vertical) if separate else None
            for i,(name,x,y,c,ls,lw,side) in enumerate(data):
                if not i or separate:
                    if reuse:
                        plot=old_main
                        plot.clear()
                        if plot.legend: plot.legend.clear()
                        if not dual: plot.getAxis('right').linkToView(plot.vb)
                        if not pl.limits(cfg,'x'): plot.vb.enableAutoRange(axis='x')
                        if not pl.limits(cfg,'y2' if not dual and side=='right' else 'y'):
                            plot.vb.enableAutoRange(axis='y')
                    else:
                        plot=self.graph.addPlot(row=self.residual_rows+(i if vertical else 0),col=i if horizontal else 0,
                                                viewBox=FixedView(),enableMenu=False,axisItems=axes())
                        plot.vb.sigRangeChanged.connect(self.guides.layout_labels)
                        plot.vb.sigResized.connect(self.guides.layout_labels)
                    frame_plot(plot)
                    for edge in ('left','right','bottom'):
                        plot.getAxis(edge).setTickFont(tick_font)
                        key='x_ticks' if edge=='bottom' else 'y_ticks'
                        if key in gaps: plot.getAxis(edge).setStyle(tickTextOffset=gaps[key])
                        if data.parameters: plot.getAxis(edge).enableAutoSIPrefix(False)
                    self.plots.append(plot)
                    plot.right_only=not horizontal and not dual and side=='right'
                    bottom=not vertical or i==len(data)-1
                    plot.showGrid(x=True,y=True,alpha=0.12)
                    plot.getAxis('bottom').setHeight(self.axis_height)
                    plot.setLabel('bottom',pl.axis(cfg,'x'),**axis_style)
                    plot.showAxis('bottom',bottom)
                    plot.showAxis('left',not plot.right_only and not (horizontal and i))
                    plot.showAxis('right',dual or plot.right_only)
                    header=cfg.get('legend_header','').strip()
                    if cfg.get('legend_show',True) and (header or any(r[0] for r in ([data[i]] if separate else data))):
                        tokens=theme_tokens()
                        legend_color=tokens['plot_fg'] if tokens['is_dark'] else '#20384c'
                        heading_color=tokens['plot_fg'] if tokens['is_dark'] else '#152c40'
                        plot.addLegend(offset=POSITIONS[legend_position(cfg)],labelTextColor=legend_color,labelTextSize=legend_size)
                        if header:
                            legend=plot.legend
                            # clear() may leave the custom title row in the reused layout.
                            if not legend.layout.count():
                                legend.layout.addItem(pg.LabelItem(''),0,0)
                            if legend.layout.columnCount()<2 or legend.layout.itemAt(0,1) is None:
                                legend.heading=pg.LabelItem(escape(header),bold=True,color=heading_color,justify='left',size=legend_size)
                                legend.layout.addItem(legend.heading,0,1)
                            legend.updateSize()
                    if vertical:
                        plot.setXRange(*shared,padding=0)
                        if i: self.follow_x(self.plots[0].vb,plot.vb)
                        if len(sides)>1:
                            plot.layout.setContentsMargins(self.axis_width if plot.right_only else 0,0,0 if plot.right_only else self.axis_width,0)
                    elif bounds:=pl.limits(cfg,'x'): plot.setXRange(*bounds,padding=0)
                    if horizontal:
                        plot.setYRange(*shared,padding=0)
                        if i:
                            signal=self.plots[0].vb.sigYRangeChanged
                            signal.connect(plot.vb.sync_y)
                            self.range_followers.append((signal,plot.vb.sync_y))
                        else:
                            plot.getAxis('left').setWidth(self.axis_width)
                            plot.setLabel('left',pl.common_label(data,cfg),**axis_style)
                    if separate and i:
                        self.divider(plot,vertical)
                    if dual:
                        view=FixedView()
                        self.right_views[plot]=view
                        self.graph.scene().addItem(view)
                        plot.getAxis('right').linkToView(view)
                        view.setZValue(-1)
                        plot.vb.sigResized.connect(self.align_right)
                        self.align_right()
                        self.follow_x(plot.vb,view)
                    for axis in ([] if horizontal else sides if dual else [side]):
                        k='y2' if axis=='right' else 'y'
                        plot.getAxis(axis).setWidth(self.axis_width)
                        plot.setLabel(axis,pl.axis(cfg,k),**axis_style)
                        target=view if dual and axis=='right' else plot.vb
                        if bounds:=pl.limits(cfg,k): target.setYRange(*bounds,padding=0)
                style=dict(zip(['-','--',':','-.'],[Qt.SolidLine,Qt.DashLine,Qt.DotLine,Qt.DashDotLine]))
                label=name+(' [R]' if side=='right' else ' [L]') if dual and 'legend_fields' not in cfg else name
                pen=pg.mkPen(c,width=lw,style=style[ls])
                opts={}
                key='y2' if side=='right' else 'y'
                source=(x,y,key)
                x,y=pl.visible_points(x,y,pl.limits(cfg,'x'),pl.limits(cfg,key))
                bars=None
                if i in data.parameters:
                    param=data.parameters[i]
                    m=param['mapping']
                    if m['mode']=='points': pen=None
                    if m['mode']!='line':
                        opts.update(symbol=m['marker'],symbolSize=m['size'],symbolPen=pg.mkPen(c),
                                    symbolBrush=pg.mkBrush(c) if m['filled'] else pg.mkBrush(None))
                    mask=np.isfinite(param['error']) & np.isfinite(x) & np.isfinite(y)
                    if np.isfinite(param['error']).any():
                        err=param['error'][mask]
                        bars=pg.ErrorBarItem(x=x[mask],y=y[mask],top=err,bottom=err,
                                             beam=pl.error_beam(source[0]),pen=pg.mkPen(c))
                        (view if dual and side=='right' else plot).addItem(bars)
                curve=pg.PlotDataItem(x,y,name=escape(label) if label else None,pen=pen,
                                      autoDownsample=i not in data.parameters,**opts)
                if dual:
                    curve.range_source=source
                    if bars is not None: curve.range_bars=bars,param['error']
                if dual and side=='right':
                    view.addItem(curve)
                    if plot.legend and label: plot.legend.addItem(curve,escape(label))
                else: plot.addItem(curve)
                self.curve_items[visible[i]]=curve
            if dual and not pl.limits(cfg,'x'):
                self.auto_dual_x(plot,(curve.xData for curve in self.curve_items.values()
                                       if curve.xData is not None))
            for row,col,indices in groups:
                main=self.plots[col]
                if reuse:
                    strip=old_strips[row]
                    strip.clear()
                else:
                    strip=self.graph.addPlot(row=row,col=col,viewBox=FixedView(),enableMenu=False,axisItems=axes())
                self.residual_plots.append(strip)
                frame_plot(strip)
                strip.hideAxis('bottom')
                right=main.right_only and not (vertical and len(sides)>1)
                strip.showAxis('left',not right and not (horizontal and col))
                strip.showAxis('right',right)
                axis='right' if right else 'left'
                strip.getAxis(axis).setTickFont(tick_font)
                if 'y_ticks' in gaps: strip.getAxis(axis).setStyle(tickTextOffset=gaps['y_ticks'])
                strip.getAxis(axis).setWidth(self.axis_width)
                strip.setLabel(axis,'ΔI',**axis_style)
                if dual or (vertical and len(sides)>1):
                    strip.layout.setContentsMargins(1,1,self.axis_width+1,1)
                elif reuse:
                    strip.layout.setContentsMargins(1,1,1,1)
                strip.setYRange(-limit,limit,padding=0)
                self.follow_x(main.vb,strip.vb)
                strip.addLine(y=0,pen=pg.mkPen('#78838e',style=Qt.DashLine))
                for j in indices:
                    name,x,_,c,ls,lw,_=data[j]
                    source=data.residual_x[j],data.residuals[j]
                    rx,ry=pl.visible_points(*source,pl.limits(cfg,'x'),None)
                    item=strip.plot(rx,ry,pen=pg.mkPen(c,width=lw,style=style[ls]))
                    if dual: item.range_source=source
                    item.setToolTip(name)
                    self.residual_items[visible[j]]=item
            self.balance_panels()
            self.guides.paint_lines()
        except Exception as exc:
            logging.getLogger(__name__).exception('绘图渲染失败')
            self.statusBar().showMessage(ui_message(str(exc)))
