"""Read and save editable project models without changing calculation inputs."""
from contextlib import contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import os
from tempfile import NamedTemporaryFile
from types import EllipsisType
from config import K1


MODEL_FORMAT = 'wenxing-stability-model'
MODEL_VERSION = 6
MODEL_EXTENSIONS = ('.stab_model','.json')
_LEGACY_MODEL_KEYS = {'case_name','case_section','case_date','case_author','m1_t','m2_t','n','column_count'}


class ProjectFileConflict(ValueError):
    """A previously opened project changed on disk."""


@contextmanager
def _save_lock(path: Path):
    """Serialize the digest check and replace, including across desktop processes."""
    if os.name != 'nt':
        import fcntl
        # The directory survives replacement of the destination inode.
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)
        return

    import ctypes
    from ctypes import wintypes as win

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.argtypes = [win.LPVOID, win.BOOL, win.LPCWSTR]
    kernel.CreateMutexW.restype = win.HANDLE
    kernel.WaitForSingleObject.argtypes = [win.HANDLE, win.DWORD]
    kernel.WaitForSingleObject.restype = win.DWORD
    kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = [win.HANDLE]
    key = sha256(os.fsencode(os.path.normcase(path))).hexdigest()
    handle = kernel.CreateMutexW(None, False, 'Global\\Wenxing-Save-' + key)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        status = kernel.WaitForSingleObject(handle, 10000)
        if status == 258:  # WAIT_TIMEOUT
            raise ProjectFileConflict('其他窗口正在保存此工程，请稍后重试。')
        if status not in (0, 128):  # acquired or abandoned, always recheck the digest
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            yield
        finally:
            kernel.ReleaseMutex(handle)
    finally:
        kernel.CloseHandle(handle)


@contextmanager
def staged_file(path, data):
    """Stage flushed bytes in the destination directory before replacing a file."""
    temp = None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix='.wenxing-',suffix='.tmp',delete=False) as handle:
            temp = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        yield temp
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def check_project(model):
    if not isinstance(model,dict):
        raise ValueError('模型格式无效')
    if model.get('format') not in (None,'',MODEL_FORMAT):
        raise ValueError('请选择稳行模型文件')
    if model.get('stability_kind','draft') not in ('draft','case'):
        raise ValueError('不支持的工程状态')
    raw = model.get('schema_version',1)
    try:
        version = float(raw)
    except (ValueError,TypeError,OverflowError):
        raise ValueError('模型版本信息无效') from None
    if isinstance(raw,bool) or not version.is_integer() or version<1:
        raise ValueError('模型版本信息无效')
    if version>MODEL_VERSION:
        raise ValueError('此模型由更新版本保存，请升级软件后打开')


def _check_editor_precision(value):
    # The JS bridge would silently round integer IDs before the editor sees them.
    if isinstance(value,dict):
        for item in value.values():
            _check_editor_precision(item)
    elif isinstance(value,list):
        for item in value:
            _check_editor_precision(item)
    elif isinstance(value,(int,float)) and abs(value)>9007199254740991:
        raise ValueError('模型中的数值超出编辑器安全整数范围，请将大整数标识保存为文本')


def check_editable_project(model):
    """Validate files and records crossing into the editor, outside the solver."""
    check_project(model)
    _check_editor_precision(model)
    # JSON loses the distinction between 2 and 2.0 on the JavaScript bridge.
    # Preserve the layout parser's string/integer contract before crossing it.
    if isinstance(model.get('column_count'), float):
        raise ValueError('悬架纵列数须为 2、3 或 4')
    if isinstance(model.get('circuit_count'), float):
        raise ValueError('液压回路数须为 3、4 或 6')
    explicit = (model.get('explicit_layout') or str(model.get('column_count',2)).removesuffix('纵列')!='2'
                or str(model.get('circuit_count',3)).removesuffix('回路').strip()!='3')
    if not explicit:
        return
    if (model.get('route_loads_enabled') and model.get('route_wind_mode')=='按教材风级估算'
            and isinstance(model.get('route_wind_level'),float)):
        raise ValueError('坡面侧风的风力等级须为整数')
    rows = model.get('collapse_stop_properties')
    if model.get('collapse_enabled') and isinstance(rows,list):
        for row in rows:
            if isinstance(row,dict) and any(isinstance(row.get(k),float) for k in ('axle','column')):
                raise ValueError('分位置限位参数须选择整数轴线和纵列')


