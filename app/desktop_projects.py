"""Native file selection and close negotiation for the desktop window."""
from base64 import b64decode
from binascii import Error as DecodeError
from os import replace
from pathlib import Path
import re
from threading import Lock, Thread
from typing import Callable, Protocol
from urllib.parse import urlsplit
from uuid import uuid4

from .paths import resource_root
from .project_file import ProjectFile, ProjectFileConflict, check_editable_project, editor_model, destination_digest, staged_file
from .project_recovery import ProjectRecovery
from .library import Library


_FILTERS = ('稳行模型 (*.stab_model;*.json)',)
_ARCHIVE_FILTERS = ('稳行复核资料 (*.zip)',)
_BUNDLED_MODELS = resource_root() / 'examples'
_EXPORT_FILTERS = {
    '.png': 'PNG 图片 (*.png)',
    '.dxf': 'CAD 图纸 (*.dxf)',
    '.csv': 'CSV 表格 (*.csv)',
    '.docx': 'Word 计算报告 (*.docx)',
    '.json': '计算数据 (*.json)',
    '.zip': '稳行复核资料 (*.zip)',
}


class _Window(Protocol):
    def get_current_url(self) -> str | None: ...
    def create_file_dialog(self, kind, **options) -> str | tuple[str, ...] | None: ...
    def create_confirmation_dialog(self, title: str, message: str) -> bool: ...
    def evaluate_js(self, script: str, callback: Callable) -> object: ...
    def destroy(self) -> None: ...


