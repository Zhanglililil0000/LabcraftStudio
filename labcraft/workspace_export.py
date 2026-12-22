"""Repaint the workspace at physical page coordinates, independent of screen DPI."""
from .ui_language import ui_message, ui_text
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import os
import tempfile

from PySide6.QtCore import QByteArray,QRectF,QSizeF,QSize,Qt,QMarginsF
from PySide6.QtGui import (QPainter,QImage,QPageSize,QPageLayout,QPdfWriter,QPen,
                           QColor,QFont,QPixmap,QTextDocument)
from PySide6.QtSvg import QSvgRenderer,QSvgGenerator
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QLabel,QFormLayout,QHBoxLayout,
    QCheckBox,QComboBox,QSpinBox,QFileDialog,QMessageBox)
from . import workspace as ws,plotting as pl
from .markdown_panel import MarkdownPanel,LocalDocument
from .image_panel import ImagePanel
from .plot_panel import PlotPanel


@dataclass
class Options:
    width:int=180
    height:int=120
    dpi:int=300
    margin:int=5
    gap:int=3
    numbering:str='(a)'
    transparent:bool=False
    border:bool=False
    current:bool=False
    crop:bool=False
    placeholders:bool=False
    font:int=10

    def pixels(self):
        return round(self.width*self.dpi/25.4),round(self.height*self.dpi/25.4)


def plot_renderer(plot,transparent,rect):
    from matplotlib import rc_context
    data=plot.plot_data()
    if not data:
        raise ValueError('没有可绘制的图层')
    cfg=plot.cfg
    n=1 if cfg['mode']=='叠加' else len(data)
    sizes=pl.fonts(cfg)
    out=BytesIO()
    with rc_context({'font.family':['DejaVu Sans','Microsoft YaHei'],
                     'axes.labelsize':sizes['axis'],'xtick.labelsize':sizes['ticks'],
                     'ytick.labelsize':sizes['ticks'],'legend.fontsize':sizes['legend'],
                     'legend.title_fontsize':sizes['legend'],'svg.fonttype':'path'}):
        fig=pl.render(None,data,cfg,n)
        # Use the available panel aspect without stretching glyphs or circles.
        w,h=fig.get_size_inches()
        aspect=max(.25,min(4,rect.width()/rect.height()))
        fig.set_size_inches(max(w,h*aspect),max(h,w/aspect))
        fig.savefig(out,format='svg',transparent=transparent)
        fig.clear()
    renderer=QSvgRenderer(QByteArray(out.getvalue()))
    if not renderer.isValid(): raise ValueError('无法绘制光谱')
    renderer.setAspectRatioMode(Qt.KeepAspectRatio)
    return renderer


