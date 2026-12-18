from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from xml.etree import ElementTree
from tests.test_plot_panels import exercise
from labcraft.workspace_export import export,Options,preview_image,ExportDialog
from PySide6.QtGui import QImage,QImageReader
from PySide6.QtPdf import QPdfDocument
from PySide6.QtCore import QSize

def check(w,root):
    board=w.board
    (root/'结构.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" width="160" height="60"><path d="M0 40 L30 0 L60 40 L90 0" stroke="#009966" fill="none" stroke-width="3"/></svg>')
    (root/'说明.md').write_text('# Notes\n\nTest',encoding='utf8')
    img=QImage(120,90,QImage.Format_ARGB32)
    img.fill(0x994499dd)
    img.save(str(root/'a.png'))
    w.rescan(force=True)
    board.regrid(2,2)
    for key,name in zip(list(board.frames)[1:],['结构.svg','说明.md','a.png']):
        board.activate(key)
        board.open_asset(name)
    opt=Options(dpi=600)
    dialog=ExportDialog(board)
    assert dialog.options().width==180
    image,notes=preview_image(board,opt)
    assert not notes,notes
    with TemporaryDirectory() as d:
        for ext in ('png','jpg','pdf','svg'):
            file=Path(d)/('test.'+ext)
            export(board,file,opt)
            if ext in ('png','jpg'):
                assert QImageReader(str(file)).size()==QSize(4252,2835)
            elif ext=='svg':
                raw=file.read_bytes()
                assert raw.count(b'<path')>10 and raw.count(b'<image')==1
            else:
                pdf=QPdfDocument(None)
                pdf.load(str(file))
                assert pdf.pageCount()==1 and abs(pdf.pagePointSize(0).width()*25.4/72-180)<.5
                assert file.read_bytes().count(b'/Subtype /Image')<4
                pdf.close()
                del pdf
        before=file.read_bytes()
        try: export(board,file,opt)
        except FileExistsError: pass
        else: raise AssertionError
        assert before==file.read_bytes()
        with patch('labcraft.workspace_export.page',side_effect=OSError):
            try: export(board,Path(d)/'bad.pdf',opt)
            except OSError: pass
            else: raise AssertionError
        with patch.object(ElementTree,'parse',side_effect=ElementTree.ParseError()), \
                TestCase().assertRaisesRegex(OSError,'SVG 输出无效'):
            export(board,Path(d)/'bad.svg',opt)
        assert len(list(Path(d).iterdir()))==4
        session=next(iter(board.documents.values()))
        session.doc.setPlainText('many\n\n'*100)
        assert preview_image(board,opt)[1]
        session.load()
        opt.current=True
        export(board,Path(d)/'single.png',opt)

if __name__=='__main__':
    exercise(check)
    print('PASS workspace export')
