"""Explicit suspension assignments and static hydraulic load cases."""
from dataclasses import dataclass
import math
import re
from typing import Mapping, Protocol, cast

from config import g
from .calcstep import CalcLog
from .collapse_contact import analyse_circuit_loss
from .four_circuit import FourCircuitEquilibrium, failure_static_checks, parse_circuit_springs
from .four_circuit_contact import analyse_four_circuit_contact
from .multicircuit import MultiCircuitEquilibrium, parse_interconnects, parse_coupling
from .plane import convex_hull, cross, difference, triangle_shares, polygon_margin
from . import lateral as LAT
from .route_loads import SUPPORT_OK, calculate_route_loads, suspension_state
from .route_sections import calculate_route_sections
from .suspension_rating import suspension_rating

OFF = '-'


class Equilibrium(Protocol):
    """Coordinates in metres. shares returns fractions of the supplied normal force (kN)."""
    @property
    def points(self) -> Mapping[str, tuple[float, float]]: ...

    @property
    def counts(self) -> Mapping[str, int]: ...

    def shares(self, x: float, y: float, normal: float, *,
               compression_only: bool = True) -> dict[str, float]: ...


@dataclass(frozen=True)
class HydraulicLayout:
    """Positions are metres. Rows run front to rear; columns left to right."""

    station_x: tuple
    column_y: tuple
    grid: tuple
    springs: dict | None = None
    pressure_groups: tuple | None = None
    trailer_of: dict | None = None
    coupling: dict | None = None
    coupling_points: tuple | None = None
    twinned: bool = False

    @classmethod
    def from_model(cls, model, count, n, pitch):
        if not 2 <= n <= 80:
            raise ValueError('逐悬架编点支持 2 至 80 条轴线')
        groups = circuit_groups(model)
        twinned = model.get('twin_trailer_enabled') is True
        if twinned:
            if count != 4 or len(groups) != 6:
                raise ValueError('横向拼车须采用 4 纵列、6 回路（每台两纵列车各 3 个独立回路）')
            def twin_value(key, label):
                raw = model.get(key)
                if raw is None or raw == '' or isinstance(raw, bool):
                    raise ValueError(f'{label}：请填写有效正数，单位 m')
                try:
                    value = float(raw)
                except (TypeError, ValueError, OverflowError):
                    raise ValueError(f'{label}：请填写有效正数，单位 m') from None
                if not math.isfinite(value) or value <= 0:
                    raise ValueError(f'{label}：请填写有效正数，单位 m')
                return value
            gaps = [twin_value('twin_left_track_m', '左车纵列距'),
                    twin_value('twin_clear_gap_m', '两车之间净距'),
                    twin_value('twin_right_track_m', '右车纵列距')]
            model_gaps = model.get('column_gaps_m')
            if model_gaps not in (None, ''):
                try:
                    listed = [float(value) for value in re.split(r'[,，\s]+', str(model_gaps).strip()) if value]
                except ValueError:
                    listed = []
                if len(listed) == 3 and all(math.isfinite(abs(a - b)) and abs(a-b) < 1e-6 for a, b in zip(listed, gaps)):
                    pass
                elif len(listed) == 3:
                    raise ValueError('横向拼车：column_gaps_m 与左车纵列距、两车净距、右车纵列距不一致')
        else:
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
        springs = parse_circuit_springs(model, groups)
        pressure_groups = parse_interconnects(model.get('hydraulic_interconnects'), groups)
        coupling_info = parse_coupling(model, cls(x, y, tuple(raw), springs), groups)
        if coupling_info:
            return cls(x, y, tuple(raw), springs, pressure_groups,
                       coupling_info['trailer_of'], coupling_info['coupling'],
                       coupling_info['coupling_points'], coupling_info['twinned'])
        return cls(x, y, tuple(raw), springs, pressure_groups)

    def positions(self):
        for i, row in enumerate(self.grid):
            for j, group in enumerate(row):
                yield self.station_x[i], self.column_y[j], group

    def equilibrium(self) -> 'LayoutEquilibrium':
        if self.springs:
            keys = 'ABCDEF' if len(self.springs) == 6 else 'ABCD'
        else:
            keys = 'ABCDEF' if self.pressure_groups and len(self.pressure_groups) > 4 else 'ABC'
            if self.pressure_groups and len(self.pressure_groups) != 3:
                keys = ''.join(key for group in self.pressure_groups for key in group)
        group_map = {key: [] for key in keys}
        # Determine keys from enabled cells if springs present and 6 circuits.
        if self.springs and len(self.springs) == 6:
            group_map = {key: [] for key in 'ABCDEF'}
        for x, y, group in self.positions():
            if group != OFF:
                group_map[group].append((x, y))
        counts = {key: len(points) for key, points in group_map.items()}
        points = {key: tuple(math.fsum(values) / counts[key] for values in zip(*group))
                  for key, group in group_map.items()}
        if self.springs:
            merged_groups = self.pressure_groups and any(len(group) > 1 for group in self.pressure_groups)
            if len(self.springs) == 6 or merged_groups:
                return MultiCircuitEquilibrium(
                    points, counts, self.springs, self.pressure_groups,
                    self.trailer_of, self.coupling, self.coupling_points)
            return FourCircuitEquilibrium.from_supports(points,counts,self.springs)
        return ThreeCircuitEquilibrium(points, counts)


