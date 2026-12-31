"""Baseline SNR of a single original spectrum. No display transforms or fit data."""
from .ui_language import ui_message, ui_text
from pathlib import Path
import sqlite3

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)
from .fit_models import fingerprint
from .spectra import read
from .theme import theme_tokens
from .inspector import InspectorPage

BASELINES = ("常数基线", "线性基线", "零基线")


def measure(x, y, signal, noise, baseline=0, negative=False):
    valid = np.isfinite(x) & np.isfinite(y)

    def region(pair):
        lo, hi = pair
        if not np.isfinite(pair).all() or lo >= hi:
            raise ValueError("区间起点应小于终点")
        return valid & (x >= lo) & (x <= hi)

    sig = region(signal)
    if not sig.any():
        raise ValueError("信号区没有有效点")
    mask = np.zeros(len(x), bool)
    for pair in noise:
        part = region(pair)
        if not part.any():
            raise ValueError("噪声区没有有效点")
        mask |= part
    n = int(mask.sum())
    linear = baseline == 1
    if n <= (2 if linear else 1):
        raise ValueError("线性基线至少需要 3 个噪声点" if linear else "至少需要 2 个噪声点")
    xn, yn = x[mask], y[mask]
    center = float(xn.mean())
    mean = float(yn.mean())
    slope = 0.
    if linear:
        dx = xn-center
        if not np.ptp(xn):
            raise ValueError("噪声区横坐标不足以确定斜率")
        slope = float(dx @ (yn-mean) / (dx @ dx))
    # A zero reference changes the peak height only. Noise is still a sample SD.
    corrected = yn-mean-slope*(xn-center)
    sigma = float(np.linalg.norm(corrected)/np.sqrt(n-(2 if linear else 1)))
    if not np.isfinite(sigma) or sigma <= 16*np.finfo(float).eps*np.max(np.abs(yn)):
        raise ValueError("噪声标准差为零或过小，请重新选择无峰区")
    line = (0. if baseline == 2 else mean)+slope*(x-center)
    height = (y[sig]-line[sig])*(-1 if negative else 1)
    idx = int(np.flatnonzero(sig)[np.argmax(height)])
    peak = float(height.max())
    if not np.isfinite(peak/sigma) or peak <= 0:
        raise ValueError("未找到有效峰高，请核对信号区和峰方向")
    result = dict(signal=signal, noise=noise, baseline=baseline, negative=negative,
                  snr=peak/sigma, peak=peak, position=float(x[idx]), reference=float(line[idx]),
                  sigma=sigma, n=n, signal_n=int(sig.sum()))
    return result, line, corrected


def baseline_index(saved):
    index = saved.get("baseline",0)
    return index if isinstance(index,int) and 0<=index<len(BASELINES) else 0


def valid_interval(pair):
    return (isinstance(pair,(list,tuple)) and len(pair)==2
            and all(isinstance(x,(int,float)) and np.isfinite(x) for x in pair))


def summary(r):
    return (f"峰高 {r['peak']:.6g}   ·   峰位 {r['position']:.7g}\n"
            f"噪声 σ {r['sigma']:.6g}   ·   基线值 {r['reference']:.6g}\n"
            f"信号 {r['signal_n']} 点   ·   噪声 {r['n']} 点")


