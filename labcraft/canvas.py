"""Interactive spectrum rendering and linked axes for the main window."""
import json
from pathlib import Path
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGraphicsLineItem
import pyqtgraph as pg

from . import plotting as pl
from .legend import POSITIONS, format_label
from .layers import FixedView, frame_plot
from .spectra import read


class PlotCanvas:
    def position(self,pos):
        for plot in self.plots:
            if plot.sceneBoundingRect().contains(pos):
                point=plot.vb.mapSceneToView(pos)
                side='右' if plot.right_only else '左'
                text=f'X  {point.x():.6g}     {side} Y  {point.y():.6g}'
                if plot in self.right_views:
                    text+=f'     右 Y  {self.right_views[plot].mapSceneToView(pos).y():.6g}'
                self.statusBar().showMessage(text)
                break

    def data(self):
        paths=[]
        rows=self.compared()
        from collections import Counter
        names=Counter(r['name'] for r in rows)
        for layer in self.layers:
            if not layer['visible'] or layer['id'] not in self.cat.files: continue
            r=self.cat.files[layer['id']]
            m=json.loads(r['meta'])
            labels,array=read(self.cat.path(r))
            column=labels[layer['y']].upper()
            pol=column if len(column)==3 and set(column)<=set('SP') else m.get('pol')
            label=' · '.join(filter(None,[m.get('sample'),pol,m.get('concentration'),r['id'] if names[r['name']]>1 else r['name']]))
            values=dict(m,pol=pol,file=r['name'],layer=layer.get('name') or Path(r['name']).stem,
                        folder=Path(r['id']).parent.name or self.cat.root.name,path=r['id'],
                        column=labels[layer['y']],side='[R]' if layer.get('side')=='right' else '[L]')
            paths.append((format_label(self.cfg,values,layer.get('name') or label),array,layer))
        return list(pl.curves(paths,self.cfg))

    def align_right(self):
        for plot,view in self.right_views.items():
            view.setGeometry(plot.vb.sceneBoundingRect())
            view.linkedViewChanged(plot.vb,pg.ViewBox.XAxis)

    def balance_panels(self):
        n=len(self.plots)
        if n<2: return
        rect=self.graph.ci.layout.contentsRect()
        for i,plot in enumerate(self.plots):
            if self.cfg['mode']=='上下并排':
                plot.setPreferredHeight(max(1,(rect.height()-60)/n)+(60 if i==n-1 else 0))
            elif self.cfg['mode']=='左右并排':
                plot.setPreferredWidth(max(1,(rect.width()-84)/n)+(84 if i==0 else 0))

    def divider(self,plot,vertical):
        line=QGraphicsLineItem(plot.vb)
        line.setPen(pg.mkPen('#243c50',width=3))
        line.setZValue(100)
        line.setAcceptedMouseButtons(Qt.NoButton)
        def align():
            rect=plot.vb.rect()
            if vertical: line.setLine(0,2,rect.width(),2)
            else: line.setLine(2,0,2,rect.height())
        plot.vb.sigResized.connect(align)
        align()
        plot.divider=line

    def draw(self):
        for plot,view in self.right_views.items():
            plot.vb.sigResized.disconnect(self.align_right)
            plot.getAxis('right').unlinkFromView()
            view.setXLink(None)
            view.clear()
            self.graph.scene().removeItem(view)
            view.close()
        self.right_views.clear()
        self.curve_items.clear()
        self.guides.clear_notes()
        self.guides.lines.clear()
        self.plots=[]
        self.graph.clear()
        title=self.cfg.get('title','').strip()
        self.chart_title.setText(title)
        self.chart_title.setVisible(bool(title and self.compared()))
        if self.mode.value(): self.statusBar().showMessage(f'显示 {len(self.compared())} / {len(self.layers)} 个图层')
        if not self.compared():
            self.graph.addLabel(('所有图层已隐藏或缺失' if self.layers else '将左侧光谱拖到这里，或双击文件') if self.cat else '文件  →  新建项目或打开项目',color='#617990',size='14pt')
            return
        cfg=self.cfg
        try:
            visible=[j for j,l in enumerate(self.layers) if l['visible'] and l['id'] in self.cat.files]
            data=self.data()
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
                    plot=self.graph.addPlot(row=i if vertical else 0,col=i if horizontal else 0,
                                            viewBox=FixedView(),enableMenu=False)
                    frame_plot(plot)
                    self.plots.append(plot)
                    plot.right_only=not horizontal and not dual and side=='right'
                    bottom=not vertical or i==len(data)-1
                    plot.showGrid(x=True,y=True,alpha=0.12)
                    plot.getAxis('bottom').setHeight(60)
                    plot.setLabel('bottom',pl.axis(cfg,'x'))
                    plot.showAxis('bottom',bottom)
                    plot.showAxis('left',not plot.right_only and not (horizontal and i))
                    plot.showAxis('right',dual or plot.right_only)
                    header=cfg.get('legend_header','').strip()
                    if cfg.get('legend_show',True) and (header or any(r[0] for r in ([data[i]] if separate else data))):
                        plot.addLegend(offset=POSITIONS[cfg.get('legend_position','upper left')],labelTextColor='#20384c')
                        if header:
                            legend=plot.legend
                            legend.heading=pg.LabelItem(escape(header),bold=True,color='#152c40',justify='left')
                            legend.layout.addItem(pg.LabelItem(''),0,0)
                            legend.layout.addItem(legend.heading,0,1)
                            legend.updateSize()
                    if vertical:
                        plot.setXRange(*shared,padding=0)
                        if i: plot.setXLink(self.plots[0])
                        if len(sides)>1:
                            plot.layout.setContentsMargins(84 if plot.right_only else 0,0,0 if plot.right_only else 84,0)
                    elif bounds:=pl.limits(cfg,'x'): plot.setXRange(*bounds,padding=0)
                    if horizontal:
                        plot.setYRange(*shared,padding=0)
                        if i: plot.setYLink(self.plots[0])
                        else:
                            plot.getAxis('left').setWidth(84)
                            plot.setLabel('left',pl.common_label(data,cfg))
                    if separate and i:
                        self.divider(plot,vertical)
                    if dual:
                        view=FixedView()
                        self.right_views[plot]=view
                        self.graph.scene().addItem(view)
                        plot.getAxis('right').linkToView(view)
                        view.setXLink(plot.vb)
                        view.setZValue(-1)
                        plot.vb.sigResized.connect(self.align_right)
                        self.align_right()
                        if not pl.limits(cfg,'x'):
                            import numpy as np
                            plot.setXRange(min(np.nanmin(r[1]) for r in data),max(np.nanmax(r[1]) for r in data))
                    for axis in ([] if horizontal else sides if dual else [side]):
                        k='y2' if axis=='right' else 'y'
                        plot.getAxis(axis).setWidth(84)
                        plot.setLabel(axis,pl.axis(cfg,k))
                        target=view if dual and axis=='right' else plot.vb
                        if bounds:=pl.limits(cfg,k): target.setYRange(*bounds,padding=0)
                style=dict(zip(['-','--',':','-.'],[Qt.SolidLine,Qt.DashLine,Qt.DotLine,Qt.DashDotLine]))
                label=name+(' [R]' if side=='right' else ' [L]') if dual and 'legend_fields' not in cfg else name
                curve=pg.PlotDataItem(x,y,name=escape(label) if label else None,pen=pg.mkPen(c,width=lw,style=style[ls]),autoDownsample=True)
                if dual and side=='right':
                    view.addItem(curve)
                    if plot.legend and label: plot.legend.addItem(curve,escape(label))
                else: plot.addItem(curve)
                self.curve_items[visible[i]]=curve
            self.balance_panels()
            self.guides.paint_lines()
        except Exception as exc: self.statusBar().showMessage(str(exc))
