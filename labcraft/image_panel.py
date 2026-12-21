"""Bounded raster decoding and static vector views."""
from .ui_language import ui_text
import re
from xml.etree import ElementTree
from PySide6.QtCore import QByteArray,Qt,QRectF
from PySide6.QtGui import QImageReader,QPainter,QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import QGraphicsView,QGraphicsScene,QMenu

MAX_PIXELS=40_000_000


def static_svg(path):
    if path.stat().st_size>8_000_000: raise ValueError('SVG 超过 8 MB')
    raw=path.read_bytes()
    # Matplotlib and many editors include the standard SVG public identifier.
    raw=re.sub(br'<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG [^"]+//EN"\s+"[^"]+"\s*>',b'',raw)
    if b'<!' in raw.replace(b'<!--',b'') or b'\0' in raw:
        raise ValueError('不支持 SVG 声明或编码')
    try: tree=ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc: raise ValueError('SVG 格式无效') from exc
    for el in tree.iter():
        tag=el.tag.split('}')[-1].lower()
        if tag in {'script','foreignobject','image','set','audio','video'} or tag.startswith('animate'):
            raise ValueError('仅支持静态 SVG 图形')
        for key,value in el.attrib.items():
            name=key.split('}')[-1].lower()
            if name.startswith('on') or (name in ('href','src','base') and not value.startswith('#')):
                raise ValueError('禁止 SVG 外部资源')
        for v in [el.text or '',*el.attrib.values()]:
            if re.search(r'@import|url\s*\(\s*[^#\s]',v,re.I):
                raise ValueError('不支持 SVG 外部样式')
    renderer=QSvgRenderer(QByteArray(raw))
    if not renderer.isValid() or renderer.animated(): raise ValueError('SVG 无效')
    return renderer


def raster(path):
    reader=QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    size=reader.size()
    if (bytes(reader.format()).lower() not in (b'png',b'jpeg',b'jpg') or not size.isValid()
            or size.width()*size.height()>MAX_PIXELS):
        raise ValueError('图片格式无效或超过 4000 万像素')
    image=reader.read()
    if image.isNull(): raise ValueError(reader.errorString())
    return image


class ImagePanel(QGraphicsView):
    def __init__(self,path,state):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setAcceptDrops(False)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.vector=self.image=None
        if path.suffix.lower()=='.svg':
            self.vector=static_svg(path)
            item=QGraphicsSvgItem()
            item.setSharedRenderer(self.vector)
            item.setCacheMode(item.CacheMode.NoCache)
            self.scene().addItem(item)
        else:
            self.image=raster(path)
            item=self.scene().addPixmap(QPixmap.fromImage(self.image))
        self.bounds=item.boundingRect()
        if self.bounds.isEmpty(): raise ValueError('图片尺寸无效')
        self.setSceneRect(self.bounds)
        self.bg=state.get('background','white')
        self.zoom=state.get('zoom',1)
        self.center=state.get('center',[.5,.5])
        self.view_mode=state.get('mode','fit')
        self.apply_view()

    def apply_view(self):
        self.setStyleSheet('background:'+('transparent' if self.bg=='transparent' else 'white'))
        self.resetTransform()
        self.fitInView(self.bounds,Qt.KeepAspectRatio)
        if self.view_mode=='original':
            m11=self.transform().m11()
            if m11>0: self.zoom=1/m11
        self.scale(self.zoom,self.zoom)
        self.centerOn(self.bounds.width()*self.center[0],self.bounds.height()*self.center[1])

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'zoom'): self.apply_view()

    def wheelEvent(self,event):
        factor=1.2 if event.angleDelta().y()>0 else 1/1.2
        if .05<=self.zoom*factor<=100:
            self.zoom*=factor
            self.scale(factor,factor)
            self.view_mode='manual'
            self.track()
        event.accept()

    def track(self):
        c=self.mapToScene(self.viewport().rect().center())
        self.center=[max(0,min(1,v)) for v in (c.x()/self.bounds.width(),c.y()/self.bounds.height())]

    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        if self.view_mode!='fit': self.track()

    def mouseDoubleClickEvent(self,event):
        self.reset_view()

    def reset_view(self,mode='fit'):
        self.view_mode=mode
        self.zoom=1
        self.center=[.5,.5]
        self.apply_view()

    def contextMenuEvent(self,event):
        m=QMenu(self)
        m.addAction(ui_text('适应窗口'),lambda:self.reset_view())
        m.addAction(ui_text('原始尺寸'),lambda:self.reset_view('original'))
        m.addAction(ui_text('透明 / 白色背景'),self.toggle)
        m.exec(event.globalPos())
        m.deleteLater()

    def toggle(self):
        self.bg='white' if self.bg=='transparent' else 'transparent'
        self.apply_view()

    def view_state(self):
        return dict(mode=self.view_mode,zoom=self.zoom,center=self.center,background=self.bg)

    def paint(self,painter,rect):
        w,h=self.bounds.width(),self.bounds.height()
        scale=min(rect.width()/w,rect.height()/h)*self.zoom
        out=QRectF(rect.center().x()-w*scale*self.center[0],
                   rect.center().y()-h*scale*self.center[1],w*scale,h*scale)
        painter.save()
        try:
            painter.setClipRect(rect)
            if self.bg=='white': painter.fillRect(rect,Qt.white)
            if self.vector: self.vector.render(painter,out)
            else: painter.drawImage(out,self.image)
        finally:
            painter.restore()