def page(board,options,painter,scale,*,svg=False,preview=False):
    opt=options
    layout=ws.leaf(board.active) if opt.current else board.root
    regions=ws.rectangles(layout,opt.margin,opt.margin,opt.width-2*opt.margin,
                           opt.height-2*opt.margin,opt.gap)
    painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
    # Virtual units are tenths of a millimetre. Text size is independent of output resolution.
    painter.scale(scale/10,scale/10)
    if not opt.transparent:
        painter.fillRect(QRectF(0,0,opt.width*10,opt.height*10),Qt.white)
    number=0
    notes=[]
    for key,box in regions:
        frame=board.frames[key]
        if frame.spec['type']=='empty': continue
        content=frame.content
        rect=QRectF(*(x*10 for x in box))
        painter.save()
        try:
            if opt.border:
                painter.setPen(QPen(QColor('#657a8b'),1))
                painter.drawRect(rect)
            if opt.numbering and not opt.current:
                label=str(number+1) if opt.numbering=='1' else ('a' if number>=26 else '')+chr(97+number%26)
                if opt.numbering=='A': label=label.upper()
                if opt.numbering=='(a)': label='('+label+')'
                font=QFont('Microsoft YaHei')
                font.setPixelSize(37)
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(Qt.black)
                painter.drawText(rect,Qt.AlignLeft|Qt.AlignTop,label)
                rect.adjust(0,60,0,0)
            if min(rect.width(),rect.height())<30:
                raise ValueError('版面空间不足，请增大页面尺寸或减少间距')
            number+=1
            painter.setClipRect(rect)
            if isinstance(content,PlotPanel):
                missing=any(pl.layer_visible(l) and l.get('source')!='parameters' and l['id'] not in board.host.cat.files for l in content.layers)
                if missing or not content.has_visible_layers():
                    notes.append(f'第 {number} 格缺少可见光谱')
                    painter.drawText(rect,Qt.AlignCenter,ui_text('无可用光谱'))
                else:
                    renderer=plot_renderer(content,opt.transparent,rect)
                    renderer.render(painter,rect)
            elif frame.spec['type']=='parameter_table':
                if not content.paint_table(painter,rect,opt.font) and not opt.crop:
                    notes.append(f'第 {number} 格参数表超出版面，请调整字号、页面或允许裁剪')
            elif isinstance(content,ImagePanel):
                if svg and content.zoom>1:
                    # QSvgGenerator ignores painter clipping. Bound a cropped view explicitly.
                    image=bitmap(round(rect.width()*scale/10),round(rect.height()*scale/10),True)
                    local=QPainter(image)
                    try:
                        local.setRenderHints(painter.renderHints())
                        content.paint(local,QRectF(image.rect()))
                    finally: local.end()
                    painter.drawImage(rect,image)
                else:
                    content.paint(painter,rect)
            elif isinstance(content,MarkdownPanel):
                doc=LocalDocument(board.host.cat.root,content.session.path)
                font=QFont('Microsoft YaHei')
                font.setPixelSize(round(opt.font*254/72))
                doc.setDefaultFont(font)
                doc.setMarkdown(content.session.doc.toPlainText(),
                                QTextDocument.MarkdownDialectGitHub|QTextDocument.MarkdownNoHTML)
                doc.setTextWidth(rect.width())
                overflow=doc.size().height()>rect.height() or doc.size().width()>rect.width()+1
                if doc.missing: notes.append(f'第 {number} 格笔记内有不可用图片')
                if overflow and not opt.crop: notes.append(f'第 {number} 格笔记超出版面，请调整字号或允许裁剪')
                painter.translate(rect.topLeft())
                if svg and overflow:
                    image=bitmap(round(rect.width()*scale/10),round(rect.height()*scale/10),True)
                    local=QPainter(image)
                    try:
                        local.scale(scale/10,scale/10)
                        doc.drawContents(local)
                    finally: local.end()
                    painter.drawImage(QRectF(0,0,rect.width(),rect.height()),image)
                else: doc.drawContents(painter,QRectF(0,0,rect.width(),rect.height()))
            else:
                notes.append(f'第 {number} 格素材缺失或无法读取')
                painter.drawText(rect,Qt.AlignCenter,ui_text('素材缺失'))
        finally:
            painter.restore()
    if not number: raise ValueError('没有可导出的内容')
    errors=[m for m in notes if '超出版面' in m or not opt.placeholders]
    if errors and not preview: raise ValueError('\n'.join(errors))
    return notes


def bitmap(w,h,transparent):
    if min(w,h)<1 or w*h>80_000_000 or max(w,h)>32000:
        raise ValueError('输出超过 8000 万像素或单边 32000，请降低 DPI 或页面尺寸')
    image=QImage(w,h,QImage.Format_ARGB32_Premultiplied)
    if image.isNull(): raise MemoryError('无法分配图片内存')
    image.fill(Qt.transparent if transparent else Qt.white)
    return image


def preview_image(board,opt):
    scale=min(760/opt.width,540/opt.height)
    image=bitmap(round(opt.width*scale),round(opt.height*scale),False)
    p=QPainter(image)
    try: notes=page(board,opt,p,scale,preview=True)
    finally: p.end()
    return image,notes


def export(board,path,opt):
    path=Path(path)
    fmt=path.suffix.lower()
    if fmt not in ('.pdf','.svg','.png','.jpg','.jpeg'): raise ValueError('请选择 PNG、JPG、PDF 或 SVG')
    if os.path.lexists(path): raise FileExistsError('请使用新的文件名，避免覆盖已有文件')
    root=board.host.cat.root
    if any(path.resolve().is_relative_to(root/d) for d in ('.labcraft','.trash','PlotPlans')):
        raise ValueError('不能导出到项目管理目录')
    if not board.flush(): raise ValueError('请先解决文档保存冲突')
    fd,name=tempfile.mkstemp(dir=path.parent,suffix=fmt)
    os.close(fd)
    tmp=Path(name)
    try:
        w,h=opt.pixels()
        if fmt=='.pdf':
            device=QPdfWriter(str(tmp))
            device.setResolution(opt.dpi)
            device.setPageSize(QPageSize(QSizeF(opt.width,opt.height),QPageSize.Millimeter,'',QPageSize.ExactMatch))
            device.setPageMargins(QMarginsF(),QPageLayout.Millimeter)
        elif fmt=='.svg':
            device=QSvgGenerator()
            device.setFileName(str(tmp))
            device.setResolution(opt.dpi)
            device.setSize(QSize(w,h))
            device.setViewBox(QRectF(0,0,w,h))
        else:
            device=bitmap(w,h,opt.transparent and fmt=='.png')
            device.setDotsPerMeterX(round(opt.dpi/.0254))
            device.setDotsPerMeterY(round(opt.dpi/.0254))
        painter=QPainter(device)
        if not painter.isActive(): raise OSError('无法创建输出')
        try: page(board,opt,painter,opt.dpi/25.4,svg=fmt=='.svg')
        finally:
            ok=painter.end()
            del painter
            if fmt in ('.pdf','.svg'): del device
        if not ok: raise OSError('页面写入失败')
        if fmt not in ('.pdf','.svg') and not device.save(str(tmp),quality=96):
            raise OSError('图片写入失败')
        if not tmp.stat().st_size: raise OSError('输出为空')
        if fmt=='.svg':
            from xml.etree import ElementTree
            try: ElementTree.parse(tmp)
            except ElementTree.ParseError as exc: raise OSError('SVG 输出无效') from exc
        if fmt=='.pdf' and b'%%EOF' not in tmp.read_bytes()[-1024:]:
            raise OSError('PDF 不完整')
        if os.name=='nt': tmp.rename(path)
        else: os.link(tmp,path)
    finally: tmp.unlink(missing_ok=True)


