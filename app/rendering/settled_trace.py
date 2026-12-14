"""Trace the forces and moment arms in the fully depressurized solution."""
import csv
from io import StringIO
from math import fsum, hypot

from app.core.suspension_rating import hydraulic_ratings, suspension_rating


SETTLED_FILENAME = '失压静载明细.csv'
SETTLED_COLUMNS = (
    '失压回路', '基准姿态', '工况判定', '支承位置', '支承状态', '启用悬架数',
    '单悬架法向力 / kN', '支承法向合力 / kN', '限位压缩 / mm',
    '支承纵向坐标 / m', '支承横向坐标 / m', '投影纵向坐标 / m', '投影横向坐标 / m',
    '纵向力臂乘法向力 / kN·m', '横向力臂乘法向力 / kN·m',
    '目标法向力 / kN', '法向力平衡差 / kN', '合力矩残差 / kN·m',
)


def settled_cases(hydraulic):
    if not hydraulic:
        return
    positions = {c['group']:(c['x_m'],c['y_m']) for c in hydraulic['circuits']}
    failures = {case['group']:case for case in hydraulic['failure_cases']}
    limits = hydraulic_ratings(hydraulic)
    for case in hydraulic['collapse']:
        if 'settled' in case:
            yield case['group'],case['settled']
        elif case['state']=='载荷转移完成，未触限位':
            screen = failures[case['group']]
            if not screen['per_suspension_kN']:
                continue
            yield case['group'],{
                'state':f"未触限位 · {screen['state']}", 'reference':'transport',
                'per_suspension_kN':screen['per_suspension_kN'],
                'circuit_points_m':positions, 'projection_m':screen['projection_m'],
                'contacts':[], 'overloaded_stops':[], 'reengaged_circuits':[],
                'overloaded_circuits':[key for key, load in screen['per_suspension_kN'].items()
                                       if load>suspension_rating(limits,key)+1e-9*hydraulic['normal_kN']],
            }


def settled_supports(hydraulic, static):
    counts = {circuit['group']: circuit['count'] for circuit in hydraulic['circuits']}
    overloads = {(stop['axle'], stop['column']) for stop in static['overloaded_stops']}
    for group, unit_load in static['per_suspension_kN'].items():
        status = ('超载' if group in static['overloaded_circuits'] else
                  '恢复承压' if group in static['reengaged_circuits'] else
                  '卸载' if unit_load <= 1e-8 else '承压')
        count = counts[group]
        yield {'name': f'{group} 回路', 'status': status, 'count': count,'group':group,
               'unit_load_kN': unit_load, 'force_kN': unit_load*count, 'compression_mm': None,
               'position_m': static['circuit_points_m'][group]}
    for stop in static['contacts']:
        axle, column = stop['axle'], stop['column']
        status = ('超载' if (axle,column) in overloads else
                  '载荷待核' if 'limit_kN' in stop and stop['limit_kN'] is None else '承压')
        yield {'name': f'限位 {axle} 轴 / {column} 列',
               'status': status,'stiffness_kN_mm':stop.get('stiffness_kN_mm'),'limit_kN':stop.get('limit_kN'),
               'count': None, 'unit_load_kN': None, 'force_kN': stop['force_kN'],
               'compression_mm': stop['compression_mm'], 'position_m': stop['projected_m']}


def export_settled_csv(hydraulic, circuit=None):
    cases = [(group, static) for group,static in settled_cases(hydraulic)
             if circuit is None or group==circuit]
    if not cases:
        raise ValueError('本次未计算所选回路完全失压后的静载')
    output = StringIO(newline='')
    writer = csv.writer(output)
    limits = hydraulic.get('circuit_limits_kN')
    individual = hydraulic.get('stop_property_overrides')
    columns = (*SETTLED_COLUMNS,*(['采用单悬架额定载荷 / kN'] if limits else []),
               *(['采用限位刚度 / kN/mm','采用限位允许载荷 / kN'] if individual else []))
    blank_properties = [None]*(len(columns)-len(SETTLED_COLUMNS))
    writer.writerow(columns)
    for group, static in cases:
        if 'per_suspension_kN' not in static:
            writer.writerow([group, None, static['state']] + [None]*(len(columns)-3))
            continue
        reference = '首触姿态' if static['reference']=='first_contact' else '运输姿态'
        px, py = static['projection_m']
        supports = list(settled_supports(hydraulic,static))
        moments = [(row['force_kN']*(row['position_m'][0]-px),row['force_kN']*(row['position_m'][1]-py))
                   for row in supports]
        force = fsum(row['force_kN'] for row in supports)
        moment_x, moment_y = (fsum(values) for values in zip(*moments))
        prefix = [group,reference,static['state']]
        target = hydraulic['normal_kN']
        writer.writerow([*prefix,'合计',None,None,None,force,None,None,None,px,py,
                         moment_x,moment_y,target,force-target,hypot(moment_x,moment_y),*blank_properties])
        for row, (mx,my) in zip(supports,moments):
            writer.writerow([*prefix,row['name'],row['status'],row['count'],row['unit_load_kN'],
                             row['force_kN'],row['compression_mm'],*row['position_m'],px,py,
                             mx,my,None,None,None,*([limits.get(row.get('group'))] if limits else []),
                             *([row.get('stiffness_kN_mm'),row.get('limit_kN')] if individual else [])])
    return output.getvalue().encode('utf-8-sig')