def circuit_groups(model):
    count = str(model.get('circuit_count', 3)).removesuffix('回路').strip()
    if count not in ('3','4','6'):
        raise ValueError('液压回路数须为 3、4 或 6')
    return {'3': 'ABC', '4': 'ABCD', '6': 'ABCDEF'}[count]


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
            pts = '，'.join(f"{key}({self.points[key][0]:.3f}, {self.points[key][1]:.3f}) m，{self.counts[key]} 架" for key in 'ABC')
            raise ValueError(f'悬架布置：三个回路的合力点共线或重合（{pts}）。请检查三纵列中间列分配：可把中间列全部固定给 B 或 C、停用部分悬架，或使 A 与 B/C 纵向错开后再计算')

    def shares(self, x: float, y: float, normal: float | None = None, *,
               compression_only: bool = True) -> dict[str, float]:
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


LayoutEquilibrium = ThreeCircuitEquilibrium | FourCircuitEquilibrium | MultiCircuitEquilibrium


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


def _failure_static_multi(eq, point, force_kN, limit):
    """Single-circuit loss screening for 6-circuit spring models."""
    result = []
    from .route_loads import suspension_state
    from .plane import polygon_margin, convex_hull
    for failed in eq.points:
        remaining = [key for key in eq.points if key != failed]
        case = {'group': failed, 'remaining': remaining, 'projection_m': point,
                'per_suspension_kN': {}, 'circuits_kN': {}}
        result.append(case)
        try:
            fractions = eq.shares_without(failed, point[0], point[1], force_kN)
        except ValueError as exc:
            case['state'] = f'剩余支承退化：{exc}'
            continue
        if min(fractions.values()) < -1e-9:
            case['state'] = '超出剩余支承范围'
            continue
        loads = {key: max(0.0, value) * force_kN for key, value in fractions.items()}
        case['circuits_kN'] = {key: value for key, value in loads.items() if key != failed}
        case['per_suspension_kN'] = {key: value / eq.counts[key]
                                     for key, value in case['circuits_kN'].items()}
        if any(load > (limit[key] if isinstance(limit, dict) else limit) + 1e-9
               for key, load in case['per_suspension_kN'].items()):
            case['state'] = '剩余回路超载'
            case['unloaded'] = [key for key, value in fractions.items() if key != failed and value <= 1e-9]
        else:
            unloaded = [key for key, value in fractions.items() if key != failed and value <= 1e-9]
            if unloaded:
                case['unloaded'] = unloaded
                case['state'] = '剩余回路卸载（' + '、'.join(unloaded) + '）'
            else:
                case['state'] = '剩余回路静载满足'
    return result


