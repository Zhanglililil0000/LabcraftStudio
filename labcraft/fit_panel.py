"""Spectrum-bound records and ordinary, recipe-compatible derived layers."""
from .ui_language import ui_message, ui_text
from pathlib import Path
import sqlite3

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QDialog, QDialogButtonBox,
    QLineEdit, QSpinBox, QMessageBox, QPlainTextEdit, QAbstractItemView,
)

from . import fit_models as models, custom_fit as cf
from .igor import ordinary_fit
from .global_fit import function_name, parse_global, projection, summary
from PySide6.QtWidgets import QInputDialog, QToolButton, QMenu
from .history import editing
from .inspector import InspectorPage
from .spectra import read


def fill_picker(box,items,archive=True):
    box.clear()
    for key in models.SOURCES:
        title=models.TITLES.get(key)
        box.addItem((title+" · " if title else "")+cf.name_of(key),key)
    for model in items:
        box.addItem(model.name+" · "+ui_text("自定义"),model)
    if archive:
        box.addItem(ui_text("仅保存参数"),cf.ARCHIVE)


def model_picker():
    box=QComboBox()
    box.setProperty("userItems",True)
    try:
        items=cf.read_library()
    except (OSError,ValueError) as exc:
        items=[]
        box.setToolTip(str(exc))
    fill_picker(box,items)
    return box


def library(parent):
    from .formula_dialog import FormulaDialog
    dialog=QDialog(parent)
    dialog.setWindowTitle(ui_text("拟合函数库"))
    dialog.resize(660,500)
    layout=QVBoxLayout(dialog)
    picker=QComboBox()
    picker.setProperty("userItems",True)
    layout.addWidget(picker)
    description=QLabel()
    description.setWordWrap(True)
    layout.addWidget(description)
    path=QLabel()
    path.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(path)
    source=QPlainTextEdit()
    source.setReadOnly(True)
    layout.addWidget(source)
    row=QHBoxLayout()
    layout.addLayout(row)
    create,edit,delete,folder=[QPushButton(ui_text(t)) for t in
                               ("新建函数","编辑","删除","打开 IPF 所在目录")]
    for button in (create,edit,delete,folder): row.addWidget(button)
    try:
        items=cf.read_library()
    except (OSError,ValueError) as exc:
        QMessageBox.warning(dialog,ui_text("拟合函数库"),str(exc))
        items=[]
        create.setEnabled(False)

    def show_model():
        key=picker.currentData()
        custom=isinstance(key,cf.Formula)
        edit.setEnabled(custom)
        delete.setEnabled(custom)
        folder.setVisible(not custom)
        if custom:
            description.setText(ui_text("自定义拟合函数"))
            path.setText(str(cf.config_path()))
            source.setPlainText(formula_info(key))
            return
        description.setText(ui_text(models.DESCRIPTIONS[key]))
        path.setText(str(models.SOURCES[key]))
        try:
            source.setPlainText(models.SOURCES[key].read_text(encoding="utf8"))
        except (OSError,UnicodeError) as exc:
            source.setPlainText(str(exc))

    def change(action):
        original=None if action=="new" else picker.currentData()
        updated=items.copy()
        if action=="delete":
            if QMessageBox.question(dialog,ui_text("删除"),ui_text("从函数库删除？已保存的拟合记录不受影响。"),
                                    QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)!=QMessageBox.Yes:
                return
            updated.remove(original)
            index=0
        else:
            editor=FormulaDialog(dialog,original)
            if not editor.exec(): return
            if original:
                index=updated.index(original)
                updated[index]=editor.result_model
            else:
                index=len(updated)
                updated.append(editor.result_model)
            index+=len(models.SOURCES)
        try:
            cf.save_library(updated)
        except (OSError,ValueError) as exc:
            QMessageBox.warning(dialog,ui_text("拟合函数库"),ui_message(str(exc)))
            return
        items[:]=updated
        picker.blockSignals(True)
        fill_picker(picker,items,False)
        picker.setCurrentIndex(index)
        picker.blockSignals(False)
        show_model()

    create.clicked.connect(lambda:change("new"))
    edit.clicked.connect(lambda:change("edit"))
    delete.clicked.connect(lambda:change("delete"))
    folder.clicked.connect(lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(models.SOURCE.parent))))
    fill_picker(picker,items,False)
    picker.currentIndexChanged.connect(show_model)
    show_model()
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()


