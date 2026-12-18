"""Render workbench drawings and Word reports for the local API."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from app.drawing_catalog import (
    BASE_DRAWINGS, BEAM_DRAWINGS, DRAWINGS, DRAWINGS_BY_KIND, FAULT_DRAWINGS, ROAD_DRAWING,
    available_faults, governing_route_sections,
)
from app.service import calculate_raw

FAULT_EXPORT_KINDS = tuple(drawing.kind for drawing in FAULT_DRAWINGS)
BEAM_EXPORT_KINDS = tuple(drawing.kind for drawing in BEAM_DRAWINGS)
CAD_EXPORT_KINDS = tuple(f'{drawing.kind}_dxf' for drawing in DRAWINGS if drawing.cad)
# Keep the CLI choices and the historical /forces?section=N alias.
EXPORT_KINDS = (
    BASE_DRAWINGS[0].kind, *CAD_EXPORT_KINDS, *(drawing.kind for drawing in BASE_DRAWINGS[1:]),
    ROAD_DRAWING.kind, *FAULT_EXPORT_KINDS, 'report', 'route_csv', 'beam_csv', 'review_zip',
    'settled_csv', 'axle_csv', *BEAM_EXPORT_KINDS,
)

# Matplotlib's global state is not thread-safe.
_RENDER_LOCK = Lock()
_FAULT_UNAVAILABLE = {
    'collapse': '请先启用塌点机械限位并填写限位下沉量',
    'failure': '失压筛查图适用于四回路编点',
    'settled': '本次没有可绘制的完全失压静态承载结果',
}


def render(model, kind, *, circuit=None, section=None):
    if circuit is not None:
        if kind.removesuffix('_dxf') not in FAULT_EXPORT_KINDS and kind != 'settled_csv':
            raise ValueError('仅失压图纸和静载明细可指定回路')
        if circuit not in tuple('ABCD'):
            raise ValueError('请选择 A、B、C 或 D 回路')
    if section is not None and (kind not in ('forces', ROAD_DRAWING.kind) or type(section) is not int or section < 1):
        raise ValueError('仅力学工况图可指定从 1 开始的路段序号')
    params, out = calculate_raw(model)
    if section is not None:
        route = out['results'].get('hydraulic', {}).get('route_sections')
        if not route or section > len(route['sections']):
            raise ValueError('所选路段不在本次计算结果中')
    if kind == 'review_zip':
        from backend.review_archive import export_review_archive
        return export_review_archive(model, params, out, _render_calculated)
    return _render_calculated(params, out, kind, circuit=circuit, section=section)


def _cad_payload(document, path, *, dxf):
    from app.rendering.cad import preview_dxf, save_dxf
    if dxf:
        path = path.with_suffix('.dxf')
        save_dxf(document, path)
    else:
        path = path.with_suffix('.png')
        preview_dxf(document, str(path))
    return path.read_bytes()


def _draw_payload(params, results, drawing, folder, *, dxf=False, circuit=None, section=None):
    """Generate one diagram for both preview and report. The caller holds the rendering lock."""
    kind = drawing.kind
    path = folder / kind
    if drawing.scope == 'beam':
        structure = results.get('structural')
        if structure is None:
            raise ValueError('请先启用挂车受力与变形计算')
        if not dxf:
            from app.rendering.beam_charts import render_beam_chart
            return render_beam_chart(structure, kind, params)
        from app.rendering.beam_cad import build_beam_dxf
        return _cad_payload(build_beam_dxf(params, structure, kind), path, dxf=True)

    if drawing.scope == 'fault':
        from app.rendering.fault_cad import build_fault_dxf
        hydraulic = results.get('hydraulic', {})
        available = available_faults(hydraulic)
        if circuit is None and kind == 'collapse' and not available['collapse'] and available['failure']:
            # Older four-circuit projects used the collapse export for basic failure screening.
            kind = 'failure'
        if not available[kind]:
            raise ValueError(_FAULT_UNAVAILABLE[kind])
        return _cad_payload(build_fault_dxf(params, hydraulic, kind, circuit=circuit), folder / kind, dxf=dxf)

    if kind == 'support':
        from app.rendering.cad import build_support_dxf
        return _cad_payload(build_support_dxf(params, results), path, dxf=dxf)
    if kind == 'geometry':
        from app.rendering.geometry_chart import draw_geometry
        image = BytesIO()
        draw_geometry(results, image)
        return image.getvalue()

    from app.rendering.charts import draw_base_forces, draw_route_loads
    png = str(path.with_suffix('.png'))
    if drawing is ROAD_DRAWING:
        if section is None and not results.get('hydraulic', {}).get('road_loads'):
            raise ValueError('本次没有已校核的给定坡面力学工况')
        draw_route_loads(results, png, section=section)
    elif kind == 'forces':
        draw_base_forces(results, png)
    else:
        raise ValueError('未知导出类型')
    return Path(png).read_bytes()


def _report_payload(params, out, folder, companion_images):
    from app.rendering.report import build_report

    results = out['results']
    hydraulic = results.get('hydraulic', {})
    drawings = {drawing.kind: _draw_payload(params, results, drawing, folder) for drawing in BASE_DRAWINGS}
    faults = available_faults(hydraulic)
    for drawing in FAULT_DRAWINGS:
        if faults[drawing.kind]:
            drawings[drawing.kind] = _draw_payload(params, results, drawing, folder)
    if results.get('structural'):
        for drawing in BEAM_DRAWINGS:
            drawings[drawing.kind] = _draw_payload(params, results, drawing, folder)
    if hydraulic.get('road_loads'):
        drawings[ROAD_DRAWING.kind] = _draw_payload(params, results, ROAD_DRAWING, folder)
    route_figures = tuple(
        (index, name, _draw_payload(params, results, ROAD_DRAWING, folder, section=index))
        for index, name in governing_route_sections(hydraulic.get('route_sections'))
    )
    if companion_images is not None:
        companion_images.update(drawings)
        if route_figures:
            companion_images['route_figures'] = {index: png for index, _, png in route_figures}

    data = BytesIO()
    build_report(params, out, drawings, route_figures=route_figures).save(data)
    return data.getvalue()


def _render_calculated(params, out, kind, companion_images=None, *, circuit=None, section=None):
    if kind == 'route_csv':
        from app.rendering.route_csv import export_route_csv
        return export_route_csv(out['results'].get('hydraulic'))
    if kind == 'beam_csv':
        from app.rendering.beam_csv import export_beam_csv
        return export_beam_csv(out['results'].get('structural'))
    if kind == 'settled_csv':
        from app.rendering.settled_trace import export_settled_csv
        return export_settled_csv(out['results'].get('hydraulic'), circuit=circuit)
    if kind == 'axle_csv':
        from app.rendering.axle_csv import export_axle_csv
        return export_axle_csv(out['results'].get('hydraulic'))

    try:
        with _RENDER_LOCK, TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if kind == 'report':
                return _report_payload(params, out, folder, companion_images)

            drawing = (ROAD_DRAWING if kind == 'forces' and section is not None
                       else DRAWINGS_BY_KIND.get(kind.removesuffix('_dxf')))
            dxf = kind.endswith('_dxf')
            if drawing is None or (dxf and not drawing.cad):
                raise ValueError('未知导出类型')
            return _draw_payload(params, out['results'], drawing, folder,
                                 dxf=dxf, circuit=circuit, section=section)
    except ImportError as exc:
        raise ValueError('导出需要安装绘图和报告组件；请运行 python -m pip install -r requirements-export.txt') from exc