def _grade_explicit(p, layout, eq, height, weight_kN, xg, yg):
    """Lateral grading for explicit three-, four- and six-circuit layouts."""
    if not p.get('_grading_enabled', True):
        return None
    points = dict(eq.points)
    counts = dict(eq.counts)
    keys = tuple(points)
    if len(keys) == 3:
        right = max(('B', 'C'), key=lambda key: points[key][1])
        left = 'B' if right == 'C' else 'C'
        if abs(points[right][1] - points[left][1]) < 1e-9:
            raise ValueError('三纵列交叉编点：B、C 回路等效横向位置重合，无法形成横向支承跨度，请检查中间列分配或停用部分悬架')
        side = LAT.side_from_triangle(points, counts, right, left)
    else:
        side = LAT.side_from_layout(layout, eq)
    mg_N = weight_kN * 1000.0
    Fw, Hw, Fj, env_notes = LAT.environment_loads(p, height)
    ratings = p.get('circuit_limits_kN', p['suspension_limit_kN'])
    limits = {key: count * suspension_rating(ratings, key) * p['kc'] * 1000
              for key, count in counts.items()}
    beta0 = LAT.compute_beta0(p, side.b_eff_m, height)
    triangle = len(keys) == 3
    front = points['A'][0] > (points['B'][0] + points['C'][0])/2 if triangle else None
    grading = LAT.compute_grading(
        p, points, counts, side, mg_N, height, xg, yg, Fw, Hw, Fj,
        beta0=beta0, front_single=front, overload_limits=limits,
        eq=None if triangle else eq, directional=True)
    basis = ('按上下坡两种制动方向取较小值' if not triangle else
             'A 回路在 B/C 回路前方' if front else 'A 回路在 B/C 回路后方')
    reason = '按给定坡向' if p['tan_alpha_pct'] else '零横坡取左右较小值'
    grading['slope_direction_basis'] = f"{basis}，{reason}，采用{grading['direction']}侧限值"
    grading['environment_notes'] = env_notes
    grading['interconnects'] = ['-'.join(group) for group in (layout.pressure_groups or [])]
    active_twinned = bool(getattr(eq, 'twinned', False))
    grading['twin'] = {
        'enabled': active_twinned,
        'vertical_kN_mm': layout.coupling.get('vertical_kN_mm') if layout.coupling else None,
        'roll_kNm_per_deg': layout.coupling.get('roll_kNm_per_deg') if layout.coupling else None,
        'height_offset_mm': layout.coupling.get('height_offset_mm') if layout.coupling else None,
        'traction_kN': layout.coupling.get('traction_kN') if layout.coupling else None,
        'assumptions': [
            '两台车各视为刚体，车板内竖向位移为平面；车组连接以竖向剪切弹簧和相对扭转弹簧等效。',
            '回路互联按理想均压合并为压力组，不计阀口压降、管路容积和阀滞。',
            '牵引连接力仅作记录，不计入横坡准静态横向倾覆；牵引钩高度、连接销间隙和瞬态冲击需另行校核。',
            '未计入轮胎非线性瞬时刚度变化、车架扭转、悬架摩擦和主动调平。',
        ] if active_twinned else [],
    }
    return grading


@dataclass(frozen=True, slots=True)
class LoadCase:
    x: float
    y: float
    normal: float
    shares: dict
    twin: dict | None

    @classmethod
    def solve(cls, eq: Equilibrium, x, y, force):
        shares = eq.shares(x, y, force)
        # The next solve overwrites the twin trailer's relative displacement.
        state = getattr(eq, 'last_state', None)
        twin = dict(state) if state else None
        return cls(x, y, force, shares, twin)


@dataclass(frozen=True, slots=True)
class StaticContext:
    layout: HydraulicLayout
    eq: LayoutEquilibrium
    mass: float
    height: float
    slope: tuple[float, float]
    level: LoadCase
    route: LoadCase
    default_limit: float
    limit: float | dict


@dataclass(frozen=True, slots=True)
class SupportResults:
    footprint: list
    minimum_margin: float
    minimum_angle: float | None
    circuits: list
    geometry: list
    states: dict
    axle_loads: dict


@dataclass(frozen=True, slots=True)
class LossResults:
    multi_circuit: bool
    failure: dict
    failure_cases: list
    stop_config: dict | None
    collapse: list


