"""Export selected SFG response columns without changing the source spectrum."""
from .ui_language import ui_message, ui_text
from pathlib import Path
import math
import re

import numpy as np
from PySide6.QtCore import QSaveFile, QIODevice
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
)
from .catalog import valid_name
from .custom_fit import Formula, name_of, real_model, restore
from .fit_models import VOIGT, MODEL, OUTPUTS, response

MAX_POINTS = 1000000


def sampling(x, mode, start, stop, count, step):
    if mode == 0:
        return x
    a,b = float(start), float(stop)
    if not math.isfinite(b-a) or a == b:
        raise ValueError("起点和终点应为不同的有限数值")
    if mode == 1:
        if not 2 <= count <= MAX_POINTS:
            raise ValueError("点数应在 2 到 1000000 之间")
        return np.linspace(a,b,count)
    spacing = float(step)
    if not math.isfinite(spacing) or spacing <= 0:
        raise ValueError("步长必须大于零")
    intervals = abs(b-a)/spacing
    if not 1 <= intervals < MAX_POINTS:
        raise ValueError("请调整步长，保证点数在 2 到 1000000 之间")
    n = math.floor(intervals+1e-10)
    if n >= MAX_POINTS:
        raise ValueError("点数超过上限")
    grid = a+np.arange(n+1)*math.copysign(spacing,b-a)
    if abs(intervals-n)<1e-10:
        grid[-1]=b
    return grid


def write_csv(path,x,values,component,selected,model=MODEL,*,held=None):
    z=response(x,values,component,model,held=held)
    if real_model(model) and set(selected)!={"Fit"}:
        raise ValueError("实数函数仅输出拟合值")
    intensity=z if real_model(model) else abs(z)**2
    if model==VOIGT and any(v<0 for v in values[4::4]) and set(selected)&{"Real","Imag"}:
        z=response(x,values,component,model,helper=True,held=held)
    fields={"Fit":lambda:intensity,"Intensity":lambda:intensity,"Real":lambda:z.real,"Imag":lambda:z.imag}
    if not selected:
        raise ValueError("请至少选择一项输出")
    data=np.column_stack([x]+[fields[k]() for k in selected])
    if not np.isfinite(data).all():
        raise ValueError("结果包含非有限值，请检查参数与范围")
    custom=isinstance(model,Formula)
    background="_Background" if custom else "_NR"
    suffix="" if component is None else (background if component==0 else f"_Peak{component}")
    header=("X," if custom else "Wavenumber_cm-1,")+",".join(k+suffix for k in selected)
    dest=QSaveFile(str(path))
    if not dest.open(QIODevice.WriteOnly):
        raise OSError(dest.errorString())
    try:
        from io import StringIO
        for start in range(0,len(data),8192):
            buf=StringIO()
            np.savetxt(buf,data[start:start+8192],delimiter=",",fmt="%.17g",
                       header=header if start==0 else "",comments="")
            chunk=buf.getvalue().encode("utf8")
            if dest.write(chunk)!=len(chunk):
                raise OSError(dest.errorString())
        if not dest.commit():
            raise OSError(dest.errorString())
    except Exception:
        dest.cancelWriting()
        raise


