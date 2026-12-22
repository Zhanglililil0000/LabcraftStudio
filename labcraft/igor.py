"""Parse ordinary Igor coefficient tables without interpreting commands."""
import math
import re

from .fit_models import MODEL, validate
from .custom_fit import snapshot

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
ROW = re.compile(
    rf"K(\d+)\s*=\s*({NUMBER})(?:\s*(?:±|\+/?-)\s*({NUMBER}))?\s*(\*HELD\*)?",
    re.I,
)
HEADER = re.compile(r"Coefficient\s+values\s*(?:±|\+/?-)\s*one\s+standard\s+deviation", re.I)


def ordinary_fit(raw,model=MODEL):
    rows = {}
    header = False
    for line_no, line in enumerate(raw.splitlines(), 1):
        line = line.strip().lstrip("\ufeff").replace("−", "-")
        if not line:
            continue
        if HEADER.fullmatch(line):
            if header or rows:
                raise ValueError("请一次只粘贴一组拟合结果")
            header = True
            continue
        m = ROW.fullmatch(line)
        if not m:
            raise ValueError(f"第 {line_no} 行无法识别，请只粘贴普通拟合的系数表")
        index = int(m[1])
        if index in rows:
            raise ValueError(f"第 {line_no} 行重复出现 K{index}")
        error = float(m[3]) if m[3] else None
        if error is not None and (not math.isfinite(error) or error < 0):
            raise ValueError(f"第 {line_no} 行 K{index} 的误差无效")
        rows[index] = (float(m[2]), error, True if m[4] else None)
    if not rows:
        raise ValueError("请粘贴 Igor 的 K0、K1 等系数行")
    for i in range(len(rows)):
        if i not in rows:
            raise ValueError(f"缺少 K{i}，请检查系数表")
    values, errors, held = map(list, zip(*(rows[i] for i in range(len(rows)))))
    validate(values,model,held=held)
    return dict(**snapshot(model),values=values, errors=errors, held=held, raw=raw,
                source="igor_ordinary", error_kind="1σ" if header else None)