def calculate_hydraulic_layout(p):
    ctx = _static_context(p)
    support = _support_results(ctx)
    road, sections = _road_cases(p, ctx, support.footprint)
    loss = _loss_cases(p, ctx)
    grading = _grade_explicit(p, ctx.layout, ctx.eq, ctx.height, ctx.level.normal, ctx.level.x, ctx.level.y)
    log = CalcLog()
    _log_support(log, ctx, support)
    if road:
        _log_route_loads(log, road, ctx.mass, ctx.route.normal)
    if sections:
        _log_route_sections(log, sections)
    _log_loss(log, loss)
    _log_connection(log, ctx)
    _log_grading(log, grading)
    warnings = _layout_warnings(ctx, loss, grading, road)
    results = _layout_results(p, ctx, support, loss, grading, road, sections)
    return {'results': results, 'steps': log, 'warns': warnings}


def _static_context(p) -> StaticContext:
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
    level = LoadCase.solve(eq, x, y, weight)
    route = LoadCase.solve(eq, projected_x, projected_y, normal)
    default_limit = p['suspension_limit_kN']
    limit = p.get('circuit_limits_kN',default_limit)
    return StaticContext(layout, eq, mass, height, (plan_x, plan_y), level, route, default_limit, limit)


def _support_results(ctx: StaticContext) -> SupportResults:
    eq, layout, height, limit = ctx.eq, ctx.layout, ctx.height, ctx.limit
    x, y = ctx.level.x, ctx.level.y
    projected_x, projected_y = ctx.route.x, ctx.route.y
    weight, normal = ctx.level.normal, ctx.route.normal
    level, route = ctx.level.shares, ctx.route.shares
    footprint = convex_hull(eq.points.values())
    minimum_margin = polygon_margin(footprint,(x,y))
    minimum_angle = math.degrees(math.atan2(minimum_margin,height)) if minimum_margin>=0 else None
    circuits = []
    springs = cast(FourCircuitEquilibrium | MultiCircuitEquilibrium, eq).springs if layout.springs else None
    for key in eq.points:
        cx, cy = eq.points[key]
        count = eq.counts[key]
        circuits.append({'group': key, 'x_m': cx, 'y_m': cy, 'count': count,
                         'level_kN': level[key] * weight, 'route_kN': route[key] * normal,
                         'level_per_suspension_kN': level[key] * weight / count,
                         'route_per_suspension_kN': route[key] * normal / count,
                         'stiffness_kN_mm': springs[key].stiffness_kN_mm if springs else None,
                         'rest_offset_mm': springs[key].rest_offset_mm if springs else None})
    geometry = _geometric_boundaries(eq.points,footprint,(x,y),height)
    states = {}
    for label, shares, force, point in (('level',level,weight,(x,y)),('route',route,normal,(projected_x,projected_y))):
        state = suspension_state(eq,point,shares,force,limit)
        states[label] = '静载满足' if state == SUPPORT_OK else state
    axle_loads = _axle_loads(layout,circuits,states,weight,normal,limit)
    return SupportResults(footprint, minimum_margin, minimum_angle, circuits, geometry, states, axle_loads)


def _road_cases(p, ctx: StaticContext, footprint):
    eq, mass, height, limit = ctx.eq, ctx.mass, ctx.height, ctx.limit
    x, y = ctx.level.x, ctx.level.y
    projected_x, projected_y = ctx.route.x, ctx.route.y
    weight, normal = ctx.level.normal, ctx.route.normal
    plan_x, plan_y = ctx.slope
    road = (calculate_route_loads(p['route_loads'],eq,mass,height,(plan_x,plan_y),normal,
                                  (projected_x,projected_y),limit) if p.get('route_loads') else None)
    sections = (calculate_route_sections(p['route_sections'],eq,mass,weight,height,(x,y),footprint,limit)
                if p.get('route_sections') else None)
    return road, sections


