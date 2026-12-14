"""Explicit suspension assignments and static hydraulic load cases."""
from dataclasses import dataclass
import math
import re

from config import g
from .calcstep import CalcLog
from .collapse_contact import analyse_circuit_loss
from .four_circuit import FourCircuitEquilibrium, failure_static_checks, parse_circuit_springs
from .four_circuit_contact import analyse_four_circuit_contact
from .plane import convex_hull, cross, difference, triangle_shares, polygon_margin
from .route_loads import SUPPORT_OK, calculate_route_loads, suspension_state
from .route_sections import calculate_route_sections
from .suspension_rating import suspension_rating

OFF = '-'


@dataclass(frozen=True)
class HydraulicLayout:
    """Positions are metres. Rows run front to rear; columns left to right."""

    station_x: tuple
    column_y: tuple
    grid: tuple
    springs: dict | None = None

    @classmethod
    def from_model(cls, model, count, n, pitch):
        if not 2 <= n <= 80:
            raise ValueError('逐悬架编点支持 2 至 80 条轴线')
        groups = circuit_groups(model)
        try:
            gaps = [float(value) for value in re.split(r'[,，\s]+', str(model.get('column_gaps_m', '')).strip())]
        except ValueError:
            gaps = []
        if len(gaps) != count - 1 or any(not math.isfinite(gap) or gap <= 0 for gap in gaps):
            raise ValueError(f'相邻纵列间距：请填写 {count - 1} 个正数，单位 m')
        width = math.fsum(gaps)
        if not math.isfinite(width) or width < 1e-5 or width > 200:
            raise ValueError('相邻纵列间距：请核对输入单位')
        raw = model.get('suspension_grid')
        if not isinstance(raw, list) or len(raw) != n or any(
            not isinstance(row, str) or len(row) != count or any(cell not in groups + OFF for cell in row)
            for row in raw
        ):
            raise ValueError(f'悬架布置：请逐个指定 {"、".join(groups)} 回路或停用')
        if any(group not in ''.join(raw) for group in groups):
            raise ValueError(f'悬架布置：{"、".join(groups)} 每个回路至少启用一个悬架')
        x = tuple(((n - 1) / 2 - station) * pitch for station in range(n))
        y = tuple(math.fsum(gaps[:column]) - width / 2 for column in range(count))
        return cls(x, y, tuple(raw), parse_circuit_springs(model,groups))

    def positions(self):
        for i, row in enumerate(self.grid):
            for j, group in enumerate(row):
                yield self.station_x[i], self.column_y[j], group

    def equilibrium(self):
        groups = {key: [] for key in ('ABCD' if self.springs else 'ABC')}
        for x, y, group in self.positions():
            if group != OFF:
                groups[group].append((x, y))
        counts = {key: len(points) for key, points in groups.items()}
        points = {key: tuple(math.fsum(values) / counts[key] for values in zip(*group))
                  for key, group in groups.items()}
        if self.springs:
            return FourCircuitEquilibrium.from_supports(points,counts,self.springs)
        return ThreeCircuitEquilibrium(points, counts)


def circuit_groups(model):
    count = str(model.get('circuit_count', 3)).removesuffix('回路')
    if count not in ('3','4'):
        raise ValueError('液压回路数须为 3 或 4')
    return 'ABCD' if count=='4' else 'ABC'


@dataclass(frozen=True)
class ThreeCircuitEquilibrium:
    points: dict
    counts: dict

    def __post_init__(self):
        a, b, c = (self.points[group] for group in 'ABC')
        ab, ac = difference(b, a), difference(c, a)
        area = cross(ab, ac)
        span = max(math.hypot(*d) for d in (ab, ac, difference(c, b)))
        if abs(area) <= 1e-8 * span * span:
            raise ValueError('悬架布置：三个回路的合力点共线或接近共线')

    def shares(self, x, y, normal=None, *, compression_only=True):
        """Signed normal-force fractions; negative marks a lost support."""
        a, b, c = (self.points[group] for group in 'ABC')
        return dict(zip('ABC', triangle_shares(a,b,c,(x,y))))

    def loss_distances(self, x, y):
        """Distance to the residual segment after loss of one entire circuit."""
        result = {}
        for group in self.points:
            a, b = (point for key, point in self.points.items() if key != group)
            d, ap = difference(b, a), difference((x, y), a)
            t = min(1., max(0., (ap[0] * d[0] + ap[1] * d[1]) / (d[0]**2 + d[1]**2)))
            result[group] = math.hypot(ap[0] - t*d[0], ap[1] - t*d[1])
        return result


