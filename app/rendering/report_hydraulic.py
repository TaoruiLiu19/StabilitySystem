"""Hydraulic supports, failure screening and settled contact."""
import math
from io import BytesIO

from app.drawing_catalog import BASE_DRAWINGS, DRAWINGS_BY_KIND, ROAD_DRAWING, route_section_caption
from app.presentation import professional_text
from .report_style import _catalog_figures, _figure, _h, _p, _report_number, _table
from .report_process import _calculation_steps
from .report_route import _report_route_loads, _report_route_sections
from .settled_trace import settled_cases, settled_supports


def _rating_text(hydraulic):
    limits = hydraulic.get('circuit_limits_kN')
    if limits:
        return '，'.join(f'{group} 回路 {value:g} kN' for group,value in limits.items())
    return f"{hydraulic['limit_kN']:.2f} kN"


def _hydraulic_report(doc, params, out, drawings, route_figures):
    h = out['results']['hydraulic']
    layout = params['hydraulic_layout']
    _layout_section(doc, params, layout, h, out['warns'], drawings)
    _slope_section(doc, h, drawings, route_figures)
    _failure_section(doc, h, layout, drawings)
    _h(doc, '四、计算过程')
    _calculation_steps(doc, out['steps'])


def _layout_section(doc, params, layout, h, warnings, drawings):
    _h(doc, '一、工况与参数')
    _p(doc, '计算依据', 11, True)
    _p(doc, '轴载与车辆稳定性概念见《公路大件运输技术》第二、三章。按实际油路求回路合力位置，以竖向力和纵横向力矩平衡求解各支承反力。', 11)
    if layout.springs:
        _p(doc, '四回路增加整组等效刚度和相对支承高度，按竖向变形相容计算反力。出现卸载时按剩余承压支承复核。', 11)
    if h['road_loads']:
        _p(doc, '坡面校核按给定坡度、制动及侧风逐工况平衡。按风级估算采用《公路大件运输技术》表 3-2 至 3-4，估算结果须核对项目风荷载资料。使用直接输入时，以本报告列出的侧风值和作用高为准。', 11)
    if h['collapse'] or h['failure_cases']:
        _p(doc, '失压与机械限位按剩余支承及接触位置做静力筛查。推导和独立算例见项目资料《多纵列计算调研》。', 11)
    for warning in warnings:
        _p(doc, professional_text(warning), 11)
    _table(doc, [
        ['挂车布局', f"{params['n']} 条轴线 × {h['columns']} 纵列"],
        ['轴距', f"{params['a_m']:.3f} m"],
        ['货物 / 挂车质量', f"{params['m1_t']:g} / {params['m2_t']:g} t"],
        ['纵坡 / 横坡', f"{params['tan_gamma_pct']:+.2f}% / {params['tan_alpha_pct']:+.2f}%"],
        ['组合重心高出稳定面', f"{h['height_m']:.3f} m"],
        ['单悬架额定载荷', _rating_text(h)],
    ], header=['项目','输入或换算结果'])
    grading = h.get('stability')
    if grading and grading.get('directional_limits'):
        limits = grading['directional_limits']
        _p(doc, f"允许横坡　左侧 {limits['左']['ak_deg']:.4f}°，右侧 {limits['右']['ak_deg']:.4f}°。"
                f"{grading['slope_direction_basis']}。", 10)
    _h(doc, '二、悬架编点')
    _table(doc, [[str(i), *('停用' if c=='-' else c for c in row)] for i,row in enumerate(layout.grid,1)],
           header=['从前端起轴线', *(f'纵列 {i}' for i in range(1,h['columns']+1))])
    if layout.springs:
        _table(doc, [[key,f'{s.stiffness_kN_mm:g}',f'{s.rest_offset_mm:+g}'] for key,s in layout.springs.items()],
               header=['回路','整组刚度 / kN/mm','支承高度差 / mm'])
    _catalog_figures(doc, drawings, BASE_DRAWINGS[:2])