class ExportDialog(QDialog):
    def __init__(self,parent,record,x,component,source):
        super().__init__(parent)
        self.setWindowTitle(ui_text("导出拟合数据 · CSV"))
        self.setMinimumWidth(470)
        self.record,self.component,self.source=record,component,source
        self.x=x[np.isfinite(x)]
        if not len(self.x):
            raise ValueError("没有有效的横坐标")
        form=QFormLayout(self)
        model=restore(record)
        background="背景" if isinstance(model,Formula) else "非共振"
        part="总谱" if component is None else (background if component==0 else f"峰 {component}")
        form.addRow(ui_text("拟合记录"),QLabel(record["name"]+" · "+ui_message(part)))
        form.addRow(ui_text("函数"),QLabel(name_of(model)))
        row=QHBoxLayout()
        self.fields={}
        outputs=[("Fit","拟合值")] if real_model(model) else zip(("Intensity","Real","Imag"),OUTPUTS)
        for key,label in outputs:
            box=QCheckBox(ui_text(label))
            box.setChecked(True)
            row.addWidget(box)
            self.fields[key]=box
        form.addRow(ui_text("输出列"),row)
        self.mode=QComboBox()
        self.mode.addItems(["原始采样点","等间距 · 指定点数","等间距 · 指定步长"])
        form.addRow(ui_text("采样方式"),self.mode)
        self.start=QLineEdit(str(float(self.x[0])))
        self.stop=QLineEdit(str(float(self.x[-1])))
        self.count=QSpinBox()
        self.count.setRange(2,MAX_POINTS)
        self.count.setValue(len(self.x))
        self.step=QLineEdit("0.1")
        for title,box in (("起点 (cm⁻¹)",self.start),("终点 (cm⁻¹)",self.stop),
                          ("点数（含两端）",self.count),("步长 (cm⁻¹)",self.step)):
            form.addRow(title,box)
        self.hint=QLabel()
        form.addRow(ui_text("实际采样"),self.hint)
        self.mode.currentIndexChanged.connect(self.update_grid)
        self.count.valueChanged.connect(self.update_grid)
        for edit in (self.start,self.stop,self.step):
            edit.textChanged.connect(self.update_grid)
        self.update_grid()
        row=QHBoxLayout()
        self.folder=QLineEdit(str(source.parent))
        row.addWidget(self.folder)
        browse=QPushButton(ui_text("浏览…"))
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        form.addRow(ui_text("保存位置"),row)
        stem=re.sub(r'[<>:"/\\|?*\x00-\x1f]',"_",f"{source.stem}_{record['name']}_{part}")
        self.filename=QLineEdit(stem+".csv")
        form.addRow(ui_text("文件名"),self.filename)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def browse(self):
        folder=QFileDialog.getExistingDirectory(self,ui_text("保存位置"),self.folder.text())
        if folder:
            self.folder.setText(folder)

    def grid(self):
        return sampling(self.x,self.mode.currentIndex(),self.start.text(),self.stop.text(),
                        self.count.value(),self.step.text())

    def update_grid(self):
        mode=self.mode.currentIndex()
        self.start.setEnabled(mode!=0)
        self.stop.setEnabled(mode!=0)
        self.count.setEnabled(mode==1)
        self.step.setEnabled(mode==2)
        try:
            x=self.grid()
            self.hint.setText(ui_message(f"{len(x)} 点 · {x[0]:.10g} → {x[-1]:.10g} cm⁻¹"))
        except ValueError:
            self.hint.setText(ui_text("请检查采样范围、点数或步长"))

    def accept(self):
        try:
            x=self.grid()
            name=self.filename.text().strip()
            folder=Path(self.folder.text().strip())
            if not folder.is_absolute() or not folder.is_dir():
                raise ValueError("请选择有效的保存目录")
            stem=name[:-4] if name.lower().endswith(".csv") else name
            if not valid_name(stem):
                raise ValueError("请填写有效的文件名")
            path=folder/(name if name.lower().endswith(".csv") else name+".csv")
            if path.is_symlink() or (path.exists() and path.samefile(self.source)):
                raise ValueError("不能覆盖源光谱或链接文件")
            selected=[k for k,v in self.fields.items() if v.isChecked()]
            if not selected:
                raise ValueError("请至少选择一项输出")
            if path.exists() and QMessageBox.question(self,ui_text("覆盖文件"),ui_message(f"覆盖已有文件 {path}？"),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
                return
            write_csv(path,x,self.record["values"],self.component,selected,restore(self.record),
                      held=self.record.get("held"))
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,ui_text("无法导出"),ui_message(str(exc)))
            return
        self.parent().host.statusBar().showMessage(ui_message(f"已导出至 {path}"),6000)
        super().accept()
