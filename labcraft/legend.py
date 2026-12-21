from .ui_language import ui_text
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLineEdit,QCheckBox,QLabel,QComboBox,QPushButton,QScrollArea)
from PySide6.QtCore import Qt
from .history import editing

FIELDS={
    'kind':'数据类型','rate':'激光重复频率','excitation':'激发波长 (nm)',
    'sample':'样品','pol':'偏振','concentration':'浓度','temp':'温度',
    'date':'实验日期','conditions':'实验条件','vis':'VIS / NIR','ir':'IR',
    'angle':'入射角','time':'采集时间','ref':'参考 / 归一化','note':'备注',
    'layer':'图层名','file':'文件名','folder':'文件夹','path':'相对路径',
    'column':'Y 列名','side':'左右轴'}
DEFAULT=['sample','pol','concentration','file','side']
POSITIONS={'upper left':(12,12),'upper right':(-12,12),
           'lower left':(12,-12),'lower right':(-12,-12)}
SEPARATORS=[' · ',' | ',' / ','  ']


def legend_position(cfg):
    position=cfg.get('legend_position')
    return position if isinstance(position,str) and position in POSITIONS else 'upper left'


def legend_separator(cfg):
    separator=cfg.get('legend_separator')
    return separator if separator in SEPARATORS else SEPARATORS[0]


def format_label(cfg,values,legacy):
    if 'legend_fields' not in cfg: return legacy
    parts=[]
    for key in cfg['legend_fields']:
        value=str(values.get(key) or '').strip()
        if value and key in FIELDS:
            parts.append(f'{FIELDS[key]} {value}' if cfg.get('legend_prefix') else value)
    return legend_separator(cfg).join(parts)


class LegendPanel(QScrollArea):
    def __init__(self,host):
        super().__init__()
        self.host=host
        self.setWidgetResizable(True)
        panel=QWidget()
        self.setWidget(panel)
        layout=QVBoxLayout(panel)
        head=QHBoxLayout()
        self.enabled=QCheckBox(ui_text('显示图例'))
        self.prefix=QCheckBox(ui_text('显示字段名'))
        head.addWidget(self.enabled)
        head.addWidget(self.prefix)
        layout.addLayout(head)
        self.header=QLineEdit()
        self.header.setPlaceholderText(ui_text('图例首行说明（可选）'))
        self.header.editingFinished.connect(self.set_header)
        layout.addWidget(self.header)
        grid=QGridLayout()
        self.checks={}
        for i,(key,title) in enumerate(FIELDS.items()):
            box=QCheckBox(ui_text(title))
            self.checks[key]=box
            grid.addWidget(box,i//2,i%2)
            box.toggled.connect(self.fields_changed)
        layout.addLayout(grid)
        row=QHBoxLayout()
        self.position=QComboBox()
        self.position.addItems([ui_text(item) for item in ['左上','右上','左下','右下']])
        self.separator=QComboBox()
        self.separator.addItems([ui_text(item) for item in ['中点','竖线','斜线','空格']])
        row.addWidget(QLabel(ui_text('位置')))
        row.addWidget(self.position)
        row.addWidget(QLabel(ui_text('分隔')))
        row.addWidget(self.separator)
        layout.addLayout(row)
        reset=QPushButton(ui_text('恢复默认图例'))
        reset.clicked.connect(self.reset)
        layout.addWidget(reset)
        layout.addStretch()
        self.enabled.toggled.connect(self.appearance)
        self.prefix.toggled.connect(self.fields_changed)
        self.position.currentIndexChanged.connect(self.appearance)
        self.separator.currentIndexChanged.connect(self.fields_changed)
        self.sync()

    def sync(self):
        cfg=self.host.cfg
        self.header.setText(cfg.get('legend_header',''))
        widgets=[self.enabled,self.prefix,self.position,self.separator,*self.checks.values()]
        for box in widgets: box.blockSignals(True)
        self.enabled.setChecked(cfg.get('legend_show',True))
        self.prefix.setChecked(cfg.get('legend_prefix',False))
        self.position.setCurrentIndex(list(POSITIONS).index(legend_position(cfg)))
        self.separator.setCurrentIndex(SEPARATORS.index(legend_separator(cfg)))
        for k,box in self.checks.items():
            box.setChecked(k in cfg.get('legend_fields',DEFAULT))
        for box in widgets: box.blockSignals(False)

    @editing('图例首行说明')
    def set_header(self):
        text=self.header.text().strip()
        if text!=self.host.cfg.get('legend_header',''):
            self.host.cfg['legend_header']=text
            self.redraw()

    def redraw(self):
        ranges=self.host.view_ranges()
        self.host.draw()
        self.host.restore_view(ranges)

    @editing('图例字段')
    def fields_changed(self):
        self.host.cfg.update(legend_fields=[k for k,b in self.checks.items() if b.isChecked()],
            legend_prefix=self.prefix.isChecked(),legend_separator=SEPARATORS[self.separator.currentIndex()])
        self.redraw()

    @editing('图例显示')
    def appearance(self):
        self.host.cfg.update(legend_show=self.enabled.isChecked(),
            legend_position=list(POSITIONS)[self.position.currentIndex()])
        self.redraw()

    @editing('恢复默认图例')
    def reset(self):
        for key in list(self.host.cfg):
            if key.startswith('legend_'): del self.host.cfg[key]
        self.sync()
        self.redraw()