def _axle_loads(layout, circuits, states, weight, normal, limit):
    phases = {'level':weight,'route':normal}
    by_group = {item['group']:item for item in circuits}

    def point_load(group, phase):
        if group==OFF:
            return {'force_kN':0.,'state':'停用'}
        if states[phase]=='支承范围外':
            return {'force_kN':None,'state':'支承范围外'}
        load = max(0.,by_group[group][f'{phase}_per_suspension_kN'])
        state = ('超过额定载荷' if load>suspension_rating(limit,group)+1e-9*phases[phase] else
                 '卸载' if load<=1e-8 else '承压')
        return {'force_kN':load,'state':state}

    rows = []
    for axle, (x, assigned) in enumerate(zip(layout.station_x,layout.grid),1):
        cells = [{'group':group if group!=OFF else None,
                  **{phase:point_load(group,phase) for phase in phases}} for group in assigned]
        totals = {}
        for phase in phases:
            loads = [cell[phase]['force_kN'] for cell in cells]
            totals[phase] = {'force_kN':None if None in loads else math.fsum(loads)}
        rows.append({'axle':axle,'x_m':x,'enabled':sum(group!=OFF for group in assigned),'cells':cells,**totals})
    return {'columns_m':layout.column_y,'rows':rows,
            'target_kN':phases,'total_kN':{phase:None if states[phase]=='支承范围外' else
                                        math.fsum(row[phase]['force_kN'] for row in rows) for phase in phases}}


def _force_label(value):
    return f'{max(0.,value):.2f} kN' if value is not None else '无有效静载'


def _circuit_statement(circuit, states):
    level = None if states['level']=='支承范围外' else circuit['level_kN']
    route = None if states['route']=='支承范围外' else circuit['route_kN']
    unit = None if route is None else circuit['route_per_suspension_kN']
    return (f"{circuit['group']} 回路：水平 {_force_label(level)}，"
            f"给定坡面 {_force_label(route)}，坡面单悬架 {_force_label(unit)}")