def _loss_cases(p, ctx: StaticContext) -> LossResults:
    layout, eq, height, limit = ctx.layout, ctx.eq, ctx.height, ctx.limit
    x, y = ctx.level.x, ctx.level.y
    projected_x, projected_y, normal = ctx.route.x, ctx.route.y, ctx.route.normal
    plan_x, plan_y = ctx.slope
    multi_circuit = len(eq.points) > 4 or hasattr(eq, 'shares_without')
    failure = {} if layout.springs else cast(ThreeCircuitEquilibrium, eq).loss_distances(projected_x, projected_y)
    if layout.springs and multi_circuit:
        failure_cases = _failure_static_multi(eq, (projected_x, projected_y), normal, limit)
    else:
        failure_cases = failure_static_checks(eq,(projected_x,projected_y),normal,limit) if layout.springs else []
    stop_config = p.get('mechanical_stops')
    collapse = []
    if stop_config and not multi_circuit:
        if failure_cases:
            collapse = analyse_four_circuit_contact(stop_config,eq,failure_cases,(x,y),height,(plan_x,plan_y),normal,limit)
        else:
            collapse = analyse_circuit_loss(stop_config,eq,(x,y),height,(plan_x,plan_y),normal,limit)
    return LossResults(multi_circuit, failure, failure_cases, stop_config, collapse)


def _log_support(log, ctx: StaticContext, support: SupportResults):
    layout, height, limit = ctx.layout, ctx.height, ctx.limit
    block = f'{len(ctx.eq.points)} 回路静力'
    projected_x, projected_y, normal = ctx.route.x, ctx.route.y, ctx.route.normal
    circuits, states = support.circuits, support.states
    axle_loads, geometry = support.axle_loads, support.geometry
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


def _log_loss(log, loss: LossResults):
    failure_cases, failure = loss.failure_cases, loss.failure
    collapse, stop_config = loss.collapse, loss.stop_config
    if failure_cases:
        log.add('—','单回路失压后的剩余三点',
                '移除失压回路，以剩余合力点求静载反力。核对支承范围和每个启用悬架的额定载荷。',
                '\n'.join(f"{case['group']} 回路失压：{case['state']}" for case in failure_cases),
                note='筛查给定坡面。车体下沉、机械接触和后续倾覆仍需另行计算。',block='失压筛查')
    else:
        log.add('—', '单回路失压静态筛查', '移除失压回路后，计算重心投影到剩余两个合力点连线段的最短距离',
                '\n'.join(f'{key} 回路失压：{distance*1000:.1f} mm' for key, distance in failure.items()),
                note='两点支承没有面积。提供机械限位数据后，可继续计算首次接触。', block='失压筛查')
    if collapse and stop_config is not None:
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


def _log_connection(log, ctx: StaticContext):
    eq, route_twin, level_twin = ctx.eq, ctx.route.twin, ctx.level.twin
    if getattr(eq, 'twinned', False) and route_twin and level_twin:
        log.add('—', '车组连接响应（相对变形）',
                '由两台车竖向位移平面求解相对竖向错动、相对俯仰和相对扭转；相对扭转刚度参与平衡',
                f"水平：相对竖向 {level_twin['relative_vertical_mm']:+.3f} mm，"
                f"相对俯仰 {level_twin['relative_pitch_deg']:+.4f}°，相对扭转 {level_twin['relative_roll_deg']:+.4f}°；"
                f"坡面：相对竖向 {route_twin['relative_vertical_mm']:+.3f} mm，"
                f"相对俯仰 {route_twin['relative_pitch_deg']:+.4f}°，相对扭转 {route_twin['relative_roll_deg']:+.4f}°",
                None, '', block='悬架布局',
                note='相对扭转角为两台车车板平面绕纵向轴的相对转角，受连接扭转刚度约束；牵引连接力未计入。')


