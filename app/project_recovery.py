"""Local recovery copies for interrupted desktop editing sessions."""
from datetime import datetime, timezone
import errno
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from .project_file import check_coefficient, check_editable_project, editor_model, staged_file


def recovery_folder():
    profile = os.environ.get('LOCALAPPDATA')
    base = Path(profile) if profile else Path.home() / 'AppData' / 'Local'
    return base / 'Wenxing' / 'Recovery'


class DraftInUse(ValueError):
    """A running window still owns the draft."""


class ProjectRecovery:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory is not None else recovery_folder()
        self._key = uuid4().hex
        self._owner = None

    def _file(self, key):
        if not isinstance(key,str) or not re.fullmatch('[0-9a-f]{32}',key):
            raise ValueError('工程草稿编号无效')
        return self.directory / f'{key}.json'

    def _lock(self, key):
        handle = (self.directory / f'{key}.lock').open('a+b')
        try:
            handle.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            handle.close()
            if error.errno in (errno.EACCES, errno.EAGAIN,errno.EDEADLK):
                raise DraftInUse('草稿正在另一个工作台窗口中使用') from None
            raise
        return handle

    def _own(self):
        if self._owner is None:
            self.directory.mkdir(parents=True,exist_ok=True)
            self._owner = self._lock(self._key)
        return self._file(self._key)

    def _remove_lock_file(self, key):
        # Another window may be checking for a draft just as it is removed.
        try:
            (self.directory / f'{key}.lock').unlink(missing_ok=True)
        except OSError:
            pass

    def close(self):
        if self._owner is not None:
            self._owner.close()
            self._owner = None
            if not self._file(self._key).exists():
                self._remove_lock_file(self._key)

    def checkpoint(self, model, page, source_name):
        check_editable_project(model)
        if type(page) is not int or page<0 or not isinstance(source_name,str):
            raise ValueError('工程草稿记录无效')
        record = {'version':1, 'saved_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  'source_name':source_name, 'page':page, 'model':model}
        data = json.dumps(record,ensure_ascii=False,allow_nan=False).encode('utf-8')
        path = self._own()
        with staged_file(path,data) as temp:
            os.replace(temp,path)

    def clear(self):
        self._file(self._key).unlink(missing_ok=True)

    def _read(self, path, raw=None):
        try:
            record = json.loads((path.read_bytes() if raw is None else raw).decode('utf-8'))
            json.dumps(record,allow_nan=False)
        except (ValueError,RecursionError):
            raise ValueError('无法读取这份工程草稿') from None
        if not isinstance(record,dict) or record.get('version')!=1:
            raise ValueError('此草稿由其他版本生成，请用对应版本打开')
        record['model'] = editor_model(record.get('model'))
        page, source = record.get('page'), record.get('source_name')
        try:
            saved_at = datetime.fromisoformat(record['saved_at'])
        except (KeyError,TypeError,ValueError):
            raise ValueError('工程草稿记录不完整') from None
        if type(page) is not int or page<0 or not isinstance(source,str) or not saved_at.tzinfo:
            raise ValueError('工程草稿记录不完整')
        return record

    def list(self):
        entries = []
        for path in self.directory.glob('*.json'):
            key = path.stem
            if key==self._key or not re.fullmatch('[0-9a-f]{32}',key):
                continue
            try:
                with self._lock(key):
                    try:
                        record = self._read(path)
                    except ValueError as error:
                        entries.append({'id':key,'error':str(error)})
                    else:
                        title = str(record['model'].get('case_name') or '未命名工程')
                        entries.append({'id':key,'title':title,'saved_at':record['saved_at'],
                                        'source_name':record['source_name']})
            except (DraftInUse,FileNotFoundError):
                continue
        return sorted(entries,key=lambda item:item.get('saved_at',''),reverse=True)

    def preview(self, key, digest=None):
        return self._load(key, claim=False, digest=digest)

    def restore(self, key, digest=None):
        return self._load(key, claim=True, digest=digest)

    def _load(self, key, *, claim, digest=None):
        path = self._file(key)
        if key==self._key or not path.is_file():
            raise ValueError('这份草稿已处理，请刷新列表')
        with self._lock(key):
            try:
                raw = path.read_bytes()
                fingerprint = sha256(raw).hexdigest()
                if digest is not None and digest != fingerprint:
                    raise ValueError('草稿已改变，请刷新列表')
                record = self._read(path, raw)
                check_coefficient(record['model'])
                if not claim:
                    return dict(record, digest=fingerprint)
                os.replace(path, self._own())
            except FileNotFoundError:
                raise ValueError('这份草稿已处理，请刷新列表') from None
        self._remove_lock_file(key)
        return record

    def discard(self, key):
        path = self._file(key)
        if key==self._key or not path.is_file():
            raise ValueError('这份草稿已处理，请刷新列表')
        with self._lock(key):
            path.unlink()
        self._remove_lock_file(key)
