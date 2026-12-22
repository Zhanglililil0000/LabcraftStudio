"""A mouse-transparent, window-local lens over a graphics view."""
from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QGraphicsView, QWidget
from shiboken6 import isValid

from .theme import theme_tokens


class Magnifier(QWidget):
    levels=(1.5,2,3,4,6,8,12,16)

    def __init__(self,host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(232,176)
        self.hide()
        self.action=None
        self.source=None
        self.frame=QPixmap()
        self.step=1
        self.delta=0
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        host.installEventFilter(self)

    def watch(self,view):
        view.viewport().setMouseTracking(True)
        view.viewport().installEventFilter(self)

    def toggle(self,enabled):
        self.dismiss()
        self.step=1
        self.delta=0

    def dismiss(self):
        self.timer.stop()
        self.source=None
        self.hide()

    def eventFilter(self,obj,event):
        if self.action is None or not isValid(self.action) or not self.action.isChecked(): return False
        kind=event.type()
        if obj is self.parentWidget():
            if kind in (QEvent.WindowDeactivate,QEvent.Hide,QEvent.Resize):
                self.dismiss()
            return False
        if kind in (QEvent.Leave,QEvent.Hide,QEvent.Destroy):
            if obj is self.source: self.dismiss()
            return False
        if kind not in (QEvent.MouseMove,QEvent.Wheel): return False
        self.source=obj
        self.point=event.position().toPoint()
        if kind==QEvent.Wheel:
            self.delta+=event.angleDelta().y() or event.pixelDelta().y()*3
            steps=int(self.delta/120)
            self.delta-=steps*120
            self.step=min(len(self.levels)-1,self.step+steps)
            event.accept()
            if self.step<0:
                self.action.setChecked(False)
                return True
        if not self.timer.isActive(): self.timer.start(16)
        return kind==QEvent.Wheel

    def refresh(self):
        viewport=self.source
        if viewport is None or not isValid(viewport) or not viewport.isVisible():
            self.dismiss()
            return
        host=self.parentWidget()
        pos=viewport.mapTo(host,self.point)
        # Flip to the opposite side before reaching a window edge.
        x=pos.x()+20
        y=pos.y()-self.height()//2
        if x+self.width()>host.width()-4: x=pos.x()-self.width()-20
        self.move(max(4,x),max(4,min(y,host.height()-self.height()-4)))

        factor=self.levels[self.step]
        radius=int(max(self.width(),self.height())/(2*factor))+2
        source=QRect(self.point-QPoint(radius,radius),self.point+QPoint(radius,radius))
        source=source.intersected(viewport.rect())
        if source.isEmpty():
            self.dismiss()
            return
        # Render only the local scene, including vector curves and guides.
        # The overlay is a sibling of the view and cannot capture itself.
        ratio=self.devicePixelRatioF()
        self.frame=QPixmap(self.size()*ratio)
        self.frame.setDevicePixelRatio(ratio)
        self.frame.fill(QColor(theme_tokens()['plot_bg']))
        painter=QPainter(self.frame)
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            target=QRectF((source.left()-self.point.x())*factor+self.width()/2,
                          (source.top()-self.point.y())*factor+self.height()/2,
                          source.width()*factor,source.height()*factor)
            painter.setClipRect(target)
            QGraphicsView.render(viewport.parentWidget(),painter,target,source,Qt.IgnoreAspectRatio)
        finally:
            painter.end()
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.drawPixmap(0,0,self.frame)
            p.setRenderHint(QPainter.Antialiasing)
            accent=QColor(theme_tokens()['accent_text'])
            p.setPen(QPen(accent,2))
            p.drawRect(self.rect().adjusted(1,1,-1,-1))
            x,y=self.width()//2,self.height()//2
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                p.drawLine(x+dx*6,y+dy*6,x+dx*13,y+dy*13)
            badge=QRect(7,7,48,22)
            p.fillRect(badge,QColor(24,35,50,225))
            p.setPen(Qt.white)
            p.drawText(badge,Qt.AlignCenter,f"{self.levels[self.step]}×")
        finally:
            p.end()