def calculate_hydraulic_layout(p):
    layout = p['hydraulic_layout']
    eq = layout.equilibrium()
    cargo_mass, vehicle_mass = p['m1_t'], p['m2_t']
    mass = cargo_mass + vehicle_mass
    height = (cargo_mass * (p['d_m'] + p['hg_m']) + vehicle_mass * p['H2_m']) / mass - p['H0_m']
    if height <= 0:
        raise ValueError('组合重心必须高于稳定面，请检查高度参数')
    weight = mass * g
    x, y = p['xg_mm'] / 1000, p['yg_mm'] / 1000
    plan_x, plan_y = p['tan_gamma_pct'] / 100, p['tan_alpha_pct'] / 100
    projected_x, projected_y = x + height * plan_x, y + height * plan_y
    normal = weight / math.sqrt(1 + plan_x**2 + plan_y**2)
    level = eq.shares(x,y,weight)
    route = eq.shares(projected_x,projected_y,normal)
    default_limit = p['suspension_limit_kN']
    limit = p.get('circuit_limits_kN',default_limit)
    block = f'{len(eq.points)} 回路静力'
    footprint = convex_hull(eq.points.values())
    minimum_margin = polygon_margin(footprint,(x,y))
    minimum_angle = math.degrees(math.atan2(minimum_margin,height)) if minimum_margin>=0 else None
    circuits = []
    for key in eq.points:
        cx, cy = eq.points[key]
        count = eq.counts[key]
        circuits.append({'group': key, 'x_m': cx, 'y_m': cy, 'count': count,
                         'level_kN': level[key] * weight, 'route_kN': route[key] * normal,
                         'level_per_suspension_kN': level[key] * weight / count,
                         'route_per_suspension_kN': route[key] * normal / count,
                         'stiffness_kN_mm': eq.springs[key].stiffness_kN_mm if layout.springs else None,
                         'rest_offset_mm': eq.springs[key].rest_offset_mm if layout.springs else None})
    geometry = _geometric_boundaries(eq.points,footprint,(x,y),height)
    states = {}
    for label, shares, force, point in (('level',level,weight,(x,y)),('route',route,normal,(projected_x,projected_y))):
        state = suspension_state(eq,point,shares,force,limit)
        states[label] = '静载满足' if state == SUPPORT_OK else state
    axle_loads = _axle_loads(layout,circuits,states,weight,normal,limit)
    road = (calculate_route_loads(p['route_loads'],eq,mass,height,(plan_x,plan_y),normal,
                                  (projected_x,projected_y),limit) if p.get('route_loads') else None)
    sections = (calculate_route_sections(p['route_sections'],eq,mass,weight,height,(x,y),footprint,limit)
                if p.get('route_sections') else None)
    failure = {} if layout.springs else eq.loss_distances(projected_x, projected_y)
    failure_cases = failure_static_checks(eq,(projected_x,projected_y),normal,limit) if layout.springs else []
    stop_config = p.get('mechanical_stops')
    collapse = []
    if stop_config:
        if failure_cases:
            collapse = analyse_four_circuit_contact(stop_config,eq,failure_cases,(x,y),height,(plan_x,plan_y),normal,limit)
        else:
            collapse = analyse_circuit_loss(stop_config,eq,(x,y),height,(plan_x,plan_y),normal,limit)
    log = CalcLog()
    log.add('—', '编点与回路合力位置', '同回路启用悬架的坐标取算术平均',
            '\n'.join(f"{c['group']} 回路：{c['count']} 个悬架，纵向 {c['x_m']:+.3f} m，横向 {c['y_m']:+.3f} m" for c in circuits),
            note='同一回路须采用等效承载特性相同的悬架。坐标向前、向右为正。', block='悬架布局')
    log.add('—', '坡面法向荷载与重心投影', '投影 = 水平重心 + 重心高度 × 坡度；法向荷载 = 总重 / √(1 + 纵坡² + 横坡²)',
            f'组合重心高出稳定面 {height:.3f} m，坡面投影 ({projected_x:+.3f}, {projected_y:+.3f}) m，法向荷载 {normal:.2f} kN',
            block=block)
    if layout.springs:
        log.add('—','四回路支承变形相容',
                '各回路压缩量 = 刚体竖向位移及转动产生的变位 + 初始支承高度差。压缩反力 = 整组刚度 × 压缩量。',
                '\n'.join(f"{key} 回路：刚度 {spring.stiffness_kN_mm:g} kN/mm，高差 {spring.rest_offset_mm:+g} mm"
                          for key,spring in layout.springs.items()),
                note='回路只受压。卸载后将反力置零，并在剩余支承间重新分配。',block=block)
    ratings_note = ('单悬架额定载荷 '+ '，'.join(f'{key} 回路 {value:.2f} kN' for key,value in limit.items())
                    if isinstance(limit,dict) else f'单悬架额定载荷 {limit:.2f} kN')
    log.add('—', '回路反力与单悬架负载', '总反力等于总法向荷载，各回路力矩等于重心投影力矩',
            '\n'.join(_circuit_statement(c,states) for c in circuits),
            note=ratings_note+'。支承范围外的工况无有效静载可供校核。', block=block)
    log.add('—', '各轴线法向力', '按编点将回路单悬架载荷分配到启用位置。同一轴线的悬架载荷相加，停用位置载荷为零。',
            '\n'.join(f"第 {row['axle']} 轴线 · 水平 {_force_label(row['level']['force_kN'])} · "
                      f"给定坡面 {_force_label(row['route']['force_kN'])}" for row in axle_loads['rows']),
            note='额定值校核以单悬架为单位。', block=block)
    log.add('—', '单方向几何临界角', '临界角 = arctan(投影到该方向支承边界的距离 / 重心高度)',
            '\n'.join(f"{entry['direction']}：{entry['angle_deg']:.2f}°（{entry['unloads']} 回路卸载）"
                      for entry in geometry if entry['angle_deg'] is not None),
            note='从水平基准出发，分别向前、后、左、右倾斜。几何边界与弹性支承先卸载的边界分别计算。', block=block)
    if road:
        _log_route_loads(log, road, mass, normal)
    if sections:
        _log_route_sections(log,sections)
    if failure_cases:
        log.add('—','单回路失压后的剩余三点',
                '移除失压回路，以剩余合力点求静载反力。核对支承范围和每个启用悬架的额定载荷。',
                '\n'.join(f"{case['group']} 回路失压：{case['state']}" for case in failure_cases),
                note='筛查给定坡面。车体下沉、机械接触和后续倾覆仍需另行计算。',block='失压筛查')
    else:
        log.add('—', '单回路失压静态筛查', '移除失压回路后，计算重心投影到剩余两个合力点连线段的最短距离',
                '\n'.join(f'{key} 回路失压：{distance*1000:.1f} mm' for key, distance in failure.items()),
                note='两点支承没有面积。提供机械限位数据后，可继续计算首次接触。', block='失压筛查')
    if collapse:
        if properties := stop_config.get('property_overrides'):
            lines = []
            for point in properties:
                parameters = [f"允许载荷 {point['limit_kN']:g} kN"] if 'limit_kN' in point else []
                if 'stiffness_kN_mm' in point:
                    parameters.append(f"等效刚度 {point['stiffness_kN_mm']:g} kN/mm")
                lines.append(f"第 {point['axle']} 轴线第 {point['column']} 纵列："+'，'.join(parameters))
            log.add('—','分位置限位参数', substituted='\n'.join(lines),
                    note='未单独填写的项目沿用默认值。',block='塌点与机械限位')
        for case in collapse:
            values = [case['state']]
            if case.get('stage'):
                values.append(case['stage'])
            if 'release_fraction' in case:
                stage = '开始绕轴时' if case['pivot'] else '载荷转移阶段'
                values.append(f"{stage}已释放的失压回路初始反力为 {case['release_fraction']:.1%}")
            if 'failed_remaining_kN' in case:
                state = '按已知限位求得的' if case.get('unknown_stops') else '首触时'
                values.append(f"{state}失压回路剩余总反力 {case['failed_remaining_kN']:.2f} kN")
            if 'remaining_state' in case:
                values.append(case['remaining_state'])
            if case['contacts']:
                contacts = '、'.join(f"第 {point['axle']} 轴线第 {point['column']} 纵列（下沉 {point['gap_mm']:g} mm）"
                                    for point in case['contacts'])
                values.append(contacts)
            if 'angle_deg' in case:
                values.append(f"转轴处附加转角 {case['angle_deg']:.3f}°")
                if 'margin_m' in case:
                    values.append(f"最小边线余量 {1000*case['margin_m']:+.1f} mm")
                if 'stop_kN' in case:
                    label = '按首触支承估算的限位静反力' if failure_cases else '机械限位静反力'
                    values.append(f"{label} {case['stop_kN']:.2f} kN")
                    values.extend(f"{key} 回路单悬架 {load:.2f} kN" for key,load in case['per_suspension_kN'].items())
            if 'transfer_per_suspension_kN' in case:
                values.extend(f"首触时 {key} 回路单悬架 {load:.2f} kN"
                              for key,load in case['transfer_per_suspension_kN'].items())
            if case.get('unknown_stops'):
                values.append('还需确认 '+ '、'.join(f"第 {p['axle']} 轴线第 {p['column']} 纵列" for p in case['unknown_stops']))
            formula = ('先用位移相容追踪回路反力转移。若另一回路卸载，以两个剩余点为轴转动并寻找首次限位。'
                       if failure_cases else '各候选限位比较下沉量 / 到转轴距离。取最小值求转角，旋转后复核投影与新支承范围。')
            neglect = '接触冲击、车架扭转及首触后的载荷变化' if failure_cases else '瞬态冲击、车架扭转及悬架弹性'
            log.add('—', f"{case['group']} 回路失压后的首次接触", formula,
                    '\n'.join(values),
                    note=f'按给定坡面静载计算，未叠加风载和制动。本步未计入{neglect}。', block='塌点与机械限位')
            settled = case.get('settled')
            if settled:
                detail = [settled['state']]
                if 'per_suspension_kN' in settled:
                    detail.extend(f'{group} 回路单悬架 {load:.2f} kN'
                                  for group,load in settled['per_suspension_kN'].items())
                    for stop in settled['contacts']:
                        line = f"限位 {stop['axle']} 轴 / {stop['column']} 列：压缩 {stop['compression_mm']:.2f} mm，静反力 {stop['force_kN']:.2f} kN"
                        if 'stiffness_kN_mm' in stop:
                            line += f"，刚度 {stop['stiffness_kN_mm']:g} kN/mm"
                            rating = stop['limit_kN']
                            line += f'，允许载荷 {rating:g} kN' if rating is not None else '，允许载荷待核'
                        detail.append(line)
                    detail.append(f"平衡残差：法向力 {settled['vertical_residual_kN']:.2g} kN，力矩 {settled['moment_residual_kNm']:.2g} kN·m")
                    if settled['reengaged_circuits']:
                        detail.append('恢复承压：'+'、'.join(settled['reengaged_circuits'])+' 回路')
                reference = ('绕轴工况按首触后姿态重设各支承点、剩余间隙及重心投影。'
                             if case['pivot'] else '载荷转移工况取运输姿态的平面坐标及重心投影。')
                log.add('—',f"{case['group']} 回路完全失压后的静态承载",
                        '支承反力 = 等效刚度 × max(0, 附加下沉量 − 剩余间隙)。回路有预压时，剩余间隙为负。联立法向力与两个方向的力矩平衡。',
                        '\n'.join(detail),note=reference+'按小变形求完全失压后的平衡。',block='完全失压静态承载')
    warnings = ['逐悬架模型采用刚体，未计入轮胎变形、储能器、车架扭转及牵引连接力。']
    if road:
        warnings.append('抗滑结果为整车合力筛查。各轴轮胎附着、制动力分配和偏航需另行校核。')
        if road['wind_estimate'] and road['wind_estimate']['above_table']:
            warnings.append('风力作用高度超过教材查表范围，估算沿用最高档，请复核输入风力。')
    else:
        warnings.append('本次坡面结果为静载。可开启坡面力学校核以计入侧风、制动和整体附着。')
    if layout.springs:
        warnings.append('四回路按彼此独立的线性等效刚度计算。主动调平、跨回路均压与行程限位需另行核对。')
        if collapse:
            warnings.append('四回路塌点按缓慢卸载和剩余两点转动求首触。完全失压静载按小变形计算，绕轴工况以首触姿态为基准。冲击及风制动叠加需另行校核。')
        else:
            warnings.append('本次四回路失压项仅筛查剩余三点静载。开启机械限位后可继续计算首触。')
    elif collapse:
        warnings.append('塌点按坡面静载计算首次机械接触。侧风与制动、接触冲击及后续支承变化需另行校核。')
    else:
        warnings.append('本次仅进行失压静态筛查。开启塌点机械限位并提供下沉量后，可计算首次接触。')
    return {'results': {
        'hydraulic': {
            'columns': len(layout.column_y), 'circuits': circuits, 'axle_loads': axle_loads,
            'height_m': height, 'footprint_m': footprint,
            'minimum_margin_m':minimum_margin,'minimum_angle_deg':minimum_angle,
            'projected_x_m': projected_x, 'projected_y_m': projected_y, 'normal_kN': normal,
            'limit_kN': default_limit, 'states': states, 'geometry': geometry, 'loss_distance_m': failure,
            **({'circuit_limits_kN':limit} if isinstance(limit,dict) else {}),
            'failure_cases': failure_cases,
            'collapse': collapse,
            'stop_limit_kN': stop_config['limit_kN'] if stop_config else None,
            'stop_stiffness_kN_mm': stop_config.get('stiffness_kN_mm') if stop_config else None,
            **({'stop_property_overrides':stop_config['property_overrides']}
               if stop_config and 'property_overrides' in stop_config else {}),
            'road_loads': road,
            'route_sections': sections,
        },
        **{f'{axis}{key}_mm': eq.points[key][i] * 1000 for key in eq.points for i, axis in enumerate('xy')},
        'xg_mm': p['xg_mm'], 'yg_mm': p['yg_mm'],
    }, 'steps': log, 'warns': warnings}


