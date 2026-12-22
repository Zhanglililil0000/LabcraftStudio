"""Storage V2 authority files. SQLite is only a derived view."""
import json
import math
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from pathlib import Path


def now():
    return datetime.now().astimezone().isoformat()


def uid():
    return uuid.uuid4().hex


def side(path):
    return path.with_suffix('.labmeta.json')


def digest(data):
    return sha256(data).hexdigest()


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError('JSON 字段重复')
    return obj


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2).encode()


def decode(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    encode(obj)
    if not isinstance(obj, dict):
        raise ValueError('需要 JSON 对象')
    return obj


def checked(root, path):
    path = Path(path)
    if not path.is_relative_to(root) or '..' in path.parts:
        raise ValueError(f'路径越界或链接 {path}')
    for item in (path, *path.parents):
        if item == root:
            break
        if ':' in item.name: raise ValueError('无效路径')
        try:
            stat=item.lstat()
            attrs=stat.st_file_attributes
        except FileNotFoundError:
            continue
        if item==path and not attrs & 16 and stat.st_nlink!=1:
            raise ValueError(f'不支持硬链接 {path}')
        if attrs & 1024:
            raise ValueError(f'不支持链接或数据流 {item}')
    return path


def atomic(path, obj, previous=None):
    data = encode(obj)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if temp.read_bytes() != data or encode(decode(data)) != data:
            raise ValueError('写入校验失败')
        if previous is None:
            if os.name == 'nt':
                temp.rename(path)
            else:
                os.link(temp, path)
        else:
            if path.is_symlink() or path.read_bytes() != previous:
                raise ValueError(f'已在外部修改，请刷新 {path}')
            os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return data


@contextmanager
def lock(folder):
    import msvcrt
    with checked(folder, folder/'write.lock').open('a+b') as f:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def integrity(path, meta):
    from .spectra import decode_table
    raw = path.read_bytes()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeError:
        text = raw.decode('gb18030', errors='replace')
    try:
        _, a, cols, _ = decode_table(text)
        axis = {k: v for k, v in sorted(meta.items())
                if any(t in k.lower() for t in ('unit','raman','excitation','transform','axis','modality'))}
        numeric = digest(encode([list(a.shape), cols.tolist(), axis]) + a.astype('<f8').tobytes())
    except ValueError:
        numeric = None
    return dict(algorithm=1, sha256=digest(raw), numeric=numeric)


def dataset(path, key=None, meta=None):
    meta = meta or {}
    return dict(schema_version=1, dataset_id=key or uid(), identity=dict(created=now()),
                metadata=meta, fit_results=[], global_runs={}, snr_results=[],
                processing_history=[], data_integrity=integrity(path, meta), versions={})


def validate(obj):
    if not isinstance(obj, dict) or obj.get('schema_version') != 1:
        raise ValueError('伴随文件版本不支持')
    if 'dataset_id' not in obj:
        raise ValueError('伴随文件缺少 dataset_id')
    if uuid.UUID(str(obj['dataset_id'])).hex != obj['dataset_id']:
        raise ValueError('无效 UUID')
    for field, kind in dict(metadata=dict, identity=dict, fit_results=list, snr_results=list,
                            global_runs=dict, processing_history=list, data_integrity=dict,
                            versions=dict).items():
        if not isinstance(obj.get(field), kind):
            raise ValueError(f'伴随文件字段无效 {field}')
    ranges=obj.get('preview_range',{})
    if not isinstance(ranges,dict) or any(
        axis not in ('x','y') or not isinstance(pair,list) or len(pair)!=2 or
        not all(type(v) in (float,int) and math.isfinite(v) for v in pair) or pair[0]>=pair[1]
        for axis,pair in ranges.items()):
        raise ValueError('浏览绘图范围无效')
    for fit in obj['fit_results']:
        if not isinstance(fit, dict) or 'id' not in fit:
            raise ValueError('拟合记录格式无效或缺少 id')
        uuid.UUID(str(fit['id']))
        if 'run' in fit and (not isinstance(fit['run'], str) or fit['run'] not in obj['global_runs']):
            raise ValueError('缺少全局拟合定义')
    return obj
