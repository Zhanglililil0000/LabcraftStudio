"""Synthetic workspace smoke and timing checks. No recently opened projects."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
from unittest.mock import patch
import sys
from PySide6.QtCore import Qt,QSettings,QEvent,QCoreApplication
from PySide6.QtWidgets import QApplication
import ctypes
from ctypes import wintypes


def working_set():
    class Counters(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('faults',wintypes.DWORD)]+[
            (name,ctypes.c_size_t) for name in ('peak','current','a','b','c','d','e','f')]
    data=Counters()
    process=wintypes.HANDLE(-1)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(process,ctypes.byref(data),ctypes.sizeof(data)):
        raise ctypes.WinError()
    return round(data.current/2**20),round(data.peak/2**20)

from PySide6.QtTest import QTest
from labcraft.window import Window
from labcraft.workspace_export import Options, export
from labcraft.workspace import keys


def run():
    app=QApplication([])
    with TemporaryDirectory() as d:
        base=Path(d).resolve()
        QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,str(base))
        root=base/'示例'
        root.mkdir()
        (root/'测试.csv').write_bytes(Path('samples/SFG_0.csv').read_bytes())
        (root/'说明.md').write_text('# 实验记录\n\n同一条光谱的两种视图。\n\n- 左图显示完整波段\n- 右图聚焦 2850–2950 cm⁻¹',encoding='utf8')
        (root/'结构.svg').write_text('<svg width="260" height="120" xmlns="http://www.w3.org/2000/svg"><path d="M10 90 L70 30 L135 90 L200 25" stroke="#087d9a" stroke-width="5" fill="none"/></svg>')
        w=Window()
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.resize(1500,930)
        w.show()
        try:
            assert w.open(root,{'name':'工作区示例'})
            w.add_layers(['测试.csv'])
            w.cfg['title']='原始光谱'
            w.render_layers()
            board=w.board
            for n in (2,3):
                start=perf_counter()
                board.regrid(n,n)
                for k in keys(board.root)[1:]:
                    if board.frames[k].spec['type']!='empty': continue
                    board.activate(k)
                    if len(board.plots())<n:
                        w.add_layers(['测试.csv'])
                        w.layers[0]['color']='#ba4b23'
                        w.cfg['title']='局部放大'
                        w.cfg['xr']='2850,2950'
                        w.render_layers()
                    else: board.open_asset('结构.svg' if keys(board.root).index(k)%2==0 else '说明.md')
                app.processEvents()
                print(n,'grid ms',round((perf_counter()-start)*1000))
                order=keys(board.root)
                board.activate(order[0])
                app.processEvents()
                if len(sys.argv)>1 and n==2: w.grab().scaledToWidth(1200,Qt.SmoothTransformation).save(sys.argv[1])
                # Move a real handle and verify that both rows follow.
                s,node=board.splitters[1]
                handle=s.handle(1)
                mid=handle.rect().center()
                QTest.mousePress(handle,Qt.LeftButton,pos=mid)
                QTest.mouseMove(handle,mid+type(mid)(30,0))
                QTest.mouseRelease(handle,Qt.LeftButton,pos=mid)
                app.processEvents()
                assert node['weights']==board.splitters[2][1]['weights']
                assert max(node['weights'])>1,node['weights']
                QTest.mouseClick(board.frames[order[-1]].title,Qt.LeftButton)
                assert board.active==order[-1]
                times=[]
                for i in range(18):
                    start=perf_counter()
                    board.activate(order[i%len(order)])
                    app.processEvents()
                    times.append((perf_counter()-start)*1000)
                print('activate median / max ms',round(median(times)),round(max(times)))
                start=perf_counter()
                export(board,base/f'{n}.png',Options(dpi=600,crop=True))
                print('600dpi ms',round((perf_counter()-start)*1000))
                w.resize(1024,700)
                app.processEvents()
                assert board.width()>0
                w.resize(1500,930)
                QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                print('working set / peak MiB',working_set())
            for _ in range(3):
                board.restore_state()
                QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
                app.processEvents()
                print('reset MiB',working_set())
                board.regrid(2,2)
        finally:
            with patch.object(w,'confirm_plot_exit',return_value=True): w.close()
            app.processEvents()


if __name__=='__main__': run()
