from .ui_language import ui_text
from .history import editing
from .inspector import InspectorPage
from .plotting import fonts, guide_layout, guide_position, guide_shift, guide_text
from .theme import theme_tokens
import math
from functools import partial

import pyqtgraph as pg
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QListWidget, QListWidgetItem, QLineEdit, QComboBox,
    QDoubleSpinBox, QLabel, QCheckBox, QColorDialog, QGraphicsTextItem,
    QDialog, QFormLayout, QPlainTextEdit, QSpinBox, QDialogButtonBox)


class GuideLabel(pg.TextItem):
    """Keep every label above all guide strokes, including later siblings."""
    def __init__(self,view,panel,index,g):
        self.vertical=g['axis']=='x'
        super().__init__(anchor=(.5,.5),angle=90 if self.vertical else 0,
                         color=g['color'],fill=theme_tokens()['plot_bg'])
        self.setParentItem(view)
        self.setZValue(10)
        self.view=view
        self.panel=panel
        self.index=index
        self.movable=not g['lock']
        self.orthoPos=guide_position(g)
        self.textItem.document().setDocumentMargin(1)
        self.setText(guide_text(g['value']))
        if self.movable:
            self.setCursor(Qt.SizeVerCursor if g['axis']=='x' else Qt.SizeHorCursor)

    def place(self,pos,cross,width):
        self.orthoPos=pos
        length=self.view.height() if self.vertical else self.view.width()
        center=pos*length+guide_shift(pos,length,width)
        x,y=(cross,center) if self.vertical else (center,cross)
        self.setPos(x,self.view.height()-y)

    def hoverEvent(self,event):
        if self.movable and not event.isExit(): event.acceptDrags(Qt.LeftButton)

    def mouseDragEvent(self,event):
        if not self.movable or event.button()!=Qt.LeftButton: return
        event.accept()
        length=self.view.height() if self.vertical else self.view.width()
        if length<=0: return
        if event.isStart():
            self.panel.list.setCurrentRow(self.index)
            self.before=self.panel.host.snapshot()
            self.initial=self.orthoPos
            self.initial_manual=self.panel.items[self.index].get('label_position')
        delta=event.scenePos()-event.buttonDownScenePos()
        offset=-delta.y() if self.vertical else delta.x()
        self.panel.move_label(self.index,max(0,min(1,self.initial+offset/length)))
        if event.isFinish():
            # Dropping at the same fraction can still pin an automatic label.
            if self.panel.items[self.index].get('label_position')!=self.initial_manual:
                self.panel.host.remember('移动坐标标签',self.before)
            self.before=None


class Note(QGraphicsTextItem):
    """Use fractions of the plot rectangle so notes survive zoom and export."""
    def __init__(self,plot,panel,index,data):
        super().__init__(plot.vb)
        self.before=None
        self.view=plot.vb
        self.panel=panel
        self.index=index
        self.note=data
        self.setPlainText(data['text'])
        self.refresh_theme()
        font=self.font()
        font.setPointSize(data['size'])
        self.setFont(font)
        self.setZValue(12)
        self.setAcceptedMouseButtons(Qt.NoButton if data['lock'] else Qt.LeftButton)
        if not data['lock']: self.setCursor(Qt.SizeAllCursor)
        self.view.sigResized.connect(self.reposition)
        self.reposition()

    def refresh_theme(self):
        tokens = theme_tokens()
        color = self.note['color']
        if tokens['is_dark'] and color.lower() in ('#20384c', '#152c40', '#000000'):
            color = tokens['plot_fg']
        self.setDefaultTextColor(QColor(color))

    def reposition(self):
        rect=self.view.rect()
        bounds=self.boundingRect()
        self.setPos(rect.width()*self.note['x']-bounds.width()/2,
                    rect.height()*self.note['y']-bounds.height()/2)

    def mousePressEvent(self,event):
        self.panel.list.setCurrentRow(self.index)
        self.offset=event.pos()-self.boundingRect().center()
        self.before=self.panel.host.snapshot()
        event.accept()

    def mouseMoveEvent(self,event):
        pt=self.view.mapFromScene(event.scenePos())-self.offset
        for key,value,length,extent in (
                ('x',pt.x(),self.view.width(),self.boundingRect().width()),
                ('y',pt.y(),self.view.height(),self.boundingRect().height())):
            if length<=0: continue
            margin=min(.5,extent/(2*length))
            self.note[key]=max(margin,min(1-margin,value/length))
        self.reposition()
        event.accept()

    def mouseReleaseEvent(self,event):
        if self.before is not None and self.before[0]!=self.panel.host.cfg:
            self.panel.host.remember('移动说明文本',self.before)
        self.before=None
        event.accept()


