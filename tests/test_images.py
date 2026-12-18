from tests.test_plot_panels import exercise
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtCore import QRectF,Qt
from PySide6.QtGui import QImage,QPainter,QTransform
from PySide6.QtWidgets import QMenu
from labcraft.image_panel import ImagePanel,static_svg

def check(w,root):
    (root/'a.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="100" height="50"/></svg>')
    (root/'bad.svg').write_text('<svg><image href="https://example.com"/></svg>')
    broken=root/'broken.svg'
    broken.write_bytes(b'<svg>')
    with TestCase().assertRaisesRegex(ValueError,'SVG 格式无效'):
        static_svg(broken)
    source=QImage(100,50,QImage.Format_ARGB32)
    source.fill(Qt.red)
    for name in ('a.PNG','a.jpeg'):
        assert source.save(str(root/name))
    w.rescan(force=True)
    with patch.object(w,'nodes',{}),patch.object(w,'asset_items',{}):
        w.populate_assets()
        assert not w.asset_items
    menu=QMenu()
    w.asset_menu(menu,w.asset_items['a.svg'])
    with patch('labcraft.assets.resolve',side_effect=OSError('missing')),patch.object(w,'warn') as warn:
        next(a for a in menu.actions() if a.text()=='使用系统程序打开').trigger()
        warn.assert_called_once()
    parent=w.nodes[root]
    assert parent.child(parent.childCount()-2)==w.nodes[w.cat.recipes]
    w.mode.setValue(0)
    w.tree.setCurrentItem(w.asset_items['a.svg'])
    assert isinstance(w.center.currentWidget(),ImagePanel)
    w.mode.setValue(1)
    w.board.regrid(2,2)
    for k,name in zip(list(w.board.frames)[1:],('a.PNG','a.jpeg','a.svg')):
        w.board.activate(k)
        w.board.open_asset(name)
        image=w.board.frames[k].content
        assert isinstance(image,ImagePanel),image.text()
        image.reset_view('original')
        zoom=image.zoom
        with patch.object(image,'transform',return_value=QTransform.fromScale(0,0)):
            image.apply_view()
        assert image.zoom==zoom
        image.toggle()
        assert image.view_state()['background']=='transparent'
        if name=='a.PNG':
            image.zoom=2
            canvas=QImage(80,60,QImage.Format_ARGB32)
            canvas.fill(Qt.transparent)
            painter=QPainter(canvas)
            try:
                image.paint(painter,QRectF(20,20,40,20))
                assert not painter.hasClipping()
            finally: painter.end()
            assert canvas.pixelColor(40,30)==Qt.red
            assert canvas.pixelColor(19,30).alpha()==0
    w.board.replace(k,dict(type='image',path='bad.svg'))
    assert 'SVG' in w.board.frames[k].content.text()

if __name__=='__main__':
    exercise(check)
    print('PASS images')
