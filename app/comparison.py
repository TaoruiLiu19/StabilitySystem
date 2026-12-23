"""Compare two transport plans using the same calculation service."""
import math

from app.presentation import professional_text
from app.project_file import check_project
from app.core.assessment import road_peak
from app.service import calculate_raw


ROWS = (
    ('工况判定', (
        ('verdict','综合校核','',0), ('failed','不满足项目','',0), ('pending','待核项目','',0),
        ('grade_check','双向纵坡校核','',0), ('uphill','上坡边界','°',3), ('downhill','下坡边界','°',3),
        ('wind_check','停车侧风校核','',0), ('wind_limit','允许侧风','kN',2),
        ('minimum_angle','最小几何稳定角','°',3), ('initial_peak','水平最大单悬架静载','kN',2),
        ('loss','失压与机械限位','',0),
    )),
    ('风载与制动', (
        ('wind_level','风级','级',0),('terrain','地面类别','',0),('wind_shape','迎风形状','',0),
        ('adhesion_limit','道路附着系数','',3), ('max_braking','最大制动惯性力','kN',2),
        ('wind','侧风合力','kN',2), ('wind_arm','侧风作用高度','m',2), ('brake','制动减速度','m/s²',3),
        ('adhesion','给定附着系数','',3), ('demand','最大附着需求','',4),
        ('road_force','控制工况单悬架载荷','kN',2), ('road_ratio','最高单悬架利用率','%',2),
        ('road_reserve','控制工况载荷余量','kN',2), ('road_check','组合工况校核','',0),
    )),
    ('稳定性与悬架', (
        ('cross_check', '给定横坡校核', '', 0), ('allowable_cross', '允许横坡角', '°', 2),
        ('level', '参考横向稳定性等级', '', 0), ('textbook_geometry', '参考方法几何稳定角', '°', 2),
        ('collapse_check', '参考方法塌点校核', '', 0), ('height', '车货重心高出稳定面', 'mm', 1),
        ('directional_geometry', '水平面四向最小几何角', '°', 2), ('slope_state', '给定坡面静载判定', '', 0),
        ('peak_suspension', '给定坡面最大单悬架静载', 'kN', 2), ('suspension_limit', '单悬架额定载荷', 'kN', 2),
    )),
    ('多路段控制工况', (
        ('route_count', '计算路段数', '', 0), ('route_margin', '最小支承边线余量', 'mm', 1),
        ('route_load', '最高单悬架载荷占额定值', '%', 1), ('route_adhesion', '最高附着需求占给定值', '%', 1),
        ('route_alerts', '有复核提示的路段数', '', 0), ('route_unchecked', '附着待核路段数', '', 0),
    )),
    ('挂车受力与变形', (
        ('positive', '最大正弯矩', 'kN·m', 2), ('negative', '最小负弯矩', 'kN·m', 2),
        ('shear', '最大切向力绝对值', 'kN', 2), ('deflection', '最大弹性变形绝对值', 'mm', 2),
        ('beam_check', '已填写的车架限值', '', 0),
    )),
    ('主要条件', (
        ('method', '支承计算方法', '', 0), ('arrangement', '编点布置', '', 0),
        ('k1', '倾覆安全系数 k1', '', 0), ('k2', '超载安全系数 k2', '', 3), ('kc', '荷载系数 kc', '', 3),
        ('accumulator', '储能器', '', 0), ('cargo_mass', '货物质量', 't', 2),
        ('trailer_mass', '挂车质量', 't', 2), ('axles', '轴线数', '', 0),
        ('longitudinal', '给定道路纵坡', '%', 2), ('cross', '给定道路横坡', '%', 2),
        ('longitudinal_offset', '重心纵向偏移', 'mm', 1), ('lateral_offset', '重心横向偏移', 'mm', 1),
    )),
)


def _judgment(value):
    return None if value is None else '满足' if value else '不满足'


def _finite(value):
    return None if isinstance(value, float) and not math.isfinite(value) else value