def _log_grading(log, grading):
    if grading:
        actual = grading.get('actual') or {}
        log.add('—', '多纵列横坡分级（αk / ψk）',
                f"{grading['mode']}，αk = (ψcrit − β0)/k − β1 − β2，ψk = αk + β1 + β2",
                f"倾覆 αk1={grading['ak1_deg']:.3f}°，超载 αk2={grading['ak2_deg']:.3f}°，"
                f"控制 {grading['main_mode']}，αk={grading['ak_deg']:.3f}°，ψk={grading['psik_deg']:.3f}°，"
                f"β1={grading['beta1_deg']:.3f}°，β2={grading['beta2_deg']:.3f}°，β0={grading['beta0_deg']:.3f}°",
                round(grading['ak_deg'], 3), '°', block='横向稳定性分级',
                note=f"等效左右受力点：左 {grading['side']['left_point_m']} m（{grading['side']['left_count']:g} 架），"
                     f"右 {grading['side']['right_point_m']} m（{grading['side']['right_count']:g} 架），"
                     f"等效 b={grading['side']['b_eff_mm']:.1f} mm；{grading['slope_direction_basis']}")
        for direction, limits in grading['directional_limits'].items():
            overload = f"{limits['ak2_deg']:.4f}°" if limits['overload_valid'] else '负反力，未采用'
            log.add('—', direction+'侧允许横坡', '取本方向有效分支最小值',
                    f"倾覆 {limits['ak1_deg']:.4f}°，超载 {overload}",
                    round(limits['ak_deg'], 4), '°', block='横向稳定性分级',
                    note=f"临界回路 {limits['critical_circuit']}")
        LAT.log_actual_tilt(log, actual, '横向稳定性分级')
        low = grading.get('low_side') or {}
        log.add('—', '低侧与承载较大回路判定',
                '横坡正方向为几何低侧；多回路按实际反力大小比较承载回路',
                f"几何低侧：{low.get('slope_low_side','—')}；实际重载侧：{low.get('acting_low_side','—')}；"
                f"承载最大回路：{low.get('heaviest_circuit') or '—'}；"
                + '，'.join(f"{r['group']} {r['force_kN']:.1f} kN" for r in low.get('loaded_circuits', [])),
                None, '', block='横向稳定性分级', note=low.get('rule',''))
        if grading.get('twin',{}).get('enabled'):
            log.add('—', '横向拼车连接与均压假设',
                    '两台车分体平面刚体 + 竖向剪切/相对扭转弹簧 + 理想均压压力组',
                    f"竖向连接刚度 {grading['twin'].get('vertical_kN_mm')} kN/mm，"
                    f"相对扭转刚度 {grading['twin'].get('roll_kNm_per_deg')} kN·m/deg，"
                    f"车板高差 {grading['twin'].get('height_offset_mm')} mm，"
                    f"牵引连接力 {grading['twin'].get('traction_kN')} kN（仅记录）；"
                    f"压力组：{'；'.join(grading.get('interconnects') or [])}",
                    None, '', block='横向稳定性分级',
                    note='；'.join(grading['twin'].get('assumptions', [])))