def editor_model(model):
    """Only bridge copies need text for inactive decimal tokens, never solver inputs."""
    check_editable_project(model)
    result = model.copy()
    if isinstance(result.get('route_wind_level'),float):
        result['route_wind_level'] = str(result['route_wind_level'])
    rows = model.get('collapse_stop_properties')
    if isinstance(rows,list):
        result['collapse_stop_properties'] = [
            {k:str(v) if k in ('axle','column') and isinstance(v,float) else v
             for k,v in row.items()} if isinstance(row,dict) else row for row in rows]
    return result


def check_coefficient(model):
    raw = model.get('k1')
    if raw in (None, ''):
        return
    try:
        value = float(raw)
    except (TypeError, ValueError, OverflowError):
        value = math.nan
    if isinstance(raw, bool) or not math.isfinite(value) or value < 1:
        raise ValueError('原模型的 k1 无效，请检查模型文件。')


def project_snapshot(model):
    """Normalize explicit saves only. Recovery and review records keep the input."""
    check_project(model)
    check_coefficient(model)
    # Legacy callers also store standalone, unversioned project headers.
    if model.keys() <= {'case_name', 'case_section', 'case_date', 'case_author'}:
        return model.copy()
    return dict(model, k1=K1)


def decode_project(raw: bytes) -> dict:
    try:
        model = json.loads(raw.decode('utf-8-sig'))
        json.dumps(model,allow_nan=False)
    except (UnicodeDecodeError,ValueError,RecursionError):
        raise ValueError('文件无法读取为 UTF-8 JSON 模型') from None
    check_project(model)
    check_coefficient(model)
    if model.get('format')!=MODEL_FORMAT and not _LEGACY_MODEL_KEYS.intersection(model):
        raise ValueError('请选择包含输入参数的稳行模型文件。')
    return model


def destination_digest(path: Path) -> bytes | None:
    """Read the revision to be confirmed, independent of filesystem clocks."""
    path = path.resolve()
    with _save_lock(path):
        return _locked_digest(path)


def _locked_digest(path: Path) -> bytes | None:
    try:
        with path.open('rb') as stream:
            return sha256(stream.read()).digest()
    except FileNotFoundError:
        return None


class ProjectFile:
    def __init__(self):
        self.path = None
        self._digest = None

    def clear(self):
        self.path = self._digest = None

    def bound_path(self) -> Path:
        if self.path is None:
            raise ValueError('请先选择保存位置')
        return self.path

    def open(self, location):
        path = Path(location).resolve()
        if path.suffix.lower() not in MODEL_EXTENSIONS:
            raise ValueError('请选择 .stab_model 或 .json 模型')
        raw = path.read_bytes()
        model = decode_project(raw)
        self.path,self._digest = path,sha256(raw).digest()
        return model

    def save(self, model, location=None, *, selected_digest: bytes | None | EllipsisType = ...):
        model = project_snapshot(model)
        path = Path(location).resolve() if location is not None else self.path
        if path is None:
            raise ValueError('请先选择保存位置')
        if not path.suffix:
            path = path.with_suffix('.stab_model')
        if path.suffix.lower() not in MODEL_EXTENSIONS:
            raise ValueError('文件后缀须为 .stab_model 或 .json')
        expected = self._digest if path == self.path else selected_digest
        if expected is ...:
            expected = destination_digest(path)
        data = (json.dumps(model,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
        with staged_file(path,data) as temp, _save_lock(path):
            if _locked_digest(path) != expected:
                raise ProjectFileConflict('文件已被其他程序修改或移动。请另存为新的文件名。')
            os.replace(temp,path)
        self.path,self._digest = path,sha256(data).digest()
        return path