def _geometric_boundaries(points, footprint, origin, height):
    edges = [(a,b,cross(difference(b,a),difference(origin,a)))
             for a,b in zip(footprint,footprint[1:]+footprint[:1])]
    inside = all(v>1e-9*math.dist(a,b) for a,b,v in edges)
    geometry = []
    for name,direction in (('向前',(1,0)),('向后',(-1,0)),('向右',(0,1)),('向左',(0,-1))):
        if not inside:
            geometry.append({'direction':name,'distance_m':None,'angle_deg':None,'unloads':None})
            continue
        candidates = []
        for a,b,area in edges:
            edge = difference(b,a)
            rate = cross(direction,edge)
            if rate > 1e-12*math.hypot(*edge):
                candidates.append((area/rate,a,b))
        distance,a,b = min(candidates)
        unloaded = [key for key,point in points.items()
                    if abs(cross(difference(b,a),difference(point,a))) > 1e-8*math.dist(a,b)]
        geometry.append({'direction':name,'distance_m':distance,
                         'angle_deg':math.degrees(math.atan2(distance,height)),'unloads':'、'.join(unloaded)})
    return geometry


def _log_route_loads(log, road, mass, normal):
    block = '侧风、制动与整体附着'
    estimate = road['wind_estimate']
    if estimate:
        log.add('3-15','估算侧风合力','风力 = 迎风面积 × 形状系数 × 高度系数 × 风速平方 / 1600',
                f"{estimate['area_m2']:g} × {estimate['shape_factor']:g} × {estimate['height_factor']:g} × {estimate['speed_mps']:g}² / 1600",
                round(road['wind_kN'],3),'kN',note='采用教材表 3-2 至 3-4。',block=block)
    log.add('3-16','制动惯性力','惯性力 = 车货质量 × 给定减速度',
            f"{mass:g} t × {road['brake_mps2']:+g} m/s²",round(road['brake_kN'],3),'kN',
            note='正值向车头，负值向车尾。',block=block)
    for case in road['cases']:
        x,y = case['projection_m']
        loads = '、'.join(f'{key} {value:.2f} kN' for key,value in case['per_suspension_kN'].items())
        log.add('—',case['name'],'等效落点 = 坡面静载投影 + 外力倾覆力矩 / 法向总荷载。附着需求 = 切向合力 / 法向总荷载。',
                f"等效落点 ({x:+.3f}, {y:+.3f}) m\n"
                f"每悬架：{loads}\n附着需求 {case['tangent_kN']:.2f} / {normal:.2f} = {case['adhesion_required']:.4f}",
                note=f"{case['support_state']} · {case['adhesion_state']}",block=block)
    if road['wind_thresholds']:
        values = []
        for entry in road['wind_thresholds']:
            edge = f"{entry['wind_kN']:.2f} kN" if entry['wind_kN'] is not None else '—'
            values.append(f"{entry['direction']}：{edge}（{entry['reason']}）")
        log.add('—','指定制动下的侧风首次边界','分别沿两个风向增加侧风，取卸载、悬架额定载荷和已录入附着极限中最先达到的一项。',
                '\n'.join(values),note='这是该工况的静力边界，未计安全系数。',block=block)


def _log_route_sections(log, route):
    for section in route['sections']:
        name = section['name']
        mu = section['adhesion']
        conditions = (f"纵坡 {section['longitudinal_pct']:+g}%，横坡 {section['cross_pct']:+g}%，"
                      f"制动减速度 {section['brake_mps2']:+g} m/s²，侧风 {section['wind_kN']:g} kN，"
                      f"作用高 {section['wind_height_m']:g} m，附着系数 {mu if mu is not None else '未测'}")
        rows = [f"{c['name']} · 最小边线余量 {c['margin_m']*1000:+.1f} mm · "
                f"附着需求 {c['adhesion_required']:.4f} · {c['support_state']} · {c['adhesion_state']}"
                for c in section['cases']]
        log.add('—',name,'独立使用该路段的纵横坡、制动和双向侧风，求反力与整体附着需求。',
                conditions+'\n'+'\n'.join(rows),note=f"法向总荷载 {section['normal_kN']:.2f} kN。",block='多路段工况对比')
