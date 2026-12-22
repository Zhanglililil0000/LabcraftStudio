"""Run as a separate Qt process with python -m tests.test_robustness."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import site
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import venv

import numpy as np
from matplotlib.axes import Axes
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from labcraft import catalog, plotting
from labcraft.catalog import Catalog
from labcraft.fit_export import ExportDialog
from labcraft.fit_models import MODEL, check, derived, fingerprint, response
from labcraft.fit_panel import ParameterDialog
from labcraft.global_fit import parse_global
from labcraft.history import History
from labcraft.importer import import_one
from labcraft.processing import Document
from labcraft.recycle import records
from labcraft.snr import SNRDialog
from labcraft.spectra import Bus, Thumb, read
from labcraft.window import Window


def check_launcher(root):
    project = root/"Studio (x86)!"
    project.mkdir()
    shutil.copyfile(Path(__file__).resolve().parents[1]/"run.bat",project/"run.bat")
    env = os.environ.copy()
    for key in ("LABCRAFT_PYTHON","CONDA_PREFIX","VIRTUAL_ENV","PYTHONHOME","PYTHONPATH"):
        env.pop(key,None)
    env.update(USERPROFILE=str(root),LOCALAPPDATA=str(root),ProgramData=str(root),
               PATH=r"C:\Program Files (x86)\Test",PYTHONNOUSERSITE="1",PYTHONIOENCODING="utf-8",
               LABCRAFT_DRY_RUN="1",LABCRAFT_NO_PAUSE="1")

    def launch(*args,**options):
        result = subprocess.run([env["COMSPEC"],"/d","/c","call",str(project/"run.bat"),*args],
                                cwd=root,env={**env,**options},capture_output=True,
                                encoding="utf-8",timeout=45)
        if result.stderr:
            # Some sandboxed Windows interpreters emit a path warning before running any code.
            probe=subprocess.run([sys.executable,"-c","pass"],capture_output=True,encoding="utf-8")
            assert probe.returncode==0 and probe.stderr.startswith("Failed to find real location of ")
            assert result.stderr==probe.stderr,result.stderr
            print("Interpreter diagnostic:",result.stderr.strip())
        return result.returncode,result.stdout.strip()

    def selected(expected,**options):
        code,output = launch(**options)
        assert code == 0 and Path(output) == expected, (code,output)

    code,output = launch()
    assert code != 0 and "main.py" in output
    (project/"main.py").write_text(
        "import json, os, sys\n"
        "print(json.dumps([os.getcwd(), sys.argv[1:], os.environ['PATH'].split(os.pathsep)]))\n"
        "sys.exit(17)\n",encoding="utf-8")

    # A real interpreter without packages must not pass the import probe.
    local = project/".venv"
    venv.EnvBuilder(with_pip=False).create(local)
    local_python = local/"Scripts"/"python.exe"
    code,output = launch(PATH="")
    assert code != 0 and "未找到" in output and "LABCRAFT_PYTHON" in output
    assert all(pkg in output for pkg in ("PySide6","pyqtgraph","numpy","matplotlib"))

    python = Path(sys.executable)
    prefix = python.parent
    registry = root/".conda"/"environments.txt"
    registry.parent.mkdir()
    registry.write_text(str(prefix)+"\n",encoding="utf-8")
    selected(python)
    code,output = launch("two words","(test)!",LABCRAFT_DRY_RUN="0")
    assert code == 17, (code,output)
    cwd,args,path = json.loads(output)
    assert Path(cwd) == project and args == ["two words","(test)!"]
    if (prefix/"conda-meta").is_dir() or (prefix/"Library"/"bin").is_dir():
        assert list(map(Path,path[:3])) == [prefix/"Library"/"bin",prefix/"Scripts",prefix]
    assert path[-1] == env["PATH"]

    # Exercise Conda discovery without a registry or an actual Conda installation.
    registry.unlink()
    conda = root/"miniconda3"/"condabin"/"conda.bat"
    conda.parent.mkdir(parents=True)
    conda.write_text('@echo off\nif "%1 %2"=="info --envs" echo base   *   %TEST_PREFIX%\n',
                     encoding="ascii")
    selected(python,TEST_PREFIX=str(prefix))

    # Reuse the test interpreter's installed wheels without installing or downloading anything.
    packages = [p for p in site.getsitepackages() if Path(p).name == "site-packages"]
    (local/"Lib"/"site-packages"/"deps.pth").write_text(
        "".join(f"import site; site.addsitedir({p!r})\n" for p in packages), encoding="utf-8")
    selected(local_python,CONDA_PREFIX=str(prefix))
    selected(python,LABCRAFT_PYTHON=str(python))
    selected(local_python,LABCRAFT_PYTHON=str(root/"missing.exe"))


if os.name == "nt":
    with TemporaryDirectory() as tmp:
        check_launcher(Path(tmp).resolve())


app = QApplication.instance() or QApplication([])
raises = np.testing.assert_raises
values = [0,0,4,3000,2]
data = np.array([[3000.,7.],[3001.,5.]])
record = dict(name="fit",model=MODEL,x=0,y=1,values=values,digest=fingerprint(data,0,1))
np.testing.assert_allclose(response([3000],values),[2j])
assert derived(data,record,"残差")[0,1] == 3
for output,part in [("未知",None),("残差",0),("残差",1)]:
    with raises(ValueError):
        derived(data,record,output,part)
for col in (-1,2):
    with raises(ValueError):
        check(data,dict(record,x=col))
    with raises(ValueError):
        list(plotting.curves([("bad",data,dict(x=0,y=col))],plotting.defaults))
with raises(ValueError):
    plotting.limits(dict(xr="-inf,inf"),"x")

raw = "\ufeffGlobal fit results\nV_score=1.25e-3 V_npnts=2\n\ufeffData Set: y vs x ; Function: sfg_lor\n"
raw += "\n".join(f"\ufeff{i} K{i}[sfg_lor][y] {v}" for i,v in enumerate(values))
run = parse_global(raw)
assert run["raw"] == raw and run["stats"] == {"V_score":.00125,"V_npnts":2}
with np.testing.assert_raises_regex(ValueError,"第 2 行统计量 V_score 无效"):
    parse_global(raw.replace("1.25e-3","1e500"))

with patch.object(os.path,"isjunction",None,create=True), patch.object(os,"name","nt"), \
        patch.object(os,"lstat",return_value=SimpleNamespace(st_reparse_tag=0xA0000003)):
    assert catalog.entry_is_junction(SimpleNamespace(path="folder"))
with patch.object(os.path,"isreserved",None,create=True), patch.object(os,"name","nt"):
    for name in ["con.txt","prn","NUL .csv","aux","COM9","lpt¹.x","COM²","LPT³"]:
        assert catalog.is_reserved(name)
    assert not catalog.is_reserved("COM10")

for invalid in ("{","[]","null","42",None,b"\xff"):
    assert catalog.parse_meta(invalid) == {}
assert catalog.parse_meta('{"sample":"A"}') == {"sample":"A"}

doc = Document(b"x,y\r\n1,4\r\n2,5\r\n3,6\r\n")
for indices,means in [([0],[]),([1,0],[2,3]),([1,1],[2,3]),([-1],[0]),([3],[0]),
                      ([0],[np.nan]),([1],[np.inf]),([2],[-np.inf])]:
    with raises(ValueError):
        doc.changed(1,indices,means)
assert doc.changed(1,np.array([0,2]),[7,8]) == b"x,y\r\n1,7.0\r\n2,5\r\n3,8.0\r\n"

with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    # Simulate names that Windows cannot create as ordinary source files.
    for stem,expected in [("CON","_CON.csv"),("sample ","sample.csv"),("sample.","sample_2.csv"),
                          ("a?b*","ab.csv"),("...","spectrum.csv")]:
        source = SimpleNamespace(stem=stem,read_bytes=lambda:b"1,2\n")
        target = import_one(source,root,root)
        assert target.name == expected and catalog.valid_name(target.name)
        assert target.read_text() == "1,2\n"
    source = SimpleNamespace(stem="broken",read_bytes=lambda:b"\xff")
    before = set(root.iterdir())
    with np.testing.assert_raises_regex(ValueError,"无法识别文件编码，请确认是否为文本光谱文件"):
        import_one(source,root,root)
    assert set(root.iterdir()) == before

with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    original = root/"source.csv"
    original.write_bytes(b"1,2\n")
    cat = Catalog(root,{"name":"conflicts"})
    try:
        row = cat.files[original.name]
        row["meta"] = "{"
        cat.update([row],{"sample":"preserved"})
        assert catalog.parse_meta(row["meta"]) == {"sample":"preserved"}
        with raises(ValueError):
            cat.identities([original.name,"linked.csv"])
        for target in ("noted.csv","linked.csv"):
            orphan=(root/target).with_suffix(".labmeta.json")
            orphan.write_bytes(b"preserve")
            changes = {original.name:target}
            with raises(FileExistsError):
                cat.relocate(changes,changes)
            assert not cat.db.in_transaction
            assert original.read_bytes() == b"1,2\n" and not (root/target).exists()
            assert orphan.read_bytes()==b"preserve"
            assert dict(cat.db.execute("select path,meta from notes")) == {original.name:row["meta"]}
            assert set(dict(cat.db.execute("select path,uid from links"))) == {original.name}
    finally:
        cat.db.close()

with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    path = root/"a.csv"
    path.write_bytes(b"1,2\n")
    st = path.stat()
    assert read(path)[1][0,1] == 2
    path.write_bytes(b"1,234\n")
    os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns))
    assert read(path)[1][0,1] == 234
    bad = root/"b.dat"
    bad.write_bytes(b"1,NaN,3\nNaN,2,3\n")
    bus = Bus()
    errors = []
    bus.ready.connect(lambda g,i,image,error: errors.append(error))
    Thumb(bus,1,0,bad).run()
    assert errors == ["没有有效数据点"]

    cat = Catalog(root,{"name":"temporary"})
    try:
        assert cat.project["storage_version"] == 2
        assert cat.recipe_paths({"a.csv":"unknown"}) == {"a.csv":"Missing Dataset/unknown/a.csv"}
        with raises(ValueError):
            cat.save_fit(path.name,dict(record,values=[np.nan]))
        assert not cat.fit_records(path.name)
        assert cat.mkdir(root,"  sample  ") == root/"sample"
        recipe = cat.write_recipe("first",{})
        recipe = cat.rename_recipe(recipe,"  ok.JSON  ")
        assert recipe.name == "ok.json"
        assert catalog.recipe_stem("a .json") == "a "
        with raises(ValueError):
            cat.rename_recipe(recipe,"a .json")
        with raises(ValueError):
            cat.write_recipe("a ",{})
        for name in ("","   ",".","..","a.","a?","a\nb","nested/file","a\\b"):
            for method,args in [(cat.mkdir,(root,name)),(cat.write_recipe,(name,{})),
                                (cat.rename_recipe,(recipe,name)),(cat.manage,([path],name))]:
                with raises(ValueError):
                    method(*args)
        group = cat.save_global("original",run,[(path.name,{})])
        cat.change_fit({"run":group},"changed")
        assert cat.fit_records(path.name)[0]["name"] == "changed · y"
        with cat.db:
            cat.db.execute("update fit_records set payload=json_set(payload,'$.dataset',-1)")
        assert not cat.fit_records(path.name)
        with cat.db:
            cat.db.execute("update fit_records set payload=json_set(payload,'$.dataset',0)")
            cat.db.execute("delete from global_runs")
        assert not cat.fit_records(path.name)
        with raises(FileExistsError):
            cat.manage([path,bad],"  test  ")
        cat.manage([path],"test")
        cat.scan()
        cat.manage([bad],"other")
        assert (root/"test.csv").exists() and (root/"other.dat").exists()
        cat.scan()
        cat.manage([root/"other.dat"])
        cat.scan()
        token = "a"*32
        with cat.db:
            cat.db.executemany("insert or replace into trash values(?,?)",[(token,"{"),(token,"[]"),
                (token,json.dumps({"..":f".trash/{token}/.."}))])
        assert list(records(cat).values()) == ["other.dat"]
        for info in ("{","[]","null"):
            cat.file.write_text(info,encoding="utf8")
            with raises(ValueError):
                Catalog(root)
        cat.file.unlink()
        with raises(FileNotFoundError):
            Catalog(root)
    finally:
        cat.db.close()

    out = root/"plot.png"
    curves = [("_sample",data[:,0],data[:,1],"blue","-",1,"left")]
    curves.append(("",*curves[0][1:]))
    def fail(fig,stream,**kwargs):
        assert [t.get_text() for t in fig.axes[0].get_legend().get_texts()] == ["_sample"]
        stream.write(b"partial")
        raise OSError("test")
    with patch.object(plotting.Figure,"savefig",fail), raises(OSError):
        plotting.render(out,curves,plotting.defaults,1)
    assert not out.exists()
    out.write_bytes(b"original")
    with raises(FileExistsError):
        plotting.render(out,curves,plotting.defaults,1)
    assert out.read_bytes() == b"original"

    cfg = dict(plotting.defaults,legend_position="invalid")
    with patch.object(Axes,"legend",autospec=True,side_effect=Axes.legend) as legend:
        plotting.render(root/"fallback.png",curves,cfg,1)
        assert legend.call_args.kwargs["loc"] == "upper left"
    assert cfg["legend_position"] == "invalid"

    dialog = ExportDialog(None,record,data[:,0],None,root/"test.csv")
    with patch.object(QMessageBox,"warning") as warn:
        for name in [".CSV","x.","x .csv"]:
            dialog.filename.setText(name)
            dialog.accept()
        assert warn.call_count == 3
    dialog.deleteLater()

with TemporaryDirectory() as tmp:
    QSettings.setPath(QSettings.IniFormat,QSettings.UserScope,tmp)
    root = Path(tmp).resolve()
    source = root/"sample.csv"
    source.write_bytes(b"x,y,z\n3000,7,8\n3001,5,6\n")
    w = Window()
    try:
        w.cfg["title"] = "unsaved"
        assert w.plot_changed() and w.save() is None
        assert w.open(root,{"name":"layer recovery"})
        with patch("labcraft.workspace_export.ExportDialog") as dialog:
            dialog.return_value.exec.side_effect = RuntimeError("export")
            with raises(RuntimeError):
                w.export_workspace()
            dialog.return_value.deleteLater.assert_called_once()
        for malformed in (None,[],{},{"cfg":[]},{"cfg":None}):
            with np.testing.assert_raises_regex(ValueError,"绘图方案格式无效"):
                w.recipe_content(malformed)
        for malformed in (None,{},[1],[{}]):
            with np.testing.assert_raises_regex(ValueError,"绘图方案图层格式无效"):
                w.recipe_content(dict(cfg={},layers=malformed))
        uid = w.cat.identities([source.name])[source.name]
        old = dict(cfg={},links={"previous.csv":uid},layers=[{"id":"previous.csv"}])
        _,mapped = w.recipe_content(old)
        assert mapped == [{"id":source.name}] and old["layers"] == [{"id":"previous.csv"}]

        with patch.object(QDialog,"exec",return_value=0), patch.object(QDialog,"deleteLater") as cleanup:
            assert w.recipe_destination(None) is None
            w.edit_header(source.name)
            assert cleanup.call_count == 2

        with w.cat.db:
            w.cat.db.execute("insert or replace into notes values(?,?)",(source.name,"{"))
        w.rescan(force=True)
        w.tree.setCurrentItem(w.items[source.name])
        w.inspect()
        assert w.fields["sample"][1].text() == ""
        w.search.setText("sample.csv")
        assert not w.items[source.name].isHidden()
        w.search.clear()

        dialog = ExportDialog(w.fits,record,data[:,0],None,source)
        dialog.filename.setText(" out.csv ")
        with patch.object(QMessageBox,"warning",side_effect=AssertionError):
            dialog.accept()
        assert dialog.result() and (root/"out.csv").is_file()
        dialog.deleteLater()

        layer = dict(w.new_layer(source.name,0),y=2)
        cfg = dict(plotting.defaults,legend_position="invalid",legend_separator=None,
                   legend_fields=["file","column"])
        recipe = w.cat.write_recipe("old",dict(project=w.cat.uid,cfg=cfg,layers=[layer]))
        with patch.object(w,"warn",side_effect=AssertionError):
            w.load(path=recipe)
        before = w.cfg.copy()
        w.legend_panel.sync()
        assert w.cfg == before and not w.plot_changed()
        assert w.legend_panel.position.currentIndex() == w.legend_panel.separator.currentIndex() == 0
        assert w.data()[0][0] == "sample.csv · z"

        source.write_bytes(b"x,y\n3000,7\n3001,5\n")
        w.edit_layer(0)
        assert w.editor.isEnabled() and w.x.isEnabled() and w.y.isEnabled()
        assert (w.x.currentIndex(),w.y.currentIndex()) == (0,-1)
        assert w.layers[0]["y"] == 2
        assert "光谱列号超出范围，请重新选择 X、Y 列" in w.statusBar().currentMessage()
        w.y.setCurrentIndex(1)
        assert w.layers[0]["y"] == 1
        np.testing.assert_allclose(w.data()[0][2],data[:,1])

        w.layers[0]["x"] = 2
        w.edit_layer(0)
        assert (w.x.currentIndex(),w.y.currentIndex()) == (-1,1)
        w.x.setCurrentIndex(0)
        assert w.layers[0]["x"] == 0

        w.layers[0].update(fit=record,output="拟合强度",y=2)
        with patch.object(w.y,"setItemText") as set_text:
            w.edit_layer(0)
            set_text.assert_not_called()
        assert not w.x.isEnabled() and not w.y.isEnabled()

        w.layers[0].update(y=1,residual=True,name="fit")
        w.layers.append(w.new_layer(source.name,1))
        w.cfg["legend_header"] = "Comparison"
        w.render_layers(0)
        main,strip = w.plots[0],w.residual_plots[0]
        legend = main.legend
        for step,side in enumerate([1,0,1,0]):
            if step == 2:
                # Also exercise a layout where the title has already been removed.
                legend.layout.removeItem(legend.heading)
                legend.scene().removeItem(legend.heading)
            w.sideBox.setCurrentIndex(side)
            app.processEvents()
            assert w.plots[0] is main and w.residual_plots[0] is strip
            assert main.legend is legend and len(legend.items) == 2
            assert legend.layout.count() == 6 and legend.layout.itemAt(0,1) is legend.heading
            assert legend.heading.text == "Comparison" and legend.heading.isVisible()
    finally:
        with patch.object(w,"confirm_plot_exit",return_value=True), \
                patch.object(app,"removeEventFilter",wraps=app.removeEventFilter) as remove:
            w.close()
            remove.assert_any_call(w.board)
        app.processEvents()

with patch("labcraft.history.QSettings") as settings:
    invalid = {"clean/window":4, "clean/factor":-1, "history/steps":0, "plot/maxLayers":2000,
               "browse/initialCount":10001, "files/trashLimit":200000,
               "plot/fitSampling":7, "plot/fitPoints":2000000}
    settings.return_value.value.side_effect = invalid.get
    history = History()
    history.start_history()
    assert history.fit_sampling == (5,1000000)
    assert (history.window_size,history.factor,history.steps) == (5,1.01,1)
    assert (history.max_layers,history.thumb_limit,history.bin_limit) == (1000,10000,100000)

for noise in ([],None,["x"],[[0,np.nan]]):
    dialog = SNRDialog(None,"a.csv",["x","y"],data,0,1,dict(baseline=9,noise=noise))
    assert dialog.baseline.currentIndex() == 0 and len(dialog.regions) == 3
    assert not dialog.second.isChecked()
    dialog.deleteLater()

dialog = ParameterDialog(None,["x","y"],data)
dialog.grid.takeItem(0,1)
dialog.grid.setRowCount(10)
dialog.select_model()
for i,value in enumerate(values):
    dialog.grid.item(i,1).setText(str(value))
with patch.object(QMessageBox,"warning") as warn:
    dialog.grid.takeItem(1,2)
    dialog.accept()
    warn.assert_called_once()
dialog.deleteLater()
print("PASS robustness")
