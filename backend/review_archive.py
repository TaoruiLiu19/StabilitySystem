"""Assemble the calculated scenario and its supporting files for project review."""
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
from zlib import error as DeflateError

from app.drawing_catalog import (
    ARCHIVE_OPTIONAL_DRAWINGS, BASE_DRAWINGS, DRAWINGS_BY_KIND, ROAD_DRAWING, archive_member,
)
from app.paths import resource_root
from app.project_file import MODEL_FORMAT, MODEL_VERSION, check_editable_project
from app.rendering.axle_csv import AXLE_FILENAME
from app.rendering.beam_csv import SECTION_FILENAME
from app.rendering.settled_trace import SETTLED_FILENAME, settled_cases
from app.service import calculate_raw, serialize_result


ROOT = resource_root()
ARCHIVE_VERSION = 1
MANIFEST = '文件清单.json'
INPUT_MODEL = '输入模型.stab_model'
RESULT = '计算结果.json'
REPORT = '计算报告.docx'
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_JSON_BYTES = 32 * 1024 * 1024
REVIEW_GUIDE = f"""稳行复核资料

收到资料后，可在稳行的「设置 · 核验复核资料」中选择此 ZIP，检查文件并使用包内参数复算。
先打开「计算报告.docx」，查看本次校核、适用条件和计算过程。
在稳行中打开「输入模型.stab_model」，即可查看本次参数。修改参数后请重新计算并导出整套资料。
「图纸」文件夹的基础图依次为{'、'.join(drawing.label for drawing in BASE_DRAWINGS)}。PNG 可直接查看，DXF 可在 CAD 中打开和编辑。
为兼容既有文件路径，{DRAWINGS_BY_KIND['forces'].label}在归档中仍保存为「{DRAWINGS_BY_KIND['forces'].archive_stem}.png」。专项图纸按本次计算内容生成。
如果包含「路段工况明细.csv」，可用表格软件查看各路段及其控制工况。控制路段图纸按模型中的路段顺序编号。
如果包含「纵梁截面明细.csv」，可按距前端位置查看弯矩、切向力和变形。
如果包含「失压静载明细.csv」，可按失压回路复核各处支承合力、力矩与计算基准。
如果包含「逐轴与逐悬架静载.csv」，可核对车货合计载荷在各轴线和纵列的分配。
「计算结果.json」保留计算数据和步骤。「文件清单.json」记录导出时间、求解代码摘要和各文件 SHA-256。
"""


