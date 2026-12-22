"""Igor Global Fit 2: keep local coefficient slots separate from linked owners."""
import math
import re
from collections import Counter

from .igor import NUMBER
from .fit_models import SOURCES, validate
from .custom_fit import ARCHIVE, Formula, name_of, snapshot

DATA = re.compile(r"Data Set:\s*(.+?)\s+vs\s+(.+?)\s*;\s*Function:\s*(\S+)", re.I)
COEFF = (
    rf"(\d+)\s+K(\d+)\[FUNCTION\]\[([^]]+)\]\s+({NUMBER})"
    rf"(?:\s*(?:±|\+/?-)\s*({NUMBER}))?\s*(\*HELD\*)?"
    r"(?:\s*\*\*\s*LINKED to data set (.+?) coefficient (\d+):\s*K(\d+)\[FUNCTION\]\[([^]]+)\])?")


def function_name(raw):
    names={m[3].casefold():m[3] for line in raw.splitlines() if (m:=DATA.fullmatch(line.strip().lstrip("\ufeff").strip()))}
    if len(names)>1:
        raise ValueError("当前仅支持各数据集使用同一函数的全局拟合")
    if not names: raise ValueError("未找到支持的全局拟合函数，请检查 Function 字段")
    return next(iter(names.values()))


def global_model(raw,custom=()):
    name=function_name(raw)
    for key in (*SOURCES,*custom):
        if name_of(key).casefold()==name.casefold():
            return key
    raise ValueError("未找到支持的全局拟合函数，请检查 Function 字段")


def parse_global(raw,model=None):
    function=function_name(raw)
    detected=ARCHIVE if model==ARCHIVE else global_model(raw,[model] if isinstance(model,Formula) else ())
    if model is not None and model!=detected:
        raise ValueError(f"日志中的函数为 {name_of(detected)}，请核对所选函数")
    coeff=re.compile(COEFF.replace("FUNCTION",re.escape(function)),re.I)
    stats, datasets, rows = {}, {}, {}
    wave = None
    for n, line in enumerate(raw.strip().splitlines(), 1):
        line = line.strip().lstrip("\ufeff").strip().replace("−", "-")
        if not line or (n == 1 and line.lower() == "global fit results"):
            continue
        if line.lower().startswith("fit "):
            stats["status"] = line
        elif line.startswith("V_"):
            for k, v in re.findall(rf"(V_\w+)\s*=\s*({NUMBER})", line):
                try:
                    val = int(v)
                except ValueError:
                    val = float(v)
                    if not math.isfinite(val):
                        raise ValueError(f"第 {n} 行统计量 {k} 无效") from None
                stats[k] = val
        elif m := re.fullmatch(r"Number of iterations:\s*(\d+)", line, re.I):
            stats["iterations"] = int(m[1])
        elif m := DATA.fullmatch(line):
            wave = m[1]
            if wave in datasets:
                raise ValueError(f"重复数据集 {wave}")
            datasets[wave] = dict(wave=wave, xwave=m[2], slots={})
        elif wave and (m := coeff.fullmatch(line)):
            i = int(m[1])
            owner = (m[3], int(m[2]))
            if m[7]:
                if owner != (m[7], int(m[8])) or owner != (m[10], int(m[9])):
                    raise ValueError(f"第 {n} 行 LINKED 引用不一致")
            elif owner != (wave, i):
                raise ValueError(f"第 {n} 行缺少 LINKED 或参数编号不符")
            if (wave, i) in rows:
                raise ValueError(f"第 {n} 行重复参数 K{i}")
            error = float(m[5]) if m[5] else None
            if error is not None and (not math.isfinite(error) or error < 0):
                raise ValueError(f"第 {n} 行误差无效")
            rows[wave, i] = (owner, float(m[4]), error, True if m[6] else None)
            datasets[wave]["slots"][i] = owner
        else:
            raise ValueError(f"第 {n} 行格式或系数函数与日志不符")
    if not datasets:
        raise ValueError("未找到全局拟合数据集")
    params = []
    ids = {}
    for key, (owner, value, error, held) in rows.items():
        if key == owner:
            ids[key] = len(params)
            params.append(dict(wave=key[0], index=key[1], value=value, error=error, held=held))
    for ds in datasets.values():
        slots = ds.pop("slots")
        refs = ds["refs"] = []
        for i in range(len(slots)):
            if i not in slots or slots[i] not in ids:
                raise ValueError(f"{ds['wave']} K{i} 缺失或链接目标无效")
            owner = slots[i]
            if rows[ds["wave"], i][1:] != rows[owner][1:]:
                raise ValueError(f"{ds['wave']} K{i} 与共享参数不一致")
            refs.append(ids[owner])
        validate([params[j]["value"] for j in refs],detected,
                 held=[params[j]["held"] for j in refs])
    return dict(**snapshot(detected),raw=raw, stats=stats, datasets=list(datasets.values()), params=params)


def projection(run, ds):
    counts = Counter(j for d in run["datasets"] for j in d["refs"])
    params = [run["params"][j] for j in ds["refs"]]
    return dict(values=[p["value"] for p in params], errors=[p["error"] for p in params],
                held=[p["held"] for p in params],
                shared=[f"{p['wave']} K{p['index']}" if counts[j] > 1 else ""
                        for p, j in zip(params, ds["refs"])])


def summary(run):
    s = run["stats"]
    return " · ".join(str(v) for v in [s.get("status"), *(
        f"{title} {s[key]}" for key, title in (("V_chisq", "χ²"), ("V_npnts", "点数"),
        ("iterations", "迭代"), ("V_numNaNs", "NaN"), ("V_numINFs", "Inf")) if key in s)] if v)
