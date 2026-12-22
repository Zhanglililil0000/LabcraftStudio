"""Reviewed models only. Never execute procedure text."""
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

from .custom_fit import Formula, ARCHIVE, restore, real_model

_MODELS_DIR = (
    Path(sys._MEIPASS) / "labcraft" / "models"
    if getattr(sys, "frozen", False)
    else Path(__file__).with_name("models")
)
SOURCE = _MODELS_DIR / "LorenzianFitting.ipf"
MODEL = "sfg_lor@1"
CHARGED = "sfg_lor_ChargedInterface@1"
SOURCES = {MODEL: SOURCE, CHARGED: SOURCE.with_name("LorentzianFitting_ChargedInterface.ipf")}
VOIGT = "sfg_voigt_int_MultiPeak@1"
FADDEEVA = "sfg_voigt@1"
SOURCES.update({VOIGT: SOURCE.with_name("SFG_Voigt_int.ipf"),
                FADDEEVA: SOURCE.with_name("SFG_Complex_Voigt.ipf")})
TITLES = {VOIGT:"Voigt", FADDEEVA:"Faddeeva"}
OUTPUTS = ("拟合强度", "实部", "虚部")
DESCRIPTION = """sfg_lor  ·  v1    多峰 Lorentzian
χ = K0 + i K1 + Σ A / (ω₀ − x − i Γ)
Igor 返回 |χ|²。实部和虚部由同一复响应重建。
K0、K1 为非共振实部、虚部。每峰依次填有符号振幅、中心波数和半高半宽。
残差 = 实验强度 − 拟合强度，按所选列全部原始点计算。"""


DESCRIPTIONS = {MODEL: DESCRIPTION, CHARGED: """sfg_lor_ChargedInterface  ·  v1    带相位的多峰 Lorentzian
χ = K0 + i K1 + Σ A exp(i φ π / 180) / (ω₀ − x − i Γ)
K0、K1 为非共振实部、虚部。每峰依次填写振幅、中心波数、半高半宽、相位（度）。
Igor 返回 |χ|²。总谱和单峰的实部、虚部均由复响应重建。"""}


_WIDTHS = """K0、K1 为非共振实部、虚部。每峰 A、ω₀、Γ（洛伦兹 HWHM）、σ（高斯标准差）。
宽度和中心单位为 cm⁻¹。高斯 FWHM ≈ 2.35482 σ。总强度为 |χ|²。"""
DESCRIPTIONS[VOIGT] = """sfg_voigt_int_MultiPeak · Voigt 数值卷积
对 A/(ω₀ − ξ − iΓ) 作高斯加权平均，半区间 2.5|σ|，N = 430。
强度取 |Γ|，实虚部按 IPF 辅助函数保留 Γ 符号。
""" + _WIDTHS
DESCRIPTIONS[FADDEEVA] = """sfg_voigt · Faddeeva 复 Voigt
每峰 i A √π w((x − ω₀ + i|Γ|)/s) / s，s = √2 |σ|。
按函数体使用 σ 而非文件头所述 FWHM。σ < 10⁻¹² 时使用洛伦兹项。
""" + _WIDTHS


def stride(model):
    if model not in SOURCES:
        raise ValueError("无法识别拟合模型版本")
    return 3 if model == MODEL else 4


def peak_count(values,model):
    if isinstance(model,Formula): return model.count(values)
    if model==ARCHIVE: return len(values)
    return (len(values)-2)//stride(model)


def parameters(count,model=MODEL):
    if isinstance(model,Formula): return model.labels(count)
    if model==ARCHIVE: return [f"K{i}" for i in range(count)]
    names = ["非共振实部", "非共振虚部"]
    for i in range(1, count + 1):
        names.extend([f"A{i} · 振幅", f"ω{i} · 中心 (cm⁻¹)", f"Γ{i} · HWHM (cm⁻¹)"])
        if model == CHARGED:
            names.append(f"φ{i} · 相位 (°)")
        elif model in TITLES:
            names.append(f"σ{i} · 高斯标准差 (cm⁻¹)")
    return names