def _slope_section(doc, h, drawings, route_figures):
    _h(doc, '三、坡面静载与失压筛查')
    _p(doc, f"水平工况：{h['states']['level']}。给定坡面：{h['states']['route']}。", 11, True)
    def load(value, phase):
        return '—' if h['states'][phase]=='支承范围外' else f'{max(0.,value):.2f}'
    _table(doc, [[c['group'],c['count'],load(c['level_kN'],'level'),load(c['route_kN'],'route'),
                  load(c['route_per_suspension_kN'],'route')]
                 for c in h['circuits']], header=['回路','悬架数','水平反力 / kN','坡面反力 / kN','单悬架 / kN'])
    _report_axle_loads(doc,h['axle_loads'])
    if h['road_loads']:
        _report_route_loads(doc,h['road_loads'],[c['group'] for c in h['circuits']])
    _catalog_figures(doc, drawings, BASE_DRAWINGS[2:])
    _catalog_figures(doc, drawings, (ROAD_DRAWING,))
    if h['route_sections']:
        _report_route_sections(doc,h['route_sections'])
        for index, name, image in route_figures:
            _figure(doc, BytesIO(image), route_section_caption(index, name), media_name=f'route-{index}.png')
    _table(doc, [[entry['direction'],f"{entry['angle_deg']:.2f}°" if entry['angle_deg'] is not None else '—',
                  entry['unloads'] or '—'] for entry in h['geometry']], header=['方向','几何临界角','首先卸载回路'])


def _failure_section(doc, h, layout, drawings):
    if h['failure_cases']:
        _h(doc, '单回路失压后的剩余三点筛查', 12)
        _p(doc, '载荷为剩余回路的单悬架法向荷载，单位 kN。', 11)
        rows = []
        for case in h['failure_cases']:
            values = [f'{case["per_suspension_kN"][key]:.2f}' if key in case['per_suspension_kN'] else '—' for key in layout.springs]
            rows.append([case['group'], *values, case['state']])
        _table(doc, rows, header=['失压回路', *layout.springs, '判定'])
        _catalog_figures(doc, drawings, (DRAWINGS_BY_KIND['failure'],))
    else:
        _table(doc, [[group,f'{distance*1000:.1f} mm'] for group,distance in h['loss_distance_m'].items()],
               header=['失压回路','坡面重心投影距剩余支承线段'])
    if h['collapse']:
        _h(doc, '塌点后首次机械接触', 12)
        limit = h['stop_limit_kN']
        individual = h.get('stop_property_overrides')
        if individual:
            _p(doc, '分位置限位参数', 11, True)
            _table(doc, [[f"{p['axle']} / {p['column']}",_report_number(p.get('limit_kN',limit),2,''),
                          _report_number(p.get('stiffness_kN_mm',h['stop_stiffness_kN_mm']),2,'')]
                         for p in individual],header=['轴线 / 纵列','采用允许载荷 / kN','采用等效刚度 / kN/mm'])
            _p(doc, '其余位置沿用工程中填写的默认值。', 10.5)
        else:
            _p(doc, f'单处机械限位允许载荷 {limit:.2f} kN。' if limit is not None else '单处机械限位承载力未填写。', 11)
        if h['failure_cases']:
            _p(doc, '绕轴工况的本表反力按首触支承位置和完全失压估算。载荷转移工况记录首触时的液压反力。', 11)
        rows = []
        for case in h['collapse']:
            angle = f"{case['angle_deg']:.3f}°" if 'angle_deg' in case else '—'
            contacts = '、'.join(f"{point['axle']}/{point['column']}" for point in case['contacts']) or '—'
            margin = f"{1000*case['margin_m']:+.1f}" if 'margin_m' in case else '—'
            force = f"{case['stop_kN']:.2f}" if 'stop_kN' in case else '—'
            state = case['state']
            if 'release_fraction' in case:
                stage = '开始绕轴时' if case['pivot'] else '载荷转移阶段'
                state += f"（{stage}已释放初始反力 {case['release_fraction']:.1%}）"
            applied = case['contacts'][0].get('limit_kN',limit) if 'stop_kN' in case else None
            rows.append([case['group'],angle,contacts,margin,force,*([_report_number(applied,2,'')] if individual else []),state])
        header = ['失压回路','转角','限位轴线/纵列','边线余量 / mm','限位反力 / kN']
        _table(doc, rows, header=[*header,*(['限位允许载荷 / kN'] if individual else []),'判定'])
        _catalog_figures(doc, drawings, (DRAWINGS_BY_KIND['collapse'],))
        settled = list(settled_cases(h))
        if settled:
            _h(doc, '完全失压后的静态承载', 12)
            _p(doc, '未触限位的工况沿用剩余三点静载。载荷转移时触限位采用运输姿态，绕轴触限位采用首触姿态。', 11)
            if individual:
                _p(doc, '各处限位刚度和允许载荷见下方明细。', 11)
            elif h['stop_stiffness_kN_mm'] is not None:
                _p(doc, f"首触后的局部静载采用单处限位等效刚度 {h['stop_stiffness_kN_mm']:g} kN/mm。", 11)
            for group, static in settled:
                _settled_report(doc,h,group,static)
            _catalog_figures(doc, drawings, (DRAWINGS_BY_KIND['settled'],))