class ExportDialog(QDialog):
    def __init__(self,board):
        super().__init__(board)
        self.board=board
        self.setWindowTitle(ui_text('导出工作区'))
        row=QHBoxLayout(self)
        form=QFormLayout()
        row.addLayout(form)
        self.preview=QLabel(ui_text('点击预览'))
        self.preview.setMinimumSize(480,360)
        self.preview.setAlignment(Qt.AlignCenter)
        row.addWidget(self.preview)
        self.fields={}
        for key,title,items in [('scope','范围',['整个工作区','活动面板']),
                                ('format','格式',['PDF','SVG','PNG','JPG']),
                                ('numbering','编号',['(a)','A','1','无'])]:
            field=QComboBox()
            field.setProperty('localizedChoices',True)
            for item in items:
                field.addItem(ui_text(item),item)
            self.fields[key]=field
            form.addRow(title,field)
        for key,title,lo,hi in [('width','宽度 mm',10,1200),('height','高度 mm',10,1200),
                                ('dpi','DPI',72,1200),('margin','边距 mm',0,100),
                                ('gap','间距 mm',0,100),('font','笔记与表格字号 pt',5,72)]:
            field=QSpinBox()
            field.setRange(lo,hi)
            field.setValue(getattr(Options(),key))
            self.fields[key]=field
            form.addRow(title,field)
        for key,title in [('transparent','透明背景（JPG 除外）'),('border','面板边框'),
                          ('crop','允许裁剪笔记与表格'),('placeholders','允许缺失内容占位')]:
            self.fields[key]=QCheckBox(title)
            form.addRow(self.fields[key])
        note=QLabel(ui_text('SVG 中放大裁切的图片和超长笔记将局部转为位图。导出前保存笔记原文。'))
        note.setWordWrap(True)
        note.setMaximumWidth(260)
        form.addRow(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.addButton(ui_text('预览'),QDialogButtonBox.ActionRole).clicked.connect(self.show_preview)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def options(self):
        values={k:v.value() if isinstance(v,QSpinBox) else v.isChecked()
                for k,v in self.fields.items() if not isinstance(v,QComboBox)}
        label=self.fields['numbering'].currentData()
        return Options(**values,current=bool(self.fields['scope'].currentIndex()),
                       numbering='' if label=='无' else label)

    def show_preview(self):
        try:
            image,notes=preview_image(self.board,self.options())
            self.preview.setPixmap(QPixmap.fromImage(image))
            if notes: QMessageBox.information(self,ui_text('预览提示'),ui_message('\n'.join(notes)))
        except Exception as exc: QMessageBox.warning(self,ui_text('预览失败'),ui_message(str(exc)))

    def save(self):
        fmt=self.fields['format'].currentText().lower()
        name=QFileDialog.getSaveFileName(self,ui_text('导出为新文件'),'',ui_message(f'{fmt.upper()} (*.{fmt})'))[0]
        if not name: return
        path=Path(name if name.lower().endswith('.'+fmt) else name+'.'+fmt)
        try:
            export(self.board,path,self.options())
            self.board.host.record_output(path)
            self.board.host.statusBar().showMessage(ui_message('已导出 '+str(path)),6000)
            self.accept()
        except Exception as exc: QMessageBox.warning(self,ui_text('导出失败'),ui_message(str(exc)))
