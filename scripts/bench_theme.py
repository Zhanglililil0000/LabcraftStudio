"""Offscreen theme-switch benchmark using only a temporary synthetic project."""
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import median
from time import perf_counter
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from labcraft import theme
from labcraft.window import Window


def run():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory() as tmp:
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tmp)
        root = Path(tmp) / 'project'
        root.mkdir()
        data = Path(__file__).resolve().parents[1] / 'samples' / 'SFG_0.csv'
        for i in range(8):
            (root / f'spectrum-{i}.csv').write_bytes(data.read_bytes())
        theme.apply_theme(app, theme.DEFAULT_THEME, persist=False)
        win = Window()
        win.warn = lambda msg: (_ for _ in ()).throw(AssertionError(msg))
        win.resize(1440, 900)
        win.show()
        try:
            assert win.open(root, {'name': 'Theme benchmark'})
            win.add_layers(['spectrum-0.csv', 'spectrum-1.csv'])
            win.board.regrid(2, 2)
            for key in list(win.board.frames)[1:]:
                win.board.activate(key)
                win.add_layers(['spectrum-2.csv', 'spectrum-3.csv'])
            app.processEvents()
            for mode in (1, 0):
                win.mode.setValue(mode)
                if mode == 0:
                    win.tree.setCurrentItem(win.nodes[root])
                    win.browser.pool.waitForDone()
                app.processEvents()
                times = []
                for _ in range(3):
                    for key in ('darkroom', 'titanium', 'aurora_light'):
                        start = perf_counter()
                        theme.apply_theme(app, key, persist=False)
                        app.processEvents()
                        times.append((perf_counter()-start)*1000)
                print(f'{"analysis" if mode else "browse"}: median {median(times):.1f} ms, max {max(times):.1f} ms', flush=True)
        finally:
            with patch.object(win, 'confirm_plot_exit', return_value=True):
                win.close()
            app.processEvents()


if __name__ == '__main__':
    run()