class DesktopProjects:
    def __init__(self, origin, open_dialog, save_dialog, recovery_directory=None):
        self._origin = origin
        self._open_dialog = open_dialog
        self._save_dialog = save_dialog
        self._window: _Window | None = None
        self._project = ProjectFile()
        self._binding = None
        self._pending_open = None
        self._folder = ''
        self._files = Lock()
        self._recovery = ProjectRecovery(recovery_directory)
        self._page_id = None
        self._page_sequence = 0
        self._recovery_files = Lock()
        self._library = Library(self._recovery.directory / 'Library')
        self._close_state = Lock()
        self._ready = self._closing_pending = self._close_allowed = False

    def _attach(self, window):
        self._window = window
        window.events.closing += self._on_closing

    def _active_window(self) -> _Window:
        if self._window is None:
            raise PermissionError('项目文件操作仅可在稳行工作台内使用')
        return self._window

    def _check_origin(self):
        url = urlsplit(self._active_window().get_current_url() or '')
        if f'{url.scheme}://{url.netloc}'!=self._origin or url.path!='/':
            raise PermissionError('项目文件操作仅可在稳行工作台内使用')

    def _choose(self, kind, name='', file_types=_FILTERS):
        selected = self._active_window().create_file_dialog(kind,directory=self._folder,
                                                   save_filename=name,file_types=file_types)
        if isinstance(selected,str):
            return selected
        return selected[0] if selected else None

    def _details(self):
        path = self._project.bound_path()
        return {'name':path.name,'path':str(path),'binding':self._binding}

    def library_list(self):
        self._check_origin()
        return self._library.list()

    def library_add(self, kind, title, model):
        self._check_origin()
        return self._library.add(kind,title,model)

    def library_read(self, key):
        self._check_origin()
        return self._library.read(key)

    def library_remove(self,key):
        self._check_origin()
        return self._library.remove(key)

    def _choose_input(self, filters=_FILTERS):
        """Recheck the window after returning from the native modal dialog."""
        location = self._choose(self._open_dialog, file_types=filters)
        if location is not None:
            self._check_origin()
        return location

    def open_project(self):
        """Compatibility entry for clients that open in a single call."""
        preview = self.preview_project()
        if preview is not None:
            self.confirm_project(preview.pop('token'))
        return preview

    def preview_project(self):
        self._check_origin()
        with self._files:
            self._pending_open = None
            location = self._choose_input()
            if location is None:
                return None
            try:
                candidate = ProjectFile()
                model = editor_model(candidate.open(location))
            except OSError as exc:
                raise ValueError('无法读取模型文件，请检查文件是否存在及读取权限。') from exc
            path = candidate.bound_path()
            token = uuid4().hex
            preview: dict[str, str | dict | bool] = dict(name=path.name, path=str(path), model=model,
                                                        token=token, binding=token)
            if path.parent == _BUNDLED_MODELS and model.get('training_case') == path.stem:
                candidate.clear()
                preview['as_copy'] = True
            self._pending_open = token, candidate
            return preview

    def confirm_project(self, token):
        self._check_origin()
        with self._files:
            if not self._pending_open or self._pending_open[0] != token:
                raise ValueError('打开请求已失效，请重新打开工程。')
            self._project = self._pending_open[1]
            self._binding = token if self._project.path else None
            self._pending_open = None
            if self._project.path:
                self._folder = str(self._project.path.parent)

    def verify_review(self):
        from backend.review_archive import verify_review_archive

        self._check_origin()
        with self._files:
            location = self._choose_input(_ARCHIVE_FILTERS)
            if location is None:
                return None
            try:
                verification = verify_review_archive(location)
            except OSError:
                return {'error':'无法打开复核资料，请检查文件是否存在及读取权限。'}
            except ValueError as error:
                return {'error':str(error)}
            self._folder = str(Path(location).resolve().parent)
            # The replay uses the original model. Only prepare the copy sent to the page.
            if verification.get('model') is not None:
                return dict(verification,model=editor_model(verification['model']))
            return verification

    def choose_reference_model(self):
        self._check_origin()
        with self._files:
            location = self._choose_input()
            if location is None:
                return None
            reference = ProjectFile()
            try:
                model = editor_model(reference.open(location))
            except OSError:
                return {'error':'无法读取基准模型，请检查文件是否存在及读取权限。'}
            except ValueError as error:
                return {'error':str(error)}
            return {'name':reference.bound_path().name,'model':model}

    def save_project(self, model, save_as, binding=...):
        self._check_origin()
        check_editable_project(model)
        with self._files:
            # A two-argument desktop client cannot identify the document. Require
            # an explicit destination, never silently trust the latest open path.
            legacy_ui = self._ready and binding is ...
            if not save_as and binding is not ... and binding != self._binding:
                raise ValueError('工程保存目标已改变，请另存为新文件或重新打开工程。')
            location = None
            selected_digest = None
            if self._project.path is None or save_as or legacy_ui:
                title = str(model.get('case_name') or '运输模型') if isinstance(model,dict) else '运输模型'
                title = re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',title)[:100].strip(' .') or '运输模型'
                training = model.get('training_case') if isinstance(model,dict) else None
                prefix = '练习-' if isinstance(training,str) and training.strip() else ''
                name = (self._project.path.name if self._project.path and not legacy_ui
                        else f'{prefix}{title}.stab_model')
                location = self._choose(self._save_dialog,name)
                if location is None:
                    return None
                chosen = Path(location)
                candidate = chosen if chosen.suffix else chosen.with_suffix('.stab_model')
                self._check_origin()
                try:
                    selected_digest = destination_digest(candidate)
                except OSError as exc:
                    raise ValueError('无法核对目标文件，请检查文件权限。') from exc
                # A staged file can predate the picker yet appear after the user
                # chose an empty path. Bind consent to the revision just read.
                if selected_digest is not None and (not chosen.suffix or candidate.resolve()!=self._project.path):
                    confirm = getattr(self._active_window(),'create_confirmation_dialog',None)
                    if not callable(confirm):
                        raise ProjectFileConflict('目标文件已存在，无法确认覆盖，请另存为新的文件名。')
                    if not confirm('替换已有模型',f'目标文件已存在，是否覆盖 {candidate.name}？'):
                        return None
            self._check_origin()
            try:
                self._folder = str(self._project.save(model,location,selected_digest=selected_digest).parent)
                if location is not None:
                    self._binding = uuid4().hex
                self._pending_open = None
            except OSError as exc:
                raise ValueError('无法保存模型，请检查文件占用和文件夹写入权限。') from exc
            return self._details()

    def save_export(self, filename, encoded):
        self._check_origin()
        if not isinstance(filename, str) or re.search(r'[\\/:*?"<>|\x00-\x1f]', filename):
            return {'error': '导出文件名无效。'}
        suffix = Path(filename).suffix.lower()
        if suffix not in _EXPORT_FILTERS:
            return {'error': '不支持此导出文件格式。'}
        try:
            data = b64decode(encoded, validate=True)
        except (DecodeError, TypeError, ValueError):
            return {'error': '导出文件内容无法读取。'}
        if not data:
            return {'error': '导出文件没有内容。'}
        with self._files:
            location = self._choose(self._save_dialog, filename, (_EXPORT_FILTERS[suffix],))
            if not location:
                return None
            target = Path(location).resolve()
            if not target.suffix:
                target = target.with_suffix(suffix)
                if target.exists() and not self._active_window().create_confirmation_dialog('替换已有文件', f'是否覆盖 {target.name}？'):
                    return None
            if target.suffix.lower() != suffix:
                return {'error': f'请选择 {suffix} 文件名。'}
            self._check_origin()
            try:
                with staged_file(target, data) as temporary:
                    replace(temporary, target)
            except OSError:
                return {'error': '无法保存文件，请检查文件占用和文件夹写入权限。'}
            self._folder = str(target.parent)
            return {'name': target.name}

    def clear_project(self):
        self._check_origin()
        with self._files:
            self._unbind()

    def _unbind(self):
        self._binding = self._pending_open = None
        self._project.clear()

    def _recovery_operation(self, operation, *args, page_id=None):
        self._check_origin()
        with self._recovery_files:
            # A call can wait in the bridge or in get_current_url during reload.
            if (operation.__self__ is not self._recovery or
                    (page_id is not None and page_id != self._page_id)):
                return {'error':'工作台已重载，旧页面的草稿操作已取消。'}
            try:
                return operation(*args)
            except ValueError as error:
                return {'error':str(error)}
            except OSError:
                return {'error':'无法访问工程草稿，请检查当前用户的文件权限。'}

    def write_recovery(self, model, page, source_name, page_id=None):
        return self._recovery_operation(self._recovery.checkpoint,model,page,source_name,page_id=page_id)

    def clear_recovery(self, page_id=None):
        return self._recovery_operation(self._recovery.clear,page_id=page_id)

    def list_recovery(self):
        return self._recovery_operation(self._recovery.list)

    def preview_recovery(self, key):
        return self._recovery_operation(self._recovery.preview, key)

    def restore_recovery(self, key, digest=None, defer=False, page_id=None):
        # A lost read response must not turn the original into a disposable session draft.
        if defer:
            return self._recovery_operation(self._recovery.preview, key, digest)
        return self._claim_recovery(key, digest, page_id)

    def confirm_recovery(self, key, digest, page_id=None):
        if not digest:
            raise ValueError('缺少草稿摘要')
        record = self._claim_recovery(key, digest, page_id)
        return record if 'error' in record else None

    def _claim_recovery(self, key, digest, page_id):
        restore = self._recovery.restore
        self._check_origin()
        with self._files:
            record = self._recovery_operation(restore, key, digest, page_id=page_id)
            if 'model' in record:
                self._unbind()
            return record

    def discard_recovery(self, key, page_id=None):
        discard = self._recovery.discard
        self._check_origin()
        if not self._active_window().create_confirmation_dialog('删除工程草稿','是否删除所选草稿？'):
            return {'cancelled':True}
        return self._recovery_operation(discard,key,page_id=page_id)

    def _release_recovery(self):
        with self._recovery_files:
            self._recovery.close()

    def project_ui_ready(self, pending=None, page_id=None):
        self._check_origin()
        with self._files, self._recovery_files:
            # The JS bridge can dispatch initializations out of order. Once
            # sequenced, never let an older or unsequenced page take ownership.
            match = re.fullmatch(r'([1-9][0-9]{0,15}):.+',page_id or '')
            sequence = int(match[1]) if match else 0
            if self._page_sequence and sequence <= self._page_sequence:
                return {'error':'工作台已重载，旧页面的初始化已取消。'}
            self._page_sequence = sequence
            self._page_id = page_id
            self._unbind()
            if self._ready or pending is not None:
                previous = self._recovery
                try:
                    if pending is not None:
                        previous.checkpoint(pending['model'], pending['page'], pending['source_name'])
                finally:
                    # Even on failure, the new page must never clear the old draft.
                    previous.close()
                    self._recovery = ProjectRecovery(previous.directory)
        with self._close_state:
            self._ready = True

    def _answer_close(self, allow):
        with self._close_state:
            if not self._closing_pending:
                return
            self._closing_pending = False
            self._close_allowed = allow
        if allow:
            Thread(target=self._active_window().destroy,daemon=True,name='close-project').start()

    def _on_closing(self):
        with self._close_state:
            if self._close_allowed or not self._ready:
                return True
            if not self._closing_pending:
                self._closing_pending = True
                Thread(target=self._request_close,daemon=True,name='confirm-project-close').start()
        return False

    def _request_close(self):
        try:
            self._check_origin()
            if self._active_window().evaluate_js(
                'Promise.resolve().then(() => window.requestProjectClose(true))',
                callback=self._receive_close_decision,
            ):
                return
        except Exception:
            pass
        self._confirm_close_without_page()

    def _receive_close_decision(self, decision):
        if isinstance(decision, bool):
            self._answer_close(decision)
        else:
            self._confirm_close_without_page()

    def _confirm_close_without_page(self):
        allow = False
        try:
            allow = self._active_window().create_confirmation_dialog('关闭稳行', '工作台无法确认保存状态。仍然关闭窗口吗？')
        finally:
            self._answer_close(allow)