def formula_info(model):
    lines=[model.name+"("+", ".join(model.common)+")",model.base]
    if model.repeat:
        lines.extend([ui_text("每峰参数")+"  "+", ".join(model.repeat),model.term])
    lines.append(ui_text("拟合值" if cf.real_model(model) else "拟合强度"))
    return "\n".join(lines)


def default_name(model):
    if isinstance(model,cf.Formula): return model.name
    if model==cf.ARCHIVE: return ui_text("仅保存参数")
    return models.TITLES.get(model,"Lorentzian")


def table(editable=False):
    widget = QTableWidget(0, 3)
    widget.setHorizontalHeaderLabels([ui_text("参数"), ui_text("数值"), ui_text("误差")])
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    widget.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(24)
    widget.setMinimumHeight(70)
    if not editable:
        widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return widget


def populate(widget, names, record=None):
    widget.horizontalHeaderItem(2).setText(ui_text("误差 (1σ)" if record and record.get("error_kind") else "误差"))
    widget.setProperty("translatedRows",True)
    widget.setRowCount(len(names))
    for i, name in enumerate(names):
        fixed = record and record.get("held") and record["held"][i]
        caption=f"K{i}" if name==f"K{i}" else f"K{i}  {name}"
        label=caption if name==f"K{i}" else f"K{i}  {ui_message(name)}"
        item = QTableWidgetItem(label + (ui_text(" · 固定") if fixed else ""))
        item.source_label = caption + (" · 固定" if fixed else "")
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        widget.setItem(i, 0, item)
        if record and record.get("shared") and record["shared"][i]:
            item.source_label += " · 共享"
            item.setText(item.text()+ui_text(" · 共享"))
            item.setToolTip(ui_text("共享来源 ")+record["shared"][i])
        for col, field in enumerate(("values", "errors"), 1):
            if record or not widget.item(i, col):
                value = record[field][i] if record else None
                widget.setItem(i, col, QTableWidgetItem("" if value is None else str(value)))


