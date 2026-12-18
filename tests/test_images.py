from tests.test_plot_panels import exercise
from PySide6.QtGui import QImage
from labcraft.image_panel import ImagePanel

def check(w,root):
    (root/'a.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="100" height="50"/></svg>')
    (root/'bad.svg').write_text('<svg><image href="https://example.com"/></svg>')
    for name in ('a.PNG','a.jpeg'):
        assert QImage(100,50,QImage.Format_ARGB32).save(str(root/name))
    w.rescan(force=True)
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
        image.toggle()
        assert image.view_state()['background']=='transparent'
    w.board.replace(k,dict(type='image',path='bad.svg'))
    assert 'SVG' in w.board.frames[k].content.text()

if __name__=='__main__':
    exercise(check)
    print('PASS images')
