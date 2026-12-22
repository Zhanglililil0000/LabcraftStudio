"""Local formula editor with an optional sampled preview."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)
from . import custom_fit as cf
from .ui_language import ui_text, ui_message


EXAMPLES={
    "single": ("a, b","","a*x+b","","2, -1"),
    "multi": ("B","A, x0, sigma","B","A * exp(-0.5 * ((x-x0)/sigma)^2)","0, 1, 0, 1"),
    "complex": ("r, j","A, x0, g","r+i*j","A / (x0-x-i*g)","1, 0, 4, 0, 2"),
}


class FormulaDialog(QDialog):
    def __init__(self,parent,original=None):
        super().__init__(parent)
        self.setWindowTitle(ui_text("自定义拟合函数"))
        self.resize(550,580)
        layout=QVBoxLayout(self)
        form=self.form=QFormLayout()
        layout.addLayout(form)
        self.name=QLineEdit()
        self.kind=QComboBox()
        for label,key in zip(("普通函数","实数多峰","复数多峰"),cf.KINDS):
            self.kind.addItem(ui_text(label),key)
        self.common=QLineEdit()
        self.repeat=QLineEdit()
        self.base=QLineEdit()
        self.term=QLineEdit()
        self.base_label=QLabel()
        for label,box in (("函数名",self.name),("函数类型",self.kind),("公共参数",self.common),
                          ("每峰参数",self.repeat),(self.base_label,self.base),("单峰表达式",self.term)):
            form.addRow(ui_text(label),box)
        self.name.setPlaceholderText(ui_text("与 Igor 的 Function 名称一致"))
        help_text=QLabel(ui_text("参数按 K0 起的顺序用逗号分隔。多峰先填公共参数，再按峰重复。")+
                         "\nx   pi   i   +  −  *  /  ^    exp  log  sqrt  abs  sin  cos  tan")
        help_text.setWordWrap(True)
        layout.addWidget(help_text)
        self.values=QLineEdit()
        form.addRow(ui_text("试算参数"),self.values)
        row=QHBoxLayout()
        self.low=QLineEdit("-5")
        self.high=QLineEdit("5")
        preview=QPushButton(ui_text("预览"))
        for box in (self.low,self.high,preview): row.addWidget(box)
        form.addRow(ui_text("预览 X 范围"),row)
        self.plot=pg.PlotWidget()
        self.plot.setMinimumHeight(140)
        self.plot.setMenuEnabled(False)
        layout.addWidget(self.plot)
        self.message=QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        layout.addWidget(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        preview.clicked.connect(self.preview)
        self.inputs=(self.common,self.repeat,self.base,self.term,self.values)
        self.example=None if original else ("",)*5
        self.kind.currentIndexChanged.connect(self.change_kind)
        for field in (self.common,self.repeat,self.base,self.term,self.values,self.low,self.high):
            field.textChanged.connect(self.plot.clear)
        if original:
            self.kind.setCurrentIndex(cf.KINDS.index(original.kind))
            self.name.setText(original.name)
            self.common.setText(", ".join(original.common))
            self.repeat.setText(", ".join(original.repeat))
            self.base.setText(original.base)
            self.term.setText(original.term)
        else:
            self.kind.setCurrentIndex(1)
        self.change_kind()

    def change_kind(self):
        if tuple(box.text() for box in self.inputs)==self.example:
            self.example=EXAMPLES[self.kind.currentData()]
            for box,value in zip(self.inputs,self.example): box.setText(value)
        single=self.kind.currentData()=="single"
        self.form.setRowVisible(self.repeat,not single)
        self.form.setRowVisible(self.term,not single)
        self.base_label.setText(ui_text("表达式" if single else "背景表达式"))
        self.plot.clear()
        self.message.clear()

    @staticmethod
    def tokens(box):
        text=box.text().strip().replace("，",",")
        return tuple(s.strip() for s in text.split(",")) if text else ()

    def formula(self,preview=False):
        kind=self.kind.currentData()
        multi=kind!="single"
        name=self.name.text().strip() or ("Preview" if preview else "")
        return cf.Formula(name,kind,self.tokens(self.common),self.tokens(self.repeat) if multi else (),
                          self.base.text().strip() or ("0" if multi else ""),
                          self.term.text().strip() if multi else "")

    def preview(self):
        from .fit_models import response
        try:
            model=self.formula(True)
            try:
                lo,hi=float(self.low.text()),float(self.high.text())
                values=list(map(float,self.tokens(self.values)))
            except ValueError:
                raise ValueError("请填写试算参数与递增的 X 范围") from None
            if not lo<hi or not np.isfinite(hi-lo):
                raise ValueError("请填写试算参数与递增的 X 范围")
            x=np.linspace(lo,hi,401)
            z=response(x,values,model=model)
            self.plot.plot(x,z if cf.real_model(model) else abs(z)**2,clear=True)
            self.plot.autoRange()
            self.message.setText(ui_text("拟合值" if cf.real_model(model) else "拟合强度"))
        except ValueError as exc:
            self.plot.clear()
            self.message.setText(ui_message(str(exc)))

    def accept(self):
        try:
            self.result_model=self.formula()
        except ValueError as exc:
            self.message.setText(ui_message(str(exc)))
            return
        super().accept()
