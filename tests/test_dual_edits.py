"""Stress the lifetime of overlaid axes during interactive edits."""
import sys
from unittest.mock import patch

from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QSpinBox
from tests.test_plot_panels import exercise


def check(w,root):
    w.add_layers(['x.csv'])
    w.sideBox.setCurrentIndex(1)
    QTest.qWait(70)
    errors=[]
    def fonts():
        dialog=QApplication.activeModalWidget()
        for size in (12,14,16,13,10):
            dialog.findChild(QSpinBox,'legend').setValue(size)
            QTest.qWait(20)
        dialog.accept()
    with patch.object(sys,'excepthook',lambda *args:errors.append(args)):
        for action in (sys.argv[1:] or ['axis','layers','legend','fonts']):
            print(action,flush=True)
            for i in range(12):
                if action=='axis':
                    w.stack.setCurrentRow(1)
                    w.sideBox.setCurrentIndex(i%2)
                elif action=='layers':
                    if i%2: w.remove_layer()
                    else: w.add_layers(['x.csv'])
                elif action=='legend':
                    w.legend_panel.enabled.click()
                    if w.legend_panel.enabled.isChecked():
                        w.legend_panel.position.setCurrentIndex((i//2)%4)
                        w.legend_panel.header.setText(f'Comparison {i}')
                        w.legend_panel.set_header()
                elif action=='fonts':
                    QTimer.singleShot(10,fonts)
                    w.edit_plot_fonts()
                QTest.qWait(30)
                assert not errors,errors
                assert len(w.right_views)==int(action!='axis' or i%2)
                assert len(w.curve_items)==len(w.layers)
                if action=='legend':
                    assert bool(w.plots[0].legend)==w.legend_panel.enabled.isChecked()
    print('PASS dual edits')


if __name__=='__main__':
    exercise(check)
