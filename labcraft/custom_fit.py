"""Small, versioned expression models. Project definitions are untrusted data."""
import ast
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np

CUSTOM = "custom@1"
ARCHIVE = "parameters@1"
KINDS = ("single", "multi", "complex")
FUNCTIONS = {name: getattr(np, name) for name in ("exp","log","sqrt","abs","sin","cos","tan")}
BINARY = {ast.Add:np.add, ast.Sub:np.subtract, ast.Mult:np.multiply,
          ast.Div:np.divide, ast.Pow:np.power}
UNARY = {ast.UAdd:np.positive, ast.USub:np.negative}
IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,63}")


@lru_cache(maxsize=128)
def expression(text, names, complex_mode):
    if not text or len(text)>512 or not re.fullmatch(r"[A-Za-z0-9_+\-*/^(). \t]+",text):
        raise ValueError("请检查表达式字符和长度（最多 512 字符）")
    try:
        root=ast.parse(text.replace("^","**"),mode="eval").body
    except (SyntaxError,RecursionError,ValueError):
        raise ValueError("表达式语法错误") from None
    if sum(1 for _ in ast.walk(root))>128:
        raise ValueError("表达式过于复杂")

    def build(node):
        if isinstance(node,ast.Constant) and type(node.value) in (float,int):
            try:
                value=float(node.value)
            except OverflowError:
                raise ValueError("数值超出范围") from None
            if np.isfinite(value):
                return lambda env: value
        if isinstance(node,ast.Name):
            if node.id in names or node.id in ("x","pi") or (complex_mode and node.id=="i"):
                return lambda env: env[node.id]
        if isinstance(node,ast.BinOp) and type(node.op) in BINARY:
            op=BINARY[type(node.op)]
            left,right=build(node.left),build(node.right)
            return lambda env: op(left(env),right(env))
        if isinstance(node,ast.UnaryOp) and type(node.op) in UNARY:
            op=UNARY[type(node.op)]
            arg=build(node.operand)
            return lambda env: op(arg(env))
        if (isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
                and node.func.id in FUNCTIONS and len(node.args)==1 and not node.keywords):
            fn=FUNCTIONS[node.func.id]
            arg=build(node.args[0])
            return lambda env: fn(arg(env))
        raise ValueError("表达式包含未知变量或不支持的运算")
    return build(root)


@dataclass(frozen=True)
class Formula:
    name: str
    kind: str
    common: tuple
    repeat: tuple
    base: str
    term: str

    def __post_init__(self):
        if not all(isinstance(v,str) for v in (self.name,self.kind,self.base,self.term,*self.common,*self.repeat)):
            raise ValueError("自定义函数定义无效")
        if not IDENT.fullmatch(self.name) or self.kind not in KINDS:
            raise ValueError("请使用有效的函数名和类型")
        names=self.common+self.repeat
        if (not 1<=len(names)<=64 or len(set(names))!=len(names)
                or any(not IDENT.fullmatch(n) or n in FUNCTIONS or n in ("x","pi","i") for n in names)):
            raise ValueError("参数名须唯一，使用英文、数字和下划线，不能以数字开头或占用保留字")
        multi=self.kind!="single"
        if bool(self.repeat)!=multi or bool(self.term)!=multi:
            raise ValueError("请核对每峰参数和单峰表达式")
        expression(self.base,self.common,self.kind=="complex")
        if multi:
            expression(self.term,names,self.kind=="complex")

    def definition(self):
        return dict(asdict(self),common=list(self.common),repeat=list(self.repeat))

    @classmethod
    def load(cls,obj):
        try:
            if not isinstance(obj,dict) or not all(isinstance(obj[k],list) for k in ("common","repeat")):
                raise TypeError
            return cls(**dict(obj,common=tuple(obj["common"]),repeat=tuple(obj["repeat"])))
        except (TypeError,KeyError,AttributeError):
            raise ValueError("自定义函数定义无效") from None

    def count(self,values):
        rest=len(values)-len(self.common)
        if not self.repeat and rest==0:
            return 0
        if self.repeat and rest>0 and rest%len(self.repeat)==0 and rest//len(self.repeat)<=999:
            return rest//len(self.repeat)
        raise ValueError("系数数量与公共参数或每峰参数不符")

    def labels(self,count):
        return list(self.common)+[f"{name} [{i+1}]" for i in range(count) for name in self.repeat]

    def response(self,x,values,component):
        count=self.count(values)
        if component is not None and (not count or type(component) is not int or not 0<=component<=count):
            raise ValueError("峰编号超出范围")
        complex_mode=self.kind=="complex"
        base=expression(self.base,self.common,complex_mode)
        if count:
            term=expression(self.term,self.common+self.repeat,complex_mode)
        result=np.zeros(len(x),dtype=complex if complex_mode else float)
        env=dict(zip(self.common,values))
        env.update(pi=np.pi,i=1j)
        try:
            with np.errstate(divide="raise",invalid="raise",over="raise"):
                for start in range(0,len(x),16384):
                    part=slice(start,start+16384)
                    env["x"]=x[part]
                    if not component:
                        result[part]=base(env)
                    for index in range(count):
                        if component is not None and component!=index+1:
                            continue
                        first=len(self.common)+index*len(self.repeat)
                        env.update(zip(self.repeat,values[first:first+len(self.repeat)]))
                        result[part]+=term(env)
                if not np.isfinite(result).all():
                    raise FloatingPointError
        except (ArithmeticError,TypeError):
            raise ValueError("公式计算失败，请检查参数和 X 范围") from None
        return result


def snapshot(model):
    if isinstance(model,Formula):
        return dict(model=CUSTOM,definition=model.definition())
    return dict(model=model)


def restore(record):
    if not isinstance(record.get("model"),str):
        raise ValueError("无法识别拟合模型版本")
    if record["model"]==CUSTOM:
        return Formula.load(record.get("definition"))
    return record["model"]


def name_of(model):
    return model.name if isinstance(model,Formula) else model.split("@")[0]


def real_model(model):
    return isinstance(model,Formula) and model.kind!="complex"


def config_path():
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.GenericConfigLocation))/"CraftStudio"/"LabcraftStudio"/"functions.json"


def read_library():
    path=config_path()
    if not path.exists():
        return []
    items=json.loads(path.read_text(encoding="utf8"))
    if not isinstance(items,list):
        raise ValueError("自定义函数定义无效")
    models=[Formula.load(item) for item in items]
    check_names(models)
    return models


def check_names(items):
    from .fit_models import SOURCES
    names=[name_of(m).casefold() for m in [*SOURCES,*items]]
    if len(set(names))!=len(names):
        raise ValueError("函数名已存在")



def save_library(items):
    from PySide6.QtCore import QSaveFile, QIODevice
    check_names(items)
    path=config_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps([asdict(m) for m in items],indent=2).encode()
    file=QSaveFile(str(path))
    if not file.open(QIODevice.WriteOnly) or file.write(raw)!=len(raw) or not file.commit():
        raise OSError(file.errorString())
