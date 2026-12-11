"""Compare two transport plans using the same calculation service."""
import math

from app.project_file import check_project
from app.service import calculate_raw


ROWS = (
    ('稳定性与悬架', (
        ('cross_check', '给定横坡校核', '', 0), ('allowable_cross', '允许横坡角', '°', 2),
        ('level', '教材稳定性等级', '', 0), ('textbook_geometry', '教材几何稳定角', '°', 2),
        ('collapse_check', '教材塌点校核', '', 0), ('height', '车货重心高出稳定面', 'mm', 1),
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
    notes = {}
    hydraulic = result.get('hydraulic')
    if hydraulic:
        circuits = hydraulic['circuits']
        method = ('hydraulic', len(circuits))
        values.update(method=f'{len(circuits)} 回路逐悬架', arrangement=f"{hydraulic['columns']} 纵列",
                      height=hydraulic['height_m']*1000, slope_state=hydraulic['states']['route'],
                      directional_geometry=min((row['angle_deg'] for row in hydraulic['geometry']
                                                if row['angle_deg'] is not None), default=None))
        limits = hydraulic.get('circuit_limits_kN')
        values['suspension_limit'] = ('，'.join(f'{group} 回路 {limit:g}' for group,limit in limits.items())
                                      if limits else hydraulic['limit_kN'])
        if hydraulic['axle_loads']['total_kN']['route'] is not None:
            governing = max(circuits, key=lambda item: item['route_per_suspension_kN'])
            values['peak_suspension'] = max(0., governing['route_per_suspension_kN'])
            notes['peak_suspension'] = f"{governing['group']} 回路"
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
        switches = params['switches']
        method = ('textbook', switches['beta1_mode'], switches['eval_boundary'])
        values.update(method='教材标准三点', arrangement=result['mode'].removeprefix('三点·'),
                      accumulator='开启' if params['acc_on'] else '关闭', height=result['H_mm'],
                      level=result['level'], textbook_geometry=result['phi_deg'], allowable_cross=result['ak_deg'],
                      cross_check=_judgment(result['lateral_ok']), collapse_check=_judgment(result['collapse_ok']))
        notes['method'] = f"轮胎变形角 {method[1]} · 评价边界 {method[2]}"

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
    notices = []
    if not same_method:
        notices.append('两方案的支承求解方法或教材计算口径不同，结果分别列示。')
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