class TextDialog(QDialog):
    def __init__(self,parent,data,count):
        super().__init__(parent)
        self.setWindowTitle(ui_text('图内说明文本'))
        self.setMinimumWidth(380)
        form=QFormLayout(self)
        self.content=QPlainTextEdit()
        self.content.setPlainText(data['text'])
        self.content.setPlaceholderText(ui_text('输入说明，支持多行'))
        form.addRow(self.content)
        self.size_box=QSpinBox()
        self.size_box.setRange(6,48)
        self.size_box.setSuffix(' pt')
        self.size_box.setValue(data['size'])
        form.addRow(ui_text('字号'),self.size_box)
        self.target=QSpinBox()
        self.target.setRange(1,max(count,data['panel']+1))
        self.target.setValue(data['panel']+1)
        form.addRow(ui_text('子图序号'),self.target)
        form.addRow(QLabel(ui_text('从上到下或从左到右编号。添加后可在图中拖动。')))
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        ok=buttons.button(QDialogButtonBox.Ok)
        ok.setEnabled(bool(data['text']))
        self.content.textChanged.connect(lambda:ok.setEnabled(bool(self.content.toPlainText().strip())))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class Guides(InspectorPage):
    styles={'--':Qt.DashLine,'-':Qt.SolidLine,':':Qt.DotLine,'-.':Qt.DashDotLine}

    def __init__(self,window):
        super().__init__()
        self.host=window
        self.lines=[]
        self.notes=[]
        self.busy=False
        layout=QVBoxLayout(self.widget())
        buttons=QHBoxLayout()
        for title,axis in [('＋ 竖线  X','x'),('＋ 横线  Y','y')]:
            button=QPushButton(ui_text(title))
            button.clicked.connect(lambda checked=False,k=axis:self.add(k))
            buttons.addWidget(button)
        add_text=QPushButton(ui_text('＋ 文本'))
        add_text.clicked.connect(self.add_text)
        buttons.addWidget(add_text)
        layout.addLayout(buttons)
        self.list=QListWidget()
        self.list.setMinimumHeight(75)
        self.list.currentRowChanged.connect(self.select)
        self.list.itemChanged.connect(self.visibility)
        layout.addWidget(self.list,1)
        self.editor=QWidget()
        form=QGridLayout(self.editor)
        form.setContentsMargins(0,0,0,0)
        self.value=QLineEdit()
        self.value.editingFinished.connect(self.coordinate)
        self.axis=QLabel(ui_text('坐标'))
        form.addWidget(self.axis,0,0)
        form.addWidget(self.value,0,1,1,2)
        remove=QPushButton(ui_text('移除'))
        remove.clicked.connect(self.remove)
        form.addWidget(remove,0,3)
        self.color=QPushButton(ui_text('颜色'))
        self.color.clicked.connect(self.pick)
        self.style=QComboBox()
        self.style.addItems([ui_text(item) for item in ['虚线','实线','点线','点划线']])
        self.width=QDoubleSpinBox()
        self.width.setRange(.2,10)
        self.width.setSingleStep(.2)
        self.width.setSuffix(' px')
        self.label=QCheckBox(ui_text('显示坐标'))
        self.lock=QCheckBox(ui_text('锁定位置'))
        self.style.currentIndexChanged.connect(self.update_style)
        self.width.valueChanged.connect(self.update_style)
        self.label.toggled.connect(self.update_style)
        self.lock.toggled.connect(self.update_style)
        form.addWidget(self.color,1,0)
        form.addWidget(self.style,1,1)
        form.addWidget(self.width,1,2,1,2)
        form.addWidget(self.label,2,0,1,2)
        form.addWidget(self.lock,2,2,1,2)
        self.position_title=QLabel(ui_text('标签位置'))
        self.position=QDoubleSpinBox()
        self.position.setRange(0,100)
        self.position.setDecimals(1)
        self.position.setSuffix(' %')
        self.position.setKeyboardTracking(False)
        self.position.setToolTip(ui_text('竖线从下往上，横线从左往右。也可直接拖动图中的数字。'))
        self.position.valueChanged.connect(self.position_changed)
        self.auto_position=QPushButton(ui_text('自动错开'))
        self.auto_position.clicked.connect(self.reset_position)
        form.addWidget(self.position_title,3,0)
        form.addWidget(self.position,3,1,1,2)
        form.addWidget(self.auto_position,3,3)
        self.edit_note=QPushButton(ui_text('编辑文本…'))
        self.edit_note.clicked.connect(self.edit_text)
        form.addWidget(self.edit_note,0,0,1,3)
        self.list.itemDoubleClicked.connect(lambda item:self.edit_text())
        layout.addWidget(self.editor)
        self.reload()

    @property
    def items(self):
        return self.host.cfg.setdefault('guides',[])

    @editing('添加说明文本')
    def add_text(self):
        if not self.host.plots:
            self.host.statusBar().showMessage(ui_text('请先添加可见的光谱图层'),4000)
            return
        self.host.tabs.setCurrentWidget(self)
        self.text_dialog(None)

    @editing('编辑说明文本')
    def edit_text(self):
        i=self.list.currentRow()
        if i>=0 and self.items[i]['axis']=='text': self.text_dialog(i)

    def text_dialog(self,i):
        tokens = theme_tokens()
        default_color = tokens['plot_fg'] if tokens['is_dark'] else '#20384c'
        data=self.items[i] if i is not None else dict(axis='text',text='',x=.5,y=.3,
                panel=0,size=12,color=default_color,lock=False,visible=True)
        dialog=TextDialog(self,data,len(self.host.plots))
        if dialog.exec():
            data.update(text=dialog.content.toPlainText().strip(),size=dialog.size_box.value(),
                        panel=dialog.target.value()-1)
            if i is None:
                i=len(self.items)
                self.items.append(data)
            self.reload(i)
            self.paint_lines()
        dialog.deleteLater()

    @editing('辅助线')
    def add(self,axis):
        if not self.host.plots:
            self.host.statusBar().showMessage(ui_text('请先添加可见的光谱图层'),4000)
            return
        self.host.tabs.setCurrentWidget(self)
        lo,hi=self.host.plots[0].viewRange()[int(axis=='y')]
        value=(lo+hi)/2
        while any(g['axis']==axis and g['value']==value for g in self.items):
            value+=(hi-lo)*.05
            if value>=hi: break
        self.items.append(dict(axis=axis,value=float(f'{value:.10g}'),visible=True,
            color='#9751ac' if axis=='x' else '#167b70',style='--',width=1.4,label=True,lock=False))
        self.reload(len(self.items)-1)
        self.paint_lines()
        self.value.setFocus()
        self.value.selectAll()

    def reload(self,index=0):
        self.list.blockSignals(True)
        self.list.clear()
        for g in self.items:
            icon=QPixmap(12,12)
            icon.fill(QColor(g['color']))
            item=QListWidgetItem(QIcon(icon),self.caption(g),self.list)
            item.setCheckState(Qt.Checked if g['visible'] else Qt.Unchecked)
        self.list.setCurrentRow(min(index,len(self.items)-1))
        self.list.blockSignals(False)
        self.select(self.list.currentRow())

    @staticmethod
    def caption(g):
        if g['axis']=='text': return ui_text('文本 · 图 {}   ').format(g['panel']+1)+next(iter(g['text'].splitlines()),'')
        return ui_text('竖线   X = ' if g['axis']=='x' else '横线   Y = ')+str(g['value'])

    def select(self,i):
        self.editor.setEnabled(i>=0)
        self.edit_note.setVisible(i>=0 and self.items[i]["axis"]=="text")
        if i<0:
            for widget in (self.axis,self.value,self.style,self.width,self.label,self.position_title,self.position,self.auto_position):
                widget.show()
            self.value.clear()
            return
        g=self.items[i]
        self.busy=True
        text=g['axis']=='text'
        self.edit_note.setVisible(text)
        for widget in (self.axis,self.value,self.style,self.width,self.label,self.position_title,self.position,self.auto_position):
            widget.setVisible(not text)
        self.color.setStyleSheet('background:'+g['color']+';color:white')
        if not text:
            self.axis.setText(g['axis'].upper()+' =')
            self.value.setText(str(g['value']))
            self.value.setReadOnly(g['lock'])
            self.style.setCurrentIndex(list(self.styles).index(g['style']))
            self.width.setValue(g['width'])
            self.label.setChecked(g['label'])
            with QSignalBlocker(self.position):
                pos=next((line.label.orthoPos for _,j,line in self.lines
                          if j==i and hasattr(line,'label') and 'label_position' not in g),guide_position(g))
                self.position.setValue(100*pos)
            self.position.setEnabled(g['label'] and not g['lock'])
            self.auto_position.setEnabled(self.position.isEnabled() and 'label_position' in g)
        self.lock.setChecked(g['lock'])
        self.busy=False

    @editing('辅助线')
    def coordinate(self):
        i=self.list.currentRow()
        if self.busy or i<0 or self.items[i]['axis']=='text' or self.value.isReadOnly(): return
        try:
            value=float(self.value.text())
            if not math.isfinite(value): raise ValueError
        except ValueError:
            self.select(i)
            self.host.statusBar().showMessage(ui_text('请输入有效的数值坐标'),4000)
            return
        if value!=self.items[i]['value']:
            self.items[i]['value']=value
            self.reload(i)
            self.paint_lines()

    @editing('辅助线')
    def update_style(self):
        i=self.list.currentRow()
        if self.busy or i<0: return
        if self.items[i]['axis']=='text':
            self.items[i]['lock']=self.lock.isChecked()
            self.paint_lines()
            return
        self.items[i].update(style=list(self.styles)[self.style.currentIndex()],
            width=self.width.value(),label=self.label.isChecked(),lock=self.lock.isChecked())
        self.value.setReadOnly(self.lock.isChecked())
        self.position.setEnabled(self.label.isChecked() and not self.lock.isChecked())
        self.auto_position.setEnabled(self.position.isEnabled() and 'label_position' in self.items[i])
        self.paint_lines()

    @editing('移动坐标标签')
    def position_changed(self,value):
        i=self.list.currentRow()
        if i>=0 and self.position.isEnabled() and self.items[i]['axis']!='text':
            self.move_label(i,value/100)

    def move_label(self,i,pos):
        self.items[i]['label_position']=pos
        self.auto_position.setEnabled(True)
        self.layout_labels()

    @editing('自动错开')
    def reset_position(self):
        i=self.list.currentRow()
        if i<0: return
        self.items[i].pop('label_position',None)
        self.auto_position.setEnabled(False)
        self.layout_labels()

    def layout_labels(self,view=None,*args):
        if not self.lines: return
        selected=self.list.currentRow()
        for plot in self.host.plots:
            vb=plot.vb
            if view is not None and view is not vb: continue
            width,height=vb.width(),vb.height()
            ranges=vb.viewRange()
            measured=[]
            labels={}
            for owner,i,line in self.lines:
                if owner is not plot or not hasattr(line,'label'): continue
                g=self.items[i]
                vertical=g['axis']=='x'
                lo,hi=ranges[0 if vertical else 1]
                if hi==lo: continue
                cross=(g['value']-lo)/(hi-lo)*(width if vertical else height)
                rect=line.label.textItem.boundingRect()
                measured.append((i,g,cross,rect.width(),rect.height()))
                labels[i]=line.label
            positions=guide_layout(measured,width,height,4)
            for i,g,cross,w,_ in measured:
                label=labels[i]
                # A clipped label can otherwise leave digits inside the plot
                # even though the corresponding guide is outside the range.
                label.setVisible(i in positions)
                pos=positions.get(i,guide_position(g))
                label.place(pos,cross,w)
                if i==selected and plot is self.host.plots[0]:
                    with QSignalBlocker(self.position):
                        self.position.setValue(100*pos)

    @editing('辅助线')
    def visibility(self,item):
        if self.busy: return
        self.items[self.list.row(item)]['visible']=item.checkState()==Qt.Checked
        self.paint_lines()

    @editing('辅助线')
    def remove(self):
        i=self.list.currentRow()
        if i<0: return
        self.items.pop(i)
        self.reload(i)
        self.paint_lines()

    @editing('辅助线')
    def pick(self):
        i=self.list.currentRow()
        if i<0: return
        color=QColorDialog.getColor(QColor(self.items[i]['color']),self)
        if color.isValid():
            self.items[i]['color']=color.name()
            self.reload(i)
            self.paint_lines()

    def dragged(self,i,line):
        if not line.moving: return
        if not getattr(line,'history_started',False):
            self.host.remember('拖动辅助线',self.host.snapshot())
            line.history_started=True
        g=self.items[i]
        g['value']=float(line.value())
        self.list.setCurrentRow(i)
        self.busy=True
        self.list.item(i).setText(self.caption(g))
        self.value.setText(str(g['value']))
        for _,j,other in self.lines:
            if j!=i: continue
            if other is not line: other.setValue(g['value'])
            if hasattr(other,'label'): other.label.setText(guide_text(g['value']))
        self.busy=False
        self.layout_labels()

    def clear_notes(self):
        for note in self.notes:
            try: note.view.sigResized.disconnect(note.reposition)
            except (RuntimeError,TypeError): pass
            try:
                scene=note.scene()
                if scene is not None: scene.removeItem(note)
            except RuntimeError: pass
        self.notes.clear()

    def clear_lines(self):
        for plot,_,line in self.lines:
            if hasattr(line,'label'):
                line.label.setParentItem(None)
                if scene:=line.label.scene(): scene.removeItem(line.label)
            plot.removeItem(line)
        self.lines.clear()

    def paint_lines(self):
        self.clear_notes()
        self.clear_lines()
        for panel,plot in enumerate(self.host.plots):
            for i,g in enumerate(self.items):
                if not g['visible']: continue
                if g['axis']=='text':
                    if panel==g['panel']: self.notes.append(Note(plot,self,i,g))
                    continue
                vertical=g['axis']=='x'
                pen=pg.mkPen(g['color'],width=g['width'],style=self.styles[g['style']])
                line=pg.InfiniteLine(pos=g['value'],angle=90 if vertical else 0,
                    movable=not g['lock'],pen=pen,hoverPen=pg.mkPen(g['color'],width=g['width']+1))
                if g['label']:
                    line.label=GuideLabel(plot.vb,self,i,g)
                    font=self.font()
                    font.setPointSize(fonts(self.host.cfg)['guide'])
                    line.label.setFont(font)
                line.setZValue(8)
                line.sigPositionChangeFinished.connect(lambda obj:setattr(obj,"history_started",False))
                line.sigPositionChanged.connect(partial(self.dragged,i))
                plot.addItem(line,ignoreBounds=True)
                self.lines.append((plot,i,line))
        self.layout_labels()
