"""Render legacy engineering diagrams and Word reports for the local API."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from app.service import calculate_raw

FAULT_EXPORT_KINDS = ('failure','collapse','settled')
BEAM_EXPORT_KINDS = ('loading', 'beam_forces', 'moment', 'shear', 'deflection')
CAD_EXPORT_KINDS = ('support_dxf',*(f'{kind}_dxf' for kind in (*FAULT_EXPORT_KINDS,*BEAM_EXPORT_KINDS)))
# Single source of truth for export kinds, shared by the HTTP layer and the CLI.
EXPORT_KINDS = (
    'support', *CAD_EXPORT_KINDS, 'geometry', 'forces', *FAULT_EXPORT_KINDS, 'report', 'route_csv', 'beam_csv', 'review_zip',
    'settled_csv', 'axle_csv', *BEAM_EXPORT_KINDS,
)

# Matplotlib's global state is not thread-safe.
_RENDER_LOCK = Lock()

def render(model, kind, *, circuit=None, section=None):
    if circuit is not None:
        if kind.removesuffix('_dxf') not in FAULT_EXPORT_KINDS and kind!='settled_csv':
            raise ValueError('仅失压图纸和静载明细可指定回路')
        if circuit not in tuple('ABCD'):
            raise ValueError('请选择 A、B、C 或 D 回路')
    if section is not None and (kind != 'forces' or type(section) is not int or section < 1):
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

def _governing_sections(route):
    names = {record['section'] for key in ('geometry', 'load', 'adhesion')
             if (record := route['summary'][key]) is not None}
    return [(index, row['name']) for index, row in enumerate(route['sections'], 1) if row['name'] in names]


def _render_calculated(params, out, kind, companion_images=None, *, circuit=None, section=None):
    if kind == 'route_csv':
        from app.rendering.route_csv import export_route_csv
        return export_route_csv(out['results'].get('hydraulic'))
    if kind == 'beam_csv':
        from app.rendering.beam_csv import export_beam_csv
        return export_beam_csv(out['results'].get('structural'))
    if kind == 'settled_csv':
        from app.rendering.settled_trace import export_settled_csv
        return export_settled_csv(out['results'].get('hydraulic'),circuit=circuit)
    if kind == 'axle_csv':
        from app.rendering.axle_csv import export_axle_csv
        return export_axle_csv(out['results'].get('hydraulic'))
    try:
        from app.rendering.charts import draw_hydraulic_loads, draw_route_loads, draw_stability_3d, draw_support_plan
        from app.rendering.cad import build_support_dxf, save_dxf, preview_dxf
        from app.rendering.fault_cad import build_fault_dxf
        from app.rendering.beam_cad import build_beam_dxf
        from app.rendering.beam_charts import render_beam_chart
        if kind == 'report':
            from app.rendering.report import build_report
    except ImportError as exc:
        raise ValueError('导出需要安装绘图和报告组件；请运行 python -m pip install -r requirements-export.txt') from exc
    hydraulic = 'hydraulic' in out['results']
    collapse = out['results'].get('hydraulic', {}).get('collapse', [])
    failure = out['results'].get('hydraulic', {}).get('failure_cases', [])
    settled = any('support_m' in case.get('settled',{}) for case in collapse)
    fault_results = {'collapse':bool(collapse),'failure':bool(failure),'settled':settled}
    drawing_kind = kind.removesuffix('_dxf')
    if drawing_kind in BEAM_EXPORT_KINDS:
        if 'structural' not in out['results']:
            raise ValueError('请先启用挂车受力与变形计算')
        with _RENDER_LOCK, TemporaryDirectory() as tmp:
            beam = out['results']['structural']
            if kind not in CAD_EXPORT_KINDS:
                return render_beam_chart(beam,drawing_kind,params)
            cad = build_beam_dxf(params,beam,drawing_kind)
            path = Path(tmp)/f'{drawing_kind}.dxf'
            save_dxf(cad,path)
            return path.read_bytes()
    if kind == 'geometry':
        # 稳定性几何校核图（重心投影 + 稳定线 ME + 方位标注），对应老系统"几何学校核"
        with _RENDER_LOCK, TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'geometry.png')
            if hydraulic:
                preview_dxf(build_support_dxf(params, out['results']), path)
            else:
                draw_support_plan(params, out['results'], path)
            return Path(path).read_bytes()
    with _RENDER_LOCK, TemporaryDirectory() as tmp:
        fault_kind = drawing_kind
        if fault_kind in FAULT_EXPORT_KINDS:
            # Older four-circuit projects used the collapse export for basic failure screening.
            if circuit is None and fault_kind=='collapse' and not collapse and failure:
                fault_kind = 'failure'
            if not fault_results[fault_kind]:
                raise ValueError({'collapse':'请先启用塌点机械限位并填写限位下沉量',
                                  'failure':'失压筛查图适用于四回路编点',
                                  'settled':'本次没有可绘制的完全失压静态承载结果'}[fault_kind])
            cad = build_fault_dxf(params,out['results']['hydraulic'],fault_kind,circuit=circuit)
            if kind in CAD_EXPORT_KINDS:
                path = Path(tmp)/f'{fault_kind}.dxf'
                save_dxf(cad,path)
            else:
                path = Path(tmp)/f'{fault_kind}.png'
                preview_dxf(cad,path)
            return path.read_bytes()

        first = str(Path(tmp) / 'support.png')
        second = str(Path(tmp) / 'forces.png')
        if kind in ('support', 'report', 'support_dxf'):
            cad = build_support_dxf(params, out['results'])
            if kind == 'support_dxf':
                dxf_path = Path(tmp) / 'support.dxf'
                save_dxf(cad, dxf_path)
                return dxf_path.read_bytes()
            preview_dxf(cad, first)
        if kind in ('forces', 'report'):
            if section is not None:
                draw_route_loads(out['results'], second, section=section)
            elif hydraulic:
                draw_hydraulic_loads(out['results'], second)
            else:
                draw_stability_3d(params, out['results'], second)
        if kind == 'support': return Path(first).read_bytes()
        if kind == 'forces': return Path(second).read_bytes()
        if kind == 'report':
            data = BytesIO()
            structural = out['results'].get('structural')
            charts = [BytesIO(render_beam_chart(structural,name,params)) for name in BEAM_EXPORT_KINDS] if structural else []
            fault_images = {}
            for key, available in fault_results.items():
                if available:
                    path = Path(tmp)/f'{key}.png'
                    preview_dxf(build_fault_dxf(params,out['results']['hydraulic'],key),path)
                    fault_images[key] = path
            route = out['results'].get('hydraulic', {}).get('route_sections')
            route_figures = []
            if route:
                for index, name in _governing_sections(route):
                    path = Path(tmp)/f'route-{index}.png'
                    draw_route_loads(out['results'], path, section=index)
                    route_figures.append((index, name, path))
            if companion_images is not None:
                companion_images.update(support=Path(first).read_bytes(), forces=Path(second).read_bytes())
                companion_images.update({key:path.read_bytes() for key,path in fault_images.items()})
                companion_images.update({key:chart.getvalue() for key,chart in zip(BEAM_EXPORT_KINDS,charts)})
                if route_figures:
                    companion_images['route_figures'] = {index:path.read_bytes() for index, _, path in route_figures}
            build_report(params,out,first,second,charts,fault_images.get('collapse'),
                         fault_images.get('failure'),fault_images.get('settled'),route_figures=route_figures).save(data)
            return data.getvalue()
        raise ValueError('未知导出类型')