def _scenario(model, label):
    try:
        check_project(model)
        params, out = calculate_raw(model)
    except (ValueError, KeyError, TypeError, ArithmeticError) as error:
        raise ValueError(f'{label}无法计算，{error}') from None

    result = out['results']
    values = dict(cargo_mass=params['m1_t'], trailer_mass=params['m2_t'], axles=params['n'],
                  longitudinal=params['tan_gamma_pct'], cross=params['tan_alpha_pct'],
                  longitudinal_offset=params['xg_mm'], lateral_offset=params['yg_mm'])
    values.update(k1=params['k1'], k2=params['k2'], kc=params['kc'],
                  accumulator='开启' if params['acc_on'] else '关闭',
                  level=result.get('level'), allowable_cross=result.get('ak_deg'),
                  cross_check=_judgment(result.get('lateral_ok')))
    notes = {}
    if 'original_k1' in params:
        notes['k1'] = f"原值 {params['original_k1']:g}，按 {params['k1']:g} 复算"
    switches = params['switches']
    summary = result['assessment']
    by_key = {row['key']:row for row in summary['rows']}
    values.update(verdict=summary['state'],failed='、'.join(summary['failed']) or '无',
                  pending='、'.join(summary['pending']) or '无')
    hydraulic = result.get('hydraulic')
    if hydraulic:
        circuits = hydraulic['circuits']
        method = ('hydraulic', len(circuits), switches['beta1_mode'], switches['eval_boundary'])
        values.update(method=f'{len(circuits)} 回路逐悬架', arrangement=f"{hydraulic['columns']} 纵列",
                      height=hydraulic['height_m']*1000, slope_state=hydraulic['states']['route'],
                      directional_geometry=min((row['angle_deg'] for row in hydraulic['geometry']
                                                if row['angle_deg'] is not None), default=None))
        values['minimum_angle'] = hydraulic['minimum_angle_deg']
        limits = hydraulic.get('circuit_limits_kN')
        values['suspension_limit'] = ('，'.join(f'{group} 回路 {limit:g}' for group,limit in limits.items())
                                      if limits else hydraulic['limit_kN'])
        if hydraulic['axle_loads']['total_kN']['route'] is not None:
            governing = max(circuits, key=lambda item: item['route_per_suspension_kN'])
            values['peak_suspension'] = max(0., governing['route_per_suspension_kN'])
            notes['peak_suspension'] = f"{governing['group']} 回路"
        values['loss'] = '；'.join(row['label']+' '+row['detail'] for row in summary['rows']
                                   if row['key'].startswith(('loss_','contact_'))) or '未启用限位'
        road = hydraulic['road_loads']
        if road:
            values.update(wind=road['wind_kN'],wind_arm=road['wind_height_m'],brake=road['brake_mps2'],
                          adhesion=road['adhesion'],demand=max(c['adhesion_required'] for c in road['cases']),
                          road_check=by_key['road']['state'])
            notes['road_check'] = by_key['road']['detail']
            peak = road_peak(hydraulic)
            if peak:
                values.update(road_force=peak['load'],road_ratio=100*peak['ratio'],road_reserve=peak['limit']-peak['load'])
                notes['road_force'] = notes['road_ratio'] = f"{peak['case']} · {peak['group']} 回路"
        route = hydraulic['route_sections']
        if route:
            summary = route['summary']
            values.update(route_count=len(route['sections']), route_alerts=summary['alert_count'],
                          route_unchecked=summary['unchecked_count'])
            for key, metric, field, factor in (('geometry','route_margin','margin_m',1000),
                                               ('load','route_load','ratio',100),
                                               ('adhesion','route_adhesion','ratio',100)):
                record = summary[key]
                if record is not None:
                    values[metric] = record[field]*factor
                    notes[metric] = ' · '.join(filter(None, (record['section'], record['case'], record.get('group'))))
    else:
        method = ('textbook', switches['beta1_mode'], switches['eval_boundary'])
        values.update(method='标准三点支承', arrangement=result['mode'].removeprefix('三点·'),
                      height=result['H_mm'], textbook_geometry=result['phi_deg'],
                      collapse_check=_judgment(result['collapse_ok']))
        values.update(wind=result['Fw_kN'],wind_arm=result['Hw_mm']/1000,wind_level=params['wind_level'],
                      terrain=params['terrain'],wind_shape=params['shape'],adhesion_limit=params['mu_road'],max_braking=result['Fj_kN'])
        values.update(grade_check=by_key['grade']['state'],uphill=result['uphill_deg'],downhill=result['downhill_deg'],
                      wind_check=by_key['wind']['state'],wind_limit=result['Fw_allow_kN'],
                      minimum_angle=result['minimum_angle_deg'],initial_peak=max(result['initial_unit_kN'].values()))
        notes['minimum_angle'] = result['critical_edge']+' 边'
        notes['wind_limit'] = f"实际 {result['Fw_kN']:.2f} kN"
        notes['method'] = f"轮胎变形角 {professional_text(method[1])} · 评价边界 {professional_text(method[2])}"

    beam = result.get('structural')
    if beam:
        checks = beam['checks'].values()
        applied = sum(value is not None for value in checks)
        failed = sum(value is False for value in checks)
        values.update(positive=beam['positive_moment_kNm'], negative=beam['negative_moment_kNm'],
                      shear=beam['shear_kN'], deflection=abs(beam['deflection_mm']),
                      beam_check=f'{failed} 项超限 / {applied} 项已核对' if applied else '未填写限值')
    return method, params.get('route_sections'), values, notes


def compare_models(models):
    baseline, current = models.get('baseline'), models.get('current')
    left_method, left_route, left, left_notes = _scenario(baseline, '基准方案')
    right_method, right_route, right, right_notes = _scenario(current, '当前方案')
    same_method = left_method == right_method
    same_route = left_route == right_route
    notices = [f"{label} k1 {notes['k1']}" for label, notes in
               (('基准方案', left_notes), ('当前方案', right_notes)) if 'k1' in notes]
    if any(left.get(k)!=right.get(k) for k in ('wind','wind_arm','brake','adhesion','longitudinal','cross','adhesion_limit','wind_level','terrain','wind_shape')):
        notices.append('坡度、侧风、制动或附着条件不同，请结合控制工况解读变化。')
    if not same_method:
        notices.append('两方案的支承求解方法或计算口径不同，结果分别列示。')
    if (left_route or right_route) and not same_route:
        notices.append('两方案的路段输入不同，控制工况分别列示。')
    groups = []
    for title, specs in ROWS:
        show_delta = title == '主要条件' or (same_method and (title != '多路段控制工况' or same_route))
        rows = []
        for key, label, unit, digits in specs:
            original, revised = _finite(left.get(key)), _finite(right.get(key))
            if original is None and revised is None:
                continue
            delta = None
            if show_delta and isinstance(original, (int,float)) and isinstance(revised, (int,float)):
                delta = _finite(revised-original)
            rows.append(dict(key=key,label=label,unit=unit,digits=digits,baseline=original,current=revised,
                             baseline_note=left_notes.get(key,''),current_note=right_notes.get(key,''),delta=delta))
        if rows:
            groups.append({'title':title,'rows':rows})
    return {'baseline_name':str(baseline.get('case_name') or '未命名方案'),
            'current_name':str(current.get('case_name') or '未命名方案'),
            'notices':notices,'groups':groups}