def _layout_warnings(ctx, loss, grading, road):
    eq, layout = ctx.eq, ctx.layout
    stop_config, multi_circuit, collapse = loss.stop_config, loss.multi_circuit, loss.collapse
    warnings = ['逐悬架模型采用刚体，未计入轮胎变形、储能器、车架扭转及牵引连接力。']
    if grading:
        warnings.extend(grading['beta_warnings'])
        if grading['actual'].get('psi_deg') is None:
            warnings.append('给定横坡下的实际车板倾角' + grading['actual']['state'])
    if len(eq.points) >= 4:
        if len(eq.points) >= 6:
            warnings.append('六回路/横向拼车：两台车分别按平面刚体计算，车组连接采用等效竖向与扭转刚度；未计入车架扭转、轮胎非线性、悬架摩擦、主动调平及牵引连接冲击。')
            active_twinned = bool(getattr(eq, 'twinned', False))
            if active_twinned:
                warnings.append('横向拼车：牵引连接力仅记录，未作为横向倾覆荷载；车板高差按连接预变形处理。')
                if layout.coupling and (layout.coupling.get('vertical_kN_mm',0) <= 0 or layout.coupling.get('roll_kNm_per_deg',0) <= 0):
                    warnings.append('横向拼车：连接竖向刚度或相对扭转刚度未填写（按零计），两车接近独立承载，结果仅供筛查，须补实测连接刚度。')
            elif layout.twinned:
                warnings.append('阀组跨车互联均压后按等效压力组单刚体求解，车组相对扭转和连接刚度不再单独起作用；如需保留分体拼车模型，请仅在同一台车内互联或取消跨车互联。')
            if layout.pressure_groups and any(len(group) > 1 for group in layout.pressure_groups):
                warnings.append('阀组互联/交叉接管按理想均压合并为压力组，未计阀口压降、管路容积及阀滞。')
        else:
            warnings.append('四回路静载按等效线性刚度和支承高差计算，未计入轮胎变形、储能器及车架扭转。')
    if len(eq.points) == 3 and grading is not None:
        warnings.append('三纵列交叉编点的横坡分级按 B/C 回路等效左右受力点求 β1、β2；中间列分配与停用悬架须与实车油路一致。')
    if layout.pressure_groups and any(len(group) > 1 for group in layout.pressure_groups) and len(eq.points) <= 4:
        warnings.append('阀组互联/交叉接管按理想均压合并为压力组，未计阀口压降和管路容积。')
    if (stop_config and multi_circuit):
        warnings.append('六回路拼车暂不支持机械限位首触与完全失压接触计算，仅提供逐回路失压静载筛查。')
    if road:
        warnings.append('抗滑结果为整车合力筛查。各轴轮胎附着、制动力分配和偏航需另行校核。')
        if road['wind_estimate'] and road['wind_estimate']['above_table']:
            warnings.append('风力作用高度超过教材查表范围，估算沿用最高档，请复核输入风力。')
    else:
        warnings.append('本次坡面结果为静载。可开启坡面力学校核以计入侧风、制动和整体附着。')
    if layout.springs and len(eq.points) <= 4:
        warnings.append('四回路按彼此独立的线性等效刚度计算。主动调平、跨回路均压与行程限位需另行核对。')
        if collapse:
            warnings.append('四回路塌点按缓慢卸载和剩余两点转动求首触。完全失压静载按小变形计算，绕轴工况以首触姿态为基准。冲击及风制动叠加需另行校核。')
        else:
            warnings.append('本次四回路失压项仅筛查剩余三点静载。开启机械限位后可继续计算首触。')
    elif layout.springs and len(eq.points) > 4:
        warnings.append('六回路静载按各回路等效线性刚度、支承高差及车组连接刚度计算；未计入轮胎变形、储能器、车架扭转及牵引连接冲击（横坡分级另按 β1、β2 等效曲线计算）。')
        warnings.append('六回路未输入机械限位数据，失压项仅进行逐回路静载筛查；首触和完全失压接触需另行建模。')
    elif collapse:
        warnings.append('塌点按坡面静载计算首次机械接触。侧风与制动、接触冲击及后续支承变化需另行校核。')
    else:
        warnings.append('本次仅进行失压静态筛查。开启塌点机械限位并提供下沉量后，可计算首次接触。')
    return warnings


def _layout_results(p, ctx, support, loss, grading, road, sections):
    eq, layout, height = ctx.eq, ctx.layout, ctx.height
    default_limit, limit = ctx.default_limit, ctx.limit
    level_twin, route_twin = ctx.level.twin, ctx.route.twin
    projected_x, projected_y, normal = ctx.route.x, ctx.route.y, ctx.route.normal
    footprint, geometry, states = support.footprint, support.geometry, support.states
    minimum_margin, minimum_angle = support.minimum_margin, support.minimum_angle
    circuits, axle_loads = support.circuits, support.axle_loads
    failure, failure_cases = loss.failure, loss.failure_cases
    collapse, stop_config = loss.collapse, loss.stop_config
    # Both the top-level result and legacy hydraulic readers use this summary.
    summary = {}
    if grading:
        summary = {k:grading[k] for k in ('level','level_desc','level_advice','lateral_ok',
                   'ak_deg','psik_deg','beta1_deg','beta2_deg','beta0_deg','actual_psi_deg','low_side','calibration')}
        summary.update(stability=grading, actual_lateral=grading['actual'])
    return {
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
            'pressure_groups': ['-'.join(group) for group in (layout.pressure_groups or [])],
            'twinned': bool(getattr(eq, 'twinned', False)),
            'twin_coupling': layout.coupling if getattr(eq, 'twinned', False) else None,
            'twin_response': ({'level': level_twin, 'route': route_twin}
                              if getattr(eq, 'twinned', False) and level_twin else None),
            **summary,
        },
        **{f'{axis}{key}_mm': eq.points[key][i] * 1000 for key in eq.points for i, axis in enumerate('xy')},
        'xg_mm': p['xg_mm'], 'yg_mm': p['yg_mm'],
        **summary,
    }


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
