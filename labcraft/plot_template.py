"""Select which plot preferences a named template owns."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from . import plotting as pl
from .legend import SEPARATORS
from .ui_language import ui_text


GROUPS=(
    ('图表标题',('title',)),
    ('曲线排列方式',('mode',)),
    ('X 轴标题与单位',('x','xu')),
    ('左 Y 轴标题与单位',('y','yu')),
    ('右 Y 轴标题与单位',('y2','y2u')),
    ('X 轴范围',('xr',)),
    ('左 Y 轴范围',('yr',)),
    ('右 Y 轴范围',('y2r',)),
    ('坐标轴与外边距',('spacing',)),
    ('绘图区字号',('fonts',)),
    ('图例显示与位置',('legend_show','legend_position')),
    ('图例字段与分隔符',('legend_fields','legend_prefix','legend_separator')),
    ('图例首行说明',('legend_header',)),
    ('残差排列方式',('split_residuals',)),
)
TEMPLATE_KEYS=tuple(k for _,keys in GROUPS for k in keys)


def custom_keys(cfg):
    defaults=dict(pl.defaults,legend_show=True,legend_position='upper left',
                  legend_header='',legend_prefix=False,legend_separator=SEPARATORS[0],
                  split_residuals=False,spacing={},fonts=pl.FONT_DEFAULTS)
    values=dict(cfg,fonts=pl.fonts(cfg))
    return {k for k in TEMPLATE_KEYS if k in values and values[k]!=defaults.get(k)}


class TemplateDialog(QDialog):
    def __init__(self,parent,cfg):
        super().__init__(parent)
        self.setWindowTitle(ui_text('保存当前绘图设置为模板…'))
        layout=QVBoxLayout(self)
        row=QHBoxLayout()
        row.addWidget(QLabel(ui_text('模板名称')))
        self.name=QLineEdit()
        self.name.installEventFilter(self)
        row.addWidget(self.name)
        layout.addLayout(row)
        layout.addWidget(QLabel(ui_text('应用模板时，仅更新勾选的设置。')))
        tools=QHBoxLayout()
        self.checks={}
        self.custom=custom_keys(cfg)
        for label,shortcut,keys in [('全选','Ctrl+A',TEMPLATE_KEYS),('全不选','Ctrl+D',()),
                                    ('只选自定义','',self.custom)]:
            button=QPushButton(ui_text(label)+('  '+shortcut if shortcut else ''))
            button.setAutoDefault(False)
            if shortcut: button.setShortcut(shortcut)
            button.clicked.connect(lambda checked=False,keys=keys:self.select_keys(keys))
            tools.addWidget(button)
        layout.addLayout(tools)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        body=QWidget()
        grid=QGridLayout(body)
        grid.setColumnStretch(0,1)
        for i,(label,keys) in enumerate(GROUPS):
            box=QCheckBox(ui_text(label))
            box.setChecked(True)
            self.checks[keys]=box
            grid.addWidget(box,i,0)
            status=QLabel(ui_text('自定义' if self.custom.intersection(keys) else '默认'))
            status.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
            grid.addWidget(status,i,1)
            box.toggled.connect(self.validate_selection)
        scroll.setWidget(body)
        layout.addWidget(scroll)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        self.save_button=buttons.button(QDialogButtonBox.Save)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.name.textChanged.connect(self.validate_selection)
        self.validate_selection()
        self.resize(max(410,self.sizeHint().width()),min(640,int(self.screen().availableGeometry().height()*.85)))

    def eventFilter(self,obj,event):
        # The name editor normally consumes Ctrl+A before the dialog shortcut.
        if (obj is self.name and event.type()==QEvent.KeyPress
                and event.key()==Qt.Key_A and event.modifiers()==Qt.ControlModifier
                and len(self.selected_keys())!=len(TEMPLATE_KEYS)):
            self.select_keys(TEMPLATE_KEYS)
            return True
        return super().eventFilter(obj,event)

    def select_keys(self,keys):
        for group,box in self.checks.items():
            box.setChecked(any(k in keys for k in group))

    def selected_keys(self):
        return [k for group,box in self.checks.items() if box.isChecked() for k in group]

    def validate_selection(self):
        self.save_button.setEnabled(bool(self.name.text().strip() and self.selected_keys()))