class ParameterDialog(QDialog):
    def __init__(self, parent, labels, data, *, importing=False):
        super().__init__(parent)
        self.data = data
        self.imported = None
        self.setWindowTitle(ui_text("新建拟合记录"))
        self.resize(510, 450)
        layout = QVBoxLayout(self)
        self.name = QLineEdit("Lorentzian")
        layout.addWidget(self.name)
        self.function=model_picker()
        self.model=self.function.currentData()
        self.drafts={}
        functions=QHBoxLayout()
        functions.addWidget(QLabel(ui_text("拟合函数")))
        functions.addWidget(self.function,1)
        layout.addLayout(functions)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.x, self.y = QComboBox(), QComboBox()
        for col, box in enumerate((self.x, self.y)):
            field = "xy"[col]
            row.addWidget(QLabel(field.upper()))
            box.setProperty("userItems",True)
            box.addItems(labels)
            box.setCurrentIndex(col)
            row.addWidget(box, 1)
        self.count = QSpinBox()
        self.count.setRange(1, 999)
        self.count_label=QLabel(ui_text("峰数"))
        row.addWidget(self.count_label)
        row.addWidget(self.count)
        self.help=QLabel()
        self.help.setWordWrap(True)
        layout.addWidget(self.help)
        self.grid = table(True)
        if importing:
            self.setWindowTitle(ui_text("粘贴 Igor 普通 / 全局拟合"))
            self.resize(560, 595)
            self.raw = QPlainTextEdit()
            self.raw.setPlaceholderText(ui_text("粘贴 Coefficient values 表格或 Global fit results 全文"))
            self.raw.setMaximumHeight(150)
            layout.addWidget(self.raw)
            self.feedback = QLabel()
            self.feedback.setWordWrap(True)
            layout.addWidget(self.feedback)
            self.mapping = QTableWidget(0, 4)
            self.mapping.setHorizontalHeaderLabels([ui_text("数据集"), ui_text("项目光谱"), "X", "Y"])
            self.mapping.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            self.mapping.setMaximumHeight(145)
            self.mapping.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.mapping.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.mapping.currentCellChanged.connect(self.preview_dataset)
            layout.addWidget(self.mapping)
            self.count.setEnabled(False)
            self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.grid)
        if not importing:
            self.count.valueChanged.connect(lambda n: populate(self.grid, models.parameters(n,self.model)))
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if importing:
            self.save_button = buttons.button(QDialogButtonBox.Save)
            self.raw.textChanged.connect(self.raw_changed)
            self.raw.setFocus()
        self.archive_selected=False
        self.function.activated.connect(self.choose_function)
        self.function.currentIndexChanged.connect(self.select_model)
        self.select_model()

    def choose_function(self,index):
        self.archive_selected=self.function.itemData(index)==cf.ARCHIVE

    def raw_changed(self):
        if self.archive_selected:
            return self.preview()
        raw=self.raw.toPlainText()
        if raw.strip().lstrip("\ufeff").lstrip().lower().startswith("global fit results"):
            try:
                name=function_name(raw)
                index=next((i for i in range(self.function.count()-1)
                            if cf.name_of(self.function.itemData(i)).casefold()==name.casefold()),
                           self.function.count()-1)
            except ValueError:
                pass
            else:
                if index!=self.function.currentIndex():
                    self.function.setCurrentIndex(index)
                    return
        self.preview()

    def draft_key(self,label):
        return (self.model if isinstance(self.model,cf.Formula) else None,label)

    def select_model(self):
        if not hasattr(self,"raw"):
            old=models.parameters(self.count.value(),self.model)
            for i,label in enumerate(old[:self.grid.rowCount()]):
                cells=[self.grid.item(i,j) for j in (1,2)]
                self.drafts[self.draft_key(label)]=[cell.text() if cell is not None else "" for cell in cells]
        if self.name.text()==default_name(self.model):
            self.name.setText(default_name(self.function.currentData()))
        self.model=self.function.currentData()
        archive=self.model==cf.ARCHIVE
        custom=isinstance(self.model,cf.Formula)
        single=custom and not self.model.repeat
        self.count_label.setText(ui_text("参数数量" if archive else "峰数"))
        self.count_label.setVisible(not single)
        self.count.setVisible(not single)
        if archive:
            self.help.setText(ui_text("仅保留参数及导入原文，不能绘图或导出曲线。"))
        elif custom:
            self.help.setText(formula_info(self.model))
        else:
            self.help.setText(ui_text("每峰依次为振幅、中心、半高半宽")+
                          ui_text("、相位（°）" if self.model==models.CHARGED else "、高斯标准差 σ" if self.model in models.TITLES else "")+ui_text("。误差可留空。"))
        if hasattr(self,"raw"):
            self.preview()
            return
        names=models.parameters(self.count.value(),self.model)
        self.grid.setRowCount(0)
        populate(self.grid,names)
        for i,label in enumerate(names):
            for j,value in enumerate(self.drafts.get(self.draft_key(label),()),1):
                cell=self.grid.item(i,j)
                if cell is not None: cell.setText(value)

    def preview(self):
        self.imported = None
        self.run = None
        self.mapping.hide()
        self.x.setEnabled(True)
        self.y.setEnabled(True)
        self.save_button.setEnabled(False)
        self.grid.setRowCount(0)
        try:
            raw = self.raw.toPlainText()
            if raw.strip().lstrip("\ufeff").lstrip().lower().startswith("global fit results"):
                self.run = parse_global(raw,self.model)
                self.prepare_mapping()
                return
            parsed = ordinary_fit(raw,self.model)
        except ValueError as exc:
            self.feedback.setText(ui_message(str(exc)))
            return
        count = models.peak_count(parsed["values"],self.model)
        self.count.setMaximum(max(999, count))
        self.count.setValue(count)
        populate(self.grid, models.parameters(count,self.model), parsed)
        if self.model==cf.ARCHIVE or isinstance(self.model,cf.Formula):
            self.feedback.setText(ui_text("请核对参数顺序与 X、Y 列。"))
        else:
            self.feedback.setText(ui_message(f"已识别 {count} 个峰 · 请核对 X、Y 列及参数。零误差不代表固定。"))
        self.imported = parsed
        self.save_button.setEnabled(True)

    def prepare_mapping(self):
        panel = self.parent()
        keys = list(panel.host.cat.files)
        self.resize(760, 700)
        self.x.setEnabled(False)
        self.y.setEnabled(False)
        self.mapping.setRowCount(0)
        self.mapping.setRowCount(len(self.run["datasets"]))
        for i, ds in enumerate(self.run["datasets"]):
            item = QTableWidgetItem(ds["wave"])
            item.setToolTip(ds["wave"]+" vs "+ds["xwave"])
            self.mapping.setItem(i, 0, item)
            file, x, y = QComboBox(), QComboBox(), QComboBox()
            for j, box in enumerate((file,x,y),1):
                self.mapping.setCellWidget(i,j,box)
            file.addItem(ui_text("请选择光谱"))
            file.setProperty("userItems",True)
            file.setProperty("firstCaption","请选择光谱")
            file.addItems(keys)
            file.currentIndexChanged.connect(lambda _, row=i: self.columns(row))
            token = ds["wave"].split(":")[-1].lower()
            matches = [key for key in keys if Path(key).stem.lower()==token]
            labels = [self.y.itemText(j).lower() for j in range(self.y.count())]
            if token in labels:
                file.setCurrentText(panel.key)
            elif len(matches)==1:
                file.setCurrentText(matches[0])
            elif i==0:
                file.setCurrentText(panel.key)
        self.mapping.show()
        self.mapping.setCurrentCell(0,0)
        self.preview_dataset(0)
        self.save_button.setEnabled(True)

    def columns(self, i):
        file,x,y = [self.mapping.cellWidget(i,j) for j in (1,2,3)]
        x.clear()
        y.clear()
        if file.currentIndex() <= 0:
            return
        cat = self.parent().host.cat
        try:
            labels, _ = read(cat.path(cat.files[file.currentText()]))
        except (OSError, ValueError, KeyError) as exc:
            self.feedback.setText(ui_message(str(exc)))
            return
        ds = self.run["datasets"][i]
        for default,(box,wave) in enumerate(((x,ds["xwave"]),(y,ds["wave"]))):
            box.setProperty("userItems",True)
            box.addItems(labels)
            token = wave.split(":")[-1].lower()
            box.setCurrentIndex(next((j for j,v in enumerate(labels) if v.lower()==token),default))
        self.mapping.setCurrentCell(i,0)

    def preview_dataset(self, i, *args):
        if not self.run or not 0 <= i < len(self.run["datasets"]):
            return
        ds = self.run["datasets"][i]
        record = projection(self.run, ds)
        count = models.peak_count(record["values"],self.model)
        self.count.setMaximum(max(999,count))
        self.count.setValue(count)
        populate(self.grid, models.parameters(count,self.model), record)
        links = "，".join(f"K{j} → {ref}" for j,ref in enumerate(record["shared"]) if ref)
        self.feedback.setText(ui_message(summary(self.run)+"\n"+ds["wave"]+" · "+(links or "独立参数")+"\n请逐行核对光谱与列，点击数据集查看参数。"))

    def bindings(self):
        panel = self.parent()
        cat = panel.host.cat
        result, used = [], set()
        for i, ds in enumerate(self.run["datasets"]):
            file,xbox,ybox = [self.mapping.cellWidget(i,j) for j in (1,2,3)]
            key, x, y = file.currentText(), xbox.currentIndex(), ybox.currentIndex()
            if key not in cat.files or x==y or min(x,y)<0 or (key,x,y) in used:
                raise ValueError(ds["wave"]+" 请关联有效且不重复的光谱及 X/Y 列")
            used.add((key,x,y))
            _, data = read(cat.path(cat.files[key]))
            binding=dict(**cf.snapshot(self.model),x=x,y=y,digest=models.fingerprint(data,x,y))
            if self.model==cf.ARCHIVE:
                binding["function_name"]=function_name(self.run["raw"])
            result.append((key,binding))
        if not any(key==panel.key for key,_ in result):
            raise ValueError("至少一个数据集需要关联当前光谱")
        return result

    def accept(self):
        import math
        if getattr(self,"run",None):
            try:
                if not self.name.text().strip():
                    raise ValueError("请填写名称")
                self.bound = self.bindings()
            except (ValueError, KeyError, OSError, IndexError) as exc:
                QMessageBox.warning(self,ui_text("请检查关联"),ui_message(str(exc)))
                return
            return super().accept()
        if hasattr(self, "raw") and not self.imported:
            return
        try:
            x, y = self.x.currentIndex(), self.y.currentIndex()
            name = self.name.text().strip()
            if not name or x == y or min(x, y) < 0:
                raise ValueError("请填写名称并选择不同的 X、Y 列")
            values, errors = [], []
            if self.grid.rowCount()!=len(models.parameters(self.count.value(),self.model)):
                raise ValueError("参数行数与峰数不符，请检查参数表")
            for i in range(self.grid.rowCount()):
                try:
                    value,error = self.grid.item(i,1),self.grid.item(i,2)
                    if value is None or error is None:
                        raise ValueError
                    values.append(float(value.text()))
                    raw = error.text().strip()
                    errors.append(float(raw) if raw else None)
                except ValueError:
                    raise ValueError(f"K{i} 请检查参数值和误差格式") from None
            models.validate(values,self.model,held=self.imported.get("held") if self.imported else None)
            if any(e is not None and (not math.isfinite(e) or e < 0) for e in errors):
                raise ValueError("误差应为非负有限数值")
            self.record = dict(name=name, **cf.snapshot(self.model), x=x, y=y, values=values,
                               errors=errors, digest=models.fingerprint(self.data, x, y))
            if self.imported:
                self.record.update(self.imported)
        except ValueError as exc:
            QMessageBox.warning(self, ui_text("请检查参数"), ui_message(str(exc)))
            return
        super().accept()


