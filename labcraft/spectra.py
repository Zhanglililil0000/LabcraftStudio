import numpy as np
import re
from functools import lru_cache
from PySide6.QtCore import QObject, Signal, QRunnable, QPointF
from PySide6.QtGui import QImage,QPainter,QPen,QColor,QPolygonF
from .theme import theme_tokens

def read(path):
    st=path.stat()
    return parse(path,st.st_mtime_ns,st.st_size)

@lru_cache(96)
def parse(path,stamp,size):
    try: text=path.read_text(encoding='utf-8-sig')
    except UnicodeError: text=path.read_text(encoding='gb18030',errors='replace')
    return decode_table(text)[:2]

def decode_table(text,track=False):
    locations=[]
    offset=0
    header=[]
    data=[]
    for raw in text.splitlines(keepends=True):
        line=raw.rstrip("\r\n")
        start=offset
        offset+=len(raw)
        if not line.strip(): continue
        fields=[v.strip(' "') for v in re.split(r'[,;\t]|\s+' if not any(c in line for c in ',;\t') else r'[,;\t]',line.strip().lstrip('#').strip())]
        nums=[]
        for v in fields:
            try: nums.append(float(v))
            except ValueError: nums.append(np.nan)
        if np.isfinite(nums).sum()>=2 and not line.lstrip().startswith('#'):
            if not data or len(nums)==len(data[0]):
                data.append(nums)
                if track: locations.append((start,line))
        elif not data: header=fields
    if not data: raise ValueError('没有可用数值列')
    a=np.array(data)
    cols=np.where(np.isfinite(a).any(axis=0))[0]
    return [header[i] if len(header)==a.shape[1] else f'Col {i+1}' for i in cols],a[:,cols],cols,locations

class Bus(QObject):
    ready=Signal(int,int,QImage,str)

class Thumb(QRunnable):
    def __init__(self,bus,generation,index,path,ranges=None):
        super().__init__()
        self.args=bus,generation,index,path
        self.ranges=ranges or {}
        self.tokens=theme_tokens().copy()

    def run(self):
        bus,g,i,path=self.args
        tokens=self.tokens
        image=QImage(320,180,QImage.Format_RGB32)
        image.fill(QColor(tokens['plot_bg']))
        error=''
        try:
            a=read(path)[1][:,:2]
            a=a[np.isfinite(a).all(axis=1)]
            if not len(a): raise ValueError('没有有效数据点')
            low,high=a.min(axis=0),a.max(axis=0)
            for column,axis in enumerate(('x','y')):
                if axis in self.ranges: low[column],high[column]=self.ranges[axis]
            a=(a-low)/np.maximum(high-low,1e-30)
            points=QPolygonF([QPointF(10+300*x,168-155*y) for x,y in a[::max(1,len(a)//1200)]])
            painter=QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor(tokens['accent_text'] if tokens['is_dark'] else '#004990'),2))
            painter.setClipRect(9,12,302,157)
            painter.drawPolyline(points)
            painter.end()
        except Exception as exc: error=str(exc)
        bus.ready.emit(g,i,image,error)
