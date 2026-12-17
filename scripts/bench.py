from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from labcraft.window import Window


from tempfile import TemporaryDirectory
from time import perf_counter
from PySide6.QtTest import QTest
from unittest.mock import patch
from labcraft.spectra import parse
app=QApplication([])
w=Window()
w.max_layers=32
w.setAttribute(Qt.WA_DontShowOnScreen)
w.show()
def measure(name,fn):
    start=perf_counter()
    fn()
    app.processEvents()
    print(name,round((perf_counter()-start)*1000),parse.cache_info(),flush=True)
with TemporaryDirectory(dir='.') as d:
    root=Path(d).resolve()
    try:
        for i in range(300):
            (root/f'scan{i}.csv').write_bytes(Path('samples/SFG_0.csv').read_bytes() if i<32 else b'1,2')
        measure('open',lambda:w.open(root,{'name':'test'}))
        measure('reopen',lambda:w.open(root))
        measure('search',lambda:w.search.setText('scan1'))
        w.search.clear()
        measure('32 curves',lambda:w.add_layers(list(w.items)[:32]))
        measure('style',lambda:w.widthBox.setValue(2))
        measure('refresh',w.rescan)
        with patch.object(w,'recipe_destination',return_value=('demo',w.cat.recipes)):
            measure('save',lambda:w.save(named=True))
        calls=[]
        original=w.build
        def counted(*args):
            calls.append(1)
            return original(*args)
        w.build=counted
        QTest.qWait(1200)
        print('rebuilds after save',len(calls))
    finally:
        from unittest.mock import patch
        with patch.object(w,'confirm_plot_exit',return_value=True):
            w.close()