class FitPanel(InspectorPage):
    def __init__(self, host):
        super().__init__()
        self.host = host
        layout = QVBoxLayout(self.widget())
        layout.setContentsMargins(5, 4, 5, 4)
        self.title = QLabel(ui_text("请选择一份光谱"))
        self.title.setTextFormat(Qt.PlainText)
        self.title.setMinimumWidth(1)
        layout.addWidget(self.title)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.records = QComboBox()
        self.records.setMinimumWidth(50)
        self.records.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.records.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.records.currentIndexChanged.connect(self.display)
        row.addWidget(self.records, 1)
        self.create = QPushButton(ui_text("新建"))
        self.create.clicked.connect(lambda: self.edit())
        self.create.setEnabled(False)
        self.paste = QPushButton(ui_text("粘贴 Igor"))
        self.paste.setObjectName("primary")
        self.paste.setEnabled(False)
        self.paste.clicked.connect(lambda: self.edit(importing=True))
        for button in (self.create, self.paste):
            row.addWidget(button)
        self.more = QToolButton()
        self.more.setProperty("role", "menuIcon")
        self.more.setText("⋯")
        self.more.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.more.setToolTip(ui_text("重命名或删除拟合结果"))
        menu = QMenu(self.more)
        menu.addAction(ui_text("对比拟合参数…"),lambda:host.board.parameters.start(record=self.records.currentData()))
        menu.addAction(ui_text("重命名…"),lambda:self.manage(False))
        menu.addAction(ui_text("删除拟合结果…"),lambda:self.manage(True))
        self.more.setMenu(menu)
        self.more.setPopupMode(QToolButton.InstantPopup)
        row.addWidget(self.more)
        self.grid = table()
        self.grid.cellDoubleClicked.connect(self.show_raw)
        layout.addWidget(self.grid, 1)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.output = QComboBox()
        for output in models.OUTPUTS:
            self.output.addItem(ui_text(output), output)
        row.addWidget(self.output, 1)
        self.component = QComboBox()
        self.component.setToolTip(ui_text("单峰仅含该共振项，强度为 |χ峰|²，不含背景和其他峰的干涉。"))
        row.addWidget(self.component, 1)
        self.add = QPushButton(ui_text("添加到图层"))
        self.add.setObjectName("primary")
        self.add.clicked.connect(self.add_layer)
        row.addWidget(self.add)
        self.export = QPushButton(ui_text("导出…"))
        self.export.setProperty("fixedCaption","导出…")
        self.export.clicked.connect(self.export_data)
        row.addWidget(self.export)
        self.key = None
        self.display()

    def refresh(self, rows):
        self.key = rows[0]["id"] if len(rows) == 1 else None
        self.create.setEnabled(bool(self.key))
        self.paste.setEnabled(bool(self.key))
        self.records.blockSignals(True)
        try:
            self.records.setPlaceholderText("")
            self.records.clear()
            self.title.setText(Path(self.key).name if self.key else ui_text("请选择一份光谱"))
            if self.key:
                for record in self.host.cat.fit_records(self.key):
                    self.records.setProperty("userItems",True)
                    self.records.addItem(record["name"], record)
            if self.records.count() > 0:
                self.records.setCurrentIndex(0)
        finally:
            self.records.blockSignals(False)
        self.display()

    def display(self):
        record = self.records.currentData()
        has_records = self.records.count() > 0
        self.records.setEnabled(has_records)
        self.records.setPlaceholderText("" if has_records else (ui_text("暂无拟合记录") if self.key else ui_text("请先选择光谱")))
        self.records.setToolTip(
            ui_text("选择已保存的拟合记录") if has_records
            else ui_text("当前光谱暂无拟合记录，可点击新建或粘贴 Igor") if self.key
            else ui_text("请先选择一份光谱")
        )
        self.grid.setToolTip(ui_text("双击查看函数快照") if record and record.get("definition")
                             else ui_text("双击参数查看 Igor 原文") if record and record.get("raw") else "")
        self.more.setEnabled(bool(record))
        self.title.setToolTip("")
        self.grid.setRowCount(0)
        self.component.clear()
        self.output.setEnabled(False)
        self.component.setEnabled(False)
        self.add.setEnabled(False)
        self.export.setEnabled(False)
        if not record:
            self.title.setText(Path(self.key).name if self.key else ui_text("请选择一份光谱"))
            return
        try:
            model=cf.restore(record)
            count=models.peak_count(record["values"],model)
        except ValueError as exc:
            self.title.setText(ui_message(str(exc)))
            return
        archive=model==cf.ARCHIVE
        custom=isinstance(model,cf.Formula)
        function=record.get("function_name",ui_text("仅保存参数")) if archive else cf.name_of(model)
        if archive:
            self.title.setToolTip(ui_text("仅保留参数及导入原文，不能绘图或导出曲线。"))
        else:
            self.output.setEnabled(True)
            self.component.setEnabled(bool(count))
            self.add.setEnabled(True)
            self.export.setEnabled(True)
            real=cf.real_model(model)
            if real!=(self.output.count()==1):
                self.output.clear()
                for label in (("拟合值",) if real else models.OUTPUTS):
                    self.output.addItem(ui_text(label),label)
            self.component.setToolTip(formula_info(model) if custom else
                ui_text("单峰仅含该共振项，强度为 |χ峰|²，不含背景和其他峰的干涉。"))
            self.component.addItem(ui_text("总谱"),None)
            if count:
                self.component.addItem(ui_text("背景" if custom else "非共振"),0)
            for i in range(1,1+count):
                self.component.addItem(ui_text("峰 {}").format(i),i)
                if not custom:
                    self.component.setItemData(i+1,f"{record['values'][3+(i-1)*models.stride(model)]} cm⁻¹",Qt.ToolTipRole)
        self.title.setText(f"{function}  ·  X{record['x']+1} / Y{record['y']+1}  ·  {Path(self.key).name}")
        populate(self.grid, models.parameters(count,model), record)
        if "run" in record:
            self.title.setText(ui_message(f"全局 · {function} · {record['waves'][record['dataset']]} · X{record['x']+1} / Y{record['y']+1}"))
            self.title.setToolTip(record["summary"]+"\n"+"、".join(record["waves"]))
        if archive:
            if "function_name" in record:
                self.title.setText(ui_text("仅保存参数")+" · "+self.title.text())
            self.output.setCurrentIndex(-1)
        elif self.output.currentIndex()<0:
            self.output.setCurrentIndex(0)

    def manage(self, delete):
        record = self.records.currentData()
        if not record:
            return
        name = record.get("group",record["name"])
        scope = ui_text("整组全局拟合（{}）").format(", ".join(record["waves"])) if "run" in record else ui_text("当前拟合记录")
        if delete:
            if QMessageBox.question(self,ui_text("删除拟合结果"),
                    ui_message(f"确认删除{scope}「{name}」？此操作无法撤销。原始光谱及已添加的图层快照保持不变。"),
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
                return
            name = None
        else:
            name, ok = QInputDialog.getText(self,ui_text("重命名"),ui_text("{}的新名称").format(scope),text=name)
            if not ok or not name.strip():
                return
            name = name.strip()
        try:
            self.host.cat.change_fit(record,name)
            self.refresh(self.host.selected())
            for i in range(self.records.count()):
                if self.records.itemData(i)["id"]==record["id"]:
                    self.records.setCurrentIndex(i)
        except sqlite3.IntegrityError:
            self.host.warn("该光谱已有同名记录")
        except (ValueError, OSError, sqlite3.Error) as exc:
            self.host.warn(exc)

    def show_raw(self, row, column):
        record = self.records.currentData()
        if record and (record.get("raw") or record.get("definition")):
            dialog = QDialog(self)
            dialog.setWindowTitle(ui_text("自定义拟合函数")+" · "+record["name"] if record.get("definition")
                                  else ui_message("Igor 原文 · " + record["name"]))
            dialog.resize(500, 300)
            text = QPlainTextEdit()
            text.setReadOnly(True)
            content=record.get("raw","")
            if record.get("definition"):
                try:
                    content=formula_info(cf.restore(record))+"\n\n"+content
                except ValueError as exc:
                    content=str(exc)+"\n"+content
            text.setPlainText(content)
            layout = QVBoxLayout(dialog)
            if "summary" in record:
                layout.addWidget(QLabel(record["summary"]))
            layout.addWidget(text)
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()

    def source(self):
        if [r["id"] for r in self.host.selected()] != [self.key]:
            raise ValueError("请重新选择光谱")
        cat = self.host.cat
        return read(cat.path(cat.files[self.key]))

    def edit(self, *, importing=False):
        try:
            labels, data = self.source()
            key = self.key
            dialog = ParameterDialog(self, labels, data, importing=importing)
            try:
                if importing:
                    dialog.name.setText(f"Igor · {self.records.count()+1}")
                if not dialog.exec():
                    return
                if self.key != key:
                    raise ValueError("光谱选择已变化")
                if getattr(dialog,"run",None):
                    self.host.cat.save_global(dialog.name.text().strip(),dialog.run,dialog.bound)
                    self.refresh(self.host.selected())
                    self.records.setCurrentIndex(self.records.count()-1)
                    return
                models.check(self.source()[1], dialog.record)
                self.host.cat.save_fit(key, dialog.record)
                self.refresh(self.host.selected())
                self.records.setCurrentIndex(self.records.count()-1)
            finally:
                dialog.deleteLater()
        except (ValueError, OSError, KeyError, sqlite3.Error) as exc:
            self.host.warn(exc)

    def export_data(self):
        from .fit_export import ExportDialog
        try:
            record=self.records.currentData()
            if not record or record["model"]==cf.ARCHIVE: return
            _,data=self.source()
            models.check(data,record)
            dialog=ExportDialog(self,record,data[:,record["x"]],self.component.currentData(),
                                self.host.cat.root/self.key)
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()
        except (ValueError,OSError,KeyError) as exc:
            self.host.warn(exc)

    @editing("添加拟合图层")
    def add_layer(self):
        w = self.host
        record = self.records.currentData()
        if not record or record["model"]==cf.ARCHIVE: return
        if any(l.get('source')=='parameters' for l in w.layers):
            return w.warn(ui_text('X 轴不兼容，请另开面板'))
        if len(w.layers) >= w.max_layers:
            return w.warn("已达到图层上限")
        output = self.output.currentData()
        try:
            _,data=self.source()
            if record["model"]==cf.CUSTOM:
                models.derived(data,record,output,self.component.currentData())
            else:
                models.check(data,record)
        except (ValueError, OSError, KeyError) as exc:
            return w.warn(exc)
        layer = w.new_layer(self.key, len(w.layers))
        layer.update(fit=record, output=output, x=record["x"], y=record["y"],
                     name=f"{Path(self.key).stem} · {record['name']} · {output}")
        if self.component.currentData() is not None:
            layer.update(component=self.component.currentData(),name=layer["name"]+" · "+self.component.currentText())
        w.layers.append(layer)
        w.mode.setValue(1)
        w.tabs.setCurrentIndex(0)
        w.render_layers(len(w.layers)-1)