def validate(values,model=MODEL,*,held=None):
    w = np.asarray(values, dtype=float)
    if model==ARCHIVE or isinstance(model,Formula):
        if w.ndim!=1 or not len(w) or not np.isfinite(w).all():
            raise ValueError("请填写有限的系数值")
        if isinstance(model,Formula): model.count(w)
        return w
    size=stride(model)
    if w.ndim != 1 or len(w) < 2+size or (len(w)-2) % size or not np.isfinite(w).all():
        raise ValueError(f"{model.split('@')[0]} 需要 2 + {size}N 个有限数值，请核对函数及系数表")
    # A fixed zero amplitude disables only this dataset's peak. Its center
    # and other parameters may still be linked to an active peak elsewhere.
    if held is not None and len(held)!=len(w):
        raise ValueError("固定标记与系数数量不符")
    disabled=np.zeros(len(w[2::size]),dtype=bool)
    if held is not None:
        disabled=(w[2::size]==0) & np.array([flag is True for flag in held[2::size]])
    width=w[4::size]
    if model in TITLES:
        sigma=w[5::size]
        if model==VOIGT:
            sigma=abs(sigma)
        if np.any((width==0) & (sigma<1e-12) & ~disabled):
            raise ValueError("洛伦兹和高斯有效宽度不能同时为零")
    elif np.any((width<0) | ((width==0) & ~disabled)):
        raise ValueError("每个峰的半高半宽必须大于零")
    return w


def response(x, values, component=None, model=MODEL, *, helper=False, held=None):
    x = np.asarray(x, dtype=float)
    w = validate(values,model,held=held)
    if model==ARCHIVE: raise ValueError("仅保存参数，无法计算曲线")
    if isinstance(model,Formula): return model.response(x,w,component)
    peaks=w[2:].reshape(-1,stride(model))
    if component is not None and not 0 <= component <= len(peaks):
        raise ValueError("峰编号超出范围")
    z = np.full(len(x), complex(w[0], w[1]) if not component else 0j)
    for i,peak in enumerate(peaks,1):
        if component is not None and i != component:
            continue
        amplitude,center,width=peak[:3]
        if amplitude==0:
            continue  # Avoid 0/0 at the center of a disabled peak.
        if model in TITLES:
            from .voigt import peak as voigt_peak
            numerical=model==VOIGT
            gamma=width if numerical and helper else abs(width)
            sigma=abs(peak[3]) if numerical else peak[3]
            z += amplitude*voigt_peak(x,center,gamma,sigma,numerical)
            continue
        if model==CHARGED:
            amplitude=amplitude*np.exp(1j*np.deg2rad(peak[3]))
        z += amplitude / (center - x - 1j * width)
    return z


def fingerprint(data, x, y):
    return sha256(np.ascontiguousarray(data[:, [x, y]], dtype="<f8")).hexdigest()


def check(data, record):
    model=restore(record)
    if not isinstance(model,Formula) and model!=ARCHIVE and model not in SOURCES:
        raise ValueError("无法识别拟合模型版本")
    x, y = record["x"], record["y"]
    if min(x, y) < 0 or max(x, y) >= data.shape[1] or fingerprint(data, x, y) != record["digest"]:
        raise ValueError("原始光谱数据已变化，请核对后另存参数")


MAX_PLOT_POINTS=1_000_000


def plot_grid(x,mode,count):
    """Build X coordinates only. Nonuniform scans retain their acquisition order."""
    if mode==1 or len(x)<2 or not np.isfinite(x).all(): return x
    if mode==0:
        if x[0]==x[-1] or np.any(np.diff(x)*np.sign(x[-1]-x[0])<0):
            return np.interp(np.linspace(0,len(x)-1,count),np.arange(len(x)),x)
        return np.linspace(x[0],x[-1],count)
    n=min(MAX_PLOT_POINTS,len(x)*mode)
    if n<=len(x): return x
    return np.interp(np.linspace(0,len(x)-1,n),np.arange(len(x)),x)


def model_values(x,record,output,component=None):
    if output not in (*OUTPUTS, "拟合值", "残差"):
        raise ValueError("无法识别拟合输出")
    if output == "残差" and component is not None:
        raise ValueError("只有总谱可以计算残差")
    model=restore(record)
    if real_model(model) and output not in ("拟合值","残差"):
        raise ValueError("实数函数仅输出拟合值")
    z = response(x, record["values"],component,model,
                 helper=output in ("实部","虚部"),held=record.get("held"))
    if output=="拟合值" and not real_model(model):
        raise ValueError("无法识别拟合输出")
    fitted=z if real_model(model) else abs(z)**2
    return {
        "拟合值": lambda: fitted,
        "拟合强度": lambda: fitted,
        "实部": lambda: z.real,
        "虚部": lambda: z.imag,
        "残差": lambda: fitted,
    }[output]()


def derived(data, record, output, component=None):
    check(data,record)
    x,y=record['x'],record['y']
    fitted=model_values(data[:,x],record,output,component)
    result=data.astype(float,copy=True)
    result[:,y]=data[:,y]-fitted if output=='残差' else fitted
    return result
