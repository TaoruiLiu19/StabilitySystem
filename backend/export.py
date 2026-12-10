"""Render legacy engineering diagrams and Word reports for the local API."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from app.service import calculate_raw

# Single source of truth for export kinds, shared by the HTTP layer and the CLI.
EXPORT_KINDS = (
    'support', 'support_dxf', 'geometry', 'forces', 'report',
    'loading', 'beam_forces', 'moment', 'shear',
)
BEAM_EXPORT_KINDS = ('loading', 'beam_forces', 'moment', 'shear')

# Matplotlib's global state is not thread-safe.
_RENDER_LOCK = Lock()

def render(model, kind):
    try:
        from app.rendering.charts import draw_stability_3d, draw_support_plan
        from app.rendering.cad import build_support_dxf, save_dxf, preview_dxf
        if kind == 'report':
            from app.rendering.report import build_report
    except ImportError as exc:
        raise ValueError('导出需要安装绘图和报告组件；请运行 python -m pip install -r requirements-export.txt') from exc
    params, out = calculate_raw(model)
    if kind in BEAM_EXPORT_KINDS:
        from app.rendering.beam_charts import render_beam_chart
        if 'structural' not in out['results']:
            raise ValueError('请先启用挂车受力与变形计算')
        with _RENDER_LOCK:
            return render_beam_chart(out['results']['structural'], kind)
    if kind == 'geometry':
        # 稳定性几何校核图（重心投影 + 稳定线 ME + 方位标注），对应老系统"几何学校核"
        with _RENDER_LOCK, TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'geometry.png')
            draw_support_plan(params, out['results'], path)
            return Path(path).read_bytes()
    with _RENDER_LOCK, TemporaryDirectory() as tmp:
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
            draw_stability_3d(params, out['results'], second)
        if kind == 'support': return Path(first).read_bytes()
        if kind == 'forces': return Path(second).read_bytes()
        if kind == 'report':
            data = BytesIO()
            build_report(params, out, first, second).save(data)
            return data.getvalue()
        raise ValueError('未知导出类型')
