"""Independent checks for the two Igor Voigt models."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import math
import numpy as np
from PySide6.QtWidgets import QApplication
from labcraft.fit_panel import ParameterDialog
from labcraft.fit_models import CHARGED, VOIGT, FADDEEVA, response, validate
from labcraft.fit_export import write_csv
from labcraft.igor import ordinary_fit
from labcraft.global_fit import parse_global, projection
from labcraft.window import Window


def integral(x):
    # Scalar IPF loop with signed amplitude -3, center 3000, Gamma=1, sigma=2.
    dx=10/430
    xi=x-5-dx
    val=norm=0
    while True:
        xi+=dx
        weight=math.exp(-(xi-x)**2/8)/math.sqrt(8*math.pi)
        norm+=weight
        val+=-3/(3000-xi-1j)*weight
        if xi>=x+5+dx:
            return val/norm


def global_text(model):
    fn=model.split('@')[0]
    lines=['Global fit results','Fit converged normally']
    for wave in ('ssp','ppp'):
        lines.append(f'Data Set: root:{wave} vs root:x ; Function: {fn}')
        for i,v in enumerate(values):
            owner='ssp' if i==5 else wave
            key=f'K{i}[{fn}][root:{owner}]'
            row=f'{i} {key} {v} +- 0'
            if i==5:
                row+=' *HELD*'
                if wave=='ppp':
                    row+=' ** LINKED to data set root:ssp coefficient 5: '+key
            lines.append(row)
    return '\n'.join(lines)


app=QApplication.instance() or QApplication([])
x=np.array([2999.,3000.,3001.])
# A locked, absent first peak must not shift the active second peak.
for model in (CHARGED,VOIGT,FADDEEVA):
    raw="\n".join(f"K{i}={v}"+(" *HELD*" if 2<=i<6 else "")
                  for i,v in enumerate([1,-1,0,3000,0,0,4,2999,2,0]))
    record=ordinary_fit(raw,model)
    coeffs,held=record["values"],record["held"]
    active=4/(2999-x-2j)
    with np.errstate(divide="raise",invalid="raise"):
        np.testing.assert_allclose(response(x,coeffs,model=model,held=held),1-1j+active)
        np.testing.assert_array_equal(response(x,coeffs,1,model,held=held),0j)
        np.testing.assert_allclose(response(x,coeffs,2,model,held=held),active)
    with np.testing.assert_raises(ValueError):
        validate(coeffs,model)
    with np.testing.assert_raises(ValueError):
        ordinary_fit(raw.replace("K2=0 *HELD*","K2=0 +- 0"),model)
values=[1,-1,-3,3000,1,2,4,2999,2,0]
# Independent full-line reference for the analytic model via Gaussian quadrature grid.
t=np.linspace(-18,18,36001)
g=np.exp(-t*t/8)
full=np.array([np.sum(-3*g/(3000-u+t-1j))/g.sum() for u in x])
for model in (VOIGT,FADDEEVA):
    first=full if model==FADDEEVA else np.array([integral(float(u)) for u in x])
    expected=1-1j+first+4/(2999-x-2j)
    np.testing.assert_allclose(response(x,values,model=model),expected,atol=2e-13,rtol=0)
    np.testing.assert_allclose(response(x,values,1,model),first)
    np.testing.assert_allclose(response(x,values,0,model),1-1j)
    try: validate([0,0,1,1,0,0],model)
    except ValueError: pass
    else: raise AssertionError('invalid widths')
    run=parse_global(global_text(model))
    ds=projection(run,run['datasets'][1])
    assert run['model']==model and ds['held'][5] and ds['shared'][5]=='root:ssp K5'
    with TemporaryDirectory(dir=Path.cwd()) as folder:
        root=Path(folder)
        path=root/'ssp.csv'
        np.savetxt(path,np.c_[x,x*0],delimiter=',')
        w=Window()
        try:
            assert w.open(root,{'name':'Voigt'})
            w.tree.setCurrentItem(w.items[path.name])
            panel=w.fits
            manual=ParameterDialog(panel,['x','y'],np.c_[x,x*0])
            manual.function.setCurrentIndex(manual.function.findData(CHARGED))
            manual.grid.item(5,1).setText('90')
            manual.function.setCurrentIndex(manual.function.findData(model))
            assert not manual.grid.item(5,1).text()
            def paste(d):
                d.function.setCurrentIndex(d.function.findData(model))
                d.raw.setPlainText('\n'.join(f'K{i} = {v} ± 0.01' for i,v in enumerate(values)))
                assert d.save_button.isEnabled() and 'σ2' in d.grid.item(9,0).text()
                d.accept()
                return d.result()
            with patch.object(ParameterDialog,'exec',paste):
                panel.paste.click()
            assert panel.records.currentData()['model']==model
            panel.add_layer()
            w.residual_toggle.click()
            np.testing.assert_allclose(w.data()[0][2],abs(expected)**2)
            np.testing.assert_allclose(w.data().residuals[0],-abs(expected)**2)
            recipe=w.cat.write_recipe('Voigt',dict(cfg=w.cfg,layers=w.layers,ids=[path.name],project=w.cat.uid))
            assert w.open(root)
            w.load(path=recipe)
            np.testing.assert_allclose(w.data()[0][2],abs(expected)**2)
            dest=root/'export.csv'
            write_csv(dest,x,values,None,['Intensity','Real','Imag'],model)
            np.testing.assert_allclose(np.loadtxt(dest,delimiter=',',skiprows=1),
                                       np.c_[x,abs(expected)**2,expected.real,expected.imag])
        finally:
            with patch.object(w,'confirm_plot_exit',return_value=True):
                w.close()
            app.processEvents()
np.testing.assert_allclose(response(np.array([0.]),[0,0,1,0,0,2],model=FADDEEVA),1j*math.sqrt(math.pi/8))
negative=[1,-1,-3,3000,-1,2]
np.testing.assert_allclose(response(x,negative,model=VOIGT,helper=True),
                           1-1j+np.conj([integral(float(u)) for u in x]))
np.testing.assert_allclose(response(x,negative,model=VOIGT),
                           1-1j+np.array([integral(float(u)) for u in x]))
np.testing.assert_allclose(response(x,negative[:5]+[-2],model=FADDEEVA),1-1j-3/(3000-x-1j))
print('PASS Voigt and Faddeeva')
