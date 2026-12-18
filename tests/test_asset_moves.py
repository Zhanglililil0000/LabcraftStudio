from unittest.mock import patch
import json
from tests.test_plot_panels import exercise
from labcraft import pairs,asset_moves
from labcraft.markdown_panel import MarkdownPanel

def check(w,root):
    board=w.board
    source=root/'结构'
    source.mkdir()
    dest=root/'移动'
    dest.mkdir()
    note=source/'note.md'
    note.write_bytes(b'abc')
    w.rescan(force=True)
    board.divide('horizontal')
    board.open_asset('结构/note.md')
    key=board.active
    with patch.object(w,'recipe_destination',return_value=('a',w.cat.recipes)):
        a=w.save()
        b=w.save(named=True)
    def verify(name):
        for p in (a,b):
            assert json.loads(p.read_bytes())['panels'][key]['path']==name
    w.move_files([source],dest)
    verify('移动/结构/note.md')
    assert board.frames[key].content.session.path==dest/'结构/note.md'
    w.undo()
    verify('结构/note.md')
    assert note.exists()
    # Stop after moving the file and rewriting plans, before or after the revision commit.
    real=asset_moves.update
    def fail(*args):
        real(*args)
        raise OSError('power loss')
    with patch.object(pairs,'recover'),patch.object(asset_moves,'update',fail):
        try: w.cat.move_items([note],dest)
        except OSError: pass
        else: raise AssertionError
    assert not note.exists()
    w.cat.scan()
    w.cat.scan()
    assert note.exists()
    verify('结构/note.md')
    # A partially written batch must restore the exact original bytes.
    snapshots={file:file.read_bytes() for file in (a,b)}
    def partial(folder,plans):
        real(folder,dict(list(plans.items())[:1]))
        raise OSError('partial plan update')
    with patch.object(asset_moves,'update',partial):
        try: w.cat.move_items([note],dest)
        except OSError: pass
        else: raise AssertionError
    assert note.exists() and all(file.read_bytes()==raw for file,raw in snapshots.items())
    with patch.object(pairs,'recover'),patch.object(asset_moves,'update',fail):
        try: w.cat.move_items([note],dest)
        except OSError: pass
    staged=a.read_bytes()
    a.write_bytes(b'{"external":true}')
    try: w.cat.scan()
    except ValueError: pass
    else: raise AssertionError
    assert (w.cat.control/'pair.json').exists() and a.read_bytes()==b'{"external":true}'
    a.write_bytes(staged)
    w.cat.scan()
    verify('结构/note.md')
    with patch.object(pairs,'recover'):
        w.cat.move_items([note],dest)
    w.rescan(force=True)
    w.cat.scan()
    verify('移动/note.md')
    w.undo()
    verify('结构/note.md')
    w.rescan(w.cat.manage([note]),force=True)
    assert not isinstance(board.frames[key].content,MarkdownPanel)
    w.restore_file(next(iter(w.bin_items)))
    assert isinstance(board.frames[key].content,MarkdownPanel)
    note.unlink()
    w.rescan(force=True)
    note.write_bytes(b'replaced')
    w.rescan(force=True)
    assert not isinstance(board.frames[key].content,MarkdownPanel)

if __name__=='__main__':
    exercise(check)
    print('PASS asset moves')
