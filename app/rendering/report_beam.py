"""Longitudinal beam tables and drawings."""
from docx.shared import Mm
from app.drawing_catalog import BEAM_DRAWINGS
from .report_style import _catalog_figures, _h, _p, _table


def _structural_section(doc, structural, drawings, heading):
    if structural:
        _h(doc, heading).paragraph_format.page_break_before = True
        _p(doc, '货物静载下的整车纵梁结果。变形以车架两端连线为基准。', 11)
        _p(doc, '依据《公路大件运输技术》第四章分配横梁和托架载荷，按纵向力矩求弯矩、剪力并分段积分求变形。多托架按单向接触求分力，限值采用本次输入的车辆资料。', 10.5)
        checks = structural['checks']
        limits = structural['limits']
        status = {None: '未校核', True: '满足', False: '不满足'}
        extremes = structural['extremes']

        def positions(entries, include_zero=False):
            rows = []
            for entry in entries:
                if include_zero or abs(entry['value'])>1e-8:
                    rows.extend(f'{lo:.3f}–{hi:.3f}' if hi>lo else f'{lo:.3f}'
                                for lo,hi in entry.get('regions_m',[(entry['x_m'],entry['x_m'])]))
            return '、'.join(rows) or '—'

        governing_shear = [entry for entry in extremes['shear']
                           if abs(abs(entry['value'])-structural['shear_kN'])<=1e-8]
        def limit_text(key, unit, negative=False):
            value = limits[key+'_limit']
            if value is None:
                return '未填写'
            return f"{'≥ −' if negative else '≤ '}{value:.8g} {unit}"

        peak_rows = [
            ['最大正弯矩', f"{structural['positive_moment_kNm']:.2f} kN·m", positions(extremes['moment'][:1]),limit_text('positive','kN·m'),status[checks['positive']]],
            ['最小负弯矩', f"{structural['negative_moment_kNm']:.2f} kN·m", positions(extremes['moment'][1:]),limit_text('negative','kN·m',True),status[checks['negative']]],
            ['最大绝对剪力', f"{structural['shear_kN']:.2f} kN", positions(governing_shear),limit_text('shear','kN'),status[checks['shear']]],
            ['控制点变形', f"{structural['deflection_mm']:.2f} mm", positions(extremes['deflection']),limit_text('deflection','mm'),status[checks['deflection']]],
        ]
        for label, entry in zip(('线形最高点','线形最低点'),extremes.get('loaded_profile', ())):
            peak_rows.append([label, f"{entry['value']:+.3f} mm", positions([entry],include_zero=True), '—', '—'])
        _table(doc, peak_rows, header=['项目','计算结果','控制位置 / m','采用限值','判定'], widths=[1.05,1.1,1.6,1.05,.75])
        _p(doc, '剪力和弹性变形限值按绝对值比较。', 10.5)
        if 'loaded_profile' in extremes:
            _p(doc,'线形包含初始预拱。',10.5)
        _p(doc, '货物托架反力与间隙', 11, True)
        rows = []
        for index, support in enumerate(structural['supports'], 1):
            force, gap = support['force_kN'], support['gap_mm']
            state = '承载' if force > 1e-6 else '脱空' if gap > 1e-6 else '零载'
            rows.append([index, f"{support['x_m']:.3f}", f'{force:.2f}', f'{gap:.3f}', state])
        _table(doc, rows, header=['托架', '距前端 / m', '反力 / kN', '间隙 / mm', '状态'])
        if sections := structural.get('rigidity_sections'):
            _p(doc, '各区间采用的整车抗弯刚度', 11, True)
            _table(doc, [[f"{s['start_m']:.3f}", f"{s['end_m']:.3f}", f"{s['ei_kNm2']:.2f}"] for s in sections],
                   header=['距前端起点 / m','距前端终点 / m','合计抗弯刚度 / kN·m²'])
        for index, drawing in enumerate(BEAM_DRAWINGS):
            if drawing.kind not in drawings:
                continue
            if index in (1, 3):
                title = '纵梁受力与弯矩' if index == 1 else '切向力与变形'
                _h(doc, title, 12).paragraph_format.page_break_before = True
            _catalog_figures(doc, drawings, (drawing,), max_height=Mm(101))
