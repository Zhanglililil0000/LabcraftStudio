"""Exercise live dual-axis range edits through the modal dialog."""
import sys
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialogButtonBox
from tests.test_plot_panels import exercise


def check(w,root):
    w.add_layers(['x.csv'])
    w.layers[1]['scale']=100
    w.sideBox.setCurrentIndex(1)
    QTest.qWait(80)
    w.guides.add('x')
    w.guides.add('y')
    plot=w.plots[0]
    overlay=w.right_views[plot]
    buttons=w.range_dialog.findChild(QDialogButtonBox)
    errors=[]
    def submit():
        for axis,fields in w.ranges.items():
            for field,value in zip(fields,bounds[axis]):
                field.setText(str(value))
        buttons.button(QDialogButtonBox.Ok).click()
    with patch.object(sys,'excepthook',lambda *args:errors.append(args)):
        for i in range(24):
            bounds=dict(x=(1,2.5+i/20),y=(-1,6+i),y2=(-20,500+i))
            if i%3==2: bounds=dict.fromkeys(bounds,('',''))
            QTimer.singleShot(5,submit)
            w.edit_ranges()
            QTest.qWait(30)
            assert not errors,errors
            main=w.plots[0]
            right=w.right_views[main]
            assert main is plot and right is overlay
            np.testing.assert_allclose(main.viewRange()[0],right.viewRange()[0])
            if i%3!=2:
                np.testing.assert_allclose(main.viewRange()[0],bounds['x'])
                np.testing.assert_allclose(main.viewRange()[1],bounds['y'])
                np.testing.assert_allclose(right.viewRange()[1],bounds['y2'])
            else:
                assert main.viewRange()[1][1]>=4 and right.viewRange()[1][1]>=400
                w.undo()
                QTest.qWait(20)
                assert w.right_views[plot] is overlay
                np.testing.assert_allclose(right.viewRange()[1],[-20,499+i])
        w.fit()
        assert w.right_views[plot] is overlay
        assert not errors,errors
    print('PASS dual ranges')


if __name__=='__main__':
    exercise(check)
