"""One live pyqtgraph scene per plot. Only the editor controls are shared."""
from copy import deepcopy
from .ui_language import ui_message
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QWidget,QLabel,QVBoxLayout
from .canvas import PlotCanvas
from .layers import Canvas
from .guides import Guides
from .plotting import defaults, layer_visible


class PlotPanel(PlotCanvas,QWidget):
    def __init__(self,board,key,data):
        super().__init__()
        self.board,self.key=board,key
        self.owner=board.host
        self.cfg=deepcopy({**defaults,**data.get('cfg',{})})
        self.layers=deepcopy(data.get('layers',[]))
        self.folded=set()
        self.index=data.get('index',0)
        self.plots=[]
        self.axis_timer=QTimer(self)
        self.axis_timer.setSingleShot(True)
        self.axis_timer.timeout.connect(self.fit_axis_labels)
        self.right_views={}
        self.curve_items={}
        self.guides=Guides(self)
        self.guides.setParent(self)
        self.guides.hide()
        self.guides.reload()
        self.graph=Canvas(self.owner.tree)
        self.graph.host=self
        self.owner.magnifier.watch(self.graph)
        self.graph.dropped.connect(lambda paths:board.drop(key,paths))
        self.graph.scene().sigMouseMoved.connect(self.position)
        self.chart_title=QLabel()
        self.chart_title.setProperty('userText',True)
        self.chart_title.setTextFormat(Qt.PlainText)
        self.chart_title.setAlignment(Qt.AlignCenter)
        self.chart_title.setWordWrap(True)
        self.chart_title.hide()
        body=QVBoxLayout(self)
        body.setContentsMargins(0,0,0,0)
        body.addWidget(self.chart_title)
        body.addWidget(self.graph,1)
        self.setMinimumSize(60,50)

    @property
    def cat(self): return self.owner.cat
    @property
    def mode(self): return self.owner.mode
    @property
    def tabs(self): return self.owner.tabs
    @property
    def recording_blocked(self): return self.owner.recording_blocked
    @recording_blocked.setter
    def recording_blocked(self,value): self.owner.recording_blocked=value
    def statusBar(self): return self.owner.statusBar()
    def snapshot(self): return self.owner.snapshot()
    def remember(self,*args): self.owner.remember(*args)
    def compared(self):
        return [self.cat.files[l['id']] for l in self.layers if layer_visible(l) and l['id'] in self.cat.files]


def active_field(name):
    return property(lambda w:getattr(w.active_plot,name),
                    lambda w,value:setattr(w.active_plot,name,value))


class PlotEditor:
    cfg=active_field('cfg')
    layers=active_field('layers')
    plots=active_field('plots')
    guides=active_field('guides')
    graph=active_field('graph')
    curve_items=active_field('curve_items')
    residual_items=active_field('residual_items')
    residual_rows=active_field('residual_rows')
    residual_plots=active_field('residual_plots')
    right_views=active_field('right_views')
    chart_title=active_field('chart_title')
    axis_width=active_field('axis_width')
    axis_height=active_field('axis_height')
    range_followers=active_field('range_followers')

    def draw(self,**kwargs):
        self.active_plot.draw(**kwargs)

    def bind_panel(self,frame):
        old=self.active_plot
        plot=frame.spec['type']=='plot'
        current=frame.content if plot else self.idle_plot
        if old is not current:
            old.index=self.stack.currentRow()
            idx=self.tabs.indexOf(old.guides)
            selected=self.tabs.currentIndex()
            self.tabs.removeTab(idx)
            old.guides.setParent(old)
            old.guides.hide()
            self.active_plot=current
            self.tabs.insertTab(idx,current.guides,'辅助线与文本')
            self.tabs.setCurrentIndex(selected)
        self.layoutMode.setEnabled(plot)
        for a in self.plot_actions: a.setEnabled(plot)
        self.fits.setEnabled(plot)
        self.snr.setEnabled(plot)
        self.tabs.setVisible(plot and bool(self.mode.value()))
        self.asset_info.setVisible(not plot and bool(self.mode.value()))
        if hasattr(self, 'lower_card'):
            self.lower_card.setVisible(bool(self.mode.value()))
        self.asset_info.setText(ui_message(frame.title.text()+'\n'+frame.spec.get('path','')))
        if frame.spec['type']=='parameter_table':
            self.asset_info.setText(ui_message('右键指定 X、Y 和误差列\n勾选参与绘图 · 双击自填 X\n从 ⋯ 刷新数据或导出 CSV'))
        if frame.spec['type']=='image' and hasattr(frame.content,'bounds'):
            bounds=frame.content.bounds
            self.asset_info.setText(ui_message(self.asset_info.text()+f'\n{bounds.width():g} × {bounds.height():g}\n滚轮缩放 · 拖动平移 · 双击适配'))
        if frame.spec['type']=='markdown' and hasattr(frame.content,'session'):
            self.asset_info.setText(ui_message(self.asset_info.text()+'\n直接编辑原文 · 停止输入后自动保存'))
        previous=self.recording_blocked
        self.recording_blocked=True
        try:
            self.sync()
            self.sync_ranges()
            for k,b in self.axes.items(): b.setText(self.cfg[k])
            self.render_layers(current.index,redraw=False)
        finally: self.recording_blocked=previous