class SNRDialog(QDialog):
    def __init__(self, panel, key, labels, data, xcol, ycol, saved):
        super().__init__(panel)
        self.setWindowTitle(ui_message(f"基线法 · {Path(key).name} · {labels[ycol]}"))
        self.resize(850, 645)
        self.x, self.y = data[:,xcol], data[:,ycol]
        self.columns = dict(x=xcol,y=ycol,digest=fingerprint(data,xcol,ycol))
        xs = self.x[np.isfinite(self.x) & np.isfinite(self.y)]
        if len(xs)<2 or not np.ptp(xs):
            raise ValueError("有效数据不足，请检查 X/Y 列")
        lo,hi = float(xs.min()),float(xs.max())
        span = hi-lo
        saved = saved or {}
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.baseline = QComboBox()
        self.baseline.addItems(BASELINES)
        self.baseline.setCurrentIndex(baseline_index(saved))
        self.direction = QComboBox()
        self.direction.addItems(["正峰","负峰"])
        self.direction.setCurrentIndex(int(saved.get("negative",False)))
        row.addWidget(self.baseline)
        row.addWidget(self.direction)
        row.addStretch()
        self.score = QLabel()
        self.score.setProperty("role", "score")
        row.addWidget(self.score)
        layout.addLayout(row)
        tokens = theme_tokens()
        self._tokens = tokens
        self.plot = pg.PlotWidget(background=tokens["plot_bg"],enableMenu=False)
        for axis_name in ("bottom", "left"):
            axis = self.plot.getAxis(axis_name)
            axis.setPen(tokens["plot_fg"])
            axis.setTextPen(tokens["plot_fg"])
        self.plot.setLabel("bottom",labels[xcol])
        self.plot.setLabel("left",labels[ycol])
        curve_color = tokens["plot_fg"] if tokens["is_dark"] else "#243e52"
        self.plot.plot(self.x,self.y,pen=pg.mkPen(curve_color,width=1.3),connect="finite")
        self.plot.setXRange(lo,hi,padding=.02)
        self.line = self.plot.plot(pen=pg.mkPen("#12856c",width=1.6,style=Qt.DashLine))
        self.marker = self.plot.plot(pen=None,symbol="o",symbolSize=8,symbolBrush=tokens["accent"])
        layout.addWidget(self.plot,1)
        layout.addWidget(QLabel(ui_text("拖动色块或边界，也可输入区间。请确认橙色区域无峰。绿色虚线为基线。")))
        grid = QGridLayout()
        layout.addLayout(grid)
        self.second = QCheckBox(ui_text("噪声区 2"))
        noise = saved.get("noise")
        if not isinstance(noise,(list,tuple)) or len(noise) not in (1,2) or not all(map(valid_interval,noise)):
            noise = [[lo,lo+.1*span]]
        self.second.setChecked(len(noise)==2)
        self.regions = []
        self.fields = []
        noise = list(noise)
        if len(noise)==1:
            noise.append([hi-.1*span,hi])
        signal = saved.get("signal")
        intervals = [signal if valid_interval(signal) else [lo+.12*span,hi],*noise]
        for i,pair in enumerate(intervals):
            color = (tokens["accent_text"] if i==0 else tokens["highlight_text"]) if tokens["is_dark"] else ("#1176ae" if i==0 else "#c06b16")
            brush = pg.mkColor(color)
            brush.setAlpha(34)
            band = pg.LinearRegionItem(values=pair,brush=brush,pen=pg.mkPen(color,width=1.5),
                                       swapMode="sort")
            self.plot.addItem(band,ignoreBounds=True)
            self.regions.append(band)
            title = self.second if i==2 else QLabel(ui_text(("信号区","噪声区 1")[i]))
            title.setStyleSheet(f"color:{color}")
            grid.addWidget(title,i,0)
            edits = [QLineEdit(str(v)) for v in pair]
            self.fields.append(edits)
            for j,edit in enumerate(edits):
                grid.addWidget(edit,i,j+1)
                edit.textChanged.connect(self.update_result)
            band.sigRegionChanged.connect(lambda _,k=i:self.dragged(k))
        self.details = QLabel()
        grid.addWidget(self.details,0,3,3,1)
        self.hist = pg.PlotWidget(background=tokens["plot_bg"],enableMenu=False)
        for axis_name in ("bottom", "left"):
            axis = self.hist.getAxis(axis_name)
            axis.setPen(tokens["plot_fg"])
            axis.setTextPen(tokens["plot_fg"])
        self.hist.setMaximumHeight(115)
        self.hist.setLabel("bottom","噪声偏差")
        self.hist.setLabel("left","点数")
        layout.addWidget(self.hist)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        self.save_button=buttons.button(QDialogButtonBox.Save)
        self.save_button.setText(ui_text("保存当前列结果"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.baseline.currentIndexChanged.connect(self.update_result)
        self.direction.currentIndexChanged.connect(self.update_result)
        self.second.toggled.connect(self.update_result)
        self.update_result()

    def dragged(self,i):
        for field,value in zip(self.fields[i],self.regions[i].getRegion()):
            field.blockSignals(True)
            field.setText(f"{value:.12g}")
            field.blockSignals(False)
        self.update_result()

    def update_result(self):
        self.result_data=None
        self.save_button.setEnabled(False)
        count=3 if self.second.isChecked() else 2
        self.regions[2].setVisible(count==3)
        for field in self.fields[2]:
            field.setEnabled(count==3)
        self.hist.clear()
        try:
            ranges=[]
            for fields,band in zip(self.fields[:count],self.regions):
                pair=[float(edit.text()) for edit in fields]
                if not np.isfinite(pair).all() or pair[0]>=pair[1]:
                    raise ValueError("请核对区间上下限")
                ranges.append(pair)
                band.blockSignals(True)
                try:
                    band.setRegion(pair)
                finally:
                    band.blockSignals(False)
            r,line,noise=measure(self.x,self.y,ranges[0],ranges[1:],self.baseline.currentIndex(),
                                 self.direction.currentIndex()==1)
        except ValueError as exc:
            self.line.clear()
            self.marker.clear()
            self.score.setText("SNR  —")
            self.details.setText(ui_message("请填写有效数值" if "convert" in str(exc) else str(exc)))
            return
        self.score.setText(ui_message(f"SNR  {r['snr']:.6g}"))
        self.details.setText(ui_message(summary(r)))
        self.line.setData(self.x,line,connect="finite")
        self.marker.setData([r["position"]],[r["reference"]+(-1 if r["negative"] else 1)*r["peak"]])
        hist,edges=np.histogram(noise,bins=min(60,max(5,int(np.sqrt(len(noise))))))
        self.hist.plot(edges,hist,stepMode="center",fillLevel=0,brush="#c58547",pen=self._tokens["plot_bg"])
        self.result_data=dict(r,**self.columns)
        self.save_button.setEnabled(True)

    def accept(self):
        if self.result_data is not None:
            super().accept()


class SNRPanel(InspectorPage):
    def __init__(self,host):
        super().__init__()
        self.host=host
        layout=QVBoxLayout(self.widget())
        layout.setContentsMargins(6,4,6,4)
        row=QHBoxLayout()
        self.columns=[]
        for label in ("X","Y"):
            row.addWidget(QLabel(label))
            box=QComboBox()
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.currentIndexChanged.connect(self.display)
            row.addWidget(box,1)
            self.columns.append(box)
        layout.addLayout(row)
        self.score=QLabel()
        self.score.setProperty("role", "score")
        self.details=QLabel()
        self.details.setWordWrap(True)
        layout.addWidget(self.score)
        layout.addWidget(self.details,1)
        self.button=QPushButton(ui_text("基线法 · 选择区间"))
        self.button.setObjectName("primary")
        self.button.clicked.connect(self.analyze)
        layout.addWidget(self.button)
        self.key=None

    def refresh(self):
        if self.host.info_tabs.currentWidget()!=self:
            return
        rows=self.host.selected() if self.host.cat else []
        self.key=rows[0]["id"] if len(rows)==1 else None
        self.button.setEnabled(False)
        self.score.setText("SNR  —")
        self.details.setText(ui_text("请选择一份实验光谱"))
        for box in self.columns:
            box.blockSignals(True)
            box.clear()
        try:
            if not self.key:
                return
            cat=self.host.cat
            self.labels,self.data=read(cat.path(rows[0]))
            self.records=cat.snr_records(self.key)
            latest=self.records[0] if self.records else dict(x=0,y=1)
            for box,k in zip(self.columns,("x","y")):
                box.setProperty("userItems", True)
                box.addItems(self.labels)
                box.setCurrentIndex(latest[k] if latest[k]<len(self.labels) else -1)
            self.display()
        except (ValueError,OSError,sqlite3.Error) as exc:
            self.details.setText(ui_message(str(exc)))
        finally:
            for box in self.columns:
                box.blockSignals(False)

    def display(self):
        x,y=[box.currentIndex() for box in self.columns]
        valid=min(x,y)>=0 and x!=y
        self.button.setEnabled(valid)
        self.score.setText("SNR  —")
        self.saved=None
        if not valid:
            self.details.setText(ui_text("请选择不同的 X 和 Y 列"))
            return
        self.details.setText(ui_text("选择信号峰和无峰噪声区，按原始数据计算。"))
        for r in self.records:
            if (r["x"],r["y"])!=(x,y):
                continue
            if fingerprint(self.data,x,y)!=r["digest"]:
                self.details.setText(ui_text("原始数据已变化，请重新选择区间。"))
                return
            self.saved=r
            self.score.setText(ui_message(f"SNR  {r['snr']:.6g}  ·  {BASELINES[baseline_index(r)]}"))
            self.details.setText(ui_message(summary(r)))
            return

    def analyze(self):
        try:
            cat=self.host.cat
            key=self.key
            dialog=SNRDialog(self,key,self.labels,self.data,*(b.currentIndex() for b in self.columns),self.saved)
            try:
                if not dialog.exec():
                    return
                r=dialog.result_data
            finally:
                dialog.deleteLater()
            if key!=self.key or cat!=self.host.cat or key not in cat.files:
                raise ValueError("当前光谱已变化，请重新选择")
            _,data=read(cat.path(cat.files[key]))
            if max(r["x"],r["y"])>=data.shape[1] or fingerprint(data,r["x"],r["y"])!=r["digest"]:
                raise ValueError("原始数据已变化，请刷新后重新计算")
            cat.save_snr(key,r)
            self.refresh()
        except (ValueError,OSError,sqlite3.Error) as exc:
            QMessageBox.warning(self,ui_text("信噪比"),ui_message(str(exc)))