def _report_axle_loads(doc, data):
    _p(doc, '车货合计逐轴静载', 11, True).paragraph_format.keep_with_next = True
    _p(doc, '轴线从车头向后编号，坐标以首尾轴线中点为零，向前为正。停用悬架的载荷为零。额定值以单悬架比较。', 10.5)
    def display(value):
        return '—' if value is None else f'{value:.2f}'

    rows = [[row['axle'],f"{row['x_m']:+.3f}",row['enabled'],display(row['level']['force_kN']),display(row['route']['force_kN'])]
            for row in data['rows']]
    rows.append(['全车合计','—',sum(row['enabled'] for row in data['rows']),
                 display(data['total_kN']['level']),display(data['total_kN']['route'])])
    _table(doc,rows,header=['轴线','纵向坐标 / m','启用悬架数','水平面合计 / kN','给定坡面合计 / kN'])


def _settled_report(doc, hydraulic, group, result):
    heading = _p(doc, f"{group} 回路完全失压 · {result['state']}", 11, True)
    if 'per_suspension_kN' not in result:
        return
    heading.paragraph_format.keep_with_next = True
    supports = list(settled_supports(hydraulic,result))
    individual = hydraulic.get('stop_property_overrides')
    rows = [[row['name'],row['count'] if row['count'] is not None else '—',
             f"{row['unit_load_kN']:.2f}" if row['unit_load_kN'] is not None else '—',
             f"{row['force_kN']:.2f}", f"{row['compression_mm']:.2f}" if row['compression_mm'] is not None else '—',
             *([_report_number(row.get('stiffness_kN_mm'),2,''),_report_number(row.get('limit_kN'),2,'')] if individual else []),
             row['status']] for row in supports]
    header = ['支承位置','悬架数','单悬架 / kN','合力 / kN','限位压缩 / mm']
    _table(doc,rows,header=[*header,*(['限位刚度 / kN/mm','限位允许载荷 / kN'] if individual else []),'状态'])
    total = math.fsum(row['force_kN'] for row in supports)
    _p(doc, f"法向力合计 {total:.2f} kN，目标法向力 {hydraulic['normal_kN']:.2f} kN。", 11)
    if 'support_m' in result:
        reference = '首触后附加转角' if result['reference']=='first_contact' else '相对运输姿态转角'
        _p(doc, f"限位合计 {result['total_stops_kN']:.2f} kN，最小边线余量 {result['margin_m']*1000:.1f} mm，"
                f"{reference} {result['tilt_deg']:.3f}°。求解力矩残差 {result['moment_residual_kNm']:.3g} kN·m。", 11)
