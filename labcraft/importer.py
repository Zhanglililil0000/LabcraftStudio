"""Import rectangular text spectra without rounding numeric tokens."""
import csv
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from .catalog import EXT, INVALID_NAME_CHARS, is_junction, is_reserved

NUMBER = re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eEdD][+-]?\d+)?',re.ASCII)


def sources(paths):
    for source in paths:
        if source.is_dir():
            for base, dirs, files in os.walk(source):
                dirs[:] = [d for d in dirs if not is_junction(Path(base)/d)]
                for name in sorted(files):
                    file = Path(base)/name
                    if file.suffix.lower() in EXT and not file.is_symlink():
                        yield file, Path(source.name)/file.parent.relative_to(source)
        elif source.suffix.lower() in EXT:
            yield source, Path()


def convert(source, output, header):
    raw=source.read_bytes()
    if raw.startswith((b'\xff\xfe',b'\xfe\xff')):
        text=raw.decode('utf-16')
    else:
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try: text=raw.decode('gb18030')
            except UnicodeDecodeError as exc:
                raise ValueError('无法识别文件编码，请确认是否为文本光谱文件') from exc
    if '\x00' in text: raise ValueError('不支持二进制数据')
    writer=csv.writer(output)
    labels=[]
    width=0
    count=0
    usable=False
    for n,line in enumerate(text.splitlines(),1):
        line=line.strip(' \r\n')
        if not line.strip(): continue
        comment=line.lstrip().startswith(('#','//','%','!'))
        if comment and width: continue
        line=line.lstrip('#/%! ').strip(' ')
        sep=next((s for s in ('\t',';',',') if s in line),None)
        values=next(csv.reader([line],delimiter=sep,skipinitialspace=True)) if sep else line.split()
        values=[v.strip() for v in values]
        numeric=[bool(NUMBER.fullmatch(v)) for v in values]
        if comment or (not width and not any(numeric)):
            labels=values
            continue
        if len(values)<2 or (width and len(values)!=width):
            raise ValueError(f'第 {n} 行列数异常')
        if not all(ok or v.casefold() in ('','nan','na') for ok,v in zip(numeric,values)):
            if not width and not numeric[0] and sum(numeric)==1:
                labels=[]
                continue
            raise ValueError(f'第 {n} 行包含非数值内容')
        usable |= sum(numeric)>=2
        if not width:
            width=len(values)
            if header:
                writer.writerow(labels if len(labels)==width else ['X']+[f'Y{i}' for i in range(1,width)])
        writer.writerow([re.sub('[dD]','E',v) if ok else 'NaN' for ok,v in zip(numeric,values)])
        count+=1
    if not usable: raise ValueError('没有找到数值数据')
    return count


def import_one(source, folder, root, header=False):
    stem=INVALID_NAME_CHARS.sub('',source.stem).rstrip(' .') or 'spectrum'
    if is_reserved(stem): stem='_'+stem
    folder=folder.resolve()
    if not folder.is_relative_to(root.resolve()):
        raise ValueError('目标必须位于项目内')
    folder.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=folder,mode='w',encoding='utf-8',newline='',delete=False) as f:
        temp=Path(f.name)
    try:
        with temp.open('w',encoding='utf-8',newline='') as stream:
            convert(source,stream,header)
        index=1
        while True:
            suffix='' if index==1 else f'_{index}'
            target=folder/(stem+suffix+'.csv')
            from .storage import side
            if side(target).exists():
                index+=1
                continue
            try:
                if os.name=='nt':
                    temp.rename(target)  # Windows refuses existing destinations
                else:
                    os.link(temp,target)
                return target
            except FileExistsError:
                index+=1
    finally:
        temp.unlink(missing_ok=True)