def _json_bytes(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')


def _engine_digest():
    paths = [ROOT / 'config.py', ROOT / 'app' / 'service.py']
    paths.extend(sorted((ROOT / 'app' / 'core').glob('*.py')))
    sources = {
        path.relative_to(ROOT).as_posix(): sha256(path.read_text(encoding='utf-8-sig').encode('utf-8')).hexdigest()
        for path in paths
    }
    return sha256(_json_bytes(sources)).hexdigest()


def _archive_json(package, entries, name):
    if entries[name].file_size > MAX_JSON_BYTES:
        raise ValueError(f'文件过大，无法核验：{name}')
    try:
        data = json.loads(package.read(entries[name]).decode('utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError
        json.dumps(data, allow_nan=False)
    except (ValueError, RecursionError):
        raise ValueError(f'无法读取文件内容：{name}') from None
    return data


def _verify_members(package):
    files = [entry for entry in package.infolist() if not entry.is_dir()]
    entries = {entry.filename: entry for entry in files}
    if len(files) != len(entries):
        raise ValueError('压缩包有重名文件，请使用原始复核资料')
    if sum(entry.file_size for entry in files) > MAX_ARCHIVE_BYTES:
        raise ValueError('复核资料超出可核验的文件大小')
    if MANIFEST not in entries:
        raise ValueError('缺少文件清单，请选择从稳行导出的复核资料 ZIP')

    manifest = _archive_json(package, entries, MANIFEST)
    if type(manifest.get('archive_version')) is not int or manifest['archive_version'] != ARCHIVE_VERSION:
        raise ValueError('资料清单版本无法识别，请检查导出时所用的软件版本')
    listed = manifest.get('files')
    if not isinstance(listed, dict):
        raise ValueError('文件清单格式有误')
    actual = entries.keys() - {MANIFEST}
    missing = (listed.keys() | {INPUT_MODEL, RESULT, REPORT}) - actual
    extra = actual - listed.keys()
    if missing:
        raise ValueError('资料缺少文件：'+'、'.join(sorted(missing)))
    if extra:
        raise ValueError('清单未列出文件：'+'、'.join(sorted(extra)))
    if not _valid_digest(manifest.get('engine_sha256')):
        raise ValueError('清单中的求解代码摘要无效')
    for name, info in listed.items():
        if not isinstance(info, dict) or type(info.get('bytes')) is not int or not _valid_digest(info.get('sha256')):
            raise ValueError(f'清单条目有误：{name}')
        if info['bytes'] != entries[name].file_size:
            raise ValueError(f'文件长度与清单不符：{name}')
        with package.open(entries[name]) as stream:
            digest = sha256()
            for block in iter(lambda: stream.read(256*1024), b''):
                digest.update(block)
        if digest.hexdigest() != info['sha256']:
            raise ValueError(f'文件内容与清单不符：{name}')
    return manifest, entries


def _valid_digest(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}',value) is not None


def verify_review_archive(path):
    """Check a recipient's archive and replay its inputs with the installed solver."""
    path = Path(path)
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError('复核资料超出可核验的文件大小')
    try:
        with ZipFile(path) as package:
            manifest, entries = _verify_members(package)
            model = _archive_json(package, entries, INPUT_MODEL)
            archived = _archive_json(package, entries, RESULT)
    except (BadZipFile, DeflateError, NotImplementedError, RuntimeError, EOFError):
        raise ValueError('无法完整读取 ZIP，请重新获取原始复核资料') from None

    exported_at = manifest.get('exported_at_utc')
    try:
        exported_at = datetime.fromisoformat(exported_at)
        if exported_at.tzinfo is None:
            raise ValueError
        exported_at = exported_at.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        raise ValueError('清单中的导出时间无效') from None
    output = {'archive_name':path.name, 'file_count':len(manifest['files']),
              'exported_at_utc':exported_at,
              'project_name':str(model.get('case_name') or '未命名项目'),
              'same_engine':manifest['engine_sha256']==_engine_digest(),
              'replay':'unavailable','differences':[],'reason':'','model':None}
    try:
        check_editable_project(model)
        if model.get('format')!=MODEL_FORMAT:
            raise ValueError('包内缺少有效的稳行模型')
    except ValueError as error:
        output['reason'] = str(error)
        return output
    output['model'] = model
    try:
        params, raw = calculate_raw(model)
        recalculated = serialize_result(raw)
        sections = {'results':'计算结果','steps':'计算步骤','warnings':'计算提示'}
        # Compare JSON representations so ordered coordinate tuples from the solver match archived arrays.
        differences = [label for key, label in sections.items() if
                       json.dumps(recalculated[key], sort_keys=True) != json.dumps(archived.get(key), sort_keys=True)]
        if 'calculation_basis' in manifest and manifest['calculation_basis'] != recalculated['results']['calculation_basis']:
            differences.append('计算版本与参数来源')
        if manifest.get('project') != params['case']:
            differences.append('项目资料')
        output.update(replay='different' if differences else 'match', differences=differences)
    except (ValueError, KeyError, TypeError, ArithmeticError) as error:
        output['reason'] = '当前版本无法计算包内模型。请核对输入或使用导出时的版本。'
        output['reason_detail'] = str(error)
    return output


def export_review_archive(model, params, out, render):
    images = {}
    archive_model = {**model, 'format': MODEL_FORMAT, 'schema_version': MODEL_VERSION}
    files = {
        '归档说明.txt': REVIEW_GUIDE.encode('utf-8-sig'),
        INPUT_MODEL: _json_bytes(archive_model),
        RESULT: _json_bytes(serialize_result(out)),
        REPORT: render(params, out, 'report', companion_images=images),
    }
    hydraulic = out['results'].get('hydraulic')
    if hydraulic:
        files[AXLE_FILENAME] = render(params, out, 'axle_csv')
    if hydraulic and hydraulic.get('route_sections'):
        files['路段工况明细.csv'] = render(params, out, 'route_csv')
    if any(settled_cases(hydraulic)):
        files[SETTLED_FILENAME] = render(params, out, 'settled_csv')
    if out['results'].get('structural'):
        files[SECTION_FILENAME] = render(params, out, 'beam_csv')
    for drawing in BASE_DRAWINGS:
        files[archive_member(drawing)] = images[drawing.kind]
    for drawing in BASE_DRAWINGS:
        if drawing.cad:
            files[archive_member(drawing, 'dxf')] = render(params, out, f'{drawing.kind}_dxf')
    if ROAD_DRAWING.kind in images:
        files[archive_member(ROAD_DRAWING)] = images[ROAD_DRAWING.kind]
    for index, image in images.get('route_figures', {}).items():
        files[archive_member(ROAD_DRAWING, section=index)] = image
    for drawing in ARCHIVE_OPTIONAL_DRAWINGS:
        if drawing.kind not in images:
            continue
        files[archive_member(drawing)] = images[drawing.kind]
        if drawing.cad:
            files[archive_member(drawing, 'dxf')] = render(params, out, f'{drawing.kind}_dxf')

    manifest = {
        'archive_version': ARCHIVE_VERSION,
        'project': params['case'],
        'exported_at_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'engine_sha256': _engine_digest(),
        'calculation_basis': out['results']['calculation_basis'],
        'files': {name: {'bytes': len(data), 'sha256': sha256(data).hexdigest()} for name, data in files.items()},
    }
    result = BytesIO()
    with ZipFile(result, mode='w', compression=ZIP_DEFLATED) as package:
        for name, data in files.items():
            package.writestr(name, data)
        package.writestr(MANIFEST, _json_bytes(manifest))
    return result.getvalue()
